# 09 Screen Reference

## 1. Purpose

This document is the screen-region source of truth for T-029.

The application must use configured regions or user calibration. Workflow code must not hardcode these coordinates. The coordinates in `configs/regions/fc_online_regions.example.yaml` are reference examples for validation, mock data, and calibration bootstrap only.

Real automation must not be enabled until the user confirms calibrated regions, focus guard, region guard, emergency stop, mock BUY workflow, and mock SELL workflow.

The favorite-player page is a manual workflow start precondition. The user opens FC Online, opens TTCN, prepares the favorite-player list, selects the correct season/upgrade, and keeps the favorite-player page visible before starting the app workflow. The app does not navigate to the favorite-player page and does not search for players.

The current live OCR strategy is fixed-window first. The app finds the manually opened `FC ONLINE` top-level window, verifies or explicitly normalizes its game-client size, and then uses client-area coordinates. Client-area coordinates, not the title-bar-inclusive window rectangle, are the coordinate source of truth for fixed profiles.

Fixed-window normalization is explicit and uses the outer Windows window only to obtain a stable game-client size. The first production OCR profile is `fc_online_1920x1080_fixed`, with desired client size `1920x1080`, desired outer window position `(0, 0)`, and a default tolerance of `5px`. The Windows title bar and border mean `client_origin` is not expected to be `(0, 0)`.

Fixed-coordinate OCR uses `configs/fixed_profiles/fc_online_1920x1080_physical.fixed.json`. Its coordinate space is `game_client_physical_pixels`; older fixed profiles remain available as legacy/reference data. The profile uses logical target IDs such as `buy.max_price`, `buy.price_input`, `buy.order_table`, `sell.min_price`, `sell.price_input`, and `sell.order_table`. No production coordinate scaling is used and no coordinates are silently adapted. Region conversion is `screen_x = physical_client_origin_x + local_x`, `screen_y = physical_client_origin_y + local_y`, with width and height unchanged. Click targets are stored for future review only and must not be executed by OCR diagnostics.

The T-102C calibration treats the supplied values as `1920x1080` game-client coordinates because values such as `x=1440` and `y=940` cannot belong to a `1280x720` client. T-102F refines that interpretation to physical pixels: direct physical `1920x1080` geometry is accepted, while raw logical geometry requires the explicit DPI and capture-coordinate checks below.

T-102F adds DPI-safe interpretation for Windows Display Scale 150%. The stable normalization command continues requesting logical `1280x720`; no default normalization behavior changes. `--dpi-info` reports window DPI, DPI scale, raw client size, estimated physical client size, coordinate mode, and whether geometry appears DPI-virtualized. A raw logical `1280x720` client at scale `1.5` estimates to physical `1920x1080` and may use the physical profile only when the capture backend is explicitly known to consume physical screen coordinates. If DPI or capture-coordinate compatibility is uncertain, crop QA fails closed before capture.

T-102G corrects the calibration metadata: `sell.price_input_focus` uses `y=640`, and `buy.confirm_button` uses bounding-box `y=813`, so both validate as `READY`. Dynamic table row scanning remains disabled by design and missing header/data-start/row-height values are informational rather than blockers. The source of truth for this stage is direct OCR of `buy.order_table_last_row` and `sell.order_table_first_row`.

Direct row parsing is strict. BUY uses `price quantity`, for example `18,000B 10`, `1.22B 2`, or `680M 3`; SELL uses `quantity price`, for example `15 689,000B`. `B` means billion and `M` means million, so `1.22B` and `1,220M` normalize to the same base value. Full numeric prices are comma-normalized directly. Empty text, hyphen, and en-dash placeholders are invalid row data. The calibration report compares base values and previews the documented quantity thresholds without executing any workflow action.

T-102H adds real OCR robustness calibration for the same physical profile without changing coordinates. The diagnostic can try target-specific Tesseract configs, score candidates by parser success and confidence, and use split-row fallback when a direct order-row crop fails. BUY split fallback reads `buy.order_table_last_row.price` then `.quantity`; SELL split fallback reads `.quantity` then `.price`. Candidate diagnostics and cleanup warnings are for review only and do not enable clicks, typing, or workflow execution.

T-105A adds an offline digit-template recognizer for the `buy.max_price` fixed-profile crop. Template libraries require label folders `0-9`, `comma`, and `B`; libraries calibrated after the currency-display refresh may also provide optional `M` and `dot` folders. `dot` maps to the literal decimal point for compact values such as `1.22B`, while `comma` remains the grouped separator for legacy text such as `1,870,000B`. Validation crops live under `exports/ocr_digit_validation/<profile>/v1/buy.max_price/`. The recognizer does not change the physical profile, live capture pipeline, click targets, or BUY workflow. Debug images and benchmark JSON are written only to safe project-local diagnostics paths when explicitly requested.

T-105B can run that recognizer in live shadow mode for `buy.max_price` only. It consumes the same fixed-profile max-price crop produced for the existing OCR read, compares normalized base values, and writes `DIGIT_TEMPLATE_SHADOW_*` diagnostics. The fixed coordinates, click targets, submit gates, reset decisions, and confirmation behavior remain unchanged.

T-105C.1 can promote digit-template OCR from shadow to the decision source for `buy.max_price` in non-submit live BUY modes, and T-106A allows the same source in fully gated execute mode. The crop remains the fixed physical `buy.max_price` region. Source OCR is not used as fallback for that target, so ambiguous/no-read template results retry and then fail closed without selecting a reset price or confirming.

T-109C adds profile-specific digit-template confidence thresholds through the fixed-profile registry. The validated external `1920x1080` profile selects `buy.max_price` minimum confidence `0.65` after the refreshed `M` and `dot` template set passed its 76-image benchmark; the laptop `1600x900` profile selects `0.50`. These thresholds affect only digit-template reads for the selected target/profile; they do not enable runtime coordinate scaling, source-OCR fallback, keyboard input, or any additional click/submit behavior.

DPI diagnostics must not multiply geometry that is already reported as physical pixels. When `geometry_space=physical_pixels`, the estimated physical client size equals the raw client size; multiplication by `dpi_scale` is only used for logical or DPI-virtualized geometry.

## 2. Reference Assets

| Screen | Reference screenshot | Annotated screenshot | Reference size |
| --- | --- | --- | --- |
| Favorite players page | `assets/screenshots/reference/favorite_players_page.png` | `assets/screenshots/annotated/favorite_players_page_annotated.png` | 1917x1111 |
| Buy player window | `assets/screenshots/reference/buy_player_window.png` | `assets/screenshots/annotated/buy_player_window_annotated.png` | 1917x1117 |
| Sell player window | `assets/screenshots/reference/sell_player_window.png` | `assets/screenshots/annotated/sell_player_window_annotated.png` | 1912x1110 |

The sell annotated screenshot is scaled compared with the sell reference screenshot. Sell regions in the example config were derived from the supplied annotated/reference pair and must be recalibrated before real automation.

## 3. Canonical Region Names

These names are stable and must be preserved in docs, config, tests, calibration UI, and later workflow code:

| Region name | Purpose |
| --- | --- |
| `favorite_list` | Bounds of the favorite-player list body. |
| `player_row_area` | Reference row used to derive row clicks from configured `position`. |
| `buy_button` | Opens the BUY workflow window from the favorite-player page. |
| `sell_button` | Opens the SELL workflow window from the favorite-player page. |
| `cancel_button` | Cancels/closes the active BUY or SELL popup. |
| `buy_window` | Main BUY popup bounds. |
| `sell_window` | Main SELL popup bounds. |
| `max_price` | BUY OCR region for `Gia toi da`. |
| `min_price` | SELL OCR region for `Gia toi thieu`. |
| `price_input` | Price input field in the active BUY or SELL popup. |
| `order_table` | Pending-order table in the active BUY or SELL popup. |
| `success_popup` | Success popup, pending annotated screenshot. |
| `error_popup` | Error popup, pending annotated screenshot. |

Screen-specific aliases such as `buy_order_table`, `sell_order_table`, `buy_price_input`, and `sell_price_input` may exist in config to disambiguate duplicate canonical names.

## 4. Favorite Players Page

Reference screen:

- `assets/screenshots/reference/favorite_players_page.png`
- `assets/screenshots/annotated/favorite_players_page_annotated.png`

Annotated regions:

| Code | Canonical name | Usage | Notes |
| --- | --- | --- | --- |
| R01 | `favorite_list` | vision, click guard | Favorite-player table body. |
| R02 | `player_row_area` | click, click guard | First row reference. Later row clicks are derived from position. |
| R03 | `player_row_2_reference` | click reference | Second row reference used to validate row height. |
| R04 | `buy_button` | click, template | Opens the BUY popup. |
| R05 | `sell_button` | click, template | Opens the SELL popup. |

Row-click rule:

- Use `position` from profile/config.
- Use `row_start_y`, `row_height`, and `safe_row_click_x` from region config or calibration.
- Do not click the far-left star/favorite icon area.
- Do not search for player names, seasons, or upgrade levels.
- Future real clicks should use semantic region centers or calibrated safe click points by default; template centers are only visual evidence and are not the default click source.
- `R04` and `R05` are open-button regions from the already visible favorite-player page, not navigation targets for opening TTCN or preparing the favorite list.

## 5. Buy Player Window

Reference screen:

- `assets/screenshots/reference/buy_player_window.png`
- `assets/screenshots/annotated/buy_player_window_annotated.png`

Annotated regions:

| Code | Canonical name | Usage | Notes |
| --- | --- | --- | --- |
| B01 | `buy_window` | vision, click guard | Main BUY popup. |
| B02 | `max_price` | OCR | Reads current maximum price for BUY workflow. |
| B03 | `price_input` | click, OCR | BUY price input. Alias: `buy_price_input`. |
| B04 | `quantity_input` | click, OCR | BUY quantity input. |
| B05 | `buy_confirm_button` | click, template | Confirms BUY submission. |
| B06 | `cancel_button` | click, template | Cancels/closes BUY popup. Alias: `buy_cancel_button`. |
| B07 | `order_table` | OCR, success verification | BUY pending-order table. Alias: `buy_order_table`. |
| B08 | `buy_order_table_last_row` | OCR, success verification | Last valid row used for BUY success verification. |

BUY workflow preservation:

- Read base `max_price` before reset and store `LastMaxPrice`.
- During monitoring, read current `max_price` and compare with `LastMaxPrice`.
- If unchanged, click `cancel_button`, delay by speed mode, reopen via `buy_button`, and retry.
- If changed, use `price_input`, submit via `buy_confirm_button`, then verify success from `order_table` / `buy_order_table_last_row`.
- BUY success means last row price matches the new reset price and quantity is less than 5.

## 6. Sell Player Window

Reference screen:

- `assets/screenshots/reference/sell_player_window.png`
- `assets/screenshots/annotated/sell_player_window_annotated.png`

Annotated regions:

| Code | Canonical name | Usage | Notes |
| --- | --- | --- | --- |
| S01 | `sell_window` | vision, click guard | Main SELL popup. |
| S02 | `min_price` | OCR | Reads current minimum price for SELL workflow. |
| S03 | `price_input` | click, OCR | SELL price input. Alias: `sell_price_input`. |
| S04 | `quantity_input` | click, OCR | SELL quantity input. |
| S05 | `sell_confirm_button` | click, template | Confirms SELL submission. |
| S06 | `cancel_button` | click, template | Cancels/closes SELL popup. Alias: `sell_cancel_button`. |
| S07 | `order_table` | OCR, success verification | SELL pending-order table. Alias: `sell_order_table`. |
| S08 | `sell_order_table_first_row` | OCR, success verification | First valid row used for SELL success verification. |

SELL workflow preservation:

- Read base `min_price` before reset and store `LastMinPrice`.
- During monitoring, read current `min_price` and compare with `LastMinPrice`.
- If unchanged, click `cancel_button`, delay by speed mode, reopen via `sell_button`, and retry.
- If changed, use `price_input`, submit via `sell_confirm_button`, then verify success from `order_table` / `sell_order_table_first_row`.
- SELL success means first row price matches the new reset price and quantity is less than 3.

## 7. Pending Screen References

The following canonical regions are required by architecture and UI design but do not yet have annotated screenshots:

| Region name | Status | Required before |
| --- | --- | --- |
| `success_popup` | Pending screenshot and region coordinates. | UI detector and real success verification. |
| `error_popup` | Pending screenshot and region coordinates. | UI detector and real failure handling. |

Until these are documented and calibrated, tests may verify that they are declared as pending, but real popup detection must not be implemented.

## 8. Safety Rules

- Coordinates belong in region config or calibration data only.
- Workflow code must call semantic services/actions and must not contain raw screen coordinates.
- All click regions must pass region guard and focus guard before real automation.
- OCR regions must include confidence handling before they can affect workflow submission.
- The app must stop safely on unknown UI state, invalid region, OCR failure, max retry, reset-window end, user stop, emergency stop, or critical error.

T-104A is the first explicitly authorized real-click consumer of the physical fixed profile, and it is BUY-only. Coordinates remain owned by `configs/fixed_profiles/fc_online_1920x1080_physical.fixed.json`; the workflow resolves the current physical client origin immediately before each action and never copies profile coordinates into source. A click point must be inside its declared bbox or matching semantic region, and the resolved screen point/region must remain inside the current client rectangle.

Favorite-page and BUY-confirm template checks are constrained to the exact fixed target ROI plus a small bounded margin. They are state evidence only and never supply click coordinates. There is no global template search in the live BUY workflow.

The calibrated click metadata used by T-104A is limited to `favorite.player_row_01` through `_04`, `favorite.buy_open_button`, `buy.max_price_click`, `buy.confirm_button`, and `buy.cancel_button`. All are validated as `READY` before arming. The order submission guard permits one `buy.confirm_button` attempt at most; all post-submit paths are verification-only. The separate Favorite SELL workflow validates `favorite.sell_open_button`, `sell.min_price_click`, `sell.confirm_button`, and `sell.cancel_button` through the same profile/focus/region/policy stack. The reviewed external `1920x1080` profile is enabled with `favorite_sell=validated`; the laptop `1600x900` profile remains unvalidated and cannot execute SELL.

For Favorite SELL, `sell.min_price` is both the live crop and the target-specific template directory. Its glyph contract matches BUY (`0-9`, `B`, `M`, `dot`, and optional legacy `comma`), but it does not share BUY state or submit authority. Post-submit verification reads `sell.order_table_first_row` directly as `quantity price`; `sell.price_input` is not read or typed and dynamic row scanning remains disabled.

T-104A.2 `monitor-test` uses only the non-submit subset: configured favorite row, `favorite.buy_open_button`, and `buy.cancel_button`. It reads `buy.max_price` from fresh captured frames and records every successfully parsed current max price in the journal, but it never clicks `buy.max_price_click` or `buy.confirm_button`.

T-104A.3.1 `reset-price-test` expands the non-submit subset by allowing exactly one `buy.max_price_click` after a parsed reset. A separate reset-price selection guard blocks any second request. The mode stops after the single max-price click and does not OCR-verify `buy.price_input`; `buy.confirm_button` remains forbidden and the BUY submission guard remains untouched.

T-105D reset-window monitoring keeps the same calibrated click subset and is available to `monitor-test`, `reset-price-test`, and T-106A execute. When `--favorite-page-ready-policy delay-only` is selected, the workflow does not use a template/readiness proof after `buy.cancel_button`; it waits the configured `after_cancel_click_ms` and relies on the next guarded `favorite.buy_open_button` click plus fresh `buy.max_price` readiness polling. It does not change fixed coordinates, submit gates, or any foreground/profile/region safety checks.

T-106A execute uses only calibrated BUY targets. After a valid reset candidate, it clicks `buy.max_price_click` exactly once, skips `buy.price_input` OCR/verification, clicks `buy.confirm_button` at most once under the submission guard, then reopens BUY and reads `buy.order_table_last_row` directly. Dynamic table scanning remains disabled.

T-106D adds lag-safe recovery without changing fixed coordinates. `buy.cancel_button` is clicked only after the BUY modal is proven open by an accepted `buy.max_price` decision read. If max-price readiness times out before that proof, cancel is suppressed; optional timeout recovery clicks semantic favorite rows only (`favorite.player_row_01` then the configured row) before reopening BUY. Adaptive pacing changes only configured delays, not coordinates, foreground checks, reset-window bounds, or submit gates.

T-106E.1 adds an execute-only submit-fast measurement path without changing fixed coordinates or click targets. It may shorten only the post `buy.max_price_click` delay and defer noncritical flushing until after `BUY_CONFIRM_CLICKED`; it still requires `confirm_button_ready()` in the fixed ROI, semantic `buy.confirm_button` resolution, `_click()`, ClickPermission, FocusGuard, RegionGuard, SafetyPolicy, foreground/window/profile guards, `buy_modal_proven_open`, reset-ratio validation, and the one-confirmation submission guard.

T-108A refreshes `configs/fixed_profiles/fc_online_1920x1080_physical.fixed.json` after an FC Online UI layout change while preserving physical `1920x1080` client coordinates and no scaling. BUY-critical regions are now `buy.max_price=(1350,435,200,30)`, `buy.price_input=(1125,533,425,50)`, `buy.order_table=(760,355,310,400)`, and `buy.order_table_last_row=(760,530,310,20)`. `buy.confirm_button` and `buy.cancel_button` use bboxes at `y=840`; all click points remain inside their declared row or button boxes. Dynamic table scanning remains disabled and order verification continues to use the direct last-row crop.

T-109A introduces a fixed-profile registry for multiple physical client geometries. `configs/fixed_profiles/profile_registry.json` maps canonical physical sizes to profile files and digit-template directories. The validated external-monitor profile remains `1920x1080`; the generated laptop profile `configs/fixed_profiles/fc_online_1600x900_physical.laptop_1080p_scale125.derived.fixed.json` is derived offline with scale `0.8333333333333334` and marked `unvalidated`. Live workflows must load one concrete fixed profile and must not scale coordinates at runtime. Execute requires selected profile status `validated`; monitor-test needs `--allow-unvalidated-profile-diagnostic` before using an unvalidated profile.

T-109B carries the selected registry geometry through the live BUY fixed-coordinate OCR path. A `1600x900` laptop profile selected by registry-approved physical geometry no longer fails the legacy `1920x1080` OCR guard during monitor-test diagnostics. The geometry approval remains profile-specific: the `1920x1080` profile cannot run on a `1600x900` client, the `1600x900` profile cannot run on a `1920x1080` client, and execute still refuses unvalidated profiles.

T-109D adds a bounded fixed-profile size tolerance for measured client-size variance. Auto profile selection still prefers exact physical geometry, but if exact matching fails it may select one unique registered canonical profile within `6px` of the measured width and height. This lets measured sizes such as `1600x901` use the canonical `1600x900` profile when the registry approves it. The tolerance never creates alternate profiles, never clamps values, and never scales live click/crop coordinates. Ambiguous matches or deltas larger than the configured tolerance fail closed, and execute still requires the selected canonical profile to be `validated`.

T-110 exposes profile inspection and no-click coordinate capture through the PySide6 UI by launching the existing diagnostic scripts. The UI displays the exact selected physical client, registry profile, validation status, concrete fixed-profile path, digit-template directory, and profile-specific OCR threshold. It does not scale coordinates, capture automatically, or derive click points. Execute still depends on the CLI's exact registry/profile/geometry checks; the UI display is an additional preflight signal only.

T-110E fixes the UI session-state propagation after Inspect Geometry. The UI now prefers the final matched JSON emitted by `inspect_game_geometry.py`, falls back to matched event lines when needed, and records tolerance metadata as a warning state rather than an execute blocker when the selected registry profile is validated. Exit code `0` without matched profile evidence is not enough to mark geometry inspected, and nonzero inspect exits fail closed.
