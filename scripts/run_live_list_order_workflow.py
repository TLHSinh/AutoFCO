from __future__ import annotations

import argparse
from datetime import datetime
from pathlib import Path
import sys
import time as time_module
from typing import Callable, Sequence
from uuid import uuid4


ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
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
from fc_auto.window.fixed_profile_registry import FixedProfileRegistry
from fc_auto.window.window_provider import WindowsWindowProvider
from fc_auto.workflow.digit_template_shadow import DigitTemplateShadowConfig, DigitTemplateShadowService
from fc_auto.workflow.buy_price_read_journal import BuyPriceReadJournal
from fc_auto.workflow.list_order_state_verifier import ListOrderStateVerifier, ListOrderTemplateReadiness
from fc_auto.workflow.live_buy_models import (
    AdaptivePacingConfig,
    LiveBuySchedule,
    LiveBuyTiming,
    LiveBuyWorkflowError,
    SubmitFastPathConfig,
    normalize_reset_window_time,
)
from fc_auto.workflow.live_list_order_models import (
    CONFIRM_SINGLE_SELL_TOKEN,
    TRUSTED_SELL_MIN_PRICE_CLICK_TOKEN,
    ListOrderMode,
    ListOrderSide,
    LiveListOrderConfig,
)
from fc_auto.workflow.live_list_order_workflow import (
    FixedCoordinateListOrderDigitTemplatePriceReader,
    FixedCoordinateListOrderOcrReader,
    LiveListOrderEventRecorder,
    LiveListOrderWorkflow,
)
from scripts.run_live_buy_workflow import (
    _build_selected_profile_context,
    _ensure_non_asset_path,
    _parse_digit_template_min_confidence_overrides,
    _resolve_digit_template_confidence_thresholds,
    _resolve_profile_and_template_paths,
    _safety_max_retry_for_workflow,
    _validate_profile_against_selected_context,
    _write_json,
    build_parser as build_buy_parser,
)


def build_parser() -> argparse.ArgumentParser:
    parser = build_buy_parser()
    parser.description = "Controlled FC Online List Order BUY/SELL workflow."
    for action in parser._actions:
        if action.dest == "workflow":
            action.choices = ("list-order-buy", "list-order-sell")
            action.default = "list-order-buy"
        elif action.dest == "mode":
            action.choices = tuple(item.value for item in ListOrderMode)
        elif action.dest == "success_quantity_less_than":
            action.default = None
        elif action.dest == "max_price_ocr_source":
            action.default = "digit-template"
    parser.add_argument("--list-order-row-index", type=int, default=1, choices=range(1, 7))
    parser.add_argument("--list-order-hover-delay-ms", type=int, default=20)
    parser.add_argument("--skip-list-order-reorder-readiness", action="store_true")
    parser.add_argument("--allow-submit-sell", action="store_true")
    parser.add_argument("--trusted-min-price-click-token")
    return parser


def main(
    argv: Sequence[str] | None = None,
    *,
    input_func: Callable[[str], str] = input,
    output: Callable[[str], None] = print,
    workflow_builder: Callable[[argparse.Namespace, bool, str], tuple[LiveListOrderWorkflow, StructuredLogger | None]] | None = None,
) -> int:
    args = build_parser().parse_args(argv)
    if args.mode is None:
        _print_guidance(output)
        return 0
    side = _side_from_workflow(args.workflow)
    try:
        _validate_cli(args, side)
    except LiveBuyWorkflowError as exc:
        output(f"NOT_READY: {exc}")
        return 2

    arm_confirmed = False
    if args.enable_real_actions:
        if args.mode == ListOrderMode.MONITOR_TEST.value:
            expected = f"ARM LIST ORDER {side.value.upper()} MONITOR TEST"
        elif args.mode == ListOrderMode.RESET_PRICE_TEST.value:
            expected = f"ARM LIST ORDER {side.value.upper()} RESET PRICE TEST"
        else:
            expected = "ARM SINGLE BUY" if side == ListOrderSide.BUY else "ARM SINGLE SELL"
        if input_func(f"Type exactly '{expected}' to arm real clicks: ") != expected:
            output("NOT_READY: interactive arm text did not match; no real clicks were enabled.")
            return 2
        arm_confirmed = True

    run_id = uuid4().hex
    logger: StructuredLogger | None = None
    try:
        workflow, logger = (workflow_builder or _build_workflow)(args, arm_confirmed, run_id)
        output(_arming_summary(workflow.config))
        result = workflow.run()
        if args.output_json is not None:
            _write_json(args.output_json, result.to_dict())
            output(f"Output JSON: {args.output_json}")
        output(
            f"Status: {result.final_state.value}; success={str(result.success).lower()}; "
            f"confirm_click_count={result.submission_guard['confirmation_click_count']}"
        )
        output(result.message)
        return 0 if result.success or result.final_state.value == "STOPPED" else 1
    except LiveBuyWorkflowError as exc:
        output(f"NOT_READY: {exc}")
        return 2
    finally:
        if logger is not None:
            logger.close()


def _validate_cli(args: argparse.Namespace, side: ListOrderSide) -> None:
    if not args.verify_window:
        raise LiveBuyWorkflowError("--verify-window is required for List Order workflows.")
    if args.max_price_ocr_source != "digit-template":
        raise LiveBuyWorkflowError(
            "List Order live price decisions require digit-template OCR without source-OCR fallback."
        )
    if (args.reset_window_start is None) != (args.reset_window_end is None):
        raise LiveBuyWorkflowError("--reset-window-start and --reset-window-end must be supplied together.")
    if args.reset_window_start is not None and args.reset_window_end is not None:
        args.reset_window_start = normalize_reset_window_time(
            args.reset_window_start,
            field_name="reset_window_start",
        )[0]
        args.reset_window_end = normalize_reset_window_time(
            args.reset_window_end,
            field_name="reset_window_end",
        )[0]
    if not 1 <= args.list_order_row_index <= 6:
        raise LiveBuyWorkflowError("Only List Order rows 1 through 6 are supported.")
    if args.list_order_hover_delay_ms < 0:
        raise LiveBuyWorkflowError("--list-order-hover-delay-ms must be >= 0.")
    if args.submit_fast_path and args.mode != ListOrderMode.EXECUTE.value:
        raise LiveBuyWorkflowError("--submit-fast-path is execute-only.")
    if args.submit_fast_skip_confirm_button_ready and not args.submit_fast_path:
        raise LiveBuyWorkflowError("--submit-fast-skip-confirm-button-ready requires --submit-fast-path.")
    actual_wait = args.submit_fast_after_max_price_click_ms
    if actual_wait is None:
        actual_wait = args.after_max_price_click_ms
    if args.submit_fast_skip_confirm_button_ready and actual_wait < 50 and not args.allow_submit_fast_readiness_skip_under_50ms:
        raise LiveBuyWorkflowError(
            "submit-fast confirm readiness skip with after-max-price-click <50ms requires "
            "--allow-submit-fast-readiness-skip-under-50ms"
        )
    if args.mode != ListOrderMode.EXECUTE.value:
        if not args.enable_real_actions:
            raise LiveBuyWorkflowError(f"{args.mode} requires --enable-real-actions plus exact interactive arming.")
        if args.allow_submit_buy or args.allow_submit_sell or args.confirm_submit_token:
            raise LiveBuyWorkflowError(f"{args.mode} is non-submit; submit flags are rejected fail-closed.")
        return
    if args.allow_unvalidated_profile_diagnostic:
        raise LiveBuyWorkflowError("Execute never allows --allow-unvalidated-profile-diagnostic.")
    if not args.enable_real_actions:
        raise LiveBuyWorkflowError("Execute requires --enable-real-actions.")
    if args.reset_ratio_min is None or args.reset_ratio_max is None:
        raise LiveBuyWorkflowError("Execute requires --reset-ratio-min and --reset-ratio-max.")
    if args.reset_ratio_min <= 0 or args.reset_ratio_max <= 0 or args.reset_ratio_min > args.reset_ratio_max:
        raise LiveBuyWorkflowError("Reset ratio bounds are invalid.")
    if side == ListOrderSide.BUY:
        if not args.allow_submit_buy or args.allow_submit_sell:
            raise LiveBuyWorkflowError("List Order BUY execute requires only --allow-submit-buy.")
        if args.confirm_submit_token != "CONFIRM_SINGLE_BUY":
            raise LiveBuyWorkflowError("List Order BUY execute requires CONFIRM_SINGLE_BUY.")
        if args.trusted_max_price_click_token != "TRUST_BUY_MAX_PRICE_CLICK":
            raise LiveBuyWorkflowError("List Order BUY execute requires TRUST_BUY_MAX_PRICE_CLICK.")
    else:
        if not args.allow_submit_sell or args.allow_submit_buy:
            raise LiveBuyWorkflowError("List Order SELL execute requires only --allow-submit-sell.")
        if args.confirm_submit_token != CONFIRM_SINGLE_SELL_TOKEN:
            raise LiveBuyWorkflowError(f"List Order SELL execute requires {CONFIRM_SINGLE_SELL_TOKEN}.")
        if args.trusted_min_price_click_token != TRUSTED_SELL_MIN_PRICE_CLICK_TOKEN:
            raise LiveBuyWorkflowError(f"List Order SELL execute requires {TRUSTED_SELL_MIN_PRICE_CLICK_TOKEN}.")


def _build_workflow(args: argparse.Namespace, arm_confirmed: bool, run_id: str) -> tuple[LiveListOrderWorkflow, StructuredLogger | None]:
    side = _side_from_workflow(args.workflow)
    reset_window_enabled = args.reset_window_start is not None and args.reset_window_end is not None
    loop_delay_ms = 100 if args.loop_delay_ms is None else args.loop_delay_ms
    max_monitor_seconds = (0 if reset_window_enabled else 30) if args.max_monitor_seconds is None else args.max_monitor_seconds
    max_iterations = (0 if reset_window_enabled else 5) if args.max_iterations is None else args.max_iterations
    dpi_service = DpiAwarenessService()
    dpi_result = dpi_service.request_process_awareness()
    window_provider = WindowsWindowProvider()
    fixed_profile_path, template_dir, auto_metadata = _resolve_profile_and_template_paths(args, window_provider=window_provider)
    try:
        profile = FixedCoordinateProfile.load_from_path(fixed_profile_path)
        profile.validate_fixed_client_profile(expected_width=profile.reference_client_width, expected_height=profile.reference_client_height)
        profile.validate_coordinate_mode(args.coordinate_mode)
    except Exception as exc:
        raise LiveBuyWorkflowError(f"Fixed profile is not ready: {exc}") from exc
    selected_context = _build_selected_profile_context(
        args,
        profile=profile,
        fixed_profile_path=fixed_profile_path,
        digit_template_dir=template_dir,
        profile_auto_detection=auto_metadata,
    )
    _validate_profile_against_selected_context(profile, selected_context)
    capability_status = _workflow_capability_status(args.profile_registry, selected_context.profile_id, side)
    if capability_status != "validated":
        if args.mode == ListOrderMode.EXECUTE.value:
            raise LiveBuyWorkflowError(f"PROFILE_NOT_VALIDATED_FOR_EXECUTE: {args.workflow} capability is unvalidated.")
        if args.mode != ListOrderMode.MONITOR_TEST.value or not args.allow_unvalidated_profile_diagnostic:
            raise LiveBuyWorkflowError(
                f"PROFILE_NOT_VALIDATED: unvalidated {args.workflow} is allowed only in monitor-test "
                "with --allow-unvalidated-profile-diagnostic."
            )

    args.digit_template_min_confidence_override_map = _parse_digit_template_min_confidence_overrides(
        args.digit_template_min_confidence_override
    )
    thresholds, _ = _resolve_digit_template_confidence_thresholds(args, selected_profile_context=selected_context)
    min_score = thresholds.get("buy.max_price", args.digit_template_min_score)
    timing = LiveBuyTiming(
        after_row_select_ms=args.after_row_select_ms,
        buy_window_open_timeout_ms=args.buy_window_open_timeout_ms,
        after_open_click_ms=args.after_open_click_ms,
        after_cancel_click_ms=args.after_cancel_click_ms,
        after_max_price_click_ms=args.after_max_price_click_ms,
        after_confirm_click_ms=args.after_confirm_click_ms,
        post_submit_reopen_delay_ms=args.post_submit_reopen_delay_ms,
        post_submit_verify_timeout_ms=args.post_submit_verify_timeout_ms,
        post_submit_verify_poll_ms=args.post_submit_verify_poll_ms,
        order_row_ocr_retry_limit=args.order_row_ocr_retry_limit,
        order_row_ocr_retry_delay_ms=args.order_row_ocr_retry_delay_ms,
        favorite_page_timeout_ms=args.favorite_page_timeout_ms,
        ocr_retry_delay_ms=args.ocr_retry_delay_ms,
        price_input_verify_timeout_ms=args.price_input_verify_timeout_ms,
        price_input_poll_ms=args.price_input_poll_ms,
        price_input_stable_reads=args.price_input_stable_reads,
        loop_delay_ms=loop_delay_ms,
        max_monitor_seconds=max_monitor_seconds,
        max_iterations=max_iterations,
        foreground_acquire_timeout_ms=args.foreground_acquire_timeout_ms,
        foreground_poll_ms=args.foreground_poll_ms,
        foreground_stable_ms=args.foreground_stable_ms,
    )
    config = LiveListOrderConfig(
        side=side,
        mode=args.mode,
        list_order_row_index=args.list_order_row_index,
        schedule=LiveBuySchedule(
            reset_at=args.reset_at,
            reset_datetime=args.reset_datetime,
            start_now=args.start_now,
            start_before_seconds=args.start_before_seconds,
            late_start_grace_seconds=args.late_start_grace_seconds,
        ),
        timing=timing,
        adaptive_pacing=AdaptivePacingConfig(
            enabled=args.adaptive_pacing_enabled,
            fast_iterations=args.adaptive_pacing_fast_iterations,
            slow_iterations=args.adaptive_pacing_slow_iterations,
            slowdown_percent=args.adaptive_pacing_slowdown_percent,
        ),
        submit_fast_path=SubmitFastPathConfig(
            enabled=args.submit_fast_path,
            after_max_price_click_ms=args.submit_fast_after_max_price_click_ms,
            force_fast_timing=args.submit_fast_force_fast_timing,
            defer_noncritical_flush=args.submit_fast_defer_noncritical_flush,
            precompute_static_prechecks=args.submit_fast_precompute_static_prechecks,
            keep_confirm_button_ready=args.submit_fast_keep_confirm_button_ready,
            skip_confirm_button_ready=args.submit_fast_skip_confirm_button_ready,
            allow_readiness_skip_under_50ms=args.allow_submit_fast_readiness_skip_under_50ms,
        ),
        title_contains=args.title_contains,
        tolerance_px=args.tolerance_px,
        ocr_retry_limit=args.ocr_retry_limit,
        reorder_hover_delay_ms=args.list_order_hover_delay_ms,
        success_quantity_less_than=args.success_quantity_less_than,
        enable_real_actions=args.enable_real_actions,
        allow_submit_buy=args.allow_submit_buy,
        allow_submit_sell=args.allow_submit_sell,
        confirm_submit_token=args.confirm_submit_token,
        trusted_price_click_token=(args.trusted_max_price_click_token if side == ListOrderSide.BUY else args.trusted_min_price_click_token),
        interactive_arm_confirmed=arm_confirmed,
        reset_ratio_min=args.reset_ratio_min,
        reset_ratio_max=args.reset_ratio_max,
        reset_window_start=args.reset_window_start,
        reset_window_end=args.reset_window_end,
        fixed_profile_path=str(fixed_profile_path),
        digit_template_template_dir=str(template_dir),
        selected_profile_context=selected_context.to_dict(),
        workflow_capability_status=capability_status,
        allow_unvalidated_profile_diagnostic=args.allow_unvalidated_profile_diagnostic,
        skip_reorder_button_readiness=args.skip_list_order_reorder_readiness,
    )

    backend_factory = OcrBackendFactory(tesseract_cmd=args.tesseract_cmd)
    backend = backend_factory.create_service(args.engine)
    if not backend.available or backend.ocr_service is None:
        raise LiveBuyWorkflowError(f"OCR backend is unavailable: {backend.status.message}")
    fixed_ocr = FixedCoordinateOcrService(
        profile=profile,
        ocr_service=backend.ocr_service,
        window_provider=window_provider,
        selected_engine=backend.selected_engine,
        engine_status=backend.status.to_dict(),
        coordinate_mode="physical",
        dpi_awareness_service=dpi_service,
        dpi_awareness_result=dpi_result,
        physical_capture_compatible=True,
        approved_client_width=selected_context.physical_client_width,
        approved_client_height=selected_context.physical_client_height,
    )
    readiness = ListOrderTemplateReadiness(profile=profile)
    verifier = ListOrderStateVerifier(
        profile=profile,
        window_provider=window_provider,
        title_contains=args.title_contains,
        tolerance_px=args.tolerance_px,
        dpi_awareness_service=dpi_service,
        physical_capture_compatible=True,
        readiness_provider=readiness,
    )
    safety = SafetyController(max_retry=_safety_max_retry_for_workflow(max_iterations))
    safety.mark_running(metadata={"run_id": run_id, "workflow": config.workflow_name})
    policy = SafetyPolicy(
        mode=SafetyMode.PRODUCTION if args.enable_real_actions else SafetyMode.MOCK_DRY_RUN,
        production_enabled=args.enable_real_actions,
        allowed_action_types=("click", "move_to"),
        metadata={"workflow": config.workflow_name, "run_id": run_id},
    )
    executor = ActionExecutor(
        mouse_controller=MouseController(
            backend=WindowsMouseBackend() if args.enable_real_actions else None,
            dry_run=not args.enable_real_actions,
        ),
        keyboard_controller=KeyboardController(dry_run=True),
        safety_controller=safety,
        safety_policy=policy,
        require_safety_decisions=True,
    )
    log_path = args.log_file or Path("exports/logs") / f"{config.workflow_name}_{run_id}.log"
    _ensure_non_asset_path(log_path, "log file")
    logger = StructuredLogger(name=f"fc_auto.{config.workflow_name}.{run_id}", config=LogConfig(log_dir=log_path.parent, file_name=log_path.name))
    recorder = LiveListOrderEventRecorder(structured_logger=logger)
    price_journal = BuyPriceReadJournal(
        run_id=run_id,
        mode=args.mode,
        favorite_row=config.reorder_target_id,
        workflow_started_at=datetime.now().astimezone(),
        clock=lambda: datetime.now().astimezone(),
        monotonic=time_module.monotonic,
        log_path=args.price_read_log_file,
        console_output=print if args.price_read_console else None,
        include_failed_price_reads=args.include_failed_price_reads,
        reset_window_start=config.reset_window_start,
        reset_window_end=config.reset_window_end,
        favorite_page_ready_policy=(
            "list_order_reorder_readiness_skipped"
            if config.skip_reorder_button_readiness
            else "list_order_reorder_readiness_verified"
        ),
        after_cancel_click_ms=config.timing.after_cancel_click_ms,
        max_price_ocr_source="digit-template",
        max_iterations_user_value=config.timing.max_iterations,
        max_monitor_seconds_user_value=config.timing.max_monitor_seconds,
        price_kind="max" if side == ListOrderSide.BUY else "min",
        full_console_lines=True,
    )
    ocr_reader = FixedCoordinateListOrderOcrReader(
        fixed_ocr,
        workflow=side.value,
        title_contains=args.title_contains,
        tolerance_px=args.tolerance_px,
    )
    digit_service = DigitTemplateShadowService(
        DigitTemplateShadowConfig(
            enabled=True,
            write_log=bool(args.digit_template_shadow),
            template_dir=template_dir,
            target_id=config.price_target_id,
            template_target_id="buy.max_price",
            min_score=min_score,
            min_margin=0.0 if "buy.max_price" in thresholds else args.digit_template_min_margin,
            strict_min_score=min_score,
            strict_min_margin=0.0 if "buy.max_price" in thresholds else args.digit_template_strict_min_margin,
            log_file=args.digit_template_log_file,
            save_debug_failures=args.digit_template_save_debug_failures,
        ),
        run_id=run_id,
        clock=lambda: datetime.now().astimezone(),
        monotonic=time_module.monotonic,
    )
    digit_reader = FixedCoordinateListOrderDigitTemplatePriceReader(
        fixed_ocr,
        digit_service,
        target_id=config.price_target_id,
        workflow=side.value,
        title_contains=args.title_contains,
        tolerance_px=args.tolerance_px,
    )
    return (
        LiveListOrderWorkflow(
            config=config,
            verifier=verifier,
            ocr_reader=ocr_reader,
            digit_template_price_reader=digit_reader,
            price_journal=price_journal,
            action_executor=executor,
            recorder=recorder,
            stop_requested=lambda: not safety.can_execute_action(),
            run_id=run_id,
        ),
        logger,
    )


def _workflow_capability_status(registry_path: Path, profile_id: str, side: ListOrderSide) -> str:
    registry = FixedProfileRegistry.load(registry_path)
    entry = next((item for item in registry.profiles if item.profile_id == profile_id), None)
    if entry is None:
        return "unvalidated"
    capabilities = entry.metadata.get("workflow_capabilities", {})
    if not isinstance(capabilities, dict):
        return "unvalidated"
    value = str(capabilities.get(f"list_order_{side.value}", "unvalidated")).lower()
    return value if value in {"validated", "unvalidated"} else "unvalidated"


def _side_from_workflow(workflow: str) -> ListOrderSide:
    return ListOrderSide.BUY if workflow == "list-order-buy" else ListOrderSide.SELL


def _arming_summary(config: LiveListOrderConfig) -> str:
    return (
        f"Live {config.workflow_name} arming summary\n"
        f"mode: {config.mode.value}\n"
        f"row: {config.reorder_target_id}\n"
        f"profile: {config.fixed_profile_path}\n"
        f"capability_status: {config.workflow_capability_status}\n"
        f"reorder_button_readiness: {'skipped by explicit opt-in' if config.skip_reorder_button_readiness else 'verified'}\n"
        f"submission: {'single submit enabled' if config.submit_permission else 'blocked'}\n"
        "keyboard_price_entry: disabled\n"
        "single_submit_limit: 1"
    )


def _print_guidance(output: Callable[[str], None]) -> None:
    output("Controlled List Order BUY/SELL Workflow")
    output("No window inspection, OCR, click, or typing occurs without an explicit --mode invocation.")
    output("Use --workflow list-order-buy or --workflow list-order-sell and --list-order-row-index 1..6.")
    output("Both workflow capabilities remain unvalidated until capture/monitor evidence is approved.")
    output("SELL uses sell.min_price and the same digit glyph library as BUY; no price-input OCR is used.")
    output("Use --price-read-console/--price-read-log-file for full baseline and numbered price reads.")
    output("Reorder template readiness remains enabled unless --skip-list-order-reorder-readiness is explicit.")


if __name__ == "__main__":
    raise SystemExit(main())
