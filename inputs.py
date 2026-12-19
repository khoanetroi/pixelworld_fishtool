"""
inputs.py — Human-like input simulation wrappers using the standard keyboard library.

Reverted from low-level hardware hooks for better maintainability and simpler
inter-process communication now that vision tracking is stabilized.
"""

import time
import random
import pydirectinput
import keyboard
import config

# TẮT HOÀN TOÀN độ trễ 0.1s mặc định của pydirectinput (RẤT QUAN TRỌNG)
pydirectinput.PAUSE = 0

# Track currently held keys for safe release
_held_keys = set()

# ──────────────────────────────────────────────
#  Low-Level Helpers
# ──────────────────────────────────────────────

def focus_window():
    """Find and focus the game window based on config.GAME_WINDOW_TITLE."""
    import win32gui
    import win32con
    try:
        hwnd = win32gui.FindWindow(None, config.GAME_WINDOW_TITLE)
        if hwnd:
            if win32gui.IsIconic(hwnd):
                win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
            win32gui.SetForegroundWindow(hwnd)
            random_sleep(0.1, 0.2)
            return True
        return False
    except Exception:
        return False

def random_sleep(min_s: float = 0.01, max_s: float = 0.05) -> None:
    """Sleep for a randomized duration to allow game engine to register inputs."""
    if min_s > 0 or max_s > 0:
        time.sleep(random.uniform(min_s, max_s))

def hold_key(key: str) -> None:
    """Hold a key down using Hardware Scan Codes (DirectInput) for zero latency."""
    if key not in _held_keys:
        pydirectinput.keyDown(key)
        _held_keys.add(key)

def release_key(key: str) -> None:
    """Release a previously held key using DirectInput."""
    if key in _held_keys:
        pydirectinput.keyUp(key)
        _held_keys.discard(key)

def release_all() -> None:
    """Release ALL currently held keys. Safety net."""
    for key in list(_held_keys):
        pydirectinput.keyUp(key)
    _held_keys.clear()

def press_key(key: str) -> None:
    """Press and release a key with a randomized hold duration."""
    random_sleep(0.01, 0.03)  # Pre-press jitter
    pydirectinput.keyDown(key)
    random_sleep(0.08, 0.15)  # Human-like hold duration
    pydirectinput.keyUp(key)
    random_sleep(0.01, 0.03)  # Post-press jitter

# ──────────────────────────────────────────────
#  Mouse Inputs (Still using pydirectinput)
# ──────────────────────────────────────────────

def click_at(x: int, y: int, button: str = "left") -> None:
    random_sleep(0.02, 0.06)
    jitter_x = x + random.randint(-2, 2)
    jitter_y = y + random.randint(-2, 2)
    pydirectinput.moveTo(jitter_x, jitter_y)
    random_sleep(0.08, 0.15)
    pydirectinput.mouseDown(button=button)
    random_sleep(0.05, 0.1)
    pydirectinput.mouseUp(button=button)
    random_sleep(0.05, 0.1)

def click(button: str = "left") -> None:
    random_sleep(0.01, 0.04)
    pydirectinput.click(button=button)
    random_sleep(0.01, 0.04)

def mouse_down(button: str = "left") -> None:
    random_sleep(0.01, 0.03)
    pydirectinput.mouseDown(button=button)

def mouse_up(button: str = "left") -> None:
    pydirectinput.mouseUp(button=button)
    random_sleep(0.01, 0.03)

# ──────────────────────────────────────────────
#  Action Wrappers
# ──────────────────────────────────────────────

def click_lure(x: int, y: int) -> None:
    """Click on a lure icon at the given screen coordinates."""
    click_at(x, y)
    random_sleep(0.05, 0.15)

def cast_line() -> None:
    """Perform the casting action."""
    min_hold, max_hold = config.CAST_HOLD_DURATION
    if config.CAST_KEY is None:
        mouse_down("left")
        random_sleep(min_hold, max_hold)
        mouse_up("left")
    else:
        keyboard.press(config.CAST_KEY)
        random_sleep(min_hold, max_hold)
        keyboard.release(config.CAST_KEY)
    random_sleep(0.05, 0.15)

def hook_fish() -> None:
    random_sleep(0.01, 0.05)
    if config.HOOK_KEY is None:
        click("left")
    else:
        press_key(config.HOOK_KEY)

def strike_fish(delay=None) -> None:
    """Strike action - Triggered instantly when thresholds are met."""
    if delay is None:
        delay = getattr(config, 'STRIKE_TEXT_REACT_DELAY', (0.0, 0.0))
    min_d, max_d = delay
    if min_d > 0 or max_d > 0:
        random_sleep(min_d, max_d)
    
    if config.STRIKE_KEY is None:
        pydirectinput.click(button="left")
    else:
        keyboard.press(config.STRIKE_KEY)
        time.sleep(random.uniform(0.05, 0.09)) # Crisp solid hold
        keyboard.release(config.STRIKE_KEY)

def click_take_fish(x: int, y: int) -> None:
    click_at(x, y)
    random_sleep(0.2, 0.5)

def close_loot() -> None:
    random_sleep(0.1, 0.3)
    press_key(config.CLOSE_LOOT_KEY)
    random_sleep(0.05, 0.15)

# ──────────────────────────────────────────────
#  Reeling Mechanics
# ──────────────────────────────────────────────

def reel_left() -> None:
    release_key(config.REEL_RIGHT_KEY)
    hold_key(config.REEL_LEFT_KEY)

def reel_right() -> None:
    release_key(config.REEL_LEFT_KEY)
    hold_key(config.REEL_RIGHT_KEY)

def reel_stop() -> None:
    release_key(config.REEL_LEFT_KEY)
    release_key(config.REEL_RIGHT_KEY)
