"""Integração com o 9Router: lê os modelos/combos pela API compatível com OpenAI e entrega ao OpenCode.

O 9Router expõe `GET {url}/models` (padrão http://127.0.0.1:20128/v1). Cada combo (ex.: "arsenal")
aparece como um modelo comum. Para o OpenCode enxergar o combo, injetamos um provedor
`9router` (openai-compatible) via a variável OPENCODE_CONFIG_CONTENT — sem tocar nos arquivos do usuário.
A chave nunca é gravada em disco nem aparece em mensagens de erro.
"""

import json
import os
import re
import shutil
import socket
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from . import seguranca

PROVEDOR = "9router"


URLS_PADRAO = {"http://127.0.0.1:20128/v1", "http://localhost:20128/v1", "http://127.0.0.1:20128", "http://localhost:20128"}


_SONDA: dict = {}
# Cache do provedor `9router` já gravado na config global do OpenCode: (caminho, mtime) -> entrada.
_GLOBAL: dict = {}


def instalado() -> bool:
    """O comando `9router` existe no PATH (é o que abre o painel no navegador)?"""
    if os.environ.get("LUNDERCODE_DETECTAR_9ROUTER", "1") == "0":
        return False
    return bool(shutil.which("9router"))


def respondendo(cfg, timeout: float = 0.4) -> bool:
    """Há algo escutando no endereço do 9Router agora? (conexão TCP rápida, com cache de 5 s)"""
    if os.environ.get("LUNDERCODE_DETECTAR_9ROUTER", "1") == "0":
        return False
    u = urllib.parse.urlparse(url_base(cfg))
    host, porta = u.hostname or "127.0.0.1", u.port or (443 if u.scheme == "https" else 80)
    agora = time.monotonic()
    cache = _SONDA.get((host, porta))
    if cache and agora - cache[0] < 5.0:
        return cache[1]
    try:
        with socket.create_connection((host, porta), timeout=timeout):
            ok = True
    except OSError:
        ok = False
    _SONDA[(host, porta)] = (agora, ok)
    return ok


def em_uso(cfg) -> bool:
    """O 9Router faz parte do setup? Decide pela configuração direta e pelo serviço local ativo.

    `router9_ativo`: "sim" força, "nao" desliga, "auto" decide pelo comando `9router`, endpoint configurado,
    chave de API ou modelo `9router/...`. Nenhuma configuração global de outro agente é consultada.
    O valor padrão de `empresa_executivos` NÃO conta como sinal: ele vem preenchido de fábrica e fica gravado no
    config de todo mundo. `LUNDERCODE_DETECTAR_9ROUTER=0` desliga só a detecção automática (usado pelos testes):
    o que a pessoa configurou de propósito continua valendo.
    """
    modo = str(cfg.get("router9_ativo", "auto") or "auto").strip().lower()
    if modo in ("sim", "true", "1", "on", "ativo"):
        return True
    if modo in ("nao", "não", "false", "0", "off", "desligado"):
        return False
    if _chave(cfg):
        return True
    url = str(cfg.get("router9_url", "") or "").strip().rstrip("/")
    if url and url not in URLS_PADRAO:
        return True
    prefixo = PROVEDOR + "/"
    for k in ("programador_modelo", "modelo_barato", "modelo_medio", "modelo_forte", "revisor_modelo",
              "empresa_ceo_modelo"):
        if str(cfg.get(k, "") or "").startswith(prefixo):
            return True
    if str(cfg.get("router9_modelos", "") or "").strip():
        return True
    if (str(cfg.get("empresa_modo_selecao", "") or "") == "executivos_fixos"
            and str(cfg.get("empresa_executivos", "") or "").startswith(prefixo)):
        return True
    return instalado() or respondendo(cfg)


def url_base(cfg) -> str:
    u = str(cfg.get("router9_url", "") or "http://127.0.0.1:20128/v1").strip().rstrip("/")
    if not u.endswith("/v1"):
        u += "/v1"
    return u


def combo(cfg) -> str:
    return str(cfg.get("router9_combo", "") or "arsenal").strip() or "arsenal"


def _chave(cfg) -> str:
    return str(cfg.get("router9_chave", "") or "").strip()


def _provedor_global(cfg) -> dict:
    """Provedor `9router` que já está na config global do OpenCode ({} se não houver).

    Só leitura, com cache pelo mtime do arquivo. Serve para não perder a chave e os modelos que a
    pessoa já configurou à mão (ou que o próprio 9Router gravou).
    """
    caminho = caminho_config_global(cfg)
    try:
        marca = caminho.stat().st_mtime
    except OSError:
        return {}
    chave_cache = (str(caminho), marca)
    guardado = _GLOBAL.get("provedor")
    if guardado and guardado[0] == chave_cache:
        return dict(guardado[1])
    try:
        bruto = json.loads(caminho.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    provedores = bruto.get("provider") if isinstance(bruto, dict) else None
    entrada = provedores.get(PROVEDOR) if isinstance(provedores, dict) else None
    entrada = entrada if isinstance(entrada, dict) else {}
    _GLOBAL["provedor"] = (chave_cache, entrada)
    return dict(entrada)


def chave_efetiva(cfg) -> str:
    """Chave da API do 9Router configurada diretamente na LunderCode."""
    return _chave(cfg)


def listar_modelos(cfg, timeout: float = 4.0) -> dict:
    """{'ok', 'modelos': [ids], 'combos': [ids de combo], 'erro'} — nunca levanta exceção.

    `/v1/models` é público no 9Router (responde 200 sem chave): serve para descobrir combos, mas
    NÃO prova que a credencial funciona. Quem prova isso é `testar()`.
    """
    cab = {"Accept": "application/json"}
    if _chave(cfg):
        cab["Authorization"] = "Bearer " + _chave(cfg)
    try:
        req = urllib.request.Request(url_base(cfg) + "/models", headers=cab)
        with urllib.request.urlopen(req, timeout=timeout) as r:
            dados = json.loads(r.read().decode("utf-8", "replace"))
        itens = dados.get("data") if isinstance(dados, dict) else dados
        ids, combos = [], []
        for i in itens or []:
            if not isinstance(i, dict) or not i.get("id"):
                continue
            mid = str(i.get("id"))
            ids.append(mid)
            if str(i.get("owned_by") or "").strip().lower() == "combo":
                combos.append(mid)
        return {"ok": True, "modelos": ids, "combos": combos, "erro": ""}
    except urllib.error.HTTPError as e:
        msg = ("o 9Router recusou a chave (preencha a chave de API do 9Router em Ajustes)"
               if e.code in (401, 403) else f"o 9Router respondeu {e.code}")
        return {"ok": False, "modelos": [], "combos": [], "erro": msg}
    except Exception as e:  # noqa: BLE001
        motivo = seguranca.redigir(getattr(e, "reason", e), [_chave(cfg)])
        return {"ok": False, "modelos": [], "combos": [],
                "erro": f"não consegui falar com o 9Router em {url_base(cfg)} ({motivo}). "
                        "O 9Router precisa estar rodando: digite `9router` num terminal (ele abre o painel no navegador) "
                        "e deixe aberto, ou confira o endereço em Ajustes."}


def _mesclar_provedor(base: dict, novo: dict) -> dict:
    """Mescla `options` e `models` sem apagar o que a pessoa já tinha (apiKey, modalities, variantes)."""
    saida = dict(base)
    for chave, valor in novo.items():
        if chave in ("options", "models") and isinstance(valor, dict) and isinstance(saida.get(chave), dict):
            saida[chave] = {**saida[chave], **valor}
        else:
            saida[chave] = valor
    return saida


def modelos_referenciados(cfg) -> list[str]:
    """Modelos individuais do 9Router citados nos Ajustes (sem o prefixo `9router/`).

    O combo continua sendo o padrão. Isto permite fixar um modelo específico do 9Router — por
    exemplo, o DeepSeek do combo no CEO — e dar modelos diferentes às camadas de roteamento.
    A lista é só uma intenção: quem injeta no OpenCode e cataloga no RH confere em `/v1/models`.
    """
    prefixo = PROVEDOR + "/"
    ids: list[str] = []
    for chave in ("empresa_ceo_modelo", "empresa_executivos", "modelo_barato", "modelo_medio",
                  "modelo_forte", "revisor_modelo", "programador_modelo"):
        item = str(cfg.get(chave, "") or "").strip()
        if item.startswith(prefixo):
            item = item[len(prefixo):].strip()
            if item:
                ids.append(item)
    # Compatibilidade de configuração antiga: o valor é migrado para programador_modelo pelo Config.
    legado = str(cfg.get("opencode_modelo", "") or "").strip()
    if legado.startswith(prefixo) and not str(cfg.get("programador_modelo", "") or "").strip():
        ids.append(legado[len(prefixo):].strip())
    # `router9_modelos` aceita um por linha (ou separados por vírgula/espaço), com ou sem prefixo.
    for item in re.split(r"[\s,;]+", str(cfg.get("router9_modelos", "") or "")):
        item = item.strip()
        if item.startswith(prefixo):
            item = item[len(prefixo):].strip()
        if item:
            ids.append(item)
    return list(dict.fromkeys(ids))


def config_opencode(cfg, modelos=None) -> dict:
    """Construtor legado mantido apenas para ler configurações antigas; o Core não o chama."""
    ids = list(dict.fromkeys([combo(cfg)] + [m for m in (modelos or []) if m]
                             + modelos_referenciados(cfg)))
    atual = _provedor_global(cfg)
    opcoes_atuais = atual.get("options") if isinstance(atual.get("options"), dict) else {}
    opcoes = dict(opcoes_atuais)
    url = str(cfg.get("router9_url", "") or "").strip().rstrip("/")
    if url and url not in URLS_PADRAO or not opcoes.get("baseURL"):
        opcoes["baseURL"] = url_base(cfg)          # endereço próprio nos Ajustes manda; senão respeita o global
    chave = chave_efetiva(cfg)
    if chave:
        opcoes["apiKey"] = chave
    modelos_atuais = atual.get("models") if isinstance(atual.get("models"), dict) else {}
    modelos = {}
    for mid in ids:
        antigo = modelos_atuais.get(mid) if isinstance(modelos_atuais.get(mid), dict) else {}
        modelos[mid] = {**antigo, "name": antigo.get("name") or mid}
    novo = {"npm": atual.get("npm") or "@ai-sdk/openai-compatible",
            "name": atual.get("name") or "9Router",
            "options": opcoes,
            "models": {**modelos_atuais, **modelos}}
    return {"$schema": "https://opencode.ai/config.json",
            "provider": {PROVEDOR: _mesclar_provedor(atual, novo)}}


def env_opencode(cfg, modelos=None) -> dict:
    """Injeta provedores no processo OpenCode sem alterar a configuração global do usuário."""
    config = {
        "$schema": "https://opencode.ai/config.json",
        "provider": {},
        # OpenCode V2: pedir confirmação para shell, edição e acesso fora do projeto.
        "permissions": [
            {"action": "shell", "resource": "*", "effect": "ask"},
            {"action": "edit", "resource": "*", "effect": "ask"},
            {"action": "external_directory", "resource": "*", "effect": "ask"},
            {"action": "webfetch", "resource": "*", "effect": "ask"},
            {"action": "websearch", "resource": "*", "effect": "ask"},
            {"action": "subagent", "resource": "*", "effect": "ask"},
            {"action": "skill", "resource": "*", "effect": "ask"},
            {"action": "execute", "resource": "*", "effect": "ask"},
        ],
        # Compatibilidade com OpenCode V1, que usa nomes de ferramentas em vez de ações.
        "permission": {"bash": "ask", "edit": "ask", "webfetch": "ask"},
    }
    if em_uso(cfg):
        config["provider"].update(config_opencode(cfg, modelos).get("provider", {}))
    chave_or = str(cfg.get("openrouter_chave", "") or "").strip()
    if chave_or:
        # OpenRouter fica disponível como alternativa; no Android o provedor principal é o 9Router local.
        modelos_or = {
            "recursive/flint-v1.0:free": {"name": "Flint · Coding Agent (grátis)"},
            "baidu/ernie-5.5-flash-preview:free": {"name": "ERNIE 5.5 Flash Preview (grátis)"},
            "nvidia/nemotron-3-ultra-550b-a55b:free": {"name": "Nemotron 3 Ultra (grátis)"},
        }
        escolhido = str(cfg.get("programador_modelo", "") or "").strip().removeprefix("openrouter/")
        if escolhido:
            modelos_or.setdefault(escolhido, {"name": escolhido})
        config["provider"]["openrouter"] = {"models": modelos_or}
    saida = {}
    saida["OPENCODE_CONFIG_CONTENT"] = json.dumps(config, ensure_ascii=False)
    if chave_or:
        saida["OPENROUTER_API_KEY"] = chave_or
    return saida


def caminho_config_global(cfg) -> Path:
    """Onde o OpenCode lê a config global (~/.config/opencode/opencode.json, respeitando XDG_CONFIG_HOME).

    Pode ser sobrescrito por `opencode_config_global_arquivo` nos Ajustes, para quem instalou o OpenCode
    num lugar fora do padrão.
    """
    bruto = str(cfg.get("opencode_config_global_arquivo", "") or "").strip()
    if bruto:
        return Path(bruto).expanduser()
    base = os.environ.get("XDG_CONFIG_HOME") or str(Path.home() / ".config")
    return Path(base) / "opencode" / "opencode.json"


def gravar_no_global(cfg, modelos=None) -> dict:
    """Mescla o provedor 9router na config GLOBAL do OpenCode, sem apagar o resto do arquivo.

    Só deve ser chamado depois da confirmação explícita da pessoa (um `opencode serve` externo já
    rodando não tem como enxergar OPENCODE_CONFIG_CONTENT, que só vale para o processo que a gente
    sobe). {'ok', 'arquivo', 'erro'} — nunca levanta exceção.
    """
    caminho = caminho_config_global(cfg)
    atual: dict = {}
    if caminho.is_file():
        try:
            bruto = json.loads(caminho.read_text(encoding="utf-8"))
        except (OSError, ValueError) as e:
            return {"ok": False, "arquivo": str(caminho), "erro": f"não consegui ler {caminho}: {e}"}
        if isinstance(bruto, dict):
            atual = bruto
        elif bruto not in (None, {}):
            return {"ok": False, "arquivo": str(caminho),
                     "erro": f"{caminho} não é um objeto JSON válido; grave o provedor manualmente"}
    novo = config_opencode(cfg, modelos)
    provedores = dict(atual.get("provider") or {})
    existente = provedores.get(PROVEDOR)
    # Mescla de verdade: um `apiKey` ou `modalities` já gravado nunca é apagado por engano.
    provedores[PROVEDOR] = _mesclar_provedor(existente if isinstance(existente, dict) else {},
                                             novo["provider"][PROVEDOR])
    atual["provider"] = provedores
    atual.setdefault("$schema", novo["$schema"])
    try:
        caminho.parent.mkdir(parents=True, exist_ok=True)
        tmp = caminho.with_suffix(".tmp")
        tmp.write_text(json.dumps(atual, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp, caminho)
    except OSError as e:
        return {"ok": False, "arquivo": str(caminho), "erro": f"não consegui gravar {caminho}: {e}"}
    return {"ok": True, "arquivo": str(caminho), "erro": ""}


def modelo_padrao(cfg) -> str:
    return f"{PROVEDOR}/{combo(cfg)}"


def modelos_do_combo(cfg, timeout: float = 3.0) -> list[str]:
    """Combos que o 9Router lista em `/v1/models` (`owned_by: "combo"`).

    A rota do painel (`/api/combos`) exige sessão de login e recusa chave de API (401 sempre), por
    isso a lista vem da própria API compatível com OpenAI — a mesma que o OpenCode consome.
    """
    r = listar_modelos(cfg, timeout=timeout)
    return list(r.get("combos") or []) if r.get("ok") else []


def testar(cfg, timeout: float = 30.0) -> dict:
    """Teste real do 9Router: descobre os combos e faz uma chamada mínima no combo configurado.

    `/v1/models` responde sem chave, então ele sozinho não prova nada. Aqui a credencial é exercitada
    de verdade e o resultado diz exatamente o que está faltando. {'ok', 'texto'} — nunca levanta exceção.
    """
    lista = listar_modelos(cfg, timeout=min(timeout, 8.0))
    if not lista["ok"]:
        return {"ok": False, "texto": lista["erro"] or "o 9Router não respondeu"}
    alvo = combo(cfg)
    if alvo not in lista["modelos"]:
        disponiveis = ", ".join(lista["combos"][:8]) or "(nenhum combo listado)"
        return {"ok": False, "texto": f"o 9Router responde, mas não lista o combo «{alvo}». Combos: {disponiveis}"}
    chave = chave_efetiva(cfg)
    corpo = {"model": alvo, "messages": [{"role": "user", "content": "ping"}],
             "max_tokens": 1, "stream": False}
    # A chave é opcional: o 9Router só a exige com REQUIRE_API_KEY=true (padrão: false).
    cab = {"Content-Type": "application/json", "Accept": "application/json"}
    if chave:
        cab["Authorization"] = "Bearer " + chave
    req = urllib.request.Request(
        url_base(cfg) + "/chat/completions", data=json.dumps(corpo).encode("utf-8"), method="POST", headers=cab)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            json.loads(r.read().decode("utf-8", "replace"))
        return {"ok": True, "texto": f"9Router conectado: {len(lista['modelos'])} modelos, "
                                     f"combo «{alvo}» respondeu" + ("" if chave else " (sem chave de API).")}
    except urllib.error.HTTPError as e:
        if e.code in (401, 403):
            if not chave:
                return {"ok": False, "texto": "o 9Router exige chave de API (REQUIRE_API_KEY=true): "
                                              "copie a chave do painel dele e cole em Ajustes."}
            return {"ok": False, "texto": "o 9Router recusou a chave de API (401/403): confira a chave em Ajustes."}
        return {"ok": False, "texto": f"o combo «{alvo}» respondeu {e.code} na chamada de teste."}
    except Exception as e:  # noqa: BLE001
        motivo = seguranca.redigir(getattr(e, "reason", e), [chave])
        return {"ok": False, "texto": f"o 9Router listou os modelos, mas o chat falhou ({motivo})."}


def escolher_modelo_chat(cfg, escolhido: str, fabrica: tuple = ("",)) -> tuple[str, str]:
    """(modelo, aviso) do chat. O combo do 9Router vira a IA padrão quando a pessoa não escolheu outro.

    Antes, o chat caía sempre no modelo gratuito de fábrica do OpenCode e o combo só aparecia na lista:
    pedir \"programe um site\" nunca chegava nas IAs do combo. Agora, se o modelo pedido está vazio ou é o
    de fábrica (a pessoa nunca escolheu), o 9Router está em uso (`em_uso`), `router9_padrao_chat` está
    ligado e o combo existe em `/v1/models`, o chat usa `9router/<combo>`. Qualquer modelo escolhido de
    propósito é respeitado. Se o combo não puder ser usado, cai no modelo de fábrica COM um aviso dizendo o motivo.
    """
    escolhido = str(escolhido or "").strip()
    if escolhido and escolhido not in fabrica:
        return escolhido, ""
    base = escolhido or (fabrica[-1] if fabrica else "")
    if not cfg.get("router9_padrao_chat", True) or not em_uso(cfg):
        return base, ""
    lista = listar_modelos(cfg, timeout=2.0)
    alvo = combo(cfg)
    if lista.get("ok") and alvo in lista.get("modelos", []):
        return modelo_padrao(cfg), ""
    motivo = lista.get("erro") or f"o 9Router responde, mas não lista o combo «{alvo}» (confira o nome do combo em Ajustes)"
    return base, f"Não usei o combo do 9Router: {motivo}"
