from __future__ import annotations

from pathlib import Path
import unittest

from fc_auto.window.fixed_profile_registry import FixedProfileRegistry, inspect_profile_geometry
from fc_auto.window.game_window import GameClientBounds, GameWindowCandidate, GameWindowRect
from fc_auto.window.game_window_finder import FakeWindowProvider


def make_registry(*, duplicate_1920: bool = False) -> FixedProfileRegistry:
    profiles = [
        {
            "profile_id": "external",
            "environment_name": "external",
            "logical_client_width": 1280,
            "logical_client_height": 720,
            "physical_client_width": 1920,
            "physical_client_height": 1080,
            "windows_scale_percent": 150,
            "fixed_profile": "configs/fixed_profiles/fc_online_1920x1080_physical.fixed.json",
            "digit_template_dir": "configs/ocr_digit_templates/fc_online_1920x1080_physical/v1",
            "status": "validated",
            "coordinate_mode": "physical",
        },
        {
            "profile_id": "laptop",
            "environment_name": "laptop",
            "logical_client_width": 1280,
            "logical_client_height": 720,
            "physical_client_width": 1600,
            "physical_client_height": 900,
            "windows_scale_percent": 125,
            "fixed_profile": "configs/fixed_profiles/fc_online_1600x900_physical.laptop_1080p_scale125.derived.fixed.json",
            "digit_template_dir": "configs/ocr_digit_templates/fc_online_1600x900_physical/v1",
            "status": "unvalidated",
            "coordinate_mode": "physical",
            "digit_template_min_confidence": {"buy.max_price": 0.5},
        },
    ]
    if duplicate_1920:
        clone = dict(profiles[0])
        clone["profile_id"] = "external_duplicate"
        profiles.append(clone)
    return FixedProfileRegistry.from_dict({"version": 1, "profiles": profiles})


def make_window(width: int, height: int, *, dpi_scale: float = 1.0) -> GameWindowCandidate:
    return GameWindowCandidate(
        hwnd=100,
        title="FC ONLINE",
        class_name="FakeGame",
        process_id=10,
        process_name="game.exe",
        window_rect=GameWindowRect(left=0, top=0, right=width, bottom=height),
        client_bounds=GameClientBounds(
            rect=GameWindowRect(left=0, top=0, right=width, bottom=height),
            origin_x=0,
            origin_y=0,
        ),
        visible=True,
        minimized=False,
        metadata={"dpi_scale": dpi_scale, "hwnd_dpi": int(96 * dpi_scale)},
    )


class FixedProfileRegistryTests(unittest.TestCase):
    def test_registry_loads_valid_entries(self) -> None:
        registry = FixedProfileRegistry.load(Path("configs/fixed_profiles/profile_registry.json"))
        self.assertEqual(registry.version, 1)
        self.assertEqual(len(registry.profiles), 2)

    def test_exact_1920_physical_match_selects_external_profile(self) -> None:
        inspection = inspect_profile_geometry(
            title_contains="FC ONLINE",
            registry=make_registry(),
            coordinate_mode="physical",
            window_provider=FakeWindowProvider([make_window(1920, 1080, dpi_scale=1.5)]),
        )
        self.assertEqual(inspection.status, "matched")
        self.assertEqual(inspection.selected_profile.profile_id, "external")
        self.assertEqual(inspection.physical_size_source, "raw_client_size")

    def test_exact_1600_physical_match_selects_laptop_profile(self) -> None:
        inspection = inspect_profile_geometry(
            title_contains="FC ONLINE",
            registry=make_registry(),
            coordinate_mode="physical",
            window_provider=FakeWindowProvider([make_window(1600, 900, dpi_scale=1.25)]),
        )
        self.assertEqual(inspection.status, "matched")
        self.assertEqual(inspection.selected_profile.profile_id, "laptop")
        self.assertEqual(
            inspection.selected_profile.metadata["digit_template_min_confidence"]["buy.max_price"],
            0.5,
        )

    def test_selected_context_carries_digit_template_threshold(self) -> None:
        entry = make_registry().profiles[1]

        context = self.script_context(entry)

        self.assertEqual(context.digit_template_confidence_for("buy.max_price"), 0.5)
        self.assertEqual(context.to_dict()["digit_template_min_confidence"]["buy.max_price"], 0.5)

    def script_context(self, entry):
        from fc_auto.window.fixed_profile_registry import SelectedProfileContext

        return SelectedProfileContext.from_registry_entry(entry)

    def test_logical_size_with_dpi_scale_estimates_physical_match(self) -> None:
        inspection = inspect_profile_geometry(
            title_contains="FC ONLINE",
            registry=make_registry(),
            coordinate_mode="physical",
            window_provider=FakeWindowProvider([make_window(1280, 720, dpi_scale=1.25)]),
        )
        self.assertEqual(inspection.status, "matched")
        self.assertEqual((inspection.physical_client_width, inspection.physical_client_height), (1600, 900))
        self.assertEqual(inspection.physical_size_source, "logical_client_size_times_dpi_scale")

    def test_no_match_aborts_selection(self) -> None:
        inspection = inspect_profile_geometry(
            title_contains="FC ONLINE",
            registry=make_registry(),
            coordinate_mode="physical",
            window_provider=FakeWindowProvider([make_window(1700, 900)]),
        )
        self.assertEqual(inspection.status, "no_match")
        self.assertIsNone(inspection.selected_profile)

    def test_ambiguous_match_is_reported(self) -> None:
        inspection = inspect_profile_geometry(
            title_contains="FC ONLINE",
            registry=make_registry(duplicate_1920=True),
            coordinate_mode="physical",
            window_provider=FakeWindowProvider([make_window(1920, 1080)]),
        )
        self.assertEqual(inspection.status, "ambiguous")
        self.assertIsNone(inspection.selected_profile)


if __name__ == "__main__":
    unittest.main()
