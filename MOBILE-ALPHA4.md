# LunderCode One — Android alpha4

## Novidades desta compilação

- 9Router instalado pelo Termux (`npm install -g 9router`) e iniciado automaticamente pelo LunderCode One.
- Controles no One para verificar, iniciar e parar o serviço 9Router local.
- OpenCode Android conectado ao provedor OpenAI-compatible `9router`, usando o combo selecionado (por padrão, `arsenal`).
- Chave de API do 9Router configurável em Ajustes; sem chave, o One mostra uma instrução clara em vez de fingir que conectou.
- Painel local do 9Router pode ser aberto dentro do One ou em outra aba; permite configurar/importar a configuração suportada pela versão instalada do 9Router.
- Terminal disponível em aba completa e em painel expansível junto ao chat, usando as mesmas sessões PTY.
- Edição Android-only: a navegação Holográfica e APIs de controle remoto de PC/janelas/mouse ficam desativadas.
- Modo Programador prioriza OpenCode + 9Router local; OpenRouter continua opcional para seleção explícita de outro modelo.
- Removidos o motor, as configurações e a interface do módulo Bíblia.
- O instalador Termux prepara Node.js LTS e instala o 9Router além do OpenCode Android.

## Como trazer o Combo Arsenal do PC

1. Transfira para o celular o backup/exportação da configuração do 9Router criado no PC, se a sua versão do painel oferecer essa opção.
2. Abra o painel local em `http://127.0.0.1:20128` dentro do One.
3. Use o recurso de importação/restore oferecido pelo próprio painel e selecione o arquivo transferido.
4. Copie a API key apresentada pelo painel e cole em Ajustes → Chave de API do 9Router.
5. Atualize a lista de modelos e selecione o nome exato do combo em Ajustes.

O arquivo de backup pode conter credenciais e tokens de provedores; mantenha-o privado. As opções de exportação/importação variam entre versões do 9Router.

## Verificações realizadas neste ambiente

- `compileall` Python: aprovado.
- `node --check web/app.js`: aprovado.
- `bash -n` nos scripts Termux: aprovado.
- 50 testes direcionados: aprovados.
- Não foi possível testar a instalação e os processos no aparelho Android físico nesta execução.

## Limites

- A versão é PWA + backend Termux, não APK nativo.
- OpenCode para Android é uma compilação comunitária ARM64, não distribuição oficial Android do projeto OpenCode.
- Modelos remotos continuam dependendo da internet e das cotas/credenciais dos provedores configurados no 9Router.
- O Android pode suspender processos em segundo plano; mantenha o Termux ativo e ajuste a otimização de bateria para sessões longas.
