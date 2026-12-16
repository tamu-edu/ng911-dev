import json

import yaml
import os
from pathlib import Path

from .types.test_description import TestDescription
from .types.variation_definition import VariationDefinition
from .config_enum import EntityFunction
from .extra_checks.engine import ExtraChecksEngine
from typing import Any, Tuple, List, Dict

from .schemas.config_schemas import (
    LAUNCH_CONFIG_SCHEMA,
    LAB_CONFIG_SCHEMA,
    LAB_INFO_SCHEMA,
    TEST_INFO_SCHEMA,
    TEST_CONFIG_SCHEMA,
    RUN_CONFIG_SCHEMA,
    FORWARD_CONDUIT_CONFIG_SCHEMA,
    TEST_DESCRIPTION_SCHEMA,
    VARIATION_DEFINITION_SCHEMA,
)
from .errors.wrong_configuration_error import WrongConfigurationError


class ConfigService:
    _test_config: Dict[str, Any] = {}
    _lab_config: Dict[str, Any] = {}
    _run_config: Dict[str, Any] = {}

    def __init__(self, base_config_file_path: str):
        base_config = self.__load_config_file(base_config_file_path)
        self._test_config = self.__load_config_file(base_config["test_config"])
        self._lab_config = self.__load_config_file(base_config["lab_config"])
        if "run_config" in base_config.keys():
            self._run_config = self.__load_config_file(base_config["run_config"])
        else:
            raise WrongConfigurationError(
                "Run_config is missing. "
                "Be sure to provide in base_config file once generated"
            )

    @classmethod
    def parse_config_file(cls, path: str) -> dict:
        return cls.__load_config_file(path)

    @classmethod
    def validate_launch_config(
        cls, config_file_path: str, output_file: str | None = None
    ) -> bool:
        launch_config = cls.__load_config_file(config_file_path)
        status, errors = cls.__validate_with_schema(
            data=launch_config, schema=LAUNCH_CONFIG_SCHEMA, parent_data=launch_config
        )
        if status:
            print("Launch Config file Validation Successful")
        else:
            print("Launch Config file Validation Failed")
            if output_file:
                with open(output_file, "w") as file:
                    file.write("\n".join(errors))
                print(f"Errors successfully written to {output_file}")
            else:
                for error in errors:
                    print(error)
        return status

    @classmethod
    def validate_forward_conduit_config(
        cls, config_file_path: str, output_file: str | None = None
    ) -> bool:
        forward_conduit_config = cls.__load_config_file(config_file_path)
        status, errors = cls.__validate_with_schema(
            data=forward_conduit_config,
            schema=FORWARD_CONDUIT_CONFIG_SCHEMA,
            parent_data=forward_conduit_config,
        )
        if status:
            print("Forward Conduits Configuration file Validation Successful")
        else:
            print("Forward Conduits Configuration file Validation Failed")
            if output_file:
                with open(output_file, "w") as file:
                    file.write("\n".join(errors))
                print(f"Errors successfully written to {output_file}")
            else:
                for error in errors:
                    print(error)
        return status

    @classmethod
    def validate_lab_info(
        cls, config_file_path: str, output_file: str | None = None
    ) -> bool:
        lab_info = cls.__load_config_file(config_file_path)
        status, errors = cls.__validate_with_schema(
            data=lab_info, schema=LAB_INFO_SCHEMA, parent_data=lab_info
        )
        if status:
            print("Lab Info file Validation Successful")
        else:
            print("Lab Info file Validation Failed")
            if output_file:
                with open(output_file, "w") as file:
                    file.write("\n".join(errors))
                print(f"Errors successfully written to {output_file}")
            else:
                for error in errors:
                    print(error)
        return status

    @classmethod
    def validate_lab_config(
        cls, config_file_path: str, output_file: str | None = None
    ) -> bool:
        lab_config = cls.__load_config_file(config_file_path)
        status, errors = cls.__validate_with_schema(
            data=lab_config, schema=LAB_CONFIG_SCHEMA, parent_data=lab_config
        )
        if status:
            print("Lab Config file Validation Successful")
        else:
            print("Lab Config file Validation Failed")
            if output_file:
                with open(output_file, "w") as file:
                    file.write("\n".join(errors))
                print(f"Errors successfully written to {output_file}")
            else:
                for error in errors:
                    print(error)
        return status

    @classmethod
    def validate_test_info(
        cls, config_file_path: str, output_file: str | None = None
    ) -> bool:
        test_info = cls.__load_config_file(config_file_path)
        status, errors = cls.__validate_with_schema(
            data=test_info, schema=TEST_INFO_SCHEMA, parent_data=test_info
        )
        if status:
            print("Test Info file Validation Successful")
        else:
            print("Test Info file Validation Failed")
            if output_file:
                with open(output_file, "w") as file:
                    file.write("\n".join(errors))
                print(f"Errors successfully written to {output_file}")
            else:
                for error in errors:
                    print(error)
        return status

    @classmethod
    def validate_test_config(
        cls, config_file_path: str, output_file: str | None = None
    ) -> bool:
        test_config = cls.__load_config_file(config_file_path)
        status, errors = cls.__validate_with_schema(
            data=test_config, schema=TEST_CONFIG_SCHEMA, parent_data=test_config
        )
        if status:
            print("Test Config file Validation Successful")
        else:
            print("Test Config file Validation Failed")
            if output_file:
                with open(output_file, "w") as file:
                    file.write("\n".join(errors))
                print(f"Errors successfully written to {output_file}")
            else:
                for error in errors:
                    print(error)
        return status

    @classmethod
    def validate_run_config(
        cls, config_file_path: str, output_file: str | None = None
    ) -> bool:
        run_config = cls.__load_config_file(config_file_path)
        status, errors = cls.__validate_with_schema(
            data=run_config, schema=RUN_CONFIG_SCHEMA, parent_data=run_config
        )
        if status:
            print("Run Config file Validation Successful")
        else:
            print("Run Config file Validation Failed")
            if output_file:
                with open(output_file, "w") as file:
                    file.write("\n".join(errors))
                print(f"Errors successfully written to {output_file}")
            else:
                for error in errors:
                    print(error)
        return status

    @classmethod
    def _if_required_has_exception(
        cls, field: str, data: dict, parent_data: dict | None
    ) -> bool:
        if data.get("action") == "manual" and field in [
            "type",
            "method",
        ]:  # add other NOT REQUIRED FOR MANUAL
            return True

        if parent_data:
            global_config = parent_data.get("global_config")
            if (
                isinstance(global_config, dict)
                and global_config.get("type") == "conformance"
                and field == "forward_conduit_config"
            ):
                return True

        if (
            parent_data
            and parent_data.get("function") != EntityFunction.FORWARD.value
            and field
            in [
                "ssh",
            ]
        ):
            return True

        return False

    @classmethod
    def __validate_with_schema(
        cls, data: dict, schema: dict, prefix="", parent_data: dict | None = None
    ) -> Tuple[bool, List[str]]:
        errors: List[Any] = []
        for field, rules in schema.items():
            field_name = f"{prefix}{field}"

            if rules.get("required") and field not in data:
                if not cls._if_required_has_exception(field, data, parent_data):
                    errors.append(f"Missing required field: {field_name}")
                    continue

            if field in data:
                expected_type = rules.get("type")
                if isinstance(expected_type, list):
                    if all(not isinstance(data[field], _eti) for _eti in expected_type):
                        allowed_types = ", ".join(t.__name__ for t in expected_type)
                        errors.append(
                            f"Incorrect type for field '{field_name}'. "
                            f"Allowed types: {allowed_types},"
                            f" got {type(data[field]).__name__}."
                        )
                else:
                    if not isinstance(data[field], expected_type):
                        errors.append(
                            f"Incorrect type for field '{field_name}'. Expected {expected_type.__name__},"
                            f" got {type(data[field]).__name__}."
                        )

                allowed_values = rules.get("allowed")
                if isinstance(data[field], list) and allowed_values:
                    invalid = [
                        item for item in data[field] if item not in allowed_values
                    ]
                    if invalid:
                        errors.append(
                            f"Invalid values [{invalid}], for field '{field_name}'. Allowed values: {allowed_values}."
                        )
                else:
                    if allowed_values and data[field] not in allowed_values:
                        errors.append(
                            f"Invalid value '{data[field]}' for field '{field_name}'. Allowed values: {allowed_values}."
                        )

                extra_checks = rules.get("extra_checks", [])

                for extra_check in extra_checks:
                    if not rules.get("required") and not data[field]:
                        continue

                    is_validated, error = ExtraChecksEngine.check(
                        check_name=extra_check,
                        field_name=field_name,
                        field_value=data[field],
                        data_dict=data,
                        parent_data_dict=parent_data,
                    )

                    if not is_validated:
                        errors.append(error)

                if expected_type is dict and "schema" in rules:
                    _, nested_errors = cls.__validate_with_schema(
                        data[field], rules["schema"], f"{field_name}.", data
                    )
                    errors.extend(nested_errors)

                elif expected_type is list and "schema" in rules:
                    for idx, item in enumerate(data[field]):
                        _, nested_errors = cls.__validate_with_schema(
                            item, rules["schema"], f"{field_name}[{idx}].", data
                        )
                        errors.extend(nested_errors)

        return len(errors) == 0, errors

    @classmethod
    def __load_config_file(cls, path: str) -> dict:
        if not os.path.exists(path):
            raise FileNotFoundError(f"Configuration file not found: {path}")

        with open(path, "r") as f:
            content = f.read().strip()
            if not content:
                raise ValueError(f"Error parsing '{path}': file is empty")
            config_data = None
            errors: List[Any] = []
            try:
                config_data = yaml.safe_load(content)
            except yaml.YAMLError as e:
                errors.append(f"❌ YAML parsing error: {e}")
            if not config_data:
                try:
                    config_data = json.loads(content)
                except json.JSONDecodeError as e:
                    errors.append(f"❌ JSON parsing error: {e}")
            if not config_data:
                raise ValueError(
                    f"Error parsing file '{path}':\n"
                    + "\n".join(str(e) for e in errors)
                )
            return config_data

    def get_test_config(self) -> dict:
        return self._test_config

    def get_lab_config(self) -> dict:
        return self._lab_config

    def get_run_config(self) -> dict:
        return self._run_config

    # ========================================================
    # Declarative Configuration
    # ========================================================

    @classmethod
    def __reject_unknown_fields(
        cls,
        data: dict,
        schema: dict,
        context: str,
        allow_legacy_params: bool = False,
    ) -> None:
        """
        Reject unknown declarative fields.

        Legacy execution params remain extensible and retain
        their existing schema-validation behavior.
        """

        if not isinstance(data, dict):
            return

        unknown = set(data) - set(schema)

        if unknown:
            raise ValueError(f"{context}: unknown fields {sorted(unknown)}")

        for field, value in data.items():
            if allow_legacy_params and field == "params":
                continue

            nested_schema = schema[field].get("schema")

            if nested_schema is None:
                continue

            if isinstance(value, dict):
                cls.__reject_unknown_fields(
                    value,
                    nested_schema,
                    f"{context}.{field}",
                    allow_legacy_params,
                )

            elif isinstance(value, list):
                for index, item in enumerate(value):
                    if isinstance(item, dict):
                        cls.__reject_unknown_fields(
                            item,
                            nested_schema,
                            f"{context}.{field}[{index}]",
                            allow_legacy_params,
                        )

    @classmethod
    def __validate_declarative_schema(
        cls,
        data: dict,
        schema: dict,
        context: str,
        allow_legacy_params: bool = False,
    ) -> None:
        """
        Validate a declarative configuration using the
        existing schema validator.

        Unknown declarative fields are rejected explicitly.
        """

        if not isinstance(data, dict):
            raise ValueError(f"{context} must contain a YAML mapping.")

        cls.__reject_unknown_fields(
            data,
            schema,
            context,
            allow_legacy_params,
        )

        try:
            valid, errors = cls.__validate_with_schema(
                data=data,
                schema=schema,
                parent_data=data,
            )

        except (TypeError, AttributeError) as exc:
            raise ValueError(
                f"{context}: malformed configuration structure: {exc}"
            ) from exc

        if not valid:
            raise ValueError(f"{context} validation failed:\n" + "\n".join(errors))

    @classmethod
    def load_test_description(
        cls,
        td_path: str,
        project_root: str = ".",
    ) -> tuple[TestDescription, dict[str, VariationDefinition]]:
        """
        Load a declarative test description and its variations.

        All relative paths are resolved against project_root.

        This method does not activate declarative execution.
        """

        root = Path(project_root).resolve()

        # ----------------------------------------------------
        # Load Test Description
        # ----------------------------------------------------

        td_file = Path(td_path)

        if not td_file.is_absolute():
            td_file = root / td_file

        td_file = td_file.resolve()

        if not td_file.is_relative_to(root):
            raise ValueError(f"Test description is outside project root: " f"{td_path}")

        raw_td = cls.parse_config_file(str(td_file))

        cls.__validate_declarative_schema(
            data=raw_td,
            schema=TEST_DESCRIPTION_SCHEMA,
            context=str(td_file),
        )

        td = TestDescription.from_dict(raw_td)
        td.validate()

        # ----------------------------------------------------
        # Validate Check Registry references
        # ----------------------------------------------------

        from checks.check_registry import CheckRegistry

        for requirement in td.requirements:
            checks = list(requirement.checks)

            for configuration in requirement.variation_specific_checks:
                checks.extend(configuration.include)

            for check in checks:
                try:
                    CheckRegistry.get(check.check)

                except ValueError as exc:
                    raise ValueError(
                        f"Unknown check '{check.check}' "
                        f"in {td.test_id}/{requirement.name}/{check.name}"
                    ) from exc

        # ----------------------------------------------------
        # Resolve Variation Definitions
        # ----------------------------------------------------

        variations: dict[str, VariationDefinition] = {}

        for reference in td.variations:
            variation_file = (root / reference.ref).resolve()

            if not variation_file.is_relative_to(root):
                raise ValueError(
                    f"Variation reference is outside project root: " f"{reference.ref}"
                )

            raw_variation = cls.parse_config_file(str(variation_file))

            cls.__validate_declarative_schema(
                data=raw_variation,
                schema=VARIATION_DEFINITION_SCHEMA,
                context=str(variation_file),
                allow_legacy_params=True,
            )

            variation = VariationDefinition.from_dict(raw_variation)

            variation.validate()

            if variation.name != reference.name:
                raise ValueError(
                    f"Variation name mismatch in "
                    f"'{reference.ref}': "
                    f"expected '{reference.name}', "
                    f"got '{variation.name}'."
                )

            variations[reference.name] = variation

        return td, variations

    @classmethod
    def validate_test_description(
        cls,
        td_path: str,
        project_root: str = ".",
        output_file: str | None = None,
    ) -> bool:
        """
        Validate a declarative test description and all
        referenced variation definitions.

        Returns True if valid, False otherwise.
        """

        try:
            cls.load_test_description(
                td_path=td_path,
                project_root=project_root,
            )

        except (ValueError, TypeError, KeyError, OSError) as exc:
            message = f"Test Description Validation Failed:\n{exc}"

            if output_file:
                Path(output_file).write_text(
                    message,
                    encoding="utf-8",
                )
            else:
                print(message)

            return False

        print("Test Description and Variations " "Validation Successful")

        return True
