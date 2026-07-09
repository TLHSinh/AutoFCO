from pathlib import Path
import inspect
import importlib.util
import sys
import tempfile
import unittest

from PIL import Image

SCRIPT_PATH = Path("scripts/check_ui_detection.py")
_SPEC = importlib.util.spec_from_file_location("check_ui_detection", SCRIPT_PATH)
if _SPEC is None or _SPEC.loader is None:
    raise RuntimeError("Unable to load scripts/check_ui_detection.py")
check_ui_detection = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = check_ui_detection
_SPEC.loader.exec_module(check_ui_detection)


CORE_TEMPLATE_FILES = (
    "buy_button.png",
    "sell_button.png",
    "buy_window.png",
    "sell_window.png",
    "buy_confirm_button.png",
    "buy_cancel_button.png",
    "sell_confirm_button.png",
    "sell_cancel_button.png",
)


class UiDetectionSmokeScriptTests(unittest.TestCase):
    def test_diagnostic_script_is_importable(self) -> None:
        self.assertTrue(callable(check_ui_detection.main))
        self.assertTrue(callable(check_ui_detection.run_diagnostics))

    def test_script_can_run_against_temporary_generated_images(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            root = Path(tmp_dir)
            template_dir = root / "templates"
            annotated_dir = root / "annotated"
            reference_dir = root / "reference"
            region_config = root / "regions.yaml"
            template_dir.mkdir()
            annotated_dir.mkdir()
            reference_dir.mkdir()
            _write_core_templates(template_dir)
            _write_region_config(region_config)
            _write_generated_screenshots(annotated_dir, annotated=True)

            lines, ready = check_ui_detection.run_diagnostics(
                template_dir=template_dir,
                region_config=region_config,
                reference_dir=reference_dir,
                annotated_dir=annotated_dir,
                threshold=1.0,
            )

        output = "\n".join(lines)
        self.assertTrue(ready)
        self.assertIn("Template readiness: READY", output)
        self.assertIn("favorite_players_page_annotated.png", output)
        self.assertIn("favorite_page: MATCHED", output)
        self.assertIn("buy_confirm_button: MATCHED", output)
        self.assertIn("sell_cancel_button: MATCHED", output)
        self.assertIn("Annotated screenshot matching is diagnostic only", output)

    def test_main_returns_success_for_ready_generated_inputs(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            root = Path(tmp_dir)
            template_dir = root / "templates"
            annotated_dir = root / "annotated"
            reference_dir = root / "reference"
            region_config = root / "regions.yaml"
            template_dir.mkdir()
            annotated_dir.mkdir()
            reference_dir.mkdir()
            _write_core_templates(template_dir)
            _write_region_config(region_config)
            _write_generated_screenshots(annotated_dir, annotated=True)

            exit_code = check_ui_detection.main(
                [
                    "--template-dir",
                    str(template_dir),
                    "--region-config",
                    str(region_config),
                    "--reference-dir",
                    str(reference_dir),
                    "--annotated-dir",
                    str(annotated_dir),
                    "--threshold",
                    "1.0",
                ]
            )

        self.assertEqual(0, exit_code)

    def test_source_safety_has_no_real_automation_or_ocr_dependencies(self) -> None:
        source = inspect.getsource(check_ui_detection)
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


def _write_core_templates(template_dir: Path) -> None:
    for filename in CORE_TEMPLATE_FILES:
        _write_png(template_dir / filename, ((255,),))


def _write_region_config(path: Path) -> None:
    path.write_text(
        "\n".join(
            [
                "regions:",
                "  R04:",
                "    x: 0",
                "    y: 0",
                "    width: 1",
                "    height: 1",
                "    usage: template",
                "  R05:",
                "    x: 2",
                "    y: 0",
                "    width: 1",
                "    height: 1",
                "    usage: template",
                "  B01:",
                "    x: 0",
                "    y: 0",
                "    width: 4",
                "    height: 4",
                "    usage: vision",
                "  B05:",
                "    x: 1",
                "    y: 1",
                "    width: 1",
                "    height: 1",
                "    usage: template",
                "  B06:",
                "    x: 2",
                "    y: 1",
                "    width: 1",
                "    height: 1",
                "    usage: template",
                "  S01:",
                "    x: 0",
                "    y: 0",
                "    width: 4",
                "    height: 4",
                "    usage: vision",
                "  S05:",
                "    x: 1",
                "    y: 1",
                "    width: 1",
                "    height: 1",
                "    usage: template",
                "  S06:",
                "    x: 2",
                "    y: 1",
                "    width: 1",
                "    height: 1",
                "    usage: template",
            ]
        ),
        encoding="utf-8",
    )


def _write_generated_screenshots(directory: Path, *, annotated: bool) -> None:
    suffix = "_annotated" if annotated else ""
    favorite = _blank_pixels(4, 2)
    favorite[0][0] = 255
    favorite[0][2] = 255
    _write_png(directory / f"favorite_players_page{suffix}.png", favorite)

    buy = _blank_pixels(4, 4)
    buy[0][0] = 255
    buy[1][1] = 255
    buy[1][2] = 255
    _write_png(directory / f"buy_player_window{suffix}.png", buy)

    sell = _blank_pixels(4, 4)
    sell[0][0] = 255
    sell[1][1] = 255
    sell[1][2] = 255
    _write_png(directory / f"sell_player_window{suffix}.png", sell)


def _blank_pixels(width: int, height: int) -> list[list[int]]:
    return [[0 for _ in range(width)] for _ in range(height)]


def _write_png(path: Path, pixels) -> None:
    rows = [list(row) for row in pixels]
    image = Image.new("L", (len(rows[0]), len(rows)))
    image.putdata([pixel for row in rows for pixel in row])
    image.save(path)


if __name__ == "__main__":
    unittest.main()
