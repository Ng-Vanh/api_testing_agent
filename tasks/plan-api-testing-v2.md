# Roadmap V2 — Hệ thống kiểm thử REST API

Ngày 2026-12-14. Trạng thái **kế hoạch**. Bản sản phẩm hiện tại sinh và xuất testcase theo [phạm vi V1](plan-openapi-generation.md). Theo dõi bước triển khai ở [checklist V2](todo-api-testing-v2.md).

## Mục tiêu sản phẩm

Tester upload OpenAPI, chọn phạm vi, sinh và kiểm tra intent của testcase, xác nhận expected, rồi xuất bộ test có assertion hoặc chạy với môi trường thử nghiệm đã cấu hình. Tool lưu actual response, kết quả từng assertion và verdict. Tester có thể chạy lại một phiên bản bộ test đã xác nhận khi backend thay đổi.

Đầu vào bắt buộc cho bước sinh là OpenAPI. Backend có thể chưa tồn tại khi thiết kế ca. Chỉ bước thực thi cần một môi trường đích hoạt động. QAirline là một hệ thống thử nghiệm bên cạnh Catalog và spec tổng hợp. Runtime sản phẩm nhận đặc tả và cấu hình từ người dùng, không cần preset QAirline.

| Lựa chọn | Vai trò |
|---|---|
| Sinh từ đặc tả | Luồng offline để lập mục tiêu, sinh ca, kiểm intent và review |
| Chạy trên backend | Thực thi phiên bản bộ ca chỉ định và đối chiếu assertion |
| LLM hỗ trợ | Tùy chọn đề xuất dữ liệu. Giai đoạn sau có thể đề xuất quy tắc nghiệp vụ từ nguồn có trích dẫn |
| Tester hỗ trợ | Điền fixture, cấu hình môi trường và xác nhận expected còn thiếu |
| Hồi quy | Chạy lại cùng phiên bản testcase và assertion trên môi trường đã chọn |

Đây là các lựa chọn có thể kết hợp. Rule-based là đường sinh mặc định. Chất lượng sản phẩm được đánh giá qua khả năng hoàn thành công việc của tester và kết quả đối chứng, không đặt tính mới của từng kỹ thuật làm điều kiện bàn giao.

## Nền tảng trong repo và phần cần nối

| Thành phần | Hiện trạng | Hướng V2 |
|---|---|---|
| Parser và generation | `app/engine/spec/`, `app/generation/` đã upload, preview, sinh và lưu ca | Giữ luồng offline, bổ sung chiến lược chọn ca, ràng buộc kết hợp và kết quả xác minh theo mục tiêu |
| Review và export | `frontend/src/App.jsx` và `generation/export.py` hiển thị ca, xuất request và biến | Review và xác nhận assertion có nguồn, xuất Postman có kiểm tra sau response |
| Contracts | Có `CoverageTarget`, `ExecutionPlan`, `Oracle` và `RunReport` trong `app/contracts/` | Dùng lại các kiểu phù hợp và thêm lớp ánh xạ từ testcase đã review sang execution plan |
| Runtime | `engine/execution/`, `engine/preflight/`, `engine/validation/` đã có executor, validator và preflight ở luồng nghiên cứu | Tách phần dùng chung khỏi preset. Nối trực tiếp bộ ca đã lưu với thực thi trong sản phẩm |
| Workflow | `engine/dependency/`, `scenario_executor.py` có heuristic, capture, binding và cleanup cho scenario cấu hình | Bắt đầu bằng chuỗi tester xác nhận. Mở rộng suy luận và kiểm chứng quan hệ ở P4 |
| Benchmark | `app/benchmark/` và fixture nghiên cứu có evaluator, dữ liệu tham chiếu còn chờ duyệt | Dùng lại phần phù hợp để chấm các nghĩa vụ đã xác nhận. Tách số đo của generation khỏi số đo runtime |

Luồng đích

```text
OpenAPI snapshot → Planner → Generator → Intent validation → CaseVersion
                                                           ↓ review
                                                Assertion + căn cứ
                                                    ↙          ↘
                                                Export         Run snapshot
                                                               ↓
                                                    Executor → Evaluator
                                                               ↓
                                                    Evidence → Regression
```

## Contract và trạng thái

| Bản ghi | Nội dung và ranh giới |
|---|---|
| `Objective` | Operation, kỹ thuật, vị trí trong request và schema, ràng buộc, nguồn và trạng thái khả thi |
| `CaseVersion` | Spec digest, objective, request template, biến có kiểu, precondition, intent evidence, expected và assertions. Mỗi lần sửa sau khi duyệt tạo phiên bản mới |
| `Assertion` | Điều kiện máy có thể kiểm tra, nguồn, trạng thái review và phiên bản. Đợt đầu gồm status, media type và response schema trong phạm vi đã kiểm |
| `Run` | Tham chiếu bất biến tới các phiên bản ca, môi trường và fixture đã chọn. Credential chỉ dùng qua tham chiếu, giá trị thật không đi vào artifact |
| `Attempt` | Request và response đã che dữ liệu nhạy cảm, thời gian, kết quả từng assertion và verdict. Hai lần chạy cùng ca có hai bản ghi attempt |

Ba trục độc lập. **Khả thi** của mục tiêu có thể là `SAT`, `UNSAT`, `UNKNOWN` hoặc `UNSUPPORTED`. **Sẵn sàng** của ca cho biết cần dữ liệu hoặc cần review expected. **Verdict** của lần chạy là `PASS`, `FAIL`, `BLOCKED`, `ERROR` hoặc `UNKNOWN`. Ca chưa chạy chưa có verdict. `PASS` cần request được gửi và các assertion cần thiết được kiểm đạt. Timeout và mất kết nối là lỗi thực thi. Thiếu căn cứ về expected giữ `UNKNOWN`. Thiếu fixture có thể khiến ca `BLOCKED` trước khi gửi.

`UNSAT` chỉ dùng khi mô hình bao quát các ràng buộc áp dụng và giải xác định được không có nghiệm trong miền công bố. Hết số ứng viên, hết thời gian hoặc thiếu dữ liệu thật có trạng thái riêng. Sau khi điền biến thật, kiểm lại request theo đúng intent trước khi thực thi.

## Thứ tự bàn giao

| Giai đoạn | Phạm vi và checkpoint |
|---|---|
| **P1 — Sinh ca đáng tin cậy** | Sửa các regression đã biết như mảng `maxItems: 0` và giới hạn kết hợp `multipleOf`. Sinh theo rule trước, dùng tìm kiếm có giới hạn hoặc solver trên miền đã hỗ trợ khi cần. Thêm lựa chọn phân bổ theo độ rộng endpoint hoặc độ sâu mục tiêu. Cùng spec, seed và ngân sách cho kết quả schema-only tái lập. |
| **P2 — Expected và assertion thực thi được** | Tạo `CaseVersion`, review và phê duyệt expected theo nguồn. Giữ danh sách response OpenAPI làm dữ liệu tham chiếu. Khi spec chưa gắn được điều kiện đầu vào với status cụ thể, tester xác nhận trước khi tạo assertion tương ứng. Postman tạo assertion từ cùng model mà runner tích hợp sẽ dùng. |
| **P3 — Thực thi và hồi quy** | Tái dùng preflight, executor và response validator. Chạy bộ ca đã lưu với environment và fixture do tester cấu hình. Lưu actual, assertion và verdict. Tạo baseline suite có phiên bản, chạy lại và so chênh lệch. Chứng minh luồng UI đầu cuối trên hai API thử nghiệm, trong đó ít nhất một API không phải QAirline. |
| **P4 — Workflow có trạng thái** | Dùng capture/binding và cleanup hiện có. Bắt đầu từ scenario đã xác nhận và dependency có nguồn. Đo chuỗi đi tới assertion cuối và trạng thái cleanup. |
| **P5 — Ngữ nghĩa nghiệp vụ** | Thêm đầu vào requirement; lưu đề xuất của LLM kèm nguồn, trạng thái review và người xác nhận. Chỉ quy tắc đã xác nhận được dùng để chấm. Đo lợi ích thực tế so với schema-only trên cùng workload. |

**Cột mốc bàn giao chính là P1–P3.** Ưu tiên xây một đường dọc nhỏ sớm trên Catalog hoặc fixture tương đương. Một ca hợp lệ và một ca invalid qua được upload → sinh → duyệt → chạy → verdict → chạy lại sẽ kiểm chứng lớp nối giữa generation và execution. Sau đó mở rộng ma trận schema theo P1 thay vì đợi hỗ trợ toàn bộ OpenAPI mới tích hợp runner.

Phạm vi nghiệm thu P1–P3 là OpenAPI 3.0/3.1, JSON body và các kiểu tham số được công bố. Schema phức tạp, multipart, các kiểu auth khác và exporter bổ sung mở rộng theo nhu cầu sau khi luồng chính ổn định. Property-based và combinatorial là lựa chọn khi có mục tiêu độ phủ rõ. Stateful và business rules thuộc P4–P5. Kiểm thử bảo mật chuyên sâu nằm ngoài định nghĩa hoàn thành của bản functional testing.

## Quyết định triển khai ảnh hưởng trực tiếp đến kết quả

- **Giữ bộ test có thể chạy lại.** Hồi quy giữ nguyên phiên bản ca, assertions và spec snapshot. Thay đổi biến môi trường và fixture được ghi vào run. Sinh lại bộ ca là hành động riêng.
- **Giữ quyền kiểm soát môi trường ở người chạy.** Base URL và auth đến từ môi trường tester xác nhận. Kế thừa preflight và giới hạn đích của executor. Các ca ghi dữ liệu chạy trong môi trường thử nghiệm có cấu hình cho phép. Generation và preview tiếp tục hoạt động với kết nối tới ứng dụng đích bị chặn.
- **Giữ công bằng khi so sánh.** Bộ dữ liệu đối chứng cung cấp expected độc lập với code generator. Hai bộ test dùng cùng cấu hình, phạm vi, fixture và điều kiện chấm. Báo riêng các ca chưa thể chấm hoặc bị chặn. Spike solver chỉ quyết định công cụ sau khi biết lỗi nào của rule thực sự cần nó.
- **Chuyển dần sang bản mới.** Ánh xạ ca V1 sang model mới với trạng thái expected cần review. Duy trì đọc và xuất artifact V1. Ranh giới với code nghiên cứu cũ nằm ở adapter, thay vì đưa preset QAirline vào đường chạy mặc định.

## Đo và nghiệm thu

1. **Baseline trước khi sửa.** Khóa commit hiện tại, spec, seed, ngân sách và phiên bản bộ đánh giá. Ghi riêng độ phủ theo operation và theo intent. Số liệu QAirline 50 ca trước đây chỉ là một lát cắt của planner.
2. **Chất lượng ca.** Báo số ca đúng intent trên số ca đánh giá được, số mục tiêu khả thi có ca đúng trên tổng mục tiêu khả thi và số ca cần fixture, review hoặc chưa hỗ trợ. Đối chứng độc lập bao gồm ca đúng biên, ca vi phạm kết hợp và ca bất khả thi. Mẫu số bằng 0 được ghi là chưa có số đo.
3. **Chấm đúng kết quả chạy.** Fixture có đáp án độc lập cho response bình thường, status sai, schema sai, thiếu fixture và thiếu expected. Release gate của bộ mẫu này là mọi verdict khớp đáp án. Công bố tỷ lệ theo từng nhóm trên các bộ spec rộng hơn.
4. **Hồi quy có chứng cứ.** Cùng phiên bản suite chạy hai lần trên fixture ổn định cho cùng verdict. Khi thay đổi hành vi đã biết ở fixture, báo cáo chỉ rõ assertion và ca đổi kết quả. Xuất report truy về spec, phiên bản case và attempt.
5. **Đo hiệu quả bổ sung theo giai đoạn.** Thời gian và số tác vụ tester phải làm đo với cùng workload và hướng dẫn. Số đo phát hiện sai lệch chức năng dùng tập lỗi đã xác nhận độc lập. Chi phí token và đề xuất được chấp nhận là thông tin vận hành của LLM. Đánh giá ưu thế cần so sánh chất lượng đầu ra hoặc công sức hoàn thiện trên cùng điều kiện.

Checklist nghiệm thu nêu rõ năng lực đã có, đã có một phần và mốc cần hoàn thành. Chỉ tính một mục là đạt khi chứng cứ khớp đúng tiêu chí trong bản sản phẩm.
