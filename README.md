# Học Robotics với ESP32 trên Wokwi (Không cần phần cứng)

Dự án học thực hành Robotics nhúng bằng **ESP32** trên trình mô phỏng [Wokwi](https://wokwi.com).

## Lộ trình học

| Bài | Chủ đề | Linh kiện mô phỏng | Kiến thức trọng tâm | Trạng thái |
| :--- | :--- | :--- | :--- | :--- |
| [Bài 1](lesson-01-obstacle-avoidance/README.md) | Xe tự hành tránh vật cản | ESP32, HC-SR04, OLED SSD1306, 2 Servo, 2 LED | Non-blocking `millis()`, lọc nhiễu siêu âm, Finite State Machine (FSM), I2C | Sẵn sàng |
| Bài 2 | Đọc góc nghiêng với IMU | ESP32, MPU6050, OLED SSD1306 | Đọc I2C MPU6050, bộ lọc Complementary Filter tính Pitch/Roll | Kế tiếp |
| Bài 3 | Điều khiển PID giữ cân bằng | ESP32, MPU6050, Stepper/Servo | Vòng lặp PID (P, I, D), chống tích phân bão hòa (Anti-windup), tinh chỉnh hệ số | Kế tiếp |
| Bài 4 | Kết hợp cảm biến & Telemetry | ESP32, MPU6050, HC-SR04, Wi-Fi/Web | Hợp nhất dữ liệu cảm biến, giám sát từ xa | Kế tiếp |

## Cách chạy trên Wokwi.com
1. Truy cập https://wokwi.com/projects/new/esp32
2. Copy nội dung `sketch.ino` dán vào tab code.
3. Copy nội dung `diagram.json` dán vào tab `diagram.json`.
4. Thêm các thư viện trong `libraries.txt` vào tab **Library Manager** (hoặc tạo file `libraries.txt` nếu dùng Wokwi CLI / VS Code extension).
5. Nhấn **Start the simulation** và bấm vào cảm biến (ví dụ `HC-SR04`) để kéo thanh trượt thay đổi khoảng cách.
