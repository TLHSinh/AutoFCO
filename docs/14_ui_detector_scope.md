# UI Detector Scope Decision

`T-039A` defines the safe scope for a future `T-039 UI Detector`.

This is a planning and validation document only. It does not implement UI detection, popup detection, screenshot capture, OCR, ActionExecutor calls, mouse clicks, keyboard input, BUY workflow execution, SELL workflow execution, or template matching against a live screen.

## Decision

The first UI detector implementation should be region-constrained and window-context aware.

The detector must not use global whole-screen matching by default. Some FC Online controls can look visually identical while having different semantic roles. For example, `buy_button.png` opens the BUY window from the favorite-player page, while `buy_confirm_button.png` confirms a BUY order inside the BUY window. Likewise, `sell_button.png` opens the SELL window, while `sell_confirm_button.png` confirms a SELL order. The semantic meaning comes from the expected template filename plus the expected region/window context.

Popup detection is future/out of scope for this decision. `success_popup.png` and `error_popup.png` remain optional/future assets and must not be required for window-state detection.

## Required Detection Targets

| Target | Type | Template evidence | Primary search region | Parent/fallback region | Context |
| --- | --- | --- | --- | --- | --- |
| `favorite_page` | state | `buy_button.png`, `sell_button.png` | `R04`, `R05` | `R01` | Favorite-player list page. |
| `buy_window` | state | `buy_window.png` | `B01` | none | BUY popup window. |
| `sell_window` | state | `sell_window.png` | `S01` | none | SELL popup window. |
| `buy_open_button` | control | `buy_button.png` | `R04` | `R01` | Favorite page only. |
| `sell_open_button` | control | `sell_button.png` | `R05` | `R01` | Favorite page only. |
| `buy_confirm_button` | control | `buy_confirm_button.png` | `B05` | `B01` | BUY window only. |
| `buy_cancel_button` | control | `buy_cancel_button.png` | `B06` | `B01` | BUY window only. |
| `sell_confirm_button` | control | `sell_confirm_button.png` | `S05` | `S01` | SELL window only. |
| `sell_cancel_button` | control | `sell_cancel_button.png` | `S06` | `S01` | SELL window only. |

## Template Readiness

The current required core templates for this scope are:

- `buy_button.png`
- `sell_button.png`
- `buy_window.png`
- `sell_window.png`
- `buy_confirm_button.png`
- `buy_cancel_button.png`
- `sell_confirm_button.png`
- `sell_cancel_button.png`

`scripts/check_template_assets.py` should report these required core templates as present and non-empty before implementing `T-039`.

Optional/future popup templates:

- `success_popup.png`
- `error_popup.png`

Missing or empty popup templates do not block this window-state scope.

## Region-Constrained Matching Rules

- Each target must provide an expected search region ID.
- The detector must pass that region to `TemplateMatcher.match()` when it eventually matches supplied images.
- If an open-button template is larger than `R04` or `R05`, the detector may use `R01` as a review fallback instead of matching globally. This fallback is still region-constrained and should be recalibrated if it does not contain the visible button in a supplied screenshot.
- If a template is larger than the button region, the detector should use the documented parent/fallback region, such as `B01` for BUY dialog controls or `S01` for SELL dialog controls.
- The detector must fail closed instead of silently falling back to whole-screen matching.
- The detector must treat unknown UI state as a safe stop/failure condition for future workflow layers.

## Alignment Review Notes

`T-085` adds a read-only alignment report before any popup detection, OCR integration, capture pipeline, or automation-facing vision behavior.

The alignment checker compares each required template size with its primary search region and any configured fallback region. Results use these statuses:

- `ok`: template fits the primary region and the search size is within the diagnostic budget.
- `fallback_recommended`: template is larger than the primary region but fits an explicit fallback region.
- `review_needed`: template fits the selected region, but the estimated search size may exceed the diagnostic budget.
- `blocked`: no configured primary or fallback region can contain the template.

Current supplied assets may require review because some button templates are slightly larger than the button-specific regions. The safe decision is to use explicit parent/fallback regions and report the condition; do not switch to whole-screen matching by default.

## Diagnostic Search Budget Notes

`T-086` adds a read-only search-budget report for offline diagnostics. The budget checker estimates the number of template positions that would be scanned inside the selected region:

`(selected_region_width - template_width + 1) * (selected_region_height - template_height + 1)`

Budget statuses are diagnostic-only:

- `within_budget`: small constrained search.
- `near_budget`: close to the configured diagnostic limit.
- `over_budget`: exceeds the configured limit and needs review.
- `skipped_by_budget`: diagnostics should skip the supplied-image match to stay fast.
- `review_needed`: large window or incomplete mapping should be reviewed before automation-facing vision behavior.

Large BUY/SELL window targets may remain `review_needed` even when they are region-constrained. Future optimization should prefer tighter supplied regions or a documented downsample strategy, not global whole-screen matching.

## ROI Strategy Rules

`T-087` adds a read-only ROI strategy report for offline diagnostics. The ROI report combines template readiness, alignment status, and search-budget status into an explicit readiness decision for each supported non-popup target.

ROI statuses are:

- `automation_ready_roi`: the selected region is constrained, alignment is acceptable, and the search cost is `within_budget` or `near_budget`.
- `fallback_roi_required`: an explicit fallback region can contain the template, but that fallback has not been accepted as automation-facing ROI.
- `diagnostic_only_roi`: the target can remain useful for offline diagnostics but is skipped by the diagnostic budget or relies on a large fallback search.
- `needs_manual_review`: the target, commonly a large window search, needs a tighter supplied region, manual acceptance, or a future downsample strategy before automation-facing use.
- `not_ready`: no usable constrained region or aligned budget result exists.

Before any automation-facing vision behavior, a target should only be treated as ready when the ROI report marks it as `automation_ready_roi`. Fallback parent regions are not automatically production-ready; they must be explicitly accepted after review or replaced by tighter calibrated regions/templates.

Current ROI guidance for the supplied assets:

- `buy_confirm_button` is the only current target with a small within-budget ROI.
- `buy_window` and `sell_window` remain `needs_manual_review` because their region-constrained searches are still large.
- Open-button and cancel/SELL-confirm detections that require parent fallback regions remain diagnostic-only until tighter ROIs are available or explicitly accepted.

Do not use global whole-screen matching as the default way to make a target ready.

## Future T-039 Boundary

A future `T-039 UI Detector` may:

- Accept supplied images or supplied image regions.
- Use `TemplateMatcher` with explicit search bounds.
- Return structured UI-state results.
- Report unknown state safely.

A future `T-039 UI Detector` must not:

- Capture the live screen directly.
- Call OCR engines.
- Call ActionExecutor.
- Click or type.
- Detect success/error popups until popup reference assets and scope are approved.
- Modify screenshots, templates, or region configuration.
- Inspect game memory, network traffic, processes, hooks, or anti-cheat systems.
