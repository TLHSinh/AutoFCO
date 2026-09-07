docs/01_requirements.md

1. Product Overview

The project is a Windows desktop automation app for FC Online transfer market monitoring.

The app helps the user:

Track visible player price information.
Detect price reset changes.
Automatically execute configured buy or sell UI workflows.
Stop when success or another stop condition is reached.
Review logs and workflow history.
Configure profiles without editing source code.

The app does not search for players automatically.
The user manually prepares the favorite player list inside the game.
The user manually opens the FC Online transfer-market favorite-player page before starting a workflow.
The app does not open the game, navigate to TTCN, navigate to the favorite-player page, search for players, select season, select upgrade level, or prepare the favorite list.

2. Business Context

FC Online has a transfer market system called TTCN.

Each player card may have:

Player name.
Card season.
Upgrade level.
Minimum price.
Maximum price.
Buy order status.
Sell order status.
Number of pending orders.

Prices may update during specific reset windows.
The user wants the app to observe these reset windows and execute configured actions when a visible price change is detected.

3. User Preparation Flow

Before using the app, the user must manually:

Open FC Online.
Open TTCN.
Add target players to the favorite player list.
Select the correct card season.
Select the correct upgrade level.
Keep the favorite list visible.
Configure the app with the row position of the target player.

The favorite-player page is a manual start precondition. The app starts from that prepared page and only uses the configured favorite-list row position.

Example favorite list:

Row Player
1 Ronaldo BDO +8
2 Ronaldo BDO +9
3 Kaka ICON +8
4 Kaka ICON +9

If the app config has:

{
"position": 2
}

Then the app clicks row 2.
The app does not search for Ronaldo, Kaka, season, or upgrade level.
The app does not navigate to the favorite-player page for the user.

4. Main User Workflow

The intended user flow is:

User opens the app.
User selects or creates a profile.
User enters player row position.
User selects action type: BUY or SELL.
User enters quantity.
User enters reset window.
User selects speed mode.
User confirms safety settings.
User clicks Start.
App waits for the reset window.
App executes the configured workflow.
App stops when success or another stop condition occurs.
User reviews logs. 5. Functional Requirements
F-001: Profile Management

The app must support automation profiles.

Each profile stores:

Profile name.
Player row position.
Action type.
Quantity.
Reset start expression.
Reset end expression.
Retry interval.
Max retry.
Speed mode.
Stop when success flag.
Safety settings.
OCR settings.
Region settings.
F-002: Reset Expression Support

The app must support reset expressions:

L-00
L-15
L-30
L-40
L-55
C-00
C-15
C-20
C-25
C-30
Any minute from 00 to 59

Meaning:

L = odd hour.
C = even hour.
Number = minute.

Example 1:

Start: L-55
End: C-15

Generated reset windows:

01:55 → 02:15
03:55 → 04:15
05:55 → 06:15
...
23:55 → 00:15

Example 2:

Start: C-00
End: C-30

Generated reset windows:

00:00 → 00:30
02:00 → 02:30
04:00 → 04:30
...
22:00 → 22:30

Example 3:

Start: L-40
End: C-15

Generated reset windows:

13:40 → 14:15
15:40 → 16:15
17:40 → 18:15
...
F-003: Buy Workflow

The app must support BUY workflow.

Goal:

Detect when maximum price changes.
When maximum price changes, place a buy order at the new maximum price.
Verify that the buy order was registered successfully, then stop.

Required steps:

Start from the manually prepared favorite-player page.
Before reset, click configured player row.
Click Mua cầu thủ.
Read Giá tối đa.
Store it as LastMaxPrice.
Repeatedly reopen buy window.
Read CurrentMaxPrice.
Compare with LastMaxPrice.
If unchanged, cancel and retry.
If changed, select new maximum price.
Submit buy order.
Verify success using the buy order-table last row.
Success means price == CurrentMaxPrice and quantity < 5.
Stop workflow.
F-004: Sell Workflow

The app must support SELL workflow.

Goal:

Detect when minimum price changes.
When minimum price changes, place a sell order at the new minimum price.
Verify that the sell order was registered successfully, then stop.

Required steps:

Start from the manually prepared favorite-player page.
Before reset, click configured player row.
Click Bán cầu thủ.
Read Giá tối thiểu.
Store it as LastMinPrice.
Repeatedly reopen sell window.
Read CurrentMinPrice.
Compare with LastMinPrice.
If unchanged, cancel and retry.
If changed, select new minimum price.
Submit sell order.
Verify success using the sell order-table first row.
Success means price == CurrentMinPrice and quantity < 3.
Stop workflow.
F-005: OCR Price Reading

The app must read price values from configured screen regions.

Examples:

140,000B
114,000B
1.22B
168M
1,200,000,000 BP

The app must normalize these into integer values:

140000000000000
114000000000000
1220000000
168000000
1200000000

`B` is a billion multiplier and `M` is a million multiplier. Compact decimal values must be
normalized with exact decimal arithmetic. Legacy grouped `B` displays remain supported.

OCR result must include:

Raw text.
Normalized text.
Numeric value.
Confidence.
Region name.
Timestamp.
F-006: Computer Vision Detection

The app must use computer vision for:

Detecting buy window.
Detecting sell window.
Detecting cancel button.
Detecting success popup.
Detecting error popup.
Detecting price regions.
Detecting table regions.
Optional template matching for stable UI elements.

For future real actions, click coordinates must come from semantic region centers or calibrated safe click points by default. Template matching is supporting evidence that the expected UI/control is present; template centers are not the default click source.
F-007: Scheduler

The scheduler must:

Parse reset expressions.
Generate daily reset windows.
Detect whether current time is inside a reset window.
Detect next reset window.
Stop workflow when the active window ends.
Handle windows crossing midnight.
F-008: Logging

The app must display live logs and save structured logs.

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
F-009: Safety Control

The app must include:

Emergency stop hotkey.
Stop button.
Focus guard.
Region guard.
Max retry limit.
OCR failure limit.
Screenshot-on-error.
Confirmation before real automation mode.
Mock mode for testing.
F-010: UI Configuration

The UI must allow the user to configure:

Position.
Action type.
Quantity.
Reset start.
Reset end.
Speed mode.
Retry interval.
Max retry.
Safety options.
OCR options.
Regions through calibration.
F-011: Mock Mode

The app must support mock workflow execution using:

Mock screenshots.
Mock OCR outputs.
Mock action executor.
Mock scheduler clock.

Mock mode is required before real automation.

6. Non-Functional Requirements

The app must be:

Stable for long-running use.
CPU-efficient.
RAM-efficient.
Easy to maintain.
Modular.
Testable.
Configurable without code edits.
Extensible for future plugins.
Packaged for Windows.
Friendly for debugging. 7. Performance Requirements

Inside reset window:

Capture only required regions.
Avoid full-screen capture unless debugging.
Avoid unnecessary OCR calls.
Use adaptive delay based on speed mode.
Keep UI responsive.
Workflow loop must not block the PySide UI thread.

Outside reset window:

Use low-frequency monitoring.
Do not perform unnecessary OCR. 8. Reliability Requirements

The app must handle:

Game lag.
OCR mistakes.
UI mismatch.
Missing button.
Popup not found.
Price parse failure.
Scheduler crossing midnight.
User stop at any time.
Emergency stop at any time.
App crash recovery through logs. 9. Out of Scope

The app must not implement:

Automatic player search.
Automatic navigation to the favorite-player page.
Account login automation.
Multi-account operation.
Game memory reading.
Packet analysis.
Anti-cheat bypass.
Game file editing.
Commercial bot operation.
Market manipulation tools.
