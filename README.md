# API Testing Tool

> Trang mặc định hiện là **Sinh testcase từ OpenAPI**. Tool chạy độc lập với ứng dụng đích.
> Xem [hướng dẫn sinh và xuất testcase](tool/docs/generation-v1.md). Các mục M0–M4 bên dưới mô tả phiên bản nghiên cứu và workflow thực thi cũ.


Công cụ sinh và chạy testcase REST API từ OpenAPI, có Web UI và CLI.

[Báo cáo phương pháp sinh testcase và cơ sở nghiên cứu](docs/research/05-current-test-generation-method-report.md).

[Đánh giá phương pháp, khảo sát công trình gần đây và thiết kế metric](docs/research/06-method-evaluation-and-metrics.md).

[Research gap và phương pháp đề xuất](docs/research/07-research-gap-and-proposed-method.md).

## 1. Cài đặt lần đầu

Cần **Conda, Python 3.12 và Node.js 22/npm**. Docker chỉ cần khi chạy môi trường QAirline thử nghiệm. Tool dùng SQLite, tự tạo DB; không cần cài DB riêng.

Từ thư mục gốc repo:

```bash
# Bỏ qua lệnh create nếu đã có môi trường apitesting.
conda create -n apitesting python=3.12 -y
conda activate apitesting
python -m pip install -r tool/backend/requirements-dev.lock
npm --prefix tool/frontend ci
```

Các lib chính đã nằm trong dependency: FastAPI, Uvicorn, Pydantic, HTTPX, LangGraph, python-dotenv, PyYAML, JSON Schema/OpenAPI validators; frontend dùng React và Vite. Không cần cài từng lib thủ công.

## 2. Chạy tool — mở ba terminal

Mỗi terminal bắt đầu từ **gốc repo**. Giữ cả API, worker và UI chạy.

**Terminal 1 — Backend API:**

```bash
conda activate apitesting
cd tool/backend
python -m uvicorn app.main:app --host 127.0.0.1 --port 8111
```

**Terminal 2 — Worker xử lý testcase:**

```bash
conda activate apitesting
cd tool/backend
python -m app.worker
```

**Terminal 3 — Frontend:**

```bash
cd tool/frontend
npm run dev
```

Mở **http://127.0.0.1:5173**. Tài liệu backend: http://127.0.0.1:8111/docs. SQLite và báo cáo được lưu tự động trong `tool/data/`. API và worker phải dùng cùng thư mục dữ liệu; mặc định đã cấu hình sẵn.

## 3. Chạy QAirline để thử tool

Khởi động Docker, rồi mở terminal thứ tư từ gốc repo:

```bash
npm --prefix QAirline/backend ci
conda activate apitesting
cd tool/backend
python -m app.adapters.qairline.environment serve
```

Lệnh tự tạo MongoDB/backend QAirline cô lập, seed dữ liệu và in `profile_id` dạng `qairline-...`. Giữ terminal mở. Trên UI chọn **QAirline OpenAPI → profile vừa tạo → Sinh ca tự động → schema-only → chạy**. Không cần chạy frontend QAirline. `Ctrl+C` dọn môi trường thử nghiệm.

Nếu muốn chạy ứng dụng QAirline thông thường ở cổng 5000/3000, xem [QAirline/README.md](QAirline/README.md).

## 4. LLM — tùy chọn

Từ gốc repo, tạo file cấu hình một lần:

```bash
conda activate apitesting
cd tool/backend
python -m pip install -r requirements-dev.lock
cp .env.example .env
```

Sửa `tool/backend/.env`, điền `APITEST_LLM_BASE_URL`, `APITEST_LLM_MODEL`, `APITEST_LLM_API_KEY` bằng cấu hình thật. Để model/key trống nếu chỉ dùng `schema-only`. Provider cần hỗ trợ Chat Completions/JSON mode.

API, worker và CLI **tự đọc cùng file `.env`**, không cần `export`. Biến đã export được ưu tiên; khởi động lại API/worker sau khi sửa file. `.env` đã được gitignore. PowerShell có thể dùng `Copy-Item .env.example .env`. Chi tiết: [M4 evaluation](tool/docs/m4-evaluation.md).

## 5. Kiểm tra nhanh

Tại `tool/backend`, sau `conda activate apitesting`:

```bash
python -m scripts.doctor
python -m pytest -q
```

Hướng dẫn đầy đủ: [tool/README.md](tool/README.md). Windows dùng Anaconda Prompt hoặc shell đã cấu hình Conda; fresh install Windows vẫn chờ xác minh.
