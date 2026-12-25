# Bittle scaffold guide

What every file is for, what you need to fill in, and how to move from the old
flat layout (agent.py / bittle.py / camera.py) to this one.

## Layout

```
bittle/
├── SCAFFOLD.md                 this guide
├── README.md                   (keep yours)
├── requirements.txt            pip packages for ~/bittle-env
├── .gitignore
├── config/                     settings you tune
│   ├── commands.yaml           every move Claude may make, with calibration slots
│   ├── robot.yaml              Bluetooth MAC, port, timings
│   ├── camera.yaml             resolution, flip, floor calibration file
│   └── settings.yaml           model, budgets, quiet hours, voice, webhook token
├── world/                      what the dog knows - YOU write these
│   ├── room.md                 the overhead view described in words
│   ├── places.yaml             named spots (door, desk, home_spot)
│   ├── objects.yaml            known items (red ball, keys)
│   ├── people.yaml             who to greet (opt-in only)
│   └── calibration/            measured data (motion_table.csv, turns.csv)
├── prompts/
│   └── persona.md              personality + ground rules, shared by every behavior
├── bittle/                     the code
│   ├── __main__.py             CLI: python -m bittle ...
│   ├── config.py               loads the YAML files
│   ├── hardware/dog.py         serial link to the dog (+ FakeDog)
│   ├── hardware/camera.py      overhead camera (+ FakeCamera)
│   ├── voice/speak.py          text-to-speech (Piper / espeak-ng / print)
│   ├── tools/registry.py       the ONLY path from Claude to the dog; enforces safety
│   ├── agent/context.py        builds Claude's instructions from the layers
│   ├── agent/runner.py         the look-decide-act loop, saves runs/
│   └── triggers/webhook.py     HTTP server so other machines can start behaviors
├── behaviors/                  one folder per task
│   ├── go_to/                  behavior.yaml + prompt.md
│   └── job_alert/
├── scripts/
│   ├── gait_test.py            log moves by hand (updated for the new layout)
│   └── measure_turns.py        measure turn angles with the camera
├── tests/
│   └── test_registry.py        safety tests, no hardware needed
└── deploy/
    ├── bittle-rfcomm.service   Bluetooth bind at boot
    └── addwifi.sh              add a WiFi network from the SD card
```

## Fill-in checklist

Search the repo for `FILL IN` to find every spot.

| File | What to put there | Priority |
|---|---|---|
| `world/room.md` | Take `python -m bittle snapshot`, open frame.jpg, describe it in image terms: floor, big fixed things and where they are, edges/hazards, tape locations, rough size. | **High** - biggest effect on navigation |
| `prompts/persona.md` | The Personality section: the dog's character and voice. Ground rules can stay. | **High** |
| `world/places.yaml` | Spots you'll send it to. Description + rough image position. Leave `floor_cm` null until floor calibration exists. | Medium |
| `world/objects.yaml` | Targets you'll use. Colour/shape from above. Avoid yellow (the head marker). | Medium |
| `config/settings.yaml` | `webhook.token`: any long random string. Triggers are refused until it's set. | Before `serve` |
| `config/camera.yaml` | `hflip`/`vflip` after mounting (snapshot and check). | After mounting |
| `config/commands.yaml` | `calibration` values from the tape clock or `measure_turns.py`. `head.named` left/right sign. | As you measure |
| `world/people.yaml` | Only people who agreed. Set `opted_in: true`. | When you build the greeter |

## Moving over from the old layout

The new code lives in a package named `bittle/`. The old `bittle.py` file has the
same name, so **it must go** or Python will get confused.

```bash
cd ~/bittle
git checkout -b scaffold                  # work on a branch; main stays as-is

# 1. copy the scaffold in (unzip somewhere, then):
cp -r /path/to/scaffold/bittle/. ~/bittle/

# 2. retire the old files (git keeps their history)
git rm bittle.py camera.py agent.py       # replaced by bittle/hardware/* and bittle/agent/runner.py
git rm gait_test.py                       # replaced by scripts/gait_test.py


# 3. install anything new
source ~/bittle-env/bin/activate
pip install -r requirements.txt
sudo apt install -y python3-opencv

# 4. check
python -m pytest -q tests/                # all pass, no hardware needed
python -m bittle list                     # go_to, job_alert
python -m bittle snapshot                 # frame.jpg from the camera
python -m bittle run go_to --goal "the red ball" --fake   # Claude, but no dog moves
python -m bittle run go_to --goal "the red ball"          # the real thing
```

When it all works: commit, merge the branch into main, push.

## How a run works

1. `python -m bittle run go_to --goal "..."` (or a webhook) starts the runner.
2. `context.py` builds the instructions: persona -> world files the behavior asks
   for -> the behavior's prompt.md -> time and budget. The goal and trigger are the
   first message. The full prompt is saved to `runs/<run>/system_prompt.md`.
3. `registry.py` offers only the tools listed in behavior.yaml, built from
   `commands.yaml`. Every call is checked again: blocked or unlisted tokens and
   tools are refused, seconds are clamped, tricks are rate-limited.
4. The loop runs until `finish`, the budget runs out, or Ctrl-C. The dog always
   rests at the end. Frames and a log are saved in `runs/`.

## Adding a new behavior

1. `mkdir behaviors/my_idea`
2. `behavior.yaml`: description, tools, context, budget, default_goal (copy go_to's).
3. `prompt.md`: the task in plain numbered steps. Say what "done" looks like.
4. `python -m bittle run my_idea --fake` to check the prompt, then for real.

## Splitting the work

- **Body:** `hardware/`, `voice/`, `scripts/`, calibration values in `commands.yaml`.
- **Brain:** `agent/`, `triggers/`, `registry.py`, behavior prompts.
- **Both:** `world/` files and new behaviors. The contract between you is the tool
  list in `registry.py`: agree a tool's name, arguments and return value first.
