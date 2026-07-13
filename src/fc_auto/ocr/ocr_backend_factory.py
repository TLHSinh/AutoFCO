from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass, field
from importlib.util import find_spec
from pathlib import Path
import shutil
from typing import Any, Callable, Protocol

from fc_auto.capture.image_frame import ImageFrame
from fc_auto.domain.errors import OcrEngineError
from fc_auto.ocr.ocr_engine import OcrEngine
from fc_auto.ocr.ocr_result import OcrResult
from fc_auto.ocr.ocr_service import OcrService


BackendEngineFactory = Callable[[], OcrEngine]
ModuleChecker = Callable[[str], bool]
ExecutableChecker = Callable[[str | None], bool]


SUPPORTED_OCR_BACKENDS = ("none", "fake", "paddle", "tesseract", "auto")


DEFAULT_FAKE_TEXT_BY_REGION: dict[str, str] = {
    "B02": "140,000B",
    "B03": "150,000B",
    "B08": "150,000B qty 1",
    "S02": "114000B",
    "S03": "110000B",
    "S08": "110000B qty 1",
}


class OcrBackendFactoryError(OcrEngineError):
    """Raised when an OCR backend choice cannot be resolved."""


class BackendStatusLike(Protocol):
    def to_dict(self) -> dict[str, Any]:
        ...


@dataclass(frozen=True, slots=True)
class OcrBackendStatus:
    engine: str
    available: bool
    message: str
    selected_engine: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        object.__setattr__(self, "engine", _normalize_backend(self.engine))
        if self.selected_engine is not None:
            object.__setattr__(self, "selected_engine", _normalize_backend(self.selected_engine))
        if not isinstance(self.available, bool):
            raise OcrBackendFactoryError("OCR backend availability must be a boolean.")
        if not isinstance(self.message, str) or not self.message.strip():
            raise OcrBackendFactoryError("OCR backend status message is required.")
        object.__setattr__(self, "message", self.message.strip())
        object.__setattr__(self, "metadata", deepcopy(self.metadata))

    def to_dict(self) -> dict[str, Any]:
        return {
            "engine": self.engine,
            "available": self.available,
            "message": self.message,
            "selected_engine": self.selected_engine,
            "metadata": deepcopy(self.metadata),
        }


@dataclass(frozen=True, slots=True)
class OcrBackendBuildResult:
    requested_engine: str
    selected_engine: str
    available: bool
    ocr_service: OcrService | None
    status: OcrBackendStatus

    def __post_init__(self) -> None:
        object.__setattr__(self, "requested_engine", _normalize_backend(self.requested_engine))
        object.__setattr__(self, "selected_engine", _normalize_backend(self.selected_engine))
        if not isinstance(self.available, bool):
            raise OcrBackendFactoryError("OCR backend build availability must be a boolean.")
        if not isinstance(self.status, OcrBackendStatus):
            raise OcrBackendFactoryError("OCR backend build result requires a status object.")

    def to_dict(self) -> dict[str, Any]:
        return {
            "requested_engine": self.requested_engine,
            "selected_engine": self.selected_engine,
            "available": self.available,
            "status": self.status.to_dict(),
        }


@dataclass(slots=True)
class FakeOcrEngine:
    text_by_region: dict[str, str] = field(default_factory=lambda: deepcopy(DEFAULT_FAKE_TEXT_BY_REGION))
    confidence: float = 0.99
    engine_name: str = "fake"

    def __post_init__(self) -> None:
        self.text_by_region = {str(key): str(value) for key, value in self.text_by_region.items()}
        if not 0.0 <= self.confidence <= 1.0:
            raise OcrBackendFactoryError("Fake OCR confidence must be between 0.0 and 1.0.")

    def recognize(self, frame: ImageFrame, *, region_name: str) -> list[OcrResult]:
        if not isinstance(frame, ImageFrame):
            raise OcrEngineError("Fake OCR requires an ImageFrame input.")
        clean_region_name = region_name.strip()
        if not clean_region_name:
            raise OcrEngineError("Fake OCR region name is required.")
        raw_text = self.text_by_region.get(clean_region_name, "")
        return [
            OcrResult(
                raw_text=raw_text,
                normalized_text=raw_text.strip() or None,
                numeric_value=None,
                confidence=self.confidence,
                region_name=clean_region_name,
                engine_name=self.engine_name,
                metadata={"backend": self.engine_name},
            )
        ]


class OcrBackendFactory:
    def __init__(
        self,
        *,
        fake_text_by_region: dict[str, str] | None = None,
        module_checker: ModuleChecker | None = None,
        paddle_engine_factory: BackendEngineFactory | None = None,
        tesseract_engine_factory: BackendEngineFactory | None = None,
        auto_order: tuple[str, ...] = ("paddle", "tesseract"),
        tesseract_cmd: str | None = None,
        tesseract_executable_checker: ExecutableChecker | None = None,
    ) -> None:
        self._fake_text_by_region = deepcopy(fake_text_by_region or DEFAULT_FAKE_TEXT_BY_REGION)
        self._module_checker = module_checker or _module_available
        self._paddle_engine_factory = paddle_engine_factory
        self._tesseract_engine_factory = tesseract_engine_factory
        self._auto_order = tuple(_normalize_backend(item) for item in auto_order)
        self._tesseract_cmd = tesseract_cmd.strip() if isinstance(tesseract_cmd, str) and tesseract_cmd.strip() else None
        self._tesseract_executable_checker = tesseract_executable_checker or _tesseract_executable_available

    def list_statuses(self) -> dict[str, OcrBackendStatus]:
        return {engine: self.status(engine) for engine in SUPPORTED_OCR_BACKENDS}

    def status(self, engine: str) -> OcrBackendStatus:
        clean_engine = _normalize_backend(engine)
        if clean_engine == "none":
            return OcrBackendStatus(
                engine="none",
                available=True,
                message="No OCR backend selected; supplied-image reads will report OCR as unconfigured.",
                selected_engine="none",
                metadata={"configured": False},
            )
        if clean_engine == "fake":
            return OcrBackendStatus(
                engine="fake",
                available=True,
                message="Deterministic fake OCR backend is available for tests and diagnostics.",
                selected_engine="fake",
                metadata={"configured": True, "region_count": len(self._fake_text_by_region)},
            )
        if clean_engine == "paddle":
            return self._real_status("paddle", module_name="paddleocr")
        if clean_engine == "tesseract":
            return self._tesseract_status()
        return self._auto_status()

    def create_service(self, engine: str, *, tesseract_config: str | None = None) -> OcrBackendBuildResult:
        clean_engine = _normalize_backend(engine)
        if clean_engine == "auto":
            return self._create_auto_service(tesseract_config=tesseract_config)

        status = self.status(clean_engine)
        if not status.available:
            return OcrBackendBuildResult(
                requested_engine=clean_engine,
                selected_engine=clean_engine,
                available=False,
                ocr_service=None,
                status=status,
            )
        if clean_engine == "none":
            return OcrBackendBuildResult(
                requested_engine=clean_engine,
                selected_engine=clean_engine,
                available=True,
                ocr_service=None,
                status=status,
            )
        engine_instance = self._create_engine(clean_engine, tesseract_config=tesseract_config)
        return OcrBackendBuildResult(
            requested_engine=clean_engine,
            selected_engine=clean_engine,
            available=True,
            ocr_service=OcrService(primary_engine=engine_instance),
            status=status,
        )

    def _create_auto_service(self, *, tesseract_config: str | None = None) -> OcrBackendBuildResult:
        for candidate in self._auto_order:
            if candidate in {"none", "auto"}:
                continue
            candidate_status = self.status(candidate)
            if not candidate_status.available:
                continue
            engine_instance = self._create_engine(candidate, tesseract_config=tesseract_config)
            status = OcrBackendStatus(
                engine="auto",
                available=True,
                message=f"Auto OCR selected {candidate}.",
                selected_engine=candidate,
                metadata={"auto_order": self._auto_order, "selected_status": candidate_status.to_dict()},
            )
            return OcrBackendBuildResult(
                requested_engine="auto",
                selected_engine=candidate,
                available=True,
                ocr_service=OcrService(primary_engine=engine_instance),
                status=status,
            )

        status = OcrBackendStatus(
            engine="auto",
            available=False,
            message="Auto OCR could not find an available real OCR backend.",
            selected_engine=None,
            metadata={"auto_order": self._auto_order},
        )
        return OcrBackendBuildResult(
            requested_engine="auto",
            selected_engine="auto",
            available=False,
            ocr_service=None,
            status=status,
        )

    def _create_engine(self, engine: str, *, tesseract_config: str | None = None) -> OcrEngine:
        clean_engine = _normalize_backend(engine)
        if clean_engine == "fake":
            return FakeOcrEngine(text_by_region=self._fake_text_by_region)
        if clean_engine == "paddle":
            if self._paddle_engine_factory is not None:
                return self._paddle_engine_factory()
            from fc_auto.ocr.paddle_ocr_engine import PaddleOcrEngine

            return PaddleOcrEngine()
        if clean_engine == "tesseract":
            if self._tesseract_engine_factory is not None:
                return self._tesseract_engine_factory()
            from fc_auto.ocr.tesseract_engine import TesseractEngine
            if self._tesseract_cmd is not None:
                return TesseractEngine(
                    backend_factory=lambda: _configured_pytesseract(self._tesseract_cmd or ""),
                    config=tesseract_config or "",
                )
            return TesseractEngine(config=tesseract_config or "")
        raise OcrBackendFactoryError(f"Backend {clean_engine!r} cannot create an OCR service.")

    def _real_status(self, engine: str, *, module_name: str) -> OcrBackendStatus:
        available = self._module_checker(module_name)
        if available:
            message = f"{engine} OCR Python package is importable."
        else:
            message = f"{engine} OCR backend is unavailable; missing Python package {module_name!r}."
        return OcrBackendStatus(
            engine=engine,
            available=available,
            message=message,
            selected_engine=engine if available else None,
            metadata={"module": module_name},
        )

    def _auto_status(self) -> OcrBackendStatus:
        build_result = self._create_auto_service()
        return build_result.status

    def _tesseract_status(self) -> OcrBackendStatus:
        if not self._module_checker("pytesseract"):
            return OcrBackendStatus(
                engine="tesseract",
                available=False,
                message="tesseract OCR backend is unavailable; missing Python package 'pytesseract'.",
                metadata={"module": "pytesseract", "native_executable": False},
            )
        native_available = self._tesseract_executable_checker(self._tesseract_cmd)
        if not native_available:
            return OcrBackendStatus(
                engine="tesseract",
                available=False,
                message=(
                    "tesseract OCR backend is unavailable; pytesseract imports but the native Tesseract "
                    "executable was not found. Use --tesseract-cmd <path>."
                ),
                metadata={"module": "pytesseract", "native_executable": False, "tesseract_cmd": self._tesseract_cmd},
            )
        return OcrBackendStatus(
            engine="tesseract",
            available=True,
            message="tesseract OCR Python package and native executable are available.",
            selected_engine="tesseract",
            metadata={"module": "pytesseract", "native_executable": True, "tesseract_cmd": self._tesseract_cmd},
        )


def _normalize_backend(engine: str) -> str:
    if not isinstance(engine, str) or not engine.strip():
        raise OcrBackendFactoryError("OCR backend choice must be a non-empty string.")
    clean = engine.strip().lower()
    aliases = {
        "mock": "fake",
        "paddleocr": "paddle",
        "pytesseract": "tesseract",
        "unconfigured": "none",
    }
    clean = aliases.get(clean, clean)
    if clean not in SUPPORTED_OCR_BACKENDS:
        raise OcrBackendFactoryError(f"Unsupported OCR backend {engine!r}.")
    return clean


def _module_available(module_name: str) -> bool:
    try:
        return find_spec(module_name) is not None
    except Exception:
        return False


def _tesseract_executable_available(tesseract_cmd: str | None) -> bool:
    if tesseract_cmd is not None:
        return Path(tesseract_cmd).is_file()
    return shutil.which("tesseract") is not None


def _configured_pytesseract(tesseract_cmd: str):
    import pytesseract  # type: ignore[import-not-found]

    pytesseract.pytesseract.tesseract_cmd = tesseract_cmd
    return pytesseract
