# Nghiệm thu giai đoạn 3 — Luật sinh chuỗi nhiều bước (mốc A)

Đo ngày 2026-12-31. Không gọi LLM. Mọi nghĩa vụ ở đây do luật sinh từ OpenAPI.

## Điều kiện của mốc A

| Phải bắt được | Kết quả | Nghĩa vụ phát hiện |
|---|---|---|
| `update-aircraft-lost`: sửa máy bay báo 200 nhưng không lưu | Đạt | `update-aircraft-read-back` |
| `delete-airport-noop`: xóa sân bay báo 200 nhưng không xóa | Đạt | `delete-airport-gone` |
| Booking mồ côi trên QAirline bản gốc | Đạt | `create-booking-unchanged-unknown-resource-body-user-id`: trả HTTP 500 nhưng danh sách booking vẫn đổi |

## QAirline cô lập

| Chỉ số | Giá trị |
|---|---|
| Tài nguyên nhận ra | 7, trong đó 6 có cả sửa và xóa |
| Nghĩa vụ sinh ra | 60, đều qua cổng 1. 5 phần bỏ qua, có ghi lý do |
| Kết quả | 56 `consistent`, 4 `conflict`, 0 `not_run` |
| Lặp lại | 60/60 giống nhau qua hai lần chạy |
| 12 lỗi phát triển | Bắt 3: hai lỗi trên và `accept-count-mismatch` |

`update-aircraft-lost` là lỗi mà 111 đề xuất của LLM trước đây không bắt được. Gộp hai nguồn thì bắt được 10/12. Đây là tập phát triển, không dùng để kết luận.

**Bốn mâu thuẫn cần người quyết định:**

| Nghĩa vụ | Quan sát |
|---|---|
| Booking với user không tồn tại | HTTP 500, booking vẫn được lưu |
| Sửa máy bay với `type` ngoài enum | HTTP 200 và dữ liệu bị đổi |
| Đọc lại ID tham chiếu của booking | API trả object, spec ghi chuỗi ID |
| Đọc lại ID tham chiếu của chuyến bay | API trả object, spec ghi chuỗi ID |

24 nghĩa vụ gặp HTTP 500 khi gửi request sai. Nếu dữ liệu không đổi thì chúng vẫn là `consistent`, nhưng được đánh dấu riêng.

## API khác

| API | Kết quả |
|---|---|
| Catalog có sẵn trong repo (ID số tên `number`, xóa trả 204) | 8/8 `consistent`, không cần khai báo thêm gì |
| API kho hàng viết trong test (response bọc trong `data`, danh sách trong `items`, sửa bằng PATCH) | Bản đúng không có mâu thuẫn. Ba lỗi cài (mất cập nhật, xóa không xóa, lưu dù thất bại) đều bị đúng mẫu tương ứng bắt |

Hai API này chạy không có reset, nên mỗi nghĩa vụ chỉ chạy một lần. Một test kiểm rằng mã luật không chứa tên operation hay tên tài nguyên của QAirline.

```bash
cd tool/backend
PYTHONPATH=. python ../experiments/obligation-pilot/rules.py
```

Kết quả từng ca: [rules-summary.json](../../tool/experiments/obligation-pilot/rules-summary.json).

## Điều chỉnh sau lần chạy đầu

- Lần đầu, bước tạo sân bay bị từ chối vì dùng mã ví dụ `SGN` trong spec, vốn đã có trong dữ liệu mẫu. Giờ chuỗi tự do luôn được sinh mới.
- Trường tùy chọn dạng `anyOf` với `null` (cách FastAPI ghi) ban đầu bị bỏ qua, nên mất mẫu "sửa rồi đọc lại". Đã hỗ trợ.

## Giới hạn

- Cần create trả ID trong JSON. `createContent` không trả ID nên mới chỉ kiểm được phần thất bại không đổi dữ liệu.
- Luật không hiểu nghiệp vụ: không biết giá vé, số ghế sau khi đặt, hay lọc tìm kiếm. 9 lỗi còn lại thuộc loại này hoặc loại kiểm schema, và là phần dành cho LLM.
- Tài nguyên liên quan chỉ được theo dõi qua trường dạng `xxxID`, tối đa hai trường mỗi nghĩa vụ.
- Danh sách có phân trang có thể làm phép kiểm "không còn trong danh sách" đúng một cách vô nghĩa; phép kiểm đọc lại 404 vẫn có tác dụng.
