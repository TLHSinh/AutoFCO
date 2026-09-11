# FC Auto Desktop Automation

FC Auto Desktop Automation is a personal Windows desktop automation assistant for FC Online transfer-market workflows.

The project is intentionally safety-first. It interacts only through normal desktop-level operations such as screen capture, OCR, computer vision, mouse clicks, keyboard input, and user-configured regions. It must not read game memory, modify game files, inspect network traffic, inject code, or bypass security systems.

## Current Status

The repository contains the safety-first BUY workflow, fixed physical profiles for `1920x1080` and `1600x900`, digit-template price OCR, guarded CLI execution, and a PySide6 live-control UI. A separate Favorite-page SELL modal workflow is implemented with profile-specific capability gating: the reviewed external `1920x1080` profile is validated, while the laptop `1600x900` profile remains diagnostic-only. SELL is not connected to the UI. Keyboard price entry, paste, runtime coordinate scaling, and direct UI automation calls are not enabled.

## Development

Use Python 3.11 or 3.12.

```bash
python -m pip install -r requirements-dev.txt
python scripts/run_tests.py
```

If `pytest` is not installed, `scripts/run_tests.py` falls back to Python's built-in `unittest` discovery so the foundation tests can still run.

## Live BUY Control UI

Launch the source UI from the project root:

```bash
python scripts/run_ui.py
```

For live Monitor-Test or Execute BUY on Windows, launch an elevated PowerShell first:

```powershell
cd C:\Users\ASUS\OneDrive\Desktop\AUTO
python scripts/run_ui.py
```

Use **Run as administrator** for that PowerShell, or use **Khởi động lại bằng Admin / Restart as Administrator** in the UI. Child `QProcess` commands inherit the UI process privilege. Offline OCR benchmarks remain available without elevation; geometry inspection and normalization remain available with an elevation warning.

The five tabs are Run, Diagnostics, Calibration, Logs, and Settings, with Vietnamese as the first-run language and an English selector in Settings. The Run workspace uses collapsible operational cards, compact responsive forms, and a practical `300px` minimum window width without command paths or status text forcing horizontal growth. Appearance is intentionally limited to anti-glare Soft Light and readable Graphite Dark; legacy `system`, `light`, `dark`, and retired custom-palette settings migrate to the nearest supported mode. The UI builds argument lists and starts the existing scripts through `QProcess`; it does not import or reimplement mouse, capture, OCR, or workflow execution. Diagnostics can normalize the game window, inspect exact physical geometry/profile selection, focus the FC Online window without clicking it, benchmark both digit-template datasets, and create no-click profile captures.

`T-111A` polishes that architecture without changing its behavior: Quick Start separates environment, run, and process actions; BUY Setup uses compact content-sized controls and responsive 3/2/1 presets; every card has an elided state summary; and user-facing Environment, Live Status, and Workflow Steps favor friendly bilingual text while preserving raw identifiers in tooltips and logs. A state-derived Next Action hint is guidance only and never acts as a workflow gate. Missing Execute acknowledgements still use the existing preflight result, but now expand the safety card, focus the relevant checkbox, and show a short inline warning.

`T-111B` applies the same UI-V2 system to Diagnostics, Calibration, and Settings. Diagnostics now presents quick checks, a friendly latest-result state, and collapsed technical/advanced details; the duplicate Monitor-Test action is removed from normal presentation. Calibration defaults to Favorite/BUY regions while retaining every SELL and pending row in its backend data, available through the explicit technical-region toggle. Settings groups Appearance, Live Run, Safety, and collapsed Advanced paths; its live controls mirror the authoritative Run controls and do not change command semantics. Checkbox indicators use native Qt checked-state rendering for a visible checkmark in Light, Dark, and System themes.

`T-111C` completes UI-V2 with a user-facing Logs tab. The latest run result and filtered events are shown first; raw stdout/stderr and command text remain available in collapsed monospace cards. Normal, info, success, warning, and error lines use distinct semantic colors instead of treating ordinary stdout as an error. File rows display compact filenames while preserving full paths in tooltips and copy/open properties. Primary log actions stay visible and less common operations remain keyboard-accessible in the More menu. All five tabs are regression-tested from `300px` through `1000px` widths.

Theme colors come from shared design tokens for app background, surfaces, borders, text, accent, focus, input, disabled, selection, and stable safety semantics. Soft Light is the anti-glare default and Graphite Dark is the low-glare dark option. Inputs now expose distinct hover, focus, disabled, invalid, and stepper states. Semantic colors stay fixed by meaning: validated/success remains green, warning remains amber, destructive Execute BUY and Emergency Stop remain red, and statuses keep text labels instead of relying on color alone.

`T-112A` makes the Run tab's Execute BUY button a Smart Execute pipeline. The user still sets favorite row, reset window, quantity threshold, and acknowledgements manually, but clicking Execute BUY now runs the existing safe Normalize Window command, then the existing Inspect Geometry command, updates the same profile state used by manual Inspect, then runs the unchanged execute preflight, destructive confirmation, live visibility preparation, and guarded execute CLI. Execute Safety now sits directly after Quick Start so missing acknowledgements can be fixed near the run buttons. Monitor-Test remains separate and non-submit.

`T-112B` adds a Run-tab runtime indicator without changing workflow behavior. The layout menu now sits on the top-left of Run, while the top-right shows the current UI stage and elapsed time such as Preparing, Normalizing, Inspecting profile, Executing BUY, Monitor-Test, Stopping, Finished, Blocked, or Error. The elapsed timer starts with Smart Execute setup or Monitor-Test process start and stops when the UI-managed subprocess/sequence ends. Execute BUY remains red while idle, turns amber during Smart Execute setup, and turns green only after the actual guarded Execute BUY subprocess has started; green means active execution is running, not final success.

BUY Configuration includes three persisted speed presets. `Speed 1` uses the established stable waits (`after-open 500ms`, `after-cancel 200ms`, order-row retry `100ms`); `Speed 2` uses `250/150/50ms`; and `Speed 3` uses `50/80/50ms`. The selector only writes these three existing CLI timing values. Editing any of them in Advanced changes the selector to Custom; it does not alter submit gates, OCR, profile selection, reset validation, arming, or token policy. Operational grids now reflow as one, two, or three columns rather than retaining wide-layout stretch when the window narrows.

Monitor-test remains non-submit. The UI shows a per-run warning, then sends `ARM BUY MONITOR TEST` only after the CLI prints the matching arming prompt. Execute shows an explicit preflight checklist first; blocked rows are surfaced in a popup, the live log, and the status panel. When the checklist passes, the UI shows a destructive per-run confirmation and sends `ARM SINGLE BUY` only after the CLI prompt appears.

The two submit tokens are static CLI policy tokens, not user secrets. The UI command builder injects `CONFIRM_SINGLE_BUY` and `TRUST_BUY_MAX_PRICE_CLICK` for execute commands and never includes them in monitor-test commands. The user no longer types these tokens in the normal UI, and token/arming values are not persisted. The CLI remains authoritative for foreground, HWND, profile, geometry, OCR confidence, reset ratio, click permission, submit tokens, arming text, and the single-submit check.

By default, live-run UI visibility asks each time. The user may minimize before run, keep the UI visible, or cancel; the dialog can remember the selected visibility mode for later runs. Keeping the UI visible warns that the window can cover OCR/click regions and should only be used when placed outside the game area or on another monitor. Countdown, game focus preparation, and restore-after-run remain configurable and are persisted without saving tokens or arming phrases. The Settings tab also includes a Compact side panel action.

Emergency Stop is available from the button and the default `Alt+S` hotkey. The UI registers a non-repeating app-focused `QShortcut` and, when Windows allows it, a `MOD_NOREPEAT` global `RegisterHotKey` shortcut so it can work while the UI is minimized or FC Online is focused. The focused shortcut is suppressed while a normal text editor is active and duplicate triggers are debounced. If global registration fails, the UI falls back to the focused shortcut and logs a warning. Emergency Stop terminates only the UI-managed subprocess; it does not click, type, cancel an already-sent game action, or undo a BUY submission.

Advanced BUY settings are grouped by reset detection, action timing, post-submit verification, OCR loop, recovery, foreground safety, adaptive pacing, and submit-fast behavior. User-facing labels are bilingual; hovering the `ⓘ` label shows the unchanged CLI flag, unit, and speed/stability or safety impact. Numeric fields ignore mouse-wheel changes until they have focus, preventing page scrolling from silently changing timing, retry, ratio, row, or quantity values. Execute Safety presents one explicit user acknowledgement while retaining both static submit tokens, both internal preflight requirements, destructive confirmation, and prompt-matched `ARM SINGLE BUY` arming.

The profile registry prefers exact physical `1920x1080` or `1600x900` geometry, then allows a unique registered canonical profile within the configured `6px` size tolerance for Windows/DPI measurement variance. Tolerance only selects the canonical profile; coordinates are not scaled or modified at runtime. The external `1920x1080` profile supplies the registry-specific `buy.max_price` confidence threshold `0.65`, while the laptop `1600x900` profile uses `0.50`; both calibrated libraries support compact decimal `B`, integer `M`, and legacy grouped `B` values. Inspect Geometry updates the UI session state only after a matched final JSON result, or a matched registry event-line fallback when no final JSON is available; process exit code alone is not enough. UI-managed event logs and price journals use timestamped names under `exports/logs`, while result JSON and captures use `exports/diagnostics`.

## Mock Desktop Build

The mock/dry-run desktop UI can be packaged with PyInstaller:

```bash
python scripts/build_pyinstaller.py
```

The build uses `packaging/pyinstaller/fc_auto_mock.spec` and writes normal PyInstaller output under `build/` and `dist/`. The packaged app is named `FC Auto Mock Dry Run` and is not a real automation build.

## Mock Release Checklist

Before packaging or handoff, follow `docs/12_release_checklist.md`. It covers mock/dry-run verification commands, manual UI smoke tests, packaging checks, safety guardrails, and known limitations.

## Template Asset Preparation

Before any future template-matching work, follow `docs/13_template_asset_preparation.md`. `T-038 Template Matcher` remains blocked until real template assets are manually collected, reviewed, and approved.

## Offline UI Detection Diagnostic

To run the read-only supplied-image UI detection smoke diagnostic:

```bash
python scripts/check_ui_detection.py
```

This diagnostic uses existing templates, region config, and supplied screenshots only. Annotated screenshot results are informational because labels and borders can interfere with matching.

## Mock Completion Readiness

To run the mock-only readiness gate for fake OCR contracts, reset detection, fake data scenarios, and BUY/SELL dry-run E2E scenarios:

```bash
python scripts/check_mock_readiness.py
```

This check is read-only and does not call real OCR engines, screen capture, ActionExecutor, mouse, or keyboard automation.

## Supplied-Image OCR Calibration

To run the offline supplied-image OCR calibration diagnostic:

```bash
python scripts/check_supplied_image_ocr.py
python scripts/check_supplied_image_ocr.py --list-targets
python scripts/check_supplied_image_ocr.py --engine fake --image path/to/local_image.png --target buy.max_price
python scripts/check_supplied_image_ocr.py --engine fake --image path/to/local_image.png --target buy.max_price --preprocess all
python scripts/check_supplied_image_ocr.py --engine fake --image path/to/local_image.png --report --workflow all --preprocess all
python scripts/check_supplied_image_ocr.py --engine fake --image path/to/local_image.png --workflow buy --compare-ground-truth --ground-truth path/to/ground_truth.json
```

This diagnostic reads local image files only. By default it prints backend dependency status and guidance without requiring an image. Real OCR backends are selected explicitly with `--engine paddle`, `--engine tesseract`, or `--engine auto`; missing OCR dependencies are reported without failing normal tests. OCR crops can be tested with in-memory preprocessing modes such as `grayscale`, `scale_2x`, `threshold`, or `--preprocess all`. It does not capture the screen, click, type, write generated images into assets, or execute workflows.

Use `--report --workflow buy|sell|all` to produce a multi-target calibration summary across the official OCR read regions. Price targets prefer preprocessing results that parse successfully; order-table targets keep raw OCR text for review.

Use `--compare-ground-truth --ground-truth <json>` to compare the best OCR results against user-provided expected raw text, parsed prices, or conservative order-table text fragments. Inline checks can also be supplied with `--expected-target target=value`.

## Capture-to-OCR Dry-Run Diagnostic

Live capture diagnostics are opt-in only:

```bash
python scripts/check_capture_to_ocr.py
python scripts/check_capture_to_ocr.py --dry-run-info
python scripts/check_capture_to_ocr.py --live-capture --workflow buy --engine auto --preprocess all
python scripts/check_capture_to_ocr.py --live-capture --workflow sell --engine auto --preprocess all
python scripts/check_capture_to_ocr.py --live-capture --workflow buy --engine fake --dynamic-regions --anchor-mode manual --live-parent B01:x,y,width,height --save-crops --save-overlay
python scripts/check_capture_to_ocr.py --live-capture --workflow sell --engine fake --dynamic-regions --anchor-mode manual --live-parent S01:x,y,width,height --save-crops --save-overlay
```

Without `--live-capture`, the script prints safety guidance and supported OCR targets without capturing the screen. With `--live-capture`, the user must manually prepare the target FC Online screen first; the script captures, crops configured OCR regions, and runs OCR diagnostics only. It never clicks, types, executes workflows, modifies assets, or writes crops unless `--save-crops` is explicitly provided.

Use `--dynamic-regions` when the game window has moved or scaled. The diagnostic resolves child OCR regions such as `B02`, `B03`, `B08`, `S02`, `S03`, and `S08` from a live parent anchor (`B01` or `S01`) instead of treating example YAML coordinates as fixed runtime screen coordinates. Overlays and crops are written only under `exports/` when explicitly requested.

## Game Window Discovery Diagnostic

To find the manually opened FC Online game window by title:

```bash
python scripts/check_game_window.py
python scripts/check_game_window.py --dry-run-info
python scripts/check_game_window.py --find-window --title-contains "FC ONLINE"
python scripts/check_game_window.py --list-windows
python scripts/check_game_window.py --normalize-window --title-contains "FC ONLINE" --desired-client-width 1280 --desired-client-height 720 --desired-window-left 0 --desired-window-top 0 --tolerance-px 5
python scripts/check_game_window.py --find-window --title-contains "FC ONLINE" --dpi-info
```

The finder uses ordinary Windows top-level window metadata and reports HWND, title, class name, process id/name when available, window rectangle, client origin, and client size. Default, dry-run-info, find, and list modes do not move, resize, capture, click, type, or execute workflows.

Fixed-window normalization is explicit through `--normalize-window`. It finds exactly one matching FC Online window, computes the outer size required for the requested game-client size, moves/resizes the outer window, re-reads the client bounds, and reports READY only when the client size is within tolerance. Future fixed coordinates use `screen_x = client_origin_x + local_x` and `screen_y = client_origin_y + local_y`; the client origin does not need to be `(0, 0)`.

## Fixed-Coordinate OCR Diagnostic

Fixed-coordinate OCR diagnostics use `configs/fixed_profiles/fc_online_1920x1080_physical.fixed.json` as the production physical-pixel profile. At 150% Windows scale, the stable normalization command remains a logical `1280x720` request; DPI diagnostics may then validate its estimated physical size as `1920x1080`. Production profile coordinates are never scaled or silently corrected:

```bash
python scripts/check_fixed_coordinate_ocr.py
python scripts/check_fixed_coordinate_ocr.py --dry-run-info
python scripts/check_fixed_coordinate_ocr.py --validate-profile --fixed-profile configs/fixed_profiles/fc_online_1920x1080_physical.fixed.json
python scripts/check_fixed_coordinate_ocr.py --live-capture --verify-window --title-contains "FC ONLINE" --fixed-profile configs/fixed_profiles/fc_online_1920x1080_physical.fixed.json --coordinate-mode physical --workflow buy --engine fake --preprocess all --print-resolved-regions
python scripts/check_fixed_coordinate_ocr.py --live-capture --verify-window --title-contains "FC ONLINE" --fixed-profile configs/fixed_profiles/fc_online_1920x1080_physical.fixed.json --coordinate-mode physical --workflow sell --engine fake --preprocess all --save-crops
```

Default and `--validate-profile` modes do not capture, move, resize, OCR, click, or type. The corrected physical profile validates `buy.confirm_button` inside its bounding box and `sell.price_input_focus` at `y=640`. Dynamic table scanning stays disabled by design; direct calibrated row regions are used for OCR calibration instead. A DPI-virtualized logical `1280x720` window is accepted only when 150% DPI estimates `1920x1080` and physical capture coordinates are confirmed. Click targets are stored and validated only; this diagnostic never executes them.

Direct-row OCR calibration is explicit and diagnostic-only. BUY rows parse as `price quantity`; SELL rows parse as `quantity price`. B-suffix and full numeric prices normalize to base values before comparison:

```bash
python scripts/check_fixed_coordinate_ocr.py --ocr-calibration --live-capture --verify-window --fixed-profile configs/fixed_profiles/fc_online_1920x1080_physical.fixed.json --coordinate-mode physical --workflow buy --engine fake --preprocess from-profile --save-crops --print-parsed-values
python scripts/check_fixed_coordinate_ocr.py --ocr-calibration --live-capture --verify-window --fixed-profile configs/fixed_profiles/fc_online_1920x1080_physical.fixed.json --coordinate-mode physical --workflow sell --engine fake --preprocess from-profile --save-crops --print-parsed-values
```

Real Tesseract selection now requires both `pytesseract` and the native executable. Use `--tesseract-cmd <path>` when it is not on `PATH`; nothing is installed automatically.

For real OCR robustness calibration, opt in to parser-scored candidate search, expanded Tesseract configs, and split order-row fallback:

```bash
python scripts/check_fixed_coordinate_ocr.py --ocr-calibration --live-capture --verify-window --title-contains "FC ONLINE" --fixed-profile configs/fixed_profiles/fc_online_1920x1080_physical.fixed.json --coordinate-mode physical --workflow buy --engine auto --preprocess all --compare-preprocessing --robust-ocr --compare-ocr-configs --use-split-row-fallback --save-crops --save-debug-candidates --print-parsed-values
python scripts/check_fixed_coordinate_ocr.py --ocr-calibration --live-capture --verify-window --title-contains "FC ONLINE" --fixed-profile configs/fixed_profiles/fc_online_1920x1080_physical.fixed.json --coordinate-mode physical --workflow sell --engine auto --preprocess all --compare-preprocessing --robust-ocr --compare-ocr-configs --use-split-row-fallback --save-crops --save-debug-candidates --print-parsed-values
```

Candidate diagnostics are written only under `exports/diagnostics` when `--save-debug-candidates` is supplied. Split-row fallback remains read-only: BUY combines `buy.order_table_last_row.price` plus `.quantity`; SELL combines `.quantity` plus `.price`.

`T-108A` refreshes the physical profile after the FC Online UI layout change. BUY-critical targets now use `buy.max_price y=435`, `buy.price_input y=533`, `buy.order_table y=355`, `buy.order_table_last_row y=530`, and confirm/cancel button bboxes at `y=840`. Dynamic table scanning remains disabled; BUY order verification still reads the direct `buy.order_table_last_row` crop.

`T-109A` adds multi-geometry fixed-profile support without runtime coordinate scaling. The registry at `configs/fixed_profiles/profile_registry.json` maps physical client sizes to prebuilt profiles. Auto-selection first tries exact physical size; if no exact match exists, it accepts one registered canonical profile within `profile_size_tolerance_px` (default and hard cap: `6`). `1920x1080` and `1600x900` profiles remain canonical; measured sizes such as `1600x901` do not create new coordinates. Execute rejects unvalidated profiles, and monitor-test requires `--allow-unvalidated-profile-diagnostic` to use one.

`T-109B` makes the live fixed-profile validators registry-aware. When `--fixed-profile auto` selects `1600x900`, downstream BUY max-price OCR uses the selected profile size instead of the legacy `1920x1080` approval guard. Execute still requires a validated registry profile; unvalidated `1600x900` remains monitor-test diagnostic only.

`T-109C` adds profile-specific digit-template confidence policy. The registry carries `buy.max_price=0.65` for the validated external `1920x1080` currency-refresh dataset and `buy.max_price=0.50` for the validated laptop `1600x900` dataset. Auto-selected monitor and execute workflows therefore use the threshold calibrated for the selected physical profile. Overrides use `--digit-template-min-confidence-override TARGET=VALUE` and are diagnostic-only except when execute uses a validated registry profile and the override exactly matches the registry value.

Inspect geometry and generate the derived profile with:

```bash
python scripts/inspect_game_geometry.py --title-contains "FC ONLINE" --profile-registry configs/fixed_profiles/profile_registry.json
python scripts/generate_scaled_fixed_profile.py --source-profile configs/fixed_profiles/fc_online_1920x1080_physical.fixed.json --target-client-width 1600 --target-client-height 900 --output configs/fixed_profiles/fc_online_1600x900_physical.laptop_1080p_scale125.derived.fixed.json
```

Laptop 1600x900 no-click validation commands:

```bash
python scripts/capture_fixed_profile_regions.py --title-contains "FC ONLINE" --fixed-profile configs/fixed_profiles/fc_online_1600x900_physical.laptop_1080p_scale125.derived.fixed.json --coordinate-mode physical --output-dir exports/diagnostics/fixed_profile_validation/laptop_1600x900/favorite_check --targets favorite.player_rows_area,favorite.player_row_01,favorite.player_row_02,favorite.player_row_03,favorite.player_row_04,favorite.buy_open_button --draw-clicks --draw-regions --save-crops --save-json
python scripts/capture_fixed_profile_regions.py --title-contains "FC ONLINE" --fixed-profile configs/fixed_profiles/fc_online_1600x900_physical.laptop_1080p_scale125.derived.fixed.json --coordinate-mode physical --output-dir exports/diagnostics/fixed_profile_validation/laptop_1600x900/buy_modal_check --targets buy.max_price,buy.price_input,buy.order_table,buy.order_table_last_row,buy.max_price_click,buy.confirm_button,buy.cancel_button --draw-clicks --draw-regions --save-crops --save-json
python scripts/benchmark_digit_templates.py --template-dir configs/ocr_digit_templates/fc_online_1600x900_physical/v1 --validation-dir exports/ocr_digit_validation/fc_online_1600x900_physical/v1/buy.max_price --target-id buy.max_price --labels-csv exports/ocr_digit_validation/fc_online_1600x900_physical/v1/buy.max_price/labels.csv --output-json exports/diagnostics/digit_template_benchmark_buy_max_price_1600x900.json --save-debug-failures exports/diagnostics/digit_template_failures_1600x900
python scripts/benchmark_digit_templates.py --template-dir configs/ocr_digit_templates/fc_online_1600x900_physical/v1 --validation-dir exports/ocr_digit_validation/fc_online_1600x900_physical/v1/buy.max_price --target-id buy.max_price --labels-csv exports/ocr_digit_validation/fc_online_1600x900_physical/v1/buy.max_price/labels.csv --min-confidence 0.50 --output-json exports/diagnostics/digit_template_benchmark_buy_max_price_1600x900_conf050.json --save-debug-failures exports/diagnostics/digit_template_failures_1600x900_conf050
python scripts/benchmark_digit_templates.py --template-dir configs/ocr_digit_templates/fc_online_1920x1080_physical/v1 --validation-dir exports/ocr_digit_validation/fc_online_1920x1080_physical/v1/buy.max_price --target-id buy.max_price --labels-csv exports/ocr_digit_validation/fc_online_1920x1080_physical/v1/buy.max_price/labels.csv --min-confidence 0.65 --output-json exports/diagnostics/digit_template_benchmark_buy_max_price_1920x1080_conf065.json --save-debug-failures exports/diagnostics/digit_template_failures_1920x1080_conf065
python scripts/benchmark_digit_templates.py --template-dir configs/ocr_digit_templates/fc_online_1600x900_physical/v1 --validation-dir exports/ocr_digit_validation/fc_online_1600x900_physical/v1/buy.max_price --target-id buy.max_price --labels-csv exports/ocr_digit_validation/fc_online_1600x900_physical/v1/buy.max_price/labels.csv --confidence-threshold-sweep 0.50,0.55,0.60,0.62,0.65,0.70,0.75,0.80,0.85,0.89 --output-json exports/diagnostics/digit_template_threshold_sweep_1600x900.json
```

For no-click visual coordinate QA, capture the manually prepared FC Online client with:

```bash
python scripts/capture_fixed_profile_regions.py --title-contains "FC ONLINE" --fixed-profile configs/fixed_profiles/fc_online_1920x1080_physical.fixed.json --coordinate-mode physical --output-dir exports/diagnostics/fixed_profile_validation --targets favorite --draw-regions --draw-clicks --save-crops --save-json
python scripts/capture_fixed_profile_regions.py --title-contains "FC ONLINE" --fixed-profile configs/fixed_profiles/fc_online_1920x1080_physical.fixed.json --coordinate-mode physical --output-dir exports/diagnostics/fixed_profile_validation --targets buy.max_price,buy.order_table_last_row,buy.confirm_button,buy.cancel_button --draw-regions --draw-clicks --save-crops --save-json
```

The diagnostic writes a timestamped folder with a client screenshot, overlay, optional crops, and `report.json`. It never clicks, types, pastes, submits, or executes workflow actions.

## Workflow Start Precondition

BUY/SELL workflows start from the manually prepared FC Online favorite-player page. The app does not open the game, navigate to TTCN, navigate to the favorite-player page, search for players, select season/upgrade, or prepare the favorite list. Future real clicks should use semantic region centers or calibrated safe click points; template matching is supporting UI evidence, not the default click source.

## Controlled Live BUY Workflow

`T-104A` provides a BUY-only, fail-closed live workflow. Its default mode prints guidance and performs no window enumeration, capture, OCR, click, or typing:

```bash
python scripts/run_live_buy_workflow.py
python scripts/run_live_buy_workflow.py --dry-run-info
```

The click smoke test selects the configured favorite row, opens BUY, reads the max price, cancels, and stops. It never selects the max price or clicks BUY confirm. Real smoke clicks require `--enable-real-actions` plus the exact interactive text `ARM CLICK SMOKE TEST`:

```bash
python scripts/run_live_buy_workflow.py --mode click-smoke-test --enable-real-actions --workflow buy --favorite-row-index 3 --start-now --verify-window --title-contains "FC ONLINE" --fixed-profile configs/fixed_profiles/fc_online_1920x1080_physical.fixed.json --coordinate-mode physical --engine auto
```

The monitor test extends the same non-submit real-click path through repeated BUY-window reopen/read/compare/cancel cycles. It requires the exact interactive text `ARM BUY MONITOR TEST`, never clicks `buy.max_price_click` or `buy.confirm_button`, and stops immediately when a changed max price is detected:

```bash
python scripts/run_live_buy_workflow.py --mode monitor-test --enable-real-actions --workflow buy --favorite-row-index 3 --start-now --verify-window --title-contains "FC ONLINE" --fixed-profile configs/fixed_profiles/fc_online_1920x1080_physical.fixed.json --coordinate-mode physical --engine auto --price-read-console --price-read-log-file exports/logs/buy_monitor_price_reads.log
```

The reset-price test is also non-submit. It monitors until reset, keeps the BUY modal open, clicks `buy.max_price_click` exactly once, waits `after_max_price_click_ms`, and stops before any price-input OCR or confirmation. It requires `ARM BUY RESET PRICE TEST`; submit flags are rejected:

```bash
python scripts/run_live_buy_workflow.py --mode reset-price-test --enable-real-actions --workflow buy --favorite-row-index 3 --start-now --verify-window --title-contains "FC ONLINE" --fixed-profile configs/fixed_profiles/fc_online_1920x1080_physical.fixed.json --coordinate-mode physical --engine auto --price-read-console --price-read-log-file exports/logs/buy_reset_price_reads.log
```

Current conservative timing defaults are `after_row_select_ms=1000`, `after_open_click_ms=700`, `buy_window_open_timeout_ms=4000`, `ocr_retry_delay_ms=150`, `after_max_price_click_ms=150`, `price_input_verify_timeout_ms=2500`, `price_input_poll_ms=100`, and `price_input_stable_reads=1`. The price-read journal records the baseline separately from numbered monitoring reads; failed OCR attempts are included only when `--include-failed-price-reads` is supplied.

`T-105B` adds optional digit-template shadow mode for live `buy.max_price` reads in `monitor-test`, `reset-price-test`, and `execute`. Existing OCR remains the decision source; digit-template OCR reads the same max-price crop for comparison-only logging and never changes reset detection, selection, cancel, submit, or confirm behavior. Templates are loaded once at workflow startup.

`T-105C.1` adds `--max-price-ocr-source digit-template` for non-submit `monitor-test` and `reset-price-test`. In that mode, `buy.max_price` readiness, baseline, current price, and reset/no-reset comparison use digit-template OCR only. Source OCR is not used as a fallback for `buy.max_price`; invalid digit-template reads retry and then fail closed through the existing timeout path. `T-106A` extends the same decision source to guarded `execute` runs only when all submit and trusted max-price-click gates are present.

The Favorite SELL CLI mirrors that guarded pattern without sharing BUY submit authority. It captures `sell.min_price`, recognizes it with the selected profile's dedicated `sell.min_price` template library (`0-9`, `B`, `M`, `dot`, and legacy `comma`), validates a changed min-price ratio, and keeps the proven SELL modal open. Monitor-test stops before selection; reset-price-test permits one `sell.min_price_click` and no confirmation; execute additionally requires `CONFIRM_SINGLE_SELL`, `TRUST_SELL_MIN_PRICE_CLICK`, `ARM SINGLE SELL`, and a registry `favorite_sell=validated` capability. Post-submit verification reads only `sell.order_table_first_row` and succeeds when price equals `CurrentMinPrice` and quantity is less than 3. The SELL CLI is not wired into PySide6.

SELL observability now includes the same operational output classes used by BUY: `--price-read-console`, `--price-read-log-file`, optional failed-read lines, structured events, and result JSON metadata for reset-window state, recovery, adaptive pacing, reset-to-confirm/post-verification timing, and submit-fast timing. SELL submit-fast uses `--submit-fast-after-min-price-click-ms`; enabling measurement does not change profile, OCR, focus/region checks, token gates, intent-before-confirm, or the one-confirm invariant.

Safe no-action information command:

```powershell
python scripts/run_live_sell_workflow.py --dry-run-info
```

Favorite SELL capability is profile-specific. The reviewed `1920x1080` external profile is validated for SELL; the `1600x900` laptop profile remains unvalidated and permits only explicitly acknowledged monitor diagnostics:

```powershell
python scripts/run_live_sell_workflow.py --mode monitor-test --enable-real-actions --workflow sell --favorite-row-index 3 --start-now --verify-window --title-contains "FC ONLINE" --fixed-profile auto --profile-registry configs/fixed_profiles/profile_registry.json --coordinate-mode physical --engine auto --min-price-ocr-source digit-template --digit-template-template-dir auto --allow-unvalidated-profile-diagnostic --reset-ratio-min 0.70 --reset-ratio-max 1.50 --max-iterations 5 --max-monitor-seconds 30
```

```bash
python scripts/run_live_buy_workflow.py --mode monitor-test --enable-real-actions --workflow buy --favorite-row-index 3 --start-now --verify-window --title-contains "FC ONLINE" --fixed-profile configs/fixed_profiles/fc_online_1920x1080_physical.fixed.json --coordinate-mode physical --engine auto --digit-template-shadow --digit-template-log-file exports/logs/digit_template_shadow_buy_max_price.jsonl
python scripts/run_live_buy_workflow.py --mode reset-price-test --enable-real-actions --workflow buy --favorite-row-index 3 --start-now --verify-window --title-contains "FC ONLINE" --fixed-profile configs/fixed_profiles/fc_online_1920x1080_physical.fixed.json --coordinate-mode physical --engine auto --digit-template-shadow --digit-template-save-debug-failures
python scripts/run_live_buy_workflow.py --mode monitor-test --enable-real-actions --workflow buy --favorite-row-index 3 --start-now --verify-window --title-contains "FC ONLINE" --fixed-profile configs/fixed_profiles/fc_online_1920x1080_physical.fixed.json --coordinate-mode physical --engine auto --max-price-ocr-source digit-template --price-read-console
python scripts/run_live_buy_workflow.py --mode reset-price-test --enable-real-actions --workflow buy --favorite-row-index 3 --start-now --verify-window --title-contains "FC ONLINE" --fixed-profile configs/fixed_profiles/fc_online_1920x1080_physical.fixed.json --coordinate-mode physical --engine auto --max-price-ocr-source digit-template
```

For automatic fixed-profile selection, use `--fixed-profile auto --profile-registry configs/fixed_profiles/profile_registry.json --digit-template-template-dir auto`. Selection prefers an exact physical client-size match, then allows one registered canonical profile within the bounded size tolerance. There is no execute fallback and no runtime coordinate scaling. A `1600x900` unvalidated profile can be used only for monitor diagnostics with `--allow-unvalidated-profile-diagnostic`; execute must wait until that profile is marked validated in the registry after manual validation.

`T-105D.1` adds reset-window monitoring for `monitor-test`, `reset-price-test`, and guarded `execute`. Supplying `--reset-window-start HH:MM:SS --reset-window-end HH:MM:SS` waits before the first player-row click when started early, runs continuously while the local time is inside the window, and stops safely when the window expires. `HH:MM` is still accepted and normalized to `HH:MM:00`; cross-midnight windows such as `23:55:00` to `00:15:00` are supported. In reset-window mode, omitted limits default to unlimited loop caps; `--max-iterations 0` and `--max-monitor-seconds 0` also mean unlimited, while positive values remain optional safety caps.

Use `--favorite-page-ready-policy delay-only` to skip the slower post-cancel favorite-page readiness wait during reset-window monitoring. After each `buy.cancel_button` click, the workflow waits `--after-cancel-click-ms`, emits `FAVORITE_PAGE_READINESS_SKIPPED`, and reopens BUY on the next guarded iteration. Every reopen still verifies the armed foreground window and waits for a fresh `buy.max_price` read before comparing. Monitor-test still stops before `buy.max_price_click` and `buy.confirm_button`.

`T-106D` adds lag-safe execute pacing and recovery. A BUY modal is considered proven open only after `BUY_WINDOW_READY` and `MAX_PRICE_DECISION_READ_ACCEPTED`; pre-submit max-price timeouts suppress `buy.cancel_button` instead of blind-clicking it. With `--timeout-recovery-policy favorite-row-reload`, the workflow reloads selection by clicking `favorite.player_row_01`, waiting, then clicking the configured favorite row before continuing. `--adaptive-pacing-enabled` can run N fast monitoring iterations followed by M slowed iterations using `--adaptive-pacing-slowdown-percent` as a multiplier percent. The price-read journal keeps existing BASELINE/READ lines and appends reset-to-submit timing lines.

`T-106E.1` adds an opt-in execute-only submit fast path. `--submit-fast-path` can replace only the post `buy.max_price_click` wait with `--submit-fast-after-max-price-click-ms`, force that submit delay to use base timing even when adaptive pacing is in slow mode, precompute static submit gates before monitoring, and defer noncritical flushes until after `BUY_CONFIRM_CLICKED`. By default it still runs `confirm_button_ready()`, `resolve_click("buy.confirm_button")`, `_click()`, ClickPermission, FocusGuard, RegionGuard, SafetyPolicy, foreground/window/profile checks, reset-ratio validation, `buy_modal_proven_open`, and the single-submit invariant.

`T-106E.2-SKIP` adds an explicit execute-only opt-in, `--submit-fast-skip-confirm-button-ready`, to skip only `confirm_button_ready()` inside submit-fast-path. All other dynamic pre-confirm checks remain enabled, and `_click("buy.confirm_button")` is still the only confirmation path. If the submit-fast wait is below 50 ms, the command must also include `--allow-submit-fast-readiness-skip-under-50ms`.

```bash
python scripts/run_live_buy_workflow.py --mode monitor-test --enable-real-actions --workflow buy --favorite-row-index 3 --start-now --verify-window --title-contains "FC ONLINE" --fixed-profile configs/fixed_profiles/fc_online_1920x1080_physical.fixed.json --coordinate-mode physical --engine auto --max-price-ocr-source digit-template --reset-window-start 03:55:00 --reset-window-end 04:15:00 --favorite-page-ready-policy delay-only --price-read-console --price-read-log-file exports/logs/buy_monitor_price_reads.log
python scripts/run_live_buy_workflow.py --mode reset-price-test --enable-real-actions --workflow buy --favorite-row-index 3 --start-now --verify-window --title-contains "FC ONLINE" --fixed-profile configs/fixed_profiles/fc_online_1920x1080_physical.fixed.json --coordinate-mode physical --engine auto --max-price-ocr-source digit-template --reset-window-start 03:55:00 --reset-window-end 04:15:00 --favorite-page-ready-policy delay-only
```

After the interactive arming text is accepted, manually switch to FC Online. The workflow waits for the armed FC Online HWND to become foreground and remain stable before the first window verification or click. It does not call `SetForegroundWindow`, simulate Alt+Tab, click, or type during this handoff.

Full execution uses a separately gated single-submit path. Execute requires `--enable-real-actions`, `--allow-submit-buy`, `--confirm-submit-token CONFIRM_SINGLE_BUY`, `--trusted-max-price-click-token TRUST_BUY_MAX_PRICE_CLICK`, explicit reset ratio bounds, and the exact interactive text `ARM SINGLE BUY`. After a validated reset, execute clicks `buy.max_price_click` exactly once, skips `buy.price_input` OCR, clicks `buy.confirm_button` exactly once, and verifies the direct `buy.order_table_last_row` region. No keyboard price entry exists.

```bash
python scripts/run_live_buy_workflow.py --mode execute --enable-real-actions --allow-submit-buy --confirm-submit-token CONFIRM_SINGLE_BUY --trusted-max-price-click-token TRUST_BUY_MAX_PRICE_CLICK --favorite-row-index 3 --start-now --reset-window-start 03:55:00 --reset-window-end 04:15:00 --max-price-ocr-source digit-template --reset-ratio-min 0.7 --reset-ratio-max 1.3 --success-quantity-less-than 5 --verify-window --title-contains "FC ONLINE" --fixed-profile configs/fixed_profiles/fc_online_1920x1080_physical.fixed.json --coordinate-mode physical --engine auto --favorite-page-ready-policy delay-only --timeout-recovery-policy favorite-row-reload --adaptive-pacing-enabled --adaptive-pacing-fast-iterations 50 --adaptive-pacing-slow-iterations 10 --adaptive-pacing-slowdown-percent 300 --output-json exports/diagnostics/live_buy_run.json --log-file exports/logs/live_buy_run.log
```

Submit-fast measurement example:

```bash
python scripts/run_live_buy_workflow.py --mode execute --enable-real-actions --allow-submit-buy --confirm-submit-token CONFIRM_SINGLE_BUY --trusted-max-price-click-token TRUST_BUY_MAX_PRICE_CLICK --favorite-row-index 3 --start-now --reset-window-start 03:55:00 --reset-window-end 04:15:00 --max-price-ocr-source digit-template --reset-ratio-min 0.7 --reset-ratio-max 1.3 --success-quantity-less-than 5 --verify-window --title-contains "FC ONLINE" --fixed-profile configs/fixed_profiles/fc_online_1920x1080_physical.fixed.json --coordinate-mode physical --engine auto --favorite-page-ready-policy delay-only --timeout-recovery-policy favorite-row-reload --adaptive-pacing-enabled --submit-fast-path --submit-fast-after-max-price-click-ms 75 --submit-fast-force-fast-timing --submit-fast-defer-noncritical-flush --submit-fast-precompute-static-prechecks --output-json exports/diagnostics/live_buy_fast_submit.json --price-read-log-file exports/logs/buy_execute_price_reads.log
```

Every click revalidates the armed HWND, foreground state, visibility, minimized state, physical client geometry, current client origin, profile target readiness, client bounds, FocusGuard, RegionGuard, ClickPermission, SafetyPolicy, and SafetyController. The confirmation guard records submission intent before the click and permanently forbids a second confirmation attempt. After confirmation, failures can only produce verification or post-submit terminal results; they cannot submit again.

## Offline Digit Template OCR

`T-105A` adds a deterministic, offline-only digit-template recognizer for the fixed-profile `buy.max_price` crop. It segments full crop images left-to-right and normalizes recognized prices to exact integer base values. Following the FC Online currency-display refresh, it preserves grouped `B` text such as `1,870,000B` and also accepts compact decimal `B` (`1.22B`, `30.9B`) plus `M` (`168M`). `B` means `1,000,000,000` and `M` means `1,000,000`; profile libraries may add calibrated `M` and `dot` templates without making them mandatory for older libraries. It does not use Tesseract, PaddleOCR, screen capture, clicks, typing, or live workflow execution.

Single-image recognition:

```bash
python scripts/recognize_digit_template_image.py --template-dir configs/ocr_digit_templates/fc_online_1920x1080_physical/v1 --target-id buy.max_price --image exports/ocr_digit_validation/fc_online_1920x1080_physical/v1/buy.max_price/images/20800B.png --save-debug exports/diagnostics/digit_template_debug --output-json exports/diagnostics/digit_template_single_20800B.json
```

Validation benchmark:

```bash
python scripts/benchmark_digit_templates.py --template-dir configs/ocr_digit_templates/fc_online_1920x1080_physical/v1 --validation-dir exports/ocr_digit_validation/fc_online_1920x1080_physical/v1/buy.max_price --target-id buy.max_price --labels-csv exports/ocr_digit_validation/fc_online_1920x1080_physical/v1/buy.max_price/labels.csv --output-json exports/diagnostics/digit_template_benchmark_buy_max_price.json --save-debug-failures exports/diagnostics/digit_template_failures
```

SELL now has dedicated `sell.min_price` template and validation trees for both physical profiles. Their character contract remains identical to BUY, but runtime and benchmark loading use the SELL target directly:

```bash
python scripts/benchmark_digit_templates.py --template-dir configs/ocr_digit_templates/fc_online_1600x900_physical/v1 --validation-dir exports/ocr_digit_validation/fc_online_1600x900_physical/v1/sell.min_price --target-id sell.min_price --labels-csv exports/ocr_digit_validation/fc_online_1600x900_physical/v1/sell.min_price/labels.csv --min-confidence 0.50 --output-json exports/diagnostics/digit_template_benchmark_sell_min_price_1600x900_conf050.json
python scripts/benchmark_digit_templates.py --template-dir configs/ocr_digit_templates/fc_online_1920x1080_physical/v1 --validation-dir exports/ocr_digit_validation/fc_online_1920x1080_physical/v1/sell.min_price --target-id sell.min_price --labels-csv exports/ocr_digit_validation/fc_online_1920x1080_physical/v1/sell.min_price/labels.csv --min-confidence 0.65 --output-json exports/diagnostics/digit_template_benchmark_sell_min_price_1920x1080_conf065.json
```

The reports record `target_id`, `template_target_id`, and `labels_target_id` as `sell.min_price`. A perfect offline benchmark validates the supplied crops and glyph recognition only; it does not promote the registry's `favorite_sell` capability without separate live capture and monitor evidence.

Debug and JSON output paths are project-local and are blocked from protected source/config/asset/test/template directories.

Live shadow mode reuses the same template library but only as a comparator for `buy.max_price`. Agreement, conflict, no-read, and error events are logged as `DIGIT_TEMPLATE_SHADOW_*`; conflicts and no-reads do not abort or alter live workflow decisions.

## Safety

Before any real automation is enabled, the project must pass mock BUY and SELL workflows, emergency stop checks, focus guard checks, region guard checks, and user-confirmed calibration.

## Windows Desktop Release

Build the portable PySide6 application as a one-folder bundle:

```powershell
python scripts/build_windows_app.py --clean --onedir
python scripts/smoke_packaged_app.py --app-dir ".\dist\FC Auto Live BUY"
```

The release contains `FC Auto Live BUY.exe` plus a console CLI helper used for
QProcess stdout/stderr and arming stdin. It includes fixed profiles, OCR digit
templates, UI settings defaults, assets, and writable `exports` folders. See
`docs/12_build_release.md` for build, ZIP, Drive transfer, and target-machine
instructions.
