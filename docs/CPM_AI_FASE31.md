# CPM AI — Fase 3.1 (relatório)

## Feito
- Ícones sem texto: templates calibrados (correlação + cor), busca em posição e escala próximas. 20 templates: 0.48s no PC.
- Telas: ícones calibrados contam como evidência; se somem, a confiança cai. Ícone sozinho não chega a "alta".
- Carroceria (Gemini): vista, visível/parcial/não visível, rejeita regiões incompatíveis, avisa mudança de perspectiva.
- Plot: JSON lundercode.plot/1 com id, camada, sobreposições e proporção da imagem.
- Integração: captura fora da thread principal; erros de captura e OCR tratados; uma análise por vez.

## Testes
python3 -m unittest discover -s tests -> antes: 566 OK; depois: 571 OK (20 do CPM). Imagens sintéticas, nenhuma captura real do CPM.
node --check web/cpm.js -> OK.

## Impedimentos
APK NÃO compilado e Kotlin NÃO verificado: o ambiente não tem Android SDK, Gradle, kotlinc nem rede.

## Limitações
- Separação de camadas depende do Gemini (não há segmentação local); sobreposição usa caixas sem rotação.
- Templates valem para o mesmo aparelho e layout; botão apagado/selecionado precisa de calibração própria.
- Limiares (0,85 e diferença de cor 45) precisam de ajuste com capturas reais.

## Validar no Android
1. Compile conforme COMPILAR-APK.md (cd android && gradle assembleDebug) e instale. Se falhar, envie o log.
2. Ative acessibilidade e captura; gire o celular e confira se a interface não trava.
3. Faça 3 capturas de cada tela do editor. Use 1 para calibrar (tela e 2 ou 3 ícones) e 2 para testar.
4. Teste telas erradas (menu, outro app): o esperado é "pedir_ajuda", nunca "continuar".
5. Carroceria: lateral, frente, 3/4 e zoom extremo. Confira regiões inventadas.
6. Plot: imagem com texto sobre forma; confira camadas, cores e posições.
7. Anote para cada captura: tela real, tela detectada, confiança.

## Arquivos
- modificado: android/app/src/main/java/one/lunder/app/cpm/CapturaService.kt
- modificado: lundercode/cpm/visao/base.py
- modificado: lundercode/cpm/visao/nuvem.py
- modificado: lundercode/cpm/visao/servico.py
- modificado: lundercode/cpm/visao/telas.py
- novo: lundercode/cpm/visao/templates.py
- novo: tests/test_cpm_fase31.py
- modificado: web/cpm.html
- modificado: web/cpm.js
