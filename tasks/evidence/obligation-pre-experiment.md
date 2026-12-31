# Chuẩn bị thực nghiệm — quy tắc số ghế và hai công cụ ngoài

Đo ngày 2026-12-31. Mọi số ở đây là dữ liệu phát triển, không phải kết quả cho RQ1–RQ4.

## 1. Vì sao LLM bỏ sót quy tắc số ghế

Model có thấy trường `seatsAvailable` trong ngữ cảnh. Mỗi phương án dưới đây được chạy nhiều lần trên cùng nhóm booking (tổng khoảng 100.000 token):

| Phương án | Số lượt có đề xuất về số ghế |
|---|---:|
| Prompt cũ | 0/4 |
| Prompt cũ, tăng mức suy luận | 0/3 |
| Prompt cũ, tăng từ 8 lên 14 đề xuất | 0/3 |
| Hỏi riêng về tác động của thao tác ghi lên tài nguyên khác | **4/4** |

**Kết luận:** nguyên nhân là cách đặt yêu cầu. Khi hỏi gộp, model dành chỗ cho quy tắc ghi sẵn trong spec và cho các ca liệt kê. Suy luận nhiều hơn hay thêm chỗ không giúp.

**Đã sửa:** mỗi nhóm có thao tác ghi và có tài nguyên liên quan được hỏi thêm một lần, chỉ về tác động lên tài nguyên khác (`EFFECTS` trong `propose.py`). Câu hỏi không nhắc tới ghế, vé hay kho hàng.

| Hai lượt đầy đủ sau khi sửa | Trước (`glm-1`) | `glm-v2-1` | `glm-v2-2` |
|---|---:|---:|---:|
| Token | 61.105 | 103.409 | 102.704 |
| Qua cổng 1 / nhận được | 75/76 | 86/88 | 85/90 |
| Có quy tắc số ghế | Không | Có, cả đặt và hủy | Có, cả đặt và hủy |
| Lỗi phát triển bắt được | 8/12 | 9/12 | 10/12 |
| Mâu thuẫn cần hỏi | 3 | 13 | 4 |

**Cách hiểu đúng:** thay đổi này xuất phát từ một thiếu sót đã biết, nên việc bắt được `cancel-seats` và `no-seat-hold` **không phải bằng chứng độc lập**. Chỉ lỗi giữ kín và API khác mới trả lời được nó có tổng quát không. Chi phí tăng khoảng 70%.

## 2. Schemathesis 4.36.5

| Câu hỏi | Trả lời |
|---|---|
| Đọc được spec QAirline không | Có, 48 operation |
| Chạy với QAirline cô lập không | Có, 3.140–3.444 ca trong 40 giây |
| Bắt lỗi nhiều bước không | Bắt `delete-airport-noop` bằng phép kiểm "Deleted resource still available". Không thấy dấu hiệu bắt `cancel-seats`. Với `update-aircraft-lost` có ba cảnh báo mới, nhưng không cảnh báo nào nói thẳng là dữ liệu không được lưu, nên chưa rõ |

Mới thử một lượt cho mỗi bản, nên chưa kết luận về năng lực của Schemathesis.

**Điều kiện để so sánh công bằng:**
- Bản đúng của QAirline đã có khoảng 90 cảnh báo khác nhau. Phải lấy phần chỉ xuất hiện trên bản lỗi.
- Hai lượt trên cùng bản đúng, cùng seed, lệch nhau 2 cảnh báo. Mức nhiễu nhỏ nhưng có, nên cần chạy bản đúng nhiều lần trước khi tính là bắt được lỗi.
- Trong phần trợ giúp chỉ thấy giới hạn theo thời gian và số ví dụ, không thấy giới hạn tổng số request. Muốn cùng ngân sách request thì phải đếm ở giữa, hoặc chỉnh số ví dụ.

## 3. RESTestBench (commit `4decc1e3`)

| Câu hỏi | Trả lời |
|---|---|
| Quy mô | 106 yêu cầu và 228 lỗi (63/141 FastAPI, 29/65 RealWorld, 14/22 TodoApp). **Khớp paper**; bảng trong README ghi RealWorld 26 là chưa cập nhật |
| Tool đọc được spec không | Có, cả ba |
| Tool chạy được không | Có, trên TodoApp với token cố định: 7/8 nghĩa vụ của luật phù hợp, 1 mâu thuẫn do luật sinh request sai |
| Script chấm của họ chạy được không | Có trên TodoApp, sau khi vòng qua lỗi quyền file trên Linux. Một yêu cầu với hai lỗi mất 1 phút 45 giây |

Chưa dựng FastAPI và RealWorld. Bản FastAPI có thể trùng cổng 5432 đang dùng trên máy này.

**Ba chỗ tool chưa đáp ứng, phát hiện chỉ từ spec và TodoApp:**

| Thiếu | Ảnh hưởng |
|---|---|
| Không đăng nhập được bằng tài khoản vừa tạo trong chuỗi | Lớn nhất: 85/106 yêu cầu nhắc tới đăng ký, đăng nhập hoặc token; 13 yêu cầu cần hai người dùng |
| Đường dẫn có `/` ở cuối (`/items/` và `/items/{id}`) không được nhận là một tài nguyên | Luật nhiều bước gần như không áp dụng cho FastAPI |
| PUT đòi `id` trong body trùng với đường dẫn | Luật "sửa rồi đọc lại" sinh request sai trên TodoApp |

**Chưa sửa ba điểm này**, vì plan quy định không chỉnh luật theo RESTestBench. Tôi chưa đọc nội dung các yêu cầu và lỗi của họ, ngoài một yêu cầu mẫu và phép đếm từ khóa. Cũng chưa gọi LLM trên ba dịch vụ này.

## 4. Lỗi cài của nhóm đã được sửa

Khi nhận ID hoặc dữ liệu sai định dạng, một số bản lỗi làm **sập server**, còn bản gốc chỉ trả HTTP 500. Schemathesis gửi loại dữ liệu này nên bị dừng sớm. Giờ các bản lỗi chỉ khác bản gốc ở đúng hành vi được cài. Chạy lại cho kết quả như cũ: 111 đề xuất cũ bắt 9/12, luật bắt 3/12.

Quy tắc cho người viết lỗi giữ kín: ngoài hành vi được cài, bản lỗi phải phản hồi giống hệt bản gốc, kể cả với dữ liệu sai.
