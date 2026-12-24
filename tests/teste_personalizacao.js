// Personalização visual (fundo, ORB, caixa de texto): roda web/fundo.js de verdade com um DOM mínimo.
// Confere o comportamento: o que o usuário muda vira estilo/paleta na hora, é salvo, volta ao abrir e restaura o padrão.
const assert = require('assert');
const fs = require('fs');
const path = require('path');
const vm = require('vm');
const Nucleo = require('../web/nucleo.js');

class El {
  constructor(sel) { this.sel = sel; this.value = ''; this.checked = false; this.hidden = false; this.style = { props: {}, setProperty(k, v) { this.props[k] = v; }, removeProperty(k) { delete this.props[k]; } };
    this.ouvintes = {}; this.cls = new Set(); this.children = []; this.attrs = {}; this.textContent = '';
    const self = this; this.classList = { add(c) { self.cls.add(c); }, remove(c) { self.cls.delete(c); }, toggle(c, on) { (on === undefined ? !self.cls.has(c) : on) ? self.cls.add(c) : self.cls.delete(c); }, contains(c) { return self.cls.has(c); } }; }
  addEventListener(t, f) { (this.ouvintes[t] = this.ouvintes[t] || []).push(f); }
  disparar(t) { (this.ouvintes[t] || []).forEach((f) => f({ target: this, key: '' })); }
  setAttribute(k, v) { this.attrs[k] = v; } getAttribute(k) { return this.attrs[k]; }
  appendChild(c) { this.children.push(c); return c; } insertBefore(c) { this.children.unshift(c); return c; }
  getContext() { return { fillStyle: '', fillRect() {}, getImageData: () => ({ data: [13, 27, 42, 255] }) }; }
  remove() { this.removido = true; } contains() { return false; } closest() { return null; } focus() {} click() {}
  set innerHTML(v) { this._html = v; } get innerHTML() { return this._html; }
}

function abrir(armazenado) {
  const ids = {}, estilos = [];
  const doc = {
    readyState: 'complete', hidden: false, documentElement: new El('html'), body: new El('body'), head: new El('head'),
    querySelector(s) { return s === '#pers-caixa' ? (estilos.find((e) => !e.removido) || null) : (ids[s] = ids[s] || new El(s)); },
    createElement(t) { const e = new El(t); if (t === 'style') estilos.push(e); return e; },
    addEventListener() {},
  };
  doc.head.appendChild = (e) => { doc.head.children.push(e); return e; };
  const store = armazenado || {};
  const win = { LunderCodeNucleo: Nucleo, document: doc, matchMedia: () => ({ matches: false }) };
  const ctx = vm.createContext({ window: win, document: doc, localStorage: { getItem: (k) => (k in store ? store[k] : null), setItem: (k, v) => { store[k] = String(v); } },
    indexedDB: undefined, URL: { createObjectURL() {}, revokeObjectURL() {} }, MutationObserver: undefined, setTimeout, console, Image: function () {} });
  vm.runInContext(fs.readFileSync(path.join(__dirname, '../web/fundo.js'), 'utf8'), ctx);
  return { doc, ids, estilos, store, win, css: () => (estilos.find((e) => !e.removido) || {}).textContent || '' };
}
const digitar = (A, id, valor) => { const el = A.ids['#' + id]; el.value = valor; el.disparar('input'); };
const abrirPainel = (A) => { A.ids['#btn-fundo'] = A.ids['#btn-fundo'] || new El('#btn-fundo'); A.ids['#btn-fundo'].disparar('click'); };

// 1) Sem personalização: nada é injetado e o ORB segue a paleta original.
let A = abrir();
assert.strictEqual(A.css(), '');
assert.deepStrictEqual(Nucleo.personalizar({}).cor, null);

// 2) Painel aberto: mudar cor/brilho do ORB vale na hora e fica salvo.
A = abrir(); abrirPainel(A);
digitar(A, 'fp-orb-cor', '#ff8800');
let orb = JSON.parse(A.store.lundercode_fundo_cfg).orb;
assert.strictEqual(orb.cor, '#ff8800');
A.ids['#fp-orb-brilho'].value = '150'; A.ids['#fp-orb-brilho'].disparar('input');
A.ids['#fp-orb-intensidade'].value = '180'; A.ids['#fp-orb-intensidade'].disparar('input');
assert.deepStrictEqual(Nucleo.personalizar({ cor: '#ff8800', brilho: 1.5, intensidade: 1.8 }), { cor: [255, 136, 0], base: null, brilho: 1.5, intensidade: 1.8 });
// RGB também vale; texto inválido é marcado e não é aplicado.
digitar(A, 'fp-orb-cor', 'rgb(10, 200, 30)');
assert.strictEqual(JSON.parse(A.store.lundercode_fundo_cfg).orb.cor, 'rgb(10, 200, 30)');
digitar(A, 'fp-orb-cor', 'azulzinho');
assert.ok(A.ids['#fp-orb-cor'].cls.has('invalido'));
assert.strictEqual(JSON.parse(A.store.lundercode_fundo_cfg).orb.cor, 'rgb(10, 200, 30)');

// 3) A geometria e a animação do ORB não dependem da personalização (mesmos pontos e ligações).
const antes = JSON.stringify(Nucleo.gerarPontos(200, 7)), arAntes = JSON.stringify(Nucleo.ligar(Nucleo.gerarPontos(60, 7), 4, 0.5));
Nucleo.personalizar({ cor: '#00ffaa', brilho: 2, intensidade: 2.5 });
assert.strictEqual(JSON.stringify(Nucleo.gerarPontos(200, 7)), antes);
assert.strictEqual(JSON.stringify(Nucleo.ligar(Nucleo.gerarPontos(60, 7), 4, 0.5)), arAntes);
Nucleo.personalizar({});

// 4) Caixa de texto: cada propriedade gera a regra certa, imediatamente.
A = abrir(); abrirPainel(A);
digitar(A, 'fp-orb-cor', '#336699');
digitar(A, 'fp-cx-fundo', '#102030');
A.ids['#fp-cx-transparencia'].value = '40'; A.ids['#fp-cx-transparencia'].disparar('input');
digitar(A, 'fp-cx-borda', '#ff0066');
A.ids['#fp-cx-brilho'].value = '60'; A.ids['#fp-cx-brilho'].disparar('input');
digitar(A, 'fp-cx-texto', '#ffffff');
digitar(A, 'fp-cx-placeholder', 'rgb(120,130,140)');
const css = A.css();
assert.match(css, /#pag-chat \.composer\{[^}]*background:rgba\(16,32,48,0\.6\) !important/);
assert.match(css, /border-color:rgba\(255,0,102,1\) !important/);
assert.match(css, /box-shadow:0 0 \d+px \d+px rgba\(255,0,102,/);
assert.match(css, /#txt\{color:rgba\(255,255,255,1\) !important/);
assert.match(css, /#txt::placeholder\{color:rgba\(120,130,140,1\) !important/);

// 5) Persistência: reabrir o app restaura tudo desde a primeira pintura (sem abrir o painel).
const salvo = A.store;
const B = abrir(salvo);
assert.match(B.css(), /rgba\(16,32,48,0\.6\)/);
assert.deepStrictEqual(JSON.parse(JSON.stringify(Nucleo.personalizacao())), { cor: [51, 102, 153], base: null, brilho: 1, intensidade: 1 }); // ORB já nasce personalizado
const cfgB = B.win.LunderFundo.cfg();
assert.strictEqual(cfgB.caixa.fundo, '#102030');

// 6) Restaurar padrões remove tudo.
abrirPainel(B);
B.ids['#fp-cx-reset'].disparar('click');
assert.strictEqual(B.css(), '');
assert.deepStrictEqual(JSON.parse(B.store.lundercode_fundo_cfg).caixa, { fundo: '', borda: '', transparencia: 0, brilho: 0, texto: '', placeholder: '' });
B.ids['#fp-orb-reset'].disparar('click');
assert.deepStrictEqual(JSON.parse(B.store.lundercode_fundo_cfg).orb, { cor: '', brilho: 100, intensidade: 100 });
assert.deepStrictEqual(JSON.parse(JSON.stringify(Nucleo.personalizacao())), { cor: null, base: null, brilho: 1, intensidade: 1 });

// 7) Configuração antiga (só fundo, sem orb/caixa) continua válida.
const C = abrir({ lundercode_fundo_cfg: JSON.stringify({ ativo: false, cores: true, escurecer: 0.4, paleta: null }) });
assert.strictEqual(C.css(), '');
assert.strictEqual(C.win.LunderFundo.cfg().escurecer, 0.4);
assert.deepStrictEqual(JSON.parse(JSON.stringify(C.win.LunderFundo.cfg().orb)), { cor: '', brilho: 100, intensidade: 100 });


// 8) O app inteiro segue o fundo: matiz/saturação da imagem viram --matiz/--sat (o CSS deriva delas as cores das abas e da caixa) e o ORB usa a cor do fundo.
const pal = { h: 30, s: 0.6, cores: { '--paleta-abismo': 'hsl(30 37% 7.5%)', '--paleta-casco': 'hsl(30 33% 15%)', '--paleta-aco': 'hsl(30 30% 30%)', '--paleta-nevoa': 'hsl(30 48% 66%)', '--paleta-luar': 'hsl(30 14% 89%)' } };
const D = abrir({ lundercode_fundo_cfg: JSON.stringify({ ativo: true, cores: true, escurecer: 0.5, paleta: pal }) });
assert.strictEqual(D.doc.documentElement.style.props['--matiz'], '30');
assert.strictEqual(D.doc.documentElement.style.props['--sat'], '2.60');                      // 0.6/0.18 limitado a 2.6
assert.strictEqual(D.doc.documentElement.style.props['--paleta-nevoa'], 'hsl(30 48% 66%)');
const baseOrb = JSON.parse(JSON.stringify(Nucleo.personalizacao())).base;
assert.ok(baseOrb && baseOrb[0] > baseOrb[2], 'ORB laranja quando o fundo é laranja: ' + baseOrb);   // vermelho > azul
// sem imagem: tudo volta ao padrão
const E = abrir({ lundercode_fundo_cfg: JSON.stringify({ ativo: false, cores: true, escurecer: 0.5, paleta: null }) });
assert.strictEqual(E.doc.documentElement.style.props['--matiz'], undefined);
assert.strictEqual(JSON.parse(JSON.stringify(Nucleo.personalizacao())).base, null);
// cor própria do ORB convive com a do fundo (a própria tem prioridade no desenho)
const F = abrir({ lundercode_fundo_cfg: JSON.stringify({ ativo: true, cores: true, escurecer: 0.5, paleta: pal, orb: { cor: '#00ff88', brilho: 100, intensidade: 100 } }) });
const pf = JSON.parse(JSON.stringify(Nucleo.personalizacao()));
assert.deepStrictEqual(pf.cor, [0, 255, 136]); assert.ok(pf.base);
Nucleo.personalizar({});

console.log('personalização: todos os testes passaram');
