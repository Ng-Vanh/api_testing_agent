# Mốc so sánh trước khi triển khai phương pháp nghĩa vụ

Đo ngày 2026-12-31 tại commit `ccdc754b0e81b6bed9375a14c8cf98cbe0d0b9e5`. Đây là baseline **B2** trong [plan](../plan-obligation-method.md).

| Đầu vào | Định danh |
|---|---|
| Nhãn benchmark (còn nháp) | git tree `5b398e1abd2aff9bc63afa6b85d7378892017e3a` của `benchmark/qairline/datasets` |
| OpenAPI QAirline | SHA-256 `a0474be2c7ee0760da215ef2fa390e392e2ea26a39923606cc8791f583e6b99b` |

```bash
cd tool/backend && python -m scripts.measure_method --reference ../data/m4-reference-181ad9af/reference-review --faults ../data/m4-faults-50cad8a7/verification.json
```

| Chỉ số | Giá trị |
|---|---:|
| Mục tiêu sinh được | 185 (48 hợp lệ, 134 không hợp lệ, 3 biên) |
| Sẵn sàng / cần đầu vào / chưa hỗ trợ | 91 / 83 / 11 |
| Hành vi cốt lõi có ca chạm tới | 51/76 |
| Chạm tới và chấm được | 21/76 |
| Response schema 2xx duyệt được | 17/45 |
| Oracle sản phẩm khớp nhãn nháp trên trace đã ghi | 47/76 (61,8%); luôn trả `PASS` đạt 73/76 (96,1%) |
| Lỗi cài M4 phát hiện được trên trace đã ghi | 0/3 |

Các số này là giới hạn khả năng, tính trên nhãn nháp, không phải điểm chính thức. Khi nhãn được duyệt, phải đo lại cả commit này và phiên bản mới trên cùng bộ nhãn.

## Dữ liệu thử nghiệm được giữ cố định

`tool/backend/tests/test_obligation_pilot_data.py` đọc 111 đề xuất đã lưu và bảng kết quả trên bản đối chứng: 81 PASS, 29 FAIL, 1 BLOCKED. Giai đoạn 2 phải khớp lại bảng này.

12 lỗi cài hiện có là **tập phát triển**: 3 lỗi trong `tool/fixtures/qairline-mutants.cjs` và 9 lỗi trong `tool/experiments/obligation-pilot/extra-faults.cjs`. Không dùng chúng để kết luận cuối.
