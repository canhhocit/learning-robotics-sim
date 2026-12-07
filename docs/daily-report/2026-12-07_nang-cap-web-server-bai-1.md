# Báo cáo công việc — Nâng cấp Bài 1 với Wi-Fi Web Server & Web Dashboard

## 1. Thông tin chung
- **Ngày thực hiện:** 2026-12-07
- **Hạng mục:** Nâng cấp `lesson-01-obstacle-avoidance` tích hợp Wi-Fi Web Server, giao diện điều khiển Web/Mobile responsive và chế độ `AUTO` / `MANUAL`.
- **Người thực hiện:** Antigravity AI Assistant

## 2. Mục tiêu & Yêu cầu
- Giữ nguyên logic tự hành tránh vật cản (FSM) của Bài 1 làm chế độ `AUTO`.
- Bổ sung Web Server trên cổng `80` cho phép theo dõi thông số realtime, chuyển chế độ `AUTO` ↔ `MANUAL`, lái tay (Tiến/Lùi/Trái/Phải/Dừng) và chỉnh ngưỡng khoảng cách từ trình duyệt PC hoặc điện thoại.
- Cấu hình port forwarding trên Wokwi để truy cập trực tiếp qua `http://localhost:8180`.

## 3. Chi tiết thay đổi
- **Firmware ESP32 ([sketch.ino](file:///c:/personal/nhúng/robotics/lesson-01-obstacle-avoidance/sketch.ino)):**
  - Tích hợp `WiFi.h` và `WebServer.h`: tự kết nối `Wokwi-GUEST` (trên Wokwi) và tự động fallback sang chế độ Wi-Fi AP (`ESP32-Robot-AP` / `12345678`) nếu không kết nối được sau `6s` (hữu ích khi dùng mạch thật).
  - Thêm giao diện Web Dashboard (`INDEX_HTML`) tối ưu cho cả màn hình PC và điện thoại, tự cập nhật mỗi `250 ms` qua `/api/status`.
  - Bổ sung các endpoint HTTP: `/api/status`, `/api/mode`, `/api/cmd`, `/api/config`.
  - Cập nhật màn hình OLED hiển thị thêm chế độ (`AUTO`/`MANUAL`) và địa chỉ IP.
- **Cấu hình mô phỏng ([wokwi.toml](file:///c:/personal/nhúng/robotics/lesson-01-obstacle-avoidance/wokwi.toml)):**
  - Thêm `[[net.forward]]` chuyển tiếp `localhost:8180` → `target:80`.
- **Tài liệu ([README.md](file:///c:/personal/nhúng/robotics/lesson-01-obstacle-avoidance/README.md)):**
  - Cập nhật sơ đồ kiến trúc phần mềm và hướng dẫn sử dụng Web Dashboard.

## 4. Danh mục tệp đã chỉnh sửa
- [sketch.ino](file:///c:/personal/nhúng/robotics/lesson-01-obstacle-avoidance/sketch.ino)
- [wokwi.toml](file:///c:/personal/nhúng/robotics/lesson-01-obstacle-avoidance/wokwi.toml)
- [README.md](file:///c:/personal/nhúng/robotics/lesson-01-obstacle-avoidance/README.md)

## 5. Kết quả kiểm thử & xác minh
- **Lệnh build:** `pio run -d lesson-01-obstacle-avoidance`
- **Kết quả:** Thành công (`[SUCCESS]`, exit code `0`, thời gian `100.91s`).
- **Tài nguyên firmware:**
  - RAM: `16.0%` (`52356 / 327680 bytes`)
  - Flash: `79.8%` (`1045459 / 1310720 bytes`)
  - Đã tạo `.pio\build\esp32dev\firmware.bin` và `.pio\build\esp32dev\firmware.elf`.

## 6. Tồn đọng & Đề xuất tiếp theo
- Chưa chạy kiểm thử tương tác trực tiếp trên giao diện trình duyệt Wokwi trong phiên này (cần người dùng kích hoạt License Wokwi, bấm Play trên `diagram.json` và truy cập `http://localhost:8180`).
