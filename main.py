"""
main.py — Autonomous Fishing Bot State Machine.

Refactored for 3-BOX system. Supports both CLI and GUI (Threaded) modes.
Master Update: Predictive tracking via vision.py capture thread + EMA smoothing.
"""

import sys
import time
import logging
from enum import Enum, auto
from threading import Event
from typing import Callable, Optional

import config
import vision
import inputs

logger = logging.getLogger("FishingBot")


class State(Enum):
    IDLE = auto()
    WAITING = auto()
    MINIGAME = auto()
    LOOTING = auto()


class FishingBot:
    def __init__(self,
                 stop_event: Event,
                 catch_callback: Optional[Callable[[int], None]] = None,
                 pipeline_callback: Optional[Callable[[int, str], None]] = None):
        self.stop_event = stop_event
        self.catch_callback = catch_callback
        self.pipeline_callback = pipeline_callback

        self.state = State.IDLE
        self.fish_count = 0
        self.strike_count = 0

    def log(self, msg: str):
        logger.info(msg)

    def update_pipeline(self, stage: int, msg: str):
        if self.pipeline_callback:
            self.pipeline_callback(stage, msg)

    def is_stopped(self) -> bool:
        return self.stop_event.is_set()

    def run(self):
        self.log("🚀 Bot starting...")
        self.state = State.IDLE
        try:
            while not self.is_stopped():
                if self.state == State.IDLE:
                    self.state = self.handle_idle()
                elif self.state == State.WAITING:
                    self.state = self.handle_waiting()
                elif self.state == State.MINIGAME:
                    self.state = self.handle_minigame()
                elif self.state == State.LOOTING:
                    self.state = self.handle_looting()
                time.sleep(0.01)
        except Exception as e:
            self.log(f"❌ Error in bot loop: {e}")
        finally:
            vision.stop_capture_thread()
            inputs.release_all()
            self.log(f"📊 Session ended. Total caught: {self.fish_count}")

    # ──────────────────────────────────────────
    #  IDLE
    # ──────────────────────────────────────────
    def handle_idle(self) -> State:
        self.update_pipeline(1, "Searching Lure")
        self.update_pipeline(2, "STANDBY")
        self.update_pipeline(3, "STANDBY")
        self.log("🎣 Searching for lure in water...")
        start_time = time.time()

        while not self.is_stopped():
            if time.time() - start_time > config.LURE_TIMEOUT:
                self.log("⏰ Lure timeout. Retrying cast...")
                start_time = time.time()
                inputs.random_sleep(0.5, 1.0)
                continue

            if config.FISH_POINT["x"] != 0 or config.FISH_POINT["y"] != 0:
                fx, fy = config.FISH_POINT["x"], config.FISH_POINT["y"]
                self.log(f"📍 Using manual FISH POINT at ({fx}, {fy})")
                self.update_pipeline(1, "Clicking Point")
                inputs.focus_window()
                inputs.click_lure(fx, fy)
                inputs.random_sleep(*config.CAST_TO_WAIT_DELAY)
                return State.WAITING

            lure_pos = vision.find_lure_position()
            if lure_pos:
                lx, ly = lure_pos
                self.log(f"🪝 Lure found at ({lx}, {ly})! Clicking...")
                self.update_pipeline(1, "Clicking Lure")
                inputs.focus_window()
                inputs.click_lure(lx, ly)
                inputs.random_sleep(*config.CAST_TO_WAIT_DELAY)
                return State.WAITING

            inputs.random_sleep(*config.LURE_SCAN_INTERVAL)
        return State.IDLE

    # ──────────────────────────────────────────
    #  WAITING
    # ──────────────────────────────────────────
    def handle_waiting(self) -> State:
        self.update_pipeline(1, "Line Cast")
        self.update_pipeline(2, "Waiting Bite")
        self.log("👁️ Waiting for bite/strike...")
        start_time = time.time()

        while not self.is_stopped():
            if time.time() - start_time > config.BITE_TIMEOUT:
                self.log("⏰ Bite timeout. Re-casting.")
                return State.IDLE

            strike_seen = vision.detect_strike()
            bite_seen   = vision.detect_bite()
            bar_full    = vision.detect_pull_bar_full()

            if strike_seen or bite_seen or bar_full:
                reason = ("STRIKE TEXT" if strike_seen
                          else ("MINIGAME BAR" if bite_seen else "BAR FULL"))
                self.log(f"🐟 Fish ON! ({reason}) Hooking...")
                self.update_pipeline(1, "Fish Hooked")
                self.update_pipeline(2, "Starting Game")

                inputs.focus_window()
                inputs.hook_fish()

                self.log("⏳ Waiting for minigame UI to load...")
                wait_start = time.time()
                ui_loaded = False
                while time.time() - wait_start < 3.0:
                    if vision.detect_minigame_active():
                        ui_loaded = True
                        break
                    time.sleep(0.1)
                    if self.is_stopped():
                        break

                if ui_loaded:
                    return State.MINIGAME
                else:
                    self.log("⏩ No minigame UI. Instant catch → Looting!")
                    return State.LOOTING

            inputs.random_sleep(*config.BITE_SCAN_INTERVAL)
        return State.WAITING

    # ──────────────────────────────────────────
    #  MINIGAME
    # ──────────────────────────────────────────
    def handle_minigame(self) -> State:
        self.update_pipeline(1, "Minigame Active")
        self.update_pipeline(2, "Reeling...")
        self.log("🕹️ Minigame started...")
        self.strike_count = 0
        frames_no_ui = 0

        # Reset vision and start capture
        vision.reset_smoother()
        vision.start_capture_thread()
        self.log("🧵 Capture thread started.")

        last_reel_dir = 0 # 0: None, 1: Right, -1: Left
        last_strike_scan: float = 0.0
        last_switch_time: float = 0.0
        last_seen_time: float = time.perf_counter()
        
        while not self.is_stopped():
            now = time.perf_counter()

            # 1. Minigame liveness check (Mss grab)
            frame = vision.grab_region(config.MINIGAME_AREA)
            if not vision.detect_minigame_active(frame):
                frames_no_ui += 1
                if frames_no_ui >= 6:
                    self.log("✅ Minigame finished.")
                    vision.stop_capture_thread()
                    inputs.release_all()
                    return State.LOOTING
                time.sleep(0.002)
                continue
            else:
                frames_no_ui = 0

            # 2. Strike / Pull check (Throttled 15Hz)
            if now - last_strike_scan > 0.066:
                last_strike_scan = now
                if vision.detect_strike() or vision.detect_pull_bar_full():
                    self.update_pipeline(2, "STRIKE!")
                    self.strike_count += 1
                    self.log(f"⚡ STRIKE #{self.strike_count}!")
                    inputs.reel_stop()
                    last_reel_dir = 0
                    inputs.strike_fish()
                    time.sleep(0.5) # Pause to let animation finish
                    continue

            # 3. Shadow-Anchor Tracking
            raw_target_x, fish_l, fish_r, bar_x, fish_dir = vision.get_fish_and_bar_x(frame)

            # 4. Điều khiển (SHADOW-ANCHOR HYSTERESIS)
            if raw_target_x is not None and bar_x is not None:
                last_seen_time = now # Update last seen
                diff = raw_target_x - bar_x
                start_threshold = 5
                stop_threshold = 1

                # SWITCH PROTECTION: Tránh spam A-D liên tục nếu mục tiêu nhảy
                can_switch = (now - last_switch_time > 0.030)

                if last_reel_dir == 0:
                    if diff > start_threshold:
                        inputs.reel_right()
                        last_reel_dir = 1
                    elif diff < -start_threshold:
                        inputs.reel_left()
                        last_reel_dir = -1
                else: 
                    # Nếu cần đổi chiều (Ví dụ: Từ đang qua Phải -> sang Trái)
                    if (last_reel_dir == 1 and diff < -start_threshold) or \
                       (last_reel_dir == -1 and diff > start_threshold):
                        if can_switch:
                            inputs.reel_stop()
                            last_reel_dir = 0
                            last_switch_time = now
                    # Nếu đã vào tới tâm thì dừng
                    elif (last_reel_dir == 1 and diff < stop_threshold) or \
                         (last_reel_dir == -1 and diff > -stop_threshold):
                        inputs.reel_stop()
                        last_reel_dir = 0
            else:
                # Mất dấu -> Persistence Check
                time_since_last_seen = (now - last_seen_time) * 1000.0 # to ms
                
                if time_since_last_seen > config.TRACKING_PERSISTENCE_MS:
                    if last_reel_dir != 0:
                        self.log(f"Track lost for {int(time_since_last_seen)}ms. Stopping.")
                        inputs.reel_stop()
                        last_reel_dir = 0
                else:
                    # Trong khoảng thời gian bao dung -> Giữ nguyên hướng quay cũ
                    pass 

            time.sleep(0.001)

        vision.stop_capture_thread()
        return State.MINIGAME

    # ──────────────────────────────────────────
    #  LOOTING
    # ──────────────────────────────────────────
    def handle_looting(self) -> State:
        self.update_pipeline(1, "Catch Finished")
        self.update_pipeline(2, "Taking Fish")
        self.update_pipeline(3, "FINISHED")
        self.log("💰 Looting window open...")

        inputs.random_sleep(*config.LOOT_WAIT_DURATION)

        start_time = time.time()
        clicked = False
        while not self.is_stopped() and (time.time() - start_time < config.TAKE_FISH_TIMEOUT):
            if config.TAKE_FISH_POINT["x"] != 0 or config.TAKE_FISH_POINT["y"] != 0:
                tx, ty = config.TAKE_FISH_POINT["x"], config.TAKE_FISH_POINT["y"]
                self.log(f"📍 Using manual TAKE FISH point at ({tx}, {ty})")
                inputs.focus_window()
                inputs.click_take_fish(tx, ty)
                clicked = True
                break

            btn = vision.find_take_fish_button()
            if btn:
                self.log(f"🐟 Clicking 'Take Fish' at {btn}")
                inputs.focus_window()
                inputs.click_take_fish(btn[0], btn[1])
                clicked = True
                break
            inputs.random_sleep(*config.TAKE_FISH_SCAN_INTERVAL)

        if not clicked:
            self.log("⚠ Button not found, using Escape fallback.")
            inputs.close_loot()

        self.fish_count += 1
        if self.catch_callback:
            self.catch_callback(self.fish_count)

        inputs.random_sleep(*config.LOOT_TO_IDLE_DELAY)
        return State.IDLE


if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO,
        format='[%(asctime)s] %(message)s',
        datefmt='%H:%M:%S'
    )
    stop_event = Event()
    bot = FishingBot(stop_event)
    try:
        bot.run()
    except KeyboardInterrupt:
        stop_event.set()
        print("\n🛑 Stopped by user.")