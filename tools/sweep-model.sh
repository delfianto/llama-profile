#!/usr/bin/env bash
# Run the standard FlashAlign scale sweep for one profile.
#
#   tools/sweep-model.sh <profile.yaml> <output.json>
#
# Starts `llama serve`, waits for the public 8080 health endpoint, runs the
# four-prompt probe at scales 0, 0.5, 0.7, and 1.0, then shuts the server down.
# Refuses to start if another llama-server is already running.
set -euo pipefail

if [ "$#" -ne 2 ]; then
  echo "usage: $0 <profile.yaml> <output.json>" >&2
  exit 2
fi

profile=$1
out=$2
root=$(cd "$(dirname "$0")/.." && pwd)
cd "$root"

if pgrep -x llama-server >/dev/null; then
  echo "another llama-server is already running; stop it first" >&2
  exit 1
fi

log="${out%.json}.serve.log"
: > "$log"

llama serve --config "$profile" >"$log" 2>&1 &
pid=$!

cleanup() {
  kill "$pid" 2>/dev/null || true
  sleep 1
  pkill -x llama-server 2>/dev/null || true
}
trap cleanup EXIT

ok=0
for _ in $(seq 1 240); do
  if curl -sf http://127.0.0.1:8080/health >/dev/null 2>&1; then
    ok=1
    break
  fi
  if ! kill -0 "$pid" 2>/dev/null; then
    break
  fi
  sleep 1
done

if [ "$ok" != 1 ]; then
  echo "server did not become healthy; see $log" >&2
  tail -30 "$log" >&2 || true
  exit 1
fi

python3 flashalign/gemma4-e2b-abliterated-fit/probe.py \
  --base http://127.0.0.1:8080 \
  --scales 0,0.5,0.7,1.0 \
  --max-tokens 180 \
  --out "$out"

trap - EXIT
cleanup

if pgrep -x llama-server >/dev/null; then
  echo "llama-server is still running after shutdown" >&2
  exit 1
fi

echo "sweep saved: $out"
echo "server log: $log"
