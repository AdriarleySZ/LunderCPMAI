#!/data/data/com.termux/files/usr/bin/bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
PYTHON="$HOME/.lundercode/venv/bin/python"
[ -x "$PYTHON" ] || PYTHON="$(command -v python)"
exec "$PYTHON" lundercode_app.py --mobile --porta 8765
