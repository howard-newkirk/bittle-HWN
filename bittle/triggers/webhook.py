"""
Tiny HTTP server so other machines can start behaviors.

    python -m bittle serve

Then from anywhere on your network (laptop, a script, a cluster job):

    curl -X POST http://bittle.local:8080/trigger/job_alert \
         -H "X-Bittle-Token: change-me" -H "Content-Type: application/json" \
         -d '{"job": "assembly run 42", "status": "ok"}'

The JSON body is passed to Claude as the trigger. An optional "goal" field
becomes the run's goal. One run at a time: a trigger that arrives while the
dog is busy gets HTTP 409 and is dropped (send it again later).
"""

import threading

from flask import Flask, jsonify, request

from bittle import config
from bittle.agent import context, runner

app = Flask(__name__)
_busy = threading.Lock()


def _authorised():
    want = str((config.settings().get("webhook") or {}).get("token", ""))
    if want in ("", "change-me"):          # refuse everything until a real token is set
        return False
    return request.headers.get("X-Bittle-Token") == want


@app.get("/health")
def health():
    return jsonify(ok=True, busy=_busy.locked(), behaviors=context.list_behaviors())


@app.post("/trigger/<name>")
def trigger(name):
    if not _authorised():
        return jsonify(error="bad or missing X-Bittle-Token"), 401
    if name not in context.list_behaviors():
        return jsonify(error=f"unknown behavior {name}"), 404
    payload = request.get_json(silent=True) or {}
    goal = payload.pop("goal", None)
    payload["source"] = "webhook"
    if not _busy.acquire(blocking=False):
        return jsonify(error="busy with another run"), 409

    def work():
        try:
            runner.run(name, goal=goal, trigger=payload)
        finally:
            _busy.release()

    threading.Thread(target=work, daemon=True).start()
    return jsonify(started=name), 202


def serve():
    wh = config.settings().get("webhook") or {}
    if str(wh.get("token", "")) in ("", "change-me"):
        print("WARNING: webhook.token in config/settings.yaml is not set; "
              "all triggers will be refused until you set one.")
    app.run(host=wh.get("host", "0.0.0.0"), port=int(wh.get("port", 8080)))
