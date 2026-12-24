// Orbe da LunderCode: a arte é SVG estático; este script só troca o estado visual.
// O app principal conversa por window.dona.setState() e por postMessage (HTML de teste).
(function () {
  'use strict';

  var ESTADOS = ['PARADO', 'OUVINDO', 'PENSANDO', 'FALANDO', 'ERRO'];
  var svg = document.querySelector('svg');
  var movimento = window.matchMedia ? window.matchMedia('(prefers-reduced-motion: reduce)') : null;
  var estadoAtual = 'PARADO';

  function normalizar(e) {
    var nome = String(e || 'PARADO').toUpperCase();
    return ESTADOS.indexOf(nome) >= 0 ? nome : 'PARADO';
  }

  function ajustarMovimento() {
    if (!svg || !svg.pauseAnimations) return;
    try {
      if (movimento && movimento.matches) svg.pauseAnimations();
      else svg.unpauseAnimations();
    } catch (e) { /* alguns navegadores antigos não expõem SMIL */ }
  }

  function setEstado(e) {
    estadoAtual = normalizar(e);
    document.body.dataset.estado = estadoAtual;
    document.documentElement.dataset.estado = estadoAtual;
  }

  function setNivel(v) {
    var n = Number(v);
    if (!Number.isFinite(n)) return;
    n = Math.max(0, Math.min(1, n));
    document.documentElement.style.setProperty('--nivel', String(n));
  }

  window.dona = {
    setState: setEstado,
    setNivel: setNivel,
    get estado() { return estadoAtual; }
  };

  window.addEventListener('message', function (ev) {
    var d = ev.data;
    if (!d || typeof d !== 'object') return;
    if (d.lundercodeEstado) setEstado(d.lundercodeEstado);
    if (d.lundercodeNivel !== undefined) setNivel(d.lundercodeNivel);
  });

  if (movimento) {
    if (movimento.addEventListener) movimento.addEventListener('change', ajustarMovimento);
    else if (movimento.addListener) movimento.addListener(ajustarMovimento);
  }
  ajustarMovimento();
  setEstado('PARADO');
})();
