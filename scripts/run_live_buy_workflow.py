from __future__ import annotations

import argparse
from datetime import datetime
import json
import logging
from pathlib import Path
import sys
import time as time_module
from typing import Callable, Sequence
from uuid import uuid4


ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from fc_auto.automation.action_executor import ActionExecutor
from fc_auto.automation.keyboard_controller import KeyboardController
from fc_auto.automation.mouse_controller import MouseController
from fc_auto.automation.real_mouse_backend import WindowsMouseBackend
from fc_auto.automation.safety_controller import SafetyController
from fc_auto.logging_system.log_config import LogConfig
from fc_auto.logging_system.structured_logger import StructuredLogger
from fc_auto.ocr.fixed_coordinate_ocr import FixedCoordinateOcrService
from fc_auto.ocr.ocr_backend_factory import OcrBackendFactory
from fc_auto.safety.safety_policy import SafetyMode, SafetyPolicy
from fc_auto.window.dpi_awareness import DpiAwarenessService
from fc_auto.window.fixed_coordinate_profile import FixedCoordinateProfile
from fc_auto.window.window_provider import WindowsWindowProvider
from fc_auto.workflow.buy_state_verifier import BuyStateVerifier, FixedRegionTemplateReadiness
from fc_auto.workflow.buy_price_read_journal import BuyPriceReadJournal
from fc_auto.workflow.live_buy_models import (
    LiveBuyConfig,
    LiveBuyMode,
    LiveBuySchedule,
    LiveBuyTiming,
    LiveBuyWorkflowError,
)
from fc_auto.workflow.live_buy_workflow import (
    FixedCoordinateLiveBuyOcrReader,
    LiveBuyEventRecorder,
    LiveBuyWorkflow,
)


DEFAULT_PROFILE = Path("configs/fixed_profiles/fc_online_1920x1080_physical.fixed.json")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Controlled real BUY workflow for FC Online.")
    parser.add_argument("--dry-run-info", action="store_true")
    parser.add_argument("--mode", choices=[item.value for item in LiveBuyMode])
    parser.add_argument("--workflow", choices=("buy",), default="buy")
    parser.add_argument("--enable-real-actions", action="store_true")
    parser.add_argument("--allow-submit-buy", action="store_true")
    parser.add_argument("--confirm-submit-token")
    parser.add_argument("--favorite-row-index", type=int, default=3)
    parser.add_argument("--start-now", action="store_true")
    parser.add_argument("--reset-at")
    parser.add_argument("--reset-datetime")
    parser.add_argument("--start-before-seconds", type=int, default=60)
    parser.add_argument("--late-start-grace-seconds", type=int, default=10)
    parser.add_argument("--verify-window", action="store_true")
    parser.add_argument("--title-contains", default="FC ONLINE")
    parser.add_argument("--fixed-profile", type=Path, default=DEFAULT_PROFILE)
    parser.add_argument("--coordinate-mode", choices=("physical",), default="physical")
    parser.add_argument("--tolerance-px", type=int, default=5)
    parser.add_argument("--engine", choices=("auto", "tesseract", "paddle", "fake", "none"), default="auto")
    parser.add_argument("--tesseract-cmd")
    parser.add_argument("--success-quantity-less-than", type=int, default=5)
    parser.add_argument("--ocr-retry-limit", type=int, default=3)
    parser.add_argument("--output-json", type=Path)
    parser.add_argument("--log-file", type=Path)
    parser.add_argument("--after-row-select-ms", type=int, default=1000)
    parser.add_argument("--buy-window-open-timeout-ms", type=int, default=4000)
    parser.add_argument("--after-open-click-ms", type=int, default=700)
    parser.add_argument("--after-cancel-click-ms", type=int, default=60)
    parser.add_argument("--after-max-price-click-ms", type=int, default=60)
    parser.add_argument("--after-confirm-click-ms", type=int, default=150)
    parser.add_argument("--favorite-page-timeout-ms", type=int, default=2000)
    parser.add_argument("--ocr-retry-delay-ms", type=int, default=150)
    parser.add_argument("--loop-delay-ms", type=int)
    parser.add_argument("--max-monitor-seconds", type=int)
    parser.add_argument("--max-iterations", type=int)
    parser.add_argument("--foreground-acquire-timeout-ms", type=int, default=10000)
    parser.add_argument("--foreground-poll-ms", type=int, default=100)
    parser.add_argument("--foreground-stable-ms", type=int, default=300)
    parser.add_argument("--price-read-log-file", type=Path)
    parser.add_argument("--include-failed-price-reads", action="store_true")
    parser.add_argument("--price-read-console", action="store_true")
    return parser


def main(
    argv: Sequence[str] | None = None,
    *,
    input_func: Callable[[str], str] = input,
    output: Callable[[str], None] = print,
    workflow_builder: Callable[[argparse.Namespace, bool, str], tuple[LiveBuyWorkflow, StructuredLogger | None]] | None = None,
) -> int:
    args = build_parser().parse_args(argv)
    if args.mode is None:
        _print_guidance(output, dry_run_info=args.dry_run_info)
        return 0
    if not args.verify_window:
        output("NOT_READY: --verify-window is required for click-smoke-test, monitor-test, and execute modes.")
        return 2
    if args.mode == LiveBuyMode.MONITOR_TEST.value and not args.enable_real_actions:
        output("NOT_READY: monitor-test requires --enable-real-actions plus exact interactive arming.")
        return 2
    if args.mode == LiveBuyMode.MONITOR_TEST.value and (args.allow_submit_buy or args.confirm_submit_token):
        output("NOT_READY: monitor-test is non-submit only; submit flags are rejected fail-closed.")
        return 2

    arm_confirmed = False
    if args.enable_real_actions:
        if args.mode == LiveBuyMode.CLICK_SMOKE_TEST.value:
            expected = "ARM CLICK SMOKE TEST"
        elif args.mode == LiveBuyMode.MONITOR_TEST.value:
            expected = "ARM BUY MONITOR TEST"
        else:
            expected = "ARM SINGLE BUY"
        entered = input_func(f"Type exactly '{expected}' to arm real clicks: ")
        if entered != expected:
            output("NOT_READY: interactive arm text did not match; no real clicks were enabled.")
            return 2
        arm_confirmed = True

    run_id = uuid4().hex
    logger: StructuredLogger | None = None
    try:
        builder = workflow_builder or _build_workflow
        workflow, logger = builder(args, arm_confirmed, run_id)
        output(_arming_summary(workflow.config))
        result = workflow.run()
        if args.output_json is not None:
            _write_json(args.output_json, result.to_dict())
            output(f"Output JSON: {args.output_json}")
        journal = getattr(workflow, "price_journal", None)
        if journal is not None and journal.actual_log_path is not None:
            output(f"Price read journal: {journal.actual_log_path}")
        output(
            f"Status: {result.final_state.value}; success={str(result.success).lower()}; "
            f"confirm_click_count={result.submission_guard.confirmation_click_count}"
        )
        output(result.message)
        return 0 if result.success or result.final_state.value == "STOPPED" else 1
    except LiveBuyWorkflowError as exc:
        output(f"NOT_READY: {exc}")
        return 2
    finally:
        if logger is not None:
            logger.close()


def _build_workflow(
    args: argparse.Namespace,
    arm_confirmed: bool,
    run_id: str,
) -> tuple[LiveBuyWorkflow, StructuredLogger | None]:
    loop_delay_ms = args.loop_delay_ms
    max_monitor_seconds = args.max_monitor_seconds
    max_iterations = args.max_iterations
    if args.mode == LiveBuyMode.MONITOR_TEST.value:
        loop_delay_ms = 100 if loop_delay_ms is None else loop_delay_ms
        max_monitor_seconds = 30 if max_monitor_seconds is None else max_monitor_seconds
        max_iterations = 5 if max_iterations is None else max_iterations
    else:
        loop_delay_ms = 20 if loop_delay_ms is None else loop_delay_ms
        max_monitor_seconds = 240 if max_monitor_seconds is None else max_monitor_seconds
        max_iterations = 1000 if max_iterations is None else max_iterations
    schedule = LiveBuySchedule(
        reset_at=args.reset_at,
        reset_datetime=args.reset_datetime,
        start_now=args.start_now,
        start_before_seconds=args.start_before_seconds,
        late_start_grace_seconds=args.late_start_grace_seconds,
    )
    timing = LiveBuyTiming(
        after_row_select_ms=args.after_row_select_ms,
        buy_window_open_timeout_ms=args.buy_window_open_timeout_ms,
        after_open_click_ms=args.after_open_click_ms,
        after_cancel_click_ms=args.after_cancel_click_ms,
        after_max_price_click_ms=args.after_max_price_click_ms,
        after_confirm_click_ms=args.after_confirm_click_ms,
        favorite_page_timeout_ms=args.favorite_page_timeout_ms,
        ocr_retry_delay_ms=args.ocr_retry_delay_ms,
        loop_delay_ms=loop_delay_ms,
        max_monitor_seconds=max_monitor_seconds,
        max_iterations=max_iterations,
        foreground_acquire_timeout_ms=args.foreground_acquire_timeout_ms,
        foreground_poll_ms=args.foreground_poll_ms,
        foreground_stable_ms=args.foreground_stable_ms,
    )
    config = LiveBuyConfig(
        mode=args.mode,
        favorite_row_index=args.favorite_row_index,
        schedule=schedule,
        timing=timing,
        title_contains=args.title_contains,
        tolerance_px=args.tolerance_px,
        success_quantity_less_than=args.success_quantity_less_than,
        ocr_retry_limit=args.ocr_retry_limit,
        enable_real_actions=args.enable_real_actions,
        allow_submit_buy=args.allow_submit_buy,
        confirm_submit_token=args.confirm_submit_token,
        interactive_arm_confirmed=arm_confirmed,
        fixed_profile_path=str(args.fixed_profile),
        coordinate_mode=args.coordinate_mode,
        engine=args.engine,
    )

    dpi_service = DpiAwarenessService()
    dpi_result = dpi_service.request_process_awareness()
    profile = FixedCoordinateProfile.load_from_path(args.fixed_profile)
    profile.validate_fixed_client_profile()
    profile.validate_coordinate_mode(args.coordinate_mode)
    window_provider = WindowsWindowProvider()

    backend_factory = OcrBackendFactory(tesseract_cmd=args.tesseract_cmd)
    backend = backend_factory.create_service(args.engine)
    if not backend.available or backend.ocr_service is None:
        raise LiveBuyWorkflowError(f"OCR backend is unavailable: {backend.status.message}")

    def configured_ocr_service(tesseract_config: str):
        return backend_factory.create_service(
            args.engine,
            tesseract_config=tesseract_config,
        ).ocr_service

    fixed_ocr = FixedCoordinateOcrService(
        profile=profile,
        ocr_service=backend.ocr_service,
        ocr_service_factory=configured_ocr_service,
        window_provider=window_provider,
        selected_engine=backend.selected_engine,
        engine_status=backend.status.to_dict(),
        preprocessing_mode="none",
        coordinate_mode="physical",
        dpi_awareness_service=dpi_service,
        dpi_awareness_result=dpi_result,
        physical_capture_compatible=True,
    )
    readiness = FixedRegionTemplateReadiness(profile=profile)
    verifier = BuyStateVerifier(
        profile=profile,
        window_provider=window_provider,
        title_contains=args.title_contains,
        tolerance_px=args.tolerance_px,
        dpi_awareness_service=dpi_service,
        physical_capture_compatible=True,
        readiness_provider=readiness,
    )

    safety = SafetyController(max_retry=args.max_iterations)
    safety.mark_running(metadata={"run_id": run_id, "workflow": "buy"})
    policy = SafetyPolicy(
        mode=SafetyMode.PRODUCTION if args.enable_real_actions else SafetyMode.MOCK_DRY_RUN,
        production_enabled=args.enable_real_actions,
        allowed_action_types=("click",),
        metadata={"workflow": "buy", "run_id": run_id},
    )
    mouse = MouseController(
        backend=WindowsMouseBackend() if args.enable_real_actions else None,
        dry_run=not args.enable_real_actions,
    )
    executor = ActionExecutor(
        mouse_controller=mouse,
        keyboard_controller=KeyboardController(dry_run=True),
        safety_controller=safety,
        safety_policy=policy,
        require_safety_decisions=True,
    )
    log_path = args.log_file or Path("exports/logs") / f"live_buy_{run_id}.log"
    _ensure_non_asset_path(log_path, "log file")
    logger = StructuredLogger(
        name=f"fc_auto.live_buy.{run_id}",
        config=LogConfig(log_dir=log_path.parent, file_name=log_path.name),
    )
    _configure_live_buy_console(logger)
    recorder = LiveBuyEventRecorder(structured_logger=logger)
    price_journal = BuyPriceReadJournal(
        run_id=run_id,
        mode=args.mode,
        favorite_row=config.row_target_id,
        workflow_started_at=datetime.now().astimezone(),
        clock=lambda: datetime.now().astimezone(),
        monotonic=time_module.monotonic,
        log_path=args.price_read_log_file,
        console_output=print if args.price_read_console else None,
        include_failed_price_reads=args.include_failed_price_reads,
    )
    workflow = LiveBuyWorkflow(
        config=config,
        verifier=verifier,
        ocr_reader=FixedCoordinateLiveBuyOcrReader(
            fixed_ocr,
            title_contains=args.title_contains,
            tolerance_px=args.tolerance_px,
        ),
        action_executor=executor,
        recorder=recorder,
        stop_requested=lambda: not safety.can_execute_action(),
        run_id=run_id,
        price_journal=price_journal,
    )
    return (workflow, logger)


def _arming_summary(config: LiveBuyConfig) -> str:
    action_mode = "REAL NON-SUBMIT CLICKS ENABLED" if config.enable_real_actions else "DRY-RUN WOULD_CLICK"
    submit_mode = "SINGLE BUY SUBMIT ENABLED" if config.submit_permission else "BUY SUBMIT BLOCKED"
    return (
        "Live BUY arming summary\n"
        f"mode: {config.mode.value}\n"
        f"actions: {action_mode}\n"
        f"submission: {submit_mode}\n"
        f"favorite_row: {config.row_target_id}\n"
        f"success_quantity_less_than: {config.success_quantity_less_than}\n"
        "keyboard_price_entry: disabled\n"
        "single_submit_limit: 1 (not configurable)"
    )


def _print_guidance(output: Callable[[str], None], *, dry_run_info: bool) -> None:
    output("Controlled Live BUY Workflow")
    output("Default mode is guidance only: no window enumeration, capture, OCR, click, or typing.")
    output("Only BUY is supported. SELL and keyboard price entry are not implemented.")
    output("Use --mode click-smoke-test, --mode monitor-test, or --mode execute with --verify-window.")
    output("Without --enable-real-actions, click requests are recorded as WOULD_CLICK only.")
    output("Real confirmation additionally requires --allow-submit-buy and token CONFIRM_SINGLE_BUY.")
    if dry_run_info:
        output("click-smoke-test: select row, open BUY, read max price, cancel, stop; never submit.")
        output("monitor-test: select row, baseline read, reopen/read/compare/cancel until reset or limit; never submit.")
        output("execute: baseline, reset monitoring, input verification, one submit, order-row verification.")
        output("monitor-test arming text: ARM BUY MONITOR TEST.")
        output("Real modes require exact interactive console arming text before scheduling begins.")
        output("After arming, manually switch to FC Online; the workflow waits for stable foreground focus.")


def _write_json(path: Path, payload: dict[str, object]) -> None:
    _ensure_non_asset_path(path, "output JSON")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8")


def _ensure_non_asset_path(path: Path, label: str) -> None:
    if "assets" in {part.lower() for part in path.parts}:
        raise LiveBuyWorkflowError(f"{label} must not be written under assets/.")


class _LiveBuyConsoleFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        event_type = str(getattr(record, "event_type", "") or record.getMessage())
        metadata = getattr(record, "metadata", {}) or {}
        if isinstance(metadata, dict):
            target = metadata.get("target_id")
            result = metadata.get("result")
        else:
            target = None
            result = None
        timestamp = datetime.fromtimestamp(record.created).strftime("%H:%M:%S.%f")[:-3]
        detail = str(record.getMessage())
        fragments = [f"[{timestamp}] {event_type}"]
        if target:
            fragments.append(str(target))
        if result:
            fragments.append(str(result))
        if detail and detail != event_type:
            fragments.append(detail)
        return " - ".join(fragments)


def _configure_live_buy_console(logger: StructuredLogger) -> None:
    for handler in logger.logger.handlers:
        if isinstance(handler, logging.StreamHandler) and not isinstance(handler, logging.FileHandler):
            handler.setFormatter(_LiveBuyConsoleFormatter())


if __name__ == "__main__":
    raise SystemExit(main())
