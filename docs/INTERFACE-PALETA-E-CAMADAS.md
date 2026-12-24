# Interface: paleta e camadas de CSS

## Paleta (coolors.co/0d1b2a-1b263b-415a77-778da9-e0e1dd)
| Variável | Cor | Uso |
|---|---|---|
| `--paleta-abismo` | `#0D1B2A` | fundo |
| `--paleta-casco` | `#1B263B` | painéis, cartões, composer |
| `--paleta-aco` | `#415A77` | bordas fortes, itens ativos |
| `--paleta-nevoa` | `#778DA9` | destaque, ícones, foco |
| `--paleta-luar` | `#E0E1DD` | texto principal, botão enviar |

Para trocar as cores do app inteiro, edite só essas cinco variáveis em `web/tema-one.css` e rode
`python ferramentas/build_css.py`. Verde/laranja/vermelho (`--verde`, `--laranja`, `--vermelho`) são cores de status.

## Planeta
O fundo da tela inicial continua sendo o vídeo do planeta (`web/planeta.mp4` ou a URL original), com o planeta
desenhado em WebGL como reserva (`web/cards.js`, já na paleta). Como o vídeo original é roxo, `tema-one.css`
aplica um filtro: ajuste `--planeta-matiz` (graus), `--planeta-sat` e `--planeta-brilho` até ficar do seu gosto.

## Ordem das camadas (`ferramentas/build_css.py`)
`app` → `laboratorio` → `empresa` → `escritorio` → `brain` → `mente` → `holo` → `tradutor` → `chamada` →
`interface` → `redesign` → `mobile` → `fonts` → `cards` → `organizacao` → **`tema-one`** (última, vence as anteriores).
Cores soltas dessas folhas já foram convertidas para a rampa da paleta; `tema-one.css` é a fonte da verdade.

## Arquivos antigos
`web/legado/` guarda CSS que nenhuma página carrega mais (`tema`, `limpo`, `hud`, `mochi`).

## Navegação rápida e comportamentos (v5)
- **Celular (≤900px):** barra de abas fixa (`#barra-abas`) com Início, Terminal, Lab, Brain e Mais (abre o menu). Some com o menu aberto ou o teclado virtual aberto.
- **Desktop (≥901px):** trilho de ícones fixo (`#trilho`) à esquerda; o menu completo abre pelo último ícone ou Ctrl+B.
- **Cartões recolhíveis:** no celular, nas abas longas, só o primeiro cartão com título abre; toque no título para expandir.
- **Botão do globo (topo):** escolhe o planeta de fundo (intenso, suave ou desligado) e guarda a escolha. Desligado também pausa o vídeo/WebGL.
- **Erros:** mensagens de falha ganham estilo próprio; a Mente oferece "Tentar de novo".
- Tudo isso vive em `web/melhorias.js` (comportamento) e no fim de `web/tema-one.css` (aparência).

## Núcleo (v7)
Esfera de pontos ligados por linhas, brilho central e anel de marcas, desenhada em canvas 2D por `web/nucleo.js` (sem WebGL nem arquivos externos) nas cores da paleta. Fica no espaço `.orbe-area` da tela inicial.
- **Estados:** acompanha `data-estado` do `#hud` (em espera, ouvindo, processando, falando) e o evento `nivel` (volume do microfone ou da voz), então o anel de marcas cresce com a voz.
- **Toque:** clicar no núcleo liga ou desliga o microfone.
- **Economia:** pausa fora da tela inicial e com a aba em segundo plano; no modo economia roda a metade dos quadros.
- **Ajuste:** o botão do globo (topo) tem o interruptor "Núcleo: ligado/desligado". Constantes (pontos, densidade, tamanho do anel) no começo de `criar()` em `nucleo.js`; tamanho em `--nucleo-h` no `tema-one.css`.
- **Testes:** `node tests/teste_nucleo.js`.
