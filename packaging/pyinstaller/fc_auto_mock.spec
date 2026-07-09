# -*- mode: python ; coding: utf-8 -*-

from pathlib import Path


project_root = Path(SPECPATH).resolve().parents[1]
src_path = project_root / "src"

datas = [
    (str(project_root / "configs" / "app.default.yaml"), "configs"),
    (str(project_root / "configs" / "app.local.example.yaml"), "configs"),
    (
        str(project_root / "configs" / "regions" / "fc_online_regions.example.yaml"),
        "configs/regions",
    ),
    (str(project_root / "configs" / "regions" / "screen_manifest.yaml"), "configs/regions"),
]

hiddenimports = [
    "fc_auto.ui.app",
    "fc_auto.ui.main_window",
    "fc_auto.ui.config_panel",
    "fc_auto.ui.control_panel",
    "fc_auto.ui.status_panel",
    "fc_auto.ui.log_panel",
    "fc_auto.ui.calibration_panel",
]

excludes = [
    "cv2",
    "mss",
    "paddle",
    "paddleocr",
    "pyautogui",
    "pynput",
    "pytesseract",
]

a = Analysis(
    [str(src_path / "fc_auto" / "ui" / "app.py")],
    pathex=[str(src_path), str(project_root)],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=excludes,
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="FC Auto Mock Dry Run",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name="FC Auto Mock Dry Run",
)
