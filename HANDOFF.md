# HANDOFF – Ngữ cảnh làm việc (chuyển từ phiên Claude Code cloud sang máy cá nhân)

> Đọc file này đầu tiên khi mở phiên mới (ví dụ: "Đọc HANDOFF.md rồi tiếp tục").
> Cập nhật ngày: 2026-11-29.

## 1. Bối cảnh
- **Môn học:** Kiểm chứng và Thẩm định phần mềm (SVV), cao học.
- **Bài tập lớn:** Hướng 4 – *AI Agent tự động kiểm thử API* (trong `docs/drive/Bai_tap_lon/Dinh_huong_3_Agentic_Software_Testing.pdf`).
- **Hệ thống đem ra kiểm thử:** `QAirline/` (Node.js/Express + MongoDB, chưa có Swagger annotation nên spec rỗng).
- **Người dùng repo này:** **Vũ Đức An**, một trong 5 thành viên nhóm (xem `plan.md` Phần 4).
- **Tài liệu gốc:**
  - `task.md`: đề bài và prompt vai trò.
  - `plan.md`: kế hoạch đầy đủ (5 paper, kiến trúc 9 module, phân công, thực nghiệm, timeline 8 tuần).
  - `docs/README.md`: mục lục slide/tài liệu môn học. Bản text nằm ở `docs/text/`.
  - Slide được cập nhật dần trên Google Drive. Chạy `bash scripts/sync_docs.sh` để tải file mới (cần `curl` và `pdftotext`).

## 2. Quy tắc Git (QUAN TRỌNG)
- Repo là **fork**. **Không merge vào nhánh gốc/main và không tạo PR** cho đến khi người dùng nói đã làm xong.
- Nhánh làm việc hiện tại: `claude/gifted-keller-2deuzl`. Commit và push lên nhánh này.

## 3. Phần việc của Vũ Đức An (theo plan.md)
| GĐ | Việc | Trạng thái |
|---|---|---|
| 1 (tuần 1–2) | Dựng Docker MongoDB local cho QAirline + `reset_db.py` | ✅ Xong, cần kiểm tra lại `docker compose up --build` trên máy |
| 1 (tuần 1–2) | Đọc và tóm tắt paper **AutoRestTest** (Kim, Stennett, Sinha, Orso – ICSE 2025, arXiv:2501.08600) | ⏳ **Việc tiếp theo** |
| 2 (tuần 3) | `agent/models/contracts.py` (cùng Lê Tiến Thành): `EndpointSpec`, `TestCase`, `ExecutionTrace`, `DefectReport` | ⏳ |
| 3 (tuần 4–5) | Module 5 `agent/executor/` (httpx) và Module 9 `agent/reporter/` (MD/HTML) + pytest | ⏳ |
| 4 (tuần 6) | `agent/main.py`: Agent Orchestrator ghép 9 module (chủ trì) | ⏳ |
| 5 (tuần 7) | Baseline 2 (Random) và Baseline 3 (Schema-based, ví dụ Schemathesis) | ⏳ |
| 6 (tuần 8) | Kịch bản demo (cùng Vũ Minh Thành) | ⏳ |

Người dùng muốn **tập trung hoàn thành nhiệm vụ 2 tuần đầu trước**.

## 4. Đã làm (commit trên nhánh)
1. `docs/` chứa slide + tài liệu BTL, `scripts/sync_docs.sh`.
2. Môi trường thực nghiệm:
   - `docker-compose.yml`: service `mongo` (mongo:7, port 27017, healthcheck) + `backend` (build `QAirline/backend/Dockerfile`, port 5000, `MONGO_URI=mongodb://mongo:27017/qairline`).
   - `QAirline/backend/config/db.js` đã đọc `process.env.MONGO_URI` (mặc định `mongodb://localhost:27017/qairline`). Atlas URI đã được gỡ khỏi code.
   - `scripts/reset_db.py`: drop toàn bộ collection, seed dữ liệu với ObjectId cố định, từ chối host không phải local. Chi tiết bảng seed xem `docs/SETUP.md`.
   - `requirements.txt` (pymongo, httpx, pydantic, jsonschema, PyYAML, Jinja2, pytest).

### Đã kiểm tra trên cloud
- Mongo chạy trong Docker + backend chạy bằng `node server.js`.
- `reset_db.py` seed đúng: users 2, airports 3, aircrafts 2, flights 2, passengers 2, bookings 1, contents 1.
- 9 endpoint GET trả về 200 đúng dữ liệu seed. Login `admin/admin123` thành công.

### Chưa kiểm tra
- `docker compose up -d --build` cho service backend. Trên cloud, `npm ci` trong lúc build bị lỗi "Exit handler never called" do proxy mạng của sandbox. Trên máy thường nhiều khả năng chạy được.

## 5. Việc cần làm ngay trên máy cá nhân
```bash
git fetch origin claude/gifted-keller-2deuzl && git checkout claude/gifted-keller-2deuzl
docker compose up -d --build
python -m venv .venv && source .venv/bin/activate && pip install -r requirements.txt
python scripts/reset_db.py
curl -s localhost:5000/api/airports
curl -s -w ' %{http_code}\n' localhost:5000/api/users/abc   # kỳ vọng 500 (bug)
```
Nếu build backend lỗi thì chạy cách 2 trong `docs/SETUP.md` (Mongo trong Docker, backend chạy bằng Node 20+).
Definition of Done GĐ1 (plan.md Phần 7): *QAirline chạy ổn định local*.

## 6. Việc tiếp theo: phân tích paper AutoRestTest
Đầu ra đề xuất là `docs/papers/AutoRestTest.md`, cùng format bảng của `plan.md` §2.2 nhưng sâu hơn:
- Problem / Motivation / Methodology.
- SPDG (Semantic Property Dependency Graph).
- 4 agent MARL: API, Dependency, Parameter, Value. Mô tả reward dựa trên status code 2xx/4xx/5xx và Q-learning.
- LLM sinh giá trị.
- Dataset (12 service), metrics (operation coverage, line/branch coverage, số lỗi 500), kết quả so với RESTler, EvoMaster, ARAT-RL…
- Limitations.
- **Áp dụng cho QAirline:** đơn giản hóa MARL thành Single Agent Orchestrator + Priority Queue + Feedback Memory. Đây là phần liên quan trực tiếp tới `main.py` mà Đức An phụ trách. Nên phác thảo luôn cơ chế chọn endpoint kế tiếp có reward (2xx mới, 5xx mới) để dùng ở GĐ4.
- Đọc bản gốc trên arXiv. Không bịa số liệu.

## 7. Quan sát kỹ thuật về QAirline (hữu ích cho ground truth / oracle)
- `GET /api/users/:id` với id sai định dạng → **500** (CastError). Có khả năng các `/:id` khác cũng bị tương tự, cần kiểm tra.
- `GET /api/users` và `POST /api/users` trả về trường `password` (bcrypt hash) → rò rỉ dữ liệu.
- `POST /api/bookings` với `userID` đúng định dạng nhưng không tồn tại → booking đã được lưu rồi mới crash `TypeError` → 500 và để lại dữ liệu rác (plan §1.2.E).
- Trùng username trả 400 (không phải 409). Không có auth/RBAC trên các endpoint xóa/tạo.
- Backend chạy cron `updateFlightStatuses` mỗi 20 phút và một lần khi khởi động. Seed đặt giờ bay ở tương lai để trạng thái không đổi.
- `GET /api/airports` trả về `{"airports":[...]}`, còn các list khác trả mảng thô. Response không nhất quán.
- Phạm vi thực nghiệm: 6 nhóm / 34 endpoint (Users, Airports, Aircrafts, Flights, Passengers, Bookings).

## 8. Ghi chú môi trường
- Trên cloud phải tự chạy `dockerd &`. Trên máy cá nhân không cần.
- `.gitignore` đã bỏ qua `node_modules/`, `.env`, `experiments/runs|traces|tmp/`, `*.log`.
- Thang điểm BTL (Dinh_huong_3 §VII): Tổng quan 15 · Phương pháp/kiến trúc 15 · Triển khai 25 · Thực nghiệm & đối chứng 15 · Định lượng 15 · Độ tin cậy/hạn chế 10 · Báo cáo/demo 5. Giảng viên lưu ý không chấm cao chỉ vì gọi được API LLM. Cần phương pháp kiểm chứng và số liệu thật.
