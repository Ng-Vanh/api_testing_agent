# Nghiệm thu V2 P3 — Thực thi tích hợp và hồi quy

- Worker dùng profile do người vận hành cấu hình, preflight đọc và executor dùng chung. Generation vẫn tách khỏi target HTTP.
- Run lưu snapshot case revision, spec và profile. Báo cáo có một bản ghi kết quả cho mỗi ca, trace đã che credential, actual response và verdict theo assertion. Không tự gửi lại request sau khi trạng thái giao nhận không xác định.
- Hồi quy giữ revision và assertion của lượt gốc ngay cả khi tester duyệt revision mới. Báo cáo chỉ rõ ca và assertion đổi verdict.

## Bằng chứng

| API thử nghiệm | Phép thử | Kết quả |
|---|---|---|
| Catalog tạm trên Chrome | Upload OpenAPI, sinh hai ca, duyệt HTTP 201 và 422, chạy qua UI, chạy lại | Cả hai ca PASS. Lần hồi quy có 0 ca đổi verdict |
| Scores loopback trong pytest | Duyệt HTTP 200 và schema, chạy, duyệt revision mới, đổi `score` thành chuỗi và replay | Lượt gốc PASS. Replay giữ revision 2, FAIL đúng assertion schema |
| Scores, đối chứng verdict | Expected chưa duyệt, fixture thiếu và mất response | Lần lượt UNKNOWN, BLOCKED và ERROR. Mất response ghi `delivery_unknown` |

Test riêng xác nhận bearer token bị che ngay cả khi backend đưa lại token ở trường JSON tên khác. [Hướng dẫn cấu hình và chạy lại](../../tool/docs/runtime-v2.md).

Kiểm hồi quy toàn bộ đạt **108 test backend**. Ruff và build frontend đạt. `python -m scripts.smoke_generation_ui` chạy **2 test Chrome**, gồm luồng sinh/export độc lập và luồng duyệt hai ca rồi chạy/hồi quy trên Catalog.
