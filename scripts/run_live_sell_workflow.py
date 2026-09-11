from __future__ import annotations

import argparse
from datetime import datetime
import json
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
from fc_auto.workflow.digit_template_shadow import (
    DEFAULT_DIGIT_TEMPLATE_DEBUG_FAILURES_DIR,
    DigitTemplateShadowConfig,
    DigitTemplateShadowService,
)
from fc_auto.workflow.live_buy_models import (
    AdaptivePacingConfig,
    LiveBuySchedule,
    LiveBuyTiming,
    LiveBuyWorkflowError,
    SubmitFastPathConfig,
    TimeoutRecoveryConfig,
    normalize_reset_window_time,
)
from fc_auto.workflow.live_sell_models import (
    CONFIRM_SELL_TOKEN,
    FAVORITE_SELL_CAPABILITY,
    TRUSTED_MIN_PRICE_CLICK_TOKEN,
    LiveSellConfig,
    LiveSellMode,
    LiveSellState,
)
from fc_auto.workflow.live_sell_workflow import (
    FixedCoordinateDigitTemplateMinPriceReader,
    FixedCoordinateLiveSellOcrReader,
    LiveSellEventRecorder,
    LiveSellWorkflow,
)
from fc_auto.workflow.sell_price_read_journal import SellPriceReadJournal
from fc_auto.workflow.sell_state_verifier import FixedRegionSellTemplateReadiness, SellStateVerifier

from scripts import run_live_buy_workflow as buy_cli


_UNSUPPORTED_INHERITED_OPTIONS = frozenset(
    {
        "--stop-on-reset",
        "--price-input-verify-timeout-ms",
        "--price-input-poll-ms",
        "--price-input-stable-reads",
    }
)

SELL_MIN_PRICE_TEMPLATE_TARGET_ID = "sell.min_price"


def build_parser() -> argparse.ArgumentParser:
    """Reuse stable BUY infrastructure options while exposing SELL-specific gates."""
    parser = buy_cli.build_parser()
    parser.description = "Controlled Favorite-page SELL modal workflow for FC Online."
    for action in parser._actions:
        if "--workflow" in action.option_strings:
            action.choices = ("sell",)
            action.default = "sell"
        elif "--success-quantity-less-than" in action.option_strings:
            action.default = 3
        elif "--max-price-ocr-source" in action.option_strings:
            action.default = "digit-template"
            action.help = argparse.SUPPRESS
        elif "--allow-submit-buy" in action.option_strings or "--trusted-max-price-click-token" in action.option_strings:
            action.help = argparse.SUPPRESS
        elif "--buy-window-open-timeout-ms" in action.option_strings:
            action.help = argparse.SUPPRESS
        elif "--after-max-price-click-ms" in action.option_strings:
            action.help = argparse.SUPPRESS
        elif "--submit-fast-after-max-price-click-ms" in action.option_strings:
            action.help = argparse.SUPPRESS
        elif any(option in _UNSUPPORTED_INHERITED_OPTIONS for option in action.option_strings):
            action.help = argparse.SUPPRESS
    parser.add_argument("--allow-submit-sell", action="store_true")
    parser.add_argument("--trusted-min-price-click-token")
    parser.add_argument(
        "--min-price-ocr-source",
        choices=("digit-template",),
        dest="max_price_ocr_source",
        default=argparse.SUPPRESS,
        help="SELL live min-price decisions are digit-template only.",
    )
    parser.add_argument(
        "--sell-window-open-timeout-ms",
        type=int,
        dest="buy_window_open_timeout_ms",
        default=argparse.SUPPRESS,
        metavar="MILLISECONDS",
    )
    parser.add_argument(
        "--after-min-price-click-ms",
        type=int,
        dest="after_max_price_click_ms",
        default=argparse.SUPPRESS,
        metavar="MILLISECONDS",
        help="Delay after the single SELL min-price selection click.",
    )
    parser.add_argument(
        "--submit-fast-after-min-price-click-ms",
        type=int,
        dest="submit_fast_after_max_price_click_ms",
        default=argparse.SUPPRESS,
        metavar="MILLISECONDS",
        help="Submit-fast delay after the single SELL min-price selection click.",
    )
    return parser


def main(
    argv: Sequence[str] | None = None,
    *,
    input_func: Callable[[str], str] = input,
    output: Callable[[str], None] = print,
    workflow_builder: Callable[[argparse.Namespace, bool, str], tuple[LiveSellWorkflow, StructuredLogger | None]] | None = None,
) -> int:
    supplied = list(sys.argv[1:] if argv is None else argv)
    args = build_parser().parse_args(argv)
    if args.mode is None:
        _print_guidance(output)
        return 0
    if args.workflow != "sell":
        output("NOT_READY: this command supports only --workflow sell.")
        return 2
    if not args.verify_window:
        output("NOT_READY: --verify-window is required for every Favorite SELL mode.")
        return 2
    if args.max_price_ocr_source != "digit-template":
        output("NOT_READY: live SELL min-price decisions require --min-price-ocr-source digit-template.")
        return 2
    if args.allow_submit_buy or args.trusted_max_price_click_token:
        output("NOT_READY: BUY submit gates are invalid for the independent SELL workflow.")
        return 2
    unsupported = sorted(
        option
        for option in _UNSUPPORTED_INHERITED_OPTIONS
        if any(token == option or token.startswith(f"{option}=") for token in supplied)
    )
    if unsupported:
        output(
            "NOT_READY: Favorite SELL does not use these inherited BUY options: "
            f"{', '.join(unsupported)}."
        )
        return 2
    if args.profile_size_tolerance_px is not None and not 0 <= args.profile_size_tolerance_px <= 6:
        output("NOT_READY: --profile-size-tolerance-px must be between 0 and 6.")
        return 2
    if buy_cli._is_auto_path(args.digit_template_template_dir) and not buy_cli._is_auto_path(args.fixed_profile):
        output("NOT_READY: --digit-template-template-dir auto requires --fixed-profile auto.")
        return 2
    try:
        args.digit_template_min_confidence_override_map = buy_cli._parse_digit_template_min_confidence_overrides(
            args.digit_template_min_confidence_override
        )
    except LiveBuyWorkflowError as exc:
        output(f"NOT_READY: {exc}")
        return 2
    if (args.reset_window_start is None) != (args.reset_window_end is None):
        output("NOT_READY: --reset-window-start and --reset-window-end must be supplied together.")
        return 2
    try:
        if args.reset_window_start is not None:
            args.reset_window_start = normalize_reset_window_time(args.reset_window_start, field_name="reset_window_start")[0]
            args.reset_window_end = normalize_reset_window_time(args.reset_window_end, field_name="reset_window_end")[0]
    except LiveBuyWorkflowError as exc:
        output(f"NOT_READY: {exc}")
        return 2

    monitored_modes = {LiveSellMode.MONITOR_TEST.value, LiveSellMode.RESET_PRICE_TEST.value, LiveSellMode.EXECUTE.value}
    if args.mode in monitored_modes:
        if args.reset_ratio_min is None or args.reset_ratio_max is None:
            output("NOT_READY: Favorite SELL monitoring requires --reset-ratio-min and --reset-ratio-max.")
            return 2
        if args.reset_ratio_min <= 0 or args.reset_ratio_max <= 0 or args.reset_ratio_min > args.reset_ratio_max:
            output("NOT_READY: SELL reset ratio bounds must be positive and ordered.")
            return 2
    if args.mode != LiveSellMode.EXECUTE.value and (
        args.allow_submit_sell or args.confirm_submit_token or args.trusted_min_price_click_token
    ):
        output(f"NOT_READY: {args.mode} is SELL non-submit only; SELL submit flags are rejected fail-closed.")
        return 2
    if args.mode in {LiveSellMode.MONITOR_TEST.value, LiveSellMode.RESET_PRICE_TEST.value} and not args.enable_real_actions:
        output(f"NOT_READY: {args.mode} requires --enable-real-actions plus exact interactive arming.")
        return 2
    if args.mode == LiveSellMode.EXECUTE.value:
        if args.allow_unvalidated_profile_diagnostic:
            output("NOT_READY: SELL execute never allows --allow-unvalidated-profile-diagnostic.")
            return 2
        if not args.enable_real_actions or not args.allow_submit_sell:
            output("NOT_READY: SELL execute requires --enable-real-actions and --allow-submit-sell.")
            return 2
        if args.confirm_submit_token != CONFIRM_SELL_TOKEN:
            output("NOT_READY: SELL execute requires --confirm-submit-token CONFIRM_SINGLE_SELL.")
            return 2
        if args.trusted_min_price_click_token != TRUSTED_MIN_PRICE_CLICK_TOKEN:
            output("NOT_READY: SELL execute requires --trusted-min-price-click-token TRUST_SELL_MIN_PRICE_CLICK.")
            return 2
    if args.submit_fast_path and args.mode != LiveSellMode.EXECUTE.value:
        output("NOT_READY: SELL submit-fast-path is execute-only.")
        return 2
    if args.submit_fast_skip_confirm_button_ready:
        if not args.submit_fast_path or args.mode != LiveSellMode.EXECUTE.value:
            output("NOT_READY: SELL confirm readiness skip requires SELL execute submit-fast-path.")
            return 2
        if "--submit-fast-keep-confirm-button-ready" in supplied:
            output("NOT_READY: explicit keep-confirm-ready conflicts with skip-confirm-ready.")
            return 2
        wait_ms = args.submit_fast_after_max_price_click_ms
        if wait_ms is None:
            wait_ms = args.after_max_price_click_ms
        if wait_ms < 50 and not args.allow_submit_fast_readiness_skip_under_50ms:
            output(
                "NOT_READY: submit-fast confirm readiness skip with after-max-price-click <50ms requires "
                "--allow-submit-fast-readiness-skip-under-50ms"
            )
            return 2

    arm_confirmed = False
    if args.enable_real_actions:
        phrases = {
            LiveSellMode.CLICK_SMOKE_TEST.value: "ARM SELL CLICK SMOKE TEST",
            LiveSellMode.MONITOR_TEST.value: "ARM SELL MONITOR TEST",
            LiveSellMode.RESET_PRICE_TEST.value: "ARM SELL RESET PRICE TEST",
            LiveSellMode.EXECUTE.value: "ARM SINGLE SELL",
        }
        expected = phrases[args.mode]
        if input_func(f"Type exactly '{expected}' to arm real SELL clicks: ") != expected:
            output("NOT_READY: interactive SELL arm text did not match; no real clicks were enabled.")
            return 2
        arm_confirmed = True

    run_id = uuid4().hex
    logger: StructuredLogger | None = None
    try:
        workflow, logger = (workflow_builder or _build_workflow)(args, arm_confirmed, run_id)
        output(_arming_summary(workflow.config))
        result = workflow.run()
        if args.output_json is not None:
            buy_cli._write_json(args.output_json, result.to_dict())
            output(f"Output JSON: {args.output_json}")
        journal = getattr(workflow, "price_journal", None)
        if journal is not None and journal.actual_log_path is not None:
            output(f"Price read journal: {journal.actual_log_path}")
        output(
            f"Status: {result.final_state.value}; success={str(result.success).lower()}; "
            f"confirm_click_count={result.submission_guard['confirmation_click_count']}"
        )
        output(result.message)
        return 0 if result.success or result.final_state == LiveSellState.STOPPED else 1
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
) -> tuple[LiveSellWorkflow, StructuredLogger | None]:
    loop_delay_ms = args.loop_delay_ms
    max_monitor_seconds = args.max_monitor_seconds
    max_iterations = args.max_iterations
    reset_window_enabled = args.reset_window_start is not None
    if args.mode in {LiveSellMode.MONITOR_TEST.value, LiveSellMode.RESET_PRICE_TEST.value, LiveSellMode.EXECUTE.value} and reset_window_enabled:
        loop_delay_ms = 100 if loop_delay_ms is None else loop_delay_ms
        max_monitor_seconds = 0 if max_monitor_seconds is None else max_monitor_seconds
        max_iterations = 0 if max_iterations is None else max_iterations
    elif args.mode in {LiveSellMode.MONITOR_TEST.value, LiveSellMode.RESET_PRICE_TEST.value}:
        loop_delay_ms = 100 if loop_delay_ms is None else loop_delay_ms
        max_monitor_seconds = 30 if max_monitor_seconds is None else max_monitor_seconds
        max_iterations = 5 if max_iterations is None else max_iterations
    else:
        loop_delay_ms = 20 if loop_delay_ms is None else loop_delay_ms
        max_monitor_seconds = 240 if max_monitor_seconds is None else max_monitor_seconds
        max_iterations = 1000 if max_iterations is None else max_iterations

    timeout_recovery = TimeoutRecoveryConfig(
        policy=args.timeout_recovery_policy,
        anchor_row_index=args.timeout_recovery_anchor_row_index,
        max_attempts=args.timeout_recovery_max_attempts,
        slow_iterations_after=args.timeout_recovery_slow_iterations_after,
        row_reload_on_reset_candidate_rejected=args.row_reload_on_reset_candidate_rejected,
    )
    adaptive_pacing = AdaptivePacingConfig(
        enabled=args.adaptive_pacing_enabled,
        fast_iterations=args.adaptive_pacing_fast_iterations,
        slow_iterations=args.adaptive_pacing_slow_iterations,
        slowdown_percent=args.adaptive_pacing_slowdown_percent,
        include_row_select=args.adaptive_pacing_include_row_select,
    )
    submit_fast = SubmitFastPathConfig(
        enabled=args.submit_fast_path,
        after_max_price_click_ms=args.submit_fast_after_max_price_click_ms,
        force_fast_timing=args.submit_fast_force_fast_timing,
        defer_noncritical_flush=args.submit_fast_defer_noncritical_flush,
        precompute_static_prechecks=args.submit_fast_precompute_static_prechecks,
        keep_confirm_button_ready=args.submit_fast_keep_confirm_button_ready,
        skip_confirm_button_ready=args.submit_fast_skip_confirm_button_ready,
        allow_readiness_skip_under_50ms=args.allow_submit_fast_readiness_skip_under_50ms,
    )
    dpi_service = DpiAwarenessService()
    dpi_result = dpi_service.request_process_awareness()
    window_provider = WindowsWindowProvider()
    fixed_path, template_dir, auto_metadata = buy_cli._resolve_profile_and_template_paths(
        args,
        window_provider=window_provider,
    )
    try:
        profile = FixedCoordinateProfile.load_from_path(fixed_path)
        profile.validate_fixed_client_profile(
            expected_width=profile.reference_client_width,
            expected_height=profile.reference_client_height,
        )
        profile.validate_coordinate_mode(args.coordinate_mode)
    except Exception as exc:
        raise LiveBuyWorkflowError(f"Fixed SELL profile is not ready: {exc}") from exc
    context = buy_cli._build_selected_profile_context(
        args,
        profile=profile,
        fixed_profile_path=fixed_path,
        digit_template_dir=template_dir,
        profile_auto_detection=auto_metadata,
    )
    buy_cli._validate_profile_against_selected_context(profile, context)
    capability_status = _favorite_sell_capability_status(args.profile_registry, context.profile_id)
    if capability_status != "validated":
        if args.mode != LiveSellMode.MONITOR_TEST.value or not args.allow_unvalidated_profile_diagnostic:
            raise LiveBuyWorkflowError(
                "PROFILE_CAPABILITY_REJECTED: Favorite SELL is unvalidated; only monitor-test with "
                "--allow-unvalidated-profile-diagnostic is allowed."
            )
    thresholds, _ = buy_cli._resolve_digit_template_confidence_thresholds(
        args,
        selected_profile_context=context,
    )
    confidence = thresholds.get("sell.min_price", thresholds.get("buy.max_price", args.digit_template_min_score))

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
        timeout_recovery_anchor_row_delay_ms=args.timeout_recovery_anchor_row_delay_ms,
        timeout_recovery_target_row_delay_ms=args.timeout_recovery_target_row_delay_ms,
    )
    config = LiveSellConfig(
        mode=args.mode,
        favorite_row_index=args.favorite_row_index,
        schedule=LiveBuySchedule(
            reset_at=args.reset_at,
            reset_datetime=args.reset_datetime,
            start_now=args.start_now,
            start_before_seconds=args.start_before_seconds,
            late_start_grace_seconds=args.late_start_grace_seconds,
        ),
        timing=timing,
        adaptive_pacing=adaptive_pacing,
        submit_fast_path=submit_fast,
        timeout_recovery=timeout_recovery,
        title_contains=args.title_contains,
        tolerance_px=args.tolerance_px,
        ocr_retry_limit=args.ocr_retry_limit,
        success_quantity_less_than=args.success_quantity_less_than,
        enable_real_actions=args.enable_real_actions,
        allow_submit_sell=args.allow_submit_sell,
        confirm_submit_token=args.confirm_submit_token,
        trusted_min_price_click_token=args.trusted_min_price_click_token,
        interactive_arm_confirmed=arm_confirmed,
        reset_ratio_min=args.reset_ratio_min,
        reset_ratio_max=args.reset_ratio_max,
        reset_window_start=args.reset_window_start,
        reset_window_end=args.reset_window_end,
        fixed_profile_path=str(fixed_path),
        digit_template_template_dir=str(template_dir),
        selected_profile_context=context.to_dict(),
        workflow_capability_status=capability_status,
        allow_unvalidated_profile_diagnostic=args.allow_unvalidated_profile_diagnostic,
        favorite_page_ready_policy=args.favorite_page_ready_policy,
        row_reload_on_reset_candidate_rejected=args.row_reload_on_reset_candidate_rejected,
    )

    backend_factory = OcrBackendFactory(tesseract_cmd=args.tesseract_cmd)
    backend = backend_factory.create_service(args.engine)
    if not backend.available or backend.ocr_service is None:
        raise LiveBuyWorkflowError(f"OCR backend is unavailable: {backend.status.message}")

    def configured_ocr_service(tesseract_config: str):
        return backend_factory.create_service(args.engine, tesseract_config=tesseract_config).ocr_service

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
        approved_client_width=context.physical_client_width,
        approved_client_height=context.physical_client_height,
    )
    verifier = SellStateVerifier(
        profile=profile,
        window_provider=window_provider,
        title_contains=args.title_contains,
        tolerance_px=args.tolerance_px,
        dpi_awareness_service=dpi_service,
        physical_capture_compatible=True,
        readiness_provider=FixedRegionSellTemplateReadiness(profile=profile),
    )
    safety = SafetyController(max_retry=buy_cli._safety_max_retry_for_workflow(max_iterations))
    safety.mark_running(metadata={"run_id": run_id, "workflow": "sell"})
    policy = SafetyPolicy(
        mode=SafetyMode.PRODUCTION if args.enable_real_actions else SafetyMode.MOCK_DRY_RUN,
        production_enabled=args.enable_real_actions,
        allowed_action_types=("click",),
        metadata={"workflow": "sell", "run_id": run_id},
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
    log_path = args.log_file or Path("exports/logs") / f"live_sell_{run_id}.log"
    buy_cli._ensure_non_asset_path(log_path, "log file")
    logger = StructuredLogger(
        name=f"fc_auto.live_sell.{run_id}",
        config=LogConfig(log_dir=log_path.parent, file_name=log_path.name),
    )
    recorder = LiveSellEventRecorder(structured_logger=logger)
    workflow_started_at = datetime.now().astimezone()
    price_journal = SellPriceReadJournal(
        run_id=run_id,
        mode=args.mode,
        favorite_row=config.row_target_id,
        workflow_started_at=workflow_started_at,
        clock=lambda: datetime.now().astimezone(),
        monotonic=time_module.monotonic,
        log_path=args.price_read_log_file,
        console_output=print if args.price_read_console else None,
        include_failed_price_reads=args.include_failed_price_reads,
        reset_window_start=config.reset_window_start,
        reset_window_end=config.reset_window_end,
        favorite_page_ready_policy=config.favorite_page_ready_policy,
        after_cancel_click_ms=config.timing.after_cancel_click_ms,
        min_price_ocr_source="digit-template",
        max_iterations_user_value=config.timing.max_iterations,
        max_monitor_seconds_user_value=config.timing.max_monitor_seconds,
    )
    digit_service = DigitTemplateShadowService(
        _build_sell_digit_template_config(
            args,
            template_dir=template_dir,
            confidence=confidence,
            thresholds=thresholds,
        ),
        run_id=run_id,
        clock=lambda: datetime.now().astimezone(),
        monotonic=time_module.monotonic,
    )
    workflow = LiveSellWorkflow(
        config=config,
        verifier=verifier,
        ocr_reader=FixedCoordinateLiveSellOcrReader(
            fixed_ocr,
            title_contains=args.title_contains,
            tolerance_px=args.tolerance_px,
        ),
        digit_template_decision_reader=FixedCoordinateDigitTemplateMinPriceReader(
            fixed_ocr,
            digit_service,
            title_contains=args.title_contains,
            tolerance_px=args.tolerance_px,
        ),
        digit_template_service=digit_service,
        action_executor=executor,
        recorder=recorder,
        price_journal=price_journal,
        stop_requested=lambda: not safety.can_execute_action(),
        run_id=run_id,
    )
    return workflow, logger


def _build_sell_digit_template_config(
    args: argparse.Namespace,
    *,
    template_dir: Path,
    confidence: float,
    thresholds: dict[str, float],
) -> DigitTemplateShadowConfig:
    min_margin = args.digit_template_min_margin
    strict_min_margin = args.digit_template_strict_min_margin
    if SELL_MIN_PRICE_TEMPLATE_TARGET_ID in thresholds or "buy.max_price" in thresholds:
        min_margin = 0.0
        strict_min_margin = 0.0
    return DigitTemplateShadowConfig(
        enabled=True,
        write_log=args.digit_template_shadow,
        template_dir=template_dir,
        target_id=SELL_MIN_PRICE_TEMPLATE_TARGET_ID,
        template_target_id=SELL_MIN_PRICE_TEMPLATE_TARGET_ID,
        min_score=confidence,
        strict_min_score=confidence,
        min_margin=min_margin,
        strict_min_margin=strict_min_margin,
        log_file=args.digit_template_log_file,
        save_debug_failures=args.digit_template_save_debug_failures,
        debug_failures_dir=DEFAULT_DIGIT_TEMPLATE_DEBUG_FAILURES_DIR,
    )


def _favorite_sell_capability_status(registry_path: Path, profile_id: str) -> str:
    registry = FixedProfileRegistry.load(registry_path)
    matching = [entry for entry in registry.profiles if entry.profile_id == profile_id]
    if len(matching) != 1:
        raise LiveBuyWorkflowError("PROFILE_CAPABILITY_REJECTED: selected profile is missing or ambiguous in registry.")
    return matching[0].workflow_capability_status(FAVORITE_SELL_CAPABILITY)


def _arming_summary(config: LiveSellConfig) -> str:
    return (
        "Favorite SELL arming summary\n"
        f"mode: {config.mode.value}\n"
        f"actions: {'REAL CLICKS ENABLED' if config.enable_real_actions else 'DRY-RUN WOULD_CLICK'}\n"
        f"submission: {'SINGLE SELL SUBMIT ENABLED' if config.submit_permission else 'SELL SUBMIT BLOCKED'}\n"
        f"favorite_row: {config.row_target_id}\n"
        f"favorite_sell_capability: {config.workflow_capability_status}\n"
        f"fixed_profile_path: {config.fixed_profile_path}\n"
        f"digit_template_template_dir: {config.digit_template_template_dir}\n"
        f"digit_template_target: {SELL_MIN_PRICE_TEMPLATE_TARGET_ID}\n"
        f"live_price_target: sell.min_price\n"
        f"reset_ratio_min: {config.reset_ratio_min}\n"
        f"reset_ratio_max: {config.reset_ratio_max}\n"
        f"success_quantity_less_than: {config.success_quantity_less_than}\n"
        "sell_price_input_ocr: disabled\n"
        "dynamic_table_scanning: disabled\n"
        "single_submit_limit: 1"
    )


def _print_guidance(output: Callable[[str], None]) -> None:
    output("Favorite SELL workflow is fail-closed and not connected to the PySide6 UI.")
    output("Favorite SELL capability is profile-specific; execute requires favorite_sell=validated.")
    output("Only monitor-test with --allow-unvalidated-profile-diagnostic may use an unvalidated SELL capability.")
    output("Live SELL min-price reads use the selected profile's dedicated sell.min_price template library.")
    output("No mode was selected; no window inspection, OCR, click, confirm, or submit was performed.")


if __name__ == "__main__":
    raise SystemExit(main())
