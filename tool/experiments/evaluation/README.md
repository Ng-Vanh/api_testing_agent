# Thực nghiệm RQ1–RQ4

Thư mục này chạy và chấm các nhánh so sánh trong [plan, mục 9](../../../tasks/plan-obligation-method.md). Mọi lệnh chạy từ `tool/backend`, cần Docker và Node.js. Kết quả thô nằm ở `tool/data/evaluation` và không đưa lên Git.

```bash
export PYTHONPATH=.
```

## Các nhánh

| Nhánh | Tên | Lấy test từ đâu |
|---|---|---|
| B1 | `random` | Sinh ngẫu nhiên đúng kiểu, 400 request mỗi seed |
| B2 | `original` | `cases-original.json`, xuất từ commit `3e3e6be` bằng `export_cases.py` |
| B3 | `rules` | `cases-rules.json` và luật nhiều bước |
| B4 | `direct` | `proposals/direct-N.json`, LLM tự viết test và expected |
| B5 | `schemathesis_arm.py` | Schemathesis 4.36.5 |
| P | `proposed` | Luật, cộng `proposals/proposed-N.json` đã qua cổng 1 |

B6 (viết tay) cần người làm nên chưa có ở đây.

Một test **bắt được lỗi** khi nó phù hợp với bản đúng ở cả hai lần chạy và mâu thuẫn với bản lỗi. Test mâu thuẫn ngay trên bản đúng không được tính là bắt lỗi; nó đi vào phiếu gán nhãn.

## Thứ tự chạy

| # | Lệnh | Gọi model |
|---|---|---|
| 1 | `python ../experiments/evaluation/run.py references` | Không |
| 2 | `python ../experiments/evaluation/rounds.py 1-10` | Có, khoảng 100.000 token mỗi lượt cho mỗi nhánh |
| 3 | `python ../experiments/evaluation/run.py arms original rules random:1-10 proposed:1-10 direct:1-10` | Không |
| 4 | `python ../experiments/evaluation/schemathesis_arm.py` | Không |
| 5 | `python ../experiments/evaluation/conflicts.py rules proposed:1-10 direct:1-10` | Không |
| 6 | `python ../experiments/evaluation/judge.py` | Có |
| 7 | `python ../experiments/evaluation/score.py public` | Không |

Lượt nào đã có trong `proposals/` thì không hỏi lại. `proposals/dev/` là các lượt thử khi còn chỉnh prompt, không dùng để chấm.

Kết quả từng test được lưu lại, nên chạy lại chỉ tốn thời gian cho phần mới.

## Log để tái lập

| Log | Có gì | Ở đâu |
|---|---|---|
| Lời gọi model | Nguyên văn request và response, tham số, thời điểm, số token, lỗi | `logs/calls/*.jsonl.gz` |
| Từng lệnh đã chạy | Tham số, bắt đầu, kết thúc, commit, SHA-256 của mã và spec, phiên bản Python, Node, MongoDB | `logs/runs.jsonl` |
| Danh sách file mã | SHA-256 từng file ở mỗi trạng thái mã | `logs/sources-*.json` |
| Request tới QAirline | Từng request và response, đã che mật khẩu | `tool/data/evaluation/logs`, không đưa lên Git |

Không log nào chứa API key.

LLM không trả lời giống nhau giữa hai lần gọi, nên có hai mức tái lập:

1. **Đúng từng kết quả, không cần API key:** `rounds.py replay` dựng lại mọi lượt từ log và so với file đã lưu. Sau đó chạy bước 3, 5 và 7.
2. **Lặp lại thí nghiệm:** xóa `proposals/*.json` rồi chạy từ bước 2. Kết quả sẽ khác từng lượt nhưng nên nằm trong khoảng tin cậy.

Xem một lời gọi:

```bash
zcat ../experiments/evaluation/logs/calls/proposed-1.jsonl.gz | head -1 | python -m json.tool
```

Dữ liệu QAirline luôn được đặt về cùng một ngày gốc (31/12/2026), nên kết quả không đổi theo ngày chạy.

## Mở lỗi giữ kín

Chỉ làm sau khi đã chốt mã, luật, prompt và ngưỡng, và đã ghi commit chốt vào plan. Giải nén `loi-giu-kin.zip` ra **ngoài repo**, đối chiếu SHA-256, rồi chạy lại bước 3, 4 với `--patches THƯ_MỤC` và chấm bằng `score.py sealed`. Sau đó không sửa tool rồi chấm lại trên cùng bộ lỗi.

## Gán nhãn mâu thuẫn

`phieu-gan-nhan-mau-thuan.csv` là phiếu 100 dòng cho hai người, làm độc lập: 58 nhóm mâu thuẫn của RQ2 và 42 dòng lấy ngẫu nhiên từ các nhánh khác để ước lượng tỷ lệ báo nhầm. Phiếu không ghi nhánh hay mức bằng chứng.

1. Mỗi người chép phiếu thành `labels/nhan-1.csv` hoặc `labels/nhan-2.csv` và điền ba cột.
   - `loi_that`: `co` nếu API sai, `khong` nếu mong đợi của test sai, `khong_ro` nếu tài liệu và quy tắc nghiệp vụ không đủ để kết luận.
   - `can_cu`: mã quy tắc `R-xxx` hoặc chỗ trong OpenAPI.
   - `ghi_chu`: nếu cần.
2. Không dùng công cụ AI và không trao đổi trước khi cả hai làm xong.
3. Người phân xử chốt các dòng lệch vào `labels/nhan-chot.csv`.

Ví dụ: đặt vé với user không tồn tại, test mong 4xx, API trả 500 nhưng vẫn lưu booking. API nhận dữ liệu sai và để lại booking mồ côi, nên điền `co`.

## Lỗi công khai

`faults.py` có 33 lỗi, mỗi lỗi kèm một ca chuẩn đã chứng minh: đạt trên bản đúng, sai trên bản lỗi. Người viết tool cũng là người viết các lỗi này, nên chúng **chỉ dùng để phát triển**.
