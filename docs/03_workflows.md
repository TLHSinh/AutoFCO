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

6.9 UI Runtime Presentation

The PySide6 UI may show a presentation-only elapsed timer and current stage for Smart Execute setup, Monitor-Test, and Execute BUY/SELL. These indicators do not influence workflow decisions. The selected CLI workflow, submit gates, arming prompt, foreground/focus/profile guards, OCR confidence checks, reset-ratio validation, click permission, and single-submit invariant remain authoritative.
The calibrated fixed-coordinate contract uses `favorite.player_rows_area`, `favorite.buy_open_button`, `buy.max_price`, `buy.price_input`, `buy.confirm_button`, `buy.cancel_button`, and `buy.order_table_last_row`. T-102G validates the corrected metadata. Dynamic table scanning remains disabled because the direct last-row crop is the current source of truth; no click or workflow is executed.
T-102F interprets these calibrated coordinates as physical `1920x1080` game-client pixels. A logical `1280x720` geometry report at 150% Windows scale is diagnostic input only and must pass DPI-scale plus physical-capture compatibility checks before these crops are used. T-102G reads the direct BUY row as `price quantity`, compares normalized base prices, and previews `quantity < 5`; this remains diagnostic and does not enable workflow execution. T-102H may use parser-scored OCR candidates and split-row fallback for the same calibrated row, but this remains read-only diagnostic evidence and must not trigger submission or clicking.
T-105A adds an offline digit-template recognizer for the fixed-profile `buy.max_price` crop only. It reads full crop PNGs from disk, segments dark foreground glyphs by column projection, and matches calibrated glyph templates. Following the 2026 currency-display refresh, the recognizer preserves legacy grouped `B` values and also accepts compact decimal `B` values such as `1.22B` plus integer `M` values such as `168M`. `B` uses the exact `1,000,000,000` multiplier and `M` uses `1,000,000`; decimal arithmetic never uses binary floats. Calibrated `M` and `dot` glyphs are optional per template library so older profile libraries remain loadable and fail closed on unsupported refreshed-format reads. This recognizer does not capture the screen, use Tesseract/PaddleOCR, click, type, select prices, or change live BUY workflow behavior.

T-105B adds live digit-template shadow mode for `buy.max_price` in `monitor-test`, `reset-price-test`, and `execute`. The workflow loads the template library once at startup, runs the recognizer on each successful live max-price crop, logs agreement/conflict/no-read/error diagnostics, and keeps the existing OCR engine as the only decision source. Shadow output never changes `NO_RESET`, `RESET_DETECTED`, reset-price selection, cancel, submit, or confirmation behavior.

T-105C.1 allows `--max-price-ocr-source digit-template` in non-submit `monitor-test` and `reset-price-test`; T-106A extends it to fully gated `execute`. When selected, `BUY_WINDOW_READY`, `BASELINE`, `CURRENT_PRICE`, `NO_RESET`, and `RESET_DETECTED` are based on digit-template OCR for `buy.max_price`; source OCR is ignored for that target and is not used as fallback. A digit-template no-read or low-confidence result retries through the existing fresh-frame policy and then fails closed without selecting a price or confirming.

T-105D.1 adds reset-window monitoring to `monitor-test`, `reset-price-test`, and guarded `execute`. `--reset-window-start HH:MM:SS --reset-window-end HH:MM:SS` waits before the first player-row click when the run starts early, starts immediately when already inside the window, stops safely before clicking if the same-day window has expired, and supports cross-midnight windows. `HH:MM` remains accepted and is normalized to `HH:MM:00`. When reset-window mode is active, `max_iterations=0` and `max_monitor_seconds=0` mean unlimited; positive values remain optional safety caps, and the SafetyController still receives a positive retry ceiling. The new `--favorite-page-ready-policy delay-only` mode skips the slower post-cancel favorite-page verifier, sleeps for `after_cancel_click_ms`, emits `FAVORITE_PAGE_READINESS_SKIPPED`, and reopens BUY on the next guarded iteration. Every reopen still checks the armed foreground window and requires a fresh `buy.max_price` read before comparing. `monitor-test` still never clicks `buy.max_price_click` or `buy.confirm_button`; `reset-price-test` keeps its existing single max-price selection and no-submit behavior.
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

The explicit state sequence covers waiting/arming/window verification, player selection, initial BUY open and baseline read, initial cancel, reset monitoring, current max-price reads, no-reset cancel/reopen, reset detection, reset candidate validation, max-price selection, one submission attempt, post-submit BUY reopen, direct order-row verification, and terminal success/failure/stop states.

Monitoring uses a two-tier OCR policy. The fast path uses one target-specific PSM 7 read with `none` preprocessing for `buy.max_price` and `buy.price_input`, and `scale_2x` for `buy.order_table_last_row`. Parser-scored robust preprocessing/config candidates run only after fast failure. The final direct-row retry may use the calibrated split-row fallback. Legacy grouped `B`, compact decimal `B`, compact `M`, and full-numeric prices compare by normalized base value. The direct order-row parser and its Tesseract whitelist accept the same compact `M/B` notation so post-submit comparison uses the same unit semantics as reset detection.

The game must auto-fill `buy.price_input` after `buy.max_price_click`. The workflow never types a price. Empty, malformed, zero, or mismatched input aborts before confirmation. The input is read again immediately before submission.

Non-submit real clicks require `--enable-real-actions` and exact interactive arming. Execute additionally requires `--allow-submit-buy`, token `CONFIRM_SINGLE_BUY`, trusted max-price-click token `TRUST_BUY_MAX_PRICE_CLICK`, explicit reset-ratio bounds, and exact console text `ARM SINGLE BUY`. After a valid `RESET_DETECTED`, execute clicks `buy.max_price_click` exactly once, skips `buy.price_input` OCR/verification, persists submission intent, clicks `buy.confirm_button` exactly once, and never retries confirmation. Any exception after intent or confirmation enters a post-submit/verification-only terminal path and cannot submit again.

After interactive arming and the configured start window, the workflow enters `WAITING_FOR_GAME_FOREGROUND`. The user must manually switch to FC Online. The app polls only the already armed FC Online HWND until it is foreground, visible, not minimized, identity-matched, geometry-valid, and stable for the configured duration. It does not raise/focus the window, simulate Alt+Tab, click, type, or weaken FocusGuard. Timeout, HWND change, hidden/minimized state, or geometry drift aborts before any click.

Success requires the direct last row price to equal `CurrentMaxPrice` and quantity to be strictly below `success_quantity_less_than` (default `5`). A valid mismatch is `VERIFICATION_FAILED`; unreadable or unestablished post-submit state is `SUBMITTED_NOT_VERIFIED`. Neither result can return to submission.

The click smoke test is narrower: select the configured row, open BUY, read `buy.max_price`, cancel, and stop. It never clicks `buy.max_price_click` or `buy.confirm_button`.

T-104A.2 adds `monitor-test` for real non-submit BUY monitoring rehearsal. After the same interactive arming and manual foreground handoff, it selects the configured favorite row, waits the conservative row-settle delay, opens BUY, captures `LastMaxPrice`, cancels, and repeatedly reopens BUY to read `CurrentMaxPrice` from a fresh frame. Equal normalized base values emit `NO_RESET`, cancel, and loop. A changed value emits `RESET_DETECTED`, writes the price-read journal summary, and stops before selecting the reset price or confirming an order. Monitor-test rejects submit flags, keeps `submit_permission=false`, and leaves `submission_attempted=false` with `confirmation_click_count=0`.

The max-price read journal records `BASELINE` separately from numbered `CURRENT_MAX_PRICE` reads. Numbered reads increase only after a successful parsed current max price; failed OCR attempts are structured diagnostics and appear in the human journal only when explicitly requested. The reusable journal is intended for later execute-mode auditing without changing the single-submit guard.

T-104A.3.1 updates `reset-price-test`, another non-submit mode. It reuses monitor-test until `RESET_DETECTED`, leaves the BUY modal open, records reset metadata, then permits exactly one guarded `buy.max_price_click`. After the click it waits `after_max_price_click_ms` and stops successfully before any `buy.price_input` OCR or BUY confirmation. It never types, never retries the max-price click, never clicks `buy.confirm_button`, rejects submit flags, and leaves `submission_attempted=false` with `confirmation_click_count=0`.

T-106A completes the guarded single BUY execute path. Execute may use digit-template OCR as the decision source for `buy.max_price`, rejects reset candidates outside configured ratio bounds, keeps the BUY modal open on a valid reset, clicks `buy.max_price_click` once, skips price-input verification, clicks `buy.confirm_button` once, reopens BUY, and verifies only the calibrated direct `buy.order_table_last_row` region. `SUCCESS` requires order-row price equal to `CurrentMaxPrice` and quantity less than `success_quantity_less_than`; readable mismatches end as `VERIFICATION_FAILED`, unreadable post-submit state ends as `SUBMITTED_NOT_VERIFIED`, and any pre-confirm failure ends before confirmation.

T-106D hardens the execute monitoring loop against FC Online UI lag. The workflow tracks `buy_modal_proven_open` and sets it only after `BUY_WINDOW_READY` plus `MAX_PRICE_DECISION_READ_ACCEPTED`; low-confidence reads and `BUY_WINDOW_OPEN_TIMEOUT` are not proof. Pre-submit timeouts suppress `buy.cancel_button` and either abort by default or, with `--timeout-recovery-policy favorite-row-reload`, run a safe row reload by clicking the configured anchor row then the target favorite row. Rejected reset candidates can optionally use the same row-reload recovery after safely closing a proven-open BUY modal. Adaptive pacing can alternate fast and slow monitoring iterations without changing foreground guard timing, reset-window timing, fixed coordinates, reset ratio validation, or submit gates. The price-read journal keeps existing `BASELINE` and numbered `READ` lines unchanged and appends timing lines from accepted reset detection through max-price click, confirmation, order-row parse, and final verification.

T-106E.1 adds an opt-in execute submit-fast path for measuring and reducing the delay between `buy.max_price_click` and `buy.confirm_button`. When `--submit-fast-path` is enabled, the workflow can use a dedicated `submit_fast_after_max_price_click_ms` delay, optionally force that submit delay to base timing during adaptive slow iterations, precompute static submit gates before monitoring, and defer noncritical flushes until after `BUY_CONFIRM_CLICKED`. The path remains execute-only and still runs dynamic foreground/window/profile checks, `buy_modal_proven_open`, reset-candidate validation, `confirm_button_ready()`, semantic `resolve_click("buy.confirm_button")`, `_click()`, ClickPermission, FocusGuard, RegionGuard, SafetyPolicy, and the single-submit guard immediately before confirmation. It does not add price-input OCR, keyboard entry, paste, confirm retry, second max-price click, SELL behavior, coordinate changes, or any process/network/anti-cheat behavior.

T-106E.2-SKIP keeps that default unchanged and adds a separate execute-only opt-in: `--submit-fast-skip-confirm-button-ready`. When supplied with `--submit-fast-path`, the workflow skips only `confirm_button_ready()` and emits `SUBMIT_FAST_CONFIRM_BUTTON_READY_SKIPPED`; it still verifies the armed foreground window, resolves `buy.confirm_button`, records `SUBMISSION_INTENT_RECORDED` before confirm, and clicks through the same guarded semantic `_click()` path. Using this skip with a submit-fast wait below 50 ms requires `--allow-submit-fast-readiness-skip-under-50ms`.

T-108A refreshes the fixed physical profile after an FC Online UI layout change. Workflow code remains semantic and unchanged; it resolves the updated profile targets at runtime. Dynamic table scanning stays disabled, BUY submit gates stay unchanged, and post-submit BUY verification still uses the calibrated direct `buy.order_table_last_row` crop.

T-109A adds multi-geometry fixed-profile selection. The workflow may accept `--fixed-profile auto` and uses `configs/fixed_profiles/profile_registry.json` to select a prebuilt fixed profile from the current FC Online physical client size. Exact matches are preferred. If exact matching fails, T-109D allows one unique registered canonical profile within `profile_size_tolerance_px` (default and hard cap: `6`) to account for Windows/DPI client-size measurement variance such as `1600x901` for the canonical `1600x900` profile. The tolerance selects only the canonical profile; live workflows still load the canonical file and never scale or modify click/crop coordinates at runtime. Execute rejects unvalidated profiles, including submit-fast readiness-skip runs; monitor-test can use an unvalidated profile only with `--allow-unvalidated-profile-diagnostic`, and submission remains impossible in that mode.

T-109B removes the downstream live BUY/OCR assumption that every fixed profile must be `1920x1080`. The selected profile context now carries the registry-approved physical client size into fixed-coordinate OCR and submit prechecks. This permits the registry-selected `1600x900` laptop profile to run monitor-test diagnostics after explicit unvalidated-profile approval, while execute remains blocked until the profile registry marks that geometry validated.

T-109C adds registry-selected digit-template confidence thresholds. The laptop `1600x900` profile applies `buy.max_price=0.50`, while the refreshed external `1920x1080` library applies `buy.max_price=0.65` after its compact `B`, integer `M`, and decimal-point validation set passed with no false accepts or no-reads. The workflow emits `DIGIT_TEMPLATE_CONFIDENCE_THRESHOLD_SELECTED` with the target, profile, client size, threshold, and source. `--digit-template-min-confidence-override TARGET=VALUE` is diagnostic-only for monitor-test unless execute is using a validated profile and the override exactly matches the registry value.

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

### 7.8.1 Favorite SELL modal implementation

The current Favorite SELL implementation is `scripts/run_live_sell_workflow.py` plus `LiveSellWorkflow`. It follows the production BUY structure but owns separate states, counters, tokens, and arming phrases. It starts from a manually prepared Favorite page, arms one FC Online HWND, verifies physical profile geometry and focus before every semantic click, selects `favorite.player_row_N`, opens `favorite.sell_open_button`, and proves the modal open only after a positive digit-template read from `sell.min_price`.

Live SELL price decisions use the selected profile's dedicated `sell.min_price` glyph library. The character contract remains shared with BUY, but runtime template lookup and validation labels are target-specific; source OCR is not a fallback. A changed min price must pass explicit `CurrentMinPrice / LastMinPrice` ratio bounds. Monitor-test stops before selection/submit. Reset-price-test permits exactly one `sell.min_price_click` and cannot confirm. Execute requires independent `--allow-submit-sell`, `CONFIRM_SINGLE_SELL`, `TRUST_SELL_MIN_PRICE_CLICK`, exact `ARM SINGLE SELL`, a proven-open modal, one min-price click, zero prior confirms, intent-before-confirm, and the existing guarded `_click("sell.confirm_button")` path. There is no confirm retry or second min-price click.

Offline benchmark and single-image tools retain explicit target alias options for compatibility, but the current SELL datasets run directly with `target_id=template_target_id=labels_target_id=sell.min_price`. Passing the dedicated SELL crop benchmark validates the supplied images and character recognition only; live SELL modal geometry and the registry `favorite_sell` capability remain subject to separate capture and monitor validation.

After one confirm, all behavior is verification-only: wait for Favorite readiness, reopen SELL, and read the direct calibrated `sell.order_table_first_row`. Dynamic row scanning is disabled and List Order is outside this workflow. `sell.price_input` OCR and keyboard/paste input are not used. Success requires direct-row price equal to `CurrentMinPrice` and quantity less than 3.

Favorite SELL writes three complementary observability outputs without changing workflow decisions. `--log-file` retains structured events; `--price-read-log-file` writes concise `BASELINE`, numbered `READ`, optional failed OCR, min-price selection, timing, and final `SUMMARY` records; `--output-json` includes the same summary plus reset-window, timeout-recovery, adaptive-pacing, submit timing, and submit-fast timing metadata. `--price-read-console` prints accepted baseline/current reads, while `--include-failed-price-reads` controls only whether failed attempts are copied into the readable journal. SELL submit-fast instrumentation uses `--submit-fast-after-min-price-click-ms` and records min-price-click-to-confirm latency. Deferred noncritical journal/logger flushes resume immediately after `SELL_CONFIRM_CLICKED`; all static and dynamic submission gates remain unchanged.

Registry entries carry independent `workflow_capabilities`. The external `1920x1080` profile is `favorite_sell=validated` after its dedicated 76-image benchmark and three reviewed exact-geometry monitor runs; the laptop `1600x900` profile remains `favorite_sell=unvalidated`. An unvalidated SELL profile is allowed only in monitor-test with `--allow-unvalidated-profile-diagnostic`; execute and reset-price-test fail before click. The PySide6 Run tab exposes a BUY/SELL selector and delegates SELL to the same guarded CLI through `QProcess`; changing workflow invalidates the previous UI inspection state so capability and OCR threshold must be resolved again.

The UI command builder keeps workflow authority separate. SELL Monitor-Test omits all submit gates and uses `ARM SELL MONITOR TEST`. SELL Execute injects only `CONFIRM_SINGLE_SELL` and `TRUST_SELL_MIN_PRICE_CLICK`, waits for `ARM SINGLE SELL`, emits SELL-specific event/price/result paths, and uses the reviewed SELL timing defaults. The UI does not import or execute mouse, OCR, capture, or workflow logic directly.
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

## 13. T-110 Live BUY UI Delegation

The PySide6 UI is a controller for the existing BUY CLI, not a second workflow implementation. It builds `list[str]` commands and starts them with `QProcess`, `sys.executable`, the project root as working directory, and `PYTHONPATH=<project>/src`. It never uses a shell and never imports low-level mouse, keyboard, capture, OCR, or vision services.

Monitor-test commands include real non-submit click enablement but omit `--allow-submit-buy`, both submit tokens, and all submit-fast flags. The UI shows a per-run monitor warning and, after user confirmation, sends `ARM BUY MONITOR TEST` only when the runner sees the matching CLI stdin prompt. Execute commands include all existing CLI gates and require a validated profile from the latest UI geometry inspection plus both explicit UI acknowledgements. The UI command builder injects the static policy tokens `CONFIRM_SINGLE_BUY` and `TRUST_BUY_MAX_PRICE_CLICK`; the user no longer types token values in normal UI operation. Execute also shows a preflight checklist and a destructive per-run confirmation before the runner is allowed to send `ARM SINGLE BUY` to the matching CLI prompt. No arming phrase or token is saved.

Window normalization, geometry inspection, OCR benchmarks, and fixed-profile captures run as separate script processes. Calibration captures are no-click diagnostics. Profile auto-selection prefers exact physical size and may accept one registered canonical profile within the bounded size tolerance, with no runtime coordinate scaling. The UI displays the selected profile's registry threshold (`0.65` for `1920x1080`, `0.50` for `1600x900`) and does not create an execute threshold override.

Normal Stop terminates the managed process and kills it only after a short wait. Emergency Stop kills the managed process, disables further stdin, and marks the UI safety state `EMERGENCY_STOPPED`. Neither control can undo a game action already clicked, so the UI states that limitation explicitly.

### 13.1 T-110B compact live-run preparation

The Run tab is scrollable at side-panel sizes and separates always-visible basic controls from collapsed timing, reset-validation, timeout-recovery, submit-fast, output, and command-preview sections. Vietnamese is the first-run language; English can be selected and saved. Arming phrases remain fixed English protocol values and are never translated or persisted.

Monitor-Test and Execute require an Administrator UI process by default; Execute is always blocked without elevation. The UI can relaunch itself with Windows `runas`, preserving only safe UI arguments. After manual arming, the default preparation sequence counts down, minimizes the UI, focuses the uniquely matched FC Online window without clicking it, and starts the unchanged CLI command. The CLI still performs its own foreground/window/profile and action guards. When the child exits, the UI is restored by default.

### 13.2 T-110C execute preflight and arming UX

Execute BUY/SELL failures must never be silent in the UI. The Execute button remains clickable while idle so the preflight can report missing Administrator privileges, missing geometry inspection, unknown or unvalidated workflow capability, invalid reset time, invalid favorite row, unchecked execute acknowledgement, unchecked submit-fast risk acknowledgement, invalid workflow-specific static token policy, an already running process, or failed game focus preparation. Blocked states write `EXECUTE_PREFLIGHT_BLOCKED` to the live UI log, update the live status last-error field, and show a warning popup. The preflight checklist displays each row as `PASS`, `WARN`, or `BLOCKED`; `BLOCKED` rows disable continuation, while warnings require deliberate continuation.

The UI still delegates execution to `scripts/run_live_buy_workflow.py` through `QProcess` with an argument list and no shell. It never sends `ARM SINGLE BUY` before the CLI prompt is detected, never persists arming phrases, never exposes arbitrary submit token overrides in the normal UI, and never sends execute arming to monitor-test prompts.

### 13.3 T-110E geometry inspection propagation

Inspect Geometry parses the diagnostic stream and the final pretty JSON result from `scripts/inspect_game_geometry.py`. The final matched JSON result is preferred and updates the UI session profile state, including selected profile id/status/path, measured and canonical physical size, size deltas, tolerance match warning, digit-template directory, and profile-specific max-price confidence threshold. If the final JSON is absent, matched event lines such as `PROFILE_AUTO_MATCH_EXACT` or `PROFILE_AUTO_MATCH_TOLERANCE` plus profile metadata can be used as a fallback. A zero exit code alone does not mark geometry as inspected, and a nonzero exit code never updates execute preflight state even if matched JSON text is present.

A validated profile selected through the registered size tolerance is a preflight warning, not a blocker. The CLI remains the final authority for window, profile, geometry, focus, and click safety.

### 13.4 T-110F compact UI polish and emergency hotkey

The live BUY UI applies design-system guidance conceptually through PySide6 widgets and QSS only. The Run tab is a compact operations dashboard with anti-glare Soft Light and Graphite Dark modes, clear primary and destructive actions, one-column scroll-safe layouts at narrow widths, and advanced command/log details collapsed by default. No React, Tailwind, HTML, web runtime, or direct workflow implementation is introduced.

`T-110G` further reduces visual density for laptop use. Live Status, Live BUY Steps, and Safety Details are collapsible, while the compact safety header remains visible. Basic fields use shorter labels at narrow width, setup/run/stop controls use shorter button text, and command/log panels are kept collapsed or height-limited so the window can shrink to side-panel sizes.

Live-run UI visibility is user controlled: ask each time, minimize before run, or keep visible. The ask dialog can remember the chosen mode and persist it as the new default. Keeping the UI visible requires an explicit warning acknowledgement because it can cover game OCR/click regions. This presentation choice does not change CLI foreground handoff, profile validation, fixed-coordinate checks, OCR source policy, reset-ratio validation, click guards, or submit gates.

Emergency Stop is exposed as a button and configurable hotkey, default `Alt+S`. The app uses a non-repeating Qt shortcut while focused and Windows `RegisterHotKey` with `MOD_NOREPEAT` when global registration is available; it does not install low-level hooks. Text-entry focus suppresses the local shortcut and duplicate delivery is debounced. Triggering Emergency Stop terminates only the UI-managed `QProcess`, logs the event, and warns that already-clicked or already-submitted game actions cannot be recalled.

### 13.5 T-110I RUN-tab safety polish

The Run tab now hides the redundant top Live Safety header and safety chip strip so the first visible controls stay closer to the top of the tab. Emergency Stop remains available inside Safety Controls, and profile ids, profile paths, and tolerance explanations stay in tooltips or diagnostics so they do not force the window wider.

Safety Controls are grouped by setup, run, and stop actions. Basic BUY inputs use compact labels and bounded field widths; reset-window helper text is shortened with full guidance in tooltips. Execute acknowledgement failures expand the Execute Safety section and mark the missing checkbox, while the CLI remains the only layer that can authorize real workflow actions.

### 13.6 T-111 / UI-V2 RUN presentation

The Run presentation is rebuilt as 13 independent collapsible cards in this fixed order: Quick Start, Execute Safety, BUY Setup, Environment, Live Behavior, Live Status, Workflow Steps, Timing, Reset Validation, Recovery, Submit Fast, Logs & Output, and Command Details. Basic layout expands Quick Start, Execute Safety, and BUY Setup so the required execute acknowledgements sit directly under the Monitor-Test / Execute BUY action row. Collapse all hides every card body and leaves only the small layout menu; there is no permanent Live Safety strip, critical-status block, command summary, or duplicate action bar.

Quick Start owns the visible Normalize, Inspect Profile, Focus Game, Monitor-Test, Execute BUY, Stop, and Emergency Stop controls. Environment and Live Status reuse the existing controller state through compact key/value panels, with long profile identifiers and paths kept in tooltips. Command Details stays collapsed by default and its preview cannot set the main-window width.

The Run tab reflows from one-column ultra-compact mode below `360px`, through compact and comfortable layouts, to the wider dashboard layout. The main window minimum is `300x400`; vertical overflow uses scrolling, labels wrap, and action grids stack rather than clipping. Section state, language, theme, geometry, and live-run visibility remain persisted without storing tokens or arming phrases.

This is a presentation-only replacement. Execute preflight, static submit-token policy, prompt-matched arming, QProcess execution, foreground/profile/OCR/ratio/click guards, single-submit protection, and the global `Alt+S` emergency hotkey remain unchanged. `Alt+S` still stops only the UI-managed process even when all Run cards are collapsed or the UI is not focused and global registration is available.

### 13.7 T-111A RUN UX polish

Quick Start presents environment preparation, run actions, and process controls as separate visual groups. Monitor-Test is the normal primary action, Execute BUY and Emergency Stop retain destructive emphasis, and the Next Action text is derived from existing UI state for guidance only. It does not add a preflight condition or change any command.

All 13 card headers expose short, elided summaries with full text in tooltips. BUY Setup reflows labels above fields below `360px`, keeps compact value rows at larger widths, and arranges its time presets as one, two, or three columns. Environment and Live Status display friendly bilingual values first while preserving profile ids and raw event codes in tooltips and logs. Workflow Steps show textual pending, next, and complete states without duplicating action buttons.

Execute Safety now exposes one combined acknowledgement for real BUY submission and the configured submit-fast risk. Internally, the same explicit state satisfies both existing UI preflight checks; both static token literals, destructive confirmation, prompt-matched arming, and every CLI/backend safety gate remain unchanged. When preflight reports the acknowledgement missing, the UI expands Execute Safety, scrolls it into view, focuses the checkbox, and presents an inline message. It never checks the box automatically.

### 13.8 T-111B operational-tab presentation

Diagnostics, Calibration, and Settings reuse the UI-V2 card, spacing, responsive, and semantic-state components. Their underlying command handlers remain unchanged: normalization, geometry inspection, OCR benchmark, focus, and profile capture still run only through the existing safe QProcess command paths.

Diagnostics shows friendly inspection states and keeps raw IDs, paths, timestamps, and match explanations in collapsed technical details. The unvalidated-profile option remains monitor-test diagnostic-only and cannot enable Execute. Calibration normally shows Favorite/BUY regions; SELL and pending region records are retained and appear only when the user explicitly requests all technical regions. Settings mirrors Run live-behavior controls without changing the authoritative configuration or command construction.

### 13.9 T-111C Logs and accessibility finalization

The Logs tab consumes the same parsed events and QProcess output as before, but presents a friendly latest-run summary before filtered events. Raw stdout/stderr and the exact command remain collapsed and available for debugging. Log severity coloring is presentation-only and does not alter event parsing, state transitions, stop behavior, or saved logs.

Full log paths remain authoritative for open operations even though the visible UI shows compact filenames. Monitor-Test and Execute still originate from Run; removing the obsolete hidden Diagnostics Monitor-Test button does not remove or change either command path. Keyboard navigation, accessible descriptions, textual status, responsive reflow, and Light/Dark focus contrast are presentation concerns only.

### 13.10 T-112A Smart Execute pipeline

Execute BUY/SELL in the PySide6 UI runs a Smart Execute sequence by default. The UI first performs cheap local checks for a running process, Administrator state, favorite row/reset time validity, acknowledgement checkboxes, and the selected workflow's static submit-token policy. If these fail, it expands Execute Safety and stops before any subprocess starts.

When early checks pass, the UI reuses the existing Normalize Window QProcess command, waits for it to exit successfully, then reuses the existing Inspect Geometry QProcess command. Smart Inspect feeds the same output parser and `_finalize_inspect_geometry_state()` path as manual Inspect, so execute preflight sees `geometry_inspected=true`, the selected profile status, and exact/tolerance match metadata from the shared UI session state. Unvalidated profiles still block Execute; validated tolerance matches remain warnings.

Only after Normalize and Inspect succeed does the UI run the existing execute preflight, show the existing destructive confirmation with Smart Execute context, run the existing live visibility/countdown/focus preparation, and start the unchanged execute command with `--allow-submit-buy`, `CONFIRM_SINGLE_BUY`, and `TRUST_BUY_MAX_PRICE_CLICK`. The UI still sends `ARM SINGLE BUY` only after the matching CLI prompt is detected. Monitor-Test remains separate and does not receive submit tokens.
