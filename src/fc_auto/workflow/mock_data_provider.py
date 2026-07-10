from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass, field
from typing import Any

from fc_auto.domain.errors import MockScenarioError


@dataclass(frozen=True, slots=True)
class FakeWorkflowScenario:
    name: str
    workflow_type: str
    base_price_text: str
    current_price_texts: tuple[str, ...]
    price_input_text: str
    order_row_price_text: str
    order_row_quantity: int
    max_attempts: int = 5
    favorite_row: int = 2
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        object.__setattr__(self, "name", _required(self.name, "name"))
        object.__setattr__(self, "workflow_type", _workflow_type(self.workflow_type))
        object.__setattr__(self, "base_price_text", _required(self.base_price_text, "base_price_text"))
        object.__setattr__(self, "current_price_texts", _texts(self.current_price_texts, "current_price_texts"))
        object.__setattr__(self, "price_input_text", _required(self.price_input_text, "price_input_text"))
        object.__setattr__(self, "order_row_price_text", _required(self.order_row_price_text, "order_row_price_text"))
        if not isinstance(self.order_row_quantity, int) or isinstance(self.order_row_quantity, bool):
            raise MockScenarioError("Order row quantity must be an integer.")
        if self.order_row_quantity < 0:
            raise MockScenarioError("Order row quantity must be non-negative.")
        if not isinstance(self.max_attempts, int) or isinstance(self.max_attempts, bool) or self.max_attempts < 1:
            raise MockScenarioError("Scenario max_attempts must be a positive integer.")
        if not isinstance(self.favorite_row, int) or isinstance(self.favorite_row, bool) or self.favorite_row < 1:
            raise MockScenarioError("Scenario favorite_row must be a positive integer.")
        object.__setattr__(self, "metadata", deepcopy(self.metadata))

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "workflow_type": self.workflow_type,
            "base_price_text": self.base_price_text,
            "current_price_texts": list(self.current_price_texts),
            "price_input_text": self.price_input_text,
            "order_row_price_text": self.order_row_price_text,
            "order_row_quantity": self.order_row_quantity,
            "max_attempts": self.max_attempts,
            "favorite_row": self.favorite_row,
            "metadata": deepcopy(self.metadata),
        }


@dataclass(slots=True)
class FakeOcrDataScenarioProvider:
    scenario: FakeWorkflowScenario
    current_read_index: int = 0

    def read_base_price_text(self) -> str:
        return self.scenario.base_price_text

    def read_current_price_text(self) -> str:
        if self.current_read_index >= len(self.scenario.current_price_texts):
            raise MockScenarioError("No more fake current price reads are available.")
        value = self.scenario.current_price_texts[self.current_read_index]
        self.current_read_index += 1
        return value

    def read_price_input_text(self) -> str:
        return self.scenario.price_input_text

    def read_order_row_price_text(self) -> str:
        return self.scenario.order_row_price_text

    def read_order_row_quantity(self) -> int:
        return self.scenario.order_row_quantity

    def remaining_current_reads(self) -> int:
        return len(self.scenario.current_price_texts) - self.current_read_index


def buy_success_scenario() -> FakeWorkflowScenario:
    return FakeWorkflowScenario(
        name="buy_success",
        workflow_type="BUY",
        base_price_text="140,000B",
        current_price_texts=("140,000B", "140,000B", "150,000B"),
        price_input_text="150,000B",
        order_row_price_text="150,000B",
        order_row_quantity=1,
        max_attempts=5,
    )


def sell_success_scenario() -> FakeWorkflowScenario:
    return FakeWorkflowScenario(
        name="sell_success",
        workflow_type="SELL",
        base_price_text="114,000B",
        current_price_texts=("114,000B", "114,000B", "110,000B"),
        price_input_text="110,000B",
        order_row_price_text="110,000B",
        order_row_quantity=1,
        max_attempts=5,
    )


def no_reset_scenario(workflow_type: str) -> FakeWorkflowScenario:
    clean_workflow = _workflow_type(workflow_type)
    text = "140,000B" if clean_workflow == "BUY" else "114,000B"
    return FakeWorkflowScenario(
        name=f"{clean_workflow.lower()}_no_reset",
        workflow_type=clean_workflow,
        base_price_text=text,
        current_price_texts=(text, text, text),
        price_input_text=text,
        order_row_price_text=text,
        order_row_quantity=1,
        max_attempts=3,
    )


def price_input_mismatch_scenario(workflow_type: str = "BUY") -> FakeWorkflowScenario:
    clean_workflow = _workflow_type(workflow_type)
    if clean_workflow == "BUY":
        return FakeWorkflowScenario(
            name="buy_price_input_mismatch",
            workflow_type="BUY",
            base_price_text="140,000B",
            current_price_texts=("150,000B",),
            price_input_text="149,000B",
            order_row_price_text="150,000B",
            order_row_quantity=1,
        )
    return FakeWorkflowScenario(
        name="sell_price_input_mismatch",
        workflow_type="SELL",
        base_price_text="114,000B",
        current_price_texts=("110,000B",),
        price_input_text="111,000B",
        order_row_price_text="110,000B",
        order_row_quantity=1,
    )


def order_price_mismatch_scenario(workflow_type: str = "BUY") -> FakeWorkflowScenario:
    clean_workflow = _workflow_type(workflow_type)
    if clean_workflow == "BUY":
        return FakeWorkflowScenario(
            name="buy_order_price_mismatch",
            workflow_type="BUY",
            base_price_text="140,000B",
            current_price_texts=("150,000B",),
            price_input_text="150,000B",
            order_row_price_text="151,000B",
            order_row_quantity=1,
        )
    return FakeWorkflowScenario(
        name="sell_order_price_mismatch",
        workflow_type="SELL",
        base_price_text="114,000B",
        current_price_texts=("110,000B",),
        price_input_text="110,000B",
        order_row_price_text="109,000B",
        order_row_quantity=1,
    )


def quantity_threshold_failure_scenario(workflow_type: str = "BUY") -> FakeWorkflowScenario:
    clean_workflow = _workflow_type(workflow_type)
    if clean_workflow == "BUY":
        return FakeWorkflowScenario(
            name="buy_quantity_threshold_failure",
            workflow_type="BUY",
            base_price_text="140,000B",
            current_price_texts=("150,000B",),
            price_input_text="150,000B",
            order_row_price_text="150,000B",
            order_row_quantity=5,
        )
    return FakeWorkflowScenario(
        name="sell_quantity_threshold_failure",
        workflow_type="SELL",
        base_price_text="114,000B",
        current_price_texts=("110,000B",),
        price_input_text="110,000B",
        order_row_price_text="110,000B",
        order_row_quantity=3,
    )


def invalid_price_text_scenario(workflow_type: str = "BUY") -> FakeWorkflowScenario:
    clean_workflow = _workflow_type(workflow_type)
    return FakeWorkflowScenario(
        name=f"{clean_workflow.lower()}_invalid_price_text",
        workflow_type=clean_workflow,
        base_price_text="not a price",
        current_price_texts=("150,000B",) if clean_workflow == "BUY" else ("110,000B",),
        price_input_text="150,000B" if clean_workflow == "BUY" else "110,000B",
        order_row_price_text="150,000B" if clean_workflow == "BUY" else "110,000B",
        order_row_quantity=1,
    )


def _required(value: object, field_name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise MockScenarioError(f"{field_name} must be a non-empty string.")
    return value.strip()


def _texts(values: tuple[str, ...], field_name: str) -> tuple[str, ...]:
    if not isinstance(values, tuple) or not values:
        raise MockScenarioError(f"{field_name} must be a non-empty tuple.")
    return tuple(_required(value, field_name) for value in values)


def _workflow_type(value: object) -> str:
    clean = _required(value, "workflow_type").upper()
    if clean not in {"BUY", "SELL"}:
        raise MockScenarioError(f"Unsupported workflow type {clean!r}.")
    return clean
