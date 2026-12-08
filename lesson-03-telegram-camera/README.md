# Bài 3: Camera giám sát xoay 2 trục + OpenCV Tracking + Telegram Bot

Hệ thống giám sát & tự động hóa kết hợp **ESP32 (Wokwi)**, **Webcam Laptop (OpenCV)**, **Web Dashboard** và **Telegram Bot** — chạy đầy đủ luồng điều khiển và cảnh báo thực tế mà không cần phần cứng rời.

---

## 1. Kiến trúc tổng thể & Đặc tả kỹ thuật

```mermaid
flowchart LR
    subgraph Wokwi["Wokwi Simulator (ESP32)"]
        ESP["ESP32 Firmware<br/>(Port 80 → localhost:8180)"]
        ESP --> Servo["2x Servo Pan/Tilt<br/>(GPIO 13, 14)"]
        PIR["Cảm biến PIR<br/>(GPIO 27)"] --> ESP
        ESP --> Out["LED REC/Motion,<br/>Buzzer, OLED"]
    end

    subgraph PC["Python Bridge: bridge/app.py"]
        Hub["RobotHub<br/>(Poll ESP32 0.4s)"]
        Cam["OpenCV Camera<br/>(Mirror + PTZ + Motion)"]
        Web["Flask Web UI<br/>(localhost:5000)"]
        Bot["Telegram Bot<br/>(Long Polling)"]
        Hub <--> Cam
        Web <--> Hub
        Bot <--> Hub
    end

    Hub <-->|HTTP REST| ESP
    Bot <-->|Internet| TG["Telegram App"]
    Browser["Trình duyệt"] <--> Web
```

### 1.1. Phạm vi trách nhiệm: Phần cứng (ESP32) vs Phần mềm (Python Bridge)

| Phạm vi | Chạy ở đâu | Đảm nhiệm những gì |
| :--- | :--- | :--- |
| **Phần cứng / Firmware** | **ESP32 (Wokwi)** ([sketch.ino](./sketch.ino)) | • Điều khiển xung PWM xoay mượt **2 Servo** (Pan `GPIO 13`, Tilt `GPIO 14`).<br>• Chạy chế độ **Tuần tra (`PATROL`)** quét qua lại `20° ↔ 160°` bằng `millis()`.<br>• Đọc tín hiệu **cảm biến PIR** (`GPIO 27`, chống nhiễu `50 ms`), khóa góc tuần tra khi PIR kích hoạt.<br>• Bật/tắt **LED đỏ (`REC`)**, **LED vàng (`Motion`)**, phát còi **Buzzer** (`GPIO 25`), hiển thị thông số lên **OLED I2C**.<br>• Mở **HTTP REST API** (cổng `80` → `localhost:8180`). |
| **Phần mềm / Bridge** | **Máy tính (Python)** ([bridge/](./bridge)) | • Đọc luồng video từ **webcam laptop**, lật gương (`CAMERA_MIRROR`) và cắt/dịch khung hình giả lập xoay (`DIGITAL_PTZ`).<br>• Chạy thuật toán **OpenCV Frame Differencing** để phát hiện vùng chuyển động và tính sai số lệch tâm.<br>• Chạy vòng điều khiển **P-Controller (`Auto-Track`)** gửi lệnh `dpan`/`dtilt` sang ESP32.<br>• Lưu ảnh chụp (`snapshots/`), phục vụ **Web Dashboard** (`localhost:5000`) và **Telegram Bot** (`long polling`, bảo mật `ALLOWED_CHAT_IDS`). |

> [!NOTE]
> **Cảm biến PIR là gì?**
> **PIR** (*Passive Infrared Sensor* — Cảm biến hồng ngoại thụ động, ngoài thực tế thường là module **HC-SR501**) là cảm biến chuyên dùng để phát hiện chuyển động của người hoặc động vật. Nó **không phát tia ra ngoài** mà chỉ đo sự thay đổi bức xạ nhiệt hồng ngoại trong vùng quét; khi có người đi qua, chân `OUT` xuất mức cao (`HIGH` / `3.3V`) trong vài giây rồi tự về `LOW`. Khác với cảm biến siêu âm `HC-SR04` (đo khoảng cách `cm`), PIR chỉ trả lời **Có / Không** có chuyển động — tiêu thụ rất ít điện nên thường dùng làm cảm biến canh gác 24/7.

### 1.2. Chi tiết các tệp nguồn

| Thành phần | Tệp nguồn | Nhiệm vụ chính |
| :--- | :--- | :--- |
| **ESP32 Firmware** | [sketch.ino](./sketch.ino) | Điều khiển 2 servo mượt (`1° / 15 ms`), FSM Tuần tra (`PATROL`), đọc cảm biến PIR chống nhiễu `50 ms`, còi Buzzer, LED trạng thái, màn hình OLED và mở REST API HTTP. |
| **Camera & OpenCV** | [bridge/camera.py](./bridge/camera.py) | Đọc webcam laptop (tự fallback sang ảnh mô phỏng nếu không có cam), lật gương ngang (`CAMERA_MIRROR`), cắt/dịch khung hình theo góc servo (`DIGITAL_PTZ`), phát hiện vùng chuyển động (**Frame Differencing**) và vẽ khung xanh `MOTION TARGET`. |
| **Trung tâm điều phối** | [bridge/hub.py](./bridge/hub.py) | Poll ESP32 mỗi `0.4s`, đồng bộ góc PTZ, phát hiện sự kiện từ **PIR** và **Camera OpenCV**, chạy vòng điều khiển kín **P-Controller (Visual Servoing)**, lưu ảnh chụp vào `snapshots/`. |
| **Web Dashboard** | [bridge/web.py](./bridge/web.py), [index.html](./bridge/static/index.html) | Hiển thị video realtime (`/frame.jpg`), D-Pad xoay 4 hướng + phím mũi tên, thanh trượt góc, bật/tắt Cam / Báo động / Tuần tra / Bám mục tiêu, nhật ký sự kiện. |
| **Telegram Bot** | [bridge/bot.py](./bridge/bot.py) | Điều khiển từ xa qua Internet bằng **long polling**, bảng nút inline, gửi ảnh theo yêu cầu (`/photo`), nhận cảnh báo xâm nhập tự động kèm ảnh; bảo mật theo whitelist `ALLOWED_CHAT_IDS`. |

---

### 1.2. Đặc tả chức năng (Functional Specification)

| Mã | Tên chức năng | Tác nhân / Kích hoạt | Luồng xử lý & Ràng buộc | Kết quả đầu ra |
| :--- | :--- | :--- | :--- | :--- |
| **FR-01** | **Điều khiển xoay 2 trục (Pan/Tilt)** | Người dùng (Web D-Pad / Slider / Phím mũi tên; Telegram `/pan`, `/tilt`, nút ⬅️➡️⬆️⬇️) | Giới hạn góc an toàn: `Pan ∈ [0°, 180°]`, `Tilt ∈ [20°, 160°]`. Tự động thoát chế độ `PATROL` nếu đang bật. ESP32 dịch chuyển mượt `1° / 15 ms`. | 2 Servo trên Wokwi quay đúng góc; vùng cắt `DIGITAL_PTZ` trên video dịch theo; OLED & Web/Telegram cập nhật góc mới. |
| **FR-02** | **Đưa camera về tâm (`Center`)** | Người dùng (Nút 🎯 trên Web/Telegram hoặc lệnh `/center`) | Hủy `PATROL`, đặt góc mục tiêu `Pan = 90°`, `Tilt = 90°`. | 2 Servo quay về giữa `(90°, 90°)` và khung nhìn về chính giữa. |
| **FR-03** | **Bật / Tắt Camera & Xem trực tiếp** | Người dùng (Web `Bật/Tắt camera`; Telegram `/cam_on`, `/cam_off`, nút 📷) | Python mở webcam OpenCV (fallback sang khung hình mô phỏng nếu không thấy cam), áp dụng `CAMERA_MIRROR` và `DIGITAL_PTZ`, đồng bộ bật/tắt LED đỏ `REC` (`GPIO 26`) trên ESP32. | Web hiển thị video `/frame.jpg` (~15 fps) kèm ngày giờ, góc, chữ `REC`; khi tắt hiển thị `CAMERA OFF`. |
| **FR-04** | **Chụp ảnh theo yêu cầu** | Người dùng (Web `Chụp ảnh`; Telegram `/photo` hoặc nút 📸) | Nếu camera đang tắt, hệ thống tự bật tạm webcam (~0.6s cân bằng sáng), chụp 1 frame JPEG rồi tự tắt lại. Lưu file vào `bridge/snapshots/`. | Web hiển thị ảnh vừa chụp + link tải về; Telegram nhận ảnh trực tiếp; ghi nhật ký `photo`. |
| **FR-05** | **Tuần tra tự động (`PATROL`)** | Người dùng (Web `Tuần tra`; Telegram `/patrol` hoặc nút 🔄) | Khi bật, tắt `Auto-Track`. ESP32 tự quét `Pan` qua lại `20° ↔ 160°` mỗi `45 ms` không chặn vòng lặp (`millis()`). | Servo Pan đảo qua lại liên tục; OLED hiện chữ `PAT`; Web/Telegram hiện trạng thái Tuần tra `BẬT`. |
| **FR-06** | **Cảnh báo từ cảm biến PIR** | Cảm biến PIR (`GPIO 27` mức `HIGH`, nút `Simulate motion` trên Wokwi) | ESP32 chống nhiễu `50 ms`, tăng `motionSeq`, sáng LED vàng (`GPIO 33`). Nếu đang `PATROL` → tự khóa góc tại chỗ. Nếu `armed = true` → kêu Buzzer `200 ms` và Python gửi ảnh kèm cảnh báo về Telegram (cooldown `ALERT_COOLDOWN_SEC`). | LED vàng sáng, còi kêu (khi `armed`), góc bị khóa nếu đang tuần tra, Telegram nhận ảnh cảnh báo `(PIR #...)`. |
| **FR-07** | **Phát hiện xâm nhập tự động qua Camera** | OpenCV trên Python khi **Camera** & **Báo động (`armed`)** đều đang bật | OpenCV phát hiện vùng chuyển động `> 1200 px²` trong `>= 2` chu kỳ liên tiếp (cooldown `10s`): tự tắt `PATROL` (khóa góc), gọi `GET /api/beep?ms=300` lên ESP32, chụp ảnh có khung xanh `MOTION TARGET`. | Còi ESP32 kêu, tuần tra dừng khóa góc, Telegram tự động nhận ảnh đã khoanh vùng `(Camera OpenCV)` mà không cần bấm PIR. |
| **FR-08** | **Tự bám mục tiêu (`Auto-Track`)** | Người dùng (Web `Bám mục tiêu`; Telegram `/track` hoặc nút 🎯) | Tự bật Camera nếu đang tắt và tắt `PATROL`. Mỗi `280 ms`, bộ điều khiển P (`Kp = 28.0`, `deadzone = 0.08`) tính độ lệch `(err_x, err_y)` và gửi `dpan`, `dtilt` sang ESP32. | Servo trên Wokwi tự động xoay đuổi theo người/vật di chuyển trước webcam để giữ mục tiêu ở giữa khung hình. |
| **FR-09** | **Bật / Tắt Báo động & Bảo mật Bot** | Người dùng (Web `Báo động`; Telegram `/arm`, `/disarm`, nút 🛡) | Tắt báo động (`armed = false`) sẽ chặn còi Buzzer và chặn gửi cảnh báo tự động (cả PIR lẫn Camera). Telegram Bot chỉ thực thi lệnh từ các Chat ID trong `ALLOWED_CHAT_IDS`. | Người lạ nhắn bot bị từ chối kèm thông báo Chat ID; khi tắt báo động không bị spam tin nhắn/còi. |

---

### 1.3. Sơ đồ trạng thái & Thuật toán

#### A. Chế độ Tuần tra trên ESP32 (`PATROL` FSM)
```mermaid
stateDiagram-v2
    [*] --> MANUAL
    MANUAL --> PATROL: "GET /api/patrol?on=1"
    PATROL --> PATROL: "Mỗi 45 ms: targetPan ± 1° (20° ↔ 160°)"
    PATROL --> LOCKED: "PIR phát hiện chuyển động (HIGH)"
    LOCKED --> MANUAL: "Khóa góc + Buzzer 200 ms (nếu armed=true)"
    PATROL --> MANUAL: "Nhận /api/move hoặc /api/center"
```

#### B. Phát hiện chuyển động & Tự bám mục tiêu (OpenCV Visual Servoing)
1. **Tách nền chuyển động (`_detect_motion`):**
   - Chuyển ảnh sang thang độ xám (`GRAY`) và làm mờ `GaussianBlur(15x15)`.
   - Tính sai lệch `absdiff` giữa khung hình hiện tại và nền thích nghi (`94% nền cũ + 6% khung mới`).
   - Nhị phân hóa (`threshold = 18`), giãn nở (`dilate`), tìm đường bao lớn nhất có diện tích `> 1200 px²`.
   - Tính sai số chuẩn hóa `(err_x, err_y)` trong khoảng `[-1.0, +1.0]` so với tâm khung hình.
2. **Vòng điều khiển P-Controller (`_update_visual_tracking`):**
   - Chu kỳ cập nhật: `280 ms`, vùng chết (`deadzone`): `0.08` (`8%` quanh tâm để tránh rung giật).
   - Công thức điều khiển:
     - `dpan = clamp(round(28 * err_x), -18, 18)`
     - `dtilt = clamp(round(-28 * err_y), -18, 18)`
   - Gửi `dpan`, `dtilt` sang ESP32 để 2 servo tự xoay đưa mục tiêu về tâm màn hình.
3. **Cảnh báo xâm nhập tự động từ Camera (`_check_camera_intrusion`):**
   - Khi **Báo động (`armed`)** và **Camera** đều đang bật: nếu OpenCV phát hiện mục tiêu `>= 2` chu kỳ liên tiếp (cooldown `10s`):
     1. Tự tắt `PATROL` (khóa góc nhìn).
     2. Gọi `GET /api/beep?ms=300` để **ESP32 hú còi Buzzer**.
     3. Chụp ảnh (có khung xanh khoanh mục tiêu) và gửi cảnh báo về Telegram.

---

### 1.4. Phần cứng & Pinout trên ESP32

| Linh kiện | Chân ESP32 | Thông số / Chức năng |
| :--- | :--- | :--- |
| Servo Pan (ngang) | `GPIO 13` | `0° – 180°`, mặc định `90°`, bước mượt `1° / 15 ms` |
| Servo Tilt (dọc) | `GPIO 14` | `20° – 160°`, mặc định `90°`, bước mượt `1° / 15 ms` |
| Cảm biến PIR (`OUT`) | `GPIO 27` | Nguồn `3V3`, chống nhiễu `50 ms`, mức `HIGH` khi có người |
| LED đỏ (`REC`) | `GPIO 26` | Qua điện trở `220Ω`, sáng khi bật camera |
| LED vàng (`Motion`) | `GPIO 33` | Qua điện trở `220Ω`, sáng khi PIR ở mức `HIGH` |
| Còi `Buzzer` | `GPIO 25` | Tần số `1500 Hz`, kêu khi PIR/Camera báo động (`armed = true`) |
| OLED `SSD1306` | `SDA 21` / `SCL 22` | I2C `0x3C`, hiển thị IP, Pan/Tilt, CAM/ARM/PAT, `Motion` |

---

### 1.5. Đặc tả REST API của ESP32 (`http://localhost:8180`)

| Endpoint | Tham số | Mô tả |
| :--- | :--- | :--- |
| `GET /api/status` | — | Trả về JSON trạng thái: `ip`, `pan`, `tilt`, `targetPan`, `targetTilt`, `camOn`, `armed`, `patrol`, `motion`, `motionSeq`, `motionCount`, `uptimeMs`. |
| `GET /api/move` | `pan`, `tilt`, `dpan`, `dtilt` | Xoay tới góc tuyệt đối (`pan`/`tilt`) hoặc xoay tương đối (`dpan`/`dtilt`). Tự thoát `PATROL`. |
| `GET /api/center` | — | Đưa 2 servo về giữa `(90°, 90°)`. Tự thoát `PATROL`. |
| `GET /api/cam` | `on=1\|0` | Bật/tắt đèn báo `REC` trên mạch. |
| `GET /api/arm` | `on=1\|0` | Bật/tắt chế độ báo động (`armed`). |
| `GET /api/patrol` | `on=1\|0` | Bật/tắt chế độ tuần tra tự động `PATROL`. |
| `GET /api/beep` | `ms=50..1500` | Kích hoạt còi `Buzzer` trên ESP32 (chỉ kêu khi `armed = true`). |

---

## 2. Hướng dẫn cài đặt & Vận hành

### Bước 1: Build firmware & Chạy Wokwi Simulator
```powershell
pio run -d lesson-03-telegram-camera
```
1. Mở [diagram.json](./diagram.json) trong VS Code.
2. Nhấn `F1` → chọn **`Wokwi: Start Simulator`** → bấm nút **Play** màu xanh.
3. Chờ Terminal hiện `WiFi connected! IP: 10.13.37.2` và `HTTP API started on port 80`.

### Bước 2: Cài đặt Python Bridge (chỉ làm 1 lần)
```powershell
cd lesson-03-telegram-camera\bridge
python -m venv .venv
.\.venv\Scripts\pip install -r requirements.txt
copy .env.example .env
```

### Bước 3: Cấu hình `.env` & Bot Telegram
1. Chat với **@BotFather** trên Telegram → gõ `/newbot` → lấy **Bot Token**.
2. Mở `bridge\.env` và điền các biến cấu hình:

| Biến môi trường | Giá trị mẫu | Ý nghĩa |
| :--- | :--- | :--- |
| `TELEGRAM_BOT_TOKEN` | `123456:ABC...` | Token từ `@BotFather`. Để trống nếu chỉ chạy Web. |
| `ALLOWED_CHAT_IDS` | `7370342275` | Danh sách Chat ID được phép điều khiển (cách nhau dấu phẩy). |
| `ESP32_URL` | `http://localhost:8180` | Địa chỉ ESP32 (trên mạch thật đổi thành IP LAN trên OLED). |
| `CAMERA_SOURCE` | `0` hoặc `http://...` | `0` = webcam laptop, hoặc dán link IP Webcam từ điện thoại (`http://192.168.1.xx:8080/video`). |
| `DIGITAL_PTZ` | `1` | `1` = cắt/dịch ảnh theo servo; `0` = tắt khi gắn servo thật. |
| `CAMERA_MIRROR` | `1` | `1` = lật gương trái–phải; `0` = giữ nguyên ảnh thô. |
| `WEB_HOST` / `WEB_PORT` | `127.0.0.1` / `5000` | Đổi `WEB_HOST=0.0.0.0` nếu muốn mở trên điện thoại cùng Wi-Fi. |
| `ALERT_COOLDOWN_SEC` | `10` | Thời gian chờ tối thiểu giữa 2 lần gửi cảnh báo (giây). |

> [!IMPORTANT]
> Không bao giờ commit file `.env` lên Git (đã được loại trừ trong [`.gitignore`](../.gitignore)).

### Bước 4: Khởi chạy hệ thống
```powershell
cd lesson-03-telegram-camera\bridge
.\.venv\Scripts\python app.py
```
- Mở **Web Dashboard:** `http://localhost:5000`
- Mở **Telegram:** tìm bot của bạn, nhắn `/myid` (lần đầu) để lấy Chat ID điền vào `.env`, rồi khởi động lại `app.py`.

---

## 3. Hướng dẫn sử dụng các tính năng

### 3.1. Bảng lệnh Telegram

| Lệnh | Chức năng |
| :--- | :--- |
| `/control` | Mở bảng nút điều khiển trực quan (4 hướng, về giữa, chụp ảnh, cam, báo động, tuần tra, bám mục tiêu). |
| `/status` | Xem góc servo, trạng thái camera, báo động, tuần tra, bám mục tiêu và bộ đếm PIR. |
| `/photo` | Chụp ảnh ngay lập tức (nếu camera đang tắt sẽ tự bật tạm để chụp rồi tắt lại). |
| `/cam_on`, `/cam_off` | Bật/tắt webcam. |
| `/arm`, `/disarm` | Bật/tắt chế độ báo động (ảnh hưởng cả còi ESP32 và cảnh báo Telegram). |
| `/patrol` | Bật/tắt chế độ tuần tra tự động trên ESP32. |
| `/track` | Bật/tắt chế độ tự bám mục tiêu bằng OpenCV. |
| `/pan <0-180>`, `/tilt <20-160>` | Xoay thẳng tới góc chỉ định. |
| `/center` | Đưa camera về giữa `(90°, 90°)`. |
| `/myid` | Hiển thị Chat ID của người gửi. |

### 3.2. Kịch bản kiểm thử đề xuất
1. **Kiểm tra xoay & Web/Telegram đồng bộ:** Bấm nút trên Web hoặc Telegram, quan sát 2 servo trên Wokwi quay theo và ảnh trên Web dịch chuyển tương ứng.
2. **Kiểm tra Tuần tra (`PATROL`) + PIR:** Bấm **🔄 Tuần tra** → servo Pan đảo qua lại `20° ↔ 160°`. Click vào cảm biến **PIR** trên Wokwi → bấm **Simulate motion** → servo khóa góc, còi kêu, ảnh gửi về Telegram.
3. **Kiểm tra OpenCV Auto-Track & Cảnh báo tự động:** Bật **📷 Bật camera** + **🛡 Báo động** + **🎯 Bám mục tiêu**, sau đó vẫy tay hoặc di chuyển trước webcam → khung xanh `MOTION TARGET` khóa mục tiêu, servo trên Wokwi xoay bám theo, ESP32 kêu còi và Telegram nhận ảnh khoanh vùng.

---

## 4. Xử lý sự cố & Chuyển sang mạch thật

| Hiện tượng | Nguyên nhân & Cách khắc phục |
| :--- | :--- |
| Web báo `ESP32 offline` | Wokwi chưa bấm Play, hoặc đang chạy Wokwi của bài khác chiếm cổng `8180`. |
| Video hiện `SIMULATED FEED` | Webcam bị app khác chiếm (Zoom/Meet) hoặc chưa bật quyền Camera trong Windows Settings (`Privacy → Camera`). |
| Bot báo `Query is too old` | Đã xử lý trong `bot.py` bằng cách xác nhận callback ngay lập tức; nếu gặp trên bản cũ hãy restart `app.py`. |
| Chạy trên mạch ESP32 thật | 1. Đổi `WIFI_SSID`/`WIFI_PASS` trong `sketch.ino` sang Wi-Fi nhà và nạp bằng `pio run -t upload`.<br>2. Đổi `ESP32_URL` trong `.env` thành IP hiện trên OLED.<br>3. Nếu gắn camera thật lên 2 servo, đặt `DIGITAL_PTZ=0` và `CAMERA_MIRROR=0`. |
