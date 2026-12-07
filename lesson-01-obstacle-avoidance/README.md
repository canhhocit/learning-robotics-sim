# Bài 1: Xe tự hành tránh vật cản (Finite State Machine)

## Mục tiêu
- Đọc cảm biến siêu âm **HC-SR04** không dùng `delay()` chặn luồng (`millis()`).
- Áp dụng bộ lọc trung vị (Median 3 mẫu) để giảm nhiễu khi đo khoảng cách.
- Xây dựng **Finite State Machine (FSM)** gồm 3 trạng thái:
  1. `FORWARD`: Đi thẳng khi phía trước thông thoáng (`distance > 35 cm`).
  2. `REVERSE`: Lùi ngắn trong `600 ms` khi gặp vật cản quá gần (`distance <= 15 cm`).
  3. `TURN_RIGHT`: Quay phải trong `700 ms` khi có vật cản ở tầm trung (`15 cm < distance <= 35 cm`) hoặc sau khi lùi.
- Hiển thị trạng thái, khoảng cách và tốc độ hai bánh lên màn hình **OLED SSD1306 (I2C)**.

## Sơ đồ nối dây (ESP32 DevKit v4)

| Linh kiện | Chân linh kiện | Chân ESP32 | Ghi chú |
| :--- | :--- | :--- | :--- |
| HC-SR04 | VCC / GND | 5V / GND | Nguồn cảm biến |
| HC-SR04 | TRIG / ECHO | GPIO 5 / GPIO 18 | Đo xung phản hồi |
| OLED SSD1306 | VCC / GND | 3V3 / GND | Địa chỉ I2C `0x3C` |
| OLED SSD1306 | SDA / SCL | GPIO 21 / GPIO 22 | Bus I2C mặc định |
| Servo Trái | PWM | GPIO 13 | 90° = dừng, 180° = tiến, 0° = lùi |
| Servo Phải | PWM | GPIO 14 | Lắp ngược chiều với bánh trái |
| LED Xanh | Anode (+) | GPIO 26 (qua R 220Ω) | Sáng khi đi thẳng |
| LED Đỏ | Anode (+) | GPIO 27 (qua R 220Ω) | Sáng khi lùi / tránh vật cản |

## Thực hành trên Wokwi
1. Chạy mô phỏng.
2. Click vào cảm biến **HC-SR04** trên sơ đồ để mở thanh trượt khoảng cách.
3. Thử kéo khoảng cách xuống dưới `35 cm` và dưới `15 cm`, quan sát góc quay 2 Servo, đèn LED và màn hình OLED thay đổi theo FSM.
