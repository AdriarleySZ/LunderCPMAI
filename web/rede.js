// LunderCode — conexão com o programa. Se o navegador perder a conexão por um instante (janela minimizada, PC dormindo,
// economia de energia), tenta de novo sozinho em vez de mostrar "Failed to fetch". Se o programa foi reiniciado
// (o código de acesso mudou), recarrega a página uma vez para pegar o código novo.
(function () {
  'use strict';
  const nativo = window.fetch.bind(window);
  const espera = (ms) => new Promise((r) => setTimeout(r, ms));
  const MSG = 'A LunderCode perdeu a conexão com o programa. Se continuar, feche e abra a LunderCode de novo.';
  window.fetch = async function (entrada, opcoes) {
    const url = typeof entrada === 'string' ? entrada : (entrada && entrada.url) || '';
    if (!url.startsWith('/api/')) return nativo(entrada, opcoes);
    const get = !opcoes || !opcoes.method || String(opcoes.method).toUpperCase() === 'GET';
    const esperas = get ? [400, 1200, 2500] : [500];   // pedidos que gravam algo (POST) só repetem uma vez
    for (let i = 0; ; i++) {
      try {
        const r = await nativo(entrada, opcoes);
        if (r.status === 401) {   // código de acesso velho: a LunderCode foi reiniciada
          try {
            if (!sessionStorage.getItem('lundercode-recarregou')) { sessionStorage.setItem('lundercode-recarregou', '1'); location.reload(); }
          } catch (e) { /* sem sessionStorage */ }
        } else {
          try { sessionStorage.removeItem('lundercode-recarregou'); } catch (e) { /* ok */ }
        }
        return r;
      } catch (e) {
        if (e && e.name === 'AbortError') throw e;
        if (i >= esperas.length || (opcoes && opcoes.signal && opcoes.signal.aborted)) throw new Error(MSG);
        await espera(esperas[i]);
      }
    }
  };
})();
