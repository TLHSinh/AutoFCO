import unittest

from fc_auto.domain.enums import ActionType, LogLevel, OcrEngineType, SpeedMode, StopReason, WorkflowState


class DomainEnumTests(unittest.TestCase):
    def test_core_enum_values_match_documented_strings(self) -> None:
        self.assertEqual(ActionType.BUY.value, "BUY")
        self.assertEqual(ActionType.SELL.value, "SELL")
        self.assertEqual(SpeedMode.SUPER_FAST.value, "SUPER_FAST")
        self.assertEqual(WorkflowState.MONITOR_PRICE.value, "MONITOR_PRICE")
        self.assertEqual(StopReason.MAX_RETRY_EXCEEDED.value, "MAX_RETRY_EXCEEDED")
        self.assertEqual(OcrEngineType.PADDLE.value, "PADDLE")
        self.assertEqual(LogLevel.ERROR.value, "ERROR")


if __name__ == "__main__":
    unittest.main()
