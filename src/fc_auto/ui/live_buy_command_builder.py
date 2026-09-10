from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
import subprocess

from fc_auto.ui.live_buy_models import LiveBuyUiConfig, UiRunPaths, timestamp_slug


FAVORITE_CAPTURE_TARGETS = (
    "favorite.player_rows_area,favorite.player_row_01,favorite.player_row_02,"
    "favorite.player_row_03,favorite.player_row_04,favorite.buy_open_button"
)
BUY_CAPTURE_TARGETS = (
    "buy.max_price,buy.price_input,buy.order_table,buy.order_table_last_row,"
    "buy.max_price_click,buy.confirm_button,buy.cancel_button"
)


@dataclass(frozen=True, slots=True)
class BuiltUiCommand:
    arguments: tuple[str, ...]
    description: str
    safety_label: str
    run_paths: UiRunPaths | None = None
    arming_phrase: str | None = None

    def as_list(self) -> list[str]:
        return list(self.arguments)

    def preview(self, python_executable: str = "python") -> str:
        return subprocess.list2cmdline([python_executable, *self.arguments])


class LiveBuyCommandBuilder:
    CONFIRM_SUBMIT_TOKEN = "CONFIRM_SINGLE_BUY"
    TRUSTED_MAX_PRICE_CLICK_TOKEN = "TRUST_BUY_MAX_PRICE_CLICK"

    def __init__(self, *, now_factory=None) -> None:
        self._now_factory = now_factory or (lambda: datetime.now().astimezone())

    def normalize_window(self, config: LiveBuyUiConfig) -> BuiltUiCommand:
        return BuiltUiCommand(
            arguments=(
                "scripts/check_game_window.py",
                "--normalize-window",
                "--title-contains",
                config.title_contains,
                "--desired-client-width",
                "1280",
                "--desired-client-height",
                "720",
                "--desired-window-left",
                "0",
                "--desired-window-top",
                "0",
                "--tolerance-px",
                "5",
            ),
            description="Normalize FC Online client",
            safety_label="WINDOW MOVE/RESIZE ONLY",
        )

    def inspect_geometry(self, config: LiveBuyUiConfig) -> BuiltUiCommand:
        return BuiltUiCommand(
            arguments=(
                "scripts/inspect_game_geometry.py",
                "--title-contains",
                config.title_contains,
                "--profile-registry",
                config.profile_registry,
            ),
            description="Inspect FC Online geometry",
            safety_label="NO CLICK / NO OCR / NO SUBMIT",
        )

    def benchmark_ocr(self, geometry: str) -> BuiltUiCommand:
        if geometry == "1920x1080":
            suffix = "1920x1080_conf065"
            template_root = "configs/ocr_digit_templates/fc_online_1920x1080_physical/v1"
            validation_root = "exports/ocr_digit_validation/fc_online_1920x1080_physical/v1/buy.max_price"
            extra: tuple[str, ...] = ("--min-confidence", "0.65")
        elif geometry == "1600x900":
            suffix = "1600x900_conf050"
            template_root = "configs/ocr_digit_templates/fc_online_1600x900_physical/v1"
            validation_root = "exports/ocr_digit_validation/fc_online_1600x900_physical/v1/buy.max_price"
            extra = ("--min-confidence", "0.50")
        else:
            raise ValueError("Benchmark geometry must be 1920x1080 or 1600x900.")
        arguments = (
            "scripts/benchmark_digit_templates.py",
            "--template-dir",
            template_root,
            "--validation-dir",
            validation_root,
            "--target-id",
            "buy.max_price",
            "--labels-csv",
            f"{validation_root}/labels.csv",
            *extra,
            "--output-json",
            f"exports/diagnostics/digit_template_benchmark_buy_max_price_{suffix}.json",
            "--save-debug-failures",
            f"exports/diagnostics/digit_template_failures_{suffix}",
        )
        return BuiltUiCommand(
            arguments=arguments,
            description=f"Benchmark buy.max_price OCR ({geometry})",
            safety_label="OFFLINE OCR ONLY",
        )

    def monitor_test(
        self,
        config: LiveBuyUiConfig,
        *,
        allow_unvalidated_diagnostic: bool = False,
    ) -> BuiltUiCommand:
        config.validate_monitor()
        paths = self._run_paths("monitor", config=config)
        arguments = [
            "scripts/run_live_buy_workflow.py",
            "--mode",
            "monitor-test",
            "--enable-real-actions",
            *self._common_live_arguments(config),
            "--max-iterations",
            str(config.max_iterations_monitor),
            "--max-monitor-seconds",
            str(config.max_monitor_seconds),
            "--timeout-recovery-max-attempts",
            str(min(config.timeout_recovery_max_attempts, 20)),
            "--price-read-log-file",
            str(paths.price_read_log),
            "--log-file",
            str(paths.event_log),
        ]
        if allow_unvalidated_diagnostic:
            arguments.append("--allow-unvalidated-profile-diagnostic")
        return BuiltUiCommand(
            arguments=tuple(arguments),
            description="Run BUY monitor-test",
            safety_label="REAL NON-SUBMIT CLICKS / BUY SUBMIT BLOCKED",
            run_paths=paths,
            arming_phrase="ARM BUY MONITOR TEST",
        )

    def execute_buy(self, config: LiveBuyUiConfig) -> BuiltUiCommand:
        config.validate_execute()
        if not self.static_submit_token_policy_ready():
            raise ValueError("Static submit token policy is missing or invalid.")
        paths = self._run_paths("execute", config=config, include_output=True)
        arguments = [
            "scripts/run_live_buy_workflow.py",
            "--mode",
            "execute",
            "--enable-real-actions",
            "--allow-submit-buy",
            "--confirm-submit-token",
            self.CONFIRM_SUBMIT_TOKEN,
            "--trusted-max-price-click-token",
            self.TRUSTED_MAX_PRICE_CLICK_TOKEN,
            *self._common_live_arguments(config),
            "--reset-ratio-min",
            str(config.reset_ratio_min),
            "--reset-ratio-max",
            str(config.reset_ratio_max),
            "--max-iterations",
            str(config.max_iterations_execute),
            "--max-monitor-seconds",
            str(config.max_monitor_seconds),
            "--timeout-recovery-max-attempts",
            str(config.timeout_recovery_max_attempts),
            "--success-quantity-less-than",
            str(config.success_quantity_less_than),
            "--post-submit-reopen-delay-ms",
            str(config.post_submit_reopen_delay_ms),
            "--post-submit-verify-timeout-ms",
            str(config.post_submit_verify_timeout_ms),
            "--post-submit-verify-poll-ms",
            str(config.post_submit_verify_poll_ms),
            "--order-row-ocr-retry-limit",
            str(config.order_row_ocr_retry_limit),
            "--order-row-ocr-retry-delay-ms",
            str(config.order_row_ocr_retry_delay_ms),
            "--after-max-price-click-ms",
            str(config.after_max_price_click_ms),
            "--after-confirm-click-ms",
            str(config.after_confirm_click_ms),
            "--price-read-log-file",
            str(paths.price_read_log),
            "--log-file",
            str(paths.event_log),
            "--output-json",
            str(paths.output_json),
        ]
        self._append_execute_flags(arguments, config)
        return BuiltUiCommand(
            arguments=tuple(arguments),
            description="Execute one guarded BUY",
            safety_label="REAL CLICKS / SINGLE BUY SUBMIT ENABLED",
            run_paths=paths,
            arming_phrase="ARM SINGLE BUY",
        )

    def static_submit_token_policy_ready(self) -> bool:
        return (
            self.CONFIRM_SUBMIT_TOKEN == "CONFIRM_SINGLE_BUY"
            and self.TRUSTED_MAX_PRICE_CLICK_TOKEN == "TRUST_BUY_MAX_PRICE_CLICK"
        )

    def capture_regions(
        self,
        config: LiveBuyUiConfig,
        *,
        fixed_profile_path: str,
        page: str,
    ) -> BuiltUiCommand:
        if not fixed_profile_path or fixed_profile_path == "auto":
            raise ValueError("Inspect geometry before capture so a concrete fixed profile is known.")
        if page not in {"favorite", "buy"}:
            raise ValueError("Capture page must be favorite or buy.")
        stamp = timestamp_slug(self._now_factory())
        targets = FAVORITE_CAPTURE_TARGETS if page == "favorite" else BUY_CAPTURE_TARGETS
        output_dir = Path(config.diagnostics_directory) / "fixed_profile_validation" / f"ui_{page}_{stamp}"
        return BuiltUiCommand(
            arguments=(
                "scripts/capture_fixed_profile_regions.py",
                "--title-contains",
                config.title_contains,
                "--fixed-profile",
                fixed_profile_path,
                "--coordinate-mode",
                "physical",
                "--output-dir",
                str(output_dir),
                "--targets",
                targets,
                "--draw-clicks",
                "--draw-regions",
                "--save-crops",
                "--save-json",
            ),
            description=f"Capture {page} fixed-profile regions",
            safety_label="CAPTURE ONLY / NO CLICK / NO SUBMIT",
        )

    def _common_live_arguments(self, config: LiveBuyUiConfig) -> list[str]:
        arguments = [
            "--workflow",
            "buy",
            "--favorite-row-index",
            str(config.favorite_row_index),
            "--start-now",
            "--verify-window",
            "--title-contains",
            config.title_contains,
            "--fixed-profile",
            "auto",
            "--profile-registry",
            config.profile_registry,
            "--coordinate-mode",
            "physical",
            "--engine",
            "auto",
            "--max-price-ocr-source",
            "digit-template",
            "--digit-template-template-dir",
            "auto",
            "--reset-window-start",
            config.reset_window_start,
            "--reset-window-end",
            config.reset_window_end,
            "--favorite-page-ready-policy",
            config.favorite_page_ready_policy,
            "--timeout-recovery-policy",
            config.timeout_recovery_policy,
            "--timeout-recovery-anchor-row-index",
            str(config.timeout_recovery_anchor_row_index),
            "--timeout-recovery-anchor-row-delay-ms",
            str(config.timeout_recovery_anchor_row_delay_ms),
            "--timeout-recovery-target-row-delay-ms",
            str(config.timeout_recovery_target_row_delay_ms),
            "--foreground-acquire-timeout-ms",
            str(config.foreground_acquire_timeout_ms),
            "--foreground-poll-ms",
            str(config.foreground_poll_ms),
            "--foreground-stable-ms",
            str(config.foreground_stable_ms),
            "--after-row-select-ms",
            str(config.after_row_select_ms),
            "--after-open-click-ms",
            str(config.after_open_click_ms),
            "--after-cancel-click-ms",
            str(config.after_cancel_click_ms),
            "--buy-window-open-timeout-ms",
            str(config.buy_window_open_timeout_ms),
            "--ocr-retry-delay-ms",
            str(config.ocr_retry_delay_ms),
            "--loop-delay-ms",
            str(config.loop_delay_ms),
        ]
        if config.row_reload_on_reset_candidate_rejected:
            arguments.append("--row-reload-on-reset-candidate-rejected")
        if config.price_read_console:
            arguments.append("--price-read-console")
        return arguments

    def _append_execute_flags(self, arguments: list[str], config: LiveBuyUiConfig) -> None:
        if config.adaptive_pacing_enabled:
            arguments.extend(
                [
                    "--adaptive-pacing-enabled",
                    "--adaptive-pacing-fast-iterations",
                    str(config.adaptive_pacing_fast_iterations),
                    "--adaptive-pacing-slow-iterations",
                    str(config.adaptive_pacing_slow_iterations),
                    "--adaptive-pacing-slowdown-percent",
                    str(config.adaptive_pacing_slowdown_percent),
                ]
            )
        if config.submit_fast_path:
            arguments.extend(
                [
                    "--submit-fast-path",
                    "--submit-fast-after-max-price-click-ms",
                    str(config.submit_fast_after_max_price_click_ms),
                ]
            )
            if config.submit_fast_force_fast_timing:
                arguments.append("--submit-fast-force-fast-timing")
            if config.submit_fast_defer_noncritical_flush:
                arguments.append("--submit-fast-defer-noncritical-flush")
            if config.submit_fast_precompute_static_prechecks:
                arguments.append("--submit-fast-precompute-static-prechecks")
            if config.submit_fast_skip_confirm_button_ready:
                arguments.append("--submit-fast-skip-confirm-button-ready")
            if config.allow_submit_fast_readiness_skip_under_50ms:
                arguments.append("--allow-submit-fast-readiness-skip-under-50ms")

    def _run_paths(
        self,
        mode: str,
        *,
        config: LiveBuyUiConfig,
        include_output: bool = False,
    ) -> UiRunPaths:
        stamp = timestamp_slug(self._now_factory())
        event_log = Path(config.log_directory) / f"ui_buy_{mode}_events_{stamp}.log"
        price_log = Path(config.log_directory) / f"ui_buy_{mode}_price_reads_{stamp}.log"
        output = (
            Path(config.diagnostics_directory) / f"ui_buy_{mode}_result_{stamp}.json"
            if include_output
            else None
        )
        return UiRunPaths(event_log=event_log, price_read_log=price_log, output_json=output)
