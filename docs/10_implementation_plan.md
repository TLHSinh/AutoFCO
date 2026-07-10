# Implementation Plan

## 1. Current Project State

The repository is past the initial documentation/skeleton stage and now has working foundation code for project setup, domain objects, config loading/validation, reset scheduling, SQLite persistence, repository access, and structured logging.

Verification on 2026-07-08:

- `git status`: clean working tree on `main`.
- `python scripts/run_tests.py`: 34 tests passed.
- `python scripts/run_dev.py`: startup smoke message printed successfully.
- `python -m compileall -q src scripts tests`: passed.

No real OCR engines, real mouse/keyboard automation, BUY workflow, SELL workflow, workflow engine, popup detection, or template matching are implemented yet.

## 2. Completed Foundation Work

Completed or effectively complete:

- `T-001 Project Skeleton`: package, docs, configs, tests, scripts, assets, and module folders exist.
- `T-002 Python Project Config`: project metadata, requirements, README, test runner, and dev runner exist.
- `T-003 Domain Enums`: action, speed, workflow state, stop reason, OCR engine, log level, and hour type enums exist.
- `T-004 Domain Models`: profile, price snapshot, workflow run/event, reset, point, size, and region models exist.
- `T-010 Config Loader`: default config loads and optional local overrides merge.
- `T-011 Config Validator`: app/profile/region validation exists.
- `T-012 Reset Expression Parser`: `L-xx` and `C-xx` parsing exists.
- `T-013 Schedule Generator`: daily reset windows, including midnight crossing, are generated.
- `T-014 Scheduler Service`: current/next reset window checks use an injectable clock.
- `T-020 SQLite Initial Schema`: required initial tables exist, including `profile_regions` and `error_reports`.
- `T-021 Migration Runner`: SQL migrations apply once and track history.
- `T-022 Repository Layer`: profile, workflow run/event, OCR result, app settings, and error report repositories exist.
- `T-025 Structured Logging`: JSON-line structured logger and workflow logger exist.
- `T-029 Screen Reference and Region Manifest`: reference assets, region manifest, pending popup markers, and region tests exist.

## 3. Remaining MVP Phases

Remaining MVP work should proceed in safe layers:

1. Capture foundation: `T-030`, `T-031`, `T-032`.
2. OCR data foundation only: `T-033`, `T-034`.
3. OCR service wrappers later: `T-035`, `T-036`, `T-037`, only after parser/model tests are stable.
4. Vision/template work later: `T-038`, `T-039`, but real popup detection remains blocked until pending popup references are documented/calibrated.
5. Automation/safety abstractions: `T-040` through `T-044`, with mockable controllers and safety checks before real clicks.
6. Workflow mock layer: `T-050` through `T-055`, with BUY/SELL mock tests before any real automation path.
7. UI and production readiness: `T-060` onward after mock workflows and safety gates are in place.

## 4. Updated Ticket Dependency Map

- `T-030 Screen Capture Service` depends on `T-002` and domain/value object conventions.
- `T-031 Region Capture` depends on `T-030`, `Region`, and region validation rules.
- `T-032 Screenshot Store` depends on capture image-frame shape and logging/error path conventions.
- `T-033 OCR Result Model` depends on domain validation and must not call OCR engines.
- `T-034 Price Parser` depends on domain errors and documented price examples.
- `T-035` and `T-036` depend on `T-033` and must remain mock-tested wrappers first.
- `T-037 OCR Service` depends on `T-033`, `T-034`, `T-035`, and `T-036`.
- `T-038 Template Matcher` depends on stable asset/template policy; current zero-byte templates are a blocker for real template matching.
- `T-039 UI Detector` depends on `T-038`; real success/error popup detection is blocked by pending popup references.
- `T-043 Action Executor` depends on `T-031`, `T-044`, and region config/calibration; it must use semantic actions only.
- `T-050` through `T-055` depend on scheduler, rules, safety, logging, mock capture/OCR/action services, and no real automation.

## 5. Next Safe Milestone

Next milestone: capture and OCR data foundation, without OCR engines or workflow behavior.

Recommended order:

1. Confirm `T-029` remains passing; no changes needed unless region tests fail.
2. Implement `T-030 Screen Capture Service`.
3. Implement `T-031 Region Capture`.
4. Implement `T-032 Screenshot Store`.
5. Implement `T-033 OCR Result Model`.
6. Implement `T-034 Price Parser`.

Single next ticket to implement: `T-030 Screen Capture Service`.

## 6. Safety Gates Before Real Automation

Real automation remains blocked until all gates pass:

- The user-facing workflow spec treats the favorite-player page as a manual start precondition.
- Workflow specs do not require the app to open FC Online, navigate to TTCN, navigate to the favorite-player page, search for players, select season, select upgrade, or prepare the favorite list.
- Future action coordinates come from semantic regions and safety-checked click points by default; template matching is evidence of UI presence, not the default click source.
- Mock BUY workflow passes.
- Mock SELL workflow passes.
- Emergency stop works.
- Manual Stop button works.
- Focus guard works.
- Region guard works.
- OCR confidence threshold works.
- Screenshot-on-error works.
- Logs and error reports export correctly.
- User confirms calibrated regions.
- `success_popup` and `error_popup` references are documented before real popup detection.

## 7. Testing Gates

Every ticket must end with:

- Relevant unit or integration tests added/updated.
- `python scripts/run_tests.py`.
- `python scripts/run_dev.py` when startup/import behavior may be affected.
- `python -m compileall -q src scripts tests`.

Capture tickets must use mock capture providers or safe dependency injection in automated tests. They must not require a real FC Online window.

## 8. Definition of Done

A ticket is done only when:

- Scope is limited to the ticket.
- Tests for the ticket pass.
- Existing tests still pass.
- Errors are explicit and not silently ignored.
- Logs or returned errors are useful where relevant.
- No hardcoded workflow coordinates are introduced.
- No forbidden interaction method is introduced.
- Protected BUY/SELL/reset workflow logic and screen region names remain unchanged.

## 9. Risks and Blockers

- `pytest` is not installed in the current environment; `scripts/run_tests.py` falls back to `unittest`.
- ADR files are still empty and should be filled before major architectural changes.
- Template assets under `assets/templates/fc_online/` are zero-byte placeholders, blocking meaningful template matching.
- `success_popup` and `error_popup` remain pending, blocking real popup detection.
- Sell screen scaling mismatch remains documented and requires calibration before real automation.
- Real automation must wait until mock workflows and safety gates are complete.
