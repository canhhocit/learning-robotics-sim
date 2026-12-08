import os

from dotenv import load_dotenv

from bot import TelegramBotRunner
from camera import CameraManager
from esp32_client import ESP32Client
from hub import RoverHub
from voice import VoiceAssistant
from web import create_web_app


def _parse_chat_ids(raw: str) -> set[int]:
    ids: set[int] = set()
    for part in raw.split(","):
        part = part.strip()
        if part.lstrip("-").isdigit():
            ids.add(int(part))
    return ids


def main() -> None:
    load_dotenv()

    esp32_url = os.getenv("ESP32_URL", "http://localhost:8180")
    cam_source = os.getenv("CAMERA_SOURCE", "0")
    cam_mirror = os.getenv("CAMERA_MIRROR", "1") == "1"

    tts_voice = os.getenv("TTS_VOICE", "vi-VN-HoaiMyNeural")
    voice_audio = os.getenv("VOICE_AUDIO_ENABLED", "1") == "1"
    proactive_night = os.getenv("PROACTIVE_NIGHT_ASK", "1") == "1"
    proactive_day = os.getenv("PROACTIVE_DAY_ASK", "0") == "1"
    proactive_cooldown = int(os.getenv("PROACTIVE_COOLDOWN_SEC", "45"))
    listen_timeout = int(os.getenv("VOICE_LISTEN_TIMEOUT_SEC", "6"))

    tg_token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    allowed_ids = _parse_chat_ids(os.getenv("ALLOWED_CHAT_IDS", ""))

    web_host = os.getenv("WEB_HOST", "127.0.0.1")
    web_port = int(os.getenv("WEB_PORT", "5000"))

    snapshots_dir = os.path.join(os.path.dirname(__file__), "snapshots")

    esp = ESP32Client(esp32_url)
    cam = CameraManager(source=cam_source, mirror=cam_mirror)
    voice = VoiceAssistant(voice=tts_voice, audio_enabled=voice_audio)

    hub = RoverHub(
        esp=esp,
        cam=cam,
        voice=voice,
        snapshots_dir=snapshots_dir,
        proactive_night_ask=proactive_night,
        proactive_day_ask=proactive_day,
        proactive_cooldown_sec=proactive_cooldown,
        listen_timeout_sec=listen_timeout,
    )

    bot = TelegramBotRunner(token=tg_token, allowed_chat_ids=allowed_ids, hub=hub)
    hub.set_telegram_notifier(bot.notify)

    hub.start()
    bot.start()

    app = create_web_app(hub)
    print(f"Care Rover Web Dashboard: http://{web_host}:{web_port}")
    app.run(host=web_host, port=web_port, threaded=True)


if __name__ == "__main__":
    main()
