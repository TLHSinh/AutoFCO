# -*- mode: python ; coding: utf-8 -*-

from pathlib import Path
import os


project_root = Path(SPECPATH).resolve().parent
src_path = project_root / "src"
icon_path = Path(os.environ.get("FC_AUTO_BUILD_ICON", project_root / "assets" / "icons" / "icon_auto_full.ico"))

datas = [
    (str(project_root / "configs" / "fixed_profiles"), "configs/fixed_profiles"),
    (str(project_root / "configs" / "ocr_digit_templates"), "configs/ocr_digit_templates"),
    (str(project_root / "configs" / "ui"), "configs/ui"),
    (str(project_root / "assets"), "assets"),
]

hiddenimports = [
    "scripts.fc_auto_cli",
    "scripts.run_live_buy_workflow",
    "scripts.run_live_sell_workflow",
    "scripts.check_game_window",
    "scripts.inspect_game_geometry",
    "scripts.benchmark_digit_templates",
    "scripts.capture_fixed_profile_regions",
    "fc_auto.ui.app",
    "fc_auto.ui.main_window",
]

a = Analysis(
    [str(project_root / "scripts" / "run_ui.py")],
    pathex=[str(src_path), str(project_root)],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

gui_exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="FC Auto Live BUY",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=str(icon_path) if icon_path.exists() else None,
)

cli_exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="FC Auto Live BUY CLI",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=True,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=str(icon_path) if icon_path.exists() else None,
)

coll = COLLECT(
    gui_exe,
    cli_exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="FC Auto Live BUY",
)
