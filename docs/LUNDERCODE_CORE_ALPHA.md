# LunderCode Core — migração nativa

## Arquitetura atual

- `lundercode/core/model_client.py`: cliente OpenAI-compatible direto para 9Router; também aceita OpenRouter quando a pessoa configura explicitamente essa alternativa.
- `lundercode/core/session_client.py`: sessões síncronas usadas pelo chat de programação, Laboratório multiagente, RH e Modo Empresa. Cada sessão mantém contexto e workspace próprios.
- `lundercode/core/engine.py`: agente autônomo com checkpoint persistente, retomada, cancelamento, limite de etapas/tempo e histórico SQLite.
- `lundercode/core/tools.py`: leitura, escrita, busca e execução controlada no workspace; backups separados por sessão e bloqueio de arquivos de credenciais comuns.
- `lundercode/core/squad.py`: Esquadrão nativo com trabalhadores sequenciais, integração final, verificação opcional e empacotamento.
- `android/`: Activity Kotlin, serviço foreground e backend Python embutido com Chaquopy.

## Rotas do Core

- `POST /api/core/start` — inicia tarefa (`objetivo`, opcional `pasta` e `modelo`).
- `GET /api/core/status` e `GET /api/core/sessoes` — estado/histórico.
- `GET /api/core/modelos` — catálogo do 9Router.
- `POST /api/core/cancel` — cancela tarefa.
- `POST /api/core/resume` — retoma tarefa interrompida, limitada ou com erro.
- `POST /api/core/approve` — aprova/recusa uma solicitação de instalação pendente.
- `POST /api/core/session-diff`, `session-accept` e `session-rollback` — revisão das alterações feitas pelo chat de programação.
- `POST /api/core/diff` — devolve diferenças dos arquivos alterados pelo agente persistente.
- `POST /api/core/accept` — registra revisão e mantém as alterações.
- `POST /api/core/rollback` — restaura backups ou remove arquivos novos da tarefa.

## Integrações migradas

- Laboratório principal usa CoreEngine.
- Chat de programação e chat do Laboratório usam sessões do Core.
- Tradução de reserva usa sessão Core sem ferramentas.
- RH consulta modelos diretamente no 9Router e executa benchmarks via Core.
- Modo Empresa usa sessões Core por cargo, com seleção de modelo do RH.
- Esquadrão usa trabalhadores Core em sequência e integrador final; não abre terminais externos.
- Terminal manual continua sendo um terminal separado, não um agente de programação.
- O instalador Termux não instala OpenCode; a configuração do 9Router não é gravada em arquivo global de outro agente.

## Segurança e limites

- Os caminhos são resolvidos e confinados ao workspace; ferramentas bloqueiam arquivos comuns de credenciais e segredos.
- Escritas criam backups por sessão. A pessoa pode inspecionar o diff, manter ou reverter depois da tarefa.
- Instalações `npm install` e `pip install` dentro de `.venv` ficam pausadas até aprovação explícita; instalações globais/forçadas continuam bloqueadas.
- O chat de programação transmite tokens conforme chegam; o Core também grava eventos de texto para o painel do Laboratório.
- Comandos usam `subprocess` com lista de argumentos e `shell=False`; há allowlist e limites de tempo.
- Não existe sandbox de sistema operacional. O confinamento é por caminhos, lista de comandos, `shell=False`, ambiente filtrado e bloqueio de credenciais comuns; builds e testes executam código do próprio projeto. Use workspaces confiáveis.
- Modelos sem tool calling podem usar o protocolo JSON de fallback; se streaming não for suportado, a chamada tenta modo não-streaming. A compatibilidade depende do modelo/roteador e deve ser validada no aparelho.
- O Core não instala dependências nem executa operações destrutivas automaticamente.
- No APK nativo, o processo do 9Router pertence ao sandbox separado do Termux; o usuário deve iniciá-lo no Termux. A edição Termux/PWA pode iniciá-lo diretamente.

## Validação

Os testes unitários do Core cobrem ferramentas, confinamento, bloqueio de credenciais, backups, diffs, rollback, persistência e execução simulada do loop do agente. A validação de rede real exige uma chave e um serviço 9Router ativo; a compilação/instalação do APK exige Android SDK/Gradle e teste em dispositivo físico.

## Compatibilidade histórica

O módulo `lundercode/opencode.py` e algumas chaves `opencode_*` na configuração permanecem apenas para compatibilidade com versões antigas e testes históricos. A implementação antiga `lundercode/esquadrao.py` foi removida: o servidor usa `lundercode/core/squad.py` (`CoreSquad`). O instalador não instala OpenCode e o funcionamento principal não depende dele.
