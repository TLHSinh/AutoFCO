from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, TextIO

from fc_auto.workflow.live_buy_models import LiveBuyWorkflowError, LivePriceRead


_PROTECTED_PATH_PARTS = {"assets", "configs", "src", "tests", "templates"}


@dataclass(frozen=True, slots=True)
class BuyMaxPriceReadRecord:
    record_type: str
    timestamp: datetime
    monotonic_timestamp: float
    run_id: str
    iteration: int
    raw_price: str | None = None
    price_b_value: int | None = None
    price_base_value: int | None = None
    last_raw_price: str | None = None
    last_base_value: int | None = None
    read_sequence: int | None = None
    elapsed_monitor_ms: int | None = None
    comparison_result: str | None = None
    confidence: float | None = None
    preprocess_mode: str | None = None
    ocr_config: str | None = None
    source: str | None = None
    fresh_capture_timestamp: str | None = None
    submission_attempted: bool = False
    confirmation_click_count: int = 0
    polling_attempt: int | None = None
    failure_reason: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        object.__setattr__(self, "metadata", deepcopy(self.metadata))

    def to_dict(self) -> dict[str, Any]:
        return {
            "record_type": self.record_type,
            "timestamp": self.timestamp.isoformat(),
            "monotonic_timestamp": self.monotonic_timestamp,
            "run_id": self.run_id,
            "iteration": self.iteration,
            "raw_price": self.raw_price,
            "price_b_value": self.price_b_value,
            "price_base_value": self.price_base_value,
            "last_raw_price": self.last_raw_price,
            "last_base_value": self.last_base_value,
            "read_sequence": self.read_sequence,
            "elapsed_monitor_ms": self.elapsed_monitor_ms,
            "comparison_result": self.comparison_result,
            "confidence": self.confidence,
            "preprocess_mode": self.preprocess_mode,
            "ocr_config": self.ocr_config,
            "source": self.source,
            "fresh_capture_timestamp": self.fresh_capture_timestamp,
            "submission_attempted": self.submission_attempted,
            "confirmation_click_count": self.confirmation_click_count,
            "polling_attempt": self.polling_attempt,
            "failure_reason": self.failure_reason,
            "metadata": deepcopy(self.metadata),
        }


@dataclass(frozen=True, slots=True)
class BuyPriceReadSummary:
    run_id: str
    mode: str
    favorite_row: str
    workflow_started_at: datetime
    workflow_stopped_at: datetime
    monitoring_started_at: datetime | None
    baseline_raw: str | None
    baseline_base_value: int | None
    total_current_price_reads: int
    total_failed_ocr_attempts: int
    last_current_raw: str | None
    last_current_base_value: int | None
    reset_detected: bool
    reset_detected_at: datetime | None
    reset_iteration: int | None
    final_result: str
    submission_attempted: bool
    confirmation_click_count: int

    def to_dict(self) -> dict[str, Any]:
        return {
            "run_id": self.run_id,
            "mode": self.mode,
            "favorite_row": self.favorite_row,
            "workflow_started_at": self.workflow_started_at.isoformat(),
            "workflow_stopped_at": self.workflow_stopped_at.isoformat(),
            "monitoring_started_at": (
                self.monitoring_started_at.isoformat() if self.monitoring_started_at else None
            ),
            "baseline_raw": self.baseline_raw,
            "baseline_base_value": self.baseline_base_value,
            "total_current_price_reads": self.total_current_price_reads,
            "total_failed_ocr_attempts": self.total_failed_ocr_attempts,
            "last_current_raw": self.last_current_raw,
            "last_current_base_value": self.last_current_base_value,
            "reset_detected": self.reset_detected,
            "reset_detected_at": self.reset_detected_at.isoformat() if self.reset_detected_at else None,
            "reset_iteration": self.reset_iteration,
            "final_result": self.final_result,
            "submission_attempted": self.submission_attempted,
            "confirmation_click_count": self.confirmation_click_count,
        }


class BuyPriceReadJournal:
    def __init__(
        self,
        *,
        run_id: str,
        mode: str,
        favorite_row: str,
        workflow_started_at: datetime,
        clock: Callable[[], datetime],
        monotonic: Callable[[], float],
        log_path: Path | None = None,
        console_output: Callable[[str], None] | None = None,
        include_failed_price_reads: bool = False,
    ) -> None:
        self.run_id = run_id
        self.mode = mode
        self.favorite_row = favorite_row
        self.workflow_started_at = workflow_started_at
        self.clock = clock
        self.monotonic = monotonic
        self.console_output = console_output
        self.include_failed_price_reads = include_failed_price_reads
        self.records: list[BuyMaxPriceReadRecord] = []
        self.summary: BuyPriceReadSummary | None = None
        self.read_sequence = 0
        self.failed_ocr_attempts = 0
        self.actual_log_path: Path | None = None
        self._handle: TextIO | None = None
        if log_path is not None:
            self.actual_log_path = resolve_price_read_log_path(log_path, run_id=run_id)
            self.actual_log_path.parent.mkdir(parents=True, exist_ok=True)
            self._handle = self.actual_log_path.open("w", encoding="utf-8")

    def close(self) -> None:
        if self._handle is not None:
            self._handle.close()
            self._handle = None

    def record_baseline(self, value: LivePriceRead) -> BuyMaxPriceReadRecord:
        record = BuyMaxPriceReadRecord(
            record_type="BASELINE",
            timestamp=self.clock(),
            monotonic_timestamp=self.monotonic(),
            run_id=self.run_id,
            iteration=0,
            raw_price=value.raw_text,
            price_b_value=value.b_value,
            price_base_value=value.base_value,
            confidence=value.confidence,
            preprocess_mode=value.preprocess_mode,
            ocr_config=value.tesseract_config_id,
            source=_source_for(value),
            metadata={"price": value.to_dict()},
        )
        self.records.append(record)
        self._write_line(_baseline_line(record), console=True)
        return record

    def record_current(
        self,
        *,
        value: LivePriceRead,
        last_value: LivePriceRead,
        iteration: int,
        elapsed_monitor_ms: int,
        comparison_result: str,
        fresh_capture_timestamp: str,
        submission_attempted: bool,
        confirmation_click_count: int,
    ) -> BuyMaxPriceReadRecord:
        self.read_sequence += 1
        record = BuyMaxPriceReadRecord(
            record_type="CURRENT_MAX_PRICE",
            timestamp=self.clock(),
            monotonic_timestamp=self.monotonic(),
            run_id=self.run_id,
            iteration=iteration,
            read_sequence=self.read_sequence,
            elapsed_monitor_ms=elapsed_monitor_ms,
            raw_price=value.raw_text,
            price_b_value=value.b_value,
            price_base_value=value.base_value,
            last_raw_price=last_value.raw_text,
            last_base_value=last_value.base_value,
            comparison_result=comparison_result,
            confidence=value.confidence,
            preprocess_mode=value.preprocess_mode,
            ocr_config=value.tesseract_config_id,
            source=_source_for(value),
            fresh_capture_timestamp=fresh_capture_timestamp,
            submission_attempted=submission_attempted,
            confirmation_click_count=confirmation_click_count,
            metadata={"current": value.to_dict(), "last": last_value.to_dict()},
        )
        self.records.append(record)
        self._write_line(_current_line(record), console=True)
        return record

    def record_failed_attempt(
        self,
        *,
        iteration: int,
        polling_attempt: int,
        raw_text: str | None,
        failure_reason: str,
        preprocess_mode: str,
        ocr_config: str | None,
        fresh_capture_timestamp: str,
    ) -> BuyMaxPriceReadRecord:
        self.failed_ocr_attempts += 1
        record = BuyMaxPriceReadRecord(
            record_type="OCR_ATTEMPT_FAILED",
            timestamp=self.clock(),
            monotonic_timestamp=self.monotonic(),
            run_id=self.run_id,
            iteration=iteration,
            raw_price=raw_text,
            preprocess_mode=preprocess_mode,
            ocr_config=ocr_config,
            source="fast" if polling_attempt == 1 else "robust_fallback",
            fresh_capture_timestamp=fresh_capture_timestamp,
            polling_attempt=polling_attempt,
            failure_reason=failure_reason,
        )
        self.records.append(record)
        if self.include_failed_price_reads:
            self._write_line(_failed_line(record), console=False)
        return record

    def write_summary(
        self,
        *,
        workflow_stopped_at: datetime,
        monitoring_started_at: datetime | None,
        baseline: LivePriceRead | None,
        current: LivePriceRead | None,
        reset_detected: bool,
        reset_detected_at: datetime | None,
        reset_iteration: int | None,
        final_result: str,
        submission_attempted: bool,
        confirmation_click_count: int,
    ) -> BuyPriceReadSummary:
        self.summary = BuyPriceReadSummary(
            run_id=self.run_id,
            mode=self.mode,
            favorite_row=self.favorite_row,
            workflow_started_at=self.workflow_started_at,
            workflow_stopped_at=workflow_stopped_at,
            monitoring_started_at=monitoring_started_at,
            baseline_raw=baseline.raw_text if baseline else None,
            baseline_base_value=baseline.base_value if baseline else None,
            total_current_price_reads=self.read_sequence,
            total_failed_ocr_attempts=self.failed_ocr_attempts,
            last_current_raw=current.raw_text if current else None,
            last_current_base_value=current.base_value if current else None,
            reset_detected=reset_detected,
            reset_detected_at=reset_detected_at,
            reset_iteration=reset_iteration,
            final_result=final_result,
            submission_attempted=submission_attempted,
            confirmation_click_count=confirmation_click_count,
        )
        self._write_line(_summary_line(self.summary), console=False)
        return self.summary

    def _write_line(self, line: str, *, console: bool) -> None:
        if self._handle is not None:
            self._handle.write(line + "\n")
            self._handle.flush()
        if console and self.console_output is not None:
            self.console_output(_console_line(line))


def resolve_price_read_log_path(path: Path, *, run_id: str) -> Path:
    candidate = Path(path)
    parts = {part.lower() for part in candidate.parts}
    blocked = parts.intersection(_PROTECTED_PATH_PARTS)
    if blocked:
        raise LiveBuyWorkflowError(
            f"price-read log path must not target protected directories: {', '.join(sorted(blocked))}."
        )
    if not candidate.is_absolute():
        candidate = Path.cwd() / candidate
    root = Path.cwd().resolve()
    resolved = candidate.resolve()
    try:
        resolved.relative_to(root)
    except ValueError as exc:
        raise LiveBuyWorkflowError("price-read log path must be project-local.") from exc
    if resolved.exists():
        resolved = resolved.with_name(f"{resolved.stem}.{run_id}{resolved.suffix}")
    return resolved


def _source_for(value: LivePriceRead) -> str:
    return "robust_fallback" if value.metadata.get("robust_fallback") else "fast"


def _baseline_line(record: BuyMaxPriceReadRecord) -> str:
    return (
        f"[{record.timestamp.isoformat(sep=' ', timespec='milliseconds')}] "
        f"BASELINE | LastMaxPrice={record.raw_price} | base={record.price_base_value} | "
        f"confidence={_fmt(record.confidence)} | source={record.source}"
    )


def _current_line(record: BuyMaxPriceReadRecord) -> str:
    return (
        f"[{record.timestamp.isoformat(sep=' ', timespec='milliseconds')}] "
        f"READ #{record.read_sequence} | iteration={record.iteration} | "
        f"CurrentMaxPrice={record.raw_price} | base={record.price_base_value} | "
        f"LastMaxPrice={record.last_raw_price} | result={record.comparison_result} | "
        f"confidence={_fmt(record.confidence)} | source={record.source}"
    )


def _failed_line(record: BuyMaxPriceReadRecord) -> str:
    return (
        f"[{record.timestamp.isoformat(sep=' ', timespec='milliseconds')}] "
        f"OCR_ATTEMPT_FAILED | iteration={record.iteration} | attempt={record.polling_attempt} | "
        f"raw={record.raw_price!r} | reason={record.failure_reason}"
    )


def _summary_line(summary: BuyPriceReadSummary) -> str:
    return (
        "SUMMARY\n"
        f"RunId={summary.run_id}\n"
        f"Mode={summary.mode}\n"
        f"FavoriteRow={summary.favorite_row}\n"
        f"BaselinePrice={summary.baseline_raw}\n"
        f"TotalCurrentPriceReads={summary.total_current_price_reads}\n"
        f"FailedOcrAttempts={summary.total_failed_ocr_attempts}\n"
        f"LastCurrentMaxPrice={summary.last_current_raw}\n"
        f"ResetDetected={str(summary.reset_detected).lower()}\n"
        f"ResetDetectedAt={summary.reset_detected_at.isoformat() if summary.reset_detected_at else None}\n"
        f"Result={summary.final_result}\n"
        f"SubmissionAttempted={str(summary.submission_attempted).lower()}\n"
        f"ConfirmationClickCount={summary.confirmation_click_count}"
    )


def _console_line(line: str) -> str:
    if "BASELINE |" in line:
        timestamp = line.split("]", 1)[0].replace("[", "")
        time_part = _time_for_console(timestamp)
        price = line.split("LastMaxPrice=", 1)[1].split(" |", 1)[0]
        return f"[{time_part}] BASELINE - LastMaxPrice={price}"
    if "READ #" in line:
        timestamp = line.split("]", 1)[0].replace("[", "")
        time_part = _time_for_console(timestamp)
        prefix = line.split("READ #", 1)[1]
        number = prefix.split(" |", 1)[0]
        price = line.split("CurrentMaxPrice=", 1)[1].split(" |", 1)[0]
        result = line.split("result=", 1)[1].split(" |", 1)[0]
        return f"[{time_part}] READ #{number} - CurrentMaxPrice={price} - {result}"
    return line


def _fmt(value: float | None) -> str:
    return "n/a" if value is None else f"{value:.2f}"


def _time_for_console(timestamp: str) -> str:
    try:
        return datetime.fromisoformat(timestamp).strftime("%H:%M:%S.%f")[:-3]
    except ValueError:
        return timestamp
