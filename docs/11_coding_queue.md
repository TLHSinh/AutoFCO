# Coding Queue

## 1. Current Milestone

Current milestone: controlled single-submission live BUY workflow.

This milestone adds the first explicitly authorized real-click workflow for BUY only. It uses the existing physical fixed profile, window/DPI/focus/region/safety stack, fast-plus-fallback OCR, exact interactive arming, manual foreground handoff after arming, and a non-configurable one-confirmation guard. Default and dry-run modes remain non-action. SELL execution, keyboard price entry, automatic navigation, randomized timing, popup detection, asset/config edits, and forbidden process/network techniques remain out of scope.

## 2. Ticket Status Table

| Ticket                                     | Status  | Notes                                                                |
| ------------------------------------------ | ------- | -------------------------------------------------------------------- |
| T-001 Project Skeleton                     | DONE    | Structure and package folders exist.                                 |
| T-002 Python Project Config                | DONE    | Metadata, requirements, runners, README exist.                       |
| T-003 Domain Enums                         | DONE    | Core enums implemented and tested.                                   |
| T-004 Domain Models                        | DONE    | Domain/value models implemented and tested.                          |
| T-010 Config Loader                        | DONE    | Default/local config loading implemented and tested.                 |
| T-011 Config Validator                     | DONE    | App/profile/region validation implemented and tested.                |
| T-012 Reset Expression Parser              | DONE    | `L-xx`/`C-xx` parser implemented and tested.                         |
| T-013 Schedule Generator                   | DONE    | Daily windows implemented and tested.                                |
| T-014 Scheduler Service                    | DONE    | Active/next window checks implemented and tested.                    |
| T-020 SQLite Initial Schema                | DONE    | Initial schema implemented and tested.                               |
| T-021 Migration Runner                     | DONE    | Idempotent migration runner implemented and tested.                  |
| T-022 Repository Layer                     | DONE    | Required repositories implemented and tested.                        |
| T-025 Structured Logging                   | DONE    | Structured logger and workflow logger implemented and tested.        |
| T-026 Error Reporter                       | DONE    | Structured error reports with optional screenshot-on-error and logging tests complete. |
| T-029 Screen Reference and Region Manifest | DONE    | Region docs/config/assets verified by tests.                         |
| T-030 Screen Capture Service               | DONE    | MSS wrapper with injectable backend and `ImageFrame` tests complete. |
| T-031 Region Capture                       | DONE    | Generic region crop/capture service with mock-frame tests complete.  |
| T-032 Screenshot Store                     | DONE    | Generic PNG screenshot store with timestamped safe filenames complete. |
| T-033 OCR Result Model                     | DONE    | Generic OCR result data model with validation and serialization complete. |
| T-034 Price Parser                         | DONE    | Generic OCR price text parser with ambiguity checks complete.        |
| T-034B Price Unit Multiplier Fix           | DONE    | `B` now means billion multiplier; `BP` and no suffix remain base units. |
| T-035 PaddleOCR Engine                     | DONE    | Mock-first PaddleOCR wrapper with lazy import and fake-backend tests complete. |
| T-036 Tesseract Fallback Engine            | DONE    | Mock-first Tesseract wrapper with lazy import and fake-backend tests complete. |
| T-037 OCR Service                          | DONE    | Unified OCR service with primary/fallback routing and threshold tests complete. |
| T-038 Template Matcher                     | DONE    | Offline region-constrained template matcher foundation implemented and tested. |
| T-039 UI Detector                          | DONE    | Region-constrained supplied-image UI detector implemented for approved non-popup targets; popup detection remains future/out of scope. |
| T-039A UI Detector Scope Decision          | DONE    | Window-state detection scope and region/template mapping documented and tested; popup detection remains future/out of scope. |
| T-040 Mouse Controller                     | DONE    | Mock-first dry-run mouse abstraction implemented and tested.         |
| T-041 Keyboard Controller                  | DONE    | Mock-first dry-run keyboard abstraction implemented and tested.      |
| T-042 Hotkey Listener                      | DONE    | Mock-first dry-run hotkey listener abstraction implemented and tested. |
| T-043 Action Executor                      | DONE    | Generic safety-guarded action executor implemented and tested.       |
| T-044 Safety Controller                    | DONE    | Generic safety state controller implemented and tested.              |
| T-050 Workflow Context                     | DONE    | Generic runtime workflow context model implemented and tested.       |
| T-051 State Machine Base                   | DONE    | Generic workflow state machine base implemented and tested.          |
| T-052 Stop Conditions                      | DONE    | Generic stop-condition evaluator implemented and tested.             |
| T-053 Buy Workflow Mock                    | DONE    | Mock-only BUY workflow with fake price/source submission tests complete. |
| T-054 Sell Workflow Mock                   | DONE    | Mock-only SELL workflow with fake min-price/source submission tests complete. |
| T-055 Workflow Engine                      | DONE    | Mock-first workflow coordinator for BUY/SELL mocks implemented and tested. |
| T-060 Main Window                          | DONE    | Mock-mode PySide6 main window implemented with UI tests.             |
| T-061 Config Panel                         | DONE    | Mock-mode configuration panel implemented and integrated into main window. |
| T-062 Control Buttons                      | DONE    | Mock-mode control panel implemented with start/pause/resume/stop/emergency/reset tests. |
| T-063 Log Panel                            | DONE    | Mock-mode log panel implemented with event/result/history display tests. |
| T-064 Status Panel                         | DONE    | Mock-mode status panel implemented with workflow/safety/result display tests. |
| T-065 Calibration Panel                    | DONE    | Mock/read-only calibration readiness panel implemented and tested.   |
| T-066 Mock UI Layout Stabilization         | DONE    | Main window reorganized into Run, Calibration, and Logs tabs with layout tests. |
| T-070 Full Unit Test Suite Audit           | DONE    | Unit suite hardened with import-safety, placeholder-boundary, and UI skip-guard audit tests. |
| T-071 Integration Test Suite               | DONE    | Mock-first integration flows cover workflow, OCR/price, automation safety, and UI wiring. |
| T-072 Error Reporting and Log Export       | DONE    | Local-only diagnostic export for mock logs, workflow results, and error reports implemented and tested. |
| T-073 PyInstaller Build                    | DONE    | Mock/dry-run PyInstaller spec, UI entry point, build script, and static packaging tests complete. |
| T-074 Mock/Dry-Run Release Checklist       | DONE    | Mock/dry-run release checklist with verification, smoke-test, packaging, safety, and limitation checks complete. |
| T-044B Production Safety Guards            | DONE    | Focus guard, region guard, click permission, and conservative safety policy foundation implemented and tested. |
| T-075 ActionExecutor Safety Integration    | DONE    | Dry-run ActionExecutor actions are gated by SafetyController plus optional ClickPermission/SafetyPolicy decisions. |
| T-076 Region Config SafeRegion Loader      | DONE    | Read-only region config loader converts validated YAML/dict region definitions into SafeRegion objects and RegionGuard instances. |
| T-077 Semantic Action Region Mapping       | DONE    | High-level semantic action names resolve to validated safe region IDs for mock/dry-run safety checks. |
| T-078 Dry-Run Semantic Action Request Builder | DONE | Semantic actions build validated dry-run request objects with safe region bounds and guarded click points without execution. |
| T-079 Dry-Run Semantic Action Plan Builder | DONE    | Ordered BUY/SELL dry-run semantic action plans and trace metadata build from validated request objects without execution. |
| T-080 Dry-Run Plan Preview UI             | DONE    | Mock UI can preview BUY/SELL semantic action plans from config values without executing them. |
| T-081 Template Asset Preparation Guide     | DONE    | Manual template asset checklist documents required filenames, quality rules, directories, and T-038 blocker guardrails. |
| T-082 Annotated Screenshot Asset Registry  | DONE    | Read-only registry validates required annotated screenshots and related region codes without modifying assets. |
| T-083 Template Asset Inventory             | DONE    | Read-only inventory reports clean template presence, missing core assets, optional assets, and readiness. |
| T-083B Template Inventory Reality Alignment | DONE   | Popup templates are optional/future; readiness is based on observed core BUY/SELL button and window templates. |
| T-083C Core Template Asset Readiness Check | DONE    | Read-only script reports required core template readiness, optional/future popups, unexpected files, and semantic button-context guidance. |
| T-084 Offline UI Detection Smoke Tests     | DONE    | Read-only supplied-image diagnostic script and deterministic generated-image UI detector smoke tests implemented. |
| T-085 UI Detection Alignment Review        | DONE    | Read-only alignment checker reports template/region fit, fallback recommendations, and diagnostic search-budget review items. |
| T-086 UI Detection Budget Review           | DONE    | Read-only budget checker estimates region-constrained search cost and reports within/near/over/skipped/review statuses. |
| T-087 UI Detection ROI Strategy            | DONE    | Read-only ROI checker classifies targets as automation-ready, diagnostic-only, fallback-required, needs-review, or not-ready. |
| T-088 Region-Tolerant ROI Strategy         | DONE    | Expanded primary ROI diagnostics tolerate manually cropped templates while staying parent-clamped and read-only. |
| T-089 Manual Favorite-Page Workflow Spec   | DONE    | Official BUY/SELL workflow docs now require manual favorite-page start and region-first future click semantics. |
| T-090 Mock Workflow / Plan Alignment       | DONE    | Mock BUY/SELL traces and dry-run plans now expose manual-start, region-first, evidence-only, and OCR-future metadata. |
| T-091 Mock OCR Read Contracts              | DONE    | Fake OCR read contracts map BUY/SELL price, price-input, and order-row reads to official regions. |
| T-092 Mock Reset Detection                 | DONE    | Pure reset detector reports unchanged, reset-detected, and invalid-read outcomes from parsed prices. |
| T-093 Fake OCR/Data Scenario Provider      | DONE    | Deterministic fake BUY/SELL success and failure scenarios provide supplied text and quantities. |
| T-094 Mock E2E Scenario Runner             | DONE    | Trace-only BUY/SELL scenario runner simulates official workflows with fake data and no execution. |
| T-095 Mock Completion Readiness Gate       | DONE    | Read-only readiness checker and script verify contracts, reset logic, scenarios, E2E success, and failures. |
| T-096 Supplied-Image OCR Calibration       | DONE    | Offline supplied-image OCR pipeline crops configured OCR regions, supports injected OCR services, parses price targets, and reports unavailable OCR dependencies clearly. |
| T-097 OCR Backend Calibration Wiring       | DONE    | Supplied-image OCR diagnostics now select fake, Paddle, Tesseract, auto, or none backends explicitly with lazy dependency checks and fail-soft unavailable status. |
| T-098 OCR Calibration Quality Review       | DONE    | Supplied-image OCR crops can now run in-memory preprocessing modes and compare calibration results without writing generated images or requiring real OCR dependencies. |
| T-099 OCR Multi-Target Calibration Report  | DONE    | Supplied-image OCR diagnostics can now report BUY, SELL, or all OCR targets with deterministic best-preprocessing selection. |
| T-100 Capture-to-OCR Dry-Run Pipeline      | DONE    | Explicit live-capture diagnostics can crop configured OCR regions and run OCR reports without clicks, typing, workflow execution, or asset writes. |
| T-100C Dynamic Capture Region Resolver     | DONE    | Dynamic capture diagnostics can resolve BUY/SELL OCR child regions from live parent anchors for moved/scaled game windows. |
| T-101F-A Find FC Online Game Window        | DONE    | Read-only Windows top-level window discovery reports FC Online HWND/title/rect/client bounds without move, resize, capture, or input actions. |
| T-101F-B Fixed Window Normalization        | DONE    | Explicit fixed-window normalization can resize/move the FC Online outer window to a verified requested client size and convert client-local coordinates to screen coordinates. |
| T-102 Fixed 1920x1080 Coordinate OCR       | DONE    | Explicit fixed-coordinate OCR diagnostics require a 1920x1080 client, convert local regions by client origin without scaling, crop OCR regions, and run OCR reports without clicks or typing. |
| T-102C Calibrated Fixed Profile / Crop QA  | DONE    | User-calibrated OCR regions, disabled invalid click data, bbox/table review findings, profile validation, and stable crop QA reports are implemented without action execution. |
| T-102F DPI-Safe Physical Fixed Profile     | DONE    | Physical 1920x1080 profile, DPI-awareness diagnostics, logical-to-physical validation, and fail-closed physical crop compatibility are implemented without changing logical normalization defaults. |
| T-102G Physical OCR / Direct Row Parser    | DONE    | Corrected fixed metadata, strict BUY/SELL direct-row parsing, normalized price comparisons, diagnostic summaries, profile preprocessing, and native Tesseract checks are implemented without actions. |
| T-102H Real OCR Robustness Calibration     | DONE    | Target-specific OCR candidate configs, parser scoring, split order-row fallback, debug candidate reports, and DPI physical-geometry diagnostics are implemented without actions. |
| T-104A Controlled Real BUY Workflow        | DONE    | BUY-only state machine adds gated semantic clicks, two-tier OCR, one confirmation attempt, and verification-only post-submit outcomes. |
| T-104A.1 Interactive Foreground Handoff    | DONE    | After arming, real BUY modes wait for the armed FC Online HWND to become manually foreground and stable before any verification or click. |
| T-104A.2 BUY Monitor Test / Price Journal  | DONE    | Non-submit monitor-test loops BUY open/read/compare/cancel with conservative timing defaults and a persistent max-price read journal. |
| T-104A.3 Reset Price Selection Test        | DONE    | Non-submit reset-price-test introduced the one-click reset-price selection rehearsal without BUY confirmation. |
| T-104A.3.1 Reset Price Selection Update    | DONE    | reset-price-test now stops after exactly one max-price click and skips price-input OCR/verification. |
| T-105A Fixed-Profile Digit Template OCR    | DONE    | Offline buy.max_price digit-template recognizer and benchmark CLIs load the prepared dataset, segment glyphs, reject ambiguity, and never touch live workflow actions. |
| T-105B Digit Template Shadow Mode          | DONE    | Live BUY max-price reads can run digit-template OCR in comparison-only shadow mode without changing decisions, clicks, or submit gates. |
| T-105C.1 Digit Template Decision OCR       | DONE    | Non-submit live BUY modes can use digit-template OCR as the sole decision source for buy.max_price; T-106A later extends this to gated execute. |
| T-105D Reset-Window Monitor Loop           | DONE    | Non-submit monitor/reset-price tests can run continuously inside configured reset windows and optionally use fast delay-only cancel/reopen. |
| T-105D.1 Reset-Window Unlimited Fix        | DONE    | Reset-window times prefer HH:MM:SS, zero workflow caps stay unlimited, and SafetyController still receives a positive retry ceiling. |
| T-106A Execute Single BUY Completion       | DONE    | Execute can use digit-template max-price OCR behind full gates, click max price once, confirm once, and verify the direct BUY order row. |
| T-106D BUY Execute Pacing/Recovery         | DONE    | Execute suppresses blind cancel on unproven BUY modal timeouts, can row-reload safely, supports adaptive pacing, and journals reset-to-submit timing. |
| T-106E.1 BUY Submit Fast Path              | DONE    | Opt-in execute submit-fast path shortens/measures the post max-price-click submit delay while preserving confirm readiness, semantic click, and all submit guards. |
| T-106E.2-SKIP Confirm Readiness Skip       | DONE    | Explicit execute submit-fast opt-in can skip only confirm_button_ready(); all other dynamic guards and guarded confirm click path remain enabled. |
| T-108A Fixed Profile Layout Refresh        | DONE    | Physical 1920x1080 profile coordinates refreshed after UI layout change; no-click capture diagnostics added for overlays, crops, and JSON reports. |
| T-109A Multi-Geometry Fixed Profiles       | DONE    | Profile registry, offline-derived 1600x900 physical profile, geometry inspection, and `--fixed-profile auto` selection added. 1600x900 remains unvalidated and blocked from execute until manual capture/OCR/monitor evidence exists. |
| T-109B Registry-Aware Profile Guard        | DONE    | Downstream live BUY/OCR validation now uses the selected registry-approved physical client size, allowing 1600x900 monitor diagnostics while execute still rejects unvalidated geometry. |
| T-109C Profile OCR Confidence Thresholds   | DONE    | Registry-selected digit-template confidence thresholds support the laptop 1600x900 `buy.max_price` dataset at 0.50 and the refreshed external 1920x1080 compact-B/M dataset at 0.65; benchmark threshold sweep diagnostics are profile-specific. |
| Currency display OCR refresh               | DONE    | BUY max-price digit templates and direct order-row parsing accept decimal `B`, optional `dot` glyph templates, and integer `M` displays while preserving legacy grouped `B`; exact Decimal-based normalization uses billion/million multipliers and no source-OCR fallback. |
| T-109D Fixed Profile Size Tolerance        | DONE    | Auto profile selection prefers exact physical geometry, then accepts one registered canonical profile within the bounded 6px client-size tolerance without runtime coordinate scaling. |
| T-110 Live BUY PySide6 Control UI          | DONE    | Five-tab BUY-only dashboard delegates normalization, geometry inspection, OCR benchmarks, monitor-test, execute, captures, logs, arming, and stop controls to guarded CLI subprocesses; no low-level automation is implemented in UI code. |
| T-110B Responsive Live BUY UI              | DONE    | Compact Basic/Advanced layout, Vietnamese/English labels, Administrator gating/relaunch, no-click game focus, countdown/minimize/restore preparation, and persisted non-secret UI preferences added without changing CLI BUY safety. |
| T-110C Execute BUY Preflight UX            | DONE    | Execute UI blocks now show popup/log/status reasons, static submit tokens are injected by policy, and monitor/execute arming is sent only after matching CLI prompts following explicit per-run UI confirmation. |
| T-110E Geometry Inspect State Propagation  | DONE    | Inspect Geometry now promotes matched final JSON or matched event-line fallback into UI session profile state, keeps tolerance matches as execute warnings, and fails closed on exit-code-only or nonzero inspect results. |
| T-110F Compact UI Polish / Hotkey          | DONE    | PySide6/QSS dark compact operations styling, safety chips, narrower responsive layout, live-run visibility choices, compact side-panel action, log filters, and Alt+S emergency-stop hotkey added without changing CLI safety. |
| T-110G Light Theme / Density Polish        | DONE    | System/Dark/Light themes, readable light QSS, compact target, collapsible Live Status/BUY Steps/Safety Details, shorter compact labels, and remembered live-run visibility choice added without changing BUY workflow safety. |
| T-110I RUN Tab Safety Polish               | DONE    | Redundant top Live Safety/safety-strip UI is hidden, Emergency Stop remains in Safety Controls, BUY forms are tighter, and execute-ack attention guidance remains unchanged. |
| T-111 / UI-V2 RUN Interface Rebuild        | DONE    | RUN presentation rebuilt as 13 independent collapsible cards with Basic-only defaults, 300px responsive support, compact bilingual summaries, and no permanent safety/action strip; existing CLI/QProcess safety remains unchanged. |
| T-111A RUN UX Polish / Design Foundation   | DONE    | Shared PySide6 density tokens, action hierarchy, Next Action guidance, compact BUY setup, summaries for all 13 cards, friendly status/progress, bilingual advanced labels, and acknowledgement focus UX added without changing workflow semantics. |
| T-111B Diagnostics/Calibration/Settings UX | DONE    | Operational tabs now use responsive progressive disclosure, friendly profile states, BUY-first calibration filtering with retained technical data, grouped bilingual settings, and accessible native checkbox rendering. |
| T-111C Logs/Accessibility/Regression Audit | DONE    | Logs now prioritizes friendly run results and filtered events, keeps raw/command details collapsed, uses theme-aware severity, supports compact file actions, and completes five-tab responsive/accessibility regression coverage. |
| T-111D Multi-Theme Color System            | DONE    | System, Soft Light, Graphite Dark, Midnight Blue, Warm Gray, and Forest Teal palettes now come from shared tokens with anti-glare light fallback, legacy light/dark migration, Settings preview, semantic safety colors, and no workflow changes. |
| T-112A Smart Execute Pipeline              | DONE    | Execute Safety is placed directly after Quick Start, and Execute BUY now runs the existing Normalize then Inspect commands before unchanged execute preflight, destructive confirmation, and guarded CLI start. |
| T-112B Execute Runtime Indicator           | DONE    | Run now shows a top-right elapsed stage indicator, moves Layout to top-left, and switches Execute/Monitor button presentation during setup/running without changing command or workflow safety. |
| UI settings and hotkey usability refresh  | DONE    | Light/Dark contrast, wheel-safe numeric inputs, grouped metadata-driven Advanced help, reliable non-repeating Alt+S handling, and one combined Execute acknowledgement added without changing CLI flags or BUY safety. |
| BUY speed presets / responsive reflow      | DONE    | BUY Configuration now maps Speed 1/2/3 to the three requested existing timing triplets, preserves manual values as Custom, and improves one/two/three-column reflow across Run, Diagnostics, Calibration, and Logs without changing workflow safety. |
| Favorite SELL modal workflow               | DONE (PROFILE GATED) | Separate Favorite-page SELL states, semantic targets, min-price digit-template reads, ratio gate, one-selection/one-confirm guards, and direct first-row verification are implemented. External 1920x1080 SELL is validated from reviewed benchmark/monitor evidence; laptop 1600x900 remains diagnostic-only. List Order and UI are unchanged. |

## 3. Completed Tickets

Completed foundation tickets:

- `T-001`
- `T-002`
- `T-003`
- `T-004`
- `T-010`
- `T-011`
- `T-012`
- `T-013`
- `T-014`
- `T-020`
- `T-021`
- `T-022`
- `T-025`
- `T-026`
- `T-029`
- `T-030`
- `T-031`
- `T-032`
- `T-033`
- `T-034`
- `T-034B`
- `T-035`
- `T-036`
- `T-037`
- `T-038`
- `T-039`
- `T-039A`
- `T-040`
- `T-041`
- `T-042`
- `T-043`
- `T-044`
- `T-050`
- `T-051`
- `T-052`
- `T-053`
- `T-054`
- `T-055`
- `T-060`
- `T-061`
- `T-062`
- `T-063`
- `T-064`
- `T-065`
- `T-066`
- `T-070`
- `T-071`
- `T-072`
- `T-073`
- `T-074`
- `T-044B`
- `T-075`
- `T-076`
- `T-077`
- `T-078`
- `T-079`
- `T-080`
- `T-081`
- `T-082`
- `T-083`
- `T-083B`
- `T-083C`
- `T-084`
- `T-085`
- `T-086`
- `T-087`
- `T-088`
- `T-089`
- `T-090`
- `T-091`
- `T-092`
- `T-093`
- `T-094`
- `T-095`
- `T-096`
- `T-097`
- `T-098`
- `T-099`
- `T-100`
- `T-100C`
- `T-101F-A`
- `T-101F-B`
- `T-102`
- `T-102C`
- `T-102F`
- `T-102G`
- `T-102H`
- `T-104A`
- `T-104A.1`
- `T-104A.2`
- `T-104A.3`
- `T-104A.3.1`
- `T-105A`
- `T-105B`
- `T-105C.1`
- `T-105D`
- `T-105D.1`
- `T-106A`
- `T-106D`
- `T-106E.1`
- `T-106E.2-SKIP`
- `T-108A`
- `T-109A`
- `T-109B`
- `T-109C`
- `T-109D`
- `T-110`
- `T-110B`
- `T-110C`
- `T-110E`
- `T-110F`
- `T-110G`
- `T-110I`

Current verification:

- `git status`: T-106D workflow, CLI, journal, safety allow-list, test, and documentation files are modified while unrelated prior working-tree changes remain preserved.
- `python scripts/check_template_assets.py`: passed; template readiness is READY.
- `python scripts/check_ui_detection.py`: passed; diagnostics remain read-only with known ROI/search-budget review notes.
- `python scripts/check_mock_readiness.py`: passed; mock completion readiness is READY.
- `python scripts/check_supplied_image_ocr.py`: passed; default mode prints backend/preprocessing status and no-image guidance without failing.
- `python scripts/check_capture_to_ocr.py`: passed; default mode prints safety guidance and does not capture.
- `python scripts/check_capture_to_ocr.py --dry-run-info`: passed; target and safety guidance prints without capture.
- `python scripts/check_game_window.py`: passed; default mode prints safety guidance and does not enumerate or normalize windows.
- `python scripts/check_game_window.py --dry-run-info`: passed; client-area coordinate and explicit normalization guidance prints without enumeration or normalization.
- `python scripts/check_fixed_coordinate_ocr.py`: passed; default mode prints fixed-coordinate guidance and does not capture, move, resize, click, type, or OCR.
- `python scripts/check_fixed_coordinate_ocr.py --dry-run-info`: passed; supported fixed targets and stored click targets print without capture or input.
- `python scripts/check_fixed_coordinate_ocr.py --validate-profile --fixed-profile configs/fixed_profiles/fc_online_1920x1080_physical.fixed.json`: passed; all 32 profile findings are READY, direct-row mode is informational, and no click target is invalid.
- `python scripts/run_live_buy_workflow.py`: passed; safe guidance mode does not enumerate, capture, OCR, click, or type.
- `python scripts/run_live_buy_workflow.py --dry-run-info`: passed; BUY-only smoke/monitor/reset-price/execute and gate guidance prints without actions.
- `python scripts/run_tests.py`: passed; 1147 tests ran successfully, including no-blind-cancel timeout handling, safe favorite-row reload recovery, adaptive pacing, reset-to-submit timing journal lines, guarded execute, and single-confirm protection coverage.
- `python scripts/run_dev.py`: passed.
- `python -m compileall -q src scripts tests`: passed.
- No live click test was run during automated verification. Real clicks require `--enable-real-actions` plus exact interactive arming; BUY confirmation has separate allow/token gates.
- Manual live normalization was not run for automated verification; move/resize remains explicit via `--normalize-window`.
- PyInstaller executable build: not run for T-104A; this ticket does not change packaging.

## 4. Next Recommended Tickets

Recommended safe order:

1. Manually run the T-104A click smoke test before considering a full BUY execution.
2. Review smoke-test logs and confirm row/open/cancel targets, OCR, focus loss, and emergency stop behavior on the live environment.
3. Run full execute mode only with explicit single-BUY authorization and a low-risk user-selected test case.
4. Popup detection and SELL execution remain blocked until separately requested and calibrated.

Do not begin popup detection or later vision/automation work without a dedicated ticket request and mock-first plan.

## 5. Files To Create Or Modify Per Next Ticket

`T-030 Screen Capture Service`:

- Modify `src/fc_auto/capture/image_frame.py`.
- Modify `src/fc_auto/capture/monitor_info.py`.
- Modify `src/fc_auto/capture/screen_capture_service.py`.
- Add `tests/unit/test_screen_capture_service.py`.

`T-031 Region Capture`:

- Modify `src/fc_auto/capture/region_capture.py`.
- Use existing `src/fc_auto/domain/value_objects.py`.
- Add `tests/unit/test_region_capture.py`.

`T-032 Screenshot Store`:

- Modify `src/fc_auto/capture/screenshot_store.py`.
- Add `tests/unit/test_screenshot_store.py`.

`T-033 OCR Result Model`:

- Modify `src/fc_auto/ocr/ocr_result.py`.
- Add `tests/unit/test_ocr_result.py`.

`T-034 Price Parser`:

- Modify `src/fc_auto/ocr/price_parser.py`.
- Add `tests/unit/test_price_parser.py`.

`T-034B Price Unit Multiplier Fix`:

- Modify `src/fc_auto/ocr/price_parser.py`.
- Update `tests/unit/test_price_parser.py`.
- Update `tests/integration/test_ocr_price_integration.py`.
- Update `docs/11_coding_queue.md`.

`T-035 PaddleOCR Engine`:

- Modify `src/fc_auto/ocr/paddle_ocr_engine.py`.
- Add `src/fc_auto/ocr/ocr_engine.py`.
- Add `tests/unit/test_paddle_ocr_engine.py`.

`T-036 Tesseract Fallback Engine`:

- Modify `src/fc_auto/ocr/tesseract_engine.py`.
- Use existing `src/fc_auto/ocr/ocr_engine.py`.
- Add `tests/unit/test_tesseract_engine.py`.

`T-037 OCR Service`:

- Modify `src/fc_auto/ocr/ocr_service.py`.
- Use existing `src/fc_auto/ocr/ocr_engine.py`.
- Add `tests/unit/test_ocr_service.py`.

`T-026 Error Reporter`:

- Modify `src/fc_auto/logging_system/error_reporter.py`.
- Use existing `src/fc_auto/capture/screenshot_store.py`.
- Use existing `src/fc_auto/logging_system/structured_logger.py`.
- Add `tests/unit/test_error_reporter.py`.

`T-040 Mouse Controller`:

- Modify `src/fc_auto/automation/mouse_controller.py`.
- Modify `src/fc_auto/domain/errors.py`.
- Add `tests/unit/test_mouse_controller.py`.

`T-041 Keyboard Controller`:

- Modify `src/fc_auto/automation/keyboard_controller.py`.
- Modify `src/fc_auto/domain/errors.py`.
- Add `tests/unit/test_keyboard_controller.py`.

`T-042 Hotkey Listener`:

- Modify `src/fc_auto/automation/hotkey_listener.py`.
- Modify `src/fc_auto/domain/errors.py`.
- Add `tests/unit/test_hotkey_listener.py`.

`T-044 Safety Controller`:

- Modify `src/fc_auto/automation/safety_controller.py`.
- Modify `src/fc_auto/domain/errors.py`.
- Add `tests/unit/test_safety_controller.py`.

`T-043 Action Executor`:

- Modify `src/fc_auto/automation/action_executor.py`.
- Modify `src/fc_auto/domain/errors.py`.
- Add `tests/unit/test_action_executor.py`.

`T-050 Workflow Context`:

- Modify `src/fc_auto/workflow/workflow_context.py`.
- Modify `src/fc_auto/domain/errors.py`.
- Add `tests/unit/test_workflow_context.py`.

`T-051 State Machine Base`:

- Modify `src/fc_auto/workflow/state_machine.py`.
- Modify `src/fc_auto/domain/errors.py`.
- Add `tests/unit/test_state_machine.py`.

`T-052 Stop Conditions`:

- Modify `src/fc_auto/workflow/stop_conditions.py`.
- Modify `src/fc_auto/domain/enums.py`.
- Modify `src/fc_auto/domain/errors.py`.
- Add `tests/unit/test_stop_conditions.py`.

`T-053 Buy Workflow Mock`:

- Modify `src/fc_auto/workflow/buy_workflow.py`.
- Modify `src/fc_auto/domain/errors.py`.
- Add `tests/unit/test_buy_workflow_mock.py`.
- Update `docs/11_coding_queue.md`.

`T-054 Sell Workflow Mock`:

- Modify `src/fc_auto/workflow/sell_workflow.py`.
- Modify `src/fc_auto/domain/errors.py`.
- Add `tests/unit/test_sell_workflow_mock.py`.
- Update `docs/11_coding_queue.md`.

`T-055 Workflow Engine`:

- Modify `src/fc_auto/workflow/workflow_engine.py`.
- Modify `src/fc_auto/domain/errors.py`.
- Add `tests/unit/test_workflow_engine.py`.
- Update `docs/11_coding_queue.md`.

`T-060 Main Window`:

- Modify `src/fc_auto/ui/main_window.py`.
- Add `tests/unit/test_main_window.py`.
- Update `docs/11_coding_queue.md`.

`T-061 Config Panel`:

- Add `src/fc_auto/ui/config_panel.py`.
- Modify `src/fc_auto/ui/main_window.py`.
- Add `tests/unit/test_config_panel.py`.
- Update `docs/11_coding_queue.md`.

`T-062 Control Buttons`:

- Add `src/fc_auto/ui/control_panel.py`.
- Modify `src/fc_auto/ui/main_window.py`.
- Update `tests/unit/test_main_window.py`.
- Add `tests/unit/test_control_panel.py`.
- Update `docs/11_coding_queue.md`.

`T-063 Log Panel`:

- Add `src/fc_auto/ui/log_panel.py`.
- Modify `src/fc_auto/ui/main_window.py`.
- Update `tests/unit/test_main_window.py`.
- Add `tests/unit/test_log_panel.py`.
- Update `docs/11_coding_queue.md`.

`T-064 Status Panel`:

- Add `src/fc_auto/ui/status_panel.py`.
- Modify `src/fc_auto/ui/main_window.py`.
- Add `tests/unit/test_status_panel.py`.
- Update `docs/11_coding_queue.md`.

`T-065 Calibration Panel`:

- Add `src/fc_auto/ui/calibration_panel.py`.
- Modify `src/fc_auto/ui/main_window.py`.
- Add `tests/unit/test_calibration_panel.py`.
- Update `docs/11_coding_queue.md`.

`T-066 Mock UI Layout Stabilization`:

- Modify `src/fc_auto/ui/main_window.py`.
- Modify `src/fc_auto/ui/calibration_panel.py` only for a small readability sizing fix.
- Update `tests/unit/test_main_window.py`.
- Update `docs/11_coding_queue.md`.

`T-070 Full Unit Test Suite Audit`:

- Add or update focused files under `tests/unit/`.
- Update `docs/11_coding_queue.md`.

`T-071 Integration Test Suite`:

- Add `tests/integration/test_workflow_integration.py`.
- Add `tests/integration/test_ocr_price_integration.py`.
- Add `tests/integration/test_automation_safety_integration.py`.
- Add `tests/integration/test_ui_mock_integration.py`.
- Update `docs/11_coding_queue.md`.

`T-072 Error Reporting and Log Export`:

- Add `src/fc_auto/logging_system/log_exporter.py`.
- Modify `src/fc_auto/ui/log_panel.py`.
- Modify `src/fc_auto/domain/errors.py`.
- Add `tests/unit/test_log_exporter.py`.
- Update `tests/unit/test_log_panel.py`.
- Add `tests/integration/test_log_export_integration.py`.
- Update `docs/11_coding_queue.md`.

`T-073 PyInstaller Build`:

- Add `src/fc_auto/ui/app.py`.
- Add `packaging/pyinstaller/fc_auto_mock.spec`.
- Add `scripts/build_pyinstaller.py`.
- Add `tests/unit/test_pyinstaller_config.py`.
- Update `README.md`.
- Update `docs/11_coding_queue.md`.

`T-074 Mock/Dry-Run Release Checklist`:

- Add `docs/12_release_checklist.md`.
- Update `README.md`.
- Add `tests/unit/test_release_checklist.py`.
- Update `docs/11_coding_queue.md`.

`T-044B Production Safety Guards`:

- Modify `src/fc_auto/safety/focus_guard.py`.
- Modify `src/fc_auto/safety/region_guard.py`.
- Modify `src/fc_auto/safety/click_permission.py`.
- Modify `src/fc_auto/safety/safety_policy.py`.
- Modify `src/fc_auto/domain/errors.py`.
- Add `tests/unit/test_focus_guard.py`.
- Add `tests/unit/test_region_guard.py`.
- Add `tests/unit/test_click_permission.py`.
- Add `tests/unit/test_safety_policy.py`.
- Add `tests/integration/test_production_safety_guards_integration.py`.
- Update `tests/unit/test_suite_hardening.py`.
- Update `docs/11_coding_queue.md`.

`T-075 ActionExecutor Safety Integration`:

- Modify `src/fc_auto/automation/action_executor.py`.
- Modify `src/fc_auto/domain/errors.py`.
- Update `tests/unit/test_action_executor.py`.
- Add `tests/integration/test_action_executor_safety_integration.py`.
- Update `docs/11_coding_queue.md`.

`T-076 Region Config SafeRegion Loader`:

- Add `src/fc_auto/safety/region_config_loader.py`.
- Modify `src/fc_auto/domain/errors.py`.
- Add `tests/unit/test_region_config_loader.py`.
- Add `tests/integration/test_region_config_to_safety_integration.py`.
- Update `docs/11_coding_queue.md`.

`T-077 Semantic Action Region Mapping`:

- Add `src/fc_auto/safety/action_region_map.py`.
- Modify `src/fc_auto/domain/errors.py`.
- Add `tests/unit/test_action_region_map.py`.
- Add `tests/integration/test_action_region_mapping_integration.py`.
- Update `docs/11_coding_queue.md`.

`T-078 Dry-Run Semantic Action Request Builder`:

- Add `src/fc_auto/safety/action_request_builder.py`.
- Modify `src/fc_auto/domain/errors.py`.
- Add `tests/unit/test_action_request_builder.py`.
- Add `tests/integration/test_action_request_builder_integration.py`.
- Update `docs/11_coding_queue.md`.

`T-079 Dry-Run Semantic Action Plan Builder`:

- Add `src/fc_auto/safety/action_plan_builder.py`.
- Modify `src/fc_auto/domain/errors.py`.
- Add `tests/unit/test_action_plan_builder.py`.
- Add `tests/integration/test_action_plan_builder_integration.py`.
- Update `docs/11_coding_queue.md`.

`T-080 Dry-Run Plan Preview UI`:

- Add `src/fc_auto/ui/plan_preview_panel.py`.
- Modify `src/fc_auto/ui/main_window.py`.
- Add `tests/unit/test_plan_preview_panel.py`.
- Update `tests/unit/test_main_window.py`.
- Add `tests/integration/test_plan_preview_ui_integration.py`.
- Update `docs/11_coding_queue.md`.

`T-081 Template Asset Preparation Guide`:

- Add `docs/13_template_asset_preparation.md`.
- Update `README.md`.
- Add `tests/unit/test_template_asset_preparation_doc.py`.
- Update `docs/11_coding_queue.md`.

`T-082 Annotated Screenshot Asset Registry`:

- Add `src/fc_auto/assets/annotated_screenshot_registry.py`.
- Modify `src/fc_auto/domain/errors.py`.
- Add `tests/unit/test_annotated_screenshot_registry.py`.
- Add `tests/integration/test_annotated_screenshot_assets_integration.py`.
- Update `docs/11_coding_queue.md`.

`T-083 Template Asset Inventory`:

- Add `src/fc_auto/assets/template_asset_inventory.py`.
- Add `tests/unit/test_template_asset_inventory.py`.
- Add `tests/integration/test_template_asset_inventory_integration.py`.
- Update `docs/11_coding_queue.md`.

`T-083C Core Template Asset Readiness Check`:

- Add `scripts/check_template_assets.py`.
- Add `tests/unit/test_template_asset_readiness_check.py`.
- Update `docs/13_template_asset_preparation.md`.
- Update `docs/11_coding_queue.md`.

## 6. Tests Required Per Next Ticket

`T-030` tests:

- Capture service accepts an injectable capture backend.
- Full-screen capture returns an `ImageFrame`.
- Monitor metadata is represented without requiring FC Online.
- Capture backend failures are explicit.

`T-031` tests:

- Valid regions are captured through the capture service.
- Invalid region bounds fail clearly.
- Region names remain config-driven.

`T-032` tests:

- Screenshots save with timestamped names.
- Workflow run ID can be included.
- Saved path is returned.
- Parent directories are created.

`T-033` tests:

- OCR result stores raw text, normalized text, numeric value, confidence, region name, engine name, and timestamp.
- Invalid confidence or missing region name fails.

`T-034` tests:

- `"140,000B"` parses to `140000000000000`.
- `"114000B"` parses to `114000000000000`.
- `"1,200,000,000 BP"` parses to `1200000000`.
- `" 140,000 B "` parses to `140000000000000`.
- `"abc"` and `""` fail clearly.

`T-034B` tests:

- `B` suffix multiplies the parsed number by `1000000000`.
- `BP` suffix remains a base currency unit with no multiplier.
- No suffix remains a base numeric value with no multiplier.
- Integration OCR/price parsing uses the corrected `B` multiplier.
- Invalid examples such as empty text, suffix-only text, malformed numeric text, and ambiguous text still raise `PriceParseError`.

`T-035` tests:

- Module imports without PaddleOCR installed.
- Fake PaddleOCR backend returns one or more `OcrResult` objects.
- Empty backend output returns an empty list.
- Region and engine names are preserved.
- Confidence values are normalized.
- Backend failures raise clear OCR engine errors.
- Frame metadata is not mutated.
- Bounding boxes are mapped when present.

`T-036` tests:

- Module imports without pytesseract installed.
- Fake Tesseract backend returns one or more `OcrResult` objects.
- Empty backend output returns an empty list.
- Region and engine names are preserved.
- Confidence values are normalized.
- Backend failures raise clear OCR engine errors.
- Frame metadata is not mutated.
- Tesseract-style dict output is mapped when present.

`T-037` tests:

- Primary engine success returns primary results.
- Primary engine receives the provided region name.
- Results above the confidence threshold are returned.
- Primary engine failure uses fallback when available.
- Empty primary results use fallback when configured.
- Low-confidence primary results use fallback when configured.
- Primary failure without fallback raises a clear service error.
- Empty primary results without fallback return an empty list.
- Region and engine names are preserved.
- Frame metadata is not mutated.
- Fallback is not called when primary succeeds above threshold.
- Confidence threshold boundary is inclusive.

`T-026` tests:

- Error report captures type, message, stack trace, and timestamp.
- Optional workflow run ID, state, region name, screenshot path, and metadata are preserved.
- Metadata is copied and not mutated.
- Screenshot is saved when an `ImageFrame` and `ScreenshotStore` are provided.
- Screenshot save failure does not prevent report creation.
- Report serializes to a dictionary.
- Structured logger integration works when provided.

`T-040` tests:

- Dry-run controller creation records intended actions without calling the backend.
- Injected fake backend receives `move_to` and `click` only when `dry_run=False`.
- Negative coordinates and invalid buttons raise `MouseControllerError`.
- Backend failures are wrapped in `MouseControllerError`.
- Metadata is copied and not mutated.
- Module import does not require `pyautogui`.

`T-041` tests:

- Dry-run controller creation records intended keyboard actions without calling the backend.
- Injected fake backend receives `press`, `hotkey`, and `type_text` only when `dry_run=False`.
- Empty keys and empty hotkey lists raise `KeyboardControllerError`.
- Backend failures are wrapped in `KeyboardControllerError`.
- Metadata is copied and not mutated.
- Module import does not require `pyautogui`.

`T-042` tests:

- Dry-run listener creation and registration records intended hotkeys without calling the backend.
- Injected fake backend receives registration, start, and stop only when `dry_run=False`.
- Simulated callback execution works.
- Empty hotkeys and missing callbacks raise `HotkeyListenerError`.
- Backend register/start/stop failures are wrapped in `HotkeyListenerError`.
- Metadata is copied and not mutated.
- Module import does not require `pynput` or `keyboard`.

`T-044` tests:

- Initial safety state and executable guard behavior are verified.
- Stop, pause, resume, emergency stop, failure, and reset transitions are covered.
- Invalid transitions raise `SafetyControllerError`.
- Stop reason, last error, metadata copy safety, and retry tracking are covered.
- Mock hotkey callback integration can trigger emergency stop.

`T-043` tests:

- Safety-allowed mouse and keyboard actions delegate to injected controllers.
- Safety-denied mouse and keyboard actions are blocked.
- Controller failures are wrapped in `ActionExecutorError`.
- Metadata is copied and not mutated.
- Delay uses an injectable sleeper and is safety-guarded.
- Action result serialization is covered.
- No real mouse or keyboard dependencies are required.

`T-050` tests:

- BUY and SELL workflow contexts can be created.
- Invalid action mode and invalid player row are rejected.
- Retry count defaults to zero, can increment, and can report max-retry exceeded.
- Price update helpers store last, current, and target prices.
- Success, stopped, and failed markers preserve status, stop reason, ended time, and last error.
- Metadata is copied and not mutated.
- Serialization and timestamp behavior are covered.

`T-051` tests:

- Initial state defaults to `IDLE`.
- Valid transitions update current state and history.
- Invalid transitions raise `WorkflowStateMachineError`.
- Transition reason and metadata are preserved safely.
- Terminal states cannot transition through normal `transition_to`.
- `can_transition_to`, `is_terminal`, `reset`, and serialization are covered.
- `WorkflowContext` state is updated when the machine is constructed with a context.

`T-052` tests:

- No stop condition returns `should_stop=False`.
- Success, reset-window end, user stop, emergency stop, max retry, OCR failure, unknown UI state, critical error, and timeout return stop results with reasons.
- Priority behavior is deterministic when multiple conditions are true.
- Metadata is copied and not mutated.
- Result serialization is covered.
- Evaluator works with both context-like objects and dictionary input.

`T-053` tests:

- Successful mock BUY flow after max-price change.
- Retry behavior while max price is unchanged.
- Stop on max retry, reset-window end, user stop, emergency stop, simulated OCR failure, and simulated unknown UI state.
- Submit failure is reported as a critical error.
- State transitions and result serialization are covered.
- Metadata is copied and not mutated.
- No real mouse, keyboard, OCR, capture, template, or popup dependencies are used.

`T-054` tests:

- Successful mock SELL flow after min-price change.
- Retry behavior while min price is unchanged.
- Stop on max retry, reset-window end, user stop, emergency stop, simulated OCR failure, and simulated unknown UI state.
- Submit failure is reported as a critical error.
- State transitions and result serialization are covered.
- Metadata is copied and not mutated.
- No real mouse, keyboard, OCR, capture, template, or popup dependencies are used.

`T-055` tests:

- Mock BUY workflow dispatch succeeds and preserves result fields.
- Mock SELL workflow dispatch succeeds and preserves result fields.
- Unknown workflow type is rejected with `WorkflowEngineError`.
- Stopped and failed mock workflow results are preserved.
- Unexpected mock workflow exceptions are wrapped clearly.
- Result serialization is covered.
- Metadata is copied and not mutated.
- No real mouse, keyboard, OCR, capture, template, popup, or production execution dependencies are used.
- Execution remains deterministic and bounded by mock workflow behavior.

`T-060` tests:

- Main window instantiation is covered when PySide6 is installed.
- Mock/dry-run mode indicator is covered when PySide6 is installed.
- Workflow type, row position, max retry, Start Mock, Stop, BUY result, SELL result, and validation behavior are covered when PySide6 is installed.
- Source-safety test verifies no real mouse, keyboard, OCR, capture, template, popup, or action-executor dependencies are used.

`T-061` tests:

- Config panel instantiation is covered when PySide6 is installed.
- Mock/dry-run mode indicator is covered.
- BUY/SELL selection, row position, reset expressions, max retry, retry interval, quantity, and speed mode inputs are covered.
- Config collection into `ConfigPanelValues` and dictionary serialization is covered.
- Invalid row, max retry, and reset expression validation are covered.
- Main window reads config panel values.
- Source-safety test verifies no real mouse, keyboard, OCR, capture, template, popup, or action-executor dependencies are used.

`T-062` tests:

- Control panel instantiation and mock/dry-run mode indicator are covered.
- Start Mock uses the injected mock workflow engine through the main window.
- Pause, resume, stop, emergency stop, and reset update mock UI state.
- Idle, running, paused, stopped, and emergency-stopped button states are covered.
- Main window exposes and integrates the control panel.
- Source-safety test verifies no real mouse, keyboard, OCR, capture, template, popup, or action-executor dependencies are used.

`T-063` tests:

- Log panel instantiation and mock/dry-run mode indicator are covered.
- Appending and clearing log messages are covered.
- BUY and SELL mock result summaries are covered.
- State history display is covered.
- Failure/error summary display is covered.
- Main window integrates the log panel and reset clears it.
- Start, pause, resume, stop, and emergency-stop UI log messages are covered.
- Source-safety test verifies no real mouse, keyboard, OCR, capture, template, popup, or action-executor dependencies are used.

`T-064` tests:

- Status panel instantiation and mock/dry-run mode indicator are covered.
- Default idle/ready state is covered.
- BUY and SELL mock result status display is covered.
- Attempts/max retry and price fields are covered.
- Stop reason and failure/error summary display are covered.
- Main window integrates the status panel.
- Start, pause, resume, stop, emergency stop, and reset update the status panel.
- Source-safety test verifies no real mouse, keyboard, OCR, capture, template, popup, or action-executor dependencies are used.

`T-065` tests:

- Calibration panel instantiation and mock/dry-run mode indicator are covered.
- Required favorite-player region codes `R01` through `R05` are covered.
- Required BUY region codes `B01` through `B08` are covered.
- Required SELL region codes `S01` through `S08` are covered.
- Region purpose, usage, configured/recommended-recalibration status, and pending popup rows are covered.
- Read-only refresh behavior is covered.
- Main window integrates the calibration panel.
- Source-safety test verifies no real mouse, keyboard, OCR, capture, template, popup, or action-executor dependencies are used.

`T-066` tests:

- Main window exposes Run, Calibration, and Logs tabs.
- Run tab contains ConfigPanel, ControlPanel, and StatusPanel.
- Calibration tab contains CalibrationPanel with readable table height.
- Logs tab contains LogPanel.
- Existing Start Mock and Reset behavior still work through the reorganized layout.
- Source-safety test verifies no real mouse, keyboard, OCR, capture, template, popup, or action-executor dependencies are used.

`T-070` tests:

- Current unit suite count and skip behavior are verified through the standard test runner.
- Mock workflow and UI modules are audited for out-of-scope top-level imports.
- Heavy dependencies such as real OCR, capture, mouse, keyboard, and vision packages remain lazy or absent at module import time.
- Unit tests do not import real UI automation or OCR dependencies.
- UI tests retain PySide6 skip guards and offscreen Qt setup.
- Future-ticket placeholder modules remain unimplemented until their dedicated tickets.

`T-071` tests:

- WorkflowEngine runs mock BUY and SELL flows through `WorkflowContext`, fake price sources, and fake submitters.
- StopConditionEvaluator and WorkflowStateMachine stop mock workflows for max retry, emergency stop, and reset-window end.
- OcrService consumes a fake OCR engine and PriceParser parses the returned text without real OCR dependencies.
- SafetyController and ActionExecutor coordinate with injected fake mouse/keyboard backends and block unsafe actions before backend calls.
- MainWindow mock UI reads ConfigPanel values, calls an injected fake workflow engine, and updates StatusPanel and LogPanel.
- UI integration tests skip gracefully when PySide6 is unavailable.

`T-072` tests:

- Text and JSON diagnostic exports write to temporary directories.
- Workflow result summaries and error reports are included when provided.
- Empty logs export gracefully.
- Parent directories are created automatically.
- Existing export files are not overwritten.
- Write failures raise `LogExportError`.
- Metadata is copied and not mutated.
- LogPanel can export current mock logs/results through the exporter.
- MainWindow mock logs can be exported through LogPanel in an integration test.
- Source-safety tests verify no real automation, OCR, capture, template, or popup dependencies are introduced.

`T-073` tests:

- PyInstaller spec exists and points to the mock UI entry point.
- App name clearly indicates mock/dry-run mode.
- Build script calls PyInstaller with the mock spec.
- Spec excludes heavy real automation, capture, and OCR packages from the mock bundle.
- Spec does not bundle reference screenshots or template assets.
- Mock UI entry point imports without real automation or OCR dependencies.

`T-074` tests:

- Release checklist exists and clearly states mock/dry-run-only scope.
- Required verification commands are listed.
- Manual UI smoke-test steps cover Run, Calibration, Logs, mock BUY, mock SELL, export logs, and reset.
- Packaging checks cover build artifact policy and mock/dry-run app naming.
- Safety guardrails and known limitations are documented.
- README points to the checklist.

`T-044B` tests:

- FocusGuard fails closed by default and with provider errors.
- FocusGuard supports injected focused/unfocused providers.
- RegionGuard validates point-in-region checks and rejects invalid rectangles.
- RegionGuard blocks unknown regions.
- ClickPermission allows only when policy, focus, safety state, workflow state, and region constraints pass.
- ClickPermission blocks emergency stop, unfocused targets, outside-region points, unknown action types, and incomplete inputs.
- SafetyPolicy defaults to deny unknown actions, allows explicit mock/dry-run actions, and keeps production mode conservative.
- Integration tests compose SafetyPolicy, FocusGuard, RegionGuard, and ClickPermission.
- Source-safety tests verify no real automation, OCR, capture, template, popup, or anti-cheat dependency is introduced.

`T-075` tests:

- ActionExecutor blocks click-like actions when ClickPermission denies the request.
- Blocked click-like actions do not call injected mouse backends.
- Safe dry-run click-like actions can proceed when policy, focus, workflow state, safety state, and region constraints pass.
- Emergency stop, unknown regions, outside-region points, and unknown action types are blocked.
- Keyboard-like actions can be gated by SafetyPolicy before controller delegation.
- Blocked and allowed action results include safety-decision metadata where practical.
- Integration tests compose SafetyPolicy, FocusGuard, RegionGuard, ClickPermission, SafetyController, and ActionExecutor.
- Source-safety tests verify no real automation, OCR, capture, template, popup, or anti-cheat dependency is introduced.

`T-076` tests:

- RegionConfigLoader loads SafeRegion objects from in-memory dictionaries.
- RegionConfigLoader loads SafeRegion objects from YAML file paths, including the read-only example config.
- Required annotated region IDs `R01` through `R05`, `B01` through `B08`, and `S01` through `S08` are compatible with the loader.
- Missing region IDs, missing bounds, invalid negative dimensions, duplicate IDs, and malformed metadata fail clearly with `RegionConfigError`.
- Region metadata such as name, aliases, usage, description, screen ID, and source path is preserved safely.
- Loaded SafeRegion objects can construct RegionGuard instances.
- ClickPermission can evaluate points against a RegionGuard built from the example region config.
- Source-safety tests verify no real automation, OCR, capture, template, popup, or anti-cheat dependency is introduced.

`T-077` tests:

- Default semantic mapping includes favorite-list, BUY, and SELL actions.
- Known semantic actions resolve to documented region IDs, including `favorite.select_row_2 -> R03`, `buy.open_dialog -> R04`, `buy.confirm_order -> B05`, `sell.confirm_order -> S05`, `buy.read_max_price -> B02`, and `sell.read_min_price -> S02`.
- Unknown semantic actions fail clearly with `ActionRegionMapError`.
- Mapped region IDs that are not loaded fail clearly.
- Invalid and duplicate mapping definitions are rejected.
- Mapping metadata such as action type, workflow type, description, and expected usage is preserved safely.
- Loaded example config regions can be resolved to `SafeRegion` objects.
- Integration tests compose RegionConfigLoader, SemanticActionRegionMapper, RegionGuard, and ClickPermission.
- Source-safety tests verify no real automation, OCR, capture, template, popup, or anti-cheat dependency is introduced.

`T-078` tests:

- SemanticActionRequestBuilder builds dry-run requests for favorite, BUY, and SELL semantic actions.
- Click actions use mapping-provided click points, region metadata click points, or safe center fallback.
- OCR/read actions build non-click request objects with region bounds and no execution point.
- Unknown actions, unloaded regions, unsupported action types, and outside-region click points fail clearly.
- Metadata is copied safely and request serialization is stable.
- Integration tests compose RegionConfigLoader, SemanticActionRegionMapper, RegionGuard, ClickPermission, and the request builder without executing actions.
- Source-safety tests verify no real automation, OCR, capture, template, popup, or anti-cheat dependency is introduced.

`T-079` tests:

- SemanticActionPlanBuilder builds ordered dry-run BUY and SELL plans for favorite rows 1 and 2.
- BUY and SELL plan sequences preserve the documented semantic action order.
- Each step includes index, semantic action, purpose, request object, and trace metadata.
- OCR/read steps are represented as non-click request objects with no click point.
- Click steps contain validated request click points inside loaded safe regions.
- Unknown workflow types, unsupported favorite rows, and missing mapped regions fail clearly.
- Plan metadata is copied safely and plan serialization is stable.
- Integration tests compose RegionConfigLoader, SemanticActionRegionMapper, SemanticActionRequestBuilder, SemanticActionPlanBuilder, and RegionGuard without executing actions.
- Source-safety tests verify no real automation, OCR, capture, template, popup, or anti-cheat dependency is introduced.

`T-080` tests:

- PlanPreviewPanel instantiates in PySide6 environments and shows a mock/dry-run indicator.
- BUY and SELL dry-run plans display workflow, row, reset expression, step count, semantic action, region ID, action type, click point, and purpose.
- Non-click read/OCR/table verification steps display `-` for click point.
- Plan build errors such as unsupported favorite rows are displayed clearly.
- Reset clears plan preview state.
- MainWindow exposes the Plan Preview tab and Preview Plan button.
- Preview Plan uses ConfigPanel values and loaded example regions without calling WorkflowEngine or ActionExecutor.
- Source-safety tests verify no real automation, OCR, capture, template, popup, or anti-cheat dependency is introduced.

`T-081` tests:

- Template asset preparation guide exists.
- Guide states that `T-038 Template Matcher` remains blocked until real assets are reviewed and approved.
- Required favorite-list, BUY, and SELL template filenames are listed; popup templates are documented as optional/future.
- Required reference, annotated, and template asset directories are documented.
- Manual capture and crop quality requirements are documented.
- Safety guardrails confirm no real automation, OCR, screenshot capture, template matching, or popup detection is enabled.
- README points to the template asset preparation guide.

`T-082` tests:

- Expected annotated screenshot list contains favorite, BUY, and SELL reference assets.
- Favorite annotated asset maps to `R01` through `R05`.
- BUY annotated asset maps to `B01` through `B08`.
- SELL annotated asset maps to `S01` through `S08`.
- Missing, empty, invalid-extension, and present non-empty asset reports are covered.
- Strict mode raises `AssetValidationError` for missing required assets.
- Report and registry serialization are stable.
- Integration test validates project annotated screenshot paths read-only when present.
- Source-safety tests verify no real automation, OCR, capture, template matching, popup, or anti-cheat dependency is introduced.

`T-083` tests:

- Expected template list includes required core templates.
- Expected template list includes optional support templates.
- Inventory reports missing required templates.
- Inventory reports present templates using temporary files.
- Readiness is false when required templates are missing or empty.
- Readiness is true when all required core templates are present.
- Optional missing templates do not block readiness.
- Popup templates are optional/future and do not block readiness.
- Docs clarify that `sell_confirm_button.png` may be the button labeled `Bán`.
- Report serialization is stable.
- Integration test checks `assets/templates/fc_online/` read-only and reports current readiness without modifying files.
- Source-safety tests verify no real automation, OCR, capture, template matching, popup, or anti-cheat dependency is introduced.

`T-083C` tests:

- Readiness is true when all eight required core templates exist and are non-empty.
- Readiness is false when one required core template is missing.
- Readiness is false when one required core template is empty.
- Optional/future popup templates do not block readiness.
- Visually identical semantic button templates are allowed.
- Check script output includes readiness status and missing required files.
- Docs clarify identical-looking buttons with different semantic roles.
- Source-safety tests verify no real automation, OCR, capture, template matching, popup, or anti-cheat dependency is introduced.

`T-113` tests:

- Source and frozen path resolution use the repository or executable folder without developer absolute paths.
- Frozen UI commands map to the packaged CLI helper with list-based QProcess arguments and preserved stdin/stdout/stderr behavior.
- The internal dispatcher routes live workflow dry-run info and diagnostic help to existing script `main()` functions.
- The build script includes fixed profiles, digit templates, UI settings, assets, writable export folders, and `README_RUN.txt`.
- The packaged smoke test verifies resources and safe dry-run/help commands without live clicks or submit.

Favorite SELL observability parity:

- SELL accepts `--price-read-console`, `--price-read-log-file`, and `--include-failed-price-reads`.
- The SELL journal records baseline/current min prices, optional failed OCR attempts, min-price selection, reset-to-submit timing, and a final summary.
- Result JSON exposes reset-window, recovery, adaptive-pacing, submit timing, and submit-fast timing metadata.
- Submit-fast deferred flushes and timing events mirror the BUY operational pattern while preserving all SELL-specific tokens and single-submit gates.
- Tests verify readable journal output, concise console output, adaptive counters, submit-fast events, deferred flush completion, and one-confirm behavior.

## 7. Commands To Run After Each Ticket

Run after every ticket:

```bash
python scripts/run_tests.py
python scripts/run_dev.py
python -m compileall -q src scripts tests
```

When dependency installation is available, also run:

```bash
pytest
```

## 8. Explicit Stop Point After Each Ticket

After each ticket:

- Stop after tests pass.
- Summarize changed files.
- Confirm no protected workflow/screen-reference files were changed.
- Confirm no out-of-scope OCR service, real clicks, real workflow execution, real BUY/SELL automation, popup detection, or template matching were implemented.
- Wait for user approval before starting the next ticket.
