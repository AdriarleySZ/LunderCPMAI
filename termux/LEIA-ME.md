# LunderCode One — Android / Termux

A edição Termux executa o backend Python e a interface web no próprio telefone. O motor de programação é o **LunderCode Core**, que chama diretamente a API OpenAI-compatible do **9Router**. OpenCode não é instalado nem necessário.

## O que está incluído

- Interface responsiva instalada como PWA pelo Chrome.
- Backend Python local, escutando apenas em `127.0.0.1`.
- LunderCode Core: planeja, lê e edita arquivos no workspace, executa verificações permitidas, salva sessões e permite retomar tarefas interrompidas.
- Histórico persistente, cancelamento, limites de execução e revisão de diff com opção de manter ou reverter as alterações.
- Esquadrão nativo com trabalhadores em sequência e etapa de integração final.
- Conexão direta com o 9Router local; o combo Arsenal é usado quando nenhum modelo alternativo é selecionado.

## Requisitos

- Android ARM64 (`aarch64`).
- Termux atualizado (recomendado instalar pelo F-Droid ou GitHub oficial do Termux).
- Internet para instalar dependências e chamar modelos remotos.

## Instalar

1. Extraia o ZIP do projeto dentro de `$HOME` no Termux.
2. Entre na pasta extraída.
3. Execute:

   ```bash
   bash termux/instalar.sh
   ```

4. O instalador prepara Python, dependências, a pasta `~/LunderCode-Projetos` e o 9Router.
5. Inicie a LunderCode:

   ```bash
   bash termux/iniciar.sh
   ```

6. Abra `http://127.0.0.1:8765` no Chrome e escolha **Adicionar à tela inicial**.

## Configurar o 9Router

- A edição Termux inicia o 9Router automaticamente quando o serviço está instalado.
- O painel local fica em `http://127.0.0.1:20128`.
- Importe seu backup do 9Router, se necessário, e copie a chave de API exibida no painel.
- Cole a chave em **Ajustes → Chave de API do 9Router** e mantenha o combo como `arsenal` (ou escolha outro nome existente).
- Use **Verificar 9Router** para confirmar a conexão e os modelos.

## Workspace e limites

- Projetos novos ficam em `~/LunderCode-Projetos` por padrão.
- O agente não pode sair do workspace por caminhos relativos ou links simbólicos.
- Arquivos de credenciais comuns (`.env`, `.npmrc`, chaves privadas etc.) são bloqueados para leitura e escrita pelas ferramentas do agente.
- Comandos são executados sem shell e passam por uma lista de permissões; instalação de dependências e ações destrutivas são bloqueadas.
- O agente salva backups por sessão. Depois da tarefa, abra **Ver diff** e escolha **Manter alterações** ou **Reverter alterações**.
- O executor não é um sandbox de sistema operacional: rode tarefas em projetos confiáveis e revise os comandos/arquivos antes de usar a entrega.

## APK nativo

O projeto também contém um APK Android com backend Python embutido (Chaquopy) e serviço em primeiro plano. Por isolamento entre aplicativos, o APK não consegue iniciar o processo do Termux diretamente. Nesse modo, instale e abra o Termux, execute `9router` nele e volte ao APK; o Core conecta ao serviço local em `127.0.0.1:20128`. A edição Termux/PWA pode iniciar o 9Router por conta própria.

## Encerrar

Na edição Termux, volte ao terminal e pressione `Ctrl+C`. Na edição APK, o serviço local é mantido por uma notificação persistente enquanto o Android permitir a execução em primeiro plano.

## Pedir arquivos direto no chat (PC e celular)

- Escreva no chat comum algo como «Faça um HTML básico escrito Olá Mundo»: o LunderCode detecta o pedido de arquivo,
  usa o Core + 9Router, grava o arquivo no workspace e mostra o painel de alterações (manter/reverter). Não precisa
  ligar o Modo Programador. Para desligar: Ajustes → `core_auto_arquivos` = false (ou no config.json).
- A chave de API do 9Router é opcional: só é necessária se o seu 9Router estiver com `REQUIRE_API_KEY=true`.
- O endereço do 9Router vem de Ajustes (`router9_url`); a tela de status e o chat usam o mesmo endereço.
- Se o navegador do celular for suspenso no meio da tarefa, ela continua e termina sozinha.
