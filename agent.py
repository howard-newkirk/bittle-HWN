"""
agent.py - Claude drives the Bittle using a FIXED OVERHEAD camera.

Setup: the Pi and camera sit high up (shelf/lamp) looking down at the floor.
The dog has a coloured marker on its head (front) and another on its back (rear).
The Pi talks to the dog over Bluetooth (see bittle.py).

Usage (on the Pi, venv active, ANTHROPIC_API_KEY set):
    python agent.py "drive the dog to the red ball"
    python agent.py "turn the dog to face the door" --room "door is at the top of the image"

Every frame Claude sees is saved to runs/<timestamp>/ so you can review a run.
Ctrl-C at any time stops the run and puts the dog in rest.
"""

import argparse
import base64
import time
from datetime import datetime
from pathlib import Path

import anthropic

from bittle import Bittle, GAITS, SAFE_SKILLS, TURNS
from camera import Camera

MODEL = "claude-sonnet-5-5"
MAX_STEPS = 40
MAX_SECONDS = 600

# The dog's head carries a coloured marker so Claude can tell which way it faces.
FRONT_MARKER = "yellow"

SYSTEM = f"""You control a small quadruped robot dog (Petoi Bittle X, about 20 cm long)
using tools. You do NOT see through the dog's eyes. The camera is fixed high up,
looking down at the floor, and never moves. The dog is the small robot in the image.

Identifying the dog's heading:
- The dog's HEAD has a {FRONT_MARKER} marker. There is no marker on the rear.
- The body is a long, narrow shape; the {FRONT_MARKER} head is at one end.
- The dog faces the direction pointing from the middle of its body toward the {FRONT_MARKER} head.
- Do not confuse other {FRONT_MARKER} objects on the floor with the head: the head is
  always attached to the end of the dog's body.

How to work:
1. Call look first. Before every move, state briefly: where the dog is in the image,
   which way it is facing (in image terms: up/down/left/right/diagonal), and where the goal is.
2. Decide ONE small move, make it, then look again to check what actually happened.
3. Moves are imprecise and drift; always verify with look rather than assuming.
4. "left"/"right" for walk and turn are from the DOG's point of view, not the image's.
   Work out which way that is in the image from the dog's heading before choosing.
5. Walks are short (max 3 s) and turns are short (max 2 s); the dog stops after each.
   A 1 s walk covers very roughly 5-15 cm; a 1 s turn rotates very roughly 15-45 degrees.
   Learn the real amounts from what you observe and adjust.
6. If you cannot see the dog, say so and do not move it blindly. Stop if it is near an edge
   of the image (it may leave the camera's view), near stairs, or has fallen over.
7. Allowed skills: {sorted(SAFE_SKILLS)}. Never ask for anything else.
Call finish when the goal is done or clearly impossible, with a short summary."""

TOOLS = [
    {"name": "look",
     "description": "Take a photo from the fixed overhead camera showing the dog and the floor.",
     "input_schema": {"type": "object", "properties": {}}},
    {"name": "walk",
     "description": "Walk for a short time, then stop. left/right walk while curving.",
     "input_schema": {"type": "object", "properties": {
         "direction": {"type": "string", "enum": sorted(GAITS)},
         "seconds": {"type": "number", "minimum": 0.2, "maximum": 3}},
         "required": ["direction", "seconds"]}},
    {"name": "turn",
     "description": "Turn for a short time (dog's own left/right), then stop.",
     "input_schema": {"type": "object", "properties": {
         "direction": {"type": "string", "enum": sorted(TURNS)},
         "seconds": {"type": "number", "minimum": 0.2, "maximum": 2}},
         "required": ["direction", "seconds"]}},
    {"name": "play_skill",
     "description": "Perform a safe, stationary skill.",
     "input_schema": {"type": "object", "properties": {
         "name": {"type": "string", "enum": sorted(SAFE_SKILLS)}},
         "required": ["name"]}},
    {"name": "finish",
     "description": "End the run and summarise what happened.",
     "input_schema": {"type": "object", "properties": {
         "summary": {"type": "string"}}, "required": ["summary"]}},
]


class Run:
    """Saves each frame and a text log for later review."""

    def __init__(self):
        self.dir = Path("runs") / datetime.now().strftime("%Y%m%d-%H%M%S")
        self.dir.mkdir(parents=True, exist_ok=True)
        self.n = 0

    def frame(self, jpeg):
        self.n += 1
        (self.dir / f"frame_{self.n:02d}.jpg").write_bytes(jpeg)

    def log(self, line):
        print(line)
        with open(self.dir / "log.txt", "a") as f:
            f.write(line + "\n")


def run_tool(name, args, dog, cam, run):
    """Returns tool_result content (a string or a list with an image)."""
    if name == "look":
        jpeg = cam.jpeg()
        run.frame(jpeg)
        b64 = base64.standard_b64encode(jpeg).decode()
        return [
            {"type": "image",
             "source": {"type": "base64", "media_type": "image/jpeg", "data": b64}},
            {"type": "text", "text": f"Overhead frame {run.n}. Find the dog and its heading first."},
        ]
    if name == "walk":
        return dog.walk(args["direction"], args["seconds"])
    if name == "turn":
        return dog.turn(args["direction"], args["seconds"])
    if name == "play_skill":
        return dog.skill(args["name"])
    return f"unknown tool {name}"


def main(goal, room):
    client = anthropic.Anthropic()
    run = Run()
    dog, cam = Bittle(), Camera()

    task = f"Goal: {goal}"
    if room:
        task += f"\nRoom notes (in image terms): {room}"
    messages = [{"role": "user", "content": task}]
    run.log(f"Goal: {goal}" + (f" | Room: {room}" if room else ""))

    start = time.time()
    try:
        for step in range(1, MAX_STEPS + 1):
            if time.time() - start > MAX_SECONDS:
                run.log("Time limit reached.")
                break

            resp = client.messages.create(
                model=MODEL, max_tokens=1024, system=SYSTEM,
                tools=TOOLS, messages=messages)
            messages.append({"role": "assistant", "content": resp.content})

            for block in resp.content:
                if block.type == "text" and block.text.strip():
                    run.log(f"[{step}] Claude: {block.text.strip()}")

            if resp.stop_reason != "tool_use":
                break

            results, done = [], False
            for block in resp.content:
                if block.type != "tool_use":
                    continue
                run.log(f"[{step}] -> {block.name} {block.input}")
                if block.name == "finish":
                    run.log("Summary: " + block.input.get("summary", ""))
                    done, out = True, "ok"
                else:
                    try:
                        out = run_tool(block.name, block.input, dog, cam, run)
                    except Exception as e:   # bad args etc. go back to Claude
                        out = f"error: {e}"
                results.append({"type": "tool_result",
                                "tool_use_id": block.id, "content": out})
            messages.append({"role": "user", "content": results})
            if done:
                break
    except KeyboardInterrupt:
        run.log("Stopped by you.")
    finally:
        dog.close()     # always rest
        cam.close()
        print(f"Frames and log saved in {run.dir}/")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description="Claude drives Bittle from an overhead camera.")
    p.add_argument("goal", help='e.g. "drive the dog to the red ball"')
    p.add_argument("--room", default="",
                   help='optional layout notes, e.g. "door at top of image, couch on left"')
    a = p.parse_args()
    main(a.goal, a.room)