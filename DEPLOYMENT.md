# Deployment Information — Day 14 Lab

## Public URL

https://day14-production-agent-jcok.onrender.com

## Platform

- **Platform:** Render (Web Service — Existing Docker Image từ Docker Hub build từ [06-lab-complete/Dockerfile](06-lab-complete/Dockerfile))
- **Redis:** Render Key Value (Redis) cùng region, kết nối qua Internal URL (`REDIS_URL`)
- **Config file:** [06-lab-complete/render.yaml](06-lab-complete/render.yaml) và [06-lab-complete/Dockerfile](06-lab-complete/Dockerfile)

## Environment Variables Set (trên Render Dashboard — không lưu secret trong Git)

- `ENVIRONMENT=production`
- `AGENT_API_KEY` *(set thủ công / generate trên Dashboard, không commit vào repo)*
- `REDIS_URL` *(Internal Redis URL của Render Key Value)*
- `RATE_LIMIT_PER_MINUTE=10`
- `DAILY_BUDGET_USD=1.0`
- `PORT` *(Render tự động inject, Dockerfile lắng nghe `${PORT:-8000}`)*

## Test Commands (4 lệnh tự kiểm CP6)

Đặt biến môi trường `BASE` và `AGENT_API_KEY` trong terminal trước khi chạy:

```bash
export BASE="https://day14-production-agent-jcok.onrender.com"
export AGENT_API_KEY="<YOUR_API_KEY>"

# 1. Liveness probe -> 200
curl -sS -o /dev/null -w '%{http_code}\n' "$BASE/health"

# 2. Readiness probe (kiểm tra kết nối Redis) -> 200
curl -sS -o /dev/null -w '%{http_code}\n' "$BASE/ready"

# 3. POST /ask không có API key -> 401
curl -sS -o /dev/null -w '%{http_code}\n' -X POST "$BASE/ask" \
  -H 'Content-Type: application/json' \
  -d '{"question":"Hello"}'

# 4. POST /ask có X-API-Key hợp lệ -> 200
curl -sS -o /dev/null -w '%{http_code}\n' -X POST "$BASE/ask" \
  -H 'Content-Type: application/json' \
  -H "X-API-Key: $AGENT_API_KEY" \
  -d '{"question":"Hello"}'
```

### Health Check & Sample API Call

```bash
curl "$BASE/health"
# Expected: {"status":"ok","environment":"production","uptime_seconds":...}

curl -X POST "$BASE/ask" \
  -H "X-API-Key: $AGENT_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"user_id": "test", "question": "What is deployment?"}'
# Expected: 200 OK kèm JSON {"question": "...", "answer": "...", "usage": {...}}
```

## Screenshots

- [Deployment dashboard](screenshots/dashboard.png)
- [Service running](screenshots/running.png)
- [Test results](screenshots/test.png)
