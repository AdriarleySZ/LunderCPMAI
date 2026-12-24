// LunderCode — lateral direita do chat (visual limpo): uso do computador em tempo real, leve e que pausa quando você está parado.
(function () {
  'use strict';
  const E = window.LunderCode, U = window.LunderCodeUtil;
  const caixa = document.getElementById('lateral');
  if (!E || !caixa) return;
  const $ = (id) => document.getElementById(id);
  const raiz = document.documentElement;
  const hist = [];  const GB = 1024 ** 3, MB = 1024 ** 2;
  const fmtBytes = (b) => b == null ? '—' : b >= GB ? (b / GB).toFixed(b >= 10 * GB ? 0 : 1).replace('.', ',') + ' GB' : Math.max(0, Math.round(b / MB)) + ' MB';
  const fmtVel = (b) => b == null ? '—' : b >= MB ? (b / MB).toFixed(1).replace('.', ',') + ' MB/s' : Math.round(b / 1024) + ' KB/s';
  const nivel = (v) => v >= 85 ? 'alto' : v >= 60 ? 'medio' : 'ok';
  const pct = (v) => v == null ? '—' : Math.round(v) + '%';
  function el(t, c, x) { const e = document.createElement(t); if (c) e.className = c; if (x !== undefined) e.textContent = x; return e; }

  function grafico() {
    const w = 240, h = 56, n = hist.length; if (n < 2) return;
    const pts = hist.map((v, i) => [i * w / (60 - 1) + (w - (n - 1) * w / (60 - 1)), h - 3 - Math.min(100, v) / 100 * (h - 8)]);
    let d = 'M' + pts[0][0].toFixed(1) + ',' + pts[0][1].toFixed(1);
    for (let i = 1; i < n; i++) { const mx = (pts[i - 1][0] + pts[i][0]) / 2; d += ' C' + mx.toFixed(1) + ',' + pts[i - 1][1].toFixed(1) + ' ' + mx.toFixed(1) + ',' + pts[i][1].toFixed(1) + ' ' + pts[i][0].toFixed(1) + ',' + pts[i][1].toFixed(1); }
    const g = $('lat-graf');
    g.querySelector('.linha').setAttribute('d', d);
    g.querySelector('.area').setAttribute('d', d + ' L' + pts[n - 1][0].toFixed(1) + ',' + h + ' L' + pts[0][0].toFixed(1) + ',' + h + ' Z');
  }
  function barra(id, v) { const b = $(id); b.style.width = (v == null ? 0 : Math.min(100, Math.max(0, v))) + '%'; b.dataset.n = v == null ? '' : nivel(v); }
  function tempo(s) { if (!s) return ''; const d = Math.floor(s / 86400), h = Math.floor(s % 86400 / 3600), m = Math.floor(s % 3600 / 60); return 'Ligado há ' + (d ? d + ' d ' : '') + (h ? h + ' h ' : '') + (!d ? m + ' min' : '').trim(); }

  function desenhar(r) {
    if (typeof r.cpu === 'number') {
      if (!hist.length) for (let i = 0; i < 59; i++) hist.push(r.cpu);
      hist.push(r.cpu); if (hist.length > 60) hist.shift();
      $('lat-cpu-n').textContent = pct(r.cpu); $('lat-cpu').dataset.n = nivel(r.cpu); grafico();
    }
    $('lat-cpu-sub').textContent = (r.nucleos ? r.nucleos + ' núcleos' : '') + (r.temperatura ? ' · ' + r.temperatura + ' °C' : '');
    $('lat-ram-n').textContent = pct(r.ram); barra('lat-ram-b', r.ram);
    $('lat-ram-sub').textContent = r.ram_total ? fmtBytes(r.ram_usada) + ' de ' + fmtBytes(r.ram_total) : '';
    $('lat-disco-n').textContent = pct(r.disco); barra('lat-disco-b', r.disco);
    $('lat-disco-sub').textContent = r.disco_livre != null ? fmtBytes(r.disco_livre) + ' livres' : '';
    $('lat-baixa').textContent = r.rede ? fmtVel(r.rede.baixa) : '—'; $('lat-sobe').textContent = r.rede ? fmtVel(r.rede.sobe) : '—';
    $('lat-bat-caixa').hidden = r.bateria == null; if (r.bateria != null) $('lat-bat').textContent = Math.round(r.bateria) + '%' + (r.na_tomada ? ' ⚡' : '');
    $('lat-temp-caixa').hidden = !r.temperatura && true; if (r.temperatura) $('lat-temp').textContent = r.temperatura + ' °C';
    const ia = $('lat-ia'); ia.replaceChildren();
    const linhaIA = (nome, o) => { const l = el('div', 'lat-item'); l.append(el('span', 'n', nome), el('span', 'v', o ? pct(o.cpu) + ' · ' + fmtBytes(o.ram) : 'parado')); ia.append(l); };
    linhaIA('LunderCode', r.lundercode);
    const top = $('lat-top'); top.replaceChildren();
    (r.top || []).forEach((p) => {
      const l = el('div', 'lat-item'); const n = el('span', 'n', p.nome.replace(/\.exe$/i, '') + (p.n > 1 ? ' ×' + p.n : ''));
      const v = el('span', 'v', pct(p.cpu) + ' · ' + fmtBytes(p.ram)); l.append(n, v);
      const b = el('div', 'lat-mini'); const i = el('i'); i.style.width = Math.min(100, Math.max(2, p.cpu * 2)) + '%'; b.append(i); top.append(l, b);
    });
    if (!(r.top || []).length) top.append(el('div', 'lat-sub', 'Instale o psutil (pip install psutil) para ver os processos.'));
    $('lat-rodape').textContent = tempo(r.ligado_ha);
  }

  let busy = false;
  async function ciclo() {
    if (busy || !caixa.offsetParent) return;                 // escondida (modo HUD ou tela pequena)
    if (window.LUNDERCODE_PAUSADO && window.LUNDERCODE_PAUSADO()) return;
    if (!document.getElementById('pag-chat').classList.contains('ativa')) return;
    busy = true;
    try { desenhar(await E.api('/api/sistema?detalhe=1')); $('lat-vivo').classList.add('on'); }
    catch (e) { $('lat-vivo').classList.remove('on'); }
    finally { busy = false; }
  }
  // ---- painel do computador: recolhido por padrão (menos ruído na conversa) ----
  const HUD = document.getElementById('hud');
  const btnPC = document.getElementById('btn-pc');
  const btnFechar = document.getElementById('lat-fechar');
  const CHAVE = 'lundercode_pc_aberto';
  function abertoSalvo() { try { return localStorage.getItem(CHAVE) === '1'; } catch (e) { return false; } }
  function aplicar(aberto) {
    caixa.classList.toggle('recolhida', !aberto);
    if (HUD) HUD.classList.toggle('pc-aberto', aberto);
    if (btnPC) { btnPC.setAttribute('aria-pressed', aberto ? 'true' : 'false'); btnPC.classList.toggle('ok', aberto); }
    try { localStorage.setItem(CHAVE, aberto ? '1' : '0'); } catch (e) { /* sem armazenamento */ }
    if (aberto) setTimeout(ciclo, 30);
  }
  const alternar = () => aplicar(caixa.classList.contains('recolhida'));
  aplicar(abertoSalvo());
  if (btnPC) btnPC.addEventListener('click', alternar);
  if (btnFechar) btnFechar.addEventListener('click', () => { aplicar(false); if (btnPC) btnPC.focus(); });
  E.alternarComputador = alternar;

  setInterval(ciclo, 3000);
  window.addEventListener('lundercode-retomar', ciclo);
  document.querySelector('nav button[data-pag="chat"]').addEventListener('click', () => setTimeout(ciclo, 50));
  setTimeout(ciclo, 600);
})();
