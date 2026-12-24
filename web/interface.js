// LunderCode — nova interface (2026).
// Cuida do relógio, do painel do computador, da prévia da conversa, da gaveta de mensagens
// e dos controles da tela inicial. O chat, a voz e as páginas continuam em app.js.
(function () {
  'use strict';
  const E = window.LunderCode;
  if (!E) return;

  const $ = (s, r) => (r || document).querySelector(s);
  const $$ = (s, r) => Array.from((r || document).querySelectorAll(s));
  const pad = (n) => String(n).padStart(2, '0');
  const fmtPct = (v) => (v == null || Number.isNaN(Number(v)) ? '—' : Math.round(Number(v)) + '%');
  const fmtGB = (b) => (b == null ? '—' : (b / 1024 ** 3).toFixed(1).replace('.', ',') + ' GB');
  const fmtVel = (b) => {
    if (b == null) return '—';
    if (b >= 1024 ** 2) return (b / 1024 ** 2).toFixed(1).replace('.', ',') + ' MB/s';
    if (b >= 1024) return Math.round(b / 1024) + ' KB/s';
    return Math.round(b) + ' B/s';
  };
  const fmtUptime = (s) => {
    if (s == null) return 'tempo indisponível';
    const d = Math.floor(s / 86400), h = Math.floor((s % 86400) / 3600), m = Math.floor((s % 3600) / 60);
    return d ? `${d}d ${h}h ligado` : h ? `${h}h ${m}min ligado` : `${m}min ligado`;
  };
  const resumir = (t, n) => {
    t = String(t || '').replace(/\s+/g, ' ').trim();
    return t.length > n ? t.slice(0, n - 1) + '…' : t;
  };
  const agora = () => {
    const d = new Date();
    return pad(d.getHours()) + ':' + pad(d.getMinutes());
  };
  const classeBarra = (v) => (v >= 88 ? 'critico' : v >= 68 ? 'alto' : '');

  // ---------------- relógio e saudação ----------------
  function relogio() {
    const d = new Date();
    const el = $('#relogio');
    if (el) el.textContent = pad(d.getHours()) + ':' + pad(d.getMinutes());
    const data = $('#data-hoje');
    if (data) data.textContent = d.toLocaleDateString('pt-BR', { weekday: 'short', day: '2-digit', month: 'short' }).replace('.', '');
    const sauda = $('#saudacao');
    if (sauda) {
      const h = d.getHours();
      sauda.textContent = h < 5 ? 'Boa madrugada' : h < 12 ? 'Bom dia' : h < 18 ? 'Boa tarde' : 'Boa noite';
    }
  }
  relogio();
  setInterval(relogio, 15000);

  // ---------------- sistema ----------------
  let estadoSistema = null;
  function pintarSistema(s) {
    estadoSistema = s || {};
    const cpu = s && s.cpu, ram = s && s.ram, disco = s && s.disco;
    if ($('#sys-cpu')) $('#sys-cpu').textContent = fmtPct(cpu);
    if ($('#sys-ram')) $('#sys-ram').textContent = fmtPct(ram);
    if ($('#sys-disco')) $('#sys-disco').textContent = fmtPct(disco);
    if ($('#sys-cpu-bar')) { $('#sys-cpu-bar').style.width = Math.max(0, Math.min(100, Number(cpu) || 0)) + '%'; $('#sys-cpu-bar').className = classeBarra(cpu); }
    if ($('#sys-ram-bar')) { $('#sys-ram-bar').style.width = Math.max(0, Math.min(100, Number(ram) || 0)) + '%'; $('#sys-ram-bar').className = classeBarra(ram); }
    if ($('#sys-disco-bar')) { $('#sys-disco-bar').style.width = Math.max(0, Math.min(100, Number(disco) || 0)) + '%'; $('#sys-disco-bar').className = classeBarra(disco); }
    if ($('#sys-ram-total')) $('#sys-ram-total').textContent = fmtGB(s && s.ram_total);
    if ($('#sys-nucleos')) $('#sys-nucleos').textContent = s && s.nucleos ? s.nucleos + ' núcleos' : '—';
    if ($('#sys-uptime')) $('#sys-uptime').textContent = fmtUptime(s && s.ligado_ha);
    if ($('#sys-temp')) { $('#sys-temp').textContent = s && s.temperatura != null ? Math.round(s.temperatura) + ' °C' : '—'; $('#sys-temp').title = s && s.temperatura != null ? 'Temperatura do processador' : 'Temperatura indisponível'; }
    if ($('#sys-bateria')) $('#sys-bateria').textContent = s && s.bateria != null ? Math.round(s.bateria) + '%' + (s.na_tomada ? ' ⚡' : '') : '—';
    if ($('#sys-rede')) {
      const rede = s && s.rede;
      $('#sys-rede').textContent = rede ? '↓ ' + fmtVel(rede.baixa) : '—';
      $('#sys-rede').title = rede ? 'Baixando ' + fmtVel(rede.baixa) + ' · enviando ' + fmtVel(rede.sobe) : 'Rede indisponível';
    }
    const ponto = $('#sys-ponto');
    if (ponto) ponto.className = 'status-ponto' + (s ? '' : ' espera');
  }
  async function atualizarSistema() {
    if (document.hidden) return;
    if (window.LUNDERCODE_PAUSADO && window.LUNDERCODE_PAUSADO()) return;
    try {
      const s = await E.api('/api/sistema?detalhe=1');
      pintarSistema(s);
    } catch (e) { /* o painel apenas mantém o último valor */ }
  }
  atualizarSistema();
  setInterval(atualizarSistema, 4000);

  // ---------------- celular / segunda tela ----------------
  async function atualizarCelular() {
    if (document.hidden) return;
    try {
      const d = await E.api('/api/celular');
      const b = $('#home-celular');
      const p = $('#home-celular-ponto');
      if (b) {
        b.textContent = !d.ativo ? 'Desativada' : d.conectado ? 'Celular conectado' : 'Aguardando celular';
        b.className = !d.ativo ? '' : d.conectado ? 'ok' : 'espera';
      }
      if (p) p.className = 'status-ponto' + (!d.ativo ? ' espera' : d.conectado ? '' : ' espera');
      const url = $('#home-celular-url');
      if (url) url.textContent = d.ativo && d.url ? d.url : 'Abra o Modo Holo para ativar';
      const dock = $('#dock-celular');
      if (dock) dock.textContent = 'Celular: ' + (!d.ativo ? 'desativado' : d.conectado ? 'conectado' : 'aguardando');
    } catch (e) {
      // No HTML de teste, ou antes de a ponte subir, a rota pode não existir.
      const b = $('#home-celular');
      if (b) { b.textContent = 'Ponte indisponível'; b.className = 'ruim'; }
      const p = $('#home-celular-ponto');
      if (p) p.className = 'status-ponto ruim';
      const url = $('#home-celular-url');
      if (url) url.textContent = 'Abra o Modo Holo para ativar';
      const dock = $('#dock-celular');
      if (dock) dock.textContent = 'Celular: indisponível';
    }
  }
  atualizarCelular();
  setInterval(atualizarCelular, 12000);

  // ---------------- estado geral / LunderCode Core ----------------
  let ultimoOc = null;
  function aplicarEstado(est) {
    if (!est) return;
    const oc = est.core || {};
    const ok = !!oc.ok;
    const cfg = est.config || E.config() || {};
    if ($('#home-oc-status')) {
      $('#home-oc-status').textContent = ok ? ('Online' + (oc.versao ? ' · ' + oc.versao : '')) : 'Desligado';
      $('#home-oc-status').className = ok ? 'ok' : 'ruim';
    }
    if ($('#home-oc-ponto')) $('#home-oc-ponto').className = 'status-ponto' + (ok ? '' : ' ruim');
    if ($('#home-modelo')) $('#home-modelo').textContent = cfg.chat_modelo || 'automático';
    if ($('#composer-status')) $('#composer-status').textContent = ok ? 'LunderCode Core ' + (oc.versao || '') : 'LunderCode Core desligado';
    if ($('#home-ia')) $('#home-ia').textContent = ok ? 'Pronta para responder' : 'Inicie o LunderCode Core no Laboratório';
    const dockStatus = $('#dock-status');
    if (dockStatus) dockStatus.innerHTML = '<i class="status-ponto' + (ok ? '' : ' espera') + '"></i> ' + (ok ? 'CORE ON' : 'LOCAL');
    const dockOc = $('#dock-oc');
    if (dockOc) dockOc.textContent = ok ? 'LunderCode Core ' + (oc.versao || '') : 'LunderCode Core desligado';
    if (ultimoOc !== null && ultimoOc !== ok) registrar(ok ? 'LunderCode Core conectado' : 'LunderCode Core desconectado', ok ? 'ok' : 'ruim');
    ultimoOc = ok;
    renderVoz(cfg);
  }
  E.on('estado-geral', aplicarEstado);
  setTimeout(() => { const e = E.estado(); if (e) aplicarEstado(e); }, 700);

  // ---------------- voz ----------------
  function renderVoz(cfg) {
    const ligada = !!(cfg && cfg.voz_ligada);
    const b = $('#btn-voz');
    if (b) {
      b.classList.toggle('ligada', ligada);
      const rotulo = b.querySelector('span:last-child');
      if (rotulo) rotulo.textContent = ligada ? 'Voz ligada' : 'Voz desligada';
      else b.textContent = ligada ? 'Voz ligada' : 'Voz desligada';
      b.setAttribute('aria-pressed', ligada ? 'true' : 'false');
      b.title = ligada ? 'Clique para desligar a voz' : 'Clique para falar as respostas';
    }
    if ($('#home-voz')) $('#home-voz').textContent = ligada ? 'Respostas faladas' : 'Só texto';
  }
  async function alternarVoz() {
    const cfg = E.config() || {};
    const novo = !cfg.voz_ligada;
    try {
      await E.api('/api/config', { voz_ligada: novo });
      cfg.voz_ligada = novo;
      renderVoz(cfg);
      E.toast(novo ? 'A LunderCode vai falar as respostas.' : 'Voz desligada.');
      if (novo) E.falar('Voz ativada.');
    } catch (e) { E.toast('Não consegui mudar a voz: ' + e.message); }
  }

  // ---------------- registro ----------------
  const registro = [];
  function registrar(texto, tom) {
    registro.unshift({ t: agora(), texto, tom: tom || '' });
    registro.length = Math.min(registro.length, 24);
    const box = $('#home-log');
    if (!box) return;
    box.textContent = '';
    registro.forEach((r) => {
      const l = document.createElement('div');
      l.className = 'registro-linha';
      const t = document.createElement('time'); t.textContent = r.t;
      const s = document.createElement('span');
      s.textContent = r.texto;
      if (r.tom === 'ok') s.style.color = 'var(--verde)';
      if (r.tom === 'ruim') s.style.color = 'var(--vermelho)';
      l.append(t, s);
      box.append(l);
    });
  }
  registrar('Interface LunderCode carregada');
  E.on('comando', (d) => registrar('Comando: ' + resumir(d && d.texto, 64)));
  E.on('resposta-inicio', () => registrar('Pergunta enviada'));
  E.on('resposta-fim', (r) => registrar(r && r.erro ? 'Resposta com erro' : 'Resposta concluída', r && r.erro ? 'ruim' : 'ok'));
  E.on('conversa-trocada', (titulo) => registrar('Conversa: ' + resumir(titulo, 42)));
  E.on('acao', () => registrar('Ação executada', 'ok'));

  // ---------------- prévia da última resposta ----------------
  function conteudoVazio() {
    return '<p>Olá! Eu sou a <b>LunderCode</b>, criada por <b>Adriarley</b>. Pergunte, escreva ou fale: posso conversar, abrir terminais, organizar o projeto e lembrar do que importa.</p>';
  }
  function atualizarPreview() {
    const alvo = $('#resposta-conteudo');
    if (!alvo) return;
    const card = $('.resposta-card');
    const temUsuario = !!$('#msgs .msg.user');
    if (card) card.classList.toggle('mostrar', temUsuario);
    const lista = $$('#msgs .msg.assistant');
    const ult = lista[lista.length - 1];
    if (!ult) {
      alvo.innerHTML = conteudoVazio();
      if ($('#resposta-hora')) $('#resposta-hora').textContent = 'agora';
      return;
    }
    const clone = ult.cloneNode(true);
    clone.querySelectorAll('.origem, .memoria-usada').forEach((n) => n.remove());
    const texto = (clone.textContent || '').trim();
    if ((!texto || texto === '.') && clone.querySelectorAll('p').length <= 1) {
      alvo.innerHTML = '<span class="msg-carregando"><i></i><i></i><i></i></span>';
    } else {
      alvo.replaceChildren(...Array.from(clone.childNodes));
    }
    if ($('#resposta-hora')) $('#resposta-hora').textContent = agora();
  }
  const msgs = $('#msgs');
  if (msgs) new MutationObserver(atualizarPreview).observe(msgs, { childList: true, subtree: true, characterData: true });
  setTimeout(atualizarPreview, 150);

  // ---------------- conversa completa ----------------
  const gaveta = $('#gaveta');
  function abrirConversa(abrir) {
    if (!gaveta) return;
    gaveta.hidden = !abrir;
    document.body.classList.toggle('conversa-aberta', !!abrir);
    if (abrir) {
      setTimeout(() => {
        const m = $('#msgs');
        if (m) m.scrollTop = m.scrollHeight;
        const x = $('#gaveta-x');
        if (x) x.focus();
      }, 30);
    }
  }
  function fecharConversa() { abrirConversa(false); }
  if ($('#btn-conversa')) $('#btn-conversa').addEventListener('click', () => abrirConversa(true));
  if ($('#gaveta-x')) $('#gaveta-x').addEventListener('click', fecharConversa);
  if (gaveta) gaveta.addEventListener('click', (e) => { if (e.target === gaveta) fecharConversa(); });
  document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape' && gaveta && !gaveta.hidden) {
      const cp = $('#conv-painel');
      if (cp && !cp.hidden) { cp.hidden = true; return; }
      fecharConversa();
    }
  });
  if ($('#home-nova')) $('#home-nova').addEventListener('click', () => { const b = $('#btn-limpar'); if (b) b.click(); });
  if ($('#home-conversa')) $('#home-conversa').addEventListener('click', () => abrirConversa(true));
  if ($('#home-celular-btn')) $('#home-celular-btn').addEventListener('click', () => E.ir('holo'));
  if ($('#home-lab')) $('#home-lab').addEventListener('click', () => E.ir('laboratorio'));

  // ações rápidas
  $$('[data-ir]').forEach((b) => b.addEventListener('click', () => {
    const pag = b.getAttribute('data-ir');
    if (pag) E.ir(pag);
  }));
  if ($('#btn-voz')) $('#btn-voz').addEventListener('click', alternarVoz);
  if ($('#btn-comandos')) $('#btn-comandos').addEventListener('click', () => {
    document.dispatchEvent(new KeyboardEvent('keydown', { key: 'k', ctrlKey: true, bubbles: true }));
  });

  // caixa de mensagem cresce com o texto, sem passar do limite do cartão
  const caixaTxt = $('#txt');
  function ajustarCaixa() {
    if (!caixaTxt) return;
    caixaTxt.style.height = 'auto';
    caixaTxt.style.height = Math.min(caixaTxt.scrollHeight, 150) + 'px';
  }
  if (caixaTxt) {
    caixaTxt.addEventListener('input', ajustarCaixa);
    ajustarCaixa();
  }
  if ($('#btn-enviar')) $('#btn-enviar').addEventListener('click', () => setTimeout(ajustarCaixa, 30));

  // ---------------- orbe / estado ----------------
  const estados = { PARADO: 'EM ESPERA', OUVINDO: 'OUVINDO', PENSANDO: 'PROCESSANDO', FALANDO: 'FALANDO' };
  const hud = $('#hud');
  E.on('estado', (e) => {
    if (hud) hud.setAttribute('data-estado', e || 'PARADO');
    const rotulo = $('#estado-orbe');
    if (rotulo) rotulo.textContent = estados[e] || e || 'EM ESPERA';
  });
  E.on('falando', (t) => {
    const l = $('#legenda');
    if (l) l.textContent = resumir(t, 150);
  });
  E.on('fala-fim', () => { const l = $('#legenda'); if (l) l.textContent = ''; });
  E.on('nivel', (v) => {
    if (hud) hud.style.setProperty('--nivel', String(Math.max(0, Math.min(1, Number(v) || 0))));
  });

  // ---------------- atalhos de teclado ----------------
  document.addEventListener('keydown', (e) => {
    if ((e.ctrlKey || e.metaKey) && e.shiftKey && e.key.toLowerCase() === 'c') { e.preventDefault(); abrirConversa(true); }
  });

  // ---------------- tema: manter --rot coerente ----------------
  window.addEventListener('lundercode-tema', (ev) => {
    const rot = ev && ev.detail && Number(ev.detail.rot);
    if (!Number.isNaN(rot)) document.documentElement.style.setProperty('--rot', String(rot));
  });
  try {
    const t = localStorage.getItem('lundercode_tema2');
    if (t) {
      const mapa = { galaxia: 0, ciano: -35, verde: -83, ambar: 175, rubi: 132, rosa: 97, violeta: 45 };
      if (Object.prototype.hasOwnProperty.call(mapa, t)) document.documentElement.style.setProperty('--rot', String(mapa[t]));
    }
  } catch (e) { /* sem armazenamento */ }

  // ---------------- utilidades expostas ----------------
  window.LunderCodeInterface = {
    atualizarSistema, atualizarCelular, abrirConversa, fecharConversa,
    registrar: (m, t) => registrar(m, t),
    sistema: () => estadoSistema,
  };
})();
