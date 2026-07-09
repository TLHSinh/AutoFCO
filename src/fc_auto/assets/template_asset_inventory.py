from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable

from fc_auto.domain.errors import AssetValidationError


SUPPORTED_TEMPLATE_EXTENSIONS = frozenset({".png"})


@dataclass(frozen=True)
class ExpectedTemplateAsset:
    template_id: str
    filename: str
    group: str
    required: bool

    def expected_path(self, base_dir: Path) -> Path:
        return base_dir / self.filename

    def to_dict(self, *, base_dir: Path | None = None) -> dict[str, object]:
        data: dict[str, object] = {
            "template_id": self.template_id,
            "filename": self.filename,
            "group": self.group,
            "required": self.required,
        }
        if base_dir is not None:
            data["expected_path"] = str(self.expected_path(base_dir))
        return data


@dataclass(frozen=True)
class TemplateAssetReport:
    template_id: str
    filename: str
    group: str
    required: bool
    expected_path: str
    exists: bool
    status: str
    message: str
    size_bytes: int | None = None

    def to_dict(self) -> dict[str, object]:
        return {
            "template_id": self.template_id,
            "filename": self.filename,
            "group": self.group,
            "required": self.required,
            "expected_path": self.expected_path,
            "exists": self.exists,
            "status": self.status,
            "message": self.message,
            "size_bytes": self.size_bytes,
        }


@dataclass(frozen=True)
class TemplateInventoryReport:
    base_dir: str
    ready: bool
    status: str
    message: str
    templates: tuple[TemplateAssetReport, ...] = field(default_factory=tuple)
    unexpected_files: tuple[str, ...] = field(default_factory=tuple)

    def missing_required(self) -> tuple[TemplateAssetReport, ...]:
        return tuple(report for report in self.templates if report.required and report.status != "present")

    def to_dict(self) -> dict[str, object]:
        return {
            "base_dir": self.base_dir,
            "ready": self.ready,
            "status": self.status,
            "message": self.message,
            "templates": [report.to_dict() for report in self.templates],
            "unexpected_files": list(self.unexpected_files),
        }


class TemplateAssetInventory:
    def __init__(
        self,
        base_dir: str | Path = Path("assets/templates/fc_online"),
        expected_templates: Iterable[ExpectedTemplateAsset] | None = None,
    ) -> None:
        self.base_dir = Path(base_dir)
        self._expected_templates = (
            tuple(expected_templates) if expected_templates is not None else expected_template_assets()
        )
        self._validate_definitions()

    @property
    def expected_templates(self) -> tuple[ExpectedTemplateAsset, ...]:
        return self._expected_templates

    def inspect(self) -> TemplateInventoryReport:
        reports = tuple(self._build_report(template) for template in self._expected_templates)
        missing_required = tuple(report for report in reports if report.required and report.status != "present")
        ready = not missing_required
        status = "ready" if ready else "incomplete"
        if ready:
            message = "All required core template assets are present and non-empty."
        else:
            missing_names = ", ".join(report.filename for report in missing_required)
            message = f"Required core template assets are missing or invalid: {missing_names}."
        return TemplateInventoryReport(
            base_dir=str(self.base_dir),
            ready=ready,
            status=status,
            message=message,
            templates=reports,
            unexpected_files=self._unexpected_files(),
        )

    def to_dict(self) -> dict[str, object]:
        return {
            "base_dir": str(self.base_dir),
            "expected_templates": [
                template.to_dict(base_dir=self.base_dir) for template in self._expected_templates
            ],
        }

    def _validate_definitions(self) -> None:
        seen_ids: set[str] = set()
        seen_filenames: set[str] = set()
        for template in self._expected_templates:
            if not template.template_id.strip():
                raise AssetValidationError("Template asset id is required.")
            if template.template_id in seen_ids:
                raise AssetValidationError(f"Duplicate template asset id: {template.template_id}")
            seen_ids.add(template.template_id)
            if not template.filename.strip():
                raise AssetValidationError(f"Template filename is required for {template.template_id}.")
            if template.filename in seen_filenames:
                raise AssetValidationError(f"Duplicate template filename: {template.filename}")
            seen_filenames.add(template.filename)
            if Path(template.filename).suffix.lower() not in SUPPORTED_TEMPLATE_EXTENSIONS:
                raise AssetValidationError(f"Unsupported template asset extension: {template.filename}")
            if not template.group.strip():
                raise AssetValidationError(f"Template group is required for {template.template_id}.")

    def _build_report(self, template: ExpectedTemplateAsset) -> TemplateAssetReport:
        expected_path = template.expected_path(self.base_dir)
        if not expected_path.exists():
            return TemplateAssetReport(
                template_id=template.template_id,
                filename=template.filename,
                group=template.group,
                required=template.required,
                expected_path=str(expected_path),
                exists=False,
                status="missing",
                message=_missing_message(template),
            )
        size_bytes = expected_path.stat().st_size
        if size_bytes <= 0:
            return TemplateAssetReport(
                template_id=template.template_id,
                filename=template.filename,
                group=template.group,
                required=template.required,
                expected_path=str(expected_path),
                exists=True,
                status="empty",
                message=f"Template asset exists but is empty: {template.filename}.",
                size_bytes=size_bytes,
            )
        return TemplateAssetReport(
            template_id=template.template_id,
            filename=template.filename,
            group=template.group,
            required=template.required,
            expected_path=str(expected_path),
            exists=True,
            status="present",
            message=f"Template asset is present and non-empty: {template.filename}.",
            size_bytes=size_bytes,
        )

    def _unexpected_files(self) -> tuple[str, ...]:
        if not self.base_dir.exists():
            return ()
        expected_names = {template.filename for template in self._expected_templates}
        return tuple(
            sorted(
                path.name
                for path in self.base_dir.iterdir()
                if path.is_file() and path.name not in expected_names
            )
        )


def expected_template_assets() -> tuple[ExpectedTemplateAsset, ...]:
    return (
        ExpectedTemplateAsset("buy_button", "buy_button.png", "buy", True),
        ExpectedTemplateAsset("sell_button", "sell_button.png", "sell", True),
        ExpectedTemplateAsset("buy_window", "buy_window.png", "buy", True),
        ExpectedTemplateAsset("sell_window", "sell_window.png", "sell", True),
        ExpectedTemplateAsset("buy_confirm_button", "buy_confirm_button.png", "buy", True),
        ExpectedTemplateAsset("buy_cancel_button", "buy_cancel_button.png", "buy", True),
        ExpectedTemplateAsset("sell_confirm_button", "sell_confirm_button.png", "sell", True),
        ExpectedTemplateAsset("sell_cancel_button", "sell_cancel_button.png", "sell", True),
        ExpectedTemplateAsset("favorite_list_area", "favorite_list_area.png", "favorite", False),
        ExpectedTemplateAsset("favorite_row_1", "favorite_row_1.png", "favorite", False),
        ExpectedTemplateAsset("favorite_row_2", "favorite_row_2.png", "favorite", False),
        ExpectedTemplateAsset(
            "buy_max_price_label_or_region",
            "buy_max_price_label_or_region.png",
            "price/input",
            False,
        ),
        ExpectedTemplateAsset("buy_price_input", "buy_price_input.png", "price/input", False),
        ExpectedTemplateAsset("buy_quantity_input", "buy_quantity_input.png", "price/input", False),
        ExpectedTemplateAsset("buy_order_table", "buy_order_table.png", "table", False),
        ExpectedTemplateAsset("buy_order_table_last_row", "buy_order_table_last_row.png", "table", False),
        ExpectedTemplateAsset(
            "sell_min_price_label_or_region",
            "sell_min_price_label_or_region.png",
            "price/input",
            False,
        ),
        ExpectedTemplateAsset("sell_price_input", "sell_price_input.png", "price/input", False),
        ExpectedTemplateAsset("sell_quantity_input", "sell_quantity_input.png", "price/input", False),
        ExpectedTemplateAsset("sell_order_table", "sell_order_table.png", "table", False),
        ExpectedTemplateAsset("sell_order_table_first_row", "sell_order_table_first_row.png", "table", False),
        ExpectedTemplateAsset("success_popup", "success_popup.png", "popup", False),
        ExpectedTemplateAsset("error_popup", "error_popup.png", "popup", False),
    )


def _missing_message(template: ExpectedTemplateAsset) -> str:
    if template.required:
        return f"Required core template is missing: {template.filename}."
    if template.group == "popup":
        return f"Optional future popup template is missing: {template.filename}."
    return f"Optional support template is missing: {template.filename}."
