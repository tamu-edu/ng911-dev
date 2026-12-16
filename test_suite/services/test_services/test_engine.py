from collections.abc import Iterator
from typing import Any

from checks.check_registry import CheckRegistry
from services import prep_services
from services.config.types.lab_config import LabConfig
from services.config.types.run_config import RunRequirement
from services.config.types.test_description import (
    CheckDefinition,
    RequirementDefinition,
    TestDescription,
)
from services.test_services.declarative_evidence_service import (
    DeclarativeEvidenceService,
)
from services.test_services.declarative_parameter_service import (
    DeclarativeParameterService,
)
from services.test_services.test_assessment_service import (
    TestAssessmentService,
    TestCheck,
)
from services.aux_services.test_list_services import (
    generate_test_list_for_variation,
)


def _not_run(reason: str) -> str:
    return f"NOT RUN -> {reason}"


class TestEngine:
    """
    Builds declarative assessments using existing TestSuite components.

    Responsibilities:
        - Resolve CheckRegistry validators
        - Prepare parameters from named evidence
        - Support multiple evidence references
        - Construct TestCheck instances
        - Construct TestAssessmentService instances

    Executes declared preparation steps when constructing checks.
    Does not execute validators or calculate verdicts.
    """

    def __init__(
        self,
        test_description: TestDescription,
        evidence_service: DeclarativeEvidenceService,
        lab_config: LabConfig | None = None,
    ):
        self._td = test_description
        self._evidence_service = evidence_service

        self._lab_config = (
            lab_config
            if lab_config is not None
            else getattr(evidence_service, "lab_config", None)
        )

        self._parameter_service = DeclarativeParameterService(
            evidence_service=evidence_service,
            lab_config=self._lab_config,
        )

        self._requirements: dict[str, RequirementDefinition] = {
            requirement.name: requirement
            for requirement in test_description.requirements
        }

        self._variations = {variation.name for variation in test_description.variations}

    @staticmethod
    def _evidence_bindings(
        value: Any,
    ) -> Iterator[tuple[str, str, bool]]:
        """
        Discover evidence bindings in nested parameter definitions.

        Returns:
            (evidence_id, extraction_type, optional)
        """
        if isinstance(value, dict):
            if "$evidence" in value:
                optional = value.get("optional", False)

                if not isinstance(optional, bool):
                    raise ValueError("Evidence binding 'optional' must be a boolean")

                yield (
                    value["$evidence"],
                    value.get("extract", "first"),
                    optional,
                )
                return

            for item in value.values():
                yield from TestEngine._evidence_bindings(item)

        elif isinstance(value, list):
            for item in value:
                yield from TestEngine._evidence_bindings(item)

    @staticmethod
    def _contains_interface_binding(value: Any) -> bool:
        if isinstance(value, dict):
            if "$interface" in value:
                return True

            return any(
                TestEngine._contains_interface_binding(item) for item in value.values()
            )

        if isinstance(value, list):
            return any(TestEngine._contains_interface_binding(item) for item in value)

        return False

    @staticmethod
    def _resolve_prepared_values(value: Any, results: dict[str, Any]) -> Any:
        if isinstance(value, str) and value.startswith("var."):
            if value not in results:
                raise ValueError(f"Unknown preparation result '{value}'")
            return results[value]

        if isinstance(value, dict):
            return {
                key: TestEngine._resolve_prepared_values(item, results)
                for key, item in value.items()
            }

        if isinstance(value, list):
            return [
                TestEngine._resolve_prepared_values(item, results) for item in value
            ]

        return value

    def _execute_prep_steps(
        self,
        definition: CheckDefinition,
        results: dict[str, Any],
    ) -> None:
        for step in definition.prep_steps:
            method = getattr(prep_services, step.method_name)
            if not callable(method):
                raise TypeError(
                    f"Preparation method '{step.method_name}' is not callable"
                )

            kwargs = self._parameter_service.prepare(
                parameters=step.kwargs,
                evidence_ids=definition.evidence_ids,
            )
            kwargs = self._resolve_prepared_values(kwargs, results)
            results[step.save_result_as] = method(**kwargs)
            print(
                f"[DEBUG][prep_steps] {definition.name} | {step.method_name}"
                f"({kwargs}) -> {step.save_result_as} = "
                f"{results[step.save_result_as]!r:.300}"
            )

    def _build_check(
        self,
        requirement: RequirementDefinition,
        definition: CheckDefinition,
    ) -> TestCheck:
        evidence_ids = definition.evidence_ids
        parameters = definition.parameters

        context = {
            "requirement": requirement.name,
            "evidence_ids": evidence_ids,
            "check": definition.check,
        }

        try:
            validator = CheckRegistry.get(definition.check)

            bindings = list(self._evidence_bindings(parameters))
            for step in definition.prep_steps:
                bindings.extend(self._evidence_bindings(step.kwargs))

            # Missing mandatory evidence produces FAILED.
            # Explicitly optional bindings and count/exists
            # extractions support empty evidence.
            missing = sorted(
                {
                    evidence_id
                    for evidence_id, extraction, optional in bindings
                    if not optional
                    and extraction not in {"count", "exists"}
                    and not self._evidence_service.resolve(evidence_id)
                }
            )

            results: dict[str, Any] = {}
            if not missing:
                self._execute_prep_steps(definition, results)

            parameter_bindings = list(self._evidence_bindings(parameters))

            # Preserve the implicit binding for the legacy existence validator.
            if (
                definition.check == "test_if_message_exists"
                and not parameter_bindings
                and not definition.prep_steps
            ):
                if len(evidence_ids) != 1:
                    raise ValueError(
                        "test_if_message_exists requires exactly one evidence ID"
                    )

                if "messages" in parameters:
                    raise ValueError("'messages' must use an explicit evidence binding")

                prepared = {
                    "messages": self._evidence_service.resolve(evidence_ids[0]),
                    **parameters,
                }

            else:
                if not bindings and not definition.prep_steps:
                    raise ValueError("Check parameters require evidence bindings")

                prepared = (
                    self._parameter_service.prepare(
                        parameters=parameters,
                        evidence_ids=evidence_ids,
                    )
                    if not missing
                    else {}
                )
                prepared = self._resolve_prepared_values(prepared, results)

            precondition_kwargs: dict[str, Any] = {}
            spec = definition.precondition

            if spec is not None:
                if isinstance(spec, bool):
                    resolved_precondition = spec

                elif isinstance(spec, dict):
                    if "$evidence" in spec:
                        evidence_id = spec["$evidence"]
                        if (
                            not isinstance(evidence_id, str)
                            or spec.get("extract") != "exists"
                            or set(spec) != {"$evidence", "extract"}
                        ):
                            raise ValueError(
                                "Precondition must use '$evidence' and extract: 'exists'"
                            )

                        resolved_precondition = self._parameter_service.prepare(
                            parameters={"precondition": spec},
                            evidence_ids=[*evidence_ids, evidence_id],
                        )["precondition"]

                    elif "$result" in spec:
                        operator = spec.get("operator")
                        expected_keys = (
                            {"$result", "operator", "value"}
                            if operator in {"equals", "not_equals"}
                            else {"$result", "operator"}
                        )
                        if (
                            operator
                            not in {"exists", "not_empty", "equals", "not_equals"}
                            or set(spec) != expected_keys
                        ):
                            raise ValueError("Invalid prepared-result precondition")

                        if missing:
                            # Preserve the existing FAILED verdict for missing
                            # mandatory evidence; preparation was not executed.
                            resolved_precondition = True
                        else:
                            value = self._resolve_prepared_values(
                                spec["$result"], results
                            )
                            if operator == "exists":
                                resolved_precondition = value is not None
                            elif operator == "not_empty":
                                resolved_precondition = value is not None and bool(
                                    value
                                )
                            elif operator == "equals":
                                resolved_precondition = value == spec["value"]
                            else:
                                resolved_precondition = value != spec["value"]

                    else:
                        raise ValueError(
                            "Precondition must reference '$evidence' or '$result'"
                        )

                else:
                    raise ValueError(
                        "Precondition must be a boolean or evidence binding"
                    )

                precondition_kwargs = {
                    "precondition": resolved_precondition,
                    "precondition_error": definition.precondition_error,
                }

        except Exception as exc:
            # A preparation/configuration problem is a
            # TestSuite problem, not an IUT failure.
            problem = (
                f"NOT RUN -> Assessment preparation error: "
                f"{type(exc).__name__}: {exc}"
            )

            def preparation_failed() -> str:
                return problem

            return TestCheck(
                test_name=definition.name,
                test_method=preparation_failed,
                test_params={},
                context=context,
            )

        def execute_check(**kwargs: Any) -> str:
            if missing:
                return "FAILED -> Required evidence is missing: " + ", ".join(missing)

            try:
                result = validator(**kwargs)
            except Exception as exc:
                return (
                    f"NOT RUN -> Validator execution error: "
                    f"{type(exc).__name__}: {exc}"
                )

            if not isinstance(result, str):
                return (
                    "NOT RUN -> Validator returned an "
                    f"unsupported result: {type(result).__name__}"
                )

            return result

        return TestCheck(
            test_name=definition.name,
            test_method=execute_check,
            test_params=prepared,
            context=context,
            **precondition_kwargs,
        )

    def _build_checks(
        self,
        requirement: RequirementDefinition,
        variation_name: str,
    ) -> list[TestCheck]:

        definitions = requirement.get_checks_for_variation(variation_name)

        if not definitions:
            # Preserve existing behavior for requirements without
            # any declared checks or variation-specific configuration.
            if not requirement.checks and not requirement.variation_specific_checks:
                return [
                    TestCheck(
                        test_name=(f"{requirement.name}: No declarative checks"),
                        test_method=_not_run,
                        test_params={
                            "reason": (
                                "No declarative checks are defined "
                                f"for {requirement.name}"
                            ),
                        },
                        context={
                            "requirement": requirement.name,
                        },
                    )
                ]

            # No checks are applicable to this variation.
            # Do not synthesize NOT RUN results for excluded checks.
            return []

        return [
            self._build_check(requirement, definition) for definition in definitions
        ]

    def build_assessments(
        self,
        requirements: list[RunRequirement],
        variation_name: str,
    ) -> list[TestAssessmentService]:
        """
        Build declarative assessments using canonical subtest selection
        and variation-applicable check definitions.
        """

        if variation_name not in self._variations:
            raise ValueError(f"Unknown declarative variation: {variation_name}")

        # Validate selected requirements and their applicability.
        selected_requirements: list[RunRequirement] = []

        for run_requirement in requirements:
            requirement = self._requirements.get(run_requirement.name)

            if requirement is None:
                raise ValueError(
                    f"Requirement '{run_requirement.name}' "
                    "is missing from TestDescription"
                )

            selected_variations = {name.lower() for name in run_requirement.variations}

            if (
                variation_name.lower() not in selected_variations
                and "all" not in selected_variations
            ):
                continue

            if requirement.variations and variation_name not in requirement.variations:
                continue

            selected_requirements.append(run_requirement)

        # Resolve canonical subtest selection.
        test_list = generate_test_list_for_variation(
            selected_requirements,
            variation_name,
        )

        selected_test = next(
            (item for item in test_list if item["test_id"] == self._td.test_id),
            None,
        )

        if selected_test is None:
            raise ValueError(
                f"No declarative requirements selected "
                f"for variation '{variation_name}'"
            )

        # Empty subtests means all applicable checks.
        selected_subtests = set(selected_test["subtests"] or [])

        checks: list[TestCheck] = []
        seen: set[str] = set()

        # Build from the complete TD inventory, not only
        # requirements explicitly selected in RunConfig.
        for requirement in self._td.requirements:

            if requirement.variations and variation_name not in requirement.variations:
                continue

            for definition in requirement.get_checks_for_variation(variation_name):
                if selected_subtests and definition.name not in selected_subtests:
                    continue

                if definition.name in seen:
                    continue

                checks.append(self._build_check(requirement, definition))

                seen.add(definition.name)

        return [
            TestAssessmentService(
                name=(f"{variation_name}_" f"{self._td.test_id.split('_', 1)[0]}"),
                var_name=variation_name,
                test_id=self._td.test_id,
                tests_list=checks,
            )
        ]
