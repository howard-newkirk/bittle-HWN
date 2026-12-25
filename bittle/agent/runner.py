"""
Runs one behavior: the look -> decide -> act loop (generalised from the old agent.py).

    python -m bittle run go_to --goal "the red ball"
    python -m bittle run go_to --goal "the red ball" --fake     # no dog, no camera

Every run saves its frames and a log to runs/<timestamp>-<behavior>/.
Ctrl-C stops the run; the dog always goes to rest.
"""

import time
from datetime import datetime

from bittle import config
from bittle.agent import context
from bittle.tools.registry import Registry


class RunLog:
    def __init__(self, behavior):
        root = config.path(config.settings().get("runs_dir", "runs"))
        self.dir = root / f"{datetime.now():%Y%m%d-%H%M%S}-{behavior}"
        self.dir.mkdir(parents=True, exist_ok=True)
        self.n = 0

    def frame(self, jpeg):
        self.n += 1
        (self.dir / f"frame_{self.n:02d}.jpg").write_bytes(jpeg)

    def log(self, line):
        print(line)
        with open(self.dir / "log.txt", "a") as f:
            f.write(line + "\n")


def in_quiet_hours(spec):
    """spec like '22:00-07:00'. True if now falls inside it."""
    if not spec:
        return False
    start, end = spec.split("-")
    now = datetime.now().strftime("%H:%M")
    return (start <= now < end) if start < end else (now >= start or now < end)


def run(name, goal=None, trigger=None, fake=False, image="frame.jpg", client=None):
    settings = config.settings()
    behavior = context.load_behavior(name)

    # Quiet hours apply only to runs started by triggers, not manual runs.
    if trigger and trigger.get("source") != "manual" and behavior.get("respect_quiet_hours", True):
        if in_quiet_hours(settings.get("quiet_hours")):
            print(f"Quiet hours ({settings['quiet_hours']}); skipping {name}.")
            return None

    budget = {**settings.get("default_budget", {"max_steps": 30, "max_seconds": 300}),
              **behavior.get("budget", {})}
    system, first = context.build(behavior, budget, goal, trigger)
    tool_names = list(dict.fromkeys(behavior.get("tools", ["look", "finish"]) + ["finish"]))

    log = RunLog(name)
    (log.dir / "system_prompt.md").write_text(system)   # handy for debugging prompts

    if fake:
        from bittle.hardware.camera import FakeCamera
        from bittle.hardware.dog import FakeDog
        dog, cam = FakeDog(), (FakeCamera(image) if "look" in tool_names else None)
    else:
        from bittle.hardware.camera import Camera
        from bittle.hardware.dog import Dog
        dog = Dog()
        cam = Camera() if "look" in tool_names else None

    speaker = None
    if "say" in tool_names:
        from bittle.voice.speak import Speaker
        speaker = Speaker()

    reg = Registry(config.commands(), dog, cam, speaker, on_frame=log.frame)
    tools = reg.specs(tool_names)

    if client is None:
        import anthropic
        client = anthropic.Anthropic()

    messages = [{"role": "user", "content": first}]
    log.log(f"Behavior: {name} | Goal: {goal or behavior.get('default_goal')} | Trigger: {trigger}")
    summary = None
    start = time.time()
    try:
        for step in range(1, int(budget["max_steps"]) + 1):
            if time.time() - start > float(budget["max_seconds"]):
                log.log("Time budget reached.")
                break
            resp = client.messages.create(
                model=settings.get("model", "claude-sonnet-5-5"),
                max_tokens=int(settings.get("max_tokens", 1024)),
                system=system, tools=tools, messages=messages)
            messages.append({"role": "assistant", "content": resp.content})

            for b in resp.content:
                if b.type == "text" and b.text.strip():
                    log.log(f"[{step}] Claude: {b.text.strip()}")
            if resp.stop_reason != "tool_use":
                break

            results, done = [], False
            for b in resp.content:
                if b.type != "tool_use":
                    continue
                log.log(f"[{step}] -> {b.name} {b.input}")
                if b.name == "finish":
                    summary = b.input.get("summary", "")
                    log.log(f"Summary: {summary}")
                    out, done = "ok", True
                else:
                    try:
                        out = reg.call(b.name, b.input)
                    except PermissionError as e:
                        out = f"refused: {e}"
                    except Exception as e:     # bad args etc. go back to Claude
                        out = f"error: {e}"
                if isinstance(out, str):
                    log.log(f"[{step}] <- {out}")
                results.append({"type": "tool_result", "tool_use_id": b.id, "content": out})
            messages.append({"role": "user", "content": results})
            if done:
                break
    except KeyboardInterrupt:
        log.log("Stopped by you.")
    finally:
        dog.close()
        if cam:
            cam.close()
        print(f"Run saved in {log.dir}")
    return summary
