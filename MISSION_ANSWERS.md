# Day 14 Lab: Mission Answers

> Môn: AICB-P1, Day 14 (Deployment, Benchmark & Observability).
> Lưu ý: Không ghi email, số điện thoại, API key thật hay JWT token thật.

## Part 1: Localhost vs Production (CP1)

### Exercise 1.1: Anti-patterns phát hiện trong `01-localhost-vs-production/develop/app.py`

1. Hardcode secret ngay trong mã nguồn (`develop/app.py`, dòng 17-18):
   File gán thẳng `OPENAI_API_KEY = "sk-hardcoded-fake-key-never-do-this"` và `DATABASE_URL = "postgresql://admin:password123@localhost:5432/mydb"`. Nếu push lên GitHub, các khóa này sẽ bị lộ. Bản production sửa bằng cách đọc biến môi trường qua `os.getenv(...)` trong `production/config.py` (dòng 27, 32) và kiểm tra bằng `validate()` (dòng 37-46) để báo lỗi sớm nếu thiếu `AGENT_API_KEY` khi `ENVIRONMENT=production`.

2. Hardcode `DEBUG = True` và `MAX_TOKENS = 500` (`develop/app.py`, dòng 21-22):
   Không có lớp cấu hình riêng nên muốn đổi tham số giữa `development`, `staging` và `production` phải sửa trực tiếp trong code. Ở `production/config.py` (dòng 14-50), toàn bộ tham số được gom vào `@dataclass class Settings` và đọc từ biến môi trường theo chuẩn 12-Factor.

3. Dùng `print()` thay cho logging và in cả API key (`develop/app.py`, dòng 33-34, 38):
   Dòng `print(f"[DEBUG] Using key: {OPENAI_API_KEY}")` làm lộ secret ra console, còn log dạng text tự do khó lọc khi gom log tập trung. Trong `production/app.py` (dòng 28-32, 111-122), app dùng module `logging` xuất JSON có `time`, `level`, `event` và chỉ ghi metadata (`question_length`, `client_ip`, `response_length`), không ghi secret.

4. Thiếu `/health` và `/ready` (`develop/app.py`):
   App chỉ có `/` và `/ask`. Khi tiến trình treo hoặc đang khởi động, nền tảng và load balancer không có endpoint để kiểm tra. Bản `production/app.py` (dòng 135-162) thêm `GET /health` (trả về `status`, `uptime_seconds`, `version`) và `GET /ready` (trả mã `503` khi `is_ready = False`).

5. Cố định `host="localhost"`, `port=8000` và bật `reload=True` (`develop/app.py`, dòng 49-54):
   Bind `localhost` làm container không nhận được kết nối từ bên ngoài, còn `port=8000` không khớp biến `PORT` do Railway hoặc Render cấp. Bật `reload=True` ở production cũng tốn tài nguyên và dễ gây khởi động lại ngoài ý muốn. Trong `production/config.py` (dòng 17-19) và `production/app.py` (dòng 194-199), app bind `0.0.0.0`, đọc `PORT` từ env và chỉ bật `reload=settings.debug` khi `DEBUG=true`.

6. Không xử lý graceful shutdown (`develop/app.py`):
   Khi container nhận `SIGTERM` lúc deploy bản mới hoặc scale down, tiến trình dừng ngay và cắt ngang request đang xử lý. Bản `production/app.py` (dòng 39-68, 180-189) dùng `lifespan` để chuyển `is_ready = False`, đợi request hiện tại chạy xong rồi mới đóng, đồng thời đăng ký handler cho `signal.SIGTERM`.

### Exercise 1.2: Kết quả chạy bản develop

```bash
# Lệnh đã chạy (từ 01-localhost-vs-production/develop sau khi chạy python app.py):
curl -i -s -X POST "http://localhost:8000/ask?question=Hello"
```

```http
HTTP/1.1 200 OK
date: Thu, 26 Nov 2026 07:36:27 GMT
server: uvicorn
content-length: 95
content-type: application/json

{"answer":"Agent đang hoạt động tốt! (mock response) Hỏi thêm câu hỏi đi nhé."}
```

### Exercise 1.3: Bảng so sánh Develop vs Production

| Feature | Develop (`develop/app.py`) | Production (`production/app.py`, `config.py`) | Tại sao quan trọng? |
| --- | --- | --- | --- |
| Config & Secrets | Hardcode `OPENAI_API_KEY`, `DATABASE_URL`, `DEBUG`, `MAX_TOKENS` trong code | Đọc từ biến môi trường qua `Settings` (`os.getenv`), có `.env.example` và `validate()` | Tránh commit secret lên Git; cùng một bản build chạy được ở dev, staging và production mà không sửa code; báo lỗi sớm khi thiếu biến bắt buộc. |
| Health / Readiness check | Không có `/health` và `/ready` | Có `GET /health` (liveness) và `GET /ready` (readiness, trả 503 khi chưa sẵn sàng) | Nền tảng dựa vào `/health` để tự khởi động lại khi app treo; load balancer dựa vào `/ready` để chỉ đẩy traffic khi app đã sẵn sàng và ngừng đẩy khi đang tắt. |
| Logging | Dùng `print()` text thuần, in cả `OPENAI_API_KEY` | Structured JSON logging qua `logging`, không log secret | Log JSON dễ parse, tìm kiếm và lọc trên Loki, Datadog hay Cloud Logging; không làm rò rỉ thông tin nhạy cảm qua log. |
| Graceful Shutdown | Không xử lý, tắt đột ngột khi bị kill | Dùng `lifespan` (đặt `is_ready = False`, chờ request in-flight xong) cùng `SIGTERM` handler | Hạn chế mất request của người dùng khi rolling deploy hoặc scale down. |
| Host / Port / Reload | `host="localhost"`, `port=8000`, `reload=True` | `host="0.0.0.0"`, đọc `PORT` từ env, `reload=settings.debug` | `0.0.0.0` cho phép nhận kết nối từ ngoài container; đọc `PORT` là yêu cầu của Railway, Render và Cloud Run; tắt `reload` giúp tiết kiệm CPU/RAM và chạy ổn định hơn. |
| API Input & CORS | Nhận `question` qua query param, không cấu hình CORS | Nhận JSON body, validate trả `422` khi thiếu `question`, cấu hình `CORSMiddleware` theo `ALLOWED_ORIGINS` | Chuẩn hóa REST API, trả lỗi rõ khi input rỗng và kiểm soát các origin được gọi API từ trình duyệt. |

## Part 2: Docker (CP2)

### Exercise 2.1: Trả lời 4 câu hỏi về Dockerfile (`02-docker/develop/Dockerfile`)

1. Base image là `python:3.11`, bản Debian đầy đủ đi kèm Python 3.11 và nhiều công cụ hệ thống không cần cho runtime nên dung lượng hơn 1 GB.
2. Working directory là `/app` (khai báo bằng `WORKDIR /app`). Các lệnh `COPY`, `RUN`, `CMD` phía sau đều chạy tương đối trong thư mục này.
3. `COPY requirements.txt` đứng trước lệnh copy source code để tận dụng Docker layer cache. File `requirements.txt` ít thay đổi hơn `app.py`, nên mỗi lần chỉ sửa code thì Docker giữ nguyên layer `RUN pip install -r requirements.txt` đã cache và chỉ build lại các layer sau, giảm đáng kể thời gian build.
4. `ENTRYPOINT` cố định lệnh chính khi container khởi chạy (muốn đổi phải truyền cờ `--entrypoint`), còn `CMD` cung cấp lệnh mặc định hoặc tham số mặc định cho `ENTRYPOINT` và có thể ghi đè trực tiếp bằng cách truyền tham số ở cuối lệnh `docker run <image> <cmd>`.

### Exercise 2.2: Kết quả build và gọi container develop

```bash
# Build từ gốc repo & chạy container:
docker build -f 02-docker/develop/Dockerfile -t my-agent:develop .
docker run --rm -p 8000:8000 my-agent:develop

# Test:
curl -i -s -X POST "http://localhost:8000/ask?question=What+is+Docker"
```

```http
HTTP/1.1 200 OK
date: Thu, 26 Nov 2026 07:51:27 GMT
server: uvicorn
content-length: 103
content-type: application/json

{"answer":"Container là cách đóng gói app để chạy ở mọi nơi. Build once, run anywhere!"}
```

### Exercise 2.3: Multi-stage build & So sánh kích thước image

Stage 1 (`builder`, `FROM python:3.11-slim AS builder`) cài các gói biên dịch (`gcc`, `libpq-dev`) rồi chạy `pip install --no-cache-dir --user -r requirements.txt` để cài toàn bộ thư viện Python vào `/root/.local`.

Stage 2 (`runtime`, `FROM python:3.11-slim AS runtime`) tạo user không phải root (`appuser`), chỉ copy thư mục `/root/.local` từ stage `builder` sang `/home/appuser/.local` cùng `main.py` và `utils/mock_llm.py`, bổ sung `HEALTHCHECK` rồi chạy `uvicorn` với 2 worker dưới quyền `appuser`.

Image cuối nhỏ hơn vì dùng base `python:3.11-slim` thay cho bản `python:3.11` đầy đủ, đồng thời bỏ lại toàn bộ compiler (`gcc`, `libpq-dev`, headers, build cache) ở stage `builder`. Nhờ đó image gọn hơn và ít gói thừa có thể phát sinh lỗ hổng bảo mật hơn.

Kết quả đo thực tế bằng `docker images my-agent`:
- `my-agent:develop`: 1.67 GB (`1,590.5 MiB` / `1,667,783,984 bytes`)
- `my-agent:advanced`: 240 MB (`228.7 MiB` / `239,815,338 bytes`)
- Mức giảm: 85.6%

```text
REPOSITORY   TAG        IMAGE ID       SIZE
my-agent     advanced   cacee8f23a39   240MB
my-agent     develop    684eeb18081a   1.67GB
```

### Exercise 2.4: Docker Compose stack (`02-docker/production/`)

Sơ đồ kiến trúc 4 service (Agent, Redis, Qdrant, Nginx):

```text
                         ┌──────────────────────────────┐
                         │  Docker network: internal    │
                         │                              │
Client ──(:80/:443)──▶ Nginx ──(:8000)──▶ Agent (FastAPI) ──(:6379)──▶ Redis (redis_data)
                         │                     │        │
                         │                     └─(:6333)┴──▶ Qdrant (qdrant_data)
                         └──────────────────────────────┘
```

Stack khởi động 4 service trong cùng bridge network `internal`: `nginx` mở cổng `80` và `443` làm reverse proxy (kèm rate limit và security headers), `agent` chạy nội bộ ở cổng `8000` và đợi `redis` lẫn `qdrant` ở trạng thái `service_healthy`, `redis` nghe cổng `6379` với volume `redis_data`, và `qdrant` nghe cổng `6333` với volume `qdrant_data`. Các service gọi nhau qua Docker DNS theo tên service (`http://agent:8000`, `redis://redis:6379/0`, `http://qdrant:6333`).

Kết quả test qua Nginx (`/health` và `/ask`):

```text
NAME                       SERVICE   STATUS                            PORTS
k5-day14-docker-agent-1    agent     Up 2 seconds (health: starting)   8000/tcp
k5-day14-docker-nginx-1    nginx     Up 2 seconds                      0.0.0.0:80->80/tcp, [::]:80->80/tcp, 0.0.0.0:443->443/tcp, [::]:443->443/tcp
k5-day14-docker-qdrant-1   qdrant    Up 13 seconds (healthy)           6333-6334/tcp
k5-day14-docker-redis-1    redis     Up 13 seconds (healthy)           6379/tcp
```

```http
# GET http://localhost/health
HTTP/1.1 200 OK
Server: nginx
Date: Thu, 26 Nov 2026 08:00:53 GMT
Content-Type: application/json
Content-Length: 95
Connection: keep-alive
X-Frame-Options: DENY
X-Content-Type-Options: nosniff
X-XSS-Protection: 1; mode=block

{"status":"ok","uptime_seconds":1.1,"version":"2.0.0","timestamp":"2026-11-26T08:00:53.133144"}
```

```http
# POST http://localhost/ask  -d '{"question":"Explain microservices"}'
HTTP/1.1 200 OK
Server: nginx
Date: Thu, 26 Nov 2026 08:01:27 GMT
Content-Type: application/json
Content-Length: 103
Connection: keep-alive
X-Frame-Options: DENY
X-Content-Type-Options: nosniff
X-XSS-Protection: 1; mode=block

{"answer":"Tôi là AI agent được deploy lên cloud. Câu hỏi của bạn đã được nhận."}
```

## Part 3: Cloud Deployment (CP6)

### Exercise 3.1 / 3.2: Deploy agent Part 6 (`06-lab-complete/`) lên Cloud

- Nền tảng chính: Render (Web Service chạy Docker image build từ `06-lab-complete/Dockerfile`, kết nối Render Key Value Redis)
- Public URL: https://day14-production-agent-jcok.onrender.com
- File chi tiết: [DEPLOYMENT.md](DEPLOYMENT.md)
- Screenshots:
  - [Dashboard](screenshots/dashboard.png)
  - [Service running](screenshots/running.png)
  - [Test results](screenshots/test.png)

Kết quả 4 lệnh tự kiểm CP6 trên URL public:

```text
GET  /health           -> 200   ({"status":"ok","environment":"production","uptime_seconds":194.5})
GET  /ready            -> 200   ({"status":"ready","environment":"production"})
POST /ask (no key)     -> 401
POST /ask (with key)   -> 200   ({"question":"What is deployment?","answer":"Deployment là quá trình đưa code từ máy bạn lên server để người khác dùng được.","usage":{"input_tokens":4,"output_tokens":19,"cost_usd":1.2e-05}})
```

### So sánh `railway.toml` và `render.yaml`

| Tiêu chí | `railway.toml` | `render.yaml` |
| --- | --- | --- |
| Định dạng & phạm vi | TOML, cấu hình cho 1 service đơn lẻ (`[build]`, `[deploy]`) | YAML Blueprint (IaC), khai báo được cả stack nhiều service (`services:`) trong 1 file |
| Cách khai báo build / start | `builder = "DOCKERFILE"` hoặc `"NIXPACKS"`, `startCommand` trong `[deploy]` | `runtime: docker` hoặc `runtime: python`, kèm `buildCommand`, `startCommand`, `region`, `plan`, `autoDeploy` |
| Health check | `healthcheckPath = "/health"`, `healthcheckTimeout = 30`, kèm `restartPolicyType` và `restartPolicyMaxRetries` | `healthCheckPath: /health` |
| Biến môi trường & secret | Không khai báo trong file; đặt qua Railway Dashboard hoặc CLI (`railway variables set`) | Khai báo trực tiếp ở `envVars:` với `value`, `sync: false` (nhập tay trên dashboard) hoặc `generateValue: true` (Render tự sinh secret) |
| Dịch vụ đi kèm (Redis) | Thêm riêng trên Railway Dashboard/CLI rồi tham chiếu `${{Redis.REDIS_URL}}` | Khai báo ngay trong cùng file `render.yaml` (`- type: redis` hoặc Key Value) |

`railway.toml` ngắn gọn vì chỉ lo phần build và deploy cho từng service, còn hạ tầng và biến môi trường quản lý qua UI hoặc CLI, hợp để dựng nhanh prototype. Trong khi đó `render.yaml` đi theo hướng Infrastructure as Code (Blueprint), gom cả web service, Redis, region, plan và khai báo `envVars` an toàn vào Git để đồng bộ và tái tạo môi trường giống nhau giữa các lần deploy.

### Exercise 3.3: GCP Cloud Run CI/CD (`03-cloud-deployment/production-cloud-run/`)

Pipeline trong `cloudbuild.yaml` chạy tự động theo 4 bước nối tiếp (`waitFor`) khi push lên nhánh `main`: bước `test` cài dependency và chạy `pytest` trong container `python:3.11-slim`, bước `build` đóng gói Docker image gắn tag `$COMMIT_SHA` và `latest` (dùng `--cache-from`), bước `push` đẩy image lên Container Registry (`gcr.io/$PROJECT_ID/ai-agent`), và bước `deploy` đưa image lên Cloud Run tại `asia-southeast1` với cấu hình `512Mi` RAM, `1 CPU`, auto-scale từ `min-instances=1` (tránh cold start) đến `max-instances=10`, lấy secret từ Google Secret Manager (`--set-secrets`).

Đi kèm là `service.yaml` khai báo dịch vụ Cloud Run dạng Knative `Service`: đặt `containerConcurrency: 80`, `timeoutSeconds: 60`, nạp `OPENAI_API_KEY` và `AGENT_API_KEY` từ `secretKeyRef`, đồng thời tách `livenessProbe` (`/health`) và `startupProbe` (`/ready`) để kiểm soát trạng thái container khi cập nhật phiên bản mới.

## Part 4: API Security (CP3)

### Exercise 4.1: API Key Authentication (`04-api-gateway/develop/`)

API key được kiểm tra trong dependency `verify_api_key` (`04-api-gateway/develop/app.py`, dòng 39-54). Hàm này đọc header `X-API-Key` bằng `APIKeyHeader(name="X-API-Key", auto_error=False)` rồi gắn vào endpoint `POST /ask` qua `_key: str = Depends(verify_api_key)` (dòng 70). Các endpoint public như `/` và `/health` không gắn dependency này.

Nếu thiếu header `X-API-Key`, server trả về `HTTP 401 Unauthorized` (`Missing API key...`). Nếu có header nhưng sai giá trị so với `AGENT_API_KEY`, server trả về `HTTP 403 Forbidden` (`Invalid API key.`).

Để rotate key an toàn mà không gián đoạn client, không hardcode key trong code mà lưu trong environment variable hoặc Secret Manager. Khi đổi key, cho phép đồng thời key cũ và key mới trong thời gian chuyển tiếp, cập nhật client sang key mới xong rồi mới thu hồi key cũ.

Output `curl -i` (401 không key và 200 có key):

```http
# Không có header X-API-Key -> 401 Unauthorized
HTTP/1.1 401 Unauthorized
date: Thu, 26 Nov 2026 08:15:48 GMT
server: uvicorn
content-length: 67
content-type: application/json

{"detail":"Missing API key. Include header: X-API-Key: <your-key>"}
```

```http
# Có header X-API-Key: secret-key-123 -> 200 OK
HTTP/1.1 200 OK
date: Thu, 26 Nov 2026 08:15:48 GMT
server: uvicorn
content-length: 114
content-type: application/json

{"question":"Hello","answer":"Agent đang hoạt động tốt! (mock response) Hỏi thêm câu hỏi đi nhé."}
```

### Exercise 4.2 & 4.3: JWT Authentication & Rate Limiting (`04-api-gateway/production/`)

Trong `auth.py`, client gửi `{"username": "student", "password": "demo123"}` tới `POST /auth/token` để lấy JWT ký bằng `HS256` (chứa `sub`, `role`, `iat`, `exp` với hạn 60 phút). Khi gọi `POST /ask`, client đính kèm header `Authorization: Bearer <TOKEN_MASKED>` để `verify_token` kiểm tra chữ ký và thời hạn mà không cần tra database.

`rate_limiter.py` dùng thuật toán Sliding Window Counter: mỗi user có một `deque` lưu timestamp các request trong cửa sổ `window_seconds = 60`, loại bỏ các timestamp cũ hơn 60 giây trước khi đếm. Giới hạn đặt ở mức 10 requests/60 giây cho `user` (`rate_limiter_user`) và 100 requests/60 giây cho `admin` (`rate_limiter_admin`). Ở `app.py` (dòng 141-142), server lấy `role = user["role"]` từ JWT để chọn limiter tương ứng; nếu muốn bỏ qua hoàn toàn cho admin thì thêm điều kiện `if role == "admin"` bỏ qua bước kiểm tra.

Output `curl -i` (200 với JWT hợp lệ và 429 khi vượt rate limit, đã che token):

```bash
# Lấy token: POST /auth/token (student / demo123) -> Bearer eyJhbGciOiJIUzI1...[MASKED]
# Gọi POST /ask lần 1 -> 200 OK:
```

```http
HTTP/1.1 200 OK
date: Thu, 26 Nov 2026 08:15:50 GMT
server: uvicorn
content-length: 184
content-type: application/json
x-content-type-options: nosniff
x-frame-options: DENY
x-xss-protection: 1; mode=block
referrer-policy: strict-origin-when-cross-origin

{"question":"Explain JWT","answer":"Agent đang hoạt động tốt! (mock response) Hỏi thêm câu hỏi đi nhé.","usage":{"requests_remaining":9,"budget_remaining_usd":1.6e-05}}
```

```text
# Vòng lặp gửi liên tiếp với token của user student (limit 10 req/phút):
Req 1..10: HTTP/1.1 200 OK
Req 11:    HTTP/1.1 429 Too Many Requests
```

```http
# Response đầy đủ ở Request thứ 11 -> 429 Too Many Requests:
HTTP/1.1 429 Too Many Requests
date: Thu, 26 Nov 2026 08:15:51 GMT
server: uvicorn
x-ratelimit-limit: 10
x-ratelimit-remaining: 0
x-ratelimit-reset: 1795681012
retry-after: 59
content-length: 98
content-type: application/json
x-content-type-options: nosniff
x-frame-options: DENY
x-xss-protection: 1; mode=block
referrer-policy: strict-origin-when-cross-origin

{"detail":{"error":"Rate limit exceeded","limit":10,"window_seconds":60,"retry_after_seconds":59}}
```

### Exercise 4.4: Cost Guard

Cách thiết kế Cost Guard với Redis gồm 4 bước:
1. Tạo key theo chu kỳ ngân sách, ví dụ theo tháng `budget:{user_id}:{YYYY-MM}` hoặc theo ngày `cost:{YYYY-MM-DD}`.
2. Trước khi gọi LLM (`check_budget`), đọc tổng chi phí hiện tại bằng `float(r.get(key) or 0)`. Nếu đã chạm hoặc vượt ngưỡng (`current + estimated_cost > budget` hoặc `current >= daily_budget_usd`), trả ngay `HTTP 402 Payment Required` và không gọi LLM.
3. Sau khi gọi LLM (`record_cost`), tính chi phí theo số token (`(input_tokens / 1000) * PRICE_INPUT + (output_tokens / 1000) * PRICE_OUTPUT`), cộng dồn bằng `r.incrbyfloat(key, cost)` và đặt TTL bằng `r.expire(key, ...)` để tự reset sang chu kỳ mới.
4. Lưu trên Redis thay vì RAM để nhiều worker/instance dùng chung một bộ đếm và giữ được dữ liệu khi restart.

Cần cả Rate Limiting lẫn Cost Guard vì hai lớp bảo vệ hai thứ khác nhau. Rate Limiting giới hạn tốc độ gọi (số request/phút) để tránh spam và quá tải server. Cost Guard giới hạn số tiền (USD) tiêu cho LLM, vì một user gọi rất chậm dưới mức rate limit vẫn có thể gửi prompt dài hoặc dùng model đắt làm tăng hóa đơn.

## Part 5: Scaling & Reliability (CP4)

### Exercise 5.1: Health check (`/health`) vs Readiness check (`/ready`)

Liveness probe (`GET /health`) kiểm tra tiến trình còn sống hay không và luôn trả `200 OK` khi process đang chạy, kể cả lúc Redis hay DB gặp sự cố. Nếu `/health` fail hoặc timeout, nền tảng (Docker, Kubernetes, Railway, Render) sẽ khởi động lại container.

Readiness probe (`GET /ready`) kiểm tra instance đã sẵn sàng nhận traffic chưa (load xong model, kết nối được Redis/DB, chưa vào trạng thái shutdown). Khi fail, endpoint trả `503 Service Unavailable` để load balancer ngừng gửi traffic vào instance đó mà không restart container. Việc tách riêng 2 probe giúp tránh vòng lặp restart liên tục khi chỉ có Redis tạm mất kết nối.

### Exercise 5.2: Graceful Shutdown (`SIGTERM`)

Khi rolling deploy hoặc scale down, container orchestrator gửi tín hiệu `SIGTERM` (khác với `SIGKILL` không thể bắt). Trong `05-scaling-reliability/develop/app.py`, `lifespan` kết hợp middleware `track_requests` và `timeout_graceful_shutdown=30` của `uvicorn` xử lý theo 4 bước:
1. Chuyển `_is_ready = False` để `/ready` trả `503`, báo load balancer ngừng đẩy request mới.
2. Theo dõi `_in_flight_requests` và chờ các request đang chạy hoàn thành (tối đa 30 giây).
3. Đóng tài nguyên và kết nối đang mở.
4. Thoát tiến trình với exit code `0`, không làm đứt ngang request của người dùng.

### Exercise 5.3: Stateless Design (Redis vs In-memory RAM)

Nếu lưu state trong RAM (`conversation_history = {}`), mỗi instance giữ một bộ nhớ riêng. Khi chạy nhiều instance sau load balancer, request 1 có thể rơi vào `instance-A` còn request 2 rơi vào `instance-B` khiến app không tìm thấy lịch sử hội thoại; restart container cũng làm mất toàn bộ session.

Bản `05-scaling-reliability/production/app.py` chuyển toàn bộ session và lịch sử chat sang Redis (`save_session` dùng `setex` với TTL 3600 giây, `load_session` đọc lại từ Redis). Nhờ vậy bất kỳ instance nào cũng xử lý được request tiếp theo của cùng một phiên.

### Exercise 5.4 & 5.5: Load Balancing (`--scale agent=3`) & `test_stateless.py`

Trạng thái stack sau lệnh `docker compose -p k5-day14-scaling up -d --build --scale agent=3`:

```text
NAME                       SERVICE   STATUS                    PORTS
k5-day14-scaling-agent-1   agent     Up 12 seconds (healthy)   8000/tcp
k5-day14-scaling-agent-2   agent     Up 12 seconds (healthy)   8000/tcp
k5-day14-scaling-agent-3   agent     Up 12 seconds (healthy)   8000/tcp
k5-day14-scaling-nginx-1   nginx     Up 11 seconds             0.0.0.0:8080->80/tcp, [::]:8080->80/tcp
k5-day14-scaling-redis-1   redis     Up 23 seconds (healthy)   6379/tcp
```

Output `python test_stateless.py`:

```text
============================================================
Stateless Scaling Demo
============================================================

Session ID: a720a51f-614a-45fd-8743-291a7552a686

Request 1: [instance-d3bb4c]
  Q: What is Docker?
  A: Container là cách đóng gói app để chạy ở mọi nơi. Build once, run anywhere!...

Request 2: [instance-080fb5]
  Q: Why do we need containers?
  A: Đây là câu trả lời từ AI agent (mock). Trong production, đây sẽ là response từ O...

Request 3: [instance-d3bb4c]
  Q: What is Kubernetes?
  A: Tôi là AI agent được deploy lên cloud. Câu hỏi của bạn đã được nhận....

Request 4: [instance-410b12]
  Q: How does load balancing work?
  A: Đây là câu trả lời từ AI agent (mock). Trong production, đây sẽ là response từ O...

Request 5: [instance-080fb5]
  Q: What is Redis used for?
  A: Tôi là AI agent được deploy lên cloud. Câu hỏi của bạn đã được nhận....

------------------------------------------------------------
Total requests: 5
Instances used: {'instance-d3bb4c', 'instance-080fb5', 'instance-410b12'}
✅ All requests served despite different instances!

--- Conversation History ---
Total messages: 10
  [user]: What is Docker?...
  [assistant]: Container là cách đóng gói app để chạy ở mọi nơi. Build once...
  [user]: Why do we need containers?...
  [assistant]: Đây là câu trả lời từ AI agent (mock). Trong production, đây...
  [user]: What is Kubernetes?...
  [assistant]: Tôi là AI agent được deploy lên cloud. Câu hỏi của bạn đã đư...
  [user]: How does load balancing work?...
  [assistant]: Đây là câu trả lời từ AI agent (mock). Trong production, đây...
  [user]: What is Redis used for?...
  [assistant]: Tôi là AI agent được deploy lên cloud. Câu hỏi của bạn đã đư...

✅ Session history preserved across all instances via Redis!
```

Cả 5 request thuộc cùng `session_id` (`a720a51f-614a-45fd-8743-291a7552a686`) được Nginx chia đều cho 3 instance khác nhau (`instance-d3bb4c`, `instance-080fb5`, `instance-410b12`). Khi gọi `GET /chat/{session_id}/history`, toàn bộ 10 messages (5 câu hỏi và 5 câu trả lời) vẫn còn đủ vì tất cả instance đọc/ghi chung dữ liệu trên Redis.

## Part 6: Final Project, Checklist Deliverable (`check_production_ready.py`) (CP5)

```text
================================================================
  📋 Checklist Deliverable
     ✅ Dockerfile (multi-stage, < 500 MB)
     ✅ docker-compose.yml (agent + redis)
     ✅ .dockerignore
     ✅ Health check endpoint (GET /health)
     ✅ Readiness endpoint (GET /ready)
     ✅ API Key authentication
     ✅ Rate limiting
     ✅ Cost guard
     ✅ Config từ environment variables
     ✅ Structured logging
     ✅ Graceful shutdown
     ✅ Public URL ready (Railway / Render config)
----------------------------------------------------------------
  Result: 12/12 tiêu chí đạt · 43/43 checks passed
  🎉 PASS 12/12 — PRODUCTION READY! Deploy nào!
================================================================
```

## AI Log

> Ghi lại các lần sử dụng AI trong quá trình làm bài theo [RULES.md](RULES.md).

| # | Phần / CP | Đã hỏi AI gì | Nhận được gì | Tự sửa & tự kiểm tra thế nào |
| --- | --- | --- | --- | --- |
| 1 | Tổng quan / CP1-CP8 | Phân tích yêu cầu lab Day 14, lộ trình CP1-CP8 và tạo khung `MISSION_ANSWERS.md` | Tổng hợp rubric, hợp đồng Part 6, lưu ý K5 và file khung trống | Kiểm tra đối chiếu với `CHECKPOINTS.md`, `RUBRIC.md`, `SUBMISSION.md` |
| 2 | CP1 (Part 1) | Chạy thử bản develop và điền mục Part 1 vào `MISSION_ANSWERS.md` | Output `curl -i` thực tế (`200 OK`), 6 anti-pattern kèm số dòng đối chiếu và bảng so sánh | Đối chiếu lại từng dòng code trong `01-localhost-vs-production/develop/app.py` và `production/` |
| 3 | CP2 (Part 2) | Build 2 Docker image (`develop`, `advanced`), chạy stack Docker Compose 4 service và điền mục Part 2 | Số đo thật (`1.67GB` xuống `240MB`, giảm `85.6%`), output curl container và Nginx (`200 OK`), sơ đồ kiến trúc và 4 câu trả lời 2.1 | Kiểm tra lại `docker images`, test `/health` và `/ask` qua Nginx rồi `docker compose down` |
| 4 | CP3 (Part 4) | Chạy thử API Key (`develop`), JWT cùng Rate Limit (`production`) và điền mục Part 4 | Output `curl -i` thật cho 401, 200, 429 (request thứ 11 bị chặn với `retry-after: 59`, đã che token) và phân tích Cost Guard | Kiểm tra lại `auth.py`, `rate_limiter.py`, `cost_guard.py` và tắt server sau khi chạy |
| 5 | CP4 (Part 5) | Chạy stack scaling (`--scale agent=3`) cùng `test_stateless.py` và điền mục Part 5 | Output thực tế 5 request phân tán qua 3 instance (`d3bb4c`, `080fb5`, `410b12`), history giữ đủ 10 messages qua Redis | Kiểm tra `docker compose ps`, kết quả `test_stateless.py` và dọn bằng `docker compose -p k5-day14-scaling down` |
| 6 | CP5 (Part 6) | Triển khai các `TODO` trong `06-lab-complete/` (config, Redis, auth, rate limit, cost guard, JSON log, graceful shutdown, multi-stage Dockerfile, compose, Railway/Render config) | Hoàn thiện 12 file trong `06-lab-complete/` theo đúng hợp đồng `README.md` | Chạy nguyên bản `python check_production_ready.py` trên Linux POSIX + Docker đạt `PASS 12/12` (`43/43 checks passed`, image `297 MB`, `docker stop` `0.8s`), giữ nguyên `check_production_ready.py` |
| 7 | CP6 (Part 3) | Hướng dẫn deploy Docker Hub lên Render (Existing Image), tạo `DEPLOYMENT.md`, chạy 4 lệnh tự kiểm CP6 và hoàn thiện Part 3 | Xác nhận live URL `https://day14-production-agent-jcok.onrender.com` trả đủ `200 / 200 / 401 / 200`, cập nhật `DEPLOYMENT.md` và `MISSION_ANSWERS.md` (không ghi secret) | Tự triển khai Redis và Web Service trên Render, đặt biến môi trường trên dashboard, tự chụp 3 ảnh lưu vào `screenshots/` |
| 8 | CP7 (Part 7 Bước 1) | Thêm metric `agent_question_length_chars`, chạy 7 bài `load_test.py` cùng 3 bài `run_eval.py`, bổ sung 2 mục KB (`jwt`, `hpa`), tạo `.github/workflows/eval.yml` và điền Mục 1-3 của `BENCHMARK_REPORT.md` | Xuất đủ 10 file JSON trong `reports/`, `eval_v2_fixed.json` đạt `23/23 (100%)` 0 regression (`Quality gate ✅ PASS`), điền khớp số liệu vào `BENCHMARK_REPORT.md` | Đối chiếu số liệu giữa `BENCHMARK_REPORT.md` và 10 file JSON trong `reports/`, giữ nguyên `golden_dataset.jsonl` |
| 9 | Biên tập văn phong | Rà soát và chỉnh lại giọng văn tự nhiên cho `MISSION_ANSWERS.md`, `BENCHMARK_REPORT.md` và `DEPLOYMENT.md` | Bản biên tập gọn, bớt gạch ngang và nhãn in đậm thừa | Kiểm tra lại toàn bộ số liệu, bảng biểu, code block và link giữ nguyên không đổi |
| 10 | CP8 (Part 7 Bước 2) | Sửa thiếu `PYTHONUSERBASE` trong `production/Dockerfile`, chạy Locust headless `scale=1` và `scale=3`, test `promtool`, trích trace chậm/lỗi cùng log JSON, kích alert firing và chụp 4 ảnh Part 7 | Đủ 2 file CSV (`scale_1_stats.csv`, `scale_3_stats.csv`), 4 ảnh Part 7 trong `screenshots/`, `AgentHighErrorRate` và `AgentHighLatencyP95` cùng firing, điền đủ Mục 4-6 `BENCHMARK_REPORT.md` | Đối chiếu 100% số liệu với CSV và log JSON, kiểm tra trực tiếp 4 ảnh chụp rồi dọn sạch stack (`docker compose -p k5-day14-observability down -v`) |
