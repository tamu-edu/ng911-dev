import copy
import json
from datetime import datetime
from pathlib import Path
from typing import Optional, List, Any
from dataclasses import asdict

import yaml

from test_suite.services.config.config_enum import ScenarioMode, FilterMessageType
from test_suite.services.config.config_service import ConfigService
from test_suite.services.config.errors.run_config_generation_error import (
    RunConfigGenerationError,
)
from test_suite.services.config.types.lab_info import LabInfo
from test_suite.services.config.types.run_config import (
    RunConfig,
    GlobalConfig,
    IdSummary,
    LabSummary,
    IUTSummary,
    TestEnvSummary,
    RunTest,
    RunRequirement,
    RunVariation,
    MessageFilter,
    Comment,
)
from test_suite.services.config.types.launch_config import LaunchConfig, LaunchTest
from test_suite.services.config.types.lab_config import LabConfig
from test_suite.services.config.types.test_config import TestConfig
from test_suite.services.config.types.test_info import TestInfo

from test_suite.services.config.schemas.requirements_schema import REQUIREMENTS_SCHEMA
from test_suite.services.stub_server.enums import StubServerRole, StubServerProtocol

TEST_CONF_FOLDER = "test_configs"


class QuotedStringDumper(yaml.SafeDumper):
    pass


def represent_str(self, data):
    return self.represent_scalar("tag:yaml.org,2002:str", data, style='"')


def represent_none(self, data):
    return self.represent_scalar("tag:yaml.org,2002:null", "")


class RunConfigService:
    run_config: RunConfig
    _run_config_filename: Optional[str]

    def __init__(self, run_config: RunConfig, run_config_filename: str | None = None):
        self.run_config = run_config
        self._run_config_filename = run_config_filename

    @classmethod
    def from_dict(cls, config_dict: dict) -> "RunConfigService":
        """Create a RunConfigService instance from a dictionary."""
        return cls(run_config=RunConfig.from_dict(config_dict))

    @classmethod
    def from_launch_config(
        cls, launch_config: LaunchConfig, test: LaunchTest, lab_config: LabConfig
    ) -> "RunConfigService":
        """Create a RunConfigService instance from provided launch_config."""

        print(
            f"Validating and parsing LAB INFO -> {launch_config.global_config.lab_info}"
        )
        if not ConfigService.validate_lab_info(launch_config.global_config.lab_info):
            print("❌ LAB INFO parsing failed.")
            raise RunConfigGenerationError(
                "Impossible to generate run_config due to LAB INFO errors"
            )
        print("✅ LAB INFO successfully parsed.")
        lab_info = LabInfo.from_dict(
            ConfigService.parse_config_file(launch_config.global_config.lab_info)
        )

        print(f"Parsing Test Info -> {TEST_CONF_FOLDER}/test__info.yaml")
        if not ConfigService.validate_test_info(f"{TEST_CONF_FOLDER}/test__info.yaml"):
            print("❌ TEST INFO parsing failed.")
            raise RunConfigGenerationError(
                "Impossible to generate run_config due to TEST INFO errors"
            )
        print("✅ TEST INFO successfully parsed.")
        test_info = TestInfo.from_dict(
            ConfigService.parse_config_file(f"{TEST_CONF_FOLDER}/test__info.yaml")
        )

        run_config_filename = f"run_config_{test.iut.name.lower()}_{datetime.now().strftime('%d_%B_%Y_%H:%M:%S')}"
        run_config = cls._generate_conformance_run_config(
            launch_config=launch_config,
            test_info=test_info,
            lab_config=lab_config,
            lab_info=lab_info,
            test=test,
        )
        return cls(run_config=run_config, run_config_filename=run_config_filename)

    @staticmethod
    def extract_rq_test_id(rq_schema_key: str, test_ids_list: list) -> list:
        # TODO use this till each element in RQ schema would not have test_id
        _ti_dict = REQUIREMENTS_SCHEMA.get(rq_schema_key)
        if _ti_dict:
            _tid = _ti_dict.get("test_id")
            if _tid and _tid not in test_ids_list:
                test_ids_list.append(_tid)
        else:
            print(
                f"ℹ️ {rq_schema_key} cannot be tested yet "
                f"as we do not have implemented the tests for it."
            )
        return test_ids_list

    # TODO delete as may become deprecated
    @staticmethod
    def __get_stimulus_src_interface_name(entities, params: dict) -> str:
        send_if_names = {
            msg.get("if_name")
            for msg in params.get("messages", [])
            if msg.get("action") == "send" and msg.get("if_name")
        }

        if not send_if_names:
            return ""

        for from_entity in entities:
            if StubServerRole.SENDER in from_entity.role:
                for to_entity in entities:
                    if StubServerRole.IUT in to_entity.role:
                        _if_name = f"IF_{from_entity.name}_{to_entity.name}"
                        if _if_name in send_if_names:
                            return _if_name
        return ""

    # TODO delete as may become deprecated
    @staticmethod
    def __get_output_src_interface_name(entities, params: dict) -> str:
        receive_if_names = {
            msg.get("if_name")
            for msg in params.get("messages", [])
            if msg.get("action") == "receive" and msg.get("if_name")
        }

        if not receive_if_names:
            return ""

        for to_entity in entities:
            if StubServerRole.RECEIVER in to_entity.role:
                for from_entity in entities:
                    if StubServerRole.IUT in from_entity.role:
                        # _if_name is the DEST interface (RECEIVER ← IUT)
                        _if_name = f"IF_{to_entity.name}_{from_entity.name}"
                        if _if_name in receive_if_names:
                            # we return the SRC interface (IUT → RECEIVER)
                            return f"IF_{from_entity.name}_{to_entity.name}"
        return ""

    # TODO delete as may become deprecated
    @staticmethod
    def __get_dst_interface_name(src_interface_name: str) -> str:
        if_name_splited = src_interface_name.split("_")
        return f"IF_{if_name_splited[2]}_{if_name_splited[1]}"

    # TODO delete as may become deprecated
    @classmethod
    def get_message_filtering_options(
        cls, message_type: FilterMessageType | str, params: dict, lab_config: LabConfig
    ) -> MessageFilter:
        entities = lab_config.entities
        src_if, dst_if = "", ""

        _kwargs = {}

        if message_type == FilterMessageType.STIMULUS.value:
            src_if = cls.__get_stimulus_src_interface_name(entities, params)
            dst_if = cls.__get_dst_interface_name(src_if)
            for message in params["messages"]:
                if message["action"] == "send":
                    if message["type"] == StubServerProtocol.SIP.value:
                        _kwargs["sip_method"] = message.get("method") or ""
                    if (
                        message["type"] == StubServerProtocol.HTTP.value
                        or message["type"] == StubServerProtocol.HTTPS.value
                    ):
                        _kwargs["http_request_method"] = message.get("method") or ""
                        _kwargs["response_status_code"] = (
                            message.get("response_code") or ""
                        )
                    _kwargs["header_contains"] = message.get("header_contains") or ""
                    _kwargs["body_contains"] = message.get("body_contains") or ""

        elif message_type == FilterMessageType.OUTPUT.value:
            src_if = cls.__get_output_src_interface_name(entities, params)
            dst_if = cls.__get_dst_interface_name(src_if)
            for message in params["messages"]:
                if message["action"] == "receive":
                    if message["type"] == StubServerProtocol.SIP.value:
                        _kwargs["sip_method"] = message.get("method") or ""
                    if (
                        message["type"] == StubServerProtocol.HTTP.value
                        or message["type"] == StubServerProtocol.HTTPS.value
                    ):
                        _kwargs["http_request_method"] = message.get("method") or ""
                        _kwargs["response_status_code"] = (
                            message.get("response_code") or ""
                        )
                    _kwargs["header_contains"] = message.get("header_contains") or ""
                    _kwargs["body_contains"] = message.get("body_contains") or ""

        message_filtering_options = MessageFilter(
            message_type=message_type,
            src_interface=src_if,
            dst_interface=dst_if,
            **_kwargs,
        )

        return message_filtering_options

    # TODO delete as may become deprecated
    @classmethod
    def get_filtering_options(cls, params: dict, lab_config: LabConfig):

        filter_options: List[Any] = []

        for message in params["messages"]:
            if message["action"] == "send":
                filter_options.append(
                    cls.get_message_filtering_options(
                        FilterMessageType.STIMULUS.value, params, lab_config
                    ),
                )
        for message in params["messages"]:
            if message["action"] == "receive":
                filter_options.append(
                    cls.get_message_filtering_options(
                        FilterMessageType.OUTPUT.value, params, lab_config
                    )
                )

        return filter_options

    @classmethod
    def __get_var_list_for_rq(cls, rq_vars: list, test_vars: list) -> list:
        var_list: List[Any] = []
        is_all = False
        if "all" in rq_vars:
            is_all = True
        for _var in test_vars:
            if _var.name in rq_vars or is_all:
                var_list.append(_var.name)
        return var_list

    @classmethod
    def _build_declarative_run_entries(
        cls,
        test: LaunchTest,
    ) -> tuple[list[RunRequirement], list[RunVariation]]:
        """
        Build runtime requirements and variations from declarative
        test descriptions.

        Does not execute tests or perform assessment.
        """

        # ----------------------------------------------------
        # Resolve requested requirements and their Test IDs
        # ----------------------------------------------------

        selected_tests: dict[str, list[str]] = {}

        for requested in test.requirements:
            parts = requested.split("_", 2)

            if len(parts) != 3 or parts[0] != "RQ":
                raise RunConfigGenerationError(
                    f"Invalid requirement identifier: {requested}"
                )

            _, rq_type, rq_number = parts

            if rq_type != test.iut.type and not (
                test.iut.type == "BRIDGE" and rq_type == "BRG"
            ):
                raise RunConfigGenerationError(
                    f"Unexpected requirement '{requested}' "
                    f"for IUT type '{test.iut.type}'."
                )

            if rq_number == "*":
                prefix = f"RQ_{rq_type}_"

                requirement_names = [
                    name for name in REQUIREMENTS_SCHEMA if name.startswith(prefix)
                ]

                if not requirement_names:
                    raise RunConfigGenerationError(
                        f"No requirements found for {requested}"
                    )

            else:
                requirement_names = [requested]

            for rq_name in requirement_names:
                rq_schema = REQUIREMENTS_SCHEMA.get(rq_name)

                if not rq_schema:
                    raise RunConfigGenerationError(f"Unknown requirement: {rq_name}")

                test_id = rq_schema.get("test_id")

                if not isinstance(test_id, str) or not test_id:
                    raise RunConfigGenerationError(
                        f"Requirement '{rq_name}' " "does not have a Test ID."
                    )

                selected_tests.setdefault(test_id, [])

                if rq_name not in selected_tests[test_id]:
                    selected_tests[test_id].append(rq_name)

        if not selected_tests:
            raise RunConfigGenerationError(
                "No requirements selected for declarative execution."
            )

        # ----------------------------------------------------
        # Compile Test Descriptions
        # ----------------------------------------------------

        run_requirements: list[RunRequirement] = []
        run_variations: list[RunVariation] = []

        used_variation_names: set[str] = set()

        for test_id, selected_rqs in selected_tests.items():
            td_path = (
                Path("test_descriptions")
                / test_id.split("_", 1)[0]
                / f"TD_{test_id}.yaml"
            )

            print(f"Loading declarative Test Description -> {td_path}")

            try:
                td, definitions = ConfigService.load_test_description(
                    td_path=str(td_path),
                    project_root=".",
                )

            except (ValueError, TypeError, KeyError, OSError) as exc:
                raise RunConfigGenerationError(
                    f"Cannot load declarative Test Description " f"'{td_path}': {exc}"
                ) from exc

            if td.test_id != test_id:
                raise RunConfigGenerationError(
                    f"Test ID mismatch: expected '{test_id}', " f"got '{td.test_id}'."
                )

            requirements_by_name = {
                requirement.name: requirement for requirement in td.requirements
            }

            selected_variation_names: set[str] = set()

            # ------------------------------------------------
            # Select requirements and applicable variations
            # ------------------------------------------------

            for rq_name in selected_rqs:
                requirement = requirements_by_name.get(rq_name)

                if requirement is None:
                    raise RunConfigGenerationError(
                        f"Requirement '{rq_name}' is not defined " f"in '{td_path}'."
                    )

                # Declarative convention:
                # [] means all variations.

                applicable_variations = (
                    requirement.variations
                    if requirement.variations
                    else [reference.name for reference in td.variations]
                )

                run_requirements.append(
                    RunRequirement(
                        name=requirement.name,
                        variations=copy.deepcopy(applicable_variations),
                    )
                )

                selected_variation_names.update(applicable_variations)

            # ------------------------------------------------
            # Build executable variations
            # ------------------------------------------------

            for reference in td.variations:
                if reference.name not in selected_variation_names:
                    continue

                if reference.name in used_variation_names:
                    raise RunConfigGenerationError(
                        f"Duplicate runtime variation: " f"'{reference.name}'."
                    )

                definition = definitions[reference.name]

                # Evidence IDs remain in TD.yaml.
                # Runtime MessageFilter uses the existing contract.

                filtering_options = []

                for evidence in reference.filtering_options:
                    filter_data = asdict(evidence)

                    # Declarative evidence metadata remains in TestDescription.
                    filter_data.pop("id")
                    filter_data.pop("predicates", None)
                    filter_data.pop("collection_mode", None)

                    filtering_options.append(MessageFilter(**filter_data))

                run_variations.append(
                    RunVariation(
                        name=definition.name,
                        mode=ScenarioMode.CAPTURE.value,
                        description=definition.description,
                        interfaces=copy.deepcopy(definition.interfaces),
                        params=copy.deepcopy(definition.params),
                        filtering_options=filtering_options,
                    )
                )

                used_variation_names.add(reference.name)

        if not run_variations:
            raise RunConfigGenerationError("No executable variations selected.")

        return run_requirements, run_variations

    @classmethod
    def _generate_conformance_run_config(
        cls,
        launch_config: LaunchConfig,
        test: LaunchTest,
        test_info: TestInfo,
        lab_info: LabInfo,
        lab_config: LabConfig,
    ) -> RunConfig:
        global_config = GlobalConfig(
            type=launch_config.global_config.type,
            report_files=copy.deepcopy(launch_config.global_config.report_files),
            log=copy.deepcopy(launch_config.global_config.log),
            comments=[
                Comment(author=_comment.author, comment=_comment.comment)
                for _comment in launch_config.global_config.comments
            ],
            id_summary=IdSummary(
                lab=LabSummary(
                    name=lab_info.name,
                    accred_status=lab_info.accred_status,
                    accred_ref=lab_info.accred_ref,
                    accred_auth=lab_info.accred_auth,
                    addr_line_1=lab_info.addr_line_1,
                    addr_line_2=lab_info.addr_line_2,
                    city=lab_info.city,
                    state=lab_info.state,
                    country=lab_info.country,
                    zip=lab_info.zip,
                    url=lab_info.url,
                    eng_name=launch_config.global_config.id_summary.eng_name,
                ),
                supplier=copy.deepcopy(launch_config.global_config.id_summary.supplier),
                iut=IUTSummary(
                    type=test.iut.type,
                    name=test.iut.name,
                    version=test.iut.version,
                    # test_period=test.iut.test_period,
                    date_of_receipt=test.iut.date_of_receipt,
                    location=test.iut.location,
                    cs_id=test.iut.cs_id,
                    cs_static_conform=test.iut.cs_static_conform,
                ),
                test_env=TestEnvSummary(
                    ixit_id=launch_config.global_config.id_summary.test_env.ixit_id,
                    test_method=launch_config.global_config.id_summary.test_env.test_method,
                    spec_name=test_info.spec_name,
                    spec_version=test_info.spec_version,
                    test_period_start=launch_config.global_config.id_summary.test_env.test_period_start,
                    test_period_end=launch_config.global_config.id_summary.test_env.test_period_end,
                    log_ref=launch_config.global_config.id_summary.test_env.log_ref
                    or "",
                    log_ret_date=launch_config.global_config.id_summary.test_env.log_ret_date
                    or "",
                ),
            ),
        )

        # ----------------------------------------------------
        # Select configuration source
        # ----------------------------------------------------
        if test.definition_mode:
            run_requirements, run_variations = cls._build_declarative_run_entries(test)

            return RunConfig(
                output_folder=launch_config.output_folder,
                global_config=global_config,
                tests=[
                    RunTest(
                        name=f"{test.iut.type}_{test.iut.cs_id}",
                        requirements=run_requirements,
                        variations=run_variations,
                        preamble_list=[],
                        postamble_list=[],
                    )
                ],
            )

        # Legacy configuration generation continues unchanged.

        test_ids_list: List[Any] = []
        rq_type_all_list: List[Any] = []
        test_configs: List[Any] = []

        for rq in test.requirements:
            _rq, _type, _num = rq.split("_")
            if test.iut.type != _type and not (
                test.iut.type == "BRIDGE" and _type == "BRG"
            ):
                raise RunConfigGenerationError(
                    f"Unexpected RQ - {rq} for the test of {test.iut.type}"
                )

            if _num == "*":
                rq_type_all_list.append(f"{_rq}_{_type}")
                for rq_schema_key in REQUIREMENTS_SCHEMA.keys():
                    if f"{_rq}_{_type}" in rq_schema_key:
                        test_ids_list = cls.extract_rq_test_id(
                            rq_schema_key, test_ids_list
                        )

            else:
                test_ids_list = cls.extract_rq_test_id(rq, test_ids_list)

        for test_id in test_ids_list:
            test_config_path = f"{TEST_CONF_FOLDER}/test_config_{test_id.lower()}.yaml"
            print(f"Validating and parsing TEST CONFIG -> {test_config_path}")
            if not ConfigService.validate_test_config(test_config_path):
                print("❌ TEST CONFIG parsing failed.")
                raise RunConfigGenerationError(
                    "Impossible to generate run_config due to TEST CONFIG errors"
                )
            print("✅ TEST CONFIG successfully parsed.")
            test_config = TestConfig.from_dict(
                ConfigService.parse_config_file(test_config_path)
            )
            test_configs.append(test_config)

        run_requirements = []
        run_variations = []
        preamble_list: List[Any] = []
        postamble_list: List[Any] = []

        for test_config in test_configs:
            for _test in test_config.conformance.tests:
                _var_name_list: List[Any] = []
                for _requirement in _test.requirements:
                    if _requirement.name in test.requirements or (
                        rq_type in _requirement.name for rq_type in rq_type_all_list
                    ):
                        run_requirements.append(
                            RunRequirement(
                                name=_requirement.name,
                                variations=cls.__get_var_list_for_rq(
                                    _requirement.variations, _test.variations
                                ),
                            )
                        )
                        for _v in _requirement.variations:
                            if _v not in _var_name_list:
                                _var_name_list.append(_v.lower())
                for _variation in _test.variations:
                    if (
                        _variation.name.lower() in _var_name_list
                        or "all" in _var_name_list
                    ):
                        run_variations.append(
                            RunVariation(
                                name=_variation.name,
                                mode=ScenarioMode.CAPTURE.value,
                                description=_variation.description,
                                interfaces=_variation.interfaces,
                                params=copy.deepcopy(_variation.params),
                                filtering_options=(
                                    [
                                        MessageFilter(**f) if isinstance(f, dict) else f
                                        for f in _variation.filtering_options
                                    ]
                                    if _variation.filtering_options
                                    else cls.get_filtering_options(
                                        _variation.params, lab_config
                                    )
                                ),
                            )
                        )
                for _preamble in _test.preamble_list:
                    preamble_list.append(_preamble)
                for _postamble in _test.postamble_list:
                    postamble_list.append(_postamble)

        return RunConfig(
            output_folder=launch_config.output_folder,
            global_config=global_config,
            tests=[
                RunTest(
                    name=f"{test.iut.type}_{test.iut.cs_id}",
                    requirements=run_requirements,
                    variations=run_variations,
                    preamble_list=preamble_list,
                    postamble_list=postamble_list,
                )
            ],
        )

    def get_run_config(self) -> RunConfig:
        return self.run_config

    def generate_run_config_file(self, file_format: str, path: str) -> None:
        rc_data = self.run_config.to_dict()

        with open(path, "w") as file:
            if file_format == "yaml":
                QuotedStringDumper.add_representer(str, represent_str)
                QuotedStringDumper.add_representer(type(None), represent_none)
                yaml.dump(
                    rc_data,
                    file,
                    Dumper=QuotedStringDumper,
                    sort_keys=False,
                    default_flow_style=False,
                )
            elif file_format == "json":
                json.dump(rc_data, file, indent=4)
            else:
                raise ValueError("Unsupported file format. Use 'yaml' or 'json'.")

    def get_required_interfaces(self) -> set:
        result_list = set()
        for test in self.run_config.tests:
            for variation in test.variations:
                for interface in variation.interfaces:
                    result_list.add(interface.name)
        return result_list

    def verify_interface_data_presence(self, lab_config_if_list):
        required_interfaces_from_tests = self.get_required_interfaces()
        if len(required_interfaces_from_tests) < 1:
            return False, "No IUT interfaces has been found in the run_config."
        for interface in required_interfaces_from_tests:
            lab_config_if_data = lab_config_if_list.get(interface, None)
            if not lab_config_if_data:
                return (
                    False,
                    f"There is no {interface} data specified in the lab_config.",
                )
            if not any(
                [
                    lab_config_if_data.get("fqdn", None),
                    lab_config_if_data.get("ip", None),
                ]
            ):
                return (
                    False,
                    f"Both 'fqdn' and 'ip' cannot be empty in the lab_config for {interface} interface.",
                )
        return True, ""
