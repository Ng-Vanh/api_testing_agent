# Nghiệm thu V2 P2 — Expected và assertion thực thi được

- Case artifact V1 tạo phiên bản thiết kế 1 với expected cần review. Các lần duyệt được ghi thành revision mới có spec ID, nguồn expected, người duyệt và thời gian. Bản trước vẫn đọc được qua API versions. Yêu cầu duyệt dựa trên revision cũ bị từ chối.
- Status được tester xác nhận. Content type và response schema tùy chọn lấy từ response tương ứng trong snapshot OpenAPI. Khi schema nằm ngoài tập dùng được cho assertion Postman, API từ chối lựa chọn đó để tester có thể chọn nhóm assertion khác.
- Export Postman giữ cơ chế chuẩn bị biến. Assertion của revision đã duyệt được xuất thành script do exporter kiểm soát. Ca chưa duyệt vẫn xuất request như trước.

## Bằng chứng

- `python -m pytest -q` trong `tool/backend` đạt **106 test**, gồm kiểm phiên bản, duyệt theo revision, lựa chọn schema và phép xuất assertion.
- `npm run build` thành công. `python -m scripts.smoke_generation_ui` kiểm UI upload, preview, sinh, duyệt expected và tải Collection.
- Newman 6.2.1 chạy Collection đã duyệt với fixture `GET /scores`. Expected gồm 200, `application/json` và JSON object chứa `score` kiểu integer.

| Response fixture | Kết quả Newman |
|---|---|
| `200`, `{"score":1}` | Ba assertion đạt, exit 0 |
| `500`, `{"score":1}` | Expected status thất bại, exit 1 |
| `200`, `{"score":"one"}` | Expected response schema thất bại, exit 1 |

Nghiệm thu P2 sử dụng Postman/Newman làm runner. Việc lưu actual response và verdict của các lần chạy vào tool thuộc P3.
