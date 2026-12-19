import time
import os

DIAG_FILE = "diagnostics.tmp"
TRACKING_FILE = "tracking.tmp"

def send_points(roi_name, points):
    """Save detected point centers to a temporary file for the overlay."""
    try:
        with open(DIAG_FILE, "w") as f:
            f.write(f"{roi_name}\n")
            for x, y in points:
                f.write(f"{x},{y}\n")
    except:
        pass

def get_points():
    """Read points from the diagnostic file."""
    if not os.path.exists(DIAG_FILE):
        return None, []
    
    try:
        with open(DIAG_FILE, "r") as f:
            lines = f.readlines()
            if not lines:
                return None, []
            roi_name = lines[0].strip()
            points = []
            for line in lines[1:]:
                if "," in line:
                    x, y = map(int, line.strip().split(","))
                    points.append((x, y))
            return roi_name, points
    except:
        return None, []

def send_tracking(fish_x, bar_x, fish_l=0, fish_r=0, fish_box=None, fish_dir=0):
    """Broadcast real-time minigame X-coordinates, bounding box, and direction for the radar."""
    try:
        with open(TRACKING_FILE, "w") as f:
            # Format: center,bar,left,right,bx,by,bw,bh,dir
            bx, by, bw, bh = fish_box if fish_box else (0, 0, 0, 0)
            f.write(f"{fish_x or 0},{bar_x or 0},{fish_l or 0},{fish_r or 0},{bx},{by},{bw},{bh},{fish_dir}\n")
    except:
        pass

def get_tracking():
    """Read tracking coordinates and bounding box for the radar overlay."""
    if not os.path.exists(TRACKING_FILE):
        return None, None, 0, 0, None, 0
    try:
        with open(TRACKING_FILE, "r") as f:
            line = f.readline().strip()
            if "," in line:
                parts = line.split(",")
                fx = int(parts[0])
                bx = int(parts[1])
                fl = int(parts[2]) if len(parts) > 2 else 0
                fr = int(parts[3]) if len(parts) > 3 else 0
                
                box = None
                if len(parts) >= 8:
                    tbx, tby, tbw, tbh = map(int, parts[4:8])
                    if tbw > 0 and tbh > 0:
                        box = (tbx, tby, tbw, tbh)
                
                fdir = int(parts[8]) if len(parts) > 8 else 0
                
                return (fx if fx != 0 else None,
                        bx if bx != 0 else None,
                        fl if fl != 0 else 0,
                        fr if fr != 0 else 0,
                        box, fdir)
    except:
        pass
    return None, None, 0, 0, None, 0
