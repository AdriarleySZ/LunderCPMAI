# Interface mobile e início do treinamento de IA

## Ajustes da interface

- O menu lateral não usa mais `pointerleave`/`focusout` para se fechar automaticamente em dispositivos touch. Em celulares, ele permanece aberto até a pessoa escolher uma página ou tocar no botão de fechar.
- A rolagem vertical do menu fica disponível também sobre a área dos cards.
- O carrossel troca de card por gesto horizontal; o gesto vertical fica reservado à rolagem do menu.
- Os cards usam largura limitada pela largura interna disponível e altura responsiva.
- A paleta da interface passa a usar preto, azul jeans e branco; o planeta mantém a identidade roxa.
- A animação do carrossel só executa enquanto o menu está aberto ou a página volta a ficar visível.

## O que o projeto já chama de aprendizado

A LunderCode já possui componentes distintos:

- `neuronios.py`: memória/rede de conhecimento persistente; não altera pesos de modelos.
- `estudo.py`: ciclo de pesquisa, estudo, experimento, validação e registro de conhecimento.
- `aprendizado.py`: registra erros e lições reutilizáveis, sem treinar pesos de LLM.
- `evals/`: compara modelos e estratégias com tarefas verificáveis.
- `autoaperfeicoamento.py`: prepara datasets e pode executar fine-tuning real somente quando existe modelo local compatível, licença declarada, autorização explícita e comando de treinamento configurado.

Um roteador como 9Router apenas encaminha chamadas de API; ele não treina o modelo. Treinamento de pesos exige infraestrutura e arquivos de modelo compatíveis. Até isso ser configurado, o caminho seguro é iniciar com dados de qualidade, avaliações e memória validada.
