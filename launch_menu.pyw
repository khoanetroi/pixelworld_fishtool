import ctypes
import runpy
import traceback
from pathlib import Path


if __name__ == "__main__":
    try:
        runpy.run_path(str(Path(__file__).with_name("gui.py")), run_name="__main__")
    except Exception:
        ctypes.windll.user32.MessageBoxW(
            None, traceback.format_exc(), "Fishing Tool - Startup Error", 0x10
        )
