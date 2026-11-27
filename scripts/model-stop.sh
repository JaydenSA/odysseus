
#!/usr/bin/env bash
set -Eeuo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PID_FILE="$ROOT/.odysseus/llama-server.pid"

if [[ ! -f "$PID_FILE" ]]; then
    echo "Model server is not running (no PID file)."
    exit 0
fi

PID="$(cat "$PID_FILE" 2>/dev/null || true)"

if [[ -z "$PID" ]] || ! kill -0 "$PID" 2>/dev/null; then
    rm -f "$PID_FILE"
    echo "Removed stale model PID file."
    exit 0
fi

if [[ ! -r "/proc/$PID/cmdline" ]] ||
   ! tr '\0' ' ' < "/proc/$PID/cmdline" | grep -q 'llama-server'; then
    echo "ERROR: PID $PID is not a llama-server process."
    echo "PID file was left untouched."
    exit 1
fi

echo "Stopping llama-server (PID $PID)..."
kill -SIGINT "$PID"

for ((i=1; i<=20; i++)); do
    if ! kill -0 "$PID" 2>/dev/null; then
        rm -f "$PID_FILE"
        echo "Model server stopped."
        exit 0
    fi
    sleep 1
done

echo "Graceful shutdown timed out. Sending SIGTERM..."
kill -TERM "$PID" 2>/dev/null || true
sleep 2

if kill -0 "$PID" 2>/dev/null; then
    echo "ERROR: Model server is still running (PID $PID)."
    exit 1
fi

rm -f "$PID_FILE"
echo "Model server stopped."
