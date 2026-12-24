// LunderCode — economia de CPU: pausa animações e consultas quando você está parado ou a janela está escondida.
// Expõe window.LUNDERCODE_PAUSADO() e window.LUNDERCODE_ATIVIDADE(); avisa com os eventos "lundercode-pausa" e "lundercode-retomar".
(function () {
  'use strict';
  const raiz = document.documentElement;
  let ultima = Date.now(), ocioso = false, timer = 0;
  window.LUNDERCODE_OCUPADO = false;   // o HUD marca true enquanto a LunderCode pensa/fala (não pausa nesse caso)
  const limite = () => window.LUNDERCODE_LIMITE_OCIOSO || 45000;

  function definir(v) {
    if (v === ocioso) return;
    ocioso = v;
    raiz.classList.toggle('ocioso', v);
    window.dispatchEvent(new CustomEvent(v ? 'lundercode-pausa' : 'lundercode-retomar'));
  }
  function checar() {
    timer = 0;
    if (!ocioso && !document.hidden && !window.LUNDERCODE_OCUPADO && Date.now() - ultima >= limite()) definir(true);
    agendar();
  }
  function agendar() {
    if (timer || ocioso) return;     // ocioso: nada para vigiar; a próxima atividade religa tudo
    timer = setTimeout(checar, Math.max(1000, limite() - (Date.now() - ultima) + 50));
  }
  function atividade() {
    ultima = Date.now();
    if (ocioso) definir(false);
    agendar();
  }
  window.LUNDERCODE_ATIVIDADE = atividade;
  window.LUNDERCODE_PAUSADO = () => document.hidden || ocioso;

  ['pointermove', 'pointerdown', 'keydown', 'wheel', 'touchstart'].forEach((n) => window.addEventListener(n, () => { ultima = Date.now(); if (ocioso) atividade(); }, { passive: true, capture: true }));
  document.addEventListener('visibilitychange', () => {
    window.dispatchEvent(new CustomEvent(document.hidden ? 'lundercode-pausa' : 'lundercode-retomar'));
    if (!document.hidden) atividade();
  });
  agendar();
})();
