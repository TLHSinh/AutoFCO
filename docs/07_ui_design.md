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

The source UI now exposes Run, Diagnostics, Calibration, Logs, and Settings tabs. Run contains a BUY/SELL workflow selector, reset-window and workflow-aware timing controls, submit acknowledgement, a command preview, and live status. Diagnostics delegates window normalization, exact geometry inspection, OCR benchmarks, and monitor-test to existing scripts. Calibration delegates screenshot/crop overlays only. Logs streams stdout/stderr and parsed BUY/SELL workflow events. Settings persists non-secret timing, selected workflow, and path defaults.

Selecting SELL updates visible labels, tested SELL timing defaults, static token policy, arming phrase, log names, and runtime state. The previous geometry inspection is discarded on workflow change. A fresh Inspect resolves `favorite_buy` or `favorite_sell` independently; therefore the `1600x900` SELL option remains visible for diagnostic Monitor-Test but cannot pass Execute preflight while its capability is unvalidated.

Live operations use `QProcess` with argument lists and never `shell=True`. The UI does not call OCR, capture, mouse, keyboard, or workflow action APIs directly. Execute starts only after a validated inspected profile, both safety acknowledgements, an execute preflight checklist, and an explicit per-run destructive confirmation. The command builder injects the static submit token policy values `CONFIRM_SINGLE_BUY` and `TRUST_BUY_MAX_PRICE_CLICK`; arbitrary token entry is not exposed in normal UI operation. Arming phrases and submit tokens are not persisted.

## 17. T-110B Compact Bilingual Operation

- The main window is resizable down to a compact side-panel footprint; every tab uses scrolling where needed.
- Basic Run controls remain visible. Advanced timing, reset validation, recovery, submit-fast, output, and full command sections start collapsed.
- Action rows use responsive grids so Stop and Emergency Stop remain reachable at narrow widths. Logs stay on their own tab.
- Vietnamese is the default for new settings, with live switching to English. Missing keys fall back to English; CLI arming phrases are never translated.
- Run and Settings show Administrator status. Live modes are gated before process launch, while offline benchmark controls stay available.
- The live preparation sequence can count down, minimize the UI, focus FC Online without a click, and restore the UI after exit. This presentation layer never replaces CLI safety checks.

## 18. T-110C Execute Preflight UX

- Execute BUY/SELL blocked states surface in three places: warning popup, live log, and live status `Last error`.
- The Execute preflight checklist shows Admin privileges, geometry inspection, profile validation, favorite row, reset window, submit token policy, execute acknowledgement, submit-fast acknowledgement, and FC Online focus preparation as `PASS`, `WARN`, or `BLOCKED`.
- `BLOCKED` rows disable continuation. Warning-only states can continue only after explicit user acknowledgement.
- Monitor-test uses a confirmation popup and the UI sends `ARM BUY MONITOR TEST` only after the matching CLI prompt appears.
- Execute uses the preflight checklist plus destructive confirmation, then sends `ARM SINGLE BUY` only after the matching CLI prompt appears.
- Static submit tokens are displayed as configured policy, not editable user fields, and are not saved to settings.

## 19. T-110F/T-110G Compact Operations UI

- The visual system is implemented with PySide6 widgets and QSS only. The UI is not converted to React, Tailwind, HTML, or any web runtime.
- The app exposes Soft Light and Graphite Dark. Legacy theme ids safely map to one of those two supported palettes.
- Soft Light replaces the old high-brightness light presentation with anti-glare app background, card, and input layers. `light` remains a legacy settings alias for `soft_light`.
- Graphite Dark replaces the old near-black dark presentation with neutral graphite surfaces and clearer disabled/input/chip states. `dark` remains a legacy settings alias for `graphite_dark`.
- The main window supports a practical `300px` minimum width target. Tabs switch to short equal-width labels in compact widths, advanced sections start collapsed, and timing controls use a narrow one-column layout.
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

- The Run tab contains exactly eight independently collapsible cards: BUY/SELL Configuration, Run Control, Execute Safety, Status, Workflow Progress, Advanced Options, Live Progress & Log, and Command Details.
- Basic layout expands Quick Start, Execute Safety, and BUY Setup. Collapse all removes every card body from view; the only permanent Run chrome is the small layout menu.
- Quick Start contains all setup, run, stop, and Emergency Stop actions. There is no duplicate Live Safety strip, critical strip, command summary, or secondary action block above it.
- Compact summaries remain in card headers. Long profile ids, paths, errors, and command text wrap or use tooltips and never establish the main-window minimum width.
- Responsive modes use the actual Run viewport width: ultra compact below `360px`, compact from `360px`, comfortable from `520px`, and wide from `760px`. Grids and forms reflow instead of scaling text.
- The practical minimum window size is `300x400`. Vertical overflow is handled by the Run scroll area, while supported widths keep primary form labels beside bounded controls.
- Soft Light and Graphite Dark share spacing and component tokens. English and Vietnamese titles are updated in place without rebuilding workflow state.
- The global `Alt+S` shortcut remains available when cards are collapsed. It controls only the managed subprocess and never calls game input APIs.
- The V2 view consumes the existing controller widgets and state as adapters. Command building, preflight, arming, QProcess execution, workflow safety, and profile/OCR policies are unchanged.

## 22. T-111A RUN UX and Design-System Foundation

- Shared PySide6 metrics use the `4/8/12/16/24` spacing rhythm, `11/12/13/14/18` typography scale, `32px` normal controls, and `36px` card headers. Both supported themes map semantic blue, green, amber, and red states without per-card color constants.
- Quick Start separates Environment, Run, and Process actions. It includes a compact Next Action helper derived from state, never a new workflow gate.
- BUY Setup uses content-sized spin/time controls, visible focus, compact reset-window status, and preset grids that reflow to three, two, or one column.
- Every card supplies a short collapsed summary. Summary text elides according to available header width and exposes the complete value as a tooltip and accessible description.
- Environment shows friendly Admin, Profile, Validation, Match, Measured, OCR, Threshold, and Hotkey rows. Full profile ids and paths stay in tooltips.
- Live Status maps common raw events to friendly bilingual workflow descriptions while retaining the raw event in the tooltip. Logs remain unchanged.
- Workflow Steps communicate Complete, Next, and Pending using both text and semantic color. They do not duplicate action buttons.
- Card toggles and form controls have accessible names, a logical tab sequence, visible focus, and textual acknowledgement state. Missing Execute acknowledgement focuses the relevant unchecked control without auto-checking it.

## 23. T-111B Operational Tabs UX

- Diagnostics uses three levels of disclosure: Quick Check, Latest Result, and collapsed Technical/Advanced details. Empty, running, success, tolerance warning, unvalidated, and failure states include a short recommended action.
- The normal Diagnostics surface no longer duplicates Monitor-Test from Run. The unvalidated-profile allowance remains inside collapsed Advanced Diagnostics and is explicitly diagnostic-only; it never permits Execute.
- Calibration is titled Screen Region Calibration and exposes direct Favorite, BUY modal, and SELL modal capture actions. The former Favorite/BUY Regions table and its technical-row filter are removed from the operational UI.
- Calibration profile paths, template directories, registry entries, and readiness metadata remain available in collapsed Technical Details. Region metadata remains available to project APIs, while capture buttons delegate to the existing no-click diagnostic command.
- Settings is grouped into Appearance, Live Run, Safety, and collapsed Advanced paths. Live Run controls mirror the existing authoritative Run controls; storage and command behavior are unchanged.
- Diagnostics button grids, Calibration actions, key/value summaries, and Settings forms reflow at `320`, `360`, `480`, `620`, and `760+` widths. Technical paths use wrapping/tooltips and do not set the window width.
- Checkbox indicators rely on native Qt checked semantics so a visible checkmark, keyboard focus, and accessible checked state remain clear in Light, Dark, and System themes.

## 24. T-111C Logs and UI-V2 Final Audit

- Logs presents Latest Run Result, Events, Raw stdout/stderr, Command, and Files in that order. Raw output and Command are collapsed by default; raw event codes and output remain available without overwhelming normal operation.
- Latest Run Result exposes mode, terminal result, profile, prices, submit state, last error, stop reason, and elapsed/timestamp data when those fields are available in parsed events.
- Result states always include text (`EMPTY`, `RUNNING`, `SUCCESS`, `WARNING`, `FAILED`, `ABORTED`, or `SUBMITTED_NOT_VERIFIED`) plus a friendly bilingual description; state is never communicated by color alone.
- Event filters remain All, Safety, OCR, Profile, Execute, and Errors. Filter buttons are checkable, keyboard-accessible, and reflow at narrow widths.
- Raw stream severity is classified per line. Ordinary stdout uses normal text; informational, success, warning, and error lines use theme-aware semantic colors.
- File rows show filenames while full paths remain in tooltips and an internal full-path property used by existing open handlers. Open Latest Log, Copy Last Error, and Open Logs Folder are primary; less common operations remain in a keyboard-accessible More menu.
- The final responsive audit covers all five tabs at `300`, `320`, `360`, `480`, `620`, `760`, and `1000px`. Tables and raw technical content scroll internally without forcing MainWindow width.
- The obsolete hidden Diagnostics Monitor-Test button was removed. Run remains the single user-facing Monitor-Test entry point; its command and safety behavior are unchanged.

## 25. Theme and input usability

- UI colors are generated from shared PySide6 theme tokens rather than separate per-widget palettes. Tokens cover app background, surface, alternate/hover surface, borders, primary/secondary/muted text, accent, focus, input, disabled, selection, tooltip, and scrollbar colors.
- The Settings picker exposes two modes only: `soft_light` and `graphite_dark`. Legacy `system`, `light`, `dark`, and retired custom palette values map safely to the nearest supported mode; invalid values fall back to `soft_light`.
- Settings keeps the existing Appearance selector and adds a compact Theme Preview showing background, card, accent, success, warning, and danger swatches. Theme switching applies immediately and preserves the current tab, section state, form values, managed process state, and emergency hotkey.
- Semantic safety colors remain stable across palettes: success/validated uses green, warning uses amber, danger/error/Execute BUY/Emergency Stop uses red, running uses an explicit running color, and every status remains text-labelled rather than color-only.
- Logs, cards, tabs, inputs, checkboxes, tables, menus, tooltips, dialogs, scrollbars, badges, empty states, and focus states are covered by the shared QSS generator. Ordinary stdout remains normal text; info, success, warning, and error lines use the active theme's semantic tokens.
- The theme implementation is presentation-only. It does not change command building, execute preflight, arming, QProcess execution, OCR, profile matching, reset logic, click guards, submit gates, or workflow behavior.

## 26. T-112A Smart Execute Pipeline

- Execute Safety is placed directly after Quick Start. One explicit UI acknowledgement covers real BUY submission and the configured submit-fast risk, while the command still receives both static token literals and the backend still requires prompt-matched arming.
- Clicking Execute BUY/SELL starts Smart Execute: existing Normalize Window command, existing Inspect Geometry command, shared execute preflight, destructive confirmation, existing live visibility preparation, then the selected guarded execute CLI command.
- Row, reset start/end, success quantity, live visibility, and acknowledgement choices remain manual user inputs. Smart Execute does not edit or infer them.
- Smart Inspect updates the same profile/session state as manual Inspect, including validated/tolerance match data, so execute preflight no longer sees geometry as uninspected after a successful Smart Inspect.
- Workflow Steps show Smart Execute progress while the sequence runs. A missing acknowledgement still expands Execute Safety, marks the single checkbox, and blocks before Normalize starts.

Advanced field labels and help text come from shared metadata containing the unchanged CLI flag, bilingual label, unit, category, and operational effect. Numeric editors use a common wheel-safe component: wheel input changes a value only after explicit focus, while normal page scrolling over an unfocused editor propagates to the containing scroll area. Reset ratio ordering and equal reset start/end values receive an error border and block command preparation rather than being silently changed.
- The UI layer still uses QProcess argument lists only. It does not perform game clicks, OCR, capture, keyboard input, paste, or workflow logic directly.

## 27. T-112B Runtime Indicator

- The Run tab top row now reserves the left side for the keyboard-accessible Layout menu and the right side for a compact runtime indicator.
- The runtime indicator shows a text stage plus elapsed time for Smart Execute setup, live Execute BUY/SELL, Monitor-Test, stopping, terminal success/error/blocked/cancelled, and idle. Color supports the label but is never the only state signal.
- The elapsed timer is a Qt UI timer only. It starts when Smart Execute setup or Monitor-Test begins and stops when the UI-managed process or setup sequence finishes, fails, is cancelled, or is stopped.
- Execute BUY/SELL remains danger-red while idle, switches to amber while Smart Execute is preparing Normalize/Inspect/preflight/live handoff, and switches to green only after the selected execute subprocess starts. The green state means active execute is running and the button is locked against duplicates, not final success.
- Monitor-Test gets a blue running state while its subprocess is active. Its command remains non-submit and still omits submit tokens.

## 28. T-113 Packaged Desktop Runtime

- The portable Windows release uses a windowed `FC Auto Live BUY.exe` for the PySide6 UI and a console `FC Auto Live BUY CLI.exe` helper for managed subprocesses.
- Source mode continues to launch Python scripts. Frozen mode maps the same command argument lists to internal CLI dispatcher commands; workflow flags, arming, preflight, and submit policy are unchanged.
- The application root is the source repository in development and the executable folder when frozen. Portable configs, settings, assets, logs, diagnostics, and captures resolve relative to that root.
- The executable and taskbar use `assets/icons/icon_auto_full.ico`. The release does not require Python on the target machine.

## 29. Run Status Overview

- The Run status card keeps two familiar tabs: `Live` and `Environment`. Each uses a concise key/value table that reflows safely at narrow widths.
- `Live` translates common raw workflow events into friendly bilingual current-step text while retaining the raw event code in a tooltip. Errors, stop reasons, verification results, and prices remain directly visible.
- `Environment` presents a friendly profile name, validation state, exact/tolerance window match, measured/canonical geometry, OCR reader/threshold, Administrator state, and the emergency-stop hotkey.
- Number, time, and selection inputs ignore mouse-wheel changes, including when focused. Values change only through explicit typing or the visible step controls.

## 30. BUY Speed Presets and Responsive Reflow

- BUY/SELL Configuration exposes `Speed 1`, `Speed 2`, and `Speed 3` as compact presets backed by existing CLI timing flags only. BUY uses `500/200/100ms`, `250/150/50ms`, and `50/80/50ms`; SELL uses `500/200/150ms`, `250/150/150ms`, and `50/80/150ms` for after-open, after-cancel, and order-row OCR retry delay.
- Faster presets display a settling-time warning. Manual Advanced edits are represented as `Custom`, so the compact summary never claims a preset that no longer matches the effective command.
- The selected preset persists with normal non-secret UI settings. Legacy settings infer a preset from their existing timing values and preserve unmatched values as Custom.
- Shared responsive grids clear stale column constraints during each reflow. BUY setup, quick-window actions, environment actions, diagnostics, calibration, and log actions use one/two/three-column layouts appropriate to compact, comfortable, and wide widths.
- Speed selection does not change submit-fast flags, profile/OCR behavior, execute preflight, token/arming policy, or any backend safety gate.

## 31. T-114 Responsive Operations Polish

- Responsive decisions use the actual Run scroll-area viewport width. Main-window chrome, borders,
  and scrollbars are not treated as usable card width.
- At widths below `760px`, Run uses one workspace column and places Run Control before
  BUY/SELL Configuration. At `760px` and above, the existing two-column dashboard is retained.
- At the supported `300px` minimum, setup, run, process, and quick-window actions retain two
  columns where practical. Form labels and controls remain on the same row; they stack only below
  the supported minimum. At `520px` and above, Configuration uses two label/control pairs per row.
- The global application header is the authoritative location for Administrator, profile, and
  emergency-hotkey context. Run keeps its existing status bindings but does not repeat those chips.
- Below `460px`, all five main tabs use compact labels, equal-width expansion, and no scroll
  buttons. Wider layouts restore full labels and content-sized tabs.
- Below `360px`, the repeated Run page title is hidden so Layout and the text runtime indicator
  remain readable. Secondary explanatory copy is hidden below `520px`, while tool behavior and
  accessible names remain unchanged.
- Soft Light uses a neutral canvas, white operational surfaces, restrained borders, compact
  `32px` controls, and `36px` card headers. Blue, green, amber, and red remain reserved for
  action/running, success, warning, and destructive states.
- This ticket changes presentation only. BUY/SELL selection, command construction, Smart Execute,
  preflight, prompt-matched arming, static tokens, QProcess ownership, and all CLI safety gates are
  unchanged.

## 32. T-115 SELL Calibration Capture Actions

- Calibration presents four responsive actions: Capture Favorite Page, Capture BUY Modal, Capture
  SELL Modal, and Open Capture Folder.
- Favorite capture overlays player rows plus both `favorite.buy_open_button` and
  `favorite.sell_open_button`. SELL modal capture uses `sell.min_price`, `sell.price_input`,
  `sell.order_table`, `sell.order_table_first_row`, min-price click, confirm, and cancel targets.
- All capture actions continue to invoke `capture_fixed_profile_regions.py` with drawing, crops, and
  JSON output. They never call a live workflow, click the game, type, or submit.
- The Favorite/BUY Regions table and Show all technical regions checkbox are removed. Technical
  Details retains only current profile, OCR template, registry, and capture-safety information.
