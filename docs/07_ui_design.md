docs/07_ui_design.md

1. UI Goal

The UI must be simple, safe, and clear.

The user should be able to:

Configure automation.
Start workflow.
Stop workflow.
Monitor status.
Read logs.
Calibrate regions.
Export logs.
Understand why the workflow stopped. 2. UI Technology

Use PySide6.

UI files live in:

src/fc_auto/ui/ 3. Main Window Layout

Recommended layout:

+-----------------------------------------------------------+
| FC Auto Desktop Automation [\_][X] |
+-----------------------------------------------------------+
| Config Panel |
| Status Panel |
| Control Buttons |
| Log Panel |
+-----------------------------------------------------------+ 4. Main Configuration Panel

The config panel should include:

Position
Action Type
Quantity
Reset Start
Reset End
Retry Interval
Max Retry
Speed Mode
Safety Options

Suggested layout:

┌─────────────────────────────────────────────────────────┐
│ Chèn theo giờ chỉ định │
│ │
│ Vị trí Kiểu Số lượng Giờ reset │
│ ┌─────┐ ┌────────┐ ┌─────┐ ┌──────┐ đến ┌──────┐ │
│ │ 5 │ │ Mua/Bán│ │ 1 │ │ L-40 │ │ C-20 │ │
│ └─────┘ └────────┘ └─────┘ └──────┘ └──────┘ │
│ │
│ Ghi chú: │
│ - Giờ reset: thời gian reset cầu thủ │
│ - Ví dụ: Messi reset C00-C25 nhập C-00 đến C-25 │
│ │
│ Hướng dẫn: │
│ - Vị trí: số thứ tự cầu thủ trong DS yêu thích │
│ - Kiểu: Mua / Bán │
│ - Số lượng: số cầu thủ muốn mua hoặc bán │
└─────────────────────────────────────────────────────────┘ 5. Speed Panel

The speed panel should include:

○ Chậm
○ Bình thường
○ Nhanh
● Siêu nhanh

☐ Nghỉ 10s mỗi 1 phút

Internal mapping:

SLOW
NORMAL
FAST
SUPER_FAST

The UI label may be Vietnamese, but internal enum should be English.

6. Control Buttons

Required buttons:

Bắt đầu
Dừng
Reset

Behavior:

Bắt đầu
Validate config.
Create workflow run.
Start worker thread.
Disable unsafe config editing during run.
Enable Stop button.
Dừng
Send stop request.
Keep UI responsive.
Show stopping status.
Stop workflow safely.
Reset
Clear current status.
Clear temporary workflow state.
Do not delete saved logs unless user confirms. 7. Status Panel

The status panel should show:

Current State
Action Type
Player Position
Reset Window
Active Window
Last Price
Current Price
Retry Count
Stop Reason
OCR Confidence
Safety Status

Example:

State: MONITOR_PRICE
Action: BUY
Position: 2
Window: 13:40 → 14:15
Last Max Price: 140000
Current Max Price: 140000
Retry: 52 / 10000
Safety: OK 8. Log Panel

The log panel should show live logs.

Example:

13:40:00 Workflow Start
13:40:01 Open Buy Window
13:40:01 Max Price = 140000B
13:40:02 No Change
13:40:03 No Change
13:40:04 No Change
13:40:05 Price Changed
13:40:05 Submit Buy Order
13:40:06 Success
13:40:06 Workflow Finished

Required functions:

Auto-scroll.
Clear view.
Export logs.
Filter by level in future. 9. Calibration Panel

The calibration panel should allow user to configure screen regions.

Required regions:

favorite_list
player_row_area
buy_button
sell_button
cancel_button
buy_window
sell_window
max_price
min_price
price_input
order_table
success_popup
error_popup

User should be able to:

Select region.
Preview region.
Save region.
Test OCR on region.
Test template matching on region. 10. Dialogs

Required dialogs:

Region Picker Dialog

Purpose:

Allow user to select a screen region.

Error Dialog

Purpose:

Show user-friendly error information.

Should include:

Error summary.
Stop reason.
Suggested next step.
Link/path to log export.
Export Log Dialog

Purpose:

Allow user to export logs and error reports.

11. UI State During Workflow

When workflow is running:

Disable Start button.
Enable Stop button.
Disable editing critical config fields.
Keep log panel active.
Keep status panel active.

When workflow stops:

Enable Start button.
Disable Stop button.
Show stop reason.
Keep logs visible. 12. UI Validation Rules

Before starting workflow, validate:

Position is integer >= 1.
Quantity is integer >= 1.
Action type is BUY or SELL.
Reset start expression is valid.
Reset end expression is valid.
Retry interval is >= 0.
Max retry is >= 1.
Required regions exist.
Safety options are valid. 13. UI Error Messages

Error messages should be clear.

Examples:

Invalid reset expression. Use format L-40 or C-15.
Player position must be greater than or equal to 1.
Required price region is not configured.
OCR confidence is too low. Please recalibrate the price region.
Workflow stopped because the reset window ended.
Workflow stopped by emergency hotkey. 14. Styling

Use QSS file:

src/fc_auto/ui/resources/styles/app.qss

Keep style simple.

Do not overfocus on styling before workflow and safety are stable.

15. UI Testing

At minimum:

Manual launch test.
Config validation test.
Start/Stop smoke test with mock workflow.
Log panel update test.
Status panel update test.

## 16. T-110 Live BUY Dashboard

The source UI now exposes Run, Diagnostics, Calibration, Logs, and Settings tabs. Run contains BUY-only configuration, reset-window and timing controls, submit acknowledgements, a command preview, and live status. Diagnostics delegates window normalization, exact geometry inspection, OCR benchmarks, and monitor-test to existing scripts. Calibration delegates screenshot/crop overlays only. Logs streams stdout/stderr and parsed workflow events. Settings persists non-secret timing and path defaults.

Live operations use `QProcess` with argument lists and never `shell=True`. The UI does not call OCR, capture, mouse, keyboard, or workflow action APIs directly. Execute starts only after a validated inspected profile, both safety acknowledgements, an execute preflight checklist, and an explicit per-run destructive confirmation. The command builder injects the static submit token policy values `CONFIRM_SINGLE_BUY` and `TRUST_BUY_MAX_PRICE_CLICK`; arbitrary token entry is not exposed in normal UI operation. Arming phrases and submit tokens are not persisted.

## 17. T-110B Compact Bilingual Operation

- The main window is resizable down to a compact side-panel footprint; every tab uses scrolling where needed.
- Basic Run controls remain visible. Advanced timing, reset validation, recovery, submit-fast, output, and full command sections start collapsed.
- Action rows use responsive grids so Stop and Emergency Stop remain reachable at narrow widths. Logs stay on their own tab.
- Vietnamese is the default for new settings, with live switching to English. Missing keys fall back to English; CLI arming phrases are never translated.
- Run and Settings show Administrator status. Live modes are gated before process launch, while offline benchmark controls stay available.
- The live preparation sequence can count down, minimize the UI, focus FC Online without a click, and restore the UI after exit. This presentation layer never replaces CLI safety checks.

## 18. T-110C Execute Preflight UX

- Execute BUY blocked states surface in three places: warning popup, live log, and live status `Last error`.
- The Execute preflight checklist shows Admin privileges, geometry inspection, profile validation, favorite row, reset window, submit token policy, execute acknowledgement, submit-fast acknowledgement, and FC Online focus preparation as `PASS`, `WARN`, or `BLOCKED`.
- `BLOCKED` rows disable continuation. Warning-only states can continue only after explicit user acknowledgement.
- Monitor-test uses a confirmation popup and the UI sends `ARM BUY MONITOR TEST` only after the matching CLI prompt appears.
- Execute uses the preflight checklist plus destructive confirmation, then sends `ARM SINGLE BUY` only after the matching CLI prompt appears.
- Static submit tokens are displayed as configured policy, not editable user fields, and are not saved to settings.

## 19. T-110F/T-110G Compact Operations UI

- The visual system is implemented with PySide6 widgets and QSS only. The UI is not converted to React, Tailwind, HTML, or any web runtime.
- The app supports System, Dark, and Light appearance modes. System is persisted as a setting and falls back to the readable light theme when OS theme detection is unavailable.
- The light theme uses a near-white background, white cards, dark neutral text, subtle gray borders, green safe actions, amber warnings, red destructive actions, and visible focus states for daylight readability.
- Dark mode remains available with increased text contrast and clearer disabled/input/chip states.
- The main window supports a practical `300px` minimum width target. Tabs switch to short labels in compact widths, tabs that can overflow are scrollable, advanced sections start collapsed, and timing controls use a narrow one-column layout.
- The Run tab keeps the redundant top safety chip strip hidden so the first visible controls are the compact section toolbar and Safety Controls.
- Live Status, Live BUY Steps, and Safety Details are collapsible, with the safety chips always visible in compact mode.
- Live-run UI visibility is configurable as ask each time, minimize before run, or keep visible. The ask dialog can remember the chosen option. Keeping the UI visible requires a warning because the UI can cover FC Online OCR or click regions.
- A Compact side panel action resizes the app to a small operations panel without performing game clicks.
- Emergency Stop is available by button and configurable hotkey, default `Alt+S`. The focused app shortcut uses Qt `QShortcut`; the optional global shortcut uses Windows `RegisterHotKey`. If global registration fails, the app falls back to focused shortcut only.
- Emergency Stop terminates only the UI-managed workflow subprocess. It does not click the game, type, paste, submit, or undo any game action that already occurred.
- Live logs remain available, but the basic Run view shows a concise summary. Full command and output paths are collapsed by default, and parsed live events can be filtered by All, Safety, OCR, Profile, Execute, or Errors.

## 20. T-110I RUN Tab Compact Safety Layout

- The redundant top Live Safety header and safety chip strip are hidden from the Run tab to reduce clutter. Emergency Stop remains visible inside Safety Controls.
- Profile and geometry details use short chip text with full path/id/warning data in tooltips or expanded diagnostics. Tolerance matches are visible without stretching the layout.
- Safety Controls are separated from Execute Safety acknowledgements. Missing execute acknowledgements automatically expand Execute Safety and visually mark the checkbox that needs attention.
- Basic BUY setup uses compact labels, small spin/time fields, short reset-window helper text, and tooltips for longer explanations.
- The presentation layer still only starts/stops QProcess commands. It does not perform clicks, OCR, capture, keyboard input, or workflow logic directly.

## 21. T-111 / UI-V2 Collapsible RUN Dashboard

- The Run tab contains exactly 13 independently collapsible cards: Quick Start, BUY Setup, Environment, Live Behavior, Execute Safety, Live Status, Workflow Steps, Timing, Reset Validation, Recovery, Submit Fast, Logs & Output, and Command Details.
- Basic layout expands only Quick Start and BUY Setup. Collapse all removes every card body from view; the only permanent Run chrome is the small layout menu.
- Quick Start contains all setup, run, stop, and Emergency Stop actions. There is no duplicate Live Safety strip, critical strip, command summary, or secondary action block above it.
- Compact summaries remain in card headers. Long profile ids, paths, errors, and command text wrap or use tooltips and never establish the main-window minimum width.
- Responsive modes use the actual Run viewport width: ultra compact below `360px`, compact from `360px`, comfortable from `520px`, and wide from `760px`. Grids and forms reflow instead of scaling text.
- The practical minimum window size is `300x400`. Vertical overflow is handled by the Run scroll area, while narrow forms stack labels above bounded controls.
- System, Light, and Dark themes share spacing and component tokens. English and Vietnamese titles are updated in place without rebuilding workflow state.
- The global `Alt+S` shortcut remains available when cards are collapsed. It controls only the managed subprocess and never calls game input APIs.
- The V2 view consumes the existing controller widgets and state as adapters. Command building, preflight, arming, QProcess execution, workflow safety, and profile/OCR policies are unchanged.
