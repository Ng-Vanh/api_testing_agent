# Plan triển khai phương pháp dựa trên nghĩa vụ kiểm thử

Ngày 2026-12-30. Nhánh `dev/vanh-obligation-method`, tách từ `docs/method-evaluation-metrics`. Trạng thái: **xong giai đoạn 0–5, đã đạt mốc A và B** ngày 2026-12-31 ([mốc so sánh](evidence/obligation-baseline.md), nghiệm thu [giai đoạn 1](evidence/obligation-p1.md), [giai đoạn 2](evidence/obligation-p2.md), [giai đoạn 3](evidence/obligation-p3.md), [giai đoạn 4](evidence/obligation-p4.md) và [giai đoạn 5](evidence/obligation-p5.md)). Giai đoạn 6 đã xong phần không cần đáp án độc lập ([biên bản](evidence/obligation-p6.md)); còn chờ nhãn, lỗi giữ kín và lượt chạy chính thức.

Cơ sở là [phương pháp đề xuất](../docs/research/07-research-gap-and-proposed-method.md) và [bộ metric](../docs/research/06-method-evaluation-and-metrics.md). Plan này thực hiện P4 và P5 trong [checklist V2](todo-api-testing-v2.md) theo hướng mới.

## 1. Kết quả cần đạt

Tester upload OpenAPI, nhận danh sách nghĩa vụ do luật và LLM đề xuất, chạy thử trên môi trường test, rồi trả lời một hàng đợi câu hỏi ngắn. Nghĩa vụ được chấp nhận trở thành test hồi quy nhiều bước.

**Nghĩa vụ kiểm thử** là một hành vi cần đúng, gồm chuỗi request, các phép kiểm và mức bằng chứng.

| Mốc | Dùng được gì | Điều kiện |
|---|---|---|
| **A**, sau giai đoạn 3 | Luật mạnh hơn, có chuỗi nhiều bước, chưa cần LLM | Bắt được `update-aircraft-lost`, `delete-airport-noop` và booking mồ côi |
| **B**, sau giai đoạn 5 | Luồng đầy đủ trên UI, có LLM và người duyệt | Một mâu thuẫn đi từ đề xuất tới test hồi quy |
| **C**, sau giai đoạn 6 | Số liệu trả lời RQ1–RQ4 | Có kết quả trên lỗi giữ kín, kể cả khi giả thuyết bị bác bỏ |

## 2. Quyết định thiết kế

| # | Quyết định | Lý do |
|---|---|---|
| D1 | Kết quả chạy thử dùng từ riêng: `consistent`, `conflict`, `not_triggered`, `inconclusive`, `not_run`. Chỉ nghĩa vụ đã duyệt mới có `PASS`/`FAIL`. | `ValidationResult` đã bắt buộc PASS/FAIL phải có oracle tin cậy. Giữ nguyên nguyên tắc đó. |
| D2 | Viết bộ chạy chuỗi mới, nhỏ, trong `app/obligations`. Dùng lại `execute()`, preflight và phần dựng request của `Runner`. | `scenario_executor` gắn với kho dữ liệu nghiên cứu và logic oracle cũ. |
| D3 | Phép kiểm là dữ liệu có cấu trúc, không chạy mã do LLM viết. | An toàn, kiểm tĩnh được và đột biến được. |
| D4 | Chấm trên response gốc trong bộ nhớ, chỉ lưu trace đã che. | Nếu chấm sau khi che thì không kiểm được việc lộ mật khẩu. |
| D5 | Thêm nguồn giá trị `generate`: chuỗi duy nhất, email, mật khẩu tạm, ID không tồn tại. Mật khẩu tạm chỉ ở trong bộ nhớ. | Cả ba lượt thử đều cần giá trị mới. Luồng hiện tại từ chối mật khẩu trong biến. |
| D6 | Reset là khả năng tùy chọn của môi trường. Không có reset thì chạy một lần, ghi "chưa kiểm lặp lại" và không xóa fixture có sẵn. | Runner sản phẩm chưa có reset; adapter hiện chỉ dành cho QAirline. |
| D7 | Mục tiêu mới chỉ bật ở luồng sản phẩm, mặc định tắt trong `targets_for`. | Luồng M4 dùng chung hàm này. Giữ nguyên để so sánh được với số cũ. |
| D8 | Không gửi kết quả mâu thuẫn cho LLM để sửa phép kiểm. | Tránh việc test thích nghi theo API đang lỗi. |

**Thay đổi so với báo cáo 07:** mẫu "sửa/xóa rồi đọc lại" và "thất bại không đổi trạng thái" chuyển từ bước 1 sang giai đoạn 3, vì chúng cần bộ chạy chuỗi của giai đoạn 2.

## 3. Kiến trúc

```text
app/obligations/
  model.py       kiểu dữ liệu: Obligation, Evidence, Step, Check, Expr
  grounding.py   cổng 1: đúng dạng, có nguồn
  evaluate.py    chấm một nghĩa vụ trên trace, không gọi mạng
  trial.py       cổng 2: chạy thử, reset, chạy lặp
  mutate.py      cổng 3: đột biến trace
  templates.py   luật sinh nghĩa vụ nhiều bước
  propose.py     LLM đề xuất nghĩa vụ
  triage.py      gom nhóm và xếp hạng
  store.py       lưu nghĩa vụ, lượt thử, quyết định
  api.py         endpoint
app/engine/dependency/resources.py   nhận diện tài nguyên và nơi trả ID
app/runtime/request.py               phần dựng request tách từ Runner
frontend/src/components/ObligationReview.jsx
```

Luồng trạng thái của một nghĩa vụ:

```text
proposed ─ cổng 1 ─→ grounded ─ chạy thử ─→ consistent | conflict | not_triggered | inconclusive | not_run
    └→ rejected (kèm lý do)                          ↓ người duyệt
                              accepted | rejected | spec_gap | bad_data | deferred
                                  ↓
                         test hồi quy có PASS/FAIL
```

Chấp nhận một nghĩa vụ đang `conflict` nghĩa là người duyệt xác nhận API sai. Lượt chạy chính thức sau đó phải cho `FAIL`.

**Bảng SQLite mới** trong `library.sqlite`: `obligation_sets`, `obligations`, `obligation_trials`, `obligation_decisions`, `obligation_runs`. Chỉ thêm bảng, không đổi bảng cũ.

**Endpoint mới** dưới `/api/obligations`: tạo bộ đề xuất, xem bộ, chạy thử, lấy hàng đợi duyệt, ghi quyết định, chạy chính thức, chạy lại.

## 4. Các giai đoạn

Cỡ việc: S là một thay đổi nhỏ, M là một module kèm test, L là nhiều module hoặc có UI.

### Giai đoạn 0. Chốt mốc so sánh

| ID | Việc | Cỡ | Xong khi |
|---|---|---|---|
| 0.1 | Lưu output của `measure_method.py` và commit gốc vào `tasks/evidence/obligation-baseline.md` | S | Có 185 mục tiêu, chạm 51/76, chấm được 21/76 |
| 0.2 | Đưa ba lượt đề xuất đã lưu thành fixture test, kèm bảng kết quả từng ca | S | Test đọc được 111 nghĩa vụ và bảng 81/29/1 |
| 0.3 | Ghi rõ 12 lỗi hiện có là **tập phát triển** | S | Tài liệu nêu không dùng 12 lỗi này để kết luận cuối |

### Giai đoạn 1. Củng cố luật một request

| ID | Việc | File chính | Cỡ | Xong khi |
|---|---|---|---|---|
| 1.1 | Gộp `allOf` khi sinh request và khi duyệt schema. Các nhánh xung đột thì báo `UNSUPPORTED`. | `engine/coverage/targets.py`, `generation/core.py`, `generation/review.py` | M | Test có `required` nằm ở hai nhánh, trường trùng tên, và nhánh xung đột |
| 1.2 | Cho phép `pattern` thuộc tập con chung của Python và JavaScript. Với `format`, vẫn duyệt được schema nhưng ghi rõ "không kiểm format". | `generation/review.py`, `CaseReview.jsx` | M | Runner và Postman cho cùng verdict trên cùng response |
| 1.3 | Thêm mục tiêu `unknown_resource` cho tham số path và ID trong body | `targets.py`, `case_generator.py`, `core.py` | M | Request đúng schema và chỉ khác ca hợp lệ ở ID được chọn. 24/25 operation có tham số path khai báo 404; `listUserBookings` cần người xác nhận expected |

**Kiểm mốc:** chạy lại `measure_method.py`. Kỳ vọng chạm ít nhất 68/76 và chấm được khoảng 64/76. Số 64 là ước tính trong báo cáo 06, nên ghi số thật dù thấp hơn. Test M4 cũ không đổi kết quả.

### Giai đoạn 2. Lõi nghĩa vụ và chạy thử

| ID | Việc | Cỡ | Xong khi |
|---|---|---|---|
| 2.1 | `model.py`: kiểu dữ liệu, giới hạn 12 bước, 20 phép kiểm, độ sâu biểu thức 6. Phép kiểm: `status`, `compare`, `absent`, `exists`, `forall`, `contains`, `not_contains`. | M | Đọc được 111 nghĩa vụ đã lưu. Từ chối trường lạ và cấu trúc quá giới hạn |
| 2.2 | `grounding.py`: operation, tham số, tham chiếu bước trước, trích dẫn đúng nguyên văn. Đường dẫn response không có trong spec thì cảnh báo, không loại. | M | Mỗi loại lỗi có một test bị từ chối với lý do riêng |
| 2.3 | `evaluate.py`: trả kết quả từng phép kiểm. Danh sách rỗng cho `not_triggered`, thiếu dữ liệu cho chưa kết luận. | M | Test bảng cho từng phép kiểm. Response có `password` bị bắt, nhưng giá trị không nằm trong bản lưu |
| 2.4 | Tách phần dựng request khỏi `Runner` | S | Toàn bộ test runtime cũ vẫn đạt |
| 2.5 | `trial.py`: preflight, quyền ghi, ngân sách, reset, chạy hai lần. Không gửi lại request ghi khi không rõ đã tới server chưa. | L | Test trên server giả: bước chuẩn bị lỗi, timeout sau khi ghi, hết ngân sách, không có reset |
| 2.6 | Chuyển harness thử nghiệm sang dùng các module này | M | Khớp 111 kết quả cũ và 9/12 lỗi. Mọi khác biệt được liệt kê kèm lý do; dự kiến một số ca tìm kiếm chuyển thành `not_triggered` |

Lỗi 5xx khi chạy thử luôn được đánh dấu riêng, kể cả khi spec có khai báo 500.

### Giai đoạn 3. Luật sinh chuỗi nhiều bước

| ID | Việc | Cỡ | Xong khi |
|---|---|---|---|
| 3.1 | `resources.py`: nhóm operation theo đường dẫn, tìm vị trí ID trong response tạo mới | M | QAirline có 7 tài nguyên vừa tạo vừa đọc theo ID, 6 trong đó sửa và xóa được. `createContent` không trả ID nên được báo là chưa hỗ trợ |
| 3.2 | Mẫu tạo → đọc, sửa → đọc, xóa → đọc | M | Bắt được `update-aircraft-lost` và `delete-airport-noop` |
| 3.3 | Mẫu "request thất bại không đổi trạng thái": chụp danh sách hoặc tài nguyên, gửi request sai, chụp lại | M | Bắt được booking mồ côi trên QAirline bản gốc, không báo nhầm khi API từ chối đúng |
| 3.4 | Chạy các mẫu trên Catalog, API thứ hai có sẵn trong repo | S | Không có tên endpoint QAirline trong mã. Kết quả từng mẫu được ghi lại |

**Mốc A.** Booking đọc lại có thể mâu thuẫn vì response đã populate. Giữ mâu thuẫn này cho người duyệt đánh dấu `spec_gap`, không viết luật che đi.

### Giai đoạn 4. LLM đề xuất nghĩa vụ

| ID | Việc | Cỡ | Xong khi |
|---|---|---|---|
| 4.1 | Thêm `summary` và `description` vào `EndpointSpec` | S | Ngữ cảnh có câu "arrivalTime phải sau departureTime" |
| 4.2 | Tách lời gọi có kiểu trả về tùy chọn khỏi `LLMClient.propose`, giữ ngân sách, che dữ liệu và log | M | Test LLM cũ vẫn đạt |
| 4.3 | `propose.py`: chia theo nhóm tài nguyên, tối đa 8 nghĩa vụ mỗi lời gọi, bỏ trùng | L | Mỗi ngữ cảnh dưới 24.000 byte và output dưới 4.096 token, là giới hạn hiện có. Spec QAirline khoảng 35.000 byte nên bắt buộc phải chia |
| 4.4 | Đổi ví dụ trong prompt sang miền không giống quy tắc trừ ghế | S | Không còn gợi ý "mượn sách làm giảm số bản" |
| 4.5 | Cho LLM sửa tối đa một lần theo lỗi của cổng 1 | S | Test chứng minh kết quả chạy thử không bao giờ vào prompt |
| 4.6 | Chế độ phát lại đề xuất đã lưu | S | Test và demo chạy được khi không có model |

**Kiểm mốc:** test với provider giả gồm operation bịa, trích dẫn sai, JSON cụt, chỉ dẫn cài trong mô tả spec. Sau đó thử một lượt với model thật và ghi tỷ lệ qua cổng 1.

### Giai đoạn 5. Duyệt và hồi quy

| ID | Việc | Cỡ | Xong khi |
|---|---|---|---|
| 5.1 | `triage.py`: gom theo operation hành động và ý của phép kiểm, xếp hạng theo mục 4.4 của báo cáo 07 | M | So với cách gom tay 29 mâu thuẫn thành 10 nhóm. Không gộp hai quy tắc khác nhau; tách thừa thì ghi lại |
| 5.2 | `store.py` và `api.py`: quyết định có phiên bản, người duyệt, lý do, thời gian | M | Hai người cùng sửa một phiên bản thì người sau được yêu cầu tải lại |
| 5.3 | `ObligationReview.jsx`: hàng đợi, trích dẫn, expected so với actual, năm lựa chọn quyết định | L | Test Playwright đi hết một ca mâu thuẫn và một ca phù hợp |
| 5.4 | Đo thời gian duyệt, dừng khi tab bị ẩn | S | Test với đồng hồ giả |
| 5.5 | Chạy chính thức và so sánh hồi quy theo từng phép kiểm | L | Bản đúng `PASS`, bản `cancel-seats` `FAIL` đúng phép kiểm số ghế |

**Mốc B.**

### Giai đoạn 6. Cổng đột biến và thực nghiệm

| ID | Việc | Cỡ | Xong khi |
|---|---|---|---|
| 6.1 | `mutate.py`: gắn nhãn mạnh, chỉ nhạy với status, hoặc rỗng | M | Loại đủ ba phép kiểm rỗng cài thử |
| 6.2 | Script chạy các nhánh ở mục 9, lưu kết quả từng lượt | L | Một lệnh chạy lại được từ manifest |
| 6.3 | 40–60 lỗi trên QAirline, trong đó khoảng 1/3 do người khác viết và giữ kín | L | Mỗi lỗi có ca chuẩn bắt được và bản đối chứng sạch |
| 6.4 | Hai người duyệt độc lập nhãn benchmark | M | Có Cohen's κ và biên bản hòa giải |
| 6.5 | Chạy 10 lượt mỗi nhánh có LLM hoặc ngẫu nhiên trên QAirline, rồi chạy một lần cấu hình đã chốt trên RESTestBench | L | Báo khoảng tin cậy, tách riêng từng dataset, và cả kết quả không có lợi |

**Mốc C.**

## 5. Thứ tự và phân việc

```text
0 → 1 ───────────────┐
0 → 2.1–2.3 → 2.4–2.6 → 3 → [A] → 5 → [B] → 6 → [C]
          └→ 4 ────────────────┘
```

- Giai đoạn 1 và 2 làm song song được.
- Giai đoạn 4 bắt đầu được ngay khi có 2.1 và 2.2.
- Phần viết lỗi giữ kín và duyệt nhãn (6.3, 6.4) nên giao sớm cho người không viết generator.
- Mỗi giai đoạn có commit riêng và một file bằng chứng trong `tasks/evidence`.

Trước mỗi commit chạy `pytest`, `ruff` và build frontend. Mốc hiện tại là 111 test backend đạt.

### Lịch tới hạn nộp 9/1/2027

| Ngày | Việc | Ai làm |
|---|---|---|
| 31/12 | Cổng 3, lỗi công khai, các nhánh so sánh, script chấm | Việt Anh |
| 2/1 | Hạn mọi bài nộp trong [hướng dẫn](../benchmark/qairline/huong-dan-dap-an-doc-lap.md) | Bốn thành viên |
| 3–4/1 | Chốt ngưỡng, mã và prompt; chạy đủ các lượt LLM; hai người gán nhãn mâu thuẫn | Việt Anh; Minh Thành, Quang Hưng |
| 5/1 | Mở lỗi giữ kín, chạy mọi nhánh một lần | Việt Anh, Đức An |
| 6/1 | Chấm, viết kết quả RQ1–RQ4 | Cả nhóm |
| 7–8/1 | Gộp báo cáo, cập nhật slide, tập trình bày | Cả nhóm |
| 9/1 | Nộp | |

## 6. Rủi ro

| Rủi ro | Cách xử lý |
|---|---|
| Chỉnh prompt và luật cho khớp 12 lỗi đã biết | Coi chúng là tập phát triển, chấm cuối trên lỗi giữ kín |
| Thêm mục tiêu làm lệch bộ ca đã lưu | ID mục tiêu tính từ nội dung nên ID cũ giữ nguyên. Thêm test chạy lại một bộ sinh trước thay đổi |
| Chạy thử làm hỏng dữ liệu môi trường | Cần `allow_writes`, có ngân sách, không xóa fixture khi thiếu reset |
| Quá nhiều câu hỏi cho người duyệt | Đo số nhóm và phút duyệt từ giai đoạn 5; duyệt theo lô với nhóm chỉ nhạy status |
| Spec viết từ code nên che lỗi | Nhận thêm tài liệu yêu cầu ở bản sau; hiện ghi rõ giới hạn |
| Cổng đột biến không có ích | Đặt sau mốc B để bỏ được mà không ảnh hưởng luồng chính |

## 7. Ngoài phạm vi

Upload file, luồng đăng nhập cần mật khẩu có sẵn, xuất chuỗi nhiều bước sang Postman, chạy song song, đa agent, và fine-tuning.

## 8. Cần nhóm quyết định

| Quyết định | Cần trước | Mặc định nếu chưa chọn |
|---|---|---|
| Model và ngân sách token cho thực nghiệm | Lượt thử thật ở cuối giai đoạn 4 | `glm-5.3` với `reasoning_effort=low`, đã gọi được ngày 2026-12-31; một lượt QAirline tốn khoảng 61.000 token |
| Xác nhận phân công đáp án độc lập | Giai đoạn 6 | Minh Thành và Quang Hưng duyệt, Đức An viết lỗi giữ kín, Tiến Thành phân xử, theo [hướng dẫn](../benchmark/qairline/huong-dan-dap-an-doc-lap.md). Thiếu người thì không được kết luận |
| Dataset ngoài QAirline | Giai đoạn 6 | RESTestBench. Nếu không chạy được thì báo cáo QAirline như một nghiên cứu trường hợp |

Giai đoạn 0–3 không phụ thuộc quyết định nào ở bảng này.

## 9. Thiết kế thực nghiệm

Mục này chốt câu hỏi nghiên cứu, baseline và dataset. Ngưỡng bác bỏ bằng số phải được ghi vào đây **trước** khi mở lỗi giữ kín.

### 9.1. Câu hỏi nghiên cứu

| RQ | Câu hỏi | Gap | So sánh | Đo | Bác bỏ khi |
|---|---|---|---|---|---|
| **RQ1. Hiệu quả** | Cùng ngân sách request, phương pháp có tìm được nhiều lỗi hơn luật mạnh, LLM trực tiếp và công cụ sẵn có không? | G2 | B1–B6 và P | Tỷ lệ lỗi phát hiện, tỷ lệ báo nhầm | Không hơn luật mạnh quá ngưỡng đã chốt |
| **RQ2. Mâu thuẫn (trọng tâm)** | Khi expected do LLM đề xuất trái với API đang chạy, mức bằng chứng có giúp phân biệt lỗi thật với đề xuất sai không? | G1 | Loại hết, báo lỗi hết, LLM phân xử, hỏi người hết, theo mức bằng chứng | Lỗi thật giữ được, báo nhầm, số câu hỏi người | Không giảm số câu hỏi, hoặc mất lỗi so với hỏi người hết |
| **RQ3. Công người** | Gom nhóm và xếp hạng có giúp xác nhận nhiều lỗi hơn mỗi phút duyệt không? | G4 | Thứ tự đề xuất với thứ tự ngẫu nhiên | Lỗi xác nhận mỗi 10 phút | Không hơn ngẫu nhiên |
| **RQ4. Độ nhạy (phụ)** | Đột biến response có loại được phép kiểm yếu mà không làm mất lỗi không? | G3 | Có và không có cổng 3 | Số ca phải duyệt, lỗi bị mất | Không giảm ca, hoặc làm mất lỗi |

- RQ2 làm trước. "Loại hết" chỉ là mốc sàn; đối thủ đáng so là LLM phân xử và hỏi người hết.
- Mức bằng chứng do LLM tự gắn, nên phải đo thêm tỷ lệ gắn đúng.
- 30 lỗi chỉ đủ thấy chênh lệch khoảng 20 điểm phần trăm; ngưỡng 10 điểm cần khoảng 60 lỗi.

#### Ngưỡng kết luận

**Đề xuất ngày 2026-12-31, cần nhóm chốt trước khi mở lỗi giữ kín.** Mỗi RQ có ba khả năng: ủng hộ, bác bỏ, hoặc chưa đủ dữ liệu.

| RQ | Ủng hộ khi | Bác bỏ khi |
|---|---|---|
| RQ1 | Ở cùng **400 request**, P hơn cả B3 và B4 ít nhất 10 điểm phần trăm tỷ lệ phát hiện, và khoảng tin cậy 95% không chứa 0. Kết quả không giới hạn request được báo thêm, không dùng để kết luận | P không hơn B3 |
| RQ2 | So với hỏi người hết: giảm ít nhất 25% số câu hỏi, không mất lỗi thật nào, và không quá 10% số ca tự báo là báo nhầm | Mất lỗi thật, hoặc không giảm câu hỏi |
| RQ3 | Sau 10 câu đầu, số lỗi xác nhận ít nhất gấp 1,5 lần thứ tự ngẫu nhiên | Không hơn thứ tự ngẫu nhiên |
| RQ4 | Cổng 3 loại ít nhất 5% nghĩa vụ và không mất lỗi | Mất lỗi. Loại dưới 5% thì kết luận là ít tác dụng |

Báo riêng kết quả trên lỗi công khai và lỗi giữ kín. Chỉ lỗi giữ kín được dùng để kết luận RQ1. Với 18 lỗi giữ kín, chỉ chênh lệch lớn mới thấy được.

### 9.2. Baseline

| Ký hiệu | Baseline | Trả lời |
|---|---|---|
| B1 | Ngẫu nhiên: giá trị ngẫu nhiên đúng kiểu | Có hơn mức sàn không |
| B2 | Tool tại commit `3e3e6be`, chế độ schema-only | Cải thiện bao nhiêu so với điểm xuất phát |
| B3 | Luật mạnh, sau giai đoạn 3 | LLM có thêm giá trị ngoài luật không |
| B4 | LLM trực tiếp: đọc spec, tự viết test và expected một lượt | Lợi ích đến từ phương pháp hay từ model |
| B5 | Schemathesis 4.36.5, đã chạy thử được với QAirline; thêm EvoMaster hoặc AutoRestTest nếu kịp | Có hơn công cụ sẵn có không |
| B6 | Thủ công trong thời gian giới hạn, trên một nhóm API nhỏ | Có tiết kiệm công người không |
| **P** | Luật + LLM + cổng sàng + người duyệt. Thứ tự chạy cố định từ 2026-12-31: đề xuất của LLM, luật nhiều bước, ca một request | |

Các nhánh dùng cùng số request (tính cả bước chuẩn bị) và cùng dữ liệu ban đầu. B4 dùng cùng model và ngân sách token với P, và có thêm một bản được người lọc với cùng số phút duyệt.

### 9.3. Dataset

| RQ | QAirline (chính) | Dataset ngoài |
|---|---|---|
| RQ1 | 40–60 lỗi cài, mọi baseline | RESTestBench, chỉ B3, B4 và P |
| RQ2 | 29 mâu thuẫn đã có để phát triển; mâu thuẫn mới trên lỗi giữ kín để kết luận | RESTestBench |
| RQ3 | Hàng đợi duyệt của QAirline | Không cần |
| RQ4 | Trace đã ghi từ QAirline | Không cần |

- **12 lỗi hiện có là tập phát triển.** Ba lỗi nằm trong `tool/fixtures/qairline-mutants.cjs`, chín lỗi trong `tool/experiments/obligation-pilot/extra-faults.cjs`. Không dùng chúng để kết luận cuối.
- Không chỉnh prompt hay luật theo RESTestBench. Không cộng chung kết quả hai dataset. Tool hiện thiếu bước đăng nhập trong chuỗi, trong khi 85/106 yêu cầu của bộ này nhắc tới tài khoản hoặc token; xem [kết quả chạy thử](evidence/obligation-pre-experiment.md).
- Khi đáp án được duyệt xong, đo lại cả B2 và phiên bản mới trên cùng bộ nhãn.
