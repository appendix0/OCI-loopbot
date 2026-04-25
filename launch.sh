#!/usr/bin/env bash
set -u
HERE="$(cd "$(dirname "$0")" && pwd)"
# shellcheck disable=SC1091
source "$HERE/config.env"

LOG="$HERE/launch.log"
SUCCESS="$HERE/SUCCESS.json"

log() { printf '[%s] %s\n' "$(date '+%Y-%m-%d %H:%M:%S')" "$*" | tee -a "$LOG"; }

log "=== retry loop starting (interval=${SLEEP_SEC}s, shape=A1.Flex ${OCPUS}ocpu/${MEMORY_GB}GB) ==="
attempt=0
while true; do
  attempt=$((attempt + 1))
  log "attempt #${attempt}"

  out=$(oci compute instance launch \
    --availability-domain "$AD" \
    --compartment-id "$COMPARTMENT_ID" \
    --shape "VM.Standard.A1.Flex" \
    --shape-config "{\"ocpus\":${OCPUS},\"memoryInGBs\":${MEMORY_GB}}" \
    --image-id "$IMAGE_ID" \
    --subnet-id "$SUBNET_ID" \
    --assign-public-ip true \
    --display-name "$DISPLAY_NAME" \
    --ssh-authorized-keys-file "$SSH_PUB_FILE" \
    --boot-volume-size-in-gbs "$BOOT_GB" \
    2>&1)
  rc=$?

  if [[ $rc -eq 0 ]]; then
    log "SUCCESS — capacity secured"
    printf '%s\n' "$out" > "$SUCCESS"
    log "instance JSON saved to $SUCCESS"
    for _ in 1 2 3 4 5 6 7 8 9 10; do printf '\a'; sleep 0.2; done
    log "=== EXITING ==="
    exit 0
  fi

  first_line=$(printf '%s' "$out" | tr -d '\r' | grep -m1 -Ei 'out of host capacity|limitexceeded|notauthorized|internalerror|toomanyrequests|error|message' | head -c 200)
  if printf '%s' "$out" | grep -qiE 'out of host capacity|capacity.*unavailable'; then
    log "capacity unavailable (retrying)"
  elif printf '%s' "$out" | grep -qiE 'limitexceeded|quota'; then
    log "HARD STOP: limit/quota hit — $first_line"
    log "=== EXITING (fix quota/limits before rerun) ==="
    exit 2
  elif printf '%s' "$out" | grep -qiE 'notauthorized|authorization failed'; then
    log "HARD STOP: auth problem — $first_line"
    log "=== EXITING (check IAM policy) ==="
    exit 3
  else
    log "transient error (rc=$rc): $first_line"
  fi

  sleep "$SLEEP_SEC"
done
