"""
Safety tests for the tool registry. Run from the repo root:
    python -m pytest tests/        (or: python tests/test_registry.py)
No dog or camera needed.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from bittle import config
from bittle.hardware.dog import FakeDog
from bittle.tools.registry import ALL_TOOLS, Registry


def make():
    dog = FakeDog()
    return Registry(config.commands(), dog), dog


def test_blocked_tokens_never_allowed():
    reg, _ = make()
    for b in config.commands().get("blocked", []):
        assert b["token"] not in reg.allowed_tokens


def test_unknown_token_refused():
    reg, _ = make()
    try:
        reg._check("kbf_made_up")
        assert False, "should refuse"
    except PermissionError:
        pass


def test_gyro_toggle_refused():
    reg, _ = make()
    try:
        reg._check("g")
        assert False
    except PermissionError:
        pass


def test_move_clamps_seconds_and_stops():
    reg, dog = make()
    out = reg.call("move", {"name": "walk_forward", "seconds": 99})
    assert "3.0s" in out
    assert dog.sent[-1] == "kbalance"


def test_head_angle_limits():
    reg, dog = make()
    assert reg.call("head", {"direction": "center"}) == "head at 0"
    try:
        reg._check("m0 90")
        assert False
    except PermissionError:
        pass


def test_trick_needs_confirmation_and_limit():
    reg, _ = make()
    assert reg.call("trick", {"name": "roll", "clear_space_confirmed": False}).startswith("refused")
    reg.trick_rules["min_seconds_between"] = 0
    assert reg.call("trick", {"name": "roll", "clear_space_confirmed": True}) == "did roll"
    assert reg.call("trick", {"name": "roll", "clear_space_confirmed": True}) == "did roll"
    assert "limit" in reg.call("trick", {"name": "roll", "clear_space_confirmed": True})


def test_behavior_tool_list_enforced():
    reg, dog = make()
    reg.specs(["look", "pose", "finish"])
    for name, args in [("move", {"name": "walk_forward", "seconds": 1}),
                       ("trick", {"name": "roll", "clear_space_confirmed": True})]:
        try:
            reg.call(name, args)
            assert False, f"{name} should be refused"
        except PermissionError:
            pass
    assert dog.sent == []


def test_all_tool_specs_build():
    reg, _ = make()
    names = [t["name"] for t in reg.specs(ALL_TOOLS)]
    assert "look" in names and "finish" in names


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
