# Đánh giá phương pháp, khảo sát công trình gần đây và thiết kế metric

Ngày đo và khảo sát: **2026-12-30**. Số đo lấy trên source đang làm việc, gồm cả các thay đổi generator chưa commit. Tài liệu này nối tiếp [báo cáo phương pháp](05-current-test-generation-method-report.md) và [năm paper nền tảng](02-five-papers.md).

## 1. Kết luận chính

Tool chạy ra kết quả nhưng chưa nói lên điều gì vì ba nguyên nhân đo được, và chỉ một trong số đó là thiếu metric.

1. **Oracle quá yếu.** Trên các trace đã lưu của ba bản cài lỗi, assertion mà sản phẩm cho duyệt phát hiện **0/3 lỗi**. Tool cũng đã làm `createPassenger` trả HTTP 500 với dữ liệu sai ở 2/3 lượt chạy, nhưng chỉ ghi `UNKNOWN` và danh sách lỗi để trống.
2. **Thiết kế so sánh hiện tại khó cho thấy lợi ích của LLM/Agent.** LLM chỉ được chọn trong danh sách mục tiêu do luật tạo ra. Dù ngân sách lớn đến đâu, không chế độ nào vượt ra ngoài tập mục tiêu đó. Trong luồng sản phẩm, LLM chỉ được đề xuất dữ liệu cho 20/185 mục tiêu.
3. **Metric hiện tại không phân biệt được tool tốt với tool vô dụng.** Theo nhãn nháp, một tool luôn trả `PASS` đạt accuracy **96,1%**, trong khi oracle của sản phẩm đạt 61,8%.

Đề xuất: lấy **tỷ lệ phát hiện lỗi đã xác nhận, có trừ đối chứng, ở cùng ngân sách** làm metric chính. Đi kèm là một phễu bốn tầng cho biết lỗi bị bỏ sót ở khâu nào. Trước khi so với LLM cần sửa hai điểm yếu của baseline (mục 6), nếu không phần cải thiện sẽ bị ghi nhầm công cho LLM.

## 2. Số đo hiện trạng

Các số dưới đây tái lập được bằng [measure_method.py](../../tool/backend/scripts/measure_method.py), không gửi HTTP và không gọi model:

```bash
python -m scripts.measure_method --reference ../data/m4-reference-181ad9af/reference-review --faults ../data/m4-faults-50cad8a7/verification.json
```

> **Phạm vi:** cả 76 nghĩa vụ core và ba lỗi cài vẫn ở trạng thái `draft`. Đây là số đo **giới hạn năng lực** để chẩn đoán, chưa phải điểm chính thức.

| Phép đo | Kết quả | Ý nghĩa |
|---|---:|---|
| Mục tiêu sinh từ 48 operation | 185 (48 hợp lệ, 134 không hợp lệ, 3 biên) | Rất ít ca biên vì spec QAirline có ít ràng buộc số và độ dài |
| Sẵn sàng / cần đầu vào / không hỗ trợ | 91 / 83 / 11 | 45% mục tiêu phải chờ tester điền dữ liệu |
| Nghĩa vụ core có ca chạm tới | tối đa **51/76** (67%) | Cận trên, giả sử mọi fixture và ID đều đúng |
| Nghĩa vụ vừa chạm tới, vừa chấm được đầy đủ bằng assertion sản phẩm | tối đa **21/76** (28%) | Khoảng cách 51 → 21 là phần mất ở oracle |
| Schema response 2xx có thể duyệt thành assertion | **17/45** | 28 schema bị từ chối vì chứa `allOf`, `format` hoặc `pattern` |
| Nghĩa vụ chạm tới ở ngân sách 50 | breadth 39, depth 24–26 | Breadth tốt hơn trên catalog này vì 34/76 nghĩa vụ là ca hợp lệ |
| Khác biệt giữa các seed 7, 13, 29 | 0–2 nghĩa vụ | Seed của schema-only gần như không tạo biến thiên |

**Hai oracle hiện có, chấm trên 76 trace tham chiếu** (73 trace khớp và 3 trace lệch expected nháp):

| Oracle | Trace lệch: bắt được / `UNKNOWN` / bỏ sót | Trace khớp: `PASS` / `UNKNOWN` / báo nhầm | Lỗi cài phát hiện | FAIL trên bản đối chứng |
|---|---:|---:|---:|---:|
| Sản phẩm V2, với review tốt nhất có thể | 0 / 2 / 1 | 47 / 26 / 0 | 0/3 | 0 |
| Contract oracle M4 | 1 / 1 / 1 | 31 / 37 / 5 | 1/3 (`passenger-shape`) | 2 |
| Tool giả luôn trả `PASS` | 0 / 0 / 3 | 73 / 0 / 0 | 0/3 | 0 |

Năm lần "báo nhầm" của oracle M4 là sai khác thật giữa spec và response đã `populate`. Benchmark đã ghi chúng là `contract_gap`, nhưng spec không có `x-contract-gaps` nên engine không biết. Cách xử lý là sửa spec hoặc khai báo gap.

## 3. Đánh giá phương pháp theo từng hướng

| Hướng | Điểm mạnh | Điểm yếu và bằng chứng |
|---|---|---|
| **Chọn mục tiêu** | Tái lập được, giải thích được. Breadth chạm đủ 48 operation trong 48 ca. | Danh sách mục tiêu đóng. Không có loại "tài nguyên không tồn tại", bỏ sót 17/76 nghĩa vụ. Cũng không có ca trùng khóa, quan hệ giữa các trường, hết chỗ hay sai mật khẩu. |
| **Sinh dữ liệu** | Mỗi ca chỉ vi phạm một ràng buộc, nên khi FAIL dễ tìm nguyên nhân. | "Hợp lệ" mới là hợp lệ theo schema. Ca hợp lệ của `createFlight` có giờ đến **bằng** giờ đi, và controller trả 400 cho trường hợp này. |
| **Kiểm tra intent** | Chặn được nhiều request sinh sai. | Generator tự kiểm bằng chính spec đã dùng để sinh, nên tỷ lệ qua kiểm không phải bằng chứng độc lập về độ đúng. |
| **Oracle** | Có nguồn gốc, có người duyệt, không để LLM tự phán. `UNKNOWN` trung thực hơn `PASS` bừa. | Sản phẩm chỉ kiểm status, content type và schema, nên không thấy sai giá hay thiếu hoàn ghế. HTTP 500 có ghi trong spec được coi là khớp hợp đồng. |
| **Trạng thái và phụ thuộc** | Engine cũ đã có executor cho chuỗi cấu hình sẵn. | Luồng sản phẩm chỉ chạy ca đơn request. Đây là nơi chứa các lỗi nghiệp vụ như hoàn ghế. |
| **LLM/Agent** | Được rào chắn tốt: không sửa oracle, không đổi ID, không phá ca không hợp lệ. | Rào chắn cũng loại LLM khỏi nơi nó có thể tạo giá trị: đề xuất mục tiêu mới, quan hệ giữa các trường, quy tắc nghiệp vụ. |
| **Công sức tester** | Bản duyệt có phiên bản, dùng lại được khi hồi quy. | Mỗi ca cần duyệt expected riêng, 83 ca còn cần dữ liệu. Chưa đo thời gian, nên chưa thể nói "giảm công sức". |
| **Hồi quy** | Ghim phiên bản ca và assertion. Đây là phần đã được chứng minh tốt nhất. | Mới chứng minh trên fixture nhỏ. Chưa đo tỷ lệ verdict đổi khi hệ thống không đổi. |
| **Thực nghiệm** | Tách generator khỏi đáp án, trả `null` khi thiếu nhãn. | 0 nhãn được duyệt, 3 lỗi cài, 6 ca/lượt, 3 operation. Sáu lượt LLM chưa chạy. |

**Đánh giá chung:** phương pháp mạnh về tính tái lập và truy vết, trung bình về sinh ca theo hợp đồng, yếu về oracle và hành vi có trạng thái.

## 4. Các công trình gần đây tiếp cận thế nào

Dấu † nghĩa là số liệu lấy từ bản tóm tắt tự động của toàn văn. Cần đối chiếu bảng gốc trước khi trích vào báo cáo nộp.

| Công trình | Cách tiếp cận | Cách đánh giá | Bài học cho đề tài |
|---|---|---|---|
| [Kim et al., ISSTA 2022](https://arxiv.org/abs/2204.08348) | So sánh 10 tool trên 20 dịch vụ | Độ phủ code, lỗi 500 gộp theo stack trace; 1 giờ, 10 lần lặp | Phải gộp lỗi trùng. Xử lý phụ thuộc giữa operation là điểm then chốt. |
| [WFC/WFD, 2025](https://arxiv.org/abs/2509.01612) | Bộ 36 API cùng danh mục loại lỗi chuẩn | 6 tool, 1 giờ, 10 lần lặp; Friedman, Mann–Whitney, Â12 | Chỉ đếm 500 cho góc nhìn hạn chế. Lỗi do từng tool tự báo cáo không so được với nhau. |
| [SATORI, ASE 2025](https://arxiv.org/abs/2508.16318) | LLM suy ra oracle từ OpenAPI, không cần chạy API | 10.645 oracle gán nhãn tay; precision, recall, F1. F1 74,3% so với 69,3% của AGORA+ | Oracle phải được chấm **riêng**, bằng precision và recall. |
| [RBCTest](https://arxiv.org/abs/2504.17287) | LLM khai phá ràng buộc response, có bước xác nhận và kiểm bằng ví dụ | Precision khai phá 85,1–93,6%; 46 sai lệch trên 19 API | Cho LLM đề xuất rule rồi kiểm lại là hướng khả thi cho P5. |
| [LogiAgent, 2025](https://arxiv.org/abs/2503.15079) | Ba agent: sinh kịch bản, chạy, phán xét nghiệp vụ | Hai chuyên gia xác nhận 234/349 báo cáo† | Khoảng 1/3 báo cáo là báo nhầm, nên phải đo báo nhầm khi LLM làm oracle. |
| [MASTOR, 2026](https://arxiv.org/abs/2606.10465) | Đa agent sinh oracle từ mã nguồn | Mutation score trung bình 75,4%†, so với một prompt và SATORI | Mutation đo được sức mạnh của oracle. |
| [RESTestBench, 2026](https://arxiv.org/abs/2604.25862) | Benchmark cho test do LLM sinh từ yêu cầu bằng lời | 3 dịch vụ, 106 yêu cầu, 228 mutation gắn với yêu cầu | Sát đề tài nhất. Mỗi nghĩa vụ nên có lỗi cài tương ứng. Tinh chỉnh test trên hệ thống **đang lỗi** có thể làm mất lợi ích của feedback. |
| [APIPilot, 2026](https://arxiv.org/abs/2608.17546) | LLM đề xuất phụ thuộc, chạy thật để xác nhận, rồi dựng chuỗi bằng thuật toán | 16 dịch vụ; 92,3% operation, 88,1% chuỗi chạy thành công | Mẫu "LLM đề xuất, thực thi xác nhận" hợp với triết lý của tool và là hướng cho P4. |
| [FDRRestTest, ESEM 2026](https://doi.org/10.4230/LIPIcs.ESEM.2026.20) | Vòng phản hồi gồm phụ thuộc động, sửa lỗi request, 5 oracle, lập lịch | 12 dịch vụ, 10 lần lặp, ablation; 96/120 phát hiện mẫu là lỗi thật, κ = 0,78 | Bỏ oracle làm giảm 48–52% hiệu suất, **ảnh hưởng lớn nhất** trong mọi thành phần. |
| [ARMeta, 2026](https://arxiv.org/abs/2605.28321) | Đa agent sinh quan hệ metamorphic | Tách ca FAIL thành đúng và báo nhầm; tỷ lệ đúng 78,6% và 56,9%† | Quan hệ metamorphic giúp chấm khi thiếu expected, ví dụ tạo rồi hủy thì số ghế về như cũ. |
| [Log Coverage, EASE 2026](https://arxiv.org/abs/2604.07073) | So EvoMaster, hai LLM và test viết tay | Số mẫu log khác nhau, 10 lần sinh | Phải báo hiệu quả theo số test: LLM tốt nhất phủ nhiều hơn nhưng cũng sinh nhiều test hơn hẳn. |

**Bốn xu hướng rút ra:**

1. Trọng tâm chuyển từ "gọi được nhiều API" sang **oracle**. Kết quả ablation của FDRRestTest trùng với chẩn đoán ở mục 2.
2. LLM thường làm bước **đề xuất**, còn thực thi hoặc luật làm bước **xác nhận**. Kiến trúc của nhóm đi đúng hướng, nhưng phạm vi đề xuất đang quá hẹp.
3. Đánh giá thuyết phục dùng **lỗi có đáp án**, chẳng hạn mutation hoặc xác nhận thủ công. Đếm testcase hay lỗi 500 là chưa đủ.
4. Mười lần lặp là mức thường gặp ở các nghiên cứu so sánh trên. Vẫn có bài LLM chỉ lặp ba lần, và RESTestBench tự nêu đó là hạn chế†.

**Khoảng trống phù hợp với nhóm:** đo xem LLM đóng góp ở **khâu nào** (mục tiêu, dữ liệu hay oracle) khi mọi đề xuất đều phải qua kiểm chứng và có tính công duyệt của người. Trong các bài đã đọc, tôi chưa thấy bài nào báo cáo đủ cả ba khâu cùng công duyệt. Đây là nhận định trong phạm vi khảo sát này, chưa phải tuyên bố về tính mới. Phân tích gap đầy đủ hơn nằm ở [báo cáo 07](07-research-gap-and-proposed-method.md).

## 5. Bộ metric đề xuất

### 5.1. Vì sao năm metric hiện tại chưa đủ

| Metric hiện tại | Vấn đề |
|---|---|
| API Endpoint Coverage | Một ca hợp lệ là đủ tính một operation. Schema-only có ca hợp lệ cho cả 34 operation core, nên metric này dễ chạm trần và không còn chỗ để phân biệt các phương pháp. |
| Test Case Validity | Bộ chấm chỉ đối chiếu được ca hợp lệ, thiếu trường và enum. 83/185 mục tiêu (sai kiểu và biên) không chấm được. |
| Response Validation Accuracy | Lớp PASS chiếm 96%, nên tool luôn trả `PASS` đạt điểm cao. Không tách bỏ sót với báo nhầm. |
| Defect Detection Rate | Mới có 3 lỗi. Bằng chứng nối tay, không trừ các FAIL vốn có trên bản đối chứng. |
| Testing Time | Không gắn với kết quả đạt được, thiếu thời gian của tester và token. |

### 5.2. Metric chính: tỷ lệ phát hiện lỗi có đối chứng (FDR@B)

```text
FDR@B = số lỗi bị phát hiện với ngân sách B request / số lỗi đã xác nhận là có mặt
```

Một lỗi được tính là **bị phát hiện** khi có đủ ba điều kiện:

- cùng một ca và cùng một assertion cho PASS trên bản đối chứng và FAIL trên bản cài lỗi;
- assertion đó liên quan đến hành vi bị cài lỗi;
- kết quả lặp lại được sau khi reset dữ liệu.

FAIL có sẵn trên bản đối chứng không được tính. Mọi request đều trừ vào B, kể cả setup và cleanup. Báo cáo B = 50, 100 và 200.

### 5.3. Phễu chẩn đoán: lỗi bị mất ở tầng nào

Mỗi nghĩa vụ hoặc lỗi đi qua bốn tầng. Tỷ lệ còn lại sau từng tầng chỉ ra chỗ cần sửa.

| Tầng | Câu hỏi | Công thức | Hiện tại (cận trên, nhãn nháp) |
|---|---|---|---:|
| **1. Chạm** | Có ca nào nhắm đúng hành vi không? | Nghĩa vụ có ca khớp / nghĩa vụ đã duyệt | 51/76 |
| **2. Kích hoạt** | Request có chạy thật với đúng điều kiện không? | Nghĩa vụ có trace đủ bằng chứng / nghĩa vụ đã duyệt | Chưa đo |
| **3. Chấm được** | Assertion có đủ khả năng kết luận không? | Nghĩa vụ có verdict PASS hoặc FAIL / nghĩa vụ đã duyệt | ≤ 21/76 |
| **4. Phát hiện** | Khi có lỗi, assertion có FAIL không? | FDR@B | 0/3 |

Ví dụ với lỗi "hủy vé không hoàn ghế": tool có ca xóa booking nên qua tầng 1. Khi điền ID thật, ca chạy được nên qua tầng 2. Assertion chỉ kiểm status và schema, không đọc lại số ghế, nên dừng ở tầng 3. Phễu cho biết cần thêm oracle trạng thái, không cần sinh thêm ca.

### 5.4. Metric phụ

| Metric | Công thức | Ngăn cách "ăn gian" nào |
|---|---|---|
| **Độ phủ nghĩa vụ**, tách theo nhóm | Đã xác minh / đã duyệt, riêng cho hợp lệ, không hợp lệ, biên, trạng thái, bảo mật | Dồn ca vào nhóm dễ |
| **Độ đúng ý định** | Ca đúng mục đích theo người chấm độc lập / ca lấy mẫu. Với ca hợp lệ, thêm tỷ lệ nhận 2xx trên bản đối chứng | Generator tự chấm mình |
| **Độ nhạy của oracle** | FAIL đúng / mọi trace thật sự sai (`UNKNOWN` tính là không bắt được) | Luôn trả `PASS` |
| **Tỷ lệ báo nhầm** | FAIL sai / mọi trace thật sự đúng | Luôn trả `FAIL` |
| **Tỷ lệ bỏ chấm** | `UNKNOWN` / mọi trace có nhãn | Né ca khó để giữ precision |
| **Độ chính xác của phát hiện** | Lỗi thật sau khi gộp trùng / lỗi tool báo cáo sau khi gộp trùng | Báo thật nhiều lỗi |
| **Độ ổn định** | Ca đổi verdict khi chạy lại trên cùng bản và cùng dữ liệu / tổng số ca | Kết quả may rủi |
| **Chi phí mỗi lỗi** | Phút tester, token, USD, số request / số lỗi phát hiện đúng | Đổi chi phí lớn lấy cải thiện nhỏ |
| **Đóng góp riêng của LLM** | Lỗi và nghĩa vụ chỉ LLM/Agent tìm được, cùng phần chỉ schema-only tìm được | Hai tổng số bằng nhau che mất khác biệt |

Thay accuracy bằng **balanced accuracy** = (độ nhạy + tỷ lệ PASS đúng) / 2. Tool luôn trả `PASS` khi đó chỉ được 50%. Luôn kèm bảng nhầm lẫn 2×3 (đúng/sai × PASS/FAIL/`UNKNOWN`).

HTTP 500 với request không hợp lệ cần một nhóm riêng là **ứng viên lỗi độ bền**, kể cả khi spec có ghi 500.

### 5.5. Kiểm tra chính bộ metric

Trước khi chấm tool thật, chấm năm tool giả. Nếu metric không xếp chúng ở mức thấp thì metric đó sai.

| Tool giả | Kết quả phải thấy |
|---|---|
| Luôn trả `PASS` | FDR = 0, balanced accuracy = 50% |
| Luôn trả `FAIL` | FDR = 0 vì đối chứng cũng FAIL, báo nhầm = 100% |
| Chỉ kiểm status | Không bắt được `booking-price`, `cancel-seats`, `passenger-shape` |
| Lặp một ca 50 lần | Độ phủ nghĩa vụ không tăng so với chạy một lần |
| Luôn trả `UNKNOWN` | Bỏ chấm = 100%, độ nhạy = 0 |

## 6. Thiết kế thực nghiệm

### 6.1. Củng cố baseline trước

Hai việc sau giải được bằng luật, không cần LLM. Theo ước tính từ catalog, chúng nâng cận trên của số nghĩa vụ chấm được từ **21 lên 64/76**:

1. Cho assertion schema của sản phẩm hỗ trợ `allOf`, `format`, `pattern`: 21 → 47.
2. Thêm loại mục tiêu "ID đúng định dạng nhưng không tồn tại": thêm 17 nghĩa vụ, 47 → 64.

Nếu bỏ qua bước này rồi cho LLM sinh ca "ID không tồn tại", LLM sẽ có vẻ tốt hơn nhiều trong khi một luật đơn giản cũng làm được. Sau khi sửa, còn **12 nghĩa vụ** liên quan đến trạng thái, quan hệ giữa các trường, dữ liệu đã có và bảo mật. Đó mới là chỗ LLM/Agent cần chứng minh giá trị. Mười hai là quá ít để so sánh, nên cần bổ sung nghĩa vụ nghiệp vụ.

### 6.2. Câu hỏi và các nhánh so sánh

| Câu hỏi | So sánh | Metric quyết định |
|---|---|---|
| RQ1. Sinh ca có trúng hành vi cần kiểm không? | Ngẫu nhiên, schema-only, LLM một lượt, Agent | Độ phủ nghĩa vụ@B, độ đúng ý định |
| RQ2. Oracle chấm đáng tin không? | Status; + schema; + rule nghiệp vụ, trên **cùng một tập trace** | Độ nhạy, báo nhầm, bỏ chấm |
| RQ3. Có phát hiện lỗi thật không? | Mọi nhánh, dùng **cùng một oracle** | FDR@B |
| RQ4. Feedback có tạo thêm giá trị không? | Agent có feedback và Agent bị tắt feedback | Chênh lệch FDR, đóng góp riêng |
| RQ5. Có đáng chi phí không? | Schema-only, LLM, Agent, bộ ca thủ công | Phút tester và USD trên mỗi lỗi |

Nguyên tắc: tách generator khỏi oracle. Nếu mỗi nhánh dùng oracle riêng thì không biết phần hơn đến từ đâu. Nên thêm một tool ngoài như Schemathesis hoặc EvoMaster black-box, chấm trace của nó bằng cùng oracle.

Để RQ1 và RQ4 có ý nghĩa, nhánh LLM/Agent phải được **đề xuất mục tiêu mới** theo một cấu trúc hữu hạn, chẳng hạn quan hệ giữa hai trường hoặc chuỗi tạo → hủy → đọc lại. Mỗi đề xuất vẫn phải qua kiểm tra bằng luật.

### 6.3. Dữ liệu và nhãn

- **Nhãn nghĩa vụ:** hai người duyệt độc lập, không phải người viết generator. Báo Cohen's κ rồi hòa giải phần lệch. Bắt đầu từ 64 nghĩa vụ core đang `ready`.
- **Lỗi cài:** tối thiểu 30, chia đều cho sai status, sai cấu trúc, thiếu kiểm tra đầu vào, sai tính toán, sai trạng thái và lộ dữ liệu. Mỗi lỗi phải có một ca chuẩn phát hiện được và bản đối chứng không FAIL.
- **Tập giữ kín:** giữ khoảng 1/3 lỗi cho lần chấm cuối, không dùng khi chỉnh prompt hoặc luật.
- **Ngoài QAirline:** thêm ít nhất hai API từ WFD hoặc RESTestBench. Chỉ có QAirline thì kết luận chỉ áp dụng cho QAirline.

### 6.4. Số lần lặp và thống kê

- **Ba seed không đủ.** Với 3 lượt so với 3 lượt, p nhỏ nhất của kiểm định Mann–Whitney hai phía là 0,10, nên không bao giờ đạt 0,05. Dùng **10 lượt** cho mỗi nhánh LLM.
- Schema-only gần như tất định, nên không coi các seed của nó là mẫu độc lập.
- So từng cặp trên cùng một lỗi. Với kiểm định McNemar chính xác, Agent phải tìm thêm ít nhất **6 lỗi** và không mất lỗi nào thì mới đạt p < 0,05. Với 30 lỗi, đó là chênh 20 điểm phần trăm. Muốn thấy chênh 10 điểm cần khoảng 60 lỗi.
- Báo khoảng tin cậy 95%, cỡ ảnh hưởng Â12, và hiệu chỉnh Holm khi so nhiều nhánh. Ví dụ phát hiện 3/3 lỗi vẫn có khoảng Wilson 44–100%, nên chưa thể gọi là "100% hiệu quả".

### 6.5. Đọc kết quả thành kết luận

Chốt ngưỡng trước khi chạy. Đề xuất ban đầu của tôi là chênh FDR ít nhất 10 điểm và báo nhầm không tăng quá 5 điểm. Nhóm nên điều chỉnh theo yêu cầu đề tài.

| Kết quả quan sát | Được phép kết luận |
|---|---|
| FDR tăng quá ngưỡng, khoảng tin cậy không chứa 0, báo nhầm trong ngưỡng | Agent có ích trên các API đã thử |
| Độ phủ tăng, FDR không tăng | Sinh thêm ca nhưng oracle chưa đủ mạnh |
| FDR tăng, báo nhầm cũng tăng quá ngưỡng | Chuyển công sức từ viết test sang lọc báo nhầm |
| FDR ngang nhau, phút tester giảm | Lợi ích là năng suất, không phải khả năng tìm lỗi |
| Agent có và không có feedback ngang nhau | Lợi ích đến từ LLM, không đến từ vòng lặp Agent |
| Khoảng tin cậy rộng và chứa 0 | Chưa đủ dữ liệu. Không được viết là "không khác biệt" |

## 7. Thứ tự thực hiện

| Bước | Việc | Điều kiện xong |
|---|---|---|
| 1 | Sửa hai điểm yếu ở mục 6.1, giờ đến của `createFlight`, và cách xử lý HTTP 500 | Chạy lại script: nghĩa vụ chấm được tăng từ 21 lên khoảng 64; phát hiện `passenger-shape` |
| 2 | Duyệt nhãn 64 nghĩa vụ bằng hai người | Có κ, mẫu số chính thức khác 0 |
| 3 | Cài metric mục 5 vào evaluator | Năm tool giả ở mục 5.5 cho đúng kết quả |
| 4 | Mở rộng lên ít nhất 30 lỗi cài, có tập giữ kín | Mỗi lỗi có ca chuẩn và đối chứng sạch |
| 5 | Thêm oracle trạng thái và chuỗi request (P4) | Phát hiện được `booking-price` và `cancel-seats` |
| 6 | Mở phạm vi đề xuất cho LLM, chạy đủ các nhánh × 10 lượt | Có bảng kết quả và kết luận theo mục 6.5 |

Sau bước 3 đã có thể trình bày kết quả có ý nghĩa cho RQ1 và RQ2 mà chưa cần LLM.

## 8. Giới hạn của tài liệu này

- Nhãn dùng để đo đều là nháp. Kết quả có thể đổi sau khi duyệt.
- Con số 51/76 là lạc quan. Trong đó `createFlight.arrival_before_departure` khớp nhờ một ca "hợp lệ" bị sinh sai, còn `createPassenger.bad_email` khớp nhờ ca sai **kiểu**, không phải sai định dạng email. Matcher cần chặt hơn ở hai chỗ này.
- Oracle sản phẩm được mô phỏng với review tốt nhất có thể trên trace đã lưu, chưa chạy lại qua UI.
- Mức 64/76 là ước tính từ catalog, chưa phải kết quả sau khi sửa mã.
- Khảo sát chọn các công trình sát đề tài, không phải tổng quan hệ thống.
