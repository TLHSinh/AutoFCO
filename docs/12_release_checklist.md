# Mock/Dry-Run Release Checklist

This checklist is for the FC Auto mock/dry-run desktop app only.

It is not a real FC Online automation release. Do not use this checklist to approve real clicks, real keyboard input, real OCR execution, real screenshot capture, template matching, popup detection, or production safety guards.

## 1. Release Scope

- Release name: `FC Auto Mock Dry Run`.
- Entry point: `src/fc_auto/ui/app.py`.
- PyInstaller spec: `packaging/pyinstaller/fc_auto_mock.spec`.
- Build command: `python scripts/build_pyinstaller.py`.
- Supported mode: mock/dry-run UI only.
- Real automation status: blocked.

## 2. Pre-Release Verification Commands

Run these commands from the repository root:

```bash
python scripts/run_tests.py
python scripts/run_dev.py
python -m compileall -q src scripts tests
```

If PyInstaller is installed, also run:

```bash
python scripts/build_pyinstaller.py
```

If PyInstaller is not installed, record that the executable build was not run and verify that the PyInstaller spec/static packaging tests pass.

## 3. Manual Mock UI Smoke Test

Launch the mock UI from an installed/editable development environment:

```bash
python -m fc_auto.ui.app
```

Then verify:

- The window title clearly says `FC Auto Mock Dry Run`.
- The Run tab is visible.
- The Run tab shows ConfigPanel, ControlPanel, and StatusPanel.
- The Calibration tab is visible.
- The Calibration tab is read-only and does not capture screenshots or write region files.
- The Logs tab is visible.
- Start a mock BUY run and confirm the status/log panels update.
- Start a mock SELL run and confirm the status/log panels update.
- Export logs from the Logs panel and confirm a local export file is created.
- Reset the UI and confirm status, logs, and history clear safely.

## 4. Packaging Checks

- Build output must go to normal PyInstaller output directories such as `build/` and `dist/`.
- Build artifacts must not be committed.
- If build artifacts appear in `git status`, remove them before commit.
- The packaged app name must clearly indicate mock/dry-run mode.
- The mock spec must not bundle reference screenshots or template assets.
- The mock spec must avoid unnecessary real automation, capture, vision, and OCR dependencies.
- Included config files must be examples only and must not contain local secrets.

## 5. Safety Guardrail Checks

Confirm the mock release does not:

- Perform real mouse clicks.
- Perform real keyboard input.
- Call real OCR engines.
- Capture screenshots.
- Run template matching.
- Run popup detection.
- Enable production safety guards as if real automation were ready.
- Modify region config files.
- Modify screenshot assets.
- Modify template assets.
- Search for players automatically.
- Use hardcoded FC Online coordinates in workflow code.

## 6. Log And Error Export Checks

- Mock logs remain visible in the UI.
- Log export writes only app-level mock logs, workflow results, and error reports.
- Log export does not collect private machine-wide data.
- Exported diagnostics are local files only.
- Screenshot-on-error paths may be represented in error reports, but this mock release must not capture screenshots.

## 7. Known Limitations

- Mock/dry-run only.
- Not ready for real FC Online automation.
- Calibration panel is read-only.
- OCR engines are wrappers/foundations only and must not be used against real screenshots for this release.
- Screen capture and region capture are foundation services only and are not enabled by the mock UI release.
- Template matching is blocked because template assets are placeholders.
- Success and error popup detection are blocked until popup references are documented and calibrated.
- Production focus guard and region guard are not release-ready for real clicks.

## 8. Release Approval Notes

Before handoff or commit:

- Record the output of `python scripts/run_tests.py`.
- Record the output of `python scripts/run_dev.py`.
- Record the output of `python -m compileall -q src scripts tests`.
- Record whether `python scripts/build_pyinstaller.py` was run or skipped because PyInstaller was unavailable.
- Confirm `git status` contains no build artifacts, logs, local databases, screenshots, secrets, or cache files.
- Confirm this is labeled as a mock/dry-run package everywhere user-facing.
