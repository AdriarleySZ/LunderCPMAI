// Testes da máquina de estados do menu lateral (abrir ao encostar na borda, fechar com atraso).
const assert = require('assert');
const { criarMaquina } = require('../web/navegacao.js');

function relogio() {
  let agora = 0, id = 0; const fila = [];
  return {
    agendar(f, ms) { const t = { f, em: agora + ms, id: ++id }; fila.push(t); return t.id; },
    cancelar(i) { const k = fila.findIndex((t) => t.id === i); if (k >= 0) fila.splice(k, 1); },
    avancar(ms) {
      agora += ms;
      fila.sort((a, b) => a.em - b.em);
      while (fila.length && fila[0].em <= agora) fila.shift().f();
    }
  };
}
const R = relogio();
const mudancas = [];
const m = criarMaquina({ atrasoFechar: 320, duracao: 260, agendar: R.agendar, cancelar: R.cancelar, aoMudar: (e, a) => mudancas.push(e + ':' + a) });

assert.strictEqual(m.estado(), 'fechado');
m.abrir(); assert.strictEqual(m.estado(), 'abrindo');
R.avancar(260); assert.strictEqual(m.estado(), 'aberto');

// Sair da borda fecha só depois do atraso; voltar a tempo cancela.
m.agendarFechar(); R.avancar(200); m.cancelarFechar(); R.avancar(500);
assert.strictEqual(m.estado(), 'aberto');
m.agendarFechar(); R.avancar(330); assert.strictEqual(m.estado(), 'fechando');
R.avancar(260); assert.strictEqual(m.estado(), 'fechado');

// Voltar durante o fechamento reabre sem piscar.
m.abrir(); R.avancar(260); m.fechar(true); m.cancelarFechar(); assert.strictEqual(m.estado(), 'abrindo');
R.avancar(260);

// Fixado não fecha ao sair do mouse; ao desafixar, agenda o fechamento.
m.fixar(true); m.agendarFechar(); R.avancar(1000); assert.strictEqual(m.estado(), 'aberto');
m.fixar(false); R.avancar(330); R.avancar(260); assert.strictEqual(m.estado(), 'fechado');

// Alternar (Ctrl+B).
m.alternar(); R.avancar(260); assert.strictEqual(m.estado(), 'aberto');
m.alternar(); R.avancar(260); assert.strictEqual(m.estado(), 'fechado');
console.log('navegação: todos os testes passaram');
