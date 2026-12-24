// LunderCode - Cursor holográfico global.
// A mão (câmera frontal do celular) vira um cursor contínuo em QUALQUER aba da LunderCode:
//  - mover a mão  = mover o cursor (com filtro de suavização adaptativo, sem "travadas");
//  - pinça rápida = clique; pinça segurada e arrastada = arrastar (sliders, seleção) ou rolar a página;
// Para controlar o Windows inteiro (fora da LunderCode), ligue "Controlar o mouse do Windows" no Modo Holo.
(function () {
  'use strict';

  const token = () => (window.LUNDERCODE && window.LUNDERCODE.token) || '';
  const H = () => ({ 'Content-Type': 'application/json', 'X-LunderCode-Token': token() });
  let MARGEM_X0 = 0.12, MARGEM_X1 = 0.88, MARGEM_Y0 = 0.12, MARGEM_Y1 = 0.88;  // calibrados por pessoa (ver calibração no celular)
  const INTERVALO_SONDAGEM = 33;  // reserva: só entra em cena se o fluxo contínuo (SSE) cair
  const LIMITE_CLIQUE = 18;       // px: pinça que andou menos que isso é clique (tolerante a tremor)
  const CLIQUE_RAPIDO_MS = 220;   // pinça soltada rápido conta como clique mesmo com um pouco mais de deslocamento
  const LIMITE_CLIQUE_RAPIDO = 32;
  const SEGURAR_DIREITO_MS = 650; // pinça parada e segurada por esse tempo vira clique direito, como no touchscreen
  const GANHO_ROLAGEM = 2.4;      // o gesto de rolar (punho ou dois dedos) move a página mais que 1:1 com a mão

  let ligado = true;
  let sistema = false;
  let ocupado = false;
  let timer = null;
  let fonte = null;             // EventSource do fluxo contínuo
  let sondando = false;         // true só quando caímos de volta para a consulta por fetch
  let cursor = null;
  let botao = null;

  // ---------- filtro One Euro: some o tremor parado, não atrasa o movimento rápido ----------
  function umEuro(minCut, beta) {
    let xAnt = null, dxAnt = 0, tAnt = 0;
    const alfa = (cut, dt) => { const tau = 1 / (2 * Math.PI * cut); return 1 / (1 + tau / dt); };
    return function (x, t) {
      if (xAnt === null) { xAnt = x; tAnt = t; return x; }
      const dt = Math.max(0.001, (t - tAnt) / 1000);
      const dx = (x - xAnt) / dt;
      dxAnt = dxAnt + alfa(1, dt) * (dx - dxAnt);
      const cut = minCut + beta * Math.abs(dxAnt);
      xAnt = xAnt + alfa(cut, dt) * (x - xAnt);
      tAnt = t;
      return xAnt;
    };
  }
  let fx = umEuro(1.2, 0.012), fy = umEuro(1.2, 0.012);
  function reiniciarFiltros() { fx = umEuro(1.2, 0.012); fy = umEuro(1.2, 0.012); }

  const est = { x: 0, y: 0, visivel: false, pinca: false, inicio: null, inicioTs: 0, alvo: null, rolagem: null, ult: null,
    rolagemGesto: false, rolUlt: null };

  function criarCursor() {
    if (cursor) return;
    const st = document.createElement('style');
    st.textContent = `
      #hg-cursor{position:fixed;left:0;top:0;width:26px;height:26px;margin:-13px 0 0 -13px;border-radius:50%;
        border:2px solid #4dd9ff;background:rgba(148, 164, 183,.16);box-shadow:0 0 16px rgba(148, 164, 183,.75);
        z-index:2147483647;pointer-events:none;will-change:transform;transition:width .08s,height .08s,background .08s,margin .08s}
      #hg-cursor.pinca{width:16px;height:16px;margin:-8px 0 0 -8px;background:rgba(89,255,140,.55);border-color:#59ff8c;box-shadow:0 0 18px rgba(89,255,140,.9)}
      #hg-cursor.rolar{border-color:#ffcf4d;background:rgba(255,207,77,.18);box-shadow:0 0 16px rgba(255,207,77,.75)}
      #hg-cursor.segurando{border-color:#ff6b6b;background:rgba(255,107,107,.3);box-shadow:0 0 20px rgba(255,107,107,.9);width:20px;height:20px;margin:-10px 0 0 -10px}
      #hg-cursor[hidden]{display:none}
      #hg-toggle{position:fixed;right:14px;bottom:14px;z-index:2147483646;padding:7px 12px;border-radius:999px;font:600 12px system-ui,sans-serif;
        border:1px solid rgba(148, 164, 183,.55);background:rgba(9, 18, 29,.82);color:#E0E1DD;cursor:pointer;backdrop-filter:blur(6px)}
      #hg-toggle.off{opacity:.55;border-color:rgba(255,255,255,.2);color:#9aa}
      #hg-toggle i{display:inline-block;width:8px;height:8px;border-radius:50%;margin-right:6px;background:#777}
      #hg-toggle.on i{background:#59ff8c;box-shadow:0 0 8px #59ff8c}`;
    document.head.appendChild(st);
    cursor = document.createElement('div');
    cursor.id = 'hg-cursor';
    cursor.hidden = true;
    document.body.appendChild(cursor);
    botao = document.createElement('button');
    botao.id = 'hg-toggle';
    botao.type = 'button';
    botao.title = 'Liga/desliga o cursor da mão em todas as abas';
    botao.addEventListener('click', () => definir(!ligado, true));
    document.body.appendChild(botao);
    pintarBotao(false);
  }

  function pintarBotao(sinal) {
    if (!botao) return;
    botao.className = ligado ? (sinal ? 'on' : '') : 'off';
    botao.innerHTML = '<i></i>' + (ligado ? (sinal ? 'Mão ativa' : 'Mão: aguardando') : 'Mão desligada');
  }

  // ---------- eventos DOM ----------
  function alvoEm(x, y) { return document.elementFromPoint(x, y); }

  function disparar(el, tipo, x, y, extra) {
    if (!el) return;
    const ini = Object.assign({ bubbles: true, cancelable: true, composed: true, view: window,
      clientX: x, clientY: y, screenX: x, screenY: y, button: 0, buttons: 0 }, extra || {});
    try {
      if (tipo.startsWith('pointer')) el.dispatchEvent(new PointerEvent(tipo, Object.assign({ pointerId: 77, pointerType: 'mouse', isPrimary: true }, ini)));
      else el.dispatchEvent(new MouseEvent(tipo, ini));
    } catch (_) { /* elemento removido no meio do gesto */ }
  }

  function rolavel(el) {
    for (let n = el; n && n !== document.body; n = n.parentElement) {
      const s = getComputedStyle(n);
      if (/(auto|scroll)/.test(s.overflowY) && n.scrollHeight > n.clientHeight + 2) return n;
    }
    return document.scrollingElement || document.documentElement;
  }

  function interativo(el) {
    return !!(el && el.closest && el.closest('button,a,input,select,textarea,summary,label,[role=button],[role=tab],.holo-cartao,.xterm,canvas,[contenteditable]'));
  }

  function pinçaIniciou(x, y) {
    const el = alvoEm(x, y);
    est.alvo = el;
    est.inicio = { x, y };
    est.inicioTs = performance.now();
    est.ult = { x, y };
    // o arrastar com pinça só rola quando o alvo NÃO é interativo (ex.: texto comum); para rolar de
    // propósito em cima de qualquer coisa (até um editor), use o gesto dedicado — ver pinçaRolou.
    est.rolagem = interativo(el) ? null : rolavel(el);
    disparar(el, 'pointerdown', x, y, { buttons: 1 });
    disparar(el, 'mousedown', x, y, { buttons: 1 });
    if (el && el.focus && interativo(el)) { try { el.focus({ preventScroll: true }); } catch (_) { /* sem foco */ } }
  }

  function pinçaMoveu(x, y) {
    if (!est.alvo) return;
    if (est.rolagem && est.ult) {
      est.rolagem.scrollTop -= (y - est.ult.y);
      est.rolagem.scrollLeft -= (x - est.ult.x);
    } else {
      disparar(est.alvo, 'pointermove', x, y, { buttons: 1 });
      disparar(est.alvo, 'mousemove', x, y, { buttons: 1 });
    }
    est.ult = { x, y };
    // avisa no cursor quando já segurou parada tempo suficiente para virar clique direito ao soltar
    const paradaAteAgora = est.inicio ? Math.hypot(x - est.inicio.x, y - est.inicio.y) : 0;
    const duracaoAteAgora = est.inicioTs ? performance.now() - est.inicioTs : 0;
    if (cursor) cursor.classList.toggle('segurando', paradaAteAgora < LIMITE_CLIQUE && duracaoAteAgora >= SEGURAR_DIREITO_MS);
  }

  function pinçaSoltou(x, y) {
    const el = alvoEm(x, y) || est.alvo;
    const andou = est.inicio ? Math.hypot(x - est.inicio.x, y - est.inicio.y) : 0;
    const duracao = est.inicioTs ? performance.now() - est.inicioTs : 9999;
    disparar(el, 'pointerup', x, y);
    disparar(el, 'mouseup', x, y);
    const paradoQuieto = andou < LIMITE_CLIQUE;
    // pinça segurada parada (sem quase se mexer) por tempo suficiente = clique direito, como segurar
    // o dedo na tela de um celular; senão, tolerante a tremor: aceita um pouco mais de deslocamento
    // quando a pinça foi rápida (clique de verdade), e o limite normal para o resto.
    if (paradoQuieto && duracao >= SEGURAR_DIREITO_MS && el) {
      disparar(el, 'contextmenu', x, y, { button: 2, buttons: 2 });
    } else if (el && (paradoQuieto || (duracao < CLIQUE_RAPIDO_MS && andou < LIMITE_CLIQUE_RAPIDO))) {
      disparar(el, 'click', x, y);
    }
    if (cursor) cursor.classList.remove('segurando');
    est.alvo = null; est.inicio = null; est.inicioTs = 0; est.rolagem = null; est.ult = null;
  }

  // ---------- gesto dedicado de rolar: punho fechado ou dois dedos, nunca mistura com clicar/arrastar ----------
  function rolarIniciou(x, y) {
    est.rolagemGesto = true;
    est.rolUlt = { x, y };
  }

  function rolarMoveu(x, y) {
    if (!est.rolUlt) { est.rolUlt = { x, y }; return; }
    const alvo = rolavel(alvoEm(x, y));
    if (alvo) {
      alvo.scrollTop -= (y - est.rolUlt.y) * GANHO_ROLAGEM;
      alvo.scrollLeft -= (x - est.rolUlt.x) * GANHO_ROLAGEM;
    }
    est.rolUlt = { x, y };
  }

  function rolarParou() {
    est.rolagemGesto = false;
    est.rolUlt = null;
  }

  let hoverEl = null;
  function pairar(x, y) {
    const el = alvoEm(x, y);
    if (el !== hoverEl) {
      if (hoverEl) { disparar(hoverEl, 'mouseout', x, y); disparar(hoverEl, 'mouseleave', x, y, { bubbles: false }); }
      if (el) { disparar(el, 'mouseover', x, y); disparar(el, 'mouseenter', x, y, { bubbles: false }); }
      hoverEl = el;
    }
    disparar(el, 'mousemove', x, y);
  }

  // ---------- laço principal ----------
  function aplicar(mao) {
    const ativa = !!(mao && mao.ativa);
    pintarBotao(ativa);
    if (!ativa || !ligado || sistema) {          // com o controle do Windows ligado, o mouse real já mostra onde a mão está
      if (est.pinca) pinçaSoltou(est.x, est.y);
      if (est.rolagemGesto) rolarParou();
      est.pinca = false;
      est.visivel = false;
      cursor.hidden = !(ativa && ligado);
      if (!ativa) reiniciarFiltros();
      if (ativa && ligado && sistema) cursor.hidden = true;
      return;
    }
    const agora = performance.now();
    const nx = Math.min(1, Math.max(0, (mao.x - MARGEM_X0) / Math.max(0.05, MARGEM_X1 - MARGEM_X0)));
    const ny = Math.min(1, Math.max(0, (mao.y - MARGEM_Y0) / Math.max(0.05, MARGEM_Y1 - MARGEM_Y0)));
    const x = fx(nx * (window.innerWidth - 1), agora);
    const y = fy(ny * (window.innerHeight - 1), agora);
    est.x = x; est.y = y; est.visivel = true;
    cursor.hidden = false;
    cursor.style.transform = 'translate(' + x.toFixed(1) + 'px,' + y.toFixed(1) + 'px)';
    cursor.classList.toggle('pinca', !!mao.pinca);
    cursor.classList.toggle('rolar', !mao.pinca && !!mao.rolar);
    if (mao.pinca && !est.pinca) { if (est.rolagemGesto) rolarParou(); est.pinca = true; pinçaIniciou(x, y); }
    else if (mao.pinca && est.pinca) pinçaMoveu(x, y);
    else if (!mao.pinca && est.pinca) { est.pinca = false; pinçaSoltou(x, y); }
    else if (mao.rolar) { if (!est.rolagemGesto) rolarIniciou(x, y); else rolarMoveu(x, y); }
    else { if (est.rolagemGesto) rolarParou(); pairar(x, y); }
  }

  // ---------- fluxo contínuo (SSE): o servidor empurra a amostra assim que o celular manda ----------
  function abrirFluxo() {
    if (fonte || !ligado || typeof EventSource === 'undefined') return;
    pararSondagem();
    try {
      fonte = new EventSource('/api/celular/ponteiro/stream?t=' + encodeURIComponent(token()));
    } catch (_) { fonte = null; return iniciarSondagem(); }
    fonte.addEventListener('mao', (ev) => {
      try { aplicar(JSON.parse(ev.data).mao || null); } catch (_) { /* evento malformado: ignora este quadro */ }
    });
    fonte.onerror = () => {
      fecharFluxo();
      if (ligado) {
        iniciarSondagem();                                  // continua funcionando enquanto o fluxo não volta
        setTimeout(() => { if (ligado && !fonte) abrirFluxo(); }, 4000);
      }
    };
  }

  function fecharFluxo() {
    if (fonte) { try { fonte.close(); } catch (_) { /* já fechado */ } fonte = null; }
  }

  // ---------- sondagem por fetch: só entra em cena como reserva, se o SSE não estiver disponível ----------
  async function cicloSondagem() {
    timer = null;
    if (!sondando) return;
    if (!ocupado && ligado && document.visibilityState === 'visible') {
      ocupado = true;
      try {
        const r = await fetch('/api/celular/ponteiro', { headers: H(), cache: 'no-store' });
        if (r.ok) aplicar((await r.json()).mao || null);
      } catch (_) { /* servidor indisponível: tenta de novo */ }
      ocupado = false;
    }
    timer = setTimeout(cicloSondagem, INTERVALO_SONDAGEM);
  }

  function iniciarSondagem() {
    if (sondando) return;
    sondando = true;
    if (!timer) timer = setTimeout(cicloSondagem, INTERVALO_SONDAGEM);
  }

  function pararSondagem() {
    sondando = false;
    if (timer) { clearTimeout(timer); timer = null; }
  }

  async function salvar(chave, valor) {
    try { await fetch('/api/config', { method: 'POST', headers: H(), body: JSON.stringify({ [chave]: valor }) }); } catch (_) { /* sem rede */ }
  }

  function definir(valor, persistir) {
    ligado = !!valor;
    if (!ligado) {
      fecharFluxo();
      pararSondagem();
      if (cursor) { if (est.pinca) pinçaSoltou(est.x, est.y); if (est.rolagemGesto) rolarParou(); est.pinca = false; cursor.hidden = true; }
    } else if (document.visibilityState === 'visible') {
      abrirFluxo();
    }
    pintarBotao(false);
    if (persistir) salvar('holo_global', ligado);
  }

  function aplicarCalibracao(c) {
    const x0 = Number(c.holo_calib_x0), x1 = Number(c.holo_calib_x1);
    const y0 = Number(c.holo_calib_y0), y1 = Number(c.holo_calib_y1);
    if (isFinite(x0) && isFinite(x1) && x1 - x0 >= 0.05) { MARGEM_X0 = x0; MARGEM_X1 = x1; }
    if (isFinite(y0) && isFinite(y1) && y1 - y0 >= 0.05) { MARGEM_Y0 = y0; MARGEM_Y1 = y1; }
  }

  async function iniciar() {
    criarCursor();
    try {
      const r = await fetch('/api/config', { headers: H() });
      const c = await r.json();
      if (typeof c.holo_global === 'boolean') ligado = c.holo_global;
      sistema = !!c.holo_sistema;
      aplicarCalibracao(c);
      const chk = document.getElementById('holo-sistema');
      if (chk) chk.checked = sistema;
      const chg = document.getElementById('holo-global');
      if (chg) chg.checked = ligado;
    } catch (_) { /* usa o padrão */ }
    pintarBotao(false);
    // para de empurrar/sondar com a aba escondida (menos carga no servidor) e retoma ao voltar.
    document.addEventListener('visibilitychange', () => {
      if (!ligado) return;
      if (document.visibilityState === 'visible') abrirFluxo();
      else { fecharFluxo(); pararSondagem(); }
    });
    if (ligado && document.visibilityState === 'visible') abrirFluxo();
  }

  window.LunderCodeHoloGlobal = {
    ativo: () => ligado,
    definir: (v) => definir(v, true),
    sistema: (v) => { sistema = !!v; return salvar('holo_sistema', sistema); },
  };

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', iniciar);
  else iniciar();
})();
