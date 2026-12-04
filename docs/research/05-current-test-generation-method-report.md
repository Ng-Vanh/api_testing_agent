# Báo cáo phương pháp sinh testcase hiện tại của API Testing Tool

Ngày đối chiếu source và tài liệu: **2026-11-30**. Phạm vi: phiên bản M0–M4 hiện có trong repo. Báo cáo này mô tả implementation; các ý tưởng trong [thiết kế ban đầu](03-method-and-tool-design.md) chỉ được xem là đã có khi tìm thấy đường thực thi tương ứng trong source.

## 1. Tóm tắt phương pháp

Hệ thống sinh testcase từ **OpenAPI**, kết hợp cấu hình môi trường, fixture, kịch bản nhiều bước và quy tắc nghiệp vụ do người vận hành cung cấp. Bộ sinh xác định tạo mục tiêu valid/invalid/boundary; một workflow LangGraph chọn mục tiêu, tạo dữ liệu, kiểm tra ý định, thực thi HTTP, đánh giá và lưu bằng chứng. LLM là thành phần tùy chọn để đề xuất thứ tự mục tiêu và dữ liệu request.

Có thể gọi cách tiếp cận hiện tại là **sinh ca kiểm thử dựa trên đặc tả, có quản lý ngữ cảnh và hỗ trợ LLM có kiểm soát**. Đây là tên mô tả hệ thống của nhóm, không phải tên một thuật toán đã công bố.

Nền tảng trực tiếp của phần sinh dữ liệu là phân vùng tương đương, giá trị biên và biến đổi request theo từng điều kiện. Hướng nghiên cứu API có phụ thuộc và feedback được tham khảo từ KAT, RESTler, AutoRestTest, RESTGPT, LlamaRestTest và công trình của Huynh cùng cộng sự. **Hệ thống không tái hiện toàn bộ các công cụ này**, và chưa có số liệu chứng minh phiên bản hiện tại đạt hiệu quả tương đương hoặc cao hơn chúng.

## 2. Bài toán, input và output

### 2.1. Bài toán

Với một hệ thống REST API, cần tự động tạo và chạy những ca kiểm thử có ý định rõ ràng trong một ngân sách hữu hạn, đồng thời phân biệt được:

- Request hợp lệ theo schema với request hợp lệ về ngữ cảnh: một ID đúng định dạng chưa chắc trỏ đến tài nguyên có thật.
- Request cố ý sai với request bị sinh sai ngoài ý muốn: negative test thiếu một trường không nên đồng thời dùng các ID sai.
- Response đúng cấu trúc với response đúng nghiệp vụ: HTTP 200 và JSON đúng kiểu chưa chứng minh giá vé hoặc số ghế đúng.
- Ca đã tạo, ca đã thực thi và hành vi đã được oracle đáng tin cậy kiểm tra.

Trong báo cáo, **operation** là một cặp method + path, ví dụ `POST /api/bookings`; `operation_id` là định danh của operation trong spec. Một testcase có thể gồm nhiều HTTP request.

### 2.2. Input

| Input | Vai trò trong implementation |
|---|---|
| OpenAPI JSON/YAML | Operation, parameter, request/response schema, required, type, enum, giới hạn và ví dụ |
| Target profile | Base URL, allowlist, auth qua tên biến môi trường, quyền ghi, request/time/case budget |
| Fixture và request template | ID/tài nguyên có thật, dữ liệu theo miền, payload nền khi schema không đủ |
| Scenario/case plan | Setup, action, observation, cleanup; thứ tự, capture, binding và guard |
| Business rule đã review | Expected status hoặc quan hệ nghiệp vụ dùng để kết luận có căn cứ |
| Suite options | Operation/scenario được chọn, seed, mode, giới hạn số ca và budget LLM |
| Cấu hình LLM tùy chọn | Provider/model/key qua môi trường hoặc `tool/backend/.env` |

Benchmark chứa đáp án tham chiếu **không phải input của bộ sinh**. Việc chấm benchmark diễn ra sau run.

Track thực nghiệm QAirline hiện sử dụng **OpenAPI cùng fixture/rule/scenario công khai được cấu hình**, không phải chỉ OpenAPI. Adapter DB phục vụ reset và evidence thực nghiệm; khi so sánh baseline phải công bố mức thông tin này và cấp cấu hình tương đương cho các nhánh.

### 2.3. Output

```text
CoverageTarget → AbstractTestCase → ExecutionPlan
    → ConcreteRequest theo từng bước
    → ExecutionTrace + ValidationResult
    → CoverageSnapshot + Defect candidates + Report
```

Output bao gồm mục tiêu/ý định của mỗi ca, plan, request/response đã che secret, assertion và nguồn oracle, verdict, coverage, lý do dừng, thời gian và usage LLM nếu có. CLI và Web UI dùng chung engine và kho kết quả.

Hợp đồng dữ liệu nằm tại [app/contracts](../../tool/backend/app/contracts/__init__.py); workflow sinh nhiều ca nằm tại [runs/suite.py](../../tool/backend/app/runs/suite.py).

## 3. Cơ sở lý thuyết

### 3.1. Kiểm thử dựa trên đặc tả

OpenAPI cung cấp mô tả máy đọc được về giao diện request/response; nó là nguồn tạo các ràng buộc kiểm thử của engine. Chuẩn cũng không yêu cầu tài liệu biết trước toàn bộ status code có thể xuất hiện. Vì vậy, status chưa khai báo không tự chứng minh một lỗi nghiệp vụ. [OpenAPI 3.1.0, Responses Object](https://spec.openapis.org/oas/v3.1.0.html#responses-object).

Trong repo, parser chuẩn hóa spec thành `EndpointSpec[]`; validator dùng contract đã khai báo và ghi `UNKNOWN` khi thiếu căn cứ hoặc có contract gap. Bộ sinh không đọc controller QAirline để tự quyết định expected.

### 3.2. Phân vùng tương đương và giá trị biên

Phân vùng tương đương chọn đại diện cho các nhóm dữ liệu được kỳ vọng xử lý tương tự. Giá trị biên tập trung vào ranh giới của các miền có thứ tự. Đây là kỹ thuật kiểm thử truyền thống, không phải đóng góp riêng của LLM. [ISTQB CTFL v4.0.1, mục 4.2.1–4.2.2](https://istqb.org/wp-content/uploads/2024/11/ISTQB_CTFL_Syllabus_v4.0.1.pdf).

Áp dụng trong source hiện tại:

| Ràng buộc đọc từ schema | Cách tạo ca |
|---|---|
| Trường required | Tạo baseline có trường; negative test loại đúng trường đó, trừ path parameter |
| Kiểu dữ liệu của body field | Thay bằng kiểu sai; ví dụ integer thành array |
| Enum | Chọn một giá trị enum làm baseline; tạo thêm một giá trị ngoài enum |
| `minimum`/`maximum` | Tạo giá trị đúng biên và ngoài biên theo bước ±1 |
| `minLength`/`maxLength` | Tạo chuỗi có độ dài bằng biên hoặc vượt biên một đơn vị |
| `minItems`/`maxItems` | Tạo array có số phần tử bằng biên hoặc ngoài biên khi biểu diễn được |

Đây là **tập quy tắc đang hỗ trợ**, chưa phải phân hoạch đầy đủ mọi miền đầu vào. Generator không duyệt tất cả giá trị enum, không tạo mọi tổ hợp tham số, và cách ±1 chưa khái quát cho mọi miền số thực hoặc exclusive boundary.

### 3.3. Biến đổi từng điều kiện và kiểm tra đúng ý định

Implementation tạo một baseline rồi áp một mutation cho mục tiêu đang chọn. Đây là **biến đổi dữ liệu request**, khác với mutation testing sửa chương trình để đánh giá khả năng phát hiện lỗi.

Ví dụ, để kiểm thiếu `passengerCount`, hệ thống cần giữ các ID và dữ liệu còn lại đúng ngữ cảnh. Intent Validator kiểm phần sai có đúng chủ đích và có phát sinh lỗi schema ngoài ý muốn hay không. Với trường bị xóa, validator khôi phục riêng trường đó để kiểm lại phần còn lại. Cách thiết kế này giảm khả năng một lỗi dữ liệu khác che mất điều kiện cần kiểm.

### 3.4. Kiểm thử có trạng thái và producer–consumer

Một request có thể tiêu thụ ID do request trước tạo ra. RESTler nghiên cứu sinh chuỗi dựa trên quan hệ producer–consumer và feedback thực thi; đây là nền tảng bổ sung phù hợp để hiểu việc truyền tài nguyên giữa các bước. [Atlidakis, Godefroid và Polishchuk — RESTler, ICSE 2019](https://www.microsoft.com/en-us/research/publication/restler-stateful-rest-api-fuzzing/).

Trong tool, `ResourceRegistry` lưu fixture và capture theo run; Scenario Executor tạo request ngay trước từng bước và gắn đúng kiểu giá trị. Tuy nhiên, **chuỗi hiện tại lấy từ plan cấu hình**, chưa tự động được tổng hợp từ một không gian mọi chuỗi API.

### 3.5. Oracle và bằng chứng

Sinh được request và nhận response chưa đủ để biết hệ thống đúng hay sai. Repo phân loại oracle thành contract, business rule, LLM inference và observed behavior. Contract được dùng để kiểm điều đã đặc tả; business rule chỉ đáng tin khi approved; inference/quan sát không tự trở thành đáp án chuẩn.

Việc phân biệt nguồn oracle, quy trình review và bộ benchmark sau run là lựa chọn thiết kế của nhóm. Không quy toàn bộ cơ chế này cho một paper nếu chưa có đối chiếu tương ứng.

## 4. Kế thừa từ những bài báo nào?

Năm công trình dưới đây là bộ tham khảo chính của đề tài. Phần mô tả paper được kiểm tra từ bản thảo tác giả, trang hội nghị hoặc tổ chức nghiên cứu. Phần đối chiếu implementation là kết quả đọc source của repo.

### 4.1. RESTGPT — khai thác mô tả và giá trị trong OpenAPI

**Paper:** Myeongsoo Kim, Tyler Stennett, Dhruv Shah, Saurabh Sinha, Alessandro Orso. *Leveraging Large Language Models to Improve REST API Testing*, ICSE-NIER 2024. RESTGPT dùng LLM khai thác quy tắc và giá trị mẫu từ mô tả tự nhiên, rồi làm giàu đặc tả cho công cụ kiểm thử. [Bản thảo tác giả](https://arxiv.org/abs/2312.00894).

**Liên hệ với repo:** generator sử dụng example/default/enum; LLM có thể nhận request schema/parameter và đề xuất dữ liệu. Đây là hướng sử dụng thông tin trong spec để tạo input tốt hơn.

**Mức kế thừa:** một phần và ở mức định hướng. Parser hiện xác định; repo chưa có pipeline mining mô tả → rule mới → augmented OpenAPI như RESTGPT. Không nên viết rằng tool đã tái hiện RESTGPT.

### 4.2. KAT — phụ thuộc operation và kịch bản

**Paper:** Tri Le, Thien Tran, Duy Cao, Vy Le, Tien Nguyen, Vu Nguyen. *KAT: Dependency-aware Automated API Testing with Large Language Models*, ICST 2024, DOI `10.1109/ICST60714.2024.00017`. KAT xây Operation Dependency Graph, kết hợp heuristic và GPT để khai thác phụ thuộc, hỗ trợ sinh script, ca và dữ liệu. [Paper, mục III-B](https://arxiv.org/html/2407.10227v1#S3.SS2).

**Liên hệ với repo:** có dependency candidate, fixture, capture/binding và Scenario Executor để giải quyết dữ liệu giữa các request.

**Mức kế thừa:** mới giải quyết một phần bài toán. `dependency_edges()` hiện ghép tên `create<Resource>` với body field dạng `...ID/...IDs`, gán provenance/confidence. Cạnh được đưa ra khi mô tả spec; workflow chưa dùng graph này để tự lập toàn bộ chuỗi. Chưa có suy luận operation–schema/schema–schema bằng LLM như KAT. Thứ tự thực thi thực tế do plan quyết định.

### 4.3. AutoRestTest — điều phối khám phá thích nghi

**Paper:** Myeongsoo Kim, Tyler Stennett, Saurabh Sinha, Alessandro Orso. *A Multi-Agent Approach for REST API Testing with Semantic Graphs and LLM-Driven Inputs*, ICSE 2025. Research paper phối hợp SPDG, LLM và multi-agent reinforcement learning với bốn agent: API, dependency, parameter, value. [IBM Research](https://research.ibm.com/publications/a-multi-agent-approach-for-rest-api-testing-with-semantic-graphs-and-llm-driven-inputs), [bản thảo `2411.07098`](https://arxiv.org/abs/2411.07098).

**Liên hệ với repo:** tách trách nhiệm chọn mục tiêu, sinh ca, sinh dữ liệu, thực thi và feedback; quyết định được lưu để giải thích quá trình khám phá.

**Mức kế thừa:** ý tưởng điều phối và phản hồi. Repo dùng một workflow LangGraph với planner quy tắc và LLM tùy chọn; không có MARL, Q-learning hoặc SPDG theo thuật toán của paper. Không gọi implementation hiện tại là kiến trúc Multi-Agent AutoRestTest.

### 4.4. Huynh và cộng sự — ràng buộc response body

**Paper:** Minh-Hieu Huynh, Quoc-Tri Le, Tien N. Nguyen, Vu Nguyen. *Using LLM for Mining and Testing Constraints in API Testing*, ASE 2024 **Posters**, 2 trang, DOI `10.1145/3691620.3695341`. Công trình khai phá ràng buộc từ mô tả OAS và sinh phép kiểm request–response/response property, có kết quả matched/mismatched/unknown. [PDF tác giả](https://katalon.com/hubfs/%5BCommunication%5D%20Research%20Paper/5.%20Using%20LLM%20for%20Mining%20and%20Testing%20Constraints%20in%20API%20Testing.pdf).

**Liên hệ với repo:** kiểm tra nghiệp vụ vượt ngoài status/schema, ví dụ quan hệ giá Booking hoặc hoàn ghế, và giữ `UNKNOWN` khi chưa đủ căn cứ.

**Mức kế thừa:** mục tiêu kiểm response sâu hơn. Rule trong repo hiện do người vận hành cấu hình/review, được thực thi bằng phép toán/so sánh hữu hạn; chưa tự mining constraint hoặc chạy code kiểm tra do LLM sinh. Khi trích dẫn, dùng tên bài và tác giả, tránh gán nhầm tên các công cụ liên quan trong bản nháp.

### 4.5. LlamaRestTest — dữ liệu và feedback server

**Paper:** Myeongsoo Kim, Saurabh Sinha, Alessandro Orso. *LlamaRestTest: Effective REST API Testing with Small Language Models*, FSE 2025, DOI `10.1145/3715737`. Công trình fine-tune và lượng tử hóa hai mô hình Llama3-8B chuyên cho example values và inter-parameter dependencies, sử dụng mô tả cùng server response trong quá trình kiểm thử. [IBM Research](https://research.ibm.com/publications/llamaresttest-effective-rest-api-testing-with-small-language-models), [paper](https://arxiv.org/html/2501.08598v2).

**Liên hệ với repo:** LLM hỗ trợ đề xuất dữ liệu và chọn bước tiếp theo dựa trên feedback gần nhất; workflow giữ ca gốc và giới hạn sửa.

**Mức kế thừa:** ý tưởng feedback, với phạm vi hẹp hơn. Repo chưa fine-tune/quantize model, chưa có LlamaREST-EX/IPD và chưa học quy tắc tham số mới từ response body. Context feedback hiện là operation, intent, verdict và một phần reasons, không phải toàn bộ response như pipeline chuyên biệt của paper.

### 4.6. Bảng đối chiếu ngắn

| Thành phần hiện có | Cơ sở phù hợp nhất | Phần chưa có |
|---|---|---|
| Sinh valid/invalid/boundary | Kỹ thuật phân vùng/giá trị biên; mutation dữ liệu trong generator | Phủ mọi miền và mọi tổ hợp |
| Khai thác schema/example và đề xuất input | Hướng nghiên cứu của RESTGPT | Tự mining và tăng cường OAS |
| Fixture, capture/binding, scenario | Bài toán dependency của KAT; producer–consumer của RESTler | Tự tổng hợp chuỗi từ ODG |
| Chọn mục tiêu/feedback trong budget | Hướng khám phá thích nghi của AutoRestTest | MARL và SPDG |
| Oracle quan hệ nghiệp vụ | Hướng kiểm response constraints của Huynh et al. | LLM tự khai phá và sinh constraint tests |
| LLM hỗ trợ dữ liệu theo feedback | Hướng nghiên cứu của LlamaRestTest | Fine-tuning, mô hình IPD/EX, học dependency từ raw response |

Các liên hệ trên không phải chứng minh hiệu quả. Muốn quy lợi ích cho một thành phần cần thực nghiệm đối chứng và ablation tương ứng.

## 5. Luồng sinh testcase đang thực thi

```mermaid
flowchart TD
    A["OpenAPI + profile + fixture + scenario + budget"] --> B["Phân tích spec và preflight"]
    B --> C["Tạo CoverageTarget và kiểm readiness"]
    C --> D["Planner chọn mục tiêu chưa thử"]
    D --> E["Baseline → mutation → ExecutionPlan"]
    E --> F["Intent Validator"]
    F --> G["Scenario Executor: binding, HTTP, capture, cleanup"]
    G --> H["Contract/business validator"]
    H --> I["Lưu trace, coverage, feedback và defect candidate"]
    I --> J{"Còn mục tiêu và budget?"}
    J -->|Có| D
    J -->|Không| K["Báo cáo JSON/Markdown/UI"]
    L["LLM tùy chọn: chọn target và đề xuất request data"] -.-> D
    L -.-> E
    K --> M["Benchmark Evaluator sau run, dùng nhãn approved"]
```

LLM chịu ràng buộc của workflow; nó không quyết định trusted oracle hoặc tự thực hiện HTTP ngoài executor. Sơ đồ là tổng quan logic, không biểu diễn mỗi ô thành một LangGraph node độc lập.

### Bước 1 — Chuẩn hóa spec và kiểm môi trường

**Input:** file spec, profile. **Nhiệm vụ:** validate OpenAPI, chuẩn hóa operation/schema, resolve local ref trong giới hạn; preflight kiểm đích được phép, khả năng kết nối, auth/fixture readiness. **Output:** `EndpointSpec[]`, kết quả readiness hoặc lý do chặn.

Parser hỗ trợ OAS 3.0/3.1; external ref không được tải tự động. Chưa có LLM ở parser. Xem [spec analyzer](../../tool/backend/app/engine/spec/__init__.py) và [preflight](../../tool/backend/app/engine/preflight/__init__.py).

### Bước 2 — Tạo tập mục tiêu kiểm thử hữu hạn

**Input:** endpoint và scenario đã chọn. **Nhiệm vụ:** tạo `CoverageTarget`, mỗi target có operation, dimension, intent và selector. **Output:** catalog runtime targets.

Ví dụ selector: `location=body`, `field=units`, `mutation=outside_maximum`. Sáu dimension là operation, parameter, boundary, intent, status, sequence. Operation/parameter/status còn đóng vai trò mục tiêu quan sát; không phải mọi target đều là một ca được planner chọn trực tiếp. Rule tạo target ở [coverage/targets.py](../../tool/backend/app/engine/coverage/targets.py).

### Bước 3 — Chọn mục tiêu tiếp theo

**Input:** target, ca đã có, readiness và budget còn lại. **Nhiệm vụ:** chọn target selectable chưa được thử. **Output:** target tiếp theo hoặc lý do dừng.

Planner xác định ưu tiên readiness, sau đó `valid → stateful → invalid → boundary`; thứ tự hòa được giải bằng hash của seed và target. Điều kiện dừng là budget hoặc mọi target selectable đã được attempted. Đây **chưa phải** thuật toán tối ưu coverage gain hay chứng minh mọi hành vi đã được kiểm tra. Target đã thử nhưng BLOCKED không có nghĩa đã bao phủ.

Ở mode Agent, LLM có thể chọn lại từ danh sách ứng viên được cung cấp. Xem [planner.py](../../tool/backend/app/orchestration/planner.py) và [assistance.py](../../tool/backend/app/orchestration/assistance.py).

### Bước 4 — Tạo baseline và áp mutation

**Input:** target, endpoint, profile. **Nhiệm vụ:** tạo request nền từ template/fixture nếu có; nếu chưa có thì dùng schema. **Output:** `AbstractTestCase` và `ExecutionPlan`.

Generator xử lý enum trước; với trường mang dấu hiệu ID, yêu cầu fixture; sau đó sử dụng example/default/examples và quy tắc theo kiểu dữ liệu. Trường hợp pattern/recursive input hoặc dữ liệu ngữ nghĩa không giải được có thể cần template và bị BLOCKED. Không tự bịa một ID hợp lệ về định dạng để gọi đó là tài nguyên có thật.

Tiếp theo generator áp mutation của target. Nếu profile có case plan, plan được dùng để bao quanh action bằng các bước cần thiết. Một target tạo ra một ca có ý định, chưa đồng nghĩa một request duy nhất. Source: [case_generator.py](../../tool/backend/app/engine/generation/case_generator.py).

### Bước 5 — Kiểm tra dữ liệu có đúng ý định

**Input:** target, schema, request template và baseline tham chiếu. **Nhiệm vụ:** kiểm valid/boundary đáp ứng schema; kiểm invalid chỉ sai theo điều kiện chủ đích. **Output:** intent check và lý do.

Không đạt intent thì không chạy action như một test hợp lệ; ca được ghi BLOCKED. Intent Validator chủ yếu chứng minh điều kiện schema; tài nguyên/state còn được giải bằng fixture, binding, guard và setup. Không được suy ra “đúng schema” thành “đúng mọi nghiệp vụ”. Source: [intent_validator.py](../../tool/backend/app/engine/generation/intent_validator.py).

### Bước 6 — Thực thi theo kịch bản và gắn dữ liệu theo thời điểm

**Input:** plan và resource registry. **Nhiệm vụ:** chạy theo thứ tự, resolve placeholder/binding, gửi HTTP, capture ID, thực hiện observation/cleanup. **Output:** trace từng bước và trạng thái kịch bản.

Ví dụ, capture ID từ response tạo Booking rồi dùng cho GET/DELETE. Guard phải phù hợp ý định: ca thiếu ghế không được tự biến thành ca đủ ghế. Setup thất bại làm ca chính BLOCKED; cleanup được báo riêng. Khi không rõ request ghi đã được server xử lý hay chưa, tool không tự gửi lại POST/DELETE dựa riêng vào checkpoint.

Source: [scenario_executor.py](../../tool/backend/app/engine/execution/scenario_executor.py), [data_generator.py](../../tool/backend/app/engine/generation/data_generator.py), [resource_registry.py](../../tool/backend/app/engine/execution/resource_registry.py).

### Bước 7 — Kiểm response bằng oracle có nguồn

**Input:** request/response gốc, schema, rule và tài nguyên đã capture. **Nhiệm vụ:** kiểm status/JSON/content type/schema và rule nghiệp vụ được cấu hình. **Output:** assertion và verdict.

| Verdict | Ý nghĩa |
|---|---|
| PASS | Các phép kiểm cần thiết của ca kết luận đúng theo oracle đáng tin |
| FAIL | Có vi phạm oracle đáng tin |
| UNKNOWN | Chưa đủ oracle/evidence để kết luận |
| BLOCKED | Không dựng được điều kiện hoặc dữ liệu cần thiết |
| ERROR | Lỗi công cụ, transport/hạ tầng hoặc thực thi không tin cậy |
| SKIPPED | Ca không được thực hiện do dừng/hủy/chính sách |

Một negative request nhận 4xx được ghi trong spec có thể vẫn UNKNOWN về hành vi nghiệp vụ nếu chưa biết chính xác điều kiện nào phải bị từ chối. LLM không cấp quyền approve oracle. Source: [validation](../../tool/backend/app/engine/validation/__init__.py), [business.py](../../tool/backend/app/engine/validation/business.py).

### Bước 8 — Cập nhật coverage và feedback

**Input:** ca hoàn tất, intent check, trace và assertion. **Nhiệm vụ:** cập nhật tập target và chọn hướng đi tiếp. **Output:** snapshot coverage, decision log, hoặc ca repair mới có liên kết.

Ba mức coverage runtime là generated, executed, verified. `verified` thể hiện trusted check tương ứng đã chạy, kể cả phát hiện vi phạm; nó không đồng nghĩa tất cả dữ liệu đúng hoặc mọi assertion đều PASS. Matcher đòi evidence của request/response/check tương ứng, không chỉ tin nhãn testcase.

Repair hiện giới hạn tối đa hai lần, cần alternative template cấu hình sẵn, chỉ cho ca BLOCKED đủ điều kiện an toàn và không sửa negative có chủ đích. Bản gốc được giữ lại. Đây chưa phải cơ chế LLM tự sửa mọi 4xx cho đến khi đạt 2xx. Source: [suite.py](../../tool/backend/app/runs/suite.py), [coverage matcher](../../tool/backend/app/engine/coverage/matcher.py), [tracker](../../tool/backend/app/engine/coverage/tracker.py).

### Bước 9 — Lưu báo cáo và phân tích lỗi

**Input:** toàn bộ ca, trace, oracle, coverage và quyết định. **Nhiệm vụ:** xuất JSON/Markdown/UI, gộp lỗi cùng signature, bảo toàn bằng chứng. **Output:** report và defect candidates; replay có thể xác nhận nếu đủ điều kiện reset tương đương.

FAIL theo oracle đáng tin mới được xét làm candidate. Một replay chưa gửi được target/oracle tương ứng không đủ để kết luận lỗi đã biến mất. Báo cáo lưu vào SQLite/artifact; nhãn benchmark và kết quả chấm được giữ ngoài vòng sinh ca. Source: [defect analyzer](../../tool/backend/app/engine/defects/analyzer.py), [reporting](../../tool/backend/app/engine/reporting/__init__.py), [benchmark evaluator](../../tool/backend/app/benchmark/evaluator.py).

## 6. Vai trò thực tế của LLM trong ba chế độ

| Mode | Cách chọn/sinh | Feedback |
|---|---|---|
| `schema-only` | Planner xác định, generator theo schema/template | Routing xác định và repair có điều kiện |
| `one-shot-llm` | Một lời gọi đề xuất danh sách target; lần đầu có thể kèm request template | Kế hoạch target đóng băng; không gọi lại theo kết quả, không bật repair thích nghi |
| `agent-assisted` | LLM chọn target từ ứng viên, có thể đề xuất request data | Nhận thông tin rút gọn của tối đa sáu ca gần nhất, trong budget |

Output LLM có schema, allowlist target và field; không thay endpoint/method, approved rule hay auth tùy ý. Proposal sai bị bác; request patch invalid có chủ đích được giữ nguyên. Agent có thể fallback về lựa chọn xác định và ghi rõ; one-shot lỗi không âm thầm đổi baseline. Adapter ghi model/prompt version, usage, budget và hash, không lưu key.

**Phạm vi hiện tại:** LLM chưa tự thêm loại target, suy ra dependency edge trong engine, mining business rule hay thiết kế chuỗi tùy ý. Phần provider đã có kiểm thử giả lập; chưa có bằng chứng thực nghiệm LLM thật trong [hồ sơ M4](../../tasks/evidence/m4.md).

## 7. Ví dụ theo đúng generator hiện tại

### 7.1. Endpoint Catalog ngoài QAirline

API fixture [Catalog](../../tool/backend/fixtures/catalog_api.py) có operation `addProduct`, `POST /products`, body gồm:

```json
{
  "type": "object",
  "required": ["title", "units", "category"],
  "properties": {
    "title": {"type": "string", "minLength": 1, "maxLength": 80},
    "units": {"type": "integer", "minimum": 0, "maximum": 20},
    "category": {"type": "string", "enum": ["book", "tool"]}
  },
  "additionalProperties": false
}
```

Baseline từ quy tắc generator hiện tại:

```json
{"title": "sample", "units": 0, "category": "book"}
```

Một số ca có thể tạo:

| Mục tiêu | Thay đổi so với baseline | Điều cần kiểm |
|---|---|---|
| Valid | Không thay đổi | Request thành công và response theo contract |
| Missing field | Bỏ `title` | Thực sự kiểm thiếu title; các field khác giữ đúng |
| Invalid type | `units: []` | Sai kiểu units, không vô tình làm sai field khác |
| Invalid enum | Category là giá trị ngoài tập enum | Kiểm hành vi với category không hỗ trợ |
| Boundary minimum | `units: 0` | Đúng biên dưới |
| Boundary maximum | `units: 20` | Đúng biên trên |
| Below minimum | `units: -1` | Ngoài biên dưới |
| Above maximum | `units: 21` | Ngoài biên trên |
| String boundary | Title dài 1, 80; negative dài 0, 81 | Biên độ dài chuỗi |

Không tự gán expected `400` cho mọi negative. Catalog thực tế trả 422 cho các validation error; expected nghiệp vụ của từng điều kiện vẫn cần nguồn đáng tin để chấm PASS/FAIL đúng phạm vi.

### 7.2. Vì sao ví dụ này tạo 16 target selectable?

Đếm trực tiếp từ quy tắc đang code cho riêng `addProduct`:

```text
1 valid
+ 3 missing required field
+ 3 invalid body field type
+ 1 invalid enum
+ 4 target biên/outside của units
+ 4 target biên/outside của độ dài title
= 16 target selectable
```

Phép kiểm offline khi viết báo cáo xác nhận cả 16 template qua Intent Validator, gồm valid 1, invalid 11, boundary 4. Đây là số target, **không phải 16 request khác nhau tuyệt đối**: baseline và `units=0` ở biên dưới có thể cùng payload nhưng khác ý định.

Tập này cũng chưa kiểm tất cả category hợp lệ, mọi tổ hợp nhiều trường sai, additional property, null, quan hệ nghiệp vụ ẩn hoặc mọi trạng thái tài nguyên. Vì thế “đã sinh đủ 16 ca theo quy tắc hiện tại” không thể diễn giải thành “đã phủ toàn bộ API”.

### 7.3. Khi thêm scenario

Plan [create–read–delete](../../tool/examples/catalog/create-read-delete.json) gắn vào action tạo sản phẩm: POST capture `/number`, GET dùng ID vừa nhận, DELETE cleanup. ID được giữ kiểu integer, không giả định luôn là MongoDB ObjectId.

Ở QAirline, cùng cơ chế plan/fixture hỗ trợ chuỗi Booking. Việc kiểm “hủy vé phải hoàn ghế” cần rule/observation riêng; dependency data chỉ bảo đảm có đúng ID, không tự chứng minh invariant này.

## 8. Đánh giá độ đủ, độ đúng và phát hiện lỗi

### 8.1. Runtime coverage dùng để theo dõi, benchmark dùng để đánh giá

Tập runtime targets phụ thuộc spec, rule sinh ca và scenario cấu hình. Tập nghĩa vụ benchmark được xây riêng, có expected/evidence/review. Agent không được đọc đáp án benchmark để chọn hoặc sửa ca.

Đối với mỗi dimension, cần báo mẫu số, generated/executed/verified và phần thiếu. Không lấy số testcase hoặc số HTTP 2xx làm đại diện chung cho độ phủ. Dừng vì target đã attempted có thể vẫn để lại các target BLOCKED hoặc chưa verified.

### 8.2. Năm metric của evaluator hiện tại

| Metric | Phạm vi phép chấm |
|---|---|
| API Endpoint Coverage | Operation có nghĩa vụ được chấm / operation có nghĩa vụ approved-ready trong scope; kèm obligation coverage riêng |
| Test Case Validity | Ca đúng ý định semantic / ca đối chiếu độc lập được với nghĩa vụ approved; negative cố ý sai schema vẫn có thể là test đúng |
| Response Validation Accuracy | Quyết định đúng / quyết định `(attempt_id, obligation_id)` chấm được, cùng phạm vi oracle; UNKNOWN của engine vẫn ở mẫu số khi nhãn tham chiếu đã rõ |
| Defect Detection Rate | Lỗi hiện diện đã approved được phát hiện đúng check / lỗi hiện diện đã approved trong tập fault của run |
| Testing Time | Thời gian run theo report; không bao gồm tạo môi trường trước run hoặc chấm benchmark sau run |

Validity hiện có alignment cho valid, missing-field và enum tương ứng; các intent khác chưa có mapping/evidence thì unscorable. Hai scenario reference được verifier kiểm riêng, chưa cộng sequence coverage vào evaluator endpoint. Mẫu số bằng 0 trả `null`, không tạo tỷ lệ giả. Chi tiết: [hướng dẫn evaluation](../../tool/docs/m4-evaluation.md).

### 8.3. Những gì đã có bằng chứng

Theo [evidence M4](../../tasks/evidence/m4.md), backend có 94 test đạt sau bổ sung `.env`; UI có 11 test Chrome đã chạy. Đây là bằng chứng chức năng của tool, không phải precision/coverage của LLM trên hệ thống tùy ý.

Catalog acceptance đã chạy 16 ca: PASS 5, UNKNOWN 11, không ERROR/BLOCKED/FAIL, có typed binding và cleanup. QAirline có review pack 76 core obligations và hai scenario; **oracle core hiện vẫn chưa approved**. Ba mutant có đối chứng đã được xác minh injection, chưa phải kết quả DDR của Agent. Ba lượt schema-only đã chạy; sáu lượt LLM trong harness chưa chạy vì thiếu cấu hình ở thời điểm thực nghiệm.

Do đó chưa có cơ sở công bố Agent tăng coverage, accuracy hoặc phát hiện lỗi tốt hơn one-shot/schema-only. Cấu hình endpoint/key sau này không tự thay thế thực nghiệm; cần chạy lại và lưu model, prompt, spec, fixture, budget cùng nhãn đã review.

## 9. Phần nhóm tự thiết kế và giới hạn

Các lựa chọn tích hợp của nhóm gồm: hợp đồng dữ liệu có ý định; tách Planner/Case Generator/Data Generator; Scenario Executor với capture/cleanup; kiểm intent trước action; oracle provenance và sáu verdict; journal/replay hạn chế side effect; runtime coverage tách evaluator; CLI/UI cùng engine.

Đây là đóng góp kỹ thuật của dự án. Chưa đủ căn cứ gọi mỗi thành phần là một đóng góp khoa học mới so với toàn bộ nghiên cứu trước.

Các giới hạn cần ghi trong báo cáo/nộp bài:

1. **Schema chỉ mô tả một phần hành vi.** Luật giá/ghế/quyền truy cập và trạng thái cần rule hoặc fixture; thiếu thì UNKNOWN/BLOCKED.
2. **Dependency mới là ứng viên.** Chưa có luồng graph-to-scenario tự động; plan cấu hình vẫn quan trọng.
3. **Rule sinh ca còn hữu hạn.** Chưa có constraint solver, pairwise/combinatorial testing, generator đầy đủ cho nested schema/union/recursive schema, multipart hoặc mọi pattern.
4. **Seed không bảo đảm dữ liệu đa dạng.** Hiện seed chủ yếu ảnh hưởng tie-break/ID testcase; baseline/mutation xác định có thể tạo cùng payload giữa nhiều seed.
5. **Planner không tối ưu coverage gain.** Nó ưu tiên target chưa attempted; chưa tự giải mọi blocker để đạt verified coverage.
6. **Feedback LLM còn hẹp.** Chưa có raw-response IPD mining, fine-tuning, MARL hoặc rule discovery được review tự động.
7. **Một API thứ hai chưa chứng minh tổng quát.** Catalog giúp kiểm coupling, cần thêm hệ thống/spec và nghiệp vụ khác để đánh giá tính chuyển dụng.
8. **Ground truth và thực nghiệm còn gate mở.** Cần review độc lập, run model thật và đo đủ baseline/fault workload trước kết luận hiệu quả.

Hướng phát triển ưu tiên là hoàn thiện approved benchmark và thực nghiệm trước; sau đó mới mở rộng graph-to-scenario, coverage alignment và học constraint từ feedback có review.

## 10. Nguồn tham khảo và cách dùng trong báo cáo

| Mã | Tài liệu có thể kiểm chứng | Dùng làm cơ sở cho |
|---|---|---|
| R1 | Kim et al., *Leveraging Large Language Models to Improve REST API Testing*, ICSE-NIER 2024. [arXiv:2312.00894](https://arxiv.org/abs/2312.00894) | Khai thác spec và giá trị ngữ nghĩa |
| R2 | Le et al., *KAT: Dependency-aware Automated API Testing with Large Language Models*, ICST 2024. [DOI](https://doi.org/10.1109/ICST60714.2024.00017), [paper](https://arxiv.org/abs/2407.10227) | Bài toán dependency và chuỗi API |
| R3 | Kim et al., *A Multi-Agent Approach for REST API Testing with Semantic Graphs and LLM-Driven Inputs*, ICSE 2025. [IBM Research](https://research.ibm.com/publications/a-multi-agent-approach-for-rest-api-testing-with-semantic-graphs-and-llm-driven-inputs), [arXiv:2411.07098](https://arxiv.org/abs/2411.07098) | Điều phối thích nghi; đối chiếu khác biệt kiến trúc |
| R4 | Huynh et al., *Using LLM for Mining and Testing Constraints in API Testing*, ASE 2024 Posters. [DOI](https://doi.org/10.1145/3691620.3695341), [trang hội nghị](https://conf.researchr.org/details/ase-2024/ase-2024-posters/23/Using-LLM-for-Mining-and-Testing-Constraints-in-API-Testing) | Oracle quan hệ request/response |
| R5 | Kim, Sinha, Orso, *LlamaRestTest: Effective REST API Testing with Small Language Models*, FSE 2025. [DOI](https://doi.org/10.1145/3715737), [paper](https://arxiv.org/abs/2501.08598) | Input theo ngữ nghĩa và feedback |
| R6 | Atlidakis, Godefroid, Polishchuk, *RESTler: Stateful REST API Fuzzing*, ICSE 2019. [Microsoft Research](https://www.microsoft.com/en-us/research/publication/restler-stateful-rest-api-fuzzing/) | Nền tảng producer–consumer/stateful testing |
| R7 | ISTQB, *CTFL Syllabus v4.0.1*, 2024, mục 4.2.1–4.2.2. [PDF chính thức](https://istqb.org/wp-content/uploads/2024/11/ISTQB_CTFL_Syllabus_v4.0.1.pdf) | Phân vùng tương đương và giá trị biên |
| R8 | OpenAPI Initiative, *OpenAPI Specification 3.1.0*. [Đặc tả chính thức](https://spec.openapis.org/oas/v3.1.0.html) | Contract request/response và giới hạn mô tả status |

Khi trình bày với giảng viên, có thể phát biểu: **“Nhóm xây dựng bộ sinh testcase dựa trên OpenAPI và các quy tắc kiểm thử xác định, bổ sung quản lý tài nguyên/kịch bản và LLM tùy chọn. Các công trình được dùng để định hướng dependency, dữ liệu, feedback và oracle; mức kế thừa được giới hạn theo implementation và sẽ được đánh giá bằng benchmark độc lập.”**
