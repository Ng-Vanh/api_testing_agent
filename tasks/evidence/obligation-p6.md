# Giai đoạn 6 — phần không cần đáp án độc lập

Đo ngày 2026-12-31 trên QAirline cô lập. **Đây là dữ liệu phát triển**: 33 lỗi do chính người viết tool viết, và chưa có nhãn độc lập. Không dùng các số này để trả lời RQ1–RQ4.

## Đã có

| Việc | Trạng thái |
|---|---|
| 6.1 Cổng 3 (`mutate.py`) | Xong. Loại đủ ba phép kiểm rỗng cài thử; đã nối vào chạy thử, hàng đợi duyệt và giao diện |
| 6.2 Script chạy và chấm các nhánh | Xong cho B1–B5 và P. B6 cần người viết test thủ công |
| 6.3 Lỗi công khai | 33 lỗi, sáu loại. Mỗi lỗi có ca chuẩn đạt trên bản đúng và sai trên bản lỗi |
| 6.4 Nhãn độc lập | Chờ các thành viên |
| 6.5 Chạy chính thức | Đã đủ 10 lượt cho mỗi nhánh LLM và ngẫu nhiên trên lỗi công khai. Chờ chốt ngưỡng và lỗi giữ kín |

Cách chạy nằm trong [README của thực nghiệm](../../tool/experiments/evaluation/README.md).

## Kết quả trên 33 lỗi công khai

Model `glm-5.3`, prompt `obligations-v3` cho P và `direct-v1` cho B4.

| Nhánh | Lượt | Request mỗi lượt | Lỗi bắt được mỗi lượt | Tỷ lệ (KTC 95%) |
|---|---:|---:|---|---|
| B1 Ngẫu nhiên | 10 | 400 | 5 ở mọi lượt | 15% (3–27) |
| B2 Tool ban đầu | 1 | 161 | 1 | 3% (0–9) |
| B3 Luật mạnh | 1 | 428 | 11 | 33% (18–52) |
| B4 LLM trực tiếp | 10 | 385 | 13–16, trung bình 14,4 | 44% (29–59) |
| B5 Schemathesis | 2 seed | khoảng 3.600 | 5 ở cả hai seed | 15% (3–27) |
| **P Đề xuất** | 10 | 674 | 18–24, trung bình 22,2 | **67%** (53–80) |

### So P với B4 theo số request

| Giới hạn request | P | B4 | Chênh lệch (KTC 95%) | p |
|---:|---:|---:|---|---:|
| 100 | 36% | 27% | +9 điểm (−10 đến 29) | 0,39 |
| 200 | 48% | 36% | +12 điểm (−4 đến 28) | 0,17 |
| 400 | 55% | 44% | +12 điểm (−3 đến 26) | 0,14 |
| 800 (không giới hạn) | 67% | 44% | **+24 điểm (7 đến 40)** | 0,007 |

**Ở cùng 400 request, chưa đủ bằng chứng là P hơn B4.** P chỉ hơn rõ khi được gửi nhiều request hơn (674 so với 385). So với B3 ở 400 request, P hơn 22 điểm (1 đến 42).

Thứ tự test của P được chọn sau khi xem kết quả trên chính 33 lỗi này, nên các số theo giới hạn request có lợi cho P.

## Đọc kết quả thế nào

- **P mạnh ở lỗi trạng thái và tính toán:** 76% và 66%, B4 là 42% và 40%. Các lỗi về số ghế B4 không bắt được ở lượt nào.
- **B4 hơn P ở lỗi thiếu kiểm tra đầu vào:** 67% so với 52%. Ba lỗi chỉ B4 bắt được: email sai định dạng, thiếu hạng ghế trong response, nội dung sửa không được lưu.
- **Bảy lỗi không lượt P nào bắt được:** tìm kiếm sai thành phố đến, thiếu hạng ghế trong response, email sai định dạng, trùng username khi sửa, nội dung sửa không được lưu, lộ hash khi đăng nhập, danh sách hành khách kèm booking.
- **P dao động nhiều hơn B4** (độ lệch chuẩn 2,4 so với 1,0). 14 lỗi được cả 10 lượt bắt, 26 lỗi có ít nhất một lượt bắt.
- **B2 chỉ bắt 1 lỗi** vì 69/161 ca đã sai ngay trên bản đúng, phần lớn do API trả 500 thay vì 400. Các ca đó không được tính là bắt lỗi.
- **Schemathesis nhiễu:** 6/6 seed trên bản đúng có cảnh báo mà các seed khác không có. Vì vậy chỉ tính khi cả hai seed cùng báo.

## Tín hiệu cho RQ2 và RQ4

1. **RQ4 nhiều khả năng ra kết quả âm.** Trong 10 lượt chỉ có 1 phép kiểm rỗng trên 1.231 chuỗi phù hợp. Không mất lỗi nào, nhưng cũng gần như không tiết kiệm được gì.
2. **RQ2 đã có đủ mâu thuẫn để gán nhãn:** 58 nhóm, gồm 26 giả thuyết, 23 suy từ cấu trúc, 9 nói rõ. Mức "nói rõ" vẫn ít.
3. **LLM phân xử không ổn định.** Ba câu trả lời giống nhau ở 35/58 nhóm. Theo đa số: 23 lỗi API, 29 mong đợi sai, 6 không rõ. Chưa có nhãn của người nên chưa biết đúng bao nhiêu.

## Ví dụ hủy vé trên slide

Lỗi "hủy vé không hoàn ghế" (`cancel-seats`) được P bắt ở **6/10 lượt**, B4 không bắt được lượt nào. Luồng mở lỗi giữ kín đã được tập bằng lỗi mẫu H00 của hướng dẫn: ca chuẩn bắt được.

## Log và tái lập

- **20/20 lượt dựng lại được từ log**, giống hệt file đã lưu, không cần API key: `rounds.py replay`.
- Log có nguyên văn request, response, tham số, thời điểm, số token của từng lời gọi; commit và SHA-256 của mã, spec; từng request tới QAirline. Xem [README của thực nghiệm](../../tool/experiments/evaluation/README.md).
- Khi viết log đã lộ ra hai điểm và đã sửa: provider từ chối khi dồn quá 4 request một giây, và nhánh B4 không lặp lại được vì thứ tự hỏi khi gần hết ngân sách chưa được ghi.
- Mã lúc chạy **chưa được commit**. `logs/sources-*.json` giữ SHA-256 từng file để đối chiếu về sau.

## Đã phải sửa trước khi chạy

- **Đặt lại dữ liệu không dựng lại chỉ mục duy nhất** của mã sân bay, nên hành vi có thể phụ thuộc thời điểm. Giờ chỉ mục được tạo lại mỗi lần.
- **Mỗi lần đặt lại từ 0,67 xuống 0,23 giây** nhờ giữ một tiến trình seed. Dữ liệu sau khi đặt lại giống hệt cách cũ.
- **B4 bị oan vì lỗi định dạng nhỏ** (`body: {}` ở lệnh GET). Phần body rỗng đó giờ được bỏ đi.

## Chi phí model

2,31 triệu token (1,60 triệu input, 0,71 triệu output), tối đa **5,4 USD** theo giá niêm yết của Huawei Cloud, chưa trừ phần giảm giá cache. Không gồm vài lượt bị dừng giữa chừng.

## Còn chờ

| Việc | Cần gì |
|---|---|
| Kết luận RQ1 | 18 lỗi giữ kín. Chạy hết khoảng 70 phút, không gọi thêm model |
| RQ2, RQ3, tỷ lệ báo nhầm | Hai người gán nhãn [phiếu 100 dòng](../../tool/experiments/evaluation/phieu-gan-nhan-mau-thuan.csv) |
| B6 và số phút duyệt thật | Người viết test thủ công, người duyệt có bấm giờ |
