# Checklist tiến độ API Testing Tool

> Theo dõi các việc mới về sinh, chạy, chấm và hồi quy tại [checklist API Testing V2](todo-api-testing-v2.md).

> Kế hoạch bổ sung 2026-12-04: hướng **sinh testcase độc lập từ OpenAPI** được theo dõi tại [todo-openapi-generation.md](todo-openapi-generation.md), theo [plan-openapi-generation.md](plan-openapi-generation.md). Bằng chứng triển khai luồng generation được lưu riêng. Checklist M0–M4 và các gate chưa đạt bên dưới được giữ nguyên, không chuyển thành hoàn tất khi đổi hướng sản phẩm.

Nguồn chi tiết và tiêu chí kiểm tra: [plan.md](plan.md). M0–M3 đã kiểm chứng Linux. M4 có evaluator, adapter LLM và API độc lập; đã chạy reference/mutant và đóng gói Linux. Còn chờ reviewer độc lập, thực nghiệm model thật và Windows nên chưa đóng M4. Với mỗi Txx, điền `owner`, liên kết PR/commit hoặc file, lệnh kiểm tra và kết quả vào ô **evidence** trước khi đánh dấu `[x]`. Một checkpoint chỉ được đánh dấu khi các bước phụ thuộc và luồng thật tương ứng đã đạt.

| Trường theo dõi | Giá trị |
|---|---|
| Ngày bắt đầu | 2026-11-25 |
| Phiên bản Python | conda apitesting — Python 3.12.16 |
| Tổng bước | 28 |
| Đã hoàn thành | 23/28 (T02–T21, T24–T26); T01, T22, T23, T27, T28 còn gate nghiệm thu |
| Người điều phối | Chưa gán |

## M0 — Khung sản phẩm và hợp đồng

- [ ] **T01** Scaffold và dependency — owner: Codex; [evidence](evidence/m0.md); Linux/build/lock đã đạt, còn chờ cài mới trên Windows.
- [x] **T02** Contract, plan, verdict — owner: Codex; [evidence](evidence/m0.md); contract/schema và unit test đã đạt local trên scaffold T01.
- [x] **T03** SQLite, checkpoint, trace artifact — owner: Codex; [evidence](evidence/m0.md); reopen, bất biến, redaction, crash reconciliation đã đạt.
- [x] **T04** Profile và preflight an toàn — owner: Codex; [evidence](evidence/m0.md); host/IP/redirect/auth/fixture và HTTP probe local đã đạt.
- [x] **T05** OpenAPI parser/normalizer — owner: Codex; [evidence](evidence/m0.md); JSON/YAML/ref, override parameter, spec lỗi và 48 operation đã đạt.
- [ ] **Checkpoint M0:** contract/parser/storage/preflight đạt local; còn chờ T01 kiểm tra Windows. [Evidence](evidence/m0.md).

## M1 — CLI từ spec đến báo cáo

- [x] **T06** HTTP Executor, redacted trace — phụ thuộc: T02, T04; owner: Codex; [evidence](evidence/m1.md); GET/POST, 4xx, timeout/mất acknowledgement, redirect và giới hạn body đã kiểm tra.
- [x] **T07** Contract validator, JSON report — phụ thuộc: T02, T05, T06; owner: Codex; [evidence](evidence/m1.md); status/content type/schema, nullable, unknown/gap và report corruption đã kiểm tra.
- [x] **T08** LangGraph + CLI vertical slice — phụ thuộc: T03–T07; owner: Codex; [evidence](evidence/m1.md); `run`/`show` dùng chung service, checkpoint và report; QAirline thật/cô lập đạt PASS.
- [x] **Checkpoint M1:** `GET /api/airports` đạt PASS trên backend QAirline + MongoDB tạm riêng, mở lại report không gửi request. [Evidence](evidence/m1.md).

## M2 — Kịch bản nhiều request và UI đầu tiên

- [x] **T09** Reset/seed MongoDB QAirline cô lập — owner: Codex; [evidence](evidence/m2.md); Docker label/port guard, seed clock, scheduler tắt; hai reset cùng clock tạo cùng snapshot.
- [x] **T10** Web API, run manager, worker — owner: Codex; [evidence](evidence/m2.md); queue SQLite, process lock, heartbeat, cancel và phục hồi sau restart; API không chạy HTTP test đồng bộ.
- [x] **T11** UI chọn spec, chạy và xem trace — owner: Codex; [evidence](evidence/m2.md); 5 kiểm thử Chrome thật đạt, có upload, reload không gửi lại request, trace và download.
- [x] **T12** Dependency graph, resource registry — owner: Codex; [evidence](evidence/m2.md); cạnh ứng viên có provenance, typed binding từ fixture/capture, guard theo intent.
- [x] **T13** Scenario Executor Booking — owner: Codex; [evidence](evidence/m2.md); tạo/đọc/hủy Booking đủ 7 bước, setup BLOCKED, cleanup không ghi đè verdict; oracle chưa duyệt vẫn UNKNOWN.
- [x] **T14** Resume/cancel không lặp side effect — owner: Codex; [evidence](evidence/m2.md); lost acknowledgement không gửi lại POST, completed step được dùng lại, cancel giữ trace.
- [x] **Checkpoint M2:** UI/CLI dùng chung kho kết quả/service; Booking và recovery đạt trên QAirline/MongoDB tạm. [Evidence](evidence/m2.md).

## M3 — Sinh ca, oracle, coverage và UI hoàn chỉnh

- [x] **T15** Runtime Coverage Tracker — owner: Codex; [evidence](evidence/m3.md); ba mức/sáu chiều, dedup và trace evidence; BLOCKED không tính đã kiểm hành vi.
- [x] **T16** Case/Data Generator, Intent Validator — owner: Codex; [evidence](evidence/m3.md); 16 ca Booking valid/invalid/boundary và ca vượt ghế chạy trên fixture thật; không sửa negative.
- [x] **T17** Agent Planner xác định, budget/stop — owner: Codex; [evidence](evidence/m3.md); seed/readiness/budget, bốn hướng routing, tối đa hai sửa an toàn; schema-only không gọi LLM.
- [x] **T18** Oracle nghiệp vụ, provenance — owner: Codex; [evidence](evidence/m3.md); approved/draft/thiếu chứng cứ phân biệt rõ; test giá/ghế/credentials; rule QAirline còn draft để duyệt độc lập ở T22.
- [x] **T19** Defect Analyzer, replay có reset — owner: Codex; [evidence](evidence/m3.md); candidate → confirmed trên reset tương đương, nhánh unreproduced được kiểm HTTP; lỗi hạ tầng không thành FAIL nghiệp vụ.
- [x] **T20** Báo cáo/metric vận hành — owner: Codex; [evidence](evidence/m3.md); JSON/Markdown, mẫu số và các liên kết evidence khớp kho dữ liệu; benchmark metrics vẫn null.
- [x] **T21** UI ca động, coverage, defect, export — owner: Codex; [evidence](evidence/m3.md); 8 kiểm thử Chrome đạt; filter/reload/cancel/export/replay và responsive 320 px.
- [x] **Checkpoint M3:** engine + CLI + UI chạy QAirline cô lập; 68 test backend, 8 test Chrome, build và smoke đạt. [Evidence](evidence/m3.md).

## M4 — Ground truth, AI Agent và đánh giá

- [ ] **T22** Duyệt 76 nghĩa vụ core + 2 scenario, bổ sung fixture — owner: Codex; reviewer: chưa gán; [evidence](evidence/m4.md); đã chạy 76 + 2, có review pack/hash và CLI approval, **chờ review độc lập**, approved=0.
- [ ] **T23** Tập lỗi chuẩn ít nhất 3 lỗi để đo detection — owner: Codex; reviewer: chưa gán; [evidence](evidence/m4.md); ba mutant và đối chứng đã xác minh hiện diện; manifest oracle còn draft.
- [x] **T24** Benchmark Evaluator độc lập, 5 metric — owner: Codex; [evidence](evidence/m4.md); matcher/dedup/abstention/integrity và API/CLI/UI đạt trên fixture approved; metric QAirline chính thức còn chờ T22/T23.
- [x] **T25** Agent-assisted, LLM feedback có giới hạn — owner: Codex; [evidence](evidence/m4.md); typed proposal, budget, timeout, giữ negative và không sửa oracle; mock provider + HTTP target local đạt; model thật chờ T27.
- [x] **T26** OpenAPI local thứ hai, không adapter QAirline — owner: Codex; [evidence](evidence/m4.md); Catalog 16 ca valid/invalid/boundary, binding integer/cleanup; không MongoDB/QAirline adapter; UI cùng engine đạt.
- [ ] **T27** Baseline/ablation, tối thiểu 3 lần lặp — owner: Codex; [evidence](evidence/m4.md); harness/summary đã có, ba schema-only đã chạy; sáu lượt LLM unavailable; chưa có approved labels/số liệu so sánh.
- [ ] **T28** Fresh install Linux/Windows, đóng gói và hướng dẫn — owner: Codex; [evidence](evidence/m4.md); Linux image build, API/worker/UI trên storage mới và tài liệu đạt; chờ Windows fresh install và gate T22/T23/T27.
- [ ] **Checkpoint M4:** còn review độc lập, model thật và Windows; không coi số code/test đạt là hoàn tất các gate này. [Evidence](evidence/m4.md).

## Nhật ký kiểm tra

| Ngày | Bước | Người kiểm tra | Lệnh/đường dẫn bằng chứng | Kết quả hoặc việc còn lại |
|---|---|---|---|---|
| 2026-11-25 | T01–T05 | Codex | [Bằng chứng M0](evidence/m0.md) | 17 test đạt; UI build và HTTP smoke đạt; Windows chưa được kiểm tra. |
| 2026-11-25 | T06–T08, cổng 8111 | Codex | [Bằng chứng M1](evidence/m1.md) | CLI end-to-end và QAirline cô lập đạt PASS; API 8111/proxy 5173 đạt; T01 Windows vẫn mở. |
| 2026-11-27 | T09–T14 | Codex | [Bằng chứng M2](evidence/m2.md) | 47 test backend, 5 test Chrome, build UI và smoke QAirline reset/Booking/recovery/cancel đạt; nghiệp vụ còn oracle UNKNOWN như thiết kế. |
| 2026-11-30 | T15–T21 | Codex | [Bằng chứng M3](evidence/m3.md) | 68 test backend, 8 test Chrome, build; 16 ca Booking/60 request, thiếu ghế và replay đạt; chưa duyệt ground truth hoặc tích hợp LLM M4. |
| 2026-11-30 | T22–T28 | Codex | [Bằng chứng M4](evidence/m4.md), [hướng dẫn](../tool/docs/m4-evaluation.md) | 91 test backend, 11 Chrome, build/lint/catalog/package đạt; T24–T26 xong implementation; reference 76 + 2 và 3 mutant đã chạy, còn review độc lập/LLM thật/Windows. |
