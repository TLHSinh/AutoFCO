from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass, field
from typing import Any

from fc_auto.domain.errors import MockReadinessError
from fc_auto.ocr.read_contracts import OcrReadContractRegistry
from fc_auto.workflow.mock_data_provider import (
    buy_success_scenario,
    invalid_price_text_scenario,
    no_reset_scenario,
    order_price_mismatch_scenario,
    price_input_mismatch_scenario,
    quantity_threshold_failure_scenario,
    sell_success_scenario,
)
from fc_auto.workflow.mock_scenario_runner import MockScenarioRunnerResult, MockWorkflowScenarioRunner
from fc_auto.workflow.reset_detection import ResetDetectionService


@dataclass(frozen=True, slots=True)
class MockReadinessReport:
    ready: bool
    contracts_status: str
    reset_service_status: str
    fake_scenario_status: str
    buy_e2e_status: str
    sell_e2e_status: str
    failure_scenarios_status: str
    safety_status: str
    next_phase: str
    results: dict[str, Any] = field(default_factory=dict)
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        for field_name in (
            "contracts_status",
            "reset_service_status",
            "fake_scenario_status",
            "buy_e2e_status",
            "sell_e2e_status",
            "failure_scenarios_status",
            "safety_status",
            "next_phase",
        ):
            value = getattr(self, field_name)
            if not isinstance(value, str) or not value.strip():
                raise MockReadinessError(f"{field_name} must be a non-empty string.")
        object.__setattr__(self, "results", deepcopy(self.results))
        object.__setattr__(self, "metadata", deepcopy(self.metadata))

    def to_dict(self) -> dict[str, Any]:
        return {
            "ready": self.ready,
            "contracts_status": self.contracts_status,
            "reset_service_status": self.reset_service_status,
            "fake_scenario_status": self.fake_scenario_status,
            "buy_e2e_status": self.buy_e2e_status,
            "sell_e2e_status": self.sell_e2e_status,
            "failure_scenarios_status": self.failure_scenarios_status,
            "safety_status": self.safety_status,
            "next_phase": self.next_phase,
            "results": deepcopy(self.results),
            "metadata": deepcopy(self.metadata),
        }


class MockCompletionReadinessChecker:
    def __init__(
        self,
        *,
        registry: OcrReadContractRegistry | None = None,
        reset_detector: ResetDetectionService | None = None,
        runner: MockWorkflowScenarioRunner | None = None,
    ) -> None:
        self._registry = registry or OcrReadContractRegistry()
        self._reset_detector = reset_detector or ResetDetectionService()
        self._runner = runner or MockWorkflowScenarioRunner(registry=self._registry)

    def check(self) -> MockReadinessReport:
        required_contracts = {
            "buy.max_price",
            "buy.price_input",
            "buy.order_table_last_row",
            "sell.min_price",
            "sell.price_input",
            "sell.order_table_first_row",
        }
        actual_contracts = {contract.key for contract in self._registry.all()}
        contracts_ok = required_contracts.issubset(actual_contracts)

        unchanged = self._reset_detector.detect(workflow_type="BUY", last_price=10, current_price=10)
        changed = self._reset_detector.detect(workflow_type="SELL", last_price=10, current_price=9)
        reset_ok = unchanged.unchanged and changed.reset_detected

        buy_result = self._runner.run(buy_success_scenario())
        sell_result = self._runner.run(sell_success_scenario())
        failure_results = self._run_failure_scenarios()
        failures_ok = all(not result.success for result in failure_results.values())

        ready = contracts_ok and reset_ok and buy_result.success and sell_result.success and failures_ok
        return MockReadinessReport(
            ready=ready,
            contracts_status="ready" if contracts_ok else "missing required contracts",
            reset_service_status="ready" if reset_ok else "reset detector failed smoke check",
            fake_scenario_status="ready",
            buy_e2e_status="passed" if buy_result.success else buy_result.stop_reason,
            sell_e2e_status="passed" if sell_result.success else sell_result.stop_reason,
            failure_scenarios_status="represented" if failures_ok else "one or more failure scenarios passed unexpectedly",
            safety_status="mock-only; no real OCR, capture, action executor, popup, mouse, or keyboard dependency",
            next_phase="supplied-image OCR calibration or real pipeline design",
            results={
                "buy_success": buy_result.to_dict(),
                "sell_success": sell_result.to_dict(),
                "failure_scenarios": {
                    name: result.to_dict() for name, result in failure_results.items()
                },
            },
            metadata={"mock_only": True, "read_only": True},
        )

    def _run_failure_scenarios(self) -> dict[str, MockScenarioRunnerResult]:
        scenarios = (
            no_reset_scenario("BUY"),
            no_reset_scenario("SELL"),
            price_input_mismatch_scenario("BUY"),
            order_price_mismatch_scenario("BUY"),
            quantity_threshold_failure_scenario("BUY"),
            invalid_price_text_scenario("BUY"),
        )
        return {scenario.name: self._runner.run(scenario) for scenario in scenarios}
