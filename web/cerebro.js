// Second Brain: grafo dos dados reais de /api/neuronios/exportar.
(function () {
  'use strict';
  const G = { erros: ['Erros e correções', '#ff6b7a'], preferencias: ['Preferências', '#f5c451'], projeto: ['Projetos', '#4cc9ff'],
    semantica: ['Conhecimentos', '#5ef2a0'], procedural: ['Procedimentos', '#b085ff'], episodica: ['Experiências', '#ff8fd8'] };
  const H = { 'Content-Type': 'application/json', 'X-LunderCode-Token': window.LUNDERCODE.token };
  const sec = document.getElementById('pag-cerebro');
  sec.innerHTML = `<style>
#sb{position:relative;height:calc(100dvh - 110px);min-height:420px;background:#070c18;color:#e6edf7;border-radius:14px;overflow:hidden}
#sb canvas{width:100%;height:100%;touch-action:none;display:block}
#sb .topo{position:absolute;top:10px;left:10px;right:10px;display:flex;gap:6px;flex-wrap:wrap}
#sb input,#sb textarea,#sb button{background:#101a2e;color:#e6edf7;border:1px solid #2a3a5c;border-radius:8px;padding:6px 10px;font:inherit;font-size:12px}
#sb .tit{position:absolute;left:16px;bottom:12px;pointer-events:none}#sb .tit b{display:block;font-size:30px}
#sb aside{position:absolute;right:8px;bottom:8px;width:min(330px,calc(100% - 16px));max-height:65%;overflow:auto;background:#0d1628f2;border:1px solid #2a3a5c;border-radius:12px;padding:12px;font-size:12px}
#sb .texto{position:absolute;inset:0;overflow:auto;background:#070c18;padding:96px 12px 16px}#sb .texto article{border:1px solid #2a3a5c;border-radius:12px;padding:12px;margin:0 auto 10px;max-width:760px;font-size:13px;line-height:1.5;overflow-wrap:anywhere}#sb .texto p{margin:6px 0;white-space:pre-wrap}#sb .topo{z-index:2}#sb aside{z-index:3}
#sb textarea{width:100%;box-sizing:border-box;min-height:110px;margin:8px 0}#sb aside button{margin:2px}
</style><div id="sb"><canvas></canvas><div class="texto" hidden></div><div class="topo"><input type="search" placeholder="Pesquisar no cérebro" aria-label="Pesquisar"></div>
<div class="tit"><b>Second Brain</b><span></span></div><aside hidden></aside></div>`;
  const $ = (s) => sec.querySelector(s), cv = $('canvas'), cx = cv.getContext('2d'), aside = $('aside');
  let nos = [], arestas = [], filtro = '', busca = '', sel = null, z = 1, px = 0, py = 0, W = 0, Ht = 0, quadro = 0;
  const calmo = matchMedia('(prefers-reduced-motion: reduce)').matches;
  async function api(u, corpo) {
    const r = await fetch(u, { method: corpo ? 'POST' : 'GET', headers: H, body: corpo && JSON.stringify(corpo) });
    const j = await r.json(); if (!r.ok) throw new Error(j.erro || r.status); return j;
  }
  const grupo = (n) => n.area === 'erros' || (n.tags || []).includes('erro') ? 'erros' : G[n.categoria] ? n.categoria : 'semantica';
  async function carregar() {
    try {
      const d = await api('/api/neuronios/exportar'), conta = {}, chaves = Object.keys(G);
      nos = d.neuronios.map((n) => {
        const g = grupo(n), i = conta[g] = (conta[g] || 0) + 1, a = chaves.indexOf(g) * Math.PI / 3, r = 9 * Math.sqrt(i), t = i * 2.4;
        return { ...n, g, x: Math.cos(a) * 130 + Math.cos(t) * r, y: Math.sin(a) * 100 + Math.sin(t) * r, f: i };
      });
      const id = new Map(nos.map((n) => [n.id, n]));
      arestas = d.conexoes.map((c) => [id.get(c.origem_id), id.get(c.destino_id), c]).filter((e) => e[0] && e[1]);
      $('.tit span').textContent = nos.length ? `${nos.length} conhecimentos · ${arestas.length} conexões` : 'Ainda vazio. Converse no chat para ele aprender.';
      chips(conta); listar();
    } catch (e) { $('.tit span').textContent = 'Não consegui carregar: ' + e.message; }
  }
  function botao(pai, texto, acao) { const b = document.createElement('button'); b.type = 'button'; b.textContent = texto; b.onclick = acao; pai.append(b); return b; }
  function chips(conta) {
    const topo = $('.topo'); topo.querySelectorAll('button').forEach((b) => b.remove());
    const aba = botao(topo, texto.hidden ? '☰ Texto' : '◉ Grafo', () => { texto.hidden = !texto.hidden; $('.tit').hidden = !texto.hidden; chips(conta); listar(); });
    Object.entries(G).forEach(([k, [nome, cor]]) => {
      const b = botao(topo, `● ${nome} ${conta[k] || 0}`, () => { filtro = filtro === k ? '' : k; chips(conta); listar(); });
      b.style.color = cor; if (filtro === k) b.style.borderColor = cor;
    });
  }
  const limpo = (s) => String(s).normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase();
  const tudo = (n) => limpo([n.titulo, n.conteudo, n.descricao, n.area, n.origem, ...(n.tags || []), ...(n.fontes || [])].join(' '));
  const visivel = (n) => (!filtro || n.g === filtro) && (!busca || tudo(n).includes(busca));
  const texto = $('.texto');
  function el(pai, tag, conteudo) { const e = document.createElement(tag); e.textContent = conteudo || ''; pai.append(e); return e; }
  function listar() {
    if (texto.hidden) return;
    texto.textContent = '';
    if (!busca) { el(texto, 'article', 'Digite um nome ou assunto na pesquisa para ver tudo o que o Second Brain sabe sobre ele.'); return; }
    const achados = nos.filter(visivel);
    el(texto, 'article', achados.length ? `${achados.length} resultado(s)` : 'Nada encontrado sobre isso.');
    achados.slice(0, 100).forEach((n) => {
      const a = el(texto, 'article'); el(a, 'b', n.titulo).style.color = G[n.g][1];
      el(a, 'p', `${G[n.g][0]} · ${n.estado} · criado em ${n.criado_em || '?'} · atualizado em ${n.atualizado_em}`);
      el(a, 'p', n.conteudo);
      if (n.tags && n.tags.length) el(a, 'p', 'Marcadores: ' + n.tags.join(', '));
      el(a, 'p', 'Origem: ' + (n.origem || 'não registrada'));
      arestas.filter((e) => e[0] === n || e[1] === n).forEach(([x, y]) => { const o = x === n ? y : x; botao(a, '↔ ' + o.titulo, () => mostrar(o)); });
      botao(a, 'Editar ou excluir', () => mostrar(n));
      const h = botao(a, 'Ver histórico', async () => {
        h.disabled = true;
        try {
          const { item } = await api('/api/neuronios/item?id=' + encodeURIComponent(n.id));
          if (!item.historico.length) el(a, 'p', 'Sem versões anteriores registradas no grafo.');
          item.historico.forEach((v) => el(a, 'p', `${v.quando} · ${v.acao}\n${(v.dados && v.dados.conteudo) || ''}`));
        } catch (e) { h.disabled = false; el(a, 'p', 'Erro: ' + e.message); }
      });
    });
  }
  const escala = () => z * Math.min(W, Ht) / 420;
  const tela = (n, t) => [W / 2 + px + (n.x + (calmo ? 0 : Math.sin(t / 1400 + n.f) * 2)) * escala(), Ht / 2 + py + (n.y + (calmo ? 0 : Math.cos(t / 1700 + n.f) * 2)) * escala()];
  function linha(a, b, cor, alfa) { cx.globalAlpha = alfa; cx.strokeStyle = cor; cx.beginPath(); cx.moveTo(...a); cx.lineTo(...b); cx.stroke(); }
  function desenhar(t) {
    if (!sec.offsetParent) { quadro = 0; return; }
    const d = Math.min(devicePixelRatio || 1, 2); W = cv.clientWidth; Ht = cv.clientHeight;
    if (cv.width !== W * d || cv.height !== Ht * d) { cv.width = W * d; cv.height = Ht * d; }
    cx.setTransform(d, 0, 0, d, 0, 0); cx.clearRect(0, 0, W, Ht); cx.globalCompositeOperation = 'lighter';
    Object.entries(G).forEach(([k, [nome, cor]], i) => {
      const meus = nos.filter((n) => n.g === k && visivel(n)); if (!meus.length) return;
      const a = i * Math.PI / 3, ponta = [W / 2 + px + Math.cos(a) * W * 0.36 * z, Ht / 2 + py + Math.sin(a) * Ht * 0.34 * z];
      meus.slice(0, 80).forEach((n) => linha(ponta, tela(n, t), cor, 0.16));
      cx.globalAlpha = 0.9; cx.fillStyle = cor; cx.font = '11px sans-serif'; cx.textAlign = 'center'; cx.fillText(nome, ponta[0], ponta[1] - 6);
    });
    arestas.forEach(([a, b]) => { if (visivel(a) && visivel(b)) linha(tela(a, t), tela(b, t), G[a.g][1], a === sel || b === sel ? 0.95 : 0.3); });
    nos.forEach((n) => {
      const [x, y] = tela(n, t); cx.fillStyle = G[n.g][1];
      for (const [r, al] of [[11, 0.1], [n === sel ? 7 : 3.5, visivel(n) ? 0.95 : 0.08]]) { cx.globalAlpha = al; cx.beginPath(); cx.arc(x, y, r, 0, 7); cx.fill(); }
      if (n.estado === 'precisa_revisar') { cx.globalAlpha = 1; cx.strokeStyle = '#fff'; cx.beginPath(); cx.arc(x, y, 7, 0, 7); cx.stroke(); }
    });
    cx.globalAlpha = 1; cx.globalCompositeOperation = 'source-over'; quadro = requestAnimationFrame(desenhar);
  }
  function mostrar(n) {
    sel = n; aside.hidden = !n; aside.textContent = ''; if (!n) return;
    const p = (txt) => { const e = document.createElement('p'); e.textContent = txt; aside.append(e); };
    const titulo = document.createElement('b'); titulo.textContent = n.titulo; aside.append(titulo);
    p(`${G[n.g][0]} · ${n.estado} · atualizado em ${n.atualizado_em}`); p('Origem: ' + (n.origem || 'não registrada'));
    const area = document.createElement('textarea'); area.value = n.conteudo; aside.append(area);
    const salvar = async (rota, extra) => {
      try { await api('/api/neuronios/' + rota, { id: n.id, ...extra }); mostrar(null); await carregar(); } catch (e) { p('Erro: ' + e.message); }
    };
    botao(aside, 'Salvar correção', () => salvar('atualizar', { conteudo: area.value }));
    botao(aside, 'Marcar desatualizado', () => salvar('atualizar', { estado: 'precisa_revisar' }));
    const del = botao(aside, 'Excluir', () => { if (del.dataset.ok) salvar('apagar'); else { del.dataset.ok = 1; del.textContent = 'Toque de novo para excluir'; } });
    botao(aside, 'Fechar', () => mostrar(null));
    arestas.filter((e) => e[0] === n || e[1] === n).forEach(([a, b, c]) => {
      const o = a === n ? b : a; botao(aside, '↔ ' + o.titulo, () => mostrar(o)).title = c.justificativa;
    });
  }
  const dedos = new Map(); let andou = 0;
  const zoom = (f) => { z = Math.min(6, Math.max(0.4, z * f)); };
  const dist = () => { const [a, b] = [...dedos.values()]; return Math.hypot(a.offsetX - b.offsetX, a.offsetY - b.offsetY); };
  cv.onpointerdown = (e) => { cv.setPointerCapture(e.pointerId); dedos.set(e.pointerId, e); andou = dedos.size > 1 ? 99 : 0; };
  cv.onpointermove = (e) => {
    const a = dedos.get(e.pointerId); if (!a) return;
    const antes = dedos.size === 2 ? dist() : 0; dedos.set(e.pointerId, e);
    if (antes) zoom(dist() / antes); else { px += e.offsetX - a.offsetX; py += e.offsetY - a.offsetY; andou += Math.abs(e.offsetX - a.offsetX) + Math.abs(e.offsetY - a.offsetY); }
  };
  cv.onpointerup = (e) => {
    dedos.delete(e.pointerId); if (andou > 8) return;
    mostrar(nos.find((n) => { const [x, y] = tela(n, performance.now()); return visivel(n) && Math.hypot(x - e.offsetX, y - e.offsetY) < 14; }) || null);
  };
  cv.onpointercancel = (e) => dedos.delete(e.pointerId);
  cv.addEventListener('wheel', (e) => { e.preventDefault(); zoom(e.deltaY < 0 ? 1.12 : 0.89); }, { passive: false });
  $('input').oninput = (e) => { busca = limpo(e.target.value.trim()); listar(); };
  window.LunderCodeCerebro = { abrir() { carregar(); if (!quadro) quadro = requestAnimationFrame(desenhar); } };
})();
