docs/05_coding_rules.md

1. General Coding Principles

The codebase must be:

Clear.
Modular.
Typed.
Testable.
Safe.
Easy to debug.
Easy to extend.

Prefer simple, explicit code over clever code.

Do not write hidden side effects.

Do not mix UI, workflow, OCR, automation, and database logic in one module.

2. Python Version

Use Python 3.11 or 3.12.

All code must be compatible with the selected Python version in pyproject.toml.

3. Project Layout Rule

Use src layout.

Main package:

src/fc_auto/

Do not put application logic in scripts.

Scripts should only call package functions.

4. Type Hint Rules

All public functions must have type hints.

All service methods must have type hints.

Dataclasses must use typed fields.

Avoid using Any unless there is a clear reason.

Example:

def parse_price(raw_text: str) -> int:
... 5. Naming Rules

Use clear names.

Recommended patterns:

_\_service.py
_\_repository.py
_\_controller.py
_\_engine.py
_\_parser.py
_\_validator.py
\*\_models.py

Examples:

scheduler_service.py
ocr_service.py
workflow_engine.py
profile_repository.py
price_parser.py 6. Function Rules

Functions should be small.

A function should do one thing.

If a function has too many branches, split it.

Avoid long workflow methods.
Use private helper methods for state-specific actions.

7. Class Rules

Classes should have clear responsibility.

Examples:

Good:

PriceParser parses price strings.
SchedulerService checks reset windows.
ActionExecutor performs high-level UI actions.

Bad:

GameBot does capture, OCR, click, database, and UI. 8. Dependency Rule

Use dependency injection.

Workflow classes should receive dependencies through constructor.

Example dependencies:

scheduler_service
capture_service
ocr_service
vision_service
action_executor
safety_controller
workflow_logger

Do not instantiate low-level services inside workflow logic.

9. UI Coding Rules

UI code must not contain business logic.

UI may:

Read user input.
Validate basic form format.
Send start/stop request.
Display logs.
Display status.
Show dialogs.

UI must not:

Parse reset windows.
Compare prices.
Run workflow loops.
Directly call PyAutoGUI.
Directly call OCR engines.
Directly access database tables. 10. Workflow Coding Rules

Workflow logic must be state-machine based.

Workflow code may:

Read workflow context.
Call scheduler.
Call capture/OCR/vision services.
Call rule engine.
Call action executor.
Check stop conditions.
Emit workflow events.
Log workflow events.

Workflow code must not:

Hardcode coordinates.
Directly call mouse/keyboard libraries.
Directly access PySide widgets.
Directly access SQLite.
Ignore failed OCR or unknown UI state. 11. Automation Coding Rules

Automation code must be abstracted.

Use:

MouseController
KeyboardController
HotkeyListener
ActionExecutor

Do not call PyAutoGUI directly outside automation layer.

All click actions must pass safety checks.

12. OCR Coding Rules

OCR engine wrappers must return normalized internal results.

OCR service must:

Call primary engine.
Fallback to secondary engine if needed.
Apply confidence threshold.
Return OCR result object.
Log low-confidence results.
Save debug screenshot when configured.

OCR code must not decide workflow success directly.
It only provides recognized text and confidence.

13. Computer Vision Coding Rules

Vision service must:

Accept image frames.
Detect UI elements.
Return detection result with confidence.
Use configurable thresholds.
Not hardcode game-specific coordinates in code.

Templates must be loaded from config or asset manifest.

14. Scheduler Coding Rules

Scheduler must be pure and testable.

Scheduler must support injectable clock.

Scheduler must handle:

Odd hour reset.
Even hour reset.
Minute from 00 to 59.
Windows crossing midnight.
Full-day schedule generation. 15. Database Coding Rules

All database access must go through repositories.

Do not write SQL inside UI or workflow code.

Use migrations for schema changes.

Enable foreign keys.

Store timestamps in ISO format or Unix timestamp consistently.

16. Logging Coding Rules

Use structured logging.

Every workflow event must include:

Timestamp.
Workflow run ID.
Profile ID.
State.
Event type.
Message.
Metadata.

Do not log secrets.

Do not log unnecessary large images.

17. Error Handling Rules

Use explicit errors.

Do not silently ignore exceptions.

Domain-specific errors should live in:

src/fc_auto/domain/errors.py

Examples:

ConfigValidationError
ResetExpressionError
OcrReadError
PriceParseError
UiStateError
SafetyViolationError
WorkflowStoppedError 18. Result Object Rule

For operations that can fail normally, prefer a result object.

Example:

Result[T]

- ok
- value
- error

Use exceptions for unexpected or critical failures.

19. Testing Rules

Every non-trivial module must have tests.

Required test levels:

Unit tests.
Integration tests.
E2E mock tests.

Do not implement real automation without mock tests.

20. Formatting Rule

Use a consistent formatter.

Recommended:

black
ruff
isort
mypy optional 21. Documentation Rule

If behavior changes, update docs.

If workflow logic changes, update:

docs/03_workflows.md

If database schema changes, update:

docs/06_database.md

If UI changes, update:

docs/07_ui_design.md

If testing strategy changes, update:

docs/08_testing_strategy.md 22. Git Rule

Do not commit automatically unless explicitly asked by the user.

Before commit:

Run relevant tests.
Review diff.
Check no local secrets are included.
Check no logs, cache, screenshots, or local database are committed. 23. Forbidden Code Patterns

Do not use:

hardcoded production coordinates inside workflow
random sleep without reason
bare except
global mutable workflow state
database SQL inside UI
PyAutoGUI calls inside workflow
OCR engine calls inside UI
infinite loop without stop condition
thread blocking UI
silent failure
