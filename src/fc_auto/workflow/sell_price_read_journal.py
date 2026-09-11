from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass, field
from datetime import datetime
import json
from pathlib import Path
from typing import Any, Callable, TextIO

from fc_auto.workflow.buy_price_read_journal import resolve_price_read_log_path
from fc_auto.workflow.live_buy_models import LivePriceRead, normalize_reset_window_time


@dataclass(frozen=True, slots=True)
class SellMinPriceReadRecord:
    """One human-readable SELL min-price journal record."""

    record_type: str
    timestamp: datetime
    monotonic_timestamp: float
    run_id: str
    iteration: int
    raw_price: str | None = None
    price_base_value: int | None = None
    last_raw_price: str | None = None
    last_base_value: int | None = None
    read_sequence: int | None = None
    elapsed_monitor_ms: int | None = None
    comparison_result: str | None = None
    confidence: float | None = None
    source: str | None = None
    polling_attempt: int | None = None
    failure_reason: str | None = None
    selection_attempted: bool = False
    selection_click_count: int = 0
    submission_attempted: bool = False
    confirmation_click_count: int = 0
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
            "price_base_value": self.price_base_value,
            "last_raw_price": self.last_raw_price,
            "last_base_value": self.last_base_value,
            "read_sequence": self.read_sequence,
            "elapsed_monitor_ms": self.elapsed_monitor_ms,
            "comparison_result": self.comparison_result,
            "confidence": self.confidence,
            "source": self.source,
            "polling_attempt": self.polling_attempt,
            "failure_reason": self.failure_reason,
            "selection_attempted": self.selection_attempted,
            "selection_click_count": self.selection_click_count,
            "submission_attempted": self.submission_attempted,
            "confirmation_click_count": self.confirmation_click_count,
            "metadata": deepcopy(self.metadata),
        }


@dataclass(frozen=True, slots=True)
class SellPriceReadSummary:
    """Serializable final SELL observability summary."""

    data: dict[str, Any]

    def __post_init__(self) -> None:
        object.__setattr__(self, "data", deepcopy(self.data))

    def to_dict(self) -> dict[str, Any]:
        return deepcopy(self.data)


class SellPriceReadJournal:
    """Writes concise SELL price reads plus detailed timing and final metrics."""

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
        reset_window_start: str | None = None,
        reset_window_end: str | None = None,
        favorite_page_ready_policy: str = "verify",
        after_cancel_click_ms: int | None = None,
        min_price_ocr_source: str = "digit-template",
        max_iterations_user_value: int | None = None,
        max_monitor_seconds_user_value: int | None = None,
    ) -> None:
        self.run_id = run_id
        self.mode = mode
        self.favorite_row = favorite_row
        self.workflow_started_at = workflow_started_at
        self.clock = clock
        self.monotonic = monotonic
        self.console_output = console_output
        self.include_failed_price_reads = include_failed_price_reads
        self.reset_window_start = _normalize_optional_time(reset_window_start, "reset_window_start")
        self.reset_window_end = _normalize_optional_time(reset_window_end, "reset_window_end")
        self.favorite_page_ready_policy = favorite_page_ready_policy
        self.after_cancel_click_ms = after_cancel_click_ms
        self.min_price_ocr_source = min_price_ocr_source
        self.max_iterations_user_value = max_iterations_user_value
        self.max_monitor_seconds_user_value = max_monitor_seconds_user_value
        self.records: list[SellMinPriceReadRecord] = []
        self.summary: SellPriceReadSummary | None = None
        self.read_sequence = 0
        self.failed_ocr_attempts = 0
        self.actual_log_path: Path | None = None
        self._handle: TextIO | None = None
        self._defer_flushes = False
        self._pending_flush = False
        if log_path is not None:
            self.actual_log_path = resolve_price_read_log_path(log_path, run_id=run_id)
            self.actual_log_path.parent.mkdir(parents=True, exist_ok=True)
            self._handle = self.actual_log_path.open("w", encoding="utf-8")

    def close(self) -> None:
        if self._handle is not None:
            self._handle.close()
            self._handle = None

    def defer_flushes(self) -> None:
        self._defer_flushes = True

    def resume_flushes(self, *, flush: bool = True) -> None:
        self._defer_flushes = False
        if flush:
            self.flush()

    def flush(self) -> None:
        if self._handle is not None and self._pending_flush:
            self._handle.flush()
            self._pending_flush = False

    def record_baseline(self, value: LivePriceRead) -> SellMinPriceReadRecord:
        record = self._record(
            record_type="BASELINE",
            iteration=0,
            raw_price=value.raw_text,
            price_base_value=value.base_value,
            confidence=value.confidence,
            source=_source_for(value),
            metadata={"price": value.to_dict()},
        )
        self._write_line(
            f"{_prefix(record)} BASELINE | LastMinPrice={value.raw_text} | "
            f"base={value.base_value} | confidence={_fmt(value.confidence)} | source={record.source}",
            console=True,
        )
        return record

    def record_current(
        self,
        *,
        value: LivePriceRead,
        last_value: LivePriceRead,
        iteration: int,
        elapsed_monitor_ms: int,
        comparison_result: str,
        submission_attempted: bool,
        confirmation_click_count: int,
        metadata: dict[str, Any] | None = None,
    ) -> SellMinPriceReadRecord:
        self.read_sequence += 1
        record = self._record(
            record_type="CURRENT_MIN_PRICE",
            iteration=iteration,
            raw_price=value.raw_text,
            price_base_value=value.base_value,
            last_raw_price=last_value.raw_text,
            last_base_value=last_value.base_value,
            read_sequence=self.read_sequence,
            elapsed_monitor_ms=elapsed_monitor_ms,
            comparison_result=comparison_result,
            confidence=value.confidence,
            source=_source_for(value),
            submission_attempted=submission_attempted,
            confirmation_click_count=confirmation_click_count,
            metadata={"current": value.to_dict(), "last": last_value.to_dict(), **(metadata or {})},
        )
        self._write_line(
            f"{_prefix(record)} READ #{record.read_sequence} | iteration={iteration} | "
            f"CurrentMinPrice={value.raw_text} | base={value.base_value} | "
            f"LastMinPrice={last_value.raw_text} | result={comparison_result} | "
            f"confidence={_fmt(value.confidence)} | source={record.source}",
            console=True,
        )
        return record

    def record_failed_attempt(
        self,
        *,
        iteration: int,
        polling_attempt: int,
        raw_text: str | None,
        failure_reason: str,
        metadata: dict[str, Any] | None = None,
    ) -> SellMinPriceReadRecord:
        self.failed_ocr_attempts += 1
        record = self._record(
            record_type="OCR_ATTEMPT_FAILED",
            iteration=iteration,
            raw_price=raw_text,
            polling_attempt=polling_attempt,
            failure_reason=failure_reason,
            source="digit-template",
            metadata=metadata or {},
        )
        if self.include_failed_price_reads:
            self._write_line(
                f"{_prefix(record)} OCR_ATTEMPT_FAILED | iteration={iteration} | "
                f"attempt={polling_attempt} | raw={raw_text!r} | reason={failure_reason}",
                console=False,
            )
        return record

    def record_selection(
        self,
        *,
        record_type: str,
        value: LivePriceRead,
        iteration: int,
        selection_attempted: bool,
        selection_click_count: int,
        submission_attempted: bool,
        confirmation_click_count: int,
    ) -> SellMinPriceReadRecord:
        record = self._record(
            record_type=record_type,
            iteration=iteration,
            raw_price=value.raw_text,
            price_base_value=value.base_value,
            confidence=value.confidence,
            source=_source_for(value),
            selection_attempted=selection_attempted,
            selection_click_count=selection_click_count,
            submission_attempted=submission_attempted,
            confirmation_click_count=confirmation_click_count,
            metadata={"selected_price": value.to_dict()},
        )
        self._write_line(
            f"{_prefix(record)} {record_type} | SelectedMinPrice={value.raw_text} | "
            f"base={value.base_value} | click_count={selection_click_count}",
            console=record_type == "RESET_MIN_PRICE_CLICKED",
        )
        return record

    def record_timing(
        self,
        *,
        record_type: str,
        iteration: int,
        metadata: dict[str, Any],
        console: bool = False,
    ) -> SellMinPriceReadRecord:
        record = self._record(record_type=record_type, iteration=iteration, metadata=metadata)
        values = " | ".join(f"{key}={value}" for key, value in metadata.items())
        self._write_line(f"{_prefix(record)} {record_type} | {values}", console=console)
        return record

    def write_summary(self, *, workflow_stopped_at: datetime, metrics: dict[str, Any]) -> SellPriceReadSummary:
        data = {
            "run_id": self.run_id,
            "workflow": "sell",
            "mode": self.mode,
            "favorite_row": self.favorite_row,
            "workflow_started_at": self.workflow_started_at.isoformat(),
            "workflow_stopped_at": workflow_stopped_at.isoformat(),
            "reset_window_start": self.reset_window_start,
            "reset_window_end": self.reset_window_end,
            "favorite_page_ready_policy": self.favorite_page_ready_policy,
            "after_cancel_click_ms": self.after_cancel_click_ms,
            "min_price_ocr_source": self.min_price_ocr_source,
            "max_iterations_user_value": self.max_iterations_user_value,
            "max_monitor_seconds_user_value": self.max_monitor_seconds_user_value,
            "total_current_price_reads": self.read_sequence,
            "total_failed_ocr_attempts": self.failed_ocr_attempts,
            **deepcopy(metrics),
        }
        self.summary = SellPriceReadSummary(data)
        self._write_line(_summary_line(data), console=False)
        return self.summary

    def _record(self, *, record_type: str, iteration: int, **values: Any) -> SellMinPriceReadRecord:
        record = SellMinPriceReadRecord(
            record_type=record_type,
            timestamp=self.clock(),
            monotonic_timestamp=self.monotonic(),
            run_id=self.run_id,
            iteration=iteration,
            **values,
        )
        self.records.append(record)
        return record

    def _write_line(self, line: str, *, console: bool) -> None:
        if self._handle is not None:
            self._handle.write(line + "\n")
            if self._defer_flushes:
                self._pending_flush = True
            else:
                self._handle.flush()
        if console and self.console_output is not None:
            self.console_output(_console_line(line))


def _normalize_optional_time(value: str | None, field_name: str) -> str | None:
    if value is None:
        return None
    return normalize_reset_window_time(value, field_name=field_name)[0]


def _source_for(value: LivePriceRead) -> str:
    source = value.metadata.get("min_price_ocr_source") or value.metadata.get("max_price_ocr_source")
    return str(source or "digit-template")


def _prefix(record: SellMinPriceReadRecord) -> str:
    return f"[{record.timestamp.isoformat(sep=' ', timespec='milliseconds')}]"


def _fmt(value: float | None) -> str:
    return "n/a" if value is None else f"{value:.2f}"


def _summary_line(data: dict[str, Any]) -> str:
    lines = ["SUMMARY"]
    for key, value in data.items():
        rendered = json.dumps(value, ensure_ascii=True, sort_keys=True) if isinstance(value, (dict, list)) else value
        lines.append(f"{_pascal_case(key)}={rendered}")
    return "\n".join(lines)


def _pascal_case(value: str) -> str:
    return "".join(part[:1].upper() + part[1:] for part in value.split("_"))


def _console_line(line: str) -> str:
    timestamp = line.split("]", 1)[0].replace("[", "")
    try:
        time_part = datetime.fromisoformat(timestamp).strftime("%H:%M:%S.%f")[:-3]
    except ValueError:
        time_part = timestamp
    if "BASELINE |" in line:
        price = line.split("LastMinPrice=", 1)[1].split(" |", 1)[0]
        return f"[{time_part}] BASELINE - LastMinPrice={price}"
    if "READ #" in line:
        number = line.split("READ #", 1)[1].split(" |", 1)[0]
        price = line.split("CurrentMinPrice=", 1)[1].split(" |", 1)[0]
        result = line.split("result=", 1)[1].split(" |", 1)[0]
        return f"[{time_part}] READ #{number} - CurrentMinPrice={price} - {result}"
    if "RESET_MIN_PRICE_CLICKED |" in line:
        price = line.split("SelectedMinPrice=", 1)[1].split(" |", 1)[0]
        return f"[{time_part}] RESET_MIN_PRICE_CLICKED - SelectedMinPrice={price}"
    return line
