# Arquitetura atual e limpeza segura

Este documento separa os componentes realmente ligados ao servidor atual dos módulos especializados/legados.

## Núcleo ativo

- `lundercode/servidor.py`: ponto de entrada do servidor local.
- `lundercode/core/`: motor, sessões, ferramentas e Esquadrão Core atual.
- `lundercode/laboratorio.py`: fluxo de tarefas do Laboratório.
- `lundercode/orquestrador.py`: coordenação de sessões e papéis.
- `lundercode/empresa.py` + `lundercode/rh.py`: Modo Empresa e seleção de modelos.
- `lundercode/celular.py` + `web/living-core.*`: ponte com o celular e Núcleo Vivo.
- `lundercode/gemini.py` e `lundercode/freellm.py`: cliente HTTP compartilhado usado pela integração Gemini; não remover `freellm.py` sem substituir essa base.

## Limpeza feita nesta etapa

- Removido o instalador automático do FreeLLMAPI (`freellm_instalar.py`), que clonava um projeto externo, executava `npm install` e iniciava um serviço local.
- Removida a ferramenta `freellmapi_instalar` do catálogo do agente legado.
- Mantidas as configurações antigas de conexão (`freellm_url` e `freellm_chave`) por compatibilidade com instalações que ainda usem o agente legado; elas não instalam nem iniciam serviço algum.
- Preservado `freellm.py`: apesar do nome histórico, ele contém o cliente compatível com API OpenAI que o adaptador Gemini reutiliza.

## Componentes que não devem ser apagados sem uma decisão funcional

- `orquestrador.py` e `core/squad.py` não são duplicatas: o primeiro coordena papéis/sessões; o segundo executa o Esquadrão Core no workspace.
- `empresa.py` e `rh.py` são camadas do Modo Empresa, não cópias do Esquadrão.
- `aprendizado.py` continua ligado a `juiz.py` e `ciclo.py`.
- `virustotal.py` continua ligado ao servidor.

## Próxima auditoria recomendada

O antigo `lundercode/agente.py` não é importado pelo servidor atual. Ele concentra um fluxo especializado antigo de modding/modelagem (Blender, Tripo e MCP), enquanto o Laboratório atual usa `CoreEngine` e `CoreSquad`. Antes de excluir esse conjunto inteiro, validar se o usuário ainda quer manter a automação de mods de jogos/modelagem 3D. Os testes históricos desse agente ainda existem e não foram apagados nesta etapa.

## Limpeza v6 (arquivos e código mortos)
Removidos por não serem carregados nem importados por nada ativo (verificado por busca de referências e pela suíte de testes):
- **Orbe antigo:** `web/orb.js` (588 KB), `orb.html`, `orb-ring.html`, `orb-ring.js`, `hud.js`, `buraco.js`, `lateral.js`, `simulacao-anel.html`, `LICENSE-ultron-orb` e a linha correspondente em `NOTICE.md`.
- **Mochi / FreeLLM:** `web/mochi.js`, `lundercode/mochi.py`, `lundercode/hook_claude.py` e `lundercode/freellm_instalar.py` (o documento acima já os dava como removidos).
- **CSS legado:** a pasta `web/legado/` inteira (`hud`, `mochi`, `limpo`, `tema`) e 39 regras de `app/mente/holo/interface.css` cujos seletores não existem mais no HTML nem no JS.
- **Funções:** `girarRgb` (util.js, com seu teste), `_estado_legado` (ciclo.py), `_exigir_chave` (gemini.py), `ativa_do_tipo` (terminal.py).
- **Histórico:** `MOBILE-ALPHA3/4.md` foram para `docs/historico/`.

### Ainda para decidir (não removidos)
- `lundercode/agente.py`, `blender.py`, `tripo.py`, `mcp.py`, `tela.py`, `requisitos.py`, `esquadrao.py`, `opencode.py` (~230 KB): nada ativo os importa, só testes históricos.
- `lundercode/acordado.py` (impedir o PC de dormir) e `notificar.py` (aviso do Windows): pequenos e sem uso hoje; úteis se forem religados ao Laboratório.
