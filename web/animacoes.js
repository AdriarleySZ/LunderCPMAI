/* Animações do HUD com anime.js 4 (carregado de /vendor/anime.js). Sem a biblioteca ou com "reduzir movimento" ligado, não faz nada. */
(function () {
  'use strict';
  const A = window.anime;
  if (!A || !A.animate || !A.stagger) return;
  try { if (matchMedia('(prefers-reduced-motion: reduce)').matches) return; } catch (e) { /* segue */ }
  const { animate, stagger } = A;

  function entrar(pag) {
    try {
      const alvos = pag.querySelectorAll('.wid, .cartao, .card, h2, h3, .linha');
      if (!alvos.length) return;
      animate(Array.from(alvos).slice(0, 24), { opacity: [0, 1], y: [10, 0], duration: 380, delay: stagger(28), ease: 'outCubic' });
    } catch (e) { /* animação nunca pode quebrar a tela */ }
  }

  new MutationObserver((lista) => {
    for (const m of lista) {
      const el = m.target;
      if (m.attributeName === 'class' && el.classList && el.classList.contains('pag') && el.classList.contains('ativa')) entrar(el);
    }
  }).observe(document.body, { subtree: true, attributes: true, attributeFilter: ['class'] });

  // botões "afundam" um pouquinho ao clicar
  document.addEventListener('pointerdown', (e) => {
    const b = e.target.closest && e.target.closest('button.hud');
    if (!b) return;
    try { animate(b, { scale: [1, 0.95, 1], duration: 220, ease: 'outQuad' }); } catch (x) { /* ignora */ }
  }, true);

  window.LunderCodeAnimar = { entrar };
})();
