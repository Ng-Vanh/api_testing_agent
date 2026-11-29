# Môi trường thực nghiệm QAirline (local)

Không bao giờ chạy test/fuzzing vào MongoDB Atlas. Mọi thứ chạy trên Mongo local.

## Cách 1 – Docker Compose (Mongo + backend)
```bash
docker compose up -d --build
pip install -r requirements.txt
python scripts/reset_db.py
curl localhost:5000/api/airports
```

## Cách 2 – Mongo trong Docker, backend chạy bằng Node trên máy
```bash
docker compose up -d mongo
cd QAirline/backend && npm ci && MONGO_URI=mongodb://localhost:27017/qairline node server.js
python scripts/reset_db.py
```

## Seed data (`scripts/reset_db.py`)
ObjectId cố định để test case / ground truth tham chiếu được (`oid(n)` = `n` dạng hex, đệm 24 ký tự):

| Tài nguyên | `_id` | Ghi chú |
|---|---|---|
| User `admin` / `admin123` | `000…101` | role admin |
| User `user1` / `user123` | `000…102` | có booking `000…601` |
| Airport HAN, SGN, DAD | `000…201`–`203` | `code` unique |
| Aircraft VN-A321, VN-B787 | `000…301`–`302` | |
| Flight QA101 HAN→SGN | `000…401` | +7 ngày, economy 149 ghế / 1.500.000 |
| Flight QA202 SGN→DAD | `000…402` | +10 ngày, chỉ 2 ghế economy, business 0 ghế (test "not enough seats") |
| Passenger | `000…501`–`502` | |
| Booking | `000…601` | user1, QA101, 1 khách |

Giờ bay luôn ở tương lai nên cron cập nhật `flightStatus` của backend không làm thay đổi dữ liệu trong lúc chạy.
Script từ chối reset host không phải local (`mongodb+srv://…`) trừ khi có `--allow-remote`.

## Quan sát nhanh khi dựng môi trường
- `GET /api/users/abc` → **500 "Server error"** (CastError, xác nhận bug trong plan §1.2.E).
- `GET /api/users` trả về cả trường `password` (hash) – rò rỉ dữ liệu nhạy cảm.
