# Chạy và hồi quy bộ testcase đã duyệt

Khởi động API và worker theo [hướng dẫn generation](generation-v1.md). Bước sinh vẫn chỉ cần file OpenAPI. Khi muốn chạy ca, chuẩn bị một backend thử nghiệm và một file profile tên `<môi-trường>.json`.

Thư mục mặc định là `tool/data/generation/environments/`. Nếu API và worker dùng thư mục lưu trữ khác, đặt profile bên dưới `generation/environments/` của thư mục đó, hoặc cấu hình `APITEST_RUNTIME_PROFILES_DIR` trỏ đến một thư mục chung.

```json
{
  "base_url": "http://127.0.0.1:5000",
  "allowed_origins": ["http://127.0.0.1:5000"],
  "allowed_ips": ["127.0.0.1"],
  "probe_path": "/health",
  "allow_writes": false,
  "max_cases": 20,
  "request_budget": 21,
  "fixtures": {}
}
```

Đổi `probe_path` thành đường dẫn GET có thể kiểm tra kết nối trên API của bạn. Ví dụ QAirline có thể dùng `/api/airports`. Điền biến testcase theo tên và kiểu trong `fixtures`. Nếu cần bearer auth, đặt `auth_env` thành tên biến môi trường worker, với giá trị dạng `Bearer ...`. Khi yêu cầu kiểm chứng auth trong preflight, thêm `auth_probe_path` và `auth_required: true`. Bật `allow_writes` sau khi xác nhận backend và dữ liệu là môi trường thử nghiệm phù hợp. Worker kiểm URL và IP theo allowlist trước khi gửi request, đồng thời dùng cơ chế timeout và giới hạn response của executor.

1. Sinh testcase rồi xác nhận expected của các ca cần chạy.
2. Chọn ca và môi trường trong **Thực thi testcase**, rồi nhấn **Chạy**.
3. Mở lượt thực thi để xem status thực tế, assertion, verdict và file báo cáo JSON. Ca chưa duyệt có verdict `UNKNOWN`. Thiếu dữ liệu, preflight không sẵn sàng hoặc giới hạn môi trường làm ca `BLOCKED`. Lỗi truyền nhận được ghi `ERROR`.
4. Nhấn **Chạy hồi quy** ở một lượt đã hoàn tất. Tool giữ nguyên revision testcase và assertion của lượt gốc. Profile được đọc ở thời điểm enqueue lượt mới, và báo cáo ghi môi trường, URL và digest cấu hình để bạn đối chiếu. Việc tạo dữ liệu trạng thái mới giữa hai lượt vẫn thuộc môi trường thử nghiệm.

Bản này chạy ca đơn request, hỗ trợ tham số vô hướng và JSON body trong phạm vi generator. Runtime hỗ trợ bearer token qua profile với các ca khai báo bearer. Chuỗi phụ thuộc và setup/cleanup tự động thuộc phạm vi sau P3.
