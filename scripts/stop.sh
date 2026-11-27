
#!/usr/bin/env bash
set -Eeuo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

PID_FILE="${ODYSSEUS_PID_FILE:-$ROOT/.odysseus/uvicorn.pid}"

echo "===== STOPPING ODYSSEUS BACKEND ====="

if [[ -f "$PID_FILE" ]]; then
    PID="$(cat "$PID_FILE" 2>/dev/null || true)"

    if [[ -n "$PID" ]] && kill -0 "$PID" 2>/dev/null; then
        echo "Stopping backend (PID $PID)..."
        kill -TERM "$PID"

        for ((i=1; i<=20; i++)); do
            if ! kill -0 "$PID" 2>/dev/null; then
                rm -f "$PID_FILE"
                echo "Backend stopped."
                break
            fi
            sleep 1
        done

        if kill -0 "$PID" 2>/dev/null; then
            echo "Backend did not stop gracefully. Sending SIGTERM again."
            kill -TERM "$PID" 2>/dev/null || true
            sleep 2
        fi

        if kill -0 "$PID" 2>/dev/null; then
            echo "ERROR: Backend is still running (PID $PID)." >&2
            exit 1
        fi

        rm -f "$PID_FILE"
    else
        rm -f "$PID_FILE"
        echo "Removed stale backend PID file."
    fi
else
    echo "Backend PID file not found."
fi

echo "===== STOPPING ODYSSEUS MODEL ====="

"$ROOT/scripts/model-stop.sh"

echo "===== SHUTDOWN COMPLETE ====="
