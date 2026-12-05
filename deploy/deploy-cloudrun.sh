#!/usr/bin/env bash
# =============================================================================
# ReviewX AI — Google Cloud Run Deployment Script
# Builds Dockerfile.cloudrun remotely via Cloud Build, pushes to Artifact
# Registry, and deploys a unified single-container Cloud Run service with
# SSE-safe timeouts (--timeout=300) and --session-affinity.
# =============================================================================
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"

# Load defaults from .env if present (without overriding exported shell variables)
if [[ -f "${ROOT_DIR}/.env" ]]; then
  while IFS='=' read -r key value; do
    [[ -z "${key}" || "${key}" =~ ^[[:space:]]*# ]] && continue
    key="$(echo "${key}" | xargs)"
    value="${value%\"}"
    value="${value#\"}"
    value="${value%\'}"
    value="${value#\'}"
    if [[ -z "${!key+x}" ]]; then
      export "${key}=${value}"
    fi
  done < "${ROOT_DIR}/.env"
fi

DRY_RUN="${DRY_RUN:-false}"
SKIP_BUILD="${SKIP_BUILD:-false}"
IMAGE_TAG="${IMAGE_TAG:-$(date -u +%Y%m%d-%H%M%S)}"

usage() {
  cat <<EOF
Usage: $(basename "$0") [OPTIONS]

Options:
  --project <id>         Google Cloud project ID (default: \$GOOGLE_CLOUD_PROJECT)
  --region <region>      Cloud Run & Artifact Registry region (default: us-central1)
  --service <name>       Cloud Run service name (default: reviewx-ai)
  --repo <name>          Artifact Registry Docker repo name (default: reviewx-ai)
  --tag <tag>            Container image tag (default: UTC timestamp)
  --secret <name:ver>    Secret Manager ref for GEMINI_API_KEY (e.g. gemini-api-key:latest)
  --skip-build           Skip Cloud Build step and deploy existing image tag
  --dry-run              Print gcloud commands without executing them
  -h, --help             Show this help message
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --project)
      GOOGLE_CLOUD_PROJECT="$2"
      shift 2
      ;;
    --region)
      GOOGLE_CLOUD_REGION="$2"
      shift 2
      ;;
    --service)
      CLOUD_RUN_SERVICE="$2"
      shift 2
      ;;
    --repo)
      ARTIFACT_REGISTRY_REPO="$2"
      shift 2
      ;;
    --tag)
      IMAGE_TAG="$2"
      shift 2
      ;;
    --secret)
      GEMINI_API_KEY_SECRET="$2"
      shift 2
      ;;
    --skip-build)
      SKIP_BUILD="true"
      shift
      ;;
    --dry-run)
      DRY_RUN="true"
      shift
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    *)
      echo "Error: Unknown option '$1'" >&2
      usage >&2
      exit 1
      ;;
  esac
done

if ! command -v gcloud >/dev/null 2>&1; then
  echo "Error: 'gcloud' CLI is not installed or not in PATH." >&2
  exit 1
fi

PROJECT_ID="${GOOGLE_CLOUD_PROJECT:-$(gcloud config get-value project 2>/dev/null || true)}"
REGION="${GOOGLE_CLOUD_REGION:-us-central1}"
SERVICE_NAME="${CLOUD_RUN_SERVICE:-reviewx-ai}"
AR_REPO="${ARTIFACT_REGISTRY_REPO:-reviewx-ai}"
GEMINI_MODEL="${GEMINI_MODEL:-gemini-2.5-flash}"
GEMINI_TTS_MODEL="${GEMINI_TTS_MODEL:-gemini-2.5-flash-preview-tts}"
REVIEWX_MOCK_MODE="${REVIEWX_MOCK_MODE:-auto}"
GEMINI_API_KEY_SECRET="${GEMINI_API_KEY_SECRET:-}"
GEMINI_API_KEY="${GEMINI_API_KEY:-}"

if [[ -z "${PROJECT_ID}" || "${PROJECT_ID}" == "your-gcp-project-id" || "${PROJECT_ID}" == "(unset)" ]]; then
  echo "Error: GOOGLE_CLOUD_PROJECT must be set (via .env, env var, or --project)." >&2
  exit 1
fi

IMAGE_URI="${REGION}-docker.pkg.dev/${PROJECT_ID}/${AR_REPO}/${SERVICE_NAME}:${IMAGE_TAG}"
LATEST_URI="${REGION}-docker.pkg.dev/${PROJECT_ID}/${AR_REPO}/${SERVICE_NAME}:latest"

run_cmd() {
  if [[ "${DRY_RUN}" == "true" ]]; then
    printf '[dry-run] '
    printf '%q ' "$@"
    printf '\n'
  else
    "$@"
  fi
}

echo "==> ReviewX AI Cloud Run Deployment"
echo "    Project:  ${PROJECT_ID}"
echo "    Region:   ${REGION}"
echo "    Service:  ${SERVICE_NAME}"
echo "    Image:    ${IMAGE_URI}"
echo "    Dry Run:  ${DRY_RUN}"

# 1. Ensure Artifact Registry repository exists
if [[ "${DRY_RUN}" == "true" ]]; then
  echo "==> [dry-run] Checking/creating Artifact Registry repo '${AR_REPO}' in '${REGION}'"
  run_cmd gcloud artifacts repositories create "${AR_REPO}" \
    --repository-format=docker \
    --location="${REGION}" \
    --project="${PROJECT_ID}" \
    --description="ReviewX AI container images" \
    --quiet
else
  if ! gcloud artifacts repositories describe "${AR_REPO}" \
    --location="${REGION}" \
    --project="${PROJECT_ID}" >/dev/null 2>&1; then
    echo "==> Creating Artifact Registry repository '${AR_REPO}' in '${REGION}'..."
    gcloud artifacts repositories create "${AR_REPO}" \
      --repository-format=docker \
      --location="${REGION}" \
      --project="${PROJECT_ID}" \
      --description="ReviewX AI container images" \
      --quiet
  fi
fi

# 2. Build & push unified Dockerfile.cloudrun via Cloud Build
if [[ "${SKIP_BUILD}" != "true" ]]; then
  BUILD_TMPDIR="$(mktemp -d)"
  BUILD_CONFIG="${BUILD_TMPDIR}/cloudbuild.yaml"
  trap 'rm -rf "${BUILD_TMPDIR}"' EXIT

  cat > "${BUILD_CONFIG}" <<EOF
steps:
  - name: gcr.io/cloud-builders/docker
    args:
      - build
      - -f
      - Dockerfile.cloudrun
      - -t
      - ${IMAGE_URI}
      - -t
      - ${LATEST_URI}
      - .
images:
  - ${IMAGE_URI}
  - ${LATEST_URI}
options:
  logging: CLOUD_LOGGING_ONLY
EOF

  echo "==> Building image via Cloud Build using Dockerfile.cloudrun..."
  run_cmd gcloud builds submit "${ROOT_DIR}" \
    --project="${PROJECT_ID}" \
    --region="${REGION}" \
    --config="${BUILD_CONFIG}" \
    --quiet
else
  echo "==> Skipping build (--skip-build). Deploying ${IMAGE_URI}..."
fi

# 3. Assemble Cloud Run deployment flags
ENV_VARS="GEMINI_MODEL=${GEMINI_MODEL},GEMINI_TTS_MODEL=${GEMINI_TTS_MODEL},REVIEWX_MOCK_MODE=${REVIEWX_MOCK_MODE}"
DEPLOY_ARGS=(
  gcloud run deploy "${SERVICE_NAME}"
  --project="${PROJECT_ID}"
  --region="${REGION}"
  --image="${IMAGE_URI}"
  --port=8080
  --allow-unauthenticated
  --timeout=300
  --memory=1Gi
  --cpu=1
  --min-instances=0
  --max-instances=5
  --session-affinity
  --quiet
)

if [[ -n "${GEMINI_API_KEY_SECRET}" ]]; then
  echo "==> Attaching GEMINI_API_KEY from Secret Manager (${GEMINI_API_KEY_SECRET})"
  DEPLOY_ARGS+=(--set-secrets="GEMINI_API_KEY=${GEMINI_API_KEY_SECRET}")
elif [[ -n "${GEMINI_API_KEY}" ]]; then
  echo "==> Passing GEMINI_API_KEY via environment variable (consider Secret Manager for production)"
  ENV_VARS="${ENV_VARS},GEMINI_API_KEY=${GEMINI_API_KEY}"
else
  echo "==> No GEMINI_API_KEY or secret configured; service will default to Simulation Mode."
fi

DEPLOY_ARGS+=(--set-env-vars="${ENV_VARS}")

# 4. Deploy to Cloud Run
echo "==> Deploying '${SERVICE_NAME}' to Cloud Run..."
run_cmd "${DEPLOY_ARGS[@]}"

if [[ "${DRY_RUN}" != "true" ]]; then
  SERVICE_URL="$(gcloud run services describe "${SERVICE_NAME}" \
    --project="${PROJECT_ID}" \
    --region="${REGION}" \
    --format="value(status.url)")"
  echo ""
  echo "==> Deployment complete!"
  echo "    URL:    ${SERVICE_URL}"
  echo "    Health: ${SERVICE_URL}/api/health"
fi
