# PC virtual no navegador do celular

Uma área de trabalho Linux (Xfce) dentro de um servidor na nuvem, que você usa no navegador do celular, com a LunderCode instalada. Serve para testar a LunderCode sem o seu PC.

## Jeito mais fácil: GitHub Codespaces (grátis dentro da cota mensal da sua conta)
1. Crie uma conta no GitHub e um repositório **privado**; envie para ele o conteúdo da pasta LunderCode (site do GitHub → Add file → Upload files).
2. No repositório: botão verde **Code → Codespaces → Create codespace**. A primeira montagem demora uns minutos.
3. Quando terminar, abra a aba **Ports**, ache a porta **6080** e abra o link no navegador do celular, acrescentando **/vnc.html** no fim. Toque em *Connect* e digite a senha que aparece no terminal do Codespace.
4. Na área de trabalho, abra o ícone **LunderCode**.
5. Quando acabar, **pare o Codespace** (Codespaces → ⋯ → Stop) para não gastar a cota.

## O que você consegue testar ali
- A interface, o menu e os Ajustes. O chat e o Laboratório usam o LunderCode Core e precisam de uma chave de API e um modelo configurado no 9Router ou OpenRouter.
- A criação de arquivos, git, mods e a conferência no VirusTotal (coloque a sua chave nos Ajustes).

## O que NÃO dá para testar ali
- Windows (winget, WebView2, notificações, Roblox Studio, Minecraft de verdade). É Linux, sem placa de vídeo e sem o seu jogo.
- Modelos locais grandes: um Codespace não tem GPU nem memória para isso; use o LunderCode Core com um provedor na nuvem via 9Router.

## Segurança
- Deixe a porta **privada** e use sempre a senha do VNC. Não coloque no Codespace chaves que você não queira expor a esse ambiente.
- Não suba o seu `config.json` para o repositório.
