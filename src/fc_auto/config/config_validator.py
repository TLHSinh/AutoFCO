from __future__ import annotations

import re
from typing import Any

from fc_auto.domain.enums import ActionType, OcrEngineType, SpeedMode
from fc_auto.domain.errors import ConfigValidationError

RESET_EXPRESSION_PATTERN = re.compile(r"^[LC]-[0-5][0-9]$")


class ConfigValidator:
    def validate_app_config(self, config: dict[str, Any]) -> None:
        self._require(config, "version", int)
        self._validate_database(config.get("database"))
        self.validate_profile(config.get("profile"))
        self._validate_safety(config.get("safety"))
        self._validate_ocr(config.get("ocr"))
        self._validate_regions_pointer(config.get("regions"))

    def validate_profile(self, profile: Any) -> None:
        if not isinstance(profile, dict):
            raise ConfigValidationError("profile must be an object.")
        self._require(profile, "name", str)
        self._require_min_int(profile, "position", 1)
        self._require_min_int(profile, "quantity", 1)
        self._require_min_int(profile, "retry_interval_ms", 0)
        self._require_min_int(profile, "max_retry", 1)
        self._require(profile, "stop_when_success", bool)
        self._require_enum(profile, "action_type", ActionType)
        self._require_enum(profile, "speed_mode", SpeedMode)
        self._require_reset_expression(profile, "reset_start")
        self._require_reset_expression(profile, "reset_end")

    def validate_region(self, region: dict[str, Any]) -> None:
        self._require(region, "name", str)
        self._require_min_int(region, "x", 0)
        self._require_min_int(region, "y", 0)
        self._require_min_int(region, "width", 1)
        self._require_min_int(region, "height", 1)

    def _validate_database(self, database: Any) -> None:
        if not isinstance(database, dict):
            raise ConfigValidationError("database must be an object.")
        self._require(database, "path", str)

    def _validate_safety(self, safety: Any) -> None:
        if not isinstance(safety, dict):
            raise ConfigValidationError("safety must be an object.")
        self._require(safety, "emergency_stop_hotkey", str)
        self._require(safety, "focus_guard_enabled", bool)
        self._require(safety, "region_guard_enabled", bool)
        self._require(safety, "screenshot_on_error", bool)

    def _validate_ocr(self, ocr: Any) -> None:
        if not isinstance(ocr, dict):
            raise ConfigValidationError("ocr must be an object.")
        threshold = ocr.get("confidence_threshold")
        if not isinstance(threshold, int | float) or not 0 <= threshold <= 1:
            raise ConfigValidationError("ocr.confidence_threshold must be between 0 and 1.")
        self._require_enum(ocr, "primary_engine", OcrEngineType)
        self._require_enum(ocr, "fallback_engine", OcrEngineType)

    def _validate_regions_pointer(self, regions: Any) -> None:
        if not isinstance(regions, dict):
            raise ConfigValidationError("regions must be an object.")
        self._require(regions, "path", str)

    def _require(self, data: dict[str, Any], key: str, expected_type: type) -> None:
        if key not in data:
            raise ConfigValidationError(f"{key} is required.")
        if not isinstance(data[key], expected_type):
            raise ConfigValidationError(f"{key} must be {expected_type.__name__}.")

    def _require_min_int(self, data: dict[str, Any], key: str, minimum: int) -> None:
        self._require(data, key, int)
        if data[key] < minimum:
            raise ConfigValidationError(f"{key} must be greater than or equal to {minimum}.")

    def _require_enum(self, data: dict[str, Any], key: str, enum_type: type) -> None:
        self._require(data, key, str)
        allowed = {item.value for item in enum_type}
        if data[key] not in allowed:
            raise ConfigValidationError(f"{key} must be one of {sorted(allowed)}.")

    def _require_reset_expression(self, data: dict[str, Any], key: str) -> None:
        self._require(data, key, str)
        if not RESET_EXPRESSION_PATTERN.match(data[key]):
            raise ConfigValidationError(f"{key} must use format L-40 or C-15.")
