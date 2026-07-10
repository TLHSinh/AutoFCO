from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass, field
from typing import Any

from fc_auto.domain.errors import MockScenarioError
from fc_auto.ocr.order_verification import OrderVerificationResult, OrderVerifier
from fc_auto.ocr.read_contracts import OcrReadContractRegistry, PriceInputVerificationResult
from fc_auto.workflow.mock_data_provider import FakeOcrDataScenarioProvider, FakeWorkflowScenario
from fc_auto.workflow.reset_detection import ResetDetectionResult, ResetDetectionService


@dataclass(frozen=True, slots=True)
class MockScenarioRunnerResult:
    workflow_type: str
    success: bool
    stop_reason: str
    attempts: int
    reset_detected: bool
    last_price: int | None
    current_price: int | None
    placed_price: int | None
    verification_result: OrderVerificationResult | None
    price_input_verification: PriceInputVerificationResult | None
    trace: tuple[str, ...]
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        object.__setattr__(self, "workflow_type", _workflow_type(self.workflow_type))
        if not isinstance(self.attempts, int) or isinstance(self.attempts, bool) or self.attempts < 0:
            raise MockScenarioError("Runner attempts must be a non-negative integer.")
        if self.last_price is not None and not _is_non_negative_int(self.last_price):
            raise MockScenarioError("Last price must be a non-negative integer when provided.")
        if self.current_price is not None and not _is_non_negative_int(self.current_price):
            raise MockScenarioError("Current price must be a non-negative integer when provided.")
        if self.placed_price is not None and not _is_non_negative_int(self.placed_price):
            raise MockScenarioError("Placed price must be a non-negative integer when provided.")
        object.__setattr__(self, "stop_reason", _required(self.stop_reason, "stop_reason"))
        object.__setattr__(self, "trace", tuple(_required(item, "trace item") for item in self.trace))
        object.__setattr__(self, "metadata", deepcopy(self.metadata))

    def to_dict(self) -> dict[str, Any]:
        return {
            "workflow_type": self.workflow_type,
            "success": self.success,
            "stop_reason": self.stop_reason,
            "attempts": self.attempts,
            "reset_detected": self.reset_detected,
            "last_price": self.last_price,
            "current_price": self.current_price,
            "placed_price": self.placed_price,
            "verification_result": self.verification_result.to_dict()
            if self.verification_result is not None
            else None,
            "price_input_verification": self.price_input_verification.to_dict()
            if self.price_input_verification is not None
            else None,
            "trace": list(self.trace),
            "metadata": deepcopy(self.metadata),
        }


class MockWorkflowScenarioRunner:
    def __init__(
        self,
        *,
        registry: OcrReadContractRegistry | None = None,
        reset_detector: ResetDetectionService | None = None,
        order_verifier: OrderVerifier | None = None,
    ) -> None:
        self._registry = registry or OcrReadContractRegistry()
        self._reset_detector = reset_detector or ResetDetectionService()
        self._order_verifier = order_verifier or OrderVerifier(self._registry)

    def run(self, scenario: FakeWorkflowScenario) -> MockScenarioRunnerResult:
        clean_workflow = _workflow_type(scenario.workflow_type)
        trace: list[str] = [
            "manual_favorite_page_precondition",
            f"select_favorite_row_{scenario.favorite_row}_trace_only",
            f"open_{clean_workflow.lower()}_window_trace_only",
        ]
        provider = FakeOcrDataScenarioProvider(scenario)
        base_key = "buy.max_price" if clean_workflow == "BUY" else "sell.min_price"
        input_key = "buy.price_input" if clean_workflow == "BUY" else "sell.price_input"

        base_read = self._registry.parse_supplied_text(base_key, provider.read_base_price_text())
        if not base_read.ok:
            trace.append("invalid_base_price_read")
            return self._failure(
                scenario=scenario,
                stop_reason="INVALID_PRICE_READ",
                attempts=0,
                last_price=None,
                current_price=None,
                trace=trace,
                metadata={"base_read": base_read.to_dict()},
            )

        last_price = base_read.price
        trace.append("read_last_price")
        attempts = 0
        last_detection: ResetDetectionResult | None = None
        while attempts < scenario.max_attempts:
            try:
                current_text = provider.read_current_price_text()
            except MockScenarioError as exc:
                trace.append("current_price_sequence_exhausted")
                return self._failure(
                    scenario=scenario,
                    stop_reason="NO_RESET_DETECTED",
                    attempts=attempts,
                    last_price=last_price,
                    current_price=None,
                    trace=trace,
                    metadata={"error": str(exc)},
                )
            attempts += 1
            current_key = base_key
            current_read = self._registry.parse_supplied_text(
                current_key,
                current_text,
                metadata={"attempt": attempts},
            )
            if not current_read.ok:
                trace.append("invalid_current_price_read")
                return self._failure(
                    scenario=scenario,
                    stop_reason="INVALID_PRICE_READ",
                    attempts=attempts,
                    last_price=last_price,
                    current_price=None,
                    trace=trace,
                    metadata={"current_read": current_read.to_dict()},
                )
            current_price = current_read.price
            trace.append("read_current_price")
            last_detection = self._reset_detector.detect(
                workflow_type=clean_workflow,
                last_price=last_price,
                current_price=current_price,
                metadata={"attempt": attempts},
            )
            trace.append("compare_current_price_to_last_price")
            if last_detection.unchanged:
                trace.append("price_unchanged_cancel_and_reopen_trace_only")
                continue

            trace.append("reset_detected")
            trace.append("select_new_price_trace_only")
            input_verification = self._registry.verify_price_input(
                input_key,
                provider.read_price_input_text(),
                expected_price=current_price,
                workflow_type=clean_workflow,
                metadata={"attempt": attempts},
            )
            trace.append("verify_price_input")
            if not input_verification.success:
                return self._failure(
                    scenario=scenario,
                    stop_reason="PRICE_INPUT_MISMATCH",
                    attempts=attempts,
                    last_price=last_price,
                    current_price=current_price,
                    trace=trace,
                    price_input_verification=input_verification,
                    metadata={"reset_detection": last_detection.to_dict()},
                )

            trace.append(f"confirm_{clean_workflow.lower()}_trace_only")
            row = self._order_verifier.read_order_row(
                workflow_type=clean_workflow,
                raw_price_text=provider.read_order_row_price_text(),
                quantity=provider.read_order_row_quantity(),
                metadata={"attempt": attempts},
            )
            verification = self._order_verifier.verify(
                workflow_type=clean_workflow,
                expected_price=current_price,
                row=row,
                metadata={"attempt": attempts},
            )
            trace.append("verify_order_row")
            if not verification.success:
                return self._failure(
                    scenario=scenario,
                    stop_reason="ORDER_VERIFICATION_FAILED",
                    attempts=attempts,
                    last_price=last_price,
                    current_price=current_price,
                    trace=trace,
                    verification_result=verification,
                    price_input_verification=input_verification,
                    metadata={"reset_detection": last_detection.to_dict()},
                )

            trace.append("workflow_success")
            return MockScenarioRunnerResult(
                workflow_type=clean_workflow,
                success=True,
                stop_reason=f"{clean_workflow}_SUCCESS",
                attempts=attempts,
                reset_detected=True,
                last_price=last_price,
                current_price=current_price,
                placed_price=current_price,
                verification_result=verification,
                price_input_verification=input_verification,
                trace=tuple(trace),
                metadata={
                    "scenario": scenario.to_dict(),
                    "reset_detection": last_detection.to_dict(),
                    "mock_only": True,
                    "no_action_execution": True,
                },
            )

        trace.append("max_attempts_without_reset")
        return self._failure(
            scenario=scenario,
            stop_reason="NO_RESET_DETECTED",
            attempts=attempts,
            last_price=last_price,
            current_price=last_detection.current_price if last_detection is not None else None,
            trace=trace,
            metadata={"reset_detection": last_detection.to_dict() if last_detection else None},
        )

    def run_buy_success(self) -> MockScenarioRunnerResult:
        from fc_auto.workflow.mock_data_provider import buy_success_scenario

        return self.run(buy_success_scenario())

    def run_sell_success(self) -> MockScenarioRunnerResult:
        from fc_auto.workflow.mock_data_provider import sell_success_scenario

        return self.run(sell_success_scenario())

    def _failure(
        self,
        *,
        scenario: FakeWorkflowScenario,
        stop_reason: str,
        attempts: int,
        last_price: int | None,
        current_price: int | None,
        trace: list[str],
        verification_result: OrderVerificationResult | None = None,
        price_input_verification: PriceInputVerificationResult | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> MockScenarioRunnerResult:
        return MockScenarioRunnerResult(
            workflow_type=scenario.workflow_type,
            success=False,
            stop_reason=stop_reason,
            attempts=attempts,
            reset_detected=False,
            last_price=last_price,
            current_price=current_price,
            placed_price=None,
            verification_result=verification_result,
            price_input_verification=price_input_verification,
            trace=tuple(trace),
            metadata={
                "scenario": scenario.to_dict(),
                "mock_only": True,
                "no_action_execution": True,
                **deepcopy(metadata or {}),
            },
        )


def _workflow_type(value: object) -> str:
    clean = _required(value, "workflow_type").upper()
    if clean not in {"BUY", "SELL"}:
        raise MockScenarioError(f"Unsupported workflow type {clean!r}.")
    return clean


def _required(value: object, field_name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise MockScenarioError(f"{field_name} must be a non-empty string.")
    return value.strip()


def _is_non_negative_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value >= 0
