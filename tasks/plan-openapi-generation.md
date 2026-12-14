# Kế hoạch bổ sung: Tool sinh testcase độc lập từ OpenAPI — V1

> Giai đoạn kế tiếp được mô tả tại [roadmap API Testing V2](plan-api-testing-v2.md). Luồng sinh offline của V1 là nền tảng cho review, thực thi và hồi quy.

Ngày: 2026-12-04. Trạng thái: **luồng generation đã trở thành runtime mặc định**. Xem [bằng chứng triển khai](evidence/generation-v1.md) để đối chiếu nghiệm thu.

Checklist triển khai của kế hoạch này: [todo-openapi-generation.md](todo-openapi-generation.md). Lịch sử M0–M4 và các gate còn mở giữ tại [plan.md](plan.md), [todo.md](todo.md). Kế hoạch này xác định hướng sản phẩm tiếp theo; các gate benchmark QAirline cũ không phải điều kiện để bàn giao V1 sinh testcase.

## 1. Yêu cầu và phạm vi

Người dùng mục tiêu là tester. Người dùng upload OpenAPI của ứng dụng bất kỳ, chọn phạm vi, nhận bộ testcase để xem và mang đi chạy bằng công cụ của họ. QAirline chỉ là một file đặc tả đầu vào dùng thử, có vị thế giống mọi ứng dụng khác.

Luồng bàn giao V1:

```text
Upload OpenAPI JSON/YAML
  → kiểm tra/chuẩn hóa spec
  → chọn operation, loại ca, số ca tối đa, seed, chế độ sinh
  → sinh testcase mà không gọi API ứng dụng đích
  → tester xem request, expected, dữ liệu còn thiếu và nguồn căn cứ
  → xuất JSON / CSV / Postman Collection
  → tester điền biến môi trường và chạy bên ngoài tool
```

Các lựa chọn mặc định đề xuất, có thể điều chỉnh khi duyệt kế hoạch:

- V1 ưu tiên **generate → review → export**. Tool không gửi HTTP tới ứng dụng đích trong upload, preview, generation hay export; không probe `servers` và không đọc DB/source ứng dụng.
- Đầu vào bắt buộc duy nhất là OpenAPI. Không yêu cầu profile, base URL đang hoạt động, tài khoản thật, fixture thật, MongoDB, Docker hoặc adapter ứng dụng để sinh ca. LLM là dịch vụ tùy chọn riêng; `schema-only` chạy khi không có model.
- JSON là định dạng chuẩn lưu đầy đủ testcase; CSV phục vụ review/chạy thủ công; Postman phục vụ nhập request và chạy sau khi tester cấu hình môi trường. V1 chưa xuất mã pytest hoặc tự chạy test trên UI.
- Cần hỗ trợ điền placeholder sau khi xuất; không coi mọi ca sinh từ spec là có thể chạy thành công ngay trên hệ thống có trạng thái.
- Giữ stack hiện tại: Python 3.12, FastAPI, Pydantic, SQLite, một worker local; React/Vite. Tái sử dụng module phù hợp, không viết lại toàn bộ repo.

## 2. Điểm cần thay đổi trong code hiện tại

| Điểm hiện tại | Vướng mắc | Hướng thay đổi |
|---|---|---|
| `app/runs/manager.py`: builtin spec/profile/scenario QAirline | Runtime mặc định có preset theo tên ứng dụng | Tạo spec/generation service chung; UI mới chỉ liệt kê spec người dùng đã upload |
| `app/api/__init__.py`: tạo run cần `profile_id` | Upload chưa đủ để sinh bộ testcase độc lập | API generation mới không nhận hoặc cần target profile |
| `app/runs/suite.py`: preflight → planner → generate → HTTP → feedback | Ca mới phát sinh cùng quá trình gọi backend | Thêm workflow generation riêng, kết thúc bằng suite artifact |
| `engine/generation/case_generator.py`: nhận `TargetProfile`, đòi fixture cho tên ID | Thiếu DB/fixture làm ca bị chặn trước khi tester nhận được | Generator nhận generation context không có target connection; thiếu dữ liệu thành typed placeholder |
| `engine/spec/__init__.py` / `EndpointSpec` | Chưa biểu diễn đủ metadata export, như server, security scheme và serialization | Bổ sung metadata/provenance ở boundary phân tích spec, không đọc source ứng dụng |
| `orchestration/assistance.py` / `adapters/llm.py` | Prompt/contract chọn target hiện gắn feedback thực thi | Tạo strategy/prompt sinh offline và validator độc lập; tái sử dụng transport/config khi phù hợp |
| `frontend/src/App.jsx`, `RunForm.jsx`, `RunDetail.jsx` | Màn hình chính xoay quanh môi trường và run | Đổi màn hình chính thành spec → generation → testcase → export |
| `backend/Dockerfile` | Copy spec và benchmark QAirline vào image sản phẩm | Image mới chỉ chứa tool; upload spec là thao tác người dùng |

Giữ parser, các quy tắc sinh dữ liệu, intent validation và cơ chế storage có ích. Không gọi `run_suite()` rồi chặn HTTP như một cách giả lập generation: service mới phải có boundary riêng để có thể kiểm chứng không phụ thuộc execution.

## 3. Capability map và hướng phụ thuộc

| Module ID | Trách nhiệm | Phụ thuộc |
|---|---|---|
| `spec-library` | Upload, validate, lưu spec, liệt kê operation và metadata | — |
| `case-generation` | Mục tiêu, request template, placeholder, expectation, kiểm intent | `spec-library` |
| `generation-jobs` | API/queue/worker lưu tiến độ và kết quả sinh | `case-generation` |
| `case-review` | UI cấu hình, danh sách, chi tiết, cảnh báo, chọn ca xuất | `generation-jobs` |
| `case-export` | JSON/CSV/Postman từ suite chuẩn | `case-generation` |
| `llm-generation` | Đề xuất dữ liệu và ca bổ sung có kiểm soát | `case-generation` |
| `product-isolation` | Entry point/image độc lập và tách research/execution cũ | Các boundary đã có ở trên |

Thứ tự: contract chung → spec + generator → job/API → review/export → LLM → chuyển entry point/đóng gói. Module generation không import module thực thi, benchmark, reset hoặc adapter QAirline. Export không gọi generator hay model lại.

## 4. Contract đầu ra và tính trung thực của testcase

Tạo contract generation version riêng; không sửa ý nghĩa `RunReport`, `ExecutionTrace`, `PASS/FAIL` trong dữ liệu M0–M4.

### GeneratedSuite

- `schema_version`, `suite_id`, `generation_id`, spec digest và snapshot reference.
- Options: operation IDs, loại ca, seed, giới hạn ca, strategy và generator/prompt/model version nếu có.
- Danh sách testcase, biến môi trường, tổng hợp nguồn dữ liệu và warning.
- Số ca theo loại/readiness; operation có ca sinh và operation chưa hỗ trợ kèm lý do.
- Generation duration, số call/token model; không có runtime coverage, defect count hay verdict của API đích.

### GeneratedTestCase

| Nhóm | Nội dung bắt buộc |
|---|---|
| Định danh | `case_id`, operation ID, method/path, tiêu đề, intent/loại ca |
| Mục tiêu | Điều kiện đang thử và JSON Pointer tới ràng buộc spec |
| Request | Path/query/header/cookie/body templates; thông tin media type và serialization |
| Dữ liệu | Ví dụ, giá trị sinh theo schema hoặc biến cần tester cung cấp; nguồn cho từng loại |
| Điều kiện | Preconditions và hướng dẫn setup thủ công nếu cần tài nguyên tồn tại/trạng thái cụ thể |
| Expected | Assertion có căn cứ, nguồn spec và mức độ xác định; phần chưa biết ghi rõ |
| Readiness | `ready`, `needs_input`, `needs_review`, `unsupported`; lý do và danh sách phần còn thiếu |
| Provenance | Spec pointer, rule generator, seed; nhãn đề xuất LLM nếu có |

`ready` chỉ nói testcase đã có template/dữ liệu/assertion cần thiết trong phạm vi hỗ trợ; không chứng minh trạng thái DB hoặc credential thực tế. Base URL/auth dùng môi trường export riêng; UI vẫn cho thấy chúng phải được tester cấu hình trước khi chạy.

Ví dụ `GET /resources/{resourceId}`: tạo ca với biến tài nguyên có kiểu string/integer đúng schema và precondition “resource tồn tại”. Khi spec không cung cấp tài nguyên thật, testcase vẫn được lưu dưới `needs_input`; không bịa ID có thật và cũng không bỏ ca khỏi output. Kiểu biến được lưu riêng để khi resolve vào JSON body, integer không biến thành string.

Quy tắc expected:

1. Required/type/enum/boundary đọc trực tiếp từ schema là căn cứ cho **ý định request**. Một response `400` có trong operation chưa chứng minh đó là expected của mọi ca invalid.
2. Không tự đặt mọi ca valid thành HTTP 200, mọi ca negative thành 400/422. Status range/default phải giữ đúng ý nghĩa; thiếu mapping giữa điều kiện thử và response thì yêu cầu review.
3. Rule nghiệp vụ không có trong đặc tả, như hoàn ghế hay tính tổng tiền, không được hardcode. Mô tả tự nhiên hoặc LLM chỉ tạo đề xuất có nguồn cần xác nhận.
4. `schema-conforming` không đồng nghĩa tài nguyên tồn tại hoặc nghiệp vụ hợp lệ. Missing fixture là yêu cầu dữ liệu của tester, không phải lỗi backend được phát hiện.
5. Chưa chạy HTTP thì không ghi PASS/FAIL, executed/verified coverage hoặc “đã phát hiện defect”.

## 5. Phạm vi hỗ trợ generator V1

- OpenAPI 3.0/3.1 JSON/YAML, `$ref` nội bộ, path/operation parameters, request/response schema. Swagger 2.0 và external refs ghi unsupported rõ ràng ở V1; không tự tải URL ngoài.
- Sinh ca cơ bản theo required, type, enum, giới hạn số/độ dài/số phần tử, format có witness; positive, negative từng điều kiện, boundary và edge case có căn cứ.
- Ưu tiên request/parameter example hợp lệ, schema example/default hợp lệ, sau đó mới dữ liệu tổng hợp; ghi rõ nguồn. Không tin example sai schema.
- Biên số xử lý `multipleOf`, exclusive bounds và integer/number riêng; không tái sử dụng mặc định ±1 cho mọi số thực.
- Với combinator, recursive schema, nested mutation hoặc format/pattern chưa có witness: khai báo ma trận hỗ trợ và cảnh báo theo case/operation. Không đánh dấu supported khi chưa kiểm intent được.
- V1 sinh request body JSON. Form/multipart/file upload, callback/webhook và serialization chưa hỗ trợ vẫn hiển thị operation cùng lý do; không xuất request sai dưới nhãn ready.
- Chọn tất cả hoặc một nhóm operation; tổng số ca không vượt giới hạn người dùng. Phân bổ có tính tới operation/type để operation đầu không chiếm hết budget; seed xác định và dedup ổn định.
- Không tự ghép chuỗi create/read/delete dựa vào tên endpoint. Có thể hiển thị dependency candidate và precondition; tổng hợp stateful scenario tự động để V2.

## 6. API, storage và UI dự kiến

Tên endpoint dưới đây là **thiết kế mới, bao gồm các route được đề xuất và route hiện có**:

| Endpoint | Vai trò |
|---|---|
| `POST /api/specs`, `GET /api/specs`, `GET /api/specs/{id}` | Tái sử dụng boundary upload/đọc sau khi loại builtin application |
| `POST /api/generations` | Spec ID + operation IDs + case types + seed + max cases + mode; trả generation ID |
| `GET /api/generations`, `GET /api/generations/{id}` | Lịch sử và tiến độ job sinh |
| `POST /api/generations/{id}/cancel` | Hủy ở ranh giới batch; giữ bằng chứng và phân biệt kết quả partial |
| `GET /api/generations/{id}/cases` | Danh sách/lọc/phân trang testcase đã sinh |
| `GET /api/generations/{id}/export?format=json|csv|postman` | Export kết quả đã lưu; format/selection được validate |

- Spec repository độc lập `Manager` execution. Spec ID/digest bất biến theo nội dung; tên upload là metadata.
- Thêm bảng/namespace generation job/case/artifact, migration additive có version. Không ép generation vào `runs` có base URL hoặc profile bắt buộc; không xóa DB/report cũ.
- Job status: queued/running/completed/cancelled/error; case readiness là trường khác. Đọc lại artifact kiểm integrity; không nhầm failed generation thành testcase fail.
- Retry/resume không tạo trùng case hoặc âm thầm gọi LLM lại sau mất acknowledgement. Chính sách retry LLM/cost phải ghi rõ; artifact partial không trình bày như bộ ca hoàn chỉnh.
- UI mới: **Tải spec → Chọn phạm vi → Sinh testcase → Review → Xuất**. Màn hình đầu rỗng có hướng dẫn upload; không tự chọn QAirline/profile.
- Bảng testcase lọc theo operation, loại ca, readiness và có phần chi tiết request/expected/precondition/provenance. Cho chọn ca để xuất, sao chép request template; chỉnh sửa hàng loạt/testcase editor để V2.
- Worker là worker sinh testcase; API/UI không yêu cầu target health. Refresh/reload chỉ mở lại generation ID, không tạo job mới.

## 7. Thiết kế export

| Định dạng | Cam kết V1 |
|---|---|
| JSON | Đầy đủ contract version, request typed template, expected/provenance, unresolved variables, warnings và case selection |
| CSV | Mỗi dòng một ca; tiêu đề, method/path, intent, preconditions, request JSON, expected, readiness, nguồn; escaping đúng và tránh công thức spreadsheet từ dữ liệu spec |
| Postman Collection | Request dựng từ suite chuẩn, environment template cho base URL/auth/resource variables, mô tả precondition/expected và ID để truy ngược ca |

- Base URL lấy từ server template trong spec để gợi ý hoặc để biến trống nếu không có; không kết nối server. Tester có thể override khi chạy bên ngoài.
- Export biến môi trường chỉ chứa placeholder, không token/password thật; security scheme AND/OR và override theo operation phải được bảo toàn hoặc báo unsupported.
- Postman có manifest tổng số ca, số ca export được, ca còn thiếu dữ liệu và ca không hỗ trợ. Không âm thầm bỏ negative/needs-input cases để tạo bộ trông như hoàn chỉnh.
- Ca chưa resolve có nhãn và guard để không gửi request thiếu biến khi tester chạy collection; kiểm hành vi này trong runner thực tế khi triển khai. Request chưa biểu diễn đúng trong Postman giữ trong JSON/CSV và liệt kê là chưa export được.
- Chỉ sinh executable assertion khi đủ căn cứ; expected đề xuất vẫn là hướng dẫn review. Script kiểm thử được tạo từ template do tool kiểm soát, không thực thi script nằm trong spec hoặc output model.
- Kiểm parity giữa JSON, CSV, collection: request sau serialization, ID, intent và nguồn expected phải nhất quán. Đánh giá response schema trong Postman chỉ quảng bá đúng subset đã kiểm chứng; không giả định validator hỗ trợ đầy đủ OAS 3.0/3.1.

## 8. LLM ở workflow mới

- V1 có `schema-only` và `llm-assisted` cho generation. Không gọi chế độ mới là agent thích nghi theo response khi thực tế chưa có response.
- LLM đề xuất dữ liệu/witness và ca bổ sung trong operation/schema cho phép; deterministic generator là baseline. Feedback offline là lỗi validation/intent/duplicate, không phải kết quả backend.
- Mọi đề xuất qua typed contract, schema/intent validator và dedup. Model không thêm endpoint, đổi method, tạo credential, xác nhận ID tồn tại hay nâng business expected thành sự thật.
- Context chia theo operation/batch; không gửi cả spec lớn trong một request. Có ngân sách call/input/output/toàn job, timeout/cancel và log version/usage; byte estimate không được mô tả là token count chính xác.
- Cấu hình local hiện có được tái sử dụng; đề xuất thêm cấu hình output limit, timeout và tùy chọn provider như `enable_thinking` thay cho giá trị hardcode. Đây là công việc cần triển khai, không phải biến `.env` đã có.
- Provider lỗi phải hiển thị số ca schema-only, số ca LLM được chấp nhận và số proposal bị loại; fallback không được mang nhãn thành công của LLM.

## 9. Chuyển đổi và tách QAirline khỏi sản phẩm

1. Xây đường generation riêng chạy song song code cũ để kiểm thử, dùng bảng/contract mới và cùng dependency runtime.
2. Đưa generation lên màn hình mặc định khi luồng upload → export đã đạt. Entry point sản phẩm mới không khởi tạo execution `Manager`, nạp spec/profile QAirline hoặc expose API tự chạy target.
3. Tách code reset/seed/benchmark/experiment và execution cũ thành entry point/thư mục research-legacy riêng. Giữ cơ chế đọc report lịch sử tại entry point legacy có hướng dẫn; không phục vụ legacy qua đường mặc định của sản phẩm mới.
4. Bỏ các `COPY QAirline/...`, benchmark và preset application khỏi image sản phẩm. Tool vẫn khởi động/sinh/export khi checkout/package không chứa `QAirline/` hay catalog benchmark.
5. Giữ repo ứng dụng QAirline và benchmark như tài sản nghiên cứu riêng; V1 không sửa controller/model/seed của ứng dụng, không xóa report hoặc dừng các tmux hiện có trong công việc lập kế hoạch.
6. Chỉ loại code legacy sau khi kiểm consumer/report và có kế hoạch riêng; không xóa test cũ để che regression. Test research được tách suite, các test lõi liên quan vẫn giữ.

## 10. Giai đoạn và thứ tự bàn giao

| Giai đoạn | Task | Kết quả có thể kiểm chứng |
|---|---|---|
| P1 — Contract/spec độc lập | G01–G03 | Upload/đọc spec qua service chung, không có preset ứng dụng |
| P2 — Generator offline | G04–G06 | Một lệnh/harness sinh suite từ spec không có target đang chạy |
| P3 — Job/API | G07–G09 | API tạo job, worker lưu ca, xem lại/cancel được |
| P4 — Review + export cơ bản | G10–G12 | Tester upload trên UI, xem ca, tải JSON/CSV; checkpoint demo đầu tiên |
| P5 — Portability/LLM | G13–G15 | Postman import/run với môi trường tester; LLM sinh offline có kiểm tra |
| P6 — Chuyển sản phẩm | G16–G18 | Default UI/API/worker/image hoàn toàn không cần QAirline/research |
| P7 — Nghiệm thu | G19–G21 | Cross-spec/offline/browser/export checks và hướng dẫn mới |

Task chi tiết và phụ thuộc trong checklist riêng. Mỗi task S/M (tối đa khoảng 5 file); nếu vượt một phiên làm việc phải tách tiếp trước khi code. Đánh giá lại effort sau P2 vì mức hỗ trợ schema và serialization là rủi ro lớn nhất; không coi các giai đoạn là cam kết ngày hoàn thành.

## 11. Nghiệm thu bắt buộc

1. **Không có ứng dụng đích:** trong sandbox kiểm thử không có thư mục/backend/DB QAirline, `schema-only` vẫn upload → generate → review → export. Không yêu cầu Docker/Node QAirline hoặc bất kỳ profile nào.
2. **Không có target traffic:** test chặn mọi egress từ generation process; schema-only vẫn đạt. LLM mode chỉ cho phép request tới provider cấu hình; spec server, external ref, callback, description URL không được gọi.
3. **Đầu vào đa ứng dụng:** dùng tối thiểu ba spec — bản QAirline được upload như file bình thường, Catalog, và spec tổng hợp có tên/path/ID khác, thiếu `servers`, enum, biên, auth và error-response chưa rõ. Không nhánh theo tên ứng dụng.
4. **Tính đúng ca:** positive thỏa schema hỗ trợ; negative vi phạm đúng điều kiện dự kiến; boundary thật sự nằm tại/ngoài biên. Case không chứng minh được phải có readiness/lý do thay vì nhãn ready.
5. **Tính trung thực:** không sinh expected nghiệp vụ chắc chắn từ tên field/LLM; không hiển thị PASS/FAIL/defect/executed coverage cho bộ chưa chạy; không ép đủ 30–50 ca bằng bản sao.
6. **Export dùng được:** import collection thực tế; tester điền env và chạy trên test double do kiểm thử bên ngoài dựng. Request/assertion/typed variable đúng; unresolved guard hoạt động. Generation service không thực hiện bước chạy này.
7. **Tái lập/lịch sử:** schema-only cùng spec/options/seed/generator version cho cùng nội dung ca (ngoại trừ ID job/thời gian); reload/restart không mất bộ đã hoàn thành. LLM lưu output đã chấp nhận để đọc/export lại, không hứa tái lập suy luận của provider.
8. **Regression/migration:** dữ liệu M0–M4 không bị ghi lại theo contract mới; legacy vẫn đọc report. Image mới không chứa QAirline source/spec/benchmark cài sẵn.

Các lệnh có sẵn để kiểm regression khi triển khai (chạy ở đúng thư mục):

```bash
# tool/backend, conda activate apitesting
python -m pytest -q
python -m ruff check app tests scripts
python -m ruff format --check app tests scripts
python -m pip check

# tool/frontend
npm run build
```

Các nhóm test `tests/test_generation_*.py`, script smoke generation và browser spec được đề xuất trong checklist **chưa tồn tại**; chỉ dùng lệnh tương ứng sau khi task tạo chúng. Kiểm UI thật với backend/worker mới, không chỉ mock API. Tài liệu Postman/provider phải đối chiếu nguồn chính thức khi triển khai exporter/integration.

## 12. Rủi ro, ngoài phạm vi và quyết định còn mở

| Rủi ro | Cách xử lý |
|---|---|
| OpenAPI thiếu ID, credential, trạng thái hoặc business rule | Typed placeholders + preconditions + readiness; tester bổ sung bên ngoài |
| Spec có schema/serialization phức tạp | Ma trận hỗ trợ, kiểm intent và unsupported rõ ràng; không xuất request sai như ready |
| Spec chứa secret/script hoặc instruction hướng model | Xem nội dung upload là dữ liệu, lọc dữ liệu nhạy cảm trước prompt/export và không thực thi code từ đó |
| Spec lớn làm model quá context/chậm | Chia batch, giới hạn job/call, output/timeout cấu hình, fallback có nhãn |
| Code cũ âm thầm nạp Manager/QAirline | Import-boundary test + smoke package thiếu các thư mục nghiên cứu |
| Export sai kiểu hoặc expected sai semantics | Contract chung + round-trip + runner integration + review warning |

Ngoài phạm vi V1: execution trên UI, target profiles/auth vault, reset DB, tự đăng nhập/lấy token, stateful sequence synthesis, xác minh nghiệp vụ bằng DB, benchmark detection/accuracy, multi-agent, testcase editor đầy đủ, pytest export, Swagger 2.0, external refs và multipart/file execution. Những khả năng này có thể lập kế hoạch V2 riêng; không thêm ngầm vào G01–G21.

Quyết định cần xác nhận khi duyệt: bộ format JSON/CSV/Postman; mức ưu tiên hỗ trợ schema/media type ngoài JSON; có cần sửa trực tiếp testcase trên UI ở phiên bản sau. Không có câu hỏi nào trong số này ngăn việc bàn giao bản kế hoạch hiện tại.
