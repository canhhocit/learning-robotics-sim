# Báo cáo công việc — Khởi tạo Bài 2: Xe tự hành theo Lộ trình (Mission Planner & Bản đồ 2D)

## 1. Thông tin chung
- **Ngày thực hiện:** 2026-12-07
- **Hạng mục:** Xây dựng bài học `lesson-02-mission-planner` với kiến trúc Mission Queue, Dead Reckoning 2D, cảm biến an toàn HC-SR04 + Buzzer và Web Dashboard vẽ quỹ đạo 2D.
- **Người thực hiện:** Antigravity AI Assistant

## 2. Mục tiêu & Yêu cầu
- Cho phép lập trình chuỗi lệnh hành trình (`FWD`, `REV`, `LEFT`, `RIGHT`, `WAIT`, `BEEP`) ngay trên trình duyệt PC/điện thoại.
- Ước lượng vị trí `(X, Y, heading)` theo thời gian thực để vẽ quỹ đạo 2D lên HTML5 Canvas.
- Tự động tạm dừng an toàn (`PAUSED_OBS`) khi gặp vật cản `<= 20 cm` và chạy tiếp khi vật cản rời đi (`> 25 cm`).

## 3. Chi tiết thay đổi
- **Cấu hình build & mô phỏng:**
  - Tạo [platformio.ini](file:///c:/personal/nhúng/robotics/lesson-02-mission-planner/platformio.ini), [wokwi.toml](file:///c:/personal/nhúng/robotics/lesson-02-mission-planner/wokwi.toml) (`localhost:8180` → `target:80`), [libraries.txt](file:///c:/personal/nhúng/robotics/lesson-02-mission-planner/libraries.txt).
  - Tạo sơ đồ mạch [diagram.json](file:///c:/personal/nhúng/robotics/lesson-02-mission-planner/diagram.json) bổ sung thêm `wokwi-buzzer` tại `GPIO 25`.
- **Firmware & Giao diện Web:**
  - Tạo [sketch.ino](file:///c:/personal/nhúng/robotics/lesson-02-mission-planner/sketch.ino): Mission Executor (tối đa 16 bước), Dead Reckoning 2D, Web Server (`/api/status`, `/api/mission`, `/api/stop`, `/api/reset_map`), OLED hiển thị step & tọa độ.
  - Tạo [web_ui.h](file:///c:/personal/nhúng/robotics/lesson-02-mission-planner/web_ui.h): Giao diện Mission Builder + 2 mẫu có sẵn (*Chữ L*, *Hình Vuông*) + bản đồ quỹ đạo 2D Canvas.
- **Tài liệu:**
  - Tạo [README.md](file:///c:/personal/nhúng/robotics/lesson-02-mission-planner/README.md) mô tả kiến trúc, sơ đồ trạng thái và hướng dẫn chạy.

## 4. Danh mục tệp đã tạo
- [platformio.ini](file:///c:/personal/nhúng/robotics/lesson-02-mission-planner/platformio.ini)
- [wokwi.toml](file:///c:/personal/nhúng/robotics/lesson-02-mission-planner/wokwi.toml)
- [libraries.txt](file:///c:/personal/nhúng/robotics/lesson-02-mission-planner/libraries.txt)
- [diagram.json](file:///c:/personal/nhúng/robotics/lesson-02-mission-planner/diagram.json)
- [sketch.ino](file:///c:/personal/nhúng/robotics/lesson-02-mission-planner/sketch.ino)
- [web_ui.h](file:///c:/personal/nhúng/robotics/lesson-02-mission-planner/web_ui.h)
- [README.md](file:///c:/personal/nhúng/robotics/lesson-02-mission-planner/README.md)

## 5. Kết quả kiểm thử & xác minh
- **Lệnh build:** `pio run -d lesson-02-mission-planner`
- **Kết quả:** Thành công (`[SUCCESS]`, exit code `0`, thời gian `124.63s`).
- **Tài nguyên firmware:**
  - RAM: `16.0%` (`52508 / 327680 bytes`)
  - Flash: `79.9%` (`1047303 / 1310720 bytes`)
  - Đã tạo `.pio\build\esp32dev\firmware.bin` và `.pio\build\esp32dev\firmware.elf`.

## 6. Tồn đọng & Đề xuất tiếp theo
- Chưa chạy mô phỏng tương tác trên trình duyệt trong phiên này; người dùng mở `lesson-02-mission-planner/diagram.json`, bấm Play và truy cập `http://localhost:8180` để trải nghiệm.
