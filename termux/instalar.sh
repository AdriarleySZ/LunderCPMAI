#!/data/data/com.termux/files/usr/bin/bash
set -euo pipefail

# Instala a base do LunderCode no Termux. Não apaga configurações existentes.
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

if [ -z "${PREFIX:-}" ] || [ ! -d "$PREFIX" ]; then
  echo "Este instalador precisa ser executado dentro do Termux."
  exit 1
fi

ARCH="$(uname -m)"
if [ "$ARCH" != "aarch64" ]; then
  echo "Arquitetura detectada: $ARCH"
  echo "Esta primeira versão mobile foi preparada para Android ARM64 (aarch64)."
  exit 1
fi

echo "[1/6] Atualizando pacotes do Termux..."
pkg update -y
pkg upgrade -y
pkg install -y python git curl unzip ripgrep termux-tools clang rust libffi openssl nodejs-lts

echo "[2/6] Preparando pastas..."
mkdir -p "$HOME/LunderCode-Projetos" "$HOME/.lundercode"
if [ ! -f "$HOME/.lundercode/config.json" ]; then
  python - <<'PY'
from pathlib import Path
from lundercode.config import Config
cfg = Config()
cfg.atualizar({"pasta_trabalho": str(Path.home() / "LunderCode-Projetos")})
PY
fi

echo "[3/6] Preparando ambiente Python isolado..."
VENV="$HOME/.lundercode/venv"
if [ ! -x "$VENV/bin/python" ]; then
  python -m venv "$VENV"
fi
"$VENV/bin/python" -m pip install --upgrade pip
"$VENV/bin/python" -m pip install -r requirements.txt
"$VENV/bin/python" --version
"$VENV/bin/python" -m compileall -q lundercode lundercode_app.py

echo "[4/6] Instalando 9Router local (se ainda não estiver instalado)..."
if ! command -v 9router >/dev/null 2>&1; then
  npm install -g 9router
else
  echo "9Router já encontrado: $(command -v 9router)"
fi

echo "[5/6] Verificando o LunderCode Core..."
"$HOME/.lundercode/venv/bin/python" - <<'PYCORE'
from lundercode.core import CoreEngine
print("LunderCode Core disponível.")
PYCORE

echo "[6/6] Finalizando atalhos..."
chmod +x "$ROOT/termux/iniciar.sh" "$ROOT/termux/parar.sh" 2>/dev/null || true
echo
echo "Instalação base concluída. O LunderCode Core não exige OpenCode."
echo "Para iniciar: bash \"$ROOT/termux/iniciar.sh\""
echo "Os projetos devem ficar em: $HOME/LunderCode-Projetos"
