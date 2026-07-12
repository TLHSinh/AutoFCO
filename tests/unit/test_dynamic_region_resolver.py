from __future__ import annotations

from pathlib import Path
import tempfile
import unittest

from fc_auto.capture.dynamic_region_resolver import (
    DynamicRegionResolver,
    DynamicRegionResolverError,
    LiveAnchor,
    StaticReferenceAnchorStrategy,
    parse_live_parent_spec,
    write_resolution_overlay_svg,
)
from fc_auto.safety.region_guard import SafeRegion


def sample_regions() -> dict[str, SafeRegion]:
    return {
        "B01": SafeRegion("B01", 100, 100, 400, 300),
        "B02": SafeRegion("B02", 140, 130, 80, 30),
        "B03": SafeRegion("B03", 160, 190, 100, 30),
        "B08": SafeRegion("B08", 200, 340, 180, 40),
        "S01": SafeRegion("S01", 600, 100, 400, 300),
        "S02": SafeRegion("S02", 640, 130, 80, 30),
        "S03": SafeRegion("S03", 660, 190, 100, 30),
        "S08": SafeRegion("S08", 700, 340, 180, 40),
    }


class DynamicRegionResolverTests(unittest.TestCase):
    def test_transform_child_region_with_same_size_parent(self) -> None:
        resolver = DynamicRegionResolver(sample_regions())

        result = resolver.resolve_child("B01", "B02", LiveAnchor("B01", 100, 100, 400, 300))

        self.assertEqual(result.resolved_region.x, 140)
        self.assertEqual(result.resolved_region.y, 130)
        self.assertEqual(result.resolved_region.width, 80)
        self.assertEqual(result.resolved_region.height, 30)
        self.assertFalse(result.resolved_region.clamped)

    def test_transform_child_region_with_moved_parent(self) -> None:
        resolver = DynamicRegionResolver(sample_regions())

        result = resolver.resolve_child("B01", "B02", LiveAnchor("B01", 300, 250, 400, 300))

        self.assertEqual(result.resolved_region.x, 340)
        self.assertEqual(result.resolved_region.y, 280)

    def test_transform_child_region_with_scaled_parent(self) -> None:
        resolver = DynamicRegionResolver(sample_regions())

        result = resolver.resolve_child("B01", "B02", LiveAnchor("B01", 100, 100, 800, 600))

        self.assertEqual(result.resolved_region.x, 180)
        self.assertEqual(result.resolved_region.y, 160)
        self.assertEqual(result.resolved_region.width, 160)
        self.assertEqual(result.resolved_region.height, 60)
        self.assertEqual(result.resolved_region.scale_x, 2.0)
        self.assertEqual(result.resolved_region.scale_y, 2.0)

    def test_clamp_child_region_inside_live_parent(self) -> None:
        regions = {
            "B01": SafeRegion("B01", 0, 0, 100, 100),
            "B02": SafeRegion("B02", 99, 99, 1, 1),
        }
        resolver = DynamicRegionResolver(regions)

        result = resolver.resolve_child("B01", "B02", LiveAnchor("B01", 0, 0, 1, 1))

        self.assertEqual(result.resolved_region.x, 0)
        self.assertEqual(result.resolved_region.y, 0)
        self.assertTrue(result.resolved_region.clamped)

    def test_invalid_parent_child_relationship_fails_clearly(self) -> None:
        regions = {
            "B01": SafeRegion("B01", 0, 0, 100, 100),
            "B02": SafeRegion("B02", 90, 90, 20, 20),
        }
        resolver = DynamicRegionResolver(regions)

        with self.assertRaisesRegex(DynamicRegionResolverError, "must be inside parent"):
            resolver.resolve_child("B01", "B02", LiveAnchor("B01", 0, 0, 100, 100))

    def test_buy_dynamic_resolution_includes_ocr_children(self) -> None:
        resolver = DynamicRegionResolver(sample_regions())

        report = resolver.resolve_workflow("buy", LiveAnchor("B01", 300, 200, 400, 300))

        self.assertEqual(tuple(result.child_region_id for result in report.results), ("B02", "B03", "B08"))
        self.assertEqual(set(report.resolved_safe_regions()), {"B02", "B03", "B08"})

    def test_sell_dynamic_resolution_includes_ocr_children(self) -> None:
        resolver = DynamicRegionResolver(sample_regions())

        report = resolver.resolve_workflow("sell", LiveAnchor("S01", 900, 200, 400, 300))

        self.assertEqual(tuple(result.child_region_id for result in report.results), ("S02", "S03", "S08"))
        self.assertEqual(set(report.resolved_safe_regions()), {"S02", "S03", "S08"})

    def test_output_serialization_is_stable(self) -> None:
        resolver = DynamicRegionResolver(sample_regions())

        report = resolver.resolve_workflow("buy", LiveAnchor("B01", 300, 200, 400, 300))
        data = report.to_dict()

        self.assertEqual(data["workflow"], "buy")
        self.assertEqual(data["parent_region_id"], "B01")
        self.assertEqual(data["results"][0]["resolved_region"]["region_id"], "B02")
        self.assertTrue(data["metadata"]["dynamic_regions"])

    def test_parse_live_parent_spec(self) -> None:
        region_id, anchor = parse_live_parent_spec("B01:300,200,800,600")

        self.assertEqual(region_id, "B01")
        self.assertEqual(anchor.x, 300)
        self.assertEqual(anchor.width, 800)

    def test_static_reference_anchor_strategy_uses_reference_when_no_live_parent_supplied(self) -> None:
        reference = sample_regions()["B01"]

        anchor = StaticReferenceAnchorStrategy().resolve(reference)

        self.assertEqual(anchor.x, reference.x)
        self.assertEqual(anchor.source, "static_reference")

    def test_overlay_svg_is_written_to_requested_directory(self) -> None:
        resolver = DynamicRegionResolver(sample_regions())
        report = resolver.resolve_workflow("buy", LiveAnchor("B01", 300, 200, 400, 300))

        with tempfile.TemporaryDirectory() as temp_dir:
            output_path = write_resolution_overlay_svg((report,), Path(temp_dir))

            self.assertTrue(output_path.exists())
            self.assertEqual(output_path.suffix, ".svg")
            self.assertIn("B02", output_path.read_text(encoding="utf-8"))

    def test_source_safety_has_no_real_automation_dependencies(self) -> None:
        source = Path("src/fc_auto/capture/dynamic_region_resolver.py").read_text(encoding="utf-8")
        forbidden = (
            "ActionExecutor",
            "pyautogui",
            "pynput",
            "PopupDetector",
            "popup_detector",
            "anti-cheat",
            "process injection",
            "packet",
        )
        for token in forbidden:
            with self.subTest(token=token):
                self.assertNotIn(token, source)


if __name__ == "__main__":
    unittest.main()
