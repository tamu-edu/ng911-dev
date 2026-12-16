import importlib
import inspect
from collections.abc import Callable
from pathlib import Path

CheckFunction = Callable[..., str]


class CheckRegistry:
    """
    Automatically discovers declarative validators.

    Only Python modules located under test_suite/checks/
    are eligible for discovery.

    Validators must be registered explicitly using
    @register_check("check_id") or its equivalent.

    No legacy test modules are imported directly.
    """

    _registered: dict[str, CheckFunction] = {}
    _initialized: bool = False

    @classmethod
    def _discover(cls) -> None:
        if cls._initialized:
            return

        checks_root = Path(__file__).resolve().parent
        discovered: dict[str, CheckFunction] = {}

        for file_path in sorted(checks_root.rglob("checks.py")):
            # Avoid importing unrelated modules without
            # registered declarative validators.
            source = file_path.read_text(encoding="utf-8")

            if "register_check(" not in source:
                continue

            relative = file_path.relative_to(checks_root)
            module_name = ".".join(("checks", *relative.with_suffix("").parts))

            module = importlib.import_module(module_name)

            for _, function in inspect.getmembers(
                module,
                inspect.isfunction,
            ):
                # Do not register functions imported from
                # another module.
                if function.__module__ != module.__name__:
                    continue

                check_ids = getattr(
                    function,
                    "__declarative_check_ids__",
                    (),
                )

                for check_id in check_ids:
                    if check_id in discovered or check_id in cls._registered:
                        raise ValueError(
                            f"Duplicate declarative check ID: " f"'{check_id}'"
                        )

                    discovered[check_id] = function

        cls._registered.update(discovered)
        cls._initialized = True

    @classmethod
    def get(cls, check_id: str) -> CheckFunction:
        cls._discover()

        validator = cls._registered.get(check_id)

        if validator is None:
            raise ValueError(f"Unknown declarative check '{check_id}'")

        return validator

    @classmethod
    def register(
        cls,
        check_id: str,
        validator: CheckFunction,
    ) -> None:
        """
        Explicit runtime registration for extensions/tests.

        Built-in checks should use automatic discovery.
        """
        cls._discover()

        if not isinstance(check_id, str) or not check_id.strip():
            raise ValueError("Check ID cannot be empty")

        if not callable(validator):
            raise TypeError("Validator must be callable")

        if check_id in cls._registered:
            raise ValueError(f"Check '{check_id}' is already registered")

        cls._registered[check_id] = validator

    @classmethod
    def list_available(cls) -> list[str]:
        cls._discover()
        return sorted(cls._registered)

    @classmethod
    def is_registered(cls, check_id: str) -> bool:
        cls._discover()
        return check_id in cls._registered
