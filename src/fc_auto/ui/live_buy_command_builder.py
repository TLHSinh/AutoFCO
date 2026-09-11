from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
import subprocess

from fc_auto.ui.live_buy_models import LiveBuyUiConfig, UiRunPaths, timestamp_slug


FAVORITE_CAPTURE_TARGETS = (
    "favorite.player_rows_area,favorite.player_row_01,favorite.player_row_02,"
    "favorite.player_row_03,favorite.player_row_04,favorite.buy_open_button,"
    "favorite.sell_open_button"
)
BUY_CAPTURE_TARGETS = (
    "buy.max_price,buy.price_input,buy.order_table,buy.order_table_last_row,"
    "buy.max_price_click,buy.confirm_button,buy.cancel_button"
)
SELL_CAPTURE_TARGETS = (
    "sell.min_price,sell.price_input,sell.order_table,sell.order_table_first_row,"
    "sell.min_price_click,sell.confirm_button,sell.cancel_button"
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
    CONFIRM_SELL_SUBMIT_TOKEN = "CONFIRM_SINGLE_SELL"
    TRUSTED_MIN_PRICE_CLICK_TOKEN = "TRUST_SELL_MIN_PRICE_CLICK"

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

    def benchmark_ocr(self, geometry: str, workflow: str = "buy") -> BuiltUiCommand:
        if workflow not in {"buy", "sell"}:
            raise ValueError("Benchmark workflow must be buy or sell.")
        target_id = "sell.min_price" if workflow == "sell" else "buy.max_price"
        if geometry == "1920x1080":
            suffix = "1920x1080_conf065"
            template_root = "configs/ocr_digit_templates/fc_online_1920x1080_physical/v1"
            validation_root = f"exports/ocr_digit_validation/fc_online_1920x1080_physical/v1/{target_id}"
            extra: tuple[str, ...] = ("--min-confidence", "0.65")
        elif geometry == "1600x900":
            suffix = "1600x900_conf050"
            template_root = "configs/ocr_digit_templates/fc_online_1600x900_physical/v1"
            validation_root = f"exports/ocr_digit_validation/fc_online_1600x900_physical/v1/{target_id}"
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
            target_id,
            "--labels-csv",
            f"{validation_root}/labels.csv",
            *extra,
            "--output-json",
            f"exports/diagnostics/digit_template_benchmark_{target_id.replace('.', '_')}_{suffix}.json",
            "--save-debug-failures",
            f"exports/diagnostics/digit_template_failures_{target_id.replace('.', '_')}_{suffix}",
        )
        return BuiltUiCommand(
            arguments=arguments,
            description=f"Benchmark {target_id} OCR ({geometry})",
            safety_label="OFFLINE OCR ONLY",
        )

    def monitor_test(
        self,
        config: LiveBuyUiConfig,
        *,
        allow_unvalidated_diagnostic: bool = False,
    ) -> BuiltUiCommand:
        config.validate_monitor()
        paths = self._run_paths("monitor", config=config, include_output=True)
        workflow = config.workflow
        arguments = [
            self._workflow_script(workflow),
            "--mode",
            "monitor-test",
            "--enable-real-actions",
            *self._common_live_arguments(config),
            "--max-iterations",
            str(config.max_iterations_monitor),
            "--max-monitor-seconds",
            str(config.max_monitor_seconds),
            "--reset-ratio-min",
            str(config.reset_ratio_min),
            "--reset-ratio-max",
            str(config.reset_ratio_max),
            "--timeout-recovery-max-attempts",
            str(min(config.timeout_recovery_max_attempts, 20)),
            "--price-read-log-file",
            str(paths.price_read_log),
            "--log-file",
            str(paths.event_log),
            "--output-json",
            str(paths.output_json),
        ]
        arguments.append("--include-failed-price-reads")
        if allow_unvalidated_diagnostic:
            arguments.append("--allow-unvalidated-profile-diagnostic")
        return BuiltUiCommand(
            arguments=tuple(arguments),
            description=f"Run {workflow.upper()} monitor-test",
            safety_label=f"REAL NON-SUBMIT CLICKS / {workflow.upper()} SUBMIT BLOCKED",
            run_paths=paths,
            arming_phrase=f"ARM {workflow.upper()} MONITOR TEST",
        )

    def execute_buy(self, config: LiveBuyUiConfig) -> BuiltUiCommand:
        config.workflow = "buy"
        return self.execute(config)

    def execute(self, config: LiveBuyUiConfig) -> BuiltUiCommand:
        config.validate_execute()
        workflow = config.workflow
        if not self.static_submit_token_policy_ready(workflow):
            raise ValueError("Static submit token policy is missing or invalid.")
        paths = self._run_paths("execute", config=config, include_output=True)
        arguments = [
            self._workflow_script(workflow),
            "--mode",
            "execute",
            "--enable-real-actions",
            f"--allow-submit-{workflow}",
            "--confirm-submit-token",
            self._confirm_token(workflow),
            self._trusted_click_flag(workflow),
            self._trusted_click_token(workflow),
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
            self._after_price_click_flag(workflow),
            str(self._after_price_click_ms(config)),
            "--after-confirm-click-ms",
            str(config.after_confirm_click_ms),
            "--price-read-log-file",
            str(paths.price_read_log),
            "--log-file",
            str(paths.event_log),
            "--output-json",
            str(paths.output_json),
        ]
        arguments.append("--include-failed-price-reads")
        self._append_execute_flags(arguments, config)
        return BuiltUiCommand(
            arguments=tuple(arguments),
            description=f"Execute one guarded {workflow.upper()}",
            safety_label=f"REAL CLICKS / SINGLE {workflow.upper()} SUBMIT ENABLED",
            run_paths=paths,
            arming_phrase=f"ARM SINGLE {workflow.upper()}",
        )

    def static_submit_token_policy_ready(self, workflow: str = "buy") -> bool:
        if workflow == "sell":
            return (
                self.CONFIRM_SELL_SUBMIT_TOKEN == "CONFIRM_SINGLE_SELL"
                and self.TRUSTED_MIN_PRICE_CLICK_TOKEN == "TRUST_SELL_MIN_PRICE_CLICK"
            )
        return self.CONFIRM_SUBMIT_TOKEN == "CONFIRM_SINGLE_BUY" and (
            self.TRUSTED_MAX_PRICE_CLICK_TOKEN == "TRUST_BUY_MAX_PRICE_CLICK"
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
        if page not in {"favorite", "buy", "sell"}:
            raise ValueError("Capture page must be favorite, buy, or sell.")
        stamp = timestamp_slug(self._now_factory())
        targets = {
            "favorite": FAVORITE_CAPTURE_TARGETS,
            "buy": BUY_CAPTURE_TARGETS,
            "sell": SELL_CAPTURE_TARGETS,
        }[page]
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
        workflow = config.workflow
        arguments = [
            "--workflow",
            workflow,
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
            self._price_ocr_source_flag(workflow),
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
            self._window_open_timeout_flag(workflow),
            str(self._window_open_timeout_ms(config)),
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
                    self._submit_fast_delay_flag(config.workflow),
                    str(config.submit_fast_delay_ms),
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
        workflow = config.workflow
        event_log = Path(config.log_directory) / f"ui_{workflow}_{mode}_events_{stamp}.log"
        price_log = Path(config.log_directory) / f"ui_{workflow}_{mode}_price_reads_{stamp}.log"
        output = (
            Path(config.diagnostics_directory) / f"ui_{workflow}_{mode}_result_{stamp}.json"
            if include_output
            else None
        )
        return UiRunPaths(event_log=event_log, price_read_log=price_log, output_json=output)

    @staticmethod
    def _workflow_script(workflow: str) -> str:
        return f"scripts/run_live_{workflow}_workflow.py"

    def _confirm_token(self, workflow: str) -> str:
        return self.CONFIRM_SELL_SUBMIT_TOKEN if workflow == "sell" else self.CONFIRM_SUBMIT_TOKEN

    def _trusted_click_token(self, workflow: str) -> str:
        if workflow == "sell":
            return self.TRUSTED_MIN_PRICE_CLICK_TOKEN
        return self.TRUSTED_MAX_PRICE_CLICK_TOKEN

    @staticmethod
    def _trusted_click_flag(workflow: str) -> str:
        return "--trusted-min-price-click-token" if workflow == "sell" else "--trusted-max-price-click-token"

    @staticmethod
    def _price_ocr_source_flag(workflow: str) -> str:
        return "--min-price-ocr-source" if workflow == "sell" else "--max-price-ocr-source"

    @staticmethod
    def _window_open_timeout_flag(workflow: str) -> str:
        return "--sell-window-open-timeout-ms" if workflow == "sell" else "--buy-window-open-timeout-ms"

    @staticmethod
    def _window_open_timeout_ms(config: LiveBuyUiConfig) -> int:
        if config.workflow == "sell":
            return config.sell_window_open_timeout_ms
        return config.buy_window_open_timeout_ms

    @staticmethod
    def _after_price_click_flag(workflow: str) -> str:
        return "--after-min-price-click-ms" if workflow == "sell" else "--after-max-price-click-ms"

    @staticmethod
    def _after_price_click_ms(config: LiveBuyUiConfig) -> int:
        if config.workflow == "sell":
            return config.after_min_price_click_ms
        return config.after_max_price_click_ms

    @staticmethod
    def _submit_fast_delay_flag(workflow: str) -> str:
        if workflow == "sell":
            return "--submit-fast-after-min-price-click-ms"
        return "--submit-fast-after-max-price-click-ms"
