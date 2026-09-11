from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from fc_auto.ui.live_buy_models import LiveBuyUiConfig


DEFAULT_SETTINGS_PATH = Path("configs/ui/live_buy_ui_settings.json")
_SECRET_FRAGMENTS = (
    "arming",
    "arm_phrase",
    "confirm_submit_token",
    "trusted_max_price_click_token",
    "trusted_min_price_click_token",
)


class SettingsStore:
    def __init__(self, path: str | Path = DEFAULT_SETTINGS_PATH) -> None:
        self.path = Path(path)

    def load(self) -> LiveBuyUiConfig:
        if not self.path.exists():
            return LiveBuyUiConfig()
        try:
            payload = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise ValueError(f"Could not load UI settings: {exc}") from exc
        if not isinstance(payload, dict):
            raise ValueError("UI settings must be a JSON object.")
        return LiveBuyUiConfig.from_dict(self._strip_secrets(payload))

    def save(self, config: LiveBuyUiConfig) -> Path:
        payload = self._strip_secrets(config.persistent_dict())
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        return self.path

    def _strip_secrets(self, payload: dict[str, Any]) -> dict[str, Any]:
        return {
            key: value
            for key, value in payload.items()
            if not any(fragment in key.lower() for fragment in _SECRET_FRAGMENTS)
        }
