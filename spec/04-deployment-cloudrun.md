# Local Docker & Google Cloud Run Deployment Specification — ReviewX AI

| Attribute | Value |
| :--- | :--- |
| **Document ID** | `RX-DEP-004` |
| **System Name** | ReviewX AI |
| **Version** | `1.0.0` |
| **Status** | Final Specification |
| **Related Specs** | [01-srs.md](01-srs.md), [02-architecture.md](02-architecture.md) |

---

## 1. Deployment Topologies

ReviewX AI supports two containerized deployment topologies optimized for their respective environments:

| Aspect | Local Development (`docker-compose.yml`) | Production (`Dockerfile.cloudrun` on Google Cloud Run) |
| :--- | :--- | :--- |
| **Container Count** | 2 containers (`backend` + `frontend`) | 1 unified multi-stage container (FastAPI + static Vite SPA) |
| **Public Entrypoint** | `http://localhost:3000` (Nginx) & `http://localhost:8000` (FastAPI) | `https://<service>-<hash>.<region>.run.app` (`${PORT:-8080}`) |
| **API Routing** | Nginx reverse proxy `/api/` -> `http://backend:8000/api/` | Same-origin FastAPI router (`/api/*`) + SPA static fallback (`STATIC_DIR=/app/static`) |
| **CORS Requirement** | Permissive local CORS on FastAPI + same-origin via Nginx | Zero cross-origin configuration required (single origin) |
| **Secret Injection** | Local `.env` file (gitignored) | Google Cloud Secret Manager (`--set-secrets GEMINI_API_KEY=...`) |
| **SSE Streaming** | Unbuffered Nginx proxy (`proxy_buffering off`, `300s` read timeout) | Native HTTP/1.1 & HTTP/2 streaming (`--timeout=300`, `--session-affinity`) |

---

## 2. Local Development Architecture (Docker Compose & Makefile)

### 2.1 Container Services (`docker-compose.yml`)
- **`backend` Service**:
  - Build context: `./backend` (`backend/Dockerfile`, Python 3.12 Slim, non-root runtime user).
  - Port mapping: `8000:8000`.
  - Environment variables (loaded with defaults and optional `.env` overrides):
    - `PORT=8000`
    - `GEMINI_API_KEY=${GEMINI_API_KEY:-}`
    - `GEMINI_MODEL=${GEMINI_MODEL:-gemini-2.5-flash}`
    - `GEMINI_TTS_MODEL=${GEMINI_TTS_MODEL:-gemini-2.5-flash-preview-tts}`
    - `REVIEWX_MOCK_MODE=${REVIEWX_MOCK_MODE:-auto}`
    - `REVIEWX_SIM_DELAY_MS=${REVIEWX_SIM_DELAY_MS:-350}`
  - Healthcheck: Polls `http://localhost:8000/api/health` at short intervals to gate frontend startup.
- **`frontend` Service**:
  - Build context: `./frontend` (`frontend/Dockerfile`, multi-stage `node:20-alpine` -> `nginx:1.27-alpine`).
  - Port mapping: `3000:80`.
  - Dependency: `depends_on: backend (condition: service_healthy)`.

### 2.2 Nginx SSE Reverse Proxy Configuration (`frontend/nginx.conf`)
To guarantee unbuffered Server-Sent Events delivery through the local frontend container, Nginx MUST configure the `/api/` location block with:
```nginx
location /api/ {
    proxy_pass http://backend:8000/api/;
    proxy_http_version 1.1;
    proxy_set_header Host $host;
    proxy_set_header X-Real-IP $remote_addr;
    proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
    proxy_set_header Connection '';
    proxy_buffering off;
    proxy_cache off;
    chunked_transfer_encoding off;
    proxy_read_timeout 300s;
}
```
Static SPA routes fall back cleanly via `try_files $uri $uri/ /index.html;`.

### 2.3 Operational `Makefile` Targets

| Command | Action | Purpose |
| :--- | :--- | :--- |
| `make start` | `docker compose up -d --build` | Builds images if needed, starts both services detached, and prints local URLs (`http://localhost:3000`, `http://localhost:8000/api/health`). |
| `make down` | `docker compose down --remove-orphans` | Cleanly stops and removes containers and compose networks. |
| `make build` | `docker compose build` | Builds local Docker images without starting services. |
| `make logs` | `docker compose logs -f` | Streams combined stdout/stderr logs from `backend` and `frontend`. |
| `make status` | `docker compose ps` | Displays running container health and port mappings. |
| `make test` | Backend `pytest` + Frontend `npm run build` | Executes automated API test suite and TypeScript/Vite production build verification. |
| `make clean` | `docker compose down -v --remove-orphans` | Stops containers and removes anonymous volumes and orphaned resources. |
| `make deploy-cloudrun` | `./deploy/deploy-cloudrun.sh` | Invokes parameterized Google Cloud Run build and deployment workflow. |
| `make help` | Prints formatted target summary | Self-documenting command reference. |

### 2.4 Environment Configuration (`.env.example` & `.dockerignore`)
- **`.env.example`** defines canonical variable names and defaults:
  - `GEMINI_API_KEY` (leave empty for deterministic Simulation Mode)
  - `GEMINI_MODEL=gemini-2.5-flash`
  - `GEMINI_TTS_MODEL=gemini-2.5-flash-preview-tts`
  - `REVIEWX_MOCK_MODE=auto`
  - `REVIEWX_SIM_DELAY_MS=350`
  - `GOOGLE_CLOUD_PROJECT`
  - `GOOGLE_CLOUD_REGION=us-central1`
  - `CLOUD_RUN_SERVICE=reviewx-ai`
  - `ARTIFACT_REGISTRY_REPO=reviewx-ai`
  - `GEMINI_API_KEY_SECRET` (optional Secret Manager reference, e.g., `gemini-api-key:latest`)
- **`.dockerignore`** excludes `.git`, `node_modules`, `__pycache__`, `.venv`, `dist`, `.env`, `.DS_Store`, `*.pyc`, and `spec/` to keep build contexts minimal and prevent accidental secret inclusion.

---

## 3. Google Cloud Run Production Architecture

### 3.1 Unified Single-Service Container (`Dockerfile.cloudrun`)
Production Cloud Run deployment uses a two-stage unified container image:

```mermaid
flowchart LR
    S1["Stage 1: node:20-alpine\nInstall frontend deps & npm run build\n-> /app/frontend/dist"]
    S2["Stage 2: python:3.12-slim\nInstall backend/requirements.txt\nCopy backend/app + /app/static\nNon-root user · STATIC_DIR=/app/static"]
    CR["Google Cloud Run Service\nuvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8080} --workers 1"]

    S1 -->|"COPY --from=frontend-builder"| S2
    S2 --> CR
```

Key container invariants:
1. **Dynamic Port Binding**: Honors the Cloud Run-injected `PORT` environment variable (default `8080`).
2. **Unified Static SPA Serving**: `STATIC_DIR=/app/static` causes `backend/app/main.py` to serve static assets and fall back unmatched non-`/api/*` routes to `/app/static/index.html`.
3. **Single Uvicorn Worker (`--workers 1`)**: Preserves consistency of in-memory `ReviewSession` records and SSE event queues within each Cloud Run container instance while relying on Cloud Run horizontal instance autoscaling for traffic growth.
4. **Non-Root Security**: Creates and switches to a dedicated non-privileged user prior to `CMD`.

### 3.2 Cloud Run Service Parameters & SSE Tuning
Production deployments MUST configure the following Cloud Run flags:

| Flag | Value | Rationale |
| :--- | :--- | :--- |
| `--timeout` | `300` | Allows long-running multi-agent evaluations and 3-round adversarial debate SSE streams without premature 504 termination. |
| `--session-affinity` | Enabled | Routes consecutive requests from the same client (`POST /api/reviews`, `GET /api/reviews/{id}/stream`, `POST /api/audio/briefing`, and `parent_session_id` delta re-evaluations) to the same warm container instance. |
| `--memory` | `1Gi` | Provides ample headroom for `pypdf`/`python-docx` parsing, concurrent asyncio tasks, and in-memory session storage. |
| `--cpu` | `1` | Sufficient for I/O-bound async Gemini API calls and SSE multiplexing. |
| `--min-instances` | `0` | Enables cost-efficient scale-to-zero during idle periods (optionally raise to `1` for zero cold-start latency). |
| `--max-instances` | `5` | Caps concurrent scale-out and upstream Gemini API quota consumption. |
| `--allow-unauthenticated` | Configurable | Public web access by default; replace with `--no-allow-unauthenticated` + IAP/IAM for restricted institutional deployments. |

### 3.3 Secret Management (`GEMINI_API_KEY`)
In production, `GEMINI_API_KEY` MUST be stored in **Google Cloud Secret Manager** rather than plaintext build args or checked-in files:
1. Create secret:
   ```bash
   printf '%s' "$GEMINI_API_KEY" | gcloud secrets create gemini-api-key --data-file=-
   ```
2. Grant the Cloud Run runtime service account least-privilege read access (`roles/secretmanager.secretAccessor`) to the `gemini-api-key` secret.
3. Mount the secret at runtime via `--set-secrets=GEMINI_API_KEY=gemini-api-key:latest`.
4. If deployed without a secret, ReviewX AI automatically operates in deterministic **Simulation Mode** (`mode: "simulation"`).

### 3.4 Cloud Build Pipeline (`cloudbuild.yaml`)
`cloudbuild.yaml` automates image build, registry push, and Cloud Run rollout:
1. **Build Step**: Builds `Dockerfile.cloudrun` tagging `$REGION-docker.pkg.dev/$PROJECT_ID/$REPO/$SERVICE:$COMMIT_SHA` (or configurable substitution variables).
2. **Push Step**: Pushes the built image to Google Artifact Registry.
3. **Deploy Step**: Executes `gcloud run deploy` with `--timeout=300`, `--memory=1Gi`, `--cpu=1`, `--min-instances=0`, `--max-instances=5`, `--session-affinity`, and configured environment/secret bindings.

### 3.5 Parameterized Deployment Script (`deploy/deploy-cloudrun.sh`)
`deploy/deploy-cloudrun.sh` provides a single-command interactive/CI deployment wrapper that:
- Validates required tools (`gcloud`) and configuration (`GOOGLE_CLOUD_PROJECT`, `GOOGLE_CLOUD_REGION`, `CLOUD_RUN_SERVICE`).
- Submits a Cloud Build job using `Dockerfile.cloudrun` (avoiding local architecture mismatch on Apple Silicon vs `linux/amd64` Cloud Run nodes).
- Optionally binds `GEMINI_API_KEY` from Secret Manager (`GEMINI_API_KEY_SECRET` or `--secret <name:ver>`, e.g. `gemini-api-key:latest`) or environment variable when provided, or deploys cleanly in Simulation Mode when omitted. Also supports `--dry-run` and `--skip-build` flags for safe pre-flight validation.
- Prints the live Cloud Run service URL and verifies `/api/health` after rollout.

---

## 4. Operational Runbook & Verification

### 4.1 Post-Deployment Verification Checklist
After starting locally (`make start`) or deploying to Cloud Run (`BASE_URL`):
1. **Health Probe**:
   ```bash
   curl -sf "${BASE_URL}/api/health"
   ```
   Confirm HTTP `200`, `"status": "ok"`, and expected `"mode"` (`"live"` or `"simulation"`).
2. **SPA Delivery**:
   ```bash
   curl -sf "${BASE_URL}/" | grep -q "<div id=\"root\">"
   ```
3. **End-to-End Review & Unbuffered SSE Stream**:
   ```bash
   SESSION_ID=$(curl -sf -X POST "${BASE_URL}/api/reviews" \
     -H "Content-Type: application/json" \
     -d '{"title":"Smoke Test","content":"We evaluate a model on N=120 single-center records with random split achieving 0.94 AUROC."}' \
     | python3 -c "import sys,json; print(json.load(sys.stdin)['session_id'])")

   curl -N -sf "${BASE_URL}/api/reviews/${SESSION_ID}/stream"
   ```
   Verify incremental delivery of `session_started`, `extraction_completed`, `agent_completed` (x4), `debate_triggered`, `debate_turn`, `debate_resolved`, `chair_completed`, and `review_completed`.

### 4.2 Troubleshooting Common Issues

| Symptom | Likely Cause | Resolution |
| :--- | :--- | :--- |
| SSE events arrive all at once at the end of a review | Proxy buffering enabled on Nginx or intermediate gateway | Verify `proxy_buffering off;` and `X-Accel-Buffering: no` in `frontend/nginx.conf` and `routes.py`. |
| `GET /api/health` reports `"mode": "simulation"` despite key set | `GEMINI_API_KEY` not exported into container or `REVIEWX_MOCK_MODE=true` | Check `.env` (local) or `--set-secrets` (Cloud Run) and ensure `REVIEWX_MOCK_MODE=auto`. |
| `404 Session not found` across Cloud Run requests | Multiple Cloud Run instances without session affinity | Confirm `--session-affinity` and `--workers 1` are active on the Cloud Run revision. |
| Audio briefing falls back to browser speech | Running in Simulation Mode or `GEMINI_TTS_MODEL` unavailable/quota limited | Verify `GEMINI_API_KEY` and `GEMINI_TTS_MODEL=gemini-2.5-flash-preview-tts`; browser fallback is expected and non-fatal. |
