// LunderCode — Mochi, o companheiro da LunderCode (ideia inspirada no Coucou, MIT; código próprio).
// Fica pendurado no topo da tela: mostra o que o Claude Code está fazendo e deixa você permitir ou negar pedidos de permissão.
(function () {
  'use strict';
  const H = { 'Content-Type': 'application/json', 'X-LunderCode-Token': window.LUNDERCODE.token };
  const $ = (s, r) => (r || document).querySelector(s);
  const el = (t, c, x) => { const e = document.createElement(t); if (c) e.className = c; if (x !== undefined) e.textContent = x; return e; };
  const NS = 'http://www.w3.org/2000/svg';
  async function api(c, b) {
    const r = await fetch(c, { method: b !== undefined ? 'POST' : 'GET', headers: H, body: b !== undefined ? JSON.stringify(b) : undefined });
    if (!r.ok) throw new Error('erro ' + r.status);
    return r.json();
  }

  // ---------- montagem ----------
  const raiz = el('div', 'mochi parado'); raiz.id = 'mochi';
  raiz.innerHTML =
    '<button class="mochi-ilha" type="button" aria-label="Mochi, companheiro da LunderCode" aria-expanded="false">' +
      '<svg class="mochi-rosto" viewBox="0 0 72 52" aria-hidden="true">' +
        '<defs>' +
          '<radialGradient id="mo-g" cx="38%" cy="26%" r="85%"><stop offset="0" stop-color="#ffffff"/><stop offset=".28" stop-color="#e1bffc"/><stop offset=".62" stop-color="#ad51f8"/><stop offset="1" stop-color="#6f16b8"/></radialGradient>' +
          '<linearGradient id="mo-aro" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#a137f7" stop-opacity="0"/><stop offset=".5" stop-color="#f4e7fe"/><stop offset="1" stop-color="#a137f7" stop-opacity="0"/></linearGradient>' +
          '<filter id="mo-b" x="-30%" y="-30%" width="160%" height="160%"><feGaussianBlur stdDeviation="1.6"/></filter>' +
        '</defs>' +
        '<g class="mo-redemoinho"><ellipse cx="36" cy="40" rx="31" ry="7.5" fill="none" stroke="url(#mo-aro)" stroke-width="1.6"/><ellipse cx="36" cy="40" rx="25" ry="5.4" fill="none" stroke="url(#mo-aro)" stroke-width="1" opacity=".6"/></g>' +
        '<g class="mo-flutua">' +
          '<ellipse cx="36" cy="44" rx="17" ry="3.2" fill="#ad51f8" opacity=".45" filter="url(#mo-b)"/>' +
          '<rect class="mo-corpo" x="9" y="4" width="54" height="38" rx="17" fill="url(#mo-g)"/>' +
          '<rect x="9.6" y="4.6" width="52.8" height="36.8" rx="16.4" fill="none" stroke="#f4e7fe" stroke-opacity=".55" stroke-width="1"/>' +
          '<ellipse cx="25" cy="12.2" rx="11" ry="4.2" fill="#fff" opacity=".6" filter="url(#mo-b)"/>' +
          '<g class="mo-olho" id="mo-oe"><ellipse cx="27" cy="24" rx="4.3" ry="5.4" fill="#1a1121"/><circle class="mo-brilho" cx="28.6" cy="21.8" r="1.5" fill="#fff"/></g>' +
          '<g class="mo-olho" id="mo-od"><ellipse cx="45" cy="24" rx="4.3" ry="5.4" fill="#1a1121"/><circle class="mo-brilho" cx="46.6" cy="21.8" r="1.5" fill="#fff"/></g>' +
          '<ellipse class="mo-o" cx="36" cy="32.4" rx="2.7" ry="3.1" fill="#1a1121" opacity="0"/>' +
          '<path class="mo-boca" d="M33 31.5 Q36 34.2 39 31.5" fill="none" stroke="#1a1121" stroke-width="1.7" stroke-linecap="round"/>' +
        '</g>' +
      '</svg>' +
      '<span class="mochi-txt"></span><span class="mochi-n" hidden></span>' +
    '</button>' +
    '<div class="mochi-painel" hidden>' +
      '<div class="mochi-pend"></div>' +
      '<div class="mochi-sec"><h4>Agentes</h4><div class="mochi-ses"></div></div>' +
      '<div class="mochi-sec"><h4>Últimos eventos</h4><div class="mochi-ev"></div></div>' +
      '<div class="mochi-sec mochi-hooks"><h4>Claude Code</h4><p class="mochi-ajuda"></p><button class="mochi-btn" type="button"></button></div>' +
    '</div>';
  document.body.appendChild(raiz);
  const ilha = $('.mochi-ilha', raiz), painel = $('.mochi-painel', raiz), txt = $('.mochi-txt', raiz), num = $('.mochi-n', raiz);
  const olhos = [$('#mo-oe', raiz), $('#mo-od', raiz)];
  const grupos = [olhos[0], olhos[1]];

  // ---------- olhos seguem o cursor, piscam, bocejam ----------
  let mx = innerWidth / 2, my = innerHeight / 2, ultimaAtividade = Date.now(), olharAte = 0, estado = 'parado';
  addEventListener('pointermove', (e) => { mx = e.clientX; my = e.clientY; ultimaAtividade = Date.now(); });
  function olhar() {
    const f0 = $('.mochi-rosto', raiz).getBoundingClientRect(); const cx = f0.left + f0.width / 2, cy = f0.top + f0.height * 0.46;
    let dx = (mx - cx), dy = (my - cy), d = Math.hypot(dx, dy) || 1, f = Math.min(1, d / 260);
    if (estado === 'trabalhando') { const t = Date.now() / 700; dx = Math.sin(t) * 40; dy = 0; d = 40; f = 1; }
    grupos.forEach((g) => { g.style.translate = ((dx / d) * 2.6 * f).toFixed(2) + 'px ' + ((dy / d) * 2.2 * f).toFixed(2) + 'px'; });
    requestAnimationFrame(olhar);
  }
  requestAnimationFrame(olhar);
  (function piscar() {
    olhos.forEach((o) => o.classList.add('pisca'));
    setTimeout(() => olhos.forEach((o) => o.classList.remove('pisca')), 130);
    setTimeout(piscar, 2200 + Math.random() * 3800);
  })();
  setInterval(() => {   // boceja se ficar muito tempo sem ninguém mexer
    if (estado === 'parado' && Date.now() - ultimaAtividade > 45000 && !raiz.classList.contains('aberto')) {
      raiz.classList.add('boceja'); ultimaAtividade = Date.now(); setTimeout(() => raiz.classList.remove('boceja'), 2400);
    }
  }, 5000);
  ilha.addEventListener('pointerdown', () => { raiz.classList.add('cutuca'); setTimeout(() => raiz.classList.remove('cutuca'), 260); });

  // ---------- som suave de aviso (WebAudio, sem arquivos) ----------
  let ac = null;
  function bip() {
    try {
      ac = ac || new (window.AudioContext || window.webkitAudioContext)();
      [660, 880].forEach((f, i) => {
        const o = ac.createOscillator(), g = ac.createGain(), t = ac.currentTime + i * 0.11;
        o.type = 'sine'; o.frequency.value = f; g.gain.setValueAtTime(0.0001, t); g.gain.exponentialRampToValueAtTime(0.06, t + 0.02); g.gain.exponentialRampToValueAtTime(0.0001, t + 0.22);
        o.connect(g); g.connect(ac.destination); o.start(t); o.stop(t + 0.25);
      });
    } catch (e) { /* sem som */ }
  }

  // ---------- painel ----------
  function abrir(sim) { raiz.classList.toggle('aberto', sim); painel.hidden = !sim; ilha.setAttribute('aria-expanded', String(sim)); }
  ilha.addEventListener('click', () => abrir(painel.hidden));
  document.addEventListener('keydown', (e) => { if (e.key === 'Escape' && !painel.hidden && !pend.length) abrir(false); });
  document.addEventListener('pointerdown', (e) => { if (!painel.hidden && !raiz.contains(e.target) && !pend.length) abrir(false); });

  const dur = (s) => (s < 90 ? s + ' s' : s < 5400 ? Math.round(s / 60) + ' min' : Math.round(s / 3600) + ' h');
  const ROT = { trabalhando: 'trabalhando', parado: 'terminou', espera: 'esperando você' };
  const EVT = { PermissionRequest: 'pediu permissão', Notification: 'avisou', Stop: 'terminou', UserPromptSubmit: 'começou' };
  let pend = [], vistos = new Set(), instalado = false, dados = null;

  async function decidir(id, permitir) {
    try { await api('/api/mochi/decidir', { id, permitir }); } catch (e) { /* já respondido */ }
    pend = pend.filter((p) => p.id !== id); desenhar();
  }

  function desenhar() {
    const d = dados || { sessoes: [], eventos: [] };
    // pedidos
    const bloco = $('.mochi-pend', raiz); bloco.replaceChildren();
    pend.forEach((p) => {
      const c = el('div', 'mochi-pedido');
      c.append(el('div', 'mp-topo', 'PEDE PERMISSÃO · ' + p.pasta.toUpperCase()), el('div', 'mp-ferr', p.ferramenta), el('code', 'mp-cmd', p.resumo));
      const b = el('div', 'mp-bt');
      const ok = el('button', 'mochi-btn ok', 'Permitir'), nao = el('button', 'mochi-btn nao', 'Negar');
      ok.type = nao.type = 'button'; ok.onclick = () => decidir(p.id, true); nao.onclick = () => decidir(p.id, false);
      b.append(ok, nao); c.append(b); bloco.append(c);
    });
    // agentes
    const ses = $('.mochi-ses', raiz); ses.replaceChildren();
    if (!d.sessoes.length) ses.append(el('div', 'mochi-vazio', 'Nenhum agente por perto. Abra o Claude Code na aba Terminal.'));
    d.sessoes.slice(0, 6).forEach((s) => {
      const l = el('div', 'mochi-linha ' + s.estado); l.append(el('i'), el('b', '', s.pasta), el('span', '', (ROT[s.estado] || s.estado) + ' · ' + dur(s.ha)));
      ses.append(l);
    });
    const ev = $('.mochi-ev', raiz); ev.replaceChildren();
    d.eventos.slice().reverse().slice(0, 5).forEach((e) => {
      const l = el('div', 'mochi-linha ev'); l.append(el('b', '', e.pasta), el('span', '', (EVT[e.tipo] || e.tipo) + (e.texto ? ': ' + e.texto : '')));
      ev.append(l);
    });
    if (!d.eventos.length) ev.append(el('div', 'mochi-vazio', 'Quando o Claude Code fizer algo, aparece aqui.'));
    $('.mochi-hooks .mochi-ajuda', raiz).textContent = instalado
      ? 'Ligado: a Mochi recebe os avisos e as permissões do Claude Code.'
      : 'Desligado. Ligando, os pedidos de permissão do Claude Code aparecem aqui para você aprovar.';
    $('.mochi-hooks .mochi-btn', raiz).textContent = instalado ? 'Desligar' : 'Ligar avisos e aprovações';
    // ilha
    const trab = d.sessoes.filter((s) => s.estado === 'trabalhando').length;
    estado = pend.length ? 'alerta' : trab ? 'trabalhando' : 'parado';
    raiz.classList.remove('parado', 'trabalhando', 'alerta'); raiz.classList.add(estado);
    txt.textContent = pend.length ? (pend.length > 1 ? pend.length + ' pedidos' : 'Pedido de permissão') : trab ? (trab > 1 ? trab + ' agentes' : 'Trabalhando') : '';
    num.hidden = !pend.length; num.textContent = pend.length;
  }

  async function ciclo() {
    let espera = 2500;
    try {
      dados = await api('/api/mochi'); instalado = !!dados.hooks; pend = dados.pendentes || [];
      const novo = pend.filter((p) => !vistos.has(p.id));
      novo.forEach((p) => vistos.add(p.id));
      if (novo.length) { bip(); abrir(true); }
      desenhar();
      espera = pend.length ? 700 : dados.sessoes.some((s) => s.estado === 'trabalhando') ? 1500 : 2500;
    } catch (e) { espera = 5000; }
    setTimeout(ciclo, document.hidden ? 6000 : espera);
  }
  ciclo();

  // ---------- ligar / desligar os hooks (mostra o que vai mudar antes de gravar) ----------
  $('.mochi-hooks .mochi-btn', raiz).addEventListener('click', async () => {
    const acao = instalado ? 'remover' : 'instalar';
    try {
      const p = await api('/api/mochi/hooks', { acao });
      const cx = el('div', 'mochi-confirma');
      const pre = el('pre', '', p.diferenca);
      const ok = el('button', 'mochi-btn ok', acao === 'instalar' ? 'Gravar mudanças' : 'Remover'), nao = el('button', 'mochi-btn', 'Cancelar');
      ok.type = nao.type = 'button';
      cx.append(el('p', '', 'Isto altera ' + p.arquivo + ' (a LunderCode guarda uma cópia de segurança ao lado):'), pre, el('div', 'mp-bt'));
      cx.lastChild.append(ok, nao); $('.mochi-hooks', raiz).append(cx);
      nao.onclick = () => cx.remove();
      ok.onclick = async () => {
        try {
          const r = await api('/api/mochi/hooks', { acao, confirmar: true });
          if (r.ok === false) throw new Error(r.erro);
          instalado = !!r.instalado; cx.remove(); desenhar();
          if (window.LunderCode) window.LunderCode.toast(instalado ? 'Mochi ligada: abra um Claude Code novo para valer.' : 'Mochi desligada.', 5000);
        } catch (e) { if (window.LunderCode) window.LunderCode.toast('Não consegui: ' + e.message, 7000); }
      };
    } catch (e) { if (window.LunderCode) window.LunderCode.toast('Não consegui preparar: ' + e.message, 6000); }
  });
  // ponto de status do chat no rodapé da barra lateral
  (function () {
    const chip = $('#chip-ia'), rod = $('.rodape-menu'); if (!chip || !rod) return;
    const d = el('div', 'dot-ollama'); d.innerHTML = '<i></i><span>DeepSeek</span>'; rod.insertBefore(d, rod.firstChild);
    const sync = () => { d.classList.toggle('ok', chip.classList.contains('ok')); d.classList.toggle('ruim', chip.classList.contains('ruim')); d.title = chip.textContent; };
    new MutationObserver(sync).observe(chip, { attributes: true, childList: true, characterData: true, subtree: true }); sync();
  })();
  // barra lateral: indicador deslizante, divisória e atalho dos comandos
  (function () {
    const nav = $('#menu nav'), rod = $('.rodape-menu'); if (!nav) return;
    const ind = el('i', 'nav-ind'); nav.insertBefore(ind, nav.firstChild);
    const DICAS = { chat: 'Chat', terminal: 'Terminal (Claude Code)', ajustes: 'Ajustes' };
    nav.querySelectorAll('button[data-pag]').forEach((b) => { b.title = DICAS[b.dataset.pag] || b.dataset.pag; });
    function pos(animar) {
      const a = nav.querySelector('button.ativa'); if (!a) return;
      if (!animar) ind.style.transition = 'none';
      ind.style.height = a.offsetHeight + 'px'; ind.style.transform = 'translateY(' + a.offsetTop + 'px)'; ind.style.opacity = 1;
      if (!animar) { void ind.offsetWidth; ind.style.transition = ''; }
    }
    nav.querySelectorAll('button').forEach((b) => new MutationObserver(() => pos(true)).observe(b, { attributes: true, attributeFilter: ['class'] }));
    addEventListener('resize', () => pos(false)); setTimeout(() => pos(false), 50); setTimeout(() => pos(false), 600);
    if (rod && !$('.btn-paleta')) {
      const bt = el('button', 'btn-paleta'); bt.type = 'button'; bt.title = 'Abrir os comandos (Ctrl+K)'; bt.innerHTML = '<kbd>Ctrl</kbd><kbd>K</kbd>';
      bt.onclick = () => document.dispatchEvent(new KeyboardEvent('keydown', { key: 'k', ctrlKey: true, bubbles: true }));
      rod.insertBefore(bt, $('#btn-tema', rod));
    }
  })();
  window.Mochi = { abrir, estado: () => estado };
})();
