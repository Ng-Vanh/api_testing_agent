# AutoRestTest

Người tóm tắt: Vũ Đức An.

Nguồn chính là bài nghiên cứu ở ICSE 2025: M. Kim, T. Stennett, S. Sinha, A. Orso, *A Multi-Agent Approach for REST API Testing with Semantic Graphs and LLM-Driven Inputs*, [arXiv:2411.07098](https://arxiv.org/abs/2411.07098) (bản v2, 22/01/2025). Số trang `(tr. N)` là trang trong file PDF arXiv của bài này.

Bài demo tool [arXiv:2501.08600](https://arxiv.org/abs/2501.08600) (*AutoRestTest: A Tool for Automated REST API Testing Using LLMs and MARL*) chỉ dùng cho phần khác biệt của bản tool, ghi là `(tool, tr. N)`. `plan.md` đang ghi tên bài nghiên cứu nhưng gắn mã arXiv của bài demo, cần sửa lại thành 2411.07098.

Mã nguồn và dữ liệu thực nghiệm: https://github.com/selab-gatech/AutoRestTest (tool, tr. 4).

## Bảng tóm tắt

| Nội dung | Phân tích |
|---|---|
| Problem | Tool kiểm thử REST API hộp đen làm 4 bước (chọn operation, tìm operation phụ thuộc, chọn tổ hợp tham số, gán giá trị), nhưng tối ưu từng bước riêng lẻ nên sinh nhiều request không hợp lệ và độ phủ thấp, nhất là trên service lớn (tr. 1). |
| Motivation | Mỗi endpoint cần một chiến lược khác nhau. Có endpoint cần thử nhiều tổ hợp tham số, có endpoint cần giữ tổ hợp đã thành công và chỉ đổi giá trị (tr. 1). Ví dụ `POST /register` của Market có 3 tham số bắt buộc kèm `pattern`, tool cũ khó sinh request hợp lệ và không tận dụng kết quả đăng ký thành công cho các request sau (tr. 3). |
| Methodology | Ghép SPDG, MARL và LLM. SPDG thu hẹp không gian tìm phụ thuộc bằng độ tương đồng tên input/output. 4 agent (operation, parameter, value, dependency) học bằng Q-learning có value decomposition. LLM chỉ dùng để sinh giá trị tham số (tr. 1–2, tr. 11). |
| Architecture | Ba khối: SPDG, REST agents, request generator (có mutator và response handler). Hai pha: khởi tạo (parse OAS, dựng SPDG, tạo Q-table) rồi vòng lặp kiểm thử tới khi hết thời gian (tr. 3–4). |
| AI/LLM | GPT-3.5 Turbo, temperature 0.8, few-shot prompting để sinh giá trị thoả ràng buộc schema (tr. 7). Embedding GloVe để tính cosine similarity khi dựng SPDG (tr. 5). |
| Dataset | 12 REST service: 9 mã nguồn mở (Features Service, Language Tool, REST Countries, Genome Nexus, Person Controller, User Management, Market, Project Tracking System, YouTube-Mock) và 3 service online (FDIC, Spotify, OhSome). Lấy từ benchmark của ARAT-RL và RESTGPT (tr. 8). |
| Evaluation | So với RESTler, EvoMaster, MoRest, ARAT-RL, mọi tool đều dùng spec đã được RESTGPT làm giàu. Mỗi lần chạy 1 giờ, lặp 10 lần. Metric gồm code coverage (JaCoCo, chỉ service mã nguồn mở), số operation xử lý thành công và số lỗi 500 đã khử trùng lặp (tr. 8). |
| Results | Coverage trung bình đạt method 58,3%, line 58,3%, branch 32,1%, hơn các tool còn lại 15,2–26,8 điểm phần trăm ở method (tr. 8). Phát hiện 42 lỗi 500, ARAT-RL 33, EvoMaster 20, MoRest 20, RESTler 14 (tr. 9–10). Là tool duy nhất gây được lỗi 500 trên Spotify (tr. 9). |
| Limitations | Xem mục Hạn chế bên dưới. |
| Applicability | Giữ ý tưởng reward theo status code và vòng phản hồi cập nhật độ tin cậy của phụ thuộc. Thay MARL bằng Single Agent Orchestrator có Priority Queue và Feedback Memory, chi tiết ở mục cuối. |

## Phương pháp

### Quy trình
Pha khởi tạo parse file OpenAPI để lấy endpoint, tham số, schema request/response. Dependency agent dựng SPDG, các agent tạo Q-table với giá trị 0 (tr. 4).

Mỗi vòng kiểm thử chạy theo thứ tự sau (tr. 4):
1. Operation agent chọn operation theo Q-value và epsilon-greedy.
2. Parameter agent chọn tổ hợp tham số, gồm cả tham số bắt buộc và tuỳ chọn.
3. Value agent chọn nguồn giá trị cho từng tham số. Dependency agent dùng SPDG để nối tham số với giá trị từ operation trước.
4. Request generator dựng request. Mutator sửa ngẫu nhiên 20% số request để thử xử lý lỗi và gây lỗi 500.
5. Response cập nhật Q-table của mọi agent, chỉnh trọng số cạnh SPDG, lỗi 500 được lưu vào báo cáo.

### SPDG (Semantic Property Dependency Graph)
SPDG là đồ thị có hướng, mỗi node là một operation. Cạnh `e = (a, b)` nghĩa là `b` sinh giá trị mà `a` dùng được, trọng số trong khoảng 0–1 là độ tương đồng ngữ nghĩa (tr. 4).

Cách dựng (tr. 5):
- So tên tham số đầu vào của một operation với tên trường response của operation khác bằng cosine similarity trên embedding GloVe.
- Điểm lớn hơn 0,7 thì thêm cạnh với trọng số bằng điểm đó. Ngưỡng 0,7 lấy theo nghiên cứu trước.
- Operation không có cạnh nào vượt ngưỡng thì nối với 5 operation giống nhất. Bản tool dùng 3 thay vì 5 (tool, tr. 2).

Đồ thị được chỉnh trong lúc chạy. Phụ thuộc cho kết quả 2xx thì tăng trọng số, phụ thuộc thất bại thì giảm, cạnh bị phạt nặng coi như bị loại (tr. 4). Lúc khám phá, dependency agent còn thử ghép phụ thuộc ngẫu nhiên. Ghép đúng thì thêm cạnh mới, nên tìm được cả trường response không có trong spec (tr. 6).

### Q-learning và value decomposition
Mọi agent chọn hành động bằng epsilon-greedy. Epsilon giảm tuyến tính từ 1,0 xuống 0,1 trong suốt thời gian chạy (tr. 4). Q-table cập nhật theo công thức temporal-difference của Q-learning, `α = 0,1`, `γ = 0,9`, lấy theo ARAT-RL (tr. 4–5).

Value decomposition coi Q chung là tổng Q của từng agent, `Q(s, a) = Σ Qᵢ(s, aᵢ)`. Mỗi agent chọn hành động độc lập nhưng cập nhật theo sai số TD của Q chung (tr. 5, công thức 3–5). Operation agent là ngoại lệ, tự cập nhật riêng theo bảng reward của nó (tr. 6).

### 4 agent

| Agent | State | Hành động | Reward |
|---|---|---|---|
| Operation | Chỉ ghi operation nào đang chọn được (tr. 6) | Chọn một operation trong spec | +2 cho 5xx, +1 cho 4xx (trừ 401, 405), −1 cho 2xx, −3 cho 401, −10 cho 405 (tr. 6) |
| Parameter | Operation ID, danh sách tham số, danh sách tham số bắt buộc (tr. 6) | Chọn một tổ hợp tham số, mặc định tối đa 10 tổ hợp (tr. 6) | −1 cho 5xx, −2 cho 4xx, +2 cho 2xx (tr. 6) |
| Value | Operation ID, tên tham số, kiểu, ràng buộc schema (tr. 6) | Chọn nguồn giá trị: giá trị từ phụ thuộc, LLM, hoặc random theo kiểu (tr. 7) | Giống parameter agent (tr. 7) |
| Dependency | Cạnh SPDG, phân theo loại tham số (query, body) và đích (tham số, body, response) (tr. 5) | Chọn giá trị phụ thuộc cho từng tham số | Thưởng khi request trả 2xx (tr. 5) |

Operation agent được thưởng khi gặp 4xx và 5xx, còn ba agent kia được thưởng khi gặp 2xx. Tác giả cố ý làm vậy để operation nào hay lỗi thì được chọn lại, rồi ba agent kia tìm cách làm nó thành công (tr. 5).

Tổ hợp tham số chưa dùng giữ Q bằng 0, nên được ưu tiên hơn tổ hợp bị phạt và xếp sau tổ hợp đã thành công (tr. 6). Random value sinh chuỗi 1–50 ký tự, số nguyên trong khoảng −1024 tới 1024, boolean ngẫu nhiên (tr. 7).

Ví dụ `/register` của Market sau khi học xong cho Q trung bình 0,5 với LLM, 0,2 với random, −0,7 với giá trị phụ thuộc. Operation này tạo tài khoản đầu tiên nên chưa có giá trị phụ thuộc. LLM tốt hơn cho trường có `pattern` như email, password, còn random đủ dùng cho `name` (tr. 7).

### LLM sinh giá trị
LLM nhận ràng buộc schema của tham số và sinh giá trị bằng few-shot prompting (tr. 7). Ví dụ trong bài: Spotify cần `playlist_id` dài 22 ký tự theo quy tắc riêng. LLM sinh được ID hợp lệ nên gọi được `GET /playlists/{playlist_id}/tracks`, tool khác không gọi được operation này (tr. 10).

Bản tool cho chọn model OpenAI (GPT-4o, GPT-4o mini, o1, o1-mini), temperature mặc định 0,7. Bản này có cache SPDG và giá trị LLM bằng `shelve` để giảm chi phí khi chạy lại (tool, tr. 3).

## Thực nghiệm

### Cài đặt
- Hai VM, mỗi máy có 48 nhân Xeon Platinum 8260 và 128 GB RAM. Khởi động lại service và khôi phục DB trước mỗi phiên test để các phiên không ảnh hưởng nhau (tr. 7).
- Phiên bản tool so sánh: RESTler v9.2.4, EvoMaster v3.0.0, ARAT-RL v0.1, MoRest lấy trực tiếp từ tác giả (tr. 8).
- Benchmark ban đầu có 16 service. Bỏ SCS và NCS vì do tác giả EvoMaster viết, bỏ OCVN vì lỗi xác thực, bỏ OMDB vì chỉ có 1 operation (tr. 8).
- Lỗi 500 được đếm bằng script của ARAT-RL, khử trùng lặp theo thông điệp lỗi của từng operation (tr. 8).

### Số operation của các service (Bảng I, tr. 8)

| Service | LoC | #Operation |
|---|---|---|
| Features Service | 1688 | 18 |
| Language Tool | 113170 | 2 |
| REST Countries | 1619 | 22 |
| Genome Nexus | 22143 | 23 |
| Person Controller | 601 | 12 |
| User Management | 2805 | 22 |
| Market | 7945 | 13 |
| Project Tracking System | 3784 | 67 |
| YouTube-Mock | 2422 | 1 |
| FDIC | – | 6 |
| Spotify | – | 12 |
| OhSome | – | 122 |

### RQ1: độ phủ (tr. 8)
Coverage trung bình trên 9 service mã nguồn mở:

| Tool | Method | Line | Branch |
|---|---|---|---|
| AutoRestTest | 58,3% | 58,3% | 32,1% |
| ARAT-RL | 42,1% | 44,0% | 19,8% |
| EvoMaster | 43,1% | 44,1% | 20,5% |
| MoRest | 31,5% | 33,4% | 12,7% |
| RESTler | 34,7% | 34,6% | 11,4% |

Số operation xử lý thành công trên service online (Bảng II, tr. 8):

| Service | AutoRestTest | ARAT-RL | EvoMaster | MoRest | RESTler |
|---|---|---|---|---|---|
| FDIC | 6 | 6 | 6 | 6 | 6 |
| OhSome | 12 | 0 | 0 | 0 | 0 |
| Spotify | 7 | 5 | 4 | 4 | 3 |
| Tổng | 25 | 11 | 10 | 10 | 9 |

Features Service, REST Countries và Project Tracking System gần như không chênh với tool đứng thứ hai. Tác giả giải thích là API của các service này chủ yếu chỉ có 1–2 tham số, nên AutoRestTest có lợi chủ yếu trên service có không gian tìm kiếm lớn (tr. 8). Đoạn này viết "bốn service" nhưng chỉ kể tên ba.

### RQ2: phát hiện lỗi (Bảng III, tr. 9)
Tổng số lỗi 500: AutoRestTest 42, ARAT-RL 33, EvoMaster 20, MoRest 20, RESTler 14. Phần chênh lệch chủ yếu nằm ở OhSome (AutoRestTest 20, ARAT-RL 12, ba tool kia 0) và Spotify (chỉ AutoRestTest gặp, 1 lỗi). Ở 10 service còn lại, số lỗi giữa các tool chênh nhau ít, lớn nhất là Person Controller (RESTler 3, các tool khác 8). Lỗi trên OhSome đã được nhà phát triển xác nhận và sửa (tr. 2, tr. 9).

Hai ví dụ trong bài (tr. 9–10):
- OhSome: SPDG nối `filter` của `GET /users/count/groupBy/key` với `filter2` của `POST /elements/area/ratio`. Dùng lại giá trị `node:relation` từ request thành công trước thì gây lỗi 500. Lẽ ra giá trị filter sai phải trả 4xx.
- Spotify: LLM sinh `playlist_id` hợp lệ để lấy danh sách track. Sau đó mutator lấy mã ISRC của một track làm `user_id` cho `GET /users/{user_id}/playlists`, gây lỗi 500.

### RQ3: ablation (Bảng IV, tr. 10)

| Biến thể | Method | Branch | Line |
|---|---|---|---|
| Đầy đủ | 58,3% | 32,1% | 58,3% |
| Bỏ LLM | 47,4% | 19,3% | 45,8% |
| Bỏ Q-learning | 45,6% | 18,2% | 45,8% |
| Bỏ SPDG | 46,7% | 18,7% | 47,6% |

Bảng IV trong PDF ghi thứ tự cột là Method, Line, Branch, phần chữ của RQ3 cũng gọi 18,2% là line coverage. Tuy vậy cột thứ hai bắt đầu bằng 32,1%, đúng số branch ở RQ1, nên bảng trên xếp cột theo số liệu RQ1 (tr. 8, tr. 10). Phần chữ ghi biến thể bỏ Q-learning đạt 45,9%, còn bảng ghi 45,8%.

Không bỏ hẳn MARL được vì tool dựa vào agent, nên biến thể "bỏ learning" chỉ tắt cập nhật Q. Biến thể này lặp lại các request cũ (tr. 10). Bỏ SPDG thì Spotify chỉ còn 5 operation thay vì 7 (tr. 10). Bỏ bất kỳ thành phần nào cũng làm coverage giảm 10,7–13,9 điểm phần trăm (tr. 2).

## Hạn chế
Những điểm tác giả tự nêu ở phần threats to validity (tr. 10):
- GPT-3.5 có thể đã học dữ liệu về các API trong benchmark, gây rò rỉ dữ liệu.
- Tỉ lệ mutation 20% và tham số mặc định của ChatGPT ảnh hưởng tới việc so sánh.
- REST API dễ flaky vì lỗi mạng. Tác giả chạy nhiều lần rồi lấy trung bình.
- Chất lượng file OpenAPI không đều. Ảnh hưởng của độ đầy đủ spec chưa được nghiên cứu.
- Kết quả có thể khác trên benchmark khác.

Những điểm tôi tự nhận xét khi đọc:
- Oracle chỉ là status code 500. Response 2xx sai nội dung hay lộ dữ liệu thì không bị phát hiện. QAirline có đúng loại lỗi này (`password` trong response), nên phần này phải dựa vào RBCTest.
- Phạm vi operation vẫn thấp trên service lớn. OhSome có 122 operation, AutoRestTest xử lý được 12 (tr. 8).
- Phần chữ và các bảng có vài chỗ không khớp (ablation, "bốn service"). Khi trích số liệu thì nên lấy theo bảng.
- Bài không báo chi phí LLM và thời gian hội tụ của Q-table.
- Xác thực là điểm yếu. Bài nghiên cứu bỏ OCVN vì lỗi xác thực (tr. 8). Báo cáo mẫu của bản tool chạy Market trong 300 giây gửi 3991 request, 3509 request trả 401 và chỉ 3/13 operation thành công (tool, tr. 3). Bản tool có thêm header agent, lấy token từ các operation liên quan tới tài khoản để gắn vào header, và bài nghiên cứu chưa mô tả agent này (tool, tr. 2).

## Áp dụng cho QAirline
Spec QAirline nhỏ hơn nhiều so với benchmark của bài. Theo route trong `QAirline/backend/routes/`, 6 nhóm thực nghiệm có 35 operation: Users 7, Airports 5, Aircrafts 6, Flights 7, Passengers 3, Bookings 7. `plan.md` ghi 34, cần đếm lại khi có `qairline_openapi.yaml`. Với quy mô này, 4 agent Q-learning dễ thiếu dữ liệu để hội tụ trong vài phiên chạy, nên nhóm chọn Single Agent Orchestrator như `plan.md` §3.2. Phần dưới đây là đề xuất của tôi cho `agent/main.py`, không lấy từ paper.

### Giữ lại từ AutoRestTest
- Reward theo status code với hai hướng ngược nhau. Điểm ưu tiên của operation tăng khi operation đó còn lỗi, còn lựa chọn tham số và giá trị được thưởng khi request thành công.
- Phụ thuộc có độ tin cậy, cập nhật theo kết quả chạy. Đồ thị lấy từ Module 2 (ODG của KAT) thay cho GloVe vì đã có tên trường và `ref` của Mongoose.
- Value pool lưu giá trị từ response 2xx để dùng lại cho operation sau.
- Mutation khoảng 20% số request.
- Reset DB trước mỗi phiên chạy (`scripts/reset_db.py`), giống cách bài khôi phục DB (tr. 7).

### Thay đổi
- Bỏ 4 Q-table và value decomposition, dùng một Priority Queue điểm theo operation.
- Bỏ học chọn nguồn giá trị bằng Q-learning, thay bằng thống kê đơn giản trong Feedback Memory: tỉ lệ 2xx của từng nguồn (dependency, LLM, random) theo từng tham số.
- Thưởng theo sự mới lạ thay vì theo từng status code. Lần đầu operation trả 2xx và lần đầu gặp một chữ ký lỗi 5xx mới thì thưởng nhiều, lặp lại lỗi cũ thì không thưởng. Cách này chống lặp request, vấn đề mà biến thể bỏ learning trong bài gặp phải (tr. 10).

### Phác thảo cơ chế chọn endpoint kế tiếp

```python
# Điểm ưu tiên của operation op (càng cao càng được chọn sớm)
priority[op] = base[op] + q_op[op] + novelty_bonus(op) - fatigue(op)

# base[op]: 1 nếu mọi phụ thuộc của op đã có giá trị trong value pool, ngược lại 0
# q_op[op]: cập nhật sau mỗi response, kiểu operation agent của AutoRestTest
#   q_op[op] += ALPHA * (r_op - q_op[op])
# novelty_bonus(op): lớn khi op chưa từng trả 2xx
# fatigue(op): tăng theo số lần đã chọn op mà không có kết quả mới

def reward_op(resp, memory):
    sig = (resp.op, resp.status, error_signature(resp))
    if resp.status >= 500:
        return 2.0 if memory.is_new_5xx(sig) else 0.0
    if 200 <= resp.status < 300:
        return 1.0 if memory.is_first_2xx(resp.op) else -1.0
    if resp.status in (404, 405):     # route hoặc method sai
        return -3.0
    return 0.5                         # 4xx khác: còn cần thử thêm

def next_operation(queue, epsilon):
    if random() < epsilon:             # epsilon giảm dần 1.0 -> 0.1 như bài (tr. 4)
        return random_choice(queue.ready())
    return queue.pop_max()
```

Mỗi vòng orchestrator chọn `op` bằng `next_operation`. Bước kế tiếp là lấy giá trị cho tham số theo thứ tự value pool, LLM, random, xếp theo tỉ lệ 2xx trong Feedback Memory. Request được gửi qua Module 5 (executor), đi qua bước mutation với xác suất 0,2, rồi response cập nhật `q_op`, value pool, độ tin cậy cạnh phụ thuộc và danh sách lỗi.

Ví dụ trên QAirline: `POST /api/bookings` cần `userID` và `flightID`. Lúc đầu điểm ưu tiên thấp vì chưa có giá trị phụ thuộc. Sau khi `POST /api/users` và `POST /api/flights` trả 2xx, value pool có ID thật nên `base` tăng và booking được chọn. Nếu mutation đổi `userID` thành ObjectId không tồn tại thì backend trả 500, đây là bug đã biết trong `WORKLOG_VuDucAn.md`. Chữ ký lỗi mới được thưởng, lần gặp lại thì không, nên orchestrator chuyển sang operation khác.

### Kiểm chứng
Để có số liệu cho phần thực nghiệm, có thể làm ablation giống bài trên QAirline:
- Đầy đủ (Priority Queue + Feedback Memory).
- Bỏ Feedback Memory (chọn operation theo thứ tự topo cố định).
- Bỏ value pool (chỉ dùng LLM và random).

Ba biến thể chạy cùng thời gian, reset DB trước mỗi lần, lặp nhiều lần. So sánh số operation trả 2xx, số chữ ký lỗi 5xx duy nhất so với ground truth và số request. Kết quả này trả lời RQ2 trong `plan.md` §3.1.
