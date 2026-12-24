// Testes da máquina de estados dos gestos usada no PC e no celular.
const assert = require('assert');
const G = require('../web/gestos.js');

function pontos({ pinca = false, aberta = false } = {}) {
  const p = Array.from({ length: 21 }, () => ({ x: 0.5, y: 0.5 }));
  p[0] = { x: 0.5, y: 0.62 };   // pulso
  p[9] = { x: 0.5, y: 0.42 };   // base do dedo médio: palma ~0.20
  p[4] = { x: pinca ? 0.505 : 0.28, y: 0.46 };
  p[8] = { x: pinca ? 0.515 : 0.72, y: 0.46 };
  p[5] = { x: 0.42, y: 0.46 };
  p[6] = { x: 0.40, y: 0.36 };
  p[7] = { x: 0.38, y: 0.28 };
  p[8] = { x: pinca ? 0.505 : 0.36, y: pinca ? 0.46 : 0.20 };
  p[10] = { x: 0.50, y: 0.46 }; p[12] = { x: 0.50, y: 0.20 };
  p[14] = { x: 0.58, y: 0.46 }; p[16] = { x: 0.60, y: 0.22 };
  p[18] = { x: 0.66, y: 0.48 }; p[20] = { x: 0.70, y: 0.26 };
  if (aberta) {
    p[4] = { x: 0.28, y: 0.46 };
    p[8] = { x: 0.72, y: 0.46 };
  }
  return p;
}

function mao(x, pinca, extra) {
  return Object.assign({ x: x, y: 0.5, pinca: !!pinca, aberta: !pinca, ativa: true }, extra || {});
}

// detecção
const fechada = G.detectarGesto(pontos({ pinca: true }));
assert.strictEqual(fechada.pinca, true, 'pinça deveria ser detectada');
const aberta = G.detectarGesto(pontos({ aberta: true }));
assert.strictEqual(aberta.pinca, false, 'mão aberta não é pinça');
assert.ok(aberta.x >= 0 && aberta.x <= 1);
assert.strictEqual(G.detectarGesto([]).confianca, 0);

// índice por posição horizontal
assert.strictEqual(G.indicePorX(-1, 3), 0);
assert.strictEqual(G.indicePorX(0.5, 3), 1);
assert.strictEqual(G.indicePorX(0.99, 3), 2);
assert.strictEqual(G.indicePorX(0.5, 1), 0);

// pinça: uma única seleção, depois só libera ao soltar
let estado = G.novoEstado();
let r = G.passo(estado, mao(0.5, false), 1000, { total: 3, holdMs: 420 });
assert.strictEqual(r.acao, null);
estado = r.estado;
r = G.passo(estado, mao(0.5, true), 1100, { total: 3, holdMs: 420 });
assert.strictEqual(r.acao, null);
assert.strictEqual(r.progresso, 0);
estado = r.estado;
r = G.passo(estado, mao(0.5, true), 1550, { total: 3, holdMs: 420 });
assert.strictEqual(r.acao, 'selecionar', 'pinça mantida deveria selecionar');
assert.strictEqual(r.indice, 1);
estado = r.estado;
r = G.passo(estado, mao(0.5, true), 1650, { total: 3, holdMs: 420 });
assert.strictEqual(r.acao, null, 'não pode selecionar duas vezes sem soltar');
estado = r.estado;
r = G.passo(estado, mao(0.5, false), 1750, { total: 3, holdMs: 420 });
assert.strictEqual(r.acao, null);
assert.strictEqual(r.estado.pincaInicio, 0);
estado = r.estado;
r = G.passo(estado, mao(0.5, true), 2650, { total: 3, holdMs: 420 });
assert.strictEqual(r.acao, null);
estado = r.estado;
r = G.passo(estado, mao(0.5, true), 3100, { total: 3, holdMs: 420 });
assert.strictEqual(r.acao, 'selecionar', 'depois de soltar, uma nova pinça pode selecionar');

// mão ausente pausa e não inventa ação
r = G.passo(G.novoEstado(), null, 1000, { total: 3 });
assert.strictEqual(r.pausado, true);
assert.strictEqual(r.acao, 'pausado');
r = G.passo(r.estado, null, 1200, { total: 3 });
assert.strictEqual(r.acao, null);
assert.strictEqual(r.pausado, true);

// deslize lateral com limite e intervalo mínimo
estado = G.novoEstado();
r = G.passo(estado, mao(0.1, false), 1000, { total: 3, swipeLimiar: 0.17, swipeCooldownMs: 750 });
assert.strictEqual(r.acao, null);
estado = r.estado;
r = G.passo(estado, mao(0.4, false), 1100, { total: 3, swipeLimiar: 0.17, swipeCooldownMs: 750 });
assert.strictEqual(r.acao, 'proximo');
estado = r.estado;
r = G.passo(estado, mao(0.8, false), 1300, { total: 3, swipeLimiar: 0.17, swipeCooldownMs: 750 });
assert.strictEqual(r.acao, null, 'não repete o deslize durante o cooldown');

// cancelar limpa a pinça
estado = G.passo(G.novoEstado(), mao(0.5, true), 1000, { total: 3 }).estado;
assert.notStrictEqual(estado.pincaInicio, 0);
estado = G.cancelar(estado);
assert.strictEqual(estado.pincaInicio, 0);
assert.strictEqual(estado.pincaAlvo, -1);

console.log('gestos: todos os testes passaram');
