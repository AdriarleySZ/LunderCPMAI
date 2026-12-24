#!/usr/bin/env bash
# LunderCode no Linux/macOS (não precisa instalar nada além do Python 3.10+)
cd "$(dirname "$0")" || exit 1
exec python3 lundercode_app.py "$@"
