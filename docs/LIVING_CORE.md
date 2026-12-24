# LunderCode Living Core

O Living Core transforma um celular pareado com o LunderCode para PC em uma segunda tela de presença: núcleo planetário animado, conversa por voz/texto e acompanhamento das tarefas reais do LunderCode Core.

## Como usar

1. No computador, abra o LunderCode One e entre em **Modo Holográfico**.
2. Ative a ponte do celular e gere/consulte o código temporário.
3. No celular, abra o endereço mostrado pelo PC, normalmente a página `/celular`.
4. Digite o código para parear e toque em **Abrir Living Core**.
5. Permita o microfone quando o navegador solicitar para usar a entrada por voz. A câmera não é solicitada e não há reconhecimento de gestos.

O celular e o PC precisam estar na mesma rede local. O servidor da ponte usa HTTPS local quando a configuração e a dependência `cryptography` permitem. O código de pareamento é temporário; a sessão expira conforme a política da ponte.

## O que está conectado de verdade

- O painel de tarefas consulta as sessões persistidas do LunderCode Core e exibe estados, objetivos, etapas e eventos recentes.
- Mensagens enviadas pelo celular passam pela ponte autenticada. Pedidos com verbos explícitos de programação (criar, programar, implementar, desenvolver, corrigir, construir ou refatorar) iniciam uma tarefa no Core, usando o workspace configurado.
- Conversas comuns são encaminhadas ao modelo configurado para a Mente do LunderCode. A resposta é exibida no celular e pode ser lida pelo sintetizador de voz do navegador.
- O reconhecimento de fala usa `SpeechRecognition`/`webkitSpeechRecognition` quando disponível no navegador. Se não houver suporte ou permissão, a conversa por texto continua funcionando.

## Limitações desta primeira versão

- O planeta é uma renderização visual 2D com camadas CSS e animações, não um holograma óptico real.
- A voz depende dos recursos e vozes instalados no navegador do celular.
- A ponte funciona na rede local; não foi criada uma conexão remota pela internet.
- A conversa comum usa o backend da Mente. A execução de código é encaminhada ao LunderCode Core e continua sujeita às permissões e salvaguardas já existentes no PC.
- Não há câmera, rastreamento de mãos ou controle por gestos nesta experiência.

## Segurança

As rotas do Living Core exigem o token de sessão emitido após o pareamento. O texto enviado é limitado a 2.000 caracteres e há limite de mensagens por minuto. O celular não recebe ferramentas de shell nem permissão para executar comandos arbitrários no PC.
