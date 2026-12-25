# 🐕 Bittle + Claude

**A Petoi Bittle X robot dog driven by Claude.** A Raspberry Pi with a fixed overhead
camera watches the floor, asks Claude what to do, and drives the dog over Bluetooth.

New tasks — *behaviors* — are small folders of YAML and plain-English instructions,
so teaching the dog something new rarely needs new code.

```bash
python -m bittle run go_to --goal "the red ball"
```

---

## Contents

- [How it works](#how-it-works)
- [Quick start](#quick-start)
- [Repository layout](#repository-layout)
- [Behaviors](#behaviors)
- [Tools Claude can use](#tools-claude-can-use)
- [Safety](#safety)
- [Configuration](#configuration)
- [Calibration](#calibration)
- [Triggers](#triggers)
- [Voice](#voice)
- [Setup from scratch](#setup-from-scratch)
- [Troubleshooting](#troubleshooting)
- [Contributing](#contributing)

---

## How it works

```mermaid
flowchart LR
    CAM["📷 Overhead camera"] -- CSI --> PI["Raspberry Pi 4<br/><code>python -m bittle</code>"]
    PI -- "frames + tools" --> CLAUDE["Claude API"]
    CLAUDE -- "tool calls<br/>(move, turn, look, say)" --> PI
    PI -- "Bluetooth serial<br/>/dev/rfcomm0" --> DOG["🐕 Bittle X<br/>(BiBoard)"]
```

Every run is a loop:

1. **Look** — the Pi grabs a frame from the overhead camera and sends it to Claude.
2. **Decide** — Claude works out where the dog is, which way it faces (yellow head
   marker), and picks **one** small move.
3. **Act** — the move goes through the [tool registry](bittle/tools/registry.py),
   which checks it against [`config/commands.yaml`](config/commands.yaml) before
   anything reaches the dog.
4. Repeat until Claude calls `finish`, the budget runs out, or you press **Ctrl-C**.
   The dog always goes to rest at the end.

Claude's instructions are assembled in layers by
[`agent/context.py`](bittle/agent/context.py):

| Layer | Source | Purpose |
|---|---|---|
| Persona | [`prompts/persona.md`](prompts/persona.md) | Personality and ground rules, shared by every behavior |
| World | [`world/`](world/) | Room map, places, objects, people — only what the behavior asks for |
| Behavior | `behaviors/<name>/prompt.md` | This task's instructions |
| Live state | runtime | Time of day, step/time budget |
| Goal + trigger | CLI or webhook | What to do right now |

Each run is saved to `runs/<timestamp>-<behavior>/` with every frame, a log, and the
full prompt, so you can see exactly what Claude saw and why it did what it did.

---

## Quick start

On the Pi, from the repo root:

```bash
source ~/bittle-env/bin/activate

python -m bittle list                                     # behaviors you can run
python -m bittle snapshot                                 # save frame.jpg from the camera
python -m bittle run go_to --goal "the red ball" --fake   # Claude thinks, dog stays still
python -m bittle run go_to --goal "the red ball"          # the real thing
python -m bittle serve                                    # webhook server for triggers
python -m pytest -q tests/                                # safety tests, no hardware needed
```

> [!TIP]
> `--fake` swaps in a fake dog and uses a saved photo as the camera. Use it to test a
> new behavior's prompt without the dog moving.

> [!IMPORTANT]
> Before a real run: dog battery on, dog in the camera's view, and the **Petoi phone
> app closed** — only one controller can drive the dog at a time.

---

## Repository layout

```
bittle/
├── config/                   ⚙️  Settings you tune
│   ├── commands.yaml         Every move Claude may make, limits, calibration values
│   ├── robot.yaml            Bluetooth MAC, serial port, timings
│   ├── camera.yaml           Resolution, image flip, floor calibration
│   └── settings.yaml         Model, budgets, quiet hours, voice, webhook token
│
├── world/                    🗺️  What the dog knows — you write these
│   ├── room.md               The overhead view, described in words
│   ├── places.yaml           Named spots: door, desk, home_spot
│   ├── objects.yaml          Known items: red ball, keys
│   ├── people.yaml           Who to greet (opt-in only)
│   └── calibration/          Measured data: motion_table.csv, turns.csv
│
├── prompts/
│   └── persona.md            🎭 Personality + ground rules for every run
│
├── behaviors/                🧩 One folder per task
│   ├── go_to/                Walk to an object or place and stop beside it
│   │   ├── behavior.yaml     Tools, world context, budget
│   │   └── prompt.md         The task in plain English
│   └── job_alert/            Celebrate or mope when a job finishes
│
├── bittle/                   🐍 The Python package
│   ├── __main__.py           CLI entry point (python -m bittle ...)
│   ├── config.py             Loads the YAML files
│   ├── hardware/
│   │   ├── dog.py            Serial link to the dog (+ FakeDog for testing)
│   │   └── camera.py         Overhead camera (+ FakeCamera for testing)
│   ├── tools/
│   │   └── registry.py       The ONLY path from Claude to the dog; enforces safety
│   ├── agent/
│   │   ├── context.py        Builds Claude's instructions from the layers
│   │   └── runner.py         The look → decide → act loop
│   ├── triggers/
│   │   └── webhook.py        HTTP server so other machines can start behaviors
│   └── voice/
│       └── speak.py          Text-to-speech (Piper → espeak-ng → print)
│
├── scripts/                  🔧 One-off tools
│   ├── gait_test.py          Log moves by hand into the motion table
│   └── measure_turns.py      Measure turn angles with the camera
│
├── tests/
│   └── test_registry.py      ✅ Safety tests, no hardware needed
│
├── deploy/                   🚀 System setup
│   ├── bittle-rfcomm.service Binds Bluetooth serial at boot
│   └── addwifi.sh            Add a WiFi network from the SD card
│
├── runs/                     Saved runs (gitignored)
└── requirements.txt
```

**Where to look for what:**

| I want to… | Go to |
|---|---|
| Teach the dog a new task | `behaviors/` |
| Change what the dog knows about the room | `world/` |
| Change its personality | `prompts/persona.md` |
| Allow or block a move | `config/commands.yaml` |
| Add a new kind of tool | `bittle/tools/registry.py` |
| Change how runs work | `bittle/agent/runner.py` |
| See what happened in a run | `runs/<timestamp>-<behavior>/` |

---

## Behaviors

| Behavior | What it does | Started by |
|---|---|---|
| [`go_to`](behaviors/go_to/) | Walks to a named object or place and stops beside it | CLI |
| [`job_alert`](behaviors/job_alert/) | Celebrates a finished job, or mopes if it failed | Webhook |

### Adding a behavior

```bash
mkdir behaviors/my_idea
cp behaviors/go_to/behavior.yaml behaviors/my_idea/
```

**`behavior.yaml`** — what the behavior is allowed to use:

```yaml
description: One line shown by `python -m bittle list`.
tools: [look, move, turn, pose, say]   # only these tools are offered (and allowed)
context: [room, places, objects]       # which world/ files Claude sees
budget:
  max_steps: 30
  max_seconds: 300
default_goal: null                     # used when no --goal is given
```

**`prompt.md`** — the task as short numbered steps, including what "done" looks like.

Then test the prompt with `--fake`, and run it for real.

> **Ideas waiting for a folder:** greeter · where_are_my_keys · pomodoro_buddy ·
> guard_the_snack · weather_report · tidy_inspector · patrol · night_watch · fetch ·
> dance_party

---

## Tools Claude can use

Built from [`config/commands.yaml`](config/commands.yaml) by the
[registry](bittle/tools/registry.py). Each behavior picks a subset.

| Tool | What it does |
|---|---|
| `look` | Photo from the overhead camera |
| `move` | Straight gaits — walk, crawl, trot forward, walk backward — for N seconds |
| `turn` | Arc turns and composite turns; left/right are the dog's own |
| `pose` | Postures and stationary skills: sit, stand, hi, stretch… |
| `trick` | Acrobatics like backflip and roll, rate-limited |
| `head` | Pan the head (doesn't change the camera view) |
| `say` | Speak or print one sentence |
| `finish` | End the run with a summary |

---

## Safety

Safety lives in code, not in the prompt.

- **Allow-list.** Only tokens marked `allowed: true` in `commands.yaml` can be sent.
  Blocked or unknown tokens are refused, whatever Claude asks for.
- **Per-behavior tools.** A behavior can only call the tools in its `behavior.yaml`.
- **Clamped moves.** Gait durations are capped, and every gait ends with `kbalance`.
- **Rate-limited tricks.** At most 2 per run, 10 s apart, only after Claude confirms
  clear floor. Set tricks back to `allowed: false` if anything is mounted on the dog.
- **Locked triggers.** Webhooks are refused until a token is set, and respect quiet hours.
- **Always rest.** The dog rests on finish, error, budget, or Ctrl-C.

[`tests/test_registry.py`](tests/test_registry.py) checks all of this — run it after
editing `commands.yaml`.

---

## Configuration

Search the repo for `FILL IN` to find every spot that needs your input.

| File | What to put there | When |
|---|---|---|
| `world/room.md` | Describe a snapshot in image terms: floor, fixed objects and where they sit, edges and hazards, tape, rough size | **First** — biggest effect on navigation |
| `prompts/persona.md` | The personality section | **First** |
| `world/places.yaml` | Spots to send it to: description + rough image position | Early |
| `world/objects.yaml` | Targets: colour and shape from above (avoid yellow) | Early |
| `config/camera.yaml` | `hflip` / `vflip` to match the mount | After mounting |
| `config/settings.yaml` | `webhook.token` — any long random string | Before `serve` |
| `config/commands.yaml` | `calibration` values; check `head.named` left/right | As you measure |
| `world/people.yaml` | Only people who agreed, with `opted_in: true` | For a greeter |

The Anthropic API key comes from the `ANTHROPIC_API_KEY` environment variable — never
commit it.

---

## Calibration

Moves are timed, so the dog only knows how far a move goes once you measure it.
Measured values go into the `calibration` fields in `commands.yaml`, and Claude sees
them in its tool descriptions.

**Tape layout** (inside the camera's view, in a contrasting colour):

```
              0°
       315° \ | / 45°
    270° ---- ● ---- 90°     turn clock: lines every 45°, ~30 cm long
       225° / | \ 135°
             180°
              |
              +              distance strip: marks every 10 cm, out to ~150 cm
              +
```

Plus the four corners of a **1 m × 1 m square** for future floor mapping.

| Method | Command | Output |
|---|---|---|
| By hand | `python scripts/gait_test.py wood` | `world/calibration/motion_table.csv` |
| With the camera | `python scripts/measure_turns.py --surface wood` | `world/calibration/turns.csv` + suggested `deg_per_s` |

`measure_turns.py` needs a temporary **green dot on the dog's rear**; add `--debug` to
save colour masks if the markers aren't found.

> [!NOTE]
> Every turn is an arc — the dog travels while it rotates. `vt` (stepping) barely
> turns at all. Measure on each surface separately: wood and rug behave differently.

---

## Triggers

Other machines can start behaviors over HTTP.

```bash
python -m bittle serve        # on the Pi, after setting webhook.token
```

```bash
curl -X POST http://bittle.local:8080/trigger/job_alert \
     -H "X-Bittle-Token: <your-token>" \
     -H "Content-Type: application/json" \
     -d '{"job": "assembly run 42", "status": "ok"}'
```

- The JSON body is passed to Claude as the trigger; a `goal` field becomes the goal.
- One run at a time — a trigger that arrives mid-run gets `409`.
- `GET /health` lists behaviors and whether a run is in progress.

---

## Voice

`say` prints to the terminal until `voice_enabled: true` in `config/settings.yaml`.
With a speaker connected:

```bash
speaker-test -t wav -c 2          # check audio works
sudo apt install -y espeak-ng     # quick robotic voice
pip install piper-tts             # natural voice — put a model in voices/
```

[`speak.py`](bittle/voice/speak.py) uses Piper if `voices/en_US-lessac-medium.onnx`
exists, then espeak-ng, then prints. Speech-to-text is the next module to build.

The dog's built-in voice module still handles its own offline commands. Disable it
during agent runs with the serial command `XAd` (re-enable with `XAc`).

---

## Setup from scratch

<details>
<summary><b>Hardware</b></summary>

| Part | Notes |
|---|---|
| Petoi Bittle X V2 (alloy servos, BiBoard V1) | Classic Bluetooth serial device `Bittle…_SSP` |
| Raspberry Pi 4 | Raspberry Pi OS Lite 64-bit, wall power |
| Camera Module 3 Wide (NoIR) | Mounted overhead, pointing as straight down as possible |
| Yellow marker on the dog's head | How Claude tells which way the dog faces |
| USB speakerphone *(optional)* | Real audio for `say` |

</details>

<details>
<summary><b>1. Flash and install packages</b></summary>

Flash **Raspberry Pi OS Lite (64-bit)** with Raspberry Pi Imager: set a hostname
(`bittle`), user, WiFi, and enable SSH. Then:

```bash
sudo apt update && sudo apt full-upgrade -y
sudo apt install -y git python3-serial python3-picamera2 python3-opencv rpicam-apps-lite unzip
sudo usermod -aG dialout $USER && sudo reboot
```

</details>

<details>
<summary><b>2. Code and Python environment</b></summary>

```bash
git clone <repo-url> ~/bittle && cd ~/bittle
python3 -m venv --system-site-packages ~/bittle-env   # system packages = camera + OpenCV
source ~/bittle-env/bin/activate
pip install -r requirements.txt
echo 'export ANTHROPIC_API_KEY=sk-ant-...' >> ~/.bashrc
```

</details>

<details>
<summary><b>3. Pair the dog over Bluetooth</b></summary>

Dog battery on, phone app closed:

```bash
sudo rfkill unblock bluetooth
bluetoothctl
# inside bluetoothctl:
power on
scan bredr          # wait for "Bittle…_SSP", note its MAC
pair <MAC>
trust <MAC>
quit
```

Put the MAC in `config/robot.yaml` and `deploy/bittle-rfcomm.service`, then bind the
serial port at boot:

```bash
sudo cp deploy/bittle-rfcomm.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now bittle-rfcomm
ls -l /dev/rfcomm0
```

</details>

<details>
<summary><b>4. Check everything</b></summary>

```bash
python -m pytest -q tests/
python -m bittle snapshot
python -m bittle run go_to --goal "the red ball" --fake
```

</details>

<details>
<summary><b>Connecting from a laptop</b></summary>

```bash
ssh <user>@bittle.local              # or the Pi's IP from your router
ssh-keygen -t ed25519                # once, on the laptop
ssh-copy-id <user>@bittle.local      # passwordless from then on
```

**VS Code:** Remote - SSH extension → connect to `bittle.local` → open `~/bittle`.

</details>

<details>
<summary><b>Moving to a new WiFi network</b></summary>

The Pi remembers every network it's given and joins whichever is in range.

**Ahead of time** (while connected anywhere):

```bash
sudo nmcli dev wifi connect "Name" password "Password"
```

Adding your phone hotspot as a known network gives you a way in anywhere.

**Stuck with no known network** — edit the SD card from a laptop:

1. Edit `deploy/addwifi.sh` (`ssid=`, `psk=`) and copy it to the card's **bootfs** drive.
2. Back up `cmdline.txt`, then append to the end of its single line:
   ```
   systemd.run=/boot/firmware/addwifi.sh systemd.run_success_action=reboot systemd.unit=kernel-command-line.target
   ```
3. Boot. The script adds the network, removes itself, and reboots once.

**Or:** monitor + keyboard and `sudo nmtui`, or an Ethernet cable then `nmcli`.

</details>

---

## Troubleshooting

<details>
<summary><b>Show common problems and fixes</b></summary>

| Symptom | Fix |
|---|---|
| `No dog port found` | `ls /dev/rfcomm0` · `sudo systemctl restart bittle-rfcomm` · dog battery on |
| Dog ignores commands | Close the phone app · raise `connect_wait_s` in `robot.yaml` |
| Bluetooth `NotReady` | `sudo rfkill unblock bluetooth && sudo systemctl restart bluetooth` |
| Need to re-pair | `bluetoothctl remove <MAC>` · pair again · `sudo rfcomm release 0` |
| Image upside down | Toggle `hflip` / `vflip` in `config/camera.yaml` |
| Claude can't see the dog | Camera not overhead, dog out of frame, or poor light — check `frame.jpg` |
| Stops short of targets | Perspective: point the camera straighter down; a tape grid helps |
| Wobbly walking | Recalibrate joints in the Petoi app · keep cables off the dog · prefer crawl |
| API errors right after boot | Clock not synced yet — `timedatectl` should say *synchronized* |
| `bittle.local` not found | Use the IP; `.local` names often don't resolve from WSL |
| Webhook returns `401` | Set `webhook.token` and send it as `X-Bittle-Token` |

</details>

---

## Contributing

The project splits naturally in two:

| Half | Owns |
|---|---|
| **Body** | `bittle/hardware/`, `bittle/voice/`, `scripts/`, calibration values |
| **Brain** | `bittle/agent/`, `bittle/triggers/`, `bittle/tools/registry.py`, behavior prompts |
| **Both** | `world/` files and new behaviors |

The contract between them is the tool list in `registry.py`: agree on a tool's name,
arguments, and return value first, then build both sides.

- Work on a branch; run `python -m pytest -q tests/` before merging.
- Keep `runs/`, `frame.jpg`, and `.env` out of git (already in `.gitignore`).
- Never commit API keys or webhook tokens.
