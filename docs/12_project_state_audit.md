# FC Auto Project State Audit

Date: 2026-07-17

## Executive summary

The project is a safety-first Windows desktop automation tool for FC Online transfer-market BUY workflows. The current live path uses the manually prepared favorite-player page, finds the already-open FC Online window, verifies the fixed physical profile, reads visible UI text through OCR, and sends real input only through guarded semantic action services.

Current production constants:

- Window title contains: `FC ONLINE`
- Window class observed live: `FIFAKC`
- Process observed live: `fczf.exe`
- Windows display scale: `150%`
- Stable normalization command requests logical `1280x720`
- Effective physical client: `1920x1080`
- Coordinate mode: `physical`
- Fixed profile: `configs/fixed_profiles/fc_online_1920x1080_physical.fixed.json`

The current stable direction is BUY-only execute mode with explicit gates, manual foreground handoff, semantic clicks, composite max-price confidence, optional trusted max-price-click price authorization, optional ESC close, bounded spam reopen with a close-settle start delay, and optional post-submit spam reopen for order verification. `monitor-test` and `reset-price-test` remain non-submit rehearsal modes.

Production-ready pieces:

- Fixed physical coordinate profile validation and DPI-aware window geometry checks.
- Manual arming and foreground handoff.
- Semantic guarded click path through `ActionExecutor`.
- Semantic guarded ESC path through `ActionExecutor.press`.
- BUY monitor loop, price journal, confidence-gated reset detection, max-price single-click guard, and single-submit guard.
- Execute mode single-confirm path with post-submit verification states.

Experimental or opt-in pieces:

- Trusted price-input verification bypass with `TRUST_MAX_PRICE_CLICK`.
- Fast reopen after cancel and after low confidence.
- ESC close.
- Bounded spam reopen before reset and after submit.
- Post-submit spam reopen and order-row timing optimization.

Known risk: the composite confidence system includes a soft ratio penalty, but there is not yet a hard plausibility ratio gate. Implausible OCR jumps such as `20,400B -> 2,400B` are handled by low confidence in tests, but a high-scoring implausible candidate such as `23,800B -> 235,600B` should be blocked by a future hard ratio gate before `RESET_DETECTED`.

## Current CLI flags and meanings

| Flag | Default | Allowed values | Required token | Applies to | Safety implications | Notes |
| --- | --- | --- | --- | --- | --- | --- |
| `--mode` | guidance only | `click-smoke-test`, `monitor-test`, `reset-price-test`, `execute` | mode-specific arming phrase for real actions | all live BUY runs | Selects allowed click surface and submit capability | Default with no mode performs no capture/OCR/click. |
| `--enable-real-actions` | `false` | flag | interactive phrase | all real modes | Enables real mouse/keyboard backends | Without it actions are dry-run or rejected by mode. |
| `--allow-submit-buy` | `false` | flag | `CONFIRM_SINGLE_BUY` plus `ARM SINGLE BUY` | execute only | Enables submit permission only with all gates | Rejected in `monitor-test` and `reset-price-test`. |
| `--confirm-submit-token` | `None` | `CONFIRM_SINGLE_BUY` for execute | `CONFIRM_SINGLE_BUY` | execute | Required before confirm can be armed | Invalid token blocks before run. |
| `--skip-price-input-verification` | `false` | flag | `TRUST_MAX_PRICE_CLICK` | execute only | Allows trusted path only after one successful max-price click | Rejected in non-submit modes. |
| `--trust-max-price-click-token` | `None` | `TRUST_MAX_PRICE_CLICK` | exact token | execute trusted path | Required for price-input verification bypass | Valid observed mismatch still blocks. |
| `--trusted-max-price-settle-ms` | `500` | `300..3000` | with skip path | execute trusted path | Waits after max-price click before trusted authorization | Uses `max(after_max_price_click_ms, trusted_max_price_settle_ms)`. |
| `--buy-close-method` | `cancel` | `cancel`, `esc` | none | pre-reset close branches | `esc` uses guarded keyboard path, not direct key calls | ESC is blocked after reset selection or submission. |
| `--reopen-click-mode` | `single` | `single`, `spam` | `TRUST_REOPEN_SPAM` for `spam` | monitor/reset/execute pre-reset | Spam repeatedly clicks only `favorite.buy_open_button` through `ActionExecutor` | Rejected in click-smoke-test. |
| `--reopen-spam-start-delay-ms` | `150` | `0..1000` | with spam mode | pre-reset spam after close | Waits after cancel/ESC before first spam click | Does not affect max-price click, confirm, or post-submit spam. |
| `--reopen-spam-interval-ms` | `30` | `10..500` | with spam mode | spam reopen | Delay between bounded spam attempts | Each click still passes all guards. |
| `--reopen-spam-timeout-ms` | `1500` | `100..10000` | with spam mode | spam reopen | Upper bound for spam reopen loop | Live notes suggest `4000..6000` can be more stable. |
| `--reopen-spam-max-clicks` | `50` | `1..300` | with spam mode | spam reopen | Hard cap on open-button clicks | Prevents unbounded spam. |
| `--trust-reopen-spam-token` | `None` | `TRUST_REOPEN_SPAM` | exact token | spam reopen | Required before real spam reopen can arm | Missing token rejects before arming. |
| `--reopen-spam-fallback-to-readiness` | `false` | flag | spam token | pre-reset spam | On pre-click block/timeout, may fall back to favorite-page readiness | No duplicate open click after an attempted open click. |
| `--post-submit-reopen-click-mode` | `single` | `single`, `spam` | `TRUST_POST_SUBMIT_REOPEN_SPAM` for `spam` | execute post-submit only | Optional verification-only spam after confirm | Cannot retry confirm. |
| `--trust-post-submit-reopen-spam-token` | `None` | `TRUST_POST_SUBMIT_REOPEN_SPAM` | exact token | execute post-submit spam | Required for post-submit spam | Rejected outside execute. |
| `--post-submit-reopen-spam-fallback-to-readiness` | `false` | flag | post-submit spam token | execute | Falls back to full favorite readiness if post-submit spam fails | Does not resubmit. |
| `--fast-reopen-after-cancel` | `false` | flag | `TRUST_FAST_REOPEN` | monitor/reset/execute pre-reset | Skips full favorite-page readiness only after initial/no-reset cancel | Disabled by default. |
| `--fast-reopen-delay-ms` | `100` | `50..1000` | fast reopen token | fast reopen | Deterministic delay before one reopen click | No loop delay is added after fast reopen. |
| `--trust-fast-reopen-token` | `None` | `TRUST_FAST_REOPEN` | exact token | fast reopen | Required to enable fast reopen | Rejected in click-smoke-test. |
| `--fast-reopen-fallback-to-readiness` | `false` | flag | fast reopen token | fast reopen | Can fall back before an open click if precheck blocks | Disabled by default. |
| `--fast-reopen-after-low-confidence` | `false` | flag | `TRUST_LOW_CONFIDENCE_FAST_REOPEN` | low-confidence continue | Allows low-confidence path to skip full readiness | Default remains full favorite-page readiness. |
| `--trust-low-confidence-fast-reopen-token` | `None` | `TRUST_LOW_CONFIDENCE_FAST_REOPEN` | exact token | low-confidence fast reopen | Required for shortcut | Missing token leaves safe default path. |
| `--low-confidence-fast-reopen-fallback-to-readiness` | `false` | flag | low-confidence token | low-confidence fast reopen | Falls back to full readiness if precheck/readiness fails | Only before reset selection or submit. |
| `--max-price-min-confidence` | `0.50` | `0.0..1.0` | none | current max-price reads | `<= threshold` is rejected | Default action is continue. |
| `--max-price-reset-min-confidence` | `0.50` | `0.0..1.0` | none | reset candidates | Low confidence changed reads cannot reset | Uses composite confidence. |
| `--max-price-baseline-min-confidence` | `0.50` | `0.0..1.0` | none | baseline reads | Baseline low confidence retries | Does not record baseline until accepted. |
| `--max-price-low-confidence-action` | `continue` | `continue`, `abort` | none | current reads | Continue closes BUY and monitors again; abort fails closed | Continue is current stable behavior. |
| `--after-max-price-click-ms` | mode-specific | integer `>=10` | none | reset selection | Wait after `buy.max_price_click` | Execute default is `300`, non-submit default is `150`. |
| `--confirm-button-verify-timeout-ms` | `1500` | positive integer | execute gates | confirm readiness | Confirm cannot click if readiness is not established | Future audit should verify hard wall-clock behavior. |
| `--confirm-button-poll-ms` | `100` | `>=20` | execute gates | confirm readiness | Poll delay for ROI readiness | Poll events are DEBUG. |
| `--favorite-page-timeout-ms` | mode-specific | positive integer | none | readiness after close/submit | Full favorite-page verifier deadline | Execute default is `3000`, non-submit default is `2000`. |
| `--success-quantity-less-than` | `5` | positive integer | none | order verification | Exclusive threshold | `1` is extremely strict because quantity must be `< 1`. |
| `--price-read-console` | `false` | flag | none | monitor/reset/execute | Prints concise price journal lines | No large JSON console spam. |
| `--price-read-log-file` | `None` | project-local safe path | none | monitor/reset/execute | Writes UTF-8 journal | Rejects `assets`, `configs`, `src`, `tests`, `templates`. |
| `--include-failed-price-reads` | `false` | flag | none | journal | Includes failed OCR attempts in human journal | Failed reads never consume read sequence. |

## Current state machine

### A. Startup, arming, foreground handoff

1. Guidance/default mode performs no action.
2. Real modes require `--verify-window`.
3. Real input modes require `--enable-real-actions`.
4. Submit-capable execute mode additionally requires `--allow-submit-buy`, `--confirm-submit-token CONFIRM_SINGLE_BUY`, and interactive `ARM SINGLE BUY`.
5. `click-smoke-test`, `monitor-test`, and `reset-price-test` use their own exact arming phrases.
6. After arming, the workflow arms one matching FC Online HWND without forcing focus.
7. It waits in `WAITING_FOR_GAME_FOREGROUND` until the same HWND is foreground, visible, not minimized, identity-matched, geometry-valid, and stable.
8. Only then does it enter `VERIFYING_WINDOW`.

### B. Baseline read

1. Verify favorite page.
2. Select `favorite.player_row_NN`.
3. Wait `after_row_select_ms`, default `1000`.
4. Click `favorite.buy_open_button`.
5. Wait for BUY-window max-price readiness with fresh OCR frames.
6. Reject low-confidence baseline reads and retry within readiness limits.
7. Store `LastMaxPrice`, record `BASELINE`, close BUY.

### C. `NO_RESET` loop

1. Open BUY.
2. Read `buy.max_price`.
3. Compare normalized base values.
4. If equal, emit `NO_RESET`.
5. Close BUY by cancel or ESC.
6. Either wait full favorite readiness, use token-gated fast reopen, or use token-gated spam reopen.
7. Continue until reset, timeout, max iterations, monitor-window end, stop, or failure.

### D. `LOW_CONFIDENCE_IGNORED` loop

1. Compute composite confidence from the current read and its OCR candidates.
2. If effective confidence is at or below read/reset threshold, reject the read.
3. Do not update authoritative `CurrentMaxPrice`.
4. Do not emit `RESET_DETECTED`.
5. Do not create reset readiness proof.
6. Close BUY and continue by full readiness by default.
7. Optional low-confidence fast reopen or global spam reopen can shorten the path only before reset selection/submission.

### E. `RESET_DETECTED` path

1. A reset is recognized only when `CurrentMaxPrice` is positive, parsed, confidence-gated, and different from `LastMaxPrice`.
2. The current BUY modal is retained.
3. The latest valid `BuyWindowReadinessProof` is reused if fresh enough and price-matched.
4. Expired proof triggers fresh revalidation in the same modal.
5. Failure aborts before max-price selection.

### F. Trusted max-price-click authorization

1. `buy.max_price_click` is prepared by `ResetPriceSelectionGuard`.
2. It may execute once.
3. Default execute path then requires fresh stable `buy.price_input` reads matching `CurrentMaxPrice`.
4. Trusted path requires `--skip-price-input-verification` and `TRUST_MAX_PRICE_CLICK`.
5. Trusted path requires one successful max-price click, valid proof, no prior submit, same foreground/window/geometry, and no valid observed mismatch.
6. Unreadable diagnostic input may proceed only through trusted authorization.

### G. Confirm button readiness and submit

1. `SUBMISSION_PRECHECK_STARTED` verifies submit gates, price authorization, max-price selection count, no previous submit, and confirm ROI readiness.
2. `SUBMISSION_INTENT_RECORDED` sets `submission_attempted=True` before backend invocation.
3. `buy.confirm_button` is clicked once through the semantic guarded click path.
4. `confirmation_click_count` may become `1` and is never configurable above one.
5. Any confirm exception leaves `submission_attempted=True` and cannot retry.

### H. Post-submit verification with single reopen

1. Wait for favorite page readiness.
2. If not confirmed, return `SUBMITTED_NOT_VERIFIED`.
3. Click `favorite.buy_open_button` once.
4. Wait for BUY max-price readiness.
5. Read `buy.order_table_last_row`.
6. Success requires row price equals `CurrentMaxPrice` and quantity `< success_quantity_less_than`.

### I. Post-submit verification with spam reopen

1. Only execute mode can use `--post-submit-reopen-click-mode spam`.
2. It starts only after `BUY_CONFIRM_CLICKED`.
3. It repeatedly clicks only `favorite.buy_open_button` through the semantic click path.
4. It stops as soon as BUY-window readiness succeeds.
5. It reads `buy.order_table_last_row` immediately.
6. It never retries confirm.

### J. Abort and fail-closed paths

The workflow aborts or stops safely on foreground loss, HWND change, hidden/minimized window, geometry drift, profile target invalidity, OCR timeout, confidence abort, price-input mismatch, confirm readiness ambiguity, favorite-page timeout, order-row unreadable state, emergency stop, or any post-submit error. After `submission_attempted=True`, all terminal paths are verification-only or error-after-submit and cannot resubmit.

## Current event map

| Event | Meaning |
| --- | --- |
| `ARMED` | Run configuration and gates were accepted into workflow state. |
| `WAITING_FOR_START` | Schedule/start window waiting phase. |
| `START_WINDOW_REACHED` | Scheduled start time reached. |
| `WAITING_FOR_GAME_FOREGROUND` | User must manually foreground the armed FC Online HWND. |
| `GAME_FOREGROUND_ACQUIRED` | Correct HWND was foreground and stable. |
| `WINDOW_VERIFIED` | FC Online window and physical profile were verified. |
| `MONITOR_WINDOW_RESOLVED` | Explicit monitor window was resolved to concrete datetimes. |
| `MONITOR_WINDOW_STARTED` | Workflow waited until the explicit monitor start. |
| `MONITOR_WINDOW_ALREADY_ACTIVE` | Run began inside the explicit monitor window. |
| `MONITOR_WINDOW_ENDED` | No reset before explicit monitor-window end; no submission. |
| `CLICK_REQUESTED` | Semantic click target was requested. |
| `CLICK_ALLOWED` | Window, focus, profile, region, and policy checks passed. |
| `CLICK_EXECUTED` | One click was executed or dry-run recorded through `ActionExecutor`. |
| `WAITING_FOR_BUY_WINDOW` | Fresh max-price OCR readiness polling started. |
| `BUY_WINDOW_READY` | Parsed positive max price established BUY-window readiness. |
| `BUY_WINDOW_NOT_READY` | Current fresh frame did not establish readiness. |
| `BASELINE_PRICE_CAPTURED` | `LastMaxPrice` was stored. |
| `MAX_PRICE_EFFECTIVE_CONFIDENCE_COMPUTED` | Composite confidence computed from current OCR candidate set. |
| `MAX_PRICE_READ_REJECTED_LOW_CONFIDENCE` | Parsed current max price was rejected as unreliable. |
| `MAX_PRICE_RESET_REJECTED_LOW_CONFIDENCE` | Changed current max price was not allowed to reset because confidence was too low. |
| `LOW_CONFIDENCE_IGNORED` | Journal/comparison result for ignored low-confidence current read. |
| `BUY_CLOSE_METHOD_SELECTED` | Current close method is cancel or ESC. |
| `BUY_CLOSE_ESC_REQUESTED` | Semantic ESC close requested. |
| `BUY_CLOSE_ESC_ALLOWED` | ESC close passed prechecks. |
| `BUY_CLOSE_ESC_EXECUTED` | ESC was sent through `ActionExecutor.press`. |
| `REOPEN_SPAM_START_DELAY_STARTED` | 4.6d close-settle delay started before spam reopen. |
| `REOPEN_SPAM_START_DELAY_COMPLETED` | Close-settle delay finished. |
| `REOPEN_SPAM_REQUESTED` | Token-gated bounded spam reopen was requested. |
| `REOPEN_SPAM_STARTED` | Spam loop started. |
| `REOPEN_SPAM_CLICK_REQUESTED` | One guarded `favorite.buy_open_button` spam click was requested. |
| `REOPEN_SPAM_CLICK_EXECUTED` | Spam click executed through semantic path. |
| `REOPEN_SPAM_BUY_WINDOW_READY` | Spam stopped because fresh max-price readiness succeeded. |
| `REOPEN_SPAM_TIMEOUT` | Spam timed out before readiness. |
| `REOPEN_SPAM_FALLBACK_STARTED` | Optional full-readiness fallback started. |
| `MONITOR_ITERATION_STARTED` | One monitor loop iteration began. |
| `CURRENT_PRICE_CAPTURED` | Current max-price OCR produced parsed price. |
| `PRICE_COMPARED` | Last/current normalized prices were compared. |
| `NO_RESET` | Current max price equals baseline. |
| `RESET_DETECTED` | Valid changed max price detected. |
| `RESET_SELECTION_READINESS_PROOF_REUSED` | Fresh BUY readiness proof reused before max-price click. |
| `RESET_PRICE_CLICK_INTENT_RECORDED` | One max-price click intent persisted. |
| `RESET_PRICE_CLICK_REQUESTED` | `buy.max_price_click` requested once. |
| `RESET_PRICE_CLICKED` | `buy.max_price_click` executed once. |
| `WAITING_FOR_PRICE_INPUT` | Price input verification/observation started. |
| `PRICE_INPUT_READ` | Price input produced parsed positive value. |
| `PRICE_INPUT_VERIFIED` | Input equals `CurrentMaxPrice`. |
| `PRICE_INPUT_MISMATCH` | Parsed input differs and blocks confirm. |
| `PRICE_INPUT_VERIFICATION_BYPASS_REQUESTED` | Trusted bypass requested. |
| `PRICE_INPUT_DIAGNOSTIC_READ` | Non-blocking read for trusted bypass. |
| `PRICE_INPUT_VERIFICATION_BYPASSED` | Explicit trusted path authorized without exact OCR equality. |
| `PRICE_AUTHORIZATION_ESTABLISHED` | Either verified input or trusted max-price click authorized price. |
| `SUBMISSION_PRECHECK_STARTED` | Final single-submit checks started. |
| `WAITING_FOR_CONFIRM_BUTTON` | Exact fixed confirm ROI readiness polling started. |
| `CONFIRM_BUTTON_READY` | Confirm ROI was established. |
| `SUBMISSION_PRECHECK_PASSED` | All submit prechecks passed. |
| `SUBMISSION_INTENT_RECORDED` | `submission_attempted=True` persisted before click. |
| `BUY_CONFIRM_CLICKED` | Confirm clicked exactly once; workflow is verification-only. |
| `POST_SUBMIT_REOPEN_SPAM_REQUESTED` | Execute-only post-submit spam requested. |
| `POST_SUBMIT_REOPEN_SPAM_STARTED` | Post-submit spam loop started. |
| `POST_SUBMIT_REOPEN_SPAM_BUY_WINDOW_READY` | Post-submit spam opened BUY and read max price. |
| `ORDER_ROW_READ` | Direct order row parsed from OCR. |
| `ORDER_ROW_VERIFIED` | Order row price/quantity compared to success rule. |
| `VERIFICATION_FAILED` | Valid row did not satisfy success rule. |
| `SUBMITTED_NOT_VERIFIED` | Confirmation attempted but post-submit state could not be established. |
| `SUCCESS` | Single BUY submit verified by order row. |
| `ABORTED` | Fail-closed before or during safe action path. |
| `ERROR_AFTER_SUBMIT` | Error occurred after submission intent; no retry allowed. |
| `STOPPED` | Terminal non-success/non-error stop. |

## Safety audit

Semantic mouse click path:

- Workflow calls `_click(target_id)`.
- `_click` delegates to `GuardedSemanticClickService.click`.
- `BuyStateVerifier.resolve_click` re-verifies the armed FC Online window, foreground, physical geometry, profile target readiness, target bounds, click point bounds, and client bounds.
- `GuardedSemanticClickService` configures `ClickPermission` with `FocusGuard`, `RegionGuard`, and active workflow state.
- `ActionExecutor.click` checks `SafetyController`, `ClickPermission`, and `SafetyPolicy` before calling `MouseController`.
- Real mouse is only behind `WindowsMouseBackend` in automation layer.

Semantic keyboard path:

- ESC close uses `_close_buy_window_with_esc`.
- Prechecks block ESC outside baseline/no-reset/low-confidence pre-reset close branches.
- Workflow calls `ActionExecutor.press("esc")`.
- `ActionExecutor.press` checks `SafetyController` and `SafetyPolicy`.
- `KeyboardController.press` delegates to `WindowsKeyboardBackend` only when real ESC is explicitly configured.
- The real backend supports only ESC; `hotkey` and `type_text` raise errors.

Region guard:

- Click-specific `RegionGuard` is built from the resolved semantic target screen region.
- `ClickPermission` rejects outside-region points.

Focus guard:

- `GameWindowFocusProvider` compares foreground HWND with the armed HWND.
- Focus is required both in `BuyStateVerifier.verify_window` and in `ClickPermission`.

Profile/window guard:

- `BuyStateVerifier` finds exactly one matching window by title, preserves the armed HWND, title, class, process id/name, visible state, minimized state, DPI diagnostics, and physical client profile size.

Click permission:

- Installed immediately before each semantic click with the resolved target and current workflow state.

Safety policy:

- `SafetyPolicy` is production-enabled only when `--enable-real-actions` is supplied.
- Allowed action types for live BUY are `click` and `press`.

Single-submit guard:

- `BuySubmissionGuard.prepare_confirmation` sets `submission_attempted=True` before the confirm backend call.
- `record_confirmation_clicked` can increment `confirmation_click_count` only from zero to one.
- Any second confirmation request raises.

Max-price-click single-click guard:

- `ResetPriceSelectionGuard.prepare_selection` records one max-price selection intent.
- `record_selection_clicked` can increment `selection_click_count` only from zero to one.

Price authorization path:

- Default path: `PRICE_AUTH_VERIFIED_INPUT`, requiring `buy.price_input` to equal `CurrentMaxPrice`.
- Trusted path: `PRICE_AUTH_TRUSTED_MAX_PRICE_CLICK`, requiring explicit skip flag, trust token, valid reset proof, exactly one max-price click, and no observed valid mismatch.

No direct workflow mouse/keyboard calls:

- `tests/unit/test_live_buy_workflow.py::test_source_has_no_direct_mouse_or_keyboard_price_entry` checks the workflow source for forbidden calls such as `pyautogui`, `SetCursorPos`, `mouse_event`, `SetForegroundWindow`, `.type_text(`, `packet`, `inject`, `hook`, and `random.`.
- Direct `SetCursorPos`, `mouse_event`, and `keybd_event` exist only in automation backends, not workflow code.

No confirm retry or post-submit resubmission:

- After `SUBMISSION_INTENT_RECORDED`, failures become post-submit/verification-only terminal paths.
- Post-submit spam may reopen BUY but cannot click confirm.
- Tests cover confirm exceptions, favorite-page timeout after submit, order OCR failure after submit, and single confirm count.

## Current test coverage

Existing coverage includes:

- CLI parsing for modes, monitor windows, confidence flags, trusted bypass, fast reopen, low-confidence fast reopen, ESC/spam reopen, post-submit spam, and 4.6d start delay.
- CLI fail-closed validation before prompts for missing tokens and invalid timing.
- Mode permission tests for `monitor-test`, `reset-price-test`, and `execute`.
- Default timing tests for `after_row_select_ms=1000`, `after_open_click_ms=700`, `buy_window_open_timeout_ms=4000`, and `ocr_retry_delay_ms=150`.
- Foreground handoff tests for console foreground, stable foreground, flicker reset, wrong HWND, minimized/hidden window, and geometry drift.
- Monitor-test tests for click order, no reset, reset detection without submission, max iterations, monitor timeout, and journal output.
- Reset-price-test tests for one max-price click, input verification, mismatch, timeout, and click exception no retry.
- Execute tests for verified input path, trusted bypass, observed mismatch block, confirm readiness block, one confirmation, order verification, post-submit failure states, confirm exception no retry, and threshold exclusivity.
- Max-price confidence tests for low-confidence ignore, abort option, plausible zero raw-confidence reset, B/8 suffix confusion, malformed grouping, clamping, and composite candidate agreement.
- Fast reopen tests for default unchanged behavior, token gates, skip full readiness on explicit path, fallback, and no duplicate open click on timeout.
- Low-confidence fast reopen tests for opt-in behavior, missing token safe default, fallback, and reset/selection/submission blocks.
- ESC close tests for semantic keyboard path and no direct keyboard workflow calls.
- Spam reopen tests for token gating, timeout, max clicks, immediate stop when ready, post-submit-only behavior, and 4.6d start delay after ESC/cancel close.
- Source safety checks for no direct mouse/keyboard calls in workflow code and no SELL live workflow execution.
- Integration scenarios for foreground handoff, submit exactly once, fast reopen before reset then normal post-submit verification, monitor-test no-submit reset, low-confidence false reset continue, reset-price-test no-submit, and trusted bypass submit once.

Missing or weak coverage:

- No hard plausibility ratio gate tests because that feature is not implemented yet.
- Confirm-button readiness timeout is covered functionally, but the live observation suggests a need to audit whether wall-clock timeout is strictly enforced when template matching/capture is slow.
- Post-submit spam has coverage, but live stability of order-row freshness and stale-row rejection needs stronger tests.
- Specialized TemplateDigitOCR is not implemented.
- No test yet asserts a high-confidence but implausible ratio candidate is blocked independently of composite confidence.

## Performance / latency assessment

These are implementation-derived and live-observation estimates rather than benchmark measurements:

| Segment | Current behavior | Expected latency source |
| --- | --- | --- |
| Baseline open -> `BUY_WINDOW_READY` | Waits `after_open_click_ms=700`, then fast OCR, then retry delay if needed | Intentional game UI settle plus OCR. |
| NO_RESET iteration, conservative | Open, OCR, compare, cancel, full favorite readiness, loop delay | Favorite-page readiness previously observed around 2.8s. |
| NO_RESET iteration, fast reopen | Cancel, `fast_reopen_delay_ms=100`, prechecks, one open click, fresh readiness | Faster but token-gated and pre-reset only. |
| NO_RESET/low-confidence with spam | Close, `reopen_spam_start_delay_ms=150`, repeated open clicks and fresh max-price checks | Spam timeout should account for OCR per click. |
| Close -> first spam click | Default 150ms after cancel/ESC | Intentional 4.6d close-settle delay. |
| Close -> `BUY_WINDOW_READY` after spam | Delay plus click/interval/OCR loops until max-price readable | Bottleneck depends on game transition and OCR cost. |
| Reset detected -> max-price click | Immediate proof reuse or revalidation, then one semantic click | Guard checks and optional proof revalidation. |
| Max-price click -> authorization | Verified path: price-input polling. Trusted path: settle delay and non-blocking observation | OCR is main bottleneck in verified path. |
| Price authorization -> confirm ready | Confirm ROI polling until template readiness | Possible bottleneck; timeout needs live audit. |
| Confirm ready -> confirm click | Immediate final precheck plus one click | Must remain guarded. |
| `BUY_CONFIRM_CLICKED` -> post-submit BUY ready | Single path waits favorite page then opens. Spam path can start after confirm delay and spam reopen | Post-submit spam is fastest but experimental. |
| `BUY_CONFIRM_CLICKED` -> order row read | Favorite/spam reopen plus order-row OCR retries | Susceptible to stale or lagged row. |

Intentional delays:

- `after_row_select_ms=1000` because live testing showed shorter waits could open BUY for the previously selected row.
- `after_open_click_ms=700` before max-price readiness.
- `reopen_spam_start_delay_ms=150` before spam reopen to allow close transition to finish.
- `trusted_max_price_settle_ms=500` when price-input exact OCR is bypassed.

Bottlenecks:

- Full favorite-page readiness after cancel.
- OCR inside each spam reopen attempt.
- Confirm-button readiness capture/template loop.
- Post-submit order-row OCR freshness.

## Known live issues from previous testing

- Immediate spam after ESC/cancel caused `REOPEN_SPAM_TIMEOUT`.
- `1500ms` spam timeout can be too low because each spam cycle includes OCR readiness.
- Favorite-page fallback can fail if the UI is still transitioning.
- Tesseract/composite OCR can misread implausible price jumps.
- Confirm-button readiness timeout may not be a strict observed upper bound in live runs.
- Post-submit order-row verification can become stale or lag if delayed.
- `success_quantity_less_than=1` is strict because success requires quantity `< 1`.

## Recommended stable commands

Replace time/window values and log filenames as needed. None of these should be run automatically by the agent.

### A. Conservative stable

Cancel close, single reopen, full favorite readiness by default, trusted price bypass enabled:

```powershell
python scripts/run_live_buy_workflow.py --mode execute --enable-real-actions --allow-submit-buy --confirm-submit-token CONFIRM_SINGLE_BUY --start-now --verify-window --title-contains "FC ONLINE" --fixed-profile configs/fixed_profiles/fc_online_1920x1080_physical.fixed.json --coordinate-mode physical --favorite-row-index 3 --engine auto --skip-price-input-verification --trust-max-price-click-token TRUST_MAX_PRICE_CLICK --trusted-max-price-settle-ms 500 --price-read-console --price-read-log-file exports/logs/buy_execute_conservative_price_reads.log --output-json exports/diagnostics/buy_execute_conservative.json --log-file exports/logs/buy_execute_conservative.log
```

### B. Balanced

ESC close, bounded spam reopen with start delay, longer timeout, post-submit spam:

```powershell
python scripts/run_live_buy_workflow.py --mode execute --enable-real-actions --allow-submit-buy --confirm-submit-token CONFIRM_SINGLE_BUY --start-now --verify-window --title-contains "FC ONLINE" --fixed-profile configs/fixed_profiles/fc_online_1920x1080_physical.fixed.json --coordinate-mode physical --favorite-row-index 3 --engine auto --skip-price-input-verification --trust-max-price-click-token TRUST_MAX_PRICE_CLICK --trusted-max-price-settle-ms 500 --buy-close-method esc --reopen-click-mode spam --trust-reopen-spam-token TRUST_REOPEN_SPAM --reopen-spam-start-delay-ms 150 --reopen-spam-interval-ms 30 --reopen-spam-timeout-ms 5000 --reopen-spam-max-clicks 120 --post-submit-reopen-click-mode spam --trust-post-submit-reopen-spam-token TRUST_POST_SUBMIT_REOPEN_SPAM --price-read-console --price-read-log-file exports/logs/buy_execute_balanced_spam_price_reads.log --output-json exports/diagnostics/buy_execute_balanced_spam.json --log-file exports/logs/buy_execute_balanced_spam.log
```

### C. Post-submit-only spam

Normal monitoring, no pre-reset spam, but faster order verification after `BUY_CONFIRM_CLICKED`:

```powershell
python scripts/run_live_buy_workflow.py --mode execute --enable-real-actions --allow-submit-buy --confirm-submit-token CONFIRM_SINGLE_BUY --start-now --verify-window --title-contains "FC ONLINE" --fixed-profile configs/fixed_profiles/fc_online_1920x1080_physical.fixed.json --coordinate-mode physical --favorite-row-index 3 --engine auto --skip-price-input-verification --trust-max-price-click-token TRUST_MAX_PRICE_CLICK --trusted-max-price-settle-ms 500 --post-submit-reopen-click-mode spam --trust-post-submit-reopen-spam-token TRUST_POST_SUBMIT_REOPEN_SPAM --reopen-spam-timeout-ms 5000 --reopen-spam-max-clicks 120 --price-read-console --price-read-log-file exports/logs/buy_execute_post_submit_spam_price_reads.log --output-json exports/diagnostics/buy_execute_post_submit_spam.json --log-file exports/logs/buy_execute_post_submit_spam.log
```

## What to keep

- Manual foreground handoff.
- Fixed physical profile and DPI-aware validation.
- Token-gated real actions.
- Four execute submit gates.
- Single-submit invariant.
- `ResetPriceSelectionGuard`.
- Trusted max-price-click path as opt-in only.
- Low-confidence continue as default behavior.
- Fast reopen after cancel as opt-in.
- Fast reopen after low confidence as opt-in.
- ESC close as opt-in through guarded keyboard path.
- Bounded reopen spam as opt-in and token-gated.
- Post-submit spam reopen as execute-only verification.
- Reopen spam start delay default above zero.
- Full structured logs and price-read journals.

## What to improve next

1. Priority 1: hard max-price ratio gate.
2. Priority 2: confirm-button readiness hard timeout audit.
3. Priority 3: robust post-submit order-row verification.
4. Priority 4: TemplateDigitOCR or specialized price OCR.
5. Priority 5: better fallback state detection after reopen spam timeout.
6. Priority 6: latency summary fields and automated command recommendation.

## What to avoid or remove

- Avoid global spam reopen with `--reopen-spam-start-delay-ms 0` outside focused tests.
- Avoid relying on raw Tesseract confidence alone.
- Avoid allowing implausible ratio reset through composite confidence.
- Avoid PaddleOCR or heavy OCR in every fast live loop.
- Avoid increasing spam timeout blindly without state checks.
- Avoid shortcuts that bypass semantic click/keyboard guards.
- Avoid any keyboard price entry.
- Avoid any SELL live automation until explicitly scoped.
- Avoid any game memory, packet, injection, hook, or anti-cheat behavior.

## Questions / uncertainties

- Exact current default for `--reopen-spam-start-delay-ms`: confirmed in code as `150`.
- Whether a hard ratio gate already exists: not implemented as a hard gate; only a composite confidence ratio penalty exists.
- Whether confirm-button timeout is truly a hard upper bound in slow capture/template conditions: needs audit.
- Whether post-submit spam fallback is stable live: implemented and tested in mocks, but still experimental live.
- Whether `success_quantity_less_than=1` is intentional in live commands: clarify before using it.
- Whether ESC should remain primary close method or cancel should be fallback: current implementation supports both.

## Recommended next implementation plan

### T-104A.4.5c Hard Plausibility Ratio Gate for BUY Max-Price Reset

Goal: prevent implausible OCR price jumps from ever reaching `RESET_DETECTED`, max-price selection, trusted price bypass, or confirm.

CLI:

- `--max-price-reset-min-ratio-vs-last`, default `0.70`, valid `0.0..10.0`.
- `--max-price-reset-max-ratio-vs-last`, default `1.30`, valid `0.0..10.0`, must be greater than min.
- `--max-price-reset-ratio-gate-action continue|abort`, default `continue`.

Behavior:

1. Apply only after a current max-price read parses positively and before `RESET_DETECTED`.
2. If `CurrentMaxPrice == LastMaxPrice`, do not ratio-block no-reset.
3. If `CurrentMaxPrice != LastMaxPrice`, compute `ratio = CurrentMaxPrice.base / LastMaxPrice.base`.
4. If outside `[min_ratio, max_ratio]`, emit ratio rejection events.
5. Do not emit `RESET_DETECTED`.
6. Do not create reset readiness proof.
7. Do not click `buy.max_price_click`.
8. Do not authorize trusted bypass.
9. Do not click `buy.confirm_button`.
10. If action is `continue`, close BUY and continue monitoring through the same safe close/reopen path as low-confidence ignore.
11. If action is `abort`, fail closed before any reset action.

Events:

- `MAX_PRICE_RESET_RATIO_COMPUTED`
- `MAX_PRICE_RESET_REJECTED_IMPLAUSIBLE_RATIO`
- `MAX_PRICE_RATIO_GATE_CONTINUE`
- `MAX_PRICE_RATIO_GATE_ABORT`
- `MAX_PRICE_RATIO_GATE_CANCEL_REQUESTED`
- `MAX_PRICE_RATIO_GATE_LOOP_CONTINUED`

Summary fields:

- `MaxPriceResetMinRatioVsLast`
- `MaxPriceResetMaxRatioVsLast`
- `MaxPriceResetRatioGateAction`
- `MaxPriceImplausibleRatioReadCount`
- `MaxPriceImplausibleRatioContinueCount`
- `MaxPriceImplausibleRatioAbortCount`
- `LastImplausibleRatioRawText`
- `LastImplausibleRatioParsedPrice`
- `LastImplausibleRatioVsLast`

Tests:

- `20,400B -> 2,400B` is ratio-rejected and continues by default.
- `23,800B -> 235,600B` is ratio-rejected even if composite confidence is high.
- Plausible reset such as `20,400B -> 21,700B` still proceeds.
- Same-price no-reset is not blocked by ratio gate.
- `abort` action fails closed without max-price click or confirm.
- Continue path closes BUY and returns through normal configured reopen path.
- Trusted bypass cannot use ratio-rejected evidence.
- Execute mode cannot submit from ratio-rejected evidence.
- No direct mouse/keyboard calls added.
- Single-submit guard unchanged.

Validation commands:

```powershell
python scripts/run_live_buy_workflow.py --dry-run-info
python scripts/run_tests.py
python scripts/run_dev.py
python -m compileall -q src scripts tests
```

Safety constraints:

- No SELL.
- No keyboard price entry.
- No direct mouse/keyboard calls in workflow.
- No confirm retry.
- No memory, packet, injection, hook, or anti-cheat behavior.

## Current Project State Snapshot

- BUY-only live workflow is implemented through `scripts/run_live_buy_workflow.py`.
- Current fixed profile is physical `1920x1080` at `configs/fixed_profiles/fc_online_1920x1080_physical.fixed.json`.
- Real input requires manual arming and manual foreground handoff.
- Non-submit modes:
  - `click-smoke-test`: row, open, read, cancel.
  - `monitor-test`: baseline and monitor loop, no max-price click, no confirm.
  - `reset-price-test`: monitor until reset, one max-price click, verify input, no confirm.
- Submit-capable mode:
  - `execute`: requires real actions, allow-submit-buy, token `CONFIRM_SINGLE_BUY`, and phrase `ARM SINGLE BUY`.
- Optional execute trusted path:
  - `--skip-price-input-verification --trust-max-price-click-token TRUST_MAX_PRICE_CLICK`.
- Optional latency controls:
  - fast reopen after cancel.
  - fast reopen after low confidence.
  - ESC close.
  - bounded spam reopen.
  - post-submit spam reopen.
  - reopen spam start delay default `150ms`.
- Key risk to solve next: hard plausibility ratio gate for max-price OCR reset candidates.
