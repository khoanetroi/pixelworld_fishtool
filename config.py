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
# Covers the long blue fishing minigame bar (and optionally "FISH ON!" text above it).
# Vision automatically locks onto the blue horizontal bar inside this box.
MINIGAME_AREA = {'left': -1441, 'top': 237, 'width': 629, 'height': 47}

# BOX 2: STRIKE AREA
# Covers the player character area where:
#   - "STRIKE!" text appears when a fish bites (WAITING state)
#   - Lure icons are visible in the water (fallback if FISH_POINT is 0,0)
STRIKE_AREA = {'left': -1167, 'top': 375, 'width': 80, 'height': 52}

# BOX 3: PULL AREA
# Covers the green "NET" icon (net màu xanh) next to the right end of the pull progress bar.
# When the pull bar gets near full and the green net appears, bot presses STRIKE_KEY immediately.
PULL_AREA = {'left': -904, 'top': 304, 'width': 35, 'height': 37}

# --- Manual Points (Click-to-set) ---
# If these are not (0,0), the bot will use these exact spots instead of scanning.
FISH_POINT = {'x': -1224, 'y': 608}
TAKE_FISH_POINT = {'x': -1090, 'y': 704}

# --- PERFORMANCE & CONTROL (PRO LEVEL) ---
AUTO_REEL = True
AUTO_CAST_LURE = False
AUTO_HOOK = True
AUTO_TAKE_FISH = False
LAG_COMPENSATION_MS = 24.0    # Bù trễ dựa theo vận tốc thực của cá (ms)
MAX_LEAD_PIXELS = 8           # Giới hạn độ đẩy đón đầu tối đa (px)
BAR_BRAKE_LOOKAHEAD_MS = 16.0 # Phanh sớm theo vận tốc ô xanh để tránh đi lố (ms)
REEL_DEADZONE = 2.0           # Vùng chết quanh tâm cá (px)
REEL_START_THRESHOLD = 3.5    # Ngưỡng bắt đầu di chuyển / đảo chiều (px)
SWITCH_GUARD_MS = 8.0         # Chỉ chờ xác nhận khi tâm lệch ít (ms)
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
BITE_COLOR_LOWER = np.array([45, 90, 95])
BITE_COLOR_UPPER = np.array([85, 255, 255])

# --- Player Bar / Cursor (green bracket shape + green fish inside) ---
BAR_COLOR_LOWER = np.array([42, 85, 90])
BAR_COLOR_UPPER = np.array([86, 255, 255])

# --- Fish Silhouette (Dark shadows/silhouettes when untouched) ---
FISH_COLOR_LOWER = np.array([98, 80, 0])      # Dark navy/blue silhouette inside blue bar
FISH_COLOR_UPPER = np.array([122, 255, 142])
FISH_DARK_MAX_V = 142                         # Max brightness cap for dark fish

# --- Fish Blink (Red color when fish is "running" / attacking) ---
# Red wraps around 0 and 180, so we use two ranges
FISH_RED_LOWER_1 = np.array([0, 100, 100])
FISH_RED_UPPER_1 = np.array([10, 255, 255])
FISH_RED_LOWER_2 = np.array([160, 100, 100])
FISH_RED_UPPER_2 = np.array([180, 255, 255])

# --- Strike Text (neon green "STRIKE!" word above character) ---
STRIKE_COLOR_LOWER = np.array([54, 140, 115])
STRIKE_COLOR_UPPER = np.array([86, 255, 255])

# --- Lure Icon (silver/grey metallic fishing hook) ---
LURE_COLOR_LOWER = np.array([0, 0, 150])
LURE_COLOR_UPPER = np.array([180, 50, 255])

# --- Take Fish Button (bright green/yellow-green button) ---
TAKE_FISH_COLOR_LOWER = np.array([20, 80, 100])
TAKE_FISH_COLOR_UPPER = np.array([55, 255, 255])

# --- Pull Bar / Green Net Icon (net màu xanh khi thanh tiến trình gần đầy) ---
PULL_COLOR_LOWER = np.array([42, 100, 115])
PULL_COLOR_UPPER = np.array([85, 255, 255])

# ──────────────────────────────────────────────
#  KEYBINDINGS
# ──────────────────────────────────────────────
CAST_KEY = None          # None = left mouse click for casting
HOOK_KEY = "e"
REEL_LEFT_KEY = "a"      # Move bar left in minigame
REEL_RIGHT_KEY = "d"     # Move bar right in minigame
STRIKE_KEY = "e"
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
LOOT_WAIT_DURATION = (2.0, 3.0)
LOOT_TO_IDLE_DELAY = (0.5, 1.2)
LURE_SCAN_INTERVAL = (0.3, 0.6)
LURE_TIMEOUT = 15.0
TAKE_FISH_SCAN_INTERVAL = (0.2, 0.4)
MANUAL_TAKE_FISH_SCAN_INTERVAL = (0.05, 0.1)
TAKE_FISH_TIMEOUT = 10.0
STARTUP_DELAY = 3
# Choose one delay per action, in seconds.
HOOK_REACTION_SECONDS = (1.0, 2.0)
PULL_REACTION_SECONDS = (0.0, 0.1)

# ──────────────────────────────────────────────
#  MINIGAME LOGIC
# ──────────────────────────────────────────────
TRACKING_TOLERANCE = 6
BITE_THRESHOLD = 80
MINIGAME_DETECT_THRESHOLD = 120
MIN_CONTOUR_AREA = 100
STRIKE_THRESHOLD = 200                # Số pixel xanh neon tối thiểu cho chữ "STRIKE!"
STRIKE_TEXT_REACT_DELAY = (0.0, 0.0)
PULL_THRESHOLD = 100                  # Số pixel xanh tối thiểu cho icon "net màu xanh"
LURE_THRESHOLD = 60
LURE_MIN_CONTOUR_AREA = 40
TAKE_FISH_THRESHOLD = 150

# --- Persistent Tracking ---
TRACKING_PERSISTENCE_MS = 250.0  # ms - Giữ trạng thái nếu mất dấu cá tạm thời
LOST_TRACK_MAX_FRAMES = 8        # Số frame tối đa giữ vị trí cũ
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
            elif isinstance(value, str):
                line = f'{name} = "{value}"\n'
            else:
                line = f"{name} = {value}\n"
        new_lines.append(line)

    with open(file_path, "w", encoding="utf-8") as f:
        f.writelines(new_lines)
