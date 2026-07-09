# Template Asset Preparation Guide

This guide prepares the project for a future `T-038 Template Matcher` ticket. `T-038` remains blocked until real FC Online template assets are collected manually, reviewed, and approved.

The current mock/dry-run app must not use template matching, capture screenshots, call OCR, click, type, or automate FC Online. This document is only a preparation checklist for later human-provided assets.

## Directories

Use these directories when assets are eventually collected:

- `assets/screenshots/reference/` for original manual reference screenshots.
- `assets/screenshots/annotated/` for manually annotated screenshots.
- `assets/templates/fc_online/` for cropped template PNG files.

Do not commit temporary captures, personal screenshots, or unreviewed assets. Keep build artifacts, logs, and local debug files out of release commits.

## Required Template Files

Favorite list and row templates:

- `favorite_list_area.png`
- `favorite_row_1.png`
- `favorite_row_2.png`
- `buy_button.png`
- `sell_button.png`

BUY dialog templates:

- `buy_window.png`
- `buy_max_price_label_or_region.png`
- `buy_price_input.png`
- `buy_quantity_input.png`
- `buy_confirm_button.png`
- `buy_cancel_button.png`
- `buy_order_table.png`
- `buy_order_table_last_row.png`

SELL dialog templates:

- `sell_window.png`
- `sell_min_price_label_or_region.png`
- `sell_price_input.png`
- `sell_quantity_input.png`
- `sell_confirm_button.png`
- `sell_cancel_button.png`
- `sell_order_table.png`
- `sell_order_table_first_row.png`

Use `sell_confirm_button.png` for the SELL confirmation control even when the visible FC Online button text is only `Bán`. The template image does not need to contain `Bán cầu thủ`.

Some templates can look visually identical while representing different semantic actions. For example, `sell_button.png` opens the SELL window from the favorite/list page, while `sell_confirm_button.png` confirms the sell order inside the SELL window. Likewise, `buy_button.png` and `buy_confirm_button.png` can share visible text. Semantic meaning comes from filename and expected region/window context, so visually identical button crops are allowed when they are saved under the correct semantic filenames.

Optional/future popup templates:

- `success_popup.png`
- `error_popup.png`

Popup templates are optional/future assets. They do not block `T-038` readiness unless a later popup-detection ticket explicitly requires them.

## Required Groups

Collect assets for these UI groups:

- Favorite list and row regions.
- BUY dialog window, price region, inputs, confirm/cancel controls, and order table.
- SELL dialog window, price region, inputs, confirm/cancel controls, and order table.
- Success popup if future popup detection is in scope.
- Error popup if future popup detection is in scope.
- Price regions if template matching will be used to assist OCR region validation.

## Manual Capture Steps

1. Launch FC Online manually and keep automation disabled.
2. Set the game and Windows display scale to the intended calibration resolution.
3. Prepare the favorite player list manually.
4. Capture reference screenshots manually with a normal screenshot tool.
5. Save unedited screenshots under `assets/screenshots/reference/`.
6. Crop templates manually from the reference screenshots.
7. Save reviewed crops under `assets/templates/fc_online/` using the required filenames.
8. Add annotated screenshots under `assets/screenshots/annotated/` only after labels are reviewed.
9. Re-run the release/test checklist before enabling any future template matcher work.

## Quality Requirements

Template assets must be:

- Clear and sharp.
- Captured at a stable UI scale and resolution.
- Free of cursor overlap or hover-only visual changes unless the hover state is intentional.
- Free of compression artifacts.
- Cropped tight enough to avoid unrelated UI, but not so tight that small UI shifts break matching.
- Representative of the actual UI state used by the workflow.
- Re-collected for multiple states when a button, popup, or row has visually different enabled, disabled, selected, hovered, or error states.

## Collection Checklist

- [ ] Reference screenshots are manually captured.
- [ ] Screenshot resolution and display scale are recorded.
- [ ] Favorite list templates are cropped and named.
- [ ] BUY dialog templates are cropped and named.
- [ ] SELL dialog templates are cropped and named.
- [ ] Optional/future success popup template is cropped and named if popup detection is in scope.
- [ ] Optional/future error popup template is cropped and named if popup detection is in scope.
- [ ] Crops are reviewed for cursor overlap and compression artifacts.
- [ ] Crops are checked against `docs/09_screen_reference.md`.
- [ ] Crops are checked against `configs/regions/fc_online_regions.example.yaml`.
- [ ] No real automation is enabled.
- [ ] `T-038 Template Matcher` is still blocked until the assets are approved.

## Safety Warning

Do not enable real BUY automation, real SELL automation, real mouse clicks, real keyboard input, OCR-driven execution, template matching, popup detection, or production safety behavior just because assets have been collected. The template assets must be reviewed first, and `T-038 Template Matcher` must be implemented and tested in its own dedicated ticket.
