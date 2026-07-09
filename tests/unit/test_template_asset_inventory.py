from pathlib import Path
import inspect
import tempfile
import unittest

from fc_auto.assets import template_asset_inventory as inventory_module
from fc_auto.assets.template_asset_inventory import (
    ExpectedTemplateAsset,
    TemplateAssetInventory,
    expected_template_assets,
)
from fc_auto.domain.errors import AssetValidationError


class TemplateAssetInventoryTests(unittest.TestCase):
    def test_expected_template_list_includes_required_core_templates(self) -> None:
        required_names = {template.filename for template in expected_template_assets() if template.required}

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
            required_names,
        )

    def test_expected_template_list_includes_optional_support_templates(self) -> None:
        optional_names = {template.filename for template in expected_template_assets() if not template.required}

        self.assertIn("favorite_list_area.png", optional_names)
        self.assertIn("buy_max_price_label_or_region.png", optional_names)
        self.assertIn("buy_order_table_last_row.png", optional_names)
        self.assertIn("sell_min_price_label_or_region.png", optional_names)
        self.assertIn("sell_order_table_first_row.png", optional_names)
        self.assertIn("success_popup.png", optional_names)
        self.assertIn("error_popup.png", optional_names)

    def test_popup_templates_are_optional_future_assets(self) -> None:
        popup_templates = {
            template.filename: template
            for template in expected_template_assets()
            if template.filename in {"success_popup.png", "error_popup.png"}
        }

        self.assertEqual({"success_popup.png", "error_popup.png"}, set(popup_templates))
        self.assertTrue(all(template.group == "popup" for template in popup_templates.values()))
        self.assertTrue(all(not template.required for template in popup_templates.values()))

    def test_inventory_reports_missing_required_templates(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            report = TemplateAssetInventory(base_dir=tmp_dir).inspect()

        self.assertFalse(report.ready)
        self.assertEqual("incomplete", report.status)
        self.assertTrue(all(item.status == "missing" for item in report.missing_required()))
        self.assertIn("Required core template assets", report.message)

    def test_inventory_reports_present_templates_using_temporary_files(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            base_dir = Path(tmp_dir)
            template = ExpectedTemplateAsset("buy_button", "buy_button.png", "buy", True)
            (base_dir / template.filename).write_bytes(b"template bytes")

            report = TemplateAssetInventory(base_dir=base_dir, expected_templates=(template,)).inspect()

        self.assertTrue(report.ready)
        self.assertEqual("ready", report.status)
        self.assertEqual("present", report.templates[0].status)
        self.assertEqual(14, report.templates[0].size_bytes)

    def test_readiness_false_when_required_templates_are_missing(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            templates = (
                ExpectedTemplateAsset("buy_button", "buy_button.png", "buy", True),
                ExpectedTemplateAsset("sell_button", "sell_button.png", "sell", True),
            )
            Path(tmp_dir, "buy_button.png").write_bytes(b"present")

            report = TemplateAssetInventory(base_dir=tmp_dir, expected_templates=templates).inspect()

        self.assertFalse(report.ready)
        self.assertEqual(["sell_button.png"], [item.filename for item in report.missing_required()])

    def test_readiness_true_when_all_required_core_templates_are_present(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            base_dir = Path(tmp_dir)
            required_templates = tuple(template for template in expected_template_assets() if template.required)
            for template in required_templates:
                (base_dir / template.filename).write_bytes(b"present")

            report = TemplateAssetInventory(base_dir=base_dir).inspect()

        self.assertTrue(report.ready)
        self.assertEqual("ready", report.status)

    def test_readiness_true_when_required_core_exists_but_popup_templates_missing(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            base_dir = Path(tmp_dir)
            for template in expected_template_assets():
                if template.required:
                    (base_dir / template.filename).write_bytes(b"present")

            report = TemplateAssetInventory(base_dir=base_dir).inspect()

        self.assertTrue(report.ready)
        self.assertEqual("ready", report.status)
        popup_reports = [
            item for item in report.templates if item.filename in {"success_popup.png", "error_popup.png"}
        ]
        self.assertTrue(all(item.status == "missing" for item in popup_reports))
        self.assertTrue(all(not item.required for item in popup_reports))

    def test_readiness_false_when_buy_confirm_button_is_missing(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            base_dir = Path(tmp_dir)
            for template in expected_template_assets():
                if template.required and template.filename != "buy_confirm_button.png":
                    (base_dir / template.filename).write_bytes(b"present")

            report = TemplateAssetInventory(base_dir=base_dir).inspect()

        self.assertFalse(report.ready)
        self.assertEqual(["buy_confirm_button.png"], [item.filename for item in report.missing_required()])

    def test_readiness_false_when_sell_confirm_button_is_missing(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            base_dir = Path(tmp_dir)
            for template in expected_template_assets():
                if template.required and template.filename != "sell_confirm_button.png":
                    (base_dir / template.filename).write_bytes(b"present")

            report = TemplateAssetInventory(base_dir=base_dir).inspect()

        self.assertFalse(report.ready)
        self.assertEqual(["sell_confirm_button.png"], [item.filename for item in report.missing_required()])

    def test_optional_missing_templates_do_not_block_readiness(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            base_dir = Path(tmp_dir)
            templates = (
                ExpectedTemplateAsset("buy_button", "buy_button.png", "buy", True),
                ExpectedTemplateAsset("favorite_row_1", "favorite_row_1.png", "favorite", False),
            )
            (base_dir / "buy_button.png").write_bytes(b"present")

            report = TemplateAssetInventory(base_dir=base_dir, expected_templates=templates).inspect()

        self.assertTrue(report.ready)
        optional_report = next(item for item in report.templates if item.filename == "favorite_row_1.png")
        self.assertEqual("missing", optional_report.status)
        self.assertFalse(optional_report.required)

    def test_optional_missing_popup_templates_do_not_block_readiness(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            base_dir = Path(tmp_dir)
            templates = (
                ExpectedTemplateAsset("buy_button", "buy_button.png", "buy", True),
                ExpectedTemplateAsset("success_popup", "success_popup.png", "popup", False),
                ExpectedTemplateAsset("error_popup", "error_popup.png", "popup", False),
            )
            (base_dir / "buy_button.png").write_bytes(b"present")

            report = TemplateAssetInventory(base_dir=base_dir, expected_templates=templates).inspect()

        self.assertTrue(report.ready)
        popup_reports = [item for item in report.templates if item.group == "popup"]
        self.assertTrue(all(item.status == "missing" for item in popup_reports))
        self.assertTrue(all("Optional future popup template" in item.message for item in popup_reports))

    def test_empty_required_template_blocks_readiness(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            template = ExpectedTemplateAsset("buy_button", "buy_button.png", "buy", True)
            Path(tmp_dir, template.filename).write_bytes(b"")

            report = TemplateAssetInventory(base_dir=tmp_dir, expected_templates=(template,)).inspect()

        self.assertFalse(report.ready)
        self.assertEqual("empty", report.templates[0].status)

    def test_report_serialization_is_stable(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            report_dict = TemplateAssetInventory(base_dir=tmp_dir).inspect().to_dict()

        self.assertEqual(
            {"base_dir", "ready", "status", "message", "templates", "unexpected_files"},
            set(report_dict),
        )
        self.assertIn("template_id", report_dict["templates"][0])

    def test_invalid_duplicate_template_definition_raises_clear_error(self) -> None:
        templates = (
            ExpectedTemplateAsset("buy_button", "buy_button.png", "buy", True),
            ExpectedTemplateAsset("buy_button", "buy_button_copy.png", "buy", True),
        )

        with self.assertRaisesRegex(AssetValidationError, "Duplicate template asset id"):
            TemplateAssetInventory(expected_templates=templates)

    def test_template_prep_doc_notes_sell_confirm_can_be_ban_label(self) -> None:
        doc_text = Path("docs/13_template_asset_preparation.md").read_text(encoding="utf-8")

        self.assertIn("sell_confirm_button.png", doc_text)
        self.assertIn("Bán", doc_text)
        self.assertIn("not need to contain `Bán cầu thủ`", doc_text)

    def test_template_prep_doc_notes_popup_templates_optional_future(self) -> None:
        doc_text = Path("docs/13_template_asset_preparation.md").read_text(encoding="utf-8")

        self.assertIn("Optional/future popup templates", doc_text)
        self.assertIn("do not block `T-038` readiness", doc_text)

    def test_source_safety_has_no_real_automation_or_ocr_dependencies(self) -> None:
        source = inspect.getsource(inventory_module)
        forbidden_imports = [
            "pyautogui",
            "pynput",
            "paddleocr",
            "pytesseract",
            "mss",
            "cv2",
            "ActionExecutor",
            "template_matcher",
            "popup_detector",
            "subprocess",
            "socket",
            "ctypes",
        ]
        for forbidden in forbidden_imports:
            with self.subTest(forbidden=forbidden):
                self.assertNotIn(forbidden, source)


if __name__ == "__main__":
    unittest.main()
