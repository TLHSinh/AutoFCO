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
```

The finder uses ordinary Windows top-level window metadata and reports HWND, title, class name, process id/name when available, window rectangle, client origin, and client size. Default, dry-run-info, find, and list modes do not move, resize, capture, click, type, or execute workflows.

Fixed-window normalization is explicit through `--normalize-window`. It finds exactly one matching FC Online window, computes the outer size required for the requested game-client size, moves/resizes the outer window, re-reads the client bounds, and reports READY only when the client size is within tolerance. Future fixed coordinates use `screen_x = client_origin_x + local_x` and `screen_y = client_origin_y + local_y`; the client origin does not need to be `(0, 0)`.

## Workflow Start Precondition

BUY/SELL workflows start from the manually prepared FC Online favorite-player page. The app does not open the game, navigate to TTCN, navigate to the favorite-player page, search for players, select season/upgrade, or prepare the favorite list. Future real clicks should use semantic region centers or calibrated safe click points; template matching is supporting UI evidence, not the default click source.

## Safety

Before any real automation is enabled, the project must pass mock BUY and SELL workflows, emergency stop checks, focus guard checks, region guard checks, and user-confirmed calibration.
