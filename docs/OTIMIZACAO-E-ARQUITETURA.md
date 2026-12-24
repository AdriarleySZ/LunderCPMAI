# Otimização e arquitetura — LunderCode One

## Mudanças desta etapa

- Orbe 3D: quantidade de objetos animados adaptada ao dispositivo (memória, processadores e largura da tela).
- Orbe 3D: animação limitada a aproximadamente 30 quadros por segundo, com pausa quando a página fica em segundo plano.
- Vídeo de fundo: o segundo vídeo não é pré-carregado até ser necessário para a transição.
- Escritório do Modo Empresa: desenho limitado a aproximadamente 30 quadros por segundo.

## Componentes que permanecem separados

O servidor principal usa `CoreEngine`, `CoreSquad`, `Orquestrador`, `RH` e `Empresa`.
O módulo `agente.py` e seus auxiliares de jogos/modelagem (`blender.py`, `tripo.py`, `mcp.py` e `tela.py`) não são importados pelo servidor principal nesta versão. Eles foram preservados como código legado/opcional, porque possuem testes próprios e podem ser reativados no futuro. Não participam do caminho normal de inicialização do servidor.

`freellm.py` foi mantido porque ainda fornece uma camada de compatibilidade usada pela integração Gemini/FreeLLM.

## Observações

- A otimização visual reduz trabalho de CPU/GPU, especialmente em celulares e computadores modestos.
- O vídeo de fundo ainda pode consumir rede e decodificação quando a página inicial está visível; em modo economia e em segundo plano ele é pausado.
- A suíte completa de testes excedeu o limite de execução deste ambiente. A compilação Python e as verificações de sintaxe JavaScript foram executadas separadamente.
