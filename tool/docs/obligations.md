# Nghĩa vụ kiểm thử

Một nghĩa vụ là một hành vi cần đúng, gồm chuỗi request, các phép kiểm và mức bằng chứng. Mã nằm trong `tool/backend/app/obligations`, giao diện ở mục **Nghĩa vụ nhiều bước**, API dưới `/api/obligations`.

| Module | Việc |
|---|---|
| `model.py` | Đọc và giới hạn định dạng: tối đa 12 bước, 20 phép kiểm, biểu thức sâu 6 |
| `grounding.py` | Cổng 1: operation, tham số và trích dẫn phải có thật trong spec |
| `evaluate.py` | Chấm các phép kiểm trên response đã ghi, không gọi mạng |
| `trial.py` | Cổng 2: chạy chuỗi request trên môi trường test |
| `templates.py` | Luật sinh nghĩa vụ nhiều bước từ OpenAPI, không gọi LLM |
| `propose.py` | LLM đề xuất quy tắc nghiệp vụ, mỗi nhóm tài nguyên một lời gọi |
| `mutate.py` | Cổng 3: sửa sai response đã ghi để xem phép kiểm có nhận ra không |
| `triage.py` | Gom nhóm và xếp thứ tự câu hỏi cho người duyệt |
| `store.py`, `service.py`, `api.py` | Lưu trữ, luồng công việc và endpoint |

## Dùng trên giao diện

Khởi động API, worker và UI theo [README](../README.md), rồi mở **Nghĩa vụ nhiều bước**.

1. **Đề xuất:** chọn đặc tả, đánh dấu dùng LLM nếu muốn, bấm **Tạo bộ nghĩa vụ**. Khi dùng LLM, nội dung đặc tả được gửi tới model đã cấu hình.
2. **Chạy thử:** chọn môi trường test cho phép ghi, điền ID của dữ liệu có sẵn (ví dụ `user.id`), bấm **Chạy thử**. Bước này tạo, sửa và xóa dữ liệu.
3. **Duyệt:** trả lời lần lượt từng nhóm. Mâu thuẫn hiện trước. Mỗi câu trả lời cần tên người duyệt và lý do.
4. **Hồi quy:** bấm **Chạy chính thức**. Chỉ nghĩa vụ đã chấp nhận mới có `PASS` hoặc `FAIL`. **Chạy hồi quy** giữ nguyên bộ nghĩa vụ và quyết định của lượt gốc.

| Quyết định | Khi nào chọn | Có vào test hồi quy không |
|---|---|---|
| Quy tắc đúng, dùng làm test | Quy tắc đúng, kể cả khi API đang làm trái | Có. Nếu API sai, lượt chạy sẽ `FAIL` |
| Quy tắc sai hoặc không cần | Đề xuất hiểu sai hệ thống | Không |
| Spec thiếu hoặc sai | API đúng, tài liệu cần sửa | Không |
| Dữ liệu thử sai | Dữ liệu mẫu không phù hợp | Không |
| Để sau | Chưa đủ căn cứ | Không, câu hỏi vẫn còn trong danh sách |

Thứ tự hỏi: mâu thuẫn `explicit`, mâu thuẫn `hypothesis`, mâu thuẫn `structural`, phù hợp có kiểm nội dung, phù hợp chỉ kiểm mã trạng thái. Hai nghĩa vụ chỉ vào chung nhóm khi trái với API theo cùng một cách; còn nghi ngờ thì tách. Thời gian duyệt chỉ tính khi câu hỏi đang mở và tab đang hiện.

Hai người cùng sửa một quyết định thì người lưu sau nhận lỗi 409 và phải tải lại. Lịch sử quyết định được giữ đủ.

**Đặt lại dữ liệu:** với QAirline cô lập do tool tạo (`python -m app.adapters.qairline.environment serve`), chép `tool/data/profiles/<id>.json` vào `tool/data/generation/environments/<tên>.json`. Tool sẽ đặt lại dữ liệu và chạy mỗi nghĩa vụ hai lần. Môi trường khác chỉ chạy một lần.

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

Các ID tham chiếu lấy từ fixture đặt tên theo tài nguyên, giống đề xuất của LLM: `user.id`, hoặc `airport.id` và `airport2.id` khi một request cần hai sân bay. Trường không rõ thuộc tài nguyên nào thì giữ nguyên tên trường. Chuỗi tự do luôn được sinh mới, kể cả khi spec có ví dụ, vì ví dụ thường là bản ghi đã tồn tại.

## LLM đề xuất

`propose(endpoints, document, client=...)` gửi từng nhóm tài nguyên cho model và chỉ giữ đề xuất qua cổng 1.

- **Model thấy gì:** đường dẫn, mô tả, tham số, schema và tên fixture. Không thấy kết quả chạy thử, dữ liệu thật hay đáp án benchmark. Trường tên `password` và các trường nhạy cảm khác bị che.
- **Hai câu hỏi:** mỗi nhóm được hỏi về quy tắc nghiệp vụ. Nhóm có thao tác ghi và có tài nguyên liên quan được hỏi thêm một lần, chỉ về tác động lên tài nguyên khác.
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

## Cổng 3: đo độ nhạy

Khi một nghĩa vụ phù hợp với API, `trial.py` lấy các response vừa ghi, đổi từng giá trị thành sai rồi chấm lại. Không gửi thêm request nào.

| Mức | Nghĩa là | Xử lý |
|---|---|---|
| `strong` | Có giá trị sai trong response bị phát hiện | Vào hàng đợi duyệt |
| `status_only` | Chỉ mã trạng thái sai mới bị phát hiện | Hỏi sau cùng, duyệt theo lô |
| `vacuous` | Không gì bị phát hiện | Không đưa vào duyệt, có ghi lý do |

Ví dụ `vacuous`: so một giá trị với chính nó, hoặc kiểm độ dài danh sách không âm. Ca **mâu thuẫn** không bao giờ bị cổng này loại.

Thực nghiệm so sánh các nhánh nằm ở [experiments/evaluation](../experiments/evaluation/README.md).
