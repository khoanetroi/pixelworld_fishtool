"""
vision.py — Screen capture and computer vision helpers.

Uses mss for fast localized screenshots and OpenCV for
blue-track localization, dark/green/red fish segmentation,
green net ("net màu xanh") detection, and adaptive alpha-beta motion tracking.

3-BOX SYSTEM:
  - MINIGAME_AREA: Long horizontal blue bar (track + cursor + fish)
  - STRIKE_AREA:   "STRIKE!" bite text above character + lure fallback
  - PULL_AREA:     Green net icon ("net màu xanh") at right end of pull bar
"""

import cv2
import numpy as np
import threading
import time
import mss

import config
import diagnostics

# ──────────────────────────────────────────────
#  Preallocated Morphological Kernels
# ──────────────────────────────────────────────
_K22 = np.ones((2, 2), np.uint8)
_K33 = np.ones((3, 3), np.uint8)
_K55 = np.ones((5, 5), np.uint8)
_K37 = np.ones((3, 7), np.uint8)

_TRACK_BLUE_LOWER = np.array([95, 100, 70])
_TRACK_BLUE_UPPER = np.array([118, 255, 255])
_TRACK_WATER_LOWER = np.array([101, 100, 70])
_TRACK_WATER_UPPER = np.array([118, 255, 245])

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
    return np.array(raw)[:, :, :3]


def grab_full_screen() -> np.ndarray:
    sct = get_sct()
    monitor = sct.monitors[config.MONITOR_INDEX]
    return grab_region(monitor)


def _apply_hsv_mask(frame: np.ndarray,
                    lower: np.ndarray,
                    upper: np.ndarray) -> np.ndarray:
    hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)
    return cv2.inRange(hsv, lower, upper)


# ──────────────────────────────────────────────
#  DEDICATED CAPTURE THREAD (Condition-Notified)
# ──────────────────────────────────────────────
_frame_cond = threading.Condition()
_latest_frame: np.ndarray | None = None
_latest_frame_time: float = 0.0
_latest_frame_seq: int = 0
_capture_running = False
_capture_thread: threading.Thread | None = None


def start_capture_thread():
    global _capture_running, _capture_thread, _latest_frame, _latest_frame_time
    if _capture_running:
        return
    with _frame_cond:
        _latest_frame = None
        _latest_frame_time = 0.0
    _capture_running = True

    def _capture_loop():
        global _latest_frame, _latest_frame_time, _latest_frame_seq
        sct = mss.mss()
        while _capture_running:
            try:
                raw = sct.grab(config.MINIGAME_AREA)
                frame = np.array(raw)[:, :, :3]
                t = time.perf_counter()
                with _frame_cond:
                    _latest_frame = frame
                    _latest_frame_time = t
                    _latest_frame_seq += 1
                    _frame_cond.notify_all()
            except Exception:
                pass
            time.sleep(0.002)

    _capture_thread = threading.Thread(
        target=_capture_loop, daemon=True, name="MinigameCaptureThread"
    )
    _capture_thread.start()


def stop_capture_thread():
    global _capture_running, _capture_thread
    _capture_running = False
    with _frame_cond:
        _frame_cond.notify_all()
    if _capture_thread is not None:
        _capture_thread.join()
        _capture_thread = None


def get_latest_frame():
    with _frame_cond:
        return _latest_frame, _latest_frame_time


def get_next_frame(last_seq: int, timeout: float = 0.015):
    """Wait briefly for a newer frame from capture thread (zero duplicate processing)."""
    with _frame_cond:
        if (_latest_frame is None or _latest_frame_seq == last_seq) and _capture_running:
            _frame_cond.wait(timeout=timeout)
        return _latest_frame, _latest_frame_time, _latest_frame_seq


# ──────────────────────────────────────────────
#  FISH AND BRACKET MOTION TRACKER
# ──────────────────────────────────────────────
class _FishMotionTracker:
    def __init__(self):
        self.reset()

    def reset(self):
        self.pos_x: float | None = None
        self.vel_x: float = 0.0
        self.prev_raw_x: float | None = None
        self.last_fish_t: float | None = None
        self.lost_frames: int = 0
        self.run_start_x: float = 0.0
        self.run_start_t: float = 0.0

        self.bar_vel_x: float = 0.0
        self.prev_bar_x: float | None = None
        self.last_bar_t: float | None = None

    def update_bar(self, bar_x: float | None, now: float) -> float:
        if bar_x is None:
            self.bar_vel_x *= 0.5
            return self.bar_vel_x

        if self.last_bar_t is None:
            self.last_bar_t = now
            self.prev_bar_x = bar_x
            return 0.0
        dt = now - self.last_bar_t
        dx = bar_x - self.prev_bar_x
        if abs(dx) < 0.5:
            return self._velocity_at(self.bar_vel_x, dt)
        speed = max(-1200.0, min(1200.0, dx / max(dt, 0.002)))
        previous = self._velocity_at(self.bar_vel_x, dt)
        self.bar_vel_x = (previous + speed) / 2 if previous * speed > 0 else speed
        self.prev_bar_x = bar_x
        self.last_bar_t = now
        return self.bar_vel_x

    @staticmethod
    def _velocity_at(velocity: float, age: float) -> float:
        # Allow for repeated captures between game ticks, then fade to rest.
        return velocity * max(0.0, min(1.0, (0.075 - age) / 0.040))

    def update_fish(self, raw_x: float | None, now: float) -> tuple[float | None, float | None, float]:
        """Returns (target_x_with_lead, filtered_pos_x, fish_vel_x)."""
        if raw_x is None:
            self.lost_frames += 1
            if self.lost_frames <= config.LOST_TRACK_MAX_FRAMES and self.pos_x is not None:
                self.vel_x *= 0.5
                return self.pos_x, self.pos_x, self.vel_x
            self.pos_x = None
            self.vel_x = 0.0
            self.prev_raw_x = None
            return None, None, 0.0

        self.lost_frames = 0
        if (self.pos_x is None or self.prev_raw_x is None or self.last_fish_t is None
                or (now - self.last_fish_t > 0.100 and abs(raw_x - self.prev_raw_x) >= 0.5)):
            self.pos_x = raw_x
            self.vel_x = 0.0
            self.prev_raw_x = self.run_start_x = raw_x
            self.last_fish_t = self.run_start_t = now
        else:
            step_dx = raw_x - self.prev_raw_x
            # Only changed measurements represent movement. Capture can sample
            # the same rendered position several times before the next game tick.
            if abs(step_dx) >= 0.5:
                dt = max(0.002, now - self.last_fish_t)
                if step_dx * (self.prev_raw_x - self.run_start_x) < 0:
                    self.run_start_x = self.prev_raw_x
                    self.run_start_t = self.last_fish_t
                    self.vel_x = 0.0
                travel = raw_x - self.run_start_x
                # Cancel the old lead on the first opposite step. Enable the
                # new lead once travel exceeds normal silhouette edge jitter.
                if abs(travel) >= 2.5:
                    if self.vel_x == 0.0:
                        velocity = travel / max(0.002, now - self.run_start_t)
                    else:
                        velocity = 0.6 * self.vel_x + 0.4 * step_dx / dt
                    self.vel_x = max(-900.0, min(900.0, velocity))
                self.pos_x = 0.8 * raw_x + 0.2 * self.pos_x
                self.prev_raw_x = raw_x
                self.last_fish_t = now

        # Retain velocity between rendered frames, then fade it on a stationary fish.
        age = now - self.last_fish_t
        if age >= 0.075:
            self.pos_x = raw_x
        velocity = self._velocity_at(self.vel_x, age)
        lead_s = config.LAG_COMPENSATION_MS / 1000.0
        max_lead = config.MAX_LEAD_PIXELS
        lead_px = max(-max_lead, min(max_lead, velocity * lead_s))
        target_x = self.pos_x + lead_px
        return target_x, self.pos_x, velocity


_tracker = _FishMotionTracker()
_last_diag_time: float = 0.0


def reset_smoother():
    global _last_diag_time
    _tracker.reset()
    _last_diag_time = 0.0


# ──────────────────────────────────────────────
#  BASELINE HELPERS (Static Foliage Rejection)
# ──────────────────────────────────────────────
def build_strike_baseline() -> np.ndarray | None:
    """Snapshot static background green inside STRIKE_AREA if not already showing STRIKE!."""
    frame = grab_region(config.STRIKE_AREA)
    mask = _apply_hsv_mask(frame, config.STRIKE_COLOR_LOWER, config.STRIKE_COLOR_UPPER)
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, _K22)
    if cv2.countNonZero(mask) < int(config.STRIKE_THRESHOLD * 1.5):
        return cv2.dilate(mask, _K33, iterations=1)
    return None


def build_pull_baseline() -> np.ndarray | None:
    """Snapshot static background green inside PULL_AREA when minigame starts."""
    frame = grab_region(config.PULL_AREA)
    mask = _apply_hsv_mask(frame, config.PULL_COLOR_LOWER, config.PULL_COLOR_UPPER)
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, _K22)
    if cv2.countNonZero(mask) < int(config.PULL_THRESHOLD * 1.5):
        return cv2.dilate(mask, _K33, iterations=1)
    return None


# ──────────────────────────────────────────────
#  MINIGAME TRACK LOCALIZATION
# ──────────────────────────────────────────────
def _locate_minigame_track(hsv: np.ndarray):
    """
    Locate the long horizontal blue minigame track inside MINIGAME_AREA.
    Returns (track_l, track_t, track_r, track_b) or None.
    """
    h, w = hsv.shape[:2]
    blue_mask = cv2.inRange(hsv, _TRACK_BLUE_LOWER, _TRACK_BLUE_UPPER)
    row_counts = np.count_nonzero(blue_mask, axis=1)
    if row_counts.size == 0:
        return None

    # A few rows of bright cyan sky above the meter can span the whole ROI.
    # Locate the track by its darker blue fill, then include its brighter edges.
    water = cv2.inRange(hsv, _TRACK_WATER_LOWER, _TRACK_WATER_UPPER)
    water_counts = np.count_nonzero(water, axis=1)
    if water_counts.max() >= max(60, int(w * 0.25)):
        peak_y = int(np.argmax(water_counts))
    else:
        peak_y = int(np.argmax(row_counts))
    max_blue = int(row_counts[peak_y])
    if max_blue < max(60, int(w * 0.25)):
        return None

    row_thresh = max(30, int(max_blue * 0.45))
    tt = peak_y
    while tt > 0 and row_counts[tt - 1] >= row_thresh:
        tt -= 1
    tb = peak_y
    while tb < h - 1 and row_counts[tb + 1] >= row_thresh:
        tb += 1

    th = tb - tt + 1
    if th < 12:
        return None

    col_blue = np.count_nonzero(blue_mask[tt:tb + 1, :], axis=0)
    col_thresh = max(4, th // 4)
    blue_cols = np.where(col_blue >= col_thresh)[0]
    if blue_cols.size == 0:
        return None

    tl = int(blue_cols[0])
    tr = int(blue_cols[-1])
    # At an endcap the last columns of the meter can be entirely green.
    # Follow the visible rim even when only its thin horizontal rails remain.
    green_band = cv2.inRange(hsv[tt:tb + 1, :], config.BAR_COLOR_LOWER, config.BAR_COLOR_UPPER)
    occupied = (col_blue >= col_thresh) | (np.count_nonzero(green_band, axis=0) >= 2)
    gap = 2 * max(1, round(th * 0.05)) + 1
    occupied = cv2.morphologyEx(occupied[None, :].astype(np.uint8), cv2.MORPH_CLOSE,
                                np.ones((1, gap), np.uint8))[0]
    while tl > 0 and occupied[tl - 1]:
        tl -= 1
    while tr + 1 < w and occupied[tr + 1]:
        tr += 1
    if (tr - tl + 1) < max(100, int(w * 0.30)):
        return None
    return tl, tt, tr, tb


def _has_outer_tip(contour, side):
    """Test the outer edge of a chevron; a green fish can cover its inner edge."""
    x, y, w, h = cv2.boundingRect(contour)
    wall = np.zeros((h, w), np.uint8)
    cv2.drawContours(wall, [contour], -1, 255, -1, offset=(-x, -y))
    rim = max(1, h // 6)
    ends = np.flatnonzero(np.any(wall[:rim] | wall[-rim:], axis=0))
    middle = np.flatnonzero(np.any(wall[h // 3:h - h // 3], axis=0))
    protrusion = ends[0] - middle[0] if side < 0 else middle[-1] - ends[-1]
    return protrusion >= max(1, h * 0.05)


def _find_green_bracket(hsv_track: np.ndarray, th: int):
    """
    Find the green cursor bracket inside the isolated blue track.
    Returns (green_clean, bar_l, bar_r, bar_x) or (green_clean, None, None, None).
    """
    green_mask = cv2.inRange(hsv_track, config.BAR_COLOR_LOWER, config.BAR_COLOR_UPPER)
    green_clean = cv2.morphologyEx(green_mask, cv2.MORPH_CLOSE, _K33)

    contours, _ = cv2.findContours(green_clean, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    min_area = max(40, int(th * 2.0))
    min_h = max(8, int(th * 0.45))
    valid = []
    for c in contours:
        if cv2.contourArea(c) >= min_area:
            _, _, bw, bh = cv2.boundingRect(c)
            if bh >= min_h:
                valid.append(c)

    if not valid:
        return green_clean, None, None, None

    # When the rails split, a centered green fish can have more filled
    # pixels than either wall. The walls still span the height of the meter.
    def wall_score(c):
        _, y, _, h = cv2.boundingRect(c)
        touches_rims = y <= th * 0.20 and y + h >= th * 0.80
        return touches_rims, h, cv2.contourArea(c)

    anchor = max(valid, key=wall_score)
    bar_l, bar_t, bar_w, bar_h = cv2.boundingRect(anchor)
    bar_r = bar_l + bar_w - 1
    # A connected cursor already contains both walls. Broken rails leave
    # separate outward-pointing chevrons, regardless of the distance between them.
    best_gap = float("inf")
    partner = None
    for c in valid:
        if c is anchor:
            continue
        x, y, w, h = cv2.boundingRect(c)
        if max(abs(y - bar_t), abs(y + h - bar_t - bar_h)) > max(2, th * 0.12):
            continue
        side = -1 if x > bar_r else 1
        gap = x - bar_r if side < 0 else bar_l - (x + w - 1)
        if 0 < gap < best_gap and _has_outer_tip(anchor, side) and _has_outer_tip(c, -side):
            best_gap = gap
            partner = (x, x + w - 1)
    if partner is not None:
        bar_l = min(bar_l, partner[0])
        bar_r = max(bar_r, partner[1])
    bar_x = (bar_l + bar_r) / 2.0

    # Refine center from top/bottom bracket rails (immune if green fish pokes sideways)
    rail_h = max(2, min(5, int(th * 0.13)))
    top_slice = green_clean[:rail_h, bar_l:bar_r + 1]
    bot_slice = green_clean[th - rail_h:, bar_l:bar_r + 1]
    rail_centers = []
    for sl in (top_slice, bot_slice):
        cols = np.where(np.any(sl > 0, axis=0))[0]
        if cols.size >= 12 and (int(cols[-1]) - int(cols[0]) + 1) >= 12:
            rail_centers.append(bar_l + (int(cols[0]) + int(cols[-1])) / 2.0)
    if rail_centers:
        rail_cx = sum(rail_centers) / len(rail_centers)
        # A green fish can protrude through either side wall and join its
        # contour. The opposite wall and the two rails still belong to the bar.
        radius = min(rail_cx - bar_l, bar_r - rail_cx)
        bar_l = int(round(rail_cx - radius))
        bar_r = int(round(rail_cx + radius))
        bar_x = rail_cx

    return green_clean, bar_l, bar_r, bar_x


def _filter_small_contours(mask: np.ndarray, min_area: int = 20, min_w: int = 4, min_h: int = 4) -> np.ndarray:
    out = np.zeros_like(mask)
    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    for c in contours:
        if cv2.contourArea(c) >= min_area:
            _, _, bw, bh = cv2.boundingRect(c)
            if bw >= min_w and bh >= min_h:
                cv2.drawContours(out, [c], -1, 255, -1)
    return out


# ──────────────────────────────────────────────
#  DETECTIONS (MINIGAME, BITE, STRIKE, LURE, NET)
# ──────────────────────────────────────────────
def detect_minigame_active(frame: np.ndarray | None = None) -> bool:
    if frame is None:
        frame = grab_region(config.MINIGAME_AREA)
    hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)
    track = _locate_minigame_track(hsv)
    if track is None:
        return False
    tl, tt, tr, tb = track
    hsv_track = hsv[tt:tb + 1, tl:tr + 1]
    green_clean, bar_l, _, _ = _find_green_bracket(hsv_track, tb - tt + 1)
    if bar_l is None:
        return False
    return cv2.countNonZero(green_clean) >= config.MINIGAME_DETECT_THRESHOLD


def detect_bite(frame: np.ndarray | None = None) -> bool:
    return detect_minigame_active(frame)


def detect_strike(frame: np.ndarray | None = None, baseline_mask: np.ndarray | None = None) -> bool:
    if frame is None:
        frame = grab_region(config.STRIKE_AREA)
    mask = _apply_hsv_mask(frame, config.STRIKE_COLOR_LOWER, config.STRIKE_COLOR_UPPER)
    if baseline_mask is not None and baseline_mask.shape == mask.shape:
        mask = cv2.bitwise_and(mask, cv2.bitwise_not(baseline_mask))
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, _K22)
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, _K37)
    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    total_area = sum(cv2.contourArea(c) for c in contours if cv2.contourArea(c) >= 20)
    return total_area > config.STRIKE_THRESHOLD


def find_lure_position() -> tuple | None:
    frame = grab_region(config.STRIKE_AREA)
    mask = _apply_hsv_mask(frame, config.LURE_COLOR_LOWER, config.LURE_COLOR_UPPER)
    if cv2.countNonZero(mask) < config.LURE_THRESHOLD:
        return None
    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    valid = [c for c in contours if cv2.contourArea(c) >= config.LURE_MIN_CONTOUR_AREA]
    if not valid:
        return None
    largest = max(valid, key=cv2.contourArea)
    M = cv2.moments(largest)
    if M["m00"] == 0:
        return None
    return (
        config.STRIKE_AREA["left"] + int(M["m10"] / M["m00"]),
        config.STRIKE_AREA["top"] + int(M["m01"] / M["m00"]),
    )


def find_take_fish_button(roi: dict | None = None) -> tuple | None:
    if roi is None:
        roi = config.TAKE_FISH_ROI
    frame = grab_region(roi)
    mask = _apply_hsv_mask(frame, config.TAKE_FISH_COLOR_LOWER, config.TAKE_FISH_COLOR_UPPER)
    if cv2.countNonZero(mask) < config.TAKE_FISH_THRESHOLD:
        return None
    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if not contours:
        return None
    M = cv2.moments(max(contours, key=cv2.contourArea))
    if M["m00"] == 0:
        return None
    return (
        roi["left"] + int(M["m10"] / M["m00"]),
        roi["top"] + int(M["m01"] / M["m00"]),
    )


def detect_pull_bar_full(frame: np.ndarray | None = None, baseline_mask: np.ndarray | None = None) -> bool:
    """Detect the green net icon ('net màu xanh') inside PULL_AREA when progress is near full."""
    if frame is None:
        frame = grab_region(config.PULL_AREA)
    mask = _apply_hsv_mask(frame, config.PULL_COLOR_LOWER, config.PULL_COLOR_UPPER)
    if baseline_mask is not None and baseline_mask.shape == mask.shape:
        mask = cv2.bitwise_and(mask, cv2.bitwise_not(baseline_mask))
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, _K33)
    if cv2.countNonZero(mask) <= config.PULL_THRESHOLD:
        return False
    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    max_area = max((cv2.contourArea(c) for c in contours), default=0.0)
    return max_area >= 40.0


def get_fish_direction(mask: np.ndarray, fish_box: tuple) -> int:
    if not fish_box:
        return 0
    fx, fy, fw, fh = fish_box
    if fw < 10:
        return 0
    roi = mask[fy:fy + fh, fx:fx + fw]
    mid = fw // 2
    lp, rp = cv2.countNonZero(roi[:, :mid]), cv2.countNonZero(roi[:, mid:])
    if rp > lp * 1.1:
        return 1
    elif lp > rp * 1.1:
        return -1
    return 0


# ──────────────────────────────────────────────
#  UNIFIED MINIGAME TRACKING
# ──────────────────────────────────────────────
def analyze_minigame_frame(frame: np.ndarray | None = None, frame_time: float | None = None) -> dict:
    """
    Single-pass minigame analysis returning:
      active, target_x, raw_fish_x, fish_l, fish_r, bar_x, bar_w, fish_vel, bar_vel, fish_dir
    """
    global _last_diag_time

    if frame is None:
        if _capture_running:
            buffered, bt = get_latest_frame()
            if buffered is not None:
                frame = buffered
                frame_time = bt
        if frame is None:
            frame = grab_region(config.MINIGAME_AREA)
            frame_time = time.perf_counter()

    now = frame_time if frame_time is not None else time.perf_counter()
    hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)
    track = _locate_minigame_track(hsv)
    if track is None:
        return {
            "active": False, "target_x": None, "raw_fish_x": None,
            "fish_l": None, "fish_r": None, "bar_x": None, "bar_w": 0,
            "fish_vel": 0.0, "bar_vel": 0.0, "fish_dir": 0,
        }

    tl, tt, tr, tb = track
    th = tb - tt + 1
    tw = tr - tl + 1
    hsv_track = hsv[tt:tb + 1, tl:tr + 1]

    green_clean, bar_l, bar_r, bar_x_rel = _find_green_bracket(hsv_track, th)
    if bar_l is None or cv2.countNonZero(green_clean) < config.MINIGAME_DETECT_THRESHOLD:
        return {
            "active": False, "target_x": None, "raw_fish_x": None,
            "fish_l": None, "fish_r": None, "bar_x": None, "bar_w": 0,
            "fish_vel": 0.0, "bar_vel": 0.0, "fish_dir": 0,
        }

    bar_x = tl + bar_x_rel
    bar_w = bar_r - bar_l + 1

    # Fish vertical interior band (excludes top/bottom bracket rails and border shadows)
    pad_y = max(2, int(round(th * 0.11)))
    fy1 = pad_y
    fy2 = max(fy1 + 4, th - pad_y)
    hsv_fish = hsv_track[fy1:fy2, :]
    green_band = green_clean[fy1:fy2, :]

    # Adaptive dark threshold relative to empty blue water brightness
    h_ch, s_ch, v_ch = cv2.split(hsv_fish)
    water_mask = (h_ch >= 95) & (h_ch <= 118) & (s_ch >= 120) & (v_ch >= 135)
    water_vals = v_ch[water_mask]
    water_v = float(np.median(water_vals)) if water_vals.size >= 20 else 180.0
    dark_cap = int(getattr(config, "FISH_DARK_MAX_V", 142))
    dark_max_v = min(dark_cap, int(water_v * 0.72))

    # Exclude 2px anti-aliased shadow halo around green pixels (not the entire bracket bbox!)
    green_halo = cv2.dilate(green_band, _K55, iterations=1)

    dark_bool = (
        (((h_ch >= config.FISH_COLOR_LOWER[0]) & (h_ch <= config.FISH_COLOR_UPPER[0])) | (v_ch < 95))
        & (v_ch < dark_max_v)
        & (green_halo == 0)
    )
    dark_mask = dark_bool.astype(np.uint8) * 255
    if tw > 4:
        dark_mask[:, :2] = 0
        dark_mask[:, -2:] = 0

    red1 = cv2.inRange(hsv_fish, config.FISH_RED_LOWER_1, config.FISH_RED_UPPER_1)
    red2 = cv2.inRange(hsv_fish, config.FISH_RED_LOWER_2, config.FISH_RED_UPPER_2)
    red_mask = cv2.bitwise_and(cv2.bitwise_or(red1, red2), cv2.bitwise_not(green_halo))

    dark_red_clean = _filter_small_contours(cv2.bitwise_or(dark_mask, red_mask), min_area=20, min_w=4, min_h=4)

    # Keep the green fish inside the bracket while excluding the chevron walls.
    wall_t = max(9, int(round(th * 0.52))) + 1
    inner_l = max(0, bar_l + wall_t)
    inner_r = min(tw, bar_r - wall_t + 1)
    green_fish_raw = np.zeros_like(green_band)
    if inner_r > inner_l + 2:
        green_fish_raw[:, inner_l:inner_r] = green_band[:, inner_l:inner_r]
        # The chevrons mirror each other; a fish covering one of them does not.
        # Recover the visible fish near a side even when it meets a track end
        # and none of its silhouette can protrude beyond that end.
        for start, other_start in ((bar_l, inner_r), (inner_r, bar_l)):
            wall = green_band[:, start:start + wall_t]
            other = cv2.flip(green_band[:, other_start:other_start + wall_t], 1)
            exposed = cv2.subtract(wall, cv2.dilate(other, _K55))
            # The fish can also cover dark green shading on the chevron itself.
            value = v_ch[:, start:start + wall_t]
            other_value = cv2.flip(v_ch[:, other_start:other_start + wall_t], 1)
            brighter = cv2.subtract(value, cv2.dilate(other_value, _K33)) > 32
            exposed[brighter] = wall[brighter]
            green_fish_raw[:, start:start + wall_t] = exposed
        # Recover green silhouette pixels protruding beyond a side wall.
        # Only use runs connected to the wall on the same scan line.
        left_edge = max(0, bar_l - th)
        left_run = green_band[:, left_edge:bar_l + 1][:, ::-1]
        right_edge = min(tw, bar_r + th + 1)
        right_run = green_band[:, bar_r:right_edge]
        green_fish_raw[:, left_edge:bar_l + 1] = np.minimum.accumulate(left_run, axis=1)[:, ::-1]
        green_fish_raw[:, bar_r:right_edge] = np.minimum.accumulate(right_run, axis=1)
    green_fish_clean = _filter_small_contours(green_fish_raw, min_area=20, min_w=4, min_h=4)

    # Merge & bridge horizontally across chevron wall when fish is half-in / half-out
    combined_fish = cv2.bitwise_or(dark_red_clean, green_fish_clean)
    bridge_radius = max(7, (wall_t + 5) // 2)
    # Pad before closing so a fish near an end is not extended to the image edge.
    padded = cv2.copyMakeBorder(combined_fish, 0, 0, bridge_radius, bridge_radius, cv2.BORDER_CONSTANT)
    combined_fish = cv2.morphologyEx(
        padded, cv2.MORPH_CLOSE, np.ones((3, 2 * bridge_radius + 1), np.uint8)
    )[:, bridge_radius:-bridge_radius]

    fish_raw_x = None
    fish_l = None
    fish_r = None
    fish_box = None
    shape_dir = 0

    max_fish_w = max(120, int(th * 3.5))
    fish_cnts, _ = cv2.findContours(combined_fish, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    candidates = []
    for contour in fish_cnts:
        area = cv2.contourArea(contour)
        bx, by, bw, bh = cv2.boundingRect(contour)
        if area < 25 or bw >= max_fish_w:
            continue
        moments = cv2.moments(contour)
        bbox_mid = bx + bw / 2.0
        centroid_x = moments["m10"] / moments["m00"] if moments["m00"] > 0 else bbox_mid
        fish_x = tl + 0.5 * bbox_mid + 0.5 * centroid_x
        candidates.append((area, fish_x, contour, (bx, by, bw, bh)))

    selected = None
    if candidates:
        largest = max(candidates, key=lambda candidate: candidate[0])
        if _tracker.pos_x is None or _tracker.last_fish_t is None:
            selected = largest
        else:
            age = now - _tracker.last_fish_t
            if age > 0.100:
                selected = largest
            else:
                expected_x = _tracker.pos_x + _tracker.vel_x * max(0.0, age)
                nearest = min(candidates, key=lambda candidate: abs(candidate[1] - expected_x))
                max_jump = max(24.0, abs(_tracker.vel_x) * max(0.0, age) + 16.0)
                if abs(nearest[1] - expected_x) <= max_jump:
                    selected = nearest

    if selected is not None:
        _, fish_raw_x, largest, (bx, by, bw, bh) = selected
        shape_dir = get_fish_direction(combined_fish, (bx, by, bw, bh))
        fish_l = tl + bx
        fish_r = tl + bx + bw
        fish_box = (tl + bx, tt + fy1 + by, bw, bh)

    bar_vel = _tracker.update_bar(bar_x, now)
    target_x, smooth_pos_x, fish_vel = _tracker.update_fish(fish_raw_x, now)

    if fish_vel > 25.0:
        fish_dir = 1
    elif fish_vel < -25.0:
        fish_dir = -1
    else:
        fish_dir = shape_dir

    smooth_int = int(round(target_x)) if target_x is not None else None
    bar_int = int(round(bar_x))

    # Throttle overlay IPC writes to ~30Hz to avoid disk contention
    if now - _last_diag_time >= 0.033:
        _last_diag_time = now
        abs_fish_box = None
        if fish_box:
            fbx, fby, fbw, fbh = fish_box
            abs_fish_box = (
                fbx + config.MINIGAME_AREA["left"],
                fby + config.MINIGAME_AREA["top"],
                fbw,
                fbh,
            )
        abs_f = (smooth_int + config.MINIGAME_AREA["left"]) if smooth_int is not None else 0
        abs_fl = (fish_l + config.MINIGAME_AREA["left"]) if fish_l is not None else 0
        abs_fr = (fish_r + config.MINIGAME_AREA["left"]) if fish_r is not None else 0
        abs_b = bar_int + config.MINIGAME_AREA["left"]
        diagnostics.send_tracking(abs_f, abs_b, abs_fl, abs_fr, abs_fish_box, fish_dir)

    if config.DEBUG_MINIGAME:
        debug_frame = frame.copy()
        cv2.rectangle(debug_frame, (tl, tt), (tr, tb), (255, 200, 0), 1)
        if smooth_int is not None:
            cv2.line(debug_frame, (smooth_int, tt), (smooth_int, tb), (0, 0, 255), 2)
        cv2.line(debug_frame, (bar_int, tt), (bar_int, tb), (0, 255, 0), 2)
        show_debug("Minigame", debug_frame, combined_fish)

    return {
        "active": True,
        "target_x": target_x,
        "pos_x": smooth_pos_x,
        "raw_fish_x": fish_raw_x,
        "fish_l": fish_l,
        "fish_r": fish_r,
        "bar_x": bar_x,
        "bar_w": bar_w,
        "track_l": tl,
        "track_r": tr,
        "fish_vel": fish_vel,
        "bar_vel": bar_vel,
        "fish_dir": fish_dir,
    }


def get_fish_and_bar_x(frame: np.ndarray | None = None) -> tuple:
    """Backward-compatible wrapper returning (target_x, fish_l, fish_r, bar_x, fish_dir)."""
    res = analyze_minigame_frame(frame)
    tx = int(round(res["target_x"])) if res["target_x"] is not None else None
    bx = int(round(res["bar_x"])) if res["bar_x"] is not None else None
    return tx, res["fish_l"], res["fish_r"], bx, res["fish_dir"]


def show_debug(name: str, frame: np.ndarray, mask: np.ndarray) -> None:
    is_minigame = (name == "Minigame")
    if not config.DEBUG_MODE and not (is_minigame and config.DEBUG_MINIGAME):
        return
    scale = 2
    h, w = frame.shape[:2]
    frame_big = cv2.resize(frame, (w * scale, h * scale), interpolation=cv2.INTER_NEAREST)
    mask_big = cv2.resize(mask, (w * scale, h * scale), interpolation=cv2.INTER_NEAREST)
    cv2.imshow(f"{name} - Frame", frame_big)
    cv2.imshow(f"{name} - Mask", mask_big)
    cv2.waitKey(1)


def cleanup():
    stop_capture_thread()
    cv2.destroyAllWindows()
