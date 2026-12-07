# Báo cáo công việc: Cài đặt PlatformIO & Cấu hình Wokwi Simulator cho VS Code

## 1. Thông tin chung
- **Ngày thực hiện:** 2026-12-07
- **Hạng mục:** Thiết lập môi trường biên dịch PlatformIO và cấu hình mô phỏng Wokwi trong VS Code cho bài học `lesson-01-obstacle-avoidance`
- **Người thực hiện:** Antigravity

## 2. Mục tiêu & Yêu cầu
- Cho phép biên dịch trực tiếp `sketch.ino` tại local ra `firmware.bin` và `firmware.elf` cho bo mạch ESP32 DevKit (`esp32dev`).
- Cấu hình `wokwi.toml` để extension **Wokwi Simulator** trong VS Code có thể nạp firmware và chạy mô phỏng mạch `diagram.json` ngay trong IDE.

## 3. Chi tiết thay đổi
- **Cài đặt công cụ:** Cài đặt `platformio` (`6.2.0`) qua `pip` và tải đầy đủ toolchain/framework `espressif32@9.0.0` (`framework-arduinoespressif32@4.40000.0`, `ESP32Servo@6.0.0`, `Adafruit SSD1306@2.5.18`, `Adafruit GFX Library@2.0.0`, `Adafruit BusIO@1.17.4`).
- **Cấu hình PlatformIO:** Tạo `lesson-01-obstacle-avoidance/platformio.ini` trỏ `src_dir = .` để biên dịch trực tiếp `sketch.ino` mà không làm thay đổi cấu trúc tương thích Wokwi Web.
- **Cấu hình Wokwi VS Code:** Tạo `lesson-01-obstacle-avoidance/wokwi.toml` trỏ tới `.pio/build/esp32dev/firmware.bin` và `.pio/build/esp32dev/firmware.elf`.
- **Quản lý mã nguồn:** Tạo `.gitignore` ở thư mục gốc để bỏ qua thư mục build `.pio/` và cache `.vscode/`.

## 4. Danh mục tệp đã chỉnh sửa / tạo mới
- [platformio.ini](file:///c:/personal/nhúng/robotics/lesson-01-obstacle-avoidance/platformio.ini)
- [wokwi.toml](file:///c:/personal/nhúng/robotics/lesson-01-obstacle-avoidance/wokwi.toml)
- [.gitignore](file:///c:/personal/nhúng/robotics/.gitignore)

## 5. Kết quả kiểm thử & xác minh
- **Lệnh chạy:** `pio run -d lesson-01-obstacle-avoidance`
- **Kết quả:** Thành công (`[SUCCESS] Took 348.56 seconds`)
  - RAM: `7.7%` (`25252 / 327680 bytes`)
  - Flash: `25.5%` (`333959 / 1310720 bytes`)
  - Đã tạo `firmware.elf` và `firmware.bin` trong `.pio/build/esp32dev/`.

## 6. Tồn đọng & Đề xuất tiếp theo
- Người dùng cần kích hoạt License Wokwi miễn phí trong VS Code (**Request a New Wokwi License** → **Enter License Key**), sau đó mở [diagram.json](file:///c:/personal/nhúng/robotics/lesson-01-obstacle-avoidance/diagram.json) hoặc chạy lệnh `Wokwi: Start Simulator` để bắt đầu mô phỏng.
