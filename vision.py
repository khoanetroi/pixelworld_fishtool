"""
vision.py — Screen capture and computer vision helpers.

Uses mss for fast localized screenshots and OpenCV for
HSV color filtering, contour detection, and coordinate extraction.

3-BOX SYSTEM:
  - MINIGAME_AREA: Scanned for bite detection + minigame bar tracking
  - STRIKE_AREA:   Scanned for strike text + lure icons
  - PULL_AREA:     Scanned for pull bar progress (orange dots)

PERFORMANCE:
  - Dedicated capture thread feeds a shared frame buffer (no blocking)
  - Temporal EMA smoothing on fish_x để loại bỏ nhấp nhả
"""

import cv2
import numpy as np
import threading
import time
import mss
import mss.tools

import config
import diagnostics

# ──────────────────────────────────────────────
#  Thread-local mss instance (Windows fix)
# ──────────────────────────────────────────────
_thread_local = threading.local()

def get_sct():
    if not hasattr(_thread_local, "sct"):
        _thread_local.sct = mss.mss()
    return _thread_local.sct


def grab_region(roi: dict) -> np.ndarray:
    sct = get_sct()
    raw = sct.grab(roi)
    frame = np.array(raw)[:, :, :3]
    return frame


def grab_full_screen() -> np.ndarray:
    sct = get_sct()
    monitor = sct.monitors[config.MONITOR_INDEX]
    return grab_region(monitor)


def _apply_hsv_mask(frame: np.ndarray,
                    lower: np.ndarray,
                    upper: np.ndarray) -> np.ndarray:
    hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)
    mask = cv2.inRange(hsv, lower, upper)
    return mask


# ──────────────────────────────────────────────
#  DEDICATED CAPTURE THREAD
# ──────────────────────────────────────────────
_frame_lock = threading.Lock()
_latest_frame: np.ndarray | None = None
_latest_frame_time: float = 0.0
_capture_running = False
_capture_thread: threading.Thread | None = None


def start_capture_thread():
    global _capture_running, _capture_thread
    if _capture_running:
        return
    _capture_running = True

    def _capture_loop():
        sct = mss.mss()
        while _capture_running:
            try:
                raw = sct.grab(config.MINIGAME_AREA)
                frame = np.array(raw)[:, :, :3]
                t = time.perf_counter()
                with _frame_lock:
                    global _latest_frame, _latest_frame_time
                    _latest_frame = frame
                    _latest_frame_time = t
            except Exception:
                pass
            time.sleep(0.002)

    _capture_thread = threading.Thread(target=_capture_loop, daemon=True, name="MinigameCaptureThread")
    _capture_thread.start()


def stop_capture_thread():
    global _capture_running
    _capture_running = False


def get_latest_frame() -> tuple[np.ndarray | None, float]:
    with _frame_lock:
        return _latest_frame, _latest_frame_time


# ──────────────────────────────────────────────
#  TEMPORAL FISH SMOOTHER
# ──────────────────────────────────────────────
_smooth_fish_x: float | None = None
_lost_frames_count: int = 0
_SMOOTH_ALPHA = 0.85


def _smooth_update(raw_x: float | None) -> float | None:
    global _smooth_fish_x, _lost_frames_count
    
    if raw_x is None:
        _lost_frames_count += 1
        if _lost_frames_count <= config.LOST_TRACK_MAX_FRAMES:
            return _smooth_fish_x # Hold last position
        return None
    
    _lost_frames_count = 0
    if _smooth_fish_x is None:
        _smooth_fish_x = raw_x
    else:
        _smooth_fish_x = _SMOOTH_ALPHA * raw_x + (1.0 - _SMOOTH_ALPHA) * _smooth_fish_x
    return _smooth_fish_x


def reset_smoother():
    global _smooth_fish_x, _lost_frames_count
    _smooth_fish_x = None
    _lost_frames_count = 0


# ──────────────────────────────────────────────
#  DETECTIONS (BITE, STRIKE, LURE, BUTTONS)
# ──────────────────────────────────────────────

def detect_minigame_active(frame: np.ndarray | None = None) -> bool:
    if frame is None:
        frame = grab_region(config.MINIGAME_AREA)
    mask = _apply_hsv_mask(frame, config.BAR_COLOR_LOWER, config.BAR_COLOR_UPPER)
    count = cv2.countNonZero(mask)
    return count > config.MINIGAME_DETECT_THRESHOLD

def detect_bite(frame: np.ndarray | None = None) -> bool:
    return detect_minigame_active(frame)

def detect_strike(frame: np.ndarray | None = None) -> bool:
    if frame is None: frame = grab_region(config.STRIKE_AREA)
    mask = _apply_hsv_mask(frame, config.STRIKE_COLOR_LOWER, config.STRIKE_COLOR_UPPER)
    kernel = np.ones((2, 2), np.uint8)
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, kernel)
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, kernel)
    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    area = cv2.contourArea(max(contours, key=cv2.contourArea)) if contours else 0
    return area > config.STRIKE_THRESHOLD

def find_lure_position() -> tuple | None:
    frame = grab_region(config.STRIKE_AREA)
    mask = _apply_hsv_mask(frame, config.LURE_COLOR_LOWER, config.LURE_COLOR_UPPER)
    if cv2.countNonZero(mask) < config.LURE_THRESHOLD: return None
    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    valid = [c for c in contours if cv2.contourArea(c) >= config.LURE_MIN_CONTOUR_AREA]
    if not valid: return None
    largest = max(valid, key=cv2.contourArea)
    M = cv2.moments(largest)
    if M["m00"] == 0: return None
    return config.STRIKE_AREA["left"] + int(M["m10"]/M["m00"]), config.STRIKE_AREA["top"] + int(M["m01"]/M["m00"])

def find_take_fish_button() -> tuple | None:
    frame = grab_region(config.TAKE_FISH_ROI)
    mask = _apply_hsv_mask(frame, config.TAKE_FISH_COLOR_LOWER, config.TAKE_FISH_COLOR_UPPER)
    if cv2.countNonZero(mask) < config.TAKE_FISH_THRESHOLD: return None
    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if not contours: return None
    M = cv2.moments(max(contours, key=cv2.contourArea))
    if M["m00"] == 0: return None
    return config.TAKE_FISH_ROI["left"] + int(M["m10"]/M["m00"]), config.TAKE_FISH_ROI["top"] + int(M["m01"]/M["m00"])

def detect_pull_bar_full(frame: np.ndarray | None = None) -> bool:
    if frame is None: frame = grab_region(config.PULL_AREA)
    mask = _apply_hsv_mask(frame, config.PULL_COLOR_LOWER, config.PULL_COLOR_UPPER)
    return cv2.countNonZero(mask) > config.PULL_THRESHOLD

def get_fish_direction(mask: np.ndarray, fish_box: tuple) -> int:
    if not fish_box: return 0
    fx, fy, fw, fh = fish_box
    if fw < 10: return 0
    roi = mask[fy:fy+fh, fx:fx+fw]
    mid = fw // 2
    lp, rp = cv2.countNonZero(roi[:, :mid]), cv2.countNonZero(roi[:, mid:])
    if rp > lp * 1.1: return 1
    elif lp > rp * 1.1: return -1
    return 0

# ──────────────────────────────────────────────
#  REBUILT MINIGAME TRACKING (Shadow-Anchor)
# ──────────────────────────────────────────────

def get_fish_and_bar_x(frame: np.ndarray | None = None) -> tuple:
    """
    Returns: (smooth_center_x, fish_l, fish_r, bar_x, fish_dir)
    """
    if _capture_running:
        buffered_frame, _ = get_latest_frame()
        if buffered_frame is not None:
            frame = buffered_frame

    if frame is None:
        frame = grab_region(config.MINIGAME_AREA)

    h_region, w_region = frame.shape[:2]
    
    # Dùng 1 khung hình chung để map mask cho chuẩn (35% -> 85%)
    cy1, cy2 = int(h_region * 0.35), int(h_region * 0.85)
    frame_wide = frame[cy1:cy2, :]
    hsv_wide = cv2.cvtColor(frame_wide, cv2.COLOR_BGR2HSV)

    # 1. NHẬN DIỆN THANH BAR (Mốc tọa độ)
    bar_mask = cv2.inRange(hsv_wide, config.BAR_COLOR_LOWER, config.BAR_COLOR_UPPER)
    bar_mask_clean = cv2.morphologyEx(bar_mask, cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8))
    
    bar_contours, _ = cv2.findContours(bar_mask_clean, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    bar_x_raw, bar_l, bar_r = None, None, None
    valid_bar_cnts = []
    if bar_contours:
        valid_bar_cnts = [c for c in bar_contours if cv2.contourArea(c) > 20]
        if valid_bar_cnts:
            xs  = [cv2.boundingRect(c)[0] for c in valid_bar_cnts]
            xrs = [cv2.boundingRect(c)[0] + cv2.boundingRect(c)[2] for c in valid_bar_cnts]
            bar_l, bar_r = min(xs), max(xrs)
            bar_x_raw = (bar_l + bar_r) // 2

    # 2. MASK CÁ XANH
    green_fish_mask = np.zeros_like(bar_mask_clean)
    if bar_x_raw is not None and valid_bar_cnts:
        inner_l, inner_r = bar_l + 12, bar_r - 12
        if inner_r > inner_l:
            green_pix = cv2.inRange(hsv_wide, config.BAR_COLOR_LOWER, config.BAR_COLOR_UPPER)
            green_fish_mask[:, inner_l:inner_r] = green_pix[:, inner_l:inner_r]

    # 3. MASK CÁ ĐEN/ĐỎ
    mask_black = cv2.inRange(hsv_wide, config.FISH_COLOR_LOWER, config.FISH_COLOR_UPPER)
    red1 = cv2.inRange(hsv_wide, config.FISH_RED_LOWER_1, config.FISH_RED_UPPER_1)
    red2 = cv2.inRange(hsv_wide, config.FISH_RED_LOWER_2, config.FISH_RED_UPPER_2)
    dark_mask = cv2.bitwise_or(mask_black, cv2.bitwise_or(red1, red2))
    
    if valid_bar_cnts:
        for c in valid_bar_cnts:
            bx, by, bw, bh = cv2.boundingRect(c)
            # Blank out precise bracket locations to prevent tracking UI shadow
            cv2.rectangle(dark_mask, (bx - 8, 0), (bx + bw + 8, cy2 - cy1), 0, -1)

    # 4. KẾT HỢP HAI CODE (Unified Blobbing with Geometric Amputation)
    # Hợp nhất để con cá luôn là 1 khối duy nhất dù nằm nửa trong nửa ngoài -> triệt tiêu lỗi A-D spam
    combined_fish = cv2.bitwise_or(green_fish_mask, dark_mask)
    
    # BƯỚC 1: Đổ keo dán (MORPH_CLOSE) để nối phần xanh và đen nứt nhau do viền bar cắt.
    combined_fish = cv2.morphologyEx(combined_fish, cv2.MORPH_CLOSE, np.ones((3, 25), np.uint8))
    
    # BƯỚC 2: Học lại code Cũ (MORPH_OPEN ngang 8x2)
    # Bước này CỰC KỲ QUAN TRỌNG: Nó chặt đứt phần đuôi mỏng dẹt của cá đen,
    # chỉ giữ lại phần Thân + Đầu béo chóp (giống hệt code cá Xanh lúc trước).
    # Từ đó tâm bx + bw//2 sẽ thụt về đúng vị trí như "code cũ" bạn muốn.
    combined_fish = cv2.morphologyEx(combined_fish, cv2.MORPH_OPEN, np.ones((8, 2), np.uint8))

    fish_x_raw, fish_l, fish_r, fish_box, fish_dir = None, None, None, None, 0
    fish_cnts, _ = cv2.findContours(combined_fish, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    
    if fish_cnts:
        f_cands = [c for c in fish_cnts if cv2.contourArea(c) > 10 and cv2.boundingRect(c)[2] < 100]
        if f_cands:
            largest = max(f_cands, key=cv2.contourArea)
            bx, by, bw, bh = cv2.boundingRect(largest)
            fish_dir = get_fish_direction(combined_fish, (bx, by, bw, bh))
            
            # Tính toán Tâm Cơ Bản (Geometric Center)
            base_x = bx + bw // 2
            
            # Nhích mạnh 25% chiều rộng thân về phía Đầu Cá (Head Tracking)
            # Tăng từ 15% lên 25% để ôm sát phần đầu hơn nữa theo yêu cầu.
            offset = int(bw * 0.25)
            if fish_dir == 1:
                fish_x_raw = base_x + offset  # Cá quay phải -> Đầu bên phải
            elif fish_dir == -1:
                fish_x_raw = base_x - offset  # Cá quay trái -> Đầu bên trái
            else:
                fish_x_raw = base_x
            
            fish_l, fish_r = bx, bx + bw
            fish_box = (bx, by + cy1, bw, bh)

    # 4. EMA & DIAGNOSTICS
    final_smooth = _smooth_update(fish_x_raw)
    smooth_x = int(final_smooth) if final_smooth is not None else None

    bar_x_out = int(bar_x_raw) if bar_x_raw is not None else None

    abs_fish_box = None
    if fish_box:
        fbx, fby, fbw, fbh = fish_box
        abs_fish_box = (fbx + config.MINIGAME_AREA["left"], fby + config.MINIGAME_AREA["top"], fbw, fbh)

    abs_f  = (smooth_x  + config.MINIGAME_AREA["left"]) if smooth_x  is not None else 0
    abs_fl = (fish_l    + config.MINIGAME_AREA["left"]) if fish_l    is not None else 0
    abs_fr = (fish_r    + config.MINIGAME_AREA["left"]) if fish_r    is not None else 0
    abs_b  = (bar_x_out + config.MINIGAME_AREA["left"]) if bar_x_out is not None else 0

    diagnostics.send_tracking(abs_f, abs_b, abs_fl, abs_fr, abs_fish_box, fish_dir)

    if config.DEBUG_MINIGAME:
        debug_frame = frame.copy()
        if smooth_x is not None:
             cv2.line(debug_frame, (smooth_x, 0), (smooth_x, h_region), (0,0,255), 3)
        if bar_x_out is not None:
             cv2.line(debug_frame, (bar_x_out, 0), (bar_x_out, h_region), (0,255,0), 2)
        show_debug("Minigame", debug_frame, combined_fish)

    return smooth_x, fish_l, fish_r, bar_x_out, fish_dir


def show_debug(name: str, frame: np.ndarray, mask: np.ndarray) -> None:
    is_minigame = (name == "Minigame")
    if not config.DEBUG_MODE and not (is_minigame and config.DEBUG_MINIGAME): return
    scale = 2
    h, w = frame.shape[:2]
    frame_big = cv2.resize(frame, (w * scale, h * scale), interpolation=cv2.INTER_NEAREST)
    mask_big  = cv2.resize(mask,  (w * scale, h * scale), interpolation=cv2.INTER_NEAREST)
    cv2.imshow(f"{name} - Frame", frame_big)
    cv2.imshow(f"{name} - Mask",  mask_big)
    cv2.waitKey(1)

def cleanup():
    stop_capture_thread()
    cv2.destroyAllWindows()