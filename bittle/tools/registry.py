"""
The tool registry: the ONLY way Claude reaches the dog.

Reads config/commands.yaml, offers Claude the allowed commands as tools, and
checks every token again before it is sent. Blocked or unknown tokens can
never reach the dog, whatever the prompt says.

Tools (a behavior picks a subset in its behavior.yaml):
    look    photo from the overhead camera
    move    straight-line gaits (forward / backward), for N seconds
    turn    arc turns and composite turns
    pose    postures and expressive skills (sit, hi, ...)
    trick   acrobatics, rate-limited by the `tricks.rules` block
    head    pan the head without moving the body
    say     speak (or print) a short sentence
    finish  end the run (handled by the runner)
"""

import base64
import re
import time

ALL_TOOLS = ["look", "move", "turn", "pose", "trick", "head", "say", "finish"]


def _allowed(section):
    """{name: entry} for entries with allowed: true (skips the 'rules' key)."""
    return {k: v for k, v in (section or {}).items()
            if isinstance(v, dict) and v.get("allowed")}


def _cal_note(entry):
    cal = entry.get("calibration") or {}
    parts = [f"{k}={v}" for k, v in cal.items() if v is not None]
    return f" Measured: {', '.join(parts)}." if parts else " Not yet measured."


class Registry:
    def __init__(self, catalog, dog, camera=None, speaker=None, on_frame=None):
        self.c = catalog
        self.dog = dog
        self.camera = camera
        self.speaker = speaker
        self.on_frame = on_frame          # callback(jpeg) so the runner can save frames
        lim = catalog.get("limits", {})
        self.max_gait = float(lim.get("max_gait_seconds", 3.0))
        self.max_turn = float(lim.get("max_turn_seconds", 2.5))
        self.min_s = float(lim.get("min_seconds", 0.3))
        self.stop = catalog.get("stop_token", "kbalance")
        self.settle = float(catalog.get("settle_seconds", 1.0))

        self.moves = _allowed(catalog.get("locomotion"))
        self.turns = _allowed(catalog.get("turning"))
        self.composites = _allowed(catalog.get("composite"))
        self.poses = {**_allowed(catalog.get("postures")), **_allowed(catalog.get("expressive"))}
        tricks = catalog.get("tricks") or {}
        self.trick_rules = tricks.get("rules", {})
        self.tricks = _allowed(tricks)
        self.head_cfg = (catalog.get("head") or {}).get("look", {})
        self.blocked = {b["token"] for b in catalog.get("blocked", [])}

        # Every token that may ever be sent.
        self.allowed_tokens = {self.stop, "d"}
        for group in (self.moves, self.turns, self.poses, self.tricks):
            self.allowed_tokens |= {e["token"] for e in group.values()}
        self.allowed_tokens -= self.blocked

        self.trick_times = []
        self.frames = 0
        self.enabled = None               # set by specs(); None = all tools (scripts/tests)

    # ------------------------------------------------------------------ safety
    def _check(self, token):
        if token in self.blocked:
            raise PermissionError(f"blocked token {token!r}")
        if re.fullmatch(r"m0 -?\d+", token):
            lo, hi = self.head_cfg.get("angle_range", [-45, 45])
            ang = int(token.split()[1])
            if not (lo <= ang <= hi) or not self.head_cfg.get("allowed"):
                raise PermissionError(f"head angle {ang} outside {lo}..{hi}")
            return
        if token not in self.allowed_tokens:
            raise PermissionError(f"token {token!r} is not allowed in commands.yaml")

    def _clamp(self, seconds, hi):
        return max(self.min_s, min(float(seconds), hi))

    # ------------------------------------------------------------- tool specs
    def specs(self, names):
        """Claude tool definitions for the requested tool names.
        Also locks the registry to exactly these tools: call() refuses any other."""
        out = []
        for n in names:
            if n not in ALL_TOOLS:
                raise ValueError(f"unknown tool {n!r} in behavior.yaml")
            spec = getattr(self, f"_spec_{n}")()
            if spec:
                out.append(spec)
        self.enabled = {s["name"] for s in out}
        return out

    def _spec_look(self):
        return {"name": "look",
                "description": "Take a photo from the fixed overhead camera.",
                "input_schema": {"type": "object", "properties": {}}}

    def _spec_move(self):
        if not self.moves:
            return None
        desc = "Walk in a straight line for some seconds, then stop.\n" + "\n".join(
            f"- {k}: {v['description']}{_cal_note(v)}" for k, v in self.moves.items())
        return {"name": "move", "description": desc,
                "input_schema": {"type": "object", "properties": {
                    "name": {"type": "string", "enum": sorted(self.moves)},
                    "seconds": {"type": "number", "minimum": self.min_s, "maximum": self.max_gait}},
                    "required": ["name", "seconds"]}}

    def _spec_turn(self):
        opts = {**self.turns, **self.composites}
        if not opts:
            return None
        desc = ("Turn along an arc (you travel a little while rotating). Left/right are "
                "YOUR left/right. Composite turns ignore seconds.\n" + "\n".join(
                    f"- {k}: {v['description']}{_cal_note(v) if k in self.turns else ''}"
                    for k, v in opts.items()))
        return {"name": "turn", "description": desc,
                "input_schema": {"type": "object", "properties": {
                    "name": {"type": "string", "enum": sorted(opts)},
                    "seconds": {"type": "number", "minimum": self.min_s, "maximum": self.max_turn}},
                    "required": ["name"]}}

    def _spec_pose(self):
        if not self.poses:
            return None
        desc = "Hold a pose or do a short stationary skill.\n" + "\n".join(
            f"- {k}: {v['description']}" for k, v in self.poses.items())
        return {"name": "pose", "description": desc,
                "input_schema": {"type": "object", "properties": {
                    "name": {"type": "string", "enum": sorted(self.poses)}},
                    "required": ["name"]}}

    def _spec_trick(self):
        if not self.tricks:
            return None
        r = self.trick_rules
        desc = (f"Acrobatic trick. Max {r.get('max_per_run', 2)} per run, "
                f"{r.get('min_seconds_between', 10)} s apart. Only with about "
                f"{r.get('require_clear_radius_cm', 40)} cm of clear floor around you; "
                f"set clear_space_confirmed only after checking with look.\n" + "\n".join(
                    f"- {k}: {v['description']}" for k, v in self.tricks.items()))
        return {"name": "trick", "description": desc,
                "input_schema": {"type": "object", "properties": {
                    "name": {"type": "string", "enum": sorted(self.tricks)},
                    "clear_space_confirmed": {"type": "boolean"}},
                    "required": ["name", "clear_space_confirmed"]}}

    def _spec_head(self):
        if not self.head_cfg.get("allowed"):
            return None
        lo, hi = self.head_cfg.get("angle_range", [-45, 45])
        named = self.head_cfg.get("named", {})
        return {"name": "head",
                "description": f"Pan your head without moving your body. This does NOT change the "
                               f"overhead camera view; use it for expression or to face someone. "
                               f"Named: {sorted(named)}, or an angle from {lo} to {hi} "
                               f"(0 = straight ahead).",
                "input_schema": {"type": "object", "properties": {
                    "direction": {"type": "string", "enum": sorted(named)},
                    "angle": {"type": "integer", "minimum": lo, "maximum": hi}}}}

    def _spec_say(self):
        return {"name": "say", "description": "Say one short sentence out loud.",
                "input_schema": {"type": "object", "properties": {
                    "text": {"type": "string", "maxLength": 200}},
                    "required": ["text"]}}

    def _spec_finish(self):
        return {"name": "finish", "description": "End the run and summarise what happened.",
                "input_schema": {"type": "object", "properties": {
                    "summary": {"type": "string"}}, "required": ["summary"]}}

    # ------------------------------------------------------------------ calls
    def call(self, name, args):
        """Run a tool. Returns tool_result content (string or list with an image)."""
        if self.enabled is not None and name not in self.enabled:
            raise PermissionError(f"tool {name!r} is not available in this behavior")
        if name not in ALL_TOOLS or name == "finish":
            raise PermissionError(f"unknown tool {name!r}")
        return getattr(self, f"_do_{name}")(args or {})

    def _do_look(self, a):
        if self.camera is None:
            return "No camera available."
        jpeg = self.camera.jpeg()
        self.frames += 1
        if self.on_frame:
            self.on_frame(jpeg)
        return [{"type": "image", "source": {"type": "base64", "media_type": "image/jpeg",
                                             "data": base64.standard_b64encode(jpeg).decode()}},
                {"type": "text", "text": f"Overhead frame {self.frames}. Find yourself first."}]

    def _do_move(self, a):
        e = self.moves.get(a.get("name"))
        if not e:
            return f"error: unknown move {a.get('name')!r}"
        s = self._clamp(a.get("seconds", 1), self.max_gait)
        self._check(e["token"])
        self.dog.run_gait(e["token"], s, self.stop, self.settle)
        return f"did {a['name']} for {s:.1f}s"

    def _do_turn(self, a):
        n = a.get("name")
        if n in self.composites:
            done = []
            for step in self.composites[n].get("sequence", []):
                sub = self.turns.get(step["move"]) or self.moves.get(step["move"])
                if not sub:
                    return f"error: composite {n} uses unknown move {step['move']}"
                s = self._clamp(step.get("seconds", 1), self.max_turn)
                self._check(sub["token"])
                self.dog.run_gait(sub["token"], s, self.stop, self.settle)
                done.append(f"{step['move']} {s:.1f}s")
            return f"did {n}: " + ", ".join(done)
        e = self.turns.get(n)
        if not e:
            return f"error: unknown turn {n!r}"
        s = self._clamp(a.get("seconds", 1), self.max_turn)
        self._check(e["token"])
        self.dog.run_gait(e["token"], s, self.stop, self.settle)
        return f"did {n} for {s:.1f}s"

    def _do_pose(self, a):
        e = self.poses.get(a.get("name"))
        if not e:
            return f"error: unknown pose {a.get('name')!r}"
        self._check(e["token"])
        self.dog.skill(e["token"])
        return f"did {a['name']}"

    def _do_trick(self, a):
        e = self.tricks.get(a.get("name"))
        if not e:
            return f"error: unknown trick {a.get('name')!r}"
        if not a.get("clear_space_confirmed"):
            return "refused: confirm clear space with look first, then set clear_space_confirmed"
        r = self.trick_rules
        now = time.monotonic()
        if len(self.trick_times) >= int(r.get("max_per_run", 2)):
            return "refused: trick limit for this run reached"
        if self.trick_times and now - self.trick_times[-1] < float(r.get("min_seconds_between", 10)):
            return "refused: too soon after the last trick, do something else first"
        self._check(e["token"])
        self.dog.skill(e["token"], wait=4.0)
        self.trick_times.append(now)
        return f"did {a['name']}"

    def _do_head(self, a):
        named = self.head_cfg.get("named", {})
        if "direction" in a:
            if a["direction"] not in named:
                return f"error: direction must be one of {sorted(named)}"
            ang = int(named[a["direction"]])
        elif "angle" in a:
            ang = int(a["angle"])
        else:
            return "error: give direction or angle"
        token = self.head_cfg.get("token_template", "m0 {angle}").format(angle=ang)
        self._check(token)
        self.dog.send(token)
        time.sleep(0.6)
        return f"head at {ang}"

    def _do_say(self, a):
        text = str(a.get("text", ""))[:200]
        if self.speaker is None:
            print(f"   [say] {text}")
            return "printed"
        return self.speaker.say(text)