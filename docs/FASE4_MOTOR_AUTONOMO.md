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

## Adaptação entre veículos

A biblioteca `lundercode/cpm/veiculos.py` cadastra inicialmente Nissan GT-R R35 e Nissan Silvia S12. O cadastro identifica o modelo, mas não inventa dimensões ou coordenadas internas do jogo.

O fluxo de adaptação é:

1. Analisar a imagem do plot e identificar a região de carroceria de cada camada.
2. Selecionar veículo de origem e destino na interface.
3. Enviar uma imagem do veículo de destino, com a mesma perspectiva da referência sempre que possível.
4. A visão identifica as regiões visíveis do destino.
5. O adaptador transforma centro e tamanho relativos à região de origem para a caixa observada na região correspondente do destino.
6. O resultado volta ao planejador e exige revisão visual antes de qualquer execução.

A adaptação é recusada quando não há região identificada, quando a vista é desconhecida ou quando uma camada não tem região compatível. Não há dimensões fixas presumidas para o S12 ou R35: as caixas vêm da análise da imagem enviada. Perspectiva, curvatura da carroceria e proporção de cada adesivo ainda exigem validação visual no jogo.

A interface oferece origem/destino e imagem do veículo de destino. A imagem é enviada ao Gemini somente após a permissão explícita já usada pelo fluxo de análise.

## Escopo de personalização no CPM

O agente deve limitar a personalização do veículo a duas áreas do jogo:

- **Pintura:** identificar a cor base da carroceria na referência e preparar a cor HEX para a etapa de pintura.
- **VINYLS:** escolher adesivos, aplicar cor HEX e posicionar, redimensionar (horizontal/vertical), girar e confirmar as camadas na ordem correta.

Não navegar nem executar alterações em rodas, suspensão, motor, tuning, body kit ou outras categorias. As capturas fornecidas mostram os controles do editor Vinyls: catálogo, seleção de camada, movimento, escala, rotação, seletor de cor e confirmação. Os gestos e coordenadas reais desses controles ainda precisam ser calibrados no dispositivo antes de habilitar execução automática. Qualquer botão que possa gastar dinheiro/moeda do jogo deve exigir aprovação manual explícita.


## Navegação do catálogo inferior de Vinyls

O módulo `lundercode/cpm/vinyls.py` implementa o gesto horizontal dedicado ao catálogo:
- deslize para a esquerda (dedo da direita para a esquerda) para revelar os próximos adesivos;
- deslize para a direita para retornar aos adesivos anteriores;
- o gesto fica restrito a uma faixa normalizada calibrada na região inferior da tela;
- recusa coordenadas fora da faixa, CPM fora de primeiro plano, falha do Android e durações fora do limite;
- a API oferece a ação `deslizar_catalogo_vinyls`, que exige confirmação explícita de que a tela Vinyls está aberta.

O gesto Android já usa a API de acessibilidade `dispatchGesture`. A navegação automática completa ainda precisa receber a faixa do catálogo calibrada a partir de uma captura real do editor no Moto G54. Não há coordenadas presumidas nem deslizes cegos; sem essa calibração, o motor de plotagem continua bloqueado.


## Plot bilateral a partir de uma única referência

Por padrão, `preparar_plot` cria camadas para os dois lados quando a imagem identifica claramente uma lateral. A posição horizontal é espelhada para a lateral oposta, mas texto e logotipos não têm seus caracteres invertidos para permanecerem legíveis. O segundo lado exige captura e revisão da câmera real antes da execução, pois perspectiva, curvas e diferenças de carroceria podem exigir ajuste.

A ação `mover_camera_lateral` usa um gesto calibrado na área central do carro, separado do gesto horizontal da faixa inferior de Vinyls. A faixa deve ser calibrada com captura real; o sentido da rotação precisa ser confirmado no aparelho. Após mover a câmera, o sistema deve capturar e reconhecer a nova vista antes de prosseguir. A execução de plotagem permanece bloqueada até essa validação.


## Calibração guiada e validação bilateral (implementação)

A interface agora permite carregar uma captura do editor CPM e marcar separadamente:
- a área central usada para girar a câmera;
- a faixa inferior usada para navegar no catálogo Vinyls.

A API valida limites, separação entre as duas faixas, dimensões da captura e confirmação explícita. A calibração é salva em `cpm-calibracao-editor.json`, mas permanece com `gestos_liberados=false` até os testes no aparelho.

### Testes no dispositivo

1. Abra o editor do carro e carregue uma captura real nessa seção.
2. Marque a área da câmera e a faixa inferior Vinyls, sem sobreposição.
3. Salve a calibração e confira o estado.
4. Teste o deslize de Vinyls com a tela Vinyls aberta.
5. Teste o giro horizontal com a lateral atual informada. A API captura a nova tela e o Gemini precisa reconhecer a lateral oposta com confiança mínima de 0,75.
6. Com a lateral oposta visível, use **CAPTURAR E AJUSTAR O SEGUNDO LADO**. A visão delimita a carroceria na nova perspectiva e reposiciona as camadas clonadas dentro dessa região. A interface também exibe a captura com caixas sobrepostas nas posições estimadas dos adesivos, para revisão visual antes de prosseguir.

O ajuste da segunda lateral não é mais apenas o espelhamento geométrico inicial: ele usa a caixa detectada na captura da nova perspectiva. Se a lateral ou a confiança não forem reconhecidas, a atualização é recusada.

**Ainda não habilita o motor de execução completa.** A calibração da câmera e do catálogo não substitui a identificação dos controles internos de pintura, seleção de Vinyl, cor HEX, escala, rotação, posição e confirmação. Esses controles precisam de capturas reais e testes por etapa no Moto G54. O workflow `Testes CPM AI` executa os testes Python focados no motor, visão, bilateralidade e calibração.


## Zoom automático e reenquadramento para precisão

Foi adicionado gesto multitouch real de pinça no Android (dois dedos simultâneos), exposto ao Python como `driver.pinch`. A função `lundercode/cpm/zoom.py`:
- detecta a caixa da lateral na captura atual;
- calcula quanto da área calibrada a carroceria ocupa;
- amplia se o carro estiver pequeno e reduz se estiver grande;
- executa uma pinça limitada dentro da área central da câmera;
- captura novamente e pede nova análise visual após cada ajuste;
- para quando a ocupação entra na faixa-alvo ou interrompe após no máximo quatro ajustes;
- recusa lateral inesperada, baixa confiança, carro fora da área e falha do gesto Android.

A ação `ajustar_zoom_enquadramento` permite testar o enquadramento isoladamente. A ação `validar_lado_oposto` agora aplica esse reenquadramento automaticamente antes de recalcular as posições das camadas clonadas. A interface tem o botão **AJUSTAR ZOOM AUTOMATICAMENTE** e exibe a captura resultante.

A pinça não move nem redimensiona adesivos diretamente. Ela melhora a visualização da carroceria; em seguida, a visão detecta novamente os limites e a projeção das camadas é recalculada. O APK precisa incluir a nova ponte multitouch e o gesto ainda deve ser testado no CPM real antes de liberar a execução dos Vinyls.
