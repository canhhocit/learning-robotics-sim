"""Điểm khởi chạy: Web dashboard (Flask) + Telegram bot + poller ESP32.

Chạy:  .venv\\Scripts\\python app.py   (trong thư mục bridge)
"""

from __future__ import annotations

import logging
import os
import sys
import threading
import time
from pathlib import Path

from dotenv import load_dotenv

from camera import Camera
from esp32_client import ESP32Client
from hub import RobotHub
from web import create_app

BASE_DIR = Path(__file__).resolve().parent
log = logging.getLogger("bridge")


def parse_chat_ids(raw: str) -> list[int]:
    ids: list[int] = []
    for part in raw.replace(";", ",").split(","):
        part = part.strip()
        if not part:
            continue
        try:
            ids.append(int(part))
        except ValueError:
            log.warning("Bỏ qua chat ID không hợp lệ: %r", part)
    return ids


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")

    load_dotenv(BASE_DIR / ".env")
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)  # PTB log mỗi lần getUpdates

    esp = ESP32Client(os.getenv("ESP32_URL", "http://localhost:8180"))
    raw_cam = os.getenv("CAMERA_SOURCE", "").strip() or os.getenv("CAMERA_INDEX", "0").strip()
    cam_src: int | str = int(raw_cam) if raw_cam.isdigit() else raw_cam
    camera = Camera(
        index=cam_src,
        digital_ptz=os.getenv("DIGITAL_PTZ", "1") != "0",
        mirror=os.getenv("CAMERA_MIRROR", "1") != "0",
    )
    hub = RobotHub(esp, camera, BASE_DIR / "snapshots")
    hub.start()

    host = os.getenv("WEB_HOST", "127.0.0.1")
    port = int(os.getenv("WEB_PORT", "5000"))
    web_app = create_app(hub)
    threading.Thread(
        target=lambda: web_app.run(host=host, port=port, threaded=True, use_reloader=False),
        name="web",
        daemon=True,
    ).start()
    shown_host = "localhost" if host in ("127.0.0.1", "0.0.0.0") else host
    log.info("Web dashboard: http://%s:%s", shown_host, port)

    token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    try:
        if token:
            from bot import TelegramBot  # import muộn để chạy được web khi chưa cài/cấu hình bot

            chat_ids = parse_chat_ids(os.getenv("ALLOWED_CHAT_IDS", ""))
            if not chat_ids:
                log.warning("ALLOWED_CHAT_IDS đang trống: bot chỉ trả lời chat ID để bạn cấu hình.")
            cooldown = float(os.getenv("ALERT_COOLDOWN_SEC", "10"))
            TelegramBot(token, hub, chat_ids, cooldown).run()
        else:
            log.warning("Chưa có TELEGRAM_BOT_TOKEN trong bridge/.env: chỉ chạy Web dashboard.")
            while True:
                time.sleep(1)
    except KeyboardInterrupt:
        pass
    finally:
        hub.shutdown()
        log.info("Đã dừng.")


if __name__ == "__main__":
    main()
