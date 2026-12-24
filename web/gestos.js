// LunderCode - gestos compartilhados entre o celular (MediaPipe) e o PC.
// A detecção física roda no celular; o PC só recebe x/y, pinça e palma aberta.
// Este arquivo é UMD para poder ser testado no Node sem navegador.
(function (raiz, fabrica) {
  const api = fabrica();
  if (typeof module === "object" && module.exports) module.exports = api;
  if (raiz) raiz.LCGestos = api;
})(typeof globalThis !== "undefined" ? globalThis : this, function () {
  'use strict';

  const LIMIAR_PINCA = 0.34;      // distância polegar-indicador / tamanho da palma
  const MIN_ABERTA = 3;           // dedos estendidos para considerar a palma aberta

  function limitar(n, a, b) {
    return Math.max(a, Math.min(b, n));
  }

  function distancia(a, b) {
    if (!a || !b) return Infinity;
    const dx = (a.x || 0) - (b.x || 0);
    const dy = (a.y || 0) - (b.y || 0);
    return Math.sqrt(dx * dx + dy * dy);
  }

  function tamanhoPalma(p) {
    const d = distancia(p[0], p[9]);
    return Math.max(d, 0.04);
  }

  function dedoEstendido(p, ponta, junta) {
    if (!p[ponta] || !p[junta] || !p[0]) return false;
    return distancia(p[ponta], p[0]) > distancia(p[junta], p[0]) * 1.12;
  }

  function detectarGesto(pontos) {
    if (!Array.isArray(pontos) || pontos.length < 21) {
      return { x: 0.5, y: 0.5, pinca: false, aberta: false, punho: false, doisDedos: false, rolar: false, confianca: 0 };
    }
    const palma = tamanhoPalma(pontos);
    const razaoPinca = distancia(pontos[4], pontos[8]) / palma;
    const pinca = razaoPinca < LIMIAR_PINCA;
    const indicador = dedoEstendido(pontos, 8, 6);
    const medio = dedoEstendido(pontos, 12, 10);
    const anelar = dedoEstendido(pontos, 16, 14);
    const mindinho = dedoEstendido(pontos, 20, 18);
    const estendidos = [indicador, medio, anelar, mindinho].filter(Boolean).length;
    const aberta = !pinca && estendidos >= MIN_ABERTA;
    // gesto de rolagem, separado do arrastar com pinça: punho fechado (0 dedos) ou só
    // indicador+médio esticados (o clássico "dois dedos" de rolar numa tela).
    const punho = !pinca && estendidos === 0;
    const doisDedos = !pinca && indicador && medio && !anelar && !mindinho;
    const rolar = punho || doisDedos;
    // centro da palma: média entre punho e base do dedo médio
    const x = limitar(((pontos[0].x || 0) + (pontos[9].x || 0)) / 2, 0, 1);
    const y = limitar(((pontos[0].y || 0) + (pontos[9].y || 0)) / 2, 0, 1);
    return {
      x: Math.round(x * 10000) / 10000,
      y: Math.round(y * 10000) / 10000,
      pinca: !!pinca,
      aberta: !!aberta,
      punho: !!punho,
      doisDedos: !!doisDedos,
      rolar: !!rolar,
      confianca: pinca || aberta || rolar ? 1 : 0.6,
    };
  }

  function indicePorX(x, total) {
    const n = Math.max(1, Number(total) || 1);
    const i = Math.floor(limitar(Number(x) || 0, 0, 0.999999) * n);
    return limitar(i, 0, n - 1);
  }

  function novoEstado() {
    return {
      selecionado: 0,
      hover: 0,
      pausado: false,
      pincaInicio: 0,
      pincaAlvo: -1,
      pincaConsumida: false,
      ultimoDisparo: 0,
      ultimoX: null,
      ultimoTempo: 0,
      ultimoSwipe: 0,
    };
  }

  function opcoesPadrao(extra) {
    return Object.assign({
      holdMs: 420,
      swipeLimiar: 0.17,
      swipeJanelaMs: 450,
      swipeCooldownMs: 750,
      staleMs: 1200,
      total: 1,
      pausaMs: 200,
    }, extra || {});
  }

  // Retorna { estado, acao, indice, pausado, progresso }.
  // acao: null | "selecionar" | "proximo" | "anterior" | "pausado".
  function passo(anterior, mao, agora, extra) {
    const op = opcoesPadrao(extra);
    const estado = Object.assign(novoEstado(), anterior || {});
    const t = Number(agora) || 0;
    const total = Math.max(1, Number(op.total) || 1);

    const semMao = !mao || mao.ativa === false ||
      (typeof mao.ts === "number" && t > 0 && (t - mao.ts * 1000) > op.staleMs);
    if (semMao) {
      const acabouDePausar = !estado.pausado;
      estado.pausado = true;
      estado.pincaInicio = 0;
      estado.pincaAlvo = -1;
      estado.pincaConsumida = false;
      estado.progresso = 0;
      return { estado: estado, acao: acabouDePausar ? 'pausado' : null, indice: estado.selecionado, pausado: true, progresso: 0 };
    }
    estado.pausado = false;

    const x = limitar(Number(mao.x) || 0, 0, 1);
    const y = limitar(Number(mao.y) || 0, 0, 1);
    const hover = indicePorX(x, total);
    estado.hover = hover;
    if (!estado.pincaInicio) estado.selecionado = hover;
    if (estado.selecionado >= total) estado.selecionado = total - 1;

    let acao = null;
    let progresso = 0;
    const pinca = !!mao.pinca;

    if (pinca) {
      if (!estado.pincaInicio) {
        estado.pincaInicio = t;
        estado.pincaAlvo = estado.selecionado;
        estado.pincaConsumida = false;
      } else if (estado.pincaAlvo !== hover) {
        // a mão saiu de cima do painel durante a pinça: cancela em vez de abrir outro
        estado.pincaInicio = 0;
        estado.pincaAlvo = -1;
        estado.pincaConsumida = false;
      }
      if (estado.pincaInicio && !estado.pincaConsumida) {
        progresso = limitar((t - estado.pincaInicio) / Math.max(1, op.holdMs), 0, 1);
        if (progresso >= 1 && t - estado.ultimoDisparo >= 800) {
          acao = 'selecionar';
          estado.selecionado = estado.pincaAlvo;
          estado.ultimoDisparo = t;
          estado.pincaConsumida = true;
        }
      }
    } else {
      estado.pincaInicio = 0;
      estado.pincaAlvo = -1;
      estado.pincaConsumida = false;
    }

    if (!pinca && !acao && estado.ultimoX !== null) {
      const dt = t - estado.ultimoTempo;
      const dx = x - estado.ultimoX;
      if (dt > 0 && dt <= op.swipeJanelaMs && Math.abs(dx) >= op.swipeLimiar &&
          t - estado.ultimoSwipe >= op.swipeCooldownMs) {
        acao = dx > 0 ? 'proximo' : 'anterior';
        estado.selecionado = (estado.selecionado + (dx > 0 ? 1 : -1) + total) % total;
        estado.ultimoSwipe = t;
      }
    }
    estado.ultimoX = x;
    estado.ultimoTempo = t;
    return { estado: estado, acao: acao, indice: estado.selecionado, pausado: false, progresso: progresso, hover: hover, x: x, y: y };
  }

  function cancelar(estado) {
    const novo = Object.assign(novoEstado(), estado || {});
    novo.pincaInicio = 0;
    novo.pincaAlvo = -1;
    novo.pincaConsumida = false;
    novo.progresso = 0;
    return novo;
  }

  return {
    detectarGesto: detectarGesto,
    indicePorX: indicePorX,
    novoEstado: novoEstado,
    passo: passo,
    cancelar: cancelar,
    LIMIAR_PINCA: LIMIAR_PINCA,
  };
});
