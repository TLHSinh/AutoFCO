from pathlib import Path
import importlib.util
import sys
import unittest

from fc_auto.safety.region_guard import SafeRegion
from fc_auto.vision.template_matcher import TemplateImage, TemplateMatcher
from fc_auto.vision.ui_detector import UIDetector
from fc_auto.vision.ui_detector_scope import UiDetectionTarget

SCRIPT_PATH = Path("scripts/check_ui_detection.py")
_SPEC = importlib.util.spec_from_file_location("check_ui_detection", SCRIPT_PATH)
if _SPEC is None or _SPEC.loader is None:
    raise RuntimeError("Unable to load scripts/check_ui_detection.py")
check_ui_detection = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = check_ui_detection
_SPEC.loader.exec_module(check_ui_detection)
run_diagnostics = check_ui_detection.run_diagnostics


PROJECT_TEMPLATE_DIR = Path("assets/templates/fc_online")
PROJECT_REGION_CONFIG = Path("configs/regions/fc_online_regions.example.yaml")
PROJECT_REFERENCE_DIR = Path("assets/screenshots/reference")
PROJECT_ANNOTATED_DIR = Path("assets/screenshots/annotated")


class UiDetectionSmokeIntegrationTests(unittest.TestCase):
    def test_generated_favorite_page_detection_smoke(self) -> None:
        detector = UIDetector(
            matcher=_FakeMatcher({
                "buy_button.png": TemplateImage("buy_button.png", 1, 1, ((255,),)),
                "sell_button.png": TemplateImage("sell_button.png", 1, 1, ((255,),)),
            }),
            targets=(
                UiDetectionTarget("favorite_page", "state", ("buy_button.png", "sell_button.png"), ("R04", "R05")),
                UiDetectionTarget("buy_open_button", "control", ("buy_button.png",), ("R04",)),
                UiDetectionTarget("sell_open_button", "control", ("sell_button.png",), ("R05",)),
            ),
        )
        target = _target_with_points(4, 2, ((0, 0), (2, 0)))
        regions = {
            "R04": SafeRegion("R04", 0, 0, 1, 1),
            "R05": SafeRegion("R05", 2, 0, 1, 1),
        }

        self.assertTrue(detector.detect("favorite_page", target, regions).matched)
        self.assertTrue(detector.detect("buy_open_button", target, regions).matched)
        self.assertTrue(detector.detect("sell_open_button", target, regions).matched)

    def test_generated_buy_window_detection_smoke(self) -> None:
        detector = UIDetector(
            matcher=_FakeMatcher({
                "buy_window.png": TemplateImage("buy_window.png", 1, 1, ((255,),)),
                "buy_confirm_button.png": TemplateImage("buy_confirm_button.png", 1, 1, ((255,),)),
                "buy_cancel_button.png": TemplateImage("buy_cancel_button.png", 1, 1, ((255,),)),
            }),
            targets=(
                UiDetectionTarget("buy_window", "state", ("buy_window.png",), ("B01",)),
                UiDetectionTarget("buy_confirm_button", "control", ("buy_confirm_button.png",), ("B05",), ("B01",)),
                UiDetectionTarget("buy_cancel_button", "control", ("buy_cancel_button.png",), ("B06",), ("B01",)),
            ),
        )
        target = _target_with_points(4, 4, ((0, 0), (1, 1), (2, 1)))
        regions = {
            "B01": SafeRegion("B01", 0, 0, 4, 4),
            "B05": SafeRegion("B05", 1, 1, 1, 1),
            "B06": SafeRegion("B06", 2, 1, 1, 1),
        }

        self.assertTrue(detector.detect("buy_window", target, regions).matched)
        self.assertTrue(detector.detect("buy_confirm_button", target, regions).matched)
        self.assertTrue(detector.detect("buy_cancel_button", target, regions).matched)

    def test_generated_sell_window_detection_smoke(self) -> None:
        detector = UIDetector(
            matcher=_FakeMatcher({
                "sell_window.png": TemplateImage("sell_window.png", 1, 1, ((255,),)),
                "sell_confirm_button.png": TemplateImage("sell_confirm_button.png", 1, 1, ((255,),)),
                "sell_cancel_button.png": TemplateImage("sell_cancel_button.png", 1, 1, ((255,),)),
            }),
            targets=(
                UiDetectionTarget("sell_window", "state", ("sell_window.png",), ("S01",)),
                UiDetectionTarget("sell_confirm_button", "control", ("sell_confirm_button.png",), ("S05",), ("S01",)),
                UiDetectionTarget("sell_cancel_button", "control", ("sell_cancel_button.png",), ("S06",), ("S01",)),
            ),
        )
        target = _target_with_points(4, 4, ((0, 0), (1, 1), (2, 1)))
        regions = {
            "S01": SafeRegion("S01", 0, 0, 4, 4),
            "S05": SafeRegion("S05", 1, 1, 1, 1),
            "S06": SafeRegion("S06", 2, 1, 1, 1),
        }

        self.assertTrue(detector.detect("sell_window", target, regions).matched)
        self.assertTrue(detector.detect("sell_confirm_button", target, regions).matched)
        self.assertTrue(detector.detect("sell_cancel_button", target, regions).matched)

    def test_generated_button_detection_uses_region_constraints(self) -> None:
        detector = UIDetector(
            matcher=_FakeMatcher({
                "buy_button.png": TemplateImage("buy_button.png", 1, 1, ((255,),)),
            }),
            targets=(
                UiDetectionTarget("buy_open_button", "control", ("buy_button.png",), ("R04",)),
            ),
        )
        target = _target_with_points(4, 1, ((3, 0),))
        result = detector.detect(
            "buy_open_button",
            target,
            {"R04": SafeRegion("R04", 0, 0, 1, 1)},
            threshold=1.0,
        )

        self.assertFalse(result.matched)
        self.assertEqual("R04", result.region_id)

    def test_project_screenshot_diagnostic_is_read_only_when_assets_are_present(self) -> None:
        screenshot_paths = tuple(PROJECT_REFERENCE_DIR.glob("*.png")) + tuple(PROJECT_ANNOTATED_DIR.glob("*.png"))
        stats_before = {path: path.stat().st_mtime_ns for path in screenshot_paths}

        lines, ready = run_diagnostics(
            template_dir=PROJECT_TEMPLATE_DIR,
            region_config=PROJECT_REGION_CONFIG,
            reference_dir=PROJECT_REFERENCE_DIR,
            annotated_dir=PROJECT_ANNOTATED_DIR,
            threshold=0.95,
        )

        stats_after = {path: path.stat().st_mtime_ns for path in screenshot_paths}
        output = "\n".join(lines)
        self.assertTrue(ready)
        self.assertEqual(stats_before, stats_after)
        self.assertIn("Template readiness: READY", output)
        self.assertIn("Annotated screenshot matching is diagnostic only", output)
        self.assertIn("favorite_players_page_annotated.png", output)

    def test_source_safety_has_no_real_automation_or_ocr_dependencies(self) -> None:
        source = Path("scripts/check_ui_detection.py").read_text(encoding="utf-8")
        for forbidden in (
            "pyautogui",
            "pynput",
            "paddleocr",
            "pytesseract",
            "mss",
            "ActionExecutor",
            "popup_detector",
            "ReadProcessMemory",
            "CreateRemoteThread",
            "socket",
            "subprocess",
            "ctypes",
        ):
            with self.subTest(forbidden=forbidden):
                self.assertNotIn(forbidden, source)


class _FakeMatcher:
    def __init__(self, templates: dict[str, TemplateImage]) -> None:
        self.templates = templates
        self.default_threshold = 1.0
        self._matcher = TemplateMatcher(default_threshold=1.0)

    def load_template(self, name):
        return self.templates[name]

    def match(self, target_image, template, *, threshold=None, search_region=None, metadata=None):
        return self._matcher.match(
            target_image,
            template,
            threshold=threshold,
            search_region=search_region,
            metadata=metadata,
        )


def _target_with_points(
    width: int,
    height: int,
    points: tuple[tuple[int, int], ...],
) -> tuple[tuple[int, ...], ...]:
    rows = [[0 for _ in range(width)] for _ in range(height)]
    for x, y in points:
        rows[y][x] = 255
    return tuple(tuple(row) for row in rows)


if __name__ == "__main__":
    unittest.main()
