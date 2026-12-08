# Bài 4: Mini Care & Safety Rover (Robot Trợ Lý An Toàn & Dẫn Đường Đa Thế Hệ)

Hệ thống mini robot di động phục vụ **cả người lớn tuổi lẫn người trẻ** trong gia đình, chạy mô phỏng hoàn chỉnh trên **ESP32 (Wokwi)** kết hợp **Python Bridge (Bản đồ A\*, Giọng nói TTS/STT, Camera OpenCV, Web Dashboard & Telegram Bot)**.

---

## 1. Kiến trúc tổng thể & Phân chia trách nhiệm

```mermaid
flowchart LR
    subgraph Wokwi["Wokwi Simulator (ESP32 - Port 80 -> localhost:8181)"]
        ESP["ESP32 Firmware<br/>(sketch.ino)"]
        ESP --> Motors["2x Servo Bánh xe<br/>(GPIO 13, 14)"]
        US["HC-SR04 Sàn<br/>(GPIO 5, 18)"] --> ESP
        PIR["PIR Người dậy<br/>(GPIO 27)"] --> ESP
        LDR["LDR Ánh sáng<br/>(GPIO 34)"] --> ESP
        BTN["2x Nút bấm lớn<br/>(GPIO 32, 19)"] --> ESP
        ESP --> Out["LED Soi sàn (26),<br/>Buzzer (25), OLED (21,22)"]
    end

    subgraph PC["Python Bridge: bridge/app.py"]
        Hub["RoverHub<br/>(Poll 0.35s + Nav 0.45s)"]
        Map["A* Pathfinder<br/>(map_nav.py)"]
        Voice["TTS + STT + Intent<br/>(voice.py)"]
        Cam["OpenCV Camera<br/>(camera.py)"]
        Web["Flask Web UI<br/>(localhost:5000)"]
        Bot["Telegram Bot<br/>(bot.py)"]
        Hub <--> Map
        Hub <--> Voice
        Hub <--> Cam
        Web <--> Hub
        Bot <--> Hub
    end

    Hub <-->|HTTP REST| ESP
    Bot <-->|Internet| TG["Telegram Người trẻ"]
    Speaker["Loa / Tai nghe & Mic Laptop"] <--> Voice
    Browser["Trình duyệt"] <--> Web
```

### 1.1. Phạm vi trách nhiệm: Phần cứng (ESP32) vs Phần mềm (Python Bridge)

| Phạm vi | Chạy ở đâu | Đảm nhiệm những gì |
| :--- | :--- | :--- |
| **Phần cứng / Firmware** | **ESP32 (Wokwi)** ([sketch.ino](./sketch.ino)) | • Điều khiển 2 Servo bánh xe (`FWD`, `REV`, `LEFT`, `RIGHT`, `STOP`).<br>• Đọc `HC-SR04` mỗi `80 ms`: **tự động dừng khẩn cấp** khi gặp vật cản thấp dưới sàn `<= 25 cm`.<br>• Đọc `PIR` (chống nhiễu `50 ms`), `LDR` ngày/đêm (`GPIO 34`), và 2 nút bấm vật lý to rõ (`GPIO 32`, `GPIO 19`).<br>• Bật/tắt đèn LED soi sàn (`GPIO 26`), phát tiếng hiệu Buzzer (`GPIO 25`), vẽ mặt biểu cảm & chữ trạng thái lên OLED `SSD1306`.<br>• Mở HTTP REST API tại port `80` (forward ra `localhost:8181`). |
| **Phần mềm / Bridge** | **Máy tính (Python)** ([bridge/](./bridge)) | • Chạy thuật toán **A\*** tìm đường tránh tường trên bản đồ nhà 2D (`map_nav.py`) giữa các điểm: `Trạm sạc`, `Phòng ngủ`, `Nhà bếp`, `Cửa chính`, `Ban công`.<br>• Xử lý **Chủ động hỏi & Im lặng thông minh**: khi trời tối (`LDR`) + có người dậy (`PIR`), bật đèn dịu và hỏi nhẹ qua loa; mở mic nghe 6s — không ai trả lời thì tự im lặng; có người trả lời thì **format câu nói** thành hành động hoặc tin nhắn Telegram.<br>• Phát giọng nói tiếng Việt qua loa/tai nghe (`edge-tts` + `pygame`), chụp ảnh kiểm tra góc khuất bằng webcam (`camera.py`), phục vụ Web Dashboard & Telegram Bot. |

---

## 2. Chi tiết các tệp nguồn

| Thành phần | Tệp nguồn | Nhiệm vụ chính |
| :--- | :--- | :--- |
| **Firmware ESP32** | [sketch.ino](./sketch.ino) | Vòng lặp `millis()` không chặn: đọc cảm biến, phanh khẩn cấp `HC-SR04`, vẽ mắt biểu cảm OLED, xử lý 2 nút bấm và REST API. |
| **Sơ đồ mạch Wokwi** | [diagram.json](./diagram.json) | Kết nối ESP32 với 2 Servo, `HC-SR04`, `PIR`, `LDR`, 2 nút bấm, LED soi sàn, Buzzer và màn hình OLED. |
| **Bản đồ & A\*** | [bridge/map_nav.py](./bridge/map_nav.py) | Lưới bản đồ nhà `16x12`, tọa độ các phòng (`ROOM_WAYPOINTS`), thuật toán `find_astar_path` và sinh lệnh lái `compute_drive_cmd`. |
| **Giọng nói & Format** | [bridge/voice.py](./bridge/voice.py) | Phát tiếng Việt (`VoiceAssistant.speak`), nghe mic (`listen_once`), và bộ phân tích/format câu nói (`format_and_parse_utterance`). |
| **Điều phối trung tâm** | [bridge/hub.py](./bridge/hub.py) | Poll ESP32, thực thi lộ trình A\*, xử lý nút bấm vật lý, kịch bản hỏi ban đêm (`_run_proactive_dialogue`), lưu ảnh vào `snapshots/`. |
| **Camera OpenCV** | [bridge/camera.py](./bridge/camera.py) | Đọc webcam laptop hoặc IP Webcam điện thoại (tự fallback khung hình mô phỏng nếu máy không có webcam). |
| **Web Dashboard** | [bridge/web.py](./bridge/web.py), [index.html](./bridge/static/index.html) | Bản đồ nhà 2D tương tác (click phòng để đi), phụ đề giọng nói, ô test giả lập câu nói, camera trực tiếp và nhật ký. |
| **Telegram Bot** | [bridge/bot.py](./bridge/bot.py) | Cho phép người trẻ kiểm tra nhà từ xa (`/inspect`), chụp ảnh (`/photo`), và gửi lời nhắn đọc ra loa ở nhà (`/say`). |

---

## 3. Đặc tả chức năng & Luồng thông minh

### 3.1. Bảng đặc tả chức năng

| Mã | Chức năng | Đối tượng dùng | Luồng xử lý chính |
| :--- | :--- | :--- | :--- |
| **FR-01** | **Tuần tra kiểm tra góc khuất (`INSPECT`)** | Người già (bấm nút xanh dương) / Người trẻ (`/inspect`) | Robot dùng **A\*** lần lượt đi tới `Cửa chính → Nhà bếp → Ban công → Trạm sạc`, chụp ảnh hiện trường tại từng điểm và gửi về Telegram. |
| **FR-02** | **Soi đường & Né vật cản sàn (`ESCORT`)** | Người già dậy đêm / Người trẻ về muộn | Bật đèn LED soi sàn (`GPIO 26`), dẫn đường tới phòng đích. Nếu `HC-SR04 <= 25 cm`, ESP32 phanh ngay tại chỗ và loa cảnh báo *"Cẩn thận phía trước có vật cản dưới sàn ạ!"*. |
| **FR-03** | **Chủ động hỏi & Im lặng thông minh** | Người lớn tuổi ban đêm | Khi `LDR` báo tối + `PIR` kích hoạt (cooldown `45s`): bật đèn dịu, OLED hiện mắt `listening`, loa hỏi nhẹ rồi mở mic `6s`. **Im lặng → tự nghỉ**; **có trả lời → format thành lệnh/tin nhắn**. |
| **FR-04** | **Format câu trả lời tự nhiên** | Mọi thành viên | Chuyển câu nói tự do thành hành động chuẩn:<br>• *"Dẫn bà ra bếp"* → `ESCORT` tới `Nhà bếp`<br>• *"Kiểm tra khóa cửa chưa"* → `INSPECT` tới `Cửa chính`<br>• *"Nhắn cho con tối nay mẹ ngủ sớm"* → Format gọn gửi Telegram. |
| **FR-05** | **Giao tiếp 2 thế hệ (Telegram → Loa & OLED)** | Người trẻ → Người lớn tuổi | Người trẻ nhắn `/say <nội dung>` trên Telegram → Rover đọc to tiếng Việt qua loa ở nhà và hiện mặt vui trên OLED. |

### 3.2. Sơ đồ luồng Chủ động hỏi ban đêm (Proactive Voice)

```mermaid
sequenceDiagram
    participant PIR as Cảm biến PIR + LDR (Wokwi)
    participant Hub as RoverHub (Python)
    participant Voice as Loa & Mic Laptop
    participant TG as Telegram Người trẻ

    PIR->>Hub: pirSeq tăng & isNight = true
    Hub->>PIR: Bật đèn soi sàn + OLED mặt listening
    Hub->>Voice: Loa hỏi nhẹ ("Bác có cần soi đường không ạ?")
    Hub->>Voice: Mở Mic nghe tối đa 6 giây
    alt Không ai trả lời (Im lặng)
        Voice-->>Hub: Timeout (None)
        Hub->>PIR: OLED về "IM LANG NGHI" (Không làm phiền)
    else Có người trả lời
        Voice-->>Hub: Văn bản thô tiếng Việt
        Hub->>Hub: Format câu nói thành Intent chuẩn
        alt Dẫn đường / Kiểm tra
            Hub->>PIR: Chạy A* tới phòng + HC-SR04 bảo vệ
        else Nhắn tin / Ghi chú
            Hub->>TG: Gửi tin nhắn đã format gọn
        end
    end
```

---

## 4. Phần cứng & Pinout trên ESP32

| Linh kiện | Chân ESP32 | Thông số / Chức năng |
| :--- | :--- | :--- |
| Servo Bánh Trái | `GPIO 13` | `145°` = tiến, `90°` = dừng, `35°` = lùi |
| Servo Bánh Phải | `GPIO 14` | Lắp đối xứng (`35°` = tiến, `90°` = dừng, `145°` = lùi) |
| Siêu âm `HC-SR04` | `TRIG 5` / `ECHO 18` | Đo khoảng cách vật cản dưới sàn mỗi `80 ms`, dừng khi `<= 25 cm` |
| Cảm biến `PIR` (`OUT`) | `GPIO 27` | Nguồn `3V3`, chống nhiễu `50 ms`, phát hiện người dậy/đi ngang |
| Cảm biến ánh sáng `LDR` (`AO`) | `GPIO 34` | Đọc ADC `0..4095`; `>= 2200` xác định là **Ban đêm** (`isNight = true`) |
| Nút bấm **Kiểm tra nhà** | `GPIO 32` | `INPUT_PULLUP`, bấm nối `GND`, kích hoạt tuần tra toàn nhà |
| Nút bấm **Dẫn đường đêm** | `GPIO 19` | `INPUT_PULLUP`, bấm nối `GND`, bật đèn và dẫn ra Nhà bếp |
| LED soi sàn dịu | `GPIO 26` | Qua điện trở `220Ω`, bật khi dẫn đường hoặc ban đêm |
| Còi `Buzzer` | `GPIO 25` | Kêu bíp ngắn khi bấm nút, bắt đầu nghe mic, hoặc gặp vật cản |
| OLED `SSD1306` | `SDA 21` / `SCL 22` | I2C `0x3C`, hiển thị mặt biểu cảm, `NGAY/DEM`, khoảng cách `cm`, IP |
| IMU `MPU6050` | `SDA 21` / `SCL 22` | I2C `0x68`, đo góc xoay `Yaw (Gyro Z)` thực tế (tích hợp trên Wokwi) |

> [!NOTE]
> **Nâng cấp định vị khi ráp xe thật ngoài đời:**
> - **`MPU6050`** đã được gắn sẵn lên sơ đồ [diagram.json](./diagram.json) dùng chung bus I2C `21/22` (bạn có thể bấm vào `imu1` trên Wokwi để kéo thanh trượt Gyro Z và xem `IMU` nhảy góc trên Web).
> - Khi ráp xe thật, gắn thêm **2x Encoder bánh xe (`LM393` + đĩa đục lỗ)** để đếm chính xác quãng đường lăn (trên Wokwi hiện đang mô phỏng biến `encoderTicks`) và tùy chọn **Mini Lidar 2D** nếu muốn tự quét vẽ tường.

> [!TIP]
> **Cách kéo cảm biến trên Wokwi khi test:**
> - **LDR (`ldr1`):** Click vào cảm biến ánh sáng trên Wokwi, kéo thanh trượt **Lux xuống thấp** (trời tối) để `LDR >= 2200` (`DEM`), kéo lên cao để về `NGAY`.
> - **PIR (`pir1`):** Click vào `pir1` → bấm **Simulate motion** để giả lập người thức dậy / đi ngang qua.
> - **HC-SR04 (`ultrasonic1`):** Kéo thanh trượt xuống `<= 25 cm` khi Rover đang chạy để test phanh khẩn cấp & cảnh báo loa.

---

## 5. Đặc tả REST API của ESP32 (`http://localhost:8181`)

| Endpoint | Tham số | Mô tả |
| :--- | :--- | :--- |
| `GET /api/status` | — | Trả JSON trạng thái: `ip`, `driveCmd`, `obstacle`, `distanceCm`, `pir`, `pirSeq`, `ldrRaw`, `isNight`, `lightOn`, `face`, `statusText`, `btnInspectSeq`, `btnEscortSeq`, `uptimeMs`. |
| `GET /api/drive` | `cmd=FWD\|REV\|LEFT\|RIGHT\|STOP` | Điều khiển 2 bánh xe (tự chặn `FWD` nếu `distanceCm <= 25`). |
| `GET /api/light` | `on=1\|0` | Bật/tắt đèn LED soi sàn (`GPIO 26`). |
| `GET /api/oled` | `face=...&text=...` | Đổi biểu cảm mắt (`idle`, `happy`, `listening`, `escort`, `alert`) và dòng chữ trạng thái. |
| `GET /api/beep` | `ms=40..1500&freq=300..4000` | Phát tiếng bíp ngắn trên Buzzer. |

---

## 6. Hướng dẫn cài đặt & Vận hành

### Bước 1: Build firmware & Chạy Wokwi Simulator
```powershell
pio run -d lesson-04-care-rover
```
1. Mở [diagram.json](./diagram.json) trong VS Code.
2. Nhấn `F1` → chọn **`Wokwi: Start Simulator`** → bấm **Play**.
3. Chờ Terminal hiện `WiFi connected! IP: 10.13.37.2` và `HTTP API started on port 80`.

### Bước 2: Cài đặt Python Bridge (làm 1 lần)
```powershell
cd lesson-04-care-rover\bridge
python -m venv .venv
.\.venv\Scripts\pip install -r requirements.txt
copy .env.example .env
```

> [!NOTE]
> **Về Microphone & Loa trên Windows:**
> - **Loa / Tai nghe:** `edge-tts` + `pygame` tự phát ra thiết bị mặc định của Windows (tai nghe nếu đang đeo, hoặc loa laptop). Nếu vừa đeo tai nghe vừa muốn robot nói ra loa ngoài, vào **Windows Volume Mixer** chọn đầu ra riêng cho `python.exe`. Nếu muốn test im lặng hoàn toàn, đặt `VOICE_AUDIO_ENABLED=0` trong `.env` (phụ đề vẫn hiện đầy đủ trên Web).
> - **Microphone thật (tùy chọn):** Để Python thu giọng nói thật qua mic, cài thêm `pip install pyaudio` (nếu thiếu `PyAudio`, hệ thống vẫn chạy bình thường và bạn có thể gõ câu nói vào ô **Thử câu nói** trên Web Dashboard để test toàn bộ luồng format & điều khiển).

### Bước 3: Cấu hình `.env` & Khởi chạy
Điền `TELEGRAM_BOT_TOKEN` và `ALLOWED_CHAT_IDS` vào `bridge\.env` (nếu dùng Telegram), sau đó chạy:
```powershell
cd lesson-04-care-rover\bridge
.\.venv\Scripts\python app.py
```
Mở trình duyệt tại: **`http://localhost:5000`**

---

## 7. Kịch bản kiểm thử đề xuất

1. **Test Tuần tra Kiểm tra nhà:** Bấm nút xanh dương (**Kiem Tra**) trên Wokwi hoặc bấm **🔍 Tuần tra Cả nhà** trên Web → xem đường nét đứt `A*` vẽ trên bản đồ, Rover chạy qua `Cửa chính → Nhà bếp → Ban công → Trạm sạc` và gửi ảnh về Telegram.
2. **Test Chủ động hỏi ban đêm & Im lặng thông minh:** Kéo cảm biến `LDR` xuống tối (`DEM`) → bấm **Simulate motion** trên `PIR` → đèn LED sáng, loa hỏi nhẹ; nếu bạn **không nói gì** sau 6 giây, OLED chuyển `IM LANG NGHI` và không làm phiền.
3. **Test Format câu trả lời:** Nhập thử vào ô **Thử câu nói** trên Web:
   - `"Dẫn bà ra bếp"` → Rover tự bật đèn, vẽ đường `A*` tới `Nhà bếp`.
   - `"Nhắn cho con tối nay mẹ ngủ sớm"` → Format thành `Lời nhắn từ nhà: "Tối nay mẹ ngủ sớm"` và gửi thẳng lên Telegram.
4. **Test Vật cản sàn:** Khi Rover đang chạy trên bản đồ, kéo thanh trượt `HC-SR04` trên Wokwi xuống `< 25 cm` → bánh xe phanh ngay, OLED hiện mắt `X` cảnh báo, loa nhắc tránh vật cản.
5. **Test Giao tiếp 2 thế hệ:** Nhắn `/say Mẹ ơi 10 phút nữa con về ăn cơm` trên Telegram → loa ở nhà đọc to tiếng Việt và OLED hiện mặt cười.
