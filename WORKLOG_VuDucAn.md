# Ghi chú công việc (Vũ Đức An)

Kế hoạch chung ở `plan.md`, đề bài ở `task.md`.

## Phần việc
| GĐ | Việc | Trạng thái |
|---|---|---|
| 1 | Dựng QAirline chạy local (Docker, MongoDB, `reset_db.py`) | Xong |
| 1 | Tóm tắt paper AutoRestTest (ICSE 2025, arXiv:2411.07098) | Xong |
| 2 | `agent/models/contracts.py` với Lê Tiến Thành: `EndpointSpec`, `TestCase`, `ExecutionTrace`, `DefectReport` | Làm tiếp theo |
| 3 | Module 5 `agent/executor/` (httpx), Module 9 `agent/reporter/` (MD/HTML) và test pytest | Chưa làm |
| 4 | `agent/main.py`, Agent Orchestrator ghép 9 module | Chưa làm |
| 5 | Baseline 2 (Random) và Baseline 3 (Schema-based, ví dụ Schemathesis) | Chưa làm |
| 6 | Kịch bản demo với Vũ Minh Thành | Chưa làm |

## Đã xong
- Tài liệu môn học nằm trong `docs/`, mục lục ở `docs/README.md`, bản text ở `docs/text/`. Tải bản mới bằng `bash scripts/sync_docs.sh` (cần `curl` và `pdftotext`).
- `docker-compose.yml` chạy hai service: `mongo` (mongo:7, port 27017) và `backend` QAirline ở port 5001, đổi port qua biến `BACKEND_PORT`.
- `QAirline/backend/config/db.js` lấy địa chỉ DB từ biến `MONGO_URI`. URI Atlas viết cứng trong code đã bị gỡ.
- `scripts/reset_db.py` xoá dữ liệu rồi seed lại với ObjectId cố định, chỉ chạy với DB local. Bảng seed ở `docs/SETUP.md`.
- `requirements.txt` cho phần agent gồm pymongo, httpx, pydantic, jsonschema, PyYAML, Jinja2, pytest.
- Tóm tắt paper AutoRestTest ở `docs/papers/AutoRestTest.md`, kèm phác thảo Priority Queue và Feedback Memory để chọn endpoint kế tiếp cho `agent/main.py`. Nguồn là bài nghiên cứu arXiv:2411.07098, còn arXiv:2501.08600 mà `plan.md` đang ghi là bài demo tool.

## Dựng môi trường

Bật container và kiểm tra trạng thái:
```bash
docker compose up -d --build
docker compose ps
```
```text
NAME               IMAGE                       STATUS                    PORTS
qairline-backend   api_testing_agent-backend   Up 24 minutes             0.0.0.0:5001->5000/tcp, [::]:5001->5000/tcp
qairline-mongo     mongo:7                     Up 25 minutes (healthy)   0.0.0.0:27017->27017/tcp, [::]:27017->27017/tcp
```

Log khởi động của backend (`docker compose logs backend`) phải có đủ các dòng sau:
```text
Server is running on port 5000
Connected to MongoDB Atlas via shared config
GridFSBucket initialized
Running flight status update task immediately on start...
Flight status update scheduler started.
Successfully started backend
Flight statuses updated successfully
```
Port 5000 ở đây là port trong container, máy ngoài gọi qua 5001.

Cài thư viện Python và seed DB:
```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python scripts/reset_db.py
```
```text
Reset qairline @ localhost: {"users": 2, "airports": 3, "aircrafts": 2, "flights": 2, "passengers": 2, "bookings": 1, "contents": 1}
```

Gọi thử API:
```bash
curl -s localhost:5001/api/airports
```
```text
{"airports":[{"_id":"000000000000000000000201","code":"HAN","name":"Noi Bai International Airport","city":"Ha Noi"},
             {"_id":"000000000000000000000202","code":"SGN","name":"Tan Son Nhat International Airport","city":"Ho Chi Minh"},
             {"_id":"000000000000000000000203","code":"DAD","name":"Da Nang International Airport","city":"Da Nang"}]}
```

Kiểm tra status code của các endpoint list và login:
```bash
for p in airports users aircrafts flights passengers bookings; do
  printf "GET /api/%-11s %s\n" $p $(curl -s -o /dev/null -w '%{http_code}' localhost:5001/api/$p)
done
curl -s -o /dev/null -w 'POST /api/users/login %{http_code}\n' -X POST localhost:5001/api/users/login \
  -H 'content-type: application/json' -d '{"username":"admin","password":"admin123"}'
```
```text
GET /api/airports    200
GET /api/users       200
GET /api/aircrafts   200
GET /api/flights     200
GET /api/passengers  200
GET /api/bookings    200
POST /api/users/login 200
```

Gọi một bug đã biết để chắc backend đúng là bản QAirline gốc:
```bash
curl -s -w ' %{http_code}\n' localhost:5001/api/users/abc
```
```text
{"message":"Server error"} 500
```

Trước mỗi lần thử nghiệm, chạy lại `python scripts/reset_db.py` để dữ liệu về trạng thái seed.

Trên macOS cần để ý ba điểm:
- AirPlay Receiver chiếm port 5000. Gọi vào đó sẽ nhận 403 từ AirPlay thay vì QAirline:
  ```text
  $ curl -s -i localhost:5000/api/airports | head -3
  HTTP/1.1 403 Forbidden
  Content-Length: 0
  Server: AirTunes/870.14.1
  ```
  Vì vậy backend dùng port 5001.
- Máy không có Docker Desktop thì cài Colima bằng `brew install colima docker docker-compose` rồi chạy `colima start`.
- Docker Compose cài qua brew chỉ chạy khi `~/.docker/config.json` có dòng `"cliPluginsExtraDirs": ["/opt/homebrew/lib/docker/cli-plugins"]`.

## Note
- `plan.md` ghi mã arXiv của AutoRestTest là 2501.08600, đúng phải là 2411.07098. Bảng Paper 3 trong `plan.md` §2.2 cũng có chỗ chưa khớp paper, ví dụ LLM chỉ sinh giá trị tham số chứ không đọc mô tả OAS.
- Theo route trong `QAirline/backend/routes/`, 6 nhóm thực nghiệm có 35 operation, còn `plan.md` ghi 34.

## Bug và đặc điểm của QAirline
Dùng làm ground truth và oracle cho thực nghiệm.
- `GET /api/users/:id` với id sai định dạng trả 500. Các route `/:id` khác có thể cũng vậy, chưa kiểm tra. Log backend khi gọi `/api/users/abc`:
  ```text
  Error fetching user: CastError: Cast to ObjectId failed for value "abc" (type string) at path "_id" for model "User"
      at ObjectId.cast (/app/node_modules/mongoose/lib/schema/objectid.js:250:11)
  ```
- `GET /api/users` và `POST /api/users` trả cả trường `password` (bcrypt hash). Phần tử đầu của `GET /api/users`, cắt bớt hash:
  ```text
  {"_id": "000000000000000000000101", "username": "admin", "role": "admin", "password": "$2b$10$RZSpAMfO7NjWE..."}
  ```
- `POST /api/bookings` với `userID` đúng định dạng nhưng không có thật thì lưu booking trước, sau đó crash `TypeError` và trả 500, để lại dữ liệu rác (plan §1.2.E).
- Trùng username trả 400 thay vì 409. Endpoint tạo và xoá không có auth hay phân quyền.
- `GET /api/airports` trả `{"airports":[...]}`, còn list khác trả mảng thô.
- Backend chạy cron `updateFlightStatuses` mỗi 20 phút và một lần lúc khởi động. Seed đặt giờ bay ở tương lai nên trạng thái chuyến bay không đổi.
- Log backend in "Connected to MongoDB Atlas", thực tế vẫn kết nối tới `MONGO_URI` local.
- Phạm vi thực nghiệm gồm 6 nhóm: Users 7, Airports 5, Aircrafts 6, Flights 7, Passengers 3, Bookings 7, tổng 35 operation theo route (`plan.md` ghi 34).
