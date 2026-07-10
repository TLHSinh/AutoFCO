from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass, field
from typing import Any

from fc_auto.domain.errors import OcrReadContractError
from fc_auto.ocr.read_contracts import OcrReadContractRegistry


@dataclass(frozen=True, slots=True)
class OrderRowReadResult:
    workflow_type: str
    row_role: str
    contract_key: str
    region_id: str
    raw_price_text: str
    price: int | None
    quantity: int
    error: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        object.__setattr__(self, "workflow_type", _workflow_type(self.workflow_type))
        object.__setattr__(self, "row_role", _required(self.row_role, "row_role"))
        object.__setattr__(self, "contract_key", _required(self.contract_key, "contract_key"))
        object.__setattr__(self, "region_id", _required(self.region_id, "region_id"))
        if not isinstance(self.raw_price_text, str):
            raise OcrReadContractError("Order row raw price text must be a string.")
        if self.price is not None and not _is_non_negative_int(self.price):
            raise OcrReadContractError("Order row price must be a non-negative integer when provided.")
        if not _is_non_negative_int(self.quantity):
            raise OcrReadContractError("Order row quantity must be a non-negative integer.")
        object.__setattr__(self, "metadata", deepcopy(self.metadata))

    @property
    def ok(self) -> bool:
        return self.error is None and self.price is not None

    def to_dict(self) -> dict[str, Any]:
        return {
            "workflow_type": self.workflow_type,
            "row_role": self.row_role,
            "contract_key": self.contract_key,
            "region_id": self.region_id,
            "raw_price_text": self.raw_price_text,
            "price": self.price,
            "quantity": self.quantity,
            "ok": self.ok,
            "error": self.error,
            "metadata": deepcopy(self.metadata),
        }


@dataclass(frozen=True, slots=True)
class OrderVerificationResult:
    workflow_type: str
    expected_price: int
    row_price: int | None
    quantity: int
    success: bool
    row_role: str
    region_id: str
    message: str
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        object.__setattr__(self, "workflow_type", _workflow_type(self.workflow_type))
        if not _is_non_negative_int(self.expected_price):
            raise OcrReadContractError("Expected order price must be a non-negative integer.")
        if self.row_price is not None and not _is_non_negative_int(self.row_price):
            raise OcrReadContractError("Order row price must be a non-negative integer when provided.")
        if not _is_non_negative_int(self.quantity):
            raise OcrReadContractError("Order row quantity must be a non-negative integer.")
        object.__setattr__(self, "row_role", _required(self.row_role, "row_role"))
        object.__setattr__(self, "region_id", _required(self.region_id, "region_id"))
        object.__setattr__(self, "message", _required(self.message, "message"))
        object.__setattr__(self, "metadata", deepcopy(self.metadata))

    def to_dict(self) -> dict[str, Any]:
        return {
            "workflow_type": self.workflow_type,
            "expected_price": self.expected_price,
            "row_price": self.row_price,
            "quantity": self.quantity,
            "success": self.success,
            "row_role": self.row_role,
            "region_id": self.region_id,
            "message": self.message,
            "metadata": deepcopy(self.metadata),
        }


class OrderVerifier:
    def __init__(self, registry: OcrReadContractRegistry | None = None) -> None:
        self._registry = registry or OcrReadContractRegistry()

    def read_order_row(
        self,
        *,
        workflow_type: str,
        raw_price_text: str,
        quantity: int,
        metadata: dict[str, Any] | None = None,
    ) -> OrderRowReadResult:
        clean_workflow = _workflow_type(workflow_type)
        contract_key = "buy.order_table_last_row" if clean_workflow == "BUY" else "sell.order_table_first_row"
        row_role = "last" if clean_workflow == "BUY" else "first"
        read = self._registry.parse_supplied_text(contract_key, raw_price_text, metadata=metadata)
        return OrderRowReadResult(
            workflow_type=clean_workflow,
            row_role=row_role,
            contract_key=read.contract.key,
            region_id=read.contract.region_id,
            raw_price_text=raw_price_text,
            price=read.price,
            quantity=quantity,
            error=read.read_result.error,
            metadata=metadata or {},
        )

    def verify(
        self,
        *,
        workflow_type: str,
        expected_price: int,
        row: OrderRowReadResult,
        metadata: dict[str, Any] | None = None,
    ) -> OrderVerificationResult:
        clean_workflow = _workflow_type(workflow_type)
        threshold = 5 if clean_workflow == "BUY" else 3
        expected_role = "last" if clean_workflow == "BUY" else "first"
        if row.workflow_type != clean_workflow:
            raise OcrReadContractError("Order row workflow type does not match verification workflow.")
        if row.row_role != expected_role:
            raise OcrReadContractError(f"{clean_workflow} verification requires the {expected_role} row.")

        success = row.ok and row.price == expected_price and row.quantity < threshold
        if not row.ok:
            message = f"Order row read is invalid: {row.error}"
        elif row.price != expected_price:
            message = f"Order row price mismatch: expected {expected_price}, got {row.price}."
        elif row.quantity >= threshold:
            message = f"Order row quantity {row.quantity} is not below threshold {threshold}."
        else:
            message = f"{clean_workflow} order verification succeeded."

        return OrderVerificationResult(
            workflow_type=clean_workflow,
            expected_price=expected_price,
            row_price=row.price,
            quantity=row.quantity,
            success=success,
            row_role=row.row_role,
            region_id=row.region_id,
            message=message,
            metadata=metadata or {},
        )


def _workflow_type(value: object) -> str:
    clean = _required(value, "workflow_type").upper()
    if clean not in {"BUY", "SELL"}:
        raise OcrReadContractError(f"Unsupported workflow type {clean!r}.")
    return clean


def _required(value: object, field_name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise OcrReadContractError(f"{field_name} must be a non-empty string.")
    return value.strip()


def _is_non_negative_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value >= 0
