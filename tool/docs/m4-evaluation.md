# M4 — AI tùy chọn, benchmark độc lập và thực nghiệm

M4 có ba chế độ dùng chung executor, oracle và storage: `schema-only`, `one-shot-llm`, `agent-assisted`. Benchmark chỉ được chấm **sau run**, không đưa nhãn ẩn vào generator/planner. Trạng thái kiểm chứng thực tế và các gate còn mở nằm trong [bằng chứng M4](../../tasks/evidence/m4.md) và [checklist](../../tasks/todo.md).

Các lệnh Python dưới đây chạy tại `tool/backend`, sau `conda activate apitesting`, Python **3.12.x**. Dùng dependency đã khóa trong `requirements-dev.lock` hoặc `requirements.lock`. Adapter LLM dùng `httpx` đã có trong lockfile; không phải cài SDK riêng. API/worker dùng cùng `APITEST_DATA_DIR`.

## 1. Chạy ba chế độ

`schema-only` hoạt động không có API key. Chế độ LLM cần nhà cung cấp hỗ trợ giao thức Chat Completions, JSON mode và `max_completion_tokens`. Không phải mọi dịch vụ tương thích đều hỗ trợ đủ các trường này; khi dịch vụ từ chối, run ghi lỗi/fallback thay vì giả lập kết quả.

Tại `tool/backend`, tạo cấu hình local một lần:

```bash
cp .env.example .env
```

Điền `APITEST_LLM_MODEL`, `APITEST_LLM_BASE_URL`, `APITEST_LLM_API_KEY` trong `.env`. API/worker/CLI tự nạp **`tool/backend/.env`** trước khi đọc cấu hình; biến môi trường đã có được ưu tiên. Giá trị `${...}` được giữ nguyên, không nội suy. Khởi động lại API và worker sau khi sửa file. Trên PowerShell dùng `Copy-Item .env.example .env`. File `.env` bị gitignore; không ghi key vào source, profile hoặc báo cáo.

Với model local, có thể dùng URL HTTP loopback và không có key. Remote phải HTTPS; không follow redirect. Có thể đổi tên biến chứa key qua `APITEST_LLM_KEY_ENV`. Chi phí USD chỉ tính khi đặt cả hai biến `APITEST_LLM_INPUT_PRICE_PER_MILLION` và `APITEST_LLM_OUTPUT_PRICE_PER_MILLION`; thiếu giá thì báo `null`.

Khởi động API cổng **8111**, worker và UI theo [README](../README.md). UI lấy trạng thái model từ `/api/capabilities`, cho chọn chế độ ở form sinh ca và khóa chế độ LLM khi thiếu cấu hình. UI xem trước mục tiêu và ca ban đầu; ca phát sinh xuất hiện trong quá trình chạy.

CLI, với spec/profile đã đăng ký trong cùng kho dữ liệu:

```bash
python -m app.cli enqueue --spec-id qairline --profile-id <profile-id> --suite --mode schema-only --max-cases 10 --output ../data
python -m app.cli enqueue --spec-id qairline --profile-id <profile-id> --suite --mode agent-assisted --max-cases 10 --llm-max-calls 10 --llm-token-budget 16000 --output ../data
python -m app.worker --once --data-dir ../data
```

Kiểm tra `python -m app.cli enqueue --help` nếu cần chọn operation/seed. `one-shot-llm` gọi model một lần, đóng băng danh sách mục tiêu trước feedback; hết kế hoạch thì dừng. `agent-assisted` chọn mục tiêu và có thể đề xuất dữ liệu theo feedback gần nhất. LLM chỉ chọn trong runtime targets được tạo từ spec; chưa tự bổ sung loại coverage hoặc dependency mới ngoài hợp đồng hiện có.

Output model được kiểm bằng Pydantic và allowlist target/field. Model không sửa URL đích, method, oracle hay approval; dữ liệu invalid có chủ đích được giữ nguyên. Dữ liệu đề xuất cho ca khác phải vượt qua Intent Validator. Giới hạn tối đa hai repair valid vẫn thuộc workflow xác định. Adapter ghi journal call/usage, model/prompt version, hash prompt/proposal; không lưu prompt thô, output thô hoặc API key. Call lỗi/timeout vẫn tiêu tốn budget bảo thủ. Schema fallback của agent được ghi rõ; one-shot lỗi không âm thầm đổi thành baseline schema-only.

Đã kiểm bằng provider giả lập và HTTP target thật local. **Chưa có thực nghiệm provider LLM thật trong môi trường này.** JSON mode kèm kiểm tra cục bộ không đồng nghĩa với server bảo đảm strict JSON Schema. Giao thức tham khảo: [Chat Completions](https://developers.openai.com/api/reference/resources/chat), [Structured Outputs và JSON mode](https://developers.openai.com/api/docs/guides/structured-outputs).

## 2. Chuẩn bị và duyệt reference suite

Các lệnh dưới đây tự tạo backend/MongoDB thử nghiệm có ownership marker, reset từng sample và dọn tài nguyên; không dùng DB QAirline đang chạy. Cần Docker, `mongo:7`, Node.js và dependency backend QAirline đã cài.

```bash
python -m scripts.verify_m4_reference
# Chỉ kiểm hai scenario, không lặp 76 sample:
python -m scripts.verify_m4_reference --limit 0
node ../../benchmark/qairline/catalog.test.js
```

Output: `tool/data/m4-reference-<id>/reference-review/`, mỗi sample có request/response đã che secret, trạng thái trước–sau, source/seed digest, sample hash và kết quả đối chiếu **expected hiện vẫn draft**. Kết quả quan sát PASS không tự phê duyệt oracle; FAIL cũng không tự bác oracle. Xem [quy trình review](../../benchmark/qairline/README.md).

Sau khi một thành viên độc lập thực sự đối chiếu yêu cầu/spec và bằng chứng, chính reviewer chạy:

```bash
python -m app.benchmark.review --catalog ../../benchmark/qairline --id createAircraft.valid --reviewer '<tên reviewer>' --evidence ../data/m4-reference-<id>/reference-review/createAircraft.valid.json --authority '<nguồn yêu cầu đã thống nhất>' --rationale '<căn cứ chấp thuận từng assertion>'
```

Lệnh kiểm sample hash, từ chối người thu thập evidence tự duyệt, từ chối evidence thiếu trace hoặc chưa đủ điều kiện. Lệnh sao chép evidence vào catalog, ghi người/thời gian/nguồn/hash và `readiness=ready`. Có thể duyệt oracle đúng dù implementation đang FAIL. Sửa định nghĩa sample sau phê duyệt cần review lại; loader phát hiện thay đổi với `definition_sha256` do lệnh review tạo. Catalog legacy chưa có digest vẫn cần người duyệt kiểm lại.

Các sample chưa rõ yêu cầu vẫn để draft/needs-rule-review, không đổi expected để làm backend pass. Không cần chạy lệnh review hàng loạt để hoàn thành checklist. Hai scenario được kiểm chứng riêng; evaluator endpoint ở mục sau chưa cộng sequence coverage vào năm metric.

## 3. Chấm độc lập sau run

CLI dùng đúng **file spec có cùng SHA-256 với run**:

```bash
python -m app.cli evaluate <run-id> --benchmark ../../benchmark/qairline --spec ../../QAirline/specs/qairline_openapi.json --scope core --output ../data
```

UI có bảng benchmark riêng trong chi tiết run: chấm sau khi chạy xong, xem mẫu số/loại trừ và tải JSON. API là `POST /api/runs/<id>/evaluate`, `GET /api/runs/<id>/evaluation`. Với spec ngoài QAirline, người vận hành đặt `APITEST_BENCHMARK_DIR` tới catalog tương ứng; API không nhận đường dẫn tùy ý từ browser. Chấm nghiệp vụ có snapshot/fault labels bằng CLI; API hiện chỉ chấm evidence sẵn trong report. Kết quả được lưu riêng ở `data/evaluations/<run-id>/`, có hash và kiểm tra integrity khi đọc lại.

Chỉ nghĩa vụ `readiness=ready`, oracle approved có reviewer, ngày và evidence mới vào mẫu số. Matching dựa trên method/path, nội dung request, precondition và evidence độc lập; không tin nhãn `intent_valid` hoặc coverage của engine.

| Metric | Cách tính và giới hạn |
|---|---|
| API Endpoint Coverage | Số operation có ít nhất một nghĩa vụ được chấm / số operation có nghĩa vụ approved-ready trong phạm vi chọn. Kèm obligation coverage riêng; không tương đương bao phủ mọi nhánh code. |
| Test Case Validity | Ca thỏa mục tiêu semantic / ca có ý định đối chiếu được với nghĩa vụ approved. Ca chứng minh sai ý định tính invalid; ca không đối chiếu được là unscorable. Không phải tỷ lệ mọi request hợp lệ theo schema vì negative test phải được phép sai schema. |
| Response Validation Accuracy | Quyết định engine đúng oracle tham chiếu / quyết định `(attempt_id, obligation_id)` chấm được. Đối chiếu đúng phạm vi assertion; abstention UNKNOWN vẫn ở mẫu số. Không lấy verdict toàn kịch bản để đại diện một status check. |
| Defect Detection Rate | Lỗi approved, đã xác nhận hiện diện và được assertion FAIL đúng check phát hiện / tập lỗi approved đã xác nhận hiện diện trong run. Không dùng số mutant đã tạo làm số lỗi phát hiện. |
| Testing Time | `run.duration_seconds` của báo cáo bất biến, đơn vị giây. Không bao gồm tạo môi trường trước run hoặc bước chấm benchmark sau run. |

Mẫu số bằng 0 trả `null`; không ghi 0% hoặc 100%. Bộ QAirline hiện chưa có oracle approved, vì vậy bốn metric phụ thuộc nhãn chưa có số liệu chính thức.

Alignment validity hiện hỗ trợ positive `valid`, negative thiếu trường và enum có selector tương ứng; intent khác chưa có mapping độc lập thì unscorable, không tự tính đúng vì request vô tình khớp mục tiêu khác. Đây là phạm vi mẫu số cần ghi khi báo cáo kết quả.

Có thể bổ sung evidence qua `--observations <facts.json>` và `--faults <faults.json>`. Facts được khóa theo `case_id`, chứa các precondition, snapshot và assertion nghiệp vụ **thu thập ngoài engine**. `app/benchmark/observation.py` minh họa observer QAirline tùy chọn; parser/generator không phụ thuộc observer này. Trường `assertions` ánh xạ loại assertion tới `PASS/FAIL`; muốn chấm accuracy nghiệp vụ còn cần `engine_assertion_map` ánh xạ loại đó tới check của engine. Thiếu ánh xạ/evidence phải abstain, không suy ra nhãn từ chính validator đang được chấm.

Fault evidence cho một run có dạng:

```json
{
  "faults": [{
    "id": "<fault-id>",
    "review": "approved",
    "approved_by": "<reviewer>",
    "verification_evidence": ["<bằng chứng đối chứng và biến thể>"],
    "verified_present": true,
    "evidence": [{"case_id": "<case trong run>", "check": "<check-id không gồm attempt prefix>"}]
  }]
}
```

Đây là định dạng nhập sau review, không phải nhãn để copy mặc định. `verification_evidence`, mapping và kết luận fault-present thuộc trách nhiệm reviewer; chưa có bộ tự động xuất nhãn approved. Report trace bị che trường nhạy cảm có thể không còn đủ evidence để chấm security; sử dụng snapshot độc lập hoặc ghi unscorable.

## 4. Lỗi đối chứng và thực nghiệm

```bash
python -m scripts.verify_m4_faults
python -m scripts.experiment_m4 --seeds 7 13 29 --max-cases 6
python -m scripts.experiment_m4 --summarize ../data/m4-experiments-<id>/experiments.json
```

Ba mutant thủ công ở `tool/fixtures/qairline-mutants.cjs`: tính sai giá Booking, không hoàn ghế khi hủy và sai cấu trúc response Passenger. Chỉ nạp vào backend thử nghiệm được xác minh ownership, bằng tùy chọn `IsolatedQAirline(..., mutant=<id>)`. Script verifier chạy bản đối chứng và từng biến thể trên DB mới, giữ trace/source digest. Manifest fault và evidence không được đưa vào prompt/engine. Xác nhận mutant hiện diện chưa phải kết quả DDR của agent.

Harness thực nghiệm chạy ba nhánh × ba seed với spec, fixture/rule/scenario công khai, reset clock và ngân sách giống nhau; không gọi đây là track chỉ có OpenAPI. Nhánh one-shot dùng một call; agent dùng feedback trong budget đã khai báo. Báo cáo lưu config/version/run gốc và tổng hợp trung vị, min/max, độ lệch chuẩn. Thiếu model ghi `unavailable`, không thế bằng stub. `comparison_complete` yêu cầu đủ ba nhánh, ít nhất ba seed và cả năm metric có số liệu. Harness mặc định chạy bản đối chứng; DDR trên mutant cần các run biến thể cùng fault evidence đã review, không tự suy ra từ verifier.

Kết quả đã chạy: ba lượt schema-only (6 ca/lượt), sáu lượt LLM unavailable. Chưa có kết luận nhánh nào tốt hơn. Muốn kết luận riêng dependency/feedback cần thêm ablation; hiện chưa triển khai hai nhánh ablation đó.

## 5. Kiểm tra API ngoài QAirline và đóng gói

```bash
python -m scripts.smoke_m4_catalog
python -m scripts.doctor
python -m scripts.smoke_m4_ui
```

Catalog API ở `fixtures/catalog_api.py` có ID số nguyên, OpenAPI 3.1, valid/invalid/boundary và chuỗi tạo–đọc–xóa. Smoke tự chạy target, không nạp adapter QAirline hoặc dùng MongoDB. Không cần DB adapter khi chỉ kiểm contract. Một API độc lập giúp phát hiện coupling, không chứng minh hỗ trợ mọi OpenAPI/logic nghiệp vụ.

Chạy target này thủ công: `python -m uvicorn fixtures.catalog_api:app --host 127.0.0.1 --port 5111`; tải spec từ `/openapi.json` lên UI, đặt `tool/examples/catalog/profile.json` vào `tool/data/profiles/catalog.json`. Người vận hành có thể thêm plan tại `data/scenarios/<spec-id>/*.json`; example `tool/examples/catalog/create-read-delete.json` minh họa typed capture/binding. Preset Booking chỉ hiển thị cho QAirline.

Từ gốc repo, đóng gói sản phẩm:

```bash
docker compose --env-file tool/backend/.env -f tool/compose.yaml up --build api worker
```

Tạo `.env` như trên trước khi dùng `--env-file`; bỏ tùy chọn đó nếu chỉ dùng mặc định/schema-only. File secret không được đóng vào image. Mở `http://127.0.0.1:8111`: image chứa UI đã build, API và worker chia sẻ storage. Compose không cài QAirline. Profile trong container phải dùng host/IP reachable từ container và allowlist tương ứng, không dùng loopback của host. Công cụ reset QAirline dùng Docker/Node ở host; image sản phẩm chưa kèm môi trường thực nghiệm này.

Sau khi build, tại `tool/backend`: `python -m scripts.smoke_m4_package` kiểm hai image trên storage trống, cổng tạm và dọn container. Đã kiểm Linux container với Python 3.12.16; đây không phải bằng chứng fresh install trên Windows. Để chốt T01/T28, cần thành viên Windows cài dependency, chạy doctor/test/build/smoke UI và lưu log/version. Runtime artifact trong `tool/data` bị gitignore; lưu/chia sẻ review pack có kiểm soát hoặc tái tạo bằng các lệnh trên khi đổi máy.
