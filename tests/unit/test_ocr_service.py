from __future__ import annotations

import unittest

from fc_auto.capture.image_frame import ImageFrame
from fc_auto.domain.errors import OcrEngineError, OcrServiceError
from fc_auto.ocr.ocr_result import OcrResult
from fc_auto.ocr.ocr_service import OcrService


def make_frame(metadata: dict[str, object] | None = None) -> ImageFrame:
    return ImageFrame(
        data=b"\x00\x00\x00\xff" * 4,
        width=2,
        height=2,
        metadata=metadata or {"source": "unit", "nested": {"value": 1}},
    )


def make_result(
    *,
    text: str = "140,000B",
    confidence: float = 0.9,
    region_name: str = "max_price_region",
    engine_name: str = "primary",
) -> OcrResult:
    return OcrResult(
        raw_text=text,
        normalized_text=text,
        numeric_value=None,
        confidence=confidence,
        region_name=region_name,
        engine_name=engine_name,
    )


class FakeOcrEngine:
    def __init__(
        self,
        results: list[OcrResult] | None = None,
        *,
        error: OcrEngineError | None = None,
    ) -> None:
        self.results = results if results is not None else []
        self.error = error
        self.calls: list[str] = []

    def recognize(self, frame: ImageFrame, *, region_name: str) -> list[OcrResult]:
        self.calls.append(region_name)
        frame.metadata["backend_mutation"] = True
        if self.error is not None:
            raise self.error
        return self.results


class BadReturnEngine:
    def recognize(self, frame: ImageFrame, *, region_name: str) -> object:
        return "not a result list"


class OcrServiceTests(unittest.TestCase):
    def test_primary_engine_success(self) -> None:
        primary = FakeOcrEngine([make_result(engine_name="primary")])
        service = OcrService(primary_engine=primary, confidence_threshold=0.8)

        results = service.recognize(make_frame(), region_name="max_price_region")

        self.assertEqual(results, primary.results)

    def test_primary_engine_receives_region_name(self) -> None:
        primary = FakeOcrEngine([make_result()])
        service = OcrService(primary_engine=primary)

        service.recognize(make_frame(), region_name=" max_price_region ")

        self.assertEqual(primary.calls, ["max_price_region"])

    def test_results_above_threshold_are_returned(self) -> None:
        primary = FakeOcrEngine([make_result(confidence=0.85)])
        fallback = FakeOcrEngine([make_result(engine_name="fallback")])
        service = OcrService(
            primary_engine=primary,
            fallback_engine=fallback,
            confidence_threshold=0.85,
        )

        results = service.recognize(make_frame(), region_name="max_price_region")

        self.assertEqual(results[0].engine_name, "primary")
        self.assertEqual(fallback.calls, [])

    def test_primary_engine_failure_uses_fallback(self) -> None:
        primary = FakeOcrEngine(error=OcrEngineError("primary failed"))
        fallback = FakeOcrEngine([make_result(engine_name="fallback")])
        service = OcrService(primary_engine=primary, fallback_engine=fallback)

        results = service.recognize(make_frame(), region_name="max_price_region")

        self.assertEqual(results[0].engine_name, "fallback")
        self.assertEqual(fallback.calls, ["max_price_region"])

    def test_primary_empty_result_uses_fallback(self) -> None:
        primary = FakeOcrEngine([])
        fallback = FakeOcrEngine([make_result(engine_name="fallback")])
        service = OcrService(primary_engine=primary, fallback_engine=fallback)

        results = service.recognize(make_frame(), region_name="max_price_region")

        self.assertEqual(results[0].engine_name, "fallback")

    def test_primary_low_confidence_result_uses_fallback_when_enabled(self) -> None:
        primary = FakeOcrEngine([make_result(confidence=0.49, engine_name="primary")])
        fallback = FakeOcrEngine([make_result(confidence=0.91, engine_name="fallback")])
        service = OcrService(
            primary_engine=primary,
            fallback_engine=fallback,
            confidence_threshold=0.5,
            fallback_on_low_confidence=True,
        )

        results = service.recognize(make_frame(), region_name="max_price_region")

        self.assertEqual(results[0].engine_name, "fallback")

    def test_primary_low_confidence_result_is_returned_when_fallback_disabled(self) -> None:
        primary = FakeOcrEngine([make_result(confidence=0.49, engine_name="primary")])
        fallback = FakeOcrEngine([make_result(confidence=0.91, engine_name="fallback")])
        service = OcrService(
            primary_engine=primary,
            fallback_engine=fallback,
            confidence_threshold=0.5,
            fallback_on_low_confidence=False,
        )

        results = service.recognize(make_frame(), region_name="max_price_region")

        self.assertEqual(results[0].engine_name, "primary")
        self.assertEqual(fallback.calls, [])

    def test_no_fallback_and_primary_failure_raises_clear_service_error(self) -> None:
        primary = FakeOcrEngine(error=OcrEngineError("primary failed"))
        service = OcrService(primary_engine=primary)

        with self.assertRaisesRegex(OcrServiceError, "Primary OCR engine failed"):
            service.recognize(make_frame(), region_name="max_price_region")

    def test_no_fallback_and_primary_empty_returns_empty_list(self) -> None:
        service = OcrService(primary_engine=FakeOcrEngine([]))

        self.assertEqual(service.recognize(make_frame(), region_name="max_price_region"), [])

    def test_region_name_is_preserved(self) -> None:
        primary = FakeOcrEngine([make_result(region_name="max_price_region")])
        service = OcrService(primary_engine=primary)

        result = service.recognize(make_frame(), region_name="max_price_region")[0]

        self.assertEqual(result.region_name, "max_price_region")

    def test_engine_name_is_preserved(self) -> None:
        primary = FakeOcrEngine([make_result(engine_name="primary_engine")])
        service = OcrService(primary_engine=primary)

        result = service.recognize(make_frame(), region_name="max_price_region")[0]

        self.assertEqual(result.engine_name, "primary_engine")

    def test_frame_metadata_is_not_mutated(self) -> None:
        metadata = {"source": "caller", "nested": {"value": 1}}
        frame = make_frame(metadata=metadata)
        service = OcrService(primary_engine=FakeOcrEngine([make_result()]))

        service.recognize(frame, region_name="max_price_region")

        self.assertEqual(metadata, {"source": "caller", "nested": {"value": 1}})
        self.assertNotIn("backend_mutation", frame.metadata)

    def test_fallback_is_not_called_when_primary_succeeds_above_threshold(self) -> None:
        primary = FakeOcrEngine([make_result(confidence=0.95, engine_name="primary")])
        fallback = FakeOcrEngine([make_result(confidence=0.95, engine_name="fallback")])
        service = OcrService(
            primary_engine=primary,
            fallback_engine=fallback,
            confidence_threshold=0.9,
        )

        service.recognize(make_frame(), region_name="max_price_region")

        self.assertEqual(fallback.calls, [])

    def test_confidence_threshold_boundary_is_inclusive(self) -> None:
        primary = FakeOcrEngine([make_result(confidence=0.75, engine_name="primary")])
        fallback = FakeOcrEngine([make_result(confidence=0.95, engine_name="fallback")])
        service = OcrService(
            primary_engine=primary,
            fallback_engine=fallback,
            confidence_threshold=0.75,
        )

        results = service.recognize(make_frame(), region_name="max_price_region")

        self.assertEqual(results[0].engine_name, "primary")
        self.assertEqual(fallback.calls, [])

    def test_invalid_confidence_threshold_is_rejected(self) -> None:
        with self.assertRaises(OcrServiceError):
            OcrService(primary_engine=FakeOcrEngine(), confidence_threshold=1.1)

    def test_bad_engine_return_type_raises_clear_service_error(self) -> None:
        service = OcrService(primary_engine=BadReturnEngine())  # type: ignore[arg-type]

        with self.assertRaisesRegex(OcrServiceError, "must return a list"):
            service.recognize(make_frame(), region_name="max_price_region")


if __name__ == "__main__":
    unittest.main()
