# Compilar o APK pelo GitHub

1. Crie um repositório no GitHub e envie todo o conteúdo desta pasta (incluindo `.github/` e `android/`).
2. Abra **Actions** → **LunderCode One (APK Android)** → **Run workflow**. O workflow também roda a cada push.
3. Quando terminar, baixe o artefato **LunderCode-One-APK** e extraia `LunderCode-One.apk`.
4. Instale no Android permitindo a instalação do APK.

Para publicar uma Release: `git tag v1.19.0-android6 && git push --tags`.

## O que o APK faz

- Executa o backend Python dentro do aplicativo (Chaquopy) e exibe a interface em WebView.
- Mantém o servidor local em primeiro plano por meio de um serviço Android com notificação persistente.
- Inclui o LunderCode Core: sessões de programação, histórico, cancelamento, retomada, ferramentas confinadas ao workspace, diff, rollback e pedidos de aprovação para instalação de dependências.
- Usa o 9Router via `127.0.0.1:20128`.

## Limites do APK

- O 9Router não é empacotado no APK. Por isolamento do Android, o app não consegue iniciar processos dentro do Termux: instale/abra o Termux, execute `9router` nele e retorne ao LunderCode One. O botão de iniciar o 9Router no APK abre o Termux para facilitar esse passo.
- Não consegui compilar nem executar o APK neste ambiente porque não há Android SDK/Gradle instalados. O workflow do GitHub ou uma máquina com Android SDK deve fazer a compilação final.
- Algumas dependências nativas opcionais de desktop/Termux não são incluídas no APK; voz usa os recursos do navegador quando disponíveis.
- O APK usa assinatura de debug para instalação de teste; publicação na Play Store exige uma chave de assinatura própria.
- O LunderCode Core não é um sandbox de sistema operacional. Revise comandos, diffs e arquivos antes de usar projetos gerados.
