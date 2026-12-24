"""Ciclo de qualidade do Laboratório: contexto → execução → JUIZ DE AMBIENTE → correção escalonada → lições.

Fica separado do orquestrador para que cada regra possa ser testada sozinha. O orquestrador só chama:
`instalar`, `preparar`, `contexto_para`, `escolher_modelo`, `registrar_chamada`, `avaliar_permissao`,
`preparar_worktrees`/`integrar_worktrees` e `finalizar`.
"""
from __future__ import annotations

import threading
import time
from pathlib import Path

from . import juiz, mapa as mapa_mod, politica, roteador as roteador_mod, seguranca
from .aprendizado import Aprendizado
from .metricas import Metricas, custo_da_resposta
from .resumo import resumir_extrativo
from .traces import Traces
from .worktrees import Worktrees

_SEM_CONFIG: Path | None = None
PAPEIS_COM_CONTEXTO = {"analista", "implementacao", "interface", "seguranca", "testes", "integracao"}


def _base(cfg) -> Path:
    arq = getattr(cfg, "arquivo", None)
    if arq:
        return Path(arq).parent
    # configuração em memória (testes, scripts): não polui a pasta de dados real da pessoa
    global _SEM_CONFIG
    if _SEM_CONFIG is None:
        import tempfile
        _SEM_CONFIG = Path(tempfile.mkdtemp(prefix="lundercode-sem-config-"))
    return _SEM_CONFIG


def _segredos(cfg) -> list[str]:
    return [str(cfg.get(k, "") or "") for k in ("router9_chave", "router9_chave", "gemini_chave")]


def instalar(orq) -> None:
    base = _base(orq.cfg)
    orq.metricas = Metricas(base / "metricas.db")
    orq.traces = Traces(base / "traces", segredos_fn=lambda: _segredos(orq.cfg))
    arq = str(orq.cfg.get("aprendizado_arquivo", "") or "").strip()
    orq.aprendizado = Aprendizado(Path(arq) if arq else base / "aprendizado.db")
    orq.roteador = roteador_mod.Roteador(orq.cfg, orq.metricas)
    orq.memoria = None           # o Aplicativo liga estes dois depois de construí-los
    orq.rh = None
    orq._mapas = {}
    orq._trava_mapas = threading.Lock()
    orq._lock_sessao = threading.Lock()


def preparar(orq, t) -> None:
    t.categoria = roteador_mod.classificar(t.objetivo)
    try:
        t.antes = mapa_mod.assinatura_arquivos(t.pasta)
    except OSError:
        t.antes = {}
    orq.traces.registrar(t.id, "inicio", objetivo=t.objetivo, pasta=str(t.pasta), modo=t.modo, categoria=t.categoria,
                         papeis=[p.id for p in t.papeis], modelos=dict(t.modelos))
    t.sink = lambda ev: orq.traces.registrar(t.id, "evento", **ev)


# ---------------------------------------------------------------- contexto

def _embedder(orq):
    modelo = str(orq.cfg.get("embeddings_modelo", "") or "").strip()
    if not modelo:
        return None
    from . import roteador9
    return mapa_mod.Embedder(roteador9.url_base(orq.cfg), modelo, str(orq.cfg.get("router9_chave", "") or ""),
                             cache=_base(orq.cfg) / "embeddings.json")


def mapa_de(orq, pasta: Path):
    chave = str(Path(pasta).resolve())
    with orq._trava_mapas:
        m = orq._mapas.get(chave)
        if m is None:
            m = orq._mapas[chave] = mapa_mod.Mapa(Path(pasta), embedder=_embedder(orq))
        m.construir()
        return m


def _memoria_do_workspace(orq, pasta: Path):
    if orq.memoria is None:
        return None
    try:
        proj = orq.memoria.projeto()
        if proj.get("existe") and Path(proj["caminho"]).resolve() == Path(pasta).resolve():
            return orq.memoria
    except Exception:
        pass
    return None


def contexto_para(orq, t, p) -> str:
    """Só o que ajuda este papel agora: mapa, trechos relevantes, memória VÁLIDA e lições comprovadas."""
    if p.id not in PAPEIS_COM_CONTEXTO and not p.id.startswith("correcao"):
        return ""
    partes: list[str] = []
    pasta = p.pasta or t.pasta
    if orq.cfg.get("contexto_automatico", True):
        try:
            texto = mapa_de(orq, pasta).contexto(t.objetivo, int(orq.cfg.get("contexto_orcamento", 7000) or 7000))
            if texto:
                partes.append(texto)
        except Exception as e:      # contexto é um bônus: nunca derruba a tarefa
            t.evento("aviso", f"mapa do repositório indisponível: {e}"[:200], p.id)
    mem = _memoria_do_workspace(orq, t.pasta)
    if mem is not None:
        try:
            txt = mem.contexto(t.objetivo, 5).get("texto", "")
            if txt:
                partes.append("Memória do projeto (só itens vigentes; ⚠ = confira):\n" + txt)
        except Exception:
            pass
    try:
        txt, ids = orq.aprendizado.para_o_prompt_validado("codigo", 6)
        if txt:
            partes.append(txt)
            with t._trava:
                t.licoes_usadas = sorted(set(t.licoes_usadas) | set(ids))
    except Exception:
        pass
    return "\n\n".join(partes)


# ---------------------------------------------------------------- roteamento e registro de chamadas

def escolher_modelo(orq, t, p, tentativa: int = 0) -> str:
    if p.modelo:                                  # escolha explícita da pessoa sempre vence
        return p.modelo
    categoria = roteador_mod.classificar(t.objetivo, p.id.rstrip("0123456789").replace("correcao", ""))
    categoria = t.categoria if p.id.startswith("correcao") else categoria
    modelo, motivo = orq.roteador.escolher(categoria, tentativa)
    if modelo:
        t.evento("roteamento", f"{p.nome}: {modelo} — {motivo}", p.id, {"modelo": modelo, "categoria": categoria})
        return modelo
    return str(orq.cfg.get("programador_modelo", "") or "")


def registrar_chamada(orq, t, p, resposta, modelo: str, tempo_s: float) -> None:
    c = custo_da_resposta(resposta.get("dados") if isinstance(resposta, dict) else None)
    reg = {"papel": p.id, "modelo": modelo, "tempo_s": round(tempo_s, 2), "custo": c["custo"] if c["visto"] else None,
           "tokens_in": c["tokens_in"], "tokens_out": c["tokens_out"], "tentativa": t.tentativa_atual}
    with t._trava:
        t.chamadas.append(reg)
    orq.traces.registrar(t.id, "chamada", **reg)


def custo_total(t) -> float | None:
    custos = [c["custo"] for c in t.chamadas if c["custo"] is not None]
    return round(sum(custos), 6) if custos else None


# ---------------------------------------------------------------- permissões: humano só no irreversível

def avaliar_permissao(orq, t, d: dict, item: dict) -> None:
    if not orq.cfg.get("aprovacao_inteligente", True):
        return
    p = t.papel(item["papel"])
    dec = politica.decidir(d, (p.pasta if p and p.pasta else t.pasta))
    item["politica"] = dec
    t.evento("politica", f"{dec['acao']} ({dec['classe']}): {dec['motivo']}", item["papel"], dec)
    if dec["acao"] == "humano":
        return

    def responder():
        resposta = "once" if dec["acao"] == "permitir" else "reject"
        try:
            orq.cliente.responder_permissao(item["sessao"], item["id"], resposta)
        except Exception as e:
            t.evento("aviso", f"não consegui responder a permissão automaticamente: {e}"[:200], item["papel"])
            return
        with t._trava:
            t.permissoes.pop(item["id"], None)
        t.evento("permissao", f"{'permitido' if resposta == 'once' else 'negado'} automaticamente: "
                              f"{item['titulo'][:120]}", item["papel"], {"resposta": resposta, "automatica": True})
        orq._log("lab:decisao-auto", f"{t.id} {item['papel']} {dec['acao']} {dec['classe']}")

    threading.Thread(target=responder, daemon=True, name="lab-politica").start()


# ---------------------------------------------------------------- worktrees

def preparar_worktrees(orq, t, papeis):
    if not orq.cfg.get("paralelo_worktrees", True):
        return None
    wt = Worktrees(t.pasta, t.id)
    ok, motivo = wt.pode_usar()
    if not ok:
        t.evento("aviso", f"paralelo sem worktrees: {motivo}; os agentes compartilham a pasta", "")
        return None
    for p in papeis:
        d = wt.criar(p.id)
        if d is None:
            wt.limpar()
            for q in papeis:
                q.pasta = None
            t.evento("aviso", "não consegui criar os worktrees; os agentes compartilham a pasta", "")
            return None
        p.pasta = d
    t.evento("coordenacao", "cada agente em paralelo trabalha num worktree git isolado; a integração passa por teste", "")
    return wt


def integrar_worktrees(orq, t, wt, papeis) -> None:
    for p in papeis:
        wt.commitar(p.id, f"{p.nome}: {t.objetivo[:80]}")
    r = wt.integrar([p.id for p in papeis],
                    (lambda pasta: juiz.verificar(pasta, orq.cfg, _segredos(orq.cfg),
                                                  float(orq.cfg.get("lab_timeout_s", 900) or 900)))
                    if orq.cfg.get("juiz_ambiente", True) else None)
    t.integracao = {k: r[k] for k in ("integrado", "conflitos", "branch", "motivo", "papeis_com_mudanca")}
    orq.traces.registrar(t.id, "integracao", **t.integracao)
    if r["integrado"]:
        t.evento("coordenacao", "integração por merge concluída e validada pelo ambiente" if r["papeis_com_mudanca"]
                 else "nenhum agente alterou arquivos", "")
        wt.limpar()
    else:
        t.bloqueio = f"{r['motivo']} (ramos preservados: lc/{t.id}/*)"
        t.evento("conflito", t.bloqueio, "")
        wt.limpar(manter_ramos=True)
    for p in papeis:
        p.pasta = None


# ---------------------------------------------------------------- replay

def replay(orq, params: dict, isolar: bool = True) -> dict:
    """Refaz uma tarefa a partir do trace, por padrão numa CÓPIA do workspace (o original não é tocado)."""
    from .worktrees import copiar_workspace
    origem = Path(params["pasta_original"])
    if not origem.is_dir():
        raise ValueError("a pasta original da tarefa não existe mais")
    pasta = copiar_workspace(origem) if isolar else origem
    t = orq.iniciar(params["objetivo"], papeis=params.get("papeis"), pasta=pasta, modo=params.get("modo", "auto"),
                    modelos=params.get("modelos"))
    t["replay_de"] = params.get("origem_id", "")
    t["pasta_replay"] = str(pasta)
    return t


# ---------------------------------------------------------------- finalização

def _definicao(id_: str, nome: str, resumo: str, instrucao: str) -> dict:
    return {"id": id_, "nome": nome, "resumo": resumo, "escopo": "arquivos do workspace", "instrucao": instrucao}


def _rodar_correcao(orq, t, motivo_texto: str, tentativa: int, anterior: str) -> str:
    from .orquestrador import Papel
    p = Papel(_definicao(f"correcao{tentativa}", f"Correção {tentativa}", "corrige o que o ambiente reprovou",
                         "Você é o responsável por CORRIGIR. Encontre a causa raiz da falha abaixo e conserte o código. "
                         "É proibido apagar, enfraquecer ou pular testes e verificações para fazê-los passar."))
    t.papeis.append(p)
    t.tentativa_atual = tentativa
    ctx = (f"A verificação do ambiente FALHOU depois do trabalho anterior (correção {tentativa}). "
           "O que o agente disse ter feito não vale: vale o que o ambiente confirma. Corrija a causa raiz:\n\n"
           + motivo_texto + "\n\nResumo do trabalho anterior:\n" + resumir_extrativo(anterior, 1200))
    modelo = escolher_modelo(orq, t, p, tentativa)
    p.modelo = modelo if modelo != str(orq.cfg.get("programador_modelo", "") or "") else ""
    orq._executar_papel(t, p, ctx)
    return p.resultado


def _revisar(orq, t, resultado_executor: str) -> dict:
    from .orquestrador import Papel
    executor = next((c["modelo"] for c in t.chamadas if c["papel"] == "implementacao"), "") or \
        str(orq.cfg.get("programador_modelo", "") or "")
    candidatos = [str(orq.cfg.get(f"modelo_{c}", "") or "") for c in roteador_mod.CAMADAS]
    modelo = juiz.escolher_modelo_revisor(executor, str(orq.cfg.get("revisor_modelo", "") or ""), candidatos)
    if not modelo:
        return {"aprovado": None, "criterios": [], "motivo": "sem modelo diferente do executor para revisar "
                                                              "(defina revisor_modelo); revisão independente não executada",
                "executada": False}
    p = Papel(_definicao("revisor", "Revisor independente", "outro modelo, critérios escritos", ""))
    p.prompt_fixo = juiz.prompt_revisor(t.objetivo, resultado_executor)
    p.modelo = modelo
    t.papeis.append(p)
    orq._executar_papel(t, p, "")
    r = juiz.interpretar_revisao(p.resultado)
    r.update(executada=True, modelo=modelo)
    return r


def finalizar(orq, t) -> None:
    """Chamado quando os papéis terminaram. Decide o estado final pelo AMBIENTE e fecha todos os registros."""
    inicio_final = time.time()
    tentativas_ok: dict[int, bool | None] = {}
    verificacao, forca = None, "nenhuma"
    resultado_exec = t.resumo_final or next((p.resultado for p in reversed(t.papeis) if p.resultado), "")
    try:
        if t.bloqueio:
            t.estado, t.erro = "falhou", f"integração bloqueada: {t.bloqueio}"
        elif orq.cfg.get("juiz_ambiente", True) and t.estado == "concluido":
            segredos = _segredos(orq.cfg)
            limite = float(orq.cfg.get("lab_timeout_s", 900) or 900)
            maximo = max(0, min(5, int(orq.cfg.get("lab_max_correcoes", 2) or 0)))
            tentativa, falhou_antes, chave_inicial, texto_correcao = 0, False, "", ""
            v = juiz.verificar(t.pasta, orq.cfg, segredos, limite)
            while True:
                verificacao, forca = v, v["forca"]
                tentativas_ok[tentativa] = v["ok"]
                orq.traces.registrar(t.id, "verificacao", tentativa=tentativa, ok=v["ok"], forca=v["forca"], resumo=v["resumo"],
                                     etapas=[{"nome": e.get("nome"), "ok": e.get("ok")} for e in v["etapas"]])
                t.evento("verificacao", f"tentativa {tentativa}: {v['resumo']} (força {v['forca']})", "", {"ok": v["ok"]})
                if not (v["executado"] and v["ok"] is False) or tentativa >= maximo or t.cancelar.is_set():
                    break
                if not falhou_antes:
                    falhou_antes, chave_inicial = True, v.get("chave_erro", "")
                tentativa += 1
                texto_correcao = _rodar_correcao(orq, t, juiz.texto_da_falha(v), tentativa, resultado_exec)
                v = juiz.verificar(t.pasta, orq.cfg, segredos, limite)
            t.tentativa_atual = tentativa
            t.verificacao = dict(verificacao, tentativas=tentativa + 1, corrigido_automaticamente=bool(falhou_antes and verificacao["ok"]))
            if verificacao["executado"] and verificacao["ok"] is False:
                t.estado, t.erro = "falhou", f"a verificação do ambiente reprovou mesmo após {tentativa} correção(ões): {verificacao['resumo']}"
            elif verificacao["executado"] and verificacao["ok"]:
                t.estado = "concluido"
            # Sem teste que decida: revisor independente (outro modelo) com critérios escritos.
            if t.estado == "concluido" and forca != "forte" and orq.cfg.get("revisor_independente", True):
                rev = _revisar(orq, t, resultado_exec)
                t.verificacao = dict(t.verificacao or {}, revisor=rev)
                orq.traces.registrar(t.id, "revisao", **{k: rev.get(k) for k in ("aprovado", "motivo", "modelo", "executada")})
                if rev.get("aprovado") is False and tentativa < maximo and not t.cancelar.is_set():
                    tentativa += 1
                    _rodar_correcao(orq, t, "O revisor independente reprovou:\n" + rev["motivo"], tentativa, resultado_exec)
                    rev = _revisar(orq, t, resultado_exec)
                    t.verificacao["revisor"] = rev
                if rev.get("aprovado") is False:
                    t.estado, t.erro = "falhou", "o revisor independente reprovou: " + rev["motivo"][:400]
            # Lição só nasce de um caso resolvido de verdade: o ambiente falhou antes e passou depois.
            if falhou_antes and verificacao["executado"] and verificacao["ok"] and forca == "forte":
                texto = (f"Quando aparecer «{chave_inicial or 'a falha de teste'}»: {resumir_extrativo(texto_correcao, 220)}"
                         if texto_correcao else "")
                if texto:
                    lid = orq.aprendizado.propor_licao("codigo", texto, chave_inicial)
                    if orq.aprendizado.validar_licao(lid, True, True, f"tarefa {t.id}: o ambiente reprovou e depois passou "
                                                                      f"(tentativa {tentativa + 1})"):
                        t.evento("licao", "lição validada pelo ambiente e salva", "", {"id": lid})
            if forca == "forte" and t.licoes_usadas:
                aposentadas = orq.aprendizado.registrar_uso(t.licoes_usadas, t.estado == "concluido")
                for lid in aposentadas:
                    t.evento("licao", f"lição {lid} aposentada: não vem ajudando", "", {"id": lid})
        else:
            t.verificacao = {"executado": False, "ok": None, "forca": "nenhuma",
                             "resumo": "juiz de ambiente desligado" if t.estado == "concluido" else "tarefa não concluída"}
    except Exception as e:      # o fechamento nunca pode deixar a tarefa presa
        t.evento("erro", f"erro no ciclo de qualidade: {e}"[:300], "")
    _fechar_registros(orq, t, tentativas_ok, forca, inicio_final)


def _fechar_registros(orq, t, tentativas_ok: dict, forca: str, inicio_final: float) -> None:
    ok_final = t.estado == "concluido"
    for c in list(t.chamadas):
        ok = tentativas_ok.get(c["tentativa"]) if forca == "forte" else ok_final
        if ok is None:
            ok = ok_final
        try:
            orq.metricas.registrar(t.id, c["papel"], t.categoria, c["modelo"], bool(ok), c["tempo_s"], c["custo"],
                                   c["tokens_in"], c["tokens_out"], c["tentativa"], forca)
            if orq.rh is not None and forca == "forte" and c["modelo"]:
                orq.rh.registrar_resultado(c["modelo"], roteador_mod.ESPECIALIDADE_RH.get(t.categoria, "programacao"),
                                           bool(ok), c["tempo_s"], c["custo"])
        except Exception:
            pass
    _gravar_memoria(orq, t, forca)
    orq.traces.registrar(t.id, "fim", estado=t.estado, erro=t.erro, custo=custo_total(t), chamadas=len(t.chamadas),
                         verificacao=(t.verificacao or {}).get("resumo", ""))


def _gravar_memoria(orq, t, forca: str) -> None:
    mem = _memoria_do_workspace(orq, t.pasta)
    if mem is not None and t.estado == "falhou" and t.erro:
        try:
            mem.criar({"categoria": "erros", "titulo": f"Falha: {t.objetivo[:90]}",
                       "conteudo": f"A tarefa falhou com: {str(t.erro)[:700]}\nPrevenção: verifique essa causa antes de repetir.",
                       "tipo": "fato", "fonte": f"tarefa {t.id}", "tags": ["erro", "tarefa"]})
        except Exception:
            pass
    if mem is None or not orq.cfg.get("memoria_resumo_tarefas", True) or t.estado != "concluido":
        return
    try:
        depois = mapa_mod.assinatura_arquivos(t.pasta)
        alterados = [a for a in mapa_mod.arquivos_alterados(getattr(t, "antes", {}), depois) if a in depois][:20]
        verificada = (t.verificacao or {}).get("ok") is True and forca == "forte"
        mem.criar({"categoria": "tarefas", "titulo": f"Tarefa: {t.objetivo[:90]}",
                   "conteudo": resumir_extrativo(t.resumo_final or "(sem resumo)", 900),
                   "tipo": "fato" if verificada else "inferencia",
                   "fonte": f"tarefa {t.id} · " + ((t.verificacao or {}).get("resumo") or "sem verificação do ambiente"),
                   "arquivos": alterados, "tags": ["tarefa", t.categoria], "vigencia_dias": 30})
    except Exception:
        pass
