# Báo cáo công việc — Nâng cấp Bài 3: Tuần tra tự động (PATROL) & OpenCV Visual Servoing

## 1. Thông tin chung
- **Ngày thực hiện:** 2026-12-07
- **Hạng mục:** Bổ sung chế độ tuần tra tự động trên ESP32 và thuật toán thị giác máy tính (OpenCV Frame Differencing + P-Controller Visual Servoing) cho `lesson-03-telegram-camera`.
- **Người thực hiện:** Antigravity AI Assistant

## 2. Mục tiêu & Yêu cầu
- Tăng chiều sâu học tập cho Bài 3 về cả phần nhúng (FSM trên ESP32) và phần robotics/thị giác máy tính (vòng điều khiển phản hồi kín).
- Cho phép bật/tắt cả 2 tính năng mới từ Web Dashboard và Telegram Bot.

## 3. Chi tiết thay đổi
- **ESP32 Firmware ([sketch.ino](file:///c:/personal/nhúng/robotics/lesson-03-telegram-camera/sketch.ino)):**
  - Thêm chế độ **`PATROL`** (`updatePatrol`): tự động quét Pan qua lại `20° ↔ 160°` theo chu kỳ `45 ms` không chặn vòng lặp; khi PIR phát hiện chuyển động thì tự khóa góc tại chỗ (`patrolOn = false`) và hú còi nếu đang bật báo động.
  - Bổ sung endpoint `/api/patrol?on=1|0` và trường `"patrol"` trong `/api/status`, cập nhật hiển thị trên OLED.
- **Thị giác máy tính & Điều khiển ([camera.py](file:///c:/personal/nhúng/robotics/lesson-03-telegram-camera/bridge/camera.py), [hub.py](file:///c:/personal/nhúng/robotics/lesson-03-telegram-camera/bridge/hub.py), [esp32_client.py](file:///c:/personal/nhúng/robotics/lesson-03-telegram-camera/bridge/esp32_client.py)):**
  - Cài đặt thuật toán **OpenCV Frame Differencing** (`absdiff` + `GaussianBlur` + `threshold` + `findContours`) phát hiện vùng chuyển động lớn nhất, vẽ bounding box xanh, tâm lệch và crosshair lên khung hình.
  - Thêm bộ điều khiển **P-Controller (`_update_visual_tracking`)** tính sai số chuẩn hóa `(err_x, err_y)` với deadzone `0.14` và `Kp = 14.0`, tự gửi lệnh `dpan`, `dtilt` sang ESP32 mỗi `350 ms` để bám theo mục tiêu.
- **Giao diện Web & Telegram ([web.py](file:///c:/personal/nhúng/robotics/lesson-03-telegram-camera/bridge/web.py), [index.html](file:///c:/personal/nhúng/robotics/lesson-03-telegram-camera/bridge/static/index.html), [bot.py](file:///c:/personal/nhúng/robotics/lesson-03-telegram-camera/bridge/bot.py)):**
  - Thêm nút **🔄 Tuần tra** (`/api/patrol`, lệnh `/patrol`) và **🎯 Bám mục tiêu** (`/api/track`, lệnh `/track`).
- **Tài liệu ([README.md](file:///c:/personal/nhúng/robotics/lesson-03-telegram-camera/README.md)):** Cập nhật mô tả kiến trúc, API và lệnh Telegram.

## 4. Danh mục tệp đã chỉnh sửa
- [sketch.ino](file:///c:/personal/nhúng/robotics/lesson-03-telegram-camera/sketch.ino)
- [camera.py](file:///c:/personal/nhúng/robotics/lesson-03-telegram-camera/bridge/camera.py)
- [hub.py](file:///c:/personal/nhúng/robotics/lesson-03-telegram-camera/bridge/hub.py)
- [esp32_client.py](file:///c:/personal/nhúng/robotics/lesson-03-telegram-camera/bridge/esp32_client.py)
- [web.py](file:///c:/personal/nhúng/robotics/lesson-03-telegram-camera/bridge/web.py)
- [index.html](file:///c:/personal/nhúng/robotics/lesson-03-telegram-camera/bridge/static/index.html)
- [bot.py](file:///c:/personal/nhúng/robotics/lesson-03-telegram-camera/bridge/bot.py)
- [README.md](file:///c:/personal/nhúng/robotics/lesson-03-telegram-camera/README.md)

## 5. Kết quả kiểm thử & xác minh
- **Build firmware (`pio run -d lesson-03-telegram-camera`):** `[SUCCESS]` (`84.32s`, RAM `16.0%`, Flash `78.9%`).
- **Kiểm thử Python (OpenCV + P-Controller):** `py_compile` toàn bộ file `.py` pass; thuật toán phát hiện chuyển động trên simulated feed trả về `target_box` và `target_error` hợp lệ; bộ điều khiển P tính ra `dpan: 8, dtilt: 7` khi mô phỏng mục tiêu lệch tâm.

## 6. Tồn đọng & Đề xuất tiếp theo
- Khởi động lại Wokwi Simulator để nạp firmware mới và chạy lại `bridge/app.py` để trải nghiệm trực tiếp 2 chế độ **Tuần tra** và **Bám mục tiêu**.
