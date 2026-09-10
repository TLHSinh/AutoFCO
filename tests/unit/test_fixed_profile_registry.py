from __future__ import annotations

from pathlib import Path
import unittest

from fc_auto.window.fixed_profile_registry import FixedProfileRegistry, inspect_profile_geometry
from fc_auto.window.game_window import GameClientBounds, GameWindowCandidate, GameWindowRect
from fc_auto.window.game_window_finder import FakeWindowProvider


def make_registry(*, duplicate_1920: bool = False, duplicate_laptop_nearby: bool = False) -> FixedProfileRegistry:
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
            "digit_template_min_confidence": {
                "buy.max_price": 0.65,
                "sell.min_price": 0.65,
            },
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
            "digit_template_min_confidence": {
                "buy.max_price": 0.5,
                "sell.min_price": 0.5,
            },
        },
    ]
    if duplicate_1920:
        clone = dict(profiles[0])
        clone["profile_id"] = "external_duplicate"
        profiles.append(clone)
    if duplicate_laptop_nearby:
        clone = dict(profiles[1])
        clone["profile_id"] = "laptop_nearby"
        clone["physical_client_width"] = 1604
        clone["physical_client_height"] = 903
        profiles.append(clone)
    return FixedProfileRegistry.from_dict({"version": 1, "profile_size_tolerance_px": 6, "profiles": profiles})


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
    def test_workflow_capabilities_validate_only_reviewed_sell_profile(self) -> None:
        registry = FixedProfileRegistry.load(Path("configs/fixed_profiles/profile_registry.json"))
        statuses = {
            entry.profile_id: entry.workflow_capability_status("favorite_sell")
            for entry in registry.profiles
        }
        self.assertEqual(
            statuses["fc_online_1920x1080_physical_external_scale150"],
            "validated",
        )
        self.assertEqual(
            statuses["fc_online_1600x900_physical_laptop_scale125"],
            "unvalidated",
        )
        external = next(
            entry
            for entry in registry.profiles
            if entry.profile_id == "fc_online_1920x1080_physical_external_scale150"
        )
        evidence = external.metadata["workflow_capability_evidence"]["favorite_sell"]
        self.assertEqual(evidence["monitor_runs_reviewed"], 3)
        self.assertEqual(evidence["accepted_min_price_reads"], 18)
        self.assertEqual(evidence["monitor_warnings_or_errors"], 0)
        for entry in registry.profiles:
            self.assertEqual(entry.workflow_capability_status("favorite_buy"), "validated")
            self.assertEqual(entry.workflow_capability_status("unknown_capability"), "unvalidated")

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
        self.assertEqual(inspection.profile_match_mode, "exact")
        self.assertEqual(
            inspection.selected_profile.metadata["digit_template_min_confidence"]["buy.max_price"],
            0.65,
        )

    def test_exact_1600_physical_match_selects_laptop_profile(self) -> None:
        inspection = inspect_profile_geometry(
            title_contains="FC ONLINE",
            registry=make_registry(),
            coordinate_mode="physical",
            window_provider=FakeWindowProvider([make_window(1600, 900, dpi_scale=1.25)]),
        )
        self.assertEqual(inspection.status, "matched")
        self.assertEqual(inspection.selected_profile.profile_id, "laptop")
        self.assertEqual(inspection.profile_match_mode, "exact")
        self.assertEqual(
            inspection.selected_profile.metadata["digit_template_min_confidence"]["buy.max_price"],
            0.5,
        )

    def test_near_1600_height_selects_laptop_profile_by_tolerance(self) -> None:
        inspection = inspect_profile_geometry(
            title_contains="FC ONLINE",
            registry=make_registry(),
            coordinate_mode="physical",
            window_provider=FakeWindowProvider([make_window(1600, 901, dpi_scale=1.25)]),
        )
        self.assertEqual(inspection.status, "matched")
        self.assertEqual(inspection.selected_profile.profile_id, "laptop")
        self.assertEqual(inspection.profile_match_mode, "tolerance")
        self.assertEqual((inspection.canonical_physical_client_width, inspection.canonical_physical_client_height), (1600, 900))
        self.assertEqual((inspection.measured_delta_width, inspection.measured_delta_height), (0, 1))

    def test_near_1600_max_positive_tolerance_selects_laptop_profile(self) -> None:
        inspection = inspect_profile_geometry(
            title_contains="FC ONLINE",
            registry=make_registry(),
            coordinate_mode="physical",
            window_provider=FakeWindowProvider([make_window(1600, 906, dpi_scale=1.25)]),
        )
        self.assertEqual(inspection.status, "matched")
        self.assertEqual(inspection.profile_match_mode, "tolerance")

    def test_near_1600_max_negative_tolerance_selects_laptop_profile(self) -> None:
        inspection = inspect_profile_geometry(
            title_contains="FC ONLINE",
            registry=make_registry(),
            coordinate_mode="physical",
            window_provider=FakeWindowProvider([make_window(1594, 894, dpi_scale=1.25)]),
        )
        self.assertEqual(inspection.status, "matched")
        self.assertEqual(inspection.profile_match_mode, "tolerance")

    def test_1600_delta_larger_than_tolerance_rejects(self) -> None:
        for width, height in ((1600, 907), (1593, 900)):
            with self.subTest(size=(width, height)):
                inspection = inspect_profile_geometry(
                    title_contains="FC ONLINE",
                    registry=make_registry(),
                    coordinate_mode="physical",
                    window_provider=FakeWindowProvider([make_window(width, height, dpi_scale=1.25)]),
                )
                self.assertEqual(inspection.status, "no_match")
                self.assertIsNone(inspection.selected_profile)

    def test_near_1920_tolerance_selects_external_profile(self) -> None:
        for width, height in ((1920, 1086), (1914, 1074)):
            with self.subTest(size=(width, height)):
                inspection = inspect_profile_geometry(
                    title_contains="FC ONLINE",
                    registry=make_registry(),
                    coordinate_mode="physical",
                    window_provider=FakeWindowProvider([make_window(width, height, dpi_scale=1.5)]),
                )
                self.assertEqual(inspection.status, "matched")
                self.assertEqual(inspection.selected_profile.profile_id, "external")
                self.assertEqual(inspection.profile_match_mode, "tolerance")

    def test_1920_delta_larger_than_tolerance_rejects(self) -> None:
        inspection = inspect_profile_geometry(
            title_contains="FC ONLINE",
            registry=make_registry(),
            coordinate_mode="physical",
            window_provider=FakeWindowProvider([make_window(1920, 1087, dpi_scale=1.5)]),
        )
        self.assertEqual(inspection.status, "no_match")

    def test_tolerance_match_ambiguous_is_reported(self) -> None:
        inspection = inspect_profile_geometry(
            title_contains="FC ONLINE",
            registry=make_registry(duplicate_laptop_nearby=True),
            coordinate_mode="physical",
            window_provider=FakeWindowProvider([make_window(1602, 902, dpi_scale=1.25)]),
        )
        self.assertEqual(inspection.status, "ambiguous")
        self.assertEqual(inspection.profile_match_mode, "tolerance")
        self.assertIsNone(inspection.selected_profile)

    def test_registry_rejects_tolerance_above_hard_cap(self) -> None:
        with self.assertRaisesRegex(Exception, "between 0 and 6"):
            FixedProfileRegistry.from_dict(
                {
                    "version": 1,
                    "profile_size_tolerance_px": 7,
                    "profiles": [make_registry().profiles[0].to_dict()],
                }
            )

    def test_selected_context_carries_profile_specific_digit_template_thresholds(self) -> None:
        external_context = self.script_context(make_registry().profiles[0])
        laptop_context = self.script_context(make_registry().profiles[1])

        self.assertEqual(external_context.digit_template_confidence_for("buy.max_price"), 0.65)
        self.assertEqual(external_context.digit_template_confidence_for("sell.min_price"), 0.65)
        self.assertEqual(
            external_context.to_dict()["digit_template_min_confidence"]["buy.max_price"],
            0.65,
        )
        self.assertEqual(laptop_context.digit_template_confidence_for("buy.max_price"), 0.5)
        self.assertEqual(laptop_context.digit_template_confidence_for("sell.min_price"), 0.5)
        self.assertEqual(laptop_context.to_dict()["digit_template_min_confidence"]["buy.max_price"], 0.5)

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
        self.assertEqual(inspection.profile_match_mode, "exact")

    def test_no_match_aborts_selection(self) -> None:
        inspection = inspect_profile_geometry(
            title_contains="FC ONLINE",
            registry=make_registry(),
            coordinate_mode="physical",
            window_provider=FakeWindowProvider([make_window(1700, 900)]),
        )
        self.assertEqual(inspection.status, "no_match")
        self.assertEqual((inspection.canonical_physical_client_width, inspection.canonical_physical_client_height), (1600, 900))
        self.assertEqual((inspection.measured_delta_width, inspection.measured_delta_height), (100, 0))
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
