from dataclasses import dataclass, field, asdict
import re
from typing import Any

from services.messages.packet_predicates import (
    PacketPredicate,
    validate_predicate,
)
from services.messages.evidence_operand import EvidenceOperand
from .config import Config


@dataclass
class EvidenceFilter:
    id: str
    message_type: str
    src_interface: str = ""
    dst_interface: str = ""
    sip_method: str = ""
    sip_response_method: str = ""
    http_request_method: str = ""
    response_status_code: str = ""
    body_contains: str = ""
    header_contains: str = ""
    packet_type: str | list[str] = ""
    collection_mode: str = "directional"

    predicates: list[PacketPredicate] = field(default_factory=list)

    @classmethod
    def from_dict(
        cls,
        data: dict[str, Any],
    ) -> "EvidenceFilter":
        """
        Construct an evidence filter from a declarative
        configuration mapping.

        Predicate definitions are converted into
        PacketPredicate instances without modifying
        the source configuration.
        """
        raw_predicates = data.get("predicates", [])

        if not isinstance(raw_predicates, list):
            raise ValueError(
                f"Evidence '{data.get('id')}': " "predicates must be a list."
            )

        predicates: list[PacketPredicate] = []

        for index, item in enumerate(raw_predicates):
            try:
                predicates.append(PacketPredicate.from_dict(item))

            except ValueError as exc:
                raise ValueError(
                    f"Evidence '{data.get('id')}'/" f"predicates[{index}]: {exc}"
                ) from exc

        return cls(
            **{
                **data,
                "predicates": predicates,
            }
        )


@dataclass
class VariationReference:
    name: str
    ref: str
    filtering_options: list[EvidenceFilter] = field(default_factory=list)


@dataclass
class PrepStepDefinition:
    method_name: str
    save_result_as: str
    kwargs: dict[str, Any] = field(default_factory=dict)


@dataclass
class CheckDefinition:
    name: str
    check: str
    evidence: str | list[str]
    parameters: dict[str, Any] = field(default_factory=dict)
    precondition: dict[str, Any] | bool | None = None
    precondition_error: str = "NOT RUN -> Precondition is not met"
    prep_steps: list[PrepStepDefinition] = field(default_factory=list)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "CheckDefinition":
        return cls(
            **{
                **data,
                "prep_steps": [
                    PrepStepDefinition(**step) for step in data.get("prep_steps", [])
                ],
            }
        )

    @property
    def evidence_ids(self) -> list[str]:
        if isinstance(self.evidence, str):
            return [self.evidence]
        return self.evidence


@dataclass
class VariationSpecificChecks:
    variation: str
    include: list[CheckDefinition] = field(default_factory=list)
    exclude: list[str] = field(default_factory=list)


@dataclass
class RequirementDefinition:
    name: str
    variations: list[str] = field(default_factory=list)
    checks: list[CheckDefinition] = field(default_factory=list)
    variation_specific_checks: list[VariationSpecificChecks] = field(
        default_factory=list
    )

    def get_checks_for_variation(self, variation_name: str) -> list[CheckDefinition]:
        configuration = next(
            (
                item
                for item in self.variation_specific_checks
                if item.variation == variation_name
            ),
            None,
        )

        if configuration is None:
            return list(self.checks)

        excluded = set(configuration.exclude)

        return [check for check in self.checks if check.name not in excluded] + list(
            configuration.include
        )


@dataclass
class TestDescription(Config):
    test_id: str
    variations: list[VariationReference]
    requirements: list[RequirementDefinition]

    @classmethod
    def from_dict(cls, data: dict) -> "TestDescription":
        return cls(
            test_id=data["test_id"],
            variations=[
                VariationReference(
                    name=variation["name"],
                    ref=variation["ref"],
                    filtering_options=[
                        EvidenceFilter.from_dict(item)
                        for item in variation.get("filtering_options", [])
                    ],
                )
                for variation in data["variations"]
            ],
            requirements=[
                RequirementDefinition(
                    name=requirement["name"],
                    variations=requirement.get("variations", []),
                    checks=[
                        CheckDefinition.from_dict(check)
                        for check in requirement.get("checks", [])
                    ],
                    variation_specific_checks=[
                        VariationSpecificChecks(
                            variation=item["variation"],
                            include=[
                                CheckDefinition.from_dict(check)
                                for check in item.get("include", [])
                            ],
                            exclude=item.get("exclude", []),
                        )
                        for item in requirement.get("variation_specific_checks", [])
                    ],
                )
                for requirement in data["requirements"]
            ],
        )

    def to_dict(self) -> dict:
        """
        Serialize the test description while preserving
        declarative predicate operand representations.
        """
        result = asdict(self)

        for variation, serialized_variation in zip(
            self.variations,
            result["variations"],
        ):
            for evidence, serialized_evidence in zip(
                variation.filtering_options,
                serialized_variation["filtering_options"],
            ):
                serialized_evidence["predicates"] = [
                    predicate.to_dict() for predicate in evidence.predicates
                ]

        return result

    @staticmethod
    def _find_prep_references(value: Any) -> tuple[list[Any], list[str]]:
        evidence: list[Any] = []
        variables: list[str] = []

        def walk(item: Any) -> None:
            if isinstance(item, dict):
                if "$evidence" in item:
                    evidence.append(item["$evidence"])
                else:
                    for nested in item.values():
                        walk(nested)
            elif isinstance(item, list):
                for nested in item:
                    walk(nested)
            elif isinstance(item, str) and item.startswith("var."):
                variables.append(item)

        walk(value)
        return evidence, variables

    @staticmethod
    def _validate_evidence_dependencies(
        variation: VariationReference,
    ) -> list[str]:
        """
        Validate dynamic evidence dependencies within
        a single variation.

        Evidence references must resolve to definitions
        belonging to the same variation.

        Forward references and shared dependencies are
        supported. Unknown references and circular
        dependencies are rejected.

        Does not modify evidence definitions or their
        declaration order.
        """
        errors: list[str] = []

        evidence_ids = {evidence.id for evidence in variation.filtering_options}

        # Duplicate IDs are validated separately.
        # Dependency resolution would be ambiguous.
        if len(evidence_ids) != len(variation.filtering_options):
            return errors

        dependencies: dict[str, list[str]] = {
            evidence.id: [] for evidence in variation.filtering_options
        }

        # Build the dependency graph.
        for evidence in variation.filtering_options:
            for index, predicate in enumerate(evidence.predicates):
                operand = predicate.value

                if not isinstance(
                    operand,
                    EvidenceOperand,
                ):
                    continue

                dependency_id = operand.evidence_id

                if dependency_id not in evidence_ids:
                    context = (
                        f"{variation.name}/" f"{evidence.id}/" f"predicates[{index}]"
                    )

                    errors.append(
                        f"{context}: "
                        f"Unknown evidence dependency "
                        f"'{dependency_id}'"
                    )

                    continue

                dependencies[evidence.id].append(dependency_id)

        # Detect circular dependencies using DFS.
        visiting: set[str] = set()
        visited: set[str] = set()
        path: list[str] = []

        def visit(evidence_id: str) -> None:
            if evidence_id in visited:
                return

            if evidence_id in visiting:
                cycle_start = path.index(evidence_id)

                cycle = path[cycle_start:] + [evidence_id]

                errors.append(
                    f"{variation.name}: "
                    f"Circular evidence dependency: "
                    f"{' -> '.join(cycle)}"
                )

                return

            visiting.add(evidence_id)
            path.append(evidence_id)

            for dependency_id in dependencies[evidence_id]:
                visit(dependency_id)

            path.pop()
            visiting.remove(evidence_id)
            visited.add(evidence_id)

        for evidence_id in dependencies:
            visit(evidence_id)

        return errors

    def validate(self) -> bool:
        errors: list[str] = []

        if not self.test_id.strip():
            errors.append("Test ID cannot be empty.")

        if not self.variations:
            errors.append("At least one variation is required.")

        if not self.requirements:
            errors.append("At least one requirement is required.")

        variation_names: set[str] = set()
        variation_refs: set[str] = set()

        for variation in self.variations:
            if not variation.name.strip():
                errors.append("Variation name cannot be empty.")

            if not variation.ref.strip():
                errors.append(f"Variation '{variation.name}' has an empty reference.")

            if variation.name in variation_names:
                errors.append(f"Duplicate variation: {variation.name}")

            if variation.ref in variation_refs:
                errors.append(f"Duplicate variation reference: {variation.ref}")

            variation_names.add(variation.name)
            variation_refs.add(variation.ref)

            evidence_ids = [item.id for item in variation.filtering_options]

            if any(not item.strip() for item in evidence_ids):
                errors.append(f"Empty evidence ID in variation: {variation.name}")

            if len(evidence_ids) != len(set(evidence_ids)):
                errors.append(f"Duplicate evidence ID in variation: {variation.name}")

            for evidence in variation.filtering_options:
                context = f"{variation.name}/{evidence.id}"

                if evidence.collection_mode not in {
                    "directional",
                    "requests",
                    "responses",
                    "all",
                }:
                    errors.append(
                        f"{context}: unsupported collection_mode "
                        f"'{evidence.collection_mode}'."
                    )

                if isinstance(evidence.packet_type, list):
                    packet_types = evidence.packet_type

                    if not packet_types or any(
                        not isinstance(item, str)
                        or item.upper() not in {"SIP", "HTTP", "RTP", "UDP"}
                        for item in packet_types
                    ):
                        errors.append(f"{context}: invalid packet_type list.")

                    elif len({item.upper() for item in packet_types}) != len(
                        packet_types
                    ):
                        errors.append(f"{context}: duplicate packet types.")

                    if any(
                        (
                            evidence.sip_method,
                            evidence.sip_response_method,
                            evidence.http_request_method,
                            evidence.response_status_code,
                            evidence.header_contains,
                            evidence.body_contains,
                        )
                    ):
                        errors.append(
                            f"{context}: multiple packet types cannot be "
                            "combined with legacy protocol-specific selectors."
                        )

                for index, predicate in enumerate(evidence.predicates):
                    context = (
                        f"{variation.name}/" f"{evidence.id}/" f"predicates[{index}]"
                    )

                    try:
                        validate_predicate(predicate)

                    except ValueError as exc:
                        errors.append(f"{context}: {exc}")

            errors.extend(self._validate_evidence_dependencies(variation))

        requirement_names: set[str] = set()

        for requirement in self.requirements:
            if not requirement.name.strip():
                errors.append("Requirement name cannot be empty.")

            if requirement.name in requirement_names:
                errors.append(f"Duplicate requirement: {requirement.name}")

            requirement_names.add(requirement.name)

            # Empty list means ALL variations.
            applicable_variations = (
                requirement.variations
                if requirement.variations
                else list(variation_names)
            )

            if len(applicable_variations) != len(set(applicable_variations)):
                errors.append(f"{requirement.name}: duplicate variation reference.")

            for name in applicable_variations:
                if name not in variation_names:
                    errors.append(f"{requirement.name}: unknown variation '{name}'.")

            common_names = [check.name for check in requirement.checks]

            if len(common_names) != len(set(common_names)):
                errors.append(f"{requirement.name}: duplicate common check name.")

            specific_variations: set[str] = set()

            for configuration in requirement.variation_specific_checks:
                name = configuration.variation

                if name not in variation_names:
                    errors.append(
                        f"{requirement.name}: "
                        f"unknown variation-specific variation '{name}'."
                    )

                if name not in applicable_variations:
                    errors.append(
                        f"{requirement.name}: "
                        f"variation '{name}' is not applicable "
                        "to this requirement."
                    )

                if name in specific_variations:
                    errors.append(
                        f"{requirement.name}: "
                        f"duplicate variation-specific configuration "
                        f"for '{name}'."
                    )

                specific_variations.add(name)

                included_names = [check.name for check in configuration.include]

                if len(included_names) != len(set(included_names)):
                    errors.append(
                        f"{requirement.name}/{name}: " "duplicate included check name."
                    )

                if not all(
                    isinstance(item, str) and item.strip()
                    for item in configuration.exclude
                ):
                    errors.append(
                        f"{requirement.name}/{name}: "
                        "excluded check names must be nonempty strings."
                    )
                    continue

                if len(configuration.exclude) != len(set(configuration.exclude)):
                    errors.append(
                        f"{requirement.name}/{name}: " "duplicate excluded check name."
                    )

                collisions = set(included_names) & set(common_names)

                if collisions:
                    errors.append(
                        f"{requirement.name}/{name}: "
                        f"included checks conflict with common checks: "
                        f"{sorted(collisions)}."
                    )

                unknown_exclusions = set(configuration.exclude) - set(common_names)

                if unknown_exclusions:
                    errors.append(
                        f"{requirement.name}/{name}: "
                        f"unknown excluded checks: "
                        f"{sorted(unknown_exclusions)}."
                    )

                conflicts = set(included_names) & set(configuration.exclude)

                if conflicts:
                    errors.append(
                        f"{requirement.name}/{name}: "
                        f"checks cannot be both included and excluded: "
                        f"{sorted(conflicts)}."
                    )

            # Validate all declared check definitions, including
            # checks that may not execute in a particular variation.
            all_checks = list(requirement.checks)

            for configuration in requirement.variation_specific_checks:
                all_checks.extend(configuration.include)

            check_evidence: dict[int, list[str] | None] = {}

            for check in all_checks:
                if not check.name.strip():
                    errors.append(f"{requirement.name}: " "check name cannot be empty.")

                if not check.check.strip():
                    errors.append(
                        f"{requirement.name}: " "check registry ID cannot be empty."
                    )

                evidence_ids = list(check.evidence_ids)

                declared_evidence = {
                    item
                    for item in evidence_ids
                    if isinstance(item, str) and item.strip()
                }
                saved_results: set[str] = set()

                for step_index, step in enumerate(check.prep_steps):
                    context = (
                        f"{requirement.name}/{check.name}/" f"prep_steps[{step_index}]"
                    )

                    if (
                        not isinstance(step.method_name, str)
                        or not step.method_name.strip()
                    ):
                        errors.append(f"{context}: method_name cannot be empty.")

                    if not isinstance(step.kwargs, dict):
                        errors.append(f"{context}: kwargs must be a mapping.")
                    else:
                        referenced_evidence, referenced_variables = (
                            self._find_prep_references(step.kwargs)
                        )

                        for evidence_id in referenced_evidence:
                            if (
                                not isinstance(evidence_id, str)
                                or evidence_id not in declared_evidence
                            ):
                                errors.append(
                                    f"{context}: undeclared evidence '{evidence_id}'."
                                )

                        for variable in referenced_variables:
                            if variable not in saved_results:
                                errors.append(
                                    f"{context}: result '{variable}' "
                                    "has not been defined by an earlier step."
                                )

                    save_key = step.save_result_as
                    if (
                        not isinstance(save_key, str)
                        or re.fullmatch(
                            r"var\.[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)*",
                            save_key,
                        )
                        is None
                    ):
                        errors.append(
                            f"{context}: save_result_as must be a valid var.* key."
                        )
                    elif save_key in saved_results:
                        errors.append(f"{context}: duplicate result '{save_key}'.")
                    else:
                        saved_results.add(save_key)

                _, parameter_variables = self._find_prep_references(check.parameters)
                for variable in parameter_variables:
                    if variable not in saved_results:
                        errors.append(
                            f"{requirement.name}/{check.name}: "
                            f"unknown prepared result '{variable}' "
                            "in validator parameters."
                        )

                if check.precondition is not None:
                    if isinstance(check.precondition, dict):
                        spec = check.precondition

                        if "$evidence" in spec:
                            if (
                                set(spec) != {"$evidence", "extract"}
                                or not isinstance(spec.get("$evidence"), str)
                                or not spec["$evidence"].strip()
                                or spec.get("extract") != "exists"
                            ):
                                errors.append(
                                    f"{requirement.name}/{check.name}: "
                                    "invalid precondition evidence binding."
                                )
                            else:
                                evidence_ids.append(spec["$evidence"])

                        elif "$result" in spec:
                            operator = spec.get("operator")
                            allowed_operators = {
                                "exists",
                                "not_empty",
                                "equals",
                                "not_equals",
                            }
                            expected_keys = (
                                {"$result", "operator", "value"}
                                if operator in {"equals", "not_equals"}
                                else {"$result", "operator"}
                            )
                            if (
                                not isinstance(spec.get("$result"), str)
                                or spec["$result"] not in saved_results
                                or operator not in allowed_operators
                                or set(spec) != expected_keys
                            ):
                                errors.append(
                                    f"{requirement.name}/{check.name}: "
                                    "invalid precondition result binding."
                                )

                        else:
                            errors.append(
                                f"{requirement.name}/{check.name}: "
                                "precondition must reference '$evidence' or '$result'."
                            )

                    elif not isinstance(check.precondition, bool):
                        errors.append(
                            f"{requirement.name}/{check.name}: "
                            "precondition must be boolean or a binding."
                        )

                if not evidence_ids or not all(
                    isinstance(evidence, str) and evidence.strip()
                    for evidence in evidence_ids
                ):
                    errors.append(
                        f"{requirement.name}/{check.name}: "
                        "evidence must contain valid identifiers."
                    )
                    check_evidence[id(check)] = None
                    continue

                check_evidence[id(check)] = evidence_ids

            # Evidence must exist only in variations where the
            # corresponding check is actually applicable.
            for variation in self.variations:
                if variation.name not in applicable_variations:
                    continue

                available_evidence = {item.id for item in variation.filtering_options}

                for _check in requirement.get_checks_for_variation(variation.name):
                    check_ids = check_evidence.get(id(_check))

                    if check_ids is None:
                        continue

                    unknown = set(check_ids) - available_evidence

                    if unknown:
                        errors.append(
                            f"{requirement.name}/{_check.name}: "
                            f"unknown evidence {sorted(unknown)} "
                            f"in variation '{variation.name}'."
                        )

        if errors:
            raise ValueError("Invalid TestDescription:\n" + "\n".join(errors))

        self._is_validated = True
        return True
