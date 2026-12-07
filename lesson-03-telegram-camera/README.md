# Bài 3: Camera giám sát xoay 2 trục + Telegram Bot

Không cần phần cứng: giá camera (2 servo) và cảm biến chuyển động PIR chạy trên **Wokwi**, hình ảnh lấy từ **webcam laptop**, điều khiển qua **Web dashboard** và **Telegram** trên điện thoại thật.

---

## 1. Kiến trúc hệ thống

```mermaid
flowchart LR
    subgraph Wokwi["Wokwi (ESP32 ảo)"]
        ESP["ESP32 REST API<br/>(port 80 → localhost:8180)"]
        ESP --> Servo["2x Servo<br/>Pan / Tilt"]
        PIR["Cảm biến PIR"] --> ESP
        ESP --> Out["LED REC, LED Motion,<br/>Buzzer, OLED"]
    end

    subgraph PC["Máy tính: bridge/app.py (Python)"]
        Hub["RobotHub<br/>(poll ESP32 0.4s)"]
        Cam["Webcam (OpenCV)<br/>+ pan/tilt số"]
        Web["Web dashboard<br/>localhost:5000"]
        Bot["Telegram bot<br/>(long polling)"]
        Hub <--> Cam
        Web <--> Hub
        Bot <--> Hub
    end

    Hub <-->|HTTP| ESP
    Bot <-->|Internet| TG["Telegram trên điện thoại"]
    Browser["Trình duyệt"] <--> Web
```

- **ESP32 ([sketch.ino](./sketch.ino))**: chỉ làm phần "phần cứng": xoay servo mượt từng độ, chế độ **Tuần tra (`PATROL`)** quét qua lại tự động (khóa góc khi PIR phát hiện người), đọc PIR (chống nhiễu 50 ms), bật LED/còi, hiển thị OLED và mở REST API.
- **Bridge Python ([bridge/](./bridge))**: giữ webcam, phát hiện vùng chuyển động bằng **OpenCV Frame Differencing**, chạy bộ điều khiển **P-Controller (Visual Servoing)** tự xoay servo bám mục tiêu, phục vụ Web dashboard, chạy Telegram bot. Cả Web và bot dùng chung một `RobotHub` nên trạng thái luôn khớp nhau.
- **Pan/tilt số (`DIGITAL_PTZ=1`)**: webcam laptop đứng yên, nên bridge cắt một vùng ảnh và dịch theo góc servo. Khi bạn xoay servo trên Wokwi, hình trên Web/Telegram cũng "xoay" theo. Lên mạch thật thì servo xoay camera thật, tắt tùy chọn này đi.

### 1.1. Phần cứng (Pinout)

| Linh kiện | Chân ESP32 | Ghi chú |
| :--- | :--- | :--- |
| Servo Pan (ngang) | GPIO 13 | 0°–180°, mặc định 90° |
| Servo Tilt (dọc) | GPIO 14 | 20°–160°, mặc định 90° |
| Cảm biến PIR (OUT) | GPIO 27 | Nguồn 3V3 |
| LED đỏ REC | GPIO 26 (qua 220Ω) | Sáng khi camera bật |
| LED vàng Motion | GPIO 33 (qua 220Ω) | Sáng khi PIR báo có chuyển động |
| Buzzer | GPIO 25 | Kêu 200 ms khi có chuyển động và báo động đang bật |
| OLED SSD1306 | SDA 21 / SCL 22 | IP, góc, trạng thái cam/báo động, số lần chuyển động |

### 1.2. REST API của ESP32

| Endpoint | Tác dụng |
| :--- | :--- |
| `GET /api/status` | Trạng thái JSON (`pan`, `tilt`, `targetPan`, `targetTilt`, `camOn`, `armed`, `motion`, `motionSeq`...) |
| `GET /api/move?pan=&tilt=&dpan=&dtilt=` | Xoay tới góc tuyệt đối (`pan`/`tilt`) hoặc cộng thêm (`dpan`/`dtilt`) |
| `GET /api/center` | Về giữa (90°, 90°) |
| `GET /api/cam?on=1` | Bật/tắt đèn REC |
| `GET /api/arm?on=1` | Bật/tắt báo động |
| `GET /api/patrol?on=1` | Bật/tắt chế độ tuần tra tự động |

---

## 2. Cách chạy

### Bước 1: Build firmware và chạy Wokwi
```powershell
pio run -d lesson-03-telegram-camera
```
Mở [diagram.json](./diagram.json) của bài này, nhấn `F1` → **Wokwi: Start Simulator** (nếu Wokwi hỏi chọn file cấu hình thì chọn `lesson-03-telegram-camera/wokwi.toml`).

### Bước 2: Cài bridge Python (chỉ làm 1 lần)
```powershell
cd lesson-03-telegram-camera\bridge
python -m venv .venv
.\.venv\Scripts\pip install -r requirements.txt
copy .env.example .env
```

### Bước 3: Tạo bot Telegram
1. Trên Telegram, chat với **@BotFather** → gõ `/newbot` → đặt tên → nhận **token**.
2. Mở `bridge\.env`, dán token vào `TELEGRAM_BOT_TOKEN=`.
3. Chạy app (bước 4), nhắn `/myid` cho bot để lấy **chat ID**, điền vào `ALLOWED_CHAT_IDS=` rồi chạy lại app.

> [!IMPORTANT]
> Token là mật khẩu của bot. File `.env` đã nằm trong `.gitignore`, đừng dán token vào code hay commit lên GitHub. Bot chỉ nghe lệnh từ các chat ID trong `ALLOWED_CHAT_IDS`.

### Bước 4: Chạy bridge
```powershell
cd lesson-03-telegram-camera\bridge
.\.venv\Scripts\python app.py
```
- Web dashboard: **http://localhost:5000**
- Chưa điền token thì app vẫn chạy được phần Web.
- Dừng: `Ctrl + C`.

---

## 3. Lệnh Telegram

| Lệnh | Tác dụng |
| :--- | :--- |
| `/control` | Hiện bảng nút: ⬆️⬇️⬅️➡️, 🎯 về giữa, 📸 chụp, bật/tắt cam, bật/tắt báo động |
| `/status` | Xem góc, trạng thái cam, báo động, số lần chuyển động |
| `/photo` | Chụp ảnh gửi về (camera đang tắt thì tự bật tạm rồi tắt lại) |
| `/cam_on`, `/cam_off` | Bật/tắt camera |
| `/arm`, `/disarm` | Bật/tắt báo động |
| `/patrol` | Bật/tắt tuần tra tự động |
| `/track` | Bật/tắt tự bám mục tiêu (OpenCV Visual Servoing) |
| `/pan 120`, `/tilt 60` | Xoay tới góc cụ thể |
| `/center` | Về giữa |
| `/myid` | Xem chat ID của bạn |

**Cảnh báo tự động:** khi báo động đang bật mà PIR phát hiện chuyển động, bot tự chụp ảnh và gửi cho mọi chat ID được phép (tối đa 1 lần mỗi `ALERT_COOLDOWN_SEC` giây, mặc định 10 s). Ảnh chụp được lưu thêm trong `bridge/snapshots/`.

**Thử trên Wokwi:** bấm vào cảm biến PIR trên sơ đồ để giả lập có người đi qua.

---

## 4. Xử lý sự cố

| Hiện tượng | Cách xử lý |
| :--- | :--- |
| Web báo "ESP32 offline" | Chưa bấm Play trên Wokwi, hoặc đang chạy mô phỏng của bài khác |
| Video hiện "SIMULATED FEED" | Không mở được webcam: kiểm tra **Settings → Privacy → Camera** của Windows, tắt app khác đang dùng webcam (Zoom, Meet...), hoặc đổi `CAMERA_INDEX` |
| Bot trả lời "chưa có quyền" | Thêm chat ID vào `ALLOWED_CHAT_IDS` trong `.env` rồi chạy lại app |
| Muốn mở dashboard trên điện thoại | Đặt `WEB_HOST=0.0.0.0`, mở `http://<IP máy tính>:5000` khi điện thoại chung Wi-Fi. Dashboard không có mật khẩu, chỉ dùng trong mạng nhà |
