from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass, field
from typing import Any

from fc_auto.domain.errors import OcrReadContractError, PriceParseError
from fc_auto.ocr.price_parser import PriceParser


@dataclass(frozen=True, slots=True)
class OcrReadContract:
    key: str
    workflow_type: str
    region_id: str
    semantic_action: str
    value_type: str
    description: str
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        object.__setattr__(self, "key", _required(self.key, "key"))
        object.__setattr__(self, "workflow_type", _workflow_type(self.workflow_type))
        object.__setattr__(self, "region_id", _required(self.region_id, "region_id"))
        object.__setattr__(self, "semantic_action", _required(self.semantic_action, "semantic_action"))
        object.__setattr__(self, "value_type", _required(self.value_type, "value_type"))
        object.__setattr__(self, "description", _required(self.description, "description"))
        object.__setattr__(self, "metadata", deepcopy(self.metadata))

    def to_dict(self) -> dict[str, Any]:
        return {
            "key": self.key,
            "workflow_type": self.workflow_type,
            "region_id": self.region_id,
            "semantic_action": self.semantic_action,
            "value_type": self.value_type,
            "description": self.description,
            "metadata": deepcopy(self.metadata),
        }


@dataclass(frozen=True, slots=True)
class MockOcrReadResult:
    contract_key: str
    region_id: str
    raw_text: str
    confidence: float = 1.0
    parsed_price: int | None = None
    error: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        object.__setattr__(self, "contract_key", _required(self.contract_key, "contract_key"))
        object.__setattr__(self, "region_id", _required(self.region_id, "region_id"))
        if not isinstance(self.raw_text, str):
            raise OcrReadContractError("Mock OCR raw text must be a string.")
        if not 0.0 <= self.confidence <= 1.0:
            raise OcrReadContractError("Mock OCR confidence must be between 0.0 and 1.0.")
        if self.parsed_price is not None and (
            not isinstance(self.parsed_price, int) or isinstance(self.parsed_price, bool) or self.parsed_price < 0
        ):
            raise OcrReadContractError("Parsed price must be a non-negative integer when provided.")
        object.__setattr__(self, "metadata", deepcopy(self.metadata))

    @property
    def ok(self) -> bool:
        return self.error is None and self.parsed_price is not None

    def to_dict(self) -> dict[str, Any]:
        return {
            "contract_key": self.contract_key,
            "region_id": self.region_id,
            "raw_text": self.raw_text,
            "confidence": self.confidence,
            "parsed_price": self.parsed_price,
            "ok": self.ok,
            "error": self.error,
            "metadata": deepcopy(self.metadata),
        }


@dataclass(frozen=True, slots=True)
class PriceReadResult:
    contract: OcrReadContract
    read_result: MockOcrReadResult

    @property
    def ok(self) -> bool:
        return self.read_result.ok

    @property
    def price(self) -> int | None:
        return self.read_result.parsed_price

    def to_dict(self) -> dict[str, Any]:
        return {
            "contract": self.contract.to_dict(),
            "read_result": self.read_result.to_dict(),
            "ok": self.ok,
            "price": self.price,
        }


@dataclass(frozen=True, slots=True)
class PriceInputVerificationResult:
    workflow_type: str
    expected_price: int
    actual_price: int | None
    success: bool
    contract_key: str
    region_id: str
    message: str
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        object.__setattr__(self, "workflow_type", _workflow_type(self.workflow_type))
        if not _is_non_negative_int(self.expected_price):
            raise OcrReadContractError("Expected price must be a non-negative integer.")
        if self.actual_price is not None and not _is_non_negative_int(self.actual_price):
            raise OcrReadContractError("Actual price must be a non-negative integer when provided.")
        object.__setattr__(self, "contract_key", _required(self.contract_key, "contract_key"))
        object.__setattr__(self, "region_id", _required(self.region_id, "region_id"))
        object.__setattr__(self, "message", _required(self.message, "message"))
        object.__setattr__(self, "metadata", deepcopy(self.metadata))

    def to_dict(self) -> dict[str, Any]:
        return {
            "workflow_type": self.workflow_type,
            "expected_price": self.expected_price,
            "actual_price": self.actual_price,
            "success": self.success,
            "contract_key": self.contract_key,
            "region_id": self.region_id,
            "message": self.message,
            "metadata": deepcopy(self.metadata),
        }


def _required(value: object, field_name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise OcrReadContractError(f"{field_name} must be a non-empty string.")
    return value.strip()


def _workflow_type(value: object) -> str:
    clean = _required(value, "workflow_type").upper()
    if clean not in {"BUY", "SELL"}:
        raise OcrReadContractError(f"Unsupported workflow type {clean!r}.")
    return clean


def _is_non_negative_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value >= 0


DEFAULT_OCR_READ_CONTRACTS: tuple[OcrReadContract, ...] = (
    OcrReadContract(
        key="buy.max_price",
        workflow_type="BUY",
        region_id="B02",
        semantic_action="buy.read_max_price",
        value_type="price",
        description="Read BUY Max Price from B02.",
    ),
    OcrReadContract(
        key="buy.price_input",
        workflow_type="BUY",
        region_id="B03",
        semantic_action="buy.price_input",
        value_type="price_input",
        description="Read or verify BUY price input from B03.",
    ),
    OcrReadContract(
        key="buy.order_table_last_row",
        workflow_type="BUY",
        region_id="B08",
        semantic_action="buy.verify_order_table_last_row",
        value_type="order_row",
        description="Read BUY order-table last row from B08.",
    ),
    OcrReadContract(
        key="sell.min_price",
        workflow_type="SELL",
        region_id="S02",
        semantic_action="sell.read_min_price",
        value_type="price",
        description="Read SELL Min Price from S02.",
    ),
    OcrReadContract(
        key="sell.price_input",
        workflow_type="SELL",
        region_id="S03",
        semantic_action="sell.price_input",
        value_type="price_input",
        description="Read or verify SELL price input from S03.",
    ),
    OcrReadContract(
        key="sell.order_table_first_row",
        workflow_type="SELL",
        region_id="S08",
        semantic_action="sell.verify_order_table_first_row",
        value_type="order_row",
        description="Read SELL order-table first row from S08.",
    ),
)


class OcrReadContractRegistry:
    def __init__(self, contracts: tuple[OcrReadContract, ...] = DEFAULT_OCR_READ_CONTRACTS) -> None:
        self._contracts = self._normalize_contracts(contracts)

    def get(self, key: str) -> OcrReadContract:
        clean_key = _required(key, "key")
        try:
            return self._contracts[clean_key]
        except KeyError as exc:
            raise OcrReadContractError(f"Unknown OCR read contract {clean_key!r}.") from exc

    def all(self) -> tuple[OcrReadContract, ...]:
        return tuple(self._contracts.values())

    def parse_supplied_text(
        self,
        key: str,
        raw_text: str,
        *,
        confidence: float = 1.0,
        metadata: dict[str, Any] | None = None,
    ) -> PriceReadResult:
        contract = self.get(key)
        try:
            parsed_price = PriceParser().parse(raw_text)
            read_result = MockOcrReadResult(
                contract_key=contract.key,
                region_id=contract.region_id,
                raw_text=raw_text,
                confidence=confidence,
                parsed_price=parsed_price,
                metadata=metadata or {},
            )
        except PriceParseError as exc:
            read_result = MockOcrReadResult(
                contract_key=contract.key,
                region_id=contract.region_id,
                raw_text=raw_text,
                confidence=confidence,
                parsed_price=None,
                error=str(exc),
                metadata=metadata or {},
            )
        return PriceReadResult(contract=contract, read_result=read_result)

    def verify_price_input(
        self,
        key: str,
        raw_text: str,
        *,
        expected_price: int,
        workflow_type: str,
        metadata: dict[str, Any] | None = None,
    ) -> PriceInputVerificationResult:
        read = self.parse_supplied_text(key, raw_text, metadata=metadata)
        actual_price = read.price
        success = read.ok and actual_price == expected_price
        message = (
            "Price input matches expected price."
            if success
            else f"Price input mismatch: expected {expected_price}, got {actual_price}."
        )
        if not read.ok:
            message = f"Price input read is invalid: {read.read_result.error}"
        return PriceInputVerificationResult(
            workflow_type=workflow_type,
            expected_price=expected_price,
            actual_price=actual_price,
            success=success,
            contract_key=read.contract.key,
            region_id=read.contract.region_id,
            message=message,
            metadata=metadata or {},
        )

    def to_dict(self) -> dict[str, dict[str, Any]]:
        return {key: contract.to_dict() for key, contract in self._contracts.items()}

    def _normalize_contracts(self, contracts: tuple[OcrReadContract, ...]) -> dict[str, OcrReadContract]:
        normalized: dict[str, OcrReadContract] = {}
        for contract in contracts:
            if contract.key in normalized:
                raise OcrReadContractError(f"Duplicate OCR read contract {contract.key!r}.")
            normalized[contract.key] = contract
        return normalized
