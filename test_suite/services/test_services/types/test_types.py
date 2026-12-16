from dataclasses import dataclass, field
from typing import List

from services.test_services.test_assessment_service import TestAssessmentService
from services.test_services.types.test_verdict import VerdictType, TestVerdict


@dataclass
class OracleTestVariation:
    name: str
    scenario_verdict: TestVerdict | None = None
    tests: List[TestAssessmentService] = field(default_factory=list)
    intermediate_verdicts: List[TestVerdict] = field(default_factory=list)

    def __init__(
        self,
        name: str,
        tests: List[TestAssessmentService],
        description: str | None = None,
        variation_verdict: TestVerdict | None = None,
    ):
        self.name = name
        self.tests = tests
        self.description = description
        self.intermediate_verdicts = []
        if variation_verdict:
            self.intermediate_verdicts.append(variation_verdict)

    @classmethod
    def from_not_run_var(cls, name: str, description: str | None = None):
        return cls(
            name=name,
            description=description,
            tests=[],
            variation_verdict=TestVerdict(
                test_name=name,
                test_verdict=VerdictType.NOT_RUN,
                error=f"Variation {name} has not been conducted due to error, and has been finished with Not Run status.",
            ),
        )

    def add_intermediate_verdicts(self, verdicts: List[TestVerdict]):
        self.intermediate_verdicts.extend(verdicts)

    def summarise_error_messages(self) -> str:
        summ_err_msg = ""
        for _verdict in self.intermediate_verdicts:
            summ_err_msg += str(_verdict.error or "") + "; "
        return summ_err_msg

    def calculate_scenario_verdict(self):
        # FAILED takes precedence over all other verdicts.
        for verdict in self.intermediate_verdicts:
            if verdict.test_verdict == VerdictType.FAILED:
                self.scenario_verdict = TestVerdict(
                    test_name=self.name,
                    test_verdict=VerdictType.FAILED,
                    error=self.summarise_error_messages(),
                )
                return self

        # INCONCLUSIVE or NOT RUN makes the variation inconclusive.
        for verdict in self.intermediate_verdicts:
            if verdict.test_verdict in (VerdictType.INC, VerdictType.NOT_RUN):
                self.scenario_verdict = TestVerdict(
                    test_name=self.name,
                    test_verdict=VerdictType.INC,
                    error=self.summarise_error_messages(),
                )
                return self

        # A variation without verdicts must not pass.
        self.scenario_verdict = TestVerdict(
            test_name=self.name,
            test_verdict=(
                VerdictType.PASSED
                if self.intermediate_verdicts
                else VerdictType.NOT_RUN
            ),
        )

        return self

    def get_scenario_verdict(self):
        return self.scenario_verdict

    def print_scenario_verdict(self):
        print(
            f"Variation: {self.name}, Test verdict: {self.scenario_verdict.test_verdict.value}"
        )
        print(f"Description: {self.description}")
        print("-" * 50)
        for _verdict in self.intermediate_verdicts:
            print(
                f"{_verdict.test_verdict.value} - Test: {_verdict.test_name} -> "
                f"Result: {_verdict.error or VerdictType.PASSED}"
            )
        print("=" * 50)
