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
