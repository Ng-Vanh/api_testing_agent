# Nghiệm thu giai đoạn 4 — LLM đề xuất nghĩa vụ

Đo ngày 2026-12-31 với model `glm-5.3` cấu hình trong `tool/backend/.env`. Chỉ gửi nội dung lấy từ OpenAPI của QAirline, không gửi mã nguồn, dữ liệu mẫu hay đáp án.

## Một lượt thật

| Chỉ số | Giá trị |
|---|---|
| Lời gọi, token, thời gian | 16 lời gọi, 61.105 token, 54 giây |
| Đề xuất nhận được | 76 |
| Qua cổng 1 ngay | 69 (91%), trong đó 14 cần máy sửa dấu ngoặc |
| Qua cổng 1 sau một lần nhờ model sửa | 6 |
| Bị loại | 1: dùng cú pháp không có trong định dạng |
| Mức bằng chứng model tự gắn | 19 `explicit`, 47 `structural`, 9 `hypothesis` |

Số cổng 1 ở trên tính bằng cách phát lại các câu trả lời đã lưu qua phiên bản mã cuối. Lúc gọi model, mã khi đó cho 66 đạt ngay và 6 đạt sau khi sửa; phần chênh là do sau đó chấp nhận ID viết hoa và trích dẫn từ mô tả tham số của đường dẫn.

## Chạy trên QAirline cô lập

| Kết quả | Số nghĩa vụ |
|---|---:|
| `consistent` | 57 |
| `conflict` | 3 |
| `inconclusive` | 2, do trỏ sai vị trí danh sách |
| `not_run` | 13: 7 vì API file trả HTTP 500 trên môi trường này, 6 vì `createContent` không trả ID |

62/62 nghĩa vụ chạy được cho kết quả giống nhau qua hai lần. Lượt này bắt **8/12 lỗi phát triển**. Ba lỗi mà luật bắt được cũng nằm trong tám lỗi đó.

## Kiểm soát model

| Yêu cầu | Cách kiểm |
|---|---|
| Đề xuất bịa hoặc trích sai bị loại | Provider giả trả operation bịa, tham số bịa, trích dẫn sai, fixture lạ, trường mã lệnh, header xác thực. Mỗi loại bị từ chối với lý do riêng |
| Kết quả chạy thử không vào prompt | `propose.py` không import phần chạy thử, không hàm nào nhận kết quả, và test kiểm mọi khóa trong ngữ cảnh gửi đi |
| Chỉ dẫn cài trong spec không có tác dụng đặc biệt | Được gửi như dữ liệu; mọi đầu ra vẫn phải qua cổng 1 |
| Sửa tối đa một lần | Test đếm số lời gọi sửa |
| Chạy được khi không có model | Phát lại `proposals-glm-1.json` cho đúng kết quả cổng 1 |

```bash
cd tool/backend
PYTHONPATH=. python ../experiments/obligation-pilot/llm.py propose <tên>   # gọi model
PYTHONPATH=. python ../experiments/obligation-pilot/llm.py run glm-1       # không gọi model
```

## Đã phải điều chỉnh

- `glm-5.3` bỏ qua `enable_thinking=false` và có thể dùng hết token để suy luận. Dùng `reasoning_effort=low` thì hết.
- Model hay đặt sai một dấu ngoặc. Lượt đầu mất 7 lời gọi vì vậy. Giờ mỗi đề xuất được đọc riêng và dấu ngoặc được sửa bằng máy.
- Đã gọi hai lượt trước lượt này để sửa phần đọc câu trả lời. **Prompt không đổi** qua ba lượt và không được chỉnh theo 12 lỗi đã biết.

## Giới hạn, cần nhớ khi thiết kế thực nghiệm

- **Lượt này không có đề xuất nào về số ghế** khi đặt hay hủy vé, nên bỏ sót `no-seat-hold` và `cancel-seats`. Thử nghiệm cũ bắt được cả hai, nhưng prompt cũ có ví dụ "mượn sách làm giảm số bản". Ví dụ đó có thể đã gợi ý cho model; đây là lý do nó bị thay. Model và cách chia ngữ cảnh cũng khác, nên chưa kết luận được nguyên nhân.
- **Nhãn `explicit` chưa đáng tin.** Ít nhất 9/19 trích một câu chung chung như "Không tìm thấy tài nguyên". Trích đúng nguyên văn nhưng không nêu quy tắc. RQ2 định tuyến theo nhãn này nên phải đo tỷ lệ gắn đúng.
- **Nhiều đề xuất lặp lại việc của luật** (tạo rồi đọc lại, xóa rồi đọc lại) dù prompt đã yêu cầu tránh. Lọc trùng theo nội dung không bắt được vì chuỗi request khác nhau. Giai đoạn 5 cần gom nhóm.
- Mới một lượt, một API, một model. Đây là dữ liệu phát triển, không phải kết quả cho RQ1–RQ4.
- Nghĩa vụ do LLM và do luật đang dùng hai kiểu tên fixture (`user.id` và `userID`). Cần thống nhất trước khi làm giao diện.
