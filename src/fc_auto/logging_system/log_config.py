from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True, slots=True)
class LogConfig:
    log_dir: Path = Path("data/logs")
    file_name: str = "fc_auto.log"
    level: str = "INFO"

    @property
    def log_path(self) -> Path:
        return self.log_dir / self.file_name
