#!/usr/bin/env bash
set -Eeuo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
if [[ $# -ne 1 ]]; then echo "Usage: ./scripts/restore.sh /path/to/backup.db" >&2; exit 2; fi
if [[ -f .venv/bin/activate ]]; then source .venv/bin/activate; fi
python -m app.ops.backup restore "$1"
