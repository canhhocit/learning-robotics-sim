---
trigger: always_on
---

# Quy ước Dự án Robotics (ESP32 Wokwi + Python Bridge)

Các quy tắc này áp dụng tự động cho mọi bài học mới và chỉnh sửa trong repository `robotics`:

## 1. Cập nhật `README.md` gốc & Trạng thái học
- Bảng lộ trình tại `README.md` luôn giữ cột **`Ghi nhận`** (ngày `YYYY-MM-DD` tạo bài học, xác minh theo `git log` hoặc ngày tạo thực tế).
- Quy tắc cột **`Trạng thái`**:
  - Bài học mới tạo / đang thực hành luôn đặt là **`Learning`**.
  - Chỉ chuyển trạng thái của bài cũ sang **`Sẵn sàng`** khi đã bắt đầu tạo bài học kế tiếp.

## 2. Tài liệu chi tiết cho từng bài (`lesson-XX-*/README.md`)
- Mỗi bài mới phải có `README.md` mô tả đầy đủ:
  1. Kiến trúc tổng thể (sơ đồ Mermaid) và phân chia trách nhiệm **ESP32 (Wokwi)** vs **Python Bridge**.
  2. Chi tiết các tệp nguồn, bảng **Pinout** trên ESP32, đặc tả **REST API**.
  3. Hướng dẫn cài đặt, biến môi trường `.env`, cách kéo cảm biến trên Wokwi và kịch bản kiểm thử.

## 3. Cổng Wokwi, Launcher `start.bat` & Cài đặt sẵn
- **Không dùng trùng cổng `localhost` giữa các bài:** Bài 3 dùng `8180`, Bài 4 dùng `8181`, các bài tiếp theo tăng dần (`8182`, `8183`...) trong `wokwi.toml`, `bridge/.env`, `bridge/.env.example` và `app.py`.
- Các bài có Python Bridge phải đặt entrypoint tại `lesson-XX-<ten>/bridge/app.py` để [`start.bat`](start.bat) ở thư mục gốc tự động nhận diện vào menu.
- Khi tạo bài mới có `bridge/`, chủ động tạo `.venv`, cài `requirements.txt` và copy `.env.example` thành `.env` để người dùng có thể chạy ngay.

## 4. Chất lượng Web UI, Python Bridge & Telegram
- **Non-blocking Web/Hub:** Lệnh HTTP gọi xuống ESP32 từ Web/Hub phải chạy bất đồng bộ (background thread) với `timeout <= 0.5s` và bỏ qua ngay nếu `esp_online == False`, tránh làm khựng giao diện Web.
- **Webcam trên Windows:** Ưu tiên `cv2.CAP_DSHOW` cho camera index số nguyên (kèm fallback), phân biệt rõ khung hình `ĐANG TẮT` với `MÔ PHỎNG`, và hiển thị badge trạng thái rõ trên Web.
- **Web UX:** Hỗ trợ phím `Enter` cho các ô nhập liệu, hiển thị phản hồi rõ khi thao tác thành công hoặc lỗi (ví dụ click trúng tường trên bản đồ).
- **Telegram Bot:** Luôn có `/help`, đăng ký menu lệnh qua `set_my_commands`, và giữ bảo mật theo `ALLOWED_CHAT_IDS`.

## 5. Git & Bảo mật
- Tuyệt đối không commit `.env`, `.venv/`, `.pio/`, `snapshots/` hay `docs/daily-report/` (đều đã nằm trong `.gitignore`).
- Trước khi `git push`, kiểm tra trạng thái remote (`git fetch` / `git pull --rebase` nếu cần) để tránh ghi đè hoặc xung đột với các thay đổi đã xóa/cập nhật trên GitHub.
