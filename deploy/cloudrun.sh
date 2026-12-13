#!/usr/bin/env bash
# Deploy the backend to Google Cloud Run.
#
#   deploy/cloudrun.sh --env FILE [--dry-run] [--tag TAG] [--skip-build]
#
# 1. builds the image for linux/amd64 and pushes it to Artifact Registry
#    (REGION-docker.pkg.dev/PROJECT/AR_REPO/plate-backend:<git short sha>)
# 2. creates or updates the Cloud Run job plate-backend-migrate and runs it
#    (alembic upgrade head), waiting for it to finish
# 3. deploys the Cloud Run service plate-backend: Cloud SQL connection, its own
#    service account, settings from deploy/service-contract.md, secrets from
#    Secret Manager
#
# FILE is the shared Plate env file (plate/deploy/env/example.env documents it).
# One-time project setup (APIs, Cloud SQL, secrets, service accounts) is
# plate/deploy/setup-gcp.sh. --dry-run prints every command and runs none.
set -euo pipefail

usage() { sed -n 2,16p "$0" | sed 's/^# \{0,1\}//'; }
die() { echo "error: $*" >&2; exit 1; }

DRY_RUN=false ENV_FILE="" TAG="" SKIP_BUILD=false
while [ $# -gt 0 ]; do
  case $1 in
    --env) [ $# -ge 2 ] || die "--env needs a file"; ENV_FILE=$2; shift 2 ;;
    --dry-run) DRY_RUN=true; shift ;;
    --tag) [ $# -ge 2 ] || die "--tag needs a value"; TAG=$2; shift 2 ;;
    --skip-build) SKIP_BUILD=true; shift ;;
    -h|--help) usage; exit 0 ;;
    *) usage >&2; die "unknown argument: $1" ;;
  esac
done
[ -n "$ENV_FILE" ] || { usage >&2; die "--env FILE is required"; }
[ -f "$ENV_FILE" ] || die "env file not found: $ENV_FILE"
set -a
# shellcheck disable=SC1090
. "$ENV_FILE"
set +a
cd "$(dirname "$0")/.."

# Prints a command the way a shell would read it back.
show() {
  local out="+" a q="'\\''"
  for a in "$@"; do
    if [[ $a =~ ^[A-Za-z0-9_./:=@,+%-]+$ ]]; then out+=" $a"; else out+=" '${a//\'/$q}'"; fi
  done
  echo "$out"
}
run() { show "$@"; $DRY_RUN || "$@"; }

for v in PROJECT REGION SQL_INSTANCE APP_DOMAIN; do
  [ -n "${!v:-}" ] || die "$v is not set in $ENV_FILE"
done

SERVICE=${BACKEND_SERVICE:-plate-backend}
JOB=$SERVICE-migrate
AR_REPO=${AR_REPO:-plate}
SA=${BACKEND_SA:-plate-backend}@$PROJECT.iam.gserviceaccount.com
SCHEDULER_SA=${SCHEDULER_SA:-plate-scheduler}@$PROJECT.iam.gserviceaccount.com
SQL_CONNECTION=$PROJECT:$REGION:$SQL_INSTANCE
if [ -z "$TAG" ]; then
  TAG=$(git rev-parse --short HEAD 2>/dev/null) || die "not a git checkout; pass --tag"
  if [ -n "$(git status --porcelain 2>/dev/null)" ]; then
    echo "warning: uncommitted changes; they are built into the image, tagged $TAG-dirty" >&2
    TAG=$TAG-dirty
  fi
fi
IMAGE=$REGION-docker.pkg.dev/$PROJECT/$AR_REPO/plate-backend:$TAG

# Settings (deploy/service-contract.md, section 4). "|" separates them so values may hold commas.
ENV_VARS="CORS_ORIGINS=${CORS_ORIGINS:-https://$APP_DOMAIN}"
ENV_VARS+="|FIREBASE_PROJECT_ID=${FIREBASE_PROJECT_ID:-$PROJECT}"
ENV_VARS+="|PUBSUB_PROJECT=$PROJECT"
ENV_VARS+="|PUBSUB_TOPIC=${PUBSUB_TOPIC:-plate-events}"
# fallback path: through the shared domain, so it doesn't depend on the engine's run.app URL
ENV_VARS+="|ENGINE_EVENTS_URL=${ENGINE_EVENTS_URL:-https://$APP_DOMAIN/engine/internal/events}"
ENV_VARS+="|OUTBOX_FLUSH_SA=$SCHEDULER_SA"
ENV_VARS+="|OUTBOX_FLUSH_AUDIENCE=${OUTBOX_FLUSH_AUDIENCE:-plate-outbox-flush}"
[ -z "${JWT_EXPIRE_MINUTES:-}" ] || ENV_VARS+="|JWT_EXPIRE_MINUTES=$JWT_EXPIRE_MINUTES"
[ -z "${OLLAMA_BASE_URL:-}" ] || ENV_VARS+="|OLLAMA_BASE_URL=$OLLAMA_BASE_URL"
[ -z "${BACKEND_EXTRA_ENV:-}" ] || ENV_VARS+="|$BACKEND_EXTRA_ENV"

DB_SECRET="DATABASE_URL=${BACKEND_DB_SECRET:-plate-backend-database-url}:latest"
SECRETS="$DB_SECRET,SECRET_KEY=plate-secret-key:latest,EVENTS_SECRET=plate-events-secret:latest"

$DRY_RUN && echo "# dry run: nothing below is executed"
echo "# backend $IMAGE -> $SERVICE ($REGION, $PROJECT)"

if ! $SKIP_BUILD; then
  run gcloud auth configure-docker "$REGION-docker.pkg.dev" --quiet
  run docker buildx build --platform linux/amd64 -t "$IMAGE" --push .
fi

run gcloud run jobs deploy "$JOB" \
  --project "$PROJECT" --region "$REGION" \
  --image "$IMAGE" \
  --command alembic --args upgrade,head \
  --service-account "$SA" \
  --set-cloudsql-instances "$SQL_CONNECTION" \
  --set-secrets "$DB_SECRET" \
  --tasks 1 --max-retries 0 --task-timeout 600s \
  --quiet
run gcloud run jobs execute "$JOB" --project "$PROJECT" --region "$REGION" --wait

run gcloud run deploy "$SERVICE" \
  --project "$PROJECT" --region "$REGION" --platform managed \
  --image "$IMAGE" \
  --service-account "$SA" \
  --add-cloudsql-instances "$SQL_CONNECTION" \
  --set-env-vars "^|^$ENV_VARS" \
  --set-secrets "$SECRETS" \
  --cpu "${BACKEND_CPU:-1}" --memory "${BACKEND_MEMORY:-512Mi}" \
  --min-instances "${BACKEND_MIN_INSTANCES:-0}" --max-instances "${BACKEND_MAX_INSTANCES:-3}" \
  --concurrency 40 --timeout 300 \
  --allow-unauthenticated \
  --quiet

echo "# backend deployed: $IMAGE"
