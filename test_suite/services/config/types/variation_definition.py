import copy

from dataclasses import dataclass, asdict
from typing import Any

from .config import Config
from .test_config import VarInterfaces


@dataclass
class VariationDefinition(Config):
    name: str
    description: str
    interfaces: list[VarInterfaces]
    params: dict[str, Any]

    @classmethod
    def from_dict(cls, data: dict) -> "VariationDefinition":
        return cls(
            name=data["name"],
            description=data["description"],
            interfaces=[
                VarInterfaces(
                    name=interface["name"],
                    port_names=interface["port_names"],
                )
                for interface in data["interfaces"]
            ],
            params=copy.deepcopy(data["params"]),
        )

    def to_dict(self) -> dict:
        return asdict(self)

    def validate(self) -> bool:
        errors: list[str] = []

        if not self.name.strip():
            errors.append("Variation name cannot be empty.")

        if not self.description.strip():
            errors.append("Variation description cannot be empty.")

        interface_names = [interface.name for interface in self.interfaces]

        if len(interface_names) != len(set(interface_names)):
            errors.append(
                f"Duplicate interface definitions in variation '{self.name}'."
            )

        if not isinstance(self.params, dict):
            errors.append("Variation params must be a dictionary.")

        elif not isinstance(self.params.get("messages"), list):
            errors.append("Variation params.messages must be a list.")

        if errors:
            raise ValueError("Invalid VariationDefinition:\n" + "\n".join(errors))

        self._is_validated = True
        return True
