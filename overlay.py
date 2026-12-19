"""
overlay.py — Transparent screen overlay for the Fishing Bot.

Shows the 3 detection boxes on screen:
  1. MINIGAME AREA (blue)
  2. STRIKE AREA (red)
  3. PULL AREA (orange)

Also supports wizard mode for drawing boxes interactively.
"""

import tkinter as tk
import win32gui
import win32con
import win32api
import config
import diagnostics
import numpy as np


class ROIOverlay:
    def __init__(self, wizard_mode=False, point_mode=False, target_roi=None, callback=None):
        self.root = tk.Tk()
        self.root.title("Fishing Bot Overlay")
        self.root.overrideredirect(True)
        self.root.attributes("-topmost", True)

        # Virtual screen dimensions (multi-monitor support)
        self.v_left = win32api.GetSystemMetrics(win32con.SM_XVIRTUALSCREEN)
        self.v_top = win32api.GetSystemMetrics(win32con.SM_YVIRTUALSCREEN)
        self.v_width = win32api.GetSystemMetrics(win32con.SM_CXVIRTUALSCREEN)
        self.v_height = win32api.GetSystemMetrics(win32con.SM_CYVIRTUALSCREEN)

        self.root.geometry(f"{self.v_width}x{self.v_height}+{self.v_left}+{self.v_top}")
        self.canvas = tk.Canvas(self.root, width=self.v_width, height=self.v_height, highlightthickness=0)
        self.canvas.pack()

        self.hwnd = self.root.winfo_id()
        self.wizard_mode = wizard_mode
        self.point_mode = point_mode
        self.target_roi = target_roi
        self.callback = callback

        self.start_x = None
        self.start_y = None
        self.temp_rect = None

        if self.point_mode:
            self._setup_point_picker()
        elif self.wizard_mode:
            self._setup_wizard()
        else:
            self._setup_overlay()

    def _setup_point_picker(self):
        """Setup mode for picking a single pixel."""
        self.root.config(bg="gray10")
        self.canvas.config(bg="gray10")
        self.root.attributes("-alpha", 0.5)
        self.root.config(cursor="tcross")

        lbl = tk.Label(
            self.root,
            text=f"SET POINT: {self.target_roi.replace('_', ' ')}\n\nClick the exact spot on the game screen.\nPress ESC to cancel.",
            fg="white", bg="#e94560",
            font=("Arial", 14, "bold"),
            padx=20, pady=10
        )
        lbl.place(relx=0.5, rely=0.1, anchor="center")

        self.root.bind("<Button-1>", self.on_point_click)
        self.root.bind("<Escape>", lambda e: self.root.destroy())

    def on_point_click(self, event):
        abs_x = event.x + self.v_left
        abs_y = event.y + self.v_top
        
        point_data = {"x": int(abs_x), "y": int(abs_y)}
        config.update_config(self.target_roi, point_data)
        print(f"📍 {self.target_roi} set to {point_data}")
        self.root.destroy()

    def _setup_wizard(self):
        """Setup wizard mode for drawing a box."""
        self.root.config(bg="gray10")
        self.canvas.config(bg="gray10")
        self.root.attributes("-alpha", 0.5) # Slightly clearer
        self.root.config(cursor="cross")

        # Friendly name mapping
        friendly_names = {
            "MINIGAME_AREA": "MINIGAME AREA\n(Cover the long blue fishing bar + FISH ON!)",
            "STRIKE_AREA": "STRIKE AREA\n(Cover the 'STRIKE!' text above your character)",
            "PULL_AREA": "PULL AREA\n(Cover the green NET icon next to pull bar)",
        }
        self.label_text = friendly_names.get(self.target_roi, self.target_roi)

        self.info_lbl = tk.Label(
            self.root,
            text=f"DRAWING: {self.label_text}\n\nDrag to select.\nPress ESC to cancel.",
            fg="white", bg="#e94560",
            font=("Arial", 14, "bold"),
            padx=20, pady=10, justify="center"
        )
        self.info_lbl.place(relx=0.5, rely=0.1, anchor="center")

        self.root.bind("<Button-1>", self.on_press)
        self.root.bind("<B1-Motion>", self.on_drag)
        self.root.bind("<ButtonRelease-1>", self.on_release)
        self.root.bind("<Escape>", lambda e: self.root.destroy())
        
        # In wizard mode, also show existing boxes to help alignment
        self.update_wizard_view()

    def update_wizard_view(self):
        """Shows existing boxes even in wizard mode."""
        if not self.wizard_mode: return
        self.canvas.delete("existing")
        
        areas = [
            ("MINIGAME", config.MINIGAME_AREA, "#3498db"),
            ("STRIKE", config.STRIKE_AREA, "#e74c3c"),
            ("PULL", config.PULL_AREA, "#f39c12"),
        ]
        
        for name, roi, color in areas:
            # Don't draw the one we are currently re-drawing as "existing"
            if self.target_roi.startswith(name.split()[0]): continue
            
            x1 = roi["left"] - self.v_left
            y1 = roi["top"] - self.v_top
            x2 = x1 + roi["width"]
            y2 = y1 + roi["height"]
            
            self.canvas.create_rectangle(x1, y1, x2, y2, outline=color, width=1, dash=(4, 4), tags="existing")
            self.canvas.create_text(x1, y1-5, text=f"{name} (Current)", fill=color, font=("Arial", 8), anchor="sw", tags="existing")
            
        self.root.after(1000, self.update_wizard_view)

    def _setup_overlay(self):
        """Setup professional transparent HUD with semi-transparent boxes."""
        # Alpha 0.6 ensures boxes look solid but game is visible behind them
        self.root.attributes("-alpha", 0.6)
        
        # Use a specific chroma-key for background transparency
        chroma_key = "#000001"
        self.root.attributes("-transparentcolor", chroma_key)
        self.root.config(bg=chroma_key)
        self.canvas.config(bg=chroma_key)
        
        self.set_click_through()

        # Draw keybinds on overlay
        self.draw_keybinds()
        self.update_overlay()

    def set_click_through(self):
        """Make the overlay window click-through."""
        styles = win32gui.GetWindowLong(self.hwnd, win32con.GWL_EXSTYLE)
        new_styles = styles | win32con.WS_EX_LAYERED | win32con.WS_EX_TRANSPARENT
        win32gui.SetWindowLong(self.hwnd, win32con.GWL_EXSTYLE, new_styles)

    # ─── Wizard Mouse Handling ───

    def on_press(self, event):
        self.start_x, self.start_y = event.x, event.y
        if self.temp_rect:
            self.canvas.delete(self.temp_rect)
        self.temp_rect = self.canvas.create_rectangle(
            self.start_x, self.start_y, event.x, event.y,
            outline="#f1c40f", width=2 # Bright yellow
        )

    def on_drag(self, event):
        if self.temp_rect:
            self.canvas.coords(self.temp_rect, self.start_x, self.start_y, event.x, event.y)
            # Show dimensions
            w = abs(event.x - self.start_x)
            h = abs(event.y - self.start_y)
            self.canvas.delete("size_label")
            
            # Follow mouse with label
            self.canvas.create_text(
                event.x + 10, event.y + 10, text=f"{w} x {h}",
                fill="#f1c40f", font=("Arial", 10, "bold"),
                anchor="nw", tags="size_label"
            )

    def on_release(self, event):
        abs_left = min(self.start_x, event.x) + self.v_left
        abs_top = min(self.start_y, event.y) + self.v_top
        width = abs(self.start_x - event.x)
        height = abs(self.start_y - event.y)

        if width > 5 and height > 5:
            roi_data = {
                "left": int(abs_left),
                "top": int(abs_top),
                "width": int(width),
                "height": int(height)
            }
            config.update_config(self.target_roi, roi_data)
            print(f"✅ {self.target_roi} = {roi_data}")
            self.root.destroy()

    # ─── Overlay Drawing ───

    def draw_hud(self):
        """Draw filled boxes with centered text labels for professional alignment."""
        self.canvas.delete("hud")

        # 3-Box areas with colors matching the GUI
        areas = [
            ("MINIGAME AREA", config.MINIGAME_AREA, "#3498db"),
            ("STRIKE AREA", config.STRIKE_AREA, "#e74c3c"),
            ("PULL AREA", config.PULL_AREA, "#f39c12"),
        ]

        for name, roi, color in areas:
            x1 = roi["left"] - self.v_left
            y1 = roi["top"] - self.v_top
            width = roi["width"]
            height = roi["height"]
            x2 = x1 + width
            y2 = y1 + height
            
            center_x = x1 + (width / 2)
            center_y = y1 + (height / 2)

            # Filled Box (Dark semi-transparent)
            self.canvas.create_rectangle(
                x1, y1, x2, y2,
                fill="#1a1a1a",     # Professional dark gray fill
                outline=color,       # Border color
                width=2,
                tags="hud"
            )
            
            # Centered Text Label
            self.canvas.create_text(
                center_x, center_y,
                text=name, 
                fill="white", 
                anchor="center",
                font=("Arial", 12, "bold"), 
                tags="hud"
            )

        # ─── Radar Dual-Lines (Fish & Bar) ───
        abs_fish, abs_bar, fl, fr, fish_box, fish_dir = diagnostics.get_tracking()
        
        # We draw the lines spanning the MINIGAME_AREA box height
        m_roi = config.MINIGAME_AREA
        y1_line = m_roi["top"] - self.v_top
        y2_line = y1_line + m_roi["height"]
        
        # DRAW RED TRACKING LINE (Thanh dọc màu đỏ)
        if abs_fish:
            lx = abs_fish - self.v_left
            # Draw a thick prominent red line for the fish target
            self.canvas.create_line(lx, y1_line, lx, y2_line, fill="#ff0000", width=4, tags="hud")

        if fish_box:
            bx, by, bw, bh = fish_box
            x1 = bx - self.v_left
            y1_box = by - self.v_top
            x2_box = x1 + bw
            y2_box = y1_box + bh
            # Draw semi-transparent red rectangle for fish body
            self.canvas.create_rectangle(x1, y1_box, x2_box, y2_box, outline="#ff0000", width=2, tags="hud")
            
            # --- DRAW DIRECTION ARROW ---
            if fish_dir != 0:
                cx = (x1 + x2_box) // 2
                cy = (y1_box + y2_box) // 2
                size = 8
                if fish_dir == 1: # Right
                    points = [cx - size, cy - size, cx + size, cy, cx - size, cy + size]
                else: # Left
                    points = [cx + size, cy - size, cx - size, cy, cx + size, cy + size]
                
                self.canvas.create_polygon(points, fill="white", outline="black", tags="hud")
            
        if fl and not fish_box: # Only draw edges if box isn't visible (Legacy support)
            lx_l = fl - self.v_left
            self.canvas.create_line(lx_l, y1_line, lx_l, y2_line, fill="#e74c3c", width=1, dash=(2, 2), tags="hud")
        if fr and not fish_box:
            lx_r = fr - self.v_left
            self.canvas.create_line(lx_r, y1_line, lx_r, y2_line, fill="#e74c3c", width=1, dash=(2, 2), tags="hud")
            
        if abs_bar:
            lx = abs_bar - self.v_left
            self.canvas.create_line(lx, y1_line, lx, y2_line, fill="#2ecc71", width=3, tags="hud") # Green for Bar

        # Diagnostic dots
        roi_name, points = diagnostics.get_points()
        if roi_name and points:
            dot_color = "#27ae60"
            for x, y in points:
                lx = x - self.v_left
                ly = y - self.v_top
                self.canvas.create_oval(
                    lx - 3, ly - 3, lx + 3, ly + 3,
                    fill=dot_color, outline="white", tags="hud"
                )

    def draw_keybinds(self):
        """Draw keybind info on the bottom-left of the overlay."""
        keybinds_text = (
            "KEYBINDS\n"
            "[F1] Toggle Macro\n"
            "[F4] Toggle Overlay\n"
            "[F5] Exit Macro\n"
            "[F6] Hide/Show"
        )
        self.canvas.create_text(
            20, self.v_height - 20,
            text=keybinds_text, fill="#e94560",
            anchor="sw", font=("Arial", 9, "bold"),
            tags="keybinds"
        )

    def update_overlay(self):
        """Refresh the overlay HUD periodically."""
        self.draw_hud()
        self.root.after(200, self.update_overlay)

    def run(self):
        self.root.mainloop()


if __name__ == "__main__":
    import sys
    if len(sys.argv) > 2:
        cmd = sys.argv[1]
        target = sys.argv[2]
        if cmd == "wizard":
            ROIOverlay(wizard_mode=True, target_roi=target).run()
        elif cmd == "point":
            ROIOverlay(point_mode=True, target_roi=target).run()
    else:
        ROIOverlay().run()
