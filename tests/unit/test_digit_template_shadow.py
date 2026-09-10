from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
import unittest

from fc_auto.ocr.digit_template_models import DigitTemplateRecognitionResult
from fc_auto.workflow.digit_template_shadow import (
    DigitTemplateShadowConfig,
    DigitTemplateShadowService,
)
from fc_auto.workflow.live_buy_models import LiveBuyWorkflowError, LivePriceRead


class FakeRecognizer:
    init_count = 0

    def __init__(self, *, results: list[DigitTemplateRecognitionResult], **kwargs) -> None:
        FakeRecognizer.init_count += 1
        self.results = list(results)
        self.calls: list[object] = []
        self.kwargs = kwargs

    def recognize_image(self, image, *, save_debug=None):
        self.calls.append(save_debug)
        if not self.results:
            raise RuntimeError("no fake recognition result")
        return self.results.pop(0)


class RaisingRecognizer(FakeRecognizer):
    def recognize_image(self, image, *, save_debug=None):
        raise RuntimeError("recognizer exploded")


class DigitTemplateShadowTests(unittest.TestCase):
    def setUp(self) -> None:
        FakeRecognizer.init_count = 0
        self.log_path = Path("exports/logs/unit_digit_template_shadow.jsonl")
        self.cleanup_paths: list[Path] = []
        self.services: list[DigitTemplateShadowService] = []

    def tearDown(self) -> None:
        for service in self.services:
            service.close()
        for path in self.cleanup_paths:
            if path.exists():
                path.unlink()

    def test_templates_are_loaded_once_and_agreement_is_written_to_jsonl(self) -> None:
        recognizer = self._service_with_results(
            [
                _recognition("18,900B", 18_900_000_000_000, valid=True),
                _recognition("18,900B", 18_900_000_000_000, valid=True),
            ]
        )
        read = _price("18,900B", 18_900_000_000_000)
        first = recognizer.record_read(read, iteration=0, phase="baseline")
        second = recognizer.record_read(read, iteration=1, phase="current")
        recognizer.close()

        self.assertEqual(FakeRecognizer.init_count, 1)
        self.assertTrue(first.agreement)
        self.assertTrue(second.agreement)
        lines = recognizer.actual_log_path.read_text(encoding="utf-8").strip().splitlines()
        self.assertEqual(len(lines), 2)
        payload = json.loads(lines[0])
        self.assertEqual(payload["digit_template_text"], "18,900B")
        self.assertTrue(payload["agreement"])

    def test_sell_crop_target_can_reuse_buy_glyph_library(self) -> None:
        captured: dict[str, object] = {}

        def factory(**kwargs):
            captured.update(kwargs)
            return FakeRecognizer(results=[])

        service = DigitTemplateShadowService(
            DigitTemplateShadowConfig(
                enabled=True,
                write_log=False,
                target_id="sell.min_price",
                template_target_id="buy.max_price",
            ),
            run_id="sell-template-alias",
            clock=lambda: datetime(2026, 9, 10, tzinfo=timezone.utc),
            monotonic=lambda: 1.0,
            recognizer_factory=factory,
        )
        self.services.append(service)

        self.assertEqual(captured["target_id"], "buy.max_price")
        self.assertEqual(service.config.target_id, "sell.min_price")
        self.assertEqual(service.config.to_dict()["template_target_id"], "buy.max_price")

    def test_conflict_is_recorded_without_mutating_source_read(self) -> None:
        service = self._service_with_results([
            _recognition("19,800B", 19_800_000_000_000, valid=True)
        ])
        source = _price("18,900B", 18_900_000_000_000)
        read = service.record_read(source, iteration=1, phase="current")

        self.assertTrue(read.conflict)
        self.assertFalse(read.agreement)
        self.assertEqual(source.base_value, 18_900_000_000_000)

    def test_no_read_is_recorded_and_debug_saved_only_when_requested(self) -> None:
        service = self._service_with_results(
            [
                _recognition("", None, valid=False, failure_reason="no_foreground"),
                _recognition("", None, valid=False, failure_reason="no_foreground"),
            ],
            save_debug_failures=True,
        )
        read = service.record_read(_price("18,900B", 18_900_000_000_000), iteration=1, phase="current")

        fake = service._recognizer  # type: ignore[attr-defined]
        self.assertTrue(read.no_read)
        self.assertIsNotNone(read.debug_path)
        self.assertIsNone(fake.calls[0])
        self.assertIsNotNone(fake.calls[1])

    def test_failed_reads_do_not_save_debug_without_flag(self) -> None:
        service = self._service_with_results([
            _recognition("", None, valid=False, failure_reason="ambiguous_character")
        ])
        read = service.record_read(_price("18,900B", 18_900_000_000_000), iteration=1, phase="current")
        fake = service._recognizer  # type: ignore[attr-defined]

        self.assertTrue(read.no_read)
        self.assertIsNone(read.debug_path)
        self.assertEqual(fake.calls, [None])

    def test_shadow_errors_are_records_not_workflow_crashes(self) -> None:
        service = DigitTemplateShadowService(
            DigitTemplateShadowConfig(enabled=True, log_file=self.log_path),
            run_id="shadow-error-run",
            clock=_now,
            monotonic=lambda: 1.0,
            recognizer_factory=lambda **kwargs: RaisingRecognizer(results=[], **kwargs),
        )
        self.cleanup_paths.append(service.actual_log_path)
        self.services.append(service)

        read = service.record_read(_price("18,900B", 18_900_000_000_000), iteration=1, phase="current")

        self.assertEqual(read.error, "recognizer exploded")
        self.assertTrue(read.no_read)
        self.assertIn("recognizer exploded", service.actual_log_path.read_text(encoding="utf-8"))

    def test_initialization_failure_fails_explicitly(self) -> None:
        def fail_factory(**kwargs):
            raise RuntimeError("missing templates")

        with self.assertRaisesRegex(LiveBuyWorkflowError, "Digit-template shadow initialization failed"):
            DigitTemplateShadowService(
                DigitTemplateShadowConfig(enabled=True, log_file=self.log_path),
                run_id="bad-init",
                clock=_now,
                monotonic=lambda: 1.0,
                recognizer_factory=fail_factory,
            )

    def _service_with_results(
        self,
        results: list[DigitTemplateRecognitionResult],
        *,
        save_debug_failures: bool = False,
    ) -> DigitTemplateShadowService:
        service = DigitTemplateShadowService(
            DigitTemplateShadowConfig(
                enabled=True,
                log_file=self.log_path,
                save_debug_failures=save_debug_failures,
            ),
            run_id="shadow-run",
            clock=_now,
            monotonic=lambda: 1.0,
            recognizer_factory=lambda **kwargs: FakeRecognizer(results=results, **kwargs),
        )
        self.cleanup_paths.append(service.actual_log_path)
        self.services.append(service)
        return service


def _now() -> datetime:
    return datetime(2026, 7, 13, 10, 30, tzinfo=timezone.utc)


def _recognition(
    text: str,
    base_value: int | None,
    *,
    valid: bool,
    failure_reason: str | None = None,
) -> DigitTemplateRecognitionResult:
    return DigitTemplateRecognitionResult(
        target_id="buy.max_price",
        image_path=None,
        recognized_text=text,
        normalized_base_value=base_value,
        valid=valid,
        confidence=0.95 if valid else 0.0,
        failure_reason=failure_reason,
    )


def _price(raw: str, value: int) -> LivePriceRead:
    return LivePriceRead(
        target_id="buy.max_price",
        raw_text=raw,
        base_value=value,
        parsed_type="price_b_suffix",
        b_value=value // 1_000_000_000,
        crop_frame=((255,),),
    )


if __name__ == "__main__":
    unittest.main()
