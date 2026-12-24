// LunderCode One — melhorias de navegação e usabilidade (desktop e celular).
// Barra de abas (celular), trilho de ícones (desktop), seções recolhíveis nas páginas longas,
// estados de erro com "tentar de novo" e pequenos ajustes de texto.
(function () {
  'use strict';
  var $ = function (s, r) { return (r || document).querySelector(s); };
  var $$ = function (s, r) { return Array.prototype.slice.call((r || document).querySelectorAll(s)); };
  var celular = window.matchMedia('(max-width: 900px)');

  // ---------- 1. atalhos rápidos: trilho (desktop) e barra de abas (celular) ----------
  function ir(destino) {
    if (destino === '@menu') { var m = $('#btn-menu'); if (m) m.click(); return; }
    var b = $('#menu nav button[data-pag="' + destino + '"]');
    if (b) b.click();
  }
  function marcar() {
    var at = $('#conteudo-principal > .pag.ativa');
    var id = at ? at.id.replace(/^pag-/, '') : '';
    $$('[data-ir]').forEach(function (b) {
      var on = b.dataset.ir === id;
      b.classList.toggle('ativa', on);
      if (on) b.setAttribute('aria-current', 'page'); else b.removeAttribute('aria-current');
    });
  }
  $$('[data-ir]').forEach(function (b) { b.addEventListener('click', function () { ir(b.dataset.ir); }); });
  var main = $('#conteudo-principal');
  if (main && window.MutationObserver) {
    new MutationObserver(marcar).observe(main, { attributes: true, attributeFilter: ['class'], subtree: true });
  }
  marcar();

  // teclado virtual aberto: a barra de abas sai do caminho (a altura da janela encolhe bastante)
  (function () {
    var largura = window.innerWidth, maxAltura = window.innerHeight;
    function checar() {
      var vv = window.visualViewport, h = vv ? vv.height : window.innerHeight;
      if (window.innerWidth !== largura) { largura = window.innerWidth; maxAltura = Math.max(h, window.innerHeight); }
      if (h > maxAltura) maxAltura = h;
      document.documentElement.classList.toggle('teclado', celular.matches && h < maxAltura * 0.75);
    }
    window.addEventListener('resize', checar);
    if (window.visualViewport) window.visualViewport.addEventListener('resize', checar);
  })();

  // ---------- 2. cartões recolhíveis nas páginas longas (só aparece no celular) ----------
  var PAGINAS = ['laboratorio', 'empresa', 'holo', 'tradutor', 'brain', 'mente'];
  function alternar(card, h) {
    var r = card.classList.toggle('recolhido');
    h.setAttribute('aria-expanded', String(!r));
  }
  function preparar() {
    PAGINAS.forEach(function (id) {
      var pag = $('#pag-' + id);
      if (!pag || pag.dataset.recolhivel) return;
      var cards = $$('.cartao', pag).filter(function (c) { return c.querySelector(':scope > h3'); });
      if (cards.length < 2) return;
      pag.dataset.recolhivel = '1';
      cards.forEach(function (c, i) {
        var h = c.querySelector(':scope > h3');
        c.classList.add('recolhivel');
        h.setAttribute('role', 'button'); h.tabIndex = 0;
        h.addEventListener('click', function () { alternar(c, h); });
        h.addEventListener('keydown', function (e) { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); alternar(c, h); } });
        if (i > 0 && celular.matches) c.classList.add('recolhido');
        h.setAttribute('aria-expanded', String(!c.classList.contains('recolhido')));
      });
    });
  }
  preparar();
  if (celular.addEventListener) {
    celular.addEventListener('change', function (e) {
      if (!e.matches) return;
      $$('#conteudo-principal [data-recolhivel] .recolhivel').forEach(function (c, i, todos) {
        var pag = c.closest('[data-recolhivel]');
        var primeiro = $$('.recolhivel', pag)[0];
        if (c !== primeiro) { c.classList.add('recolhido'); var h = c.querySelector(':scope > h3'); if (h) h.setAttribute('aria-expanded', 'false'); }
      });
    });
  }

  // ---------- 3. textos mais curtos no toque ----------
  if (window.matchMedia('(pointer: coarse)').matches) {
    var txt = $('#txt');
    if (txt && /Enter envia/.test(txt.placeholder)) txt.placeholder = 'Converse com a LunderCode One…';
  }
  // dica de atalho clicável, com teclas desenhadas
  var meta = $('#pag-chat .composer-meta');
  if (meta) {
    $$('span, a, div', meta).forEach(function (n) {
      if (n.children.length === 0 && /Ctrl\+K/.test(n.textContent)) {
        var b = document.createElement('button');
        b.type = 'button'; b.className = 'dica-atalho'; b.title = 'Abrir a paleta de comandos';
        b.innerHTML = '<kbd>Ctrl</kbd><kbd>K</kbd><span>comandos</span>';
        b.addEventListener('click', function () { var c = $('#btn-comandos'); if (c) c.click(); });
        n.replaceWith(b);
      }
    });
  }

  // ---------- 4. erros com explicação curta e botão "tentar de novo" ----------
  function ligarErros() {
    var painel = $('#mente-painel');
    if (painel) {
      var e = $('.mente-erro:not([data-tentar])', painel);
      if (e) {
        e.dataset.tentar = '1'; e.classList.add('estado-erro');
        var b = document.createElement('button');
        b.type = 'button'; b.className = 'hud sec tentar-de-novo'; b.textContent = 'Tentar de novo';
        b.addEventListener('click', function () { var a = $('#mente-atualizar'); if (a) a.click(); });
        e.appendChild(b);
      }
    }
    var lab = $('#lab-status');
    if (lab) lab.classList.toggle('estado-erro', /^Sem resposta/i.test(lab.textContent || ''));
  }
  if (main && window.MutationObserver) {
    new MutationObserver(ligarErros).observe(main, { childList: true, subtree: true, characterData: true });
  }
  ligarErros();
})();
