"""
gui.py — GRIZZLYX Fish Macro GUI.

Modern dark-themed control panel with 3-box calibration system.
Matches the GRIZZLYX reference layout with sidebar navigation.
"""

import tkinter as tk
import customtkinter as ctk
import threading
import logging
import time
import os
import subprocess
import sys
from typing import Optional
from datetime import datetime
from threading import Event

import config
import main
import inputs

# Configure CTK
ctk.set_appearance_mode("Dark")
ctk.set_default_color_theme("blue")

# ══════════════════════════════════════════════
#  LOGGING REDIRECTOR
# ══════════════════════════════════════════════

class GuiLogHandler(logging.Handler):
    """Redirects logging output to the GUI textbox."""
    def __init__(self, callback):
        super().__init__()
        self.callback = callback

    def emit(self, record):
        msg = self.format(record)
        self.callback(msg)


class GRIZZLYX_GUI(ctk.CTk):
    def __init__(self):
        super().__init__()

        self.title("Khoapro MACRO")
        self.geometry("450x550")
        self.configure(fg_color="#1a1a2e")
        self.resizable(False, False)

        # State
        self.bot_running = False
        self.bot_thread = None
        self.stop_event = Event()
        self.gui_visible = True
        self.overlay_process = None
        self.catch_count = 0

        # ─── Layout ───
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)

        # Sidebar
        self.sidebar_frame = ctk.CTkFrame(self, width=120, corner_radius=0, fg_color="#16213e")
        self.sidebar_frame.grid(row=0, column=0, sticky="nsew")
        self.sidebar_frame.grid_rowconfigure(5, weight=1)

        self.logo_label = ctk.CTkLabel(
            self.sidebar_frame, text="KHOAPRO\nFISH MACRO",
            font=ctk.CTkFont(size=12, weight="bold"), text_color="#e94560"
        )
        self.logo_label.grid(row=0, column=0, padx=10, pady=(20, 30))

        # Sidebar buttons
        self.tab_buttons = {}
        tabs = ["General", "Visuals", "Settings", "Logs"]
        for i, name in enumerate(tabs):
            btn = ctk.CTkButton(
                self.sidebar_frame, text=name, width=100, height=35,
                fg_color="transparent", text_color="#a0a0b0",
                hover_color="#1a1a3e", anchor="w",
                font=ctk.CTkFont(size=11),
                command=lambda n=name: self.select_tab(n)
            )
            btn.grid(row=i + 1, column=0, padx=10, pady=2, sticky="ew")
            self.tab_buttons[name] = btn

        self.btn_exit = ctk.CTkButton(
            self.sidebar_frame, text="EXIT", width=80, height=28,
            fg_color="#2d2d3d", hover_color="#e94560",
            font=ctk.CTkFont(size=11, weight="bold"),
            command=self.on_closing
        )
        self.btn_exit.grid(row=6, column=0, padx=10, pady=(5, 15))

        # Main Content
        self.main_container = ctk.CTkFrame(self, fg_color="#1a1a2e")
        self.main_container.grid(row=0, column=1, sticky="nsew", padx=10, pady=10)
        self.main_container.grid_rowconfigure(1, weight=1)
        self.main_container.grid_columnconfigure(0, weight=1)

        # Status Header
        self.status_label = ctk.CTkLabel(
            self.main_container, text="STATUS: STANDBY",
            font=ctk.CTkFont(size=9, weight="bold"),
            text_color="#a0a0b0"
        )
        self.status_label.grid(row=0, column=0, sticky="ne", padx=5)

        self.frames = {}
        self.coord_labels = {}
        
        self._setup_tabs()
        self.setup_logging()
        self._register_hotkeys()
        self.select_tab("General")

    def _setup_tabs(self):
        self._setup_general_tab()
        self._setup_visuals_tab()
        self._setup_settings_tab()
        self._setup_logs_tab()

    def setup_logging(self):
        bot_logger = logging.getLogger("FishingBot")
        bot_logger.setLevel(logging.INFO)
        if not bot_logger.handlers:
            handler = GuiLogHandler(self.log_message)
            handler.setFormatter(logging.Formatter('%(message)s'))
            bot_logger.addHandler(handler)

    def _setup_general_tab(self):
        frame = ctk.CTkFrame(self.main_container, fg_color="transparent")
        self.frames["General"] = frame

        self.btn_toggle = ctk.CTkButton(
            frame, text="▶  START BOT  (F1)",
            command=self.toggle_bot, width=220, height=45,
            font=ctk.CTkFont(size=14, weight="bold"),
            fg_color="#0f3460", hover_color="#e94560",
            corner_radius=8
        )
        self.btn_toggle.pack(pady=(40, 20))

        self.catch_label = ctk.CTkLabel(
            frame, text="🐟  Caught: 0",
            font=ctk.CTkFont(size=24, weight="bold"),
            text_color="#e94560"
        )
        self.catch_label.pack(pady=10)

        # Simple Keybind Info
        inf = ctk.CTkFrame(frame, fg_color="#16213e", corner_radius=8)
        inf.pack(fill="x", padx=20, pady=30)
        ctk.CTkLabel(inf, text="[F1] Toggle Bot  |  Hotkeys active", font=ctk.CTkFont(size=9), text_color="#6a6a8a").pack(pady=10)

    def _setup_visuals_tab(self):
        frame = ctk.CTkFrame(self.main_container, fg_color="transparent")
        self.frames["Visuals"] = frame

        ctk.CTkLabel(frame, text="VISUALISER", font=ctk.CTkFont(size=11, weight="bold"), text_color="#e94560").pack(pady=(10, 5), anchor="w", padx=10)

        self.visualiser_box = ctk.CTkFrame(frame, width=280, height=120, fg_color="#0a0a1a", corner_radius=8)
        self.visualiser_box.pack(pady=5, padx=10, fill="x")
        self.visualiser_box.pack_propagate(False)

        self.visual_status = ctk.CTkLabel(self.visualiser_box, text="STANDBY", text_color="#3a3a5a", font=ctk.CTkFont(size=10))
        self.visual_status.place(relx=0.5, rely=0.5, anchor="center")

        ctk.CTkLabel(frame, text="SCAN REGIONS", font=ctk.CTkFont(size=10, weight="bold"), text_color="#a0a0b0").pack(pady=(15, 5), anchor="w", padx=10)

        areas = [("MINIGAME AREA", "MINIGAME_AREA", "#3498db"), ("STRIKE AREA", "STRIKE_AREA", "#e74c3c"), ("PULL AREA", "PULL_AREA", "#f39c12")]
        for name, key, color in areas:
            box = ctk.CTkFrame(frame, fg_color="#16213e", corner_radius=6)
            box.pack(fill="x", padx=10, pady=2)
            ctk.CTkLabel(box, text="●", text_color=color).pack(side="left", padx=8)
            ctk.CTkLabel(box, text=name, font=ctk.CTkFont(size=10), text_color="#d0d0e0").pack(side="left")
            
            # Label for ROI
            val = config.__dict__.get(key, {})
            l_str = f"({val.get('left',0)},{val.get('top',0)})"
            rlbl = ctk.CTkLabel(box, text=l_str, font=ctk.CTkFont(size=8), text_color="#5a5a7a")
            rlbl.pack(side="left", padx=5)
            self.coord_labels[key] = rlbl

            btn = ctk.CTkButton(box, text="Draw", width=50, height=22, fg_color="#0f3460", hover_color=color, font=ctk.CTkFont(size=9), command=lambda k=key: self.run_wizard_step(k))
            btn.pack(side="right", padx=8)

        self.btn_wizard = ctk.CTkButton(frame, text="⚡ RUN AUTO WIZARD", fg_color="#0f3460", hover_color="#e94560", height=32, font=ctk.CTkFont(size=11, weight="bold"), command=self.run_setup_wizard)
        self.btn_wizard.pack(pady=15, padx=10, fill="x")

    def _setup_settings_tab(self):
        """Matches user screenshot exactly."""
        frame = ctk.CTkFrame(self.main_container, fg_color="transparent")
        self.frames["Settings"] = frame

        ctk.CTkLabel(frame, text="COORDINATES", font=ctk.CTkFont(size=11, weight="bold"), text_color="#e94560").pack(pady=(10, 8), anchor="w", padx=10)

        # Assigned Key + Color Detection (one row)
        row1 = ctk.CTkFrame(frame, fg_color="#16213e", corner_radius=8)
        row1.pack(fill="x", padx=10, pady=5)

        ctk.CTkLabel(row1, text="ASSIGNED KEY", font=ctk.CTkFont(size=9, weight="bold"), text_color="#a0a0b0").pack(side="left", padx=(12, 5), pady=10)
        self.key_var = tk.StringVar(value=config.STRIKE_KEY or "w")
        self.key_menu = ctk.CTkOptionMenu(row1, values=["w", "space", "e", "f"], variable=self.key_var, command=self.update_strike_key, width=70, height=24, font=ctk.CTkFont(size=10), fg_color="#0f3460", button_color="#0f3460")
        self.key_menu.pack(side="left", padx=5)

        self.overlay_switch = ctk.CTkSwitch(row1, text="COLOUR DETECTION", font=ctk.CTkFont(size=9, weight="bold"), text_color="#a0a0b0", command=self.toggle_overlay, progress_color="#e94560")
        self.overlay_switch.pack(side="right", padx=12)
        self.overlay_switch.select()

        # Row 2: Auto Reel Toggle
        row2 = ctk.CTkFrame(frame, fg_color="#16213e", corner_radius=8)
        row2.pack(fill="x", padx=10, pady=5)

        self.auto_reel_switch = ctk.CTkSwitch(row2, text="AUTO REEL", font=ctk.CTkFont(size=9, weight="bold"), text_color="#a0a0b0", command=self.toggle_auto_reel, progress_color="#27ae60")
        self.auto_reel_switch.pack(side="left", padx=12, pady=10)
        if config.AUTO_REEL:
            self.auto_reel_switch.select()

        self.auto_cast_lure_switch = ctk.CTkSwitch(
            row2, text="AUTO FISH POINT", font=ctk.CTkFont(size=9, weight="bold"),
            text_color="#a0a0b0", command=self.toggle_auto_cast_lure,
            progress_color="#27ae60"
        )
        self.auto_cast_lure_switch.pack(side="right", padx=12, pady=10)
        if config.AUTO_CAST_LURE:
            self.auto_cast_lure_switch.select()

        # Row 3: Manual action toggles
        row3 = ctk.CTkFrame(frame, fg_color="#16213e", corner_radius=8)
        row3.pack(fill="x", padx=10, pady=5)

        self.auto_hook_switch = ctk.CTkSwitch(
            row3, text="AUTO HOOK", font=ctk.CTkFont(size=9, weight="bold"),
            text_color="#a0a0b0", command=self.toggle_auto_hook,
            progress_color="#27ae60"
        )
        self.auto_hook_switch.pack(side="left", padx=12, pady=10)
        if getattr(config, "AUTO_HOOK", True):
            self.auto_hook_switch.select()

        self.auto_take_fish_switch = ctk.CTkSwitch(
            row3, text="AUTO TAKE FISH", font=ctk.CTkFont(size=9, weight="bold"),
            text_color="#a0a0b0", command=self.toggle_auto_take_fish,
            progress_color="#27ae60"
        )
        self.auto_take_fish_switch.pack(side="right", padx=12, pady=10)
        if getattr(config, "AUTO_TAKE_FISH", True):
            self.auto_take_fish_switch.select()

        # Big Buttons
        points = [("TAKE FISH", "TAKE_FISH_POINT"), ("FISH POINT", "FISH_POINT")]
        for name, key in points:
            btn = ctk.CTkButton(frame, text=name, fg_color="#2d2d31", hover_color="#e94560", height=45, font=ctk.CTkFont(size=12, weight="bold"), command=lambda k=key: self.run_point_picker(k))
            btn.pack(pady=(12, 2), padx=10, fill="x")
            
            val = config.__dict__.get(key, {"x":0, "y":0})
            p_str = f"{val.get('x',0)}, {val.get('y',0)}"
            plbl = ctk.CTkLabel(frame, text=p_str, font=ctk.CTkFont(size=10), text_color="#6a6a8a")
            plbl.pack(pady=(0, 5))
            self.coord_labels[key] = plbl

        # Mouse position
        m_box = ctk.CTkFrame(frame, fg_color="#16213e", corner_radius=6)
        m_box.pack(fill="x", padx=10, pady=(15, 5))
        ctk.CTkLabel(m_box, text="MOUSE POSITION", font=ctk.CTkFont(size=8), text_color="#a0a0b0").pack(pady=(5,0), padx=10, anchor="w")
        self.mouse_pos_label = ctk.CTkLabel(m_box, text="0, 0", font=ctk.CTkFont(size=14, weight="bold"), text_color="#e94560")
        self.mouse_pos_label.pack(pady=(0,5), padx=10, anchor="w")
        self._track_mouse()

    def _setup_logs_tab(self):
        frame = ctk.CTkFrame(self.main_container, fg_color="transparent")
        self.frames["Logs"] = frame
        ctk.CTkLabel(frame, text="LOGS", font=ctk.CTkFont(size=11, weight="bold"), text_color="#e94560").pack(pady=(10, 5), anchor="w", padx=10)
        self.textbox = ctk.CTkTextbox(frame, fg_color="#0a0a1a", text_color="#7a7a9a", font=ctk.CTkFont(size=9), corner_radius=8)
        self.textbox.pack(padx=10, pady=5, fill="both", expand=True)
        self.textbox.configure(state="disabled")

    # ─── Actions ───

    def select_tab(self, name):
        for frame in self.frames.values(): frame.grid_forget()
        self.frames[name].grid(row=1, column=0, sticky="nsew")
        for n, btn in self.tab_buttons.items():
            if n == name: btn.configure(fg_color="#0f3460", text_color="#ffffff")
            else: btn.configure(fg_color="transparent", text_color="#a0a0b0")

    def toggle_bot(self):
        if not self.bot_running: self.start_bot()
        else: self.stop_bot()

    def start_bot(self):
        if self.bot_thread is not None and self.bot_thread.is_alive():
            return
        self.bot_running = True
        self.stop_event.clear()
        self.status_label.configure(text="STATUS: ACTIVE", text_color="#27ae60")
        self.btn_toggle.configure(text="■  STOP BOT  (F1)", fg_color="#e94560", hover_color="#c0392b")
        self.visual_status.configure(text="SCANNING SCREEN...", text_color="#27ae60")
        self.log_message("🚀 Bot started.")
        inst = main.FishingBot(self.stop_event, self.update_catch_count, self.update_pipeline)
        self.bot_thread = threading.Thread(target=inst.run, daemon=True)
        self.bot_thread.start()
        self.after(100, self._check_bot_thread, self.bot_thread)

    def _check_bot_thread(self, thread):
        if thread is not self.bot_thread or not self.bot_running:
            return
        if thread.is_alive():
            self.after(100, self._check_bot_thread, thread)
        else:
            self.stop_bot()

    def stop_bot(self):
        self.bot_running = False
        self.stop_event.set()
        self.status_label.configure(text="STATUS: STANDBY", text_color="#a0a0b0")
        self.btn_toggle.configure(text="▶  START BOT  (F1)", fg_color="#0f3460", hover_color="#e94560")
        self.visual_status.configure(text="STANDBY", text_color="#3a3a5a")
        inputs.release_all()
        self.log_message("🛑 Bot stopped.")

    def log_message(self, msg):
        if threading.current_thread() is not threading.main_thread():
            self.after(0, lambda m=msg: self.log_message(m))
            return
        ts = datetime.now().strftime("%H:%M:%S")
        try:
            self.textbox.configure(state="normal")
            self.textbox.insert("end", f"[{ts}] {msg}\n")
            self.textbox.see("end")
            self.textbox.configure(state="disabled")
        except Exception: pass

    def update_catch_count(self, count):
        if threading.current_thread() is not threading.main_thread():
            self.after(0, lambda c=count: self.update_catch_count(c))
            return
        self.catch_label.configure(text=f"🐟  Caught: {count}")

    def update_pipeline(self, stage, msg):
        if threading.current_thread() is not threading.main_thread():
            self.after(0, lambda s=stage, m=msg: self.update_pipeline(s, m))
            return
        self.visual_status.configure(text=msg)

    def update_strike_key(self, key):
        config.update_config("STRIKE_KEY", key)
        config.update_config("HOOK_KEY", key) # Sync Hook and Strike keys
        self.log_message(f"⌨ Strike & Hook Key set to: {key}")

    def toggle_overlay(self):
        if self.overlay_switch.get() == 1:
            try:
                self.overlay_process = subprocess.Popen([sys.executable, "overlay.py"], cwd=os.path.dirname(__file__))
                self.log_message("🔍 Overlay ON")
            except Exception as e: self.log_message(f"❌ Overlay error: {e}")
        else:
            if self.overlay_process:
                self.overlay_process.terminate()
                self.overlay_process = None
                self.log_message("🔍 Overlay OFF")

    def toggle_auto_reel(self):
        enabled = self.auto_reel_switch.get() == 1
        config.update_config("AUTO_REEL", enabled)
        self.log_message(f"🎣 Auto Reel (Minigame): {'ON' if enabled else 'OFF'}")

    def toggle_auto_cast_lure(self):
        enabled = self.auto_cast_lure_switch.get() == 1
        config.update_config("AUTO_CAST_LURE", enabled)
        self.log_message(
            f"🎣 Auto Fish Point: {'ON' if enabled else 'OFF (manual cast, waiting for bite)'}"
        )

    def toggle_auto_hook(self):
        enabled = self.auto_hook_switch.get() == 1
        config.update_config("AUTO_HOOK", enabled)
        self.log_message(f"🎣 Auto Hook: {'ON' if enabled else 'OFF (Manual Hook)'}")

    def toggle_auto_take_fish(self):
        enabled = self.auto_take_fish_switch.get() == 1
        config.update_config("AUTO_TAKE_FISH", enabled)
        self.log_message(f"🐟 Auto Take Fish: {'ON' if enabled else 'OFF (Manual Take Fish)'}")

    def run_setup_wizard(self):
        def wt():
            steps = ["MINIGAME_AREA", "STRIKE_AREA", "PULL_AREA"]
            for s in steps: self.run_wizard_step(s, wait=True)
            self.log_message("✅ Setup complete!")
        threading.Thread(target=wt, daemon=True).start()

    def run_wizard_step(self, area_name, wait=False):
        try:
            proc = subprocess.Popen([sys.executable, "overlay.py", "wizard", area_name], cwd=os.path.dirname(__file__))
            if wait: proc.wait()
            else:
                def rf():
                    proc.wait()
                    self._refresh_coord_label(area_name)
                threading.Thread(target=rf, daemon=True).start()
            self._refresh_coord_label(area_name)
        except Exception as e: self.log_message(f"❌ Wizard error: {e}")

    def run_point_picker(self, target_key):
        try:
            proc = subprocess.Popen([sys.executable, "overlay.py", "point", target_key], cwd=os.path.dirname(__file__))
            def wr():
                proc.wait()
                self._refresh_coord_label(target_key)
            threading.Thread(target=wr, daemon=True).start()
        except Exception as e: self.log_message(f"❌ Point Picker error: {e}")

    def _refresh_coord_label(self, name):
        if threading.current_thread() is not threading.main_thread():
            self.after(0, lambda n=name: self._refresh_coord_label(n))
            return
        import importlib
        importlib.reload(config)
        val = config.__dict__.get(name, {})
        if name in self.coord_labels:
            if "left" in val: txt = f"({val.get('left', 0)},{val.get('top',0)})"
            else: txt = f"{val.get('x',0)}, {val.get('y',0)}"
            self.coord_labels[name].configure(text=txt)

    def _track_mouse(self):
        try:
            import ctypes
            class POINT(ctypes.Structure): _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]
            pt = POINT()
            ctypes.windll.user32.GetCursorPos(ctypes.byref(pt))
            self.mouse_pos_label.configure(text=f"{pt.x}, {pt.y}")
        except Exception: pass
        self.after(100, self._track_mouse)

    def _register_hotkeys(self):
        try:
            import keyboard
            keyboard.add_hotkey(config.HOTKEY_TOGGLE, lambda: self.after(0, self.toggle_bot))
            # keyboard.add_hotkey("F4", self.toggle_overlay) # Disabled to prevent screen lock
        except Exception: pass

    def on_closing(self):
        self.stop_bot()
        if self.overlay_process: self.overlay_process.terminate()
        self.destroy()
        sys.exit()

if __name__ == "__main__":
    app = GRIZZLYX_GUI()
    app.protocol("WM_DELETE_WINDOW", app.on_closing)
    app.mainloop()
