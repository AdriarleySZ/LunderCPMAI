"""Cliente OpenAI-compatible direto para o 9Router; não depende do OpenCode."""
import json
import urllib.error
import urllib.request

from .. import roteador9, seguranca

def limitar_contexto(messages, max_chars=60000, max_messages=40):
    """Mantém a instrução de sistema e as mensagens mais recentes dentro de um orçamento previsível."""
    if len(messages)<=max_messages and sum(len(str(m.get("content", ""))) for m in messages)<=max_chars:
        return messages
    if not messages: return messages
    sistema=messages[0] if messages[0].get("role")=="system" else None
    restantes=messages[1:] if sistema else messages[:]
    escolhidas=[]; total=len(str((sistema or {}).get("content", "")))
    for item in reversed(restantes):
        custo=len(str(item.get("content", "")))
        if escolhidas and (total+custo>max_chars or len(escolhidas)>=max_messages-(1 if sistema else 0)):
            break
        escolhidas.append(item); total+=custo
    saida=([sistema] if sistema else [])+list(reversed(escolhidas))
    while len(saida)>1 and saida[1].get("role")=="tool":
        saida.pop(1)
    return saida



class ModelError(RuntimeError):
    pass


class RouterClient:
    def __init__(self, cfg):
        self.cfg = cfg

    def models(self):
        return roteador9.listar_modelos(self.cfg)

    def selected_model(self):
        chosen = str(self.cfg.get("programador_modelo", "") or "").strip()
        if chosen:
            return chosen.removeprefix("9router/")
        return roteador9.combo(self.cfg)

    @staticmethod
    def _juntar_chamada(calls, tc, ultimo):
        """Acumula um pedaço de tool_call de um stream, tolerando as variações dos tradutores do 9Router.

        Alguns reenviam `id` e `name` em TODO pedaço (concatenar produzia «write_filewrite_file» e
        «Ferramenta desconhecida»), outros mandam `index: 0` para chamadas paralelas diferentes ou omitem o
        `index`. Regras: um pedaço igual ao que já está guardado é ignorado; id novo no mesmo índice abre outra chamada.
        """
        if not isinstance(tc,dict): return
        fn=tc.get("function") if isinstance(tc.get("function"),dict) else {}
        cid=str(tc.get("id") or "")
        idx=tc.get("index")
        try: idx=int(idx) if idx is not None else None
        except (TypeError,ValueError): idx=None
        if idx is None:
            idx=ultimo[0] if (ultimo[0] is not None and (not cid or cid==calls[ultimo[0]]["id"])) else (max(calls)+1 if calls else 0)
        elif idx in calls and cid and calls[idx]["id"] and cid!=calls[idx]["id"]:
            idx=max(calls)+1
        entry=calls.setdefault(idx,{"id":"","type":"function","function":{"name":"","arguments":""}})
        ultimo[0]=idx
        if cid and not entry["id"]: entry["id"]=cid
        nome=str(fn.get("name") or "")
        atual=entry["function"]["name"]
        if nome and nome!=atual:
            # vazio: define; prefixo crescente («write_» → «write_file»): troca; senão o nome veio partido: junta
            entry["function"]["name"]=nome if (not atual or nome.startswith(atual)) else atual+nome
        if fn.get("arguments"): entry["function"]["arguments"]+=str(fn["arguments"])

    @staticmethod
    def _normalizar_chamadas(message):
        """Aceita tool calls nativos ou o protocolo JSON de fallback para modelos sem tools."""
        if message.get("tool_calls"):
            return message
        content=str(message.get("content") or "").strip()
        if content.startswith("```"):
            content=content.split("\n",1)[-1].rsplit("```",1)[0].strip()
        try: data=json.loads(content)
        except (ValueError,TypeError): return message
        calls=data.get("tool_calls") if isinstance(data,dict) else None
        if not calls and isinstance(data,dict) and data.get("tool"):
            calls=[{"name":data.get("tool"),"arguments":data.get("arguments") or {}}]
        if not isinstance(calls,list): return message
        normalized=[]
        for i,item in enumerate(calls):
            if not isinstance(item,dict): continue
            fn=item.get("function") if isinstance(item.get("function"),dict) else item
            name=fn.get("name") or fn.get("tool")
            args=fn.get("arguments",{})
            if isinstance(args,dict): args=json.dumps(args,ensure_ascii=False)
            if name: normalized.append({"id":str(item.get("id") or f"fallback_{i}"),"type":"function","function":{"name":str(name),"arguments":str(args)}})
        if normalized:
            message=dict(message); message["tool_calls"]=normalized; message["content"]=""
        return message

    def complete(self, messages, tools, timeout=120, model=None, on_token=None):
        pedido=str(model or self.selected_model()).strip()
        if pedido.startswith("openrouter/"):
            key=str(self.cfg.get("openrouter_chave", "") or "").strip(); base="https://openrouter.ai/api/v1"
            model=pedido.removeprefix("openrouter/"); provedor="OpenRouter"
            if not key: raise ModelError("Configure a chave do OpenRouter em Ajustes ou selecione um modelo do 9Router.")
        else:
            # A chave do 9Router é OPCIONAL: o serviço só a exige com REQUIRE_API_KEY=true (padrão: false).
            # Sem chave a requisição vai sem Authorization; se ele exigir, o 401 abaixo explica o que fazer.
            key=roteador9.chave_efetiva(self.cfg); base=roteador9.url_base(self.cfg)
            model=pedido.removeprefix("9router/"); provedor="9Router"
        payload={"model":model,"messages":messages,"temperature":0.2,"max_tokens":4096,"stream":False}
        if tools: payload.update({"tools":tools,"tool_choice":"auto"})
        def request_para(data):
            cab={"Content-Type":"application/json","Accept":"text/event-stream" if data.get("stream") else "application/json"}
            if key: cab["Authorization"]="Bearer "+key
            return urllib.request.Request(base+"/chat/completions",data=json.dumps(data,ensure_ascii=False).encode("utf-8"),method="POST",headers=cab)
        def enviar(data):
            with urllib.request.urlopen(request_para(data),timeout=timeout) as response:
                return json.loads(response.read().decode("utf-8","replace"))
        def enviar_stream(data):
            content=[]; calls={}; ultimo=[None]
            with urllib.request.urlopen(request_para(data),timeout=timeout) as response:
                for raw in response:
                    line=raw.decode("utf-8","replace").strip()
                    if not line.startswith("data:"): continue
                    chunk=line[5:].strip()
                    if chunk=="[DONE]": break
                    try: event=json.loads(chunk)
                    except ValueError: continue
                    if isinstance(event,dict) and event.get("error") and not event.get("choices"):
                        # Erro no meio do stream (o 9Router repassa falhas do provedor assim, já com HTTP 200).
                        err=event["error"]; msg_err=err.get("message") if isinstance(err,dict) else err
                        raise ModelError(f"{provedor} devolveu erro no stream: "+seguranca.redigir(str(msg_err),[key])[:250])
                    choices=event.get("choices") or []
                    if not choices: continue
                    delta=choices[0].get("delta") or {}
                    piece=delta.get("content")
                    if isinstance(piece,str) and piece:
                        content.append(piece)
                        if on_token:
                            try: on_token(piece)
                            except Exception: pass
                    for tc in delta.get("tool_calls") or []:
                        self._juntar_chamada(calls,tc,ultimo)
            msg={"role":"assistant","content":"".join(content)}
            if calls: msg["tool_calls"]=[calls[i] for i in sorted(calls)]
            return {"choices":[{"message":msg}]}
        def fallback_sem_tools():
            fallback=dict(payload); fallback.pop("tools",None); fallback.pop("tool_choice",None); fallback["stream"]=False
            fallback["messages"]=[*messages,{"role":"system","content":("Se precisar usar ferramentas, responda somente com JSON no formato "
                '{"tool_calls":[{"name":"list_files","arguments":{"path":"."}}]}. '
                "Use apenas nomes de ferramentas disponíveis na tarefa. Para várias ações, envie uma lista.")}]
            return enviar(fallback)
        try:
            if on_token:
                payload["stream"]=True
                try: data=enviar_stream(payload)
                except urllib.error.HTTPError as first:
                    if first.code not in (400,404,422): raise
                    payload["stream"]=False
                    try: data=enviar(payload)
                    except urllib.error.HTTPError as second:
                        if tools and second.code in (400,404,422): data=fallback_sem_tools()
                        else: raise
            else:
                try: data=enviar(payload)
                except urllib.error.HTTPError as first:
                    if tools and first.code in (400,404,422): data=fallback_sem_tools()
                    else: raise
            choice=(data.get("choices") or [{}])[0]
            message=choice.get("message") or {}
            return self._normalizar_chamadas(message),model
        except urllib.error.HTTPError as exc:
            if exc.code in (401,403):
                if provedor=="9Router" and not key:
                    raise ModelError("O 9Router recusou a requisição sem chave (ele está com REQUIRE_API_KEY=true). "
                                     "Copie a chave de API do painel do 9Router e cole em Ajustes → Chave de API do 9Router.") from exc
                raise ModelError(f"{provedor} recusou a chave de API.") from exc
            detail=""
            try: detail=exc.read(1000).decode("utf-8","replace")
            except Exception: pass
            safe=seguranca.redigir(detail,[key])
            raise ModelError(f"{provedor} respondeu HTTP {exc.code}: {safe[:300]}") from exc
        except Exception as exc:
            if isinstance(exc,ModelError): raise
            raise ModelError(f"Falha ao comunicar com {provedor}: "+seguranca.redigir(str(exc),[key])[:250]) from exc
