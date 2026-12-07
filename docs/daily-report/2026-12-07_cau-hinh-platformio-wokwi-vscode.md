# Báo cáo công việc — Cấu hình PlatformIO & Wokwi Simulator trong VS Code

## 1. Thông tin chung
- **Ngày thực hiện:** 2026-12-07
- **Hạng mục:** Thiết lập môi trường biên dịch ESP32 (PlatformIO) và mô phỏng Wokwi Simulator trực tiếp trong VS Code cho bài học `lesson-01-obstacle-avoidance`.
- **Người thực hiện:** Antigravity AI Assistant

## 2. Mục tiêu & Yêu cầu
- Cho phép biên dịch trực tiếp mã nguồn `sketch.ino` tại máy cục bộ bằng PlatformIO CLI.
- Tạo cấu hình `wokwi.toml` để extension **Wokwi Simulator** trong VS Code đọc được file `.bin` và `.elf` sau khi build.
- Loại trừ thư mục build tạm (`.pio/`) và file cache IDE khỏi Git thông qua `.gitignore`.

## 3. Chi tiết thay đổi
- **Cấu hình build (PlatformIO):**
  - Cài đặt `platformio` (`6.2.0`) qua `pip`.
  - Tạo [platformio.ini](file:///c:/personal/nhúng/robotics/lesson-01-obstacle-avoidance/platformio.ini) với `src_dir = .`, board `esp32dev` (`espressif32`, framework `arduino`), baudrate `115200` và các thư viện `ESP32Servo`, `Adafruit SSD1306`, `Adafruit GFX Library`.
- **Cấu hình mô phỏng (Wokwi):**
  - Tạo [wokwi.toml](file:///c:/personal/nhúng/robotics/lesson-01-obstacle-avoidance/wokwi.toml) trỏ tới `.pio/build/esp32dev/firmware.bin` và `.pio/build/esp32dev/firmware.elf`.
- **Quản lý mã nguồn:**
  - Tạo [.gitignore](file:///c:/personal/nhúng/robotics/.gitignore) bỏ qua `.pio/` và các file tạm của VS Code C/C++.

## 4. Danh mục tệp đã chỉnh sửa / tạo mới
- [platformio.ini](file:///c:/personal/nhúng/robotics/lesson-01-obstacle-avoidance/platformio.ini)
- [wokwi.toml](file:///c:/personal/nhúng/robotics/lesson-01-obstacle-avoidance/wokwi.toml)
- [.gitignore](file:///c:/personal/nhúng/robotics/.gitignore)

## 5. Kết quả kiểm thử & xác minh
- **Lệnh build:** `pio run -d lesson-01-obstacle-avoidance`
- **Kết quả:** Thành công (`[SUCCESS]`, exit code `0`, thời gian `356.77s`).
- **Tài nguyên firmware:**
  - RAM: `7.7%` (`25252 / 327680 bytes`)
  - Flash: `25.5%` (`333959 / 1310720 bytes`)
  - Đã tạo `.pio\build\esp32dev\firmware.elf` và `.pio\build\esp32dev\firmware.bin`.

## 6. Tồn đọng & Đề xuất tiếp theo
- Người dùng cần kích hoạt License miễn phí cho extension **Wokwi Simulator** trong VS Code (**Request a New Wokwi License** → **Enter License Key**), sau đó mở [diagram.json](file:///c:/personal/nhúng/robotics/lesson-01-obstacle-avoidance/diagram.json) hoặc chạy lệnh `Wokwi: Start Simulator` để bắt đầu mô phỏng.
- Mỗi khi sửa [sketch.ino](file:///c:/personal/nhúng/robotics/lesson-01-obstacle-avoidance/sketch.ino), chạy lại `pio run -d lesson-01-obstacle-avoidance` trước khi chạy mô phỏng.
