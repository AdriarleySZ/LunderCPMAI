# LunderCode One — Core nativo (migração concluída nesta versão)

## Auditoria de estabilidade e visual (dezembro de 2026)

- **Modelo do chat:** o menu do chat agora grava `chat_modelo` (independente do modelo padrão do Gemini e do modelo do Programador) e o envia sempre; o servidor escolhe o motor pelo modelo (`gemini-…` → Gemini; `provedor/modelo` → Core/9Router/OpenRouter). Escolha explícita nunca é trocada pelo combo. Modelo Gemini no Modo Programador gera aviso. Corrigido o fim da resposta do Gemini, que falhava depois de transmitir o texto.
- **Modo Chamada removido:** `chamada.py`, `chamada.js/.css`, estilos `.ch-*`, menu, configurações `chamada_*` e testes dele. «Ei LunderCode» (`util.js`), Tradutor, STT e TTS continuam. O ElevenLabs agora está em `lundercode/elevenlabs.py` e fala pelo `/api/tts` quando há chave e ID da voz (Ajustes → ElevenLabs).
- **Personalização visual:** no painel do botão de fundo, além da imagem, é possível mudar cor/brilho/intensidade do ORB e cor, borda, transparência, brilho e textos da caixa do chat. Vale na hora, fica salvo no mesmo registro do fundo e tem «Restaurar».
- **Interface mais limpa:** removidas as camadas globais pontilhadas (`body::before` em `interface.css` e `redesign.css`).
- **IA do chat:** se o modelo Gemini escolhido estiver indisponível (404) ou no limite (429/5xx) antes de qualquer texto, o servidor tenta outro modelo do próprio Gemini e avisa qual respondeu (nunca troca de motor sozinho). Opção em Ajustes: «Automático» usa o modelo rápido para pedidos simples. A lista de modelos Gemini vem da sua chave (cache de 10 min). Cada resposta mostra o tempo até a 1ª palavra e o total. Conversa longa avisa quando mensagens antigas ficam de fora.
- **Voz:** a resposta passa a ser falada frase a frase enquanto ainda escreve (a pré-busca e a fala normal continuam como reserva).
- **Evals do chat:** `python -m evals chat --modelo <id>` roda perguntas fixas com checagem objetiva no modelo real (precisa de chave/rede) e mostra acerto e tempos.

## Limpeza da plataforma (dezembro de 2026)

- O terminal agora abre apenas um shell comum; a integração de instalar/abrir Freebuff e seus comandos de voz foi retirada.
- O Esquadrão ativo é `lundercode/core/squad.py` (`CoreSquad`). A implementação paralela antiga `lundercode/esquadrao.py` foi removida.
- O Living Core fica acessível em `/living-core` a partir da tela do Modo Holográfico e continua usando o pareamento local por código temporário.
- O cliente `freellm.py` não foi removido: o adaptador do Gemini ainda reutiliza funções dele. Ele não é o Freebuff do terminal.


A programação autônoma agora usa o **LunderCode Core**, com chamadas diretas ao 9Router. OpenCode não é instalado nem necessário. Chat de programação, Laboratório, RH, Modo Empresa e Esquadrão foram conectados ao Core. O app tem sessões persistentes, retomada, cancelamento, limites de execução, backups por sessão e revisão de diff com opção de manter ou reverter. Consulte `docs/LUNDERCODE_CORE_ALPHA.md` e `termux/LEIA-ME.md` para arquitetura, instalação e limites.

**Nota:** as notas de versão antigas abaixo descrevem a arquitetura das versões anteriores e podem mencionar OpenCode; são histórico, não requisitos desta versão.

---

## Correções de estabilidade — Mobile alpha2 / base 1.18.1

- **Memória:** restaurar uma versão agora recupera também a vigência, a data de verificação e as assinaturas dos arquivos. A verificação usa SHA-256 do conteúdo (mantendo leitura de assinaturas antigas) e rejeita caminhos que escapem da pasta do projeto.
- **Brain/neurônios:** a recuperação percorre conexões em profundidade real, mantém listagem, busca, deduplicação, conexões e exportação isoladas por projeto e não injeta itens marcados `precisa_revisar` no contexto. Itens `pesquisado` continuam identificados como não validados, para preservar o fluxo de estudo.
- **Curiosidade:** `0` volta a significar sem limite diário; aprovar/pausar/descartar não consomem a cota; ações fora da transição permitida são recusadas e o mesmo estudo não é contado duas vezes.
- **Estudos:** inicializações simultâneas são serializadas e o limite `0` de chamadas desativa chamadas ao modelo.
- **Testes:** `pytest.ini` separa os testes de regressão das fixtures de `evals/tarefas/`, que são executadas isoladamente pelo sistema de avaliações.
- **Regressões adicionadas:** `tests/test_regressoes_mente.py`. Os testes direcionados de mente, memória, Empresa, RH, celular, OpenCode e Esquadrão passaram; a suíte longa de avaliações permanece separada por executar.

## 1.18.1 - Combo do 9Router como IA padrão do chat e personalidade em SQLite

- **Bug corrigido: o chat nunca usava o combo do 9Router.** O modelo padrão do chat vinha de fábrica como
  `opencode/deepseek-v4.1-flash-free` e o combo só aparecia na lista do seletor; pedir "programe um site" ia sempre
  para o modelo gratuito. Agora, se você não escolheu outro modelo e o 9Router está em uso, o chat usa
  `9router/<combo>` (confere em `/v1/models` antes). Se o combo não existir ou o 9Router estiver fora, o chat cai no
  modelo de fábrica **com um aviso dizendo o motivo**. Escolha manual no seletor sempre vence. Ajuste:
  `router9_padrao_chat` (ligado por padrão). `/api/modelos` devolve o combo como `padrao`.
- **Personalidade (`personalidade.py`, banco `personalidade.db`):** persona (traços e tom editáveis em Ajustes; padrão: curioso, muito bem-humorado, inteligente até demais e determinado),
  humor calculado a partir dos resultados reais das últimas tarefas (acertos seguidos → animado; erros → focado ou
  frustrado) e lembranças por pessoa ("meu nome é…", "lembre que…", "esqueça tudo"). A cada conversa o trecho
  relevante entra na instrução do modelo. Ajustes: `personalidade_ativa`, `personalidade_tracos`, `personalidade_tom`.
- **Limite declarado:** é personalidade e memória de relacionamento, não consciência. O humor só muda o tom, e a
  persona proíbe afirmar que sente emoções reais ou inventar lembranças.
- **Testes:** `tests/test_v1181.py` e `tests/test_v1182_personalidade.py`. Suíte completa: **493 testes OK**.

## 1.18.0 - Mente: rede de neurônios, curiosidade, estudo autônomo, vídeos e autoaperfeiçoamento honesto

Implementa a especificação "IA autônoma + Brain + rede de neurônios" de forma incremental, sem reescrever o
projeto e sem fingir capacidades. Tudo fica em SQLite local e aparece na nova aba **Mente**.

- **Rede de neurônios de conhecimento (`neuronios.py`):** cada conhecimento tem categoria (episódica, semântica,
  procedural, de projeto, preferências), área, conteúdo, exemplos, procedimento, fontes, confiança, estado
  (`pesquisado`, `experimentado`, `validado`, `precisa_revisar`), tags, limitações, versão e histórico.
  Conexões exigem **justificativa verificável** (termos/tags em comum ou relação declarada) e têm tipo e
  intensidade. Há deduplicação conservadora, consolidação, divisão, busca lexical, exportação e recuperação com
  vizinhos. **Não existe teto fixo de neurônios** — a interface só pagina e filtra.
- **Aba Mente (`web/mente.js` + `mente.css`):** visualização real da rede (nós/arestas), detalhe do neurônio,
  criar/editar/apagar, conectar, consolidar, dividir, votar "ajudou/atrapalhou" e testar a recuperação de contexto.
- **Curiosidade (`curiosidade.py`):** fila de perguntas operacionais com custo, benefício, risco, urgência e
  prioridade calculada. Nasce de fatos observáveis (erro repetido, conhecimento em revisão/baixa confiança,
  tarefa travada, ideia do usuário) — não de "vontade" inventada. Tem pausa e limite diário
  (`mente_curiosidade_ativa`, `mente_curiosidade_max_dia`).
- **Estudo autônomo (`estudo.py`):** plano → pesquisa (DuckDuckGo) → síntese → experimento → validação →
  registro no Brain → teste de reuso, com evidência e limitação em cada passo. Sem modelo, sem pesquisa ou sem
  sandbox, o estudo **não valida nada**: registra o que foi apenas pesquisado, com confiança menor e a limitação
  escrita. O sandbox roda código em pasta temporária com tempo limite, **sem isolar rede** — por isso vem
  desligado (`mente_estudo_sandbox`) e precisa de autorização explícita. No `.exe`, ele procura um Python real
  (`LUNDERCODE_PYTHON`, `py -3` ou `python` no PATH); se não houver, registra a limitação em vez de fingir.
- **Aprendizado por vídeo (`video.py`):** recebe o arquivo, lê metadados com `ffprobe`, extrai áudio/quadros com
  `ffmpeg` e transcreve com `faster-whisper`/`whisper` **se estiverem instalados**. Sem transcritor, aceita
  transcrição/legendas enviadas ou informa a limitação em vez de dizer que "assistiu". Quadros só são analisados
  se houver modelo multimodal. A análise fica em revisão e só entra no Brain depois de `salvar_no_brain`, com
  timestamps e fontes.
- **Autoaperfeiçoamento (`autoaperfeicoamento.py`):** diagnóstico reproduzível em 6 tarefas (programação,
  raciocínio, instrução, contexto, segurança, conhecimento), classificação das falhas, montagem de dataset JSONL
  com filtro de dados sensíveis e separação treino/validação/teste, e comparação antes/depois. **Treino real só
  roda** com pesos locais declarados, licença informada, `treino_permitido`, backend instalado
  (torch + transformers + peft) e um comando de treino fornecido (`treino_comando`, com `{modelo}`, `{dataset}`,
  `{saida}`). Sem isso, o app explica o motivo e oferece alternativas. O modelo-base **nunca é sobrescrito**;
  versões candidatas só são promovidas com ganho e sem regressão, e há rollback.
- **API:** `/api/mente`, `/api/neuronios*`, `/api/curiosidade*`, `/api/estudo*`, `/api/videos*` (upload multipart
  em `/api/videos/enviar`) e `/api/aperfeicoamento/*`. Upload de vídeo tem limite configurável.
- **Ajustes:** campos para curiosidade, sandbox, limites do estudo, vídeo/Whisper, ffmpeg/ffprobe e treino real.
- **Testes:** `tests/test_v1180.py` cobre persistência/deduplicação/integridade da rede, ausência de teto,
  conexões justificadas, curiosidade/limites, estudo sem invenção de validação, estudo validado com evidência,
  recusa honesta de treino, filtro de PII e split, comparação/promoção, diagnóstico e pipeline de vídeo.
  Suíte completa: **478 testes OK** (14 pulados).

> **Limites declarados:** a rede de neurônios é **memória de conhecimento**, não treinamento de rede neural.
> Nenhum peso de modelo é alterado por ela. Não há multimodal/vídeo "de fábrica": depende de ffmpeg/Whisper e de um
> modelo multimodal configurado. A curiosidade é uma política de priorização, não consciência.

## 1.17.2 - "agente terminou sem texto" corrigido, CEO no DeepSeek do combo e melhorias antes da entrega

- **"não consegui concluir: o agente terminou sem texto de resposta" corrigido (duas causas reais):**
  - a lista de mensagens era pedida com `order=asc&limit=30`, ou seja, as **mais antigas**. Numa tarefa com muitas
    ferramentas a resposta final ficava fora da página e o app jurava que o agente não respondeu. Agora as mensagens
    vêm das mais recentes (`order=desc`) e só contam as criadas depois do prompt atual;
  - falhas do provedor (ECONNREFUSED, 401, limite de uso, execução interrompida) chegavam como "sem texto". Agora o
    erro estruturado do OpenCode 2 é traduzido e mostrado ("o provedor do modelo não respondeu…", "chave recusada"…),
    o que também faz o RH classificar como infraestrutura e **trocar de modelo** em vez de culpar o modelo.
- **Se o agente termina só com ferramentas, o app pede um resumo em texto** (proibido alterar arquivos) em vez de
  marcar a tarefa como falha.
- **O CEO pode usar um modelo específico do 9Router** (`empresa_ceo_modelo`, ex.: o DeepSeek do combo). Esse modelo é
  injetado no OpenCode e catalogado no RH automaticamente; `router9_modelos` libera outros modelos individuais.
- **O CEO revisa e melhora o projeto antes da entrega** (`empresa_ceo_revisao`, ligado por padrão): ele lê as
  evidências, pede melhorias concretas e **executa ele mesmo** cada uma como tarefa real (com revisão de qualidade),
  até `empresa_ceo_max_melhorias` ciclos.
- **Roteamento por camada dentro da Empresa:** `modelo_barato` (tarefas simples), `modelo_medio` (features/testes) e
  `modelo_forte` (bug difícil, arquitetura, segurança) agora valem para as tarefas da empresa; uma falha de
  infraestrutura sobe uma camada antes de trocar de modelo pelo RH.
- **Ajustes:** novos campos para o modelo do CEO, camadas, revisão do CEO e modelos extras do 9Router, com lista de
  modelos reais (datalist) alimentada por `/api/modelos`.

## 1.17.1 - 9Router detectado de verdade no OpenCode 2, combo no seletor e config global preservada

- **OpenCode 2 volta a listar modelos:** a API v2 não traz mais `models` dentro de cada provedor (eles ficaram em
  `/api/model`). Sem ler essa rota, o RH achava que nenhum provedor tinha modelo e a Empresa respondia "nenhum modelo
  disponível para o cargo". Agora os modelos são anexados ao provedor na hora da consulta.
- **O combo do 9Router aparece no seletor de modelo do chat:** a lista vem de `/api/modelos` (OpenCode + combos do
  `/v1/models`), em vez da única opção fixa no HTML. Antes só dava para usar o combo digitando `9router/arsenal` à mão.
- **O combo é descoberto pela rota certa:** `/api/combos` do painel exige sessão de login e recusa chave de API (401
  sempre), então `modelos_do_combo` nunca funcionava. Agora os combos vêm de `/v1/models` (`owned_by: "combo"`).
- **Teste real do 9Router:** `/v1/models` responde sem chave e não prova nada; o novo botão "Testar 9Router" faz uma
  chamada mínima no combo e diz exatamente o que falta (sem chave, chave recusada, combo inexistente).
- **Gravar na config global não destrói mais nada:** `gravar_no_global` mescla `options` e `models` em vez de substituir
  o provedor inteiro. Antes, um clique apagava o `apiKey` e as `modalities` de um 9Router que já funcionava.
- **Chave reaproveitada:** quando `router9_chave` está vazio, a injeção usa a chave que já está no provedor `9router` da
  config global — antes o chat saía sem `apiKey` e voltava 401 com o app achando que estava tudo bem.
- **`router9_ativo` nos Ajustes** (`auto`/`sim`/`nao`): dá para forçar ou desligar a integração sem editar o JSON.
- **Nenhuma versão apaga mais configuração:** `Config` preserva chaves que não conhece (o 1.16.2 apagou 27 chaves,
  incluindo todas as `router9_*`, ao abrir o config do 1.17.0) e só expõe ao navegador as chaves conhecidas.

## 1.17.0 - Juiz de ambiente, roteamento por dados, contexto relevante, worktrees e Empresa sem 9Router

- **Modo Empresa não depende mais do 9Router estar no ar:** o app reconhece sozinho se o 9Router é seu (comando `9router`
  instalado, ou algo respondendo no endereço dele, ou chave/endereço/modelo `9router/...` configurados) e só então o
  consulta e o injeta no OpenCode. Se ele estiver instalado mas fechado, a Empresa usa os modelos do OpenCode e, na falta
  deles, o modelo dos Ajustes, e o aviso diz o que fazer (`9router` num terminal). Quem não usa 9Router não vê mais erro
  de `localhost:20128`. Para forçar: `router9_ativo` = `sim` ou `nao`; `LUNDERCODE_DETECTAR_9ROUTER=0` desliga a detecção.
- **O ambiente é o juiz:** ao terminar, o Laboratório roda sintaxe, testes, lint e tipos que o projeto já configura. Se
  reprovar, há até `lab_max_correcoes` rodadas de correção, cada uma subindo uma camada de modelo. "Concluído" só aparece
  depois disso (antes, bastava um papel responder). Sem testes que decidam, outro modelo revisa com critérios escritos e
  nunca aprova por padrão. A verificação não reaproveita mais `.pyc` velho (reprovava correção feita no mesmo segundo).
- **Roteamento por tarefa:** camadas `modelo_barato`/`modelo_medio`/`modelo_forte`; a política padrão cede à evidência
  assim que há amostra suficiente medida pelo ambiente. Custo e latência de cada chamada ficam em `metricas.db`; o RH
  também passou a medir custo.
- **Contexto melhor:** mapa do repositório (símbolos e dependências, Python via `ast`), busca por relevância (BM25, com
  embeddings opcionais) e resumos que mantêm início, fim e linhas com sinal em vez de cortar no meio.
- **Memória com validade e fonte:** cada item vence (por categoria), detecta quando o arquivo citado mudou ou sumiu,
  e só entra no prompt se estiver vigente (ou fixado, com aviso). `revalidar` renova.
- **Lições só se comprovadas:** nascem quando o ambiente falhou antes e passou depois, e são aposentadas se não ajudam.
- **Observabilidade e replay:** trace de cada tarefa (prompts, respostas, ferramentas, custo, verificações) e replay em
  cópia isolada, opcionalmente com outro modelo.
- **Paralelismo de verdade:** em repositório git limpo, cada agente trabalha num worktree próprio e a integração é por
  merge validado pelo ambiente; conflito ou teste vermelho não tocam o seu workspace.
- **Humano no ponto certo:** rotina segura no workspace é aprovada sozinha; irreversível, rede, instalação e fora do
  workspace continuam perguntando; o catastrófico é negado. Desligue com `aprovacao_inteligente`.
- **Evals** (`python -m evals`): 36 tarefas (bugfix, feature, design, segurança, performance e testes por mutação) com
  testes ocultos, comparação entre agente único, com revisor e Modo Empresa; os resultados alimentam o roteador.

## 1.16.4 - Terminal por cargo mais confiável, calibração com feedback ao vivo e clique direito pela mão

- **Terminal por cargo não digita mais no chute:** em vez de um prazo fixo, a LunderCode agora observa a saída
  da TUI do OpenCode e só digita a tarefa quando ela ficar quieta por um instante (sinal de que está esperando
  entrada) — com um teto de segurança para digitar mesmo assim se a TUI nunca parecer quieta.
- **Calibração com feedback ao vivo:** a tela "mostre os cantos" agora mostra um pontinho acompanhando a mão
  em tempo real por cima dos 4 cantos marcados, para dar pra ver se a cobertura está boa antes do tempo acabar.
- **Clique direito pela mão:** segurar a pinça parada por pouco mais de meio segundo (o cursor fica vermelho
  avisando) e soltar agora abre o menu de contexto, como segurar o dedo na tela de um celular.
- **Caminho da config global do OpenCode nos Ajustes:** o campo (antes só editável no `config.json` na mão)
  agora tem um lugar na tela de Ajustes, para quem instalou o OpenCode fora do caminho padrão.

## 1.16.3 - OpenCode externo, cursor da mão mais natural e fluido, calibração e terminal por cargo

- **OpenCode já rodando sem o 9Router:** `iniciar_servidor` agora confere de verdade se o provedor `9router`
  está disponível no servidor que encontrou (mesmo quando é um `opencode serve` externo, que não enxerga a
  variável de ambiente que a gente injeta nos processos próprios). Quando falta, a interface do Laboratório avisa
  e oferece gravar o provedor na config GLOBAL do OpenCode (`~/.config/opencode/opencode.json`), mesclando com
  o que já existe lá — só roda depois da confirmação da pessoa.
- **Rolagem e clique mais naturais no cursor global:** novo gesto dedicado para rolar — punho fechado ou só
  indicador+médio esticados — separado do arrastar com pinça (que nunca rola mais por engano). O clique por
  pinça ficou mais tolerante a tremor (limite maior + janela de tempo para toques rápidos).
- **Fluidez real:** o cursor da mão trocou a consulta a ~30/s por um fluxo contínuo (SSE em
  `/api/celular/ponteiro/stream`), empurrado pelo servidor assim que o celular manda a amostra — sem atraso
  de sondagem e bem menos carga, com volta automática para a consulta antiga se o fluxo cair.
- **Calibração da mão:** botão "Calibrar mão" no celular — mostre a mão pelos 4 cantos da câmera por alguns
  segundos e a área útil passa a seguir o alcance real da sua mão, no lugar da margem fixa de 12% para todo mundo.
  Vale tanto para o cursor da LunderCode quanto para o controle do mouse do Windows.
- **Terminal por cargo com tarefa:** o botão "Terminal" de um cargo no Modo Empresa já entra com a tarefa em
  andamento desse cargo (ou um briefing das especialidades, sem projeto rodando) digitada como primeiro prompt
  do OpenCode — o terminal não abre mais vazio.

## 1.16.2 - Limpeza, segurança e robustez do Modo Empresa

- **Ollama e OpenJarvis removidos por completo:** módulos, rotas (`/api/openjarvis*`, `/api/modelo`, `/api/pull`), comandos de voz/chat, terminais, ajustes (`ollama_host`, `openjarvis_host`, `ia_threads`, `ia_prioridade_baixa`, `contexto`), auditoria de segurança, estilos e textos. O chat usa o OpenCode (padrão) ou o Gemini; qualquer `motor` antigo na configuração volta sozinho para `opencode`. `/api/estado` e `/api/sistema` não trazem mais o bloco `ollama`.
- **Fonte do Google removida:** a interface não carrega mais o Google Fonts (sem requisição a terceiros ao abrir a página); usa as fontes do sistema, e o CSP deixou de liberar `fonts.googleapis.com` e `fonts.gstatic.com`.
- **Erro interno não vaza mais:** o servidor devolve só "erro interno do servidor" ao cliente; o detalhe (sem segredos) vai para o registro de segurança local. O mesmo vale para falhas inesperadas de comandos e do Laboratório.
- **pyautogui removido** do `requirements.txt` e do workflow (o agente de jogos que o usava já tinha saído).
- **CI com testes:** o workflow agora roda os testes Python e todos os `tests/teste_*.js` a cada push e pull request; o `.exe` só é empacotado em tag `v*` ou execução manual.
- **Versão e changelog:** o código estava em 1.16.1 enquanto o pacote era 1.16.2 e sem entrada neste arquivo; agora tudo é 1.16.2. A pasta `backup_interface_20261025/` foi apagada.
- **RH:** a taxa de sucesso do uso real usa média com prior, `(sucessos + 2) / (tentativas + 4)`, então 1 de 1 deixa de valer mais que 95 de 100. As evidências (uso real e avaliações) perdem metade do peso a cada 30 dias e deixam de contar abaixo de 10%, porque um modelo atualizado mantém o mesmo nome. Registros antigos sem data continuam valendo como estavam.
- **Empresa:** um projeto em andamento quando o app fecha agora é marcado como **interrompido** (tarefas abertas ficam canceladas) e entra no histórico, em vez de sumir. Erros de gravação do `empresa.json` geram um evento de aviso (uma vez por sequência de falhas). Todo texto de erro da empresa e do RH passa por `seguranca.redigir`, também no ramo de erro inesperado, nos resultados de tarefas e nas evidências de testes.
- **Tempo real mais leve:** os fluxos `/api/empresa/eventos` e `/api/lab/eventos` aceitam no máximo 4 conexões cada (a 5ª recebe 429 e a interface cai para consulta periódica), só enviam o estado quando ele muda e mandam um batimento a cada 15 s para detectar quem fechou a aba.
- **Escritório:** a "vida ambiente" (pausas na Copa) é rotulada como decorativa na interface, no código e aqui.
- **Testes:** novos testes para erro interno genérico, limite e envio por mudança do SSE, rotas removidas, prior e decaimento do RH, projeto interrompido, falha de gravação e redação de senhas.

## 1.16.1 - Correções do Modo Empresa e aprendizado com o Brain

- RH: avaliações malsucedidas agora contam como modelos testados, têm status por especialidade e penalizam a classificação; falhas de formato JSON também afetam as estatísticas reais.
- Executivos: respostas inválidas podem acionar um modelo alternativo, respeitando modelos fixados e modo manual.
- Qualidade: uma entrega não é aprovada se a verificação automatizada não foi executada; fica bloqueada com uma instrução para configurar os testes.
- Brain: a Empresa reutiliza a memória existente por workspace, registra aprendizados de correções validadas e recupera lições relevantes em tarefas futuras. Aprendizados não validados ficam identificados como inferências.
- Catálogo: a aba Empresa atualiza periodicamente a lista de modelos pela API suportada do OpenCode enquanto está visível.
- Escritório: animações leves para agentes em execução e transição visual entre salas quando o estado real do agente muda, respeitando a preferência de movimento reduzido do sistema.
- Testes adicionados para avaliação malsucedida, atribuições independentes por cargo, fallback de JSON, bloqueio sem testes e integração com o Brain.

## 1.16.0 - Modo Empresa: hierarquia de agentes, RH de modelos e escritório virtual

- **Modo Empresa (novo):** aba **Empresa** com uma hierarquia real sobre o Laboratório e o Esquadrão. O **CEO** (sessão do OpenCode) define o resultado esperado e os critérios de sucesso; o **Gerente de Operações** decompõe o objetivo em tarefas com critérios de aceitação; os **funcionários** executam pelos papéis já existentes do orquestrador, cada um com o modelo escolhido pelo RH; o **Gerente de Qualidade** revisa de forma independente (verificação real do Laboratório + revisão por outro modelo) e pode reprovar com problemas, evidências e correções concretas. O CEO aprova ou rejeita a entrega final — ou você, se ligar a aprovação humana.
- **Máquina de estados explícita:** cada tarefa passa por pendente → planejada → aguardando execução → em execução → aguardando revisão → aprovada → concluída, com reprovada/em correção, bloqueada, cancelada e falha. Transições inválidas são recusadas; nada é marcado como concluído sem cumprir os critérios. Limites de correção (`empresa_max_correcoes`), de tarefas e de substituições de modelo evitam ciclos infinitos; um bloqueio persistente para o projeto e explica o motivo.
- **RH de modelos:** o catálogo é lido da API do servidor do OpenCode (é lá que o combo do 9Router aparece quando conectado como provedor). A LunderCode diferencia **catalogado** (consta na lista), **conectado** (provedor respondeu) e **testado** (passou por um mini-teste real). Se o OpenCode estiver fora, mostra o último catálogo válido marcado como possivelmente desatualizado — a LunderCode não lê a janela de outro aplicativo.
- **Seleção por cargo e evidência:** cada cargo (CEO, operações, qualidade, programador, arquiteto, testador, segurança, designer, pesquisador, documentador) tem especialidades; a nota vem primeiro de resultados **medidos** (mini-testes e uso real), depois **documentados** (metadados do provedor) e só então **estimados** (palpite pelo nome, sempre sinalizado). Três modos: **automático**, **executivos fixos** (o modelo preferido dos cargos executivos, padrão `opencode/deepseek-v4.1-flash-free`, é mantido enquanto estiver conectado) e **manual**. Dá para fixar um modelo num cargo; modelos fixados nunca são substituídos sem você.
- **Avaliação real sob demanda:** o botão **Avaliar modelos** roda mini-testes curtos e seguros (sem tocar em arquivos) por especialidade e registra latência e sucesso. Consome o combo, então só roda quando você pede. O uso real também ensina: cada chamada registra tentativa/sucesso/latência por especialidade.
- **Recuperação de falhas:** falhas são classificadas (autenticação, limite de uso, conexão, tempo, formato, modelo indisponível) e o RH propõe substituto compatível com a função; trocas, motivos e resultados ficam no histórico. Modelo fixado que falha bloqueia a tarefa em vez de ser trocado às escondidas.
- **Execução real e isolada:** as tarefas rodam uma por vez (sem dois agentes nos mesmos arquivos ao mesmo tempo) e um checkpoint do Laboratório é criado antes de qualquer alteração. O orquestrador ganhou atribuição de modelo por papel (`modelos` no `iniciar`); sem atribuição, tudo continua usando o modelo dos Ajustes — o Esquadrão e o Laboratório funcionam como antes.
- **Escritório virtual:** salas do CEO, operações, qualidade, produção e reuniões mostram só o que está acontecendo de verdade (uma sessão rodando, uma tarefa na fila, uma revisão em curso). Sem animação fingindo trabalho — a única exceção é a **vida ambiente** (agentes ociosos que passam na Copa ou no sofá), que é **decorativa**, sorteada ao acaso, não representa trabalho real e pode ser desligada na caixinha do escritório; `prefers-reduced-motion` é respeitado.
- **Persistência e transparência:** projetos e histórico ficam em `empresa.json` na pasta de dados (formato novo e separado, sem migração); o RH fica em `rh.json`. A linha do tempo de eventos mostra quem fez o quê e por quê. Chaves e senhas continuam fora de logs e da interface.
- **Testes:** 21 testes novos (`test_rh.py`, `test_empresa.py`) cobrem descoberta, seleção, fixação, máquina de estados, ciclo de correção, limites, aprovação humana e persistência — todos com dublês, sem OpenCode real.

## 1.15.0 - Brain, memória por projeto e interface reorganizada

- **Brain (novo):** aba própria para a memória persistente do projeto. Fica num SQLite local (`memoria.db`, em `pasta_dados()`), separada por projeto pela pasta de trabalho/laboratório. Nada é enviado para fora: a busca é lexical, determinística e local, sem embeddings nem serviços externos.
- **O que dá para fazer:** buscar por título, conteúdo, tag ou fonte; filtrar por categoria (contexto, arquitetura, preferências, decisões, tarefas, erros, referências) e por tipo (**confirmado**, **inferência**, **desatualizado**); ver detalhes, origem, arquivos, datas e relações; criar, editar, excluir, fixar no contexto, restaurar versões do histórico e exportar em JSON. **Esquecer tudo** exige digitar `APAGAR`.
- **Grafo + lista acessível:** o grafo SVG mostra categorias, nós e relações; a lista é a alternativa sem SVG. Dá para navegar com Tab, abrir com Enter/Espaço e andar entre vizinhos com as setas. A preferência de visualização fica no navegador.
- **Análise real do projeto:** **Analisar projeto** lê README, manifestos, arquivos e pastas de teste que existem de verdade e registra fatos com origem. Não inventa conteúdo; se nada for encontrado, o Brain continua vazio.
- **Contexto no chat:** antes de responder, o servidor busca poucas memórias relevantes para a mensagem (as fixadas têm prioridade entre as relevantes) e as envia como contexto. A interface mostra quais memórias foram usadas e um atalho para abrir cada uma no Brain. Sem correspondência, nada é injetado.
- **Agente de jogos fora do runtime principal:** a aba e as rotas antigas `/api/agente/*` não fazem parte do servidor atual; o Laboratório usa `CoreEngine` e `CoreSquad`. Os módulos históricos do agente especializado ainda permanecem no repositório por compatibilidade/testes, mas não são carregados pelo servidor. Nesta revisão, o instalador automático do FreeLLMAPI e sua ferramenta foram removidos. `aprendizado.py` permanece porque `juiz.py` e `ciclo.py` ainda o utilizam; `freellm.py` permanece como base HTTP compartilhada pelo `gemini.py`.
- **Identidade:** o Gemini passou a ser usado por `Aplicativo.gemini`; o prompt do chat e do OpenCode afirma que a assistente foi criada por **Adriarley**.
- **Interface:** a navegação ganhou **Brain**, os Ajustes perderam o bloco do Agente e a paleta aponta para o Brain. O visual segue os tokens de `tema.css`/`limpo.css`, com foco visível, contraste, estados vazios e respeito a `prefers-reduced-motion`.
- **Testes:** 161 testes executados (`python -m unittest discover -s tests`), 159 passam e 2 são pulados por dependerem de serviços/chaves externas.

## 1.14.0 - Claude Code e Projeto C fora, interface mais limpa

- **Claude Code saiu de todas as opções ativas:** não existem mais o botão do terminal, o seletor de modelo, o botão de instalar, o atalho do HUD, o item da paleta, o comando por voz/chat, os campos dos Ajustes, o tipo `claude` no backend nem a chave `claude_comando` na configuração. Os arquivos da antiga Mochi (`mochi.py`, `hook_claude.py`, `mochi.js`, `mochi.css`) foram apagados. A limpeza automática de hooks antigos em `~/.claude/settings.json` continua, para não quebrar quem já usava a versão anterior.
- **Projeto C removido:** o botão do chat, o atalho do HUD, o comando "ativar projeto C" e a opção `modo_codigo` da configuração saíram. Programação de verdade fica na aba **Laboratório** (OpenCode). O aviso de "modo de programação" usado pelo Laboratório permanece só como instrução interna.
- **Painel do computador recolhido por padrão:** a lateral "Seu computador" não ocupa espaço até você clicar em **COMPUTADOR** no topo. O estado é lembrado no navegador, o botão mostra `aria-pressed` e a lateral tem um × para fechar. Em telas menores que 1120 px ela continua fora do caminho.
- **Interface:** o avatar das respostas e o logo em telas pequenas passaram de "E" (resíduo da Edith) para "L"; a paleta **Ctrl+K** ganhou as abas Tradutor e Brain, **Abrir o Freebuff** e **Mostrar/esconder o painel do computador**; os Ajustes continuam em seções que abrem e fecham.
- **Comandos do Freebuff:** "abre o Freebuff", "instala o Freebuff" e "diga ao Freebuff: ..." funcionam pelo chat, além dos botões do terminal.
- **Teste de interface atualizado:** `python construir_teste.py` agora funciona no Windows e embute os estilos, scripts e bibliotecas de `web/` (antes dependia de `/opt/npm-tools`). O `lundercode-interface-teste.html` foi regenerado sem Claude Code nem Projeto C.

## 1.13.0 - coordenador de agentes, Freebuff e tradutor de voz

- **Chat principal no OpenCode:** o motor padr?o ? o OpenCode; a sess?o ? reaproveitada por `conversa_id`. O modelo gratuito `opencode/deepseek-v4.1-flash-free` foi validado pela rota HTTP completa (`/api/chat`), n?o s? pelo cliente.
- **Coordenador de tr?s agentes:** a aba **Laborat?rio** agora escolhe **individual**, **sequencial** ou **paralelo** (at? 3 agentes) conforme o pedido. Tarefa simples n?o abre seis agentes. O modo paralelo usa escopos separados (implementa??o, interface e seguran?a); testes e integra??o v?m depois para n?o disputarem os mesmos arquivos. A decis?o e o motivo aparecem na tarefa.
- **Sem sobreposi??o silenciosa:** al?m dos escopos, a LunderCode avisa quando dois pap?is paralelos tocam no mesmo arquivo e deixa o integrador reconciliar. Ainda n?o ? um bloqueio de sistema de arquivos; ? uma prote??o de coordena??o.
- **Esquadr?o:** mant?m at? 3 tentativas isoladas por tarefa e at? 9 terminais, com c?pia do workspace por tentativa, aplica??o da tentativa vencedora e integrador. O modo do coordenador ? separado do n?mero de tentativas.
- **Freebuff:** integra??o com o CLI oficial (`npm install -g freebuff`, https://freebuff.com/cli). O bot?o **Abrir Freebuff** s? habilita se o comando existir; **Instalar Freebuff** mostra a confirma??o e roda o comando oficial no terminal. N?o h? API/CLI n?o documentada inventada.
- **Tradutor de voz:** p?gina pr?pria para portugu?s ? ingl?s. Captura/STT usam Web Speech (Edge/Chrome), tradu??o usa OpenCode, TTS usa edge-tts com queda para a voz do navegador, e a sa?da pode ser escolhida com `setSinkId` quando suportado. O microfone ? o padr?o do Windows (o Web Speech n?o aceita `deviceId`). Para ?udio de chamadas ? necess?rio um cabo virtual (ex.: VB-CABLE); sem ele n?o h? captura do som do sistema. A voz ? sint?tica e **n?o clona** a sua voz; clonagem exigiria provedor compat?vel e consentimento expl?cito.
- **Limpeza de motores antigos:** os motores locais antigos saíram das opções da interface. Configurações antigas são migradas (`motor` → `opencode`).
- **Pr?-visualiza??o:** s? marca **rodando** depois de uma resposta HTTP real; mant?m **iniciando** enquanto Vite/Next sobem e mostra logs/erro reais. Validado com servidor est?tico e `npm run dev` no Windows.
- **Interface:** removido o `anime.js` ausente do HTML (evitava 404/CSP), o tradutor entrou no menu e os controles do coordenador ficaram expl?citos. O `tradutor.css` ? carregado localmente.
- **Testes:** su?te completa executada ap?s as mudan?as; resultados e limita??es est?o no relat?rio da entrega.

## Esquadrão de terminais OpenCode (atual)

- **O que é:** na aba **Laboratório**, o cartão **Esquadrão em terminais** abre de 1 a 6 terminais reais, cada um rodando `opencode run` numa tarefa independente. O prompt completo vai como arquivo anexado (`--file`), porque a linha de comando do Windows trunca mensagens com várias linhas.
- **Fluxo real:** os terminais são acompanhados pelo buffer do PTY; um marcador montado em duas partes confirma o código de saída. Quando todos terminam, um terminal **Integrador** recebe os resumos e revisa o workspace. Depois, a LunderCode roda a **verificação final** (comando informado ou detectado) e mostra o código de saída e o log.
- **Sem falso sucesso:** se um trabalhador falhar, o resultado fica em **revisar** mesmo que os testes passem; se a verificação falhar, fica **falhou**. O estado e os códigos vêm dos processos, não de percentuais inventados.
- **OpenCode Desktop:** o botão **Abrir no OpenCode Desktop** abre o aplicativo instalado na pasta do trabalho. Ele é um **cliente**, não um compilador, e não existe API documentada para "enviar o código e mandar compilar". A compilação/verificação é feita pela LunderCode com comandos reais do projeto.
- **Pasta de trabalho = pasta de entrega:** os terminais trabalham na pasta definida no Laboratório, não em uma pasta temporária. Com 1 tentativa, escrevem direto nela; com mais tentativas, cada uma usa uma cópia isolada e a LunderCode aplica de volta os arquivos da tentativa vencedora. No fim, o projeto real já está consolidado nessa pasta.
- **Pacote final:** depois que o esquadrão termina em **concluído** ou **revisar**, **Gerar pasta de entrega** copia o workspace para `.lundercode/entregas/` e **Gerar zip** cria um `.zip` real em `.lundercode/pacotes/`. Os dois incluem `_entrega/RELATORIO.md`, `_entrega/RELATORIO.json` e `_entrega/logs/*.log`, com objetivo, tarefas, tentativas vencedoras, verificação final e logs sanitizados. Ficam de fora `.git`, `node_modules`, ambientes virtuais, `__pycache__`, a própria pasta `.lundercode`, uma `_entrega` antiga e arquivos comuns de credenciais (`.env`, `*.pem`, `*.key`, `id_rsa*`, `credentials.json` etc.). Limites: 500 MB e 20.000 arquivos. O pacote não roda build sozinho: a verificação final do esquadrão já executa o comando informado; se quiser um build, use `npm run build`, `python -m build` ou equivalente nesse campo.
- **Windows:** o modo de terminal completo precisa do `pywinpty` (já está em `requirements.txt` e é instalado no `.exe`). Sem ele, o esquadrão recusa iniciar em vez de fingir que abriu os terminais.
- **Validação real feita aqui:** OpenCode **2.1.3** em `C:\Users\Adriarley\AppData\Roaming\npm\opencode.cmd`; dois terminais criaram `a.txt` com `alfa` e `b.txt` com `beta`, o Integrador terminou com código 0 e a verificação final leu os dois arquivos e passou. Em outro teste real, um terminal criou `main.py`, a verificação passou e o pacote final saiu com `README.md` e `main.py`, excluindo `.env` e `.lundercode`. A pasta de entrega e o zip com relatório/logs são cobertos por testes automatizados; estes não abrem o OpenCode (usam terminal falso e servidor HTTP falso), então a execução real continua sendo a validação manual acima.

## 1.12.0 - Laboratório com agentes OpenCode, preview real e fim das integrações Roblox/Minecraft

- **Aba Laboratório**: coordena agentes de programação de verdade do OpenCode nos papéis Analista, Implementação, Interface/UX, Segurança/revisão, Testes/qualidade e Integração. Cada agente mostra estado (aguardando, planejando, executando, revisando, concluído, falhou, cancelado), arquivos, ferramentas, tempo, erros e pedidos de autorização. Os dados vêm dos eventos reais; não há percentual inventado.
- **OpenCode desacoplado**: cliente HTTP/SSE que fala com o OpenCode 2 (`/api/info`, `/api/session`, `/api/session/:id/prompt`, `/api/experimental/session/:id/wait`, `/api/session/:id/message`, `/api/session/:id/interrupt`, `/api/session/:id/permission/:id/reply`, `/api/session/:id/diff`, `/api/vcs/status`, `/api/event`) e mantém o OpenCode 1 como reserva (`/global/health`, `/session`, `/event` etc.). A LunderCode não instala nem inventa credenciais por você; no OpenCode 2 ela gera uma senha local só em memória para o servidor que sobe.
- **Preview real**: sobe o servidor de desenvolvimento do projeto em `127.0.0.1`, numa porta livre, mostra logs e URL, reinicia e encerra a árvore de processos. Projetos desktop/jogos não são embutidos: a interface explica o limite e oferece abrir externamente.
- **Arquivos e testes**: lista criados/modificados/apagados, diffs, checkpoints em zip, confirmação antes de restaurar (com checkpoint de segurança) e execução do comando de testes do projeto com contagem real de passou/falhou/pulado.
- **Segurança do Laboratório**: comandos apenas de uma lista permitida; caminhos presos à pasta de trabalho/laboratório; sem concatenação de shell com entrada não confiável; timeout, limite de saída e cancelamento; logs com segredos redigidos; ações destrutivas e restauração exigem confirmação; token e cabeçalhos Host/Origin validados; preview só em loopback.
- **Remoção das integrações exclusivas de Roblox e Minecraft**: módulos, ferramentas, receitas, rotas, campos de Ajustes e testes específicos. Continuam funcionando: Blender, Tripo (opcional), anime.js, arquivos, terminal, modding de jogos locais (ex.: Hollow Knight), pesquisa web/GitHub/Hugging Face, VirusTotal e controle de tela.
- **Testes**: `python -m unittest discover -s tests -p "test_*.py"` → **163 testes, 2 pulados, 0 falhas** (Windows, Python 3.12.7, 24/10/2026), incluindo `tests/test_esquadrao.py` e `tests/test_opencode_v2.py`.
- **Estado do OpenCode**: o CLI **2.1.3** está instalado (`npm i -g @opencode/cli`) e o adaptador foi exercitado contra ele; o modelo gratuito `opencode/deepseek-v4.1-flash-free` respondeu e o esquadrão real criou arquivos. Para provedores pagos, rode `opencode auth login`; sem autenticação, use um modelo `opencode/*` gratuito.

## 1.11.1 — Divisões em linha branco-azulada

- Linhas finas branco-azuladas (mesma paleta azul) separam menu e conteúdo, cada aba do menu, logo e rodapé, barra superior e campo de digitação, conversa e painel do computador, além de linhas sob os títulos de página e dos cartões. Só visual; nada muda no funcionamento.

## 1.11.0 — Gemini, painel do computador na lateral e acabamento visual

- **Gemini (Google), opcional:** cole a chave em Ajustes → Gemini (grátis em aistudio.google.com/apikey; fica só neste computador, mascarada). Depois escolha **Gemini (nuvem)** no seletor do chat e/ou em "Quem responde ao agente". Melhor modelo **grátis** para programar, agentes e ler imagens: `gemini-3.8-flash` (padrão; reservas `gemini-3.6-flash` e `gemini-3.5-flash-lite`, também grátis). Conferido na documentação do Google em out/2026.
- **Imagens:** "crie uma imagem de um dragão azul" (ou "desenhe…", "faça um logo para…") gera pelo Gemini, mostra no chat com botão Baixar e salva em `imagens/` na pasta de trabalho. O agente ganhou a ferramenta `gerar_imagem` (pede sua aprovação). **Atenção:** os modelos de imagem do Gemini **não têm plano grátis** (precisa ativar faturamento no Google AI Studio); por isso a geração só roda se você colocar a chave e aceitar. Esta parte não pude testar com uma chave real: se o Google recusar, a LunderCode mostra o motivo.
- **Privacidade:** no plano grátis o Google pode usar o que você enviar para melhorar os produtos dele. A LunderCode avisa nos Ajustes e em Segurança, não manda nada ao Gemini se você não escolher esse motor, e **não troca sozinha** de motor para o Gemini.
- **Lateral direita do chat — "Seu computador":** processador com gráfico dos últimos 60 s, memória, disco, rede (baixando/enviando), bateria, temperatura (quando o sistema informa), quanto a **própria LunderCode** está gastando, os 5 programas mais pesados e há quanto tempo o PC está ligado. Atualiza a cada 3 s só com a tela à vista e pausa quando você está parado. Precisa de tela com 1120 px ou mais; sem o `psutil` a lista de programas some.
- **Acabamento:** fonte Inter, avatar da LunderCode nas respostas, indicador de estado (verde/amarelo/azul), barra lateral com marca na aba ativa, campo de texto com foco suave, cartões em degradê leve, erros em destaque vermelho, sugestões com efeito ao passar o mouse.
- Testes: `tests/test_v1110.py` (Gemini com respostas simuladas, imagem, painel de sistema, auditoria).

## 1.10.0 — visual limpo e pesquisa na web por comando

- **Visual limpo (novo padrão):** a conversa agora ocupa o centro da tela, como num chat de verdade (respostas sem caixa, suas mensagens à direita, campo de texto embaixo). Sem painéis soltos, brilho, desfoque, grade nem orbe; barra lateral simples com ícone e nome; cartões planos; **Ajustes em seções** que abrem e fecham (antes era um formulário gigante). Quer o antigo? **Gerenciar HUD → Visual → HUD completo** (tudo continua lá).
- **Pesquisa na web pelo chat:** "pesquise no Google formas de ganhar dinheiro com Roblox", "procure na internet alternativas open source ao Photoshop", "busque no github bibliotecas de animação 3D". A LunderCode busca (DuckDuckGo; quando você fala de *open source*/GitHub também nos repositórios mais estrelados do GitHub, com licença), lê os resultados e responde organizado, citando as fontes numeradas e com a lista de links no fim. Se uma fonte falhar, usa a outra. O Google em si não pode ser consultado direto (bloqueia programas), por isso o resumo diz de onde veio.
- Links `[texto](https://…)` nas respostas agora viram links clicáveis (só https).
- Mais leve: o visual limpo não desenha o orbe nem o fundo de estrelas.
- Testes: `tests/test_v190.py` ampliado (pesquisa, frases) e `teste_util.js` (links).

## 1.9.0 — abrir/fechar/minimizar programas, mais segurança, bem menos CPU

- **Controle de programas (chat e agente):** "minimiza o spotify", "maximiza o firefox", "restaura o word", "traz o vscode para frente", "fecha o chrome", "encerra o discord", "abre a calculadora", "o que está aberto?". **Fechar** pede para a janela fechar (o programa ainda pergunta se quer salvar); **encerrar** mata o processo e **só depois do seu "sim"** (vale 60 s). Nunca mexe em processos do sistema (explorer, svchost, winlogon, systemd...) nem na própria LunderCode; só em processos do seu usuário; recusa nomes curtos/amplos demais; abrir aceita só nome simples (sem caminho, sem .bat/.ps1/.py...). Se o nome não for um programa, a frase segue como conversa normal.
- **Painel → Programas abertos:** lista as janelas com botões minimizar, maximizar, restaurar, trazer para frente, fechar e encerrar à força (com confirmação).
- **Agente:** ferramentas `janela_listar` (livre), `janela_acao` e `abrir_programa` (pedem sua aprovação; *encerrar* pergunta sempre, até com "liberar tudo"). Exigem "Permitir rodar programas".
- **Segurança:** registro de eventos (`lundercode-seguranca.log`, rotativo, só você lê) com pedidos recusados e ações em janelas; atraso automático após 10 recusas em 60 s (trava tentativa de adivinhar o token); o token na URL só vale para o stream do terminal e a captura de tela (não mais em outras rotas nem em POST); recusa vem antes de ler o corpo do pedido; novos cabeçalhos (X-Frame-Options, Permissions-Policy, Cross-Origin-Opener-Policy); banco de memória com permissão restrita. **Ajustes → Segurança:** verificação das suas configurações (✔/⚠) e últimos eventos.
- **Menos CPU:** novo `leve.js` — depois de 45 s sem mexer (ou janela escondida) as animações CSS congelam, o fundo de estrelas para e as consultas periódicas pausam; tudo volta ao mexer o mouse. PC sem placa de vídeo (renderização por software) liga o **modo leve sozinho**, que agora também desliga o desfoque de fundo. Novo modo **Mínimo** (Ajustes do HUD: sem desfoque e sem animações). A onda de áudio parada não mexe mais no DOM.
  - Medido no navegador de teste (sem GPU, então valores absolutos inflados): 108% → 48% com a tela em uso (modo leve automático) e ~1% parado.
- **Não verificado aqui:** as ações de janela no Windows/macOS (só testado com simulações e processo real no Linux), em PC real com GPU.
- API: `GET /api/janelas`, `POST /api/janelas/acao`, `GET /api/seguranca`. Testes: 212 passam (`tests/test_v190.py`).

## 1.8.7 — a LunderCode não repete erro: memória para código e animação, painel, trava de segurança

- **Não repetir erro:** quando um erro já tem conserto guardado, a mensagem de erro traz **o código que resolveu**, não só um número de receita. Os erros com conserto e as lições também entram nas instruções de **todo trabalho novo** ("MEMÓRIA DA LUNDERCODE").
- **Três domínios:** `blender` (modelagem), `animacao` (scripts com esqueleto/keyframes) e `codigo` (erros de `execute_luau` e de `comando`: compilador, Gradle, etc.). Em código, quando o mesmo passo funciona depois de falhar, vira receita e conserto automaticamente.
- **Lições:** nova ferramenta `aprender_licao`: a LunderCode anota uma frase curta ("no Blender 4 use X") que vale para os próximos trabalhos.
- **Receita só é aprovada com inspeção E prévia:** `blender_inspecionar` + `blender_renderizar` do mesmo arquivo. Receita de animação só se o arquivo tiver animação.
- **Memória da LunderCode no app:** cartão na aba **Agente** com receitas (👍/👎), erros vistos e lições; botão 🗑 para esquecer qualquer item.
- **Trava no `blender_executar`:** recusa script que importa rede/sistema (`subprocess`, `socket`, `urllib`, `shutil`...), usa `os.system`/`os.remove`/`eval`/`exec` ou mexe em caminho fora da pasta do projeto. Não é um sandbox (um código esperto pode escapar); é uma trava contra o erro e o abuso comuns. Tempo máximo por script: 5 minutos. Seu pedido de permissão continua mostrando o código.
- **FreeLLMAPI nos Ajustes:** mostra o estado (não instalado / desligado / no ar, com ou sem chave) e tem botões **Instalar e ligar** e **Ligar**.
- **Painel:** modelo aposentado aparece marcado com ⚠.
- API: `GET /api/aprendizado`, `POST /api/aprendizado/voto|apagar`, `GET /api/freellm/status`. Testes: 192 passam (`tests/test_v187.py`).

## 1.8.6 — a LunderCode aprende com os próprios erros (modelagem no Blender)

Não treina nenhum modelo: ela guarda o que aconteceu e usa nas próximas peças. Tudo local, num SQLite (`aprendizado.db`, na pasta de dados; o caminho pode ser trocado em `aprendizado_arquivo`). Código: `lundercode/aprendizado.py`.

1. **Diário de erros:** todo erro de `blender_executar` é guardado com uma chave sem números e caminhos (o mesmo erro com valores diferentes conta como um só). Se o erro já foi resolvido antes, a mensagem aponta a receita que resolveu.
2. **Receitas verificadas:** cada script que roda vira uma receita; ela só passa a ser sugerida depois que `blender_inspecionar` aprova o arquivo que ela gerou. A ferramenta nova `blender_receitas` (sem pedir permissão) busca por nome da peça ou devolve o código de uma receita pelo `id`.
3. **Regras:** erro que voltou 2 vezes ou mais e já tem conserto vira regra e aparece no resultado de `blender_executar`. O script que dá certo depois de erros na mesma peça vira o conserto deles.
4. **Seus votos:** cada receita guardada aparece no log do trabalho com 👍 e 👎. Com nota -2 ou pior, a receita deixa de ser sugerida.

API: `GET /api/aprendizado` (resumo) e `POST /api/aprendizado/voto` (`{"id": 3, "voto": "up"}`).
Por enquanto só para Blender; código e animação usam a mesma base depois. Testes: `tests/test_v186.py`.

## 1.8.5 — Mochi removida e Blender aberto consertado

- **Mochi removida:** saíram a companheira do topo da tela, os avisos e aprovações do Claude Code por hook, a ponte da Mochi e o `LunderCodeHook.exe` do build. Arquivos: `lundercode/mochi.py`, `lundercode/hook_claude.py`, `web/mochi.js`, `web/mochi.css` (apagados).
- **Limpeza automática:** ao abrir, a LunderCode tira do `~/.claude/settings.json` só as linhas da Mochi (antes faz cópia de segurança `settings.json.lundercode-backup-…`) e apaga `hook.json` e `LunderCodeHook.exe` antigos. Se você tinha a Mochi ligada, o Claude Code volta ao normal sem nenhuma ação sua. Código: `lundercode/limpeza.py`.
- **Porta de "uma LunderCode só":** agora fica em `instancia.json` (sem token, só a porta).
- **Blender aberto (MCP for Blender): mantido e consertado.**
  - O programa é chamado pelo caminho completo do `uvx` (o nome sozinho falhava quando o app foi aberto antes de instalar o uv).
  - Se o servidor falhar, a mensagem agora mostra o código de saída e o último aviso dele. Antes isso ficava escondido.
  - Telemetria desligada (`DISABLE_TELEMETRY=true`): por padrão o servidor manda um registro anônimo de uso.
  - Só 4 ferramentas são usadas: `execute_blender_code`, `look`, `get_scene_info` e `get_addon_status`. As de gerar 3D e buscar assets em sites de terceiros ficam de fora.
  - Se a opção está marcada e o `uvx` não existe, o log do trabalho avisa.
  - **Para ligar:** (1) instale o uv (astral.sh/uv); (2) no terminal, `uvx mcp-for-blender install-addon`; (3) no Blender, ligue "Interface: MCP for Blender" em Editar → Preferências → Add-ons; (4) aperte N na área 3D, abra a aba "MCP for Blender" e clique em "Start MCP Server".
  - Execuções de código no Blender pedem sua aprovação, como antes.
- **Ainda não testado com o Blender real nem no Windows.** Se falhar, a mensagem agora diz o motivo: mande o texto para a gente.
- Testes: 168 passam (novo: `tests/test_v185.py`).

# LunderCode One

A LunderCode One usa o **LunderCode Core** conectado ao 9Router para conversar e trabalhar em projetos. A plataforma reúne
Chat, Laboratório, Esquadrão, RH, Modo Empresa, Brain, Mente, tradutor de voz e terminal shell. O **Living Core** transforma
o celular em um núcleo visual animado: conversa por voz/texto e acompanha as tarefas reais executadas no PC.

OpenCode e Freebuff não são necessários para o funcionamento atual. O terminal abre um shell comum; o Laboratório e o
Esquadrão usam o LunderCode Core.

## 1.8.4 — escada com regra de código, permissão com o script e visão automática

- **Três tentativas por peça são uma regra de código**: `blender_executar` agora pede o campo `peca` e recusa a 4ª tentativa para a mesma peça, mandando buscar peça pronta com `roblox_buscar_assets`.
- **Você vê o script antes de aprovar**: o pedido de permissão do `blender_executar` mostra o código (até 1.500 caracteres), não só um resumo.
- Testes: 160 passam. A interface de teste carrega sem erro de JavaScript, e os campos novos dos Ajustes estão presentes.

## 1.8.3 — Tripo desligada por padrão

- As ferramentas da Tripo (`tripo_gerar`, `tripo_rig`, `tripo_animar`) saem do catálogo do agente, a menos que você marque **"Usar a Tripo"** nos Ajustes (Agente de jogos). Assim o agente não tenta usar uma ferramenta paga e que você não pretende usar.
- O fluxo de modelagem fica só com o Blender e, se preciso, com peças prontas do Roblox Studio.
- Não confirmei nesta versão as regras exatas de exportação do plano grátis da Tripo. A LunderCode não depende mais dela.

## 1.8.2 — escada de modelagem: Blender primeiro, pronto do Roblox quando não ficar bom

- Os objetivos de jogo Roblox, modelo 3D e personagem animado agora seguem a **escada**: (1) modelar com `blender_executar`; (2) conferir com `blender_inspecionar` e `blender_renderizar` (até 3 tentativas por peça); (3) se não ficar bom, buscar peça pronta com `roblox_buscar_assets` e inserir com `roblox_luau_inserir_asset`, mudando o resultado e anotando o autor em CREDITOS.md.
- A Tripo saiu do caminho principal dos prompts. As ferramentas dela continuam existindo, mas não são mais o primeiro passo.
- **Limite**: a escada é uma instrução para o modelo de IA. A LunderCode não conta tentativas sozinha; se o modelo ignorar a instrução, ele pode não passar para a busca no Roblox.
- **Limite confirmado**: a API pública do Roblox (Open Cloud) aceita upload de animação só em `.rbxm` / `.rbxmx`, não em FBX. Modelos aceitam FBX, então o `roblox_enviar_modelo` funciona para malhas. Animações continuam pelo Animation Editor (plugin do Studio), que converte o FBX.
- *Não testado com Blender e Studio reais.* Os testes conferem os prompts e o catálogo de ferramentas.

## 1.8.1 — modelagem 3D no Blender por código (executar, medir, renderizar)

- **Blender sem Tripo**: o agente ganhou três ferramentas (só com "Permitir rodar programas" ligado; precisa do Blender instalado):
  - `blender_executar`: escreve um script Python (bpy) que modela, cria malhas, materiais, armaduras e animações. Roda em segundo plano, com a cena vazia. Salva dentro de `LUNDERCODE_PASTA` (a pasta do projeto) e devolve dados com `lundercode_resultado({...})`. **Pede sua permissão a cada execução**, porque é código rodando no seu PC.
  - `blender_inspecionar`: mede o modelo (triângulos, tamanho, ossos, animações), para o agente conferir o próprio trabalho.
  - `blender_renderizar`: gera uma prévia PNG. Se você tiver um modelo com visão nos Ajustes, a LunderCode descreve a imagem e pode corrigir o modelo.
- Limite de 60 mil caracteres por script.
- **Não testado com Blender real.** Os testes usam um executável falso, que confere o encaminhamento (comando, script, arquivos e resultados), não a modelagem em si. Rode `blender_inspecionar` num modelo simples antes de confiar.
- Qualidade: o resultado depende do modelo de IA e de você revisar as prévias. Estilo low-poly e poucas malhas são o que dá mais certo.

## 1.7.1 — FreeLLMAPI instalado pela LunderCode, erros do Blender, menos CPU

- **FreeLLMAPI sozinha**: "LunderCode, instala o FreeLLMAPI" abre um terminal que baixa o código do GitHub, roda `npm install` e `npm run dev` (API em `http://localhost:3001/v1`). "LunderCode, liga o FreeLLMAPI" só liga o que já está instalado. O agente também tem a ferramenta `freellmapi_instalar` (pede sua permissão e exige "Permitir rodar programas"). A pasta fica em `%APPDATA%\LunderCode\FreeLLMAPI`.
  - **Você ainda precisa fazer 2 coisas** (só você tem as chaves): abrir `http://localhost:3001`, adicionar as chaves dos provedores na página **Keys** e copiar a **chave unificada** para **Ajustes → FreeLLMAPI**, depois clicar em **Testar**.
  - O instalador exige Git e Node.js 20+; se faltar, o comando tenta instalar pelo winget. Se o Node acabou de ser instalado, feche e abra a LunderCode (ou peça de novo).
  - *Não testado no Windows.* O FreeLLMAPI é código de terceiros: o `npm install` roda scripts de pacotes npm. Os avisos do VirusTotal não cobrem código-fonte do GitHub.
- **Blender (aviso "não respondeu a tempo (initialize)")**: o servidor MCP do Blender é opcional. Na 1ª vez o `uvx` baixa o pacote, e 30 s não bastavam: agora são 150 s. Quando falha, o processo é encerrado (antes ficava preso e a próxima tentativa falhava de novo) e o aviso diz o que fazer. Para o agente usar o Blender sem o MCP, existe a ferramenta `blender_otimizar`, que roda o Blender sozinho em segundo plano.
- **Menos CPU**:
  - As estrelas do fundo passam de 60 para 30 quadros por segundo (15 no modo leve) e param com a janela minimizada ou escondida.
  - O "olhar" da Mochi passa de 60 para ~20 quadros por segundo.
  - Limitar os núcleos e a prioridade não muda a qualidade da resposta, mas a resposta pode demorar um pouco mais com menos núcleos.

## 1.7.0 — app de verdade, VirusTotal em tudo e PC virtual no celular

- **Só app**: a LunderCode nunca mais cai sozinha numa aba de navegador. Sem a janela nativa (WebView2) ela usa o Edge/Chrome em modo aplicativo (sem abas nem barra) e, se nem isso existir, avisa o que instalar. Para um programa de verdade com ícone e atalho, rode **criar-app.bat** (gera `dist\LunderCode\LunderCode.exe` e o atalho na área de trabalho). *Não testado no Windows.* O Windows pode avisar "app desconhecido" porque o programa não tem assinatura digital paga.
- **VirusTotal em tudo**: antes de usar qualquer mod (.jar), modpack, zip baixado ou instalador do winget, a LunderCode confere o SHA-256 no VirusTotal. 3+ detecções = bloqueia e apaga; 1–2 detecções, suspeito ou arquivo nunca analisado = pergunta (no modo ausente, nega). Código-fonte do GitHub não tem veredito e é só avisado. Chave grátis em Ajustes → VirusTotal; sem chave (e com a opção ligada) downloads e instalações ficam bloqueados. Só o hash é enviado; o arquivo só é enviado se você marcar (e fica público lá). Plano grátis = 4 consultas/min, então modpacks grandes demoram. Não cobre: imagens/construções (.schem, .nbt, .json, .png), modelos de IA, pacotes pip/npm.
- **PC virtual no celular** (`pc_virtual/` + `.devcontainer/`): área de trabalho Linux via noVNC com a LunderCode dentro, para abrir no navegador do celular pelo GitHub Codespaces. Veja `pc_virtual/LEIA-ME-CELULAR.md`. *Montado, mas não consegui subir o noVNC aqui; o teste é seu.*

## 1.6.0 — CurseForge, construções, mods âncora, modo ausente e revisão de segurança

**Novidades**
- **CurseForge** (mods e modpacks, com chave grátis) além do Modrinth; exporta `.mrpack`. Mods que o autor não libera pela API não são baixados: ela lista o link para você baixar à mão.
- **Teste de verdade do mod**: `gradlew runClient` + leitura do log/crash; **checkpoints no git**; conversa salva (retoma depois); detector de repetição; aviso do Windows; teto de créditos da Tripo; PDF anexado.
- **Construções**: lê `.schem`/`.nbt`, troca blocos (salva cópia, original intacto), vira datapack (`/place template`) e, com o **servidor local de teste + RCON** (só 127.0.0.1; exige que você marque o EULA nos Ajustes), coloca/ajusta a construção ao vivo. Baixa construções só de sites permitidos; sites com login você baixa e solta na pasta do projeto.
- **Mods âncora**: lista de referências na página do agente. Ela confere a licença, baixa o código aberto (GitHub) ou radiografa o `.jar`, escreve ANCORAS-ESTUDO.md e faz a SUA versão (não copia código GPL/reservado).
- **Modo ausente**: continua em várias sessões sozinha (limites de sessões e horas nos Ajustes), mantém o PC acordado, nega o que exigiria sua aprovação e não usa controle de tela (a menos que você permita).

**Segurança (revisão completa)**
- Página: CSP restritiva, token fora de script inline, checagem de Sec-Fetch-Site, nosniff, sem referrer; scripts inline movidos para arquivos.
- Comando do agente: sem `python -c`, `node -e`, `git -c`, `pip -i`, `npx`, `blender`, sem caminhos de programa; ambiente sem variáveis com KEY/TOKEN/SECRET; subcomandos de git/pip limitados.
- Zip: limite de 2 GB/50 mil arquivos; NBT: limite de descompressão (256 MB); downloads só de sites permitidos, redirecionamento só para sites permitidos.
- Config com permissão 0600 (Linux/macOS); segredos mascarados na tela (inclui senha do RCON).
- Bibliotecas do HUD (xterm, marked, DOMPurify, highlight.js, anime.js): o hash SHA-256 é guardado em `web/vendor/HASHES.json` na 1ª vez e arquivo alterado depois não é servido. **Limite**: é "confiança na primeira vez"; não consegui empacotar versões oficiais verificadas.
- Instalar programa fora da lista pergunta sempre (e é negado no modo ausente), salvo ids em "Programas extras" nos Ajustes.

**PC virtual** (`pc_virtual/rodar.py`): sobe a LunderCode numa pasta isolada, abre a interface num Chromium sem tela e confere que a página carrega, o menu aparece e não há erro de JavaScript nem de CSP. Prova que a interface sobe de ponta a ponta; **não** prova Windows, Minecraft, Roblox nem modelos reais.

**Riscos que continuam (leia)**
- Compilar/rodar um projeto executa o código dele. Com "Liberar tudo" ou modo ausente, um texto malicioso (página, mod, documento) pode induzir o modelo a escrever código ruim. Para rodadas sem você por perto, use uma **máquina virtual ou o Windows Sandbox**.
- Terminal e servidores MCP extras executam comandos (protegidos só pelo token). Malware já rodando no seu usuário consegue ler o token e a config.
- Chaves ficam em texto no config.json (protegido só pela permissão do arquivo).
- **Não testado** em Windows, Minecraft/Forge, Roblox, CurseForge, winget e Tripo reais; os testes usam peças falsas (115 testes).

## 1.5.1 — permissão uma vez só

- Na página do agente, a caixa **"Liberar tudo neste projeto"** (lembrada para a próxima vez) dá a permissão ao começar; depois a LunderCode não pergunta a cada passo. Sem marcar, continua perguntando como antes.
- Continuam valendo: os Ajustes de tela e de rodar programas (desligados até você marcar), a pasta do projeto como limite, a lista de sites permitidos e o botão Parar.

## 1.5.0 — pedidos grandes, pesquisa na internet e mod RPG

- **Pedido de qualquer tamanho**: cole o texto ou use "Anexar documento" (.txt/.md). Pedidos longos viram ESPECIFICACAO.md na pasta do projeto e a LunderCode lê por partes.
- **Novo tipo "Mod/modpack de RPG grande"**: segue seu documento mestre (Fantasy Realms RPG / Fantasy Core) em muitas sessões curtas: inspeção do ambiente → relatório → projeto Forge mínimo que compila → fatia vertical → sistemas, um por vez. Guarda PLANO.md, ANDAMENTO.md, DECISOES.md e TESTES.md (só resultados reais). Use "Continuar um projeto" a cada sessão.
- **Pesquisa**: `web_buscar` (DuckDuckGo), `modrinth_buscar/modrinth_info` (versão, licença, dependências, cliente/servidor), `baixar_mod` (.jar do Modrinth com conferência de hash, na pasta mods/ do projeto), `hf_buscar_modelos` (Hugging Face), `winget_buscar`.
- **Instalar qualquer app** do winget (`winget_id`) — tudo com a sua aprovação.
- Não testado em Windows/Minecraft/Forge reais. Compatibilidade de mods é checada no Modrinth, mas só o jogo mostra se funcionam juntos.
- PDF não é lido direto: salve como .txt ou .md.

## 1.4.1 — mods de Minecraft com animação

- Novo tipo de trabalho **Mod de Minecraft com animações**: usa GeckoLib (entidades/itens/armaduras), Player Animator ou sucessor (golpes e poses do jogador) e o MCEF para interface em HTML.
- **O anime.js não anima personagens do jogo** (é JavaScript). Dentro do Minecraft ele só roda na interface/HUD, via MCEF (Fabric/NeoForge, PC desktop). Animação de corpo é por GeckoLib/Player Animator.
- Para "estilo de um modpack" a LunderCode lê a página dele, vê quais mods de animação usa e faz um mod original. Não testado no Minecraft de verdade.

## 1.4.0 — agente de jogos mais forte

- **Instala sozinho o que falta** (Windows, via winget): JDK 17/21, Git, Python, Node, .NET 8, Blender, Gradle. Lista fechada; a LunderCode sempre pede permissão. Se o winget pedir administrador, instale à mão.
- **FreeLLMAPI**: Ajustes → FreeLLMAPI. Use o seu gateway local (http://localhost:3001) como cérebro do agente: "Quem responde ao agente" = FreeLLMAPI, cole a chave unificada e clique em Testar. O que o agente enviar passa pelos provedores gratuitos de lá.
- **anime.js 4**: baixado na primeira abertura (precisa de internet) e usado nas transições do HUD. O agente ganhou o tipo "Página/interface animada" e a ferramenta `animejs_copiar`. (Não roda dentro do Roblox; lá se usa TweenService.)
- **Rig e animação (Tripo v3)**: `tripo_rig` e `tripo_animar` (idle, walk, run, jump, slash, hurt...). Gastam créditos.
- **Mapas e peças prontas**: `roblox_buscar_assets` (só aparência segura, mostra o autor) e `roblox_luau_inserir_asset` (remove scripts de dentro). Anote autores em CREDITOS.md; mude o resultado para ter identidade própria.
- **Jogo grande**: novo tipo de trabalho que escreve PLANO.md/ANDAMENTO.md, faz um sistema por sessão e pode ser continuado ("Continuar um projeto"). Exige jogo original, com pelo menos 5 diferenças do jogo de referência.
- **Animation Editor**: receita para importar .fbx pelo plugin usando a tela; se falhar, ela deixa PASSO-MANUAL-ANIMACAO.md.
- Não testado em Windows/Roblox Studio/Tripo/winget reais: o primeiro uso pode precisar de ajuste.

## O que precisa
1. **Python 3.10+** (python.org, marque "Add python.exe to PATH").
3. **Chrome ou Edge** (a voz e o tradutor usam o reconhecimento do navegador).

## Como abrir
- **Windows:** dê dois cliques em `iniciar.bat` (na primeira vez ele prepara tudo e instala o `pywinpty` e o `pywebview`).
- **Linux/macOS:** `./iniciar.sh`
- Ou, já com o `.exe` gerado pelo GitHub (veja abaixo): dê dois cliques em `LunderCode.exe`.

A LunderCode abre numa **janela própria** (app, sem abas nem barra de endereço) e sem janela preta. Se a janela der problema,
use `iniciar-no-navegador.bat` (abre como antes, no navegador). Erros ficam em `%APPDATA%\LunderCode\lundercode.log`.

## O que tem
| Aba | Para quê |
|---|---|
| **Chat** | Conversa com o OpenCode. Escolha o modelo (ou deixe o padrão). Botão **+**, arrastar ou colar imagem para anexar arquivos de texto, código ou imagem. O painel **Seu computador** fica recolhido por padrão; abra pelo botão **COMPUTADOR** no topo. |
| **Terminal** | Terminais de verdade. **Novo terminal** abre um shell comum para comandos e ferramentas instaladas no seu ambiente. |
| **Tradutor** | Tradução de voz português ↔ inglês com Web Speech, OpenCode e edge-tts (com reserva na voz do navegador). |
| **Painel** | Estado do OpenCode, programas abertos, diagnóstico. |
| **Brain** | Memória persistente por projeto: busca por título/conteúdo/tag/fonte, categorias, grafo e lista acessível, origem, relações, histórico, fixação e exportação em JSON. |
| **Laboratório** | Agentes OpenCode com estado real, arquivos/diffs/checkpoints, testes do projeto, autorizações, preview do servidor local, logs, o **Esquadrão em terminais** (vários `opencode run` + integrador + verificação final) e a **entrega final em pasta ou zip**, com relatório e logs. |
| **Ajustes** | Endereços, OpenCode, voz e voz neural da nuvem (opcional, ex.: OmniRoute). Seções abrem e fecham para não virar um formulário gigante. |

## Brain: como usar

1. Abra **Brain** no menu. O projeto ativo aparece abaixo do título e vem da pasta de trabalho do Laboratório.
2. Clique em **Analisar projeto** para uma primeira varredura real (README, manifestos, arquivos, testes). Ou **Nova memória** para registrar algo manualmente.
3. Use a busca e os filtros; alterne entre **Grafo** e **Lista**. No grafo, Tab percorre os nós, Enter abre e as setas vão para o vizinho mais próximo.
4. No detalhe, **Fixar** prioriza a memória no contexto do chat; **Editar** muda texto, origem, tags, arquivos e relações; **Excluir** remove a memória (o histórico só existe enquanto ela existir).
5. **Exportar** baixa um JSON com todas as memórias do projeto. **Esquecer tudo** apaga memórias e histórico daquele projeto e pede `APAGAR` como confirmação.
6. O chat mostra chips com as memórias usadas na resposta. Sem memória relevante, nenhum contexto é injetado.

Arquivos: `lundercode/memoria.py` (SQLite e busca), rotas `/api/memoria*` em `lundercode/servidor.py`, interface em `web/brain.js`, `web/brain.css` e `#pag-brain` em `web/index.html`.


**Peça pelo chat ou por voz:**
- "abrir terminal" · "ir para o painel" · "usar modelo opencode/deepseek-v4.1-flash-free" · "nova conversa".
- **Ctrl+K** abre a paleta de comandos (inclui mostrar/esconder o painel do computador).
- Marque **Escuta contínua** e diga "LunderCode, ..." para chamar sem clicar.

## Segurança
O servidor só atende em `127.0.0.1`, exige um código aleatório gerado a cada abertura e confere o `Host` e a `Origin`,
para que nenhum site aberto no navegador consiga abrir terminais no seu computador. Mesmo assim, o terminal executa
comandos como você: não exponha a porta na rede.

**Laboratório:** comandos passam por uma lista permitida e nunca por shell concatenado; caminhos ficam presos à pasta de trabalho; há timeout, limite de saída e cancelamento; segredos são redigidos nos logs; restaurar checkpoint e cancelar agente pedem confirmação; o preview escuta apenas em `127.0.0.1`. Isso **não** é um sandbox de sistema operacional: o OpenCode roda com as permissões do seu usuário, então revise as autorizações.

## Laboratório (OpenCode): como configurar e usar

**Pré-requisitos (instalação manual, a LunderCode não instala nada sozinha):**
- Node.js 18+ e `npm i -g @opencode/cli` (OpenCode 2). O OpenCode 1 (`opencode-ai`) continua aceito pelo adaptador.
- Para provedores pagos: `opencode auth login`. Para os modelos gratuitos `opencode/*`, não precisa.
- Confira com `opencode --version`. Se quiser subir o servidor fora da LunderCode: `opencode serve --port 4096 --hostname 127.0.0.1`; no OpenCode 2, informe a senha mostrada em **Ajustes → Laboratório**.
- No Windows, o esquadrão usa o terminal PTY do `pywinpty`; `iniciar.bat` e o `.exe` já o instalam. Sem ele, o esquadrão recusa iniciar com uma mensagem clara.

**Na LunderCode:**
1. **Ajustes → Laboratório (OpenCode):** informe a URL (`http://127.0.0.1:4096`), a senha (OpenCode 2), o comando (vazio = usa o `opencode` do PATH), agente/modelo padrão, workspace, no máximo de agentes simultâneos, timeout por papel e os comandos de teste permitidos.
2. **Aba Laboratório → Iniciar OpenCode:** a LunderCode verifica `/api/info` (OpenCode 2) ou `/global/health` (OpenCode 1) e, se necessário, sobe `opencode serve` em `127.0.0.1`; ela não instala nem configura credenciais. No OpenCode 2, a senha do servidor gerenciado é gerada em memória, não gravada em disco.
3. Escreva a tarefa, escolha os papéis (Analista, Implementação, Interface/UX, Segurança/revisão, Testes/qualidade, Integração) e marque se papéis independentes podem rodar em paralelo. Cada papel recebe um escopo de arquivos; quando os escopos se cruzam, a execução é sequencial.
4. Acompanhe na lista de agentes: estado, arquivos tocados, ferramentas, tempo, erros e autorizações. Quando o OpenCode pedir permissão, ela aparece no painel e **só o usuário decide**; sem resposta, o agente para.
5. **Arquivos:** veja criados/modificados/apagados, abra o diff, crie checkpoint em zip e restaure com confirmação (a LunderCode cria um checkpoint de segurança antes). **Testes:** rode o comando do projeto e veja passou/falhou/pulado e o log real.
6. **Pré-visualização:** sobe o dev server ou um `python -m http.server` em `127.0.0.1` numa porta livre, mostra URL e logs, reinicia e encerra a árvore de processos. Projetos desktop/jogos não são embutidos; use **Abrir fora**.
7. **Cancelar tarefa** aborta as sessões no OpenCode. Não existe "pausar" no protocolo usado; por isso há cancelar e reiniciar.

**Esquadrão em terminais (na mesma aba):**
1. Escreva o objetivo no campo de tarefa e as tarefas do esquadrão, **uma por linha** (até 6).
2. Deixe o modelo vazio para usar o padrão do OpenCode ou informe, por exemplo, `opencode/deepseek-v4.1-flash-free`. O campo de verificação final pode ficar vazio (a LunderCode detecta) ou receber o comando real de build/teste.
3. Clique em **Abrir terminais do esquadrão**. Cada linha abre um terminal de verdade na aba **Terminal**, rodando `opencode run` com o prompt anexado. Você pode acompanhar ao vivo.
4. Quando todos terminam, o **Integrador** abre em outro terminal, recebe os resumos e revisa o workspace. Em seguida a LunderCode roda a verificação final e mostra o resultado real.
5. A pasta definida no Laboratório é a pasta de entrega real: com 1 tentativa os terminais escrevem nela; com mais tentativas, a tentativa vencedora é aplicada de volta. Depois de **concluído** ou **revisar**, clique em **Gerar pasta de entrega** (`.lundercode/entregas/`) ou **Gerar zip** (`.lundercode/pacotes/`). A LunderCode mostra caminho, contagem de arquivos, tamanho e, no zip, SHA-256; os dois formatos incluem `_entrega/RELATORIO.md`, `_entrega/RELATORIO.json` e logs sanitizados, e ignoram `.git`, `node_modules`, ambientes virtuais, `.lundercode`, `_entrega` antiga e arquivos comuns de credenciais.
6. **Abrir no OpenCode Desktop** abre o aplicativo na pasta do trabalho, se instalado. Ele serve para continuar a conversa visualmente; **não** é um compilador e não recebe automaticamente o resultado dos terminais.
7. **Parar esquadrão** fecha os terminais e marca o trabalho como cancelado. Nada é apagado do workspace.

**Limites:** o Laboratório não é um sandbox de sistema operacional. O OpenCode roda com as permissões do seu usuário; a política de comandos e caminhos reduz o risco, mas não substitui antivírus, firewall, VM ou Windows Sandbox. O preview escuta só em loopback e não deve ser exposto na rede. Os agentes do esquadrão podem editar arquivos; use um repositório/checkpoint antes de rodar em projeto importante.

## Gerar o .exe pelo GitHub
Mande a pasta para um repositório, abra **Actions → LunderCode (testes e .exe do Windows) → Run workflow**. Ele roda os testes
e entrega o `LunderCode.exe` em *Artifacts*. O Windows pode avisar sobre "editor desconhecido" porque o programa não é assinado.

## Testes
`python -m unittest discover -s tests -p "test_*.py"` → 248 testes, 12 pulados, 0 falhas (Windows, Python 3.12.7, 22/10/2026).
`node tests/teste_util.js` também roda sem rede. Os testes do Laboratório usam um servidor HTTP falso e um terminal falso; eles não abrem o OpenCode real. A execução real do esquadrão foi validada manualmente nesta máquina (dois terminais, integrador e verificação final) e o pacote final também foi gerado e aberto num teste real.

## Limites desta versão
- Testada no Windows 11 com Python 3.12.7; o terminal PTY (`pywinpty`) foi exercitado de verdade. Em Linux/macOS o PTY usa o módulo padrão.
- Sem xterm.js (primeira execução sem internet) o terminal funciona em modo simples, sem telas cheias.

- **OpenCode 2.1.3 instalado e testado nesta máquina:** o esquadrão real abriu dois terminais, criou `a.txt` e `b.txt`, o Integrador terminou com código 0 e a verificação final passou. O adaptador HTTP também foi exercitado contra o servidor 2.1.3. Isso não garante que todo modelo/provedor se comporte igual; modelos pagos exigem `opencode auth login`.
- **OpenCode Desktop:** instalado, mas é um cliente visual. Não há API documentada para enviar o resultado dos terminais e mandar compilar; a compilação/verificação é feita pela LunderCode com o comando real do projeto.
- **Preview:** só servidores web locais (dev server ou `python -m http.server`) podem ser embutidos. Aplicativos desktop e jogos abrem fora da janela; não há captura de janela nativa.
- **Isolamento:** o Laboratório aplica política de comandos, caminhos e autorizações, mas não substitui antivírus, firewall, máquina virtual ou Windows Sandbox.

## Interface nova
- **Tema:** vidro com aurora, 4 cores (botão **Tema** no menu), sugestões no chat e menu com ícones (`web/tema.css`, `web/ui-extra.js`).
- **Testar só a interface:** abra `lundercode-interface-teste.html` (servidor de mentira, não precisa de Python nem do OpenCode). Para gerar de novo: `python construir_teste.py`.

## Interface HUD (paleta "galáxia")
- A aba **Conversa** virou um HUD: orbe em anel no centro, painéis de vidro nas laterais (status, sistema com CPU/RAM/disco/bateria ao vivo, atalhos, modelos, registro), microfone embaixo e legendas da fala.
- Quando a LunderCode programa ou responde algo longo, abre um **painel flutuante com o texto** (código com Copiar / Salvar na pasta / Baixar). Botão **TEXTO** reabre; **CONVERSA** abre o histórico; **GERENCIAR HUD** liga/desliga painéis e escolhe quando o painel de texto abre.
- Cores: preto-azulado, azul elétrico e branco-gelo (`web/hud.css`, bloco "GALÁXIA"). Fundo com estrelas animadas (`web/hud.js`).
- Números reais do PC vêm de `/api/sistema` (usa `psutil`, se instalado: `pip install psutil`).

## Barra lateral

- Barra lateral nova: logo em órbita, ícone + nome, item ativo com brilho, e botão de tema.
- **Barra lateral v2:** indicador azul que desliza entre as abas, divisória, atalho Ctrl K e dicas ao passar o mouse.
- **Ícones:** agora são do conjunto Lucide (ISC), em `web/icones.js`. Para usar um novo: `<span data-ic="nome-do-icone"></span>` (adicione o desenho em `icones.js`).
- **Acabamento:** mira rotativa atrás do orbe, cantos de mira nas quinas da tela, ícones nos painéis, nos atalhos e na barra lateral.
- **Abas internas** (Painel, Ajustes) no mesmo estilo do HUD: títulos com ícone e linha luminosa, cartões de vidro com cantos de mira, entrada suave ao trocar de aba e barra de rolagem azul.
- **Buraco negro:** animação em canvas atrás do anel (disco de acreção, arco de luz, anel de fótons, pedras e poeira). Ela acelera quando a LunderCode pensa e pulsa quando fala. Para desligar (PC mais fraco): **Gerenciar HUD → Buraco negro atrás do anel** (`web/buraco.js`).

## Melhorias recentes
- **Anel girando de lado:** `web/orb-ring.html` agora é um disco de galáxia inclinado (cometas de luz + poeira estelar com rotação diferencial). `simulacao-anel.html` mostra só o anel, com botões de estado e controle de inclinação.
- **Gráfico da CPU** já aparece cheio e marca o valor atual com um ponto.
- **Paleta de comandos (Ctrl+K):** navega pelas abas, abre um terminal comum, mostra/esconde o painel do computador, cria uma conversa nova e ainda aceita uma pergunta livre.
- **Voz:** clique no chip **VOZ** para ligar/desligar e ouvir uma frase de teste.
- **Modo leve** (Gerenciar HUD → Modo leve): menos partículas e metade dos quadros nas animações. No automático liga sozinho na bateria ou em PC com 4 núcleos ou menos.

## Versão 1.1.0
- **Várias conversas:** botão **Histórico** na gaveta CONVERSA. Lista com busca (título e texto, sem ligar para acento), título automático, abrir e apagar. "Nova conversa" guarda a atual em vez de apagar. Ficam no navegador (até 40).
- **Anel com voz real:** quando você fala, o anel e o buraco negro reagem ao volume do microfone; quando a LunderCode fala com voz da nuvem, ao áudio de verdade; com a voz do navegador, a cada palavra. Sem dados recentes, voltam ao ritmo simulado.
- **Temas:** botão redondo no menu → 7 cores (Galáxia, Ciano, Esmeralda, Âmbar, Rubi, Rosa, Violeta). Só o azul muda; verde de "ok" e vermelho de erro continuam iguais.
- **Iniciar com o computador (Ajustes):** no Windows grava só uma linha na chave `Run` do seu usuário (sem administrador); no Linux cria `~/.config/autostart/lundercode.desktop`. Inicia sem abrir a página e fica na **bandeja** (precisa de `pystray` e `Pillow`; o .exe já os traz). Se a LunderCode já estiver aberta, abrir de novo só mostra a página dela.
- **Aviso de versão nova:** em Ajustes, informe `usuario/repositorio` do GitHub. A LunderCode consulta a última *release* a cada 6 h (só avisa, nunca instala). O workflow publica o `LunderCode.exe` numa release quando você envia uma tag (`git tag v1.2.0 && git push --tags`).
- **Telas:** testado em 1920×1080, 1366×768, 1280×720 e 1024×768 (sem rolagem horizontal).

## Versão 1.2.0 — app próprio, anel parado e conexão estável
- **App próprio:** `lundercode_app.py` abre uma janela nativa (pywebview + WebView2 do Windows). Sem o pywebview ele tenta o Edge/Chrome em modo
  aplicativo (`--app`, perfil separado, também sem abas) e só em último caso o navegador. Fechar a janela encerra a LunderCode (na bandeja, só esconde).
  `--navegador` força o navegador; `--sem-janela` roda só o servidor. Ícone em `assets/lundercode.ico` (gerado por `assets/gerar_icone.py`).
- **Anel e buraco negro parados:** `web/buraco.js` e `web/orb-ring.html` desenham a imagem uma vez e não têm mais loop de animação
  (nada de CPU/GPU parado). As miras giratórias do HUD também pararam (`hud.css`, último bloco). Para voltar a animar o anel: `ESTATICO = false` em `orb-ring.html`.
- **"Failed to fetch" ao minimizar:** (1) o servidor agora lê o pedido inteiro antes de responder qualquer erro (no Windows, não ler derrubava a conexão
  e o navegador só mostrava "Failed to fetch"); (2) `web/rede.js` refaz sozinho os pedidos que falharem por perda de conexão e recarrega a página se a
  LunderCode tiver sido reiniciada (código de acesso novo); (3) o programa desliga o modo "selecionar" da janela preta do Windows, que congelava a LunderCode ao clicar nela.
- **.exe:** agora é `--noconsole` (sem janela preta) e não leva mais o `LunderCodeHook.exe`; a ponte da Mochi com o Claude Code foi removida.
- **Voz natural (menos robótica):** a LunderCode agora fala com as vozes neurais da Microsoft (pacote `edge-tts`, sem chave nem servidor), em trechos maiores e sem os cortes frase a frase da voz do Windows.
  Escolha a voz em **Ajustes → Voz → Voz natural** (Antonio, Francisca, Thalita, Ryan/Thomas em inglês britânico). Precisa de internet na hora de falar; sem internet ou sem o pacote, cai na voz do navegador.
  O `iniciar.bat` instala o `edge-tts` sozinho (está no `requirements.txt`).

## Versão 1.3.1 — só voz feminina natural e modelos para criar jogos
- **ElevenLabs removida** (módulo, chave, rotas e campos dos Ajustes). Sua chave antiga deixa de ser lida e some do `config.json` no próximo salvamento.
- **Voz:** só vozes femininas da Microsoft (pacote `edge-tts`): **Francisca** (padrão, clara e calma) e **Thalita** (jovem). Qualquer outra voz salva antes (masculina, inglês) vira a Francisca.
  A fala vem em trechos maiores e a LunderCode já pede os dois próximos trechos enquanto toca o atual, para não ter pausas robóticas entre eles. Precisa de internet; sem ela cai na voz do navegador.


## LunderCode One (Android / Termux + PWA)

A versão One usa a base 1.18.1, preserva os módulos principais e adapta a interface para Android. Ela roda localmente pelo Termux e pode ser instalada na tela inicial do navegador como PWA. Não é um APK nativo.

- Conversa geral com Gemini, com até três chaves em rotação/fallback.
- Modo Programador separado, usando OpenCode + OpenRouter. Flint (free) é o modelo de código padrão.
- O agente pede autorização antes de comandos shell, edição de arquivos, acesso a pastas externas e uso de ferramentas web que exigem permissão.
- Personalidade e memória pessoal adaptadas do sistema do usuário, com filtro para não guardar credenciais/contatos.
- Motor bíblico opcional com versões locais JSON/CSV; traduções completas não são redistribuídas no pacote.
- Instalação e detalhes: `termux/LEIA-ME.md`.

**Limites Android:** recursos exclusivos do Windows (bandeja, automação do mouse do Windows e executáveis `.exe`) não passam a funcionar no celular. O OpenCode Android é uma compilação comunitária e precisa ser validado no aparelho.
