"""Deterministic clinical calculators. The model picks one; it never does the math."""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, cast

from pydantic import BaseModel

from mcp_server.calculators.bmi import BmiInputs, bmi
from mcp_server.calculators.cha2ds2_vasc import Cha2ds2VascInputs, cha2ds2_vasc
from mcp_server.calculators.egfr import EgfrInputs, egfr
from mcp_server.calculators.has_bled import HasBledInputs, has_bled


@dataclass(frozen=True)
class Calculator:
    inputs: type[BaseModel]
    run: Callable[[Any], dict[str, object]]


CALCULATORS: dict[str, Calculator] = {
    "egfr_ckd_epi_2021": Calculator(EgfrInputs, egfr),
    "cha2ds2_vasc": Calculator(Cha2ds2VascInputs, cha2ds2_vasc),
    "has_bled": Calculator(HasBledInputs, has_bled),
    "bmi": Calculator(BmiInputs, bmi),
}


def calculate(name: str, inputs: dict[str, Any]) -> dict[str, object]:
    """Validate inputs for the named calculator and run it."""
    calculator = CALCULATORS.get(name)
    if calculator is None:
        raise ValueError(f"unknown calculator {name!r}; choose from {sorted(CALCULATORS)}")
    validated = calculator.inputs.model_validate(unwrapped(inputs))
    return {"calculator": name, **calculator.run(validated)}


def unwrapped(inputs: dict[str, Any]) -> dict[str, Any]:
    """Models sometimes copy the schema keyword and send {"additionalProperties": {...}}."""
    inner = inputs.get("additionalProperties")
    if len(inputs) == 1 and isinstance(inner, dict):
        return cast(dict[str, Any], inner)
    return inputs


def input_fields() -> dict[str, list[str]]:
    """Each calculator's input field names, for the tool description."""
    return {name: list(calc.inputs.model_fields) for name, calc in CALCULATORS.items()}
