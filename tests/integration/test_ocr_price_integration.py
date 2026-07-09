from __future__ import annotations

import unittest

from fc_auto.capture.image_frame import ImageFrame
from fc_auto.ocr.ocr_result import OcrResult
from fc_auto.ocr.ocr_service import OcrService
from fc_auto.ocr.price_parser import PriceParser


def make_frame() -> ImageFrame:
    return ImageFrame(
        data=b"\x00\x00\x00\xff" * 4,
        width=2,
        height=2,
        metadata={"source": "integration"},
    )


class FakeOcrEngine:
    def __init__(self, raw_text: str, *, confidence: float = 0.93, engine_name: str = "fake") -> None:
        self.raw_text = raw_text
        self.confidence = confidence
        self.engine_name = engine_name
        self.calls: list[str] = []

    def recognize(self, frame: ImageFrame, *, region_name: str) -> list[OcrResult]:
        self.calls.append(region_name)
        return [
            OcrResult(
                raw_text=self.raw_text,
                normalized_text=self.raw_text.strip(),
                numeric_value=None,
                confidence=self.confidence,
                region_name=region_name,
                engine_name=self.engine_name,
                metadata={"frame_source": frame.metadata.get("source")},
            )
        ]


class OcrPriceIntegrationTests(unittest.TestCase):
    def test_fake_ocr_service_result_can_be_parsed_into_numeric_price(self) -> None:
        engine = FakeOcrEngine("Giá tối đa 140,000B")
        service = OcrService(primary_engine=engine, confidence_threshold=0.8)

        results = service.recognize(make_frame(), region_name="max_price")
        price = PriceParser().parse(results[0].raw_text)

        self.assertEqual(engine.calls, ["max_price"])
        self.assertEqual(results[0].region_name, "max_price")
        self.assertEqual(results[0].engine_name, "fake")
        self.assertEqual(results[0].metadata["frame_source"], "integration")
        self.assertEqual(price, 140000000000000)

    def test_low_confidence_primary_result_uses_fallback_before_price_parse(self) -> None:
        primary = FakeOcrEngine("bad 1", confidence=0.2, engine_name="primary")
        fallback = FakeOcrEngine("Giá: 1,200,000 BP", confidence=0.95, engine_name="fallback")
        service = OcrService(
            primary_engine=primary,
            fallback_engine=fallback,
            confidence_threshold=0.8,
            fallback_on_low_confidence=True,
        )

        results = service.recognize(make_frame(), region_name="min_price")
        price = PriceParser().parse(results[0].raw_text)

        self.assertEqual(primary.calls, ["min_price"])
        self.assertEqual(fallback.calls, ["min_price"])
        self.assertEqual(results[0].engine_name, "fallback")
        self.assertEqual(price, 1200000)


if __name__ == "__main__":
    unittest.main()
