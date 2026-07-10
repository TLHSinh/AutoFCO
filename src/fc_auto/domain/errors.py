from __future__ import annotations


class FcAutoError(Exception):
    """Base exception for expected FC Auto application errors."""


class ConfigValidationError(FcAutoError):
    """Raised when config cannot be validated."""


class ErrorReporterError(FcAutoError):
    """Raised when error reporting is configured incorrectly."""


class LogExportError(FcAutoError):
    """Raised when diagnostic logs or reports cannot be exported."""


class MouseControllerError(FcAutoError):
    """Raised when a mouse action is invalid or cannot be executed."""


class KeyboardControllerError(FcAutoError):
    """Raised when a keyboard action is invalid or cannot be executed."""


class HotkeyListenerError(FcAutoError):
    """Raised when a hotkey registration or listener lifecycle action fails."""


class SafetyControllerError(FcAutoError):
    """Raised when a safety controller transition or guard check is invalid."""


class ActionExecutorError(FcAutoError):
    """Raised when a high-level action is blocked or cannot be executed."""

    def __init__(self, message: str, *, action_result: object | None = None) -> None:
        super().__init__(message)
        self.action_result = action_result


class WorkflowContextError(FcAutoError):
    """Raised when workflow runtime context data is invalid."""


class WorkflowStateMachineError(FcAutoError):
    """Raised when a workflow state machine transition is invalid."""


class StopConditionError(FcAutoError):
    """Raised when stop-condition data or evaluation configuration is invalid."""


class BuyWorkflowMockError(FcAutoError):
    """Raised when the mock BUY workflow is configured incorrectly or cannot continue."""


class SellWorkflowMockError(FcAutoError):
    """Raised when the mock SELL workflow is configured incorrectly or cannot continue."""


class WorkflowEngineError(FcAutoError):
    """Raised when workflow engine dispatch or mock execution fails."""


class ResetDetectionError(FcAutoError):
    """Raised when mock reset detection input is invalid."""


class MockScenarioError(FcAutoError):
    """Raised when a fake workflow scenario cannot provide required data."""


class MockReadinessError(FcAutoError):
    """Raised when mock completion readiness cannot be evaluated."""


class ResetExpressionError(FcAutoError):
    """Raised when a reset expression cannot be parsed."""


class OcrReadError(FcAutoError):
    """Raised when OCR cannot read a required value."""


class OcrEngineError(OcrReadError):
    """Raised when an OCR engine cannot be initialized or executed."""


class OcrServiceError(OcrEngineError):
    """Raised when OCR service orchestration cannot produce a reliable result."""


class OcrReadContractError(OcrReadError):
    """Raised when a mock OCR read contract or supplied read value is invalid."""


class SuppliedImageOcrError(OcrReadError):
    """Raised when supplied-image OCR calibration input cannot be processed."""


class PriceParseError(FcAutoError):
    """Raised when OCR text cannot be normalized into a price."""


class UiStateError(FcAutoError):
    """Raised when the expected UI state is missing or unknown."""


class SafetyViolationError(FcAutoError):
    """Raised when an action violates the active safety policy."""


class SafetyGuardError(SafetyViolationError):
    """Raised when focus or region guard input is invalid."""


class RegionConfigError(SafetyGuardError):
    """Raised when configured screen regions cannot be loaded safely."""


class ActionRegionMapError(SafetyGuardError):
    """Raised when semantic action names cannot be mapped to safe regions."""


class ActionRequestBuildError(SafetyGuardError):
    """Raised when a semantic action request cannot be built safely."""


class ActionPlanBuildError(SafetyGuardError):
    """Raised when a semantic action plan cannot be built safely."""


class AssetValidationError(FcAutoError):
    """Raised when expected reference or template assets are missing or invalid."""


class TemplateMatcherError(FcAutoError):
    """Raised when template matching input or execution is invalid."""


class UIDetectorError(FcAutoError):
    """Raised when supplied-image UI detection cannot be evaluated safely."""


class SafetyPolicyError(SafetyViolationError):
    """Raised when a safety policy cannot evaluate an action."""


class WorkflowStoppedError(FcAutoError):
    """Raised when a workflow is stopped by a configured stop condition."""
