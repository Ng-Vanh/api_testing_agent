# Nghĩa vụ kiểm thử

Một nghĩa vụ là một hành vi cần đúng, gồm chuỗi request, các phép kiểm và mức bằng chứng. Mã nằm trong `tool/backend/app/obligations`. Hiện phần này là thư viện: chưa có API, giao diện hay nơi lưu (giai đoạn 5 trong [plan](../../tasks/plan-obligation-method.md)).

| Module | Việc |
|---|---|
| `model.py` | Đọc và giới hạn định dạng: tối đa 12 bước, 20 phép kiểm, biểu thức sâu 6 |
| `grounding.py` | Cổng 1: operation, tham số và trích dẫn phải có thật trong spec |
| `evaluate.py` | Chấm các phép kiểm trên response đã ghi, không gọi mạng |
| `trial.py` | Cổng 2: chạy chuỗi request trên môi trường test |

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
