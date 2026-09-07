# Windows Release Build

This project can be packaged as a portable Windows folder for the PySide6 FC Auto Live BUY UI.

## Prerequisites

- Windows.
- Project dependencies installed.
- PyInstaller installed in the active Python environment.
- The app icon exists at `assets/icons/icon_auto_full.ico`.

Install build dependencies if needed:

```powershell
python -m pip install -r requirements-dev.txt
```

## Build

Create the one-folder desktop app:

```powershell
python scripts/build_windows_app.py --clean --onedir
```

Optional zip:

```powershell
python scripts/build_windows_app.py --clean --onedir --zip
```

To zip an existing smoke-tested bundle without rebuilding it:

```powershell
python scripts/build_windows_app.py --skip-build --zip
```

The output folder is:

```text
dist/FC Auto Live BUY/
```

The main executable is:

```text
dist/FC Auto Live BUY/FC Auto Live BUY.exe
```

The bundle also includes a console helper:

```text
dist/FC Auto Live BUY/FC Auto Live BUY CLI.exe
```

The UI uses the helper for packaged subprocesses so stdout, stderr, and the arming stdin flow remain reliable.

## Included Runtime Data

The portable folder includes:

- `configs/fixed_profiles/`
- `configs/ocr_digit_templates/`
- `configs/ui/`
- `assets/`
- empty writable `exports/logs/`
- empty writable `exports/diagnostics/`
- empty writable `exports/captures/`
- `README_RUN.txt`

Historical logs and diagnostics are not bundled by default.

## Safe Smoke Test

After building, run:

```powershell
python scripts/smoke_packaged_app.py --app-dir ".\dist\FC Auto Live BUY"
```

This checks only help and dry-run paths. It does not run live execute, monitor-test real clicks, game clicks, confirm, or submit.

Manual safe checks:

```powershell
.\dist\"FC Auto Live BUY"\"FC Auto Live BUY CLI.exe" --fc-auto-cli run-live-buy-workflow --dry-run-info
.\dist\"FC Auto Live BUY"\"FC Auto Live BUY CLI.exe" --fc-auto-cli inspect-game-geometry --help
```

## Run After Download

1. Zip or copy the whole `dist/FC Auto Live BUY` folder.
2. Upload the folder or zip to Drive.
3. Download and extract it on the target Windows machine.
4. Do not move `FC Auto Live BUY.exe` out of the folder.
5. Launch `FC Auto Live BUY.exe`.
6. Use Run as administrator for live Monitor-Test or Execute BUY.

Logs are written under `exports/logs`. Diagnostics are written under `exports/diagnostics`.

## Safety Notes

The packaged UI remains a launcher for the existing guarded CLI. Packaging does not change BUY workflow logic, OCR policy, profile validation, reset detection, click guards, submit gates, or arming. Monitor-Test remains non-submit. Execute BUY still requires the configured tokens, destructive confirmation, arming prompt, foreground/window/profile/focus/region guards, reset-ratio validation, and the single-submit invariant.

Emergency Stop stops only the UI-managed subprocess. It cannot undo a click or submit that has already reached the game.

## Known Windows Notes

Windows SmartScreen may warn for unsigned local builds. This is expected for a locally built executable. Code signing is outside this ticket.

One-file packaging is intentionally deferred; the current release format is one-folder because it is easier to debug and safer for bundled configs, OCR templates, logs, and diagnostics.
