# Chạy và hồi quy bộ testcase đã duyệt

Khởi động API và worker theo [hướng dẫn generation](generation-v1.md). Bước sinh chỉ cần file OpenAPI. Khi backend thử nghiệm đã chạy, mở **Môi trường** trên UI để tạo hoặc sửa profile. Nhập Base URL và đường dẫn health, nhấn **Kiểm tra kết nối** để xem HTTP status, rồi lưu profile. Với QAirline local, dùng `http://127.0.0.1:5000` và `/api/airports`.

Profile được lưu trong `tool/data/generation/environments/` theo mặc định. Nếu API và worker dùng thư mục lưu trữ khác, đặt profile bên dưới `generation/environments/` của thư mục đó, hoặc cấu hình `APITEST_RUNTIME_PROFILES_DIR` trỏ đến một thư mục chung. Có thể tạo profile thủ công theo mẫu sau.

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

Có thể lưu Bearer token bằng UI, hoặc dùng `auth_env` trong file profile để tham chiếu biến môi trường worker có giá trị dạng `Bearer ...`. Token nhập trên UI nằm trong file profile cục bộ được tạo với quyền đọc/ghi của chủ file. Báo cáo và bản chụp lượt chạy dùng dữ liệu đã loại bỏ token. Thêm đường dẫn kiểm tra xác thực khi cần xác nhận token bằng một GET riêng. Worker kiểm URL và IP theo allowlist trước khi gửi request, đồng thời áp dụng timeout và giới hạn response của executor.

1. Sinh testcase rồi xác nhận expected của các ca cần chạy.
2. Chọn ca và môi trường trong **Thực thi**, xem method, URL và tham số. Điền các biến như `id` cho từng ca rồi nhấn **Chạy**. Giá trị nhập được lưu cùng lượt chạy và ưu tiên hơn fixture mặc định trong profile.
3. Mở lượt thực thi để xem status thực tế, assertion, verdict và file báo cáo JSON. Ca chưa duyệt có verdict `UNKNOWN`. Thiếu dữ liệu, preflight không sẵn sàng hoặc giới hạn môi trường làm ca `BLOCKED`. Lỗi truyền nhận được ghi `ERROR`.
4. Nhấn **Chạy hồi quy** ở một lượt đã hoàn tất. Tool giữ nguyên revision testcase và assertion của lượt gốc. Profile được đọc ở thời điểm enqueue lượt mới, và báo cáo ghi môi trường, URL và digest cấu hình để bạn đối chiếu. Việc tạo dữ liệu trạng thái mới giữa hai lượt vẫn thuộc môi trường thử nghiệm.

Bản này chạy ca đơn request, hỗ trợ tham số vô hướng và JSON body trong phạm vi generator. Runtime hỗ trợ bearer token qua profile với các ca khai báo bearer. Chuỗi phụ thuộc và setup/cleanup tự động thuộc phạm vi sau P3.
