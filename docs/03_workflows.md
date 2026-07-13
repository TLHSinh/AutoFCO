docs/03_workflows.md

1. Workflow Philosophy

All automation workflows must be explicit, safe, observable, and testable.

A workflow must never be a random sequence of clicks.

Each workflow must:

Start from a user-selected profile.
Use configured screen regions.
Use configured reset window.
Use explicit workflow states.
Use OCR and computer vision to confirm UI state.
Use ActionExecutor for mouse and keyboard operations.
Use SafetyController before executing actions.
Log every important step.
Stop safely when any stop condition occurs. 2. Common Concepts
2.1 Player Position

The user manually prepares the favorite player list inside FC Online.

The app does not search for players.
The app does not open FC Online, navigate to TTCN, navigate to the favorite-player page, select season, select upgrade level, or prepare the favorite list.
The favorite-player page is a manual start precondition: the user must already have the favorite-player page visible before clicking Start in the app.

The app only clicks the configured row position.

Example:

position = 2

Meaning:

The app clicks the second row in the favorite player list.

2.2 Action Type

Supported action types:

BUY
SELL
2.3 Reset Window

A reset window has:

Start expression.
End expression.

Example:

L-40 → C-15

Meaning:

The workflow should be active inside generated windows such as:

13:40 → 14:15
15:40 → 16:15
17:40 → 18:15
2.4 Price Snapshot

A price snapshot includes:

Raw OCR text.
Normalized numeric price.
Region name.
OCR confidence.
Timestamp.
Screenshot reference if available.

2.5 Region-First Action Principle

Region/config is the source of truth for approximate action locations.
Future real clicks should use semantic region centers or calibrated safe click points by default.
Template matching confirms that the expected UI state or control is present when useful.
Template centers must not be the default click source.
OCR reads price and order-table data.
The workflow must not rely on perfect template/region size matching and must not use global full-screen matching as the default solution.

Official semantic region implications:

- Select configured favorite row: `R02` / `R03` row semantics and derived calibrated row positions.
- Open BUY: `R04`.
- Open SELL: `R05`.
- BUY Max Price OCR: `B02`.
- BUY price input: `B03`.
- BUY confirm: `B05`.
- BUY cancel: `B06`.
- BUY order-table last-row verification: `B08`.
- SELL Min Price OCR: `S02`.
- SELL price input: `S03`.
- SELL confirm: `S05`.
- SELL cancel: `S06`.
- SELL order-table first-row verification: `S08`.

3. Common Workflow States

All workflows should use these states when possible:

IDLE
WAITING_FOR_RESET_WINDOW
PREPARE_TARGET_PLAYER
OPEN_ACTION_WINDOW
READ_BASE_PRICE
MONITOR_PRICE
PRICE_NOT_CHANGED
PRICE_CHANGED
SUBMIT_ORDER
VERIFY_SUCCESS
SUCCESS
FAILED
STOPPED 4. Common Workflow Context

Workflow context should include:

workflow_run_id
profile_id
profile_name
position
action_type
quantity
reset_window
active_window_start
active_window_end
retry_interval_ms
max_retry
retry_count
last_price
current_price
target_price
stop_when_success
speed_mode
stop_reason
last_error 5. Common Workflow Loop

General loop:

1. Load profile.
2. Validate config.
3. Wait for reset window.
4. Prepare target player.
5. Read base price.
6. Monitor current price.
7. Compare current price with base price.
8. If unchanged, retry.
9. If changed, submit order.
10. Verify success.
11. Stop when success or another stop condition occurs.
6. Buy Workflow

6.1 Goal

Detect when the maximum price changes.

When a new maximum price is detected, immediately place a buy order at the new maximum price.
Then verify the order was registered successfully and stop the workflow.

6.2 User Preparation

Before starting the workflow, the user must manually:

Open FC Online.
Open TTCN.
Add the target player to favorite list.
Select the correct season.
Select the correct upgrade level.
Keep the favorite player list visible.

The app does not search for the player.
The app does not navigate to TTCN or the favorite-player page.
The app does not select season or upgrade level.
The user should start the app workflow around 1 minute before the configured reset window with the favorite-player page already prepared.

The app only uses the configured row position.

6.3 Buy Workflow Input

Example config:

{
"position": 2,
"action": "BUY",
"quantity": 1,
"reset_window": {
"start": "L-40",
"end": "C-15"
},
"retry_interval_ms": 100,
"max_retry": 10000,
"stop_when_success": true
}
6.4 Waiting Stage

When the configured reset window is about to start, preferably 1 minute before the reset window:

Click the configured player row.
Click Mua cầu thủ.
Open the buy window.
Read the Giá tối đa region.
Store this value as LastMaxPrice.
Keep the workflow ready for reset monitoring.

Example:

LastMaxPrice = 140000
6.5 Monitoring Loop

While the workflow is active:

Ensure the buy window is open.
Read the current maximum price.
Store it as CurrentMaxPrice.
Compare CurrentMaxPrice with LastMaxPrice.
6.6 Case: Price Has Not Reset

Condition:

CurrentMaxPrice == LastMaxPrice

Meaning:

The reset has not occurred yet.

Required actions:

Click Hủy.
Delay based on configured speed mode.
Click Mua cầu thủ again.
Read maximum price again.
Continue loop.
6.7 Case: Price Has Reset

Condition:

CurrentMaxPrice != LastMaxPrice

Meaning:

The reset has occurred.

Required immediate actions:

Click/select the new maximum price.
Verify PriceInput == CurrentMaxPrice.
If the price input is not filled, input manually through the configured price input strategy later.
Click Mua cầu thủ.
Move to success verification.
6.8 Buy Success Verification

After submitting a buy order:

Open or reopen the buy window if needed.
Read the pending order table.
Read the last row.
Read the price column.
Read the quantity column.
If the last row price matches CurrentMaxPrice and quantity is less than 5, consider the buy order successful.
Formal BUY success rule: price == CurrentMaxPrice and quantity < 5.
The calibrated fixed-coordinate contract uses `favorite.player_rows_area`, `favorite.buy_open_button`, `buy.max_price`, `buy.price_input`, `buy.confirm_button`, `buy.cancel_button`, and `buy.order_table_last_row`. T-102G validates the corrected metadata. Dynamic table scanning remains disabled because the direct last-row crop is the current source of truth; no click or workflow is executed.
T-102F interprets these calibrated coordinates as physical `1920x1080` game-client pixels. A logical `1280x720` geometry report at 150% Windows scale is diagnostic input only and must pass DPI-scale plus physical-capture compatibility checks before these crops are used. T-102G reads the direct BUY row as `price quantity`, compares normalized base prices, and previews `quantity < 5`; this remains diagnostic and does not enable workflow execution. T-102H may use parser-scored OCR candidates and split-row fallback for the same calibrated row, but this remains read-only diagnostic evidence and must not trigger submission or clicking.
Optionally read the success popup.

Success popup example:

Đã đăng ký mua thành công

If success:

Log reset time.
Log new reset price.
Log placed buy price.
Stop workflow.
Set stop reason to BUY_SUCCESS.
Log success.
Save workflow result.
6.9 Buy Failure Handling

If success cannot be verified:

Log verification failure.
Capture screenshot.
Retry only if retry count is below limit and reset window is still active.
Otherwise stop as failed.

6.10 Controlled Live BUY Execution (T-104A)

The first real-action workflow is BUY-only and starts from the manually prepared favorite page. It uses `configs/fixed_profiles/fc_online_1920x1080_physical.fixed.json`; workflow source contains semantic target IDs but no screen-coordinate constants. Immediately before every click, the app re-finds exactly one FC Online window, confirms the armed HWND, visibility, non-minimized state, foreground focus, physical client geometry, current client origin, target readiness, target/client bounds, and all ActionExecutor safety decisions.

The explicit state sequence covers waiting/arming/window verification, player selection, initial BUY open and baseline read, initial cancel, reset monitoring, current max-price reads, no-reset cancel/reopen, reset detection, max-price selection, price-input verification, one submission attempt, favorite-page return, order-row verification, and terminal success/failure/stop states.

Monitoring uses a two-tier OCR policy. The fast path uses one target-specific PSM 7 read with `none` preprocessing for `buy.max_price` and `buy.price_input`, and `scale_2x` for `buy.order_table_last_row`. Parser-scored robust preprocessing/config candidates run only after fast failure. The final direct-row retry may use the calibrated split-row fallback. B-suffix and full-numeric prices compare by normalized base value.

The game must auto-fill `buy.price_input` after `buy.max_price_click`. The workflow never types a price. Empty, malformed, zero, or mismatched input aborts before confirmation. The input is read again immediately before submission.

Non-submit real clicks require `--enable-real-actions` and exact interactive arming. `buy.confirm_button` additionally requires `--allow-submit-buy`, token `CONFIRM_SINGLE_BUY`, and exact console text `ARM SINGLE BUY`. Submission intent is persisted before the click. The hard guard permits at most one confirmation request per run and is not configurable. Any exception after intent or confirmation enters a post-submit/verification-only terminal path and cannot submit again.

After interactive arming and the configured start window, the workflow enters `WAITING_FOR_GAME_FOREGROUND`. The user must manually switch to FC Online. The app polls only the already armed FC Online HWND until it is foreground, visible, not minimized, identity-matched, geometry-valid, and stable for the configured duration. It does not raise/focus the window, simulate Alt+Tab, click, type, or weaken FocusGuard. Timeout, HWND change, hidden/minimized state, or geometry drift aborts before any click.

Success requires the direct last row price to equal `CurrentMaxPrice` and quantity to be strictly below `success_quantity_less_than` (default `5`). A valid mismatch is `VERIFICATION_FAILED`; unreadable or unestablished post-submit state is `SUBMITTED_NOT_VERIFIED`. Neither result can return to submission.

The click smoke test is narrower: select the configured row, open BUY, read `buy.max_price`, cancel, and stop. It never clicks `buy.max_price_click` or `buy.confirm_button`.

T-104A.2 adds `monitor-test` for real non-submit BUY monitoring rehearsal. After the same interactive arming and manual foreground handoff, it selects the configured favorite row, waits the conservative row-settle delay, opens BUY, captures `LastMaxPrice`, cancels, and repeatedly reopens BUY to read `CurrentMaxPrice` from a fresh frame. Equal normalized base values emit `NO_RESET`, cancel, and loop. A changed value emits `RESET_DETECTED`, writes the price-read journal summary, and stops before selecting the reset price or confirming an order. Monitor-test rejects submit flags, keeps `submit_permission=false`, and leaves `submission_attempted=false` with `confirmation_click_count=0`.

The max-price read journal records `BASELINE` separately from numbered `CURRENT_MAX_PRICE` reads. Numbered reads increase only after a successful parsed current max price; failed OCR attempts are structured diagnostics and appear in the human journal only when explicitly requested. The reusable journal is intended for later execute-mode auditing without changing the single-submit guard.

7. Sell Workflow
7.1 Goal

Detect when the minimum price changes.

When a new minimum price is detected, immediately place a sell order at the new minimum price.

7.2 User Preparation

Before starting the workflow, the user must manually:

Open FC Online.
Open TTCN.
Add the target player to favorite list.
Select the correct season.
Select the correct upgrade level.
Keep the favorite player list visible.

The app does not search for the player.
The app does not navigate to TTCN or the favorite-player page.
The app does not select season or upgrade level.
The user should start the app workflow around 1 minute before the configured reset window with the favorite-player page already prepared.

The app only uses the configured row position.

7.3 Sell Workflow Input

Example config:

{
"position": 2,
"action": "SELL",
"quantity": 1,
"reset_window": {
"start": "L-40",
"end": "C-15"
},
"retry_interval_ms": 100,
"max_retry": 10000,
"stop_when_success": true
}
7.4 Waiting Stage

When the configured reset window is about to start, preferably 1 minute before the reset window:

Click the configured player row.
Click Bán cầu thủ or Bán.
Open the sell window.
Read the Giá tối thiểu region.
Store this value as LastMinPrice.
Keep the workflow ready for reset monitoring.

Example:

LastMinPrice = 114000
7.5 Monitoring Loop

While the workflow is active:

Ensure the sell window is open.
Read the current minimum price.
Store it as CurrentMinPrice.
Compare CurrentMinPrice with LastMinPrice.
7.6 Case: Price Has Not Reset

Condition:

CurrentMinPrice == LastMinPrice

Meaning:

The reset has not occurred yet.

Required actions:

Click Hủy.
Delay based on configured speed mode.
Click Bán cầu thủ or Bán again.
Read minimum price again.
Continue loop.
7.7 Case: Price Has Reset

Condition:

CurrentMinPrice != LastMinPrice

Meaning:

The reset has occurred.

Required immediate actions:

Click/select the new minimum price.
Verify PriceInput == CurrentMinPrice.
If the price input is not filled, input manually through the configured price input strategy later.
Click Bán.
Move to success verification.
7.8 Sell Success Verification

After submitting a sell order:

Open or reopen the sell window if needed.
Read the pending order table.
Read the first row.
Read the price column.
Read the quantity column.
If the first row price matches CurrentMinPrice and quantity is less than 3, consider the sell order successful.
Formal SELL success rule: price == CurrentMinPrice and quantity < 3.
The calibrated fixed-coordinate contract uses `favorite.player_rows_area`, `favorite.sell_open_button`, `sell.min_price`, `sell.price_input`, `sell.confirm_button`, `sell.cancel_button`, and `sell.order_table_first_row`. T-102G corrects `sell.price_input_focus` to `y=640`; all listed metadata now validates. Dynamic table scanning remains disabled because the direct first-row crop is the current source of truth.
T-102F interprets these calibrated coordinates as physical `1920x1080` game-client pixels. T-102G reads the direct SELL row as `quantity price`, compares normalized base prices, and previews `quantity < 3`. DPI validation and success previews remain read-only prerequisites and do not enable workflow execution. T-102H may use parser-scored OCR candidates and split-row fallback for the same calibrated row, but this remains read-only diagnostic evidence and must not trigger submission or clicking.
Optionally read the success popup.

Success popup example:

Đã đăng ký bán thành công

If success:

Log reset time.
Log new reset price.
Log placed sell price.
Stop workflow.
Set stop reason to SELL_SUCCESS.
Log success.
Save workflow result.
7.9 Sell Failure Handling

If success cannot be verified:

Log verification failure.
Capture screenshot.
Retry only if retry count is below limit and reset window is still active.
Otherwise stop as failed. 8. Stop Conditions

The app must support these stop conditions.

8.1 Buy Success

Buy order is registered successfully.

Verification:

Open buy window.
Read last row of pending order table.
If last row price matches new reset price and quantity is less than 5, success.
8.2 Sell Success

Sell order is registered successfully.

Verification:

Open sell window.
Read first row of pending order table.
If first row price matches new reset price and quantity is less than 3, success.
8.3 Reset Window Ended

Example:

13:40 → 14:15

At 14:16, workflow must stop automatically.

8.4 User Pressed Stop

The user presses Stop in the UI.

8.5 Emergency Stop

The user presses the emergency hotkey.

8.6 Max Retry Exceeded

Example:

max_retry = 500

If retry count exceeds 500, stop.

8.7 OCR Failure

If OCR fails repeatedly beyond configured threshold, stop safely.

8.8 UI State Unknown

If required button, popup, table, or price region cannot be detected, stop safely.

8.9 Critical Error

If a critical exception occurs, stop safely and save screenshot-on-error.

9. Speed Modes

Supported speed modes:

SLOW
NORMAL
FAST
SUPER_FAST

Each mode maps to retry delay and capture frequency.

Example:

SLOW = safer, longer delay
NORMAL = balanced
FAST = shorter delay
SUPER_FAST = shortest allowed delay

Even in SUPER_FAST mode, the app must still respect:

Emergency stop.
Safety controller.
Retry limit.
UI state detection.
OCR confidence threshold. 10. Required Workflow Events

The workflow should emit these events:

WorkflowStarted
WorkflowWaitingForWindow
ResetWindowEntered
PlayerRowClicked
BuyWindowOpened
SellWindowOpened
BasePriceRead
CurrentPriceRead
PriceUnchanged
PriceChanged
OrderSubmitted
SuccessVerificationStarted
SuccessVerified
StopRequested
WorkflowStopped
WorkflowFailed 11. Required Workflow Logs

Each workflow must log:

Start time.
Profile name.
Action type.
Player position.
Quantity.
Reset window.
Active window start and end.
Last price.
Current price.
Price changed status.
Retry count.
Submit action.
Verification result.
Stop reason.
Error screenshot path, if any. 12. Mock Workflow Requirement

Before real automation, both BUY and SELL workflows must be implemented and tested using mock services.

Mock tests must verify:

Base price reading.
Price unchanged loop.
Price changed detection.
Submit order action.
Success verification.
Stop by success.
Stop by reset window end.
Stop by max retry.
Stop by user stop.
Stop by OCR failure.
