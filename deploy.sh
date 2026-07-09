#!/bin/bash
#
# deploy.sh — build image Maikel Bot & deploy sebagai stack ke Docker Swarm (tameng)
#
# Mengikuti pola yang sudah dipakai buat stack lain di tameng:
#   - compose file per service disimpan di /opt/stacks/<nama>/
#   - .env di-source manual sebelum `docker stack deploy`
#     (`docker stack deploy` TIDAK baca .env otomatis)
#
# Ada 2 mode transfer image ke tameng, pilih salah satu lewat env var TRANSFER_MODE:
#   - "save"     (default) → build lokal, `docker save` jadi tar, scp ke tameng, `docker load` di sana.
#                 Cocok kalau belum ada private registry.
#   - "registry" → build & push ke registry (set REGISTRY_URL), tameng tinggal `docker pull`.
#
# Pakai:
#   ./deploy.sh                     # build + deploy pakai default di bawah
#   REMOTE_HOST=tameng.local ./deploy.sh
#   TRANSFER_MODE=registry REGISTRY_URL=registry.example.com ./deploy.sh
#
set -euo pipefail

# ── Konfigurasi (override lewat env var kalau perlu) ──────────────
REMOTE_HOST="${REMOTE_HOST:-tameng}"
REMOTE_USER="${REMOTE_USER:-root}"
REMOTE_STACK_DIR="${REMOTE_STACK_DIR:-/opt/stacks/maikel-bot}"
STACK_NAME="${STACK_NAME:-maikel-bot}"

IMAGE_NAME="${IMAGE_NAME:-maikel-bot}"
IMAGE_TAG="${IMAGE_TAG:-$(date +%Y%m%d-%H%M%S)}"
TRANSFER_MODE="${TRANSFER_MODE:-save}"   # save | registry
REGISTRY_URL="${REGISTRY_URL:-}"         # wajib diisi kalau TRANSFER_MODE=registry

LOCAL_ENV_FILE="${LOCAL_ENV_FILE:-.env}"

# ── Helper ─────────────────────────────────────────────────────────
log()  { echo -e "\033[1;36m[deploy]\033[0m $*"; }
die()  { echo -e "\033[1;31m[deploy] ERROR:\033[0m $*" >&2; exit 1; }

[ -f "docker-stack.yml" ] || die "docker-stack.yml tidak ditemukan. Jalankan script ini dari root project."
[ -f "$LOCAL_ENV_FILE" ]  || die "$LOCAL_ENV_FILE tidak ditemukan. Copy dari config/env.example dulu."

# ── 1. Build image ─────────────────────────────────────────────────
if [ "$TRANSFER_MODE" = "registry" ]; then
    [ -n "$REGISTRY_URL" ] || die "TRANSFER_MODE=registry butuh REGISTRY_URL diisi."
    FULL_IMAGE="${REGISTRY_URL}/${IMAGE_NAME}:${IMAGE_TAG}"
else
    FULL_IMAGE="${IMAGE_NAME}:${IMAGE_TAG}"
fi

log "Build image ${FULL_IMAGE} ..."
docker build -t "${FULL_IMAGE}" -t "${IMAGE_NAME}:latest" .

# ── 2. Kirim image ke tameng ────────────────────────────────────────
if [ "$TRANSFER_MODE" = "registry" ]; then
    log "Push ${FULL_IMAGE} ke registry ..."
    docker push "${FULL_IMAGE}"
else
    log "Save image jadi tar & kirim ke ${REMOTE_HOST} lewat scp ..."
    TMP_TAR="/tmp/${IMAGE_NAME}-${IMAGE_TAG}.tar"
    docker save "${FULL_IMAGE}" -o "${TMP_TAR}"
    scp "${TMP_TAR}" "${REMOTE_USER}@${REMOTE_HOST}:/tmp/"
    ssh "${REMOTE_USER}@${REMOTE_HOST}" "docker load -i /tmp/$(basename "${TMP_TAR}") && rm -f /tmp/$(basename "${TMP_TAR}")"
    rm -f "${TMP_TAR}"
fi

# ── 3. Sync docker-stack.yml + .env ke /opt/stacks/maikel-bot ──────
log "Sync docker-stack.yml & .env ke ${REMOTE_HOST}:${REMOTE_STACK_DIR} ..."
ssh "${REMOTE_USER}@${REMOTE_HOST}" "mkdir -p ${REMOTE_STACK_DIR}"
scp docker-stack.yml "${REMOTE_USER}@${REMOTE_HOST}:${REMOTE_STACK_DIR}/docker-stack.yml"
scp "${LOCAL_ENV_FILE}" "${REMOTE_USER}@${REMOTE_HOST}:${REMOTE_STACK_DIR}/.env"

# ── 4. Deploy stack ─────────────────────────────────────────────────
log "Deploy stack '${STACK_NAME}' di ${REMOTE_HOST} ..."
ssh "${REMOTE_USER}@${REMOTE_HOST}" "cd ${REMOTE_STACK_DIR} && \
    export MAIKEL_IMAGE=${IMAGE_NAME} && export MAIKEL_TAG=${IMAGE_TAG} && \
    set -a && source .env && set +a && \
    docker stack deploy -c docker-stack.yml ${STACK_NAME} --with-registry-auth"

log "Selesai. Cek status:"
echo "  ssh ${REMOTE_USER}@${REMOTE_HOST} 'docker service ls | grep ${STACK_NAME}'"
echo "  ssh ${REMOTE_USER}@${REMOTE_HOST} 'docker service logs -f ${STACK_NAME}_app'"
