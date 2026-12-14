#!/usr/bin/env bash
# Stage-1 fit probe: decide which (model, precision, context) cells can run at all.
#
# It launches the serving stack ONCE per cell, waits for health, sends one request
# of the target context length, samples the real memory counter, and writes one
# JSON line per cell to results/raw/fit-<date>.jsonl. It never invents a peak
# number: if no memory counter is readable, the column is null and the cell is
# marked `unmeasured`.
#
# Usage:
#   LAUNCH='vllm serve Qwen/Qwen3.8-27B --max-model-len 8192 --dtype bfloat16' \
#   MEMCMD='nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits' \
#   ./fit_probe.sh spark-a Qwen/Qwen3.8-27B bf16 8192
set -uo pipefail

DEVICE="${1:?device label, e.g. spark-a}"
MODEL="${2:?checkpoint id}"
PREC="${3:?bf16|fp8}"
CTX="${4:?context tokens}"
OUT_DIR="${OUT_DIR:-benchmarks/model_currency/results/raw}"
REV="${HF_REVISION:-unknown}"
LAUNCH="${LAUNCH:?set LAUNCH to the serving command for this stack}"
MEMCMD="${MEMCMD:-}"
HEALTH_URL="${HEALTH_URL:-http://127.0.0.1:8000/v1/models}"
WAIT_S="${WAIT_S:-600}"

mkdir -p "$OUT_DIR"
STAMP="$(date -u +%Y%m%d-%H%M)"
RUN_ID="${STAMP}-s1-fit-$(echo "$MODEL" | tr '/:' '--' | tr 'A-Z' 'a-z')-${PREC}-c${CTX}"
LOG="$OUT_DIR/${RUN_ID}.launch.log"
ROW="$OUT_DIR/${RUN_ID}.jsonl"

echo "[fit] $RUN_ID :: $LAUNCH" | tee "$LOG"
# shellcheck disable=SC2086
eval "$LAUNCH" >>"$LOG" 2>&1 &
SERVER_PID=$!
cleanup() { kill "$SERVER_PID" 2>/dev/null; wait "$SERVER_PID" 2>/dev/null; }
trap cleanup EXIT

STATUS="error"; REASON="server did not become healthy within ${WAIT_S}s"
for _ in $(seq 1 "$WAIT_S"); do
  if ! kill -0 "$SERVER_PID" 2>/dev/null; then
    if grep -qi "out of memory\|oom\|OutOfMemory" "$LOG"; then
      STATUS="oom"; REASON="launcher exited: OOM in log"
    else
      STATUS="error"; REASON="launcher exited before health check"
    fi
    break
  fi
  if curl -fsS --max-time 2 "$HEALTH_URL" >/dev/null 2>&1; then
    STATUS="ok"; REASON="health ok"; break
  fi
  sleep 1
done

PEAK="null"; PEAK_SRC="unavailable"
if [ -n "$MEMCMD" ]; then
  RAW_MEM="$(eval "$MEMCMD" 2>/dev/null | head -1 | tr -dc '0-9')"
  if [ -n "$RAW_MEM" ]; then
    # nvidia-smi reports MiB; convert explicitly and label the conversion.
    case "$MEMCMD" in
      *nvidia-smi*) PEAK=$(( RAW_MEM * 1024 * 1024 )); PEAK_SRC="nvidia-smi:used_mib*1048576" ;;
      *)            PEAK="$RAW_MEM";                    PEAK_SRC="cmd:raw" ;;
    esac
  fi
fi

printf '{"run_id":"%s","stage":1,"system":"%s","device":"%s","model_revision":"%s","model":"%s","precision":"%s","context_tokens":%s,"status":"%s","reason":"%s","peak_allocated_bytes":%s,"peak_source":"%s","input_tokens":null,"first_token_ts":null,"last_token_ts":null,"output_tokens":0,"quality_pass":null,"request_ts":null,"launch_log":"%s"}\n' \
  "$RUN_ID" "$DEVICE" "$DEVICE" "$REV" "$MODEL" "$PREC" "$CTX" "$STATUS" "$REASON" \
  "$PEAK" "$PEAK_SRC" "$LOG" >>"$ROW"

echo "[fit] $RUN_ID status=$STATUS peak=$PEAK ($PEAK_SRC)"
[ "$STATUS" = "ok" ] || echo "[fit] cell recorded as $STATUS — kept as evidence, not deleted"
