// LunderCode — extras: modo economia, aviso de conexão com "tentar de novo", esqueleto de carregamento,
// gestos no celular (arrastar da borda) e teclado no carrossel.
(function () {
  'use strict';
  var $ = function (s, r) { return (r || document).querySelector(s); };
  var root = document.documentElement;
  function el(t, c, h) { var e = document.createElement(t); if (c) e.className = c; if (h != null) e.innerHTML = h; return e; }

  // ---------- modo economia ----------
  // Liga sozinho se o aparelho pede economia de dados ou "reduzir movimento"; a escolha manual vale mais.
  var KEY = 'lundercode_eco', btn = $('#btnEco');
  var auto = !!((navigator.connection && navigator.connection.saveData) || (window.matchMedia && matchMedia('(prefers-reduced-motion: reduce)').matches));
  var eco;
  try { var v = localStorage.getItem(KEY); eco = v === null ? auto : v === '1'; } catch (e) { eco = auto; }
  function aplicar(on, salvar) {
    eco = !!on; root.classList.toggle('eco', eco);
    if (btn) { btn.setAttribute('aria-pressed', eco ? 'true' : 'false'); btn.textContent = 'Modo economia: ' + (eco ? 'ligado' : 'desligado'); }
    window.dispatchEvent(new CustomEvent('lundercode-eco', { detail: { eco: eco } }));
    if (salvar) { try { localStorage.setItem(KEY, eco ? '1' : '0'); } catch (e) { /* sem storage */ } }
  }
  if (btn) btn.addEventListener('click', function () { aplicar(!eco, true); });
  aplicar(eco, false);

  // ---------- aviso de conexão (erro de rede / servidor) ----------
  var aviso = null, falhas = 0, tFalha = 0;
  function mostrar() {
    if (!aviso) {
      aviso = el('div', 'aviso-rede', '<span>Sem resposta do núcleo local.</span><button type="button" class="ar-tentar">Tentar de novo</button><button type="button" class="ar-fechar" aria-label="Fechar aviso">×</button>');
      aviso.setAttribute('role', 'alert'); document.body.appendChild(aviso);
      $('.ar-fechar', aviso).addEventListener('click', esconder);
      $('.ar-tentar', aviso).addEventListener('click', function () {
        var b = this; b.disabled = true; b.textContent = 'Tentando…';
        fetch('/', { cache: 'no-store' }).then(function (r) {
          if (!r.ok) throw new Error('http ' + r.status);
          esconder(); window.dispatchEvent(new CustomEvent('lundercode-retry')); location.reload();
        }).catch(function () { b.disabled = false; b.textContent = 'Tentar de novo'; aviso.classList.remove('treme'); void aviso.offsetWidth; aviso.classList.add('treme'); });
      });
    }
    aviso.hidden = false; requestAnimationFrame(function () { aviso.classList.add('ativo'); });
  }
  function esconder() { falhas = 0; if (aviso) { aviso.classList.remove('ativo'); aviso.hidden = true; } }
  function falhou(grave) {
    var agora = Date.now(); if (agora - tFalha > 12000) falhas = 0; tFalha = agora;
    falhas += grave ? 2 : 1; if (falhas >= 2) mostrar();
  }
  if (window.fetch) {
    var original = window.fetch.bind(window);
    window.fetch = function (entrada, opc) {
      var url = typeof entrada === 'string' ? entrada : (entrada && entrada.url) || '';
      var local = url.charAt(0) === '/' || url.indexOf(location.origin) === 0;
      return original(entrada, opc).then(function (r) {
        if (local && r.status >= 500) falhou(false); else if (local && r.ok && aviso && !aviso.hidden) esconder();
        return r;
      }, function (err) { if (local && !(err && err.name === 'AbortError')) falhou(true); throw err; });
    };
  }
  window.addEventListener('offline', function () { falhas = 2; mostrar(); });
  window.addEventListener('online', function () { if (aviso && !aviso.hidden) esconder(); });

  // ---------- esqueleto: textos "Carregando…" ganham brilho animado até serem trocados ----------
  var marcados = new Set(), RX = /^\s*carregando/i;
  function checar(n) {
    if (n && n.nodeType === 3) n = n.parentElement;
    if (!n || n.nodeType !== 1 || n.children.length) return;
    var t = n.textContent || '';
    if (t.length < 60 && RX.test(t)) { n.classList.add('esqueleto-txt'); marcados.add(n); }
  }
  new MutationObserver(function (lista) {
    lista.forEach(function (m) {
      if (m.type === 'characterData') checar(m.target);
      else m.addedNodes.forEach(function (n) { if (n.nodeType === 1) { checar(n); n.querySelectorAll && n.querySelectorAll('p,span,div,small,li').forEach(checar); } else checar(n); });
    });
    marcados.forEach(function (n) { if (!n.isConnected || !RX.test(n.textContent || '')) { n.classList.remove('esqueleto-txt'); marcados.delete(n); } });
  }).observe(document.body, { childList: true, subtree: true, characterData: true });

  // ---------- gestos no celular: arrastar da borda esquerda abre o menu, arrastar para a esquerda fecha ----------
  var menu = $('#menu'), x0 = 0, y0 = 0, modo = '', feito = false;
  function aberto() { return menu && menu.classList.contains('aberto'); }
  document.addEventListener('touchstart', function (e) {
    var t = e.touches[0]; x0 = t.clientX; y0 = t.clientY; feito = false;
    modo = !aberto() && x0 < 24 ? 'abrir' : (aberto() && menu.contains(e.target) ? 'fechar' : '');
  }, { passive: true });
  document.addEventListener('touchmove', function (e) {
    if (!modo || feito) return; var t = e.touches[0], dx = t.clientX - x0, dy = Math.abs(t.clientY - y0);
    if (dy > 60) { modo = ''; return; }
    if (modo === 'abrir' && dx > 56) { feito = true; var b = $('#btn-menu'); if (b && !aberto()) b.click(); }
    else if (modo === 'fechar' && dx < -70) { feito = true; var f = $('#menu .dock-cabeca button:last-child'); if (f && aberto()) f.click(); }
  }, { passive: true });
})();

// Ao trocar de aba, a nova página sempre abre no topo (antes herdava a rolagem da aba anterior).
(function () {
  'use strict';
  var main = document.getElementById('conteudo-principal');
  if (!main || !window.MutationObserver) return;
  new MutationObserver(function (lista) {
    for (var i = 0; i < lista.length; i++) {
      var el = lista[i].target;
      if (el.classList && el.classList.contains('pag') && el.classList.contains('ativa') && !(lista[i].oldValue || '').split(/\s+/).includes('ativa')) {
        main.scrollTop = 0; el.scrollTop = 0; window.scrollTo(0, 0);
        break;
      }
    }
  }).observe(main, { attributes: true, attributeFilter: ['class'], attributeOldValue: true, subtree: true });
})();
