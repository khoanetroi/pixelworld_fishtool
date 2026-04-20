"""
config.py — Central configuration for the Fishing Bot.

All tunable parameters live here: ROI regions, HSV color ranges,
keybindings, timing values, and tolerance levels.

3-BOX SYSTEM:
  1. MINIGAME AREA — covers the minigame bar + bite/fish-on text area
  2. STRIKE AREA  — covers the character center (strike text + lure)
  3. PULL AREA    — covers the pull bar (orange dots) on the right side

Run the Setup Wizard in the GUI to draw these areas visually.
"""

import numpy as np

DEBUG_MODE = False      # Tắt mọi cửa sổ debug phụ (Strike, Pull, Lure...)
DEBUG_MINIGAME = False # Tắt mọi cửa sổ minigame (Chạy mượt nhất)

# ──────────────────────────────────────────────
#  SCREEN / MONITOR
# ──────────────────────────────────────────────
MONITOR_INDEX = 1
GAME_WINDOW_TITLE = "Pixel Worlds"

# ──────────────────────────────────────────────
#  3-BOX AREAS (User-defined via wizard)
#  Format: {"left": x, "top": y, "width": w, "height": h}
# ──────────────────────────────────────────────

# BOX 1: MINIGAME AREA
# Covers the fishing minigame horizontal bar AND the "FISH ON!" text above it.
# Should be drawn to cover the entire top minigame UI.
MINIGAME_AREA = {'left': -1489, 'top': 331, 'width': 666, 'height': 61}

# BOX 2: STRIKE AREA
# Covers the player character area where:
#   - "STRIKE!" text appears (when pull bar is full)
#   - Lure icons are visible in the water (click to start fishing)
# Should cover from above character down to the water/lure area.
STRIKE_AREA = {'left': -1217, 'top': 480, 'width': 119, 'height': 55}

# BOX 3: PULL AREA
# Covers the pull progress bar (orange dots) on the RIGHT side of the minigame.
# When this bar fills up, "STRIKE!" text appears in the STRIKE AREA.
PULL_AREA = {'left': -973, 'top': 401, 'width': 31, 'height': 57}

# --- Manual Points (Click-to-set) ---
# If these are not (0,0), the bot will use these exact spots instead of scanning.
FISH_POINT = {'x': -1058, 'y': 722}
TAKE_FISH_POINT = {'x': -1151, 'y': 867}

# --- PERFORMANCE & CONTROL (PRO LEVEL) ---
AUTO_REEL = True
LAG_COMPENSATION_MS = 180.0 # Bù trễ cao hơn để bám đầu
LEAD_PIXELS = 30            # Đẩy mục tiêu xa hơn về phía trước đầu cá
VELOCITY_THRESHOLD = 5.0    # Ngưỡng cá chạy nhanh
SMALL_MOVE_THRESHOLD = 1.0  # Ngưỡng cá nhúc nhích cực nhỏ
# ----------------------------------------

# --- Internal ROI (Take Fish button, auto-detected) ---
TAKE_FISH_ROI = {"left": 350, "top": 450, "width": 300, "height": 80}

# ──────────────────────────────────────────────
#  BACKWARD COMPAT ALIASES
#  These point to the new 3-box areas so old code
#  doesn't break during transition.
# ──────────────────────────────────────────────
BITE_ROI = MINIGAME_AREA       # Bite detection scans MINIGAME AREA
MINIGAME_ROI = MINIGAME_AREA   # Minigame tracking scans MINIGAME AREA
STRIKE_ROI = STRIKE_AREA       # Strike detection scans STRIKE AREA
LURE_ROI = STRIKE_AREA         # Lure detection scans STRIKE AREA

# ──────────────────────────────────────────────
#  HSV COLOR RANGES
#  Format: np.array([H, S, V])
#  H range: 0-179, S range: 0-255, V range: 0-255
# ──────────────────────────────────────────────

# --- Bite Detection (green "FISH ON!" text) ---
BITE_COLOR_LOWER = np.array([30, 60, 60])
BITE_COLOR_UPPER = np.array([95, 255, 255])

# --- Player Bar / Cursor (green diamond shape) ---
BAR_COLOR_LOWER = np.array([30, 60, 60])
BAR_COLOR_UPPER = np.array([95, 255, 255])
# --- Fish Silhouette (Dark shadows/silhouettes) ---
FISH_COLOR_LOWER = np.array([0, 0, 0])      # Catch everything dark
FISH_COLOR_UPPER = np.array([179, 255, 150]) # Tăng lên 150 để bắt cá màu xanh đậm/xám

# --- Fish Blink (Red color when fish is "running" / attacking) ---
# Red wraps around 0 and 180, so we use two ranges
FISH_RED_LOWER_1 = np.array([0, 100, 100])
FISH_RED_UPPER_1 = np.array([10, 255, 255])
FISH_RED_LOWER_2 = np.array([160, 100, 100])
FISH_RED_UPPER_2 = np.array([180, 255, 255])

# --- Strike Text (green/yellow-green "STRIKE!" word) ---
STRIKE_COLOR_LOWER = np.array([20, 40, 100])
STRIKE_COLOR_UPPER = np.array([95, 255, 255])
STRIKE_THRESHOLD = 300  # Minimum number of pixels to count as a match

# --- Lure Icon (silver/grey metallic fishing hook) ---
LURE_COLOR_LOWER = np.array([0, 0, 150])
LURE_COLOR_UPPER = np.array([180, 50, 255])

# --- Take Fish Button (bright green/yellow-green button) ---
TAKE_FISH_COLOR_LOWER = np.array([20, 80, 100])
TAKE_FISH_COLOR_UPPER = np.array([55, 255, 255])

# --- Pull Bar Progress (Chấm xanh/vàng ở cuối thanh tiến trình) ---
PULL_COLOR_LOWER = np.array([30, 100, 150])
PULL_COLOR_UPPER = np.array([85, 255, 255])
PULL_THRESHOLD = 30  # Chấm xanh/vàng ở cuối thanh tiến trình

# ──────────────────────────────────────────────
#  KEYBINDINGS
# ──────────────────────────────────────────────
CAST_KEY = None          # None = left mouse click for casting
HOOK_KEY = "space"
REEL_LEFT_KEY = "a"      # Move bar left in minigame
REEL_RIGHT_KEY = "d"     # Move bar right in minigame
STRIKE_KEY = "space"
CLOSE_LOOT_KEY = "escape"

# ──────────────────────────────────────────────
#  HOTKEYS (Global keyboard shortcuts)
# ──────────────────────────────────────────────
HOTKEY_TOGGLE = "f1"       # Toggle macro on/off
HOTKEY_STATUS_BOX = "f3"   # Toggle status box
HOTKEY_OVERLAY = None      # Toggle ROI overlay (Disabled to prevent screen lock)
HOTKEY_EXIT = "f5"         # Exit macro
HOTKEY_HIDE_SHOW = "f6"    # Hide/show GUI
HOTKEY_FREEZE = "f7"       # Freeze screen

# ──────────────────────────────────────────────
#  TIMING (seconds)
# ──────────────────────────────────────────────
CAST_HOLD_DURATION = (0.3, 0.6)
CAST_TO_WAIT_DELAY = (1.5, 2.5)
BITE_SCAN_INTERVAL = (0.05, 0.10)
BITE_TIMEOUT = 300.0          # Wait up to 5 minutes for a fish
MINIGAME_POLL_INTERVAL = (0.02, 0.04)
LOOT_WAIT_DURATION = (1.5, 2.5)
LOOT_TO_IDLE_DELAY = (0.5, 1.2)
LURE_SCAN_INTERVAL = (0.3, 0.6)
LURE_TIMEOUT = 15.0
TAKE_FISH_SCAN_INTERVAL = (0.2, 0.4)
TAKE_FISH_TIMEOUT = 10.0
STARTUP_DELAY = 3

# ──────────────────────────────────────────────
#  MINIGAME LOGIC
# ──────────────────────────────────────────────
TRACKING_TOLERANCE = 6   # Ép khoảng cách nhận diện xuống thật nhỏ
BITE_THRESHOLD = 80      # Chữ "FISH ON!" cần rõ nét hơn mới đớp
MINIGAME_DETECT_THRESHOLD = 80
MIN_CONTOUR_AREA = 100  # Chấp nhận các khối vừa phải
STRIKE_THRESHOLD = 160   # Yêu cầu diện tích chữ STRIKE lớn hơn (đã có MORPH_OPEN lọc rác)
STRIKE_REACT_DELAY = (0, 0)  # INSTANT TRIGGER (no delay)
PULL_THRESHOLD = 60      # Thanh tension cần gần đầy mới giật nhầm
LURE_THRESHOLD = 60
LURE_MIN_CONTOUR_AREA = 40
TAKE_FISH_THRESHOLD = 150

# --- Persistent Tracking ---
TRACKING_PERSISTENCE_MS = 250.0  # ms - Giữ trạng thái nếu mất dấu cá tạm thời
LOST_TRACK_MAX_FRAMES = 8       # Số frame tối đa giữ vị trí cũ
# ──────────────────────────────────────────────

# ──────────────────────────────────────────────
#  Config Persistence
# ──────────────────────────────────────────────

def update_config(name, value):
    """Update a global config variable and save it to the file."""
    globals()[name] = value
    # Also update aliases
    if name == "MINIGAME_AREA":
        globals()["BITE_ROI"] = value
        globals()["MINIGAME_ROI"] = value
    elif name == "STRIKE_AREA":
        globals()["STRIKE_ROI"] = value
        globals()["LURE_ROI"] = value
    _save_to_file(name, value)

def _save_to_file(name, value):
    """
    Overwrites the line in config.py where 'name =' is defined.
    """
    import os
    file_path = __file__
    if not os.path.exists(file_path):
        return

    with open(file_path, "r", encoding="utf-8") as f:
        lines = f.readlines()

    new_lines = []
    for line in lines:
        if line.strip().startswith(f"{name} ="):
            if isinstance(value, dict):
                line = f"{name} = {value}\n"
            elif isinstance(value, (list, np.ndarray)):
                v_list = list(value)
                line = f"{name} = np.array({v_list})\n"
            else:
                line = f"{name} = {value}\n"
        new_lines.append(line)

    with open(file_path, "w", encoding="utf-8") as f:
        f.writelines(new_lines)
