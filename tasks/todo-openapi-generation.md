# Checklist: Sinh testcase độc lập từ OpenAPI — V1

Nguồn: [plan-openapi-generation.md](plan-openapi-generation.md). Trạng thái 2026-12-04: **Đã triển khai luồng sản phẩm và kiểm thử tích hợp**. Checklist dưới đây giữ tiêu chí chi tiết cho từng đầu việc. Xem [bằng chứng triển khai](evidence/generation-v1.md) và [hướng dẫn sử dụng](../tool/docs/generation-v1.md) để đối chiếu các điểm đã kiểm chứng và giới hạn hiện tại. Đây là task-list target của hướng generation; [todo.md](todo.md) giữ lịch sử M0–M4.

Mỗi task có một owner khi bắt đầu, scope S/M, tối đa khoảng 5 file. Hoàn thành phải ghi lệnh/kết quả và evidence thực tế; không đánh dấu vì đã tạo tài liệu. Các checkpoint là kiểm tra chuyển giai đoạn trong phạm vi đã duyệt, không yêu cầu hỏi lại cho từng thao tác triển khai thông thường.

## P1 — Contract và spec độc lập

- [ ] **G01 — Contract generation riêng**. Phụ thuộc: không. Scope: M.
  - Acceptance: GeneratedSuite/TestCase/Options có version, readiness, provenance, typed variables và expected chưa xác định; không cần profile/base URL/run verdict.
  - Verify: contract round-trip, input không hợp lệ, placeholder integer và testcase chưa chạy không mang PASS/FAIL.
  - Files: `app/contracts/generation.py`, `tests/test_generation_contracts.py`, ví dụ suite JSON trong `backend/examples/`.
- [ ] **G02 — Metadata spec cho generator/export**. Phụ thuộc: G01. Scope: M.
  - Acceptance: giữ server variables, security schemes/override, media type, parameter style/explode, examples và source pointer; schema chưa hỗ trợ có reason.
  - Verify: fixtures OpenAPI 3.0/3.1, thiếu servers, override security, example sai schema; parser không gọi external ref.
  - Files: `app/contracts/__init__.py`, `engine/spec/__init__.py`, `tests/test_generation_spec.py`, fixture spec tổng hợp.
- [ ] **G03 — Spec service không builtin ứng dụng**. Phụ thuộc: G02. Scope: M.
  - Acceptance: upload/list/describe từ storage chung, không khởi tạo execution Manager; storage mới không tự có QAirline.
  - Verify: service test thiếu toàn bộ cây thư mục QAirline/benchmark, spec digest/name và upload lỗi; API cũ được kiểm regression nếu đang dùng chung repository.
  - Files: `app/specs/service.py`, `app/specs/storage.py`, `tests/test_generation_specs_service.py`, boundary tích hợp upload khi cần.

**Checkpoint P1:** import được service độc lập; mô tả spec khác ứng dụng và không có preset hay network access.

## P2 — Sinh offline

- [ ] **G04 — Baseline và typed placeholder**. Phụ thuộc: G01–G03. Scope: M.
  - Acceptance: positive JSON/parameters theo schema hỗ trợ; example hợp lệ được ưu tiên; resource/auth thiếu biểu diễn bằng biến và precondition, không cần DB.
  - Verify: nested body, ID integer/string, thiếu fixture, example sai schema và schema không sinh được witness.
  - Files: `app/generation/data.py`, `app/generation/placeholders.py`, `tests/test_generation_data.py`, test fixture.
- [ ] **G05 — Negative và boundary có intent**. Phụ thuộc: G04. Scope: M.
  - Acceptance: required/type/enum/bounds mutations có provenance; mỗi ca vi phạm đúng điều kiện; number/exclusive/multipleOf xử lý đúng hoặc ghi unsupported.
  - Verify: positive controls, one-condition negatives, biên số thực, minItems=0, nested/combinator fallback; không đổi negative thành positive khi sửa dữ liệu.
  - Files: `app/generation/targets.py`, `app/generation/cases.py`, `app/generation/intent.py`, `tests/test_generation_cases.py`.
- [ ] **G06 — Expected, dedup và suite builder**. Phụ thuộc: G05. Scope: M.
  - Acceptance: expected gắn nguồn/mức xác định; chọn operation/type và budget phân bổ; seed/dedup ổn định, không gọi executor.
  - Verify: spec chỉ có 200 không tự sinh expected 400; status range/default; duplicate/max-case; cùng seed có nội dung ca tương đương; egress bị chặn.
  - Files: `app/generation/expectations.py`, `app/generation/service.py`, `tests/test_generation_service.py`, fixture expectations.

**Checkpoint P2:** harness nhận spec và trả suite có valid/invalid/boundary/needs-input mà không có target/profile/LLM.

## P3 — Job, worker và API

- [ ] **G07 — Generation storage**. Phụ thuộc: G06. Scope: M.
  - Acceptance: namespace/bảng generation additive, version/artifact/hash, danh sách ca; không ghi đè schema/report của runs cũ.
  - Verify: fresh DB, DB đang có report M0–M4, restart/read integrity, artifact hỏng và duplicate case ID.
  - Files: `app/generation/storage.py`, migration tương ứng trong `app/storage/`, `tests/test_generation_storage.py`.
- [ ] **G08 — Worker generation**. Phụ thuộc: G07. Scope: M.
  - Acceptance: queue/lock/heartbeat, progress, cancel và kết quả partial; không preflight/reset/HTTP target; resume không nhân đôi ca hoặc lặp LLM call không rõ outcome.
  - Verify: worker once, hai worker tranh job, cancel/restart tại ranh giới batch; giữ status/error đúng và call journal.
  - Files: `app/generation/jobs.py`, `app/generation/worker.py`, `tests/test_generation_jobs.py`, test worker subprocess.
- [ ] **G09 — API generation**. Phụ thuộc: G03, G08. Scope: M.
  - Acceptance: create/list/detail/cases/cancel, validate options, pagination và spec snapshot; không nhận target profile.
  - Verify: API thật với storage/worker, bad spec ID/options, cancelled/partial suite, capabilities schema-only khi model chưa cấu hình.
  - Files: `app/api/generations.py`, `app/generation/main.py` (entry point mới), `tests/test_generation_api.py`, capability boundary.

**Checkpoint P3:** API → queue → worker → suite persisted; schema-only chạy khi network egress bị chặn.

## P4 — UI review và export cơ bản

- [ ] **G10 — UI upload/chọn phạm vi/sinh**. Phụ thuộc: G09. Scope: M.
  - Acceptance: empty state upload, operation/type/max-cases/seed/mode; không bắt chọn profile; generation ID lưu trong URL.
  - Verify: flow upload spec mới, lỗi spec, tạo job một lần, reload không enqueue lại; keyboard labels và layout nhỏ.
  - Files: `src/components/GenerationForm.jsx`, `src/hooks/useGeneration.js`, `src/components/GenerationWorkspace.jsx`, browser spec generation.
- [ ] **G11 — UI testcase review**. Phụ thuộc: G10. Scope: M.
  - Acceptance: danh sách/lọc/chọn ca, request/expected/precondition/provenance/readiness; số ca chưa support và thiếu dữ liệu luôn thấy được.
  - Verify: positive/negative/needs-input/needs-review, partial job, pagination/selection; không có PASS/FAIL hoặc coverage executed trên generation.
  - Files: `src/components/GeneratedCases.jsx`, `src/components/GeneratedCaseDetail.jsx`, `src/style.css`, browser spec generation.
- [ ] **G12 — Export JSON/CSV từ suite chuẩn**. Phụ thuộc: G07, G11. Scope: M.
  - Acceptance: download all/selected cases, contract JSON đủ thông tin và CSV đúng escaping; không gọi model/generator lại.
  - Verify: JSON round-trip, IDs/counts tương ứng UI, CSV Unicode/newline/formula input, export partial có nhãn và file lỗi integrity bị từ chối.
  - Files: `app/generation/export.py`, `app/api/generations.py`, `tests/test_generation_export.py`, UI nút export.

**Checkpoint P4 — Demo đầu tiên:** tester upload bất kỳ spec hỗ trợ → sinh → review → tải JSON/CSV, toàn bộ target apps đều tắt.

## P5 — Postman và LLM offline

- [ ] **G13 — Postman exporter**. Phụ thuộc: G12. Scope: M.
  - Acceptance: collection + environment template + manifest; đúng typed variable/serialization/auth; expected chưa chắc chắn không thành assertion chắc chắn; unresolved guard.
  - Verify: import Postman/runner thực tế với test double do harness dựng bên ngoài generator; không gửi ca chưa resolve; request/ID/expected parity và unsupported report.
  - Files: `app/generation/export_postman.py`, exporter registry, `tests/test_generation_postman.py`, script smoke Postman.
- [ ] **G14 — Strategy LLM generation**. Phụ thuộc: G06, G08. Scope: M.
  - Acceptance: prompt/typed proposal offline, validation/dedup, batch và ngân sách; provider timeout/output/thinking cấu hình; fallback có nguồn rõ.
  - Verify: mock provider cho JSON lỗi, proposal sai endpoint/intent/credential, timeout/token limit và prompt injection; một smoke provider thật tùy cấu hình được ghi evidence riêng.
  - Files: `app/generation/llm.py`, `app/adapters/llm.py` hoặc transport chung tách ra, `tests/test_generation_llm.py`, `.env.example`.
- [ ] **G15 — UI mode/usage generation**. Phụ thuộc: G11, G14. Scope: M.
  - Acceptance: `schema-only` / `llm-assisted`, options model budget trong phạm vi cho phép, usage và proposal accepted/rejected/fallback; không hứa feedback từ API đích.
  - Verify: model thiếu/lỗi/đạt, budget exhausted và job partial; schema-only chứng minh zero LLM calls.
  - Files: `src/components/GenerationForm.jsx`, `src/components/GenerationWorkspace.jsx`, API capability generation, browser spec generation.

**Checkpoint P5:** testcase mang đi chạy được bằng exporter hỗ trợ; model chỉ bổ sung generation offline và mọi output được kiểm.

## P6 — Chuyển default product và cô lập research

- [ ] **G16 — Backend entry point độc lập**. Phụ thuộc: G09, G14. Scope: M.
  - Acceptance: main/worker sản phẩm trỏ generation; execution/benchmark/reset ở entry point research riêng; import generation không import QAirline/target executor.
  - Verify: API routes sản phẩm không expose target execution, khởi động khi thiếu research/application folders; legacy entry point vẫn đọc report cũ.
  - Files: `app/main.py`, `app/worker.py`, `app/research_main.py`, `tests/test_generation_boundaries.py`, legacy startup boundary.
- [ ] **G17 — Frontend default và lịch sử generation**. Phụ thuộc: G12, G15, G16. Scope: M.
  - Acceptance: trang chính generation, lịch sử theo generation ID; legacy run screen không là bước bắt buộc hoặc default; không tên/profile QAirline dựng sẵn.
  - Verify: fresh storage empty, reload/restart, lịch sử completed/cancelled/error; route legacy nếu còn được mô tả riêng.
  - Files: `src/App.jsx`, `src/components/GenerationWorkspace.jsx`, frontend API client, browser spec generation.
- [ ] **G18 — Package chỉ có tool**. Phụ thuộc: G16–G17. Scope: M.
  - Acceptance: Dockerfile/Compose không copy QAirline/spec/benchmark; image chạy UI/API/worker generation với storage mới.
  - Verify: build context tối thiểu không chứa các thư mục ứng dụng/research, upload spec runtime rồi sinh/export; smoke dọn đúng tài nguyên đã tạo.
  - Files: `backend/Dockerfile`, `compose.yaml`, `backend/Dockerfile.dockerignore`, `scripts/smoke_generation_package.py`.

**Checkpoint P6:** bản phân phối/default entry point độc lập hoàn toàn ứng dụng đích; demo không cần tmux qairline.

## P7 — Nghiệm thu và tài liệu

- [ ] **G19 — Cross-spec/no-network acceptance**. Phụ thuộc: G13–G18. Scope: M.
  - Acceptance: tối thiểu ba spec ứng dụng khác nhau, QAirline chỉ qua upload; generation offline, intent/expected/readiness đúng; không special-case tên/ID ứng dụng.
  - Verify: test boundary AST/import, no-egress runtime, deterministic seed, số ca không vượt budget và không tăng count bằng duplicate.
  - Files: `tests/test_generation_acceptance.py`, fixture QAirline OpenAPI chỉ phục vụ test, fixture spec Catalog, fixture spec tổng hợp, smoke script generation.
- [ ] **G20 — Browser demo thật và regression**. Phụ thuộc: G19. Scope: M.
  - Acceptance: Chrome thật upload → generate → filter/detail → download, model optional/cancel/reload; old core tests không bị bỏ hoặc nới assertion để pass.
  - Verify: pytest suite lõi + suite research được tách rõ, frontend build, Playwright trên stack generation thật; lưu log/testcase artifacts và các giới hạn chưa kiểm.
  - Files: `frontend/tests/generation.spec.js`, `scripts/smoke_generation_ui.py`, browser harness/config nếu cần, `tasks/evidence/generation-v1.md`.
- [ ] **G21 — Hướng dẫn sử dụng và chuyển đổi**. Phụ thuộc: G20. Scope: M.
  - Acceptance: README theo upload/generate/review/export, ma trận hỗ trợ, placeholder/expected và hướng dẫn Postman; research guide giữ cách đọc artifact cũ, task M4 chưa xong không bị đánh dấu hoàn tất.
  - Verify: một tester làm theo guide từ storage mới và import collection; đối chiếu docs với endpoint/CLI/format thực tế, ghi người kiểm và kết quả.
  - Files: `tool/README.md`, `tool/docs/generation-v1.md`, `tasks/evidence/generation-v1.md`, README gốc chỉ sửa phần liên quan và giữ thay đổi sẵn có.

**Checkpoint bàn giao V1:** tất cả G01–G21 có evidence; đạt tám tiêu chí nghiệm thu trong plan. Bảng UI chỉ báo chất lượng/số ca đã sinh, không báo kết quả kiểm thử chưa thực thi. Không yêu cầu đóng gate ground truth/benchmark QAirline M4 để nghiệm thu luồng generation.
