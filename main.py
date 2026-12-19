"""
main.py — Autonomous Fishing Bot State Machine.

Refactored for 3-BOX system. Supports both CLI and GUI (Threaded) modes.
Master Update: Predictive tracking via vision.py capture thread + EMA smoothing.
"""

import sys
import time
import logging
import random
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


class ReelController:
    """Steer the bracket center toward the fish center using held A/D inputs."""

    def __init__(self):
        self.direction = 0
        self.pending_direction = 0
        self.pending_since = 0.0

    def stop(self):
        if self.direction:
            inputs.reel_stop()
        self.direction = 0
        self.pending_direction = 0

    def update(self, result, frame_time):
        stop_distance = config.REEL_DEADZONE
        start_distance = max(config.REEL_START_THRESHOLD, stop_distance + 1)
        radius = (result["bar_w"] - 1) / 2
        center = result["bar_x"]
        # Limit the aim to where the bracket center can physically reach.
        left_limit = result["track_l"] + radius
        right_limit = result["track_r"] - radius
        target = max(left_limit, min(right_limit, result["target_x"]))
        offset = target - center
        brake = result["bar_vel"] * config.BAR_BRAKE_LOOKAHEAD_MS / 1000

        if self.direction:
            # Continue a matched-speed hold, but release as the bar overtakes the fish.
            lead = result["target_x"] - result["pos_x"]
            following = lead * self.direction > stop_distance and left_limit < target < right_limit
            release_at = -stop_distance if following else stop_distance
            coast = max(0, brake * self.direction)
            if offset * self.direction - coast > release_at:
                return
            self.stop()

        # Coasting can justify a release, but cannot command the opposite key.
        direction = 1 if offset > 0 else -1
        if abs(offset) < start_distance or (offset - brake) * direction <= stop_distance:
            self.pending_direction = 0
            return

        # Correct a clearly measured center error immediately. Only small
        # corrections need brief confirmation against pixel noise.
        measured_error = result["pos_x"] - center
        clear_error = measured_error * direction >= 2 * start_distance
        if direction != self.pending_direction:
            self.pending_direction = direction
            self.pending_since = frame_time
        if clear_error or (frame_time - self.pending_since) * 1000 >= config.SWITCH_GUARD_MS:
            if direction > 0:
                inputs.reel_right()
            else:
                inputs.reel_left()
            self.direction = direction
            self.pending_direction = 0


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

    def auto_cast_lure_enabled(self) -> bool:
        return config.AUTO_CAST_LURE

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
        if not self.auto_cast_lure_enabled():
            self.update_pipeline(1, "Manual Cast")
            self.update_pipeline(2, "Waiting Bite")
            self.log("🎣 Auto Cast Lure is off. Waiting for bite...")
            return State.WAITING

        self.update_pipeline(1, "Searching Lure")
        self.update_pipeline(2, "STANDBY")
        self.update_pipeline(3, "STANDBY")
        self.log("🎣 Searching for lure in water...")
        start_time = time.time()

        while not self.is_stopped():
            if not self.auto_cast_lure_enabled():
                self.update_pipeline(1, "Manual Cast")
                self.update_pipeline(2, "Waiting Bite")
                self.log("🎣 Auto Cast Lure was turned off. Waiting for bite...")
                return State.WAITING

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
        strike_baseline = vision.build_strike_baseline()
        manual_hook_prompted = False

        while not self.is_stopped():
            if time.time() - start_time > config.BITE_TIMEOUT:
                if self.auto_cast_lure_enabled():
                    self.log("⏰ Bite timeout. Re-casting.")
                    return State.IDLE
                self.log("⏰ Still waiting for a manual cast and bite.")
                return State.WAITING

            if vision.detect_minigame_active():
                self.log("🎮 Minigame already active. Taking over...")
                return State.MINIGAME

            if vision.detect_strike(baseline_mask=strike_baseline):
                if not getattr(config, "AUTO_HOOK", True):
                    if not manual_hook_prompted:
                        self.log("🐟 STRIKE! Auto Hook is off. Hook the fish manually.")
                        self.update_pipeline(2, "Manual Hook")
                        manual_hook_prompted = True
                    inputs.random_sleep(*config.BITE_SCAN_INTERVAL)
                    continue

                delay = random.choice(config.HOOK_REACTION_SECONDS)
                hook_due = time.perf_counter() + delay
                self.log(f"🐟 STRIKE! Hook in {delay:g}s.")
                self.update_pipeline(2, f"Hook in {delay:g}s")

                inputs.focus_window()
                if self.stop_event.wait(max(0.0, hook_due - time.perf_counter())):
                    return State.WAITING
                if vision.detect_minigame_active():
                    return State.MINIGAME
                if self.is_stopped():
                    return State.WAITING
                inputs.hook_fish()
                self.update_pipeline(1, "Fish Hooked")
                self.update_pipeline(2, "Starting Game")

                self.log("⏳ Waiting for minigame UI to load...")
                wait_start = time.time()
                ui_loaded = False
                while time.time() - wait_start < 3.0:
                    if vision.detect_minigame_active():
                        ui_loaded = True
                        break
                    time.sleep(0.08)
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

        pull_baseline = vision.build_pull_baseline()
        vision.reset_smoother()
        vision.start_capture_thread()
        self.log("🧵 Capture thread started.")

        last_seq = -1
        reel = ReelController()
        next_net_scan = 0.0
        pull_due: float | None = None
        last_frame_time = time.perf_counter()

        while not self.is_stopped():
            frame, frame_t, seq = vision.get_next_frame(last_seq, timeout=0.015)
            if frame is None or seq == last_seq:
                frame_gap = time.perf_counter() - last_frame_time
                if frame_gap * 1000 >= config.TRACKING_PERSISTENCE_MS:
                    reel.stop()
                if frame_gap > 1.0:
                    raise RuntimeError("No minigame frames received. Check the minigame capture region.")
                continue
            last_seq = seq
            now = time.perf_counter()
            last_frame_time = now

            # 1. Single-pass liveness + fish/bracket vision
            res = vision.analyze_minigame_frame(frame, frame_t)
            if not res["active"]:
                pull_due = None
                reel.stop()
                frames_no_ui += 1
                if frames_no_ui >= 6:
                    self.log("✅ Minigame finished.")
                    vision.stop_capture_thread()
                    inputs.release_all()
                    return State.LOOTING
                continue
            else:
                frames_no_ui = 0

            # Keep steering while the net is visible and its reaction delay runs.
            if now >= next_net_scan:
                next_net_scan = now + 0.025
                if not vision.detect_pull_bar_full(baseline_mask=pull_baseline):
                    pull_due = None
                elif pull_due is None:
                    delay = random.choice(config.PULL_REACTION_SECONDS)
                    pull_due = now + delay
                    self.log(f"🥅 Green net detected. Pull in {delay:g}s.")

                if self.is_stopped():
                    break
                if pull_due is not None and now >= pull_due:
                    pull_due = None
                    self.update_pipeline(2, "NET CATCH!")
                    self.strike_count += 1
                    self.log(f"🥅 GREEN NET #{self.strike_count}! Pressing {config.STRIKE_KEY or 'click'}...")
                    reel.stop()
                    inputs.strike_fish(delay=(0.0, 0.0))
                    next_net_scan = time.perf_counter() + 0.45

                    # Short check up to 0.30s to see if catch finished immediately
                    check_end = time.perf_counter() + 0.30
                    closed = False
                    while not self.is_stopped() and time.perf_counter() < check_end:
                        if not vision.detect_minigame_active():
                            closed = True
                            break
                        time.sleep(0.03)
                    if closed:
                        self.log("✅ Minigame finished (net catch).")
                        vision.stop_capture_thread()
                        inputs.release_all()
                        return State.LOOTING
                    self.update_pipeline(2, "Reeling...")
                    continue

            if not config.AUTO_REEL:
                reel.stop()
            elif res["pos_x"] is not None and res["bar_x"] is not None:
                reel.update(res, frame_t)
            else:
                reel.stop()

        vision.stop_capture_thread()
        inputs.release_all()
        return State.MINIGAME

    # ──────────────────────────────────────────
    #  LOOTING
    # ──────────────────────────────────────────
    def handle_looting(self) -> State:
        self.update_pipeline(1, "Catch Finished")

        if not getattr(config, "AUTO_TAKE_FISH", True):
            self.update_pipeline(2, "Manual Take Fish")
            self.log("🐟 Auto Take Fish is off. Take the fish manually to continue.")

            take_fish_roi = dict(config.TAKE_FISH_ROI)
            take_point = config.TAKE_FISH_POINT
            if take_point["x"] != 0 or take_point["y"] != 0:
                take_fish_roi["left"] = take_point["x"] - take_fish_roi["width"] // 2
                take_fish_roi["top"] = take_point["y"] - take_fish_roi["height"] // 2

            button_seen = False
            button_missing_since = None
            manual_take_completed = False
            while not self.is_stopped() and not config.AUTO_TAKE_FISH:
                if vision.find_take_fish_button(take_fish_roi):
                    button_seen = True
                    button_missing_since = None
                elif button_seen:
                    now = time.perf_counter()
                    if button_missing_since is None:
                        button_missing_since = now
                    elif now - button_missing_since >= 0.5:
                        manual_take_completed = True
                        break
                inputs.random_sleep(*config.MANUAL_TAKE_FISH_SCAN_INTERVAL)

            if self.is_stopped():
                return State.LOOTING

            if manual_take_completed:
                self.fish_count += 1
                if self.catch_callback:
                    self.catch_callback(self.fish_count)
                inputs.random_sleep(*config.LOOT_TO_IDLE_DELAY)
                if not self.auto_cast_lure_enabled():
                    self.update_pipeline(1, "Line Cast")
                    self.update_pipeline(2, "Waiting Bite")
                    self.log("🐟 Fish taken. Waiting for the next bite...")
                    return State.WAITING
                return State.IDLE

        self.update_pipeline(2, "Taking Fish")
        self.update_pipeline(3, "FINISHED")
        self.log("💰 Looting window open...")

        inputs.random_sleep(*config.LOOT_WAIT_DURATION)

        start_time = time.time()
        clicked = False
        while not self.is_stopped() and (time.time() - start_time < config.TAKE_FISH_TIMEOUT):
            if not config.AUTO_TAKE_FISH:
                return State.LOOTING
            if config.TAKE_FISH_POINT["x"] != 0 or config.TAKE_FISH_POINT["y"] != 0:
                tx, ty = config.TAKE_FISH_POINT["x"], config.TAKE_FISH_POINT["y"]
                self.log(f"📍 Using manual TAKE FISH point at ({tx}, {ty})")
                if not config.AUTO_TAKE_FISH:
                    return State.LOOTING
                inputs.focus_window()
                inputs.click_take_fish(tx, ty)
                clicked = True
                break

            btn = vision.find_take_fish_button()
            if btn:
                self.log(f"🐟 Clicking 'Take Fish' at {btn}")
                if not config.AUTO_TAKE_FISH:
                    return State.LOOTING
                inputs.focus_window()
                inputs.click_take_fish(btn[0], btn[1])
                clicked = True
                break
            inputs.random_sleep(*config.TAKE_FISH_SCAN_INTERVAL)

        if not clicked:
            if not config.AUTO_TAKE_FISH:
                return State.LOOTING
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
