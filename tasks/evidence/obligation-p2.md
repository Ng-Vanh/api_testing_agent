# Nghiệm thu giai đoạn 2 — Lõi nghĩa vụ và chạy thử

Đo ngày 2026-12-31. Không gọi LLM: các đề xuất dùng ở đây là 111 đề xuất đã lưu từ thử nghiệm trước.

| Phần | Kết quả |
|---|---|
| Định dạng | Đọc đủ 111/111 đề xuất, không mất nội dung |
| Cổng 1 | 111/111 có nguồn hợp lệ. 19 cảnh báo: 18 status và 1 trường response không có trong spec |
| Bộ chấm trên trace cũ, không gọi mạng | Khớp 111/111 |
| Chạy lại trên QAirline cô lập | Khớp 111/111: 81 `consistent`, 29 `conflict`, 1 `not_run` (thiếu fixture chuyến còn một ghế) |
| Lặp lại | 110/110 ca đã chạy cho kết quả giống nhau qua hai lần, mỗi lần đặt lại dữ liệu |
| 12 lỗi phát triển | Bắt 9/12, từng lỗi do đúng những nghĩa vụ như trước phát hiện |
| Che dữ liệu | Không có mật khẩu mẫu hay chuỗi bcrypt trong kết quả lưu |

8 đề xuất gặp HTTP 500 được đánh dấu riêng.

```bash
cd tool/backend
PYTHONPATH=. python ../experiments/obligation-pilot/engine.py control
PYTHONPATH=. python ../experiments/obligation-pilot/engine.py faults
```

Kết quả từng ca nằm trong [engine-summary.json](../../tool/experiments/obligation-pilot/engine-summary.json). Khớp với harness cũ chỉ chứng minh bộ máy mới **chạy đúng như thử nghiệm**, không phải bằng chứng mới cho RQ1–RQ4.

## Khác với plan

- **Giữ nguyên `harness.py`** và thêm `engine.py` để đối chiếu, vì harness là bản gốc đã tạo ra số liệu trong báo cáo 07.
- **Thêm kết quả `inconclusive`** ngoài bốn kết quả ở D1, cho ca thiếu dữ liệu để chấm hoặc hai lần chạy khác nhau.
- **Không bắt buộc có bước `action`:** 9 đề xuất đã lưu chỉ có bước `observe` hoặc `setup` nhưng vẫn kiểm được hành vi thật.
- **Không ca tìm kiếm nào chuyển thành `not_triggered`** như dự kiến, xem giới hạn thứ nhất.

## Giới hạn

- **Phép kiểm "không có kết quả" có thể đúng một cách vô nghĩa.** Ba đề xuất kỳ vọng tìm kiếm trả danh sách rỗng vì hết ghế. Chúng là `consistent`, nhưng dữ liệu mẫu có thể trả rỗng cả khi còn ghế. Cần thêm một bước đối chứng cho ra kết quả.
- Ba lỗi chưa bắt được: `passenger-shape`, `update-aircraft-lost`, `search-wrong-destination`. Hai lỗi đầu không có đề xuất `consistent` nào chạm tới operation bị lỗi. Giai đoạn 3 nhắm vào `update-aircraft-lost`.
- Không có reset thì PUT và PATCH vẫn có thể thay đổi fixture.
