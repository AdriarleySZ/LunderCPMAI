"""Blender em segundo plano (sem abrir janela): importa o modelo da Tripo, reduz os triângulos e exporta.

O limite padrão de 9.500 triângulos deixa o modelo leve para jogos e tempo real."""

import json
import re
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

SCRIPT = r'''
import bpy, sys, json, math
args = json.loads(sys.argv[sys.argv.index("--") + 1])
bpy.ops.wm.read_factory_settings(use_empty=True)
ent = args["entrada"]
if ent.lower().endswith((".glb", ".gltf")):
    bpy.ops.import_scene.gltf(filepath=ent)
elif ent.lower().endswith(".fbx"):
    bpy.ops.import_scene.fbx(filepath=ent)
elif ent.lower().endswith(".obj"):
    (bpy.ops.wm.obj_import if hasattr(bpy.ops.wm, "obj_import") else bpy.ops.import_scene.obj)(filepath=ent)
else:
    raise SystemExit("formato de entrada não suportado")
malhas = [o for o in bpy.context.scene.objects if o.type == "MESH"]
if not malhas:
    raise SystemExit("o arquivo não tem malha 3D")
bpy.ops.object.select_all(action="DESELECT")
for o in malhas:
    o.select_set(True)
bpy.context.view_layer.objects.active = malhas[0]
if len(malhas) > 1:
    bpy.ops.object.join()
obj = bpy.context.view_layer.objects.active
bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)
tris = sum(len(p.vertices) - 2 for p in obj.data.polygons)
if tris > args["max_tris"]:
    m = obj.modifiers.new("reduzir", "DECIMATE")
    m.ratio = max(0.02, args["max_tris"] / float(tris))
    bpy.ops.object.modifier_apply(modifier=m.name)
# ajusta o tamanho (maior lado = "tamanho" em metros) e centraliza: meio em X/Y, base em Z=0
vs = obj.data.vertices
dx = max(v.co.x for v in vs) - min(v.co.x for v in vs)
dy = max(v.co.y for v in vs) - min(v.co.y for v in vs)
dz = max(v.co.z for v in vs) - min(v.co.z for v in vs)
esc = args["tamanho"] / (max(dx, dy, dz) or 1.0)
cx = (max(v.co.x for v in vs) + min(v.co.x for v in vs)) / 2
cy = (max(v.co.y for v in vs) + min(v.co.y for v in vs)) / 2
cz = min(v.co.z for v in vs)
for v in vs:
    v.co.x = (v.co.x - cx) * esc
    v.co.y = (v.co.y - cy) * esc
    v.co.z = (v.co.z - cz) * esc
obj.location = (0, 0, 0)
tris_final = sum(len(p.vertices) - 2 for p in obj.data.polygons)
sai = args["saida"]
if sai.lower().endswith(".fbx"):
    bpy.ops.export_scene.fbx(filepath=sai, use_selection=True, apply_scale_options="FBX_SCALE_ALL", path_mode="COPY", embed_textures=True, axis_forward="-Z", axis_up="Y")
elif sai.lower().endswith((".glb", ".gltf")):
    bpy.ops.export_scene.gltf(filepath=sai, use_selection=True)
elif sai.lower().endswith(".obj"):
    (bpy.ops.wm.obj_export if hasattr(bpy.ops.wm, "obj_export") else bpy.ops.export_scene.obj)(filepath=sai)
print("LUNDERCODE_RESULTADO " + json.dumps({"triangulos_antes": tris, "triangulos_depois": tris_final, "saida": sai}))
'''


def achar(caminho_config: str = "") -> str | None:
    """Acha o Blender: o caminho da config, o PATH, ou as pastas padrão do Windows (Blender Foundation)."""
    if caminho_config and Path(caminho_config).is_file():
        return caminho_config
    achado = shutil.which("blender")
    if achado:
        return achado
    if os.name == "nt":
        for raiz in (os.environ.get("ProgramFiles"), os.environ.get("ProgramFiles(x86)")):
            base = Path(raiz or "") / "Blender Foundation"
            if base.is_dir():
                for pasta in sorted(base.glob("Blender*"), reverse=True):
                    exe = pasta / "blender.exe"
                    if exe.is_file():
                        return str(exe)
    return None


def comando(exe: str, script: Path, args: dict) -> list[str]:
    return [exe, "--background", "--factory-startup", "--python", str(script), "--", json.dumps(args)]


def otimizar(exe: str, entrada: Path, saida: Path, max_tris: int = 9500, tamanho: float = 4.0, timeout: int = 300) -> dict:
    """Roda o Blender sem janela. Devolve {'triangulos_antes', 'triangulos_depois', 'saida'} ou levanta RuntimeError."""
    entrada, saida = Path(entrada).resolve(), Path(saida).resolve()
    saida.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        script = Path(tmp) / "lundercode_blender.py"
        script.write_text(SCRIPT, encoding="utf-8")
        args = {"entrada": str(entrada), "saida": str(saida), "max_tris": int(max_tris), "tamanho": float(tamanho)}
        try:
            p = subprocess.run(comando(exe, script, args), capture_output=True, text=True, timeout=timeout)
        except subprocess.TimeoutExpired:
            raise RuntimeError("O Blender demorou demais.") from None
        except OSError as e:
            raise RuntimeError(f"Não consegui abrir o Blender ({e}).") from None
    for linha in (p.stdout or "").splitlines():
        if linha.startswith("LUNDERCODE_RESULTADO "):
            return json.loads(linha[len("LUNDERCODE_RESULTADO "):])
    cauda = ((p.stderr or "") + (p.stdout or "")).strip().splitlines()[-6:]
    raise RuntimeError("O Blender não terminou: " + " | ".join(cauda))


# ---------- modelagem por código (v1.8): o agente escreve um script bpy, confere e renderiza ----------

PREFIXO = "LUNDERCODE_RESULTADO "
LIMITE_CODIGO = 60000          # caracteres do script que o agente pode mandar de uma vez

_CABECALHO = r'''
import bpy, sys, json, math
from mathutils import Vector
ARGS = json.loads(sys.argv[sys.argv.index("--") + 1])
def lundercode_resultado(d):
    print("LUNDERCODE_RESULTADO " + json.dumps(d, ensure_ascii=False))
def ler_arquivo(ent):
    low = ent.lower()
    if low.endswith(".blend"):
        bpy.ops.wm.open_mainfile(filepath=ent)
    elif low.endswith((".glb", ".gltf")):
        bpy.ops.import_scene.gltf(filepath=ent)
    elif low.endswith(".fbx"):
        bpy.ops.import_scene.fbx(filepath=ent)
    elif low.endswith(".obj"):
        (bpy.ops.wm.obj_import if hasattr(bpy.ops.wm, "obj_import") else bpy.ops.import_scene.obj)(filepath=ent)
    else:
        raise SystemExit("formato de arquivo não suportado")
'''

_PRELUDIO_EXECUTAR = r'''
import os
LUNDERCODE_PASTA = ARGS["pasta"]
os.environ["LUNDERCODE_PASTA"] = LUNDERCODE_PASTA
bpy.ops.wm.read_factory_settings(use_empty=True)
'''

INSPECAO = r'''
bpy.ops.wm.read_factory_settings(use_empty=True)
ler_arquivo(ARGS["arquivo"])
malhas = [o for o in bpy.data.objects if o.type == "MESH"]
pts, tris = [], 0
for o in malhas:
    tris += sum(max(len(p.vertices) - 2, 0) for p in o.data.polygons)
    pts += [o.matrix_world @ Vector(c) for c in o.bound_box]
tamanho = [0.0, 0.0, 0.0]
if pts:
    tamanho = [round(max(p[i] for p in pts) - min(p[i] for p in pts), 3) for i in range(3)]
armaduras = [o for o in bpy.data.objects if o.type == "ARMATURE"]
lundercode_resultado({
    "malhas": len(malhas), "triangulos": tris, "tamanho_m": tamanho,
    "materiais": len(bpy.data.materials),
    "ossos": sum(len(a.data.bones) for a in armaduras),
    "armaduras": len(armaduras),
    "animacoes": [{"nome": a.name, "quadros": [int(a.frame_range[0]), int(a.frame_range[1])]} for a in bpy.data.actions],
})
'''

RENDER = r'''
bpy.ops.wm.read_factory_settings(use_empty=True)
ler_arquivo(ARGS["arquivo"])
malhas = [o for o in bpy.data.objects if o.type == "MESH"]
if not malhas:
    raise SystemExit("o arquivo não tem malha 3D para renderizar")
pts = []
for o in malhas:
    pts += [o.matrix_world @ Vector(c) for c in o.bound_box]
mn = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
mx = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
centro = (mn + mx) / 2
raio = max((mx - mn).length, 0.5)
cam = bpy.data.objects.new("LunderCodeCamera", bpy.data.cameras.new("LunderCodeCamera"))
bpy.context.scene.collection.objects.link(cam)
cam.location = centro + Vector((raio * 1.1, -raio * 1.6, raio * 0.6))
cam.rotation_euler = (centro - cam.location).to_track_quat("-Z", "Y").to_euler()
bpy.context.scene.camera = cam
sol = bpy.data.objects.new("LunderCodeSol", bpy.data.lights.new("LunderCodeSol", type="SUN"))
bpy.context.scene.collection.objects.link(sol)
sol.rotation_euler = (math.radians(50), 0, math.radians(30))
cena = bpy.context.scene
cena.render.engine = "BLENDER_WORKBENCH"
cena.render.resolution_x = int(ARGS.get("largura", 768))
cena.render.resolution_y = int(ARGS.get("altura", 768))
cena.render.image_settings.file_format = "PNG"
cena.render.filepath = ARGS["saida"]
bpy.ops.render.render(write_still=True)
lundercode_resultado({"imagem": ARGS["saida"]})
'''


def _arquivos(pasta: Path) -> set[str]:
    return {str(p.relative_to(pasta)) for p in pasta.rglob("*") if p.is_file()}


def _correr(exe: str, corpo: str, args: dict, timeout: int, pasta: Path, antes: set[str] | None = None) -> dict:
    """Roda um script no Blender em segundo plano. Devolve {'resultado', 'saida', 'arquivos_novos'} ou levanta RuntimeError."""
    antes = antes if antes is not None else _arquivos(pasta)
    with tempfile.TemporaryDirectory() as tmp:
        script = Path(tmp) / "lundercode_blender.py"
        script.write_text(corpo, encoding="utf-8")
        try:
            p = subprocess.run(comando(exe, script, args), capture_output=True, text=True, timeout=timeout, cwd=str(pasta))
        except subprocess.TimeoutExpired:
            raise RuntimeError(f"O Blender demorou demais (mais de {timeout} s).") from None
        except OSError as e:
            raise RuntimeError(f"Não consegui abrir o Blender ({e}).") from None
    resultado, saida = None, []
    for linha in (p.stdout or "").splitlines():
        if linha.startswith(PREFIXO):
            try:
                resultado = json.loads(linha[len(PREFIXO):])
            except ValueError:
                continue
        elif linha.strip():
            saida.append(linha)
    if p.returncode != 0:
        cauda = ((p.stderr or "") + (p.stdout or "")).strip().splitlines()[-8:]
        raise RuntimeError("O script do Blender falhou: " + " | ".join(cauda))
    novos = sorted(_arquivos(pasta) - antes)
    return {"resultado": resultado, "saida": saida[-30:], "arquivos_novos": novos}


_MODULOS_PROIBIDOS = r"subprocess|socket|urllib\w*|requests|http\w*|ftplib|smtplib|telnetlib|ctypes|webbrowser|shutil|multiprocessing|pickle|asyncio"
PROIBIDO = (
    (rf"\b(?:import|from)\s+(?:{_MODULOS_PROIBIDOS})\b", "importa módulo de rede ou de sistema"),
    (r"\bos\.(?:system|popen|remove|unlink|rmdir|removedirs|rename|replace|kill|environ|putenv|startfile|exec\w*|spawn\w*)\b", "usa função do sistema operacional (os)"),
    (r"\b(?:__import__|eval|exec|compile)\s*\(", "executa código dinâmico"),
    (r"\bbpy\.ops\.wm\.(?:quit_blender|open_mainfile|read_homefile|url_open|addon_install|addon_enable)\b", "usa operação do Blender que sai do projeto"),
    (r"""['"](?:[A-Za-z]:[\\/]|/(?:etc|home|root|usr|var|bin|Users)\b|~[/\\])""", "mexe em caminho fora da pasta do projeto"),
)


def _sem_o_permitido(codigo: str, pasta=None) -> str:
    """Tira do texto o que é permitido, para a trava não recusar à toa: ler LUNDERCODE_PASTA e escrever o caminho da pasta do projeto."""
    codigo = re.sub(r"""os\.environ(?:\.get\(\s*|\[\s*)['"]LUNDERCODE_PASTA['"]""", "LUNDERCODE_PASTA_OK", codigo)
    if pasta:
        base = str(pasta)
        for var in {base, base.replace("\\", "/"), base.replace("\\", "\\\\")}:
            if var:
                codigo = codigo.replace(var, "LUNDERCODE_PASTA_OK")
    return codigo


def verificar_codigo(codigo: str, pasta=None) -> str | None:
    """Barreira simples antes de rodar o script: recusa rede, comandos do sistema, apagar arquivos e caminhos fora do projeto.
    Pode ler LUNDERCODE_PASTA (os.environ.get('LUNDERCODE_PASTA')) e usar o caminho da pasta do projeto. Não é um sandbox (nada impede um
    código esperto), é uma trava contra o erro e o abuso mais comuns."""
    texto = _sem_o_permitido(codigo, pasta)
    if re.search(r"""['"][^'"\n]*\.\.[/\\]""", texto):
        return "script recusado: sobe para fora da pasta do projeto (..). Use LUNDERCODE_PASTA + '/arquivo.blend'."
    for padrao, motivo in PROIBIDO:
        m = re.search(padrao, texto)
        if m:
            return (f"script recusado: {motivo} («{m.group(0).strip()[:60]}»). A variável LUNDERCODE_PASTA já existe e aponta para a pasta do projeto: "
                    "salve com LUNDERCODE_PASTA + '/nome.blend' (sem os.environ e sem escrever 'C:\\...'). Use só bpy/bmesh/math.")
    return None


def executar_script(exe: str, codigo: str, pasta: Path, timeout: int = 300) -> dict:
    """Roda código bpy escrito pelo agente. A cena começa vazia; o código salva em LUNDERCODE_PASTA (a pasta do projeto)."""
    if len(codigo) > LIMITE_CODIGO:
        raise RuntimeError(f"o script tem {len(codigo)} caracteres; o limite é {LIMITE_CODIGO}. Divida em partes.")
    pasta = Path(pasta).resolve()
    recusa = verificar_codigo(codigo, pasta)
    if recusa:
        raise RuntimeError(recusa)
    pasta.mkdir(parents=True, exist_ok=True)
    corpo = _CABECALHO + _PRELUDIO_EXECUTAR + "\n" + codigo + "\n"
    return _correr(exe, corpo, {"pasta": str(pasta)}, timeout, pasta)


def inspecionar(exe: str, arquivo: Path, timeout: int = 300) -> dict:
    """Mede um modelo: triângulos, tamanho, ossos e animações (para o agente conferir o próprio trabalho)."""
    arquivo = Path(arquivo).resolve()
    pasta = arquivo.parent
    r = _correr(exe, _CABECALHO + INSPECAO, {"arquivo": str(arquivo)}, timeout, pasta)
    if not r["resultado"]:
        raise RuntimeError("o Blender não devolveu as medidas do modelo.")
    return r["resultado"]


def renderizar(exe: str, arquivo: Path, saida: Path, largura: int = 768, altura: int = 768, timeout: int = 600) -> Path:
    """Gera um PNG do modelo (câmera enquadrando tudo, luz de sol). Devolve o caminho da imagem."""
    arquivo, saida = Path(arquivo).resolve(), Path(saida).resolve()
    saida.parent.mkdir(parents=True, exist_ok=True)
    _correr(exe, _CABECALHO + RENDER, {"arquivo": str(arquivo), "saida": str(saida),
                                       "largura": int(largura), "altura": int(altura)}, timeout, arquivo.parent)
    if not saida.is_file():
        raise RuntimeError("o Blender não gerou a imagem.")
    return saida
