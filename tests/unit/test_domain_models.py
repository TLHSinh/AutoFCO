from datetime import datetime, timedelta
import unittest

from fc_auto.domain.enums import ActionType, SpeedMode
from fc_auto.domain.errors import ConfigValidationError
from fc_auto.domain.models import PlayerProfile, PriceSnapshot
from fc_auto.domain.value_objects import Region, ResetWindow


class DomainModelTests(unittest.TestCase):
    def test_profile_validates_position_and_quantity(self) -> None:
        with self.assertRaises(ConfigValidationError):
            PlayerProfile(
                name="Invalid",
                position=0,
                action_type=ActionType.BUY,
                quantity=1,
                reset_start="L-40",
                reset_end="C-15",
                retry_interval_ms=100,
                max_retry=10,
                speed_mode=SpeedMode.NORMAL,
            )

    def test_region_exposes_bounds(self) -> None:
        region = Region(name="max_price", x=10, y=20, width=30, height=40)

        self.assertEqual(region.right, 40)
        self.assertEqual(region.bottom, 60)

    def test_price_snapshot_validates_confidence(self) -> None:
        with self.assertRaises(ConfigValidationError):
            PriceSnapshot(
                raw_text="140,000B",
                normalized_text="140000",
                numeric_value=140000,
                confidence=1.5,
                region_name="max_price",
                timestamp=datetime.now(),
            )

    def test_reset_window_contains_moment(self) -> None:
        start = datetime(2026, 7, 8, 13, 40)
        window = ResetWindow(start=start, end=start + timedelta(minutes=35))

        self.assertTrue(window.contains(datetime(2026, 7, 8, 14, 0)))


if __name__ == "__main__":
    unittest.main()
