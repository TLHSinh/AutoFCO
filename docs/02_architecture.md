docs/02_architecture.md

1. Architecture Goal

The system must be modular, testable, safe, and production-ready for a personal Windows desktop automation app.

The architecture must separate:

UI.
Application control.
Workflow logic.
Automation actions.
Screen capture.
OCR.
Computer vision.
Rules.
Scheduling.
Persistence.
Logging.
Safety control. 2. Recommended Architecture Style

Use a modular layered architecture with an internal event-driven workflow system.

The app should not use heavy external infrastructure such as message brokers.

Use an internal event bus, callbacks, or signal system for:

Workflow events.
UI updates.
Log updates.
State changes.
Error notifications. 3. High-Level Architecture
PySide6 UI
↓
App Controller
↓
Workflow Engine
↓
State Machine
↓
Application Services
├── Scheduler Service
├── Capture Service
├── OCR Service
├── Vision Service
├── Rule Engine
├── Action Executor
├── Safety Controller
└── Logging Service
↓
Persistence Layer
└── SQLite Repositories 4. Data Flow
Screen
↓
ScreenCaptureService
↓
ImageFrame
↓
OCRService / VisionService
↓
Parsed UI State
↓
RuleEngine
↓
Workflow State Machine
↓
ActionExecutor
↓
MouseController / KeyboardController
↓
Game UI
↓
Logger + Database 5. Event Flow
WorkflowStarted
ResetWindowEntered
PlayerRowClicked
ActionWindowOpened
BasePriceRead
CurrentPriceRead
PriceUnchanged
PriceChanged
OrderSubmitted
SuccessVerificationStarted
SuccessVerified
WorkflowStopped
WorkflowFailed 6. Module Responsibilities
app/

Responsible for:

App bootstrap.
Dependency injection.
Application lifecycle.
App context.
Startup and shutdown.
Connecting UI to application services.

Important files:

bootstrap.py
app_context.py
dependency_container.py
lifecycle.py
ui/

Responsible for:

PySide6 windows.
Panels.
Dialogs.
User input.
Displaying workflow state.
Displaying logs.

UI must not contain workflow logic.

Important files:

main_window.py
app_controller.py
widgets/config_panel.py
widgets/log_panel.py
widgets/status_panel.py
widgets/calibration_panel.py
domain/

Responsible for pure domain definitions.

Contains:

Enums.
Models.
Events.
Errors.
Value objects.

Important examples:

ActionType
WorkflowState
StopReason
ResetExpression
ResetWindow
PlayerProfile
PriceSnapshot
WorkflowRun
config/

Responsible for:

Loading YAML/JSON config.
Validating config.
Migrating config versions.
Providing default values.
Managing config schemas.

Config must be versioned.

scheduler/

Responsible for:

Parsing reset expressions.
Generating reset windows.
Detecting current active window.
Detecting next window.
Handling windows crossing midnight.

Files:

reset_expression.py
reset_window_parser.py
schedule_generator.py
scheduler_service.py
clock.py
workflow/

Responsible for:

Workflow engine.
Workflow context.
Workflow state.
State machine.
Stop conditions.
Buy workflow.
Sell workflow.
Mock workflow.

Workflow must not directly call PyAutoGUI, pynput, MSS, OpenCV, or OCR engines.

automation/

Responsible for:

Mouse controller.
Keyboard controller.
Hotkey listener.
High-level action execution.
Action models.

ActionExecutor exposes semantic actions such as:

click_player_row
open_buy_window
open_sell_window
cancel_window
select_max_price
select_min_price
submit_buy
submit_sell
safety/

Responsible for:

Emergency stop.
Focus guard.
Region guard.
Click permission.
Safety policy.
Stop enforcement.
capture/

Responsible for:

Screen capture.
Region capture.
Screenshot storage.
Monitor info.
Image frame model.
vision/

Responsible for:

Computer vision service.
Template matching.
UI detection.
Popup detection.
Image preprocessing.
Template registry.
ocr/

Responsible for:

OCR service.
PaddleOCR engine.
Tesseract fallback.
Price parser.
OCR result model.
OCR preprocessing.
rules/

Responsible for lightweight rule evaluation.

Rules include:

Price changed rule.
Success detection rule.
Retry rule.
OCR confidence rule.
UI state rule.
persistence/

Responsible for:

SQLite connection.
Migrations.
Repositories.
Data storage.
logging_system/

Responsible for:

Log config.
Structured logger.
Workflow logger.
Error reporter.
Log exporter.
plugins/

Responsible for future extension.

MVP should define plugin contract but does not need advanced plugin loading.

7. Threading Model

The PySide6 UI thread must stay responsive.

Recommended model:

Main UI Thread
└── Displays UI and receives user input

Worker Thread
└── Runs workflow engine

Capture/OCR Tasks
└── May run inside worker thread or separate worker pool if needed

Rules:

Do not block the UI thread.
Send UI updates through signals/events.
Stop requests must be thread-safe.
Emergency stop must interrupt workflow safely. 8. State Machine Requirement

All workflows must be implemented as explicit state machines.

Benefits:

Predictable behavior.
Safer automation.
Easier debugging.
Easier logging.
Easier testing.
Easier mock simulation.

Common states:

IDLE
WAITING_FOR_RESET_WINDOW
PREPARE_TARGET_PLAYER
OPEN_ACTION_WINDOW
READ_BASE_PRICE
MONITOR_PRICE
PRICE_NOT_CHANGED
PRICE_CHANGED
SUBMIT_ORDER
VERIFY_SUCCESS
SUCCESS
FAILED
STOPPED 9. Event-Driven Design Decision

Use internal event-driven design.

Do not use external event brokers in MVP.

Events should be used for:

Logging.
UI updates.
State changes.
Workflow monitoring.
Error reporting. 10. Rule Engine Decision

Use a lightweight internal rule engine.

Do not use a heavy third-party rules framework in MVP.

Each rule should be easy to test.

Example rule methods:

has_price_changed(last_price, current_price)
is_buy_success(order_table, expected_price)
is_sell_success(order_table, expected_price)
has_retry_exceeded(retry_count, max_retry)
is_ocr_confidence_acceptable(confidence, threshold) 11. Plugin System Decision

Plugin architecture should be prepared, but advanced plugin loading is not required in MVP.

Potential plugin types:

OCR engine plugin.
Vision detector plugin.
Workflow plugin.
Export plugin.
Notification plugin. 12. Error Handling Strategy

Every service must return explicit success/failure results or raise domain-specific exceptions.

Critical errors must:

Stop workflow safely.
Log error.
Save screenshot if possible.
Store error event in database.
Notify UI.
Show user-friendly message. 13. Logging Strategy

Use structured logging.

Each workflow log should include:

Timestamp.
Workflow run ID.
Profile ID.
State.
Event type.
Message.
Metadata.
Severity. 14. Configuration Management

Configuration sources:

Default YAML config.
Local YAML config.
Database profile.
Runtime UI input.

Priority:

Runtime UI input

> Database profile
> Local YAML config
> Default YAML config 15. Production-Ready Requirements

Production-ready means:

Clear app startup.
Safe app shutdown.
Validated config.
Database migration support.
Error reporting.
Log export.
Mock test mode.
Unit tests.
Integration tests.
E2E mock tests.
PyInstaller build.
Release checklist.

C:.
│ .env.example
│ .gitignore
│ AGENTS.md
│ pyproject.toml
│ README.md
│ requirements-dev.txt
│ requirements.txt
│
├───assets
│ ├───icons
│ ├───screenshots
│ │ └───mock
│ └───templates
├───configs
│ │ app.default.yaml
│ │ app.local.example.yaml
│ │
│ ├───profiles
│ ├───regions
│ └───templates
├───data
│ │ .gitkeep
│ │
│ ├───cache
│ ├───exports
│ ├───logs
│ └───screenshots
├───docs
│ │ 00_project_rules.md
│ │ 01_requirements.md
│ │ 02_architecture.md
│ │ 03_workflows.md
│ │ 04_tickets.md
│ │ 05_coding_rules.md
│ │ 06_database.md
│ │ 07_ui_design.md
│ │ 08_testing_strategy.md
│ │ 09_release_process.md
│ │
│ └───adr
│ ADR-001-python-pyside6-stack.md
│ ADR-002-sqlite-local-db.md
│ ADR-003-state-machine-workflow.md
│
├───packaging
│ │ release_checklist.md
│ │
│ ├───pyinstaller
│ │ └───hooks
│ └───windows
├───scripts
│ run_dev.py
│ run_tests.py
│
├───src
│ └───fc_auto
│ │ main.py
│ │ **init**.py
│ │
│ ├───app
│ │ app_context.py
│ │ bootstrap.py
│ │ dependency_container.py
│ │ lifecycle.py
│ │ **init**.py
│ │
│ ├───automation
│ │ action_executor.py
│ │ action_models.py
│ │ hotkey_listener.py
│ │ input_controller.py
│ │ keyboard_controller.py
│ │ mouse_controller.py
│ │ **init**.py
│ │
│ ├───capture
│ │ image_frame.py
│ │ monitor_info.py
│ │ region_capture.py
│ │ screenshot_store.py
│ │ screen_capture_service.py
│ │ **init**.py
│ │
│ ├───config
│ │ │ config_loader.py
│ │ │ config_migration.py
│ │ │ config_validator.py
│ │ │ defaults.py
│ │ │ **init**.py
│ │ │
│ │ └───schemas
│ │ app_config.schema.json
│ │ profile.schema.json
│ │ regions.schema.json
│ │
│ ├───domain
│ │ enums.py
│ │ errors.py
│ │ events.py
│ │ models.py
│ │ value_objects.py
│ │ **init**.py
│ │
│ ├───logging_system
│ │ log_config.py
│ │ structured_logger.py
│ │ **init**.py
│ │
│ ├───ocr
│ │ ocr_preprocessor.py
│ │ ocr_result.py
│ │ ocr_service.py
│ │ paddle_ocr_engine.py
│ │ price_parser.py
│ │ tesseract_engine.py
│ │ **init**.py
│ │
│ ├───persistence
│ │ │ database.py
│ │ │ migrations.py
│ │ │ **init**.py
│ │ │
│ │ ├───migrations_sql
│ │ └───repositories
│ ├───plugins
│ │ plugin_manager.py
│ │ **init**.py
│ │
│ ├───rules
│ │ price_rules.py
│ │ retry_rules.py
│ │ rule_engine.py
│ │ success_rules.py
│ │ ui_state_rules.py
│ │ **init**.py
│ │
│ ├───safety
│ │ click_permission.py
│ │ emergency_stop.py
│ │ focus_guard.py
│ │ region_guard.py
│ │ safety_controller.py
│ │ safety_policy.py
│ │ **init**.py
│ │
│ ├───scheduler
│ │ clock.py
│ │ reset_expression.py
│ │ reset_window_parser.py
│ │ scheduler_service.py
│ │ schedule_generator.py
│ │ **init**.py
│ │
│ ├───ui
│ │ │ app_controller.py
│ │ │ main_window.py
│ │ │ **init**.py
│ │ │
│ │ ├───dialogs
│ │ │ error_dialog.py
│ │ │ export_log_dialog.py
│ │ │ region_picker_dialog.py
│ │ │
│ │ ├───resources
│ │ │ ├───icons
│ │ │ └───styles
│ │ │ app.qss
│ │ │
│ │ └───widgets
│ │ advanced_settings_panel.py
│ │ calibration_panel.py
│ │ config_panel.py
│ │ log_panel.py
│ │ status_panel.py
│ │
│ ├───utils
│ │ time_utils.py
│ │ **init**.py
│ │
│ ├───vision
│ │ cv_service.py
│ │ image_preprocessor.py
│ │ popup_detector.py
│ │ templates.py
│ │ template_matcher.py
│ │ ui_detector.py
│ │ **init**.py
│ │
│ └───workflow
│ buy_workflow.py
│ mock_workflow.py
│ sell_workflow.py
│ state_machine.py
│ stop_conditions.py
│ workflow_context.py
│ workflow_engine.py
│ workflow_state.py
│ **init**.py
│
├───tests
│ │ conftest.py
│ │
│ ├───e2e_mock
│ ├───fixtures
│ │ ├───configs
│ │ ├───ocr_outputs
│ │ └───screenshots
│ ├───integration
│ └───unit
└───tools
ocr_debugger.py
