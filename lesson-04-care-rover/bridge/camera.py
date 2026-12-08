import os
import threading
import time
import unicodedata
from datetime import datetime

import cv2
import numpy as np


def _to_ascii(text: str) -> str:
    text = text.replace("đ", "d").replace("Đ", "D")
    nfkd = unicodedata.normalize("NFKD", text)
    return "".join(c for c in nfkd if not unicodedata.combining(c))


class CameraManager:
    """Quản lý webcam laptop / IP Webcam (tự fallback khung hình mô phỏng nếu thiếu cam)."""

    def __init__(self, source: str = "0", mirror: bool = True):
        self.source = int(source) if source.isdigit() else source
        self.mirror = mirror
        self._cap = None
        self._lock = threading.Lock()
        self._last_frame = None
        self._active = False
        self._using_mock = False

    def start(self) -> None:
        with self._lock:
            if self._active:
                return
            if isinstance(self.source, int) and os.name == "nt":
                cap = cv2.VideoCapture(self.source, cv2.CAP_DSHOW)
                if not cap.isOpened():
                    cap.release()
                    cap = cv2.VideoCapture(self.source)
            else:
                cap = cv2.VideoCapture(self.source)
            if cap is not None and cap.isOpened():
                cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
                cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
                cap.read()  # warm-up frame cho DSHOW
                self._cap = cap
                self._using_mock = False
            else:
                if cap is not None:
                    cap.release()
                self._cap = None
                self._using_mock = True
            self._active = True

    def stop(self) -> None:
        with self._lock:
            self._active = False
            if self._cap is not None:
                self._cap.release()
                self._cap = None

    def is_active(self) -> bool:
        return self._active

    def _make_mock_frame(self, overlay_text: str) -> np.ndarray:
        frame = np.zeros((360, 640, 3), dtype=np.uint8)
        frame[:] = (28, 34, 46)
        cv2.putText(
            frame,
            "CARE ROVER - CAMERA MO PHONG",
            (95, 150),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.8,
            (120, 210, 255),
            2,
        )
        cv2.putText(
            frame,
            overlay_text,
            (110, 200),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.65,
            (210, 220, 230),
            1,
        )
        return frame

    def capture_jpeg(self, label: str = "") -> bytes:
        with self._lock:
            frame = None
            if self._active and self._cap is not None:
                ok, raw = self._cap.read()
                if ok and raw is not None:
                    frame = cv2.flip(raw, 1) if self.mirror else raw

            if frame is None:
                if not self._active:
                    frame = self._make_mock_frame(label or "CAMERA DANG TAT (Bam Bat Camera)")
                else:
                    frame = self._make_mock_frame(label or "Khong co webcam vat ly")

            ts = datetime.now().strftime("%H:%M:%S %d/%m/%Y")
            cv2.rectangle(frame, (0, 0), (frame.shape[1], 32), (15, 20, 30), -1)
            header = f"CareRover | {ts}"
            if label:
                header += f" | {_to_ascii(label)}"
            cv2.putText(
                frame,
                header,
                (10, 22),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.55,
                (235, 245, 255),
                1,
            )

            ok, buf = cv2.imencode(".jpg", frame, [int(cv2.IMWRITE_JPEG_QUALITY), 85])
            return buf.tobytes() if ok else b""

    def capture_temp_snapshot(self, label: str = "") -> bytes:
        was_active = self._active
        if not was_active:
            self.start()
            time.sleep(0.5)
        data = self.capture_jpeg(label=label)
        if not was_active:
            self.stop()
        return data
