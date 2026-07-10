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
```

This diagnostic reads local image files only. By default it prints backend dependency status and guidance without requiring an image. Real OCR backends are selected explicitly with `--engine paddle`, `--engine tesseract`, or `--engine auto`; missing OCR dependencies are reported without failing normal tests. OCR crops can be tested with in-memory preprocessing modes such as `grayscale`, `scale_2x`, `threshold`, or `--preprocess all`. It does not capture the screen, click, type, write generated images into assets, or execute workflows.

Use `--report --workflow buy|sell|all` to produce a multi-target calibration summary across the official OCR read regions. Price targets prefer preprocessing results that parse successfully; order-table targets keep raw OCR text for review.

## Workflow Start Precondition

BUY/SELL workflows start from the manually prepared FC Online favorite-player page. The app does not open the game, navigate to TTCN, navigate to the favorite-player page, search for players, select season/upgrade, or prepare the favorite list. Future real clicks should use semantic region centers or calibrated safe click points; template matching is supporting UI evidence, not the default click source.

## Safety

Before any real automation is enabled, the project must pass mock BUY and SELL workflows, emergency stop checks, focus guard checks, region guard checks, and user-confirmed calibration.
