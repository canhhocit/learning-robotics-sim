"""Quản lý webcam laptop (OpenCV) + hiệu ứng pan/tilt số để mô phỏng giá camera xoay.

- Có webcam: đọc khung hình thật.
- Không có webcam (hoặc đang bị app khác chiếm): tự chuyển sang khung hình mô phỏng.
- DIGITAL_PTZ: cắt một vùng ảnh và dịch theo góc pan/tilt của servo trên Wokwi,
  nên khi servo xoay, hình cũng "xoay" theo dù webcam đứng yên.
"""

from __future__ import annotations

import os
import threading
import time
from datetime import datetime

import cv2
import numpy as np

PAN_MIN, PAN_MAX = 0, 180
TILT_MIN, TILT_MAX = 20, 160


def _clamp(value: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, value))


class Camera:
    def __init__(
        self,
        index: int | str = 0,
        width: int = 640,
        height: int = 480,
        digital_ptz: bool = True,
        zoom: float = 0.6,
        mirror: bool = True,
    ) -> None:
        self.index = index
        self.width = width
        self.height = height
        self.digital_ptz = digital_ptz
        self.zoom = zoom
        self.mirror = mirror

        self._lock = threading.Lock()
        self._cap: cv2.VideoCapture | None = None
        self._raw: np.ndarray | None = None
        self._running = False
        self._thread: threading.Thread | None = None
        self._frame_ready = threading.Event()

        self.source = "off"  # off | webcam | simulated
        self.cv_overlay = True
        self._prev_gray: np.ndarray | None = None
        self.target_box: tuple[int, int, int, int] | None = None
        self.target_error: tuple[float, float] | None = None
        self._target_pan = 90.0
        self._target_tilt = 90.0
        self._view_pan = 90.0
        self._view_tilt = 90.0
        self._offline_cache: np.ndarray | None = None

    # ------------------------------------------------------------------ state
    @property
    def is_on(self) -> bool:
        return self._running

    def set_ptz(self, pan: float, tilt: float) -> None:
        self._target_pan = float(_clamp(pan, PAN_MIN, PAN_MAX))
        self._target_tilt = float(_clamp(tilt, TILT_MIN, TILT_MAX))

    # -------------------------------------------------------------- lifecycle
    def start(self) -> None:
        with self._lock:
            if self._running:
                return
            self._cap = self._open_capture()
            if self._cap is None:
                self.source = "simulated"
            elif isinstance(self.index, str):
                self.source = "ipcam"
            else:
                self.source = "webcam"
            self._raw = None
            self._prev_gray = None
            self.target_box = None
            self.target_error = None
            self._frame_ready.clear()
            self._running = True
            self._thread = threading.Thread(target=self._loop, name="camera", daemon=True)
            self._thread.start()

    def stop(self) -> None:
        with self._lock:
            if not self._running:
                return
            self._running = False
            thread, self._thread = self._thread, None
        if thread is not None:
            thread.join(timeout=2)
        with self._lock:
            if self._cap is not None:
                self._cap.release()
                self._cap = None
            self._raw = None
            self._prev_gray = None
            self.target_box = None
            self.target_error = None
            self.source = "off"

    def wait_first_frame(self, timeout: float = 3.0) -> bool:
        return self._frame_ready.wait(timeout)

    def _open_capture(self) -> cv2.VideoCapture | None:
        if isinstance(self.index, str):
            cap = cv2.VideoCapture(self.index)
            if not cap.isOpened():
                cap.release()
                return None
            cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
            for _ in range(20):
                ok, _ = cap.read()
                if ok:
                    return cap
                time.sleep(0.08)
            cap.release()
            return None

        backends = [cv2.CAP_DSHOW, cv2.CAP_MSMF] if os.name == "nt" else [cv2.CAP_ANY]
        for backend in backends:
            cap = cv2.VideoCapture(self.index, backend)
            if not cap.isOpened():
                cap.release()
                continue
            cap.set(cv2.CAP_PROP_FRAME_WIDTH, self.width)
            cap.set(cv2.CAP_PROP_FRAME_HEIGHT, self.height)
            # Webcam laptop trên Windows thường cần vài trăm ms để trả về frame đầu tiên
            for _ in range(12):
                ok, _ = cap.read()
                if ok:
                    return cap
                time.sleep(0.08)
            cap.release()
        return None

    def _loop(self) -> None:
        failures = 0
        while self._running:
            cap = self._cap
            if cap is not None:
                ok, frame = cap.read()
                if not ok:
                    failures += 1
                    if failures > 30:  # webcam bị rút / bị chiếm -> chuyển sang mô phỏng
                        self._cap = None
                        cap.release()
                        self.source = "simulated"
                    time.sleep(0.05)
                    continue
                failures = 0
                if frame.shape[1] != self.width or frame.shape[0] != self.height:
                    frame = cv2.resize(frame, (self.width, self.height), interpolation=cv2.INTER_AREA)
                if self.mirror and not isinstance(self.index, str):
                    frame = cv2.flip(frame, 1)
            else:
                frame = self._simulated_frame()
                time.sleep(1 / 20)
            self._raw = frame
            if self.cv_overlay:
                self._detect_motion(frame)
            self._frame_ready.set()

    def _detect_motion(self, frame: np.ndarray) -> None:
        """OpenCV Frame Differencing: tìm vùng chuyển động lớn nhất và độ lệch tâm (-1..+1)."""
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        gray = cv2.GaussianBlur(gray, (15, 15), 0)
        if self._prev_gray is None or self._prev_gray.shape != gray.shape:
            self._prev_gray = gray
            self.target_box = None
            self.target_error = None
            return

        delta = cv2.absdiff(self._prev_gray, gray)
        # Cập nhật nền chậm (6%/frame) để khung nhận diện giữ ổn định khi người di chuyển chậm
        self._prev_gray = cv2.addWeighted(self._prev_gray, 0.94, gray, 0.06, 0)
        _, thresh = cv2.threshold(delta, 18, 255, cv2.THRESH_BINARY)
        thresh = cv2.dilate(thresh, None, iterations=2)
        contours, _ = cv2.findContours(thresh, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

        best = None
        best_area = 800.0
        for c in contours:
            area = cv2.contourArea(c)
            if area > best_area:
                best_area = area
                best = cv2.boundingRect(c)

        if best is None:
            self.target_box = None
            self.target_error = None
            return

        x, y, bw, bh = best
        h, w = frame.shape[:2]
        cx = x + bw / 2.0
        cy = y + bh / 2.0
        self.target_box = best
        if self.digital_ptz:
            # Tính độ lệch so với tâm vùng nhìn hiện tại (closed-loop feedback)
            px = (_clamp(self._view_pan, PAN_MIN, PAN_MAX) - PAN_MIN) / (PAN_MAX - PAN_MIN)
            ty = (_clamp(self._view_tilt, TILT_MIN, TILT_MAX) - TILT_MIN) / (TILT_MAX - TILT_MIN)
            cw, ch = w * self.zoom, h * self.zoom
            vx = (w - cw) * px + cw / 2.0
            vy = (h - ch) * (1 - ty) + ch / 2.0
            self.target_error = ((cx - vx) / (cw / 2.0), (cy - vy) / (ch / 2.0))
        else:
            self.target_error = ((cx - w / 2.0) / (w / 2.0), (cy - h / 2.0) / (h / 2.0))

    # ----------------------------------------------------------------- frames
    def get_frame(self) -> np.ndarray:
        raw = self._raw
        if not self._running or raw is None:
            return self._offline_frame()
        frame = self._apply_ptz(raw) if self.digital_ptz else raw.copy()
        self._overlay(frame)
        return frame

    def jpeg(self, quality: int = 80) -> bytes:
        ok, buf = cv2.imencode(".jpg", self.get_frame(), [cv2.IMWRITE_JPEG_QUALITY, quality])
        if not ok:
            raise RuntimeError("Không mã hóa được ảnh JPEG")
        return buf.tobytes()

    def _apply_ptz(self, raw: np.ndarray) -> np.ndarray:
        # Làm mượt chuyển động khung nhìn
        self._view_pan += (self._target_pan - self._view_pan) * 0.3
        self._view_tilt += (self._target_tilt - self._view_tilt) * 0.3

        h, w = raw.shape[:2]
        cw, ch = int(w * self.zoom), int(h * self.zoom)
        px = (_clamp(self._view_pan, PAN_MIN, PAN_MAX) - PAN_MIN) / (PAN_MAX - PAN_MIN)
        ty = (_clamp(self._view_tilt, TILT_MIN, TILT_MAX) - TILT_MIN) / (TILT_MAX - TILT_MIN)
        x = int((w - cw) * px)
        y = int((h - ch) * (1 - ty))  # tilt cao = nhìn lên = vùng phía trên ảnh
        crop = raw[y : y + ch, x : x + cw]
        return cv2.resize(crop, (w, h), interpolation=cv2.INTER_LINEAR)

    def _overlay(self, frame: np.ndarray) -> None:
        h, w = frame.shape[:2]
        font = cv2.FONT_HERSHEY_SIMPLEX
        cv2.rectangle(frame, (0, 0), (w, 28), (0, 0, 0), -1)
        cv2.putText(frame, datetime.now().strftime("%Y-%m-%d %H:%M:%S"), (8, 19), font, 0.55,
                    (255, 255, 255), 1, cv2.LINE_AA)

        label = f"PAN {int(round(self._target_pan))}  TILT {int(round(self._target_tilt))}"
        (tw, _), _ = cv2.getTextSize(label, font, 0.55, 1)
        cv2.putText(frame, label, (w - tw - 10, 19), font, 0.55, (56, 189, 248), 1, cv2.LINE_AA)

        if int(time.time() * 2) % 2 == 0:
            cv2.circle(frame, (w - 22, 46), 7, (0, 0, 255), -1)
            cv2.putText(frame, "REC", (w - 62, 51), font, 0.45, (0, 0, 255), 1, cv2.LINE_AA)

        if self.source == "simulated":
            cv2.putText(frame, "SIMULATED FEED (khong tim thay webcam)", (8, h - 12), font, 0.5,
                        (0, 200, 255), 1, cv2.LINE_AA)

        # Vẽ khung nhận diện chuyển động & tâm lệch (Visual Servoing)
        if self.cv_overlay and not self.digital_ptz:
            box = self.target_box
        else:
            box = self.target_box
        if self.cv_overlay and box is not None:
            bx, by, bw, bh = box
            if self.digital_ptz:
                # Quy đổi tọa độ từ raw sang vùng crop hiện tại
                px = (_clamp(self._view_pan, PAN_MIN, PAN_MAX) - PAN_MIN) / (PAN_MAX - PAN_MIN)
                ty = (_clamp(self._view_tilt, TILT_MIN, TILT_MAX) - TILT_MIN) / (TILT_MAX - TILT_MIN)
                ox = (w - w * self.zoom) * px
                oy = (h - h * self.zoom) * (1 - ty)
                bx = int((bx - ox) / self.zoom)
                by = int((by - oy) / self.zoom)
                bw = int(bw / self.zoom)
                bh = int(bh / self.zoom)
            cv2.rectangle(frame, (bx, by), (bx + bw, by + bh), (34, 197, 94), 2)
            tcx, tcy = bx + bw // 2, by + bh // 2
            cv2.circle(frame, (tcx, tcy), 5, (34, 197, 94), -1)
            cv2.line(frame, (w // 2, h // 2), (tcx, tcy), (56, 189, 248), 1)
            cv2.putText(frame, "MOTION TARGET", (bx, max(40, by - 6)), font, 0.45, (34, 197, 94), 1, cv2.LINE_AA)
        cv2.drawMarker(frame, (w // 2, h // 2), (148, 163, 184), cv2.MARKER_CROSS, 14, 1)

    def _simulated_frame(self) -> np.ndarray:
        w, h = self.width, self.height
        t = time.time()
        frame = np.zeros((h, w, 3), np.uint8)
        frame[:, :, 0] = np.linspace(60, 200, w, dtype=np.uint8)[None, :]
        frame[:, :, 1] = np.linspace(20, 90, h, dtype=np.uint8)[:, None]
        for gx in range(0, w, 40):
            cv2.line(frame, (gx, 0), (gx, h), (90, 90, 90), 1)
        for gy in range(0, h, 40):
            cv2.line(frame, (0, gy), (w, gy), (90, 90, 90), 1)
        cx = int(w / 2 + (w / 3) * np.sin(t))
        cy = int(h / 2 + (h / 4) * np.cos(t * 1.3))
        cv2.circle(frame, (cx, cy), 30, (0, 200, 255), -1)
        cv2.putText(frame, "NO WEBCAM", (w // 2 - 95, h // 2), cv2.FONT_HERSHEY_SIMPLEX, 1.1,
                    (255, 255, 255), 2, cv2.LINE_AA)
        return frame

    def _offline_frame(self) -> np.ndarray:
        if self._offline_cache is None:
            frame = np.full((self.height, self.width, 3), 18, np.uint8)
            text = "CAMERA OFF"
            (tw, th), _ = cv2.getTextSize(text, cv2.FONT_HERSHEY_SIMPLEX, 1.2, 2)
            cv2.putText(frame, text, ((self.width - tw) // 2, (self.height + th) // 2),
                        cv2.FONT_HERSHEY_SIMPLEX, 1.2, (148, 163, 184), 2, cv2.LINE_AA)
            self._offline_cache = frame
        return self._offline_cache.copy()
