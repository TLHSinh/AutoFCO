from __future__ import annotations

import unittest

from fc_auto.ui.live_buy_event_parser import LiveBuyEventParser


class LiveBuyEventParserTests(unittest.TestCase):
    def setUp(self) -> None:
        self.parser = LiveBuyEventParser()

    def test_parses_profile_and_threshold_events(self) -> None:
        profile = self.parser.parse_line(
            "[20:28:03.101] PROFILE_AUTO_DETECTED - profile_id=laptop status=unvalidated"
        )
        threshold = self.parser.parse_line(
            "[20:28:03.102] DIGIT_TEMPLATE_CONFIDENCE_THRESHOLD_SELECTED - "
            "target_id=buy.max_price threshold=0.50"
        )
        self.assertEqual(profile.event_name, "PROFILE_AUTO_DETECTED")
        self.assertEqual(profile.metadata["profile_id"], "laptop")
        self.assertEqual(threshold.target, "buy.max_price")
        self.assertEqual(threshold.metadata["threshold"], 0.5)

    def test_parses_profile_tolerance_event(self) -> None:
        event = self.parser.parse_line(
            "[20:28:03.101] PROFILE_AUTO_MATCH_TOLERANCE - "
            "measured=1600x901 canonical=1600x900 delta_width=0 delta_height=1 tolerance_px=6"
        )

        self.assertEqual(event.event_name, "PROFILE_AUTO_MATCH_TOLERANCE")
        self.assertEqual(event.metadata["measured"], "1600x901")
        self.assertEqual(event.metadata["canonical"], "1600x900")
        self.assertEqual(event.metadata["delta_height"], 1)
        self.assertEqual(event.metadata["tolerance_px"], 6)

    def test_parses_buy_ready_reset_and_confirm(self) -> None:
        for name in ("BUY_WINDOW_READY", "RESET_DETECTED", "BUY_CONFIRM_CLICKED"):
            event = self.parser.parse_line(f"[20:28:03.101] {name} - target_id=buy.max_price")
            self.assertEqual(event.event_name, name)

    def test_parses_final_status_and_confirm_count(self) -> None:
        event = self.parser.parse_line("Status: SUCCESS; success=true; confirm_click_count=1")
        self.assertEqual(event.event_name, "STATUS")
        self.assertEqual(event.status, "SUCCESS")
        self.assertEqual(event.metadata["confirm_click_count"], 1)

    def test_parses_structured_json_without_nested_schema_loss(self) -> None:
        event = self.parser.parse_line(
            '{"event_type":"ORDER_ROW_VERIFIED","message":"ok",'
            '"metadata":{"order_row_quantity":2}}'
        )
        self.assertEqual(event.event_name, "ORDER_ROW_VERIFIED")
        self.assertEqual(event.metadata["order_row_quantity"], 2)


if __name__ == "__main__":
    unittest.main()
