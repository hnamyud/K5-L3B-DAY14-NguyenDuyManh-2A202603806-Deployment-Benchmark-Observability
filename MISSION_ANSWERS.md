# Day 14 Lab — Mission Answers

> **Môn:** AICB-P1 · Day 14 — Deployment, Benchmark & Observability
> **Lưu ý:** Không ghi email, số điện thoại, API key thật hay JWT token thật (nhớ che token trước khi dán).

---

## Part 1: Localhost vs Production (CP1)

### Exercise 1.1: Anti-patterns phát hiện trong `01-localhost-vs-production/develop/app.py`

1. **Hardcode secrets trong mã nguồn (`develop/app.py` dòng 17–18):**
   - Gán trực tiếp `OPENAI_API_KEY = "sk-hardcoded-fake-key-never-do-this"` và `DATABASE_URL = "postgresql://admin:password123@localhost:5432/mydb"`. Nếu push lên GitHub sẽ lộ credential ngay lập tức.
   - **Cách bản production sửa:** `production/config.py` (dòng 27, 32, 37–46) đọc toàn bộ secret qua `os.getenv(...)` và có hàm `validate()` fail-fast nếu thiếu `AGENT_API_KEY` khi `ENVIRONMENT=production`.
2. **Không có quản lý cấu hình tập trung, hardcode `DEBUG = True` và `MAX_TOKENS = 500` (`develop/app.py` dòng 21–22):**
   - Không thể đổi cấu hình giữa `development`, `staging`, `production` mà không sửa code.
   - **Cách bản production sửa:** `production/config.py` (dòng 14–50) tách cấu hình vào `@dataclass class Settings` đọc từ biến môi trường theo chuẩn 12-Factor.
3. **Dùng `print()` thay cho structured logging và log lộ API key (`develop/app.py` dòng 33–34, 38):**
   - Dùng `print(f"[DEBUG] Using key: {OPENAI_API_KEY}")` vừa khó gom/lọc log trên hệ thống tập trung vừa làm rò rỉ secret ra log.
   - **Cách bản production sửa:** `production/app.py` (dòng 28–32, 111–122) dùng `logging` định dạng JSON có `time`, `level`, `event`, chỉ log metadata (`question_length`, `client_ip`, `response_length`), không log secret.
4. **Không có Health Check (`/health`) và Readiness Check (`/ready`) (`develop/app.py`):**
   - Chỉ có `/` và `/ask`; khi tiến trình treo hoặc chưa khởi tạo xong, cloud platform và load balancer không biết để restart hoặc tạm ngừng route traffic.
   - **Cách bản production sửa:** `production/app.py` (dòng 135–162) bổ sung `GET /health` (liveness probe trả `status`, `uptime_seconds`, `version`) và `GET /ready` (readiness probe trả `503` khi `is_ready = False`).
5. **Hardcode `host="localhost"`, `port=8000` và bật `reload=True` (`develop/app.py` dòng 49–54):**
   - `host="localhost"` khiến container không nhận được kết nối từ bên ngoài; `port=8000` cố định không nhận `PORT` do Railway/Render cấp; `reload=True` tốn tài nguyên và gây không ổn định ở production.
   - **Cách bản production sửa:** `production/config.py` (dòng 17–19) và `production/app.py` (dòng 194–199) bind `0.0.0.0`, đọc `PORT` từ env và chỉ bật `reload=settings.debug` khi `DEBUG=true`.
6. **Không có lifecycle / graceful shutdown (`develop/app.py`):**
   - Khi container nhận `SIGTERM` lúc deploy mới hoặc scale down, tiến trình tắt đột ngột làm đứt ngang request đang xử lý.
   - **Cách bản production sửa:** `production/app.py` (dòng 39–68, 180–189) dùng `lifespan` chuyển `is_ready = False`, chờ request đang chạy hoàn tất rồi mới đóng, kết hợp xử lý `signal.SIGTERM`.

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
| **Config & Secrets** | Hardcode `OPENAI_API_KEY`, `DATABASE_URL`, `DEBUG`, `MAX_TOKENS` ngay trong code | Đọc toàn bộ từ biến môi trường qua `Settings` (`os.getenv`), có `.env.example` và `validate()` | Tránh lộ secret trên Git; cùng 1 artifact/image chạy linh hoạt ở dev, staging, production mà không sửa code; fail-fast khi thiếu cấu hình bắt buộc. |
| **Health / Readiness check** | Không có `/health` và `/ready` | Có `GET /health` (liveness) và `GET /ready` (readiness, trả 503 khi chưa sẵn sàng) | Platform dựa vào `/health` để tự restart khi app treo; load balancer dựa vào `/ready` để chỉ route traffic khi app đã khởi tạo xong và không gửi traffic khi đang shutdown. |
| **Logging** | Dùng `print()` text thuần, in cả `OPENAI_API_KEY` | Structured JSON logging qua `logging`, không log secret | Log JSON dễ parse, tìm kiếm, lọc và tạo cảnh báo trên Loki/Datadog/Cloud Logging; tránh rò rỉ thông tin nhạy cảm qua log. |
| **Graceful Shutdown** | Không xử lý, tắt đột ngột khi bị kill | Dùng `lifespan` (set `is_ready = False`, chờ request in-flight xong) + `SIGTERM` handler | Đảm bảo zero-downtime khi rolling deploy hoặc scale down, không làm hỏng request đang xử lý dở của người dùng. |
| **Host / Port / Reload** | `host="localhost"`, `port=8000`, `reload=True` | `host="0.0.0.0"`, đọc `PORT` từ env, `reload=settings.debug` | `0.0.0.0` cho phép nhận traffic từ bên ngoài container; đọc `PORT` là bắt buộc trên Railway/Render/Cloud Run; tắt `reload` giúp ổn định và tiết kiệm CPU/RAM ở production. |
| **API Input & CORS** | Nhận `question` qua query param, không cấu hình CORS | Nhận JSON body, validate trả `422` khi thiếu `question`, cấu hình `CORSMiddleware` theo `ALLOWED_ORIGINS` | Chuẩn hóa giao tiếp REST API, chặn input rỗng rõ ràng và kiểm soát origin được phép gọi API từ trình duyệt. |

---

## Part 2: Docker (CP2)

### Exercise 2.1: Trả lời 4 câu hỏi về Dockerfile (`02-docker/develop/Dockerfile`)

1. **Base image là gì?**
   - `python:3.11` (full Debian + Python 3.11 distribution, bao gồm nhiều công cụ hệ thống/build không cần thiết ở runtime nên dung lượng lớn ~1+ GB).
2. **Working directory là gì?**
   - `/app` (đặt bằng `WORKDIR /app`; mọi lệnh `COPY`, `RUN`, `CMD` sau đó đều chạy tương đối trong thư mục này).
3. **Tại sao `COPY requirements.txt` trước khi `COPY` source code?**
   - Để tận dụng **Docker layer cache**. `requirements.txt` ít thay đổi hơn source code (`app.py`). Khi chỉ sửa code mà không đổi thư viện, Docker tái sử dụng cache của layer `RUN pip install -r requirements.txt` và chỉ rebuild các layer copy code phía sau, giúp build nhanh hơn rất nhiều.
4. **`CMD` vs `ENTRYPOINT` khác nhau thế nào?**
   - `ENTRYPOINT` định nghĩa tiến trình chính cố định của container (khó bị ghi đè trừ khi truyền cờ `--entrypoint`).
   - `CMD` định nghĩa lệnh chạy mặc định (hoặc tham số mặc định cho `ENTRYPOINT`) và **dễ dàng bị ghi đè** khi truyền tham số ở cuối lệnh `docker run <image> <cmd>`.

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

- **Stage 1 (`builder` — `FROM python:3.11-slim AS builder`):** Cài build tools (`gcc`, `libpq-dev`) và chạy `pip install --no-cache-dir --user -r requirements.txt` để biên dịch & cài toàn bộ Python packages vào `/root/.local`.
- **Stage 2 (`runtime` — `FROM python:3.11-slim AS runtime`):** Tạo user non-root (`appuser`), chỉ `COPY --from=builder /root/.local /home/appuser/.local` cùng source code (`main.py`, `utils/mock_llm.py`), thêm `HEALTHCHECK` và chạy `uvicorn` với 2 workers dưới quyền `appuser`.
- **Tại sao image nhỏ hơn:**
  1. Dùng base `python:3.11-slim` thay vì `python:3.11` full.
  2. Loại bỏ hoàn toàn compiler (`gcc`, `libpq-dev`, headers, build cache) ở stage `builder` — không mang vào image cuối, vừa giảm mạnh dung lượng vừa giảm bề mặt tấn công bảo mật.
- **Kết quả đo thực tế (`docker images my-agent`):**
  - `my-agent:develop`: **1.67 GB** (`1,590.5 MiB` / `1,667,783,984 bytes`)
  - `my-agent:advanced`: **240 MB** (`228.7 MiB` / `239,815,338 bytes`)
  - Chênh lệch giảm: **85.6%**

```text
REPOSITORY   TAG        IMAGE ID       SIZE
my-agent     advanced   cacee8f23a39   240MB
my-agent     develop    684eeb18081a   1.67GB
```

### Exercise 2.4: Docker Compose stack (`02-docker/production/`)

**Sơ đồ kiến trúc các service (Agent, Redis, Qdrant, Nginx):**

```text
                         ┌──────────────────────────────┐
                         │  Docker network: internal    │
                         │                              │
Client ──(:80/:443)──▶ Nginx ──(:8000)──▶ Agent (FastAPI) ──(:6379)──▶ Redis (redis_data)
                         │                     │        │
                         │                     └─(:6333)┴──▶ Qdrant (qdrant_data)
                         └──────────────────────────────┘
```

- **Các service được khởi động:** `nginx` (cổng public `80`, `443`, reverse proxy + rate limit + security headers), `agent` (cổng nội bộ `8000`, chỉ giao tiếp qua `internal` network, `depends_on` `redis` & `qdrant` ở trạng thái `service_healthy`), `redis` (`6379`, persistent volume `redis_data`), `qdrant` (`6333`, persistent volume `qdrant_data`).
- **Cách giao tiếp:** Qua Docker DNS trên bridge network `internal` bằng tên service (`http://agent:8000`, `redis://redis:6379/0`, `http://qdrant:6333`).

**Kết quả test qua Nginx (`/health` và `/ask`):**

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

---

## Part 3: Cloud Deployment (CP6)

### Exercise 3.1 / 3.2: Deploy agent Part 6 (`06-lab-complete/`) lên Cloud

- **Nền tảng chính:** Render (Web Service chạy Docker image từ `06-lab-complete/Dockerfile` + Render Key Value Redis)
- **Public URL:** https://day14-production-agent-jcok.onrender.com
- **File chi tiết:** [DEPLOYMENT.md](DEPLOYMENT.md)
- **Screenshots:**
  - [Dashboard](screenshots/dashboard.png)
  - [Service running](screenshots/running.png)
  - [Test results](screenshots/test.png)

**Kết quả 4 lệnh tự kiểm CP6 (chạy trực tiếp trên URL public):**

```text
GET  /health           -> 200   ({"status":"ok","environment":"production","uptime_seconds":194.5})
GET  /ready            -> 200   ({"status":"ready","environment":"production"})
POST /ask (no key)     -> 401
POST /ask (with key)   -> 200   ({"question":"What is deployment?","answer":"Deployment là quá trình đưa code từ máy bạn lên server để người khác dùng được.","usage":{"input_tokens":4,"output_tokens":19,"cost_usd":1.2e-05}})
```

### So sánh `railway.toml` và `render.yaml`

| Tiêu chí | `railway.toml` | `render.yaml` |
| --- | --- | --- |
| **Định dạng & phạm vi** | TOML, cấu hình cho **1 service** đơn lẻ (`[build]`, `[deploy]`) | YAML Blueprint (IaC), khai báo được **cả stack nhiều service** (`services:`) trong 1 file |
| **Cách khai báo build / start** | `builder = "DOCKERFILE"` hoặc `"NIXPACKS"`, `startCommand` trong `[deploy]` | `runtime: docker` hoặc `runtime: python` kèm `buildCommand`, `startCommand`, `region`, `plan`, `autoDeploy` |
| **Health check** | `healthcheckPath = "/health"`, `healthcheckTimeout = 30`, kèm `restartPolicyType` / `restartPolicyMaxRetries` | `healthCheckPath: /health` |
| **Biến môi trường & secret** | Không khai báo trong `railway.toml`; đặt qua Railway Dashboard hoặc CLI (`railway variables set`) | Khai báo trực tiếp mục `envVars:` với `value`, `sync: false` (nhập tay trên dashboard) hoặc `generateValue: true` (Render tự sinh secret) |
| **Dịch vụ đi kèm (Redis)** | Thêm riêng trên Railway Dashboard/CLI rồi tham chiếu biến `${{Redis.REDIS_URL}}` | Có thể khai báo ngay trong cùng file `render.yaml` (`- type: redis` hoặc Key Value) |

**Nhận xét khác nhau và lý do:**
- `railway.toml` tối giản, tập trung vào build/deploy cho từng service để triển khai nhanh (prototype/MVP), còn hạ tầng và biến môi trường quản lý qua UI/CLI.
- `render.yaml` theo hướng **Infrastructure as Code (Blueprint)** nên mô tả đầy đủ kiến trúc (web service, Redis, region, plan, `envVars` an toàn với `sync: false`/`generateValue: true`) trong Git để đồng bộ và tái tạo môi trường nhất quán.

### Exercise 3.3: GCP Cloud Run CI/CD (`03-cloud-deployment/production-cloud-run/`)

- Pipeline CI/CD trong `cloudbuild.yaml` tự động chạy 4 bước tuần tự (`waitFor`) khi push lên nhánh `main`: **(1) `test`** cài dependency và chạy `pytest` trong container `python:3.11-slim` → **(2) `build`** đóng gói Docker image gắn tag `$COMMIT_SHA` và `latest` (tận dụng `--cache-from`) → **(3) `push`** đẩy image lên Container Registry (`gcr.io/$PROJECT_ID/ai-agent`) → **(4) `deploy`** triển khai lên Cloud Run (`asia-southeast1`) với giới hạn tài nguyên (`512Mi`, `1 CPU`), auto-scale `min-instances=1` (tránh cold start) đến `max-instances=10`, và inject secret từ Google Secret Manager (`--set-secrets`).
- Song song đó, `service.yaml` mô tả dịch vụ Cloud Run dạng Infrastructure as Code (Knative `Service`): cấu hình `containerConcurrency: 80`, `timeoutSeconds: 60`, đọc `OPENAI_API_KEY` và `AGENT_API_KEY` từ `secretKeyRef`, đồng thời tách rõ `livenessProbe` (`/health`) và `startupProbe` (`/ready`) để đảm bảo zero-downtime deployment.

---

## Part 4: API Security (CP3)

### Exercise 4.1: API Key Authentication (`04-api-gateway/develop/`)

- **API key được kiểm tra ở đâu:** Trong dependency `verify_api_key` (`04-api-gateway/develop/app.py`, dòng 39–54) đọc header `X-API-Key` bằng `APIKeyHeader(name="X-API-Key", auto_error=False)` và gắn vào endpoint `POST /ask` qua `_key: str = Depends(verify_api_key)` (dòng 70). Các endpoint public như `/` và `/health` không gắn dependency này.
- **Điều gì xảy ra nếu thiếu / sai key:**
  - Thiếu header `X-API-Key` → trả `HTTP 401 Unauthorized` (`Missing API key...`).
  - Có header nhưng khác `AGENT_API_KEY` → trả `HTTP 403 Forbidden` (`Invalid API key.`).
- **Cách rotate key an toàn:** Không hardcode key trong code; lưu key trong environment variable / Secret Manager (hỗ trợ danh sách key hợp lệ gồm key cũ + key mới trong thời gian chuyển tiếp → cập nhật client sang key mới → thu hồi key cũ).

**Output `curl -i` (401 không key & 200 có key):**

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

- **Flow JWT (`auth.py`):** Client gọi `POST /auth/token` với `{"username": "student", "password": "demo123"}` để nhận JWT ký bằng `HS256` (chứa `sub`, `role`, `iat`, `exp` = 60 phút), sau đó gửi `Authorization: Bearer <TOKEN_MASKED>` lên `POST /ask`; server xác minh chữ ký stateless qua `verify_token`.
- **Thuật toán rate limiting sử dụng (`rate_limiter.py`):** **Sliding Window Counter** (dùng `deque` lưu timestamp các request của từng user trong cửa sổ `window_seconds = 60`, loại bỏ timestamp quá 60s trước khi đếm).
- **Giới hạn requests/minute:**
  - `user` (`rate_limiter_user`): **10 requests / 60 giây**
  - `admin` (`rate_limiter_admin`): **100 requests / 60 giây**
- **Cách phân quyền / bypass limit cho admin:** Trong `app.py` (dòng 141–142), sau khi decode JWT lấy `role = user["role"]`, server chọn limiter theo role (`limiter = rate_limiter_admin if role == "admin" else rate_limiter_user`). Nếu muốn bypass hoàn toàn cho admin thì chỉ cần `if role == "admin": skip check`.

**Output `curl -i` (200 với JWT hợp lệ & 429 khi vượt rate limit — ĐÃ CHE TOKEN):**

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

- **Cách thiết kế Cost Guard với Redis:**
  1. Tạo key theo chu kỳ ngân sách, ví dụ theo tháng `budget:{user_id}:{YYYY-MM}` (hoặc theo ngày `cost:{YYYY-MM-DD}`).
  2. **Trước khi gọi LLM (`check_budget`):** Đọc tổng chi phí hiện tại từ Redis (`float(r.get(key) or 0)`). Nếu đã đạt/vượt ngưỡng (`current + estimated_cost > budget` hoặc `current >= daily_budget_usd`) → chặn ngay bằng `HTTP 402 Payment Required` (không gọi LLM).
  3. **Sau khi gọi LLM (`record_cost`):** Tính chi phí thực tế `cost = (input_tokens / 1000) * PRICE_INPUT + (output_tokens / 1000) * PRICE_OUTPUT`, cộng dồn nguyên tử bằng `r.incrbyfloat(key, cost)` và đặt TTL (`r.expire(key, ...)`) để tự reset sang chu kỳ mới.
  4. Lưu trên **Redis** thay vì RAM để nhiều worker/instance dùng chung một bộ đếm chi phí và không bị mất khi restart.
- **Tại sao cần cả Rate Limiting lẫn Cost Guard?**
  - **Rate Limiting** bảo vệ **tốc độ truy cập & tài nguyên server** (chống spam/DDoS, giới hạn số request/phút).
  - **Cost Guard** bảo vệ **ngân sách tiền (USD)** — vì ngay cả khi user gọi rất chậm (nằm dưới rate limit), họ vẫn có thể gửi prompt cực dài hoặc dùng model đắt tiền làm hóa đơn LLM tăng vọt. Cần cả hai lớp để bảo vệ toàn diện.

---

## Part 5: Scaling & Reliability (CP4)

### Exercise 5.1: Health check (`/health`) vs Readiness check (`/ready`)

- **Liveness probe (`GET /health`):** Kiểm tra tiến trình app còn sống hay không (luôn trả `200 OK` khi process đang chạy, không phụ thuộc Redis hay DB). Nếu `/health` fail hoặc timeout, nền tảng (Docker, Kubernetes, Railway, Render) sẽ **restart container**.
- **Readiness probe (`GET /ready`):** Kiểm tra instance đã sẵn sàng nhận traffic chưa (ví dụ: đã load xong model, kết nối được Redis/DB, không đang trong quá trình shutdown). Nếu fail, endpoint trả **`503 Service Unavailable`** để load balancer **tạm ngừng route traffic** vào instance này nhưng **không restart** container.
- **Tách biệt 2 probe là bắt buộc** vì nếu Redis tạm mất kết nối mà `/health` cũng fail, platform sẽ restart liên tục toàn bộ container (crash loop) thay vì chỉ tạm ngừng route qua `/ready`.

### Exercise 5.2: Graceful Shutdown (`SIGTERM`)

- Khi container orchestrator thực hiện rolling deploy hoặc scale down, nó gửi tín hiệu **`SIGTERM`** (khác `SIGKILL` không thể bắt).
- Trong `05-scaling-reliability/develop/app.py`, `lifespan` kết hợp middleware `track_requests` và `timeout_graceful_shutdown=30` của `uvicorn` thực hiện đúng quy trình 4 bước:
  1. Đặt `_is_ready = False` để `/ready` trả `503` (load balancer ngừng gửi request mới).
  2. Theo dõi `_in_flight_requests` và chờ toàn bộ request đang xử lý hoàn tất (tối đa 30s).
  3. Đóng sạch tài nguyên / kết nối.
  4. Thoát tiến trình với **exit code `0`** (không làm đứt ngang request đang chạy của người dùng).

### Exercise 5.3: Stateless Design (Redis vs In-memory RAM)

- **Vấn đề khi lưu state trong RAM (`conversation_history = {}`):** Mỗi container/instance có vùng nhớ riêng. Khi scale ngang nhiều instance sau load balancer, request 1 của user vào `instance-A`, request 2 vào `instance-B` sẽ không thấy lịch sử hội thoại; đồng thời restart container sẽ mất toàn bộ dữ liệu.
- **Giải pháp Stateless (`05-scaling-reliability/production/app.py`):** Tách toàn bộ session/history ra **Redis** (`save_session` dùng `setex` có TTL 3600s, `load_session` đọc từ Redis). Bất kỳ instance nào cũng có thể xử lý mọi request của mọi user một cách đồng nhất.

### Exercise 5.4 & 5.5: Load Balancing (`--scale agent=3`) & `test_stateless.py`

**Trạng thái stack (`docker compose -p k5-day14-scaling up -d --build --scale agent=3`):**

```text
NAME                       SERVICE   STATUS                    PORTS
k5-day14-scaling-agent-1   agent     Up 12 seconds (healthy)   8000/tcp
k5-day14-scaling-agent-2   agent     Up 12 seconds (healthy)   8000/tcp
k5-day14-scaling-agent-3   agent     Up 12 seconds (healthy)   8000/tcp
k5-day14-scaling-nginx-1   nginx     Up 11 seconds             0.0.0.0:8080->80/tcp, [::]:8080->80/tcp
k5-day14-scaling-redis-1   redis     Up 23 seconds (healthy)   6379/tcp
```

**Output `python test_stateless.py`:**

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

**Giải thích kết quả:**
- 5 request liên tiếp thuộc cùng 1 `session_id` (`a720a51f-614a-45fd-8743-291a7552a686`) được Nginx load balancer phân phối đều sang cả **3 instance khác nhau** (`instance-d3bb4c`, `instance-080fb5`, `instance-410b12`).
- Khi gọi `GET /chat/{session_id}/history`, toàn bộ **10 messages** (5 câu hỏi + 5 câu trả lời) vẫn còn nguyên vẹn vì mọi instance đều đọc/ghi cùng một nguồn trạng thái chung trên Redis. Nhờ thiết kế stateless, hệ thống có thể scale ngang hoặc thay thế instance lỗi mà không mất phiên người dùng.

---

## Part 6: Final Project — Checklist Deliverable (`check_production_ready.py`) (CP5)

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

---

## AI Log

> Ghi lại các lần sử dụng AI trong quá trình làm bài (hỏi khái niệm, debug, gợi ý code Part 6 hoặc câu trả lời) theo [RULES.md](RULES.md).

| # | Phần / CP | Đã hỏi AI gì | Nhận được gì | Tự sửa & tự kiểm tra thế nào |
| --- | --- | --- | --- | --- |
| 1 | Tổng quan / CP1–CP8 | Phân tích yêu cầu lab Day 14, lộ trình CP1–CP8 và tạo khung `MISSION_ANSWERS.md` | Tổng hợp rubric, hợp đồng Part 6, lưu ý K5 và file khung trống | Kiểm tra lại đối chiếu với `CHECKPOINTS.md`, `RUBRIC.md`, `SUBMISSION.md` |
| 2 | CP1 (Part 1) | Chạy thực tế bản develop và điền mục Part 1 vào `MISSION_ANSWERS.md` | Output `curl -i` thực tế (`200 OK`), 6 anti-pattern kèm dòng code đối chiếu và bảng so sánh Develop vs Production | Đối chiếu lại từng dòng code trong `01-localhost-vs-production/develop/app.py` và `production/` |
| 3 | CP2 (Part 2) | Build 2 Docker image (`develop`, `advanced`), chạy stack Docker Compose 4 service và điền mục Part 2 | Số đo thật (`1.67GB` → `240MB`, giảm `85.6%`), output curl container & Nginx (`200 OK`), sơ đồ kiến trúc và 4 câu trả lời 2.1 | Kiểm tra lại `docker images`, chạy test `/health` và `/ask` qua Nginx rồi `docker compose down` sạch |
| 4 | CP3 (Part 4) | Chạy thử API Key (`develop`), JWT + Rate Limit (`production`) và điền mục Part 4 | Output `curl -i` thật cho 401, 200, 429 (request thứ 11 bị chặn với `retry-after: 59`, đã che token) và phân tích Cost Guard | Kiểm tra lại logic `auth.py`, `rate_limiter.py`, `cost_guard.py` và xác nhận đã tắt server sạch |
| 5 | CP4 (Part 5) | Chạy stack scaling (`--scale agent=3`) + `test_stateless.py` và điền mục Part 5 | Output thực tế 5 request phân tán qua 3 instance (`d3bb4c`, `080fb5`, `410b12`), history giữ đủ 10 messages qua Redis, giải thích health/ready/SIGTERM/stateless | Kiểm tra `docker compose ps`, xác nhận kết quả `test_stateless.py` và `docker compose -p k5-day14-scaling down` sạch |
| 6 | CP5 (Part 6) | Triển khai toàn bộ `TODO` trong `06-lab-complete/` (config, Redis, auth, rate limit, cost guard, JSON log, graceful shutdown, multi-stage Dockerfile, compose, Railway/Render config) | Hoàn thiện 12 file trong `06-lab-complete/` theo đúng hợp đồng `README.md` | Chạy nguyên bản `python check_production_ready.py` trên Linux POSIX + Docker đạt `PASS 12/12` (`43/43 checks passed`, image `297 MB`, `docker stop` `0.8s`), giữ nguyên không sửa `check_production_ready.py` |
| 7 | CP6 (Part 3) | Hướng dẫn deploy Docker Hub → Render (Existing Image) + tạo `DEPLOYMENT.md`, chạy 4 lệnh tự kiểm CP6 và hoàn thiện Part 3 | Xác nhận live URL `https://day14-production-agent-jcok.onrender.com` trả đủ `200 / 200 / 401 / 200`, cập nhật `DEPLOYMENT.md` & `MISSION_ANSWERS.md` (không ghi secret) | Tự triển khai Redis + Web Service trên Render, đặt biến môi trường trên dashboard, tự chụp 3 ảnh lưu vào `screenshots/` |
