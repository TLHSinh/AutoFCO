from pathlib import Path
import inspect
import unittest

from fc_auto.vision import ui_detector_scope as scope_module
from fc_auto.vision.ui_detector_scope import (
    FUTURE_POPUP_TARGETS,
    POPUP_DETECTION_IN_SCOPE,
    REGION_CONSTRAINED_DETECTION_REQUIRED,
    UiDetectionTarget,
    default_ui_detection_targets,
    detection_target_by_id,
    required_region_ids,
    required_template_filenames,
    scope_to_dict,
)


class UiDetectorScopeTests(unittest.TestCase):
    def test_default_scope_lists_required_states_and_controls(self) -> None:
        target_ids = {target.target_id for target in default_ui_detection_targets()}

        self.assertEqual(
            {
                "favorite_page",
                "buy_window",
                "sell_window",
                "buy_open_button",
                "sell_open_button",
                "buy_confirm_button",
                "buy_cancel_button",
                "sell_confirm_button",
                "sell_cancel_button",
            },
            target_ids,
        )

    def test_required_core_template_filenames_are_referenced(self) -> None:
        self.assertEqual(
            {
                "buy_button.png",
                "sell_button.png",
                "buy_window.png",
                "sell_window.png",
                "buy_confirm_button.png",
                "buy_cancel_button.png",
                "sell_confirm_button.png",
                "sell_cancel_button.png",
            },
            set(required_template_filenames()),
        )

    def test_required_search_regions_are_referenced(self) -> None:
        self.assertEqual(
            {"R01", "R04", "R05", "B01", "B05", "B06", "S01", "S05", "S06"},
            set(required_region_ids()),
        )

    def test_popup_detection_is_future_out_of_scope(self) -> None:
        self.assertFalse(POPUP_DETECTION_IN_SCOPE)
        self.assertEqual(("success_popup", "error_popup"), FUTURE_POPUP_TARGETS)
        self.assertNotIn("success_popup.png", required_template_filenames())
        self.assertNotIn("error_popup.png", required_template_filenames())

    def test_region_constrained_detection_is_required(self) -> None:
        self.assertTrue(REGION_CONSTRAINED_DETECTION_REQUIRED)
        for target in default_ui_detection_targets():
            with self.subTest(target=target.target_id):
                self.assertTrue(target.search_region_ids)

    def test_confirm_and_cancel_buttons_have_parent_region_fallbacks(self) -> None:
        self.assertEqual(("R01",), detection_target_by_id("buy_open_button").fallback_region_ids)
        self.assertEqual(("R01",), detection_target_by_id("sell_open_button").fallback_region_ids)
        self.assertEqual(("B01",), detection_target_by_id("buy_confirm_button").fallback_region_ids)
        self.assertEqual(("B01",), detection_target_by_id("buy_cancel_button").fallback_region_ids)
        self.assertEqual(("S01",), detection_target_by_id("sell_confirm_button").fallback_region_ids)
        self.assertEqual(("S01",), detection_target_by_id("sell_cancel_button").fallback_region_ids)

    def test_scope_serialization_is_stable(self) -> None:
        data = scope_to_dict()

        self.assertEqual(
            {
                "region_constrained_detection_required",
                "popup_detection_in_scope",
                "future_popup_targets",
                "targets",
            },
            set(data),
        )
        first_target = data["targets"][0]
        self.assertIn("target_id", first_target)
        self.assertIn("template_filenames", first_target)
        self.assertIn("search_region_ids", first_target)

    def test_unknown_target_lookup_raises_clear_error(self) -> None:
        with self.assertRaisesRegex(ValueError, "Unknown UI detection target"):
            detection_target_by_id("success_popup")

    def test_invalid_target_definition_is_rejected(self) -> None:
        with self.assertRaisesRegex(ValueError, "template_filenames"):
            UiDetectionTarget(
                target_id="broken",
                target_type="state",
                template_filenames=(),
                search_region_ids=("R04",),
            )

        with self.assertRaisesRegex(ValueError, "duplicate"):
            UiDetectionTarget(
                target_id="broken",
                target_type="state",
                template_filenames=("buy_button.png",),
                search_region_ids=("R04", "R04"),
            )

    def test_scope_document_exists_and_explains_context_constraints(self) -> None:
        doc_text = Path("docs/14_ui_detector_scope.md").read_text(encoding="utf-8")

        self.assertIn("region-constrained", doc_text)
        self.assertIn("must not use global whole-screen matching", doc_text)
        self.assertIn("visually identical", doc_text)
        self.assertIn("Popup detection is future/out of scope", doc_text)
        self.assertIn("template is larger than the button region", doc_text)

    def test_scope_document_references_required_templates_and_regions(self) -> None:
        doc_text = Path("docs/14_ui_detector_scope.md").read_text(encoding="utf-8")

        for filename in required_template_filenames():
            with self.subTest(filename=filename):
                self.assertIn(filename, doc_text)
        for region_id in ("R01", "R04", "R05", "B01", "B05", "B06", "S01", "S05", "S06"):
            with self.subTest(region_id=region_id):
                self.assertIn(region_id, doc_text)

    def test_source_safety_has_no_real_automation_or_detection_dependencies(self) -> None:
        source = inspect.getsource(scope_module)
        forbidden = (
            "pyautogui",
            "pynput",
            "paddleocr",
            "pytesseract",
            "mss",
            "ActionExecutor",
            "TemplateMatcher",
            "popup_detector",
            "ReadProcessMemory",
            "CreateRemoteThread",
            "socket",
            "subprocess",
            "ctypes",
        )
        for item in forbidden:
            with self.subTest(forbidden=item):
                self.assertNotIn(item, source)


if __name__ == "__main__":
    unittest.main()
