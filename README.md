# FC Auto Desktop Automation

FC Auto Desktop Automation is a personal Windows desktop automation assistant for FC Online transfer-market workflows.

The project is intentionally safety-first. It interacts only through normal desktop-level operations such as screen capture, OCR, computer vision, mouse clicks, keyboard input, and user-configured regions. It must not read game memory, modify game files, inspect network traffic, inject code, or bypass security systems.

## Current Status

The repository currently contains the project documentation, screen references, region manifest, and foundation package structure. Real OCR, real click automation, vision detection, and workflow execution are intentionally not enabled yet.

## Development

Use Python 3.11 or 3.12.

```bash
python -m pip install -r requirements-dev.txt
python scripts/run_tests.py
```

If `pytest` is not installed, `scripts/run_tests.py` falls back to Python's built-in `unittest` discovery so the foundation tests can still run.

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

Current conservative timing defaults are `after_row_select_ms=1000`, `after_open_click_ms=700`, `buy_window_open_timeout_ms=4000`, and `ocr_retry_delay_ms=150`. The price-read journal records the baseline separately from numbered monitoring reads; failed OCR attempts are included only when `--include-failed-price-reads` is supplied.

After the interactive arming text is accepted, manually switch to FC Online. The workflow waits for the armed FC Online HWND to become foreground and remain stable before the first window verification or click. It does not call `SetForegroundWindow`, simulate Alt+Tab, click, or type during this handoff.

Full execution uses a separately gated single-submit path. Non-submit real clicks require `--enable-real-actions`; `buy.confirm_button` additionally requires `--allow-submit-buy`, `--confirm-submit-token CONFIRM_SINGLE_BUY`, and the exact interactive text `ARM SINGLE BUY`. Without real-action enablement, semantic actions are logged as `WOULD_CLICK`. No keyboard price entry exists.

```bash
python scripts/run_live_buy_workflow.py --mode execute --enable-real-actions --allow-submit-buy --confirm-submit-token CONFIRM_SINGLE_BUY --favorite-row-index 3 --reset-at 14:00:00 --start-before-seconds 60 --success-quantity-less-than 5 --verify-window --title-contains "FC ONLINE" --fixed-profile configs/fixed_profiles/fc_online_1920x1080_physical.fixed.json --coordinate-mode physical --engine auto --output-json exports/diagnostics/live_buy_run.json --log-file exports/logs/live_buy_run.log
```

Every click revalidates the armed HWND, foreground state, visibility, minimized state, physical client geometry, current client origin, profile target readiness, client bounds, FocusGuard, RegionGuard, ClickPermission, SafetyPolicy, and SafetyController. The confirmation guard records submission intent before the click and permanently forbids a second confirmation attempt. After confirmation, failures can only produce verification or post-submit terminal results; they cannot submit again.

## Safety

Before any real automation is enabled, the project must pass mock BUY and SELL workflows, emergency stop checks, focus guard checks, region guard checks, and user-confirmed calibration.
