# Nghiệm thu giai đoạn 1 — Củng cố luật một request

Đo ngày 2026-12-31, cùng nhãn nháp và cùng script với [mốc so sánh](obligation-baseline.md). Script đã cập nhật để nhận ca ID không tồn tại; chạy nó trên mã cũ cho kết quả giống hệt mốc cũ.

| Chỉ số | Trước | Sau |
|---|---:|---:|
| Mục tiêu sinh được | 185 | 218 |
| Hành vi cốt lõi có ca chạm tới | 51/76 | **68/76** |
| Chạm tới và chấm được | 21/76 | **64/76** |
| Response schema 2xx duyệt được | 17/45 | 45/45 |
| Sẵn sàng / cần đầu vào / chưa hỗ trợ | 91 / 83 / 11 | 98 / 109 / 11 |
| Oracle sản phẩm khớp nhãn nháp trên trace đã ghi | 47/76 | 69/76 |
| Lỗi cài M4 phát hiện được trên trace đã ghi | 0/3 | 1/3 (`passenger-shape`) |

69/76 (90,8%) vẫn thấp hơn mức 96,1% của tool luôn trả `PASS`, nên không dùng accuracy để nói phương pháp tốt.

## Đã làm

- **`allOf`:** gộp các nhánh để chọn mục tiêu và sinh mẫu; request vẫn được kiểm bằng schema gốc. Nhánh xung đột hoặc đệ quy cho `UNSUPPORTED`.
- **`pattern`:** chỉ nhận cú pháp mà Python và JavaScript hiểu giống nhau. Test chạy cùng pattern trên Node.js, có và không có cờ `u`. Runner xử lý riêng dấu `$`, vì Python chấp nhận thêm ký tự xuống dòng ở cuối.
- **`format`:** schema vẫn duyệt được, nhưng format không được kiểm. Phiên bản duyệt và giao diện ghi rõ phần không kiểm.
- **ID không tồn tại:** thêm cho tham số path và ID tham chiếu trong body. Mảng ID (như `passengerIDs`) chưa có ca này.
- **ID mẫu trong spec không còn được coi là dữ liệu thật.** Mọi ID tham chiếu còn lại thành biến cần điền. Vì vậy 29 ca cũ của `createBooking` và `createFlight` đổi nội dung, một phần chuyển từ sẵn sàng sang cần đầu vào.

Luồng nghiên cứu M4 không nhận mục tiêu mới: danh sách 473 mục tiêu QAirline giống hệt trước khi sửa.

## Chạy thật trên QAirline cô lập

`python -m scripts.verify_unknown_resources` sinh, duyệt và chạy 33 ca qua luồng sản phẩm. Expected là 404 nếu spec khai báo, nếu không thì 400. Đây là quan sát, không phải đáp án đã duyệt.

| Kết quả | Số ca | Chi tiết |
|---|---:|---|
| PASS | 23 | 404 đúng schema; thông báo nêu đúng tài nguyên được thử |
| FAIL, HTTP 500 | 9 | `createBooking.userID`; `createFlight` và `updateFlight` với sân bay hoặc máy bay không tồn tại (6); `getFile`, `deleteFile` |
| FAIL, HTTP 200 | 1 | `listUserBookings`: spec không nói rõ, có thể expected mới là bên sai |

Lần chạy đầu cho `createBooking.userID` PASS vì lý do sai: ID hành khách mẫu trong spec cũng không tồn tại, nên API trả 404 cho phần khác. Đó là lý do ID mẫu bị chuyển thành biến.

## Việc cần người quyết định

Năm response hợp lệ của QAirline **không khớp schema trong spec**: `getFlight`, `getFlightByCode`, `listFlights`, `getBooking`, `listUserBookings`. API trả object đã nối dữ liệu hoặc thiếu trường, còn spec ghi chuỗi ID và trường bắt buộc. Trước đây tool ghi `UNKNOWN`; giờ duyệt schema thì các ca này `FAIL`. Nhãn nháp không yêu cầu kiểm schema ở năm ca này. Nhóm cần chốt spec sai hay API sai.

## Chưa làm

- 8 hành vi chưa chạm: trùng mã sân bay, trùng username, hết ghế, số khách không khớp, sai mật khẩu, cập nhật rỗng, loại máy bay chưa có dữ liệu, chuyển vé thất bại phải giữ nguyên trạng thái. 4 hành vi đã chạm nhưng chưa chấm được vì cần kiểm trạng thái hoặc nội dung.
- Số 68 và 64 là cận trên: giả định môi trường có đủ fixture.
