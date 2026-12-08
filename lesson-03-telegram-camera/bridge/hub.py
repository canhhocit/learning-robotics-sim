"""Trung tâm điều phối: gom ESP32 + webcam + nhật ký sự kiện, dùng chung cho Web và Telegram."""

from __future__ import annotations

import logging
import threading
import time
from collections import deque
from datetime import datetime
from pathlib import Path
from typing import Any, Callable

from camera import PAN_MAX, PAN_MIN, TILT_MAX, TILT_MIN, Camera
from esp32_client import ESP32Client

log = logging.getLogger(__name__)

MotionListener = Callable[[dict[str, Any]], None]


def _clamp(value: int, lo: int, hi: int) -> int:
    return max(lo, min(hi, value))


class RobotHub:
    def __init__(
        self,
        esp: ESP32Client,
        camera: Camera,
        snapshot_dir: Path,
        poll_interval: float = 0.4,
    ) -> None:
        self.esp = esp
        self.camera = camera
        self.snapshot_dir = Path(snapshot_dir)
        self.snapshot_dir.mkdir(parents=True, exist_ok=True)
        self.poll_interval = poll_interval

        self._state: dict[str, Any] = {"online": False}
        self._state_lock = threading.Lock()
        self._snap_lock = threading.Lock()
        self._events: deque[dict[str, Any]] = deque(maxlen=50)
        self._listeners: list[MotionListener] = []
        self._last_motion_seq: int | None = None
        self.tracking_on = False
        self._last_track_at = 0.0
        self._cam_motion_hits = 0
        self._last_cam_alert_at = 0.0
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    # -------------------------------------------------------------- lifecycle
    def start(self) -> None:
        self._thread = threading.Thread(target=self._poll_loop, name="esp32-poller", daemon=True)
        self._thread.start()

    def shutdown(self) -> None:
        self._stop.set()
        self.camera.stop()

    def add_motion_listener(self, callback: MotionListener) -> None:
        self._listeners.append(callback)

    # ----------------------------------------------------------------- events
    def log_event(self, kind: str, text: str) -> dict[str, Any]:
        event = {"time": datetime.now().strftime("%H:%M:%S"), "kind": kind, "text": text}
        self._events.appendleft(event)
        log.info("[%s] %s", kind, text)
        return event

    def events(self) -> list[dict[str, Any]]:
        return list(self._events)

    # ---------------------------------------------------------------- polling
    def _poll_loop(self) -> None:
        was_online: bool | None = None
        while not self._stop.is_set():
            try:
                status = self.esp.status()
                self._apply_status(status)
                if was_online is not True:
                    self.log_event("system", f"Đã kết nối ESP32 ({status.get('ip', '?')})")
                was_online = True
                self._check_motion(status)
                self._check_camera_intrusion(status)
                self._update_visual_tracking()
            except Exception as exc:  # ESP32 chưa chạy / Wokwi đang dừng
                with self._state_lock:
                    self._state = {"online": False, "error": str(exc)}
                if was_online is not False:
                    self.log_event("system", "Chưa kết nối được ESP32 – hãy bấm Play trên Wokwi")
                was_online = False
                self._last_motion_seq = None  # mô phỏng khởi động lại thì bộ đếm reset
            self._stop.wait(self.poll_interval)

    def _apply_status(self, status: Any) -> None:
        if not isinstance(status, dict):
            return
        status = {**status, "online": True}
        with self._state_lock:
            self._state = status
        self.camera.set_ptz(status.get("targetPan", 90), status.get("targetTilt", 90))

    def _check_motion(self, status: dict[str, Any]) -> None:
        seq = int(status.get("motionSeq", 0))
        if self._last_motion_seq is None or seq < self._last_motion_seq:
            self._last_motion_seq = seq
            return
        if seq == self._last_motion_seq:
            return

        self._last_motion_seq = seq
        armed = bool(status.get("armed"))
        suffix = "" if armed else " – báo động đang TẮT nên không gửi cảnh báo"
        event = self.log_event("motion", f"Phát hiện chuyển động (lần #{seq}){suffix}")
        event.update(seq=seq, armed=armed)
        if not armed:
            return
        for callback in list(self._listeners):
            try:
                callback(event)
            except Exception:
                log.exception("Motion listener lỗi")

    def _check_camera_intrusion(self, status: dict[str, Any]) -> None:
        """Tự động phát hiện chuyển động trên webcam -> khóa tuần tra, kêu còi ESP32 và gửi Telegram."""
        if not self.camera.is_on or not status.get("armed"):
            self._cam_motion_hits = 0
            return
        if self.camera.target_box is None:
            self._cam_motion_hits = 0
            return

        self._cam_motion_hits += 1
        if self._cam_motion_hits < 2:  # cần 2 lần liên tiếp để tránh nhiễu 1 frame
            return

        now = time.monotonic()
        if now - self._last_cam_alert_at < 10.0:
            return
        self._last_cam_alert_at = now
        self._call(self.esp.beep, 300)

        event = self.log_event("motion", "Camera OpenCV phát hiện người/chuyển động → báo động")
        event.update(source="Camera OpenCV", armed=True)
        for callback in list(self._listeners):
            try:
                callback(event)
            except Exception:
                log.exception("Camera motion listener lỗi")

    def _update_visual_tracking(self) -> None:
        """Bộ điều khiển P (Visual Servoing): tự xoay servo bám theo vùng chuyển động trên camera."""
        if not self.tracking_on or not self.camera.is_on:
            return
        now = time.monotonic()
        if now - self._last_track_at < 0.28:
            return
        err = self.camera.target_error
        if err is None:
            return
        ex, ey = err
        deadzone = 0.08
        kp = 28.0
        dpan = int(round(kp * ex)) if abs(ex) > deadzone else 0
        dtilt = int(round(-kp * ey)) if abs(ey) > deadzone else 0
        if dpan == 0 and dtilt == 0:
            return
        dpan = max(-18, min(18, dpan))
        dtilt = max(-18, min(18, dtilt))
        self._last_track_at = now
        self.move(dpan=dpan, dtilt=dtilt)

    # ---------------------------------------------------------------- queries
    def status(self) -> dict[str, Any]:
        with self._state_lock:
            status = dict(self._state)
        status["camOnPc"] = self.camera.is_on
        status["cameraSource"] = self.camera.source
        status["tracking"] = self.tracking_on
        status["targetError"] = self.camera.target_error
        return status

    # ---------------------------------------------------------------- actions
    def _call(self, fn: Callable[..., Any], *args: Any, **kwargs: Any) -> tuple[bool, Any]:
        try:
            result = fn(*args, **kwargs)
        except Exception as exc:
            return False, f"Không gọi được ESP32: {exc}"
        self._apply_status(result)
        return True, result

    def move(
        self,
        pan: int | None = None,
        tilt: int | None = None,
        dpan: int | None = None,
        dtilt: int | None = None,
    ) -> tuple[bool, Any]:
        if pan is not None:
            pan = _clamp(int(pan), PAN_MIN, PAN_MAX)
        if tilt is not None:
            tilt = _clamp(int(tilt), TILT_MIN, TILT_MAX)
        return self._call(self.esp.move, pan=pan, tilt=tilt, dpan=dpan, dtilt=dtilt)

    def center(self) -> tuple[bool, Any]:
        return self._call(self.esp.center)

    def set_camera(self, on: bool) -> tuple[bool, Any]:
        if on:
            self.camera.start()
        else:
            self.camera.stop()
        self.log_event("camera", "Bật camera" if on else "Tắt camera")
        # Đèn REC trên ESP32 chỉ để hiển thị, lỗi cũng không ảnh hưởng webcam
        self._call(self.esp.set_cam, on)
        return True, self.status()

    def set_armed(self, on: bool) -> tuple[bool, Any]:
        ok, result = self._call(self.esp.set_armed, on)
        if ok:
            self.log_event("alarm", "Bật báo động" if on else "Tắt báo động")
        return ok, result

    def set_patrol(self, on: bool) -> tuple[bool, Any]:
        if on:
            self.tracking_on = False
        ok, result = self._call(self.esp.set_patrol, on)
        if ok:
            self.log_event("system", "Bật tuần tra tự động" if on else "Tắt tuần tra")
        return ok, result

    def set_tracking(self, on: bool) -> tuple[bool, Any]:
        if on and not self.camera.is_on:
            self.set_camera(True)
        if on:
            self._call(self.esp.set_patrol, False)
        self.tracking_on = on
        self.log_event("system", "Bật tự bám mục tiêu (OpenCV)" if on else "Tắt tự bám mục tiêu")
        return True, self.status()

    def snapshot(self, reason: str = "manual") -> bytes:
        """Chụp 1 ảnh. Nếu camera đang tắt thì bật tạm, chụp xong tắt lại."""
        with self._snap_lock:
            temporary = not self.camera.is_on
            if temporary:
                self.camera.start()
                self.camera.wait_first_frame(3.0)
                time.sleep(0.6)  # chờ webcam tự cân bằng sáng
            try:
                data = self.camera.jpeg(quality=90)
            finally:
                if temporary:
                    self.camera.stop()

        path = self.snapshot_dir / f"{datetime.now():%Y%m%d_%H%M%S}_{reason}.jpg"
        path.write_bytes(data)
        self.log_event("photo", f"Chụp ảnh ({reason}) → {path.name}")
        return data
