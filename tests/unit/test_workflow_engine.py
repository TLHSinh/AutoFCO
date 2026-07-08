from __future__ import annotations

from copy import deepcopy
import inspect
import unittest

from fc_auto.domain.enums import ActionType, StopReason, WorkflowState
from fc_auto.domain.errors import WorkflowEngineError
from fc_auto.workflow.workflow_context import WorkflowContext
from fc_auto.workflow.workflow_engine import WorkflowEngine, WorkflowEngineResult


class FakeMaxPriceSource:
    def __init__(self, *, base_price: int, current_prices: list[int]) -> None:
        self.base_price = base_price
        self.current_prices = list(current_prices)

    def read_base_max_price(self, context: WorkflowContext) -> int:
        return self.base_price

    def read_current_max_price(self, context: WorkflowContext) -> int:
        if not self.current_prices:
            raise RuntimeError("No more fake max prices.")
        return self.current_prices.pop(0)


class FakeMinPriceSource:
    def __init__(self, *, base_price: int, current_prices: list[int]) -> None:
        self.base_price = base_price
        self.current_prices = list(current_prices)

    def read_base_min_price(self, context: WorkflowContext) -> int:
        return self.base_price

    def read_current_min_price(self, context: WorkflowContext) -> int:
        if not self.current_prices:
            raise RuntimeError("No more fake min prices.")
        return self.current_prices.pop(0)


class FakeBuySubmitter:
    def __init__(self, *, succeeds: bool = True) -> None:
        self.succeeds = succeeds
        self.submitted_prices: list[int] = []

    def submit_buy_order(self, context: WorkflowContext, price: int) -> bool:
        self.submitted_prices.append(price)
        return self.succeeds


class FakeSellSubmitter:
    def __init__(self, *, succeeds: bool = True) -> None:
        self.succeeds = succeeds
        self.submitted_prices: list[int] = []

    def submit_sell_order(self, context: WorkflowContext, price: int) -> bool:
        self.submitted_prices.append(price)
        return self.succeeds


class ExplodingWorkflow:
    def run(self) -> object:
        raise RuntimeError("mock failure")


def make_context(action_type: ActionType, *, max_retry: int = 5) -> WorkflowContext:
    return WorkflowContext(
        action_type=action_type,
        player_row=2,
        quantity=1,
        max_retry=max_retry,
    )


class WorkflowEngineTests(unittest.TestCase):
    def test_running_mock_buy_workflow_successfully(self) -> None:
        submitter = FakeBuySubmitter()

        result = WorkflowEngine().run(
            make_context(ActionType.BUY),
            price_source=FakeMaxPriceSource(base_price=140000, current_prices=[150000]),
            submitter=submitter,
        )

        self.assertTrue(result.success)
        self.assertEqual(result.action_type, ActionType.BUY)
        self.assertEqual(result.status, WorkflowState.SUCCESS)
        self.assertEqual(result.reason, StopReason.BUY_SUCCESS)
        self.assertEqual(result.target_price, 150000)
        self.assertEqual(submitter.submitted_prices, [150000])

    def test_running_mock_sell_workflow_successfully(self) -> None:
        submitter = FakeSellSubmitter()

        result = WorkflowEngine().run(
            make_context(ActionType.SELL),
            price_source=FakeMinPriceSource(base_price=114000, current_prices=[110000]),
            submitter=submitter,
        )

        self.assertTrue(result.success)
        self.assertEqual(result.action_type, ActionType.SELL)
        self.assertEqual(result.status, WorkflowState.SUCCESS)
        self.assertEqual(result.reason, StopReason.SELL_SUCCESS)
        self.assertEqual(result.target_price, 110000)
        self.assertEqual(submitter.submitted_prices, [110000])

    def test_unknown_workflow_type_is_rejected(self) -> None:
        with self.assertRaises(WorkflowEngineError):
            WorkflowEngine().run(
                make_context(ActionType.BUY),
                action_type="UNKNOWN",
                price_source=FakeMaxPriceSource(base_price=140000, current_prices=[150000]),
                submitter=FakeBuySubmitter(),
            )

    def test_mock_workflow_stopped_result_is_preserved(self) -> None:
        result = WorkflowEngine().run(
            make_context(ActionType.BUY, max_retry=1),
            price_source=FakeMaxPriceSource(base_price=140000, current_prices=[140000, 150000]),
            submitter=FakeBuySubmitter(),
        )

        self.assertFalse(result.success)
        self.assertEqual(result.status, WorkflowState.STOPPED)
        self.assertEqual(result.reason, StopReason.MAX_RETRY_EXCEEDED)
        self.assertEqual(result.attempts, 1)

    def test_mock_workflow_failed_result_is_preserved(self) -> None:
        result = WorkflowEngine().run(
            make_context(ActionType.SELL),
            price_source=FakeMinPriceSource(base_price=114000, current_prices=[110000]),
            submitter=FakeSellSubmitter(succeeds=False),
        )

        self.assertFalse(result.success)
        self.assertEqual(result.status, WorkflowState.FAILED)
        self.assertEqual(result.reason, StopReason.CRITICAL_ERROR)
        self.assertIn("returned failure", result.metadata["error"])

    def test_mock_workflow_exception_is_wrapped(self) -> None:
        engine = WorkflowEngine(buy_workflow_factory=lambda **kwargs: ExplodingWorkflow())

        with self.assertRaises(WorkflowEngineError) as caught:
            engine.run(
                make_context(ActionType.BUY),
                price_source=FakeMaxPriceSource(base_price=140000, current_prices=[150000]),
                submitter=FakeBuySubmitter(),
            )

        self.assertIn("could not be executed", str(caught.exception))

    def test_result_serializes_to_dict(self) -> None:
        result = WorkflowEngineResult(
            action_type=ActionType.SELL,
            status=WorkflowState.SUCCESS,
            reason=StopReason.SELL_SUCCESS,
            attempts=2,
            target_price=110000,
            last_price=114000,
            current_price=110000,
            success=True,
            events=["WORKFLOW_SUCCEEDED"],
            state_history=[{"to_state": "SUCCESS"}],
            metadata={"source": "unit"},
        )

        self.assertEqual(
            result.to_dict(),
            {
                "action_type": "SELL",
                "status": "SUCCESS",
                "reason": "SELL_SUCCESS",
                "attempts": 2,
                "target_price": 110000,
                "last_price": 114000,
                "current_price": 110000,
                "success": True,
                "events": ["WORKFLOW_SUCCEEDED"],
                "state_history": [{"to_state": "SUCCESS"}],
                "metadata": {"source": "unit"},
            },
        )

    def test_metadata_is_copied_and_not_mutated(self) -> None:
        engine_metadata = {"engine": "mock", "nested": {"value": 1}}
        run_metadata = {"run": "unit", "nested_run": {"value": 2}}
        original_engine_metadata = deepcopy(engine_metadata)
        original_run_metadata = deepcopy(run_metadata)

        result = WorkflowEngine(metadata=engine_metadata).run(
            make_context(ActionType.BUY),
            price_source=FakeMaxPriceSource(base_price=140000, current_prices=[150000]),
            submitter=FakeBuySubmitter(),
            metadata=run_metadata,
        )
        engine_metadata["nested"]["value"] = 99
        run_metadata["nested_run"]["value"] = 88
        result.metadata["nested"]["value"] = 77

        self.assertEqual(engine_metadata, {"engine": "mock", "nested": {"value": 99}})
        self.assertEqual(run_metadata, {"run": "unit", "nested_run": {"value": 88}})
        self.assertEqual(original_engine_metadata, {"engine": "mock", "nested": {"value": 1}})
        self.assertEqual(original_run_metadata, {"run": "unit", "nested_run": {"value": 2}})
        self.assertEqual(result.metadata["run"], "unit")

    def test_no_real_automation_or_vision_dependencies_are_used(self) -> None:
        import fc_auto.workflow.workflow_engine as module

        source = inspect.getsource(module)

        forbidden_terms = [
            "pyautogui",
            "pynput",
            "keyboard_controller",
            "mouse_controller",
            "paddle",
            "tesseract",
            "screen_capture",
            "template_matcher",
            "popup_detector",
        ]
        for term in forbidden_terms:
            self.assertNotIn(term, source)

    def test_engine_remains_deterministic_and_bounded_by_mock_workflow(self) -> None:
        result = WorkflowEngine().run(
            make_context(ActionType.SELL, max_retry=3),
            price_source=FakeMinPriceSource(
                base_price=114000,
                current_prices=[114000, 114000, 114000, 110000],
            ),
            submitter=FakeSellSubmitter(),
        )

        self.assertEqual(result.status, WorkflowState.STOPPED)
        self.assertEqual(result.attempts, 3)


if __name__ == "__main__":
    unittest.main()
