// LunderCode — extras da interface: temas, sugestões no chat e organização dos Ajustes.
(function () {
  'use strict';
  const H = { 'Content-Type': 'application/json', 'X-LunderCode-Token': window.LUNDERCODE.token };
  const $ = (s, r) => (r || document).querySelector(s);
  const el = (t, c, x) => { const e = document.createElement(t); if (c) e.className = c; if (x !== undefined) e.textContent = x; return e; };
  async function api(c, b) {
    const r = await fetch(c, { method: b !== undefined ? 'POST' : 'GET', headers: H, body: b !== undefined ? JSON.stringify(b) : undefined });
    if (!r.ok) throw new Error('erro ' + r.status);
    return r.json();
  }
  const aviso = (m, ms) => window.LunderCode && window.LunderCode.toast(m, ms);

  // ---- planeta de fundo: a paleta do app é fixa; aqui o botão controla só o planeta (intenso / suave / desligado) ----
  const PLANETA = [
    { id: 'intenso', nome: 'Intenso', dica: 'Planeta em destaque' },
    { id: 'suave', nome: 'Suave', dica: 'Mais discreto, texto mais legível' },
    { id: 'desligado', nome: 'Desligado', dica: 'Só o céu escuro; economiza bateria' }
  ];
  const guardado = (() => { try { const v = localStorage.getItem('lundercode_planeta'); return PLANETA.some((x) => x.id === v) ? v : 'intenso'; } catch (e) { return 'intenso'; } })();
  function tema(id) {
    const t = PLANETA.find((x) => x.id === id) || PLANETA[0];
    document.documentElement.dataset.planeta = t.id;
    document.documentElement.dataset.tema = 'galaxia';
    $('#btn-tema').title = 'Planeta de fundo: ' + t.nome + ' (clique para mudar)';
    document.querySelectorAll('#pop-temas button').forEach((b) => b.classList.toggle('ativo', b.dataset.id === t.id));
    window.dispatchEvent(new CustomEvent('lundercode-tema', { detail: { id: 'galaxia', rot: 0, planeta: t.id } }));
    try { localStorage.setItem('lundercode_planeta', t.id); } catch (e) { /* sem storage */ }
  }
  const pop = el('div', 'pop-temas'); pop.id = 'pop-temas'; pop.hidden = true;
  pop.appendChild(el('h4', '', 'Planeta de fundo'));
  const grade = el('div', 'temas-grade planeta-lista'); pop.appendChild(grade);
  PLANETA.forEach((t) => {
    const b = el('button', 'planeta-op'); b.type = 'button'; b.dataset.id = t.id; b.title = t.dica;
    b.appendChild(el('b', '', t.nome)); b.appendChild(el('small', '', t.dica));
    b.addEventListener('click', (e) => { e.stopPropagation(); tema(t.id); }); grade.appendChild(b);
  });
  // núcleo (esfera animada da tela inicial): liga/desliga e guarda a escolha
  const bn = el('button', 'planeta-op'); bn.type = 'button';
  function nucleo(on) {
    document.documentElement.dataset.nucleo = on ? 'on' : 'off';
    bn.textContent = '';
    bn.appendChild(el('b', '', 'Núcleo: ' + (on ? 'ligado' : 'desligado')));
    bn.appendChild(el('small', '', on ? 'Esfera animada que reage à sua voz' : 'Só o planeta na tela inicial'));
    try { localStorage.setItem('lundercode_nucleo', on ? 'on' : 'off'); } catch (e) { /* sem storage */ }
  }
  bn.addEventListener('click', (e) => { e.stopPropagation(); nucleo(document.documentElement.dataset.nucleo === 'off'); });
  pop.appendChild(bn);
  nucleo((() => { try { return localStorage.getItem('lundercode_nucleo') !== 'off'; } catch (e) { return true; } })());
  document.body.appendChild(pop);
  $('#btn-tema').addEventListener('click', (e) => { e.stopPropagation(); pop.hidden = !pop.hidden; });
  document.addEventListener('click', (e) => { if (!pop.hidden && !pop.contains(e.target)) pop.hidden = true; });
  document.addEventListener('keydown', (e) => { if (e.key === 'Escape') pop.hidden = true; });
  tema(guardado);

  // ---- sugestões no chat (somem depois da primeira pergunta) ----
  const SUG = ['Explique um assunto difícil de forma simples', 'Me ajude a planejar meu dia', 'Escreva um script em Python', 'Resuma um texto que vou colar'];
  const box = $('#sugestoes');
  SUG.forEach((s) => { const c = el('span', 'sug', s); c.addEventListener('click', () => { $('#txt').value = s; $('#btn-enviar').click(); }); box.appendChild(c); });
  new MutationObserver(() => { box.hidden = $('#msgs').children.length > 1; }).observe($('#msgs'), { childList: true });

  // ---- atalhos visuais do Laboratório ----
  (function ligarAtalhosLab() {
    const ir = () => { const b = document.querySelector('#menu nav [data-pag=laboratorio]'); if (b) b.click(); };
    const btn = document.getElementById('p-oc-ir'); if (btn) btn.addEventListener('click', ir);
  })();

  // Ajustes: o formulário gigante vira seções que abrem e fecham (as de cada <h3>); os campos continuam dentro do mesmo form
  (function agruparAjustes() {
    const f = document.getElementById('form-ajustes'); if (!f) return;
    const filhos = Array.from(f.children), fim = filhos[filhos.length - 1];
    let det = null, corpo = null;
    const abrir = (titulo, h3, aberta) => {
      det = document.createElement('details'); det.className = 'sec-aj'; det.open = !!aberta;
      const sm = document.createElement('summary');
      if (h3) sm.appendChild(h3); else { const t = document.createElement('h3'); t.textContent = titulo; sm.appendChild(t); }
      corpo = document.createElement('div'); corpo.className = 'sec-corpo';
      det.append(sm, corpo); f.insertBefore(det, fim);
    };
    abrir('Geral e IA local', null, true);
    filhos.forEach((n) => {
      if (n === fim) return;
      if (n.tagName === 'H3') abrir('', n, false); else corpo.appendChild(n);
    });
    // se o navegador achar um campo inválido dentro de uma seção fechada, abre ela
    f.addEventListener('invalid', (e) => { const d = e.target.closest && e.target.closest('details'); if (d) d.open = true; }, true);
  })();
})();
