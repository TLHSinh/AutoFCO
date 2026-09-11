# Hướng dẫn sử dụng FC Auto Desktop Automation

Tài liệu này mô tả cách dùng giao diện PySide6, workflow BUY, workflow SELL từ trang Favorite và các công cụ chẩn đoán đi kèm. Tất cả câu lệnh phải được chạy từ thư mục gốc của dự án:

```powershell
cd C:\Users\ASUS\OneDrive\Desktop\AUTO
```

> **Cảnh báo an toàn:** `monitor-test`, `reset-price-test` và `execute` có thể thực hiện click thật trong FC Online khi có `--enable-real-actions`. Riêng `execute` có thể gửi đúng một lệnh thật sau khi vượt qua toàn bộ gate và arming. Hãy đọc kỹ nhãn an toàn của từng phần trước khi chạy.

## 1. Trạng thái chức năng hiện tại

| Chức năng | Trạng thái | Có thể submit? | Giao diện |
|---|---|---:|---|
| Favorite BUY 1920x1080 | Validated | Có, qua đầy đủ gate | Có |
| Favorite BUY 1600x900 | Validated | Có, qua đầy đủ gate | Có |
| Favorite SELL 1920x1080 | Validated | Có, qua đầy đủ gate | Có |
| Favorite SELL 1600x900 | Unvalidated | Không | Có, chỉ Monitor-Test diagnostic |
| List Order BUY/SELL | Unvalidated/thử nghiệm | Không ở trạng thái hiện tại | Không |

Registry hiện dùng:

```text
configs/fixed_profiles/profile_registry.json
```

Hai profile BUY đã được xác thực:

- `1920x1080` physical, Windows scale 150%, confidence OCR `buy.max_price=0.65`.
- `1600x900` physical, Windows scale 125%, confidence OCR `buy.max_price=0.50`.

Auto profile chỉ chọn profile canonical đã đăng ký theo kích thước client physical chính xác hoặc dung sai registry tối đa 6 px. Tọa độ không được scale lúc runtime.

## 2. Quy tắc vận hành bắt buộc

1. Mở FC Online và tự điều hướng tới trang Favorite Player.
2. Chuẩn bị sẵn cầu thủ, mùa thẻ và mức nâng cấp. Workflow không tự tìm cầu thủ.
3. Không đặt cửa sổ khác che vùng game khi chụp OCR hoặc chạy live.
4. Dùng PowerShell **Run as administrator** cho Monitor-Test hoặc Execute.
5. Kiểm tra profile trước khi chạy thật.
6. Luôn chạy Monitor-Test trước Execute khi thay màn hình, DPI, profile, template OCR hoặc giao diện game.
7. `Alt+S` chỉ dừng subprocess do UI quản lý. Nó không thể thu hồi click/submit đã gửi tới game.
8. Không sửa token, arming phrase hoặc trạng thái `validated` để vượt qua kiểm tra.

Workflow không dùng keyboard/paste để nhập giá, không đọc memory/process, không phân tích packet, không hook/inject và không bypass anti-cheat.

## 3. Cài đặt và kiểm tra ban đầu

Yêu cầu Python 3.11 hoặc 3.12 khi chạy source:

```powershell
python -m pip install -r requirements-dev.txt
python scripts/run_tests.py
python -m compileall -q src scripts tests
```

Kiểm tra thông tin an toàn mà không mở game, chụp màn hình, OCR hoặc click:

```powershell
python scripts/run_live_buy_workflow.py --dry-run-info
python scripts/run_live_sell_workflow.py --dry-run-info
python scripts/run_live_list_order_workflow.py --dry-run-info
```

Xem toàn bộ tham số của một lệnh:

```powershell
python scripts/run_live_buy_workflow.py --help
python scripts/run_live_sell_workflow.py --help
python scripts/run_live_list_order_workflow.py --help
```

## 4. Sử dụng giao diện PySide6

Khởi chạy UI:

```powershell
python scripts/run_ui.py
```

Chọn ngôn ngữ ngay khi mở:

```powershell
python scripts/run_ui.py --language vi
python scripts/run_ui.py --language en
```

### 4.1 Các tab

- **Run:** chọn BUY/SELL, cấu hình workflow, Normalize, Inspect Profile, Monitor-Test, Execute, Stop và Emergency Stop.
- **Diagnostics:** kiểm tra cửa sổ/profile và benchmark OCR.
- **Calibration:** có nút chụp riêng cho Favorite, BUY modal và SELL modal; tạo screenshot, overlay, crop và JSON nhưng không click game. Bảng Favorite/BUY Regions đã được bỏ để giao diện gọn hơn.
- **Logs:** kết quả lần chạy gần nhất, event, stdout/stderr, command và file output.
- **Settings:** ngôn ngữ, theme, cách hiển thị UI khi chạy live, focus game, countdown, hotkey và đường dẫn.

Giao diện tự sắp xếp theo chiều rộng vùng nội dung thực tế:

- Cửa sổ hẹp ưu tiên **Run Control** trước **BUY/SELL Configuration**, giữ các nút chính thành hai cột và dùng nhãn tab ngắn để cả năm tab luôn nhìn thấy.
- Từ `520 px`, phần Configuration hiển thị hai cặp nhãn/trường trên mỗi hàng.
- Từ `760 px`, tab Run chuyển sang dashboard hai cột.
- Thông tin Administrator, profile và hotkey nằm ở header ứng dụng; Run không lặp lại một hàng badge thứ hai.
- Thu nhỏ cửa sổ chỉ thay đổi cách trình bày, không đổi workflow, timing đã chọn, preflight, token hoặc safety gate.

### 4.2 Cấu hình BUY/SELL cơ bản

- **Workflow:** chọn `BUY` hoặc `SELL`. Mỗi lần đổi workflow, UI nạp bộ timing mặc định tương ứng và xóa kết quả Inspect cũ để buộc kiểm tra lại capability.
- **Row:** dòng cầu thủ Favorite, thường từ 1 đến 4 theo profile hiện tại.
- **Reset start / end:** cửa sổ thời gian giám sát, dạng `HH:MM:SS`; hỗ trợ qua nửa đêm.
- **Success qty <:** số lượng nhỏ hơn ngưỡng này được coi là xác minh thành công sau submit.
- **Speed:** chỉ thay đổi một số thời gian chờ đã có; không thay đổi gate submit.

Preset BUY:

| Preset | `after-open` | `after-cancel` | `order-row retry` | Mục đích |
|---|---:|---:|---:|---|
| Speed 1 | 500 ms | 200 ms | 100 ms | Ổn định |
| Speed 2 | 250 ms | 150 ms | 50 ms | Nhanh |
| Speed 3 | 50 ms | 80 ms | 50 ms | Nhanh nhất, nhạy hơn với UI lag |

Preset SELL đã được nối theo các lệnh live đã kiểm tra:

| Preset | `after-open` | `after-cancel` | `order-row retry` |
|---|---:|---:|---:|
| Speed 1 | 500 ms | 200 ms | 150 ms |
| Speed 2 | 250 ms | 150 ms | 150 ms |
| Speed 3 | 50 ms | 80 ms | 150 ms |

Khi chọn SELL, UI đồng thời dùng ratio tối thiểu `0.60`, success quantity `< 3`, recovery tối đa `20`, delay sau min-price click `150 ms`, post-submit reopen `700 ms` và verification `5` lần cách nhau `150 ms`. Submit-fast SELL mặc định chờ `20 ms` nhưng vẫn giữ `confirm_button_ready()`.

### 4.3 Quy trình Smart Execute BUY/SELL

Khi bấm **Execute BUY** hoặc **Execute SELL**, UI thực hiện tuần tự:

1. Kiểm tra dữ liệu nhập và xác nhận Execute Safety.
2. Chạy lệnh Normalize hiện có.
3. Chạy Inspect Profile hiện có.
4. Cập nhật geometry/profile vào cùng state dùng bởi preflight.
5. Chạy execute preflight.
6. Hiện xác nhận phá huỷ theo từng lần chạy.
7. Chuẩn bị chế độ hiển thị UI, countdown và focus game.
8. Khởi chạy đúng BUY/SELL Execute qua `QProcess`.
9. Chỉ gửi `ARM SINGLE BUY` hoặc `ARM SINGLE SELL` sau khi CLI in đúng prompt tương ứng.

UI inject token tĩnh riêng theo workflow; không có ô nhập token. Monitor-Test là luồng riêng, không chứa submit token. Nút Stop và `Alt+S` chỉ dừng process đang được UI quản lý.

## 5. Cửa sổ game và profile

### 5.1 Tìm cửa sổ, không thay đổi cửa sổ

```powershell
python scripts/check_game_window.py --find-window --title-contains "FC ONLINE" --dpi-info --output-json exports/diagnostics/game_window.json
```

Liệt kê cửa sổ đang hiển thị:

```powershell
python scripts/check_game_window.py --list-windows
```

### 5.2 Normalize cửa sổ

Lệnh này chỉ move/resize cửa sổ, không click bên trong game:

```powershell
python scripts/check_game_window.py --normalize-window --title-contains "FC ONLINE" --desired-client-width 1280 --desired-client-height 720 --desired-window-left 0 --desired-window-top 0 --tolerance-px 5
```

`1280x720` ở đây là kích thước client logical. Không được thay bằng tọa độ physical của profile nếu mục tiêu là quy trình Normalize hiện tại.

### 5.3 Inspect geometry và auto profile

```powershell
python scripts/inspect_game_geometry.py --title-contains "FC ONLINE" --profile-registry configs/fixed_profiles/profile_registry.json --coordinate-mode physical
```

Kết quả cần xem:

- physical client width/height đo được;
- profile canonical được chọn;
- exact hay tolerance match;
- trạng thái `validated`/`unvalidated`;
- lý do nếu không match hoặc bị ambiguous.

Không có match thì không được đổi sang profile khác bằng tay để cố chạy Execute.

### 5.4 Tạo profile scale offline

Chỉ dùng để tạo file profile mới phục vụ hiệu chỉnh. Lệnh này không bật runtime scaling:

```powershell
python scripts/generate_scaled_fixed_profile.py --source-profile configs/fixed_profiles/fc_online_1920x1080_physical.fixed.json --target-client-width 1600 --target-client-height 900 --output configs/fixed_profiles/fc_online_1600x900_physical.laptop_1080p_scale125.derived.fixed.json
```

Không chạy lại lệnh này lên profile đã được hiệu chỉnh thủ công nếu không có chủ đích, vì nó sẽ thay nội dung file output.

## 6. Capture profile không click

Các lệnh trong phần này chụp màn hình/crop nhưng không click, không nhập phím và không submit. Người dùng phải tự mở đúng trang trước khi chạy.

### 6.1 Favorite page 1600x900

```powershell
python scripts/capture_fixed_profile_regions.py --title-contains "FC ONLINE" --fixed-profile configs/fixed_profiles/fc_online_1600x900_physical.laptop_1080p_scale125.derived.fixed.json --coordinate-mode physical --output-dir exports/diagnostics/fixed_profile_validation/laptop_1600x900/favorite_check --targets favorite.player_rows_area,favorite.player_row_01,favorite.player_row_02,favorite.player_row_03,favorite.player_row_04,favorite.buy_open_button,favorite.sell_open_button --draw-clicks --draw-regions --save-crops --save-json
```

### 6.2 BUY modal 1600x900

```powershell
python scripts/capture_fixed_profile_regions.py --title-contains "FC ONLINE" --fixed-profile configs/fixed_profiles/fc_online_1600x900_physical.laptop_1080p_scale125.derived.fixed.json --coordinate-mode physical --output-dir exports/diagnostics/fixed_profile_validation/laptop_1600x900/buy_modal_check --targets buy.max_price,buy.price_input,buy.order_table,buy.order_table_last_row,buy.max_price_click,buy.confirm_button,buy.cancel_button --draw-clicks --draw-regions --save-crops --save-json
```

### 6.3 SELL modal 1600x900

```powershell
python scripts/capture_fixed_profile_regions.py --title-contains "FC ONLINE" --fixed-profile configs/fixed_profiles/fc_online_1600x900_physical.laptop_1080p_scale125.derived.fixed.json --coordinate-mode physical --output-dir exports/diagnostics/fixed_profile_validation/laptop_1600x900/sell_modal_check --targets sell.min_price,sell.price_input,sell.order_table,sell.order_table_first_row,sell.min_price_click,sell.confirm_button,sell.cancel_button --draw-clicks --draw-regions --save-crops --save-json
```

### 6.4 Favorite/BUY/SELL 1920x1080

Thay profile và output như sau:

```powershell
python scripts/capture_fixed_profile_regions.py --title-contains "FC ONLINE" --fixed-profile configs/fixed_profiles/fc_online_1920x1080_physical.fixed.json --coordinate-mode physical --output-dir exports/diagnostics/fixed_profile_validation/external_1920x1080/favorite_check --targets favorite --draw-clicks --draw-regions --save-crops --save-json
python scripts/capture_fixed_profile_regions.py --title-contains "FC ONLINE" --fixed-profile configs/fixed_profiles/fc_online_1920x1080_physical.fixed.json --coordinate-mode physical --output-dir exports/diagnostics/fixed_profile_validation/external_1920x1080/buy_modal_check --targets buy --draw-clicks --draw-regions --save-crops --save-json
python scripts/capture_fixed_profile_regions.py --title-contains "FC ONLINE" --fixed-profile configs/fixed_profiles/fc_online_1920x1080_physical.fixed.json --coordinate-mode physical --output-dir exports/diagnostics/fixed_profile_validation/external_1920x1080/sell_modal_check --targets sell --draw-clicks --draw-regions --save-crops --save-json
```

## 7. OCR và template giá dùng chung

BUY đọc `buy.max_price`; SELL đọc `sell.min_price` bằng thư viện target riêng của profile tương ứng. Hai thư viện dùng cùng hợp đồng glyph gồm `0-9`, `B`, `M`, `dot` và `comma` legacy.

Giá được chuẩn hoá nội bộ theo parser hiện tại:

- `B = 1,000,000,000`, ví dụ `1.42B = 1,420,000,000`.
- `M = 1,000,000`, ví dụ `197M = 197,000,000`.
- Dạng decimal như `1.1B`, `3.21B`, `24.9B` cần template `dot`.

### 7.1 Nhận dạng một ảnh offline

Ví dụ 1600x900:

```powershell
python scripts/recognize_digit_template_image.py --template-dir configs/ocr_digit_templates/fc_online_1600x900_physical/v1 --target-id buy.max_price --image "exports/ocr_digit_validation/fc_online_1600x900_physical/v1/buy.max_price/images/1.22B.png" --save-debug exports/diagnostics/digit_template_debug_1600 --output-json exports/diagnostics/digit_template_single_1600.json
```

Ví dụ 1920x1080:

```powershell
python scripts/recognize_digit_template_image.py --template-dir configs/ocr_digit_templates/fc_online_1920x1080_physical/v1 --target-id buy.max_price --image "exports/ocr_digit_validation/fc_online_1920x1080_physical/v1/buy.max_price/images/1.42B.png" --save-debug exports/diagnostics/digit_template_debug_1920 --output-json exports/diagnostics/digit_template_single_1920.json
```

### 7.2 Benchmark toàn bộ dataset

1600x900, confidence registry `0.50`:

```powershell
python scripts/benchmark_digit_templates.py --template-dir configs/ocr_digit_templates/fc_online_1600x900_physical/v1 --validation-dir exports/ocr_digit_validation/fc_online_1600x900_physical/v1/buy.max_price --target-id buy.max_price --labels-csv exports/ocr_digit_validation/fc_online_1600x900_physical/v1/buy.max_price/labels.csv --min-confidence 0.50 --output-json exports/diagnostics/digit_template_benchmark_buy_max_price_1600x900_conf050.json --save-debug-failures exports/diagnostics/digit_template_failures_1600x900_conf050
```

1920x1080, confidence registry `0.65`:

```powershell
python scripts/benchmark_digit_templates.py --template-dir configs/ocr_digit_templates/fc_online_1920x1080_physical/v1 --validation-dir exports/ocr_digit_validation/fc_online_1920x1080_physical/v1/buy.max_price --target-id buy.max_price --labels-csv exports/ocr_digit_validation/fc_online_1920x1080_physical/v1/buy.max_price/labels.csv --min-confidence 0.65 --output-json exports/diagnostics/digit_template_benchmark_buy_max_price_1920x1080_conf065.json --save-debug-failures exports/diagnostics/digit_template_failures_1920x1080_conf065
```

Sweep threshold chẩn đoán:

```powershell
python scripts/benchmark_digit_templates.py --template-dir configs/ocr_digit_templates/fc_online_1600x900_physical/v1 --validation-dir exports/ocr_digit_validation/fc_online_1600x900_physical/v1/buy.max_price --target-id buy.max_price --labels-csv exports/ocr_digit_validation/fc_online_1600x900_physical/v1/buy.max_price/labels.csv --confidence-threshold-sweep 0.50,0.55,0.60,0.62,0.65,0.70,0.75,0.80,0.85,0.89 --output-json exports/diagnostics/digit_template_threshold_sweep_1600x900.json
```

Mục tiêu benchmark production: accuracy gần `1.000`, `false_accept_count=0`, `no_read_count=0` hoặc rất thấp, không có false reset đã biết.

Benchmark logical target SELL bằng chính capture, labels và template BUY dùng chung:

```powershell
python scripts/benchmark_digit_templates.py --template-dir configs/ocr_digit_templates/fc_online_1600x900_physical/v1 --validation-dir exports/ocr_digit_validation/fc_online_1600x900_physical/v1/sell.min_price --target-id sell.min_price --labels-csv exports/ocr_digit_validation/fc_online_1600x900_physical/v1/sell.min_price/labels.csv --min-confidence 0.50 --output-json exports/diagnostics/digit_template_benchmark_sell_min_price_1600x900_conf050.json --save-debug-failures exports/diagnostics/digit_template_failures_sell_min_price_1600x900_conf050
python scripts/benchmark_digit_templates.py --template-dir configs/ocr_digit_templates/fc_online_1920x1080_physical/v1 --validation-dir exports/ocr_digit_validation/fc_online_1920x1080_physical/v1/sell.min_price --target-id sell.min_price --labels-csv exports/ocr_digit_validation/fc_online_1920x1080_physical/v1/sell.min_price/labels.csv --min-confidence 0.65 --output-json exports/diagnostics/digit_template_benchmark_sell_min_price_1920x1080_conf065.json --save-debug-failures exports/diagnostics/digit_template_failures_sell_min_price_1920x1080_conf065
```

Trong đó `--target-id sell.min_price` đồng thời chọn crop, thư viện template và nhãn SELL. Các tùy chọn alias vẫn còn để tương thích chẩn đoán cũ, nhưng workflow SELL hiện không cần alias sang BUY.

### 7.3 OCR ảnh có sẵn và capture-to-OCR

Nhận dạng một capture làm giá SELL bằng template dùng chung:

```powershell
python scripts/recognize_digit_template_image.py --template-dir configs/ocr_digit_templates/fc_online_1600x900_physical/v1 --target-id sell.min_price --image "exports/ocr_digit_validation/fc_online_1600x900_physical/v1/sell.min_price/images/1.22B.png" --min-score 0.50 --min-margin 0 --strict-min-score 0.50 --strict-min-margin 0 --output-json exports/diagnostics/sell_min_price_ocr_1600_1.22B.json
python scripts/recognize_digit_template_image.py --template-dir configs/ocr_digit_templates/fc_online_1920x1080_physical/v1 --target-id sell.min_price --image "exports/ocr_digit_validation/fc_online_1920x1080_physical/v1/sell.min_price/images/197M.png" --min-score 0.65 --min-margin 0 --strict-min-score 0.65 --strict-min-margin 0 --output-json exports/diagnostics/sell_min_price_ocr_1920_197M.json
```

Liệt kê target OCR:

```powershell
python scripts/check_supplied_image_ocr.py --list-targets
```

Đọc ảnh có sẵn, không capture và không click:

```powershell
python scripts/check_supplied_image_ocr.py --engine auto --image path\to\image.png --target buy.max_price --preprocess all --output-json exports/diagnostics/supplied_image_ocr.json
```

Capture màn hình và OCR, nhưng không click:

```powershell
python scripts/check_capture_to_ocr.py --live-capture --workflow buy --engine auto --preprocess all --save-crops --crop-output-dir exports/captures/capture_to_ocr_buy --output-json exports/diagnostics/capture_to_ocr_buy.json
python scripts/check_capture_to_ocr.py --live-capture --workflow sell --engine auto --preprocess all --save-crops --crop-output-dir exports/captures/capture_to_ocr_sell --output-json exports/diagnostics/capture_to_ocr_sell.json
```

### 7.4 Fixed-coordinate OCR chẩn đoán

Chỉ validate JSON/profile, không capture:

```powershell
python scripts/check_fixed_coordinate_ocr.py --validate-profile --print-profile-summary --fixed-profile configs/fixed_profiles/fc_online_1920x1080_physical.fixed.json --coordinate-mode physical
```

Capture và OCR BUY/SELL, không click:

```powershell
python scripts/check_fixed_coordinate_ocr.py --ocr-calibration --live-capture --verify-window --title-contains "FC ONLINE" --fixed-profile configs/fixed_profiles/fc_online_1920x1080_physical.fixed.json --coordinate-mode physical --workflow buy --engine auto --preprocess all --compare-preprocessing --robust-ocr --compare-ocr-configs --use-split-row-fallback --save-crops --save-debug-candidates --print-parsed-values
python scripts/check_fixed_coordinate_ocr.py --ocr-calibration --live-capture --verify-window --title-contains "FC ONLINE" --fixed-profile configs/fixed_profiles/fc_online_1920x1080_physical.fixed.json --coordinate-mode physical --workflow sell --engine auto --preprocess all --compare-preprocessing --robust-ocr --compare-ocr-configs --use-split-row-fallback --save-crops --save-debug-candidates --print-parsed-values
```

Dynamic table scanning vẫn bị tắt. BUY xác minh trực tiếp `buy.order_table_last_row`; SELL dùng `sell.order_table_first_row`.

## 8. Workflow BUY CLI

### 8.1 Các mode BUY

| Mode | Click thật | Chọn max price | Confirm | Arming phrase |
|---|---:|---:|---:|---|
| `click-smoke-test` | Có | Không | Không | `ARM CLICK SMOKE TEST` |
| `monitor-test` | Có | Không | Không | `ARM BUY MONITOR TEST` |
| `reset-price-test` | Có | Đúng 1 lần sau reset hợp lệ | Không | `ARM BUY RESET PRICE TEST` |
| `execute` | Có | Đúng 1 lần | Đúng tối đa 1 lần | `ARM SINGLE BUY` |

Sau khi nhập đúng arming phrase, chuyển thủ công sang FC Online. Workflow chờ đúng HWND ở foreground và ổn định trước click.

### 8.2 BUY click smoke test

Chọn row, mở BUY, đọc max price, cancel rồi dừng; không chọn max price và không confirm:

```powershell
python scripts/run_live_buy_workflow.py --mode click-smoke-test --enable-real-actions --workflow buy --favorite-row-index 3 --start-now --verify-window --title-contains "FC ONLINE" --fixed-profile auto --profile-registry configs/fixed_profiles/profile_registry.json --coordinate-mode physical --engine auto --foreground-acquire-timeout-ms 10000 --foreground-poll-ms 100 --foreground-stable-ms 300 --after-row-select-ms 1000 --after-open-click-ms 500 --after-cancel-click-ms 200 --buy-window-open-timeout-ms 4000 --ocr-retry-delay-ms 50 --price-read-console --price-read-log-file exports/logs/buy_click_smoke_price_reads.log --include-failed-price-reads --log-file exports/logs/buy_click_smoke_events.log --output-json exports/diagnostics/buy_click_smoke_result.json
```

`click-smoke-test` BUY dùng OCR engine để chứng minh modal mở. Không truyền
`--max-price-ocr-source digit-template` cho mode này; digit-template decision chỉ được hỗ trợ trong
`monitor-test`, `reset-price-test` và `execute`.

Khi được hỏi, nhập chính xác:

```text
ARM CLICK SMOKE TEST
```

### 8.3 BUY Monitor-Test

Đây là mode có click thật nhưng tuyệt đối không có submit token, không click max-price selection và không confirm:

```powershell
python scripts/run_live_buy_workflow.py --mode monitor-test --enable-real-actions --workflow buy --favorite-row-index 3 --start-now --verify-window --title-contains "FC ONLINE" --fixed-profile auto --profile-registry configs/fixed_profiles/profile_registry.json --coordinate-mode physical --engine auto --max-price-ocr-source digit-template --digit-template-template-dir auto --reset-window-start 12:10:00 --reset-window-end 13:22:00 --reset-ratio-min 0.70 --reset-ratio-max 1.50 --max-iterations 80 --max-monitor-seconds 0 --favorite-page-ready-policy delay-only --timeout-recovery-policy favorite-row-reload --timeout-recovery-anchor-row-index 1 --timeout-recovery-anchor-row-delay-ms 350 --timeout-recovery-target-row-delay-ms 1000 --timeout-recovery-max-attempts 20 --row-reload-on-reset-candidate-rejected --foreground-acquire-timeout-ms 10000 --foreground-poll-ms 100 --foreground-stable-ms 300 --after-row-select-ms 1000 --after-open-click-ms 500 --after-cancel-click-ms 200 --buy-window-open-timeout-ms 4000 --ocr-retry-delay-ms 50 --loop-delay-ms 0 --price-read-console --price-read-log-file exports/logs/buy_monitor_price_reads.log --include-failed-price-reads --log-file exports/logs/buy_monitor_events.log --output-json exports/diagnostics/buy_monitor_result.json
```

Arming:

```text
ARM BUY MONITOR TEST
```

`--max-monitor-seconds 0` nghĩa là không giới hạn theo số giây; reset window vẫn có thể kết thúc run. Dùng giá trị dương khi muốn thêm giới hạn an toàn.

### 8.4 BUY Reset-Price-Test

Mode này dừng trước confirm nhưng sẽ click `buy.max_price_click` đúng một lần sau reset candidate hợp lệ:

```powershell
python scripts/run_live_buy_workflow.py --mode reset-price-test --enable-real-actions --workflow buy --favorite-row-index 3 --start-now --verify-window --title-contains "FC ONLINE" --fixed-profile auto --profile-registry configs/fixed_profiles/profile_registry.json --coordinate-mode physical --engine auto --max-price-ocr-source digit-template --digit-template-template-dir auto --reset-window-start 12:10:00 --reset-window-end 13:22:00 --reset-ratio-min 0.70 --reset-ratio-max 1.50 --max-iterations 80 --max-monitor-seconds 0 --favorite-page-ready-policy delay-only --timeout-recovery-policy favorite-row-reload --timeout-recovery-anchor-row-index 1 --timeout-recovery-anchor-row-delay-ms 350 --timeout-recovery-target-row-delay-ms 1000 --timeout-recovery-max-attempts 20 --row-reload-on-reset-candidate-rejected --foreground-acquire-timeout-ms 10000 --foreground-poll-ms 100 --foreground-stable-ms 300 --after-row-select-ms 1000 --after-open-click-ms 500 --after-cancel-click-ms 200 --after-max-price-click-ms 50 --buy-window-open-timeout-ms 4000 --ocr-retry-delay-ms 50 --loop-delay-ms 0 --price-read-console --price-read-log-file exports/logs/buy_reset_price_reads.log --include-failed-price-reads --log-file exports/logs/buy_reset_price_events.log --output-json exports/diagnostics/buy_reset_price_result.json
```

Arming:

```text
ARM BUY RESET PRICE TEST
```

### 8.5 BUY Execute production

Lệnh dưới đây có thể submit một BUY thật. Hãy đổi row và thời gian trước khi chạy:

```powershell
python scripts/run_live_buy_workflow.py --mode execute --enable-real-actions --allow-submit-buy --confirm-submit-token CONFIRM_SINGLE_BUY --trusted-max-price-click-token TRUST_BUY_MAX_PRICE_CLICK --workflow buy --favorite-row-index 3 --start-now --verify-window --title-contains "FC ONLINE" --fixed-profile auto --profile-registry configs/fixed_profiles/profile_registry.json --coordinate-mode physical --engine auto --max-price-ocr-source digit-template --digit-template-template-dir auto --reset-window-start 12:10:00 --reset-window-end 13:22:00 --reset-ratio-min 0.70 --reset-ratio-max 1.50 --max-iterations 0 --max-monitor-seconds 0 --favorite-page-ready-policy delay-only --timeout-recovery-policy favorite-row-reload --timeout-recovery-anchor-row-index 1 --timeout-recovery-anchor-row-delay-ms 350 --timeout-recovery-target-row-delay-ms 1000 --timeout-recovery-max-attempts 40 --row-reload-on-reset-candidate-rejected --adaptive-pacing-enabled --adaptive-pacing-fast-iterations 35 --adaptive-pacing-slow-iterations 10 --adaptive-pacing-slowdown-percent 250 --submit-fast-path --submit-fast-after-max-price-click-ms 20 --submit-fast-force-fast-timing --submit-fast-defer-noncritical-flush --submit-fast-precompute-static-prechecks --submit-fast-skip-confirm-button-ready --allow-submit-fast-readiness-skip-under-50ms --foreground-acquire-timeout-ms 10000 --foreground-poll-ms 100 --foreground-stable-ms 300 --after-row-select-ms 1000 --after-open-click-ms 500 --after-cancel-click-ms 200 --after-max-price-click-ms 50 --after-confirm-click-ms 100 --post-submit-reopen-delay-ms 200 --post-submit-verify-timeout-ms 10000 --post-submit-verify-poll-ms 100 --order-row-ocr-retry-limit 10 --order-row-ocr-retry-delay-ms 100 --buy-window-open-timeout-ms 4000 --ocr-retry-delay-ms 50 --loop-delay-ms 0 --success-quantity-less-than 5 --price-read-console --price-read-log-file exports/logs/buy_execute_price_reads.log --include-failed-price-reads --log-file exports/logs/buy_execute_events.log --output-json exports/diagnostics/buy_execute_result.json
```

Arming:

```text
ARM SINGLE BUY
```

### 8.6 Chọn Speed 1, 2 hoặc 3 trong CLI

Lệnh Execute ở trên là **Speed 1**. Chỉ thay ba tham số sau để chọn preset khác:

```text
Speed 1: --after-open-click-ms 500 --after-cancel-click-ms 200 --order-row-ocr-retry-delay-ms 100
Speed 2: --after-open-click-ms 250 --after-cancel-click-ms 150 --order-row-ocr-retry-delay-ms 50
Speed 3: --after-open-click-ms 50  --after-cancel-click-ms 80  --order-row-ocr-retry-delay-ms 50
```

Các preset không thay đổi `submit-fast-after-max-price-click-ms`, profile, OCR threshold, reset ratio, arming, token hoặc single-submit invariant. Nên bắt đầu với Speed 1; Speed 2/3 giảm thời gian chờ UI game và có thể nhạy hơn với lag.

### 8.7 Ý nghĩa submit-fast

- `--submit-fast-path`: bật fast path chỉ sau reset hợp lệ.
- `--submit-fast-after-max-price-click-ms 20`: chờ 20 ms sau max-price click.
- `--submit-fast-force-fast-timing`: adaptive slow mode không nhân delay submit này.
- `--submit-fast-defer-noncritical-flush`: hoãn flush không quan trọng tới sau confirm.
- `--submit-fast-precompute-static-prechecks`: chạy precheck tĩnh trước monitoring.
- `--submit-fast-skip-confirm-button-ready`: bỏ riêng `confirm_button_ready()` bằng opt-in.
- `--allow-submit-fast-readiness-skip-under-50ms`: xác nhận rủi ro khi vừa skip readiness vừa chờ dưới 50 ms.

Ngay cả khi skip readiness, `verify_window`, `resolve_click`, `_click`, FocusGuard, RegionGuard, ClickPermission, SafetyPolicy, proven-open modal, reset ratio, intent-before-confirm và single-submit vẫn bắt buộc.

## 9. Workflow SELL từ Favorite

### 9.1 Cách SELL hoạt động

SELL dùng pattern an toàn độc lập với BUY:

1. Chọn Favorite row.
2. Mở SELL modal bằng `favorite.sell_open_button`.
3. Đọc `sell.min_price` bằng digit-template target riêng của profile đã chọn.
4. Cancel và lặp lại trong Monitor-Test.
5. Khi giá thay đổi, kiểm tra `CurrentMinPrice / LastMinPrice` theo ratio bounds.
6. Reset-Price-Test mới được phép click `sell.min_price_click` đúng một lần.
7. Execute cần token SELL riêng, intent trước confirm và tối đa một confirm.
8. Sau submit, đọc trực tiếp `sell.order_table_first_row`; không scan table động.

SELL không đọc `sell.price_input` trong execute, không dùng keyboard/paste và không dùng token BUY. Workflow đã được nối vào tab Run bằng lựa chọn BUY/SELL.

### 9.2 Trạng thái an toàn hiện tại

Trạng thái capability được quản lý riêng theo từng profile:

- `fc_online_1920x1080_physical_external_scale150`: `favorite_sell=validated`. Profile này đã có benchmark SELL 76/76, exact geometry và ba monitor-test được review với 18 lần đọc min-price hợp lệ, không warning/error và không submit.
- `fc_online_1600x900_physical_laptop_scale125`: `favorite_sell=unvalidated`. Monitor-Test diagnostic vẫn cần `--allow-unvalidated-profile-diagnostic`; Reset-Price-Test và Execute tiếp tục bị chặn.

`--fixed-profile auto` không fallback giữa hai geometry. Lệnh Execute bên dưới chỉ tiếp tục khi cửa sổ FC Online hiện tại khớp profile 1920×1080 đã validated; nếu đang ở 1600×900, workflow dừng trước click vì capability SELL chưa validated.

### 9.3 SELL Monitor-Test diagnostic hiện được phép

Đây là lệnh live có click mở/cancel SELL nhưng không chọn min price và không confirm:

```powershell
python scripts/run_live_sell_workflow.py --mode monitor-test --enable-real-actions --workflow sell --favorite-row-index 3 --start-now --verify-window --title-contains "FC ONLINE" --fixed-profile auto --profile-registry configs/fixed_profiles/profile_registry.json --coordinate-mode physical --engine auto --min-price-ocr-source digit-template --digit-template-template-dir auto --allow-unvalidated-profile-diagnostic --reset-window-start 18:30:00 --reset-window-end 18:50:00 --reset-ratio-min 0.70 --reset-ratio-max 1.50 --max-iterations 5 --max-monitor-seconds 30 --favorite-page-ready-policy delay-only --timeout-recovery-policy favorite-row-reload --timeout-recovery-anchor-row-index 1 --timeout-recovery-anchor-row-delay-ms 350 --timeout-recovery-target-row-delay-ms 1000 --timeout-recovery-max-attempts 20 --foreground-acquire-timeout-ms 10000 --foreground-poll-ms 100 --foreground-stable-ms 300 --after-row-select-ms 1000 --after-open-click-ms 500 --after-cancel-click-ms 200 --sell-window-open-timeout-ms 4000 --ocr-retry-delay-ms 50 --loop-delay-ms 0 --price-read-console --price-read-log-file exports/logs/sell_monitor_price_reads.log --include-failed-price-reads --log-file exports/logs/sell_monitor_events.log --output-json exports/diagnostics/sell_monitor_result.json
```

Arming:

```text
ARM SELL MONITOR TEST
```

### 9.4 Các mode SELL

| Mode | Hành vi | Arming |
|---|---|---|
| `click-smoke-test` | Chọn row, mở SELL, đọc min price, cancel | `ARM SELL CLICK SMOKE TEST` |
| `monitor-test` | Lặp mở/đọc/cancel, dừng khi phát hiện thay đổi | `ARM SELL MONITOR TEST` |
| `reset-price-test` | Click min-price đúng một lần, không confirm | `ARM SELL RESET PRICE TEST` |
| `execute` | Một min-price click, một confirm tối đa, xác minh first row | `ARM SINGLE SELL` |

Execute SELL luôn bắt buộc:

```text
--allow-submit-sell
--confirm-submit-token CONFIRM_SINGLE_SELL
--trusted-min-price-click-token TRUST_SELL_MIN_PRICE_CLICK
```

Không dùng `CONFIRM_SINGLE_BUY` hoặc `TRUST_BUY_MAX_PRICE_CLICK` cho SELL.

### 9.5 SELL click smoke test

Mode này chọn row, mở SELL, đọc min price, cancel rồi dừng. Nó không click min-price và không
confirm. Vì `click-smoke-test` không có quyền diagnostic unvalidated, lệnh chỉ chạy khi geometry
khớp profile có `favorite_sell=validated`:

```powershell
python scripts/run_live_sell_workflow.py --mode click-smoke-test --enable-real-actions --workflow sell --favorite-row-index 3 --start-now --verify-window --title-contains "FC ONLINE" --fixed-profile auto --profile-registry configs/fixed_profiles/profile_registry.json --coordinate-mode physical --engine auto --min-price-ocr-source digit-template --digit-template-template-dir auto --foreground-acquire-timeout-ms 10000 --foreground-poll-ms 100 --foreground-stable-ms 300 --after-row-select-ms 1000 --after-open-click-ms 500 --after-cancel-click-ms 200 --sell-window-open-timeout-ms 4000 --ocr-retry-delay-ms 50 --price-read-console --price-read-log-file exports/logs/sell_click_smoke_price_reads.log --include-failed-price-reads --log-file exports/logs/sell_click_smoke_events.log --output-json exports/diagnostics/sell_click_smoke_result.json
```

Arming:

```text
ARM SELL CLICK SMOKE TEST
```

### 9.6 SELL Reset-Price-Test

Mode này monitor tới reset hợp lệ, click `sell.min_price_click` đúng một lần rồi dừng trước confirm.
Không dùng `--allow-unvalidated-profile-diagnostic`; capability SELL phải là `validated`:

```powershell
python scripts/run_live_sell_workflow.py --mode reset-price-test --enable-real-actions --workflow sell --favorite-row-index 3 --start-now --verify-window --title-contains "FC ONLINE" --fixed-profile auto --profile-registry configs/fixed_profiles/profile_registry.json --coordinate-mode physical --engine auto --min-price-ocr-source digit-template --digit-template-template-dir auto --reset-window-start 18:30:00 --reset-window-end 18:50:00 --reset-ratio-min 0.60 --reset-ratio-max 1.50 --max-iterations 80 --max-monitor-seconds 0 --favorite-page-ready-policy delay-only --timeout-recovery-policy favorite-row-reload --timeout-recovery-anchor-row-index 1 --timeout-recovery-anchor-row-delay-ms 350 --timeout-recovery-target-row-delay-ms 1000 --timeout-recovery-max-attempts 20 --row-reload-on-reset-candidate-rejected --foreground-acquire-timeout-ms 10000 --foreground-poll-ms 100 --foreground-stable-ms 300 --after-row-select-ms 1000 --after-open-click-ms 500 --after-cancel-click-ms 200 --after-min-price-click-ms 150 --sell-window-open-timeout-ms 4000 --ocr-retry-delay-ms 50 --loop-delay-ms 0 --price-read-console --price-read-log-file exports/logs/sell_reset_price_reads.log --include-failed-price-reads --log-file exports/logs/sell_reset_price_events.log --output-json exports/diagnostics/sell_reset_price_result.json
```

Arming:

```text
ARM SELL RESET PRICE TEST
```

### 9.7 SELL Execute bảo thủ cho profile 1920×1080 đã validated

Đây là lệnh Execute bảo thủ: vẫn chạy `confirm_button_ready()`, không bật submit-fast và không skip readiness. Hãy thay thời gian reset trước khi chạy:

```powershell
python scripts/run_live_sell_workflow.py --mode execute --enable-real-actions --allow-submit-sell --confirm-submit-token CONFIRM_SINGLE_SELL --trusted-min-price-click-token TRUST_SELL_MIN_PRICE_CLICK --workflow sell --favorite-row-index 3 --start-now --verify-window --title-contains "FC ONLINE" --fixed-profile auto --profile-registry configs/fixed_profiles/profile_registry.json --coordinate-mode physical --engine auto --min-price-ocr-source digit-template --digit-template-template-dir auto --reset-window-start HH:MM:SS --reset-window-end HH:MM:SS --reset-ratio-min 0.60 --reset-ratio-max 1.50 --max-iterations 0 --max-monitor-seconds 0 --favorite-page-ready-policy delay-only --timeout-recovery-policy favorite-row-reload --timeout-recovery-anchor-row-index 1 --timeout-recovery-anchor-row-delay-ms 350 --timeout-recovery-target-row-delay-ms 1000 --timeout-recovery-max-attempts 20 --row-reload-on-reset-candidate-rejected --adaptive-pacing-enabled --adaptive-pacing-fast-iterations 35 --adaptive-pacing-slow-iterations 10 --adaptive-pacing-slowdown-percent 250 --foreground-acquire-timeout-ms 10000 --foreground-poll-ms 100 --foreground-stable-ms 300 --after-row-select-ms 1000 --after-open-click-ms 500 --after-cancel-click-ms 200 --after-min-price-click-ms 150 --after-confirm-click-ms 150 --post-submit-reopen-delay-ms 700 --post-submit-verify-timeout-ms 4000 --post-submit-verify-poll-ms 150 --order-row-ocr-retry-limit 5 --order-row-ocr-retry-delay-ms 150 --sell-window-open-timeout-ms 4000 --ocr-retry-delay-ms 50 --loop-delay-ms 0 --success-quantity-less-than 3 --price-read-console --price-read-log-file exports/logs/sell_execute_price_reads.log --include-failed-price-reads --log-file exports/logs/sell_execute_events.log --output-json exports/diagnostics/sell_execute_result.json
```

Arming bắt buộc, chỉ nhập khi CLI yêu cầu:

```text
ARM SINGLE SELL
```

Trước khi chạy, người dùng vẫn phải tự mở đúng trang Favorite, kiểm tra đúng cầu thủ ở row đã chọn và bảo đảm FC Online là cửa sổ duy nhất khớp profile. Execute vẫn yêu cầu reset candidate hợp lệ, modal SELL proven-open, đúng một `sell.min_price_click`, intent trước confirm, tối đa một confirm, toàn bộ window/focus/region/policy guard và xác minh trực tiếp `sell.order_table_first_row`.

### 9.8 SELL Execute submit-fast có giữ confirm readiness

Chỉ dùng sau khi lệnh bảo thủ và Monitor-Test đã ổn định. Lệnh này giảm riêng thời gian từ
min-price click tới preflight/confirm còn 20 ms, nhưng vẫn giữ `confirm_button_ready()` và toàn bộ
guard còn lại:

```powershell
python scripts/run_live_sell_workflow.py --mode execute --enable-real-actions --allow-submit-sell --confirm-submit-token CONFIRM_SINGLE_SELL --trusted-min-price-click-token TRUST_SELL_MIN_PRICE_CLICK --workflow sell --favorite-row-index 3 --start-now --verify-window --title-contains "FC ONLINE" --fixed-profile auto --profile-registry configs/fixed_profiles/profile_registry.json --coordinate-mode physical --engine auto --min-price-ocr-source digit-template --digit-template-template-dir auto --reset-window-start HH:MM:SS --reset-window-end HH:MM:SS --reset-ratio-min 0.60 --reset-ratio-max 1.50 --max-iterations 0 --max-monitor-seconds 0 --favorite-page-ready-policy delay-only --timeout-recovery-policy favorite-row-reload --timeout-recovery-anchor-row-index 1 --timeout-recovery-anchor-row-delay-ms 350 --timeout-recovery-target-row-delay-ms 1000 --timeout-recovery-max-attempts 20 --row-reload-on-reset-candidate-rejected --adaptive-pacing-enabled --adaptive-pacing-fast-iterations 35 --adaptive-pacing-slow-iterations 10 --adaptive-pacing-slowdown-percent 250 --submit-fast-path --submit-fast-after-min-price-click-ms 20 --submit-fast-force-fast-timing --submit-fast-defer-noncritical-flush --submit-fast-precompute-static-prechecks --foreground-acquire-timeout-ms 10000 --foreground-poll-ms 100 --foreground-stable-ms 300 --after-row-select-ms 1000 --after-open-click-ms 500 --after-cancel-click-ms 200 --after-min-price-click-ms 150 --after-confirm-click-ms 150 --post-submit-reopen-delay-ms 700 --post-submit-verify-timeout-ms 4000 --post-submit-verify-poll-ms 150 --order-row-ocr-retry-limit 5 --order-row-ocr-retry-delay-ms 150 --sell-window-open-timeout-ms 4000 --ocr-retry-delay-ms 50 --loop-delay-ms 0 --success-quantity-less-than 3 --price-read-console --price-read-log-file exports/logs/sell_execute_price_reads_submit_fast_20.log --include-failed-price-reads --log-file exports/logs/sell_execute_events_submit_fast_20.log --output-json exports/diagnostics/sell_execute_result_submit_fast_20.json
```

Arming vẫn là:

```text
ARM SINGLE SELL
```

Lệnh khuyến nghị này không dùng `--submit-fast-skip-confirm-button-ready`. Việc bỏ readiness là
opt-in rủi ro cao hơn và không phải cấu hình mặc định trong tài liệu vận hành.

### 9.9 Log và đo hiệu năng SELL

SELL hỗ trợ ba output độc lập giống BUY:

- `--log-file`: structured event log đầy đủ.
- `--price-read-log-file`: journal dễ đọc với `BASELINE`, `READ #`, min-price click, timing và `SUMMARY`.
- `--output-json`: kết quả máy đọc được, gồm `price_read_summary`, reset-window, recovery, adaptive pacing, submit timing và submit-fast timing.

`--price-read-console` in ngắn gọn từng giá đã chấp nhận ra console. `--include-failed-price-reads` bổ sung các lần OCR thất bại vào journal; mặc định chúng vẫn có trong structured event log nhưng không làm journal dài thêm.

Submit-fast SELL dùng tên đúng theo nghiệp vụ:

```text
--submit-fast-path
--submit-fast-after-min-price-click-ms 20
--submit-fast-force-fast-timing
--submit-fast-defer-noncritical-flush
--submit-fast-precompute-static-prechecks
```

Các flag trên cho phép đo thời gian từ reset đến min-price click, confirm và post-submit verification. Mặc định vẫn giữ `confirm_button_ready()`. Chỉ dùng `--submit-fast-skip-confirm-button-ready` cùng acknowledgment dưới 50 ms sau khi đã review bằng chứng riêng; flag này chỉ bỏ readiness check đó, không bỏ các guard còn lại.

### 9.10 Quy trình xác thực SELL cho profile còn unvalidated

1. Capture Favorite và SELL modal ở từng geometry bằng lệnh mục 6.
2. Kiểm tra `sell.min_price`, `sell.min_price_click`, confirm/cancel bbox và `sell.order_table_first_row`.
3. Benchmark glyph library của profile tương ứng.
4. Chạy SELL Monitor-Test diagnostic có giới hạn nhỏ.
5. Xem event log và ảnh lỗi, đảm bảo không false reset.
6. Chỉ cập nhật `favorite_sell=validated` sau khi bằng chứng được review.
7. Thêm test profile/capability trước khi cân nhắc Execute.

## 10. List Order BUY/SELL

List Order là workflow riêng, không phải Favorite SELL và không được UI điều khiển. Nó hỗ trợ row 1-6, nhưng cả `list_order_buy` và `list_order_sell` hiện không có capability validated trong registry/profile production.

Các lệnh an toàn hiện nên dùng:

```powershell
python scripts/run_live_list_order_workflow.py --dry-run-info
python scripts/run_live_list_order_workflow.py --help
```

Không có lệnh live List Order hợp lệ để khuyến nghị ở trạng thái hiện tại. Workflow sẽ fail closed nếu capability chưa validated. Không dùng `--skip-list-order-reorder-readiness` để thay cho việc hiệu chỉnh/validation.

Arming được dành sẵn trong code cho giai đoạn xác thực sau này:

```text
ARM LIST ORDER BUY MONITOR TEST
ARM LIST ORDER SELL MONITOR TEST
ARM LIST ORDER BUY RESET PRICE TEST
ARM LIST ORDER SELL RESET PRICE TEST
ARM SINGLE BUY
ARM SINGLE SELL
```

## 11. Công cụ chẩn đoán khác

Kiểm tra template asset offline:

```powershell
python scripts/check_template_assets.py --base-dir assets/templates/fc_online
```

Kiểm tra UI detection bằng ảnh có sẵn, không capture live:

```powershell
python scripts/check_ui_detection.py --template-dir assets/templates/fc_online --threshold 0.95
```

Kiểm tra mock readiness, không OCR/capture/click thật:

```powershell
python scripts/check_mock_readiness.py
```

Chạy ứng dụng dev foundation:

```powershell
python scripts/run_dev.py
```

Chạy migration database:

```powershell
python scripts/migrate_db.py
python scripts/migrate_db.py --database data/fc_auto.db
```

## 12. Kiểm thử dự án

Chạy toàn bộ test qua runner chuẩn:

```powershell
python scripts/run_tests.py
```

Chạy theo nhóm khi cần:

```powershell
pytest tests/unit
pytest tests/integration
pytest tests/e2e_mock
```

Kiểm tra syntax/import và whitespace diff:

```powershell
python -m compileall -q src scripts tests
git diff --check
```

Các test mock không được thay thế cho capture/OCR/monitor validation trên đúng máy và đúng geometry.

## 13. Build ứng dụng Windows portable

Build dạng one-folder:

```powershell
python scripts/build_windows_app.py --clean --onedir
```

Build và tạo ZIP:

```powershell
python scripts/build_windows_app.py --clean --onedir --zip
```

Smoke test package, không chạy live workflow:

```powershell
python scripts/smoke_packaged_app.py --app-dir ".\dist\FC Auto Live BUY"
```

Chạy app đã đóng gói:

```powershell
& ".\dist\FC Auto Live BUY\FC Auto Live BUY.exe"
```

CLI helper trong package:

```powershell
& ".\dist\FC Auto Live BUY\FC Auto Live BUY CLI.exe" --fc-auto-cli run-live-buy-workflow --dry-run-info
& ".\dist\FC Auto Live BUY\FC Auto Live BUY CLI.exe" --fc-auto-cli run-live-sell-workflow --dry-run-info
& ".\dist\FC Auto Live BUY\FC Auto Live BUY CLI.exe" --fc-auto-cli inspect-game-geometry --help
```

Phải copy/ZIP toàn bộ thư mục `dist/FC Auto Live BUY`, không di chuyển riêng file `.exe`. Xem thêm [docs/12_build_release.md](docs/12_build_release.md).

## 14. File output và cách đọc nhanh

| Loại | Vị trí mặc định |
|---|---|
| Event log | `exports/logs/` |
| Price-read journal | `exports/logs/` |
| Result JSON | `exports/diagnostics/` |
| OCR debug failure | `exports/diagnostics/` |
| Capture/crop | `exports/captures/` hoặc output đã chỉ định |
| Profile overlay/report | `exports/diagnostics/fixed_profile_validation/` |

Các event quan trọng khi đọc log BUY:

- `PROFILE_AUTO_DETECTED`, `PROFILE_GEOMETRY_APPROVED`: profile/geometry được chấp nhận.
- `MAX_PRICE_DECISION_READ_ACCEPTED`: OCR max price hợp lệ.
- `RESET_CANDIDATE_VALIDATED`: thay đổi giá vượt qua ratio validation.
- `SUBMISSION_INTENT_RECORDED`: intent đã ghi trước confirm.
- `BUY_CONFIRM_CLICKED`: confirm thật đã được thực thi đúng một lần.
- Kết quả post-submit cho biết đã xác minh được order row hay chưa.

Không đồng nhất `BUY_CONFIRM_CLICKED` với `SUCCESS`: submit có thể đã xảy ra nhưng bước xác minh sau đó thất bại. Khi gặp trạng thái submitted-but-not-verified, không chạy lại Execute theo phản xạ; hãy kiểm tra game và result JSON trước.

Các event quan trọng khi đọc log SELL:

- `MIN_PRICE_DECISION_READ_ACCEPTED`: OCR min price bằng digit-template đã được chấp nhận.
- `RESET_CANDIDATE_VALIDATED`: giá SELL thay đổi và ratio đã vượt qua validation.
- `RESET_MIN_PRICE_CLICKED`: `sell.min_price_click` đã được thực thi đúng một lần.
- `SUBMISSION_INTENT_RECORDED`: intent SELL đã được ghi trước confirm.
- `SELL_CONFIRM_CLICKED`: confirm SELL thật đã được thực thi đúng một lần.
- `ORDER_ROW_READ_ACCEPTED` / `ORDER_ROW_READ_FAILED`: kết quả từng lần đọc trực tiếp first row.
- `SUBMIT_FAST_TIMING_SUMMARY`: tổng hợp timing của fast path nếu được bật.

Trong result JSON SELL, xem `metadata.price_read_summary` để đọc toàn cảnh run; xem
`metadata.submit_timing` cho các mốc reset/min-price/confirm/post-verify và
`metadata.submit_fast_timing` cho từng khoảng thời gian nhỏ của fast path. `metadata.adaptive_pacing`
và `metadata.timeout_recovery` cho biết số iteration fast/slow, số lần reload và số blind cancel đã
được chặn. Tương tự BUY, `SELL_CONFIRM_CLICKED` không đồng nghĩa kết quả cuối đã được xác minh.

## 15. Xử lý lỗi thường gặp

### `PROFILE_AUTO_DETECT_FAILED` hoặc không tìm thấy profile

1. Chạy Normalize.
2. Chạy Inspect Geometry.
3. Kiểm tra Windows scale và physical client size.
4. Không ép profile 1920 chạy trên client 1600 hoặc ngược lại.

### Profile match bằng tolerance

Dung sai chỉ xử lý sai số đo nhỏ, ví dụ `1600x901` chọn canonical `1600x900`. Tọa độ vẫn là tọa độ canonical, không scale runtime. Execute chỉ tiếp tục nếu profile/capability cần thiết đã validated.

### OCR không đọc được giá decimal hoặc M

1. Kiểm tra thư mục template có `M` và `dot`.
2. Kiểm tra tên/nhãn trong `labels.csv`.
3. Chạy single-image recognition.
4. Chạy benchmark đúng geometry và confidence registry.
5. Xem debug failures; không hạ threshold tuỳ tiện để ép pass.

### UI treo hoặc process không dừng

1. Nhấn Stop một lần.
2. Dùng `Alt+S` để Emergency Stop subprocess do UI quản lý.
3. Chờ terminate/kill sequence hoàn tất.
4. Kiểm tra tab Logs và event cuối cùng.
5. Nhớ rằng dừng process không thể thu hồi click đã gửi tới game.

### Reset window hết giờ mà không có reset

Workflow phải kết thúc an toàn, không submit. Kiểm tra `stop_reason`, event log và giới hạn `max-monitor-seconds`/`max-iterations`. Không thêm submit token vào Monitor-Test để thử khắc phục.

## 16. Checklist trước mỗi BUY/SELL Execute

- [ ] FC Online đã mở đúng trang Favorite.
- [ ] UI/PowerShell đang chạy Administrator.
- [ ] Row, reset start/end và success quantity đúng.
- [ ] Normalize thành công.
- [ ] Inspect Profile thành công và capability của workflow đã chọn là validated.
- [ ] Geometry/profile/template đúng màn hình hiện tại.
- [ ] Monitor-Test gần nhất không có false read/false reset.
- [ ] Execute Safety đã được đọc và xác nhận thủ công.
- [ ] UI không che vùng OCR/click hoặc đã chọn minimize.
- [ ] `Alt+S` sẵn sàng.
- [ ] Hiểu rằng Execute có thể gửi một lệnh BUY/SELL thật và không thể hoàn tác.

## 17. Nguyên tắc khi thêm profile/template mới

1. Capture trước, không click.
2. Cập nhật template theo đúng geometry.
3. Cập nhật `labels.csv` khớp chính xác tên ảnh và giá mong đợi.
4. Benchmark offline.
5. Chạy Monitor-Test diagnostic có giới hạn.
6. Review log/crop/false reset.
7. Chỉ sau đó mới đánh dấu capability validated.
8. Không dùng runtime scaling, source OCR fallback hoặc hạ safety gate để bù cho profile/template chưa chuẩn.
