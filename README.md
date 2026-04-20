# 🐟 Autonomous Fishing Bot — Pixel Worlds

A pixel-based autonomous fishing bot for Pixel Worlds using a 4-state machine architecture. Operates strictly through screen reading and simulated inputs — **zero memory access**.

## ⚡ Quick Start

### 1. Install Dependencies

```bash
pip install -r requirements.txt
```

### 2. Run the GUI (Recommended)

The easiest way to set up and run the bot is through the modern dark-themed GUI.

```bash
python gui.py
```

From the GUI, you can:
- **Run Auto Wizard** — Automatically set up all Scan Regions (ROIs) by drawing on your screen.
- **Pick Color Points** — Click specific pixels for "Take Fish" or "Fish Point" locations.
- **Toggle Bot** — Start/Stop the fishing loop with a single button or hotkey (F1).
- **Monitor Logs** — Real-time feedback on bot actions and states.

### 3. Manual Calibration (Optional)

If you prefer non-GUI operation, you can manually update coordinates in `config.py`.

> **Important:** You must run as **Administrator** on Windows for `pydirectinput` to work with DirectX games. The game window must be **focused and in the foreground**.

---

## 🏗️ Architecture

```
┌──────────┐   cast done    ┌──────────────┐
│ STATE_   │ ────────────►  │  STATE_      │
│ IDLE     │                │  WAITING     │
└──────────┘                └──────┬───────┘
     ▲                             │ bite detected
     │                             ▼
┌──────────┐  minigame gone ┌──────────────┐
│ STATE_   │ ◄────────────  │  STATE_      │
│ LOOTING  │                │  MINIGAME    │
└──────────┘                └──────────────┘
```

| State | What it does |
|---|---|
| **IDLE** | Casts the fishing line (click + hold) |
| **WAITING** | Scans for "FISH ON!" bite indicator |
| **MINIGAME** | Tracks fish silhouette vs. green diamond bar, presses A/D |
| **LOOTING** | Waits for loot animation, dismisses window |

## 📁 Core Files

| File | Purpose |
|---|---|
| `gui.py` | Main control panel and setup interface |
| `main.py` | State machine logic engine |
| `vision.py` | Screen capture (`mss`) + OpenCV processing |
| `config.py` | All tunable parameters (ROIs, colors, keys, timings) |
| `overlay.py` | HUD overlay for ROIs and setup wizard |
| `inputs.py` | `pydirectinput` wrappers with randomization |
| `diagnostics.py` | IPC bridge between vision and overlay |

## 🛡️ Anti-Detection

- **No memory access** — pure pixel-reading only.
- **Randomized delays** — every `sleep()` uses `random.uniform()`.
- **Variable key hold times** — no two presses are identical.
- **Human-like jitter** — pre/post action micro-delays.
- **DirectX-level inputs** — bypasses basic synthetic input detection.

## 🔧 Workflow

1. **Open `gui.py`** (as Admin).
2. Go to the **Visuals** tab and click **RUN AUTO WIZARD**.
3. Follow the prompts to select the areas on your screen.
4. Go to the **Settings** tab to pick your **Take Fish** and **Fish Point** coordinates.
5. Return to **General** and press **START BOT** (or F1).

## 🐛 Troubleshooting

| Problem | Solution |
|---|---|
| Bot doesn't send inputs | Run as Administrator |
| Inputs go to wrong window | Make sure game is focused and in foreground |
| Tracking lost/unstable | Ensure no other windows overlap the Scan Regions. |
| Bot re-casts too fast | Increase `BITE_TIMEOUT` in config |
| False bite triggers | Increase `BITE_THRESHOLD` or narrow HSV range in config |
