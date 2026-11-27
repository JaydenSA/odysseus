
#!/usr/bin/env bash
set -Eeuo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

PID_FILE="${ODYSSEUS_PID_FILE:-$ROOT/.odysseus/uvicorn.pid}"
LOG_DIR="${ODYSSEUS_LOG_DIR:-$ROOT/logs}"
LOG_FILE="$LOG_DIR/backend.log"

HOST="${ODYSSEUS_HOST:-127.0.0.1}"
PORT="${ODYSSEUS_PORT:-8000}"

mkdir -p "$(dirname "$PID_FILE")" "$LOG_DIR"

echo "===== STARTING ODYSSEUS MODEL ====="

"$ROOT/scripts/model-start.sh"

if ! curl -fsS http://127.0.0.1:8080/v1/models >/dev/null; then
    echo "ERROR: Model API is unavailable. Backend startup cancelled." >&2
    exit 1
fi

echo "===== STARTING ODYSSEUS BACKEND ====="

if [[ -f "$PID_FILE" ]]; then
    PID="$(cat "$PID_FILE" 2>/dev/null || true)"

    if [[ -n "$PID" ]] && kill -0 "$PID" 2>/dev/null; then
        echo "ODYSSEUS backend already running (PID $PID)."
        exit 0
    fi

    rm -f "$PID_FILE"
fi

if [[ -f .venv/bin/activate ]]; then
    source .venv/bin/activate
fi

if ! command -v uvicorn >/dev/null 2>&1; then
    echo "ERROR: uvicorn not found. Install dependencies with:"
    echo "python -m pip install -r requirements.txt"
    exit 1
fi

nohup uvicorn app.main:app \
    --host "$HOST" \
    --port "$PORT" \
    >>"$LOG_FILE" 2>&1 </dev/null &

PID=$!
echo "$PID" > "$PID_FILE"

echo "Backend launched (PID $PID). Waiting for readiness..."

for _ in $(seq 1 30); do
    if ! kill -0 "$PID" 2>/dev/null; then
        echo "ERROR: ODYSSEUS exited during startup."
        rm -f "$PID_FILE"
        tail -40 "$LOG_FILE"
        exit 1
    fi

    if curl -fsS "http://127.0.0.1:$PORT/health" >/dev/null 2>&1; then
        echo "ODYSSEUS is ready at http://127.0.0.1:$PORT"
        echo "Backend PID: $PID"
        echo "Model API: http://127.0.0.1:8080"
        exit 0
    fi

    sleep 1
done

echo "ERROR: Backend readiness was not confirmed."
echo "Check logs: $LOG_FILE"
exit 1
