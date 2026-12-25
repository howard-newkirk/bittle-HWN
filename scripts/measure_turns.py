"""
measure_turns.py - measure how far each turn really rotates, using the overhead camera.

Setup:
  * Camera mounted overhead, dog in view, on the surface you want to measure.
  * Yellow marker on the dog's head (already there).
  * A TEMPORARY second marker on the dog's rear, default GREEN (a sticker or tape).
    Remove it when you're done measuring.

Run from the repo root:
    python scripts/measure_turns.py --surface wood
    python scripts/measure_turns.py --surface rug --repeats 5 --seconds 1.0 2.0

For every allowed turn in config/commands.yaml it: finds the heading (rear marker
-> head marker), runs the turn, finds the heading again, and records the change.
Results are appended to world/calibration/turns.csv and a summary is printed with
suggested deg_per_s values to copy into commands.yaml.

If markers aren't found, run with --debug to save the colour masks and tune the
HSV ranges below (or pass --head-hsv / --rear-hsv).
"""

import argparse
import csv
import math
import sys
import time
from datetime import datetime
from pathlib import Path
from statistics import mean, pstdev

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import cv2
import numpy as np

from bittle import config
from bittle.hardware.camera import Camera
from bittle.hardware.dog import Dog

# HSV ranges (OpenCV: H 0-179, S 0-255, V 0-255). Tune for your lighting.
DEFAULT_HSV = {
    "yellow": ((20, 100, 120), (35, 255, 255)),
    "green": ((45, 80, 60), (85, 255, 255)),
    "blue": ((95, 120, 60), (130, 255, 255)),
    "pink": ((150, 80, 120), (175, 255, 255)),
}
OUT = ROOT / "world/calibration/turns.csv"


def find_marker(bgr, hsv_range, min_area=40):
    """Centre (x, y) of the largest blob in the colour range, or None."""
    hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV)
    lo, hi = (np.array(v, dtype=np.uint8) for v in hsv_range)
    mask = cv2.inRange(hsv, lo, hi)
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, np.ones((5, 5), np.uint8))
    n, _, stats, cents = cv2.connectedComponentsWithStats(mask)
    if n <= 1:
        return None, mask
    i = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
    if stats[i, cv2.CC_STAT_AREA] < min_area:
        return None, mask
    return tuple(cents[i]), mask


def heading(cam, head_rng, rear_rng, debug_dir=None, tag=""):
    """Returns (heading_deg, midpoint_xy) or (None, None). 0 deg = image right, CCW positive."""
    jpeg = cam.jpeg()
    bgr = cv2.imdecode(np.frombuffer(jpeg, np.uint8), cv2.IMREAD_COLOR)
    head, mh = find_marker(bgr, head_rng)
    rear, mr = find_marker(bgr, rear_rng)
    if debug_dir:
        cv2.imwrite(str(debug_dir / f"{tag}_frame.jpg"), bgr)
        cv2.imwrite(str(debug_dir / f"{tag}_head_mask.png"), mh)
        cv2.imwrite(str(debug_dir / f"{tag}_rear_mask.png"), mr)
    if head is None or rear is None:
        return None, None
    dx, dy = head[0] - rear[0], head[1] - rear[1]
    ang = math.degrees(math.atan2(-dy, dx))       # image y points down
    mid = ((head[0] + rear[0]) / 2, (head[1] + rear[1]) / 2)
    return ang, mid


def wrap(d):
    return (d + 180) % 360 - 180


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--surface", required=True, help="e.g. wood, rug")
    ap.add_argument("--repeats", type=int, default=3)
    ap.add_argument("--seconds", type=float, nargs="+", default=[1.5])
    ap.add_argument("--head", default="yellow", choices=DEFAULT_HSV)
    ap.add_argument("--rear", default="green", choices=DEFAULT_HSV)
    ap.add_argument("--only", nargs="*", help="limit to these turn names")
    ap.add_argument("--debug", action="store_true", help="save frames and colour masks")
    a = ap.parse_args()

    cat = config.commands()
    stop = cat.get("stop_token", "kbalance")
    turns = {k: v for k, v in (cat.get("turning") or {}).items()
             if isinstance(v, dict) and v.get("allowed") and k != "step_in_place"}
    if a.only:
        turns = {k: v for k, v in turns.items() if k in a.only}

    dbg = None
    if a.debug:
        dbg = ROOT / "runs" / f"measure-{datetime.now():%Y%m%d-%H%M%S}"
        dbg.mkdir(parents=True, exist_ok=True)

    new = not OUT.exists()
    OUT.parent.mkdir(parents=True, exist_ok=True)
    results = {}
    cam, dog = Camera(), Dog()
    try:
        with open(OUT, "a", newline="") as f:
            w = csv.writer(f)
            if new:
                w.writerow(["time", "surface", "turn", "token", "seconds",
                            "rotation_deg", "travel_px"])
            for name, e in turns.items():
                for secs in a.seconds:
                    for rep in range(a.repeats):
                        input(f"\n{name} {secs}s (#{rep + 1}): place the dog in open space, "
                              f"Enter to run (Ctrl-C to stop) ")
                        dog.send(stop); time.sleep(1.5)
                        h0, m0 = heading(cam, DEFAULT_HSV[a.head], DEFAULT_HSV[a.rear],
                                         dbg, f"{name}_{secs}_{rep}_before")
                        if h0 is None:
                            print("  markers not found before the turn; check lighting / --debug")
                            continue
                        dog.run_gait(e["token"], secs, stop, 1.5)
                        h1, m1 = heading(cam, DEFAULT_HSV[a.head], DEFAULT_HSV[a.rear],
                                         dbg, f"{name}_{secs}_{rep}_after")
                        if h1 is None:
                            print("  markers not found after the turn (left the frame?)")
                            continue
                        rot = wrap(h1 - h0)
                        travel = math.dist(m0, m1)
                        print(f"  rotated {rot:+.0f} deg, travelled {travel:.0f} px")
                        w.writerow([datetime.now().isoformat(timespec="seconds"), a.surface,
                                    name, e["token"], secs, round(rot, 1), round(travel, 1)])
                        f.flush()
                        results.setdefault(name, []).append(rot / secs)
    except KeyboardInterrupt:
        print("\nStopped.")
    finally:
        dog.close()
        cam.close()

    print(f"\nSummary ({a.surface}) - degrees per second, + = counter-clockwise in the image:")
    for name, vals in results.items():
        print(f"  {name:12s} {mean(vals):+6.1f} +/- {pstdev(vals):4.1f}  (n={len(vals)})")
    print(f"\nCopy deg_per_s into config/commands.yaml. Raw data: {OUT}")


if __name__ == "__main__":
    main()
