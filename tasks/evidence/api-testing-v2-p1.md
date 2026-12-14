# Nghiệm thu V2 P1 — Sinh và xác minh testcase

Baseline được chạy trước khi sửa generator tại commit `7b27cad`. Fixture [generation_p1.json](../../tool/backend/tests/fixtures/generation_p1.json) có SHA-256 `0a09e7955a413ea9ac90a207963a228112cd70b5a2ac6cfa9ba634de4c31c83f`. Các lần đo dùng kho SQLite tạm, `schema-only`, seed `13`, giới hạn `50`, tất cả operation và cả ba loại ca.

| Fixture | Tổng mục tiêu được xử lý | Ready | Needs input | Unsupported readiness |
|---|---:|---:|---:|---:|
| Baseline `7b27cad` | 21 | 14 | 1 | 6 |
| P1, `breadth` | 21 | 17 | 1 | 3 |

Đáp án fixture được xác định trực tiếp từ schema. Body với mảng bắt buộc `maxItems: 0` phải cho phép `[]`. Số nguyên chẵn từ 2 đến 10 có mẫu ngoài biên cô lập lần lượt là 0 và 12. Enum giới hạn ở `[2,4,6,8,10]` cho phép kết luận mục tiêu vi phạm riêng `maximum: 10` không có nghiệm. Các test kiểm dữ liệu cụ thể, kết quả kiểm intent và phân loại khả thi. Kết quả sau P1 là **18 SAT, 1 UNSAT, 2 UNKNOWN** trên fixture. Giá trị bound có mẫu được kiểm lại bằng validator toàn request. Đây là đo chất lượng sinh ca offline, chưa gửi request tới ứng dụng đích.

| QAirline, seed 13, ngân sách 50 | Valid | Invalid | Boundary | Ngoài ngân sách |
|---|---:|---:|---:|---:|
| P1, `breadth` | 48 | 2 | 0 | 135 |
| P1, `depth` | 24 | 23 | 3 | 135 |

Các số trong bảng là **mục tiêu được chọn**. Thay đổi cách phân bổ ưu tiên kỹ thuật, không đổi tập mục tiêu khả dụng. Báo cáo ghi số lượng theo intent và lý do ngoài ngân sách.

## Kiểm chứng

- `python -m pytest -q` trong `tool/backend` đạt **104 test**. Bộ P1 gồm 7 ca pytest, bao gồm kiểm lại placeholder số nguyên sau khi điền và đối chiếu preview với artifact.
- `ruff check app tests scripts` đạt. Frontend `npm run build` thành công.
- `python -m scripts.smoke_generation_ui` đạt một test Playwright trên Chrome. Luồng kiểm upload, chọn chế độ cân bằng, preview phần ngoài ngân sách, sinh, reload và tải Postman trên API/worker tạm.

Phạm vi tìm kiếm P1 là các cận số cơ bản và tập giá trị hữu hạn trong enum/const. Hết ứng viên được ghi UNKNOWN. Số đo fixture không suy rộng sang toàn bộ JSON Schema hoặc khả năng phát hiện lỗi ở backend thật.
