from __future__ import annotations

import importlib
import unittest

from fc_auto.capture.image_frame import ImageFrame
from fc_auto.domain.errors import OcrEngineError
from fc_auto.ocr.paddle_ocr_engine import PaddleOcrEngine


BOX = [[1, 2], [5, 2], [5, 6], [1, 6]]


def make_frame(metadata: dict[str, object] | None = None) -> ImageFrame:
    return ImageFrame(
        data=b"\x00\x00\x00\xff" * 4,
        width=2,
        height=2,
        metadata=metadata or {"source": "unit", "nested": {"value": 1}},
    )


class FakePaddleBackend:
    def __init__(self, output: object) -> None:
        self.output = output
        self.received_input: object | None = None

    def ocr(self, image: object, *, cls: bool = True) -> object:
        self.received_input = image
        if isinstance(image, ImageFrame):
            image.metadata["backend_mutation"] = True
        return self.output


class RaisingPaddleBackend:
    def ocr(self, image: object, *, cls: bool = True) -> object:
        raise RuntimeError("backend exploded")


class PaddleOcrEngineTests(unittest.TestCase):
    def test_module_imports_without_importing_real_paddleocr(self) -> None:
        module = importlib.import_module("fc_auto.ocr.paddle_ocr_engine")

        self.assertTrue(hasattr(module, "PaddleOcrEngine"))

    def test_fake_backend_returns_one_ocr_result(self) -> None:
        backend = FakePaddleBackend([[BOX, ("140,000B", 0.91)]])
        engine = PaddleOcrEngine(backend=backend)

        results = engine.recognize(make_frame(), region_name="max_price_region")

        self.assertEqual(len(results), 1)
        self.assertEqual(results[0].raw_text, "140,000B")
        self.assertEqual(results[0].normalized_text, "140,000B")
        self.assertEqual(results[0].confidence, 0.91)

    def test_fake_backend_returns_multiple_ocr_results(self) -> None:
        backend = FakePaddleBackend(
            [
                [BOX, ("140,000B", 0.91)],
                [[[10, 10], [20, 10], [20, 18], [10, 18]], ("114000B", 0.87)],
            ]
        )
        engine = PaddleOcrEngine(backend=backend)

        results = engine.recognize(make_frame(), region_name="max_price_region")

        self.assertEqual([result.raw_text for result in results], ["140,000B", "114000B"])

    def test_empty_backend_output_returns_empty_list(self) -> None:
        engine = PaddleOcrEngine(backend=FakePaddleBackend([]))

        self.assertEqual(engine.recognize(make_frame(), region_name="max_price_region"), [])

    def test_region_name_is_preserved(self) -> None:
        engine = PaddleOcrEngine(backend=FakePaddleBackend([[BOX, ("text", 0.8)]]))

        result = engine.recognize(make_frame(), region_name=" max_price_region ")[0]

        self.assertEqual(result.region_name, "max_price_region")

    def test_engine_name_is_paddleocr(self) -> None:
        engine = PaddleOcrEngine(backend=FakePaddleBackend([[BOX, ("text", 0.8)]]))

        result = engine.recognize(make_frame(), region_name="max_price_region")[0]

        self.assertEqual(result.engine_name, "paddleocr")

    def test_confidence_zero_to_one_is_preserved(self) -> None:
        engine = PaddleOcrEngine(backend=FakePaddleBackend([[BOX, ("text", 0.5)]]))

        result = engine.recognize(make_frame(), region_name="max_price_region")[0]

        self.assertEqual(result.confidence, 0.5)

    def test_confidence_zero_to_one_hundred_is_normalized(self) -> None:
        engine = PaddleOcrEngine(backend=FakePaddleBackend([[BOX, ("text", 87.5)]]))

        result = engine.recognize(make_frame(), region_name="max_price_region")[0]

        self.assertEqual(result.confidence, 0.875)

    def test_missing_confidence_raises_clear_ocr_engine_error(self) -> None:
        engine = PaddleOcrEngine(backend=FakePaddleBackend([[BOX, ("text", None)]]))

        with self.assertRaisesRegex(OcrEngineError, "missing confidence"):
            engine.recognize(make_frame(), region_name="max_price_region")

    def test_backend_exception_raises_clear_ocr_engine_error(self) -> None:
        engine = PaddleOcrEngine(backend=RaisingPaddleBackend())

        with self.assertRaisesRegex(OcrEngineError, "PaddleOCR backend failed"):
            engine.recognize(make_frame(), region_name="max_price_region")

    def test_frame_metadata_is_not_mutated(self) -> None:
        metadata = {"source": "caller", "nested": {"value": 1}}
        frame = make_frame(metadata=metadata)
        engine = PaddleOcrEngine(backend=FakePaddleBackend([[BOX, ("text", 0.8)]]))

        engine.recognize(frame, region_name="max_price_region")

        self.assertEqual(metadata, {"source": "caller", "nested": {"value": 1}})
        self.assertNotIn("backend_mutation", frame.metadata)

    def test_bounding_box_is_mapped(self) -> None:
        engine = PaddleOcrEngine(backend=FakePaddleBackend([[BOX, ("text", 0.8)]]))

        result = engine.recognize(make_frame(), region_name="max_price_region")[0]

        self.assertEqual(len(result.bounding_boxes), 1)
        self.assertEqual(result.bounding_boxes[0].x, 1)
        self.assertEqual(result.bounding_boxes[0].y, 2)
        self.assertEqual(result.bounding_boxes[0].width, 4)
        self.assertEqual(result.bounding_boxes[0].height, 4)
        self.assertEqual(result.bounding_boxes[0].text, "text")

    def test_dict_backend_output_is_supported(self) -> None:
        engine = PaddleOcrEngine(
            backend=FakePaddleBackend(
                {
                    "rec_texts": ["140,000B"],
                    "rec_scores": [91],
                    "rec_boxes": [BOX],
                }
            )
        )

        result = engine.recognize(make_frame(), region_name="max_price_region")[0]

        self.assertEqual(result.raw_text, "140,000B")
        self.assertEqual(result.confidence, 0.91)


if __name__ == "__main__":
    unittest.main()
