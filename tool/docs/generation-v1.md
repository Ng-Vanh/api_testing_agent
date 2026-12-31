# Sinh testcase từ OpenAPI

Sản phẩm nhận OpenAPI 3.0 hoặc 3.1 ở dạng JSON/YAML. API và worker dùng SQLite trong `tool/data/generation/`. Tester có thể sinh ca khi backend đích đang tắt. Chế độ schema-only chạy offline. Chế độ LLM chỉ kết nối provider do người vận hành cấu hình.

Từ gốc repo, mở API và worker ở hai terminal khác nhau. Cả hai terminal Python cần dùng môi trường `apitesting`.

```bash
conda activate apitesting
cd tool/backend
python -m uvicorn app.main:app --host 127.0.0.1 --port 8111
```

```bash
conda activate apitesting
cd tool/backend
python -m app.worker
```

```bash
cd tool/frontend
npm run dev
```

Mở http://127.0.0.1:5173. Upload spec, chọn operation, loại ca và số ca tối đa. Bấm **Xem trước mục tiêu**, rồi **Sinh testcase**. Xem request, nguồn OpenAPI, kiểm tra intent và biến cần điền. Tải JSON, CSV hoặc Postman Collection và Environment. Trong Postman, đặt `baseUrl` và các biến của môi trường kiểm thử trước khi chạy.

**Phân bổ ngân sách** mặc định ưu tiên phủ nhiều operation. Chọn **Cân bằng valid, invalid và boundary** để xen kẽ các loại mục tiêu có sẵn. Preview và báo cáo lưu số mục tiêu đã chọn và số mục tiêu ngoài giới hạn `max_cases`.

Kết quả feasibility gồm `SAT` khi có mẫu qua kiểm intent, `UNSAT` khi chứng minh được không có giá trị trong miền hỗ trợ, `UNKNOWN` khi chưa tìm được mẫu, và `UNSUPPORTED` cho dạng ngoài phạm vi. Ca `SAT` vẫn có thể `needs_input` nếu kiểm intent mới dùng dữ liệu mẫu. Dùng `POST /api/generations/{id}/cases/{case_id}/validate-inputs` với JSON tên biến và giá trị có kiểu để kiểm lại request sau khi điền dữ liệu. Ví dụ body `{"resourceId": 5}` cho biến số nguyên. Route này kiểm nội bộ và trả kết quả intent.

Trong chi tiết ca đã xác minh, mở **Duyệt expected**, điền HTTP status, người duyệt và căn cứ, rồi bấm **Xác nhận expected**. Có thể chọn content type và response schema phù hợp từ spec. Export Collection sau khi duyệt để nhận assertion của revision mới nhất. Ca chưa duyệt vẫn có thể tải về dưới dạng request. Phạm vi kiểm JSON schema ở P2 gồm kiểu, trường bắt buộc, enum/const, cận số và độ dài, properties, items, additionalProperties cơ bản, `allOf` và `pattern` thuộc phần cú pháp Python và JavaScript hiểu giống nhau. `format` không được kiểm; phiên bản duyệt ghi rõ những format bị bỏ qua.

Tool cũng sinh ca **ID không tồn tại** cho tham số path và ID tham chiếu trong body. ID này đúng định dạng nhưng tool không chứng minh được nó vắng mặt, nên hãy xác nhận theo mục điều kiện trước của ca. Mọi ID tham chiếu khác là biến cần điền, kể cả khi spec có ví dụ.

Để chạy ngay trên UI và lưu actual response cùng verdict, xem [hướng dẫn runtime V2](runtime-v2.md).

## Gemma chạy trên máy host

Thêm cấu hình dưới đây vào `tool/backend/.env` và khởi động lại API và worker.

```dotenv
APITEST_LLM_BASE_URL=http://127.0.0.1:8020/v1
APITEST_LLM_MODEL=gemma-4-26b-a4b-q4-k-xl
APITEST_LLM_API_KEY=
APITEST_LLM_TOKEN_FIELD=max_tokens
APITEST_LLM_OUTPUT_TOKENS=1024
APITEST_LLM_ENABLE_THINKING=false
APITEST_LLM_TIMEOUT_SECONDS=30
```

Compose dùng được với schema-only theo cấu hình mặc định. Khi dùng Gemma tại loopback trên máy host, chạy API và worker bằng các lệnh trên để cả hai truy cập được cùng địa chỉ loopback.

## Phạm vi hỗ trợ

- Sinh request JSON, tham số vô hướng, ca hợp lệ, ca sai từng ràng buộc và ca tại biên. Schema phức tạp, form/file và serialization ngoài phạm vi được đánh dấu `unsupported`.
- Nếu thiếu dữ liệu thật, testcase chứa placeholder có kiểu và điều kiện chuẩn bị. Ví dụ ID bắt buộc cần tester cung cấp từ môi trường đích.
- Các response được liệt kê kèm nguồn để tester xác nhận expected theo từng ca. Kết quả kiểm intent chỉ đánh giá dữ liệu request theo đặc tả.
- Collection hỗ trợ bearer token và API key qua header/query. Ca có auth hoặc serialization chưa biểu diễn được vẫn có trong JSON/CSV.
- Các báo cáo thực thi trước đây vẫn đọc được từ `python -m app.cli show RUN_ID` trong source checkout. API và worker thực thi lịch sử có entry point `app.research_main:app` và `python -m app.research_worker`.
