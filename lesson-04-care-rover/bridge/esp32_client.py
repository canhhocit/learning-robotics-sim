import requests


class ESP32Client:
    """HTTP client giao tiếp với ESP32 trên Wokwi (localhost:8181) hoặc LAN."""

    def __init__(self, base_url: str, timeout: float = 0.5):
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout

    def _get(self, path: str, params: dict | None = None) -> dict:
        resp = requests.get(
            f"{self.base_url}{path}",
            params=params or {},
            timeout=self.timeout,
        )
        resp.raise_for_status()
        return resp.json()

    def status(self) -> dict:
        return self._get("/api/status")

    def drive(self, cmd: str) -> dict:
        return self._get("/api/drive", {"cmd": cmd.upper()})

    def set_light(self, on: bool) -> dict:
        return self._get("/api/light", {"on": "1" if on else "0"})

    def set_oled(self, face: str, text: str) -> dict:
        return self._get("/api/oled", {"face": face, "text": text[:21]})

    def beep(self, ms: int = 150, freq: int = 1500) -> dict:
        return self._get("/api/beep", {"ms": ms, "freq": freq})
