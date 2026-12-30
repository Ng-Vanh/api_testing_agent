# Research gap và phương pháp đề xuất

Ngày 2026-12-30. Tiếp nối [báo cáo 06](06-method-evaluation-and-metrics.md), vốn đã nêu các điểm yếu đợt đầu và bộ metric. Tài liệu này là **đề xuất kèm thử nghiệm sơ bộ**. Sản phẩm chưa có các phần mới ở mục 3.

## 1. Kết luận chính

1. **Gap chính nằm ở câu hỏi "tin expected từ đâu".** LLM đã đề xuất được quy tắc nghiệp vụ, nhưng quy tắc đó có thể sai, còn API đang chạy cũng có thể sai. Phần lớn công trình đã đọc chọn tin một bên, hoặc để người lọc sau khi đã báo lỗi.
2. **Đề xuất:** đổi đơn vị trung tâm từ *testcase* sang *nghĩa vụ kiểm thử*, tức một hành vi kèm chuỗi request, phép kiểm và bằng chứng. Luật và LLM cùng đề xuất nghĩa vụ, máy sàng lọc, người chỉ quyết định phần còn lại.
3. **Khi nghĩa vụ mâu thuẫn với API hiện tại, chuyển cho người duyệt thay vì tự loại.** Trong thử nghiệm, 15/29 mâu thuẫn trỏ tới sai lệch thật của QAirline. Nếu chỉ giữ ca đang PASS, cả 15 ca này sẽ mất.
4. **Thử nghiệm cho thấy hướng này khả thi, chưa chứng minh nó tốt hơn.** Mỗi lượt đề xuất bắt được 8/12 lỗi cài, so với 2–3/12 nếu chỉ kiểm status trên cùng request.

## 2. Phương pháp hiện tại còn yếu ở đâu

Báo cáo 06 đã nêu: danh sách mục tiêu đóng, oracle nông, thiếu luồng có trạng thái, chưa có nhãn được duyệt. Bảng này chỉ gồm các điểm **mới**.

| Điểm yếu | Bằng chứng | Hậu quả |
|---|---|---|
| **LLM không được đọc quy tắc nghiệp vụ có sẵn trong spec** | Ngữ cảnh gửi model chỉ có target, method, path, parameters và request body ([store.py](../../tool/backend/app/generation/store.py), [assistance.py](../../tool/backend/app/orchestration/assistance.py)), không có mô tả của operation. Spec lại ghi rõ "arrivalTime phải sau departureTime" và "passengerIDs.length phải bằng passengerCount". | Hai quy tắc tường minh không trở thành testcase. |
| **Không kiểm tác dụng phụ của request thất bại** | `createBooking` với user không tồn tại trả 500 nhưng vẫn lưu booking: số booking 6 → 7, ghế giữ nguyên 178. Đã chạy lại trên bản gốc. | Bỏ sót một lỗi thật về toàn vẹn dữ liệu. |
| **Đồ thị phụ thuộc quá thưa và không được dùng** | Có 4 cạnh, trong khi 25 operation cần ID trên path. Kết quả chỉ được lưu vào thông tin run ([manager.py](../../tool/backend/app/runs/manager.py)). | Không tự dựng được chuỗi tạo → đọc → sửa → xóa. |
| **Không kiểm chất lượng của chính assertion** | Không có bước nào hỏi "assertion này có thể FAIL không?" | Người duyệt có thể duyệt một phép kiểm rỗng. |
| **Quy tắc nghiệp vụ phải viết tay và khó mở rộng** | [business.py](../../tool/backend/app/engine/validation/business.py) có `sum`, `multiply`, so sánh, nhưng không có hiệu, độ dài hay điều kiện trên danh sách. Luồng sản phẩm V2 không dùng nó. | Quy tắc về ghế và danh sách khó biểu diễn. |
| **Duyệt theo từng ca** | Mỗi expected được duyệt riêng, dù nhiều ca cùng dựa trên một quy tắc. | Công duyệt tăng theo số ca, không theo số quy tắc. |
| **Spec được viết từ chính code** | `info.description` của spec ghi tài liệu lấy từ route, controller và model hiện có. | Lỗi đã được chép vào spec thì kiểm theo spec sẽ không thấy. Cần nguồn yêu cầu độc lập. |

## 3. Các phương pháp trước làm gì, và còn thiếu gì

| Công trình | Expected lấy từ đâu | Kiểm đề xuất của LLM thế nào | Quy tắc nghiệp vụ nhiều bước | Điều còn thiếu với bài toán này |
|---|---|---|---|---|
| [KAT](https://arxiv.org/abs/2407.10227), [AutoRestTest](https://arxiv.org/abs/2411.07098), [LlamaRestTest](https://arxiv.org/abs/2501.08598) | Chủ yếu mã trạng thái | Chạy thử, script hoặc reward | Có chuỗi, không thấy kiểm trạng thái sau chuỗi | Response 2xx nhưng sai nghiệp vụ |
| [APIPilot, 2026](https://arxiv.org/abs/2608.17546) | 5xx, lệch spec, mã không khai báo | Chạy để xác nhận phụ thuộc | Có chuỗi. Bài tự nêu đây không phải bằng chứng đúng nghiệp vụ | Oracle nghiệp vụ |
| [AGORA+, 2025](https://doi.org/10.1145/3726524) | Response quan sát được | Không dùng LLM; chuyên gia xác nhận invariant | Không thấy | Học từ hệ thống đang chạy. Ưu tiên hóa invariant được nêu là hướng mở |
| [RBCTest](https://arxiv.org/abs/2504.17287), [SATORI](https://arxiv.org/abs/2508.16318) | Spec | RBCTest: LLM tự xác nhận lại và đối chiếu ví dụ trong spec | Không, chỉ trong một operation | Trạng thái qua nhiều request |
| [LogiAgent, 2025](https://arxiv.org/abs/2503.15079) | Tài liệu và kiến thức chung của LLM | LLM chấm, người lọc sau | Có, bằng ngôn ngữ tự nhiên | 115/349 báo cáo là báo nhầm (33%) |
| [ARMeta, 2026](https://arxiv.org/abs/2605.28321) | Quan hệ metamorphic từ spec | Đối chiếu spec, người đọc trace sau | Một phần | 21% và 43% ca FAIL là báo nhầm, tính từ bảng của bài |
| [MASTOR, 2026](https://arxiv.org/abs/2606.10465) | Mã nguồn Java | Đối chiếu bằng chứng trong mã | Có, năm kiểu | Cần mã nguồn; bài tự nêu không thấy yêu cầu mà mã không phản ánh |
| [RESTOR, ISSTA 2026](https://arxiv.org/abs/2607.23963) | Một response đã ghi | Phạt assertion FAIL trên response gốc; thưởng khi phân biệt được mẫu sai | Không thấy | Response gốc được coi là đúng; mỗi oracle chỉ từ một response |
| [Sahin và Arcuri, 2026](https://arxiv.org/abs/2608.16239) | Chuẩn HTTP | Không dùng LLM | Có chuỗi, chỉ quy tắc HTTP chung | Quy tắc riêng của miền |
| [Story-based fuzzing, 2026](https://arxiv.org/abs/2611.01173) | Người phân tích viết story và invariant | Không áp dụng | Có, đúng miền | Người phải tự mô hình hóa; công sức chỉ ước lượng lại sau |
| [FDRRestTest, ESEM 2026](https://doi.org/10.4230/LIPIcs.ESEM.2026.20) | Năm nhóm oracle cố định | Không phải trọng tâm | Có, dạng chung như ghi rồi đọc | 96/120 phát hiện lấy mẫu được xác nhận; quy tắc riêng của miền |

[RESTestBench](https://arxiv.org/abs/2604.25862) bổ sung một cảnh báo quan trọng: khi LLM chỉnh test theo một API đang có lỗi, test có thể thích nghi với chính lỗi đó, nhất là khi yêu cầu mơ hồ.

### Bốn research gap

| Gap | Nội dung | Căn cứ |
|---|---|---|
| **G1. Mâu thuẫn giữa đề xuất và hệ thống** | Chưa thấy cách xử lý có hệ thống khi oracle do LLM đề xuất mâu thuẫn với API đang chạy: ai sai, và quyết định thế nào? | RESTOR nghiêng về response đã ghi. LogiAgent và ARMeta báo lỗi trước, người lọc sau. RESTestBench cho thấy tin hệ thống có lỗi gây hại. |
| **G2. Oracle nghiệp vụ nhiều bước, chạy được, chỉ từ spec** | Mỗi công trình thường thiếu một trong ba: nhiều bước, đúng miền, hoặc phép kiểm máy chạy được mà không cần mã nguồn. | Các dòng LogiAgent, MASTOR, Sahin và Arcuri, RBCTest. |
| **G3. Đo sức phân biệt của oracle trước khi đưa người duyệt** | Đột biến thường dùng để **chấm** phương pháp sau cùng. RESTOR dùng khi huấn luyện, SpecFuzzer dùng để gom assertion Java. Chưa thấy áp dụng cho chuỗi REST trước bước duyệt. | [Balestra và cộng sự, 2026](https://arxiv.org/abs/2604.10761), RESTOR. |
| **G4. Hiệu quả trên mỗi phút của người** | Công duyệt hiếm khi là biến được đo. AGORA+ ghi nhận đa số invariant xác nhận được "within seconds", nhưng đó là nhận xét, không phải thí nghiệm. | AGORA+, LogiAgent, RBCTest, ARMeta. |

**Không phải research gap, chỉ là phần tool còn thiếu:** ca ID không tồn tại, schema `allOf`, đồ thị phụ thuộc, chuỗi tạo → đọc → xóa. Nhiều công cụ đã làm được. Nhóm nên bổ sung nhưng không nên trình bày là đóng góp mới.

Các gap này đúng trong phạm vi những bài đã đọc, không phải tuyên bố "chưa ai làm".

## 4. Phương pháp đề xuất

**Ý tưởng:** *LLM đề xuất, chạy thử cung cấp bằng chứng, người quyết định điều gì là đúng.* Không bước nào được phép biến "API đang làm vậy" thành "API phải làm vậy".

```mermaid
flowchart LR
  S[OpenAPI và yêu cầu nếu có] --> R[Luật sinh nghĩa vụ]
  S --> L[LLM đề xuất nghĩa vụ]
  R --> G1[Cổng 1: đúng dạng, có nguồn]
  L --> G1
  G1 --> G2[Cổng 2: chạy trên API hiện tại]
  G2 --> G3[Cổng 3: đột biến trace]
  G3 --> H[Gom nhóm, xếp hạng, người duyệt]
  H --> T[Bộ test và hồi quy]
  G2 -. thiếu dữ liệu, chưa kích hoạt .-> L
```

### 4.1. Nghĩa vụ kiểm thử

Mỗi nghĩa vụ gồm chuỗi request, các phép kiểm trong một ngôn ngữ nhỏ (không chạy mã do LLM viết), và **mức bằng chứng**:

| Mức | Nghĩa | Ví dụ QAirline |
|---|---|---|
| `explicit` | Spec nói rõ, kèm trích dẫn đúng nguyên văn | Số passenger phải bằng `passengerCount` |
| `structural` | Suy từ cấu trúc API | Tạo rồi đọc lại phải khớp |
| `hypothesis` | Quy tắc hợp lý nhưng spec không nói | Hủy booking thì hoàn ghế |

### 4.2. Hai nguồn đề xuất bổ sung nhau

- **Luật** lo phần có khuôn mẫu: ràng buộc schema, ID không tồn tại, ghi rồi đọc lại, xóa rồi đọc lại, và **request thất bại không được đổi trạng thái**.
- **LLM** lo phần cần hiểu nghĩa: quan hệ giữa các trường, công thức giá, biến động ghế, tính duy nhất. LLM được đọc mô tả operation và schema response.

### 4.3. Ba cổng sàng

1. **Đúng dạng và có nguồn.** Operation và đường dẫn dữ liệu phải tồn tại; trích dẫn phải khớp nguyên văn. Sai thì loại.
2. **Chạy hai lần trên API hiện tại**, reset dữ liệu trước mỗi nghĩa vụ. Kết quả là *phù hợp*, *mâu thuẫn* hoặc *chưa chạy được*. Mâu thuẫn **không bị loại**.
3. **Đột biến trace.** Đổi từng giá trị trong response đã ghi rồi chấm lại. Phép kiểm không bao giờ FAIL là phép kiểm rỗng và bị loại. Phép kiểm chỉ nhạy với status được gắn nhãn yếu.

### 4.4. Người duyệt theo nhóm quy tắc

Gom các nghĩa vụ cùng ý, rồi hỏi theo thứ tự:

| Thứ tự | Nhóm | Câu hỏi |
|---|---|---|
| 1 | Mâu thuẫn, `explicit` | API có sai so với spec không? |
| 2 | Mâu thuẫn, `hypothesis` | Đây có phải quy tắc của hệ thống không? |
| 3 | Mâu thuẫn, `structural` | Spec thiếu, dữ liệu sai, hay API sai? |
| 4 | Phù hợp, nhạy với nội dung response | Có giữ làm test hồi quy không? |
| 5 | Phù hợp, chỉ nhạy với status | Duyệt nhanh theo lô |

Tool ghi thời gian và lý do từng quyết định. Chỉ nghĩa vụ được duyệt mới tạo verdict chính thức.

### 4.5. Phản hồi theo tầng bị mất

- Chưa chạy được: sửa dữ liệu hoặc thêm bước chuẩn bị.
- Chạy được nhưng chưa kích hoạt, ví dụ tìm kiếm trả danh sách rỗng: tìm dữ liệu khác.
- Phép kiểm yếu: đề xuất thêm điểm quan sát.
- **Mâu thuẫn: không cho LLM sửa phép kiểm để thành PASS.** Đây là cách tránh vấn đề RESTestBench đã nêu.

### 4.6. Kế thừa và phần của nhóm

| Thành phần | Nguồn |
|---|---|
| Sinh ca theo schema, kiểm intent, duyệt có phiên bản, hồi quy | Tool hiện tại |
| Khai thác mô tả bằng LLM | RESTGPT, RBCTest |
| Chuỗi theo phụ thuộc | KAT, APIPilot |
| Kiểm ghi/xóa rồi đọc lại | FDRRestTest, Sahin và Arcuri |
| Đột biến response | AGORA+, SATORI, RESTOR |
| **Phần nhóm đề xuất** | Dùng mức bằng chứng để định tuyến mâu thuẫn (G1); đột biến trace nhiều bước làm cổng trước khi duyệt (G3); đo lỗi xác nhận trên mỗi phút duyệt (G4) |

## 5. Thử nghiệm sơ bộ

**Cách làm.** Ba lượt Claude Sonnet độc lập chỉ được giao file OpenAPI và mô tả định dạng, mỗi lượt đề xuất 36–39 nghĩa vụ (tổng 111). Tất cả chạy trên QAirline cô lập của dự án với 12 lỗi: 3 lỗi có sẵn và 9 lỗi viết thêm, cố định trước khi xem đề xuất.

### 5.1. Kết quả trên API hiện tại

| Kết quả | `explicit` | `structural` | `hypothesis` | Tổng |
|---|---:|---:|---:|---:|
| Phù hợp | 25 | 21 | 35 | 81 |
| Mâu thuẫn | 14 | 6 | 9 | 29 |
| Chưa chạy được | 0 | 0 | 1 | 1 |

Hai lượt chạy lại cho verdict giống hệt nhau. 29 mâu thuẫn gom lại còn **10 câu hỏi** cho người duyệt:

| Phân loại của tôi | Số ca | Nội dung |
|---|---:|---|
| Sai lệch thật | 15 | Lộ hash mật khẩu (5); tham chiếu không tồn tại trả 500 (7); chấp nhận giá vé âm (2); enum sai trả 500 (1) |
| Quy tắc cần người quyết định | 8 | Mã chuyến bay trùng (3); hai sân bay giống nhau (3); xóa sân bay đang dùng (2) |
| Spec lệch với response đã populate | 3 | Đọc lại booking |
| Dữ liệu thử sai | 3 | Loại máy bay "Wide Body" không có trong dữ liệu mẫu |

Cả 14 mâu thuẫn `explicit` là sai lệch thật, còn 8/9 mâu thuẫn `hypothesis` cần người quyết định. Đây là lý do đề xuất dùng mức bằng chứng để xếp hạng.

### 5.2. Kết quả trên 12 lỗi cài

| Cách chấm trên cùng request | Lượt 1 | Lượt 2 | Lượt 3 | Gộp |
|---|---:|---:|---:|---:|
| Chỉ status | 2 | 2 | 3 | 3/12 |
| Toàn bộ phép kiểm | 8 | 8 | 8 | 9/12 |

Ba lỗi bị sót, mỗi lỗi chỉ ra một việc cần làm:

- `passenger-shape`: không có nghĩa vụ nào gọi operation này. Contract oracle của M4 đã bắt được.
- `update-aircraft-lost`: cũng không có nghĩa vụ nào. Mẫu luật "sửa rồi đọc lại" bắt được khi tôi thử riêng.
- `search-wrong-destination`: có gọi, nhưng dữ liệu trả danh sách rỗng hoặc request bị từ chối nên lỗi không kích hoạt.

### 5.3. Cổng đột biến và độ phủ

- Trong 81 nghĩa vụ phù hợp, 46 nhạy với nội dung response, 35 chỉ nhạy với status, không có phép kiểm rỗng. Cả ba phép kiểm rỗng tôi cài thử đều bị phát hiện. Vì LLM không tạo ra phép kiểm rỗng nào ở đây, **lợi ích của cổng này chưa được chứng minh**.
- Trong 25 nghĩa vụ benchmark mà generator hiện tại không chạm tới, 17 thuộc loại ID không tồn tại, hợp với luật. Gộp ba lượt, LLM chạm tới 7/8 nghĩa vụ còn lại, trong đó `unknown_type` là nhờ dữ liệu sai. Phần còn thiếu là tính nguyên tử khi chuyển chuyến bay.

### 5.4. Điều thử nghiệm này không chứng minh

- **Có gợi ý trong đầu vào.** Spec tự nhắc tới password hash. File định dạng có ví dụ "mượn sách làm giảm số bản", tương tự quy tắc trừ ghế.
- Chỉ một API, một model, ba lượt. Chín lỗi do tôi viết sau khi đọc controller. Phân loại mâu thuẫn và đối chiếu 25 nghĩa vụ do một mình tôi làm.
- Chưa so với tool khác, chưa đo thời gian người duyệt. Lỗi được tính là phát hiện với giả định người duyệt chấp nhận nghĩa vụ.

Tái lập từ `tool/backend` (cần Docker), chạy `control` trước:

```bash
PYTHONPATH=. python ../experiments/obligation-pilot/harness.py 8 control
```

```bash
PYTHONPATH=. python ../experiments/obligation-pilot/harness.py 2 booking-price cancel-seats no-seat-hold
```

Đề xuất gốc, danh sách lỗi và [kết quả tóm tắt](../../tool/experiments/obligation-pilot/results-summary.json) nằm trong `tool/experiments/obligation-pilot`.

## 6. Cách kiểm chứng phương pháp

Dùng metric và cỡ mẫu của báo cáo 06: ít nhất 30 lỗi, 10 lượt cho mỗi nhánh LLM, thêm ít nhất hai API.

| Câu hỏi | So sánh | Đo | Khi nào giả thuyết bị bác bỏ |
|---|---|---|---|
| **RQ1.** LLM có thêm giá trị ngoài luật mạnh? | Luật; LLM; luật + LLM | FDR ở cùng số request | Luật + LLM không hơn luật quá ngưỡng đã chốt |
| **RQ2.** Xử lý mâu thuẫn thế nào là tốt? | Loại ca mâu thuẫn; tự báo lỗi; chuyển người duyệt | Lỗi thật giữ được, tỷ lệ báo nhầm | Chuyển người duyệt không giữ thêm lỗi, hoặc báo nhầm không giảm so với tự báo |
| **RQ3.** Cổng đột biến có ích? | Có và không có cổng | Số ca phải duyệt, lỗi bị mất | Không giảm số ca, hoặc làm mất lỗi |
| **RQ4.** Xếp hạng có tiết kiệm công? | Theo mục 4.4; ngẫu nhiên | Lỗi xác nhận trên mỗi 10 phút duyệt | Không hơn ngẫu nhiên |

RQ2 nên là câu hỏi trung tâm: gắn trực tiếp với G1, ít phụ thuộc vào model và đã có tín hiệu ban đầu.

## 7. Thứ tự xây dựng

| Bước | Việc | Điều kiện xong |
|---|---|---|
| 1 | Củng cố luật: `allOf`, ID không tồn tại, sửa/xóa rồi đọc lại, thất bại không đổi trạng thái | Bắt được `passenger-shape`, `update-aircraft-lost` và booking mồ côi |
| 2 | Định dạng nghĩa vụ và bộ chấm, thay thế quy tắc viết tay | Chạy lại được ba lượt đề xuất đã lưu với cùng verdict |
| 3 | LLM đề xuất nghĩa vụ, cổng 1 và 2 | Mâu thuẫn hiển thị kèm bằng chứng, không bị tự loại |
| 4 | Gom nhóm, màn hình duyệt, ghi thời gian | Đo được phút duyệt cho mỗi quy tắc |
| 5 | Cổng đột biến và phản hồi theo tầng | Trả lời được RQ3 |
| 6 | Thực nghiệm RQ1–RQ4 | Có bảng kết quả, kể cả khi giả thuyết bị bác bỏ |

Nếu thiếu thời gian, dừng sau bước 4 vẫn trả lời được RQ1, RQ2 và RQ4. Phần nên bỏ trước là cổng đột biến, vì bằng chứng cho nó đang yếu nhất.

## 8. Giới hạn của phần khảo sát

- Phần lớn bài được đọc qua công cụ trích văn bản. Đọc gần đủ phần phương pháp và giới hạn: FDRRestTest, LogiAgent, ARMeta, MASTOR, RESTestBench, APIPilot. Đọc một phần: KAT, AutoRestTest, LlamaRestTest, RBCTest, SATORI, AGORA+, RESTOR, Sahin và Arcuri, story-based fuzzing, Balestra và cộng sự.
- "Không thấy" trong bảng nghĩa là không thấy trong phần đã đọc. Cần đối chiếu bản gốc trước khi đưa vào báo cáo nộp.
- Đây là khảo sát có chọn lọc, không phải tổng quan hệ thống.
