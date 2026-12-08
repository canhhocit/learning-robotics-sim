import os
import threading
import time
from datetime import datetime
from typing import Callable

from camera import CameraManager
from esp32_client import ESP32Client
from map_nav import (
    GRID_HEIGHT,
    GRID_WIDTH,
    HOUSE_GRID,
    ROOM_WAYPOINTS,
    compute_drive_cmd,
    find_astar_path,
)
from voice import VoiceAssistant, format_and_parse_utterance


class RoverHub:
    """Trung tâm điều phối giữa ESP32 Wokwi, Bản đồ A*, Camera, Giọng nói và Telegram."""

    def __init__(
        self,
        esp: ESP32Client,
        cam: CameraManager,
        voice: VoiceAssistant,
        snapshots_dir: str,
        proactive_night_ask: bool = True,
        proactive_day_ask: bool = False,
        proactive_cooldown_sec: int = 45,
        listen_timeout_sec: int = 6,
    ):
        self.esp = esp
        self.cam = cam
        self.voice = voice
        self.snapshots_dir = os.path.abspath(snapshots_dir)
        os.makedirs(self.snapshots_dir, exist_ok=True)

        self.proactive_night_ask = proactive_night_ask
        self.proactive_day_ask = proactive_day_ask
        self.proactive_cooldown_sec = proactive_cooldown_sec
        self.listen_timeout_sec = listen_timeout_sec

        self._lock = threading.Lock()
        self._stop_event = threading.Event()

        # Trạng thái ESP32 mới nhất
        self.esp_online = False
        self.esp_state: dict = {
            "ip": "—",
            "driveCmd": "STOP",
            "obstacle": False,
            "distanceCm": 120,
            "pir": False,
            "pirSeq": 0,
            "ldrRaw": 1000,
            "isNight": False,
            "lightOn": False,
            "face": "idle",
            "statusText": "SAN SANG",
            "btnInspectSeq": 0,
            "btnEscortSeq": 0,
        }
        self._last_pir_seq = None
        self._last_inspect_seq = None
        self._last_escort_seq = None
        self._last_proactive_ts = 0.0
        self._proactive_busy = False

        # Trạng thái điều hướng A* trên bản đồ nhà
        dock = ROOM_WAYPOINTS["dock"]
        self.pos: tuple[int, int] = (dock.x, dock.y)
        self.heading: str = "E"
        self.mode: str = "IDLE"  # IDLE | INSPECT | ESCORT | MANUAL
        self.target_room: str | None = None
        self.mission_queue: list[tuple[str, str]] = []  # [(mode, room_key), ...]
        self.current_path: list[tuple[int, int]] = []
        self.dynamic_blocked: set[tuple[int, int]] = set()
        self.trail: list[tuple[int, int]] = [self.pos]
        self._last_step_ts = 0.0
        self._last_obstacle_warn_ts = 0.0

        # Trạng thái giọng nói & nhật ký
        self.last_robot_speech = "Xin chào, robot đã sẵn sàng hỗ trợ gia đình."
        self.last_user_speech = ""
        self.last_formatted_intent = ""
        self.last_photo_name = ""
        self.events: list[dict] = []

        # Callback gửi thông báo lên Telegram
        self._tg_notifier: Callable[[str, bytes | None], None] | None = None

    def set_telegram_notifier(self, fn: Callable[[str, bytes | None], None]) -> None:
        self._tg_notifier = fn

    def _log_event(self, kind: str, message: str) -> None:
        entry = {
            "time": datetime.now().strftime("%H:%M:%S"),
            "kind": kind,
            "message": message,
        }
        with self._lock:
            self.events.insert(0, entry)
            self.events = self.events[:30]

    def _notify_telegram(self, text: str, photo: bytes | None = None) -> None:
        if self._tg_notifier is not None:
            threading.Thread(
                target=self._tg_notifier,
                args=(text, photo),
                daemon=True,
            ).start()

    def _say(self, text: str, face: str | None = None, oled_text: str | None = None, blocking: bool = False) -> None:
        with self._lock:
            self.last_robot_speech = text
        if face or oled_text:
            self._async_esp(lambda: self.esp.set_oled(face or "happy", oled_text or "DANG NOI..."))
        self.voice.speak(text, blocking=blocking)

    def _safe_esp(self, fn: Callable[[], dict]) -> dict | None:
        if not self.esp_online:
            return None
        try:
            return fn()
        except Exception:
            return None

    def _async_esp(self, fn: Callable[[], dict]) -> None:
        if not self.esp_online:
            return
        threading.Thread(target=self._safe_esp, args=(fn,), daemon=True).start()

    def set_light_manual(self, on: bool) -> None:
        with self._lock:
            self.esp_state["lightOn"] = on
        self._async_esp(lambda: self.esp.set_light(on))
        self._log_event("light", f"{'Bật' if on else 'Tắt'} đèn soi sàn")

    def trigger_proactive_manual(self, is_night: bool = True) -> bool:
        with self._lock:
            if self._proactive_busy:
                return False
            self._last_proactive_ts = time.time()
            self._proactive_busy = True
        threading.Thread(
            target=self._run_proactive_dialogue,
            args=(is_night,),
            daemon=True,
        ).start()
        return True

    def start(self) -> None:
        threading.Thread(target=self._poll_loop, daemon=True).start()
        threading.Thread(target=self._nav_loop, daemon=True).start()

    def stop(self) -> None:
        self._stop_event.set()
        self._safe_esp(lambda: self.esp.drive("STOP"))

    # ===================== VÒNG LẶP POLL ESP32 =====================
    def _poll_loop(self) -> None:
        while not self._stop_event.is_set():
            try:
                st = self.esp.status()
                with self._lock:
                    self.esp_online = True
                    self.esp_state = st

                # Khởi tạo bộ đếm lần đầu kết nối
                if self._last_pir_seq is None:
                    self._last_pir_seq = st.get("pirSeq", 0)
                    self._last_inspect_seq = st.get("btnInspectSeq", 0)
                    self._last_escort_seq = st.get("btnEscortSeq", 0)
                else:
                    # 1. Nút bấm Kiểm tra nhà (GPIO 32)
                    cur_ins = st.get("btnInspectSeq", 0)
                    if cur_ins > self._last_inspect_seq:
                        self._last_inspect_seq = cur_ins
                        self._log_event("button", "Bấm nút Kiểm tra nhà trên robot")
                        self.start_inspect_all(source="Nút bấm trên robot")

                    # 2. Nút bấm Dẫn đường đêm (GPIO 19)
                    cur_esc = st.get("btnEscortSeq", 0)
                    if cur_esc > self._last_escort_seq:
                        self._last_escort_seq = cur_esc
                        self._log_event("button", "Bấm nút Dẫn đường đêm trên robot")
                        self.navigate_to("kitchen", mode="ESCORT", source="Nút bấm trên robot")

                    # 3. Cảm biến PIR phát hiện có người dậy / đi ngang qua
                    cur_pir = st.get("pirSeq", 0)
                    if cur_pir > self._last_pir_seq:
                        self._last_pir_seq = cur_pir
                        self._handle_pir_trigger(bool(st.get("isNight", False)))

            except Exception:
                with self._lock:
                    self.esp_online = False

            time.sleep(0.35)

    def _handle_pir_trigger(self, is_night: bool) -> None:
        now = time.time()
        with self._lock:
            if self.mode != "IDLE" or self._proactive_busy:
                return
            if now - self._last_proactive_ts < self.proactive_cooldown_sec:
                return
            if is_night and not self.proactive_night_ask:
                return
            if not is_night and not self.proactive_day_ask:
                return
            self._last_proactive_ts = now
            self._proactive_busy = True

        threading.Thread(
            target=self._run_proactive_dialogue,
            args=(is_night,),
            daemon=True,
        ).start()

    def _run_proactive_dialogue(self, is_night: bool) -> None:
        try:
            if is_night:
                self._safe_esp(lambda: self.esp.set_light(True))
                self._safe_esp(lambda: self.esp.beep(90, 1400))
                prompt = "Chào bác, trời tối rồi bác có cần con soi đường hay kiểm tra nhà không ạ?"
                self._log_event("proactive", "Ban đêm thấy người dậy (PIR+LDR) -> Chủ động hỏi nhẹ")
            else:
                self._safe_esp(lambda: self.esp.beep(70, 1600))
                prompt = "Cần giúp gì không ạ?"
                self._log_event("proactive", "Phát hiện người đi ngang (PIR) -> Chủ động hỏi")

            self._say(prompt, face="listening", oled_text="DANG LANG NGHE...", blocking=True)

            # Mở mic nghe trong timeout_sec
            heard = self.voice.listen_once(timeout_sec=self.listen_timeout_sec)
            if not heard:
                self._log_event("proactive", "Không có ai trả lời -> Tự động im lặng không làm phiền")
                with self._lock:
                    self.last_user_speech = "(Im lặng — không trả lời)"
                    self.last_formatted_intent = "Giữ yên tĩnh, không làm phiền."
                self._safe_esp(lambda: self.esp.set_oled("idle", "IM LANG NGHI"))
                return

            self.process_user_utterance(heard, source="Microphone")
        finally:
            with self._lock:
                self._proactive_busy = False

    # ===================== PHÂN TÍCH & FORMAT CÂU TRẢ LỜI =====================
    def process_user_utterance(self, raw_text: str, source: str = "Voice") -> dict:
        intent = format_and_parse_utterance(raw_text)
        with self._lock:
            self.last_user_speech = raw_text
            self.last_formatted_intent = intent.formatted_text

        self._log_event("voice", f"[{source}] \"{raw_text}\" -> {intent.formatted_text}")
        self._say(intent.reply_speech, face="happy", oled_text="DA HIEU LENH")

        if intent.action == "stop":
            self.stop_robot()
        elif intent.action == "message":
            self._notify_telegram(f"🗣️ {intent.formatted_text}")
        elif intent.action == "inspect":
            if intent.room:
                self.navigate_to(intent.room, mode="INSPECT", source=source)
            else:
                self.start_inspect_all(source=source)
        elif intent.action == "escort":
            self.navigate_to(intent.room or "kitchen", mode="ESCORT", source=source)
        elif intent.action == "note":
            self._notify_telegram(f"📝 {intent.formatted_text}")

        return {
            "raw": raw_text,
            "action": intent.action,
            "room": intent.room,
            "formatted": intent.formatted_text,
            "reply": intent.reply_speech,
        }

    # ===================== ĐIỀU HƯỚNG A* TRÊN BẢN ĐỒ =====================
    def navigate_to(self, room_key: str, mode: str = "ESCORT", source: str = "Web") -> bool:
        if room_key not in ROOM_WAYPOINTS:
            return False
        wp = ROOM_WAYPOINTS[room_key]
        with self._lock:
            path = find_astar_path(self.pos, (wp.x, wp.y), self.dynamic_blocked)
            if not path:
                return False
            self.mode = mode
            self.target_room = room_key
            self.mission_queue = []
            self.current_path = path[1:]  # bỏ ô đang đứng

        if mode == "ESCORT":
            self._async_esp(lambda: self.esp.set_light(True))
            self._async_esp(lambda: self.esp.set_oled("escort", f"DAN TOI {wp.key.upper()}"))
            self._say(f"Bắt đầu soi đèn dẫn đường tới {wp.label}.")
        else:
            self._async_esp(lambda: self.esp.set_oled("happy", f"KIEM TRA {wp.key.upper()}"))

        self._log_event("nav", f"[{source}] {mode} -> {wp.label} ({len(path)-1} bước)")
        return True

    def start_inspect_all(self, source: str = "Web") -> None:
        route = ["front_door", "kitchen", "balcony", "dock"]
        with self._lock:
            self.mission_queue = [("INSPECT", r) for r in route]
            self.mode = "INSPECT"
            self.current_path = []
            self.target_room = None
        self._say("Bắt đầu tuần tra kiểm tra cửa chính, nhà bếp và ban công.")
        self._log_event("inspect", f"[{source}] Khởi động tuần tra toàn nhà")
        self._advance_mission_queue()

    def _advance_mission_queue(self) -> None:
        with self._lock:
            if not self.mission_queue:
                self.mode = "IDLE"
                self.target_room = None
                self.current_path = []
                self._async_esp(lambda: self.esp.drive("STOP"))
                self._async_esp(lambda: self.esp.set_oled("idle", "HOAN THANH"))
                return
            next_mode, next_room = self.mission_queue.pop(0)
            wp = ROOM_WAYPOINTS[next_room]
            path = find_astar_path(self.pos, (wp.x, wp.y), self.dynamic_blocked)
            self.mode = next_mode
            self.target_room = next_room
            self.current_path = path[1:] if path else []

        self._async_esp(lambda: self.esp.set_oled("happy", f"DI TOI {wp.key.upper()}"))

    def stop_robot(self) -> None:
        with self._lock:
            self.mode = "IDLE"
            self.target_room = None
            self.mission_queue = []
            self.current_path = []
        self._async_esp(lambda: self.esp.drive("STOP"))
        self._async_esp(lambda: self.esp.set_oled("idle", "DA DUNG"))
        self._log_event("nav", "Dừng robot khẩn cấp")

    def set_rover_pos(self, x: int, y: int) -> bool:
        if not (0 <= x < GRID_WIDTH and 0 <= y < GRID_HEIGHT):
            return False
        if HOUSE_GRID[y][x] == 1 or (x, y) in self.dynamic_blocked:
            return False
        with self._lock:
            self.pos = (x, y)
            self.trail.append(self.pos)
            if len(self.trail) > 120:
                self.trail = self.trail[-120:]
            if self.mode in ("INSPECT", "ESCORT") and self.target_room:
                wp = ROOM_WAYPOINTS[self.target_room]
                path = find_astar_path(self.pos, (wp.x, wp.y), self.dynamic_blocked)
                self.current_path = path[1:] if path else []
        self._log_event("nav", f"Đặt lại vị trí Rover tại ({x}, {y})")
        return True

    def toggle_obstacle_cell(self, x: int, y: int) -> bool:
        if not (0 <= x < GRID_WIDTH and 0 <= y < GRID_HEIGHT):
            return False
        if HOUSE_GRID[y][x] == 1:
            return False
        with self._lock:
            cell = (x, y)
            if cell == self.pos:
                return False
            if cell in self.dynamic_blocked:
                self.dynamic_blocked.remove(cell)
                added = False
            else:
                self.dynamic_blocked.add(cell)
                added = True
            if self.mode in ("INSPECT", "ESCORT") and self.target_room:
                wp = ROOM_WAYPOINTS[self.target_room]
                path = find_astar_path(self.pos, (wp.x, wp.y), self.dynamic_blocked)
                self.current_path = path[1:] if path else []
        self._log_event("obstacle", f"{'Thả' if added else 'Gỡ'} vật cản ảo tại ({x}, {y})")
        return True

    def clear_trail(self) -> None:
        with self._lock:
            self.trail = [self.pos]
        self._log_event("nav", "Đã xóa vệt hành trình trên bản đồ")

    def manual_drive(self, cmd: str) -> tuple[bool, str]:
        cmd = cmd.upper()
        if cmd not in ("FWD", "REV", "LEFT", "RIGHT", "STOP"):
            return False, "Lệnh lái không hợp lệ"

        self._async_esp(lambda: self.esp.drive(cmd))

        if cmd == "STOP":
            self.stop_robot()
            return True, "Đã dừng Rover"

        order = ["N", "E", "S", "W"]
        deltas = {"N": (0, -1), "E": (1, 0), "S": (0, 1), "W": (-1, 0)}

        with self._lock:
            self.mode = "MANUAL"
            self.target_room = None
            self.mission_queue = []
            self.current_path = []

            if cmd == "LEFT":
                self.heading = order[(order.index(self.heading) - 1) % 4]
                return True, f"Xoay trái -> hướng {self.heading}"
            if cmd == "RIGHT":
                self.heading = order[(order.index(self.heading) + 1) % 4]
                return True, f"Xoay phải -> hướng {self.heading}"

            if cmd == "FWD" and bool(self.esp_state.get("obstacle", False)):
                return False, "Phía trước có vật cản HC-SR04, không thể tiến!"

            dx, dy = deltas[self.heading]
            if cmd == "REV":
                dx, dy = -dx, -dy
            nx, ny = self.pos[0] + dx, self.pos[1] + dy
            if not (0 <= nx < GRID_WIDTH and 0 <= ny < GRID_HEIGHT):
                return False, "Chạm tường biên bản đồ!"
            if HOUSE_GRID[ny][nx] == 1 or (nx, ny) in self.dynamic_blocked:
                return False, "Phía trước là tường hoặc vật cản!"

            self.pos = (nx, ny)
            self.trail.append(self.pos)
            if len(self.trail) > 120:
                self.trail = self.trail[-120:]
            return True, f"Di chuyển tới ({nx}, {ny}) | Hướng {self.heading}"

    def clear_obstacles(self) -> None:
        with self._lock:
            self.dynamic_blocked.clear()
            if self.mode in ("INSPECT", "ESCORT") and self.target_room:
                wp = ROOM_WAYPOINTS[self.target_room]
                path = find_astar_path(self.pos, (wp.x, wp.y))
                self.current_path = path[1:] if path else []
        self._log_event("obstacle", "Đã xóa toàn bộ vật cản ảo")

    def _nav_loop(self) -> None:
        while not self._stop_event.is_set():
            now = time.time()
            with self._lock:
                mode = self.mode
                path = list(self.current_path)
                pos = self.pos
                heading = self.heading
                target_room = self.target_room
                obstacle = bool(self.esp_state.get("obstacle", False))

            if mode in ("INSPECT", "ESCORT") and path:
                if obstacle:
                    self._safe_esp(lambda: self.esp.drive("STOP"))
                    rerouted = False
                    if target_room and len(path) > 1:
                        wp = ROOM_WAYPOINTS[target_room]
                        nxt_cell = path[0]
                        if nxt_cell != (wp.x, wp.y):
                            with self._lock:
                                self.dynamic_blocked.add(nxt_cell)
                                alt = find_astar_path(pos, (wp.x, wp.y), self.dynamic_blocked)
                                if alt:
                                    self.current_path = alt[1:]
                                    rerouted = True
                                else:
                                    self.dynamic_blocked.discard(nxt_cell)
                    if rerouted:
                        self._log_event("obstacle", "HC-SR04 gặp vật cản -> A* tự tính đường vòng mới!")
                        self._say("Phía trước có vật cản, con tự tìm đường vòng nhé ạ!", face="happy", oled_text="TIM DUONG VONG")
                        time.sleep(0.5)
                        continue
                    if now - self._last_obstacle_warn_ts > 5.0:
                        self._last_obstacle_warn_ts = now
                        self._log_event("obstacle", "HC-SR04 phát hiện vật cản dưới sàn — tạm dừng!")
                        self._say("Cẩn thận phía trước có vật cản dưới sàn ạ!", face="alert", oled_text="CO VAT CAN!")
                    time.sleep(0.4)
                    continue

                if now - self._last_step_ts >= 0.28:
                    self._last_step_ts = now
                    nxt = path[0]
                    cmd, new_heading = compute_drive_cmd(pos, heading, nxt)
                    self._async_esp(lambda c=cmd: self.esp.drive(c))

                    with self._lock:
                        self.heading = new_heading
                        if cmd == "FWD":
                            self.pos = nxt
                            self.trail.append(self.pos)
                            if len(self.trail) > 120:
                                self.trail = self.trail[-120:]
                            if self.current_path:
                                self.current_path.pop(0)
                    # Khi đã tới đích
                    with self._lock:
                        arrived = len(self.current_path) == 0
                    if arrived and target_room:
                        self._on_arrived(mode, target_room)

            time.sleep(0.15)

    def _on_arrived(self, mode: str, room_key: str) -> None:
        self._safe_esp(lambda: self.esp.drive("STOP"))
        wp = ROOM_WAYPOINTS[room_key]
        self._log_event("arrived", f"Đã tới {wp.label}")

        if mode == "INSPECT":
            if room_key == "dock":
                self._say("Đã hoàn thành kiểm tra toàn bộ ngôi nhà và quay về trạm.")
                self._notify_telegram("✅ Robot đã kiểm tra xong các điểm trong nhà và quay về trạm.")
            else:
                photo = self.cam.capture_temp_snapshot(label=wp.label)
                if photo:
                    fname = f"{datetime.now().strftime('%Y%m%d_%H%M%S')}_{room_key}.jpg"
                    with open(os.path.join(self.snapshots_dir, fname), "wb") as f:
                        f.write(photo)
                self._notify_telegram(f"🔍 Kiểm tra tại *{wp.label}*: đã chụp ảnh hiện trường.", photo=photo)
                time.sleep(0.8)

            with self._lock:
                has_more = len(self.mission_queue) > 0
            if has_more:
                self._advance_mission_queue()
            else:
                with self._lock:
                    self.mode = "IDLE"
                    self.target_room = None
                self._safe_esp(lambda: self.esp.set_oled("happy", "XONG KIEM TRA"))
        else:
            # ESCORT
            self._say(f"Đã tới {wp.label} rồi ạ.", face="happy", oled_text="DA TOI NOI")
            with self._lock:
                self.mode = "IDLE"
                self.target_room = None

    # ===================== HÀM TIỆN ÍCH CHO WEB/TELEGRAM =====================
    def say_from_family(self, text: str, sender: str = "Telegram") -> None:
        self._log_event("family", f"[{sender}] Phát ra loa: \"{text}\"")
        self._say(f"Tin nhắn từ người nhà: {text}", face="happy", oled_text="TIN NHAN MOI")

    def take_photo(self, source: str = "Web") -> bytes:
        photo = self.cam.capture_temp_snapshot(label=f"Chup tu {source}")
        if photo:
            fname = f"{datetime.now().strftime('%Y%m%d_%H%M%S')}_{source.lower()}.jpg"
            with open(os.path.join(self.snapshots_dir, fname), "wb") as f:
                f.write(photo)
            with self._lock:
                self.last_photo_name = fname
            self._log_event("photo", f"Đã chụp ảnh từ {source}: {fname}")
        return photo

    def get_snapshot_state(self) -> dict:
        with self._lock:
            return {
                "espOnline": self.esp_online,
                "esp": self.esp_state,
                "pos": list(self.pos),
                "heading": self.heading,
                "mode": self.mode,
                "targetRoom": self.target_room,
                "path": [list(p) for p in self.current_path],
                "trail": [list(p) for p in self.trail],
                "blocked": [list(p) for p in self.dynamic_blocked],
                "grid": HOUSE_GRID,
                "rooms": {
                    k: {"key": v.key, "label": v.label, "x": v.x, "y": v.y}
                    for k, v in ROOM_WAYPOINTS.items()
                },
                "camActive": self.cam.is_active(),
                "lastRobotSpeech": self.last_robot_speech,
                "lastUserSpeech": self.last_user_speech,
                "lastFormattedIntent": self.last_formatted_intent,
                "lastPhotoUrl": f"/snapshots/{self.last_photo_name}" if self.last_photo_name else "",
                "events": self.events,
            }
