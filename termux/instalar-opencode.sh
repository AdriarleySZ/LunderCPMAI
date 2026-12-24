#!/data/data/com.termux/files/usr/bin/bash
set -euo pipefail

if [ -z "${PREFIX:-}" ] || [ "$(uname -m)" != "aarch64" ]; then
  echo "O instalador do OpenCode exige Termux em Android ARM64."
  exit 1
fi

pkg install -y curl unzip ripgrep python
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

echo "Consultando a última compilação comunitária estável do OpenCode para Termux..."
python - "$TMP" <<'PY'
import json, os, re, sys, urllib.request, hashlib, zipfile, shutil
tmp = sys.argv[1]
api = "https://api.github.com/repos/guysoft/opencode-termux/releases/latest"
req = urllib.request.Request(api, headers={"User-Agent":"LunderCode-Mobile-Installer","Accept":"application/vnd.github+json"})
with urllib.request.urlopen(req, timeout=30) as r:
    release = json.load(r)

assets = release.get("assets") or []
asset = next((a for a in assets if re.fullmatch(r"opencode-[^/]*android-aarch64\.zip", a.get("name",""))), None)
if not asset:
    raise SystemExit("Não encontrei um ZIP estável Android ARM64 nessa release. Instalação cancelada.")

digest = str(asset.get("digest") or "")
if not digest.startswith("sha256:"):
    raise SystemExit("A release não forneceu SHA-256 verificável para o arquivo. Instalação cancelada por segurança.")

archive = os.path.join(tmp, asset["name"])
req = urllib.request.Request(asset["browser_download_url"], headers={"User-Agent":"LunderCode-Mobile-Installer"})
h = hashlib.sha256()
with urllib.request.urlopen(req, timeout=120) as r, open(archive,"wb") as f:
    while True:
        block = r.read(1024*1024)
        if not block: break
        h.update(block); f.write(block)
if h.hexdigest().lower() != digest.split(":",1)[1].lower():
    raise SystemExit("SHA-256 não confere. O arquivo não será instalado.")

stage = os.path.join(tmp,"extraido")
os.makedirs(stage)
with zipfile.ZipFile(archive) as z:
    for info in z.infolist():
        name = info.filename.replace("\\","/")
        if name.startswith("/") or ".." in name.split("/"):
            raise SystemExit("Arquivo ZIP contém caminho inválido.")
    z.extractall(stage)

def find_file(name):
    for base, dirs, files in os.walk(stage):
        if name in files: return os.path.join(base,name)
    return None

launcher = find_file("opencode")
binary = find_file("opencode.bin")
if not launcher or not binary:
    raise SystemExit("O pacote não contém os arquivos esperados do OpenCode.")

bindir = os.path.join(os.environ["PREFIX"],"bin")
libexec = os.path.join(os.environ["PREFIX"],"libexec","opencode")
libdir = os.path.join(os.environ["PREFIX"],"lib")
os.makedirs(bindir,exist_ok=True); os.makedirs(libexec,exist_ok=True); os.makedirs(libdir,exist_ok=True)
shutil.copy2(launcher,os.path.join(bindir,"opencode"))
shutil.copy2(binary,os.path.join(libexec,"opencode.bin"))
os.chmod(os.path.join(bindir,"opencode"),0o755)
os.chmod(os.path.join(libexec,"opencode.bin"),0o755)

for name in ("libtagfix.so","libc++_shared.so","libopentui.so"):
    source = find_file(name)
    if not source:
        raise SystemExit("O pacote não contém a biblioteca obrigatória " + name + ". Instalação cancelada.")
    shutil.copy2(source,os.path.join(libdir,name))

print("OpenCode Android instalado e arquivo conferido por SHA-256.")
PY

hash -r
opencode --version
echo "OpenCode pronto. Para testar o servidor: opencode serve --help"
