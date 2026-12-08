# Học Robotics với ESP32 trên Wokwi (Không cần phần cứng)

Dự án học thực hành Robotics nhúng bằng **ESP32** trên trình mô phỏng [Wokwi](https://wokwi.com).

## Lộ trình học

| Bài | Chủ đề | Linh kiện mô phỏng | Kiến thức trọng tâm | Ghi nhận | Trạng thái |
| :--- | :--- | :--- | :--- | :--- | :--- |
| [Bài 1](lesson-01-obstacle-avoidance/README.md) | Xe tự hành tránh vật cản | ESP32, HC-SR04, OLED SSD1306, 2 Servo, 2 LED | Non-blocking `millis()`, lọc nhiễu siêu âm, Finite State Machine (FSM), I2C | 2026-12-07 | Sẵn sàng |
| [Bài 2](lesson-02-mission-planner/README.md) | Xe tự hành theo Lộ trình & Bản đồ 2D | ESP32, HC-SR04, OLED SSD1306, 2 Servo, Buzzer | Hàng đợi nhiệm vụ (Mission Queue), Dead Reckoning 2D, HTML5 Canvas | 2026-12-07 | Sẵn sàng |
| [Bài 3](lesson-03-telegram-camera/README.md) | Camera giám sát xoay 2 trục + OpenCV + Telegram | ESP32, 2 Servo Pan/Tilt, PIR, OLED, Buzzer, LED | HTTP REST API, Python Bridge, OpenCV Frame Differencing & P-Controller, Telegram Bot | 2026-12-07 | Sẵn sàng |
| [Bài 4](lesson-04-care-rover/README.md) | Mini Care & Safety Rover (Đa thế hệ) | ESP32, 2 Servo, HC-SR04, PIR, LDR, 2 Nút bấm, OLED, LED, Buzzer | Điều hướng A\* bản đồ nhà, Tự động hỏi ban đêm & im lặng thông minh, TTS/STT tiếng Việt, Telegram | 2026-12-08 | Learning |

## Cách chạy nhanh Python Bridge (từ Bài 3 trở đi)
Double-click vào file [`start.bat`](start.bat) ở thư mục gốc để chọn bài học muốn chạy (tự động nhận diện các bài mới có `bridge\app.py` và tự cài `.venv` nếu chưa có).

## Cách chạy trên Wokwi.com
1. Truy cập https://wokwi.com/projects/new/esp32
2. Copy nội dung `sketch.ino` dán vào tab code.
3. Copy nội dung `diagram.json` dán vào tab `diagram.json`.
4. Thêm các thư viện trong `libraries.txt` vào tab **Library Manager** (hoặc tạo file `libraries.txt` nếu dùng Wokwi CLI / VS Code extension).
5. Nhấn **Start the simulation** và bấm vào cảm biến (ví dụ `HC-SR04`) để kéo thanh trượt thay đổi khoảng cách.
