# API Testing Tool — M4

Hướng dẫn chạy ngắn gọn: [README ở gốc repo](../README.md).

Tool hiện có CLI và **Web UI → API → hàng đợi SQLite → worker → engine → báo cáo JSON/Markdown**. M4 bổ sung LLM tùy chọn, evaluator benchmark sau run, Catalog API độc lập, verifier reference/mutant, thực nghiệm lặp và image Docker chứa UI. QAirline có môi trường reset/seed riêng; CLI và UI dùng chung engine/kho kết quả. Xem [hướng dẫn M4](docs/m4-evaluation.md), [kế hoạch](../tasks/plan.md), [checklist](../tasks/todo.md) và [bằng chứng M4](../tasks/evidence/m4.md). Checkpoint M4 còn chờ independent review, LLM thật và Windows; chưa có số liệu chứng minh Agent tốt hơn baseline.

## Cài đặt bằng conda

Backend cần **Python 3.12.x**. Môi trường đã dùng để kiểm chứng local: `apitesting`, Python 3.12.16. Không cần tạo thêm venv.

Linux (bash), từ gốc repo:

```bash
conda activate apitesting
cd tool/backend
python --version
python -m pip install -r requirements-dev.lock
```

Windows: dùng **Anaconda Prompt** hoặc shell đã chạy `conda init`, sau đó dùng cùng lệnh `conda activate apitesting`, `cd tool/backend` và `python -m pip install -r requirements-dev.lock`. Nếu chưa có môi trường: `conda create -n apitesting python=3.12`, rồi activate. Cài runtime bằng `requirements.lock` nếu không cần pytest/ruff. Không cài riêng `requirements.txt` khi cần tái lập chính xác bản dependency.

`requirements.txt` là danh sách trực tiếp; `requirements.lock` khóa dependency runtime, `requirements-dev.lock` khóa bản phát triển. Cài lại lockfile sau khi cập nhật repo để có `python-dotenv` cho cơ chế tự nạp `.env`. `requirements-llm.txt` tham chiếu runtime lock; adapter dùng `httpx`, không yêu cầu SDK bổ sung. Khi cập nhật dependency, dùng `pip-compile` trong conda Python 3.12 và chạy lại test trước khi thay lockfile.

## Chạy API, UI và kiểm tra storage

Terminal backend, tại `tool/backend`:

```bash
conda activate apitesting
python -m uvicorn app.main:app --host 127.0.0.1 --port 8111
```

API health: `http://127.0.0.1:8111/health`; tài liệu: `http://127.0.0.1:8111/docs`.

Terminal frontend, tại `tool/frontend` (Node.js 22 và npm):

```bash
npm ci
npm run dev
```

Mở URL Vite in ra, thường là `http://127.0.0.1:5173`. Proxy toàn bộ `/api` kết nối API cổng 8111 trong development; build production cần reverse proxy tương tự. UI cho phép tải JSON/YAML, chọn profile/operation hoặc kịch bản, chạy/dừng run, xem lịch sử/trace và tải report. Khởi động lại API, worker và Vite sau khi cập nhật code.

Cổng backend mặc định của tool là **8111**. UI development đã có proxy tới cổng này; khởi động lại Vite sau khi đổi cấu hình. Nếu trước đó đã đặt `APITEST_BACKEND_URL`, hãy cập nhật biến này thành `http://127.0.0.1:8111` hoặc bỏ biến để dùng mặc định. Cổng frontend có thể đổi bằng `npm run dev -- --port 15173`; khi đó đặt `APITEST_UI_ORIGIN=http://127.0.0.1:15173` ở terminal API để cho phép origin UI mới. Mặc định chỉ nhận host `127.0.0.1`/`localhost`.

Terminal kiểm tra storage tại `tool/backend`:

```bash
conda activate apitesting
python -m app.worker --check
```

Lệnh `--check` tạo/kiểm `tool/data/tool.sqlite` và `checkpoints.sqlite`, rồi thoát. Để xử lý lượt chạy của UI, mở terminal conda tại `tool/backend` và chạy **`python -m app.worker`**. Dùng `--once` để xử lý tối đa một job. Chỉ một worker được giữ lock cùng lúc; worker mới kiểm tra journal trước khi tiếp tục job bị gián đoạn. Tại `tool/backend`, chạy `cp .env.example .env` rồi sửa cấu hình; API/worker/CLI tự nạp file này khi khởi động, không phụ thuộc thư mục gọi lệnh. Biến môi trường đã export được ưu tiên. `APITEST_DATA_DIR` nên dùng đường dẫn tuyệt đối khi đổi mặc định. Khởi động lại API/worker sau khi sửa `.env`. Data, artifact, secret và build output đã được gitignore.

Docker là tùy chọn: tại `tool`, chạy `docker compose up --build api worker`; `docker compose run --rm worker python -m app.worker --check` kiểm storage. API/worker dùng chung `/data`; mở UI nhúng ở `http://127.0.0.1:8111`. M4 đã kiểm image build và API/worker/UI trên storage mới trong Linux container. Profile loopback do lệnh `serve` bên dưới tạo dành cho API/worker chạy trực tiếp bằng conda trên host; khi dùng container, cần profile host/IP phù hợp với mạng container. Compose của tool không cài QAirline hoặc môi trường Docker/Node để reset QAirline; hướng dẫn thực nghiệm dùng conda trên host.

## Kiểm tra spec và môi trường QAirline

Tại `tool/backend` sau khi activate conda:

```bash
python -m app.cli --help
python -m app.cli spec ../../QAirline/specs/qairline_openapi.json
python -m app.cli preflight ../examples/qairline/profile.json --spec ../../QAirline/specs/qairline_openapi.json
```

Parser trả 48 operation, không đọc benchmark. Phạm vi 34 operation core do cấu hình target/chọn tag, không ghi cứng tên nghiệp vụ QAirline trong parser. Parser giữ ref đệ quy còn lại cùng provenance; `x-contract-gaps` được đưa vào output khi spec có khai báo. Không tự suy ra nghiệp vụ đúng từ code/backend.

Preflight QAirline cần backend đã chạy ở cổng 5000 theo [hướng dẫn QAirline](../QAirline/README.md). Chỉ gửi GET tới `/api/airports`, không seed hoặc sửa DB. Profile local là cấu hình tin cậy của người vận hành: allowlist origin/IP, fixture được khai báo sẵn sàng, auth env và safe probe. Profile readonly có thể khai báo fixture readiness; với Booking hãy dùng adapter môi trường cô lập bên dưới để có ID seed thật và kiểm setup qua API. Auth chưa có probe trả `unverified`; nếu `auth_required=true`, trạng thái này chặn readiness. API key chỉ đọc từ env được chỉ định. Probe kết nối IP đã kiểm tra, không resolve lần hai và không follow redirect.

## Contract và storage

`app/contracts/` định nghĩa boundary phiên bản `1`, từ Objective đến ExecutionPlan nhiều bước, request, trace, oracle, coverage và run. `ValidationResult` không cho `PASS/FAIL` khi thiếu expected hoặc oracle tin cậy. `case_verdict` ưu tiên `BLOCKED` khi setup chưa đạt.

Schema JSON dành cho nhóm UI/module khác nằm trong [`contracts.schema.json`](backend/examples/contracts.schema.json), ví dụ plan nhiều bước tại [`booking-plan.json`](backend/examples/booking-plan.json). Đây là ví dụ cấu trúc contract, chưa phải scenario đã có fixture/binding hoàn chỉnh để chạy. Sau khi thay model, tại `tool/backend` chạy `python -m scripts.export_contracts` để cập nhật schema.

SQLite dùng bảng `runs` và bảng append-only `records` có `kind` (`case/step/attempt/assertion/coverage/defect`), ID và khóa liên kết run. Mỗi record có artifact JSONL bất biến và SHA-256 để đối chiếu. Metadata được commit trước khi ghi artifact; `Store.reconcile(run_id)` báo artifact thiếu/hỏng sau crash, không tự tái gửi HTTP. SQLite checkpointer của LangGraph lưu riêng; checkpoint không bảo đảm HTTP chỉ chạy một lần.

M1 thêm loại record `report`, trạng thái run khi kết thúc và contract `RunReport`; validator sử dụng dialect OpenAPI 3.0/3.1 tương ứng, kể cả `nullable` của 3.0. Không tải `$ref` mạng khi kiểm schema. Trace gốc được dùng trong bộ nhớ để kiểm tra trước khi che secret; chỉ bản đã che được ghi vào SQLite/JSONL, checkpoint và báo cáo. `captured_body_sha256` là hash phần response đã nhận, không phải hash bản text đã che secret.

Redaction che các trường nhạy cảm phổ biến trong header/body/query URL; không phải bộ dò mọi dạng secret tự do. Cấu hình token tùy biến và body binary cần mở rộng redaction khi xây executor.

## Chạy M1 từ CLI

QAirline backend vẫn chạy ở **5000**; **8111 là cổng backend của tool**. CLI gọi trực tiếp QAirline, không cần khởi động UI hoặc FastAPI của tool. Tại `tool/backend`:

```bash
conda activate apitesting
python -m app.cli run --spec ../../QAirline/specs/qairline_openapi.json --profile ../examples/qairline/profile.json --operation listAirports --output ../data
```

Lệnh in báo cáo JSON có `run.run_id`, `verdict`, `assertions`, `traces` và `report_file`. Báo cáo được lưu tại `tool/data/artifacts/<run_id>/report.json`, kèm SQLite và các record JSONL để đối chiếu. Mở lại kết quả mà không gửi request:

```bash
python -m app.cli show <run_id> --output ../data
```

`show` từ chối báo cáo có artifact thiếu/hỏng hoặc file export không khớp dữ liệu bất biến. Mã thoát `run`: `0=PASS`, `2=FAIL`, `3=UNKNOWN`, `4=BLOCKED`, `5=ERROR`, `6=SKIPPED`; lỗi đọc tham số/file cấu hình là `1`. Một run `completed` vẫn có thể có verdict `FAIL` hoặc `UNKNOWN`; trạng thái run mô tả việc chạy đã kết thúc, không thay thế verdict.

Lệnh M1 `run --operation` hỗ trợ **một GET không có body/path parameter/parameter bắt buộc**; các ca cần dữ liệu được báo `BLOCKED` ở chế độ này. Dùng `enqueue --suite` của M3 để sinh ca theo schema/fixture, hoặc `enqueue --scenario` cho plan nhiều bước. Không tự retry HTTP khi mất acknowledgement; mỗi lần `run` tạo `run_id` mới. Các metric benchmark được triển khai riêng ở M4.

Preflight tiêu tốn một request GET, sau đó ca kiểm thử dùng một request; `request_budget=1` sẽ chỉ probe và ghi ca là `SKIPPED`. Ngân sách thời gian được kiểm giữa các pha, socket có timeout và giới hạn kích thước body. M1 kiểm JSON response; response nén chưa được giải mã sẽ cho `UNKNOWN` ở phần schema. Status chưa khai báo hoặc status lỗi có khai báo nhưng chưa rõ điều kiện mong đợi không tự động được kết luận lỗi nghiệp vụ.

Kiểm chứng end-to-end với **MongoDB tạm và backend QAirline riêng**, không thay đổi DB đang dùng (cần Docker, image `mongo:7` và dependency backend QAirline):

```bash
python -m scripts.smoke_qairline
```

Script tự tạo MongoDB rỗng, chạy backend trên cổng tạm, kiểm `listAirports`, mở lại report và dọn các tiến trình/container đã tạo. Fixture rỗng dùng để kiểm contract danh sách sân bay. M2 bổ sung adapter reset/seed và smoke Booking bên dưới.

## Kiểm tra

Tại `tool/backend`:

```bash
conda activate apitesting
python -m pytest -q
python -m ruff check app tests scripts
python -m pip check
```

Tại `tool/frontend`: `npm run build`. Kiểm UI bằng trình duyệt thật theo mục M2 bên dưới. Chạy các lệnh kiểm tra trên Linux và Windows khi xác minh cài mới. Hiện đã kiểm chứng Linux local; Windows vẫn chờ kiểm tra trực tiếp.

Tài liệu thư viện được đối chiếu: [FastAPI testing](https://fastapi.tiangolo.com/tutorial/testing/), [Pydantic models](https://docs.pydantic.dev/latest/concepts/models/), [LangGraph checkpoint](https://docs.langchain.com/oss/python/langgraph/checkpointers).

M1 đối chiếu thêm [Graph API của LangGraph](https://docs.langchain.com/oss/python/langgraph/graph-api), [OpenAPI Schema Validator](https://openapi-schema-validator.readthedocs.io/en/latest/validation.html) và [HTTP client của Python](https://docs.python.org/3.12/library/http.client.html). Executor dùng kết nối IP đã kiểm tra với hostname TLS đúng và không retry tự động.

## M2: môi trường Booking cô lập và UI

Mỗi terminal Python đều dùng `conda activate apitesting` và làm việc tại `tool/backend`. Cần Docker đang chạy và dependency Node của QAirline đã cài theo hướng dẫn QAirline. API/worker phải dùng **cùng `APITEST_DATA_DIR`**; mặc định là `tool/data/`.

1. Terminal môi trường thử nghiệm:

   ```bash
   python -m app.adapters.qairline.environment serve
   ```

   Lệnh tạo MongoDB riêng trên cổng ngẫu nhiên, reset/seed, tắt scheduler trên **backend QAirline riêng**, rồi in `profile_id` dạng `qairline-xxxxxxxxxxxx` và URL backend tạm. Giữ terminal này mở; Ctrl+C dừng backend/container do lệnh đã tạo. Profile đang hoạt động nằm tại `tool/data/profiles/`; profile tự được gỡ khi đóng môi trường. Không reset MongoDB/QAirline thông thường ở cổng 27017/5000.

2. Terminal API:

   ```bash
   python -m uvicorn app.main:app --host 127.0.0.1 --port 8111
   ```

3. Terminal worker:

   ```bash
   python -m app.worker
   ```

4. Terminal frontend tại `tool/frontend`: `npm ci` rồi `npm run dev`. Mở `http://127.0.0.1:5173`, chọn profile vừa được in, chọn **Kịch bản nhiều bước**, rồi bắt đầu kiểm thử. Profile `qairline-local` chỉ đọc dữ liệu QAirline đang chạy cổng 5000; profile này không cho ghi Booking.

Muốn đưa cùng kịch bản vào hàng đợi từ CLI, thay `qairline-xxxxxxxxxxxx` bằng ID thật:

```bash
python -m app.cli enqueue --spec-id qairline --profile-id qairline-xxxxxxxxxxxx --scenario booking-create-cancel
python -m app.cli list
python -m app.cli show RUN_ID
python -m app.cli cancel RUN_ID
```

`enqueue` trả `run_id` và không tự khởi động worker. `cancel` dừng ở ranh giới bước, không thu hồi HTTP đã gửi và không tự rollback. Các trace đã có được giữ lại. M1 `run` vẫn chạy đồng bộ ca GET và `show` vẫn mở được báo cáo cũ; run CLI đã lưu cũng xuất hiện trong lịch sử UI khi dùng cùng kho dữ liệu.

Reset môi trường đang mở, thay ID bằng giá trị thật:

```bash
python -m app.adapters.qairline.environment reset --environment-id qairline-xxxxxxxxxxxx
```

Reset chỉ chạy khi không có job queued/running sử dụng môi trường, và kiểm Docker ownership label, marker, cổng loopback riêng trước khi xóa DB đó. `--clock` cho phép giữ cùng mốc seed ISO 8601 để tái lập; nếu bỏ qua thì dùng đầu ngày UTC hiện tại. Snapshot so sánh ID/trạng thái nghiệp vụ, loại password hash và `__v`. Mật khẩu seed có thể đặt bằng `QAIRLINE_SEED_PASSWORD`; nếu không đặt, dùng giá trị ngẫu nhiên dành cho môi trường thử nghiệm, không in hoặc lưu plaintext. Sau cancel hoặc mất acknowledgement có thể còn Booking; kiểm tra report rồi reset khi các job đã dừng.

### Kịch bản, binding và khôi phục

Plan có thể xem tại [`booking-create-cancel.json`](examples/scenarios/booking-create-cancel.json): đọc User → đọc Flight → tạo Booking → đọc Booking → hủy Booking → đọc lại Flight → cleanup. Các ID từ fixture/response được gắn ngay trước từng request. Template `${fixture.some_id}` giữ nguyên kiểu giá trị; binding `body.flightID → flight_before.id` lấy tài nguyên đã capture bằng JSON Pointer. Lõi không ghi cứng endpoint Booking.

Dependency Analyzer chỉ đưa ra cạnh **ứng viên** có nguồn và độ tin cậy; plan/fixture quyết định binding dùng để thực thi. Guard chỉ áp dụng cho intent được cấu hình, không sửa hay chặn ca negative cố ý. Setup thất bại làm ca chính `BLOCKED`; lỗi cleanup được ghi riêng và không thay kết luận chính.

Worker dùng queue durable trong SQLite schema v2 (`jobs`, `runtime`) và process lock. Nếu restart sau một step đã lưu trọn kết quả, step đó được dùng lại. Nếu có attempt nhưng thiếu outcome của step, công cụ không gửi lại request: giữ `delivery_unknown` và dừng với `ERROR` để người vận hành kiểm tra trạng thái đích. Checkpoint không cung cấp exactly-once HTTP.

**Kết luận `UNKNOWN` trên Booking là có chủ đích:** profile ghi rõ contract gap do Flight/Booking trả các reference đã populate, còn schema mô tả ID scalar; rule so số ghế trước/sau chưa được duyệt độc lập. Tool vẫn lưu số ghế, `matched` và status từng bước; không tự chuyển oracle/benchmark thành approved. Cơ chế oracle đã có ở T18; việc duyệt ground truth độc lập vẫn thuộc T22.

### Web API và kiểm thử M2

- `GET /api/profiles`, `GET /api/scenarios`: chọn cấu hình do người vận hành quản lý, không nhận URL/auth tùy ý từ trình duyệt.
- `POST /api/specs` (`name`, `content` JSON/YAML), `GET /api/specs`, `GET /api/specs/{id}`: lưu spec, operation và cạnh phụ thuộc; chặn external ref, nesting quá mức và upload quá lớn.
- `POST /api/runs` (`spec_id`, `profile_id`, một trong `operation_id`/`scenario_id`/`suite`) trả `202` cùng `run_id`.
- `GET /api/runs`, `GET /api/runs/{id}`, `POST /api/runs/{id}/cancel`, `GET /api/runs/{id}/report`: lịch sử, tiến độ, trace, hủy và báo cáo có kiểm tra integrity.

`APITEST_PROFILES_DIR` cho phép dùng thư mục profile JSON khác, do người vận hành cấu hình. Browser không thể ghi đè `base_url`, allowlist hoặc nội dung plan qua API tạo run. UI dùng polling; không cần Redis/Celery hay WebSocket ở M2.

Các lệnh chấp nhận M2 tại `tool/backend`:

```bash
python -m scripts.smoke_m2
python -m scripts.smoke_m2_ui
```

Lệnh đầu kiểm reset lặp lại được, Booking 7 bước, crash sau server commit, resume không tạo trùng và cancel giữ trace. Lệnh thứ hai mở API/worker/Vite/QAirline riêng và chạy Chrome thật; cần `npm ci` tại frontend. Linux tự tìm `google-chrome`; có thể đặt `CHROME_BIN` tới executable Chrome. Nếu dùng Chromium của Playwright, cài `npx playwright install chromium` tại frontend trước, rồi chạy lại. Tất cả môi trường/tiến trình do các script tạo được dọn khi kết thúc; dữ liệu chứng cứ còn trong `tool/data/` và ảnh UI ở `tool/frontend/test-results/` (được gitignore).

Playwright test (`npm run test:e2e`) cần backend, worker và QAirline đã sẵn sàng cùng `APITEST_E2E_URL`/`APITEST_E2E_PROFILE`; dùng script smoke để tự dựng các điều kiện này. Kiểm tra trên Windows vẫn chờ thực hiện. Tham khảo [FastAPI background tasks](https://fastapi.tiangolo.com/tutorial/background-tasks/) và [SQLite Python](https://docs.python.org/3.12/library/sqlite3.html) cho ranh giới tiến trình và transaction.

## M3: tự sinh test case, coverage và replay

Chạy bốn terminal môi trường QAirline/API/worker/frontend như hướng dẫn M2 ở trên. API vẫn dùng **8111**, UI mặc định **5173**. Khởi động lại API/worker sau khi cập nhật mã M3; không cần migration thủ công hoặc tạo lại DB metadata. Muốn kiểm thử ghi Booking, dùng profile môi trường cô lập do lệnh `serve` vừa in.

Trên UI:

1. Chọn spec và môi trường, chọn **Tự sinh test case**.
2. Chọn một operation, chẳng hạn `createBooking`, hoặc tất cả operation. Đặt số ca tối đa và seed.
3. **Xem trước mục tiêu** hiển thị mục tiêu runtime và một số ca ban đầu; ca thích nghi còn lại xuất hiện khi chạy.
4. Nếu cần replay, chọn **Reset môi trường cô lập trước lượt chạy**. Lựa chọn này chỉ xuất hiện ở profile có khả năng reset riêng.
5. Bắt đầu chạy; xem coverage, lọc case theo operation/verdict, mở từng case → attempt → request/response → oracle. Reload giữ `run_id` trong URL.
6. Tải JSON/Markdown. Nếu có defect và lượt gốc có reset được xác minh, **Reset và replay lỗi** tạo một lượt mới để so chữ ký lỗi trên snapshot tương đương.

CLI tương đương, tại `tool/backend` trong `conda activate apitesting`. Thay profile và `RUN_ID` bằng giá trị thật:

```bash
python -m app.cli enqueue --spec-id qairline --profile-id qairline-xxxxxxxxxxxx --suite --operations createBooking --max-cases 20 --seed 13 --reset-before-run
python -m app.cli list
python -m app.cli show RUN_ID
python -m app.cli show RUN_ID --format markdown
python -m app.cli replay RUN_ID
```

Bỏ `--operations` để lấy tất cả operation. `--scenarios booking-create-cancel` thêm chuỗi cấu hình vào suite. Có thể chạy riêng `--scenario booking-insufficient-seats`: thiết lập Flight hết ghế → gửi Booking với User/Passenger thật → quan sát từ chối → khôi phục ghế ở cleanup. Guard kiểm tra điều kiện **thiếu ghế** theo intent invalid, không tự sửa thành đủ ghế. Ca này vẫn `UNKNOWN` khi oracle nghiệp vụ chưa được duyệt.

### Luồng, cấu hình và giới hạn

Luồng hiện tại: OpenAPI → public coverage targets → preflight → planner chọn mục tiêu → sinh/bind dữ liệu → xác minh intent → Scenario Executor → contract/business validator → cập nhật coverage/defect → planner hoặc báo cáo. `schema-only` hoạt động không cần API key và không gọi LLM; tích hợp `agent-assisted` thuộc T25.

| Cấu hình profile | Vai trò |
|---|---|
| `fixtures` / `request_templates` | ID/dữ liệu thật và request nền theo operation; `${fixture.name}` được resolve khi tạo request. ID trong ví dụ OpenAPI không được coi là ID có thật. |
| `case_plans` | Setup/action/observation/cleanup cho operation cần trạng thái, ví dụ Booking. Thay đổi negative chỉ áp dụng vào action chính. |
| `repair_templates` / `max_repairs` | Danh sách phương án sửa do người vận hành cấu hình; tối đa hai lần cho ca valid bị BLOCKED và chưa có request ghi. Giữ nguyên ca gốc; không sửa ca invalid. |
| `request_budget` / `time_budget_seconds` / `max_cases` | Giới hạn lượt chạy. Dự trữ một request cho preflight; số ca thực tế không vượt giới hạn thấp hơn giữa suite và profile. Profile mặc định tối đa 30 ca. |
| `business_rules` | Rule trạng thái, so sánh/tổng/tích, không lộ trường nhạy cảm; có ID, nguồn và trạng thái review. Không thực thi mã Python do cấu hình cung cấp. |

Generator hỗ trợ JSON, trường required, type/enum và biên số/độ dài/số phần tử được mô tả trực tiếp. Ràng buộc phức tạp, pattern không có witness phù hợp, recursive input hoặc thiếu fixture có thể tạo `BLOCKED`; tool lưu lý do. Công cụ không tự suy ra toàn bộ nghiệp vụ chỉ từ Swagger. Preset QAirline và adapter DB nằm ngoài lõi HTTP/generation chung.

### Đọc coverage và oracle

- **Generated:** đã có ca/mục tiêu được ghi nhận; chưa chứng minh request đã tới backend.
- **Executed:** có bằng chứng request thực thi đúng intent; `BLOCKED`, `SKIPPED`, `ERROR` không được tính đã kiểm hành vi tương ứng.
- **Verified:** kiểm tra thích hợp đã chạy bằng oracle tin cậy; gồm cả kiểm tra phát hiện vi phạm (`FAIL`). Ca negative cần oracle gắn với đúng ý định, không lấy PASS ở setup/rule tính giá để thay thế.

Các chiều runtime gồm operation, parameter, boundary, intent, status và sequence. Target được khử trùng theo ID; từng target liên kết case/attempt/assertion. Denominator là tập mục tiêu từ spec/cấu hình của lượt chạy, không phải nhãn benchmark. JSON có `metrics.benchmark_metrics: null`; năm metric đánh giá độc lập thuộc T24.

Rule QAirline đề xuất nằm ở [`business-rules.json`](examples/qairline/business-rules.json). Hiện giữ `draft` cho tổng giá Booking, hoàn ghế và chính sách không lộ credentials. Để duyệt một rule: xác nhận yêu cầu độc lập, chạy mẫu đúng/sai/thiếu bằng chứng, ghi người duyệt và bằng chứng; sau đó cấu hình `review: approved`, `reviewer`, `evidence` trong profile do người vận hành quản lý. Chỉ đổi cờ mà chưa xác minh không tạo ra ground truth đáng tin. Benchmark trong `benchmark/qairline/` được duyệt riêng, engine không đọc các nhãn đó.

`PASS`/`FAIL` yêu cầu oracle tin cậy; thiếu căn cứ là `UNKNOWN`, thiếu điều kiện setup là `BLOCKED`, lỗi mạng/công cụ là `ERROR`, không thực hiện là `SKIPPED`. Mất HTTP acknowledgement không được biến thành FAIL nghiệp vụ hoặc tự gửi lại request ghi.

### Replay và kiểm tra M3

Defect ban đầu là `candidate`. Replay chỉ reset môi trường tạm có ownership/marker/port guard, kiểm cùng seed/spec/profile/source version và snapshot seed tương đương. Khớp chữ ký → `confirmed`; không còn vi phạm sau khi thực thi được mục tiêu **và oracle gốc** → `unreproduced`; nếu mục tiêu/oracle chưa được kiểm đáng tin cậy thì giữ `candidate`. Chỉ có response HTTP chưa đủ kết luận lỗi đã biến mất. Không tự reset DB QAirline thông thường. Cần giữ terminal `serve` mở; profile/rule/spec đã thay đổi hoặc môi trường bị đóng thì replay bị từ chối.

```bash
# Tại tool/backend, trong conda apitesting
python -m pytest -q
ruff check app scripts tests
ruff format --check app scripts tests
python -m scripts.smoke_m3
python -m scripts.smoke_m3_ui
```

`smoke_m3` kiểm 16 ca Booking valid/invalid/boundary, ca thiếu ghế với fixture thật và candidate → confirmed trên contract cố ý không tương thích. Đây là fixture kiểm validator/replay, không phải bằng chứng đã tìm ra lỗi QAirline thật hoặc kết quả benchmark. `smoke_m3_ui` chạy Chrome trên stack thật, gồm regression M2 và UI M3. Các script dùng môi trường tạm riêng và dọn các tài nguyên đã tạo. Xem [bằng chứng/checklist M3](../tasks/evidence/m3.md) để đối chiếu kết quả.
