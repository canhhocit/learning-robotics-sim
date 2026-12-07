# Bài 2: Xe tự hành theo Lộ trình (Mission Planner & Bản đồ 2D)

---

## 1. Kiến trúc hệ thống

### 1.1. Kiến trúc phần mềm (Software Architecture)
Firmware thiết kế theo mô hình **non-blocking (`millis()`)**, kết hợp hàng đợi nhiệm vụ (**Mission Queue**) với bộ ước lượng vị trí 2D (**Dead Reckoning**) và giao diện Web Dashboard trực quan:

```mermaid
flowchart LR
    Web["Web Mission Builder<br/>(HTTP /api/mission)"] --> Queue["Mission Executor<br/>(Tối đa 16 bước)"]
    Sensor["HC-SR04<br/>(80 ms / lần)"] --> Queue
    Queue --> Motors["2x Servo & LED & Buzzer"]
    Queue --> Kin["Dead Reckoning 2D<br/>(50 ms / lần)"]
    Kin --> Map["Bản đồ quỹ đạo 2D<br/>(HTML5 Canvas)"]
    Kin --> OLED["OLED SSD1306"]
```

- **Mission Executor (`updateMissionExecutor`):** Thực thi tuần tự từng bước (`FWD`, `REV`, `LEFT`, `RIGHT`, `WAIT`, `BEEP`). Nếu đang đi thẳng (`FWD`) mà gặp vật cản `<= 20 cm`, xe tự tạm dừng (`PAUSED_OBS`), giữ nguyên thời gian còn lại của bước, phát cảnh báo còi & LED đỏ; khi vật cản rời đi (`> 25 cm`), xe tự động chạy tiếp.
- **Dead Reckoning 2D (`updateKinematics`):** Tích phân vận tốc tiến/lùi và tốc độ góc quay mỗi `50 ms` để cập nhật tọa độ `(X, Y)` và góc hướng `heading` gửi lên bản đồ Canvas 2D trên Web.
- **Web Dashboard ([web_ui.h](./web_ui.h)):** Cho phép lập trình lộ trình từng bước, chọn mẫu có sẵn (*Chữ L*, *Hình Vuông*), theo dõi quỹ đạo 2D theo thời gian thực và dừng khẩn cấp.

### 1.2. Kiến trúc phần cứng (Hardware & Pinout)

| Linh kiện | Chân linh kiện | Chân ESP32 | Ghi chú |
| :--- | :--- | :--- | :--- |
| HC-SR04 | VCC / GND | 5V / GND | Cảm biến vật cản khẩn cấp |
| HC-SR04 | TRIG / ECHO | GPIO 5 / GPIO 18 | Đo xung phản hồi |
| OLED SSD1306 | SDA / SCL | GPIO 21 / GPIO 22 | Bus I2C (`0x3C`) |
| Servo Trái | PWM | GPIO 13 | `150°` = tiến, `90°` = dừng, `30°` = lùi |
| Servo Phải | PWM | GPIO 14 | Lắp đối xứng (`30°` = tiến, `150°` = lùi) |
| Buzzer | (+) / (-) | GPIO 25 / GND | Kêu khi chạy lệnh `BEEP` hoặc gặp vật cản |
| LED Xanh / Đỏ | Anode (+) | GPIO 26 / GPIO 27 | Qua điện trở `220Ω` |

---

## 2. Cách vận hành

### 2.1. Sơ đồ trạng thái Mission Executor

```mermaid
stateDiagram-v2
    [*] --> IDLE
    IDLE --> RUNNING: "Nhận /api/mission"
    RUNNING --> PAUSED_OBS: "Đang FWD & dist <= 20 cm"
    PAUSED_OBS --> RUNNING: "dist > 25 cm (chạy tiếp)"
    RUNNING --> COMPLETED: "Hết các bước"
    RUNNING --> IDLE: "Nhận /api/stop"
    PAUSED_OBS --> IDLE: "Nhận /api/stop"
```

### 2.2. Thao tác trên Wokwi Simulator & Web Dashboard
1. Mở [diagram.json](./diagram.json) trong VS Code và nhấn **Play** (hoặc `F1` → `Wokwi: Start Simulator`).
2. Mở trình duyệt tại **`http://localhost:8180`** (hoặc dùng `Simple Browser: Show` trong VS Code).
3. Chọn mẫu **Chữ L** / **Hình Vuông** hoặc tự thêm các bước (`FWD`, `RIGHT`, `BEEP`...) rồi bấm **▶ Chạy Mission**.
4. Quan sát quỹ đạo 2D vẽ theo thời gian thực trên Web và kéo thử thanh trượt `HC-SR04` xuống dưới `20 cm` khi xe đang chạy để kiểm tra tính năng tự tạm dừng an toàn (`PAUSED_OBS`).
