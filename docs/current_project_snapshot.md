# Current Project Snapshot

Date: 2026-09-10

## Project constants

- Project: FC Auto Desktop Automation.
- Scope: personal FC Online desktop automation through visible UI only.
- Current validated production workflow: BUY only.
- Favorite SELL modal workflow: implemented but validation-gated and not connected to UI.
- Window title contains: `FC ONLINE`.
- Observed class/process: `FIFAKC` / `fczf.exe`.
- Windows scale: `150%`.
- Stable normalization request: logical `1280x720`.
- Effective physical client: `1920x1080`.
- Coordinate mode: `physical`.
- Fixed profile: `configs/fixed_profiles/fc_online_1920x1080_physical.fixed.json`.

## Current stable workflow

1. User manually opens FC Online and prepares TTCN favorite-player page.
2. Script finds and arms exactly one FC Online HWND.
3. User types exact arming phrase in PowerShell.
4. User manually foregrounds FC Online.
5. Workflow verifies foreground, HWND identity, physical geometry, fixed profile, semantic targets, and guards.
6. Workflow selects favorite row, opens BUY, reads `buy.max_price`, closes BUY, and monitors reset.
7. Live BUY-window readiness defaults to `max_price`; `buy.title_buy` title modes remain optional/debug because live title OCR has caused false aborts.
8. Low-confidence current max-price OCR retries in the same BUY modal by default before the workflow closes/reopens; ignored low-confidence reads cannot trigger reset or submit.
9. Reset can lead to one `buy.max_price_click`.
10. Execute mode can submit only after verified price input or explicit trusted max-price-click authorization.
11. `buy.confirm_button` can be clicked at most once.
12. After confirm, workflow is verification-only and cannot submit again.

## Implemented tickets

- `T-101F-A`: FC Online window discovery.
- `T-101F-B`: fixed window normalization.
- `T-102` through `T-102H`: fixed physical coordinate OCR, robust calibration, direct row parser.
- `T-104A`: controlled live BUY click-smoke-test and execute infrastructure.
- `T-104A.1`: manual foreground handoff.
- `T-104A.2`: monitor-test and max-price read journal.
- `T-104A.3`: reset-price-test.
- `T-104A.4`: controlled single BUY submit and post-submit verification.
- `T-104A.4.2`: explicit trusted max-price-click price authorization.
- `T-104A.4.3`: token-gated fast reopen after cancel.
- `T-104A.4.5a`: low-confidence max-price gate.
- `T-104A.4.5b`: composite max-price confidence.
- `T-104A.4.6a`: optional fast reopen after low-confidence reads.
- `T-104A.4.6c`: ESC close and bounded spam reopen.
- `T-104A.4.6d`: reopen spam start delay after BUY close.
- `T-104A.4.6h`: title-based BUY readiness, optional post-submit favorite wait before reopen, and bounded state-aware spam-reopen recovery.
- `T-104A.4.6i`: max-price current-read stabilization and max-price-mode recovery without title dependency.

## Current safe command profiles

Conservative:

```powershell
python scripts/run_live_buy_workflow.py --mode execute --enable-real-actions --allow-submit-buy --confirm-submit-token CONFIRM_SINGLE_BUY --start-now --verify-window --title-contains "FC ONLINE" --fixed-profile configs/fixed_profiles/fc_online_1920x1080_physical.fixed.json --coordinate-mode physical --favorite-row-index 3 --engine auto --buy-window-readiness-mode max_price --skip-price-input-verification --trust-max-price-click-token TRUST_MAX_PRICE_CLICK --trusted-max-price-settle-ms 500 --price-read-console --price-read-log-file exports/logs/buy_execute_conservative_price_reads.log --output-json exports/diagnostics/buy_execute_conservative.json --log-file exports/logs/buy_execute_conservative.log
```

Balanced low-latency:

```powershell
python scripts/run_live_buy_workflow.py --mode execute --enable-real-actions --allow-submit-buy --confirm-submit-token CONFIRM_SINGLE_BUY --start-now --verify-window --title-contains "FC ONLINE" --fixed-profile configs/fixed_profiles/fc_online_1920x1080_physical.fixed.json --coordinate-mode physical --favorite-row-index 3 --engine auto --buy-window-readiness-mode max_price --skip-price-input-verification --trust-max-price-click-token TRUST_MAX_PRICE_CLICK --trusted-max-price-settle-ms 500 --buy-close-method esc --reopen-click-mode spam --trust-reopen-spam-token TRUST_REOPEN_SPAM --reopen-spam-start-delay-ms 150 --reopen-spam-state-aware-recovery --reopen-spam-interval-ms 30 --reopen-spam-timeout-ms 5000 --reopen-spam-max-clicks 120 --post-submit-wait-favorite-before-reopen --post-submit-reopen-click-mode spam --trust-post-submit-reopen-spam-token TRUST_POST_SUBMIT_REOPEN_SPAM --post-submit-order-row-read-timeout-ms 6000 --price-read-console --price-read-log-file exports/logs/buy_execute_balanced_spam_price_reads.log --output-json exports/diagnostics/buy_execute_balanced_spam.json --log-file exports/logs/buy_execute_balanced_spam.log
```

Post-submit-only spam:

```powershell
python scripts/run_live_buy_workflow.py --mode execute --enable-real-actions --allow-submit-buy --confirm-submit-token CONFIRM_SINGLE_BUY --start-now --verify-window --title-contains "FC ONLINE" --fixed-profile configs/fixed_profiles/fc_online_1920x1080_physical.fixed.json --coordinate-mode physical --favorite-row-index 3 --engine auto --buy-window-readiness-mode max_price --skip-price-input-verification --trust-max-price-click-token TRUST_MAX_PRICE_CLICK --trusted-max-price-settle-ms 500 --post-submit-wait-favorite-before-reopen --post-submit-reopen-click-mode spam --trust-post-submit-reopen-spam-token TRUST_POST_SUBMIT_REOPEN_SPAM --reopen-spam-timeout-ms 5000 --reopen-spam-max-clicks 120 --post-submit-order-row-read-timeout-ms 6000 --price-read-console --price-read-log-file exports/logs/buy_execute_post_submit_spam_price_reads.log --output-json exports/diagnostics/buy_execute_post_submit_spam.json --log-file exports/logs/buy_execute_post_submit_spam.log
```

## Safety invariants

- Workflow code must not call mouse or keyboard backends directly.
- Click path: workflow -> semantic target -> `ActionExecutor` -> `FocusGuard` -> `RegionGuard` -> `ClickPermission` -> `SafetyPolicy` -> mouse backend.
- ESC path: workflow -> `ActionExecutor.press` -> `SafetyController`/`SafetyPolicy` -> `KeyboardController` -> keyboard backend.
- No keyboard price typing exists.
- Favorite SELL uses a separate fail-closed CLI/state machine. The reviewed external `1920x1080` profile is `favorite_sell=validated`; the laptop `1600x900` profile remains unvalidated and is limited to explicitly acknowledged monitor diagnostics.
- No auto-focus, Alt+Tab simulation, memory access, packet inspection, injection, hooks, or anti-cheat bypass.
- `buy.max_price_click` is guarded by `ResetPriceSelectionGuard` and can execute once.
- `buy.confirm_button` is guarded by `BuySubmissionGuard` and can execute once.
- `submission_attempted=True` blocks every second submit path.
- After `BUY_CONFIRM_CLICKED`, no path can confirm again.
- Spam-reopen recovery probes only safe visible UI evidence and remains bounded by configured attempt/time limits.

## Known risks

- No hard plausibility ratio gate yet; composite confidence has only a soft ratio penalty.
- Confirm-button readiness timeout needs audit under slow live capture/template matching.
- Post-submit order-row OCR can lag or become stale.
- Spam timeout of `1500ms` may be too low live because every click includes OCR readiness.
- Favorite-page fallback can fail during UI transition.
- `success_quantity_less_than=1` is stricter than normal BUY success threshold.

## Recommended next ticket

`T-104A.4.5c Hard Plausibility Ratio Gate for BUY Max-Price Reset`

Add a hard pre-reset check:

- `--max-price-reset-min-ratio-vs-last`, default `0.70`.
- `--max-price-reset-max-ratio-vs-last`, default `1.30`.
- `--max-price-reset-ratio-gate-action continue|abort`, default `continue`.

If a changed `CurrentMaxPrice / LastMaxPrice` ratio is outside the configured range:

- emit `MAX_PRICE_RESET_REJECTED_IMPLAUSIBLE_RATIO`;
- do not emit `RESET_DETECTED`;
- do not click `buy.max_price_click`;
- do not bypass price input;
- do not click confirm;
- continue through safe close/reopen by default or abort if configured.
