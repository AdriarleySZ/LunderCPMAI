# Fase 4 — Motor autônomo de plotagem (em integração)

## O que esta etapa entrega

- Validação estrita do schema `lundercode.plot/1` produzido pela visão.
- Normalização das camadas em uma fila ordenada do fundo para a frente.
- Verificação de IDs, tipos, cores, coordenadas, dimensões, rotação, sobreposições e confiança.
- Rejeição do plano quando a análise descarta elementos ou quando alguma camada tem confiança inferior ao limite.
- Sessão com status, progresso, histórico, pausa e cancelamento.
- Ação `preparar_plot` na API CPM para analisar a imagem de referência e montar o plano.
- Ações `status_plot`, `comecar_plot`, `pausar_plot` e `cancelar_plot`.
- Interface com botão **COMEÇAR PLOT**, visualização das camadas e progresso.
- Ferramentas anteriores de calibração de tela e ícones mantidas na interface.

## Como testar

1. Abra CPM AI no APK Android.
2. Autorize acessibilidade e captura de tela.
3. Selecione uma imagem de referência.
4. Marque a permissão de envio ao Gemini e toque em **ANALISAR E GERAR CAMADAS**.
5. Confira a lista, ordem, cores e confiança das camadas.
6. Toque em **COMEÇAR PLOT** para verificar o estado de prontidão.

## Limitação deliberada antes da execução real

O botão **COMEÇAR PLOT** ainda não envia gestos para o editor do Car Parking Multiplayer. O motor devolve o estado `bloqueado` com o motivo `calibracao_editor_ausente`. Isso é intencional: o projeto ainda não contém um mapa validado dos controles reais do editor (adicionar adesivo, escolher tipo, cor, tamanho, rotação, posição e confirmar), nem uma captura real que comprove a transição entre essas telas.

A visão atual reconhece telas e ícones calibrados pelo usuário, mas não prova que cada controle do editor esteja identificado em todas as versões/resoluções do CPM. Enviar toques especulativos poderia alterar o carro errado, comprar itens, sair do editor ou posicionar adesivos incorretamente.

## O que falta para declarar a Fase 4 concluída

- Capturas reais do editor CPM nas telas de camadas, adesivos, cor, escala, rotação e posição.
- Calibrar os controles de cada tela e validar as coordenadas no Moto G54.
- Implementar adaptadores de ações por tela com confirmação visual antes/depois.
- Executar uma camada simples de teste, confirmar resultado, então avançar para fila completa.
- Implementar recuperação persistente da sessão e revalidação após interrupções.
- Testar APK instalado no aparelho, incluindo pausa, retomar, cancelar e botão flutuante PARAR.
- Executar a suíte completa Python e o build Android.

**Não marcar a Fase 4 como concluída até que o fluxo de plotagem tenha sido testado no CPM real.**
