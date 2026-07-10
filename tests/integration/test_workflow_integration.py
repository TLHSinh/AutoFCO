from __future__ import annotations

from datetime import datetime, timezone
import unittest

from fc_auto.domain.enums import ActionType, StopReason, WorkflowState
from fc_auto.workflow.state_machine import WorkflowStateMachine
from fc_auto.workflow.stop_conditions import StopConditionEvaluator
from fc_auto.workflow.workflow_context import WorkflowContext
from fc_auto.workflow.workflow_engine import WorkflowEngine


def fixed_now() -> datetime:
    return datetime(2026, 7, 9, 8, 0, 0, tzinfo=timezone.utc)


def make_context(action_type: ActionType, *, max_retry: int = 5) -> WorkflowContext:
    return WorkflowContext(
        action_type=action_type,
        player_row=2,
        quantity=1,
        reset_start_expression="L-40",
        reset_end_expression="C-15",
        retry_interval_ms=100,
        max_retry=max_retry,
        clock=fixed_now,
        metadata={"source": "integration"},
    )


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


class FakeSubmitter:
    def __init__(self) -> None:
        self.submitted_prices: list[int] = []

    def submit_buy_order(self, context: WorkflowContext, price: int) -> bool:
        self.submitted_prices.append(price)
        return True

    def submit_sell_order(self, context: WorkflowContext, price: int) -> bool:
        self.submitted_prices.append(price)
        return True


class WorkflowIntegrationTests(unittest.TestCase):
    def test_workflow_engine_buy_mock_flow_integrates_context_state_and_history(self) -> None:
        context = make_context(ActionType.BUY)
        submitter = FakeSubmitter()

        result = WorkflowEngine(metadata={"mode": "integration"}).run(
            context,
            price_source=FakeMaxPriceSource(base_price=140000, current_prices=[140000, 150000]),
            submitter=submitter,
            metadata={"run": "buy"},
        )

        self.assertTrue(result.success)
        self.assertEqual(result.status, WorkflowState.SUCCESS)
        self.assertEqual(result.reason, StopReason.BUY_SUCCESS)
        self.assertEqual(result.attempts, 1)
        self.assertEqual(result.target_price, 150000)
        self.assertEqual(submitter.submitted_prices, [150000])
        self.assertEqual(context.state, WorkflowState.SUCCESS)
        self.assertEqual(result.state_history[-1]["to_state"], "SUCCESS")
        self.assertEqual(result.metadata["mode"], "integration")
        self.assertEqual(result.metadata["run"], "buy")
        self.assertEqual(result.metadata["official_workflow"]["user_precondition"], "favorite_page_already_open")
        self.assertEqual(result.metadata["official_workflow"]["click_source"], "semantic_region_center")
        self.assertEqual(
            result.metadata["official_workflow"]["success_verification"]["condition"],
            "price == CurrentMaxPrice and quantity < 5",
        )

    def test_workflow_engine_sell_mock_flow_integrates_context_state_and_history(self) -> None:
        context = make_context(ActionType.SELL)
        submitter = FakeSubmitter()

        result = WorkflowEngine().run(
            context,
            price_source=FakeMinPriceSource(base_price=114000, current_prices=[114000, 110000]),
            submitter=submitter,
        )

        self.assertTrue(result.success)
        self.assertEqual(result.status, WorkflowState.SUCCESS)
        self.assertEqual(result.reason, StopReason.SELL_SUCCESS)
        self.assertEqual(result.attempts, 1)
        self.assertEqual(result.target_price, 110000)
        self.assertEqual(submitter.submitted_prices, [110000])
        self.assertEqual(context.state, WorkflowState.SUCCESS)
        self.assertEqual(result.state_history[-1]["to_state"], "SUCCESS")
        self.assertEqual(result.metadata["official_workflow"]["user_precondition"], "favorite_page_already_open")
        self.assertEqual(result.metadata["official_workflow"]["template_role"], "evidence_only")
        self.assertEqual(
            result.metadata["official_workflow"]["success_verification"]["condition"],
            "price == CurrentMinPrice and quantity < 3",
        )

    def test_max_retry_stop_condition_stops_workflow_through_state_machine(self) -> None:
        context = make_context(ActionType.BUY, max_retry=2)
        state_machine = WorkflowStateMachine(context=context, clock=fixed_now)

        result = WorkflowEngine().run(
            context,
            price_source=FakeMaxPriceSource(
                base_price=140000,
                current_prices=[140000, 140000, 150000],
            ),
            submitter=FakeSubmitter(),
            state_machine=state_machine,
        )

        self.assertFalse(result.success)
        self.assertEqual(result.status, WorkflowState.STOPPED)
        self.assertEqual(result.reason, StopReason.MAX_RETRY_EXCEEDED)
        self.assertEqual(result.attempts, 2)
        self.assertEqual(context.state, WorkflowState.STOPPED)
        self.assertEqual(result.state_history[-1]["to_state"], "STOPPED")

    def test_emergency_stop_condition_can_interrupt_mock_workflow(self) -> None:
        context = make_context(ActionType.SELL, max_retry=5)

        result = WorkflowEngine().run(
            context,
            price_source=FakeMinPriceSource(
                base_price=114000,
                current_prices=[114000, 110000],
            ),
            submitter=FakeSubmitter(),
            stop_context_provider=lambda ctx: {"emergency_stop": ctx.retry_count >= 1},
        )

        self.assertFalse(result.success)
        self.assertEqual(result.status, WorkflowState.STOPPED)
        self.assertEqual(result.reason, StopReason.EMERGENCY_STOP)
        self.assertEqual(result.attempts, 1)
        self.assertEqual(result.state_history[-1]["to_state"], "STOPPED")

    def test_reset_window_end_condition_is_evaluated_with_injected_clock(self) -> None:
        context = make_context(ActionType.BUY)
        context.active_window_end = datetime(2026, 7, 9, 7, 59, 0, tzinfo=timezone.utc)

        result = WorkflowEngine().run(
            context,
            price_source=FakeMaxPriceSource(base_price=140000, current_prices=[150000]),
            submitter=FakeSubmitter(),
            stop_evaluator=StopConditionEvaluator(clock=fixed_now),
        )

        self.assertFalse(result.success)
        self.assertEqual(result.status, WorkflowState.STOPPED)
        self.assertEqual(result.reason, StopReason.RESET_WINDOW_ENDED)
        self.assertEqual(context.state, WorkflowState.STOPPED)


if __name__ == "__main__":
    unittest.main()
