# Tài liệu môn học – Kiểm chứng và Thẩm định phần mềm (SVV)

Nguồn: thư mục Google Drive của môn học (slide sẽ được bổ sung dần).
Cập nhật bản mới nhất: `bash scripts/sync_docs.sh` (chỉ tải file chưa có, rồi trích text vào `docs/text/`).

## Slide bài giảng (`docs/drive/`)
| File | Nội dung |
|---|---|
| `SVV01_Introduction.pdf` | Bài 1: Tổng quan V&V |
| `SVV02-Testing.pdf` | Phần 2: Testing (219 trang) |

## Bài tập lớn (`docs/drive/Bai_tap_lon/`)
| File | Nội dung |
|---|---|
| `Dinh_huong_1_LLM_based_Test_Generation.pdf` | Sinh test bằng LLM, coverage, mutation testing |
| `Dinh_huong_2_AI_assisted_Model_Checking.pdf` | Model checking có AI hỗ trợ |
| `Dinh_huong_3_Agentic_Software_Testing.pdf` | 8 hướng Agentic Testing – **Hướng 4: AI Agent kiểm thử API** (đề tài của repo này) |

### Ghi chú nhanh cho Hướng 4 (từ `Dinh_huong_3`, mục II & VII)
- Yêu cầu: đọc Swagger/OpenAPI; sinh input hợp lệ/không hợp lệ/biên; gửi HTTP request; kiểm tra status code, cấu trúc JSON, dữ liệu bất thường; phát hiện lỗi, lưu request/response, xuất báo cáo.
- Thang điểm (100): Tổng quan & phân tích 15 · Phương pháp & kiến trúc Agent 15 · Thiết kế & triển khai 25 · Thực nghiệm & đối chứng 15 · Phân tích định lượng 15 · Độ tin cậy, hạn chế 10 · Báo cáo & demo 5.
- Mức "Nâng cao" phù hợp cao học: Agent lập kế hoạch → thực thi → phản hồi → tự sửa lỗi.
- Lưu ý: không chấm cao chỉ vì gọi được API LLM; phải có phương pháp kiểm chứng và số liệu thực nghiệm thật.

`docs/text/*.txt` là bản trích text (pdftotext) để tìm kiếm/đọc nhanh; một số ký tự (vd. "ti" → "9") có thể bị lỗi font, khi cần chính xác hãy xem PDF.
