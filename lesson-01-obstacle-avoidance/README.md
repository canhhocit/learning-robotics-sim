# Bài 1: Xe tự hành tránh vật cản (Finite State Machine)

**Link mô phỏng Wokwi:** [l1-xe-tu-hanh - Wokwi ESP32, STM32, Arduino Simulator](https://wokwi.com/projects/482729637833295873)

---

## 1. Kiến trúc hệ thống

### 1.1. Kiến trúc phần mềm (Software Architecture)
Firmware được thiết kế theo mô hình **non-blocking** dùng `millis()` (không dùng `delay()` chặn vòng lặp), tách thành 4 khối xử lý độc lập:

```mermaid
flowchart LR
    S["Cảm biến HC-SR04<br/>(80 ms / lần)"] --> F["Bộ lọc trung vị<br/>(Median 3 mẫu)"]
    F --> FSM["Máy trạng thái<br/>(FSM)"]
    FSM --> M["2x Servo<br/>(Bánh trái / phải)"]
    FSM --> L["2x LED<br/>(Xanh / Đỏ)"]
    FSM --> D["OLED SSD1306 & Serial<br/>(150 ms / lần)"]
```

- **Khối thu thập & lọc nhiễu (`readFilteredDistanceCm`):** Đo 3 xung liên tiếp từ HC-SR04 (timeout `25 ms`), lấy giá trị trung vị để loại bỏ xung nhiễu đột biến.
- **Khối điều khiển trung tâm (`updateStateMachine`):** Finite State Machine gồm 3 trạng thái:

```mermaid
stateDiagram-v2
    [*] --> FORWARD
    FORWARD --> REVERSE: "dist <= 15 cm"
    FORWARD --> TURN_RIGHT: "15 < dist <= 35 cm"
    REVERSE --> TURN_RIGHT: "Sau 600 ms"
    TURN_RIGHT --> FORWARD: "Sau 700 ms & dist > 35 cm"
    TURN_RIGHT --> REVERSE: "Sau 700 ms & dist <= 15 cm"
```

- **Khối chấp hành (`setMotors`):** Điều khiển 2 Servo lắp đối xứng (bánh trái `GPIO 13`, bánh phải `GPIO 14`), với góc `90°` là đứng yên.
- **Khối giám sát (`updateDisplay`):** Cập nhật trạng thái, khoảng cách (`cm`) và góc Servo L/R lên OLED SSD1306 qua bus I2C mỗi `150 ms`.

### 1.2. Kiến trúc phần cứng (Hardware & Pinout)

| Linh kiện | Chân linh kiện | Chân ESP32 | Ghi chú |
| :--- | :--- | :--- | :--- |
| HC-SR04 | VCC / GND | 5V / GND | Nguồn cảm biến |
| HC-SR04 | TRIG / ECHO | GPIO 5 / GPIO 18 | Đo xung phản hồi |
| OLED SSD1306 | VCC / GND | 3V3 / GND | Địa chỉ I2C `0x3C` |
| OLED SSD1306 | SDA / SCL | GPIO 21 / GPIO 22 | Bus I2C mặc định |
| Servo Trái | PWM | GPIO 13 | `150°` = tiến, `90°` = dừng, `30°` = lùi |
| Servo Phải | PWM | GPIO 14 | Lắp ngược chiều: `30°` = tiến, `150°` = lùi |
| LED Xanh | Anode (+) | GPIO 26 (qua R 220Ω) | Sáng khi đi thẳng (`FORWARD`) |
| LED Đỏ | Anode (+) | GPIO 27 (qua R 220Ω) | Sáng khi lùi hoặc rẽ tránh vật cản |

---

## 2. Cách vận hành

### 2.1. Sơ đồ vận hành (Runtime Loop)

```mermaid
flowchart TD
    Start(["Khởi động ESP32: setup()"]) --> Init["Khởi tạo Serial, GPIO, Servo (90°), OLED (0x3C)"]
    Init --> Default["Vào trạng thái FORWARD (LED Xanh bật)"]
    Default --> Loop["Vòng lặp loop() đọc millis()"]

    Loop --> CheckSensor{"Đủ 80 ms?"}
    CheckSensor -- "Có" --> ReadDist["Đo 3 xung HC-SR04 & lọc trung vị"]
    ReadDist --> CheckState{"Đánh giá FSM"}
    CheckState -- "dist <= 15 cm" --> Rev["REVERSE: Lùi 600 ms (LED Đỏ bật)"]
    CheckState -- "15 < dist <= 35 cm" --> Turn["TURN_RIGHT: Quay phải 700 ms (LED Đỏ bật)"]
    CheckState -- "dist > 35 cm" --> Fwd["FORWARD: Đi thẳng (LED Xanh bật)"]
    Rev --> Log["In khoảng cách & trạng thái ra Serial"]
    Turn --> Log
    Fwd --> Log
    Log --> CheckOled

    CheckSensor -- "Chưa" --> CheckOled{"Đủ 150 ms?"}
    CheckOled -- "Có" --> DrawOled["Cập nhật State, Dist, góc Servo L/R lên OLED"]
    DrawOled --> Loop
    CheckOled -- "Chưa" --> Loop
```

### 2.2. Quy trình hoạt động chi tiết
1. **Khởi động (`setup`):** Khởi tạo Serial (`115200 baud`), cấu hình chân GPIO, gắn 2 Servo về vị trí dừng (`90°`), khởi tạo OLED qua I2C (`0x3C`), sau đó đưa robot vào trạng thái mặc định `FORWARD`.
2. **Vòng lặp chính (`loop`):**
   - **Mỗi `80 ms`:** Đọc khoảng cách đã lọc từ `HC-SR04`, chạy `updateStateMachine()` để quyết định giữ nguyên hay chuyển trạng thái, đồng thời log ra Serial Monitor.
   - **Mỗi `150 ms`:** Vẽ lại màn hình OLED hiển thị `State`, `Dist (cm)` và góc hiện tại của 2 Servo (`L/R`).
3. **Logic tránh vật cản:**
   - **Đường thoáng (`> 35 cm`):** Robot đi thẳng (`FORWARD`), LED xanh sáng.
   - **Vật cản tầm trung (`15 cm < dist <= 35 cm`):** Robot quay phải tại chỗ (`TURN_RIGHT`) trong `700 ms`, LED đỏ sáng. Nếu hết `700 ms` phía trước vẫn còn vật cản (`15..35 cm`), robot tiếp tục quay thêm một nhịp `700 ms`.
   - **Vật cản quá gần (`<= 15 cm`):** Robot lùi lại (`REVERSE`) trong `600 ms`, LED đỏ sáng, sau đó tự động chuyển sang `TURN_RIGHT` để đổi hướng.

### 2.3. Thao tác trên Wokwi Simulator
1. Mở link mô phỏng ở đầu tài liệu và nhấn **Start the simulation**.
2. Click vào cảm biến **HC-SR04** trên sơ đồ để mở thanh trượt khoảng cách.
3. Kéo thanh trượt xuống dưới `35 cm` hoặc `15 cm` để quan sát sự thay đổi đồng bộ giữa **Servo L/R**, **LED Xanh/Đỏ**, **OLED SSD1306** và **Serial Monitor**.
