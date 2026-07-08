from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from fc_auto.domain.enums import LogLevel, WorkflowState
from fc_auto.logging_system.log_config import LogConfig
from fc_auto.logging_system.structured_logger import StructuredLogger


class StructuredLoggerTests(unittest.TestCase):
    def test_log_event_writes_json_line(self) -> None:
        with TemporaryDirectory() as tmp:
            config = LogConfig(log_dir=Path(tmp), file_name="test.log")
            logger = StructuredLogger("fc_auto_test_structured_logger", config)

            logger.log_event(
                LogLevel.INFO,
                "Workflow start",
                event_type="WorkflowStarted",
                workflow_run_id=1,
                profile_id=2,
                state=WorkflowState.WAITING_FOR_RESET_WINDOW,
            )

            text = config.log_path.read_text(encoding="utf-8")
            logger.close()

        self.assertIn('"event_type": "WorkflowStarted"', text)
        self.assertIn('"workflow_run_id": 1', text)


if __name__ == "__main__":
    unittest.main()
