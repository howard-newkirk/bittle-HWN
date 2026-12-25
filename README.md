Bittle + Claude

A Petoi Bittle X robot dog driven by Claude. A Raspberry Pi 4 with a fixed overhead camera watches the floor, asks Claude what to do, and drives the dog over Bluetooth. New tasks ("behaviors") are small folders of YAML and plain-English instructions, so adding one rarely needs new code.

 overhead camera ──CSI──▶ Raspberry Pi 4 ──Bluetooth serial──▶ Bittle X (BiBoard)
                            │      ▲
                     WiFi   ▼      │  tool calls (move, turn, look, say...)
                          Claude API
Quick start

On the Pi, from the repo root:

bash
source ~/bittle-env/bin/activate

python -m bittle list                                    # behaviors you can run
python -m bittle snapshot                                # save frame.jpg from the camera
python -m bittle run go_to --goal "the red ball" --fake  # Claude thinks, dog stays still
python -m bittle run go_to --goal "the red ball"         # the real thing
python -m bittle serve                                   # webhook server for triggers
python -m pytest -q tests/                               # safety tests, no hardware needed

Before a real run: dog battery on, dog in the camera's view, Petoi phone app closed (only one controller at a time). Ctrl-C stops any run; the dog always goes to rest at the end. Each run saves its frames, log and full prompt in runs/<timestamp>-<behavior>/.

Hardware
Part	Notes
Petoi Bittle X V2, alloy servos, BiBoard V1	Bluetooth name Bittle25_SSP, MAC 84:1F:E8:E7:FB:BE
Raspberry Pi 4	Pi OS Lite 64-bit, hostname bittle, user hwn, wall power
Camera Module 3 Wide NoIR	Mounted overhead, image flipped 180° (config/camera.yaml)
Yellow marker on the dog's head	How Claude tells which way the dog faces
Optional: USB speakerphone	Enables say with real audio (see Voice)
Repository layout
config/            settings you tune
  commands.yaml      every move Claude may make, with calibration slots
  robot.yaml         Bluetooth MAC, port, timings
  camera.yaml        resolution, flip, floor calibration
  settings.yaml      model, budgets, quiet hours, voice, webhook token
world/             what the dog knows - you write these
  room.md            the overhead view described in words
  places.yaml        named spots (door, desk, home_spot)
  objects.yaml       known items (red ball, keys)
  people.yaml        who to greet (opt-in only)
  calibration/       measured data (motion_table.csv, turns.csv)
prompts/
  persona.md         personality + ground rules, shared by every behavior
behaviors/         one folder per task: behavior.yaml + prompt.md
  go_to/             walk to an object or place
  job_alert/         celebrate or mope when a job finishes (webhook)
bittle/            the code
  __main__.py        CLI (python -m bittle ...)
  config.py          loads the YAML files
  hardware/          dog.py (serial link + FakeDog), camera.py (+ FakeCamera)
  voice/speak.py     text-to-speech: Piper, espeak-ng, or print
  tools/registry.py  the ONLY path from Claude to the dog; enforces safety
  agent/context.py   builds Claude's instructions from the layers
  agent/runner.py    the look-decide-act loop
  triggers/webhook.py  HTTP server so other machines can start behaviors
scripts/           gait_test.py (log moves by hand), measure_turns.py (camera)
tests/             test_registry.py - safety tests
deploy/            bittle-rfcomm.service, addwifi.sh
How a run works
python -m bittle run <behavior> (or a webhook) starts agent/runner.py.
agent/context.py builds Claude's instructions in layers: persona (prompts/persona.md) → world (only the files the behavior lists) → behavior (behaviors/<name>/prompt.md) → live state (time, budget). The goal and trigger become the first message.
tools/registry.py offers only the tools the behavior lists, built from config/commands.yaml. Every call is checked again before anything is sent.
Claude looks, makes one small move, looks again, and calls finish when done. The run also ends on budget (steps/seconds) or Ctrl-C.
Tools
Tool	What it does
look	Photo from the overhead camera
move	Straight gaits (walk/crawl/trot forward, walk backward) for N seconds
turn	Arc turns and composite turns; left/right are the dog's own
pose	Postures and stationary skills (sit, stand, hi, stretch...)
trick	Acrobatics, rate-limited (see Safety)
head	Pan the head; does not change the camera view
say	Speak or print one sentence
finish	End the run with a summary
Safety
Claude can only send tokens marked allowed: true in config/commands.yaml. Blocked or unknown tokens are refused in code, whatever the prompt says.
A behavior can only use the tools in its behavior.yaml; others are refused.
Gait times are clamped (limits in commands.yaml); every gait ends with kbalance.
Tricks: at most 2 per run, 10 s apart, and only after Claude confirms clear floor. Set them back to allowed: false if anything is ever mounted on the dog.
Webhook triggers are refused until webhook.token is set, and respect quiet hours.
tests/test_registry.py checks all of this. Run it after editing commands.yaml.
Configure (search the repo for FILL IN)
File	What to put there	Priority
world/room.md	Take a snapshot and describe it in image terms: floor, big fixed things and where they sit, edges/hazards, tape locations, rough size.	High
prompts/persona.md	The Personality section. Ground rules can stay.	High
world/places.yaml	Spots you'll send it to: description + rough image position. floor_cm stays null until floor calibration exists.	Medium
world/objects.yaml	Targets: colour and shape from above. Avoid yellow.	Medium
config/settings.yaml	webhook.token (any long random string) before using serve.	Before serve
config/camera.yaml	hflip/vflip after mounting.	After mounting
config/commands.yaml	calibration values from measurements; check head.named left/right sign.	As measured
world/people.yaml	Only people who agreed; opted_in: true.	For the greeter
Add a behavior
mkdir behaviors/my_idea
behavior.yaml (copy go_to's): description, tools, context, budget, default_goal.
prompt.md: the task as short numbered steps, including what "done" looks like.
Try it with --fake to check the prompt, then for real.

Ideas waiting for a folder: greeter, where_are_my_keys, pomodoro_buddy, guard_the_snack, weather_report, tidy_inspector, patrol, night_watch, fetch, dance_party.

Triggers (webhook)
bash
python -m bittle serve            # on the Pi, after setting webhook.token

From any machine on the network:

bash
curl -X POST http://bittle.local:8080/trigger/job_alert \
     -H "X-Bittle-Token: <token>" -H "Content-Type: application/json" \
     -d '{"job": "assembly run 42", "status": "ok"}'

The JSON body is passed to Claude as the trigger; a goal field becomes the goal. One run at a time: a trigger that arrives while busy gets HTTP 409. GET /health lists behaviors and whether a run is in progress.

Calibration

Moves are timed, so the dog only knows how far a move goes if you measure it. Measurements go into the calibration fields in config/commands.yaml, which Claude sees in its tool descriptions.

Tape on the floor (inside the camera view, contrasting tape):

Turn clock: a centre point with 8 lines every 45° (~30 cm long). Put the dog's spine on 0°, run a turn, read where the nose points.
Distance strip: a straight line from the clock, marks every 10 cm to ~150 cm.
Calibration square: the corners of a 1 m × 1 m square, for future floor mapping.

By hand: python scripts/gait_test.py wood logs distance, rotation and stability per move to world/calibration/motion_table.csv.

With the camera: stick a temporary green dot on the dog's rear, then python scripts/measure_turns.py --surface wood. It measures rotation from the head and rear markers and prints suggested deg_per_s values. --debug saves colour masks if markers aren't found.

Turning notes: vt (stepping) barely turns. Every turn is an arc (walk/crawl/back/trot + L/R); measure per surface, since wood and rug differ.

Voice

say prints until voice_enabled: true in config/settings.yaml. With a speaker:

bash
speaker-test -t wav -c 2              # check audio
sudo apt install -y espeak-ng         # quick robotic voice
pip install piper-tts                 # natural voice; put a voice model in voices/

bittle/voice/speak.py uses Piper if voices/en_US-lessac-medium.onnx exists, else espeak-ng, else prints. Listening (speech-to-text) is the next module to build.

The dog's built-in voice module still works for its own offline commands. Close it out of agent runs with serial XAd (disable) / XAc (enable) if it interferes.

Setup from scratch
Flash Raspberry Pi OS Lite (64-bit) with Raspberry Pi Imager: hostname bittle, user hwn, your WiFi, SSH enabled.
Packages:
bash
sudo apt update && sudo apt full-upgrade -y
sudo apt install -y git python3-serial python3-picamera2 python3-opencv rpicam-apps-lite unzip
sudo usermod -aG dialout hwn && sudo reboot
Code and environment:
bash
git clone <repo-url> ~/bittle && cd ~/bittle
python3 -m venv --system-site-packages ~/bittle-env
source ~/bittle-env/bin/activate && pip install -r requirements.txt
echo 'export ANTHROPIC_API_KEY=sk-ant-...' >> ~/.bashrc   # never commit the key
Pair the dog (battery on, phone app closed):
bash
sudo rfkill unblock bluetooth
bluetoothctl      # power on / scan bredr / pair 84:1F:E8:E7:FB:BE / trust 84:1F:E8:E7:FB:BE / quit
Bluetooth serial at boot:
bash
sudo cp deploy/bittle-rfcomm.service /etc/systemd/system/
sudo systemctl daemon-reload && sudo systemctl enable --now bittle-rfcomm
ls -l /dev/rfcomm0
Check: python -m pytest -q tests/, python -m bittle snapshot, then a --fake run.
Connecting from a laptop
bash
ssh hwn@bittle.local          # or the Pi's IP from the router's device list

Passwordless: ssh-keygen -t ed25519, then ssh-copy-id hwn@bittle.local. VS Code: Remote - SSH extension → connect to bittle.local → open /home/hwn/bittle.

New WiFi

The Pi remembers every network it's given and joins whichever is in range.

Ahead of time (while connected anywhere): sudo nmcli dev wifi connect "Name" password "Password". Adding your phone hotspot gives you a way in anywhere.
Stuck with no known network: put the SD card in a laptop, edit deploy/addwifi.sh (ssid=, psk=), copy it to the bootfs drive, back up cmdline.txt, and append to the end of its single line:
systemd.run=/boot/firmware/addwifi.sh systemd.run_success_action=reboot systemd.unit=kernel-command-line.target

Boot; it adds the network, removes itself, and reboots once.

Or: monitor + keyboard and sudo nmtui, or an Ethernet cable then nmcli.
Troubleshooting
Symptom	Fix
No dog port found	ls /dev/rfcomm0; sudo systemctl restart bittle-rfcomm; dog battery on
Dog ignores commands	Close the phone app; raise connect_wait_s in robot.yaml
Bluetooth NotReady	sudo rfkill unblock bluetooth && sudo systemctl restart bluetooth
Re-pair from scratch	bluetoothctl remove 84:1F:E8:E7:FB:BE, pair again, sudo rfcomm release 0
Image upside down	Toggle hflip/vflip in config/camera.yaml
Claude says it can't see itself	Camera not overhead, dog out of frame, or lighting; check frame.jpg
Stops short of targets	Camera angle/perspective: point the camera straighter down; tape grid helps
Wobbly walking	Recalibrate joints (Petoi app); keep cables off the dog; prefer crawl
API errors at boot	Clock not synced yet: timedatectl should say synchronized
bittle.local not found	Use the IP; from WSL, .local names often don't resolve
Webhook returns 401	Set webhook.token and send it as X-Bittle-Token
Working on it together
Body: bittle/hardware/, bittle/voice/, scripts/, calibration values.
Brain: bittle/agent/, bittle/triggers/, bittle/tools/registry.py, behavior prompts.
Both: world/ files and new behaviors.

The contract between the two halves is the tool list in registry.py: agree a tool's name, arguments and return value first, then build both sides. Work on branches, run the tests before merging, and keep runs/ out of git.