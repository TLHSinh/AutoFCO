from __future__ import annotations

from contextlib import redirect_stdout
import importlib.util
import inspect
from io import StringIO
from pathlib import Path
import tempfile
import unittest


from fc_auto.assets import template_asset_inventory as inventory_module
from fc_auto.assets.template_asset_inventory import TemplateAssetInventory, expected_template_assets


SCRIPT_PATH = Path("scripts/check_template_assets.py")


def _load_check_script():
    spec = importlib.util.spec_from_file_location("check_template_assets", SCRIPT_PATH)
    if spec is None or spec.loader is None:
        raise AssertionError("Unable to load check_template_assets.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class TemplateAssetReadinessCheckTests(unittest.TestCase):
    def test_readiness_true_when_required_core_templates_are_present(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            base_dir = Path(tmp_dir)
            _write_required_core_templates(base_dir)

            report = TemplateAssetInventory(base_dir=base_dir).inspect()

        self.assertTrue(report.ready)
        self.assertEqual("ready", report.status)

    def test_readiness_false_when_one_required_core_template_is_missing(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            base_dir = Path(tmp_dir)
            _write_required_core_templates(base_dir, skip={"sell_button.png"})

            report = TemplateAssetInventory(base_dir=base_dir).inspect()

        self.assertFalse(report.ready)
        self.assertEqual(["sell_button.png"], [item.filename for item in report.missing_required()])

    def test_readiness_false_when_one_required_core_template_is_empty(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            base_dir = Path(tmp_dir)
            _write_required_core_templates(base_dir)
            (base_dir / "buy_cancel_button.png").write_bytes(b"")

            report = TemplateAssetInventory(base_dir=base_dir).inspect()

        self.assertFalse(report.ready)
        self.assertEqual(["buy_cancel_button.png"], [item.filename for item in report.missing_required()])

    def test_popup_templates_are_optional_future_and_do_not_block_readiness(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            base_dir = Path(tmp_dir)
            _write_required_core_templates(base_dir)
            (base_dir / "success_popup.png").write_bytes(b"")

            report = TemplateAssetInventory(base_dir=base_dir).inspect()

        self.assertTrue(report.ready)
        popup_reports = [
            item for item in report.templates if item.filename in {"success_popup.png", "error_popup.png"}
        ]
        self.assertTrue(all(not item.required for item in popup_reports))

    def test_visually_identical_semantic_templates_are_not_treated_as_invalid(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            base_dir = Path(tmp_dir)
            shared_buy_bytes = b"same visible buy button"
            shared_sell_bytes = b"same visible sell button"
            for template in expected_template_assets():
                if not template.required:
                    continue
                if template.filename in {"buy_button.png", "buy_confirm_button.png"}:
                    content = shared_buy_bytes
                elif template.filename in {"sell_button.png", "sell_confirm_button.png"}:
                    content = shared_sell_bytes
                else:
                    content = f"{template.filename} bytes".encode("utf-8")
                (base_dir / template.filename).write_bytes(content)

            report = TemplateAssetInventory(base_dir=base_dir).inspect()

        self.assertTrue(report.ready)

    def test_check_script_output_includes_readiness_status(self) -> None:
        check_script = _load_check_script()
        with tempfile.TemporaryDirectory() as tmp_dir:
            base_dir = Path(tmp_dir)
            _write_required_core_templates(base_dir)

            output = StringIO()
            with redirect_stdout(output):
                exit_code = check_script.main(["--base-dir", str(base_dir)])

        self.assertEqual(0, exit_code)
        self.assertIn("Readiness: READY", output.getvalue())
        self.assertIn("Missing or invalid required core templates:", output.getvalue())

    def test_check_script_output_mentions_blocked_missing_required_template(self) -> None:
        check_script = _load_check_script()
        with tempfile.TemporaryDirectory() as tmp_dir:
            base_dir = Path(tmp_dir)
            _write_required_core_templates(base_dir, skip={"sell_cancel_button.png"})

            output = StringIO()
            with redirect_stdout(output):
                exit_code = check_script.main(["--base-dir", str(base_dir)])

        self.assertEqual(0, exit_code)
        self.assertIn("Readiness: BLOCKED", output.getvalue())
        self.assertIn("sell_cancel_button.png", output.getvalue())

    def test_check_script_output_notes_identical_looking_semantic_templates_are_allowed(self) -> None:
        check_script = _load_check_script()
        with tempfile.TemporaryDirectory() as tmp_dir:
            base_dir = Path(tmp_dir)
            _write_required_core_templates(base_dir)

            output = StringIO()
            with redirect_stdout(output):
                check_script.main(["--base-dir", str(base_dir)])

        self.assertIn("Identical-looking semantic button templates are allowed", output.getvalue())

    def test_docs_clarify_identical_looking_buttons_have_semantic_roles(self) -> None:
        doc_text = Path("docs/13_template_asset_preparation.md").read_text(encoding="utf-8")

        self.assertIn("visually identical", doc_text)
        self.assertIn("Semantic meaning comes from filename and expected region/window context", doc_text)

    def test_source_safety_has_no_real_automation_or_ocr_dependencies(self) -> None:
        check_script = _load_check_script()
        combined_source = inspect.getsource(check_script) + inspect.getsource(inventory_module)
        forbidden = [
            "pyautogui",
            "pynput",
            "paddleocr",
            "pytesseract",
            "mss",
            "cv2",
            "ActionExecutor",
            "template_matcher",
            "popup_detector",
            "ctypes",
        ]
        for item in forbidden:
            with self.subTest(item=item):
                self.assertNotIn(item, combined_source)


def _write_required_core_templates(base_dir: Path, *, skip: set[str] | None = None) -> None:
    skip = skip or set()
    for template in expected_template_assets():
        if template.required and template.filename not in skip:
            (base_dir / template.filename).write_bytes(f"{template.filename} bytes".encode("utf-8"))


if __name__ == "__main__":
    unittest.main()
