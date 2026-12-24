// LunderCode — HUD: painéis ao vivo, legendas da fala, painel flutuante de texto e "gerenciar HUD".
// Só escuta os eventos da LunderCode (window.LunderCode.on) e lê dados; não mexe na lógica do chat.
(function () {
  'use strict';
  const E = window.LunderCode, U = window.LunderCodeUtil;
  const raiz = document.getElementById('hud');
  if (!E || !raiz) return;
  const $ = (s, r) => (r || document).querySelector(s);
  const $$ = (s, r) => Array.from((r || document).querySelectorAll(s));
  const el = (t, c, x) => { const e = document.createElement(t); if (c) e.className = c; if (x !== undefined) e.textContent = x; return e; };
  const pag = $('#pag-chat');
  const pausado = () => !!(window.LUNDERCODE_PAUSADO && window.LUNDERCODE_PAUSADO());
  const visivel = () => !pausado() && pag.classList.contains('ativa');
  const pad = (n) => String(n).padStart(2, '0');

  // ---------- preferências do HUD ----------
  const PREF = { esq: true, dir: true, leg: true, grade: true, buraco: true, painel: 'auto', orbe: 'anel', leve: 'auto', visual: 'limpo' };
  try { Object.assign(PREF, JSON.parse(localStorage.getItem('lundercode_hud') || '{}')); } catch (e) { /* padrão */ }

  // ---------- fundo: estrelas e poeira (canvas atrás de tudo) ----------
  (function estrelas() {
    const c = document.createElement('canvas'); c.id = 'galaxia'; document.body.insertBefore(c, document.body.firstChild);
    const g = c.getContext('2d'); let W = 0, H = 0, S = [];
    function medir() {
      const d = Math.min(2, window.devicePixelRatio || 1); W = innerWidth; H = innerHeight; c.width = W * d; c.height = H * d; g.setTransform(d, 0, 0, d, 0, 0);
      S = []; const n = Math.round(W * H / 5200);
      for (let i = 0; i < n; i++) S.push({ x: Math.random() * W, y: Math.random() * H, r: Math.random() < .08 ? 1.4 : Math.random() * .9 + .25, f: Math.random() * 6.28, v: .4 + Math.random() * 1.6, d: .015 + Math.random() * .05, az: Math.random() < .35 });
    }
    addEventListener('resize', medir); medir();
    const reduz = matchMedia('(prefers-reduced-motion: reduce)').matches;
    const corEst = { a: '150,190,255', b: '120,170,255' };   // estrelas azuis seguem o tema
    window.addEventListener('lundercode-tema', (ev) => { const r = ev.detail.rot; corEst.a = U.girarRgb([150, 190, 255], r).join(','); corEst.b = U.girarRgb([120, 170, 255], r).join(','); });
    // CPU: 30 quadros por segundo (15 no modo leve) e nada enquanto a janela está escondida ou minimizada.
    // A velocidade é compensada pelo tempo decorrido, então as estrelas não ficam mais lentas.
    let ultimo = 0, agendado = false;
    const intervalo = () => (window.LUNDERCODE_LEVE ? 1000 / 15 : 1000 / 30);
    function agendar() { if (!agendado && !pausado()) { agendado = true; requestAnimationFrame(quadro); } }
    function quadro(ms) {
      agendado = false;
      if (pausado()) return;
      const passou = ultimo ? ms - ultimo : 1000;
      if (passou < intervalo()) { agendar(); return; }
      const k = Math.min(4, passou / 16.67);
      ultimo = ms;
      g.clearRect(0, 0, W, H);
      for (const s of S) {
        const b = .35 + .65 * Math.abs(Math.sin(ms / 1000 * s.v + s.f));
        if (!reduz) { s.x -= s.d * k; s.y += s.d * .35 * k; if (s.x < -2) s.x = W + 2; if (s.y > H + 2) s.y = -2; }
        g.fillStyle = s.az ? 'rgba(' + corEst.a + ',' + (b * .8) + ')' : 'rgba(240,246,255,' + (b * .9) + ')';
        g.beginPath(); g.arc(s.x, s.y, s.r, 0, 6.2832); g.fill();
        if (s.r > 1.3) { g.fillStyle = 'rgba(' + corEst.b + ',' + (b * .12) + ')'; g.beginPath(); g.arc(s.x, s.y, s.r * 4, 0, 6.2832); g.fill(); }
      }
      agendar();
    }
    window.addEventListener('lundercode-retomar', () => { ultimo = 0; agendar(); });
    agendar();
  })();
  const orb = $('#orbe');
  function caminhoOrbe() { return (window.__ORB_URLS && window.__ORB_URLS[PREF.orbe]) || (PREF.orbe === 'esfera' ? '/orb.html' : '/orb-ring.html'); }
  function corOrbe() {
    const cs = getComputedStyle(document.documentElement), c = cs.getPropertyValue('--ciano').trim(), c2 = cs.getPropertyValue('--ciano2').trim();
    try { if (orb.contentWindow.dona.setAccent) orb.contentWindow.dona.setAccent(c, c2); } catch (e) { /* orbe ainda carregando ou em outra origem */ }
    try { orb.contentWindow.postMessage({ lundercodeAcento: c, lundercodeAcento2: c2 }, '*'); } catch (e) { /* sem janela */ }
    if (window.buraco) window.buraco.setAccent(c, c2);
    window.dispatchEvent(new CustomEvent('lundercode-tema', { detail: { rot: parseFloat(cs.getPropertyValue('--rot')) || 0 } }));
  }
  // modo leve: menos partículas e metade dos quadros (bateria, PC fraco ou escolha do usuário)
  let semTomada = false;
  try { if (navigator.getBattery) navigator.getBattery().then((b) => { const f = () => { semTomada = !b.charging && b.level < 0.99; aplicarLeve(); }; f(); b.addEventListener('chargingchange', f); }); } catch (e) { /* sem API de bateria */ }
  // sem placa de vídeo (renderização por software), o desfoque e as animações pesadas custam muita CPU: liga o modo leve sozinho
  const semGpu = (() => {
    try {
      const c = document.createElement('canvas'), gl = c.getContext('webgl') || c.getContext('experimental-webgl');
      if (!gl) return true;
      const x = gl.getExtension('WEBGL_debug_renderer_info');
      const r = x ? String(gl.getParameter(x.UNMASKED_RENDERER_WEBGL)) : '';
      try { const l = gl.getExtension('WEBGL_lose_context'); if (l) l.loseContext(); } catch (e) { /* tanto faz */ }
      return /swiftshader|llvmpipe|software|basic render/i.test(r);
    } catch (e) { return false; }
  })();
  function leveAtivo() { return PREF.leve === 'sim' || PREF.leve === 'minimo' || (PREF.leve === 'auto' && (semTomada || semGpu || (navigator.hardwareConcurrency || 8) <= 4)); }
  function aplicarLeve() {
    const v = leveAtivo(); window.LUNDERCODE_LEVE = v; raiz.classList.toggle('leve', v);
    document.documentElement.classList.toggle('lundercode-leve', v);
    document.documentElement.classList.toggle('lundercode-minimo', PREF.leve === 'minimo');
    if (window.buraco && window.buraco.setLeve) window.buraco.setLeve(v);
    try { orb.contentWindow.postMessage({ lundercodeLeve: v }, '*'); } catch (e) { /* orbe ainda carregando */ }
  }
  orb.addEventListener('load', () => { corOrbe(); aplicarLeve(); });
  E.on('nivel', (v) => {
    try { orb.contentWindow.postMessage({ lundercodeNivel: v }, '*'); } catch (e) { /* orbe ainda carregando */ }
    if (window.buraco && window.buraco.setNivel) window.buraco.setNivel(v);
  });
  E.on('estado', (e) => { if (window.buraco) window.buraco.setState(e); });
  new MutationObserver(corOrbe).observe(document.documentElement, { attributes: true, attributeFilter: ['data-tema'] });
  function aplicarPref(salvar) {
    raiz.classList.toggle('sem-esq', !PREF.esq); raiz.classList.toggle('sem-dir', !PREF.dir);
    raiz.classList.toggle('sem-legenda', !PREF.leg); raiz.classList.toggle('sem-grade', !PREF.grade);
    $('#ph-esq').checked = PREF.esq; $('#ph-dir').checked = PREF.dir; $('#ph-leg').checked = PREF.leg; $('#ph-grade').checked = PREF.grade; $('#ph-buraco').checked = PREF.buraco; raiz.classList.toggle('sem-buraco', !PREF.buraco);
    document.documentElement.classList.toggle('limpo', PREF.visual !== 'hud'); $('#ph-visual').value = PREF.visual;
    $('#ph-painel').value = PREF.painel; $('#ph-orbe').value = PREF.orbe; $('#ph-leve').value = PREF.leve; aplicarLeve();
    const alvo = caminhoOrbe();
    if (orb.getAttribute('src') !== alvo) orb.setAttribute('src', alvo);
    if (salvar) { try { localStorage.setItem('lundercode_hud', JSON.stringify(PREF)); } catch (e) { /* sem armazenamento */ } }
  }
  [['#ph-esq', 'esq'], ['#ph-dir', 'dir'], ['#ph-leg', 'leg'], ['#ph-grade', 'grade'], ['#ph-buraco', 'buraco']].forEach(([s, k]) => $(s).addEventListener('change', (e) => { PREF[k] = e.target.checked; aplicarPref(true); }));
  $('#ph-painel').addEventListener('change', (e) => { PREF.painel = e.target.value; aplicarPref(true); });
  $('#ph-visual').addEventListener('change', (e) => { PREF.visual = e.target.value; aplicarPref(true); });
  $('#ph-leve').addEventListener('change', (e) => { PREF.leve = e.target.value; aplicarPref(true); });
  $('#ph-orbe').addEventListener('change', (e) => { PREF.orbe = e.target.value; aplicarPref(true); });
  $('#btn-gerenciar').addEventListener('click', (e) => { e.stopPropagation(); $('#pop-hud').hidden = !$('#pop-hud').hidden; });
  document.addEventListener('click', (e) => { const p = $('#pop-hud'); if (!p.hidden && !p.contains(e.target)) p.hidden = true; });
  aplicarPref(false);

  // ---------- estado, onda e relógio ----------
  let estadoAtual = 'PARADO';
  E.on('estado', (e) => { estadoAtual = e; raiz.dataset.estado = e; window.LUNDERCODE_OCUPADO = e !== 'PARADO'; if (window.LUNDERCODE_ATIVIDADE) window.LUNDERCODE_ATIVIDADE(); });
  const onda = $('#onda');
  for (let i = 0; i < 52; i++) onda.appendChild(document.createElement('i'));
  let tOnda = 0;
  let ondaParada = false;    // parada, a onda não muda: não mexe no DOM à toa
  setInterval(() => {
    if (!visivel()) return;
    const ativo = estadoAtual !== 'PARADO';
    if (!ativo && ondaParada) return;
    ondaParada = !ativo;
    tOnda += 0.35;
    const amp = estadoAtual === 'FALANDO' ? 15 : estadoAtual === 'PENSANDO' ? 9 : 11;
    Array.from(onda.children).forEach((b, i) => {
      const centro = 1 - Math.abs(i - 25.5) / 26;
      const h = ativo ? 3 + (Math.abs(Math.sin(tOnda + i * 0.55)) * 0.6 + Math.random() * 0.4) * amp * (0.35 + centro) : 2 + centro * 2;
      b.style.height = Math.round(h) + 'px'; b.style.opacity = ativo ? 0.85 : 0.35 + centro * 0.4;
    });
  }, 80);

  function saudacao() { const h = new Date().getHours(); return h < 5 ? 'Boa madrugada' : h < 12 ? 'Bom dia' : h < 18 ? 'Boa tarde' : 'Boa noite'; }
  function tique() {
    if (pausado()) return;
    const d = new Date();
    $('#relogio').textContent = pad(d.getHours()) + ':' + pad(d.getMinutes()) + ':' + pad(d.getSeconds());
    $('#data-hoje').textContent = d.toLocaleDateString('pt-BR', { weekday: 'long', day: 'numeric', month: 'long' });
    const est = E.estado();
    const oc = est && est.core;
    $('#sauda').textContent = saudacao() + (oc && !oc.ok ? ' · LunderCode Core desligado' : '.');
    chips();
  }
  function chips() {
    const est = E.estado(), cfg = E.config() || {};
    const oc = est && est.core;
    const c = $('#hc-core');
    if (c) { c.textContent = oc && oc.ok ? 'CORE · NO AR' : 'CORE · DESLIGADO'; c.className = 'hc ' + (oc && oc.ok ? 'ok' : 'ruim'); }
    const modelo = cfg.chat_modelo || 'AUTOMÁTICO';
    const hm = $('#hc-modelo');
    if (hm) hm.textContent = 'MODELO · ' + String(modelo).toUpperCase();
    const v = $('#hc-voz'); v.textContent = 'VOZ · ' + (cfg.voz_ligada ? 'ON' : 'OFF'); v.className = 'hc' + (cfg.voz_ligada ? ' ok' : '');
  }
  // clique no chip VOZ: liga/desliga e já fala uma frase de teste
  async function alternarVoz() {
    const cfg = E.config() || {}, liga = !cfg.voz_ligada;
    try { await E.api('/api/config', { voz_ligada: liga }); cfg.voz_ligada = liga; } catch (e) { E.toast('Não consegui mudar a voz: ' + e.message, 5000); return; }
    chips(); log('Voz ' + (liga ? 'ligada' : 'desligada'), 'VOZ', liga ? 'ok' : 'am');
    if (liga && E.falar) E.falar('Olá, eu sou a LunderCode. Estou falando com você.');
  }
  const chipVoz = $('#hc-voz');
  chipVoz.addEventListener('click', alternarVoz);
  chipVoz.addEventListener('keydown', (e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); alternarVoz(); } });
  tique(); setInterval(tique, 1000);

  // ---------- registro ----------
  const registro = [];
  function log(texto, pill, cor) {
    const d = new Date();
    registro.unshift({ h: pad(d.getHours()) + ':' + pad(d.getMinutes()), texto, pill: pill || 'INFO', cor: cor || '' });
    registro.length = Math.min(registro.length, 25);
    const box = $('#w-log'); box.textContent = '';
    registro.slice(0, 12).forEach((r) => {
      const it = el('div', 'it'); it.append(el('span', 'h', r.h), el('span', 'pill ' + r.cor, r.pill), el('span', '', r.texto));
      box.appendChild(it);
    });
  }
  log('HUD iniciado', 'OK');

  // ---------- painéis ----------
  function linhas(tabela, itens) {
    tabela.textContent = '';
    itens.forEach(([k, v, cor]) => { const tr = document.createElement('tr'); tr.append(el('td', '', k), el('td', cor || '', v)); tabela.appendChild(tr); });
  }
  function desenharWidgets() {
    const est = E.estado(), cfg = E.config() || {};
    if (!est) return;
    const oc = est.core || {}, d = est.diagnostico || {};
    const tag = $('#w-oc-tag');
    if (tag) tag.textContent = oc.ok ? 'ONLINE' : 'OFFLINE';
    const tabela = $('#w-oc');
    if (tabela) linhas(tabela, [
      ['Estado', oc.ok ? 'NO AR' : 'DESLIGADO', oc.ok ? 'ok' : 'ruim'],
      ['Versão', oc.versao || '—'],
      ['API', oc.api ? oc.api.toUpperCase() : '—'],
      ['Provedores', (oc.provedores || []).join(', ') || '—'],
    ]);
    const modelo = cfg.chat_modelo || cfg.programador_modelo || '9router/arsenal';
    const modTag = $('#w-mod-tag'); if (modTag) modTag.textContent = '1';
    const lm = $('#w-modelos');
    if (lm) {
      lm.textContent = '';
      const it = el('div', 'it clic atual');
      it.append(el('span', 'pt2' + (oc.ok ? ' on' : '')), el('span', '', modelo), el('small', '', 'CORE'));
      it.addEventListener('click', () => log('Modelo do LunderCode Core: ' + modelo, 'MODELO', 'az'));
      lm.appendChild(it);
    }
  }
  E.on('estado-geral', () => { desenharWidgets(); chips(); });

  // medidores e gráfico
  const MED = [['cpu', 'CPU'], ['ram', 'RAM'], ['disco', 'DISCO'], ['bateria', 'BATERIA']];
  const caixaMed = $('#w-medidores');
  MED.forEach(([id, nome]) => {
    const m = el('div', 'medidor'); m.id = 'med-' + id;
    m.innerHTML = '<svg viewBox="0 0 44 44"><circle class="tr" cx="22" cy="22" r="18"/><circle class="vl" cx="22" cy="22" r="18"/></svg><b>—</b><small></small>';
    m.lastChild.textContent = nome; caixaMed.appendChild(m);
  });
  const hist = [];
  function medidor(id, v, invertido) {
    const m = $('#med-' + id), vl = $('.vl', m), b = $('b', m);
    const ok = typeof v === 'number';
    b.textContent = ok ? Math.round(v) + '%' : '—';
    vl.style.strokeDasharray = (ok ? v * 1.131 : 0) + ' 113.1';
    m.classList.toggle('alto', ok && (invertido ? v <= 30 : v >= 75)); m.classList.toggle('critico', ok && (invertido ? v <= 12 : v >= 90));
  }
  function grafico() {
    const sv = $('#w-grafico');
    const N = 60, pts = hist.slice(-N), dx = 300 / (N - 1), off = N - pts.length;
    const xy = pts.map((v, i) => [(off + i) * dx, 86 - Math.max(0, Math.min(100, v)) * 0.8]);
    const linha = xy.map((p, i) => (i ? 'L' : 'M') + p[0].toFixed(1) + ' ' + p[1].toFixed(1)).join(' ');
    sv.innerHTML = '<defs><linearGradient id="gf" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="var(--ciano)" stop-opacity=".45"/><stop offset="1" stop-color="var(--ciano)" stop-opacity="0"/></linearGradient></defs>' +
      [20, 45, 70].map((y) => '<line class="gl" x1="0" x2="300" y1="' + y + '" y2="' + y + '"/>').join('') +
      (xy.length > 1 ? '<path class="area" d="' + linha + ' L' + xy[xy.length - 1][0].toFixed(1) + ' 90 L' + xy[0][0].toFixed(1) + ' 90 Z"/><path class="linha" d="' + linha + '"/><circle class="ponta" cx="' + xy[xy.length - 1][0].toFixed(1) + '" cy="' + xy[xy.length - 1][1].toFixed(1) + '" r="2.6"/>' : '<line class="linha" x1="0" x2="300" y1="86" y2="86"/>');
  }
  async function sistema() {
    if (!visivel() || (!PREF.esq && !PREF.dir) || PREF.visual !== 'hud') return;
    try {
      const r = await E.api('/api/sistema');
      medidor('cpu', r.cpu); medidor('ram', r.ram); medidor('disco', r.disco); medidor('bateria', r.bateria, true);
      if (typeof r.cpu === 'number') { if (!hist.length) for (let i = 0; i < 59; i++) hist.push(r.cpu); hist.push(r.cpu); if (hist.length > 60) hist.shift(); $('#w-cpu-tag').textContent = Math.round(r.cpu) + '%'; grafico(); }
      $('#w-sis-tag').textContent = r.nucleos ? r.nucleos + ' NÚCLEOS' : 'TEMPO REAL';
    } catch (e) { /* servidor ocupado */ }
  }
  grafico(); sistema();
  setInterval(sistema, 2000);
  window.addEventListener('lundercode-retomar', () => { tique(); sistema(); });

  // atalhos
  const NOMES_TERM = { shell: 'Terminal' };
  const abrirTerm = async (tipo) => {
    try {
      const i = await E.api('/api/term/start', { tipo });
      log((NOMES_TERM[tipo] || 'Terminal') + ' aberto', 'TERMINAL', 'az');
      await E.irTerminalSessao(i.id);
    } catch (e) { E.toast('Não consegui abrir: ' + e.message, 5000); }
  };
  $('#at-term').addEventListener('click', () => abrirTerm('shell'));
  $('#at-nova').addEventListener('click', () => $('#btn-limpar').click());

  // ---------- legendas ----------
  let tLeg = null;
  const leg = $('#legenda');
  function legenda(txt, esconderEm) {
    leg.textContent = txt; leg.classList.add('ver'); clearTimeout(tLeg);
    if (esconderEm) tLeg = setTimeout(() => leg.classList.remove('ver'), esconderEm);
  }
  function ultimaFrase(c) {
    const t = U.limparParaFala(c); if (!t) return '';
    const fr = t.split(/(?<=[.!?…])\s+/), u = fr[fr.length - 1] || t;
    return u.length > 130 ? '…' + u.slice(-128) : u;
  }
  E.on('falando', (p) => legenda(p, 0));
  E.on('fala-fim', () => { clearTimeout(tLeg); tLeg = setTimeout(() => leg.classList.remove('ver'), 1500); });
  E.on('resposta', (m) => { if (!(E.config() || {}).voz_ligada && m.content) legenda(ultimaFrase(m.content), 0); });
  E.on('resposta-fim', (m) => { if (!(E.config() || {}).voz_ligada) { if (m.content) legenda(ultimaFrase(m.content), 7000); } });
  E.on('comando', (d) => { legenda(d.r && d.r.fala ? d.r.fala : 'Ok.', 4500); log(d.texto.slice(0, 40), 'COMANDO', 'am'); });
  E.on('acao', (r) => { if (r.acao && r.acao !== 'erro') log(({ terminal: 'Terminal', ir: 'Ir para ' + (r.pagina || ''), modelo: 'Modelo ' + (r.modelo || 'automático'), limpar: 'Nova conversa', baixar: 'Baixar ' + (r.modelo || '') }[r.acao] || r.acao), 'AÇÃO', 'az'); });

  // ---------- painel flutuante de texto ----------
  const P = { m: null, user: null, aberto: false, manual: false, rafPendente: false };
  const painel = $('#painel-resp'), corpo = $('#pr-corpo');
  const semMd = (t) => String(t).replace(/!?\[([^\]]*)\]\([^)]*\)/g, '$1').replace(/[`*_~>#]/g, '').replace(/\s+/g, ' ').trim();
  function titulo(c) {
    const h = /^\s{0,3}#{1,3}\s+(.+)$/m.exec(c);
    if (h) return semMd(h[1]).slice(0, 110);
    const texto = c.replace(/```[\s\S]*?(```|$)/g, '\n');
    const linha = texto.split('\n').map((x) => x.trim()).find((x) => x && !/^[-*>|]/.test(x) && !/^\d+[.)]\s/.test(x));
    if (linha) { const f = semMd(linha).split(/(?<=[.!?:])\s/)[0]; return f.length > 100 ? f.slice(0, 98) + '…' : f; }
    const b = U.dividirBlocos(c).find((x) => x.codigo);
    return b ? U.nomePadrao(b) : 'Preparando resposta…';
  }
  function etiqueta(c) {
    const q = String((P.user && (P.user.exibir || P.user.content)) || '').toLowerCase(), cod = /```/.test(c);
    if (/pesquis|not[ií]cia|busca/.test(q)) return 'PESQUISA';
    return cod ? 'CÓDIGO' : 'RESPOSTA';
  }
  function deveAbrir(m) {
    if (PREF.painel === 'nunca') return false;
    if (PREF.painel === 'sempre') return true;
    const c = m.content || '';
    return /```/.test(c) || c.length > 340 || (c.match(/\n/g) || []).length >= 5;
  }
  // markdown simples (sem as bibliotecas): títulos, listas, citações, código e **negrito**
  function mdSimples(c) {
    const raizMd = document.createElement('div');
    U.dividirBlocos(c).forEach((b) => {
      if (b.codigo) { raizMd.appendChild(E.blocoCodigoEl(b)); return; }
      let lista = null, tipo = '';
      const fechar = () => { lista = null; tipo = ''; };
      b.texto.split('\n').forEach((ln) => {
        const t = ln.trim();
        if (!t) { fechar(); return; }
        let m;
        if ((m = /^(#{1,4})\s+(.*)$/.exec(t))) { fechar(); const h = el('h' + Math.min(m[1].length + 1, 4)); h.innerHTML = U.inlineMd(m[2]); raizMd.appendChild(h); }
        else if ((m = /^[-*•]\s+(.*)$/.exec(t))) { if (tipo !== 'ul') { lista = el('ul'); raizMd.appendChild(lista); tipo = 'ul'; } const li = el('li'); li.innerHTML = U.inlineMd(m[1]); lista.appendChild(li); }
        else if ((m = /^\d+[.)]\s+(.*)$/.exec(t))) { if (tipo !== 'ol') { lista = el('ol'); raizMd.appendChild(lista); tipo = 'ol'; } const li = el('li'); li.innerHTML = U.inlineMd(m[1]); lista.appendChild(li); }
        else if ((m = /^>\s?(.*)$/.exec(t))) { fechar(); const q = el('blockquote'); q.innerHTML = U.inlineMd(m[1]); raizMd.appendChild(q); }
        else { fechar(); const p = el('p'); p.innerHTML = U.inlineMd(t); raizMd.appendChild(p); }
      });
    });
    return raizMd;
  }
  let hookOk = false;
  function mdEl(c, escrevendo) {
    let r;
    if (window.marked && window.DOMPurify) {
      if (!hookOk) { hookOk = true; window.DOMPurify.addHook('afterSanitizeAttributes', (n) => { if (n.tagName === 'A') { n.setAttribute('target', '_blank'); n.setAttribute('rel', 'noopener noreferrer'); } }); }
      r = document.createElement('div');
      r.innerHTML = window.DOMPurify.sanitize(window.marked.parse(c, { gfm: true, breaks: true }));
      const blocos = U.dividirBlocos(c).filter((b) => b.codigo);
      $$('pre', r).forEach((pre, i) => {
        const code = pre.querySelector('code');
        const b = Object.assign({ lang: ((code && code.className.match(/language-([\w+-]+)/)) || [])[1] || '', arquivo: '' }, blocos[i] || {});
        b.texto = (code || pre).textContent.replace(/\n$/, '');
        pre.replaceWith(E.blocoCodigoEl(b));
      });
    } else r = mdSimples(c);
    if (window.hljs) {
      const blocos = U.dividirBlocos(c).filter((b) => b.codigo);
      $$('.bloco', r).forEach((w, i) => {
        const b = blocos[i], code = $('code', w);
        try { if (b && b.lang && code && window.hljs.getLanguage(b.lang)) code.innerHTML = window.hljs.highlight(code.textContent, { language: b.lang, ignoreIllegals: true }).value; } catch (e) { /* sem destaque */ }
      });
    }
    // primeiro parágrafo de uma resposta longa vira o "resumo"
    const primeiro = r.firstElementChild;
    if (!escrevendo && primeiro && primeiro.tagName === 'P' && r.children.length >= 3 && primeiro.textContent.length > 80) {
      const cx = el('div', 'resumo'); r.insertBefore(cx, primeiro); cx.appendChild(primeiro);
    }
    if (escrevendo) { const alvo = r.lastElementChild && !r.lastElementChild.classList.contains('bloco') ? r.lastElementChild : r; alvo.appendChild(el('span', 'cursor')); }
    return r;
  }
  function renderPainel(fim) {
    const m = P.m; if (!m) return;
    const c = m.content || '';
    $('#pr-tag').textContent = m.erro ? 'ERRO' : etiqueta(c);
    $('#pr-titulo').textContent = m.erro ? 'Não consegui responder' : c ? titulo(c) : 'Preparando resposta…';
    const perto = corpo.scrollHeight - corpo.scrollTop - corpo.clientHeight < 70;
    const topo = corpo.scrollTop;
    const novo = document.createElement('div');
    if (m.pensando && !c) { const d = el('p', '', 'Pensando…'); novo.appendChild(d); }
    if (c) novo.appendChild(mdEl(c, !fim && m.carregando !== false));
    corpo.replaceChildren(novo);
    corpo.scrollTop = perto ? corpo.scrollHeight : topo;
    const blocos = U.dividirBlocos(c).filter((b) => b.codigo);
    const palavras = semMd(c.replace(/```[\s\S]*?(```|$)/g, ' ')).split(' ').filter(Boolean).length;
    $('#pr-info').textContent = (blocos.length ? blocos.length + (blocos.length > 1 ? ' BLOCOS DE CÓDIGO' : ' BLOCO DE CÓDIGO') : palavras + ' PALAVRAS') + (m.modelo ? ' · ' + m.modelo.toUpperCase() : '');
    const d = new Date(); $('#pr-hora').textContent = (fim ? 'GERADO ÀS ' : 'ESCREVENDO · ') + pad(d.getHours()) + ':' + pad(d.getMinutes());
    $('#pr-salvar').hidden = !(blocos.length && fim);
  }
  function agendar() { if (P.rafPendente) return; P.rafPendente = true; requestAnimationFrame(() => { P.rafPendente = false; if (P.aberto) renderPainel(P.m && P.m.carregando === false); }); }
  function abrirPainel() { if (!P.m || PREF.visual !== 'hud') return; P.aberto = true; painel.hidden = false; raiz.classList.add('painel-aberto'); renderPainel(P.m.carregando === false); }
  function fecharPainel(auto) { P.aberto = false; painel.hidden = true; raiz.classList.remove('painel-aberto'); if (!auto) P.manual = true; }
  E.on('resposta-inicio', (d) => { P.m = d.resp; P.user = d.user; P.manual = false; fecharPainel(true); if (PREF.painel === 'sempre') abrirPainel(); });
  E.on('resposta', (m) => { if (m !== P.m) return; if (!P.aberto && !P.manual && deveAbrir(m)) abrirPainel(); if (P.aberto) agendar(); });
  E.on('resposta-fim', (m) => {
    if (m !== P.m) return;
    if (!P.aberto && !P.manual && deveAbrir(m)) abrirPainel();
    if (P.aberto) renderPainel(true);
    log(m.erro ? 'Falha na resposta' : 'Resposta ' + (m.modelo || '') + (m.info ? ' · ' + m.info : ''), m.erro ? 'ERRO' : 'RESPOSTA', m.erro ? 'vm' : '');
  });
  $('#pr-x').addEventListener('click', () => fecharPainel(false));
  $('#pr-copiar').addEventListener('click', () => { if (P.m) navigator.clipboard.writeText(P.m.content || '').then(() => E.toast('Copiado')); });
  $('#pr-salvar').addEventListener('click', async () => {
    const blocos = U.dividirBlocos((P.m && P.m.content) || '').filter((b) => b.codigo);
    let n = 0, ultimo = '';
    for (const b of blocos) { try { const r = await E.api('/api/salvar', { caminho: U.nomePadrao(b), conteudo: b.texto }); n++; ultimo = r.caminho; } catch (e) { E.toast('Não salvei ' + U.nomePadrao(b) + ': ' + e.message, 6000); } }
    if (n) { E.toast(n + ' arquivo(s) salvo(s). Último: ' + ultimo, 6000); log(n + ' arquivo(s) salvo(s)', 'ARQUIVO'); }
  });
  const reabrir = el('button', 'hc botao', 'TEXTO'); reabrir.type = 'button'; reabrir.title = 'Abrir o painel de texto da última resposta';
  reabrir.addEventListener('click', () => { if (P.aberto) fecharPainel(false); else { if (!P.m) { const u = E.conversa().filter((x) => x.role === 'assistant').pop(); if (u) P.m = u; } if (P.m) { P.manual = false; abrirPainel(); renderPainel(true); } else E.toast('Ainda não há resposta para mostrar.'); } });
  $('.hud-acoes').prepend(reabrir);

  // gaveta da conversa
  const gaveta = $('#gaveta');
  function gavetaAbrir(ab) { gaveta.hidden = !ab; if (ab) { const m = $('#msgs'); m.scrollTop = m.scrollHeight; } }
  $('#btn-conversa').addEventListener('click', () => gavetaAbrir(gaveta.hidden));
  $('#gaveta-x').addEventListener('click', () => gavetaAbrir(false));
  $('#pr-conversa').addEventListener('click', () => gavetaAbrir(true));
  document.addEventListener('keydown', (e) => {
    if (e.key !== 'Escape' || !visivel()) return;
    if (!$('#pop-hud').hidden) $('#pop-hud').hidden = true; else if (!gaveta.hidden) gavetaAbrir(false); else if (P.aberto) fecharPainel(false);
  });
})();
