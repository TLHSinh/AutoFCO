from __future__ import annotations

import argparse
from datetime import datetime
import json
import logging
from pathlib import Path
import sys
import time as time_module
from typing import Any, Callable, Sequence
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
from fc_auto.window.fixed_profile_registry import (
    FixedProfileRegistry,
    FixedProfileRegistryEntry,
    FixedProfileRegistryError,
    SelectedProfileContext,
    inspect_profile_geometry,
)
from fc_auto.window.window_provider import WindowsWindowProvider
from fc_auto.workflow.buy_state_verifier import BuyStateVerifier, FixedRegionTemplateReadiness
from fc_auto.workflow.buy_price_read_journal import BuyPriceReadJournal
from fc_auto.workflow.digit_template_shadow import (
    DEFAULT_DIGIT_TEMPLATE_DEBUG_FAILURES_DIR,
    DEFAULT_DIGIT_TEMPLATE_DIR,
    DigitTemplateShadowConfig,
    DigitTemplateShadowService,
)
from fc_auto.workflow.live_buy_models import (
    AdaptivePacingConfig,
    CONFIRM_SUBMIT_TOKEN,
    LiveBuyConfig,
    LiveBuyMode,
    LiveBuySchedule,
    LiveBuyTiming,
    LiveBuyWorkflowError,
    SubmitFastPathConfig,
    TRUSTED_MAX_PRICE_CLICK_TOKEN,
    TimeoutRecoveryConfig,
    normalize_reset_window_time,
)
from fc_auto.workflow.live_buy_workflow import (
    FixedCoordinateDigitTemplateMaxPriceReader,
    FixedCoordinateLiveBuyOcrReader,
    LiveBuyEventRecorder,
    LiveBuyWorkflow,
)


DEFAULT_PROFILE = Path("configs/fixed_profiles/fc_online_1920x1080_physical.fixed.json")
DEFAULT_PROFILE_REGISTRY = Path("configs/fixed_profiles/profile_registry.json")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Controlled real BUY workflow for FC Online.")
    parser.add_argument("--dry-run-info", action="store_true")
    parser.add_argument("--mode", choices=[item.value for item in LiveBuyMode])
    parser.add_argument("--workflow", choices=("buy",), default="buy")
    parser.add_argument("--enable-real-actions", action="store_true")
    parser.add_argument("--allow-submit-buy", action="store_true")
    parser.add_argument("--confirm-submit-token")
    parser.add_argument("--trusted-max-price-click-token")
    parser.add_argument("--favorite-row-index", type=int, default=3)
    parser.add_argument("--start-now", action="store_true")
    parser.add_argument("--reset-at")
    parser.add_argument("--reset-datetime")
    parser.add_argument("--reset-window-start")
    parser.add_argument("--reset-window-end")
    parser.add_argument("--start-before-seconds", type=int, default=60)
    parser.add_argument("--late-start-grace-seconds", type=int, default=10)
    parser.add_argument("--verify-window", action="store_true")
    parser.add_argument("--title-contains", default="FC ONLINE")
    parser.add_argument("--fixed-profile", type=Path, default=DEFAULT_PROFILE)
    parser.add_argument("--profile-registry", type=Path, default=DEFAULT_PROFILE_REGISTRY)
    parser.add_argument("--profile-size-tolerance-px", type=int)
    parser.add_argument("--allow-unvalidated-profile-diagnostic", action="store_true")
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
    parser.add_argument("--after-max-price-click-ms", type=int, default=150)
    parser.add_argument("--after-confirm-click-ms", type=int, default=150)
    parser.add_argument("--post-submit-reopen-delay-ms", type=int, default=700)
    parser.add_argument("--post-submit-verify-timeout-ms", type=int, default=4000)
    parser.add_argument("--post-submit-verify-poll-ms", type=int, default=150)
    parser.add_argument("--order-row-ocr-retry-limit", type=int, default=5)
    parser.add_argument("--order-row-ocr-retry-delay-ms", type=int, default=150)
    parser.add_argument("--favorite-page-timeout-ms", type=int, default=2000)
    parser.add_argument("--ocr-retry-delay-ms", type=int, default=150)
    parser.add_argument("--price-input-verify-timeout-ms", type=int, default=2500)
    parser.add_argument("--price-input-poll-ms", type=int, default=100)
    parser.add_argument("--price-input-stable-reads", type=int, default=1)
    parser.add_argument("--loop-delay-ms", type=int)
    parser.add_argument("--max-monitor-seconds", type=int)
    parser.add_argument("--max-iterations", type=int)
    parser.add_argument("--stop-on-reset", action="store_true", default=True)
    parser.add_argument("--reset-ratio-min", type=float)
    parser.add_argument("--reset-ratio-max", type=float)
    parser.add_argument("--favorite-page-ready-policy", choices=("verify", "delay-only"), default="verify")
    parser.add_argument("--timeout-recovery-policy", choices=("abort", "favorite-row-reload"), default="abort")
    parser.add_argument("--timeout-recovery-anchor-row-index", type=int, default=1)
    parser.add_argument("--timeout-recovery-anchor-row-delay-ms", type=int, default=300)
    parser.add_argument("--timeout-recovery-target-row-delay-ms", type=int)
    parser.add_argument("--timeout-recovery-max-attempts", type=int, default=20)
    parser.add_argument("--timeout-recovery-slow-iterations-after", type=int, default=0)
    parser.add_argument("--row-reload-on-reset-candidate-rejected", action="store_true")
    parser.add_argument("--adaptive-pacing-enabled", action="store_true")
    parser.add_argument("--adaptive-pacing-fast-iterations", type=int, default=50)
    parser.add_argument("--adaptive-pacing-slow-iterations", type=int, default=10)
    parser.add_argument("--adaptive-pacing-slowdown-percent", type=int, default=300)
    parser.add_argument("--adaptive-pacing-include-row-select", action="store_true")
    parser.add_argument("--submit-fast-path", action="store_true")
    parser.add_argument("--submit-fast-after-max-price-click-ms", type=int)
    parser.add_argument("--submit-fast-force-fast-timing", action=argparse.BooleanOptionalAction, default=None)
    parser.add_argument("--submit-fast-defer-noncritical-flush", action=argparse.BooleanOptionalAction, default=None)
    parser.add_argument("--submit-fast-precompute-static-prechecks", action=argparse.BooleanOptionalAction, default=None)
    parser.add_argument("--submit-fast-keep-confirm-button-ready", action=argparse.BooleanOptionalAction, default=True)
    parser.add_argument("--submit-fast-skip-confirm-button-ready", action="store_true")
    parser.add_argument("--allow-submit-fast-readiness-skip-under-50ms", action="store_true")
    parser.add_argument("--foreground-acquire-timeout-ms", type=int, default=10000)
    parser.add_argument("--foreground-poll-ms", type=int, default=100)
    parser.add_argument("--foreground-stable-ms", type=int, default=300)
    parser.add_argument("--price-read-log-file", type=Path)
    parser.add_argument("--include-failed-price-reads", action="store_true")
    parser.add_argument("--price-read-console", action="store_true")
    parser.add_argument("--digit-template-shadow", action="store_true")
    parser.add_argument("--max-price-ocr-source", choices=("engine", "digit-template"), default="engine")
    parser.add_argument("--digit-template-template-dir", type=Path, default=DEFAULT_DIGIT_TEMPLATE_DIR)
    parser.add_argument("--digit-template-min-score", type=float, default=0.88)
    parser.add_argument("--digit-template-min-margin", type=float, default=0.06)
    parser.add_argument("--digit-template-strict-min-score", type=float, default=0.92)
    parser.add_argument("--digit-template-strict-min-margin", type=float, default=0.08)
    parser.add_argument("--digit-template-min-confidence-override", action="append", default=[])
    parser.add_argument("--digit-template-log-file", type=Path)
    parser.add_argument("--digit-template-save-debug-failures", action="store_true")
    return parser


def main(
    argv: Sequence[str] | None = None,
    *,
    input_func: Callable[[str], str] = input,
    output: Callable[[str], None] = print,
    workflow_builder: Callable[[argparse.Namespace, bool, str], tuple[LiveBuyWorkflow, StructuredLogger | None]] | None = None,
) -> int:
    supplied_argv = list(sys.argv[1:] if argv is None else argv)
    args = build_parser().parse_args(argv)
    if args.mode is None:
        _print_guidance(output, dry_run_info=args.dry_run_info)
        return 0
    if args.profile_size_tolerance_px is not None and not 0 <= args.profile_size_tolerance_px <= 6:
        output("NOT_READY: --profile-size-tolerance-px must be between 0 and 6.")
        return 2
    try:
        args.digit_template_min_confidence_override_map = _parse_digit_template_min_confidence_overrides(
            args.digit_template_min_confidence_override
        )
    except LiveBuyWorkflowError as exc:
        output(f"NOT_READY: {exc}")
        return 2
    if not args.verify_window:
        output("NOT_READY: --verify-window is required for click-smoke-test, monitor-test, reset-price-test, and execute modes.")
        return 2
    if _is_auto_path(args.digit_template_template_dir) and not _is_auto_path(args.fixed_profile):
        output("NOT_READY: --digit-template-template-dir auto requires --fixed-profile auto.")
        return 2
    non_submit_modes = {LiveBuyMode.MONITOR_TEST.value, LiveBuyMode.RESET_PRICE_TEST.value}
    shadow_modes = {LiveBuyMode.MONITOR_TEST.value, LiveBuyMode.RESET_PRICE_TEST.value, LiveBuyMode.EXECUTE.value}
    digit_template_decision_modes = {
        LiveBuyMode.MONITOR_TEST.value,
        LiveBuyMode.RESET_PRICE_TEST.value,
        LiveBuyMode.EXECUTE.value,
    }
    if args.digit_template_shadow and args.mode not in shadow_modes:
        output("NOT_READY: --digit-template-shadow is supported only in monitor-test, reset-price-test, and execute modes.")
        return 2
    if args.max_price_ocr_source == "digit-template" and args.mode not in digit_template_decision_modes:
        output("NOT_READY: --max-price-ocr-source digit-template is supported only in monitor-test, reset-price-test, and execute.")
        return 2
    if (args.reset_window_start or args.reset_window_end) and args.mode not in digit_template_decision_modes:
        output("NOT_READY: reset-window monitoring is supported only in monitor-test, reset-price-test, and execute.")
        return 2
    if args.submit_fast_path and args.mode != LiveBuyMode.EXECUTE.value:
        output("NOT_READY: --submit-fast-path is supported only in execute mode.")
        return 2
    if args.submit_fast_skip_confirm_button_ready:
        if not args.submit_fast_path:
            output("NOT_READY: --submit-fast-skip-confirm-button-ready requires --submit-fast-path.")
            return 2
        if args.mode != LiveBuyMode.EXECUTE.value:
            output("NOT_READY: --submit-fast-skip-confirm-button-ready is supported only in execute mode.")
            return 2
        if args.workflow != "buy":
            output("NOT_READY: --submit-fast-skip-confirm-button-ready is supported only for BUY workflow.")
            return 2
        if "--submit-fast-keep-confirm-button-ready" in supplied_argv:
            output(
                "NOT_READY: --submit-fast-keep-confirm-button-ready conflicts with "
                "--submit-fast-skip-confirm-button-ready."
            )
            return 2
        actual_submit_fast_wait_ms = (
            args.submit_fast_after_max_price_click_ms
            if args.submit_fast_after_max_price_click_ms is not None
            else args.after_max_price_click_ms
        )
        if actual_submit_fast_wait_ms < 50 and not args.allow_submit_fast_readiness_skip_under_50ms:
            output(
                "NOT_READY: submit-fast confirm readiness skip with after-max-price-click <50ms requires "
                "--allow-submit-fast-readiness-skip-under-50ms"
            )
            return 2
    if args.submit_fast_after_max_price_click_ms is not None and args.submit_fast_after_max_price_click_ms < 0:
        output("NOT_READY: --submit-fast-after-max-price-click-ms must be >= 0.")
        return 2
    if not args.submit_fast_keep_confirm_button_ready:
        output("NOT_READY: --submit-fast-keep-confirm-button-ready must remain enabled in T-106E.1.")
        return 2
    if (args.reset_window_start is None) != (args.reset_window_end is None):
        output("NOT_READY: --reset-window-start and --reset-window-end must be supplied together.")
        return 2
    if args.reset_window_start is not None and args.reset_window_end is not None:
        try:
            args.reset_window_start = normalize_reset_window_time(
                args.reset_window_start,
                field_name="reset_window_start",
            )[0]
            args.reset_window_end = normalize_reset_window_time(
                args.reset_window_end,
                field_name="reset_window_end",
            )[0]
        except LiveBuyWorkflowError as exc:
            output(f"NOT_READY: {exc}")
            return 2
    if args.mode in non_submit_modes and not args.enable_real_actions:
        output(f"NOT_READY: {args.mode} requires --enable-real-actions plus exact interactive arming.")
        return 2
    if args.mode in non_submit_modes and (args.allow_submit_buy or args.confirm_submit_token):
        output(f"NOT_READY: {args.mode} is non-submit only; submit flags are rejected fail-closed.")
        return 2
    if args.mode == LiveBuyMode.EXECUTE.value:
        if args.allow_unvalidated_profile_diagnostic:
            output("NOT_READY: execute does not allow --allow-unvalidated-profile-diagnostic.")
            return 2
        if not args.enable_real_actions:
            output("NOT_READY: execute requires --enable-real-actions.")
            return 2
        if not args.allow_submit_buy:
            output("NOT_READY: execute requires --allow-submit-buy.")
            return 2
        if args.confirm_submit_token != CONFIRM_SUBMIT_TOKEN:
            output("NOT_READY: execute requires --confirm-submit-token CONFIRM_SINGLE_BUY.")
            return 2
        if args.trusted_max_price_click_token is None:
            output("NOT_READY: execute requires --trusted-max-price-click-token TRUST_BUY_MAX_PRICE_CLICK.")
            return 2
        if args.trusted_max_price_click_token != TRUSTED_MAX_PRICE_CLICK_TOKEN:
            output("NOT_READY: --trusted-max-price-click-token is invalid for execute mode.")
            return 2
        if args.reset_ratio_min is None or args.reset_ratio_max is None:
            output("NOT_READY: execute requires --reset-ratio-min and --reset-ratio-max.")
            return 2
        if args.reset_ratio_min <= 0 or args.reset_ratio_max <= 0 or args.reset_ratio_min > args.reset_ratio_max:
            output("NOT_READY: reset ratio bounds must be positive and reset-ratio-min must be <= reset-ratio-max.")
            return 2

    arm_confirmed = False
    if args.enable_real_actions:
        if args.mode == LiveBuyMode.CLICK_SMOKE_TEST.value:
            expected = "ARM CLICK SMOKE TEST"
        elif args.mode == LiveBuyMode.MONITOR_TEST.value:
            expected = "ARM BUY MONITOR TEST"
        elif args.mode == LiveBuyMode.RESET_PRICE_TEST.value:
            expected = "ARM BUY RESET PRICE TEST"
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
        digit_template_shadow = getattr(workflow, "digit_template_shadow", None)
        if digit_template_shadow is not None and digit_template_shadow.actual_log_path is not None:
            output(f"Digit-template shadow log: {digit_template_shadow.actual_log_path}")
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
    reset_window_enabled = args.reset_window_start is not None and args.reset_window_end is not None
    if args.mode in {
        LiveBuyMode.MONITOR_TEST.value,
        LiveBuyMode.RESET_PRICE_TEST.value,
        LiveBuyMode.EXECUTE.value,
    } and reset_window_enabled:
        loop_delay_ms = 100 if loop_delay_ms is None else loop_delay_ms
        max_monitor_seconds = 0 if max_monitor_seconds is None else max_monitor_seconds
        max_iterations = 0 if max_iterations is None else max_iterations
    elif args.mode in {LiveBuyMode.MONITOR_TEST.value, LiveBuyMode.RESET_PRICE_TEST.value}:
        loop_delay_ms = 100 if loop_delay_ms is None else loop_delay_ms
        max_monitor_seconds = (0 if reset_window_enabled else 30) if max_monitor_seconds is None else max_monitor_seconds
        max_iterations = (0 if reset_window_enabled else 5) if max_iterations is None else max_iterations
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
    submit_fast_path = SubmitFastPathConfig(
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
    fixed_profile_path, digit_template_template_dir, profile_auto_detection = _resolve_profile_and_template_paths(
        args,
        window_provider=window_provider,
    )
    try:
        profile = FixedCoordinateProfile.load_from_path(fixed_profile_path)
        profile.validate_fixed_client_profile(
            expected_width=profile.reference_client_width,
            expected_height=profile.reference_client_height,
        )
        profile.validate_coordinate_mode(args.coordinate_mode)
    except Exception as exc:
        raise LiveBuyWorkflowError(f"Fixed profile is not ready: {exc}") from exc
    selected_profile_context = _build_selected_profile_context(
        args,
        profile=profile,
        fixed_profile_path=fixed_profile_path,
        digit_template_dir=digit_template_template_dir,
        profile_auto_detection=profile_auto_detection,
    )
    _validate_profile_against_selected_context(profile, selected_profile_context)
    _validate_profile_status_for_mode(
        mode=args.mode,
        selected_profile_context=selected_profile_context,
        allow_unvalidated_profile_diagnostic=args.allow_unvalidated_profile_diagnostic,
        submit_fast_skip_confirm_button_ready=args.submit_fast_skip_confirm_button_ready,
    )
    digit_template_thresholds, digit_template_threshold_sources = _resolve_digit_template_confidence_thresholds(
        args,
        selected_profile_context=selected_profile_context,
    )
    if selected_profile_context.allow_unvalidated_profile_diagnostic:
        profile_auto_detection["unvalidated_diagnostic_allowed"] = True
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
        trusted_max_price_click_token=args.trusted_max_price_click_token,
        stop_on_reset=args.stop_on_reset,
        interactive_arm_confirmed=arm_confirmed,
        fixed_profile_path=str(fixed_profile_path),
        profile_auto_detection=profile_auto_detection,
        selected_profile_context=selected_profile_context.to_dict(),
        coordinate_mode=args.coordinate_mode,
        engine=args.engine,
        digit_template_template_dir=str(digit_template_template_dir),
        digit_template_shadow_enabled=args.digit_template_shadow,
        max_price_ocr_source=args.max_price_ocr_source,
        digit_template_confidence_thresholds=digit_template_thresholds,
        digit_template_confidence_threshold_sources=digit_template_threshold_sources,
        reset_ratio_min=args.reset_ratio_min,
        reset_ratio_max=args.reset_ratio_max,
        reset_window_start=args.reset_window_start,
        reset_window_end=args.reset_window_end,
        favorite_page_ready_policy=args.favorite_page_ready_policy,
        timeout_recovery=timeout_recovery,
        adaptive_pacing=adaptive_pacing,
        submit_fast_path=submit_fast_path,
    )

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
        approved_client_width=selected_profile_context.physical_client_width,
        approved_client_height=selected_profile_context.physical_client_height,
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

    safety_max_retry = _safety_max_retry_for_workflow(max_iterations)
    safety = SafetyController(max_retry=safety_max_retry)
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
        reset_window_start=config.reset_window_start,
        reset_window_end=config.reset_window_end,
        favorite_page_ready_policy=config.favorite_page_ready_policy,
        after_cancel_click_ms=config.timing.after_cancel_click_ms,
        max_price_ocr_source=config.max_price_ocr_source,
        max_iterations_user_value=config.timing.max_iterations,
        max_monitor_seconds_user_value=config.timing.max_monitor_seconds,
    )
    digit_template_service = None
    if args.digit_template_shadow or args.max_price_ocr_source == "digit-template":
        min_score = args.digit_template_min_score
        strict_min_score = args.digit_template_strict_min_score
        min_margin = args.digit_template_min_margin
        strict_min_margin = args.digit_template_strict_min_margin
        selected_min_confidence = config.digit_template_confidence_threshold_for("buy.max_price")
        if selected_min_confidence is not None:
            min_score = selected_min_confidence
            strict_min_score = selected_min_confidence
            min_margin = 0.0
            strict_min_margin = 0.0
        digit_template_service = DigitTemplateShadowService(
            DigitTemplateShadowConfig(
                enabled=True,
                write_log=args.digit_template_shadow,
                template_dir=digit_template_template_dir,
                min_score=min_score,
                min_margin=min_margin,
                strict_min_score=strict_min_score,
                strict_min_margin=strict_min_margin,
                log_file=args.digit_template_log_file,
                save_debug_failures=args.digit_template_save_debug_failures,
                debug_failures_dir=DEFAULT_DIGIT_TEMPLATE_DEBUG_FAILURES_DIR,
            ),
            run_id=run_id,
            clock=lambda: datetime.now().astimezone(),
            monotonic=time_module.monotonic,
        )
    digit_template_decision_reader = None
    if args.max_price_ocr_source == "digit-template":
        if digit_template_service is None:
            raise LiveBuyWorkflowError("Digit-template max-price OCR source was selected but no recognizer was configured.")
        digit_template_decision_reader = FixedCoordinateDigitTemplateMaxPriceReader(
            fixed_ocr,
            digit_template_service,
            title_contains=args.title_contains,
            tolerance_px=args.tolerance_px,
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
        digit_template_shadow=digit_template_service,
        digit_template_decision_reader=digit_template_decision_reader,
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
        f"fixed_profile_path: {config.fixed_profile_path}\n"
        f"profile_auto_detected: {str(bool(config.profile_auto_detection)).lower()}\n"
        f"profile_status: {_summary_profile_status(config)}\n"
        f"profile_physical_client: {_summary_profile_size(config)}\n"
        f"profile_match_mode: {config.selected_profile_context.get('profile_match_mode', 'unknown')}\n"
        f"profile_match_tolerance_px: {config.selected_profile_context.get('profile_match_tolerance_px', 'unknown')}\n"
        f"profile_measured_physical_client: {_summary_measured_profile_size(config)}\n"
        f"allow_unvalidated_profile_diagnostic: {str(bool(config.profile_auto_detection.get('unvalidated_diagnostic_allowed'))).lower()}\n"
        f"max_price_ocr_source: {config.max_price_ocr_source}\n"
        f"digit_template_confidence_thresholds: {config.digit_template_confidence_thresholds}\n"
        f"digit_template_confidence_threshold_sources: {config.digit_template_confidence_threshold_sources}\n"
        f"digit_template_template_dir: {config.digit_template_template_dir}\n"
        f"confirm_token_present: {str(bool(config.confirm_submit_token)).lower()}\n"
        f"confirm_token_verified: {str(config.confirm_submit_token == CONFIRM_SUBMIT_TOKEN).lower()}\n"
        f"trusted_max_price_click_token_present: {str(bool(config.trusted_max_price_click_token)).lower()}\n"
        f"trusted_max_price_click_token_verified: {str(config.trusted_max_price_click_token_valid).lower()}\n"
        f"reset_ratio_min: {config.reset_ratio_min}\n"
        f"reset_ratio_max: {config.reset_ratio_max}\n"
        f"reset_window: {config.reset_window_start or 'none'}-{config.reset_window_end or 'none'}\n"
        f"reset_window_active: {str(config.reset_window_enabled).lower()}\n"
        f"reset_window_start_seconds: {config.reset_window_start_seconds}\n"
        f"reset_window_end_seconds: {config.reset_window_end_seconds}\n"
        f"max_iterations_user_value: {config.timing.max_iterations}\n"
        f"iteration_cap_enabled: {str(config.timing.max_iterations > 0).lower()}\n"
        f"max_monitor_seconds_user_value: {config.timing.max_monitor_seconds}\n"
        f"monitor_seconds_cap_enabled: {str(config.timing.max_monitor_seconds > 0).lower()}\n"
        f"favorite_page_ready_policy: {config.favorite_page_ready_policy}\n"
        f"timeout_recovery_policy: {config.timeout_recovery.policy}\n"
        f"timeout_recovery_anchor_row: {config.timeout_recovery.anchor_target_id}\n"
        f"timeout_recovery_max_attempts: {config.timeout_recovery.max_attempts}\n"
        f"row_reload_on_reset_candidate_rejected: {str(config.timeout_recovery.row_reload_on_reset_candidate_rejected).lower()}\n"
        f"adaptive_pacing_enabled: {str(config.adaptive_pacing.enabled).lower()}\n"
        f"adaptive_pacing_fast_iterations: {config.adaptive_pacing.fast_iterations}\n"
        f"adaptive_pacing_slow_iterations: {config.adaptive_pacing.slow_iterations}\n"
        f"adaptive_pacing_slowdown_percent: {config.adaptive_pacing.slowdown_percent}\n"
        f"submit_fast_path: {str(config.submit_fast_path.enabled).lower()}\n"
        f"submit_fast_after_max_price_click_ms: {config.submit_fast_path.after_max_price_click_ms}\n"
        f"submit_fast_force_fast_timing: {str(config.submit_fast_path.force_fast_timing).lower()}\n"
        f"submit_fast_defer_noncritical_flush: {str(config.submit_fast_path.defer_noncritical_flush).lower()}\n"
        f"submit_fast_precompute_static_prechecks: {str(config.submit_fast_path.precompute_static_prechecks).lower()}\n"
        f"submit_fast_keep_confirm_button_ready: {str(config.submit_fast_path.keep_confirm_button_ready).lower()}\n"
        f"submit_fast_skip_confirm_button_ready: {str(config.submit_fast_path.skip_confirm_button_ready).lower()}\n"
        f"allow_submit_fast_readiness_skip_under_50ms: {str(config.submit_fast_path.allow_readiness_skip_under_50ms).lower()}\n"
        "keyboard_price_entry: disabled\n"
        "single_submit_limit: 1 (not configurable)"
    )


def _summary_profile_status(config: LiveBuyConfig) -> str:
    if config.selected_profile_context.get("status"):
        return str(config.selected_profile_context["status"])
    selected = config.profile_auto_detection.get("selected_profile")
    if isinstance(selected, dict) and selected.get("status"):
        return str(selected["status"])
    return "profile_metadata_or_legacy"


def _summary_profile_size(config: LiveBuyConfig) -> str:
    width = config.selected_profile_context.get("physical_client_width")
    height = config.selected_profile_context.get("physical_client_height")
    if isinstance(width, int) and isinstance(height, int):
        return f"{width}x{height}"
    return "loaded_profile"


def _summary_measured_profile_size(config: LiveBuyConfig) -> str:
    width = config.selected_profile_context.get("measured_physical_client_width")
    height = config.selected_profile_context.get("measured_physical_client_height")
    if isinstance(width, int) and isinstance(height, int):
        return f"{width}x{height}"
    return _summary_profile_size(config)


def _safety_max_retry_for_workflow(max_iterations: int) -> int:
    return max_iterations if max_iterations > 0 else 1_000_000


def _resolve_profile_and_template_paths(
    args: argparse.Namespace,
    *,
    window_provider: WindowsWindowProvider,
) -> tuple[Path, Path, dict[str, Any]]:
    if not _is_auto_path(args.fixed_profile):
        if _is_auto_path(args.digit_template_template_dir):
            raise LiveBuyWorkflowError("--digit-template-template-dir auto requires --fixed-profile auto.")
        return (Path(args.fixed_profile), Path(args.digit_template_template_dir), {})

    try:
        registry = FixedProfileRegistry.load(args.profile_registry)
        inspection = inspect_profile_geometry(
            title_contains=args.title_contains,
            registry=registry,
            coordinate_mode=args.coordinate_mode,
            window_provider=window_provider,
            profile_size_tolerance_px=args.profile_size_tolerance_px,
        )
    except FixedProfileRegistryError as exc:
        raise LiveBuyWorkflowError(f"PROFILE_AUTO_DETECT_FAILED: {exc}") from exc
    except Exception as exc:
        raise LiveBuyWorkflowError(f"PROFILE_AUTO_DETECT_FAILED: {exc}") from exc

    if inspection.status == "ambiguous":
        raise LiveBuyWorkflowError("PROFILE_AUTO_DETECT_AMBIGUOUS: multiple profiles match current physical geometry.")
    if inspection.status != "matched" or inspection.selected_profile is None:
        raise LiveBuyWorkflowError(
            "PROFILE_AUTO_DETECT_FAILED: no registered fixed profile matched current physical geometry within tolerance."
        )
    selected = inspection.selected_profile
    metadata = inspection.to_dict()
    metadata["profile_registry"] = str(args.profile_registry)
    metadata["fixed_profile_auto_requested"] = True
    metadata["digit_template_template_dir_auto_requested"] = _is_auto_path(args.digit_template_template_dir)
    fixed_profile_path = _project_local_path(selected.fixed_profile)
    metadata["resolved_fixed_profile_path"] = str(fixed_profile_path)
    if _is_auto_path(args.digit_template_template_dir):
        digit_template_dir = _project_local_path(selected.digit_template_dir)
    else:
        digit_template_dir = Path(args.digit_template_template_dir)
    metadata["resolved_digit_template_dir"] = str(digit_template_dir)
    metadata["selected_profile_context"] = SelectedProfileContext.from_registry_entry(
        selected,
        fixed_profile_path=fixed_profile_path,
        digit_template_dir=digit_template_dir,
        allow_unvalidated_profile_diagnostic=args.allow_unvalidated_profile_diagnostic,
        measured_physical_client_width=inspection.measured_physical_client_width,
        measured_physical_client_height=inspection.measured_physical_client_height,
        profile_match_mode=inspection.profile_match_mode,
        profile_match_tolerance_px=inspection.profile_match_tolerance_px,
        profile_match_warning=inspection.profile_match_warning,
    ).to_dict()
    return (fixed_profile_path, digit_template_dir, metadata)


def _build_selected_profile_context(
    args: argparse.Namespace,
    *,
    profile: FixedCoordinateProfile,
    fixed_profile_path: Path,
    digit_template_dir: Path,
    profile_auto_detection: dict[str, Any],
) -> SelectedProfileContext:
    context_data = profile_auto_detection.get("selected_profile_context")
    if isinstance(context_data, dict):
        return SelectedProfileContext.from_dict(context_data)
    registry_entry = _registry_entry_for_explicit_profile(args.profile_registry, fixed_profile_path)
    if registry_entry is not None:
        return SelectedProfileContext.from_registry_entry(
            registry_entry,
            fixed_profile_path=fixed_profile_path,
            digit_template_dir=digit_template_dir,
            allow_unvalidated_profile_diagnostic=args.allow_unvalidated_profile_diagnostic,
        )
    if profile.reference_client_width == 1920 and profile.reference_client_height == 1080:
        return SelectedProfileContext.diagnostic_from_profile(
            profile_id=profile.profile_id,
            fixed_profile_path=fixed_profile_path,
            digit_template_dir=digit_template_dir,
            physical_client_width=1920,
            physical_client_height=1080,
            status="validated",
            coordinate_mode=args.coordinate_mode,
            allow_unvalidated_profile_diagnostic=False,
        )
    status = _profile_metadata_status(profile)
    if args.mode == LiveBuyMode.MONITOR_TEST.value and args.allow_unvalidated_profile_diagnostic:
        return SelectedProfileContext.diagnostic_from_profile(
            profile_id=profile.profile_id,
            fixed_profile_path=fixed_profile_path,
            digit_template_dir=digit_template_dir,
            physical_client_width=profile.reference_client_width,
            physical_client_height=profile.reference_client_height,
            status=status,
            coordinate_mode=args.coordinate_mode,
            allow_unvalidated_profile_diagnostic=True,
        )
    raise LiveBuyWorkflowError(
        "PROFILE_GEOMETRY_REJECTED: explicit fixed profile is not registry-approved; non-1920 profiles are "
        "diagnostic-only for monitor-test with --allow-unvalidated-profile-diagnostic."
    )


def _registry_entry_for_explicit_profile(
    registry_path: Path,
    fixed_profile_path: Path,
) -> FixedProfileRegistryEntry | None:
    try:
        registry = FixedProfileRegistry.load(registry_path)
    except FixedProfileRegistryError:
        return None
    expected = _normalize_for_match(fixed_profile_path)
    for entry in registry.profiles:
        if _normalize_for_match(_project_local_path(entry.fixed_profile)) == expected:
            return entry
    return None


def _validate_profile_against_selected_context(
    profile: FixedCoordinateProfile,
    selected_profile_context: SelectedProfileContext,
) -> None:
    if profile.reference_client_width != selected_profile_context.physical_client_width:
        raise LiveBuyWorkflowError(
            "PROFILE_GEOMETRY_REJECTED: loaded profile width does not match selected profile context."
        )
    if profile.reference_client_height != selected_profile_context.physical_client_height:
        raise LiveBuyWorkflowError(
            "PROFILE_GEOMETRY_REJECTED: loaded profile height does not match selected profile context."
        )
    if profile.coordinate_mode != selected_profile_context.coordinate_mode:
        raise LiveBuyWorkflowError(
            "PROFILE_GEOMETRY_REJECTED: loaded profile coordinate mode does not match selected profile context."
        )


def _validate_profile_status_for_mode(
    *,
    mode: str,
    selected_profile_context: SelectedProfileContext,
    allow_unvalidated_profile_diagnostic: bool,
    submit_fast_skip_confirm_button_ready: bool,
) -> None:
    if selected_profile_context.status != "unvalidated":
        return
    if mode == LiveBuyMode.MONITOR_TEST.value and allow_unvalidated_profile_diagnostic:
        return
    if mode == LiveBuyMode.EXECUTE.value:
        suffix = " Submit-fast readiness skip also requires a validated profile." if submit_fast_skip_confirm_button_ready else ""
        raise LiveBuyWorkflowError(f"PROFILE_NOT_VALIDATED_FOR_EXECUTE: execute requires a validated profile.{suffix}")
    raise LiveBuyWorkflowError(
        "PROFILE_NOT_VALIDATED: unvalidated fixed profiles are allowed only in monitor-test with "
        "--allow-unvalidated-profile-diagnostic."
    )


def _resolve_digit_template_confidence_thresholds(
    args: argparse.Namespace,
    *,
    selected_profile_context: SelectedProfileContext,
) -> tuple[dict[str, float], dict[str, str]]:
    thresholds = dict(selected_profile_context.digit_template_min_confidence)
    sources = {target_id: "profile_registry" for target_id in thresholds}
    overrides = getattr(args, "digit_template_min_confidence_override_map", None)
    if overrides is None:
        overrides = _parse_digit_template_min_confidence_overrides(
            getattr(args, "digit_template_min_confidence_override", [])
        )
    if not overrides:
        return thresholds, sources

    mode = str(args.mode)
    if mode == LiveBuyMode.EXECUTE.value:
        if selected_profile_context.status != "validated":
            raise LiveBuyWorkflowError(
                "DIGIT_TEMPLATE_CONFIDENCE_THRESHOLD_OVERRIDE_REJECTED: execute requires a validated "
                "registry profile for confidence overrides."
            )
        for target_id, override_value in overrides.items():
            registry_value = selected_profile_context.digit_template_confidence_for(target_id)
            if registry_value is None or abs(registry_value - override_value) > 0.000001:
                raise LiveBuyWorkflowError(
                    "DIGIT_TEMPLATE_CONFIDENCE_THRESHOLD_OVERRIDE_REJECTED: execute can only use "
                    "overrides that exactly match the selected registry threshold."
                )
    elif mode != LiveBuyMode.MONITOR_TEST.value:
        raise LiveBuyWorkflowError(
            "DIGIT_TEMPLATE_CONFIDENCE_THRESHOLD_OVERRIDE_REJECTED: live confidence overrides are "
            "diagnostic-only and supported only in monitor-test or validated execute registry matches."
        )

    for target_id, override_value in overrides.items():
        thresholds[target_id] = override_value
        sources[target_id] = "override"
    return thresholds, sources


def _parse_digit_template_min_confidence_overrides(values: Sequence[str] | None) -> dict[str, float]:
    overrides: dict[str, float] = {}
    for raw in values or []:
        if "=" not in raw:
            raise LiveBuyWorkflowError(
                "--digit-template-min-confidence-override must use TARGET=VALUE, for example buy.max_price=0.50."
            )
        target_id, raw_value = raw.split("=", 1)
        target_id = target_id.strip()
        if not target_id:
            raise LiveBuyWorkflowError("--digit-template-min-confidence-override target cannot be empty.")
        try:
            value = float(raw_value.strip())
        except ValueError as exc:
            raise LiveBuyWorkflowError(
                f"--digit-template-min-confidence-override for {target_id} must be numeric."
            ) from exc
        if value < 0.50 or value > 1.00:
            raise LiveBuyWorkflowError(
                "--digit-template-min-confidence-override values must be between 0.50 and 1.00."
            )
        if target_id in overrides:
            raise LiveBuyWorkflowError(
                f"--digit-template-min-confidence-override was supplied more than once for {target_id}."
            )
        overrides[target_id] = value
    return overrides


def _profile_metadata_status(profile: FixedCoordinateProfile) -> str:
    raw_status = (profile.metadata or {}).get("status")
    if isinstance(raw_status, str) and raw_status.strip().lower() == "unvalidated":
        return "unvalidated"
    return "validated"


def _is_auto_path(value: object) -> bool:
    return str(value).strip().lower() == "auto"


def _project_local_path(path: Path) -> Path:
    return path if path.is_absolute() else ROOT / path


def _normalize_for_match(path: Path) -> str:
    try:
        return str(path.resolve()).lower()
    except OSError:
        return str(path.absolute()).lower()


def _print_guidance(output: Callable[[str], None], *, dry_run_info: bool) -> None:
    output("Controlled Live BUY Workflow")
    output("Default mode is guidance only: no window enumeration, capture, OCR, click, or typing.")
    output("This command supports BUY only. Favorite SELL is handled by an independent command; keyboard price entry is not implemented.")
    output("Use --mode click-smoke-test, --mode monitor-test, --mode reset-price-test, or --mode execute with --verify-window.")
    output("Without --enable-real-actions, click requests are recorded as WOULD_CLICK only.")
    output("Real confirmation additionally requires --allow-submit-buy and token CONFIRM_SINGLE_BUY.")
    if dry_run_info:
        output("click-smoke-test: select row, open BUY, read max price, cancel, stop; never submit.")
        output("monitor-test: select row, baseline read, reopen/read/compare/cancel until reset or limit; never submit.")
        output("reset-price-test: monitor until reset, click max price once, skip price-input OCR, stop before confirm.")
        output("execute: baseline, reset monitoring, max-price click, one confirm, direct order-row verification.")
        output("digit-template shadow: optional buy.max_price comparison logging; it never changes live decisions.")
        output("max-price OCR source: engine by default; digit-template is allowed in execute only with all submit and trusted-click gates.")
        output("reset-window loop: --reset-window-start HH:MM:SS --reset-window-end HH:MM:SS, with optional --favorite-page-ready-policy delay-only.")
        output("timeout recovery: --timeout-recovery-policy favorite-row-reload suppresses blind cancel and reloads row 01 -> target row after pre-submit BUY-open timeouts.")
        output("adaptive pacing: --adaptive-pacing-enabled alternates configured fast iterations with slowed iterations using multiplier percent.")
        output("submit-fast-path: optional execute-only path reduces noncritical reset-to-confirm delay while keeping confirm readiness and click guards.")
        output("--fixed-profile auto prefers an exact physical client match, then a unique registered profile within the configured size tolerance; no runtime coordinate scaling is used.")
        output("monitor-test arming text: ARM BUY MONITOR TEST.")
        output("reset-price-test arming text: ARM BUY RESET PRICE TEST.")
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
