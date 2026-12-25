"""
gait_test.py - measure how each move actually behaves, per surface and gyro setting.

Usage (on the Pi, dog on the floor, sled on, phone app closed):
    python scripts/gait_test.py wood
    python scripts/gait_test.py carpet

For each move it waits for Enter, runs the move, settles in balance,
then asks you what happened. Results are appended to motion_table.csv.
Measure distance with a tape measure (cm) and rotation by eye (degrees,
+ = left / counter-clockwise, - = right). Press Enter on a question to skip it.
Type 's' at the "run" prompt to skip a move, 'q' to quit.
"""

import csv
import os
import sys
import time
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from bittle.hardware.dog import Dog

RUN_SECONDS = 3.0

# Moves to test. Skills come from the firmware's InstinctBittle.h list.
MOVES = [
    ("forward_crawl", "kcrF"),
    ("forward_walk",  "kwkF"),
    ("back",          "kbk"),
    ("turn_step_L",   "kvtL"),
    ("turn_step_R",   "kvtR"),
    ("turn_crawl_L",  "kcrL"),
    ("turn_crawl_R",  "kcrR"),
    ("turn_walk_L",   "kwkL"),
    ("turn_walk_R",   "kwkR"),
    ("turn_back_L",   "kbkL"),
    ("turn_back_R",   "kbkR"),
]

OUT = str(Path(__file__).resolve().parents[1] / "world/calibration/motion_table.csv")
FIELDS = ["time", "surface", "gyro", "move", "token", "seconds",
          "distance_cm", "rotation_deg", "stability_1to5", "notes"]


def ask(prompt):
    return input(f"   {prompt}: ").strip()


def run_block(dog, surface, gyro_label, writer):
    print(f"\n=== {surface} | gyro {gyro_label} ===")
    for name, token in MOVES:
        cmd = input(f"\n[{name} {token}] Enter=run, s=skip, q=quit: ").strip().lower()
        if cmd == "q":
            return False
        if cmd == "s":
            continue
        dog.send("kbalance"); time.sleep(1.5)
        dog.send(token); time.sleep(RUN_SECONDS)
        dog.send("kbalance"); time.sleep(1.5)
        writer.writerow({
            "time": datetime.now().isoformat(timespec="seconds"),
            "surface": surface, "gyro": gyro_label, "move": name,
            "token": token, "seconds": RUN_SECONDS,
            "distance_cm": ask("distance moved (cm)"),
            "rotation_deg": ask("rotation (deg, + left / - right)"),
            "stability_1to5": ask("stability 1 (fell) .. 5 (rock solid)"),
            "notes": ask("notes"),
        })
    return True


def main():
    surface = sys.argv[1] if len(sys.argv) > 1 else input("Surface (wood/carpet): ").strip()
    new_file = not os.path.exists(OUT)
    with open(OUT, "a", newline="") as f, Dog() as dog:
        writer = csv.DictWriter(f, fieldnames=FIELDS)
        if new_file:
            writer.writeheader()
        print(f"Connected on {dog.port}. Results -> {OUT}")

        # Pass 1: gyro in its default state (on).
        if not run_block(dog, surface, "on", writer):
            return
        f.flush()

        # Pass 2: gyro off ('g' toggles it), then toggle back at the end.
        if input("\nRun the same moves with gyro OFF? [y/N]: ").strip().lower() == "y":
            dog.send("g"); time.sleep(0.5)
            try:
                run_block(dog, surface, "off", writer)
            finally:
                dog.send("g"); time.sleep(0.5)   # gyro back on
                print("Gyro toggled back on.")
    print(f"\nDone. Open {OUT} to compare.")


if __name__ == "__main__":
    main()
