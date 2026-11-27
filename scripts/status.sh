
#!/usr/bin/env bash
set -Eeuo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

BACKEND_PID_FILE="${ODYSSEUS_PID_FILE:-$ROOT/.odysseus/uvicorn.pid}"
MODEL_PID_FILE="$ROOT/.odysseus/llama-server.pid"

BACKEND_PORT="${ODYSSEUS_PORT:-8000}"
MODEL_URL="http://127.0.0.1:8080"

echo "================================"
echo "       ODYSSEUS STATUS"
echo "================================"

echo
echo "===== BACKEND ====="

if [[ -f "$BACKEND_PID_FILE" ]]; then
    PID="$(cat "$BACKEND_PID_FILE" 2>/dev/null || true)"
    if [[ -n "$PID" ]] && kill -0 "$PID" 2>/dev/null; then
        echo "Process: running (PID $PID)"
    else
        echo "Process: stopped (stale PID file)"
    fi
else
    echo "Process: stopped"
fi

if curl -fsS "http://127.0.0.1:$BACKEND_PORT/health" >/dev/null 2>&1; then
    echo "HTTP health: healthy"
    curl -fsS "http://127.0.0.1:$BACKEND_PORT/health"
    echo
    echo "Model connection:"
    curl -fsS "http://127.0.0.1:$BACKEND_PORT/health/model" || true
    echo
else
    echo "HTTP health: unavailable"
fi

echo
echo "===== LOCAL MODEL ====="

if [[ -f "$MODEL_PID_FILE" ]]; then
    PID="$(cat "$MODEL_PID_FILE" 2>/dev/null || true)"
    if [[ -n "$PID" ]] && kill -0 "$PID" 2>/dev/null; then
        echo "Process: running (PID $PID)"
    else
        echo "Process: stopped (stale PID file)"
    fi
else
    echo "Process: stopped"
fi

if curl -fsS "$MODEL_URL/v1/models" >/dev/null 2>&1; then
    echo "API: available"
    echo "Model details:"

    curl -fsS "$MODEL_URL/v1/models" |
        python3 -c '
import json
import sys

data = json.load(sys.stdin)

for model in data.get("data", []):
    meta = model.get("meta", {})
    print("Model:", model.get("id", "unknown"))
    print("Context:", str(meta.get("n_ctx", "unknown")) + " tokens")
    print("Parameters:", meta.get("n_params", "unknown"))
'
else
    echo "API: unavailable"
fi

echo
echo "===== LOG FILES ====="
echo "Backend: ${ODYSSEUS_LOG_DIR:-$ROOT/logs}/backend.log"
echo "Model:   $ROOT/logs/model.log"
echo
echo "================================"
