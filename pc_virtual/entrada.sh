#!/usr/bin/env bash
# Sobe: servidor VNC (tela 1280x800) -> noVNC na porta 6080 (protegido por senha) -> LunderCode (janela de app no Chromium).
set -e
RAIZ="$(cd "$(dirname "$0")/.." && pwd)"
PY="${LUNDERCODE_PY:-python3}"; [ -x /home/lundercode/venv/bin/python ] && PY=/home/lundercode/venv/bin/python
export DISPLAY=:1 HOME="${HOME:-/home/lundercode}"
mkdir -p "$HOME/.vnc"
SENHA="${VNC_SENHA:-$(head -c 6 /dev/urandom | od -An -tx1 | tr -d ' \n')}"
echo "$SENHA" | vncpasswd -f > "$HOME/.vnc/passwd"; chmod 600 "$HOME/.vnc/passwd"
vncserver :1 -geometry 1280x800 -depth 24 -localhost yes -SecurityTypes VncAuth -PasswordFile "$HOME/.vnc/passwd" -xstartup /usr/bin/startxfce4 >/dev/null 2>&1 || true
NOVNC=/usr/share/novnc; [ -d "$NOVNC" ] || NOVNC=/usr/share/novnc/
websockify --web "$NOVNC" 6080 localhost:5901 >/tmp/novnc.log 2>&1 &
cp "$RAIZ/pc_virtual/LunderCode.desktop" "$HOME/Desktop/" 2>/dev/null || { mkdir -p "$HOME/Desktop"; cp "$RAIZ/pc_virtual/LunderCode.desktop" "$HOME/Desktop/"; }
chmod +x "$HOME/Desktop/LunderCode.desktop" 2>/dev/null || true
nohup "$PY" "$RAIZ/lundercode_app.py" --porta 8765 >/tmp/lundercode.log 2>&1 &
echo "=================================================="
echo " PC virtual pronto."
echo " Abra a porta 6080 no navegador (/vnc.html) e use a senha: $SENHA"
echo "=================================================="
tail -f /dev/null
