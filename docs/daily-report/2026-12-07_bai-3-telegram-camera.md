# Báo cáo công việc: Bài 3, camera giám sát xoay 2 trục + Telegram Bot

## 1. Thông tin chung
- **Ngày thực hiện:** 2026-12-07
- **Hạng mục:** Tạo bài học `lesson-03-telegram-camera`: giá camera pan/tilt + cảm biến PIR mô phỏng trên Wokwi, điều khiển bằng Web dashboard và Telegram bot, hình ảnh lấy từ webcam laptop.
- **Người thực hiện:** Antigravity AI Assistant

## 2. Mục tiêu & Yêu cầu
- Làm bot Telegram điều khiển thiết bị mà **không cần phần cứng thật**.
- Bật/tắt camera và xem hình trên Web, chụp ảnh gửi về Telegram.
- Tự cảnh báo kèm ảnh khi cảm biến chuyển động phát hiện có người.
- Bot chạy bằng Python trên máy tính (Cách B), vì muốn dùng webcam laptop thì bắt buộc phải làm cách này.

## 3. Chi tiết thay đổi

### Firmware ESP32 (Wokwi)
- [sketch.ino](file:///c:/personal/nhúng/robotics/lesson-03-telegram-camera/sketch.ino): xoay 2 servo mượt 1°/15 ms, đọc PIR có chống nhiễu 50 ms, LED REC / LED Motion / Buzzer, OLED, REST API (`/api/status`, `/api/move`, `/api/center`, `/api/cam`, `/api/arm`). Không còn chuỗi HTML raw literal trong `.ino` nên tránh được lỗi tiền xử lý đã gặp ở Bài 1.
- [diagram.json](file:///c:/personal/nhúng/robotics/lesson-03-telegram-camera/diagram.json): ESP32, 2 servo, `wokwi-pir-motion-sensor`, 2 LED, buzzer, OLED.
- [platformio.ini](file:///c:/personal/nhúng/robotics/lesson-03-telegram-camera/platformio.ini): thêm `build_src_filter` để không build thư mục `bridge/`.

### Bridge Python (`bridge/`)
- [camera.py](file:///c:/personal/nhúng/robotics/lesson-03-telegram-camera/bridge/camera.py): webcam bằng OpenCV, tự chuyển sang hình mô phỏng nếu không có webcam, pan/tilt số (cắt và dịch khung hình theo góc servo), chèn giờ, góc và chấm REC lên hình.
- [esp32_client.py](file:///c:/personal/nhúng/robotics/lesson-03-telegram-camera/bridge/esp32_client.py): gọi API ESP32 tuần tự, có khóa để tránh nghẽn WebServer.
- [hub.py](file:///c:/personal/nhúng/robotics/lesson-03-telegram-camera/bridge/hub.py): hỏi trạng thái ESP32 mỗi 0.4 s, phát hiện chuyển động dựa trên `motionSeq` (không bỏ sót xung ngắn, tự đặt lại khi mô phỏng khởi động lại), nhật ký sự kiện, chụp ảnh (tự bật camera tạm nếu đang tắt).
- [web.py](file:///c:/personal/nhúng/robotics/lesson-03-telegram-camera/bridge/web.py) + [static/index.html](file:///c:/personal/nhúng/robotics/lesson-03-telegram-camera/bridge/static/index.html): video MJPEG, nút xoay 4 hướng, thanh trượt góc, phím mũi tên, bật/tắt cam, bật/tắt báo động, chụp ảnh, nhật ký.
- [bot.py](file:///c:/personal/nhúng/robotics/lesson-03-telegram-camera/bridge/bot.py): lệnh `/control`, `/status`, `/photo`, `/cam_on`, `/cam_off`, `/arm`, `/disarm`, `/pan`, `/tilt`, `/center`, `/myid`; bảng nút inline; cảnh báo chuyển động kèm ảnh, có thời gian chờ chống spam; chỉ nhận lệnh từ chat ID trong `ALLOWED_CHAT_IDS`.
- [app.py](file:///c:/personal/nhúng/robotics/lesson-03-telegram-camera/bridge/app.py), [requirements.txt](file:///c:/personal/nhúng/robotics/lesson-03-telegram-camera/bridge/requirements.txt), [.env.example](file:///c:/personal/nhúng/robotics/lesson-03-telegram-camera/bridge/.env.example).

### Cấu hình repo & tài liệu
- [.gitignore](file:///c:/personal/nhúng/robotics/.gitignore): thêm `.env`, `.venv/`, `__pycache__/`, `bridge/snapshots/`.
- [README.md](file:///c:/personal/nhúng/robotics/lesson-03-telegram-camera/README.md): kiến trúc, pinout, API, cách chạy, lệnh Telegram, xử lý sự cố.

## 4. Danh mục tệp đã tạo / sửa
- `lesson-03-telegram-camera/`: `sketch.ino`, `diagram.json`, `platformio.ini`, `wokwi.toml`, `libraries.txt`, `README.md`
- `lesson-03-telegram-camera/bridge/`: `app.py`, `bot.py`, `hub.py`, `camera.py`, `esp32_client.py`, `web.py`, `static/index.html`, `requirements.txt`, `.env.example`
- `.gitignore` (sửa)

## 5. Kết quả kiểm thử & xác minh
| Kiểm tra | Kết quả |
| :--- | :--- |
| `pio run -d lesson-03-telegram-camera` | `[SUCCESS]`, RAM 16.0%, Flash 78.8% |
| Cài `requirements.txt` vào `.venv` | OK (Flask 3.1.3, opencv-python 5.1.0.95, python-telegram-bot 22.8, numpy 2.4.6) |
| Biên dịch + import toàn bộ module Python | OK |
| Camera ở chế độ mô phỏng (`CAMERA_INDEX=99`), có pan/tilt | OK, ra JPEG ~32 KB; khi tắt ra hình "CAMERA OFF" |
| Chạy `app.py` không token, ESP32 offline | Web chạy; `/` 200, `/api/status` báo `online:false` kèm nhật ký |
| `/api/move` khi ESP32 offline / dữ liệu sai | 502 / 400 đúng như thiết kế |
| `/api/snapshot`, `/api/camera` | 200 `image/jpeg` ~46 KB; bật cam ra nguồn `simulated` |
| Logic cảnh báo chuyển động (ESP32 giả) | Báo động bật thì gửi, tắt thì không gửi, mô phỏng khởi động lại thì đặt lại đúng: `[1, 1]` |

**Chưa kiểm thử:** kết nối Telegram thật (cần token của người dùng), webcam thật (không tự bật webcam của người dùng khi họ không có mặt), chạy chung với Wokwi trong VS Code.

## 6. Tồn đọng & Đề xuất tiếp theo
- Người dùng cần tạo bot qua @BotFather, điền `TELEGRAM_BOT_TOKEN` và `ALLOWED_CHAT_IDS` vào `bridge/.env`.
- Khi ESP32 offline, mỗi lệnh điều khiển mất vài giây mới báo lỗi (Windows thử IPv6 `localhost` trước). Khi ESP32 đang chạy thì không bị.
- Hướng mở rộng: lưu video ngắn khi có chuyển động, tự xoay camera về phía chuyển động, nạp lên ESP32-CAM thật.
