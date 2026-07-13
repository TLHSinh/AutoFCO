from __future__ import annotations

import unittest

from fc_auto.capture.image_frame import ImageFrame
from fc_auto.ocr.ocr_backend_factory import FakeOcrEngine, OcrBackendFactory
from fc_auto.ocr.ocr_result import OcrResult


def make_frame() -> ImageFrame:
    return ImageFrame(
        data=b"\x00\x00\x00\xff" * 4,
        width=2,
        height=2,
        pixel_format="BGRA",
    )


class StubEngine:
    engine_name = "stub"

    def recognize(self, frame: ImageFrame, *, region_name: str) -> list[OcrResult]:
        return [
            OcrResult(
                raw_text="140,000B",
                normalized_text="140,000B",
                numeric_value=None,
                confidence=0.9,
                region_name=region_name,
                engine_name=self.engine_name,
            )
        ]


class OcrBackendFactoryTests(unittest.TestCase):
    def test_fake_backend_is_available(self) -> None:
        factory = OcrBackendFactory(module_checker=lambda name: False)

        status = factory.status("fake")
        build = factory.create_service("fake")

        self.assertTrue(status.available)
        self.assertTrue(build.available)
        self.assertIsNotNone(build.ocr_service)
        self.assertEqual(build.selected_engine, "fake")

    def test_fake_engine_returns_deterministic_region_text(self) -> None:
        engine = FakeOcrEngine(text_by_region={"B02": "140,000B"})

        result = engine.recognize(make_frame(), region_name="B02")[0]

        self.assertEqual(result.raw_text, "140,000B")
        self.assertEqual(result.engine_name, "fake")

    def test_paddle_unavailable_is_reported_cleanly(self) -> None:
        factory = OcrBackendFactory(module_checker=lambda name: False)

        status = factory.status("paddle")
        build = factory.create_service("paddle")

        self.assertFalse(status.available)
        self.assertFalse(build.available)
        self.assertIsNone(build.ocr_service)
        self.assertIn("missing Python package", status.message)

    def test_tesseract_unavailable_is_reported_cleanly(self) -> None:
        factory = OcrBackendFactory(module_checker=lambda name: False)

        status = factory.status("tesseract")
        build = factory.create_service("tesseract")

        self.assertFalse(status.available)
        self.assertFalse(build.available)
        self.assertIsNone(build.ocr_service)
        self.assertIn("missing Python package", status.message)

    def test_tesseract_python_package_without_native_executable_is_unavailable(self) -> None:
        factory = OcrBackendFactory(
            module_checker=lambda name: name == "pytesseract",
            tesseract_executable_checker=lambda command: False,
        )

        status = factory.status("tesseract")

        self.assertFalse(status.available)
        self.assertIn("native Tesseract executable was not found", status.message)
        self.assertFalse(status.metadata["native_executable"])

    def test_tesseract_explicit_command_can_enable_backend(self) -> None:
        factory = OcrBackendFactory(
            module_checker=lambda name: name == "pytesseract",
            tesseract_executable_checker=lambda command: command == "C:/Tesseract/tesseract.exe",
            tesseract_cmd="C:/Tesseract/tesseract.exe",
            tesseract_engine_factory=lambda: StubEngine(),
        )

        build = factory.create_service("tesseract")

        self.assertTrue(build.available)
        self.assertEqual(build.status.metadata["tesseract_cmd"], "C:/Tesseract/tesseract.exe")

    def test_tesseract_candidate_config_is_applied_lazily(self) -> None:
        factory = OcrBackendFactory(
            module_checker=lambda name: name == "pytesseract",
            tesseract_executable_checker=lambda command: True,
        )

        build = factory.create_service(
            "tesseract",
            tesseract_config="--psm 7 -c tessedit_char_whitelist=0123456789,B",
        )

        self.assertTrue(build.available)
        self.assertIsNotNone(build.ocr_service)
        self.assertEqual(
            build.ocr_service.primary_engine.config,  # type: ignore[union-attr]
            "--psm 7 -c tessedit_char_whitelist=0123456789,B",
        )

    def test_auto_selects_available_mocked_real_backend(self) -> None:
        factory = OcrBackendFactory(
            module_checker=lambda name: name == "paddleocr",
            paddle_engine_factory=lambda: StubEngine(),
        )

        build = factory.create_service("auto")

        self.assertTrue(build.available)
        self.assertEqual(build.requested_engine, "auto")
        self.assertEqual(build.selected_engine, "paddle")
        self.assertIsNotNone(build.ocr_service)

    def test_auto_unavailable_when_real_backends_are_missing(self) -> None:
        factory = OcrBackendFactory(module_checker=lambda name: False)

        build = factory.create_service("auto")

        self.assertFalse(build.available)
        self.assertIsNone(build.ocr_service)
        self.assertIn("could not find", build.status.message)

    def test_status_to_dict_is_stable(self) -> None:
        factory = OcrBackendFactory(module_checker=lambda name: False)

        data = factory.status("none").to_dict()

        self.assertEqual(data["engine"], "none")
        self.assertTrue(data["available"])
        self.assertEqual(data["selected_engine"], "none")

    def test_source_safety_has_no_capture_action_executor_or_input_dependencies(self) -> None:
        from pathlib import Path

        source = Path("src/fc_auto/ocr/ocr_backend_factory.py").read_text(encoding="utf-8")
        forbidden = (
            "ActionExecutor",
            "pyautogui",
            "pynput",
            "mss",
            "capture_full_screen",
            "capture_monitor",
            "PopupDetector",
            "popup_detector",
            "anti-cheat",
        )
        for token in forbidden:
            with self.subTest(token=token):
                self.assertNotIn(token, source)


if __name__ == "__main__":
    unittest.main()
