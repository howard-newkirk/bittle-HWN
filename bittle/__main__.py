"""
Command line for the dog. Run from the repo root.

    python -m bittle list                                  # behaviors you can run
    python -m bittle run go_to --goal "the red ball"       # run one
    python -m bittle run go_to --goal "the red ball" --fake --image frame.jpg
    python -m bittle snapshot                              # save frame.jpg from the camera
    python -m bittle serve                                 # start the webhook server
"""

import argparse
import json

from bittle import config


def main():
    p = argparse.ArgumentParser(prog="python -m bittle", description="Claude-driven Bittle")
    sub = p.add_subparsers(dest="cmd", required=True)

    sub.add_parser("list", help="list behaviors")

    r = sub.add_parser("run", help="run a behavior")
    r.add_argument("behavior")
    r.add_argument("--goal", help="what to do, in plain English")
    r.add_argument("--trigger", help='extra JSON context, e.g. \'{"status": "ok"}\'')
    r.add_argument("--fake", action="store_true", help="no dog or camera; use a saved photo")
    r.add_argument("--image", default="frame.jpg", help="photo for --fake (default frame.jpg)")

    s = sub.add_parser("snapshot", help="save one camera frame")
    s.add_argument("--out", default="frame.jpg")

    sub.add_parser("serve", help="start the webhook server")

    a = p.parse_args()

    if a.cmd == "list":
        from bittle.agent.context import list_behaviors, load_behavior
        for name in list_behaviors():
            print(f"{name:20s} {load_behavior(name).get('description', '')}")

    elif a.cmd == "run":
        from bittle.agent.runner import run
        trig = json.loads(a.trigger) if a.trigger else {}
        trig.setdefault("source", "manual")
        run(a.behavior, goal=a.goal, trigger=trig, fake=a.fake, image=a.image)

    elif a.cmd == "snapshot":
        from bittle.hardware.camera import Camera
        cam = Camera()
        out = config.path(a.out)
        out.write_bytes(cam.jpeg())
        cam.close()
        print(f"Saved {out}")

    elif a.cmd == "serve":
        from bittle.triggers.webhook import serve
        serve()


if __name__ == "__main__":
    main()
