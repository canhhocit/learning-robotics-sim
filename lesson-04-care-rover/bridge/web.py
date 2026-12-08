import time
from flask import Flask, Response, jsonify, render_template, request, send_from_directory

from hub import RoverHub


def create_web_app(hub: RoverHub) -> Flask:
    app = Flask(__name__, static_folder="static", template_folder="static")

    @app.get("/")
    def index():
        return render_template("index.html")

    @app.get("/api/state")
    def api_state():
        return jsonify(hub.get_snapshot_state())

    @app.post("/api/navigate")
    def api_navigate():
        data = request.get_json(silent=True) or {}
        room = data.get("room", "kitchen")
        mode = data.get("mode", "ESCORT")
        ok = hub.navigate_to(room, mode=mode, source="Web")
        return jsonify({
            "ok": ok,
            "msg": f"Đang chạy tới {room} ({mode})" if ok else "Không tìm được đường tới phòng này (có thể bị bịt lối)!",
        })

    @app.post("/api/inspect_all")
    def api_inspect_all():
        hub.start_inspect_all(source="Web")
        return jsonify({"ok": True})

    @app.post("/api/stop")
    def api_stop():
        hub.stop_robot()
        return jsonify({"ok": True})

    @app.post("/api/set_pos")
    def api_set_pos():
        data = request.get_json(silent=True) or {}
        x, y = int(data.get("x", 0)), int(data.get("y", 0))
        ok = hub.set_rover_pos(x, y)
        return jsonify({"ok": ok, "msg": f"Đã đặt Rover tại ({x}, {y})" if ok else "Không thể đặt lên tường hoặc vật cản!"})

    @app.post("/api/toggle_obstacle")
    def api_toggle_obstacle():
        data = request.get_json(silent=True) or {}
        x, y = int(data.get("x", 0)), int(data.get("y", 0))
        ok = hub.toggle_obstacle_cell(x, y)
        return jsonify({"ok": ok, "msg": f"Đã cập nhật vật cản tại ({x}, {y})" if ok else "Không thể đặt vật cản lên tường hoặc vị trí Rover!"})

    @app.post("/api/clear_obstacles")
    def api_clear_obstacles():
        hub.clear_obstacles()
        return jsonify({"ok": True, "msg": "Đã xóa toàn bộ vật cản ảo."})

    @app.post("/api/clear_trail")
    def api_clear_trail():
        hub.clear_trail()
        return jsonify({"ok": True, "msg": "Đã xóa vệt hành trình."})

    @app.post("/api/drive")
    def api_drive():
        data = request.get_json(silent=True) or {}
        cmd = str(data.get("cmd", "STOP")).upper()
        ok, msg = hub.manual_drive(cmd)
        return jsonify({"ok": ok, "msg": msg})

    @app.post("/api/photo")
    def api_photo():
        photo = hub.take_photo("Web")
        fname = hub.last_photo_name
        return jsonify({
            "ok": bool(photo),
            "url": f"/snapshots/{fname}" if photo and fname else "",
            "msg": f"Đã chụp & lưu: {fname}" if photo else "Chụp ảnh thất bại!",
        })

    @app.get("/snapshots/<path:filename>")
    def serve_snapshot(filename: str):
        return send_from_directory(hub.snapshots_dir, filename)

    @app.post("/api/light")
    def api_light():
        data = request.get_json(silent=True) or {}
        on = bool(data.get("on", False))
        hub.set_light_manual(on)
        return jsonify({"ok": True})

    @app.post("/api/camera")
    def api_camera():
        data = request.get_json(silent=True) or {}
        on = bool(data.get("on", False))
        if on:
            hub.cam.start()
        else:
            hub.cam.stop()
        return jsonify({
            "ok": True,
            "camActive": hub.cam.is_active(),
            "msg": "Đã bật Camera" if hub.cam.is_active() else "Đã tắt Camera",
        })

    @app.post("/api/say")
    def api_say():
        data = request.get_json(silent=True) or {}
        text = str(data.get("text", "")).strip()
        if text:
            hub.say_from_family(text, sender="Web")
        return jsonify({"ok": bool(text)})

    @app.post("/api/voice_test")
    def api_voice_test():
        data = request.get_json(silent=True) or {}
        text = str(data.get("text", "")).strip()
        if not text:
            return jsonify({"ok": False, "error": "Empty text"}), 400
        res = hub.process_user_utterance(text, source="Web Sim")
        return jsonify({"ok": True, **res})

    @app.post("/api/listen_now")
    def api_listen_now():
        ok = hub.trigger_proactive_manual(bool(hub.esp_state.get("isNight", True)))
        return jsonify({"ok": ok, "msg": "Đang hỏi & nghe..." if ok else "Robot đang nghe rồi!"})

    @app.get("/frame.jpg")
    def frame_jpg():
        data = hub.cam.capture_jpeg()
        return Response(data, mimetype="image/jpeg")

    @app.get("/stream")
    def mjpeg_stream():
        def gen():
            while True:
                jpg = hub.cam.capture_jpeg()
                if jpg:
                    yield (
                        b"--frame\r\n"
                        b"Content-Type: image/jpeg\r\n\r\n" + jpg + b"\r\n"
                    )
                time.sleep(0.12)

        return Response(gen(), mimetype="multipart/x-mixed-replace; boundary=frame")

    return app
