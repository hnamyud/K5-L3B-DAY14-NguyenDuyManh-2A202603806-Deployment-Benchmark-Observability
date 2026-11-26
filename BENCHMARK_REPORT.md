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

- [x] Dashboard Grafana khi đang có tải ([screenshots/grafana-dashboard.png](screenshots/grafana-dashboard.png))
- [x] Một trace chậm trong Jaeger ([screenshots/jaeger-slow-trace.png](screenshots/jaeger-slow-trace.png))
- [x] Một trace lỗi trong Jaeger ([screenshots/jaeger-error-trace.png](screenshots/jaeger-error-trace.png))
- [x] Trang Alerts của Prometheus với 2 alert đang firing cùng lúc ([screenshots/prometheus-alert-firing.png](screenshots/prometheus-alert-firing.png))

Trả lời Exercise 7.4 (quan sát dashboard Grafana và Nginx):
1. Trong lúc chạy tải bình thường (`MOCK_SLOW_RATE=0.03`), avg latency khoảng 211-234 ms còn p95 quanh 230-295 ms; khi gặp tail latency cao hoặc đẩy `MOCK_SLOW_RATE=0.3`, p95 nhảy vượt ngưỡng 1 giây trong khi avg chỉ tăng nhẹ, cho thấy phân bố độ trễ lệch phải rõ rệt.
2. Trên panel Requests/s theo instance, Nginx chia traffic đều theo round-robin cho các instance agent đang chạy.
3. Input tokens/s luôn lớn hơn output tokens/s vì mỗi request `v2` gửi kèm `SYSTEM_PROMPT`, ngữ cảnh lấy từ retrieval (RAG) và câu hỏi người dùng, trong khi câu trả lời đầu ra ngắn gọn hơn.
4. Gọi `curl -i http://localhost:8080/metrics` qua Nginx trả về `HTTP/1.1 404 Not Found`. Nginx chặn đường dẫn `/metrics` từ bên ngoài để không lộ số liệu vận hành nội bộ ra public; chỉ Prometheus trong mạng nội bộ `obs_net` mới được scrape trực tiếp container `agent:8000/metrics`.

### 4.2 Thí nghiệm "phá hệ thống"

Unit test alert rules với `promtool test rules /p/alert_rules_test.yml` pass toàn bộ trước khi chạy thí nghiệm.

| # | Thay đổi | Alert nào firing | Thời gian từ lúc đổi -> firing | Panel nào phản ánh rõ nhất |
|---|---|---|---|---|
| A | `MOCK_ERROR_RATE=0.2` (cùng tải Locust) | `AgentHighErrorRate` | ~81 giây (`for: 1m` + chu kỳ scrape/đánh giá) | Error rate và Requests/s theo status code (`503` tăng mạnh) |
| B | `MOCK_SLOW_RATE=0.3` (cùng tải Locust) | `AgentHighLatencyP95` | ~141 giây (`for: 2m` + chu kỳ đánh giá) | Latency `/ask` (p50 / p95 / p99) và LLM latency p95 |
| C | Tải cao kéo dài (100 users Locust) | `LLMCostBurnRateHigh` | ~6 giây sau khi bật đợt tải mới (do rate 5m vượt $2/giờ từ đợt benchmark trước) | LLM cost và Cost burn rate (USD/giờ) |
| D | `docker pause` 1 instance (`agent-3`) | `AgentInstanceDown` (nếu dừng lâu đủ ngưỡng `for: 30s` trên mục tiêu còn trong DNS) | ~30-45 giây | Instances up và Requests/s theo instance |
| E | `AGENT_VERSION=v1` | Không có alert nào firing | Không firing | Không có panel hạ tầng nào báo đỏ (trừ label `agent_info` đổi `version="v1"`) |

Thí nghiệm E không làm alert nào firing vì các alert hạ tầng chỉ theo dõi lỗi HTTP (`5xx`), độ trễ (`p95`), tình trạng sống/chết (`up == 0`) và chi phí (`cost burn rate`). Khi đổi sang `v1`, agent vẫn trả `200 OK` nhanh và thậm chí rẻ hơn, nhưng độ chính xác tụt từ 100% xuống 4.3%. Trong production, loại sự cố suy giảm chất lượng này phải được phát hiện bằng:
- Chạy tự động eval trên golden dataset trong CI/CD (quality gate chặn merge khi accuracy giảm hoặc có regression).
- Đánh giá định kỳ mẫu traffic thật (online eval bằng LLM-as-judge hoặc chấm điểm người dùng như thumbs up/down, tỷ lệ hỏi lại) và xuất thành metric chất lượng để đặt alert riêng.

### 4.3 Debug bằng trace

Trace chậm nhất lấy từ Jaeger (`http://localhost:16686/trace/06e3ef04d9f5b8a0e5c2e0660f7a23a3`):

- `trace_id`: `06e3ef04d9f5b8a0e5c2e0660f7a23a3`
- Tổng thời gian: `1721.4 ms` (`1.7s` trên Jaeger UI)
- Span chiếm nhiều thời gian nhất: `chat mock-llm-small` (`1697.7 ms`, chiếm `98.6%` tổng thời gian; span `agent.retrieve_context` chỉ mất `21.9 ms`)
- Dòng log JSON tương ứng (grep theo `trace_id` từ `docker compose -p k5-day14-observability logs agent`):

```json
{"ts": "2026-11-26T10:17:58.675738+00:00", "level": "INFO", "service": "observable-agent", "instance": "e0ba0ec82938", "event": "llm_call", "trace_id": "06e3ef04d9f5b8a0e5c2e0660f7a23a3", "span_id": "85be91f1bb3bfa8a", "request_id": "5f220daf3f76", "model": "mock-llm-small", "agent_version": "v2", "input_tokens": 95, "output_tokens": 55, "cost_usd": 4.7e-05, "llm_ms": 1697.7}
{"ts": "2026-11-26T10:17:58.676123+00:00", "level": "INFO", "service": "observable-agent", "instance": "e0ba0ec82938", "event": "http_request", "trace_id": "06e3ef04d9f5b8a0e5c2e0660f7a23a3", "span_id": "85be91f1bb3bfa8a", "request_id": "5f220daf3f76", "method": "POST", "route": "/ask", "status": 200, "ms": 1721.4}
```

Trace lỗi đối chiếu trên Jaeger (`3fe2d78e6533c21431b538e6753b85e8`, HTTP `503`, `112.1 ms`): span `chat mock-llm-small` (`91.5 ms`) ghi nhận lỗi `Upstream LLM error: 503 Service Unavailable (mock)`.

## 5. Benchmark scaling (production, Locust headless, 100 users, 2 phút)

| Số instance | RPS | p50 (ms) | p95 (ms) | p99 (ms) | Failures |
|---|---|---|---|---|---|
| 1 | 65.76 | 190 | 230 | 1700 | 74 / 7824 (0.95%) |
| 3 | 66.08 | 190 | 230 | 1700 | 80 / 7869 (1.02%) |

*(Nguồn dữ liệu: `benchmark-results/scale_1_stats.csv` và `benchmark-results/scale_3_stats.csv`, dòng `Aggregated`; riêng endpoint `POST /ask` đạt `60.13 RPS` ở `scale=1` và `60.06 RPS` ở `scale=3`, cùng `p50=190ms`, `p95=230ms`, `p99=1700ms`.)*

Scale từ 1 lên 3 instance không làm giảm p95 (giữ nguyên 230 ms) và RPS gần như giữ nguyên (65.76 so với 66.08 req/s). Nguyên nhân là với 100 user có thời gian nghỉ (`wait_time`) giữa các request, lưu lượng sinh ra chỉ khoảng 66 RPS và chưa làm bão hòa CPU của 1 instance FastAPI chạy `async`. Nút thắt độ trễ nằm ở thời gian chờ upstream LLM (~190 ms nền và 3% request chậm thêm 1500 ms), không nằm ở năng lực xử lý của container agent. Tăng số instance chỉ cải thiện rõ khi tải đủ lớn để CPU hoặc event loop của một container chạm giới hạn, và vẫn có tác dụng dự phòng (high availability) khi một container bị lỗi.

## 6. Kết luận

- 3 điều học được về benchmark và observability:
  1. Phải theo dõi percentile (p95, p99) thay vì chỉ nhìn average, vì một tỷ lệ nhỏ request chậm đã ảnh hưởng trực tiếp tới trải nghiệm người dùng mà trung bình không phản ánh.
  2. Benchmark hiệu năng (load test) và benchmark chất lượng (eval trên golden dataset) trả lời hai câu hỏi khác nhau; hệ thống chạy nhanh và trả 200 OK vẫn có thể trả lời sai hàng loạt nếu thiếu quality gate.
  3. Ba trụ cột Metrics, Traces và Logs bổ trợ nhau: Grafana giúp thấy ngay dấu hiệu bất thường, Jaeger chỉ ra đúng span gây chậm hoặc lỗi, còn `trace_id` nối thẳng tới dòng log JSON chi tiết.
- Metric và alert nên bổ sung nếu đưa agent lên production thật:
  - Metric chất lượng đầu ra (tỷ lệ phản hồi hữu ích từ user feedback, điểm online eval theo mẫu, tỷ lệ fallback/hallucination) kèm alert khi chất lượng giảm.
  - Metric cho tầng lưu trữ và bảo vệ như tỷ lệ bị rate limit (`429`), tỷ lệ bị chặn do vượt budget (`402`), độ trễ kết nối Redis và tỷ lệ lỗi theo từng nhà cung cấp LLM.
