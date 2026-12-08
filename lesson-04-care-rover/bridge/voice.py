import asyncio
import os
import re
import tempfile
import threading
import time
import unicodedata
from dataclasses import dataclass

try:
    import edge_tts
except ImportError:
    edge_tts = None

try:
    import pygame
except ImportError:
    pygame = None

try:
    import speech_recognition as sr
except ImportError:
    sr = None


@dataclass
class ParsedIntent:
    action: str          # 'escort' | 'inspect' | 'message' | 'stop' | 'home' | 'note'
    room: str | None     # 'kitchen' | 'front_door' | 'bedroom' | 'balcony' | 'dock' | None
    formatted_text: str  # Câu đã format gọn, rõ ràng
    reply_speech: str    # Câu robot phản hồi lại người dùng


def _strip_accents(text: str) -> str:
    text = text.replace("đ", "d").replace("Đ", "D")
    nfkd = unicodedata.normalize("NFKD", text)
    return "".join(c for c in nfkd if not unicodedata.combining(c)).lower()


def _has_kw(norm: str, keywords: tuple[str, ...]) -> bool:
    return any(re.search(rf"\b{re.escape(k)}\b", norm) for k in keywords)


def format_and_parse_utterance(raw_text: str) -> ParsedIntent:
    """
    Phân tích và format lại câu nói tự nhiên của người dùng thành lệnh chuẩn
    hoặc tin nhắn gọn gàng gửi cho người thân.
    """
    cleaned = re.sub(r"\s+", " ", raw_text).strip()
    norm = _strip_accents(cleaned)

    # Xác định phòng theo đúng từ khóa nguyên từ (ưu tiên cụm từ dài trước)
    room = None
    room_label = ""
    if _has_kw(norm, ("ban cong", "phoi do")):
        room, room_label = "balcony", "Ban công"
    elif _has_kw(norm, ("nha bep", "bep", "nau an", "an uong", "uong nuoc", "lay nuoc")):
        room, room_label = "kitchen", "Nhà bếp"
    elif _has_kw(norm, ("cua chinh", "khoa cua", "cua ra vao", "cong", "cua")):
        room, room_label = "front_door", "Cửa chính"
    elif _has_kw(norm, ("phong ngu", "giuong", "di ngu")):
        room, room_label = "bedroom", "Phòng ngủ"
    elif _has_kw(norm, ("tram sac", "tram", "phong khach", "ve cho")):
        room, room_label = "dock", "Trạm sạc (Phòng khách)"

    # 1. Dừng khẩn cấp / không cần nữa
    if any(k in norm for k in ("dung lai", "thoi khong can", "huy", "tat den")):
        return ParsedIntent(
            action="stop",
            room=None,
            formatted_text="[Lệnh] Dừng di chuyển & giữ yên tĩnh.",
            reply_speech="Dạ vâng, con dừng ngay ạ.",
        )

    # 2. Nhắn tin cho người thân / con cháu
    if any(k in norm for k in ("nhan", "bao cho", "gui cho", "noi voi", "con trai", "con gai", "chau")):
        msg = re.sub(
            r"^(nhắn|báo|gửi|nói)\s*(cho|với)?\s*(con trai|con gái|con|cháu|người nhà)?\s*(là|rằng)?\s*",
            "",
            cleaned,
            flags=re.IGNORECASE,
        ).strip()
        msg = msg[:1].upper() + msg[1:] if msg else cleaned
        return ParsedIntent(
            action="message",
            room=None,
            formatted_text=f"Lời nhắn từ nhà: \"{msg}\"",
            reply_speech="Dạ, con đã ghi nhận và gửi lời nhắn về Telegram cho người nhà rồi ạ.",
        )

    # 3. Kiểm tra an toàn / khóa cửa / bếp
    if any(k in norm for k in ("kiem tra", "xem giup", "khoa", "tat bep", "tuan tra", "chup anh")):
        target_label = room_label or "các khu vực trong nhà"
        return ParsedIntent(
            action="inspect",
            room=room,
            formatted_text=f"[Kiểm tra an toàn] Đi kiểm tra {target_label} và gửi ảnh báo cáo.",
            reply_speech=f"Dạ, con đi kiểm tra {target_label} và gửi ảnh báo ngay ạ.",
        )

    # 4. Dẫn đường / soi sáng ban đêm
    if room is not None or any(k in norm for k in ("dan duong", "soi", "di ra", "di toi", "ve sinh")):
        target = room or "kitchen"
        target_label = room_label or "Nhà bếp"
        return ParsedIntent(
            action="escort",
            room=target,
            formatted_text=f"[Dẫn đường] Bật đèn soi sàn dẫn tới {target_label}.",
            reply_speech=f"Dạ, con bật đèn soi đường dẫn mình tới {target_label}, mình đi chậm nhé ạ.",
        )

    # 5. Mặc định: format thành ghi chú gia đình
    formatted = cleaned[:1].upper() + cleaned[1:]
    return ParsedIntent(
        action="note",
        room=None,
        formatted_text=f"Ghi chú giọng nói: \"{formatted}\"",
        reply_speech="Dạ, con đã ghi lại thông tin rồi ạ.",
    )


class VoiceAssistant:
    """Xử lý phát giọng nói tiếng Việt (TTS) và nghe microphone (STT)."""

    def __init__(self, voice: str = "vi-VN-HoaiMyNeural", audio_enabled: bool = True):
        self.voice = voice
        self.audio_enabled = audio_enabled
        self._speak_lock = threading.Lock()
        self._mixer_ready = False

        if self.audio_enabled and pygame is not None:
            try:
                pygame.mixer.init()
                self._mixer_ready = True
            except Exception:
                self._mixer_ready = False

    def speak(self, text: str, blocking: bool = False) -> None:
        if not text:
            return
        if blocking:
            self._speak_sync(text)
        else:
            threading.Thread(target=self._speak_sync, args=(text,), daemon=True).start()

    def _speak_sync(self, text: str) -> None:
        if not self.audio_enabled or edge_tts is None or not self._mixer_ready:
            return
        with self._speak_lock:
            tmp_path = ""
            try:
                with tempfile.NamedTemporaryFile(suffix=".mp3", delete=False) as tf:
                    tmp_path = tf.name

                async def _synth():
                    comm = edge_tts.Communicate(text, self.voice)
                    await comm.save(tmp_path)

                asyncio.run(_synth())
                pygame.mixer.music.load(tmp_path)
                pygame.mixer.music.play()
                while pygame.mixer.music.get_busy():
                    time.sleep(0.08)
                pygame.mixer.music.unload()
            except Exception:
                pass
            finally:
                if tmp_path and os.path.exists(tmp_path):
                    try:
                        os.remove(tmp_path)
                    except OSError:
                        pass

    def listen_once(self, timeout_sec: int = 6) -> str | None:
        """
        Nghe 1 câu từ Microphone laptop (tiếng Việt).
        Trả về None nếu không có mic, không nghe thấy gì (im lặng), hoặc lỗi.
        """
        if sr is None:
            return None
        recognizer = sr.Recognizer()
        try:
            with sr.Microphone() as source:
                recognizer.adjust_for_ambient_noise(source, duration=0.4)
                audio = recognizer.listen(
                    source,
                    timeout=timeout_sec,
                    phrase_time_limit=max(4, timeout_sec),
                )
            text = recognizer.recognize_google(audio, language="vi-VN")
            return text.strip() or None
        except Exception:
            return None
