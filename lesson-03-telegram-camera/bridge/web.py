"""Web dashboard (Flask): video MJPEG từ webcam + điều khiển giá camera trên ESP32."""

from __future__ import annotations

import logging
import time
from pathlib import Path
from typing import Any

from flask import Flask, Response, jsonify, request, send_from_directory

from hub import RobotHub

STATIC_DIR = Path(__file__).resolve().with_name("static")


def create_app(hub: RobotHub) -> Flask:
    app = Flask(__name__, static_folder=str(STATIC_DIR), static_url_path="/static")
    logging.getLogger("werkzeug").setLevel(logging.WARNING)  # bớt log mỗi lần poll

    def body() -> dict[str, Any]:
        return request.get_json(silent=True) or {}

    def optional_int(data: dict[str, Any], key: str) -> int | None:
        value = data.get(key)
        return None if value is None or value == "" else int(value)

    def result(ok: bool, res: Any):
        if ok:
            return jsonify({"ok": True, "status": hub.status()})
        return jsonify({"ok": False, "error": str(res), "status": hub.status()}), 502

    @app.get("/")
    def index():
        return send_from_directory(STATIC_DIR, "index.html")

    @app.get("/frame.jpg")
    def frame_jpg():
        return Response(
            hub.camera.jpeg(),
            mimetype="image/jpeg",
            headers={"Cache-Control": "no-store"},
        )

    @app.get("/video_feed")
    def video_feed():
        def generate():
            while True:
                frame = hub.camera.jpeg()
                yield (
                    b"--frame\r\nContent-Type: image/jpeg\r\nContent-Length: "
                    + str(len(frame)).encode()
                    + b"\r\n\r\n"
                    + frame
                    + b"\r\n"
                )
                time.sleep(1 / 15 if hub.camera.is_on else 0.5)

        return Response(generate(), mimetype="multipart/x-mixed-replace; boundary=frame")

    @app.get("/api/status")
    def api_status():
        return jsonify({**hub.status(), "events": hub.events()})

    @app.post("/api/move")
    def api_move():
        data = body()
        try:
            args = {k: optional_int(data, k) for k in ("pan", "tilt", "dpan", "dtilt")}
        except (TypeError, ValueError):
            return jsonify({"ok": False, "error": "Góc phải là số nguyên"}), 400
        return result(*hub.move(**args))

    @app.post("/api/center")
    def api_center():
        return result(*hub.center())

    @app.post("/api/camera")
    def api_camera():
        return result(*hub.set_camera(bool(body().get("on"))))

    @app.post("/api/arm")
    def api_arm():
        return result(*hub.set_armed(bool(body().get("on"))))

    @app.post("/api/patrol")
    def api_patrol():
        return result(*hub.set_patrol(bool(body().get("on"))))

    @app.post("/api/track")
    def api_track():
        return result(*hub.set_tracking(bool(body().get("on"))))

    @app.post("/api/snapshot")
    def api_snapshot():
        data = hub.snapshot("web")
        return Response(data, mimetype="image/jpeg", headers={"Cache-Control": "no-store"})

    return app
