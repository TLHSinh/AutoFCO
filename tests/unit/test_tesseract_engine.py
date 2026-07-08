from __future__ import annotations

import importlib
import unittest

from fc_auto.capture.image_frame import ImageFrame
from fc_auto.domain.errors import OcrEngineError
from fc_auto.ocr.tesseract_engine import TesseractEngine


def make_frame(metadata: dict[str, object] | None = None) -> ImageFrame:
    return ImageFrame(
        data=b"\x00\x00\x00\xff" * 4,
        width=2,
        height=2,
        metadata=metadata or {"source": "unit", "nested": {"value": 1}},
    )


class FakeTesseractBackend:
    def __init__(self, output: object) -> None:
        self.output = output
        self.received_input: object | None = None

    def image_to_data(
        self,
        image: object,
        *,
        output_type: object = None,
        lang: str | None = None,
        config: str = "",
    ) -> object:
        self.received_input = image
        if isinstance(image, ImageFrame):
            image.metadata["backend_mutation"] = True
        return self.output


class RaisingTesseractBackend:
    def image_to_data(
        self,
        image: object,
        *,
        output_type: object = None,
        lang: str | None = None,
        config: str = "",
    ) -> object:
        raise RuntimeError("backend exploded")


class TesseractEngineTests(unittest.TestCase):
    def test_module_imports_without_importing_real_pytesseract(self) -> None:
        module = importlib.import_module("fc_auto.ocr.tesseract_engine")

        self.assertTrue(hasattr(module, "TesseractEngine"))

    def test_fake_backend_returns_one_ocr_result(self) -> None:
        engine = TesseractEngine(
            backend=FakeTesseractBackend({"text": "140,000B", "confidence": 0.91})
        )

        results = engine.recognize(make_frame(), region_name="max_price_region")

        self.assertEqual(len(results), 1)
        self.assertEqual(results[0].raw_text, "140,000B")
        self.assertEqual(results[0].normalized_text, "140,000B")
        self.assertEqual(results[0].confidence, 0.91)

    def test_fake_backend_returns_multiple_ocr_results(self) -> None:
        engine = TesseractEngine(
            backend=FakeTesseractBackend(
                [
                    {"text": "140,000B", "confidence": 0.91},
                    {"text": "114000B", "confidence": 0.87},
                ]
            )
        )

        results = engine.recognize(make_frame(), region_name="max_price_region")

        self.assertEqual([result.raw_text for result in results], ["140,000B", "114000B"])

    def test_empty_backend_output_returns_empty_list(self) -> None:
        engine = TesseractEngine(backend=FakeTesseractBackend([]))

        self.assertEqual(engine.recognize(make_frame(), region_name="max_price_region"), [])

    def test_region_name_is_preserved(self) -> None:
        engine = TesseractEngine(backend=FakeTesseractBackend({"text": "text", "confidence": 0.8}))

        result = engine.recognize(make_frame(), region_name=" max_price_region ")[0]

        self.assertEqual(result.region_name, "max_price_region")

    def test_engine_name_is_tesseract(self) -> None:
        engine = TesseractEngine(backend=FakeTesseractBackend({"text": "text", "confidence": 0.8}))

        result = engine.recognize(make_frame(), region_name="max_price_region")[0]

        self.assertEqual(result.engine_name, "tesseract")

    def test_confidence_zero_to_one_is_preserved(self) -> None:
        engine = TesseractEngine(backend=FakeTesseractBackend({"text": "text", "confidence": 0.5}))

        result = engine.recognize(make_frame(), region_name="max_price_region")[0]

        self.assertEqual(result.confidence, 0.5)

    def test_confidence_zero_to_one_hundred_is_normalized(self) -> None:
        engine = TesseractEngine(backend=FakeTesseractBackend({"text": "text", "confidence": "87.5"}))

        result = engine.recognize(make_frame(), region_name="max_price_region")[0]

        self.assertEqual(result.confidence, 0.875)

    def test_missing_confidence_raises_clear_ocr_engine_error(self) -> None:
        engine = TesseractEngine(backend=FakeTesseractBackend({"text": "text"}))

        with self.assertRaisesRegex(OcrEngineError, "missing confidence"):
            engine.recognize(make_frame(), region_name="max_price_region")

    def test_backend_exception_raises_clear_ocr_engine_error(self) -> None:
        engine = TesseractEngine(backend=RaisingTesseractBackend())

        with self.assertRaisesRegex(OcrEngineError, "Tesseract backend failed"):
            engine.recognize(make_frame(), region_name="max_price_region")

    def test_frame_metadata_is_not_mutated(self) -> None:
        metadata = {"source": "caller", "nested": {"value": 1}}
        frame = make_frame(metadata=metadata)
        engine = TesseractEngine(backend=FakeTesseractBackend({"text": "text", "confidence": 0.8}))

        engine.recognize(frame, region_name="max_price_region")

        self.assertEqual(metadata, {"source": "caller", "nested": {"value": 1}})
        self.assertNotIn("backend_mutation", frame.metadata)

    def test_tesseract_style_dict_output_is_mapped(self) -> None:
        engine = TesseractEngine(
            backend=FakeTesseractBackend(
                {
                    "text": ["", "140,000B", "114000B"],
                    "conf": ["-1", "91", "87.5"],
                    "left": [0, 1, 10],
                    "top": [0, 2, 12],
                    "width": [0, 4, 8],
                    "height": [0, 5, 9],
                }
            )
        )

        results = engine.recognize(make_frame(), region_name="max_price_region")

        self.assertEqual([result.raw_text for result in results], ["140,000B", "114000B"])
        self.assertEqual(results[0].confidence, 0.91)
        self.assertEqual(results[1].confidence, 0.875)
        self.assertEqual(results[0].bounding_boxes[0].x, 1)
        self.assertEqual(results[0].bounding_boxes[0].y, 2)
        self.assertEqual(results[0].bounding_boxes[0].width, 4)
        self.assertEqual(results[0].bounding_boxes[0].height, 5)


if __name__ == "__main__":
    unittest.main()
