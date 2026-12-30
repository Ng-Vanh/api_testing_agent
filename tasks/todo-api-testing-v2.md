# Checklist triển khai và nghiệm thu API Testing V2

Phạm vi và quyết định kỹ thuật ở [roadmap V2](plan-api-testing-v2.md). **P1–P3 đã được kiểm chứng trong phạm vi công bố**, kèm [baseline P1](evidence/api-testing-v2-p1.md), [kết quả P2](evidence/api-testing-v2-p2.md) và [kết quả P3](evidence/api-testing-v2-p3.md). P4–P5 là phần việc tiếp theo, triển khai theo [plan nghĩa vụ kiểm thử](plan-obligation-method.md). Bằng chứng cũ vẫn dùng để xác định phần tái sử dụng.

## Phần việc và mốc kiểm tra

| ID | Việc cần bàn giao | Phụ thuộc | Cách kiểm |
|---|---|---|---|
| P1.1 | Chốt baseline generator hiện tại và mẫu kiểm thử có đáp án độc lập | — | Lưu commit, spec, mode, seed, ngân sách và kết quả gốc. Có cả mục tiêu khả thi và bất khả thi |
| P1.2 | Sửa mẫu mảng rỗng, vượt biên và tương tác với `multipleOf` | P1.1 | Ca `maxItems: 0` sinh được `[]`. Ràng buộc `2 ≤ qty ≤ 10`, `multipleOf: 2` cho ca vi phạm riêng maximum mà vẫn chia hết cho 2 |
| P1.3 | Lưu intent evidence và kết quả khả thi với phạm vi ràng buộc công bố | P1.2 | Đối chiếu mẫu có nghiệm, enum làm mục tiêu vô nghiệm, miền không hỗ trợ và việc hết ngân sách. Chạy lại sau khi thay placeholder bằng dữ liệu thật |
| P1.4 | Thêm lựa chọn phủ rộng operation hoặc phủ sâu mục tiêu | P1.1 | Cùng spec/options/seed tái lập được. Preview và report cho biết mục tiêu chọn, bỏ qua và lý do. Duy trì test offline hiện có |
| P2.1 | CaseVersion và chuyển đổi ca generation V1 | P1.1 | Đọc bản V1, giữ ID và provenance, tạo phiên bản có expected cần review. Sửa ca tạo revision mới |
| P2.2 | Review expected và assertion từ UI | P2.1 | Với ca có nhiều response được mô tả, chỉ assertion có căn cứ đã xác nhận được dùng để chấm. Lưu reviewer và nguồn |
| P2.3 | Xuất Postman với assertion đã duyệt | P2.2 | Fixture trả status hoặc schema sai làm assertion fail. Ca thiếu biến có lý do chưa thực thi. So sánh assertion xuất ra với model nội bộ |
| P3.1 | Environment và preflight độc lập ứng dụng | P2.1 | Chọn và xác nhận URL thử nghiệm, tham chiếu auth, fixture và quyền ghi. Không đưa secret thật vào báo cáo hay file xuất |
| P3.2 | Nối bộ ca đã review với executor và response validator dùng chung | P2.2, P3.1 | Chạy một ca valid và một ca invalid từ một UI/API flow trên fixture độc lập. Request thực tế tương ứng đúng phiên bản đã lưu |
| P3.3 | Lưu attempt, assertion evidence, verdict và report | P3.2 | Đối chiếu PASS, FAIL, BLOCKED, ERROR và UNKNOWN bằng đáp án độc lập. Report truy được đến case revision |
| P3.4 | Chạy hồi quy từ suite có phiên bản | P3.3 | Chạy lại suite ổn định rồi chạy với một thay đổi chức năng đã biết. Report xác định ca, assertion và verdict thay đổi |
| P3.5 | Nghiệm thu trên hai API thử nghiệm và cập nhật hướng dẫn sử dụng | P1.3, P1.4, P2.3, P3.4 | Có demo UI thật và lưu report từ hai API, ít nhất một API không phải QAirline. Sinh offline vẫn đạt khi không có backend đích |
| P4.1 | Chạy chuỗi tester duyệt, capture/binding, setup và cleanup | P3.5 | Một chuỗi phụ thuộc dữ liệu hợp lệ qua hết assertion. Lỗi setup và lỗi cleanup được báo theo từng bước |
| P4.2 | Đề xuất quan hệ phụ thuộc và dựng chuỗi từ quan hệ đã xác nhận | P4.1 | Kiểm từ spec và fixture có quan hệ đúng/sai. Quan hệ chưa xác nhận được hiển thị để reviewer kiểm |
| P5.1 | Đề xuất business rule kèm nguồn và review | P3.5 | Rule thiếu căn cứ cần xác nhận. Ca dựa trên rule đã duyệt truy được đến requirement và phiên bản rule |
| P5.2 | Đánh giá chế độ hỗ trợ LLM và so sánh bên ngoài | P5.1 | So sánh trên cùng workload, phiên bản các tool và ngân sách. Báo chất lượng, thời gian tester và token riêng |

Mốc đi đầu là **P1.1 và P1.2**. Sau đó dùng bộ fixture nhỏ để kiểm thử đường dọc từ **P2.1 đến P3.3** trong khi mở rộng độ phủ schema. Mốc sản phẩm được xác nhận tại **P3.5**.

## Ma trận 16 tiêu chí

Trạng thái hiện tại đánh giá luồng sản phẩm mặc định. Cột mốc cho biết khi nào tiêu chí được xác minh theo phạm vi công bố. Không gộp số lượng ca đã sinh với số ca đã chạy hoặc chấm.

| # | Năng lực | Hiện trạng dựa trên repo | Mốc |
|---:|---|---|---|
| 1 | Import và phân tích OpenAPI 3.0/3.1 | Có trong phạm vi parser công bố | P1 |
| 2 | Sinh ca valid, invalid và boundary | Có theo tập quy tắc hiện tại, còn thiếu với một số ràng buộc kết hợp | P1 |
| 3 | Sinh khi backend đích chưa chạy | Có, có test chặn kết nối ra ngoài | P1 |
| 4 | Xác minh intent và phân loại khả thi | Một phần. Có kiểm intent nhưng `unsupported` còn gộp nhiều nguyên nhân | P1 |
| 5 | Quản lý testcase theo mục tiêu | Có lịch sử generation và phiên bản ca duyệt. Sử dụng phiên bản cho hồi quy thuộc P3 | P2 |
| 6 | Review expected và assertion | UI duyệt status, content type và response schema trong phạm vi hỗ trợ, lưu phiên bản và căn cứ | P2 |
| 7 | Quản lý môi trường và dữ liệu thật | UI chọn profile đã cấu hình, worker bind fixture có kiểu và đọc bearer từ tham chiếu biến môi trường | P3 |
| 8 | Export bộ test có thể chạy và tự chấm | Có cho ca đã duyệt và đủ biến qua Postman/Newman | P2 |
| 9 | Thực thi HTTP request trên bộ ca đã review | Worker chạy bộ ca từ generation UI trên profile đã cấu hình | P3 |
| 10 | Kiểm status, schema và assertions | Worker làm phép kiểm theo assertion đã duyệt trong revision | P3 |
| 11 | Lưu actual response và verdict | Report runtime lưu trace đã redaction, verdict và kết quả từng assertion | P3 |
| 12 | Report coverage và hồi quy | Report đếm operation và mục tiêu, replay ghim revision gốc và so chênh lệch assertion | P3 |
| 13 | Chạy chuỗi API phụ thuộc trạng thái | Một phần. Scenario executor cũ hỗ trợ chuỗi cấu hình | P4 |
| 14 | Sinh ca từ business rules | Một phần. Có evaluator nghiệp vụ cũ cho rule khai báo, chưa có luồng đề xuất và duyệt trong sản phẩm | P5 |
| 15 | Đánh giá hiệu quả LLM | Đã smoke model thật, chưa có đối chứng đủ để kết luận lợi ích | P5 |
| 16 | So sánh với công cụ baseline | Đã nhận diện công cụ liên quan, chưa chạy benchmark cùng điều kiện | P5 |

Nguồn hiện trạng gồm [bằng chứng generation](evidence/generation-v1.md), [bằng chứng M4](evidence/m4.md) và [các giới hạn của generation V1](../tool/docs/generation-v1.md).
