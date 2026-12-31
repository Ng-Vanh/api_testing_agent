# Nghiệm thu giai đoạn 5 — Duyệt và hồi quy (mốc B)

Đo ngày 2026-12-31. Các quyết định trong script và test chỉ để thử luồng, **không phải kết quả duyệt**.

## Điều kiện của mốc B

| Điều kiện | Kết quả |
|---|---|
| Một mâu thuẫn đi từ đề xuất tới test hồi quy | Đạt trên giao diện với Catalog có lỗi "xóa nhưng không xóa": mâu thuẫn → chấp nhận → `FAIL 1, PASS 7` → chạy lại trên bản đúng cho `PASS 8`, báo đúng một nghĩa vụ đổi kết quả |
| Bản đúng `PASS`, bản `cancel-seats` `FAIL` đúng phép kiểm số ghế | Đạt trên QAirline cô lập: kiểm status vẫn `PASS` (200), phép so số ghế `FAIL` (mong đợi 178, thực tế 176) |

Nghĩa vụ số ghế ở dòng hai lấy từ đề xuất đã lưu của thử nghiệm cũ, vì LLM hiện tại chưa tự đề xuất được (xem Giới hạn).

```bash
cd tool/backend
PYTHONPATH=. python ../experiments/obligation-pilot/workflow.py seats   # không gọi model
PYTHONPATH=. python ../experiments/obligation-pilot/workflow.py live    # gọi model một lượt
python -m scripts.smoke_generation_ui
```

## Gom nhóm

| | Kết quả |
|---|---|
| 29 mâu thuẫn của thử nghiệm cũ | 11 nhóm, so với 10 nhóm gom tay |
| Trộn hai quy tắc khác nhau | Không |
| Tách thừa | 1: máy bay không tồn tại tách khỏi sân bay không tồn tại |

Luật gom được viết và chỉnh trên chính 29 ca này, và cách gom tay do một mình người phát triển làm. Con số trên cho thấy luật khớp dữ liệu phát triển, chưa cho thấy nó tổng quát.

## Một lượt thật, đủ luồng, có LLM

`workflow-live.json`: 60 nghĩa vụ từ luật và 64 từ `glm-5.3` (17 lời gọi, 62.828 token, 5 đề xuất bị loại). Toàn bộ mất 245 giây khi máy đang chạy song song hai việc khác.

| Kết quả | Số nghĩa vụ |
|---|---:|
| `consistent` | 105 |
| `conflict` | 7 |
| `not_run`, `inconclusive` | 12 |

112 nghĩa vụ có kết quả thành 109 nhóm. **Bảy nhóm mâu thuẫn được hỏi trước**; 102 nhóm còn lại phù hợp với API và có thể duyệt theo lô.

## Kiểm tra

- 363 test backend, 3 test đơn vị cho đồng hồ duyệt, 5 test trình duyệt đều đạt.
- Test có: hai người sửa cùng một quyết định, chỉ nghĩa vụ đã chấp nhận mới được chạy, lượt chạy lại giữ quyết định cũ, worker dừng giữa chừng, hết giới hạn request, từ chối mật khẩu trong fixture, dùng bàn phím và màn hình điện thoại.

## Đã phải sửa

- **MongoDB cô lập chết sau khoảng 65 lần đặt lại dữ liệu** vì giới hạn 1.024 file. Nâng lên 64.000; thử 160 lần liên tiếp không lỗi. Các lượt đo trước dùng tối đa khoảng 40 lần mỗi container nên không bị ảnh hưởng.
- **Tên fixture của luật và LLM đã thống nhất** theo tài nguyên. QAirline chỉ cần 6 ID cho phần luật.

## Giới hạn

- **LLM bỏ sót quy tắc số ghế ở cả hai lượt đã lưu** (`glm-1` và `workflow-live`). Đây không còn giống ngẫu nhiên. Cần xem lại prompt hoặc cách chia ngữ cảnh trước thực nghiệm chính, và không dựa vào danh sách lỗi đã biết khi chỉnh.
- **Gom nhóm gần như không giảm số câu hỏi trong một lượt** (112 thành 109). Nó có ích khi gộp nhiều lượt đề xuất. Lợi ích chính trong một lượt là thứ tự hỏi. RQ3 cần đo riêng hai phần này.
- Chưa có người thật dùng thử màn hình duyệt, nên chưa có số phút duyệt thật.
- Hạng 4 và 5 hiện phân biệt bằng việc có kiểm nội dung hay không. Cổng đo độ nhạy ở giai đoạn 6 sẽ thay cách này.
