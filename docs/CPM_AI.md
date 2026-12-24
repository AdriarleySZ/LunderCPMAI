# LunderCode CPM AI

## Estado
Fase 2 (base): captura em memória, gestos, botão PARAR, pausa/cancelamento, limite de tentativas.
Kotlin ainda não compilado nem testado em aparelho. Fases 3 a 7 pendentes.

## Permissões
Acessibilidade (ativada manualmente) e captura de tela (consentimento a cada sessão).

## Limitações
- Somente o pacote com.olzhas.carparking.multyplayer (CPM 1).
- "Tela mudou" é verificação fraca num jogo 3D; a Fase 3 precisa reconhecer o editor.
- A política do Google Play proíbe IA agindo de forma autônoma pela API de acessibilidade: distribuir fora da loja.
- No Android 13+, apps instalados por APK podem exigir "Permitir configurações restritas".
- Automatizar o jogo pode ir contra as regras do CPM; risco para a conta.

## Fase 3: visão (parcial)
Captura colorida (lado maior até 1600 px) -> OCR local (ML Kit) + amostras calibradas -> tela e confiança.
Carroceria e referência: Gemini, só com permissão, confiança máxima "média".

Dependências novas: `com.google.mlkit:text-recognition:16.0.1` (APK), Pillow (APK e testes), tesseract (opcional, PC).

Simulação: `python -m lundercode.cpm.visao.simular PASTA`.

Pendente: validar em capturas reais, templates de ícones sem texto, visão via 9Router, superfície 3D do carro.
