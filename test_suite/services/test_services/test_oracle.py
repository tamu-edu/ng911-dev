import shutil
import sys
import os
import importlib
import time
from pathlib import Path
from typing import List, Optional, Any

from services.messages.errors.message_service_error import MessageServiceError
from services.aux_services.test_list_services import generate_test_list_for_variation
from services.config.config_enum import ScenarioMode
from services.config.types.forward_conduit_config import ForwardConduit
from services.interoperability.psm_service import (
    ProxyServerManagementService as PSMService,
)
from services.config.types.lab_config import LabConfig
from services.pcap_service import PcapCaptureService
from services.config.types.run_config import RunConfig, RunVariation, RunTest
from logger.logger_service import LoggingMeta
from services.test_services.errors.var_not_found_error import VariationNotFoundError
from services.test_services.live_variation_service import LiveVariationService
from services.test_services.test_assessment_service import TestAssessmentService
from services.test_services.types.test_types import OracleTestVariation
from services.test_services.types.test_verdict import VerdictType
from services.test_services.pre_post_amble_service import PrePostAmbleService
from services.cleanup_registry import register_cleanup, unregister_cleanup
from services.config.types.test_description import TestDescription
from services.test_services.declarative_evidence_service import (
    DeclarativeEvidenceService,
)
from services.test_services.test_engine import TestEngine

# Including our tests modules which are in a folder named "tests" to sys.path
module_directory = os.path.abspath("test_suite/tests")
if module_directory not in sys.path:
    sys.path.append(module_directory)


class TestOracle(metaclass=LoggingMeta):
    """
    TestOracle service is a class to conduct tests using provided configs
    """

    _test_id: str
    _lab_config: LabConfig
    _io_mode: bool = False
    _forward_conduit_config: ForwardConduit | None = None
    variations: List[OracleTestVariation] = []
    general_verdict: Optional[VerdictType]

    def __init__(
        self,
        lab_config: LabConfig,
        run_config: RunConfig,
        test_id: str,
        fwd_conduit_config: ForwardConduit | None = None,
        test_descriptions: dict[str, TestDescription] | None = None,
    ):
        self._test_id = test_id
        self._lab_config = lab_config
        self._run_config = run_config
        self.tests: List[Any] = []
        self._forward_conduit_config = fwd_conduit_config
        self.general_verdict = None
        self.variations = []
        self._test_descriptions = test_descriptions

        if test_descriptions is not None and not test_descriptions:
            raise ValueError(
                "Declarative assessment requires at least one TestDescription"
            )

        if self._run_config.global_config.type == "conformance":
            self._io_mode = False
        elif self._run_config.global_config.type == "interoperability":
            self._io_mode = True

    def __create_test_assessment_service_list(
        self, test_list: list, pcap_service: PcapCaptureService, variation: RunVariation
    ) -> list:
        """
        Wraps test_list in TestConductionService
        """
        tas_list = []

        for test in test_list:
            try:
                tas_list.append(
                    TestAssessmentService(
                        name=f"{variation.name}_{test.get('test_id').split('_', 1)[0]}",
                        test_id=test.get("test_id"),
                        var_name=variation.name,
                        tests_list=importlib.import_module(
                            test.get("test_id")
                        ).get_test_list(
                            pcap_service,
                            self._lab_config,
                            variation.filtering_options,
                            variation,
                        ),
                        subtests_list=test.get("subtests"),
                    )
                )
            except VariationNotFoundError as e:
                print(f"[TEST ORACLE] VariationNotFoundError was raised -> {e}")
                tas_list.append(
                    TestAssessmentService(
                        name=f"{variation.name}_{test.get('test_id').split('_', 1)[0]}",
                        test_id=test.get("test_id"),
                        var_name=variation.name,
                        tests_list=[],
                        subtests_list=test.get("subtests"),
                    )
                )
            except MessageServiceError as e:
                print(f"❌ ❌ ❌ [TEST ORACLE] MessageServiceError was raised -> {e}")
                tas_list.append(
                    TestAssessmentService(
                        name=f"{variation.name}_{test.get('test_id').split('_', 1)[0]}",
                        test_id=test.get("test_id"),
                        var_name=variation.name,
                        tests_list=[],
                        subtests_list=test.get("subtests"),
                        message_service_error=str(e),
                    )
                )

        return tas_list

    def _create_assessment_service_list(
        self,
        run_test: RunTest,
        variation: RunVariation,
        pcap_service: PcapCaptureService,
        test_list: list,
    ) -> list[TestAssessmentService]:

        # Preserve the existing legacy implementation.
        if self._test_descriptions is None:
            return self.__create_test_assessment_service_list(
                test_list,
                pcap_service,
                variation,
            )

        assessments: list[TestAssessmentService] = []
        covered_requirements: set[str] = set()

        for td in self._test_descriptions.values():

            variation_ref = next(
                (item for item in td.variations if item.name == variation.name),
                None,
            )

            if variation_ref is None:
                continue

            td_requirements = {requirement.name for requirement in td.requirements}

            selected = [
                requirement
                for requirement in run_test.requirements
                if requirement.name in td_requirements
                and variation.name in requirement.variations
            ]

            if not selected:
                continue

            duplicates = covered_requirements.intersection(
                requirement.name for requirement in selected
            )

            if duplicates:
                raise ValueError(
                    f"Duplicate declarative requirements: {sorted(duplicates)}"
                )

            evidence_service = DeclarativeEvidenceService(
                pcap_service=pcap_service,
                lab_config=self._lab_config,
                variation=variation_ref,
            )

            engine = TestEngine(
                test_description=td,
                evidence_service=evidence_service,
            )

            assessments.extend(
                engine.build_assessments(
                    requirements=selected,
                    variation_name=variation.name,
                )
            )

            covered_requirements.update(requirement.name for requirement in selected)

        expected_requirements = {
            requirement.name
            for requirement in run_test.requirements
            if variation.name in requirement.variations
        }

        missing = expected_requirements - covered_requirements

        if missing:
            raise ValueError(
                f"Declarative requirements are not covered by "
                f"TestDescriptions: {sorted(missing)}"
            )

        if not assessments:
            raise ValueError(
                f"No declarative assessments generated "
                f"for variation '{variation.name}'"
            )

        return assessments

    def _prepare_oracle_test_var_results(
        self,
        run_test: RunTest,
        variation: RunVariation,
        capture=None,
        pcap_file: str | None = None,
        ssl_keys_file_path: str | None = None,
    ):
        if capture:
            variation_pcap_service = PcapCaptureService(
                capture=capture,
                io_mode=self._io_mode,
                lab_config=self._lab_config,
                forward_conduit_config=self._forward_conduit_config,
            )
        elif pcap_file:
            variation_pcap_service = PcapCaptureService(
                pcap_file=pcap_file,
                io_mode=self._io_mode,
                ssl_keys_file_path=ssl_keys_file_path,
                lab_config=self._lab_config,
                forward_conduit_config=self._forward_conduit_config,
            )
        else:
            raise ValueError(
                "Cannot prepare oracle test scen -> capture or pcap_file is missing"
            )

        print(
            f"🧪 Loaded capture contains {variation_pcap_service.get_capture_len()} packets."
        )

        if self._io_mode:
            html_path = variation_pcap_service.save_sequence_diagram_html(
                variation_name=variation.name,
                output_dir=self._run_config.output_folder,
            )
            print(f"Sequence diagram saved to: {html_path}")

        test_list = (
            generate_test_list_for_variation(
                run_test.requirements,
                variation.name,
            )
            if self._test_descriptions is None
            else []
        )

        return (
            OracleTestVariation(
                name=variation.name,
                description=variation.description,
                tests=self._create_assessment_service_list(
                    run_test=run_test,
                    variation=variation,
                    pcap_service=variation_pcap_service,
                    test_list=test_list,
                ),
            ),
            variation_pcap_service,
        )

    def __copy_pcap_to_output_folder(self, file_path: str, filename: str):
        try:
            destination = Path(self._run_config.output_folder + "/pcaps") / filename
            shutil.copy(str(file_path), str(destination))
            print(f"Moved: {file_path} -> {destination}")
        except Exception:
            print(f"Moved: {file_path} failed")

    def __copy_ssl_keys_file_path_to_output_folder(self, file_path: str, filename: str):
        try:
            destination = Path(self._run_config.output_folder) / filename
            shutil.copy(str(file_path), str(destination))
            print(f"Moved: {file_path} -> {destination}")
        except Exception:
            print(f"Moved: {file_path} failed")

    def _make_variation_not_run(self, run_variation):
        self.variations.append(
            OracleTestVariation.from_not_run_var(
                name=run_variation.name, description=run_variation.description
            )
        )

    def prepare_variation_results(self):
        for run_test in self._run_config.tests:
            print(f"📋 Preparing tests for {run_test.name}...")

            # Firstly we need to check if there are any preamble
            _not_run_variations: List[Any] = []
            print("[DEBUG] Starting preamble")
            print(f"[DEBUG] run_test.preamble_list = {str(run_test.preamble_list)}")
            for _preamble in run_test.preamble_list:
                _preamble_service = PrePostAmbleService(**_preamble.to_dict())
                try:
                    _preamble_service.run_method(
                        {
                            "lab_config": self._lab_config.to_dict(),
                            "run_config": self._run_config.to_dict(),
                        }
                    )
                except Exception:
                    _not_run_variations.extend(_preamble_service.required_for)

            for run_variation in run_test.variations:
                pcap_path = None
                pcap_ssl_keys_file_path = None

                if run_variation.name in _not_run_variations:
                    self._make_variation_not_run(run_variation)
                    continue

                _var_not_run = False
                # TODO start GG API impl here

                if run_variation.mode.lower() == ScenarioMode.PCAP.value:
                    print(
                        f"🤓 Analyzing PCAP file of {run_variation.name} variation..."
                    )
                    pcap_path = run_variation.pcap_file
                    pcap_ssl_keys_file_path = run_variation.ssl_keys_file_path
                    self.__copy_pcap_to_output_folder(
                        pcap_path, pcap_path.split("/")[-1]
                    )
                    if pcap_ssl_keys_file_path:
                        self.__copy_ssl_keys_file_path_to_output_folder(
                            pcap_ssl_keys_file_path,
                            pcap_ssl_keys_file_path.split("/")[-1],
                        )

                elif run_variation.mode.lower() == ScenarioMode.CAPTURE.value:
                    if not self._io_mode:
                        live_var_service = LiveVariationService(
                            output_folder=self._run_config.output_folder,
                            lab_config=self._lab_config,
                            run_variation=run_variation,
                            test_id=self._test_id,
                        )
                        register_cleanup(
                            f"Cleanup LiveVariationService {run_variation.name}",
                            live_var_service.cleanup,
                        )
                        live_var_service.run()
                        pcap_path = live_var_service.get_pcap_path()
                        pcap_ssl_keys_file_path = (
                            live_var_service.get_ssl_keys_file_path()
                        )

                        _var_not_run = live_var_service.get_variation_not_run_flag()

                        unregister_cleanup(
                            f"Cleanup LiveVariationService {run_variation.name}",
                            live_var_service.cleanup,
                        )
                    elif self._io_mode:
                        _session_id = f"{self._test_id}_{run_variation.name}"

                        # set up Proxy server
                        proxy_service = PSMService(
                            session_id=_session_id,
                            run_variation=run_variation,
                            run_config=self._run_config,
                            lab_config=self._lab_config,
                            forward_conduit_config=self._forward_conduit_config,
                        )
                        # strat PS session
                        proxy_service.start_session()
                        proxy_service.wait_until_running()

                        # start Variation - without local capturing
                        live_var_service = LiveVariationService(
                            output_folder=self._run_config.output_folder,
                            lab_config=self._lab_config,
                            run_variation=run_variation,
                            test_id=self._test_id,
                            disable_capturing=True,
                        )
                        register_cleanup(
                            f"Cleanup LiveVariationService {run_variation.name}",
                            live_var_service.cleanup,
                        )

                        live_var_service.run()
                        _var_not_run = live_var_service.get_variation_not_run_flag()

                        unregister_cleanup(
                            f"Cleanup LiveVariationService {run_variation.name}",
                            live_var_service.cleanup,
                        )

                        # After TS have done everything related to Var
                        # Start polling PS to see if artifacts are ready for extraction

                        # TODO - remove and replce with smth MORE
                        timeout = 15
                        while timeout > 0:
                            time.sleep(1)
                            timeout -= 1

                        proxy_service.stop_session()
                        _artifacts = proxy_service.wait_until_retrieve_ready()

                        local_paths = proxy_service.retrieve_artifacts(
                            artifacts=_artifacts,
                            dst_dir=self._run_config.output_folder,
                            session_id=_session_id,
                        )

                        pcap_path = local_paths.get("pcap_file")
                        pcap_ssl_keys_file_path = local_paths.get("tls_keys")

                        proxy_service.reset()
                        proxy_service.wait_until_reset()
                if pcap_path:
                    _var, variation_pcap_service = (
                        self._prepare_oracle_test_var_results(
                            pcap_file=pcap_path,
                            ssl_keys_file_path=pcap_ssl_keys_file_path,
                            run_test=run_test,
                            variation=run_variation,
                        )
                    )
                    self.variations.append(_var)
                    variation_pcap_service.close_capture()
                else:
                    if _var_not_run:
                        self._make_variation_not_run(run_variation)

            # Firstly we need to check if there are any postamble
            for _postamble in run_test.postamble_list:
                _postamble_service = PrePostAmbleService(**_postamble.to_dict())
                _postamble_service.run_method(
                    {
                        "lab_config": self._lab_config.to_dict(),
                        "run_config": self._run_config.to_dict(),
                    }
                )

        print(f"📦 Total tests prepared prepared: {len(self.variations)}")

    def asses_var_results(self):
        for scenario in self.variations:
            print(f"Testing {scenario.name} variation...")
            for test in scenario.tests:
                test.prepare_intermediate_verdicts()
                scenario.add_intermediate_verdicts(test.get_intermediate_verdicts())
            scenario.calculate_scenario_verdict()

    def calculate_general_verdict(self):
        # Firstly we need to check if there are any FAILED
        for scenario in self.variations:
            if scenario.get_scenario_verdict().test_verdict == VerdictType.FAILED:
                self.general_verdict = VerdictType.FAILED
                return
            # Then we can check on other variants
            if scenario.get_scenario_verdict().test_verdict in [
                VerdictType.NOT_RUN,
                VerdictType.INC,
            ]:
                self.general_verdict = VerdictType.INC

        # if nothing is Failed or INC|NOT_RUN  => Passed
        if self.general_verdict is None:
            self.general_verdict = VerdictType.PASSED

    # def get_test_config(self) -> TestConfig:
    #     return self._test_config

    def get_run_config(self) -> RunConfig:
        return self._run_config

    def get_test_id(self) -> str:
        return self._test_id

    def get_io_mode(self) -> bool:
        return self._io_mode

    def get_general_verdict(self):
        if self.general_verdict is None:
            self.calculate_general_verdict()
        return self.general_verdict.value

    def get_test_descriptions(self) -> dict[str, TestDescription] | None:
        return self._test_descriptions
