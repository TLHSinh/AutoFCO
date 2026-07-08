import unittest

from fc_auto.domain.enums import ActionType, LogLevel, SpeedMode, StopReason, WorkflowState
from fc_auto.domain.models import PlayerProfile
from fc_auto.persistence.database import Database
from fc_auto.persistence.migrations import MigrationRunner
from fc_auto.persistence.repositories import (
    AppSettingsRepository,
    ErrorReportRepository,
    OcrResultRepository,
    ProfileRepository,
    WorkflowEventRepository,
    WorkflowRunRepository,
)


class DatabaseRepositoryTests(unittest.TestCase):
    def test_repository_lifecycle(self) -> None:
        with Database(":memory:").connect() as connection:
            MigrationRunner().apply(connection)
            profile_id = ProfileRepository(connection).create_profile(
                PlayerProfile(
                    name="Test",
                    position=1,
                    action_type=ActionType.BUY,
                    quantity=1,
                    reset_start="L-40",
                    reset_end="C-15",
                    retry_interval_ms=100,
                    max_retry=3,
                    speed_mode=SpeedMode.NORMAL,
                )
            )
            run_repo = WorkflowRunRepository(connection)
            run_id = run_repo.create_run(profile_id, ActionType.BUY)
            WorkflowEventRepository(connection).append_event(
                run_id,
                "WorkflowStarted",
                LogLevel.INFO,
                "Workflow start",
                WorkflowState.WAITING_FOR_RESET_WINDOW,
            )
            OcrResultRepository(connection).save_result(
                "max_price", "140,000B", "140000", 140000, 0.9, "mock", run_id
            )
            AppSettingsRepository(connection).set_value("default_speed_mode", "NORMAL")
            ErrorReportRepository(connection).save_report("TestError", "message", run_id)
            run_repo.mark_success(run_id, StopReason.BUY_SUCCESS, target_price=140000)

            run = run_repo.get_run(run_id)

        self.assertIsNotNone(run)
        self.assertEqual(run["status"], "SUCCESS")
        self.assertEqual(run["stop_reason"], "BUY_SUCCESS")


if __name__ == "__main__":
    unittest.main()
