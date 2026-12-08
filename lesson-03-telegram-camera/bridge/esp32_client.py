"""Client gọi REST API của ESP32 (chạy trên Wokwi qua localhost:8180 hoặc mạch thật qua IP LAN)."""

from __future__ import annotations

import threading
from typing import Any

import requests


class ESP32Client:
    def __init__(self, base_url: str, timeout: float = 3.0) -> None:
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self._session = requests.Session()
        # WebServer của ESP32 xử lý từng request một -> gửi tuần tự để tránh nghẽn
        self._lock = threading.Lock()

    def _get(self, path: str, **params: Any) -> dict[str, Any]:
        clean = {k: v for k, v in params.items() if v is not None}
        with self._lock:
            resp = self._session.get(f"{self.base_url}{path}", params=clean, timeout=self.timeout)
        resp.raise_for_status()
        return resp.json()

    def status(self) -> dict[str, Any]:
        return self._get("/api/status")

    def move(
        self,
        pan: int | None = None,
        tilt: int | None = None,
        dpan: int | None = None,
        dtilt: int | None = None,
    ) -> dict[str, Any]:
        return self._get("/api/move", pan=pan, tilt=tilt, dpan=dpan, dtilt=dtilt)

    def center(self) -> dict[str, Any]:
        return self._get("/api/center")

    def set_cam(self, on: bool) -> dict[str, Any]:
        return self._get("/api/cam", on=1 if on else 0)

    def set_armed(self, on: bool) -> dict[str, Any]:
        return self._get("/api/arm", on=1 if on else 0)

    def set_patrol(self, on: bool) -> dict[str, Any]:
        return self._get("/api/patrol", on=1 if on else 0)

    def beep(self, ms: int = 250) -> dict[str, Any]:
        return self._get("/api/beep", ms=ms)
