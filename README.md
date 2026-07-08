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

## Safety

Before any real automation is enabled, the project must pass mock BUY and SELL workflows, emergency stop checks, focus guard checks, region guard checks, and user-confirmed calibration.
