# Benchmark & Observability Report (Day 14)

> Các số liệu bên dưới được trích trực tiếp từ file JSON trong `reports/`, file CSV trong `benchmark-results/` và screenshot thực tế trong `screenshots/`.

**Họ tên:** Nguyen Duy Manh (2A202603806)
**Ngày chạy:** 2026-11-26
**Môi trường:** Windows 11 (x64), Python 3.11.9, Docker 29.8.0 (Docker Desktop)

## 1. SLO của agent

| SLI | SLO | Lý do chọn ngưỡng này |
|---|---|---|
| p95 latency `/ask` | `< 500 ms` | Mock LLM có latency nền khoảng 120-180ms cộng thêm ~20ms retrieval. Ngưỡng 500ms giữ cho 95% request phản hồi dưới 0.5 giây và sớm lộ vấn đề khi hệ thống quá tải hoặc tỷ lệ request chậm vượt 5%. |
| Error rate `/ask` | `< 2.0 %` | `MOCK_ERROR_RATE` mặc định là 1% để mô phỏng lỗi upstream tạm thời. Đặt ngưỡng 2% cho phép sai số khi chạy mẫu nhỏ nhưng vẫn báo động khi lỗi tăng bất thường. |
| Accuracy trên golden dataset | `≥ 85 %` (mục tiêu release: 100%) | Đảm bảo agent RAG trả lời đúng các câu hỏi cốt lõi trước khi deploy; kết hợp `--baseline` trong CI (`.github/workflows/eval.yml`) để chặn merge nếu accuracy tụt dưới ngưỡng hoặc có regression. |

## 2. Benchmark hiệu năng (develop, `load_test.py`)

### 2.1 Concurrency vs latency (agent v2, 300 requests/mức, `MOCK_SLOW_RATE=0.03`, `MOCK_ERROR_RATE=0.01`)

| Concurrency | RPS | p50 (ms) | p95 (ms) | p99 (ms) | Error rate | SLO |
|---|---|---|---|---|---|---|
| 1 | 4.25 | 202.9 | 235.2 | 1703.6 | 1.67% | PASS |
| 10 | 34.7 | 201.6 | 1667.7 | 1703.6 | 0.67% | FAIL |
| 50 | 102.9 | 209.0 | 282.5 | 1711.8 | 0.33% | PASS |
| 100 | 41.2 | 1158.2 | 5389.2 | 5563.1 | 1.00% | FAIL |

*(Nguồn dữ liệu: `reports/load_v2_c1.json`, `reports/load_v2_c10.json`, `reports/load_v2_c50.json`, `reports/load_v2_c100.json`)*

RPS không tăng tuyến tính mãi theo concurrency. Khi tăng concurrency từ 1 lên 10 rồi 50, RPS đi từ 4.25 lên 34.7 và đạt 102.9 req/s vì endpoint `async` xử lý nhiều tác vụ chờ LLM song song. Đến mức 100, một process uvicorn bắt đầu bão hòa: request phải xếp hàng lâu hơn nên p50 lên 1158.2 ms, p95 lên 5389.2 ms và RPS giảm ngược xuống 41.2 req/s. Riêng ở mức 10, do xác suất ngẫu nhiên có hơn 5% số request chậm trong mẫu 300 request nên p95 đạt 1667.7 ms và vượt ngưỡng SLO 500 ms.

### 2.2 Tail latency (agent v2, 300 requests, `concurrency=20`)

| `MOCK_SLOW_RATE` | avg (ms) | p95 (ms) | p99 (ms) |
|---|---|---|---|
| 0 | 197.1 | 237.0 | 247.9 |
| 0.03 (mặc định) | 225.5 | 245.2 | 1702.1 |
| 0.1 | 338.6 | 1696.8 | 1725.8 |

*(Nguồn dữ liệu: `reports/load_v2_slow_0.json`, `reports/load_v2_slow_0.03.json`, `reports/load_v2_slow_0.1.json`)*

Chỉ số nhạy nhất với request chậm là p99, và tiếp theo là p95 khi tỷ lệ request chậm vượt 5%. Khi `MOCK_SLOW_RATE` tăng từ `0` lên `0.03`, `avg` chỉ nhích thêm 28.4 ms (197.1 lên 225.5 ms) nhưng p99 đã lên 1702.1 ms, gấp gần 7 lần mức 247.9 ms ban đầu. Khi nâng lên `0.1`, `avg` mới ở mức 338.6 ms (vẫn dưới ngưỡng 500 ms), trong khi cả p95 (1696.8 ms) lẫn p99 (1725.8 ms) đều chạm khoảng 1.7 giây. Vì giá trị trung bình bị đa số request nhanh kéo xuống và che mất nhóm request chậm, SLO latency nên đặt theo p95 hoặc p99.

## 3. Benchmark chất lượng (develop, `eval/run_eval.py`)

| Chỉ số | Agent v1 | Agent v2 | Agent v2 (sau khi sửa KB) |
|---|---|---|---|
| Accuracy | 4.3% (1/23) | 91.3% (21/23) | 100.0% (23/23) |
| Avg tokens / câu | 57.1 | 109.0 | 113.7 |
| Tổng cost (USD) | $0.000404 | $0.000760 | $0.000790 |
| Cost / câu đúng (USD) | $0.00040395 | $0.00003619 | $0.00003436 |
| Quality gate | FAIL | PASS | PASS |

*(Nguồn dữ liệu: `reports/eval_v1.json`, `reports/eval_v2.json`, `reports/eval_v2_fixed.json`)*

Những câu v2 trả lời sai ban đầu và cách sửa:

| ID | Keyword bị thiếu | Bạn đã sửa gì |
|---|---|---|
| `security-02` | `token`, `hết hạn`, `chữ ký` | Thêm 1 entry về `jwt` (so sánh JWT với API key, có chữ ký số và thời điểm hết hạn) vào `KNOWLEDGE_BASE` trong `develop/utils/mock_llm.py` (không sửa `golden_dataset.jsonl`). |
| `scaling-03` | `cpu`, `memory`, `custom metrics` | Thêm 1 entry về `hpa`/`kubernetes`/`autoscal` (Kubernetes HPA scale theo CPU, memory hoặc custom metrics) vào `KNOWLEDGE_BASE` trong `develop/utils/mock_llm.py`. |

Về quality gate trong CI, workflow [.github/workflows/eval.yml](.github/workflows/eval.yml) chạy `python eval/run_eval.py --url http://localhost:8000 --min-accuracy 0.85` trên mỗi Pull Request. Khi `accuracy < 0.85` hoặc có câu bị regression so với `--baseline`, script trả exit code `1` làm job CI fail và chặn merge.

So sánh giữa v1 và v2 cho thấy rõ sự đánh đổi giữa chất lượng, chi phí và độ trễ. Nhờ có bước retrieval (RAG), v2 tăng độ chính xác từ 4.3% (1/23) lên 91.3% (21/23), và đạt 100.0% (23/23, không regression) sau khi thêm 2 mục vào `KNOWLEDGE_BASE`. Bù lại, prompt dài hơn khiến v2 tiêu tốn gần gấp đôi số token mỗi câu (`109.0-113.7` so với `57.1` tokens) và tổng chi phí tăng gần 2 lần (`$0.000790` so với `$0.000404`), đồng thời thêm khoảng 20 ms cho bước retrieval. Tuy nhiên tính theo chi phí trên mỗi câu trả lời đúng, v2 sau khi sửa (`$0.00003436`) rẻ hơn khoảng 11.8 lần so với v1 (`$0.00040395`) do v1 trả lời sai tới 22/23 câu.

## 4. Observability stack (production)

### 4.1 Screenshot

- [ ] Dashboard Grafana khi đang có tải (`screenshots/grafana-dashboard.png`)
- [ ] Một trace chậm trong Jaeger (`screenshots/jaeger-slow-trace.png`)
- [ ] Một trace lỗi trong Jaeger (`screenshots/jaeger-error-trace.png`)
- [ ] Trang Alerts của Prometheus với ≥ 2 alert đang firing (`screenshots/prometheus-alert-firing.png`)

### 4.2 Thí nghiệm "phá hệ thống"

| # | Thay đổi | Alert nào firing | Thời gian từ lúc đổi -> firing | Panel nào phản ánh rõ nhất |
|---|---|---|---|---|
| A | `MOCK_ERROR_RATE=0.2` | | | |
| B | `MOCK_SLOW_RATE=0.3` | | | |
| C | `LLM_MODEL=mock-llm-large` | | | |
| D | `docker pause` 1 instance | | | |
| E | `AGENT_VERSION=v1` | | | |

Thí nghiệm E không làm alert nào firing. Cách phát hiện loại sự cố này trong production:

...

### 4.3 Debug bằng trace

Chọn 1 trace chậm nhất bạn tìm được:

- `trace_id`: ...
- Tổng thời gian: ... ms
- Span chiếm nhiều thời gian nhất: ... (... ms, ...%)
- Dòng log tương ứng (grep theo `trace_id`):

```json

```

## 5. Benchmark scaling (production, Locust headless, 100 users, 2 phút)

| Số instance | RPS | p50 (ms) | p95 (ms) | p99 (ms) | Failures |
|---|---|---|---|---|---|
| 1 | | | | | |
| 3 | | | | | |

Giải thích kết quả (scale có cải thiện p95 không và nút thắt nằm ở đâu):

...

## 6. Kết luận

- 3 điều học được về benchmark và observability:
  1. ...
  2. ...
  3. ...
- Metric / alert nên bổ sung nếu đưa agent lên production thật:

...
