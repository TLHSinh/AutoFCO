import unittest

from fc_auto.domain.enums import HourType
from fc_auto.domain.errors import ResetExpressionError
from fc_auto.scheduler.reset_window_parser import ResetWindowParser


class ResetWindowParserTests(unittest.TestCase):
    def test_parse_odd_hour_expression(self) -> None:
        expression = ResetWindowParser().parse("L-55")

        self.assertEqual(expression.hour_type, HourType.ODD)
        self.assertEqual(expression.minute, 55)

    def test_parse_even_hour_expression(self) -> None:
        expression = ResetWindowParser().parse("C-15")

        self.assertEqual(expression.hour_type, HourType.EVEN)
        self.assertEqual(expression.minute, 15)

    def test_reject_invalid_minute(self) -> None:
        with self.assertRaises(ResetExpressionError):
            ResetWindowParser().parse("L-99")


if __name__ == "__main__":
    unittest.main()
