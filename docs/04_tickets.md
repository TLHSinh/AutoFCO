docs/04_tickets.md

1. Ticket Rules

Each ticket must be small, testable, and reviewable.

A ticket must include:

Goal.
Scope.
Files to create or modify.
Acceptance criteria.
Required tests.
Out of scope.

Do not combine unrelated modules in one ticket.

Do not implement real click automation before mock workflow tests exist.

2. Phase 1 - Project Foundation
   T-001: Create Project Skeleton

Goal:

Create the repository structure.

Scope:

Create top-level folders.
Create Python package under src/fc_auto.
Create empty **init**.py files.
Create placeholder docs and config files if missing.

Files:

src/fc_auto/**
docs/**
configs/**
tests/**
scripts/\*\*

Acceptance criteria:

Folder structure exists.
Python package is importable.
No business logic is implemented.

Required tests:

None.

Out of scope:

UI implementation.
Workflow logic.
OCR.
Database.
T-002: Configure Python Project

Goal:

Set up Python project configuration.

Files:

pyproject.toml
requirements.txt
requirements-dev.txt
scripts/run_tests.py

Acceptance criteria:

Dependencies are listed.
Test command works.
Source layout is configured.
Project metadata exists.

Required tests:

Run pytest successfully, even if no tests exist.

Out of scope:

Application logic.
T-003: Create Domain Enums

Goal:

Create core enum types.

Files:

src/fc_auto/domain/enums.py

Required enums:

ActionType
SpeedMode
WorkflowState
StopReason
OcrEngineType
LogLevel

Acceptance criteria:

Enums are type-safe.
Enums have clear string values.
Unit tests cover enum values.

Required tests:

tests/unit/test_domain_enums.py
T-004: Create Domain Models

Goal:

Create core domain models.

Files:

src/fc_auto/domain/models.py
src/fc_auto/domain/value_objects.py
src/fc_auto/domain/errors.py

Required models:

ResetExpression
ResetWindow
PlayerProfile
PriceSnapshot
WorkflowRun
WorkflowEvent
Region
Point
Size

Acceptance criteria:

Models use type hints.
Models validate obvious invalid input.
Unit tests cover construction and validation.

Required tests:

tests/unit/test_domain_models.py 3. Phase 2 - Config and Scheduler
T-010: Config Loader

Goal:

Load YAML config files.

Files:

src/fc_auto/config/config_loader.py
configs/app.default.yaml
configs/app.local.example.yaml

Acceptance criteria:

Default config loads.
Local config can override default config.
Missing local config does not crash app.

Required tests:

tests/unit/test_config_loader.py
T-011: Config Validator

Goal:

Validate config against schema.

Files:

src/fc_auto/config/config_validator.py
src/fc_auto/config/schemas/app_config.schema.json
src/fc_auto/config/schemas/profile.schema.json
src/fc_auto/config/schemas/regions.schema.json

Acceptance criteria:

Valid config passes.
Invalid action type fails.
Invalid reset expression fails.
Invalid region fails.
Useful error message is returned.

Required tests:

tests/unit/test_config_validator.py
T-012: Reset Expression Parser

Goal:

Parse reset expressions such as:

L-40
L-55
C-00
C-15
C-30

Files:

src/fc_auto/scheduler/reset_expression.py
src/fc_auto/scheduler/reset_window_parser.py

Acceptance criteria:

L maps to odd hours.
C maps to even hours.
Minute is parsed from 00 to 59.
Invalid expressions raise validation error.

Required tests:

tests/unit/test_reset_window_parser.py
T-013: Schedule Generator

Goal:

Generate reset windows for a full day.

Files:

src/fc_auto/scheduler/schedule_generator.py

Acceptance criteria:

For L-55 → C-15, generated windows include:

01:55 → 02:15
03:55 → 04:15
05:55 → 06:15
...
23:55 → 00:15

For C-00 → C-30, generated windows include:

00:00 → 00:30
02:00 → 02:30
04:00 → 04:30
...
22:00 → 22:30

Required tests:

tests/unit/test_schedule_generator.py
T-014: Scheduler Service

Goal:

Detect current active reset window and next reset window.

Files:

src/fc_auto/scheduler/scheduler_service.py
src/fc_auto/scheduler/clock.py

Acceptance criteria:

Detects inside active window.
Detects outside active window.
Handles crossing midnight.
Supports injectable clock for tests.

Required tests:

tests/unit/test_scheduler_service.py 4. Phase 3 - Database
T-020: SQLite Initial Schema

Goal:

Create initial SQLite schema.

Files:

src/fc_auto/persistence/migrations_sql/001_initial_schema.sql
src/fc_auto/persistence/database.py

Required tables:

profiles
workflow_runs
workflow_events
ocr_results
app_settings

Acceptance criteria:

Database can be created.
Tables exist.
Basic constraints exist.
Foreign keys are enabled.

Required tests:

tests/integration/test_database_schema.py
T-021: Migration Runner

Goal:

Run SQL migrations.

Files:

src/fc_auto/persistence/migrations.py
scripts/migrate_db.py

Acceptance criteria:

Applies pending migrations.
Does not reapply completed migrations.
Stores migration history.

Required tests:

tests/integration/test_database_migrations.py
T-022: Repository Layer

Goal:

Create repositories for database access.

Files:

src/fc_auto/persistence/repositories/profile_repository.py
src/fc_auto/persistence/repositories/workflow_run_repository.py
src/fc_auto/persistence/repositories/workflow_event_repository.py
src/fc_auto/persistence/repositories/ocr_result_repository.py
src/fc_auto/persistence/repositories/app_settings_repository.py

Acceptance criteria:

CRUD works for profiles.
Workflow runs can be created and completed.
Events can be appended.
OCR results can be saved.

Required tests:

tests/integration/test_database_repositories.py 5. Phase 4 - Logging
T-025: Structured Logging

Goal:

Create structured logging system.

Files:

src/fc_auto/logging_system/log_config.py
src/fc_auto/logging_system/structured_logger.py
src/fc_auto/logging_system/workflow_logger.py

Acceptance criteria:

Logs to console.
Logs to file.
Supports workflow run ID.
Supports event metadata.

Required tests:

tests/unit/test_structured_logger.py
T-026: Error Reporter

Goal:

Capture errors with screenshot reference.

Files:

src/fc_auto/logging_system/error_reporter.py

Acceptance criteria:

Error report contains message, stack trace, state, and screenshot path.
Error report is logged.

Required tests:

tests/unit/test_error_reporter.py 6. Phase 5 - Capture, OCR, Vision

### T-029: Screen Reference and Region Manifest

Goal:

Add FC Online screen references, annotated screenshots, region mapping, and region manifest.

Files:

- `docs/09_screen_reference.md`
- `assets/screenshots/annotated/favorite_players_page_annotated.png`
- `assets/screenshots/annotated/buy_player_window_annotated.png`
- `assets/screenshots/annotated/sell_player_window_annotated.png`
- `configs/regions/fc_online_regions.example.yaml`
- `configs/regions/screen_manifest.yaml`

Acceptance criteria:

- Each important screen has an annotated screenshot.
- Each annotated code maps to a stable region name.
- Each region has a clear purpose.
- Each region has a defined usage type: click, OCR, template matching, vision, or success verification.
- Region names match `docs/03_workflows.md`.
- Region config exists.
- Screen manifest exists.
- Workflow code does not contain hardcoded coordinates.

Required tests:

- Region config validation test.
- Screen manifest validation test.
- Required region names test.

Out of scope:

- Real OCR implementation.
- Real click automation.
- Real template matching.

T-030: Screen Capture Service

Goal:

Implement MSS wrapper.

Files:

src/fc_auto/capture/screen_capture_service.py
src/fc_auto/capture/image_frame.py

Acceptance criteria:

Can capture full screen.
Can capture selected monitor.
Returns image frame object.

Required tests:

Mock tests only.
T-031: Region Capture

Goal:

Capture configured screen regions.

Files:

src/fc_auto/capture/region_capture.py

Acceptance criteria:

Captures a region by coordinates.
Validates region bounds.
Returns image frame.

Required tests:

tests/unit/test_region_capture.py
T-032: Screenshot Store

Goal:

Save debug screenshots.

Files:

src/fc_auto/capture/screenshot_store.py

Acceptance criteria:

Saves screenshot with timestamp.
Saves screenshot with workflow run ID.
Returns saved path.

Required tests:

tests/unit/test_screenshot_store.py
T-033: OCR Result Model

Goal:

Normalize OCR output.

Files:

src/fc_auto/ocr/ocr_result.py

Acceptance criteria:

Stores raw text.
Stores normalized text.
Stores confidence.
Stores region name.
Stores timestamp.

Required tests:

tests/unit/test_ocr_result.py
T-034: Price Parser

Goal:

Parse price strings.

Examples:

140,000B
114000B
1,200,000,000 BP

Files:

src/fc_auto/ocr/price_parser.py

Acceptance criteria:

Parses commas.
Ignores B and BP.
Returns integer value.
Rejects invalid text.

Required tests:

tests/unit/test_price_parser.py
T-035: PaddleOCR Engine

Goal:

Implement PaddleOCR wrapper.

Files:

src/fc_auto/ocr/paddle_ocr_engine.py

Acceptance criteria:

Accepts image frame.
Returns OCR result list.
Handles OCR errors.

Required tests:

Mock tests.
T-036: Tesseract Fallback Engine

Goal:

Implement Tesseract OCR fallback.

Files:

src/fc_auto/ocr/tesseract_engine.py

Acceptance criteria:

Accepts image frame.
Returns OCR result list.
Can be used when PaddleOCR fails.

Required tests:

Mock tests.
T-037: OCR Service

Goal:

Provide unified OCR API.

Files:

src/fc_auto/ocr/ocr_service.py

Acceptance criteria:

Uses primary OCR engine.
Falls back to secondary engine.
Applies confidence threshold.
Returns normalized results.

Required tests:

tests/unit/test_ocr_service.py
T-038: Template Matcher

Goal:

Implement OpenCV template matching.

Files:

src/fc_auto/vision/template_matcher.py

Acceptance criteria:

Matches template in screenshot.
Returns match confidence.
Rejects match below threshold.

Required tests:

tests/unit/test_template_matcher.py
T-039: UI Detector

Goal:

Detect known UI states.

Files:

src/fc_auto/vision/ui_detector.py
src/fc_auto/vision/popup_detector.py

Acceptance criteria:

Detects buy window.
Detects sell window.
Detects success popup.
Detects unknown state safely.

Required tests:

Mock screenshot tests. 7. Phase 6 - Automation and Safety
T-040: Mouse Controller

Goal:

Abstract mouse clicks.

Files:

src/fc_auto/automation/mouse_controller.py

Acceptance criteria:

Supports move.
Supports click.
Supports double click if needed.
Can be mocked.

Required tests:

Mock tests.
T-041: Keyboard Controller

Goal:

Abstract keyboard input.

Files:

src/fc_auto/automation/keyboard_controller.py

Acceptance criteria:

Supports typing.
Supports hotkey.
Can be mocked.

Required tests:

Mock tests.
T-042: Hotkey Listener

Goal:

Implement emergency stop hotkey.

Files:

src/fc_auto/automation/hotkey_listener.py
src/fc_auto/safety/emergency_stop.py

Acceptance criteria:

Emergency stop can be triggered.
Workflow can query emergency stop state.
Listener can start and stop safely.

Required tests:

Mock tests.
T-043: Action Executor

Goal:

Create high-level semantic UI actions.

Files:

src/fc_auto/automation/action_executor.py
src/fc_auto/automation/action_models.py

Required actions:

click_player_row
open_buy_window
open_sell_window
cancel_window
select_max_price
select_min_price
submit_buy
submit_sell

Acceptance criteria:

Workflow calls only ActionExecutor.
Actions use configured regions.
Actions are loggable.
Actions can be mocked.

Required tests:

tests/unit/test_action_executor.py
T-044: Safety Controller

Goal:

Implement safety checks.

Files:

src/fc_auto/safety/safety_controller.py
src/fc_auto/safety/focus_guard.py
src/fc_auto/safety/region_guard.py
src/fc_auto/safety/click_permission.py
src/fc_auto/safety/safety_policy.py

Acceptance criteria:

Checks emergency stop.
Checks focus guard.
Checks region guard.
Prevents unsafe click.
Returns clear stop reason.

Required tests:

tests/unit/test_safety_controller.py 8. Phase 7 - Workflow Engine
T-050: Workflow Context

Goal:

Create runtime workflow context.

Files:

src/fc_auto/workflow/workflow_context.py

Acceptance criteria:

Stores profile.
Stores current state.
Stores prices.
Stores retry count.
Stores stop reason.

Required tests:

tests/unit/test_workflow_context.py
T-051: State Machine Base

Goal:

Create reusable state machine.

Files:

src/fc_auto/workflow/state_machine.py
src/fc_auto/workflow/workflow_state.py

Acceptance criteria:

Allows valid state transitions.
Rejects invalid transitions.
Emits state change events.

Required tests:

tests/unit/test_state_machine.py
T-052: Stop Conditions

Goal:

Implement stop condition checker.

Files:

src/fc_auto/workflow/stop_conditions.py

Acceptance criteria:

Stops on success.
Stops on reset window end.
Stops on user stop.
Stops on emergency stop.
Stops on max retry.
Stops on OCR failure.
Stops on unknown UI state.

Required tests:

tests/unit/test_stop_conditions.py
T-053: Buy Workflow Mock

Goal:

Implement BUY workflow using mock services.

Files:

src/fc_auto/workflow/buy_workflow.py
src/fc_auto/workflow/mock_workflow.py

Acceptance criteria:

Reads base max price.
Loops while price unchanged.
Detects changed max price.
Submits buy action.
Verifies success.
Stops with BUY_SUCCESS.

Required tests:

tests/unit/test_buy_workflow_mock.py
tests/e2e_mock/test_buy_full_mock_flow.py
T-054: Sell Workflow Mock

Goal:

Implement SELL workflow using mock services.

Files:

src/fc_auto/workflow/sell_workflow.py
src/fc_auto/workflow/mock_workflow.py

Acceptance criteria:

Reads base min price.
Loops while price unchanged.
Detects changed min price.
Submits sell action.
Verifies success.
Stops with SELL_SUCCESS.

Required tests:

tests/unit/test_sell_workflow_mock.py
tests/e2e_mock/test_sell_full_mock_flow.py
T-055: Workflow Engine

Goal:

Create workflow engine that can run BUY or SELL workflow.

Files:

src/fc_auto/workflow/workflow_engine.py

Acceptance criteria:

Selects workflow by action type.
Runs workflow in controlled lifecycle.
Supports stop request.
Emits events.
Logs workflow state.

Required tests:

tests/integration/test_workflow_engine.py 9. Phase 8 - UI
T-060: Main Window

Goal:

Create main PySide6 window.

Files:

src/fc_auto/ui/main_window.py
src/fc_auto/main.py

Acceptance criteria:

App launches.
Window title displays.
Main layout loads.
No workflow logic in UI.

Required tests:

Manual smoke test.
T-061: Config Panel

Goal:

Create configuration input panel.

Files:

src/fc_auto/ui/widgets/config_panel.py

Fields:

Position.
Action type.
Quantity.
Reset start.
Reset end.
Retry interval.
Max retry.
Speed mode.

Acceptance criteria:

User can enter config.
Config can be validated.
Invalid config shows message.
T-062: Control Buttons

Goal:

Add Start, Stop, Reset buttons.

Files:

src/fc_auto/ui/widgets/status_panel.py
src/fc_auto/ui/app_controller.py

Acceptance criteria:

Start triggers workflow start request.
Stop triggers stop request.
Reset clears current UI state.
T-063: Log Panel

Goal:

Show live logs.

Files:

src/fc_auto/ui/widgets/log_panel.py

Acceptance criteria:

Logs appear in UI.
Logs are timestamped.
User can clear log view.
User can export logs later.
T-064: Status Panel

Goal:

Show workflow status.

Files:

src/fc_auto/ui/widgets/status_panel.py

Acceptance criteria:

Shows current state.
Shows retry count.
Shows last price.
Shows current price.
Shows stop reason.
T-065: Calibration Panel

Goal:

Allow user to configure regions.

Files:

src/fc_auto/ui/widgets/calibration_panel.py
src/fc_auto/ui/dialogs/region_picker_dialog.py

Acceptance criteria:

User can define region for price, buttons, table.
Region can be saved.
Region can be previewed. 10. Phase 9 - Production Ready
T-070: Full Unit Test Suite

Goal:

Ensure unit tests cover core logic.

Acceptance criteria:

Parser tested.
Scheduler tested.
Price parser tested.
Rule engine tested.
Stop conditions tested.
Workflow mock tested.
T-071: Integration Test Suite

Goal:

Test integration between modules.

Acceptance criteria:

Workflow engine with mock services works.
Database repositories work.
Logging export works.
Mock screenshot flow works.
T-072: Error Reporting and Log Export

Goal:

Allow debugging after failure.

Files:

src/fc_auto/logging_system/log_exporter.py
src/fc_auto/ui/dialogs/export_log_dialog.py
scripts/export_logs.py

Acceptance criteria:

User can export logs.
Error screenshot path is included.
Export includes workflow run metadata.
T-073: PyInstaller Build

Goal:

Package app for Windows.

Files:

scripts/build_pyinstaller.py
packaging/pyinstaller/fc_auto.spec

Acceptance criteria:

Build command creates executable.
Assets are included.
Config examples are included.
T-074: Release Checklist

Goal:

Create release checklist.

Files:

packaging/release_checklist.md

Acceptance criteria:

Checklist includes tests.
Checklist includes build.
Checklist includes manual smoke test.
Checklist includes safety verification.

T-114: Responsive Operations Polish

Goal:

Refine the existing PySide6 operations UI so it behaves like a compact professional desktop
application across narrow, comfortable, and dashboard widths without changing workflow logic.

Files:

src/fc_auto/ui/views/run_tab.py
src/fc_auto/ui/widgets/app_header.py
src/fc_auto/ui/main_window.py
src/fc_auto/ui/theme.py

Acceptance criteria:

Run reflow uses the actual scroll-area viewport width.
All five tabs remain visible at the practical 300px minimum width.
Narrow Run layout prioritizes controls before configuration and avoids unnecessary form stacking.
Global safety context is not duplicated inside the Run workspace.
Soft Light has clear app, surface, input, border, and semantic-state hierarchy.
Presentation changes do not alter commands, preflight, arming, tokens, or workflow safety gates.

T-115: SELL Calibration Capture Actions

Goal:

Expose no-click Favorite, BUY, and SELL fixed-profile capture actions in Calibration and remove the
large read-only region table from the operational UI.

Files:

src/fc_auto/ui/calibration_panel.py
src/fc_auto/ui/live_buy_command_builder.py
src/fc_auto/ui/main_window.py

Acceptance criteria:

Calibration provides Favorite, BUY modal, SELL modal, and open-folder actions.
SELL capture uses only `sell.*` fixed-profile targets and the existing no-click diagnostic script.
Favorite capture includes both BUY and SELL open-button regions.
The Favorite/BUY Regions table and its filter checkbox are not created.
Region metadata remains available to non-visual project APIs.
Live workflow execution disables all three capture actions consistently.

11. Recommended Implementation Order

Implement in this order:

T-001 Project Skeleton
T-002 Python Project Config
T-003 Domain Enums
T-004 Domain Models
T-010 Config Loader
T-011 Config Validator
T-012 Reset Expression Parser
T-013 Schedule Generator
T-014 Scheduler Service
T-020 SQLite Schema
T-021 Migration Runner
T-022 Repository Layer
T-025 Structured Logging
T-029: Screen Reference and Region Manifest
T-030 Screen Capture Service
T-034 Price Parser
T-037 OCR Service
T-043 Action Executor
T-044 Safety Controller
T-050 Workflow Context
T-051 State Machine
T-052 Stop Conditions
T-053 Buy Workflow Mock
T-054 Sell Workflow Mock
T-055 Workflow Engine
T-060 Main Window
T-061 Config Panel
T-062 Control Buttons
T-063 Log Panel
T-064 Status Panel
T-065 Calibration Panel
T-072 Error Reporting
T-073 PyInstaller Build
T-074 Release Checklist
