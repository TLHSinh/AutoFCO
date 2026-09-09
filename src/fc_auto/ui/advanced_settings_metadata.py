from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class AdvancedSettingMetadata:
    """User-facing metadata for one unchanged live BUY CLI setting."""

    key: str
    flag: str
    category: str
    label_vi: str
    label_en: str
    description_vi: str
    description_en: str
    unit: str = ""

    def label(self, language: str) -> str:
        return self.label_vi if language == "vi" else self.label_en

    def tooltip(self, language: str) -> str:
        description = self.description_vi if language == "vi" else self.description_en
        unit_label = (
            f"Đơn vị: {self.unit}." if language == "vi" else f"Unit: {self.unit}."
        ) if self.unit else ""
        flag_label = "Cờ CLI" if language == "vi" else "CLI flag"
        return "\n".join(part for part in (description, unit_label, f"{flag_label}: {self.flag}") if part)


def _setting(
    key: str,
    flag: str,
    category: str,
    label_vi: str,
    label_en: str,
    description_vi: str,
    description_en: str,
    unit: str = "",
) -> AdvancedSettingMetadata:
    return AdvancedSettingMetadata(
        key=key,
        flag=flag,
        category=category,
        label_vi=label_vi,
        label_en=label_en,
        description_vi=description_vi,
        description_en=description_en,
        unit=unit,
    )


ADVANCED_SETTINGS: dict[str, AdvancedSettingMetadata] = {
    item.key: item
    for item in (
        _setting(
            "title_contains", "--title-contains", "window",
            "Tiêu đề cửa sổ game", "Game Window Title",
            "Chỉ cho phép workflow nhắm tới cửa sổ có tiêu đề chứa giá trị này. Đây là một phần của kiểm tra an toàn cửa sổ.",
            "Only allows the workflow to target a window whose title contains this value. This is part of window safety validation.",
        ),
        _setting(
            "reset_ratio_min", "--reset-ratio-min", "reset",
            "Tỷ lệ reset tối thiểu", "Minimum Reset Ratio",
            "Ngưỡng dưới của CurrentMaxPrice / LastMaxPrice. Range hẹp lọc chặt hơn nhưng có thể loại biến động hợp lệ.",
            "Lower bound for CurrentMaxPrice / LastMaxPrice. A narrower range filters more strictly but may reject a valid price movement.",
        ),
        _setting(
            "reset_ratio_max", "--reset-ratio-max", "reset",
            "Tỷ lệ reset tối đa", "Maximum Reset Ratio",
            "Ngưỡng trên của CurrentMaxPrice / LastMaxPrice. Range rộng chịu được biến động lớn hơn nhưng giảm khả năng lọc context bất thường.",
            "Upper bound for CurrentMaxPrice / LastMaxPrice. A wider range accepts larger changes but filters abnormal context less strictly.",
        ),
        _setting(
            "max_iterations_monitor", "--max-iterations", "monitoring",
            "Số vòng chạy thử tối đa", "Monitor Iteration Limit",
            "Giới hạn số vòng Monitor-Test. Giá trị lớn hơn theo dõi lâu hơn; UI hiện yêu cầu số dương cho Monitor-Test.",
            "Limits Monitor-Test iterations. Larger values monitor longer; the UI currently requires a positive value for Monitor-Test.",
            "vòng",
        ),
        _setting(
            "after_row_select_ms", "--after-row-select-ms", "action_timing",
            "Độ trễ sau khi chọn cầu thủ", "Delay After Player Selection",
            "Chờ UI cập nhật đúng cầu thủ sau khi chọn dòng. Thấp hơn nhanh hơn nhưng tăng nguy cơ đọc context cũ hoặc sai cầu thủ; cao hơn ổn định hơn.",
            "Waits for the selected player context to settle. Lower is faster but increases stale or wrong-player risk; higher is more stable.",
            "ms",
        ),
        _setting(
            "after_open_click_ms", "--after-open-click-ms", "action_timing",
            "Độ trễ sau khi mở BUY", "Delay After Opening BUY",
            "Chờ sau khi click mở BUY trước khi đọc giá. Thấp hơn phản ứng nhanh hơn nhưng có thể lỗi khi UI game chưa tải xong; cao hơn ổn định hơn.",
            "Waits after opening BUY before reading price. Lower improves speed but may fail before the game UI settles; higher improves stability.",
            "ms",
        ),
        _setting(
            "after_cancel_click_ms", "--after-cancel-click-ms", "action_timing",
            "Độ trễ sau khi hủy BUY", "Delay After Cancelling BUY",
            "Chờ sau khi đóng BUY trước thao tác tiếp theo. Thấp hơn nhanh hơn; cao hơn giúp trang yêu thích ổn định lại.",
            "Waits after closing BUY before the next action. Lower is faster; higher gives the favorite page more time to settle.",
            "ms",
        ),
        _setting(
            "after_max_price_click_ms", "--after-max-price-click-ms", "action_timing",
            "Độ trễ sau khi chọn giá tối đa", "Delay After Maximum Price Click",
            "Timing thông thường sau click giá tối đa. Submit-fast có timing riêng; giảm quá thấp có thể kém chịu UI lag.",
            "Normal delay after selecting maximum price. Submit-fast has a separate delay; very low values reduce tolerance to UI lag.",
            "ms",
        ),
        _setting(
            "after_confirm_click_ms", "--after-confirm-click-ms", "action_timing",
            "Độ trễ sau khi xác nhận", "Delay After Confirm",
            "Chờ sau confirm trước bước tiếp theo. Không thay đổi số lần confirm và không tạo confirm retry.",
            "Waits after confirmation before the next step. It does not change click count or add a confirmation retry.",
            "ms",
        ),
        _setting(
            "post_submit_reopen_delay_ms", "--post-submit-reopen-delay-ms", "verification",
            "Độ trễ mở lại BUY để kiểm tra", "Post-submit Reopen Delay",
            "Chờ trước khi mở lại BUY để kiểm tra kết quả. Thấp hơn nhanh hơn; cao hơn cho game thêm thời gian cập nhật lệnh.",
            "Waits before reopening BUY for verification. Lower is faster; higher gives the game more time to update the order.",
            "ms",
        ),
        _setting(
            "post_submit_verify_timeout_ms", "--post-submit-verify-timeout-ms", "verification",
            "Thời gian kiểm tra sau submit", "Post-submit Verification Timeout",
            "Thời gian tối đa dành cho kiểm tra dòng lệnh sau submit. Hết thời gian sẽ dừng an toàn theo logic hiện tại.",
            "Maximum time for order-row verification after submit. Expiry follows the existing safe stop behavior.",
            "ms",
        ),
        _setting(
            "post_submit_verify_poll_ms", "--post-submit-verify-poll-ms", "verification",
            "Chu kỳ kiểm tra sau submit", "Post-submit Verification Poll",
            "Khoảng cách giữa các lần kiểm tra kết quả. ambiguous values are not accepted by changing this timing.",
            "Interval between verification polls. Changing it does not make ambiguous results acceptable.",
            "ms",
        ),
        _setting(
            "order_row_ocr_retry_limit", "--order-row-ocr-retry-limit", "verification",
            "Số lần đọc lại dòng lệnh", "Order-row OCR Retry Limit",
            "Số lần OCR tối đa cho dòng lệnh xác minh. Tăng giúp chịu UI lag hơn nhưng kéo dài verification.",
            "Maximum OCR attempts for the verification order row. Higher values tolerate lag but extend verification.",
            "lần",
        ),
        _setting(
            "order_row_ocr_retry_delay_ms", "--order-row-ocr-retry-delay-ms", "verification",
            "Độ trễ đọc lại dòng lệnh", "Order-row OCR Retry Delay",
            "Khoảng chờ giữa các lần OCR dòng lệnh. Thấp hơn poll nhanh hơn; cao hơn cho UI thêm thời gian cập nhật.",
            "Wait between order-row OCR attempts. Lower polls faster; higher gives the UI more time to update.",
            "ms",
        ),
        _setting(
            "buy_window_open_timeout_ms", "--buy-window-open-timeout-ms", "ocr_loop",
            "Thời gian chờ mở BUY tối đa", "BUY Window Open Timeout",
            "Thời gian tối đa chờ BUY sẵn sàng. Timeout vẫn đi qua recovery an toàn và không cho phép blind cancel.",
            "Maximum wait for BUY readiness. Timeout still uses safe recovery and never enables a blind cancel.",
            "ms",
        ),
        _setting(
            "ocr_retry_delay_ms", "--ocr-retry-delay-ms", "ocr_loop",
            "Độ trễ giữa các lần OCR thử lại", "OCR Retry Delay",
            "Khoảng chờ giữa các lần đọc OCR. Thấp hơn phản ứng nhanh hơn; cao hơn giúp UI có thời gian ổn định.",
            "Wait between OCR attempts. Lower reacts faster; higher gives the UI more time to settle.",
            "ms",
        ),
        _setting(
            "loop_delay_ms", "--loop-delay-ms", "ocr_loop",
            "Độ trễ giữa các vòng", "Loop Delay",
            "Delay bổ sung giữa các vòng monitoring. 0 không thêm delay nhân tạo theo semantics hiện tại.",
            "Additional delay between monitoring loops. Under current semantics, 0 adds no artificial delay.",
            "ms",
        ),
        _setting(
            "adaptive_pacing_enabled", "--adaptive-pacing-enabled", "adaptive",
            "Bật nhịp thích ứng", "Enable Adaptive Pacing",
            "Luân phiên các vòng timing nhanh và chậm. Không nhân các timing safety foreground/reset-window.",
            "Alternates fast and slow timing cycles. Foreground and reset-window safety timings are not multiplied.",
        ),
        _setting(
            "adaptive_pacing_fast_iterations", "--adaptive-pacing-fast-iterations", "adaptive",
            "Số vòng nhanh", "Fast Iterations",
            "Số vòng dùng timing gốc trước chu kỳ chậm.", "Number of base-timing loops before the slow cycle.", "vòng",
        ),
        _setting(
            "adaptive_pacing_slow_iterations", "--adaptive-pacing-slow-iterations", "adaptive",
            "Số vòng chậm", "Slow Iterations",
            "Số vòng dùng timing đã nhân slowdown trước khi trở lại nhanh.", "Number of slowed loops before returning to fast timing.", "vòng",
        ),
        _setting(
            "adaptive_pacing_slowdown_percent", "--adaptive-pacing-slowdown-percent", "adaptive",
            "Mức làm chậm", "Slowdown Percentage",
            "Phần trăm nhân timing trong slow mode. Ví dụ 250 nghĩa khoảng 250% timing gốc.",
            "Timing multiplier in slow mode. For example, 250 means about 250% of base timing.", "%",
        ),
        _setting(
            "timeout_recovery_anchor_row_index", "--timeout-recovery-anchor-row-index", "recovery",
            "Dòng neo phục hồi", "Recovery Anchor Row",
            "Dòng trung gian dùng để làm mới context trước khi quay lại dòng cầu thủ mục tiêu.",
            "Intermediate row used to refresh context before returning to the target player row.",
        ),
        _setting(
            "timeout_recovery_anchor_row_delay_ms", "--timeout-recovery-anchor-row-delay-ms", "recovery",
            "Độ trễ tại dòng neo", "Anchor Row Delay",
            "Chờ sau khi chọn dòng neo. Thấp hơn nhanh hơn; cao hơn giúp context tải ổn định.",
            "Wait after selecting the anchor row. Lower is faster; higher gives context more time to settle.", "ms",
        ),
        _setting(
            "timeout_recovery_target_row_delay_ms", "--timeout-recovery-target-row-delay-ms", "recovery",
            "Độ trễ khi trở lại dòng mục tiêu", "Target Row Delay",
            "Chờ sau khi quay lại dòng cầu thủ đã cấu hình trước khi tiếp tục workflow.",
            "Wait after returning to the configured player row before continuing.", "ms",
        ),
        _setting(
            "timeout_recovery_max_attempts", "--timeout-recovery-max-attempts", "recovery",
            "Số lần phục hồi tối đa", "Maximum Recovery Attempts",
            "Giới hạn số lần row reload trước khi abort an toàn. Tăng giúp chịu lag hơn nhưng kéo dài thời gian chờ.",
            "Limits row reload attempts before a safe abort. Higher tolerates lag but extends waiting.", "lần",
        ),
        _setting(
            "row_reload_on_reset_candidate_rejected", "--row-reload-on-reset-candidate-rejected", "recovery",
            "Tải lại dòng khi reset bị loại", "Reload Row After Rejected Reset",
            "Làm mới favorite-row context sau reset candidate không hợp lệ; không submit candidate bị loại.",
            "Refreshes favorite-row context after an invalid reset candidate; a rejected candidate is never submitted.",
        ),
        _setting(
            "foreground_acquire_timeout_ms", "--foreground-acquire-timeout-ms", "foreground",
            "Thời gian chờ foreground", "Foreground Acquire Timeout",
            "Thời gian tối đa chờ FC Online trở thành foreground. Đây là timing safety và không nên giảm tùy tiện.",
            "Maximum wait for FC Online to become foreground. This is safety timing and should not be reduced casually.", "ms",
        ),
        _setting(
            "foreground_poll_ms", "--foreground-poll-ms", "foreground",
            "Chu kỳ kiểm tra foreground", "Foreground Poll Interval",
            "Khoảng cách giữa các lần kiểm tra cửa sổ foreground. Đây là kiểm tra safety trước click.",
            "Interval between foreground-window checks. This is a safety check before clicks.", "ms",
        ),
        _setting(
            "foreground_stable_ms", "--foreground-stable-ms", "foreground",
            "Thời gian foreground ổn định", "Foreground Stable Time",
            "Khoảng thời gian FC Online phải giữ foreground ổn định trước click. Thấp hơn giảm tolerance với focus thay đổi.",
            "Time FC Online must remain stably foreground before a click. Lower values reduce tolerance to focus changes.", "ms",
        ),
        _setting(
            "submit_fast_after_max_price_click_ms", "--submit-fast-after-max-price-click-ms", "submit_fast",
            "Độ trễ submit nhanh", "Submit-fast Delay",
            "Chờ riêng của fast path sau click giá tối đa. Giảm latency nhưng giá trị thấp giảm tolerance đối với UI lag.",
            "Fast-path wait after the maximum-price click. Lower latency also reduces tolerance to UI lag.", "ms",
        ),
        _setting(
            "submit_fast_path", "--submit-fast-path", "submit_fast",
            "Bật submit nhanh", "Enable Submit-fast Path",
            "Tối ưu critical submit path nhưng vẫn giữ token, preflight, click guards và single-submit invariant.",
            "Optimizes the critical submit path while retaining tokens, preflight, click guards, and the single-submit invariant.",
        ),
        _setting(
            "submit_fast_force_fast_timing", "--submit-fast-force-fast-timing", "submit_fast",
            "Buộc timing nhanh sau reset", "Force Fast Timing After Reset",
            "Không cho adaptive slow mode nhân delay critical sau reset. Monitoring pacing vẫn giữ nguyên.",
            "Prevents adaptive slow mode from multiplying the critical post-reset delay. Monitoring pacing remains unchanged.",
        ),
        _setting(
            "submit_fast_defer_noncritical_flush", "--submit-fast-defer-noncritical-flush", "submit_fast",
            "Hoãn flush không quan trọng", "Defer Noncritical Flushes",
            "Dời các flush không critical ra sau confirm; SUBMISSION_INTENT_RECORDED vẫn xảy ra trước confirm.",
            "Moves noncritical flushes after confirm; SUBMISSION_INTENT_RECORDED still occurs before confirmation.",
        ),
        _setting(
            "submit_fast_precompute_static_prechecks", "--submit-fast-precompute-static-prechecks", "submit_fast",
            "Tính trước kiểm tra tĩnh", "Precompute Static Prechecks",
            "Chuẩn bị sớm các kiểm tra tĩnh; mọi kiểm tra động vẫn chạy ngay trước confirm.",
            "Prepares static checks early; every dynamic check still runs immediately before confirmation.",
        ),
        _setting(
            "submit_fast_skip_confirm_button_ready", "--submit-fast-skip-confirm-button-ready", "submit_fast",
            "Bỏ kiểm tra nút xác nhận sẵn sàng", "Skip Confirm Readiness Check",
            "Bỏ riêng confirm_button_ready theo opt-in. Giảm latency nhưng giảm tolerance với UI lag; các guard khác vẫn bắt buộc.",
            "Explicitly skips only confirm_button_ready. It reduces latency and UI-lag tolerance; all other guards remain required.",
        ),
        _setting(
            "allow_submit_fast_readiness_skip_under_50ms", "--allow-submit-fast-readiness-skip-under-50ms", "submit_fast",
            "Cho phép readiness skip dưới 50 ms", "Allow Readiness Skip Below 50 ms",
            "Xác nhận rủi ro khi vừa skip readiness vừa dùng delay dưới 50 ms. Không bỏ bất kỳ click guard nào.",
            "Acknowledges the risk of skipping readiness with a delay below 50 ms. It does not bypass any click guard.",
        ),
    )
}


GROUP_LABELS: dict[str, tuple[str, str]] = {
    "reset": ("Phát hiện reset", "Reset Detection"),
    "action_timing": ("Timing thao tác", "Action Timing"),
    "verification": ("Kiểm tra sau submit", "Post-submit Verification"),
    "ocr_loop": ("Timeout và vòng OCR", "Timeout and OCR Loop"),
    "adaptive": ("Nhịp thích ứng", "Adaptive Pacing"),
    "recovery": ("Phục hồi favorite row", "Favorite-row Recovery"),
    "foreground": ("An toàn foreground", "Foreground Safety"),
    "submit_fast": ("Submit nhanh", "Fast Submit"),
}


def setting_metadata(key: str) -> AdvancedSettingMetadata:
    return ADVANCED_SETTINGS[key]


def group_label(category: str, language: str) -> str:
    vi, en = GROUP_LABELS[category]
    return vi if language == "vi" else en
