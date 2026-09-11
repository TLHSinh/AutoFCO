from __future__ import annotations

from dataclasses import asdict, dataclass, fields
from datetime import datetime
from pathlib import Path
import re
from typing import Any

from fc_auto.ui.theme import THEME_CHOICES, normalize_theme_id


_TIME_PATTERN = re.compile(r"^(?:[01]\d|2[0-3]):[0-5]\d:[0-5]\d$")
_NON_PERSISTED_FIELDS = {
    "allow_submit_buy",
    "allow_submit_sell",
    "confirm_submit_token",
    "trusted_max_price_click_token",
    "trusted_min_price_click_token",
}
_LIVE_RUN_UI_VISIBILITY_MODES = {"ask_each_time", "minimize_before_run", "keep_visible"}
BUY_SPEED_PRESET_TIMINGS: dict[str, dict[str, int]] = {
    "speed_1": {
        "after_open_click_ms": 500,
        "after_cancel_click_ms": 200,
        "order_row_ocr_retry_delay_ms": 100,
    },
    "speed_2": {
        "after_open_click_ms": 250,
        "after_cancel_click_ms": 150,
        "order_row_ocr_retry_delay_ms": 50,
    },
    "speed_3": {
        "after_open_click_ms": 50,
        "after_cancel_click_ms": 80,
        "order_row_ocr_retry_delay_ms": 50,
    },
}
BUY_SPEED_PRESET_IDS: tuple[str, ...] = tuple(BUY_SPEED_PRESET_TIMINGS)
_BUY_SPEED_MODES = {*BUY_SPEED_PRESET_IDS, "custom"}

SELL_SPEED_PRESET_TIMINGS: dict[str, dict[str, int]] = {
    "speed_1": {
        "after_open_click_ms": 500,
        "after_cancel_click_ms": 200,
        "order_row_ocr_retry_delay_ms": 150,
    },
    "speed_2": {
        "after_open_click_ms": 250,
        "after_cancel_click_ms": 150,
        "order_row_ocr_retry_delay_ms": 150,
    },
    "speed_3": {
        "after_open_click_ms": 50,
        "after_cancel_click_ms": 80,
        "order_row_ocr_retry_delay_ms": 150,
    },
}


@dataclass(slots=True)
class LiveBuyUiConfig:
    language: str = "vi"
    title_contains: str = "FC ONLINE"
    workflow: str = "buy"
    favorite_row_index: int = 3
    coordinate_mode: str = "physical"
    fixed_profile: str = "auto"
    profile_registry: str = "configs/fixed_profiles/profile_registry.json"
    max_price_ocr_source: str = "digit-template"
    min_price_ocr_source: str = "digit-template"
    digit_template_template_dir: str = "auto"
    reset_window_start: str = "00:00:00"
    reset_window_end: str = "23:59:59"
    reset_ratio_min: float = 0.70
    reset_ratio_max: float = 1.50
    success_quantity_less_than: int = 5
    speed_preset: str = "speed_1"
    max_iterations_monitor: int = 80
    max_iterations_execute: int = 0
    max_monitor_seconds: int = 0
    favorite_page_ready_policy: str = "delay-only"
    timeout_recovery_policy: str = "favorite-row-reload"
    timeout_recovery_anchor_row_index: int = 1
    timeout_recovery_anchor_row_delay_ms: int = 350
    timeout_recovery_target_row_delay_ms: int = 1000
    timeout_recovery_max_attempts: int = 40
    row_reload_on_reset_candidate_rejected: bool = True
    foreground_acquire_timeout_ms: int = 10000
    foreground_poll_ms: int = 100
    foreground_stable_ms: int = 300
    after_row_select_ms: int = 1000
    after_open_click_ms: int = 500
    after_cancel_click_ms: int = 200
    after_max_price_click_ms: int = 50
    after_min_price_click_ms: int = 150
    after_confirm_click_ms: int = 100
    post_submit_reopen_delay_ms: int = 200
    post_submit_verify_timeout_ms: int = 10000
    post_submit_verify_poll_ms: int = 100
    order_row_ocr_retry_limit: int = 10
    order_row_ocr_retry_delay_ms: int = 100
    buy_window_open_timeout_ms: int = 4000
    sell_window_open_timeout_ms: int = 4000
    ocr_retry_delay_ms: int = 50
    loop_delay_ms: int = 0
    adaptive_pacing_enabled: bool = True
    adaptive_pacing_fast_iterations: int = 35
    adaptive_pacing_slow_iterations: int = 10
    adaptive_pacing_slowdown_percent: int = 250
    submit_fast_path: bool = True
    submit_fast_after_max_price_click_ms: int = 20
    submit_fast_after_min_price_click_ms: int = 20
    submit_fast_force_fast_timing: bool = True
    submit_fast_defer_noncritical_flush: bool = True
    submit_fast_precompute_static_prechecks: bool = True
    submit_fast_skip_confirm_button_ready: bool = True
    allow_submit_fast_readiness_skip_under_50ms: bool = True
    price_read_console: bool = True
    enable_real_actions_monitor: bool = True
    enable_real_actions_execute: bool = True
    log_directory: str = "exports/logs"
    diagnostics_directory: str = "exports/diagnostics"
    theme: str = "soft_light"
    responsive_density: str = "auto"
    compact_mode_preference: bool = True
    live_run_ui_visibility_mode: str = "ask_each_time"
    remember_live_run_ui_visibility_choice: bool = False
    minimize_ui_before_live_run: bool = True
    restore_ui_after_live_run: bool = True
    focus_game_before_live_run: bool = True
    countdown_before_live_run: bool = True
    countdown_seconds: int = 3
    require_admin_for_live_runs: bool = True
    emergency_stop_hotkey: str = "Alt+S"
    enable_global_emergency_hotkey: bool = True
    run_section_states: dict[str, bool] | None = None
    advanced_sections_expanded: dict[str, bool] | None = None
    window_width: int = 420
    window_height: int = 860
    window_x: int | None = None
    window_y: int | None = None
    allow_submit_buy: bool = False
    allow_submit_sell: bool = False
    confirm_submit_token: str = ""
    trusted_max_price_click_token: str = ""
    trusted_min_price_click_token: str = ""

    def validate_common(self) -> None:
        if self.language not in {"vi", "en"}:
            raise ValueError("UI language must be vi or en.")
        if self.workflow not in {"buy", "sell"}:
            raise ValueError("Live workflow must be buy or sell.")
        if self.coordinate_mode != "physical":
            raise ValueError("Live BUY requires physical coordinate mode.")
        if self.fixed_profile != "auto":
            raise ValueError("Live BUY UI requires fixed profile auto-selection.")
        if self.digit_template_template_dir != "auto":
            raise ValueError("Live BUY UI requires digit-template directory auto-selection.")
        price_source = (
            self.max_price_ocr_source if self.workflow == "buy" else self.min_price_ocr_source
        )
        if price_source != "digit-template":
            target = "buy.max_price" if self.workflow == "buy" else "sell.min_price"
            raise ValueError(f"{target} must use digit-template decision OCR.")
        if self.live_run_ui_visibility_mode not in _LIVE_RUN_UI_VISIBILITY_MODES:
            raise ValueError("Live-run UI visibility mode is invalid.")
        self.theme = normalize_theme_id(self.theme)
        if self.theme not in THEME_CHOICES:
            raise ValueError("UI theme is invalid.")
        if not self.emergency_stop_hotkey.strip():
            raise ValueError("Emergency stop hotkey is required.")
        validate_hhmmss(self.reset_window_start, "Reset window start")
        validate_hhmmss(self.reset_window_end, "Reset window end")
        if not 1 <= self.favorite_row_index <= 14:
            raise ValueError("Favorite row must be between 1 and 14.")
        if self.success_quantity_less_than <= 0:
            raise ValueError("Success quantity threshold must be positive.")
        if self.speed_preset not in _BUY_SPEED_MODES:
            raise ValueError("BUY speed preset must be speed_1, speed_2, speed_3, or custom.")
        if self.reset_ratio_min <= 0 or self.reset_ratio_max < self.reset_ratio_min:
            raise ValueError("Reset ratio bounds must be positive and ordered.")
        if not 0 <= self.countdown_seconds <= 30:
            raise ValueError("Live-run countdown must be between 0 and 30 seconds.")
        if self.window_width < 300:
            raise ValueError("Window width must be at least 300.")
        if self.window_height < 400:
            raise ValueError("Window height must be at least 400.")
        for name in (
            "foreground_acquire_timeout_ms",
            "foreground_poll_ms",
            "foreground_stable_ms",
            "after_row_select_ms",
            "after_open_click_ms",
            "after_cancel_click_ms",
            "after_max_price_click_ms",
            "after_min_price_click_ms",
            "after_confirm_click_ms",
            "post_submit_reopen_delay_ms",
            "post_submit_verify_timeout_ms",
            "post_submit_verify_poll_ms",
            "order_row_ocr_retry_delay_ms",
            "buy_window_open_timeout_ms",
            "sell_window_open_timeout_ms",
            "ocr_retry_delay_ms",
            "loop_delay_ms",
        ):
            if getattr(self, name) < 0:
                raise ValueError(f"{name} must be non-negative.")

    def validate_monitor(self) -> None:
        self.validate_common()
        if self.max_iterations_monitor <= 0:
            raise ValueError("Monitor max iterations must be positive.")
        if (
            self.allow_submit_buy
            or self.allow_submit_sell
            or self.confirm_submit_token
            or self.trusted_max_price_click_token
            or self.trusted_min_price_click_token
        ):
            raise ValueError("Monitor-test cannot include submission gates or tokens.")

    def validate_execute(self) -> None:
        self.validate_common()
        acknowledged = self.allow_submit_buy if self.workflow == "buy" else self.allow_submit_sell
        if not acknowledged:
            raise ValueError(
                f"Execute requires explicit {self.workflow.upper()} submission acknowledgement."
            )
        if self.submit_fast_skip_confirm_button_ready:
            if not self.submit_fast_path:
                raise ValueError("Confirm readiness skip requires submit-fast-path.")
            if (
                self.submit_fast_delay_ms < 50
                and not self.allow_submit_fast_readiness_skip_under_50ms
            ):
                raise ValueError(
                    "Submit-fast readiness skip below 50ms requires explicit acknowledgement."
                )

    @property
    def submit_fast_delay_ms(self) -> int:
        if self.workflow == "sell":
            return self.submit_fast_after_min_price_click_ms
        return self.submit_fast_after_max_price_click_ms

    def persistent_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        for field_name in _NON_PERSISTED_FIELDS:
            payload.pop(field_name, None)
        return payload

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> "LiveBuyUiConfig":
        allowed = {item.name for item in fields(cls)} - _NON_PERSISTED_FIELDS
        values = {key: value for key, value in payload.items() if key in allowed}
        if "speed_preset" not in values:
            values["speed_preset"] = detect_buy_speed_preset(payload)
        if "theme" in values:
            values["theme"] = normalize_theme_id(str(values["theme"]))
        if "live_run_ui_visibility_mode" not in values and "minimize_ui_before_live_run" in values:
            values["live_run_ui_visibility_mode"] = (
                "minimize_before_run" if values.get("minimize_ui_before_live_run") is True else "ask_each_time"
            )
        if "run_section_states" not in values:
            legacy = values.get("advanced_sections_expanded")
            if isinstance(legacy, dict):
                aliases = {
                    "quick_controls": "quick_start",
                    "basic_buy_setup": "buy_setup",
                    "live_safety": "environment",
                    "live_visibility": "live_behavior",
                    "live_buy_steps": "workflow_steps",
                    "timeout_recovery": "recovery",
                    "command_preview": "command_details",
                }
                migrated: dict[str, bool] = {}
                for key, expanded in legacy.items():
                    normalized = key.removesuffix("_expanded")
                    migrated[aliases.get(normalized, normalized)] = bool(expanded)
                values["run_section_states"] = migrated
        return cls(**values)


def apply_buy_speed_preset(config: LiveBuyUiConfig, preset_id: str) -> LiveBuyUiConfig:
    """Apply only the three UI pacing values that distinguish a BUY speed preset."""
    try:
        timings = BUY_SPEED_PRESET_TIMINGS[preset_id]
    except KeyError as exc:
        raise ValueError(f"Unknown BUY speed preset: {preset_id}.") from exc
    for field_name, value in timings.items():
        setattr(config, field_name, value)
    config.speed_preset = preset_id
    return config


def apply_workflow_speed_preset(
    config: LiveBuyUiConfig, preset_id: str
) -> LiveBuyUiConfig:
    timings_by_workflow = (
        SELL_SPEED_PRESET_TIMINGS if config.workflow == "sell" else BUY_SPEED_PRESET_TIMINGS
    )
    try:
        timings = timings_by_workflow[preset_id]
    except KeyError as exc:
        raise ValueError(f"Unknown speed preset: {preset_id}.") from exc
    for field_name, value in timings.items():
        setattr(config, field_name, value)
    config.speed_preset = preset_id
    return config


def apply_workflow_defaults(config: LiveBuyUiConfig, workflow: str) -> LiveBuyUiConfig:
    if workflow not in {"buy", "sell"}:
        raise ValueError("Live workflow must be buy or sell.")
    config.workflow = workflow
    if workflow == "sell":
        config.reset_ratio_min = 0.60
        config.success_quantity_less_than = 3
        config.timeout_recovery_max_attempts = 20
        config.after_min_price_click_ms = 150
        config.after_confirm_click_ms = 150
        config.post_submit_reopen_delay_ms = 700
        config.post_submit_verify_timeout_ms = 4000
        config.post_submit_verify_poll_ms = 150
        config.order_row_ocr_retry_limit = 5
        config.sell_window_open_timeout_ms = 4000
        config.submit_fast_skip_confirm_button_ready = False
        config.allow_submit_fast_readiness_skip_under_50ms = False
    else:
        config.reset_ratio_min = 0.70
        config.success_quantity_less_than = 5
        config.timeout_recovery_max_attempts = 40
        config.after_max_price_click_ms = 50
        config.after_confirm_click_ms = 100
        config.post_submit_reopen_delay_ms = 200
        config.post_submit_verify_timeout_ms = 10000
        config.post_submit_verify_poll_ms = 100
        config.order_row_ocr_retry_limit = 10
        config.buy_window_open_timeout_ms = 4000
        config.submit_fast_skip_confirm_button_ready = True
        config.allow_submit_fast_readiness_skip_under_50ms = True
    return apply_workflow_speed_preset(config, config.speed_preset)


def detect_buy_speed_preset(values: LiveBuyUiConfig | dict[str, Any]) -> str:
    """Return the matching preset without changing manually configured timings."""
    def current_value(field_name: str) -> Any:
        if isinstance(values, LiveBuyUiConfig):
            return getattr(values, field_name)
        default = LiveBuyUiConfig.__dataclass_fields__[field_name].default
        return values.get(field_name, default)

    for preset_id, timings in BUY_SPEED_PRESET_TIMINGS.items():
        if all(current_value(name) == expected for name, expected in timings.items()):
            return preset_id
    return "custom"


def detect_workflow_speed_preset(values: LiveBuyUiConfig) -> str:
    timings_by_workflow = (
        SELL_SPEED_PRESET_TIMINGS if values.workflow == "sell" else BUY_SPEED_PRESET_TIMINGS
    )
    for preset_id, timings in timings_by_workflow.items():
        if all(getattr(values, name) == expected for name, expected in timings.items()):
            return preset_id
    return "custom"


@dataclass(frozen=True, slots=True)
class UiRunPaths:
    event_log: Path
    price_read_log: Path
    output_json: Path | None = None


@dataclass(slots=True)
class UiProfileState:
    profile_id: str = "unknown"
    status: str = "unknown"
    physical_client: str = "unknown"
    canonical_physical_client: str = "unknown"
    measured_delta: str = "unknown"
    profile_match_tolerance_px: str = "unknown"
    profile_match_warning: str = ""
    fixed_profile_path: str = ""
    digit_template_dir: str = ""
    ocr_threshold: str = "default"
    geometry_match_status: str = "not inspected"
    last_inspect_time: str = "never"

    @property
    def is_validated(self) -> bool:
        return self.status.lower() == "validated"


def validate_hhmmss(value: str, label: str = "Time") -> str:
    text = value.strip()
    if not _TIME_PATTERN.fullmatch(text):
        raise ValueError(f"{label} must use HH:MM:SS.")
    return text


def timestamp_slug(now: datetime | None = None) -> str:
    return (now or datetime.now().astimezone()).strftime("%Y%m%d_%H%M%S")
