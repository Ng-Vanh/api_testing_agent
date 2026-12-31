# Hướng dẫn làm đáp án độc lập cho QAirline

Tài liệu dành cho thành viên nhóm, làm thủ công. Bạn không cần biết tool sinh test hoạt động thế nào.

**Vì sao cần làm?** Tool sẽ được chấm bằng đáp án này. Đáp án nháp hiện tại được đối chiếu từ code, nên nếu code sai thì đáp án có thể sai theo. Ví dụ code quên hoàn ghế khi hủy vé, người đọc code dễ ghi luôn "hủy vé không đổi số ghế".

## 0. Ai làm gì, nộp gì

| Thành viên | Việc chính | Phần cần đọc |
|---|---|---|
| **Vũ Minh Thành** | Viết 18–20 quy tắc về booking, giá, số ghế; duyệt 76 nghĩa vụ | Phần 1 và 2 |
| **Tô Quang Hưng** | Viết 15–20 quy tắc về chuyến bay, tìm kiếm và các đối tượng còn lại; duyệt 76 nghĩa vụ | Phần 1 và 2 |
| **Vũ Đức An** | Viết 18 lỗi giữ kín | Phần 3, và đọc quy tắc đã chốt |
| **Lê Tiến Thành** | Điều phối, nhận bài, phân xử, tính κ, đưa đáp án vào repo | Tất cả, trừ nội dung lỗi giữ kín |

Nguyễn Việt Anh phát triển tool nên **không** viết, duyệt hay phân xử đáp án, và không xem lỗi giữ kín.

### Thứ tự làm việc

| Mốc | Minh Thành | Quang Hưng | Đức An | Tiến Thành | Hạn |
|---|---|---|---|---|---|
| **M0. Chuẩn bị** | Đọc phần 0, 1 | Đọc phần 0, 1 | Cài môi trường, tập với lỗi mẫu H00 | Tạo nhánh, kiểm điều kiện từng người | [điền] |
| **M1. Viết quy tắc** | Viết file của mình | Viết file của mình | Đọc code, ghi ý tưởng lỗi ở nơi riêng | Trả lời câu hỏi về cách làm | [điền] |
| **M2. Chốt quy tắc** | Kiểm chéo bài Quang Hưng | Kiểm chéo bài Minh Thành | Chờ quy tắc chốt | Phân xử, gộp file, commit | [điền] |
| **M3. Làm song song** | Duyệt 76 dòng một mình | Duyệt 76 dòng một mình | Viết và xác nhận 18 lỗi | Nhận hai phiếu, tính κ | [điền] |
| **M4. Hòa giải** | Bàn các dòng lệch | Bàn các dòng lệch | Niêm phong, gửi mã SHA-256 | Phân xử, viết biên bản | [điền] |
| **M5. Đưa vào repo** | Xem lại biên bản | Xem lại biên bản | Giữ kín bộ lỗi | Ghi phê duyệt, commit | [điền] |

**Hạn cuối của mọi bài nộp: thứ Bảy 2/1/2027.** M2 phải xong trước M3. Tiến Thành chia hạn cho từng mốc trong khoảng này.

### Bảng nộp bài

| # | Người nộp | Nộp gì | Nộp cho ai, ở đâu | Mốc |
|---|---|---|---|---|
| 1 | Minh Thành | `quy-tac-minh-thanh.md` | Gửi riêng Tiến Thành | M1 |
| 2 | Quang Hưng | `quy-tac-quang-hung.md` | Gửi riêng Tiến Thành | M1 |
| 3 | Minh Thành, Quang Hưng | Nhận xét kiểm chéo, mỗi quy tắc một dòng | Gửi Tiến Thành | M2 |
| 4 | Tiến Thành | `quy-tac-nghiep-vu.md` đã gộp và chốt | Repo, `benchmark/qairline/` | M2 |
| 5 | Minh Thành | `phieu-minh-thanh.csv`, đủ 76 dòng | Gửi **riêng** Tiến Thành | M3 |
| 6 | Quang Hưng | `phieu-quang-hung.csv`, đủ 76 dòng | Gửi **riêng** Tiến Thành | M3 |
| 7 | Tiến Thành | `do-dong-thuan.csv` và `bien-ban-hoa-giai.md`, kèm phiếu 5 và 6 | Repo, `benchmark/qairline/reviews/` | M4 |
| 8 | Đức An | Mã SHA-256, số lỗi mỗi loại, ngày niêm phong | Nhóm chat. **Không gửi file lỗi** | M4 |
| 9 | Tiến Thành | Các file trong `datasets/` và `evidence/` đã phê duyệt | Repo, `benchmark/qairline/` | M5 |

Mẫu tin nhắn khi nộp:

```text
[Nộp #5] Minh Thành - phieu-minh-thanh.csv
- Số dòng đã duyệt: 76/76
- dong_y / can_sua / khong_ro: ... / ... / ...
- Đã đọc code backend: không
- Chỗ cần Tiến Thành lưu ý: ...
```

### Phiếu việc từng người

**Vũ Minh Thành**
1. Viết quy tắc về booking, giá và số ghế theo bước 1.1–1.5. Nộp #1.
2. Kiểm chéo bài của Quang Hưng theo bước 1.6. Nộp #3.
3. Sau khi quy tắc đã chốt, duyệt 76 dòng một mình theo bước 2.1–2.3. Nộp #5.
4. Cùng Quang Hưng bàn các dòng lệch theo bước 2.5.
- **Không được:** đọc code backend; xem phiếu của Quang Hưng trước bước 2.5; hỏi Đức An về lỗi.

**Tô Quang Hưng**
1. Viết quy tắc về chuyến bay, tìm kiếm, sân bay, máy bay, người dùng, hành khách và thống kê theo bước 1.1–1.5. Nộp #2.
2. Kiểm chéo bài của Minh Thành theo bước 1.6. Nộp #3.
3. Sau khi quy tắc đã chốt, duyệt 76 dòng một mình theo bước 2.1–2.3. Nộp #6.
4. Cùng Minh Thành bàn các dòng lệch theo bước 2.5.
- **Không được:** đọc code backend; xem phiếu của Minh Thành trước bước 2.5; hỏi Đức An về lỗi.

**Vũ Đức An**
1. Cài môi trường ở bản clone riêng, làm lại lỗi mẫu H00 theo bước 3.1 và 3.3–3.6.
2. Khi quy tắc đã chốt, viết 18 lỗi, mỗi lỗi một file patch và một phiếu.
3. Chạy xác nhận từng lỗi hai lần trên bản đúng và bản lỗi.
4. Niêm phong theo bước 3.7. Nộp #8.
- **Không được:** kể nội dung lỗi cho ai, kể cả Tiến Thành; đưa lỗi vào repo; chỉnh prompt hoặc luật sinh test của tool.

**Lê Tiến Thành**
1. Trước khi bắt đầu, hỏi từng người theo bảng điều kiện bên dưới và tạo nhánh làm việc.
2. Nhận #1, #2, #3; phân xử, gộp và chốt quy tắc theo bước 1.6. Nộp #4.
3. Nhận #5, #6; tính κ theo bước 2.4, chủ trì hòa giải theo bước 2.5. Nộp #7.
4. Ghi phê duyệt vào benchmark theo bước 2.6. Nộp #9.
- **Không được:** đọc code backend trước khi phân xử xong; cho Minh Thành và Quang Hưng xem phiếu của nhau trước bước 2.5; hỏi Đức An nội dung lỗi.

### Kiểm điều kiện trước khi bắt đầu

| Thành viên | Câu hỏi | Nếu không đạt |
|---|---|---|
| Minh Thành, Quang Hưng | Đã từng đọc `QAirline/backend` chưa? | Ghi lại đã đọc phần nào, đổi phần đó cho người kia |
| Tiến Thành | Đã từng đọc `QAirline/backend` chưa? | Ghi lại và nêu trong báo cáo |
| Đức An | Có đang sửa prompt hoặc phần sinh test của tool không? | Dừng việc đó cho tới khi có kết quả cuối, hoặc đổi vai |

[plan.md](../../plan.md) từng giao mỗi người một module của tool, nên cần hỏi rõ câu cuối với Đức An.

Tiến Thành tạo nhánh từ nhánh đang chứa hướng dẫn này:

```bash
git switch -c docs/dap-an-doc-lap
```

### Luật chung

Ba luật áp dụng cho mọi phần:

1. **Không nhờ ChatGPT, Claude hay AI khác viết quy tắc, duyệt hoặc nghĩ lỗi.** Tool cũng dùng LLM. Nếu đáp án do LLM viết thì tool đang được chấm bằng chính nó.
2. **Không sửa đáp án để khớp với API đang chạy.** API trả kết quả khác đáp án có thể là lỗi thật.
3. **Không biết thì ghi "chưa chốt" hoặc "không rõ".** Đừng đoán.

---

## 1. Viết quy tắc nghiệp vụ

**Người làm:** Minh Thành và Quang Hưng. **Người chốt:** Tiến Thành. **Kết quả:** `benchmark/qairline/quy-tac-nghiep-vu.md`.

Cho tới khi quy tắc được chốt, Minh Thành và Quang Hưng **chỉ mở phần 0 và 1 của file này**, không mở file nào khác trong repo. Code backend, OpenAPI, `datasets`, phiếu duyệt, plan, báo cáo và slide đều có nêu sẵn hành vi hoặc lỗi của API.

Cũng đừng chạy API. Mọi thứ cần biết nằm ở bước 1.1.

### Bước 1.1. Nắm các đối tượng của hệ thống

| Đối tượng | Thông tin có | Thao tác có |
|---|---|---|
| Sân bay | mã, tên, thành phố | xem, tạo, sửa, xóa |
| Máy bay | mã, hãng, mẫu, số ghế, loại, tầm bay, còn hoạt động không, lịch bảo trì | xem, lọc theo loại, tạo, sửa, xóa |
| Chuyến bay | mã chuyến, sân bay đi và đến, giờ đi và đến, máy bay, trạng thái; mỗi hạng `economy` và `business` có giá và số ghế còn lại | xem, tra theo mã, tìm theo thành phố/ngày/số khách, tạo, sửa, xóa |
| Hành khách | tên, email | xem, tạo |
| Booking | người đặt, chuyến bay, hạng ghế, số khách, danh sách hành khách, ngày đặt, tổng tiền | xem, xem theo người dùng, tạo, đổi chuyến hoặc hạng ghế, hủy |
| Người dùng | tên, username, mật khẩu, vai trò, danh sách booking | xem, tạo, sửa, xóa, đăng nhập |
| Thống kê | tổng booking, tổng doanh thu, tổng người dùng | xem |

### Bước 1.2. Chia phần

| Người | File | Phần viết | Số quy tắc | Đánh số |
|---|---|---|---:|---|
| Minh Thành | `quy-tac-minh-thanh.md` | Booking, giá, số ghế | 18–20 | R-001 đến R-099 |
| Quang Hưng | `quy-tac-quang-hung.md` | Chuyến bay, tìm kiếm, sân bay, máy bay, người dùng, hành khách, thống kê | 15–20 | R-101 trở đi |

Hai dải số tách nhau nên khi gộp không bị trùng mã. R-001, R-002 và R-101 là ví dụ ở bước 1.4. Người phụ trách tự quyết định giữ, sửa hay bỏ chúng. Minh Thành viết tiếp từ R-003, Quang Hưng từ R-102.

Gợi ý chia số lượng để không sót đối tượng:

| Minh Thành | Số | Quang Hưng | Số |
|---|---:|---|---:|
| Đặt vé: ghế và số khách | 5–6 | Chuyến bay: giờ, sân bay, giá, ghế | 5–6 |
| Tính tiền | 3 | Tìm kiếm chuyến bay | 3–4 |
| Hủy vé | 4 | Sân bay và máy bay | 3–4 |
| Đổi chuyến hoặc hạng ghế | 4 | Người dùng và hành khách | 3–4 |
| Thao tác bị từ chối | 2–3 | Thống kê | 1–2 |

### Bước 1.3. Trả lời câu hỏi gợi ý

Đọc từng câu và viết ra điều **hệ thống nên làm**, theo hiểu biết của bạn về đặt vé máy bay.

**Minh Thành**
- Nhiều hành khách thì tổng tiền tính thế nào? Hai hạng ghế khác nhau ra sao?
- Đặt vé xong thì số ghế thay đổi thế nào? Hạng ghế kia có bị ảnh hưởng không?
- Đặt nhiều hơn số ghế còn lại thì sao? Đặt vừa đúng số ghế còn lại thì sao?
- Số khách không khớp danh sách hành khách thì sao?
- Hủy vé, đổi hạng ghế, đổi chuyến bay thì tiền và ghế thay đổi thế nào?
- Một thao tác bị từ chối thì dữ liệu cũ có được phép thay đổi không?
- Hủy một vé hai lần thì sao?

**Quang Hưng**
- Giờ đi và giờ đến có quan hệ gì? Sân bay đi và đến có được trùng nhau không?
- Giá vé và số ghế có giới hạn nào? Tổng số ghế bán có liên quan gì đến số ghế máy bay?
- Kết quả tìm chuyến bay phải thỏa những điều kiện nào?
- Mã sân bay, mã chuyến bay, username có được trùng không?
- Xóa sân bay hoặc máy bay đang có chuyến bay sử dụng thì sao?
- Thông tin nào của người dùng không bao giờ được trả về?
- Số liệu thống kê thay đổi thế nào sau khi đặt hoặc hủy vé?

### Bước 1.4. Viết từng quy tắc theo mẫu

Sao chép mẫu này cho mỗi quy tắc:

```markdown
### R-001. Tên ngắn

- **Ban đầu:**
- **Khi:**
- **Thì:**
- **Ví dụ số:**
- **Căn cứ:**
- **Trạng thái:** bắt buộc | chưa chốt
- **Người viết:**
```

Ví dụ hoàn chỉnh:

```markdown
### R-001. Hủy vé phải hoàn ghế

- **Ban đầu:** Có một booking hợp lệ trên một chuyến bay.
- **Khi:** Hủy booking đó thành công.
- **Thì:** Số ghế còn lại của đúng hạng đã đặt tăng đúng bằng số hành khách. Hạng kia không đổi.
- **Ví dụ số:** Economy còn 149 ghế. Đặt cho 2 khách thì còn 147. Hủy vé thì trở lại 149.
- **Căn cứ:** Ghế của vé đã hủy phải bán lại được.
- **Trạng thái:** bắt buộc
- **Người viết:** Minh Thành
```

Ví dụ cho phần của Quang Hưng:

```markdown
### R-101. Giờ đến phải sau giờ đi

- **Ban đầu:** Có sẵn hai sân bay và một máy bay.
- **Khi:** Tạo chuyến bay có giờ đến bằng hoặc sớm hơn giờ đi.
- **Thì:** Bị từ chối và không có chuyến bay mới nào được lưu.
- **Ví dụ số:** Đi 08:00, đến 08:00 cùng ngày thì bị từ chối. Đi 08:00, đến 10:00 thì được chấp nhận.
- **Căn cứ:** Chuyến bay luôn mất một khoảng thời gian.
- **Trạng thái:** bắt buộc
- **Người viết:** Quang Hưng
```

Ví dụ một quy tắc chưa chắc chắn:

```markdown
### R-002. Hủy vé sát giờ bay

- **Ban đầu:** Có booking trên chuyến bay sắp khởi hành.
- **Khi:** Người dùng hủy vé sau một thời hạn nào đó.
- **Thì:** Chưa rõ hệ thống có được từ chối không, và thời hạn là bao lâu.
- **Ví dụ số:** Chưa có.
- **Căn cứ:** Nhiều hãng có giới hạn này, nhưng nhóm chưa thống nhất cho QAirline.
- **Trạng thái:** chưa chốt
- **Người viết:** Minh Thành
```

### Bước 1.5. Tự kiểm từng quy tắc

| Chưa đạt | Vì sao | Sửa thành |
|---|---|---|
| "Giá vé phải đúng" | Không biết đúng là bao nhiêu | "Tổng tiền = số khách × giá của hạng ghế đã chọn" |
| "Hệ thống xử lý tốt khi hết ghế" | Không kiểm được | "Đặt 2 khách khi còn 1 ghế thì bị từ chối, số ghế vẫn là 1" |
| "Đặt vé thì trừ ghế, tính tiền và gửi email" | Gộp nhiều ý, và API không có gửi email | Tách thành hai quy tắc: trừ ghế và tính tiền |
| "Hàm `deleteBooking` cộng lại `seatsAvailable`" | Mô tả code, không phải yêu cầu | "Hủy vé thì số ghế được hoàn" |

Một quy tắc đạt khi người khác đọc phần **Ví dụ số** là biết ngay kết quả nào đúng, kết quả nào sai.

### Bước 1.6. Kiểm chéo và chốt

1. **Minh Thành và Quang Hưng** gửi file cho Tiến Thành (#1, #2). Tiến Thành chỉ chuyển file chéo khi đã nhận đủ cả hai.
2. **Mỗi người** đọc bài của người kia và nộp nhận xét (#3) theo mẫu:

| Mã | Ý kiến | Lý do hoặc đề xuất |
|---|---|---|
| R-001 | đồng ý | |
| R-101 | không đồng ý | Ví dụ minh họa: cần nói rõ hai giờ được so theo cùng múi giờ |

3. **Tiến Thành** quyết định các chỗ bất đồng và quy tắc `chưa chốt`, ghi lý do ngay dưới quy tắc. Nếu vẫn chưa có căn cứ thì giữ `chưa chốt`. Quy tắc này **không được dùng để chấm**.
4. **Tiến Thành** gộp hai file thành `quy-tac-nghiep-vu.md`, giữ nguyên mã, rồi commit và push (#4). Commit này là mốc chứng minh quy tắc có trước khi xem API:

```bash
git add benchmark/qairline/quy-tac-nghiep-vu.md
```

```bash
git commit -m "docs(benchmark): freeze independent business rules"
```

```bash
git push -u origin docs/dap-an-doc-lap
```

5. **Tiến Thành** báo cả nhóm "quy tắc đã chốt" kèm mã commit. Từ lúc này Minh Thành, Quang Hưng sang phần 2 và Đức An bắt đầu viết lỗi chính thức.

Sau mốc này, muốn sửa quy tắc phải ghi thêm một dòng **Lịch sử** gồm ngày, người sửa và lý do. Lý do "API không làm vậy" không được chấp nhận.

---

## 2. Duyệt nghĩa vụ

**Người làm:** Minh Thành và Quang Hưng duyệt bước 2.1–2.3, **mỗi người làm riêng, không trao đổi** cho tới bước 2.5. Tiến Thành làm bước 2.4 và 2.6, chủ trì bước 2.5.

**Nghĩa vụ** là một hành vi API cần đúng, ví dụ "đặt vé thiếu mã chuyến bay thì bị từ chối với status 400". Bản nháp có 91 nghĩa vụ. Đợt này duyệt **76 nghĩa vụ cốt lõi**; 15 nghĩa vụ mở rộng về nội dung, file và scheduler để sau.

### Bước 2.1. Lấy phiếu

Sao chép [phieu-duyet-nghia-vu.csv](phieu-duyet-nghia-vu.csv) thành file của mình: Minh Thành dùng `phieu-minh-thanh.csv`, Quang Hưng dùng `phieu-quang-hung.csv`. Mở bằng Google Sheets hoặc Excel. Nếu dùng Google Sheets, để file ở chế độ riêng tư. **Không commit phiếu**, vì người kia sẽ thấy.

Các cột từ `stt` đến `expected_kiem_them` đã điền sẵn. Bạn điền bốn cột cuối:

| Cột | Điền gì |
|---|---|
| `ket_luan` | `dong_y`, `can_sua` hoặc `khong_ro`, viết đúng như vậy |
| `can_cu` | Mã quy tắc hoặc câu trong OpenAPI. Bắt buộc khi chọn `dong_y` hoặc `can_sua` |
| `de_xuat_sua` | Expected đúng phải là gì. Bắt buộc khi chọn `can_sua` |
| `ghi_chu` | Thắc mắc, hoặc chỗ quy tắc và OpenAPI trái nhau |

### Bước 2.2. Duyệt từng dòng

1. Đọc cột `hanh_vi`. **Tự nghĩ kết quả đúng trước.**
2. Xem `expected_status` và `expected_kiem_them`.
3. Tìm căn cứ. Ưu tiên quy tắc `R-xxx` đã chốt, sau đó tới [OpenAPI](../../QAirline/specs/qairline_openapi.json). Từ phần này bạn được đọc OpenAPI, nhưng vẫn không đọc code.
4. Điền `ket_luan` bằng đúng một trong ba giá trị:

| Giá trị | Dùng khi |
|---|---|
| `dong_y` | Expected đúng và đủ, có căn cứ |
| `can_sua` | Expected sai hoặc thiếu; ghi cách sửa vào `de_xuat_sua` |
| `khong_ro` | Không có căn cứ, hoặc quy tắc còn `chưa chốt` |

Nếu quy tắc nghiệp vụ và OpenAPI trái nhau, chọn `khong_ro` và ghi cả hai vào `ghi_chu`.

Ví dụ ba dòng đã điền. Kết luận ở đây chỉ để minh họa, bạn vẫn phải tự duyệt các dòng này:

| id | hanh_vi | expected | ket_luan | can_cu | de_xuat_sua |
|---|---|---|---|---|---|
| `createBooking.missing_flightID` | Thiếu `flightID` | 400 | `dong_y` | OpenAPI: `flightID` là trường bắt buộc | |
| `deleteBooking.valid` | Hủy booking | 200, đúng cấu trúc | `can_sua` | R-001 | Thêm kiểm số ghế được hoàn, hoặc ghi rõ đã có nghĩa vụ khác kiểm |
| `getBooking.valid` | Lấy booking theo ID | 200, chỉ kiểm status | `khong_ro` | | Chưa rõ response cần có thông tin gì |

**Status 200 hay 201 đúng chưa đủ.** Hãy tự hỏi: nếu API trả đúng status nhưng làm sai việc thì expected này có phát hiện được không?

### Bước 2.3. Làm thử 10 dòng

Làm bước này **trước** khi duyệt cả 76 dòng. Minh Thành và Quang Hưng mỗi người duyệt 10 dòng đầu rồi dừng. Hai người gặp nhau **chỉ để thống nhất cách hiểu ba giá trị**, không để thống nhất đáp án. Tiến Thành dự buổi này để nhắc khi câu chuyện chuyển sang đáp án.

Sau đó mỗi người làm lại từ đầu cả 76 dòng một mình. Trước khi nộp, lọc cột `ket_luan` để chắc không còn ô trống, xuất ra CSV (trong Excel chọn **CSV UTF-8** để không hỏng tiếng Việt) rồi gửi riêng cho Tiến Thành (#5, #6).

### Bước 2.4. Đo độ đồng thuận

**Người làm:** Tiến Thành, sau khi nhận đủ hai phiếu.

1. Cất bản gốc hai phiếu, không sửa.
2. Sắp cả hai phiếu theo cột `stt` để các dòng khớp nhau.
3. Tạo sheet mới: cột A là `id`, cột B là kết luận của Minh Thành, cột C là kết luận của Quang Hưng, dữ liệu từ dòng 2 đến dòng 77.
4. Tính xong thì xuất thành `do-dong-thuan.csv`, ghi thêm κ và tỷ lệ giống nhau vào đầu biên bản hòa giải.

Điền ba công thức:

| Ô | Ý nghĩa | Công thức |
|---|---|---|
| E2 | Tỷ lệ giống nhau | `=SUMPRODUCT(--(B2:B77=C2:C77))/ROWS(B2:B77)` |
| E3 | Tỷ lệ giống nhau do ngẫu nhiên | `=(COUNTIF(B2:B77,"dong_y")*COUNTIF(C2:C77,"dong_y")+COUNTIF(B2:B77,"can_sua")*COUNTIF(C2:C77,"can_sua")+COUNTIF(B2:B77,"khong_ro")*COUNTIF(C2:C77,"khong_ro"))/ROWS(B2:B77)^2` |
| E4 | Cohen's κ | `=(E2-E3)/(1-E3)` |

Nếu Sheets báo lỗi công thức, thử đổi dấu `,` trong `COUNTIF` thành `;`.

Ví dụ với số liệu giả định:

| Minh Thành ↓ / Quang Hưng → | `dong_y` | `can_sua` | `khong_ro` | Tổng |
|---|---:|---:|---:|---:|
| `dong_y` | **60** | 3 | 1 | 64 |
| `can_sua` | 2 | **6** | 0 | 8 |
| `khong_ro` | 1 | 1 | **2** | 4 |
| Tổng | 63 | 10 | 3 | 76 |

- Giống nhau: (60 + 6 + 2) / 76 = 0,895
- Ngẫu nhiên: (64×63 + 8×10 + 4×3) / 76² = 0,714
- κ = (0,895 − 0,714) / (1 − 0,714) ≈ **0,63**

| κ | Làm gì |
|---|---|
| Từ 0,6 | Sang bước 2.5 |
| Dưới 0,6 | Xem các dòng lệch để tìm chỗ hướng dẫn gây hiểu khác nhau, sửa hướng dẫn, rồi duyệt lại |

Mốc 0,6 là quy ước của nhóm. Khi báo cáo, luôn ghi **cả κ và tỷ lệ giống nhau**, vì κ có thể thấp dù hai người gần như đồng ý hết nếu đa số dòng cùng là `dong_y`. Nếu phải duyệt lại, báo κ của cả hai lần.

### Bước 2.5. Hòa giải

**Người làm:** Minh Thành, Quang Hưng; Tiến Thành chủ trì. Chỉ bàn các dòng khác nhau và các dòng `can_sua`:

1. Mỗi người nêu căn cứ, không nêu "tôi nghĩ vậy".
2. Không thống nhất được thì Tiến Thành quyết định và ghi lý do.
3. Tiến Thành ghi `bien-ban-hoa-giai.md` theo mẫu:

| id | Minh Thành | Quang Hưng | Kết luận cuối | Lý do | Người quyết định |
|---|---|---|---|---|---|
| `deleteBooking.valid` | `can_sua` | `dong_y` | `dong_y` | `deleteBooking.restore_seats` đã kiểm số ghế | Hai bên thống nhất |

Tiến Thành đưa bốn file vào `benchmark/qairline/reviews/` rồi commit (#7): `phieu-minh-thanh.csv`, `phieu-quang-hung.csv`, `do-dong-thuan.csv`, `bien-ban-hoa-giai.md`.

### Bước 2.6. Ghi phê duyệt vào benchmark

**Người làm:** Tiến Thành. Bước này cần dùng terminal.

**Sửa các dòng `can_sua` trước.** Mở file JSON của API đó trong `datasets/`, tìm đúng `id` và sửa phần `expected`. Ví dụ giả định biên bản kết luận status của `createBooking.missing_flightID` phải là 404 thay vì 400:

```diff
   "expected": {
     "status": [
-      400
+      404
     ],
     "assertions": [
       {
         "kind": "response_matches_openapi",
-        "ref": "...~1api~1bookings/post/responses/400"
+        "ref": "...~1api~1bookings/post/responses/404"
```

- Sửa cả `status` lẫn số ở cuối `ref`, nếu có.
- Status mới phải có trong OpenAPI của API đó. Nếu không, lệnh kiểm cấu trúc ở cuối bước này sẽ báo `missing from OpenAPI`. Khi đó để nghĩa vụ ở `draft`, ghi vào biên bản là "OpenAPI thiếu status". Đừng tự sửa OpenAPI.

Nếu phải thêm một phép kiểm mới thay vì chỉ đổi status, nhờ Việt Anh viết JSON theo đúng biên bản. Tiến Thành so lại với biên bản trước khi nhận. Việt Anh không được đổi nội dung kết luận.

Phải sửa xong mọi JSON rồi mới chạy lệnh dưới, vì bằng chứng gắn với nội dung nghĩa vụ lúc chạy. Sửa sau đó thì phải chạy lại.

Tiếp theo, cài môi trường theo [README của tool](../../tool/README.md), chạy `npm ci` trong `QAirline/backend`, bật Docker, rồi chạy tại `tool/backend`:

```bash
python -m scripts.verify_m4_reference
```

Lệnh dùng cơ sở dữ liệu tạm riêng và mất khoảng 2 phút. Nó tạo thư mục `tool/data/m4-reference-<mã>/reference-review/`, mỗi nghĩa vụ một file bằng chứng.

Với từng nghĩa vụ có kết luận cuối `dong_y`, hoặc `can_sua` đã sửa xong, mở file bằng chứng để chắc request đúng là hành vi cần thử, rồi chạy (thay `<mã>` cho đúng):

```bash
python -m app.benchmark.review --catalog ../../benchmark/qairline --id createBooking.missing_flightID --reviewer "Vu Minh Thanh; To Quang Hung" --evidence ../data/m4-reference-<mã>/reference-review/createBooking.missing_flightID.json --authority "OpenAPI: flightID bắt buộc" --rationale "Hai người duyệt độc lập và đồng ý"
```

- Bằng chứng ghi `"observation": "FAIL"` nghĩa là API khác expected. Nếu expected có căn cứ thì **vẫn phê duyệt** và ghi lại đây là lỗi nghi ngờ.
- Lệnh báo thiếu fixture hoặc bằng chứng thì để nghĩa vụ ở `draft`.
- Nghĩa vụ `khong_ro` luôn để ở `draft`.

Cuối cùng, kiểm cấu trúc từ thư mục gốc của repo:

```bash
node benchmark/qairline/catalog.test.js
```

Lệnh báo `fail 0` thì commit `datasets/` và `evidence/`, push, rồi báo nhóm số nghĩa vụ đã phê duyệt và số còn `draft` (#9).

---

## 3. Viết lỗi giữ kín

**Người làm:** chỉ Đức An. Bạn được đọc code backend. **Bắt đầu viết lỗi chính thức** sau khi Tiến Thành báo quy tắc đã chốt; trước đó hãy cài môi trường và tập với H00.

**Lỗi giữ kín** là lỗi cố ý cài vào một bản sao của QAirline để xem tool có tìm ra không. Người phát triển tool không được biết trước.

### Bước 3.1. Chuẩn bị chỗ làm riêng

1. Clone repo sang một thư mục khác, chỉ dùng để viết lỗi. **Không commit hay push từ bản này.**
2. Cài môi trường theo [README của tool](../../tool/README.md), rồi chạy `npm ci` trong `QAirline/backend`. Cần có Docker.
3. Tạo thư mục `loi-giu-kin` **ngoài repo** để cất kết quả.
4. Không mở thư mục này bằng công cụ AI đang dùng cho dự án.

### Bước 3.2. Chọn lỗi

Viết 18 lỗi, mỗi loại 3 lỗi:

| Loại | Ý tưởng chung |
|---|---|
| Sai status | Thao tác thất bại nhưng báo thành công, hoặc ngược lại |
| Sai cấu trúc response | Thiếu trường, sai kiểu dữ liệu |
| Thiếu kiểm tra đầu vào | Nhận dữ liệu đáng lẽ phải từ chối |
| Sai tính toán | Tiền, số lượng, thống kê |
| Sai trạng thái | Báo thành công nhưng không lưu, hoặc lưu sai chỗ |
| Lộ dữ liệu | Trả thông tin không được phép xem |

Mỗi lỗi phải vi phạm **một quy tắc `R-xxx` bắt buộc hoặc một câu rõ ràng trong OpenAPI**. Chia lỗi cho nhiều đối tượng: tối đa 6 lỗi về Booking, 12 lỗi còn lại chia cho ít nhất ba đối tượng khác. Đừng chọn lỗi theo việc bạn đoán tool bắt được hay không.

Nhóm đã có 12 lỗi dùng để phát triển, nằm trong [faults/manifest.json](faults/manifest.json) và [extra-faults.cjs](../../tool/experiments/obligation-pilot/extra-faults.cjs). Đọc để **tránh viết trùng**.

Giữ một bảng theo dõi trong thư mục `loi-giu-kin` để biết còn thiếu loại nào:

| Mã | Loại | Đối tượng | Vi phạm | Bản đúng ×2 | Bản lỗi ×2 | Đã lưu patch |
|---|---|---|---|---|---|---|
| H00 (mẫu, không tính) | Sai trạng thái | Booking | R-001 | ✔ | ✔ | ✔ |
| H01 | | | | | | |

Đánh số từ `H01` đến `H18`. Khi báo tiến độ, chỉ nói số lượng, ví dụ "xong 7/18". Đừng nói lỗi thuộc API nào.

### Bước 3.3. Ghi kết quả trên bản đúng

Ví dụ xuyên suốt là lỗi mẫu **H00: hủy vé chỉ hoàn 1 ghế dù đặt cho nhiều khách**. Ví dụ này đã công khai nên không tính vào 18 lỗi.

Tại `tool/backend` của bản clone, chạy:

```bash
python -m app.adapters.qairline.environment serve
```

Terminal in ra `base_url`, ví dụ `http://127.0.0.1:42985`. Số cổng mỗi lần một khác. Mở địa chỉ đó và thêm `/api-docs/`, rồi dùng nút **Try it out** của Swagger:

| # | Gọi | Kết quả |
|---|---|---|
| 1 | `GET /api/flights/code/QA201-2` | Lấy `_id`; economy còn **149** ghế, giá 980000 |
| 2 | `GET /api/users` và `GET /api/passengers` | Lấy `_id` của `qa_seed_user_01` và của hai hành khách |
| 3 | `POST /api/bookings` với body bên dưới | 201, tổng tiền 1960000; lấy `_id` của booking |
| 4 | `GET /api/flights/{id}` | Economy còn **147** |
| 5 | `DELETE /api/bookings/{id}` | 200 |
| 6 | `GET /api/flights/{id}` | Economy trở lại **149** ✔ |

```json
{
  "userID": "a30000000000000000000002",
  "flightID": "a50000000000000000000007",
  "flightClass": "economy",
  "passengerCount": 2,
  "passengerIDs": ["a40000000000000000000001", "a40000000000000000000002"]
}
```

Nhấn `Ctrl+C` để dừng. Mỗi lần chạy lại lệnh, dữ liệu trở về trạng thái ban đầu.

### Bước 3.4. Cài một lỗi

Mở `QAirline/backend/controllers/BookingController.js`, tìm hàm `deleteBooking` và sửa **một dòng**:

```diff
-      flight.flightClass[booking.flightClass].seatsAvailable += booking.passengerCount;
+      flight.flightClass[booking.flightClass].seatsAvailable += 1;
```

Dòng tương tự cũng có ở hàm `updateBooking`. Đừng dùng "thay thế tất cả", vì như vậy sẽ thành nhiều lỗi trong một bản.

Từ thư mục gốc của bản clone, kiểm lại chỉ có một chỗ thay đổi:

```bash
git diff -- QAirline/backend
```

### Bước 3.5. Xác nhận lỗi có thật

Chạy lại bước 3.3 trên bản đã sửa:

| | Trước khi đặt | Sau khi đặt 2 khách | Sau khi hủy |
|---|---:|---:|---:|
| Bản đúng | 149 | 147 | **149** ✔ |
| Bản lỗi | 149 | 147 | **148** ✘ |

Status vẫn là 200 ở cả hai bản, nên chỉ nhìn status sẽ bỏ sót lỗi này.

**Chú ý điều kiện kích hoạt.** Nếu chỉ đặt cho 1 khách, bản lỗi vẫn trả về đúng 149 ghế. Phải ghi rõ lỗi chỉ lộ ra khi đặt từ 2 khách.

Dừng rồi chạy lại một lần nữa. Lỗi đạt khi **cả hai lần** bản đúng cho kết quả đúng và bản lỗi cho kết quả sai.

### Bước 3.6. Lưu lỗi và trả code về như cũ

Thay đường dẫn cho đúng máy của bạn:

```bash
git diff --output=../loi-giu-kin/H00.patch -- QAirline/backend
```

```bash
git apply -R ../loi-giu-kin/H00.patch
```

```bash
git status --short QAirline/backend
```

Lệnh cuối không in gì là code đã sạch. Dùng `--output` thay cho dấu `>` để PowerShell không làm hỏng file.

Tạo phiếu `H00.md` đi kèm:

```markdown
# H00

- **Loại:** sai trạng thái
- **API:** DELETE /api/bookings/{id}
- **Vi phạm:** R-001
- **Lỗi:** Hủy vé chỉ hoàn 1 ghế
- **Điều kiện lộ lỗi:** booking có từ 2 khách
- **Các bước:** xem số ghế → đặt 2 khách → hủy → xem lại số ghế
- **Bản đúng:** 149 → 147 → 149
- **Bản lỗi:** 149 → 147 → 148
- **Đã chạy lại 2 lần:** có
```

Lặp lại từ bước 3.2 cho lỗi tiếp theo. **Mỗi file patch chỉ chứa một lỗi** và luôn tạo từ code sạch.

### Bước 3.7. Niêm phong

Nén thư mục thành `loi-giu-kin.zip`, giữ ở nơi chỉ Đức An truy cập được, có thêm một bản sao lưu. Tính mã SHA-256:

```bash
sha256sum loi-giu-kin.zip
```

Trên Windows PowerShell dùng `Get-FileHash loi-giu-kin.zip`.

Gửi cho nhóm (#8) **chỉ** mã SHA-256, số lỗi mỗi loại và ngày niêm phong, theo mẫu:

```text
[Nộp #8] Đức An - niêm phong lỗi giữ kín
- SHA-256: <mã>
- Tổng: 18 lỗi (3 lỗi mỗi loại × 6 loại)
- Ngày niêm phong: ...
- Đã xác nhận 2 lần trên bản đúng và bản lỗi: 18/18
```

Sau khi gửi, không sửa file zip nữa. Mã này chứng minh bộ lỗi không bị sửa sau khi có kết quả. Chỉ mở bộ lỗi khi tool, prompt và luật đã chốt. Sau khi mở, không chỉnh tool rồi chấm lại trên cùng bộ lỗi.

---

## 4. Danh sách kiểm khi bàn giao

**Minh Thành và Quang Hưng, trước khi nộp #1, #2**
- [ ] Đủ số quy tắc được giao, mã nằm đúng dải số của mình.
- [ ] Quy tắc bắt buộc nào cũng có căn cứ và ví dụ cụ thể.
- [ ] Chưa mở code backend, OpenAPI hay nghĩa vụ nháp.

**Minh Thành và Quang Hưng, trước khi nộp #5, #6**
- [ ] Đủ 76 dòng, cột `ket_luan` không trống và chỉ có ba giá trị cho phép.
- [ ] Dòng `dong_y` và `can_sua` có `can_cu`; dòng `can_sua` có `de_xuat_sua`.
- [ ] Không trao đổi đáp án với người kia.

**Đức An, trước khi nộp #8**
- [ ] Có 18 lỗi, mỗi lỗi một patch và một phiếu, đủ sáu loại.
- [ ] Mỗi lỗi đã xác nhận hai lần trên cả bản đúng và bản lỗi.
- [ ] Repo chung không chứa patch hay mô tả lỗi; đã có bản sao lưu của file zip.

**Tiến Thành, trước khi báo hoàn thành**
- [ ] Có 30–40 quy tắc đã gộp, commit trước khi hai người duyệt mở OpenAPI hoặc nghĩa vụ nháp.
- [ ] Có đủ hai phiếu gốc, κ, tỷ lệ giống nhau và biên bản hòa giải.
- [ ] Nghĩa vụ đã duyệt đều có căn cứ; `catalog.test.js` chạy đạt.
- [ ] Đã nhận mã SHA-256 từ Đức An.

## 5. Câu hỏi thường gặp

**Tôi lỡ đọc code backend rồi thì sao?** Báo cho nhóm và ghi lại. Người đã đọc phần nào thì không viết quy tắc cho phần đó. Nếu cả nhóm đều đã đọc, vẫn làm theo quy trình và nêu đây là giới hạn trong báo cáo.

**Quy tắc của tôi khác với API thì sửa bên nào?** Không sửa bên nào vội. Chỗ khác nhau đó là dữ liệu quý nhất cho câu hỏi nghiên cứu về mâu thuẫn.

**Một người không làm tiếp được thì sao?** Đổi người theo ba điều kiện: Đức An không gộp vai với ai, người phân xử không phân xử bài của chính mình, và Việt Anh không thay bất kỳ vai nào trong bốn vai này. Thiếu người thì nhờ người ngoài nhóm.

**Có thắc mắc thì hỏi ai?** Hỏi Tiến Thành về cách làm, hạn nộp và chỗ chưa rõ trong hướng dẫn. Hỏi Việt Anh khi lỗi cài đặt môi trường. Khi hỏi, Đức An không gửi ảnh chụp hoặc đoạn code có lỗi giữ kín.
