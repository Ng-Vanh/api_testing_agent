# Bằng chứng triển khai luồng OpenAPI độc lập

- Backend regression đạt **97 test**. Frontend và hai image Docker build thành công. Image sản phẩm sinh ca với `--network none` và không chứa module chạy target, QAirline hay benchmark.
- Kiểm thử API/worker sinh bộ ca từ spec QAirline, Catalog và API tổng hợp. Test chặn `socket.connect` trong chế độ schema-only.
- Chrome thật chạy luồng upload, preview, sinh, tải lại trang và tải Postman Collection trên API/worker tạm.
- Newman chạy một Collection xuất từ Catalog. Thiếu biến `number` tạo 0 request. Đặt `number=4` gửi đúng `GET /products/4` đến HTTP fixture.
- Worker chạy một lượt thử với Gemma tại loopback và ghi nhận 1 cuộc gọi, 304 token, 0 lỗi provider. Cấu hình dùng `max_tokens=1024` và `enable_thinking=false`.

## Cách chạy lại

```bash
# tool/backend, môi trường apitesting
python -m pytest -q
python -m ruff check app tests scripts

# tool/frontend
npm run build

# tool/backend, sau khi build UI
python -m scripts.smoke_generation_ui
```

Phiên bản hiện tại đánh dấu rõ các schema và kiểu serialization chưa hỗ trợ. Kiểm thử Newman xác minh gửi request cùng placeholder, còn tester vẫn xem xét expected theo response được đặc tả. Ca nâng cao như tổng hợp chuỗi nghiệp vụ vẫn nằm ngoài luồng generation.
