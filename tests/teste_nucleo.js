// Geometria e estados do núcleo (web/nucleo.js). Roda sem navegador: node tests/teste_nucleo.js
const assert = require('assert');
const N = require('../web/nucleo.js');

// pontos: quantidade certa, dentro da esfera unitária e determinísticos
const a = N.gerarPontos(300, 11), b = N.gerarPontos(300, 11), c = N.gerarPontos(300, 12);
assert.strictEqual(a.length, 300);
assert.deepStrictEqual(a, b, 'mesma semente, mesma esfera');
assert.notDeepStrictEqual(a, c, 'sementes diferentes, esferas diferentes');
for (const p of a) {
  const r = Math.hypot(p.x, p.y, p.z);
  assert.ok(r <= 1.0001 && r >= 0.79, 'ponto fora da casca: ' + r);
  assert.ok(p.t >= 0 && p.t < 1);
}

// arestas: sem repetição, sem laço, dentro da distância e com índices válidos
const e = N.ligar(a, 4, 0.30), vistos = new Set();
assert.ok(e.length > 300 && e.length < 300 * 4, 'quantidade de arestas inesperada: ' + e.length);
for (const [i, j] of e) {
  assert.ok(i < j && i >= 0 && j < a.length);
  const k = i * 100000 + j; assert.ok(!vistos.has(k), 'aresta repetida'); vistos.add(k);
  assert.ok(Math.hypot(a[i].x - a[j].x, a[i].y - a[j].y, a[i].z - a[j].z) <= 0.30 + 1e-9);
}
assert.deepStrictEqual(N.ligar([], 3, 1), []);

// sorteador: estável e no intervalo [0,1)
const r1 = N.sorteador(5), r2 = N.sorteador(5);
for (let i = 0; i < 50; i++) { const v = r1(); assert.strictEqual(v, r2()); assert.ok(v >= 0 && v < 1); }

// estados: os quatro existem, com rotação e brilho positivos; "processando" gira mais rápido
for (const s of ['PARADO', 'OUVINDO', 'PENSANDO', 'FALANDO']) {
  assert.ok(N.ESTADOS[s].rot > 0 && N.ESTADOS[s].brilho > 0 && N.ROTULOS[s], s);
}
assert.ok(N.ESTADOS.PENSANDO.rot > N.ESTADOS.OUVINDO.rot && N.ESTADOS.OUVINDO.anel > N.ESTADOS.PARADO.anel);
console.log('nucleo: todos os testes passaram');
