from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable

from fc_auto.domain.errors import AssetValidationError


SUPPORTED_IMAGE_EXTENSIONS = frozenset({".png", ".jpg", ".jpeg"})


@dataclass(frozen=True)
class AnnotatedScreenshotAsset:
    asset_id: str
    filename: str
    related_region_codes: tuple[str, ...]

    def expected_path(self, base_dir: Path) -> Path:
        return base_dir / self.filename

    def to_dict(self, *, base_dir: Path | None = None) -> dict[str, object]:
        data: dict[str, object] = {
            "asset_id": self.asset_id,
            "filename": self.filename,
            "related_region_codes": list(self.related_region_codes),
        }
        if base_dir is not None:
            data["expected_path"] = str(self.expected_path(base_dir))
        return data


@dataclass(frozen=True)
class AnnotatedScreenshotReport:
    asset_id: str
    expected_path: str
    exists: bool
    status: str
    message: str
    related_region_codes: tuple[str, ...] = field(default_factory=tuple)

    def to_dict(self) -> dict[str, object]:
        return {
            "asset_id": self.asset_id,
            "expected_path": self.expected_path,
            "exists": self.exists,
            "status": self.status,
            "message": self.message,
            "related_region_codes": list(self.related_region_codes),
        }


class AnnotatedScreenshotRegistry:
    def __init__(
        self,
        base_dir: str | Path = Path("assets/screenshots/annotated"),
        assets: Iterable[AnnotatedScreenshotAsset] | None = None,
    ) -> None:
        self.base_dir = Path(base_dir)
        self._assets = tuple(assets) if assets is not None else expected_annotated_screenshots()
        self._validate_definitions()

    @property
    def assets(self) -> tuple[AnnotatedScreenshotAsset, ...]:
        return self._assets

    def validate(self, *, strict: bool = False) -> tuple[AnnotatedScreenshotReport, ...]:
        reports = tuple(self._build_report(asset) for asset in self._assets)
        if strict:
            failures = [report for report in reports if report.status != "present"]
            if failures:
                failed_ids = ", ".join(report.asset_id for report in failures)
                raise AssetValidationError(f"Annotated screenshot validation failed: {failed_ids}")
        return reports

    def to_dict(self) -> dict[str, object]:
        return {
            "base_dir": str(self.base_dir),
            "assets": [asset.to_dict(base_dir=self.base_dir) for asset in self._assets],
        }

    def _validate_definitions(self) -> None:
        seen_ids: set[str] = set()
        for asset in self._assets:
            if not asset.asset_id.strip():
                raise AssetValidationError("Annotated screenshot asset id is required.")
            if asset.asset_id in seen_ids:
                raise AssetValidationError(f"Duplicate annotated screenshot asset id: {asset.asset_id}")
            seen_ids.add(asset.asset_id)
            if not asset.filename.strip():
                raise AssetValidationError(f"Annotated screenshot filename is required for {asset.asset_id}.")

    def _build_report(self, asset: AnnotatedScreenshotAsset) -> AnnotatedScreenshotReport:
        expected_path = asset.expected_path(self.base_dir)
        extension = expected_path.suffix.lower()
        if extension not in SUPPORTED_IMAGE_EXTENSIONS:
            return AnnotatedScreenshotReport(
                asset_id=asset.asset_id,
                expected_path=str(expected_path),
                exists=expected_path.exists(),
                status="invalid_extension",
                message=f"Unsupported annotated screenshot extension: {extension or '<none>'}.",
                related_region_codes=asset.related_region_codes,
            )
        if not expected_path.exists():
            return AnnotatedScreenshotReport(
                asset_id=asset.asset_id,
                expected_path=str(expected_path),
                exists=False,
                status="missing",
                message="Required annotated screenshot is missing.",
                related_region_codes=asset.related_region_codes,
            )
        if expected_path.stat().st_size <= 0:
            return AnnotatedScreenshotReport(
                asset_id=asset.asset_id,
                expected_path=str(expected_path),
                exists=True,
                status="empty",
                message="Required annotated screenshot is empty.",
                related_region_codes=asset.related_region_codes,
            )
        return AnnotatedScreenshotReport(
            asset_id=asset.asset_id,
            expected_path=str(expected_path),
            exists=True,
            status="present",
            message="Required annotated screenshot is present and non-empty.",
            related_region_codes=asset.related_region_codes,
        )


def expected_annotated_screenshots() -> tuple[AnnotatedScreenshotAsset, ...]:
    return (
        AnnotatedScreenshotAsset(
            asset_id="favorite_players_page_annotated",
            filename="favorite_players_page_annotated.png",
            related_region_codes=("R01", "R02", "R03", "R04", "R05"),
        ),
        AnnotatedScreenshotAsset(
            asset_id="buy_player_window_annotated",
            filename="buy_player_window_annotated.png",
            related_region_codes=("B01", "B02", "B03", "B04", "B05", "B06", "B07", "B08"),
        ),
        AnnotatedScreenshotAsset(
            asset_id="sell_player_window_annotated",
            filename="sell_player_window_annotated.png",
            related_region_codes=("S01", "S02", "S03", "S04", "S05", "S06", "S07", "S08"),
        ),
    )
