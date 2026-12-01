"""Register trusted Python functions that propose an alternative Gauge literal."""

import re
from collections.abc import Callable
from dataclasses import dataclass

from .probe import HTTP_REPLACE
from .testware import Operator, Target, UnsupportedTestware


@dataclass(frozen=True)
class ArgumentOperator:
    id: str
    version: int
    replace: Callable[[str], str]

    def __post_init__(self) -> None:
        if (
            not isinstance(self.id, str)
            or re.fullmatch(r"[a-z][a-z0-9_]*(?:\.[a-z][a-z0-9_]*){1,4}", self.id)
            is None
            or len(self.id) > 80
            or self.id in {*Operator, HTTP_REPLACE}
            or type(self.version) is not int
            or not 1 <= self.version <= 65_535
            or not callable(self.replace)
        ):
            raise ValueError("Invalid extension operator contract")


class OperatorRegistry:
    def __init__(self) -> None:
        self._operators: dict[str, ArgumentOperator] = {}

    def register(self, operator: ArgumentOperator) -> None:
        if not isinstance(operator, ArgumentOperator) or operator.id in self._operators:
            raise ValueError("Invalid or duplicate extension operator")
        self._operators[operator.id] = operator

    def versions(self) -> dict[str, int]:
        return {
            key: operator.version for key, operator in sorted(self._operators.items())
        }

    def gauge_target(
        self, operator: str, member: str, scenario: str, step: str
    ) -> Target:
        implementation = self._operators.get(operator)
        if implementation is None:
            raise ValueError("Unknown operator")
        literals = re.findall(r'"([^"\r\n]+)"', step)
        if len(literals) != 1:
            raise UnsupportedTestware("The extension requires one literal argument")
        (original,) = literals
        proposed = implementation.replace(original)
        if not isinstance(proposed, str) or not 1 <= len(proposed) <= 120:
            raise UnsupportedTestware("The extension returned an invalid alternative")
        return Target(Operator.GAUGE_ARGUMENT, member, scenario, step, proposed)
