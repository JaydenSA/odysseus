
#!/usr/bin/env bash
set -Eeuo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

MODEL_BIN="$HOME/llama.cpp-cuda/build-cuda/bin/llama-server"
MODEL_FILE="$HOME/models/Qwen3-4B-Instruct-Q4_K_M.gguf"

MODEL_HOST="127.0.0.1"
MODEL_PORT="8080"
MODEL_URL="http://${MODEL_HOST}:${MODEL_PORT}"

PID_FILE="$ROOT/.odysseus/llama-server.pid"
LOG_FILE="$ROOT/logs/model.log"

mkdir -p "$ROOT/.odysseus" "$ROOT/logs"

if curl -fsS "$MODEL_URL/v1/models" >/dev/null 2>&1; then
    echo "Model server is already responding at $MODEL_URL."
    exit 0
fi

if [[ ! -x "$MODEL_BIN" ]]; then
    echo "ERROR: CUDA llama-server was not found:"
    echo "$MODEL_BIN"
    exit 1
fi

if [[ ! -f "$MODEL_FILE" ]]; then
    echo "ERROR: Model file was not found:"
    echo "$MODEL_FILE"
    exit 1
fi

if [[ -f "$PID_FILE" ]]; then
    OLD_PID="$(cat "$PID_FILE" 2>/dev/null || true)"

    if [[ -n "$OLD_PID" ]] && kill -0 "$OLD_PID" 2>/dev/null; then
        if [[ -r "/proc/$OLD_PID/cmdline" ]] &&
           tr '\0' ' ' < "/proc/$OLD_PID/cmdline" | grep -q 'llama-server'; then
            echo "Model server process already exists (PID $OLD_PID)."
            echo "Waiting for its API..."

            for ((i=1; i<=60; i++)); do
                if curl -fsS "$MODEL_URL/v1/models" >/dev/null 2>&1; then
                    echo "Model server is ready."
                    exit 0
                fi
                sleep 1
            done

            echo "ERROR: Existing model server did not become ready."
            exit 1
        fi
    fi

    rm -f "$PID_FILE"
fi

echo "Starting Qwen3 using the CUDA-enabled llama-server..."

nohup "$MODEL_BIN" \
    -m "$MODEL_FILE" \
    -ngl 99 \
    -c 16384 \
    --host "$MODEL_HOST" \
    --port "$MODEL_PORT" \
    >> "$LOG_FILE" 2>&1 </dev/null &

PID=$!
echo "$PID" > "$PID_FILE"

echo "Model server launched (PID $PID). Waiting for readiness..."

for ((i=1; i<=60; i++)); do
    if ! kill -0 "$PID" 2>/dev/null; then
        echo "ERROR: Model server exited during startup."
        rm -f "$PID_FILE"
        tail -40 "$LOG_FILE"
        exit 1
    fi

    if curl -fsS "$MODEL_URL/v1/models" >/dev/null 2>&1; then
        echo "Qwen3 is ready at $MODEL_URL"
        echo "GPU layer offloading requested: 99 layers"
        echo "Log file: $LOG_FILE"
        exit 0
    fi

    sleep 1
done

echo "ERROR: Model server did not become ready within 60 seconds."
echo "Check the log: $LOG_FILE"
exit 1
