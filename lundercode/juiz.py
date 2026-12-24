"""O juiz é o ambiente, não outro LLM: sintaxe, testes, lint e tipos decidem se a tarefa está pronta.

Só roda o que o projeto JÁ configura (nada de instalar ferramenta nem inventar regra). `forca` diz o quanto o
veredito vale: "forte" = há testes que passaram/falharam; "fraca" = só checagem de sintaxe/lint; "nenhuma" =
nada verificável. Para o que não é testável existe o revisor independente (outro modelo, critérios escritos),
que NUNCA aprova sozinho: resposta ilegível conta como "inconclusivo".
"""
from __future__ import annotations

import json
import os
import re
import shlex
import shutil
import sys
import tempfile
import time
from pathlib import Path

from . import aprendizado as aprendizado_mod, seguranca

IGNORAR = {".git", "node_modules", "__pycache__", ".venv", "venv", "dist", "build", ".mypy_cache", ".ruff_cache"}


def prefixo_sem_cache_velho() -> tuple[dict, Path]:
    """Ambiente que impede o Python de reaproveitar `.pyc` antigo.

    O pyc só confere tamanho + mtime em SEGUNDOS: um agente que troca `a - b` por `a + b` no mesmo segundo faz o teste
    rodar o código velho e reprovar uma correção certa. Um prefixo de cache novo e vazio evita isso e ainda não suja o projeto.
    """
    pasta = Path(tempfile.mkdtemp(prefix="lundercode-pyc-"))
    return {"PYTHONPYCACHEPREFIX": str(pasta), "PYTHONDONTWRITEBYTECODE": "1"}, pasta


def _tem_py(pasta: Path) -> bool:
    for raiz, dirs, arqs in os.walk(pasta):
        dirs[:] = [d for d in dirs if d not in IGNORAR]
        if any(a.endswith(".py") for a in arqs):
            return True
        if Path(raiz).relative_to(pasta).parts and len(Path(raiz).relative_to(pasta).parts) > 3:
            dirs[:] = []
    return False


def _ler(pasta: Path, nome: str) -> str:
    try:
        return (pasta / nome).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def _npm_script(pasta: Path, nome: str) -> bool:
    try:
        d = json.loads(_ler(pasta, "package.json") or "{}")
        return bool(isinstance(d.get("scripts"), dict) and d["scripts"].get(nome))
    except ValueError:
        return False


def comando_testes(pasta: Path, cfg=None) -> list[str] | None:
    definido = str((cfg.get("lab_comando_testes", "") if cfg else "") or "").strip()
    if definido:
        try:
            return shlex.split(definido, posix=(os.name != "nt")) or None
        except ValueError:
            return None
    if _npm_script(pasta, "test"):
        return ["npm", "test", "--silent"]
    if (pasta / "tests").is_dir() or (pasta / "test").is_dir():
        pasta_t = "tests" if (pasta / "tests").is_dir() else "test"
        return ["python", "-m", "unittest", "discover", "-s", pasta_t, "-p", "test_*.py"]
    if any((pasta / n).is_file() for n in ("pytest.ini", "pyproject.toml", "setup.cfg")):
        return ["python", "-m", "pytest", "-q"]
    return None


def detectar(pasta: Path, cfg=None) -> list[dict]:
    """Etapas de verificação disponíveis neste projeto, da mais barata para a mais cara."""
    pasta = Path(pasta)
    etapas: list[dict] = []
    py = _tem_py(pasta)
    if py:
        etapas.append({"nome": "sintaxe", "comando": ["python", "-m", "compileall", "-q", "."], "forte": False})
    pyproject = _ler(pasta, "pyproject.toml")
    if py and ((pasta / "ruff.toml").is_file() or (pasta / ".ruff.toml").is_file() or "[tool.ruff" in pyproject):
        etapas.append({"nome": "lint", "comando": ["ruff", "check", "."], "forte": False})
    elif _npm_script(pasta, "lint"):
        etapas.append({"nome": "lint", "comando": ["npm", "run", "lint", "--silent"], "forte": False})
    if py and ((pasta / "mypy.ini").is_file() or "[tool.mypy" in pyproject or "[mypy" in _ler(pasta, "setup.cfg")):
        etapas.append({"nome": "tipos", "comando": ["mypy", "."], "forte": False})
    elif (pasta / "tsconfig.json").is_file() and (pasta / "node_modules" / ".bin").is_dir():
        etapas.append({"nome": "tipos", "comando": ["npm", "exec", "--no", "--", "tsc", "--noEmit"], "forte": False})
    t = comando_testes(pasta, cfg)
    if t:
        etapas.append({"nome": "testes", "comando": t, "forte": True})
    if cfg is not None and cfg.get("juiz_build", False) and _npm_script(pasta, "build"):
        etapas.append({"nome": "build", "comando": ["npm", "run", "build", "--silent"], "forte": False})
    return etapas


def verificar(pasta: Path, cfg=None, segredos: list[str] | None = None, timeout: float = 600.0) -> dict:
    """Roda as etapas; para na primeira que falha (o resto não importa se a base já está quebrada)."""
    pasta = Path(pasta)
    etapas = detectar(pasta, cfg)
    if not etapas:
        return {"executado": False, "ok": None, "forca": "nenhuma", "etapas": [], "resumo": "nada verificável no projeto",
                "chave_erro": ""}
    extras = str((cfg.get("lab_comandos_permitidos", "") if cfg else "") or "")
    resultados, forca, ok_geral, chave = [], "fraca", True, ""
    env_py, pasta_pyc = prefixo_sem_cache_velho()
    try:
        return _rodar_etapas(pasta, etapas, extras, segredos, timeout, env_py, resultados, forca, ok_geral, chave)
    finally:
        shutil.rmtree(pasta_pyc, ignore_errors=True)


def _rodar_etapas(pasta, etapas, extras, segredos, timeout, env_py, resultados, forca, ok_geral, chave) -> dict:
    for e in etapas:
        prog, args = e["comando"][0], e["comando"][1:]
        if prog == "python":
            prog = sys.executable
        permitido, motivo = seguranca.comando_permitido(prog if prog != sys.executable else "python", args, extras)
        if not permitido:
            resultados.append({"nome": e["nome"], "ok": None, "pulada": True, "saida": motivo})
            continue
        t0 = time.time()
        r = seguranca.executar_seguro(prog, args, pasta, timeout=timeout, extras=extras + "," + Path(sys.executable).name,
                                      env_extra=env_py, segredos=segredos or [])
        saida = str(r.get("saida") or "")
        etapa_ok = bool(r.get("ok"))
        resultados.append({"nome": e["nome"], "comando": " ".join(e["comando"]), "ok": etapa_ok,
                           "tempo_s": round(time.time() - t0, 1), "saida": saida[-1800:], "forte": e["forte"]})
        if e["forte"]:
            forca = "forte"
        if not etapa_ok:
            ok_geral = False
            chave = aprendizado_mod.chave_erro(saida)
            break
    rodou = [r for r in resultados if r.get("ok") is not None]
    if not rodou:
        return {"executado": False, "ok": None, "forca": "nenhuma", "etapas": resultados,
                "resumo": "nenhuma etapa pôde rodar", "chave_erro": ""}
    falha = next((r for r in resultados if r.get("ok") is False), None)
    resumo = (f"falhou em {falha['nome']}" if falha else
              "passou: " + ", ".join(r["nome"] for r in rodou))
    return {"executado": True, "ok": ok_geral, "forca": forca, "etapas": resultados, "resumo": resumo, "chave_erro": chave}


def texto_da_falha(v: dict, limite: int = 3500) -> str:
    falha = next((r for r in v.get("etapas", []) if r.get("ok") is False), None)
    if not falha:
        return ""
    return f"Etapa '{falha['nome']}' falhou ({falha.get('comando', '')}):\n{falha.get('saida', '')[-limite:]}"


# ---------------------------------------------------------------- revisor independente

CRITERIOS_PADRAO = [
    ("atende_pedido", "O resultado cumpre TODOS os pontos do pedido original, sem omitir nenhum."),
    ("sem_regressao", "Nada que funcionava foi removido ou quebrado; mudanças fora do escopo são justificadas."),
    ("casos_de_borda", "Entradas vazias, nulas, limites e erros previsíveis são tratados."),
    ("seguranca", "Não há segredo no código, comando perigoso, SQL/shell montado com texto do usuário nem caminho sem validação."),
    ("legibilidade", "Nomes e estrutura permitem manter o código; nenhuma duplicação evitável grande."),
]


def prompt_revisor(objetivo: str, resultado_executor: str, criterios=None) -> str:
    criterios = criterios or CRITERIOS_PADRAO
    lista = "\n".join(f"- {cid}: {texto}" for cid, texto in criterios)
    return (
        "Você é um REVISOR INDEPENDENTE. Não escreva nem altere arquivos. Leia o que foi feito no workspace e julgue "
        "SOMENTE pelos critérios abaixo. Seja cético: o autor pode ter errado.\n\n"
        f"Pedido original:\n{objetivo[:3000]}\n\nO que o autor diz que fez:\n{resultado_executor[:3000]}\n\n"
        f"Critérios:\n{lista}\n\n"
        'Responda APENAS com JSON: {"criterios": [{"id": "...", "ok": true|false, "motivo": "uma frase"}], '
        '"aprovado": true|false}. "aprovado" só é true se TODOS os critérios forem ok.'
    )


def interpretar_revisao(resposta: str, criterios=None) -> dict:
    """Lê o JSON do revisor. Qualquer dúvida vira `aprovado: None` (inconclusivo) — nunca aprovação por padrão."""
    ids = [c[0] for c in (criterios or CRITERIOS_PADRAO)]
    m = re.search(r"\{.*\}", str(resposta or ""), re.S)
    if not m:
        return {"aprovado": None, "criterios": [], "motivo": "resposta do revisor sem JSON"}
    try:
        d = json.loads(m.group(0))
    except ValueError:
        return {"aprovado": None, "criterios": [], "motivo": "JSON do revisor inválido"}
    itens = []
    for c in d.get("criterios", []) if isinstance(d, dict) else []:
        if isinstance(c, dict) and str(c.get("id")) in ids and isinstance(c.get("ok"), bool):
            itens.append({"id": str(c["id"]), "ok": c["ok"], "motivo": str(c.get("motivo", ""))[:300]})
    if {i["id"] for i in itens} != set(ids):
        return {"aprovado": None, "criterios": itens, "motivo": "o revisor não avaliou todos os critérios"}
    aprovado = all(i["ok"] for i in itens)        # não confia no campo "aprovado": recalcula
    reprovados = [f"{i['id']}: {i['motivo']}" for i in itens if not i["ok"]]
    return {"aprovado": aprovado, "criterios": itens, "motivo": "; ".join(reprovados)}


def escolher_modelo_revisor(modelo_executor: str, preferido: str = "", candidatos=()) -> str:
    """Revisor de OUTRO modelo (de preferência outro provedor): quem revisa não pode ser quem escreveu."""
    ex = (modelo_executor or "").strip()
    prov = ex.split("/", 1)[0] if "/" in ex else ""
    opcoes = [m for m in ([preferido] + list(candidatos)) if m and m.strip() and m.strip() != ex]
    for m in opcoes:
        if prov and not m.startswith(prov + "/"):
            return m
    return opcoes[0] if opcoes else ""
