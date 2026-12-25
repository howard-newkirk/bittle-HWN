"""
Builds what Claude is told at the start of a run, in layers:

  1. persona      prompts/persona.md           (who the dog is, ground rules)
  2. world        world/*.yaml, world/room.md  (only the files the behavior asks for)
  3. behavior     behaviors/<name>/prompt.md   (this task's instructions)
  4. live state   time, budget                 (filled in at run time)
  5. trigger      what started the run         (goal, webhook payload, ...)

Layers 1-4 go in the system prompt; the goal and trigger are the first user message.
"""

import json
from datetime import datetime

import yaml

from bittle import config

WORLD_FILES = {
    "room": "world/room.md",
    "places": "world/places.yaml",
    "objects": "world/objects.yaml",
    "people": "world/people.yaml",
}


def load_behavior(name):
    meta = config.load_yaml(f"behaviors/{name}/behavior.yaml")
    if not meta:
        raise FileNotFoundError(f"no behaviors/{name}/behavior.yaml")
    meta.setdefault("name", name)
    meta["prompt"] = config.load_text(f"behaviors/{name}/prompt.md")
    return meta


def list_behaviors():
    d = config.path("behaviors")
    return sorted(p.name for p in d.iterdir() if (p / "behavior.yaml").exists())


def _world_block(keys):
    parts = []
    for k in keys:
        rel = WORLD_FILES.get(k)
        if not rel:
            raise ValueError(f"unknown context {k!r}; choose from {sorted(WORLD_FILES)}")
        if rel.endswith(".md"):
            text = config.load_text(rel)
        else:
            data = config.load_yaml(rel)
            if k == "people":   # never send people who haven't opted in
                data = {n: p for n, p in data.items() if isinstance(p, dict) and p.get("opted_in")}
            text = yaml.safe_dump(data, sort_keys=False)
        parts.append(f"### {k}\n{text.strip()}")
    return "\n\n".join(parts)


def build(behavior, budget, goal=None, trigger=None):
    """Returns (system_prompt, first_user_message)."""
    sections = [config.load_text("prompts/persona.md").strip()]

    ctx = behavior.get("context", ["room"])
    if ctx:
        sections.append("## What you know about the world\n\n" + _world_block(ctx))

    sections.append(f"## Your task: {behavior['name']}\n\n{behavior['prompt'].strip()}")

    now = datetime.now().strftime("%A %H:%M")
    sections.append(
        "## Right now\n\n"
        f"- Time: {now}\n"
        f"- Budget: at most {budget['max_steps']} steps and {budget['max_seconds']} seconds.")

    user = []
    goal = goal or behavior.get("default_goal")
    if goal:
        user.append(f"Goal: {goal}")
    if trigger:
        user.append("This run was triggered by:\n" + json.dumps(trigger, indent=2))
    if not user:
        user.append("Begin.")
    return "\n\n".join(sections), "\n\n".join(user)
