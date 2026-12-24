"""Configurações da LunderCode, guardadas em um arquivo JSON na pasta do usuário."""

import json
import os
import threading
from pathlib import Path


def pasta_dados() -> Path:
    base = os.environ.get("APPDATA") if os.name == "nt" else None
    p = Path(base) / "LunderCode" if base else Path.home() / ".lundercode"
    p.mkdir(parents=True, exist_ok=True)
    return p


PADRAO = {
    "nome": "LunderCode One",
    "lunder_one_migrada": False,
    "motor": "gemini",                 # conversa geral pelo Gemini; programação usa LunderCode Core + 9Router
    "modelo": "gemini-3.8-flash",   # modelo padrão da conversa geral
    "pasta_trabalho": str(Path.home()),
    "temperatura": 0.7,
    "voz_ligada": True,
    "voz_nome": "",
    "voz_velocidade": 1.0,
    "voz_natural": True,               # voz neural da Microsoft embutida (precisa de internet; sem ela cai na voz do navegador)
    "voz_natural_voz": "pt-BR-FranciscaNeural",
    "tts_url": "",
    "tts_chave": "",
    "tts_modelo": "",
    "tts_voz": "",
    # ---- ElevenLabs: voz clonada para a reprodução das respostas ----
    "voz_clone_chave": "",             # chave da ElevenLabs; fica mascarada no navegador
    "voz_clone_modelo": "eleven_flash_v2_5",   # flash = menor latência; multilingual_v2 = mais qualidade
    "voz_clone_id": "",                # id da voz criada por clonagem
    "voz_clone_nome": "",              # nome amigável da voz
    "voz_clone_consentimento": "",     # data/hora do consentimento explícito
    "repositorio_github": "",          # "usuario/repositorio": de onde vem o aviso de versão nova (vazio = não avisa)
    "avisar_atualizacao": True,
    # ---- Gemini (tradução, imagens e fallback de conversa) ----
    "gemini_chave": "",                # chave principal do Google AI Studio
    "gemini_chave_2": "",              # reserva 2 (rotação/fallback)
    "gemini_chave_3": "",              # reserva 3 (rotação/fallback)
    "gemini_modelo": "gemini-3.8-flash",   # modelo de conversa geral/visão
    "gemini_modelo_imagem": "gemini-3.1-flash-lite-image",   # gerar imagem: sem plano grátis (precisa de faturamento no Google)
    "openrouter_chave": "",           # chave OpenRouter para o modo Programador
    "programador_modelo": "",          # vazio = usa o combo configurado no 9Router
    "auto_por_complexidade": False,    # «Automático»: pedidos simples usam o modelo rápido do Gemini
    "chat_modelo": "",                 # modelo escolhido no menu do chat (vazio = automático); independe do padrão e do Programador
    # ---- LunderCode Core: agente de programação nativo, sem OpenCode ----
    "core_ativo": True,
    "core_max_passos": 30,
    "core_timeout": 90,
    "core_model_timeout": 120,
    "core_total_timeout": 1800,
    "core_max_sessoes": 4,
    "core_auto_arquivos": True,        # chat comum: pedido de arquivo («faça um HTML…») sobe sozinho para o Core, que grava o arquivo
    # ---- VirusTotal: conferência de downloads/instalações ----
    "virustotal_chave": "",             # chave grátis do VirusTotal (virustotal.com)
    "virustotal_exigir": True,          # confere TUDO que baixa/instala no VirusTotal antes de usar
    "virustotal_enviar": False,         # arquivo nunca visto: enviar ao VirusTotal (fica PÚBLICO lá)
    "virustotal_intervalo_s": 16,       # segundos entre consultas (plano grátis: 4 por minuto)
    # ---- Brain: memória persistente por projeto ----
    "memoria_arquivo": "",              # vazio = memoria.db na pasta de dados
    # ---- Agente local de jogos/modelagem (Blender, mods e ferramentas) ----
    "pasta_projetos": str(Path.home() / "LunderCodeProjetos"),
    "tripo_usar": False,               # Tripo (3D na nuvem, paga) desligada: o agente modela no Blender
    "tripo_chave": "",
    "tripo_url": "https://api.tripo3d.ai/v2/openapi",
    "tripo_url_v3": "https://openapi.tripo3d.com/v3",
    "tripo_modelo_v3": "v3.1-20260211",
    "tripo_limite_creditos": 150,      # teto estimado por trabalho (0 = sem limite)
    "blender_caminho": "",             # vazio = procura sozinha
    "aprendizado_arquivo": "",         # vazio = aprendizado.db na pasta de dados
    "agente_motor": "ollama",          # "ollama" (modelos locais) ou "freellmapi" (gateway local)
    "freellm_url": "http://127.0.0.1:3001/v1",  # legado: só o agente antigo usa um gateway já instalado
    "freellm_chave": "",
    "agente_modelo_freellm": "auto",   # "auto" = o FreeLLMAPI escolhe o melhor modelo livre
    "agente_modelo": "",               # vazio = escolhe um modelo instalado que saiba usar ferramentas
    "agente_modelo_visao": "",         # opcional: modelo que enxerga imagens (para olhar a tela)
    "agente_tela": False,              # permissão para ver e controlar a tela
    "agente_comandos": False,          # permissão para rodar programas dentro da pasta do projeto
    "pastas_jogos": "",                # uma pasta por linha: jogos que a LunderCode pode ler/modificar
    "agente_max_passos": 80,
    "agente_blender_mcp": False,       # usa o MCP do Blender (precisa do uv e do addon ligado)
    "mcp_extra": "{}",                 # outros servidores MCP em JSON
    "ausente_max_sessoes": 12,         # modo ausente: máximo de sessões encadeadas
    "ausente_horas": 10,               # modo ausente: máximo de horas
    "ausente_permite_tela": False,     # modo ausente: permitir controle de tela
    "winget_permitidos": "",           # ids do winget extras permitidos, um por linha
    # ---- Compatibilidade legada: configurações antigas do OpenCode (não usadas pelo Core) ----
    # Chaves legadas preservadas para testes/configs antigas; o app atual não usa esse cliente.
    "opencode_url": "http://127.0.0.1:4096",
    "opencode_comando": "",            # legado: não é lido pelo LunderCode Core
    "opencode_senha": "",              # legado: não é usado como chave do 9Router
    "opencode_config_global_arquivo": "",   # legado: o Core não altera configs globais de outros agentes
    "opencode_agente": "",             # legado: não é lido pelo LunderCode Core
    "opencode_modelo": "",             # legado; migra apenas se apontar para 9Router/OpenRouter
    "lab_pasta": "",                   # workspace autorizado; vazio = pasta_trabalho
    "lab_max_agentes": 3,              # sessões simultâneas no máximo
    "lab_tentativas": 3,               # tentativas isoladas por tarefa no esquadrão (1 a 3)
    "lab_timeout_s": 900,              # tempo máximo de cada papel antes de abortar
    "lab_comando_testes": "",          # vazio = detecta sozinho (python -m unittest, pytest, npm test...)
    "lab_comandos_permitidos": "",     # programas extras liberados, um por linha (além da lista padrão)
    "lab_checkpoints": 12,             # quantos checkpoints manter no disco
    "preview_comando": "",             # vazio = detecta (npm run dev / http.server)
    "preview_porta": 0,                # 0 = porta livre escolhida na hora
    "preview_atualizar_s": 2,          # período do vigia de arquivos que avisa a pré-visualização
    "preview_espera_s": 30,            # quanto esperar o servidor de pré-visualização responder de verdade
    # ---- Qualidade do Laboratório (1.17): juiz de ambiente, roteamento, contexto, worktrees ----
    "juiz_ambiente": True,             # testes/lint/tipos decidem se a tarefa terminou (não a palavra do agente)
    "juiz_build": False,               # inclui `npm run build` na verificação (mais lento)
    "lab_max_correcoes": 2,            # rodadas de correção automática quando o ambiente reprova
    "revisor_independente": True,      # sem testes que decidam, outro modelo revisa com critérios escritos
    "revisor_modelo": "",              # modelo do revisor (precisa ser diferente do executor)
    "modelo_barato": "",               # roteamento: triagem e edição simples (vazio = sem roteamento)
    "modelo_medio": "",                # roteamento: features e testes
    "modelo_forte": "",                # roteamento: bug difícil, arquitetura, segurança
    "roteamento_minimo_amostras": 5,   # execuções medidas antes de o dado substituir a política padrão
    "roteamento_taxa_minima": 0.75,    # taxa de acerto exigida do modelo mais barato escolhido pelos dados
    "contexto_automatico": True,       # mapa do repositório + trechos relevantes no prompt
    "contexto_orcamento": 7000,        # teto de caracteres desse contexto
    "embeddings_modelo": "",           # vazio = busca só lexical (BM25); com modelo, híbrido via 9Router/OpenAI-compatível
    "aprovacao_inteligente": False,    # LunderCode One pede aprovação humana para cada permissão de ferramenta do agente
    "paralelo_worktrees": True,        # agentes em paralelo usam git worktrees e integram por teste (só repo git limpo)
    "memoria_resumo_tarefas": True,    # grava no Brain um resumo (com fonte e validade) de cada tarefa concluída
    # ---- Modo Empresa: hierarquia de agentes sobre o Laboratório/Esquadrão ----
    "empresa_ativa": True,             # liga/desliga o Modo Empresa (a aba some da interface)
    "empresa_modo_selecao": "automatico",   # automatico | executivos_fixos | manual
    "empresa_aprovacao_humana": False, # True = a entrega final espera o seu OK, não só o CEO
    "empresa_max_correcoes": 3,        # ciclos qualidade→correção por tarefa antes de bloquear
    "empresa_max_tarefas": 6,          # tarefas por projeto (o plano de operações respeita)
    "empresa_max_substituicoes": 2,    # trocas de modelo por tarefa após falhas
    "empresa_executivos": "9router/arsenal",  # modelo preferido dos cargos executivos no modo executivos_fixos
    "empresa_ceo_modelo": "",          # modelo fixo do CEO (ex.: 9router/<deepseek>); vazio = o RH decide
    "empresa_ceo_revisao": True,       # antes da entrega o CEO revisa e pede melhorias reais
    "empresa_ceo_max_melhorias": 2,    # ciclos máximos de melhoria do CEO (cada um executa tarefas de verdade)
    "empresa_avaliacao_max_modelos": 6,   # quantos modelos o RH avalia por vez (consome o combo)
    # ---- Holográfico ----
    "holo_global": True,               # cursor da mão em qualquer aba da LunderCode
    "holo_sistema": False,             # a mão também move o mouse do Windows (exige agente_tela)
    # área da câmera calibrada para a mão da pessoa ("Calibrar" no celular); 0.12/0.88 = margem fixa antiga
    "holo_calib_x0": 0.12,
    "holo_calib_x1": 0.88,
    "holo_calib_y0": 0.12,
    "holo_calib_y1": 0.88,
    # ---- 9Router: o combo que as funções da empresa usam ----
    "router9_url": "http://127.0.0.1:20128/v1",   # API compatível com OpenAI do 9Router
    "router9_chave": "",               # chave de API do 9Router (fica mascarada)
    "router9_combo": "arsenal",        # nome do combo no 9Router
    "router9_modelos": "",             # modelos individuais do 9Router além do combo (um por linha)
    "personalidade_ativa": True,       # persona + humor + lembranças por pessoa (SQLite) em toda conversa do chat
    "personalidade_tracos": "",        # vazio = padrão (curiosa, observadora, espirituosa e determinada)
    "personalidade_tom": "",           # vazio = padrão (natural, informal e confiante)
    "router9_padrao_chat": True,       # o chat usa o combo do 9Router como IA padrão (se você não escolheu outro modelo)
    "router9_ativo": "sim",            # LunderCode One Android inicia o 9Router automaticamente; sim | nao
    # ---- Mente: aprendizado autônomo, curiosidade, rede de neurônios, vídeos e autoaperfeiçoamento ----
    "neuronios_arquivo": "",           # vazio = neuronios.db na pasta de dados
    "curiosidade_arquivo": "",         # vazio = curiosidade.db na pasta de dados
    "estudos_arquivo": "",             # vazio = estudos.db na pasta de dados
    "aperfeicoamento_arquivo": "",     # vazio = aperfeicoamento.db na pasta de dados
    "videos_arquivo": "",              # vazio = videos.db na pasta de dados
    "videos_pasta": "",                # vazio = <pasta de dados>/videos
    "mente_curiosidade_ativa": True,   # a IA pode propor estudos sozinha, dentro dos limites
    "mente_curiosidade_max_dia": 8,    # estudos autônomos por dia (0 = sem limite; teto de segurança 100)
    "mente_estudo_sandbox": False,     # autoriza executar experimentos em pasta temporária (sem isolar rede)
    "mente_estudo_limite_chamadas": 12,   # chamadas ao modelo por estudo
    "mente_estudo_timeout_s": 300,     # tempo máximo de cada chamada do estudo
    "mente_video_max_mb": 300,         # tamanho máximo de vídeo enviado
    "mente_video_quadros": 6,          # quantos quadros extrair
    "mente_video_intervalo_s": 60,     # intervalo entre quadros
    "mente_video_whisper_modelo": "base",   # tiny | base | small | medium (quando o Whisper está instalado)
    "ffmpeg_caminho": "",              # vazio = procura no PATH
    "ffprobe_caminho": "",             # vazio = procura no PATH
    "treino_permitido": False,         # treino real só com autorização explícita
    "treino_comando": "",              # comando com {modelo}, {dataset} e {saida}; sem ele, o app não treina
    "treino_pasta": "",                # onde guardar as versões treinadas (vazio = pasta de dados/treinos)
    "treino_timeout_s": 3600,          # tempo máximo do comando de treino
    "treino_licenca": "",              # licença declarada do modelo/dataset (não é presumida)
}

SEGREDOS = {"gemini_chave", "gemini_chave_2", "gemini_chave_3", "openrouter_chave", "tts_chave", "tripo_chave", "freellm_chave", "virustotal_chave",
            "opencode_senha", "voz_clone_chave", "router9_chave"}

# Configurações internas do agente local antigo: continuam válidas para os testes e para quem
# já as tinha salvas, mas não são expostas na interface (o motor do chat agora é o LunderCode Core).
_INTERNAS = {
    "pasta_projetos", "tripo_usar", "tripo_chave", "tripo_url", "tripo_url_v3", "tripo_modelo_v3",
    "tripo_limite_creditos", "blender_caminho", "aprendizado_arquivo", "agente_motor",
    "freellm_url", "freellm_chave", "agente_modelo_freellm", "agente_modelo",
    "agente_modelo_visao", "agente_tela", "agente_comandos", "pastas_jogos",
    "agente_max_passos", "agente_blender_mcp", "mcp_extra", "ausente_max_sessoes",
    "ausente_horas", "ausente_permite_tela", "winget_permitidos", "lunder_one_migrada",
}


class Config:
    def __init__(self, arquivo: Path | None = None):
        self._trava = threading.Lock()
        self.arquivo = arquivo or (pasta_dados() / "config.json")
        self._d = dict(PADRAO)
        self._carregar()

    def _carregar(self) -> None:
        try:
            salvo = json.loads(self.arquivo.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            salvo = None
        if isinstance(salvo, dict):
            # Chaves que esta versão não conhece continuam guardadas: abrir uma versão antiga e voltar
            # não pode apagar a configuração da pessoa (foi o que aconteceu no downgrade para 1.16.2).
            self._d = {**PADRAO, **salvo}
        # Migração única para a experiência LunderCode One: conversa Gemini, programação Core + 9Router
        # e autorização humana explícita para cada permissão de ferramenta.
        if not self._d.get("lunder_one_migrada"):
            self._d["nome"] = "LunderCode One"
            self._d["motor"] = "gemini"
            self._d["aprovacao_inteligente"] = False
            self._d["personalidade_ativa"] = True
            self._d["router9_ativo"] = "sim"
            self._d["programador_modelo"] = self._d.get("programador_modelo") or ""
            self._d["lunder_one_migrada"] = True
            self._salvar()
        if os.environ.get("PREFIX", "").startswith("/data/data/com.termux/files/usr"):
            if self._d.get("pasta_trabalho") == str(Path.home()):
                self._d["pasta_trabalho"] = str(Path.home() / "LunderCode-Projetos")
                Path(self._d["pasta_trabalho"]).mkdir(parents=True, exist_ok=True)
                self._salvar()
            alterou = False
            if self._d.get("router9_ativo") == "auto":
                self._d["router9_ativo"] = "sim"
                alterou = True
            if self._d.get("programador_modelo") == "openrouter/recursive/flint-v1.0:free":
                self._d["programador_modelo"] = ""
                alterou = True
            if alterou:
                self._salvar()
        if self._d.get("motor") == "opencode":
            self._d["motor"] = "core"
            self._salvar()
        elif self._d.get("motor") not in ("core", "gemini"):
            self._d["motor"] = "gemini"
        legado = str(self._d.get("opencode_modelo", "") or "").strip()
        if not str(self._d.get("programador_modelo", "") or "").strip() and legado.startswith(("9router/", "openrouter/")):
            self._d["programador_modelo"] = legado
            self._salvar()

    def _salvar(self) -> None:
        try:
            self.arquivo.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.arquivo.with_suffix(".tmp")
            tmp.write_text(json.dumps(self._d, ensure_ascii=False, indent=2), encoding="utf-8")
            try:
                os.chmod(tmp, 0o600)          # guarda chaves: só o dono lê (no Windows vale a permissão da pasta do usuário)
            except OSError:
                pass
            os.replace(tmp, self.arquivo)
        except OSError:
            pass

    def __getitem__(self, chave: str):
        with self._trava:
            return self._d[chave]

    def get(self, chave: str, padrao=None):
        with self._trava:
            return self._d.get(chave, padrao)

    def atualizar(self, novos: dict) -> None:
        with self._trava:
            for k, v in novos.items():
                if k not in PADRAO:
                    continue
                if isinstance(PADRAO[k], bool):
                    v = bool(v)
                elif isinstance(PADRAO[k], int):
                    try:
                        v = int(v)
                    except (TypeError, ValueError):
                        continue
                elif isinstance(PADRAO[k], float):
                    try:
                        v = float(v)
                    except (TypeError, ValueError):
                        continue
                else:
                    v = str(v)
                if k in SEGREDOS and v == "********":
                    continue  # o navegador devolveu a máscara: mantém o valor guardado
                self._d[k] = v
                if k == "opencode_modelo" and not str(self._d.get("programador_modelo", "") or "").strip() and str(v).startswith(("9router/", "openrouter/")):
                    self._d["programador_modelo"] = str(v)
            self._salvar()

    def publico(self) -> dict:
        """Configuração para o navegador (sem mostrar segredos nem opções internas)."""
        with self._trava:
            return {k: ("********" if k in SEGREDOS and v else v)
                    for k, v in self._d.items() if k in PADRAO and k not in _INTERNAS}
