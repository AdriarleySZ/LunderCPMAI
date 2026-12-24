# LunderCode One — Android alpha3

## Novidades desta compilação

- Identidade do produto atualizada para **LunderCode One**.
- Conversa normal roteada ao Gemini, com três campos de chave e rotação/fallback entre chaves quando uma falha antes da resposta começar.
- Alternância visível entre **Conversa · Gemini** e **Modo Programador**.
- Modo Programador roteado ao OpenCode + OpenRouter; Flint Free é o padrão e ERNIE/Nemotron ficam como alternativas selecionáveis.
- A chave OpenRouter é passada apenas ao processo OpenCode gerenciado pela One; uma instância OpenCode externa é recusada no Modo Programador para não ignorar a política de permissões.
- Política de confirmação para shell, edição de arquivos, diretórios externos, web fetch/search, subagentes, skills e execução de ferramentas.
- Diálogo mobile para permitir uma ação uma única vez ou negar; a decisão é enviada ao OpenCode pela API de permissões.
- Personalidade/opiniões fundamentadas, memória pessoal local e filtro contra guardar credenciais, dados de contato e instruções de prompt.
- Motor bíblico modular adaptado, com doutrina do projeto e suporte a versões JSON/CSV instaladas pelo usuário. Nenhuma tradução bíblica completa é redistribuída neste ZIP.
- PWA instalável na tela inicial do Android, com manifesto, service worker e ícone.
- Instalador Termux cria ambiente Python isolado e instala dependências; inicializador usa esse ambiente.
- Correções alpha2 de memória, neurônios, curiosidade, estudos e testes continuam incluídas.

## Configuração

1. No Termux, rode `bash termux/instalar.sh`.
2. Inicie com `bash termux/iniciar.sh`.
3. Em Ajustes, cadastre até três chaves Gemini para a conversa.
4. Cadastre uma chave OpenRouter para o Modo Programador e mantenha o modelo Flint Free como padrão, ou selecione uma alternativa gratuita disponível.
5. Mantenha **Permitir aprovações automáticas** desligado para receber confirmação antes das ações de ferramenta.
6. No Chrome, escolha **Adicionar à tela inicial** para instalar a PWA.

## Segurança e limites

- O terminal manual executa comandos que o próprio usuário digita; as ações iniciadas pelo agente via OpenCode passam pelo fluxo de autorização.
- A autorização da caixa de diálogo vale uma vez. A One não oferece “permitir sempre” no chat.
- As chaves ficam no arquivo local de configuração, mascaradas na interface e redigidas dos logs/eventos.
- Modelos gratuitos podem atingir limites, ficar indisponíveis ou mudar de ID.
- O OpenCode Android usado pelo instalador é uma compilação comunitária ARM64, não um binário oficial Android.
- A versão mobile é PWA + servidor local Termux, não APK nativo. Funções exclusivas do Windows não passam a funcionar no Android.

## Verificação feita neste ambiente

- `compileall` Python: aprovado.
- `node --check` em `app.js`, `boot.js` e `sw.js`: aprovado.
- `bash -n` nos scripts Termux: aprovado.
- 50 testes direcionados de LunderCode One, mobile, memória, Empresa, OpenCode, personalidade e regressões: aprovados.
- A suíte completa excedeu o limite de tempo deste ambiente; portanto não é declarada como concluída.
- Não foi possível testar em aparelho Android físico nesta execução.
