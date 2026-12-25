"""Paths and YAML loading. Everything is relative to the repo root."""

from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]


def path(rel):
    return ROOT / rel


def load_yaml(rel):
    p = path(rel)
    if not p.exists():
        return {}
    with open(p) as f:
        return yaml.safe_load(f) or {}


def load_text(rel):
    p = path(rel)
    return p.read_text() if p.exists() else ""


def robot():
    return load_yaml("config/robot.yaml")


def camera():
    return load_yaml("config/camera.yaml")


def settings():
    return load_yaml("config/settings.yaml")


def commands():
    return load_yaml(robot().get("commands_file", "config/commands.yaml"))
