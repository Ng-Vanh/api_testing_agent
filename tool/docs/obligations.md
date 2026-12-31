# Nghĩa vụ kiểm thử

Một nghĩa vụ là một hành vi cần đúng, gồm chuỗi request, các phép kiểm và mức bằng chứng. Mã nằm trong `tool/backend/app/obligations`. Hiện phần này là thư viện: chưa có API, giao diện hay nơi lưu (giai đoạn 5 trong [plan](../../tasks/plan-obligation-method.md)).

| Module | Việc |
|---|---|
| `model.py` | Đọc và giới hạn định dạng: tối đa 12 bước, 20 phép kiểm, biểu thức sâu 6 |
| `grounding.py` | Cổng 1: operation, tham số và trích dẫn phải có thật trong spec |
| `evaluate.py` | Chấm các phép kiểm trên response đã ghi, không gọi mạng |
| `trial.py` | Cổng 2: chạy chuỗi request trên môi trường test |
| `templates.py` | Luật sinh nghĩa vụ nhiều bước từ OpenAPI, không gọi LLM |
| `propose.py` | LLM đề xuất quy tắc nghiệp vụ, mỗi nhóm tài nguyên một lời gọi |

## Ví dụ

```json
{
  "id": "cancel-restores-seats",
  "title": "Hủy vé phải hoàn đủ số ghế",
  "evidence": {"level": "hypothesis"},
  "steps": [
    {"id": "before", "operation_id": "getFlight", "role": "setup",
     "request": {"path": {"id": {"fixture": "flight.id"}}}},
    {"id": "book", "operation_id": "createBooking", "role": "setup",
     "request": {"body": {"flightID": {"fixture": "flight.id"}, "userID": {"fixture": "user.id"},
       "flightClass": "economy", "passengerCount": 1, "passengerIDs": [{"fixture": "passenger.id"}]}}},
    {"id": "cancel", "operation_id": "deleteBooking", "role": "action",
     "request": {"path": {"id": {"from": ["book", "/booking/_id"]}}}},
    {"id": "after", "operation_id": "getFlight", "role": "observe",
     "request": {"path": {"id": {"fixture": "flight.id"}}}}
  ],
  "checks": [
    {"kind": "status", "step": "cancel", "in": [200]},
    {"kind": "compare", "op": "eq",
     "left": {"response": ["after", "/flightClass/economy/seatsAvailable"]},
     "right": {"response": ["before", "/flightClass/economy/seatsAvailable"]}}
  ]
}
```

**Giá trị trong request:** dữ liệu thường, `fixture` (dữ liệu có sẵn), `from` (lấy từ response bước trước), `request` (lấy từ request bước trước), `generate` (`unique`, `email`, `password`, `object_id`, `integer_id`, `uuid`), `literal`.

**Phép kiểm:** `status`, `compare`, `absent`, `exists`, `forall`, `contains`, `not_contains`. Biểu thức: `literal`, `response`, `request`, `fixture`, `len`, `add`, `sub`, `mul`.

**Mức bằng chứng:** `explicit` bắt buộc có trích dẫn đúng nguyên văn tại vị trí đã nêu; `structural`; `hypothesis`.

## Luật sinh sẵn

`derive(endpoints)` trả về danh sách nghĩa vụ và danh sách phần bỏ qua kèm lý do. Tài nguyên được nhận ra từ đường dẫn (`/items` và `/items/{id}`) và schema, không dựa vào tên operation.

| Mẫu | Kiểm điều gì |
|---|---|
| Tạo → đọc | Dữ liệu đọc lại đúng với dữ liệu vừa gửi. ID tham chiếu tách thành nghĩa vụ riêng |
| Tạo → sửa → đọc | Trường vừa sửa có giá trị mới |
| Tạo → xóa → đọc, liệt kê | Đọc lại trả 404 hoặc 410, danh sách không còn mục đó |
| Chụp → request sai → chụp lại | Request bị từ chối, danh sách và tài nguyên liên quan không đổi |

Các ID tham chiếu lấy từ fixture trùng tên trường, ví dụ `userID`; phần tử của mảng `passengerIDs` lấy từ `passengerIDsItem`. Chuỗi tự do luôn được sinh mới, kể cả khi spec có ví dụ, vì ví dụ thường là bản ghi đã tồn tại.

## LLM đề xuất

`propose(endpoints, document, client=...)` gửi từng nhóm tài nguyên cho model và chỉ giữ đề xuất qua cổng 1.

- **Model thấy gì:** đường dẫn, mô tả, tham số, schema và tên fixture. Không thấy kết quả chạy thử, dữ liệu thật hay đáp án benchmark. Trường tên `password` và các trường nhạy cảm khác bị che.
- **Giới hạn:** tối đa 8 đề xuất và 4.096 token trả về mỗi lời gọi, ngữ cảnh dưới 24.000 byte. Nhóm lớn được chia nhỏ.
- **JSON hỏng:** mỗi đề xuất được đọc riêng. Tool tự sửa dấu ngoặc đặt sai, không đổi tên hay giá trị.
- **Sửa một lần:** đề xuất bị cổng 1 loại được gửi lại kèm lý do, đúng một lần. Kết quả chạy thử không bao giờ được gửi.
- **Phát lại:** lưu `result.raw`, rồi gọi `propose(..., saved=raw)` để chạy lại mọi cổng mà không cần model.
- Operation chỉ nhận file bị bỏ qua và liệt kê trong `unsupported`.

Cấu hình trong `tool/backend/.env`. Với model suy luận như `glm-5.3`, `APITEST_LLM_ENABLE_THINKING=false` không có tác dụng; hãy đặt `APITEST_LLM_REASONING_EFFORT=low`, nếu không model có thể dùng hết token để suy luận và không trả kết quả.

## Kết quả chạy thử

| Kết quả | Nghĩa là |
|---|---|
| `consistent` | Mọi phép kiểm đúng với API hiện tại |
| `conflict` | Nghĩa vụ và API trái nhau. Bên nào sai là do người duyệt quyết định |
| `not_triggered` | Phép kiểm chưa có gì để xét, ví dụ danh sách rỗng |
| `inconclusive` | Thiếu dữ liệu để chấm, hoặc hai lần chạy cho kết quả khác nhau |
| `not_run` | Chưa chạy đủ chuỗi: thiếu fixture, bước chuẩn bị lỗi, hết ngân sách |

Kết quả chạy thử không dùng `PASS`/`FAIL`. HTTP 5xx luôn được ghi riêng, kể cả khi spec có khai báo 500.

## An toàn

- Không chạy mã từ đề xuất. Đề xuất không được đặt header.
- Cần `allow_writes` để gửi request ghi. Ngân sách được kiểm trước khi bắt đầu mỗi chuỗi.
- Có hàm reset thì đặt lại dữ liệu và chạy hai lần. Không có thì chạy một lần và **từ chối xóa** dữ liệu mà nghĩa vụ không tự tạo. PUT và PATCH lên fixture vẫn được gửi.
- Không gửi lại request ghi khi không rõ nó đã tới server chưa.
- Phép kiểm đọc response gốc trong bộ nhớ để phát hiện lộ mật khẩu. Kết quả trả ra đã che.
