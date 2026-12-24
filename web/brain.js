// Brain: memória persistente por projeto. Tudo aqui é dado real de /api/memoria.
(function () {
  'use strict';

  const TOKEN = window.LUNDERCODE.token;
  const H = { 'Content-Type': 'application/json', 'X-LunderCode-Token': TOKEN };
  const $ = (s, r) => (r || document).querySelector(s);
  const $$ = (s, r) => Array.from((r || document).querySelectorAll(s));
  const SVG_NS = 'http://www.w3.org/2000/svg';
  const ORDEM = ['contexto', 'arquitetura', 'preferencias', 'decisoes', 'tarefas', 'erros', 'referencias'];
  const estado = { dados: null, itens: [], sel: null, vista: 'grafo', buscaTimer: 0, carregando: false, ligado: false, formRel: [], noEls: new Map() };

  function aviso(msg, ms) {
    const t = $('#toast');
    if (!t) return;
    t.textContent = msg; t.hidden = false;
    clearTimeout(aviso.t);
    aviso.t = setTimeout(() => { t.hidden = true; }, ms || 3800);
  }

  async function api(caminho, corpo) {
    const r = await fetch(caminho, { method: corpo !== undefined ? 'POST' : 'GET', headers: H, body: corpo !== undefined ? JSON.stringify(corpo) : undefined });
    if (!r.ok) {
      let m = '';
      try { m = (await r.json()).erro; } catch (e) { /* corpo vazio */ }
      throw new Error(m || ('erro ' + r.status));
    }
    return r.json();
  }

  function el(tag, classe, texto) {
    const e = document.createElement(tag);
    if (classe) e.className = classe;
    if (texto !== undefined) e.textContent = texto;
    return e;
  }

  function bacana(data) {
    if (!data) return '';
    try {
      return new Date(data).toLocaleString('pt-BR', { dateStyle: 'short', timeStyle: 'short' });
    } catch (e) { return data; }
  }

  function botao(texto, acao, classe) {
    const b = el('button', classe || 'hud sec', texto);
    b.type = 'button';
    b.addEventListener('click', acao);
    return b;
  }

  function metaTexto(item) {
    return (item.tipo_nome || item.tipo) + ' · ' + (item.categoria_nome || item.categoria);
  }

  // ---------- carregamento ----------

  async function carregar() {
    if (estado.carregando) return;
    estado.carregando = true;
    try {
      const q = $('#brain-busca') ? $('#brain-busca').value.trim() : '';
      const cat = $('#brain-filtro-categoria') ? $('#brain-filtro-categoria').value : '';
      const tipo = $('#brain-filtro-tipo') ? $('#brain-filtro-tipo').value : '';
      const dados = await api('/api/memoria?q=' + encodeURIComponent(q) + '&categoria=' + encodeURIComponent(cat) + '&tipo=' + encodeURIComponent(tipo));
      estado.dados = dados;
      estado.itens = dados.itens || [];
      renderResumo();
      preencherFiltros();
      renderVisual();
      if (estado.sel && !estado.itens.some((i) => i.id === estado.sel)) {
        estado.sel = null;
        renderDetalhe(null);
      }
      if (estado.sel) marcarSelecionado();
    } catch (e) {
      aviso('Não consegui carregar a memória: ' + e.message, 6000);
      if ($('#brain-projeto')) $('#brain-projeto').textContent = 'Não consegui carregar o Brain agora: ' + e.message;
    } finally {
      estado.carregando = false;
    }
  }

  function preencherFiltros() {
    if (!estado.dados) return;
    const cat = $('#brain-filtro-categoria');
    if (cat && cat.options.length <= 1) {
      Object.entries(estado.dados.categorias || {}).forEach(([k, nome]) => {
        const o = document.createElement('option'); o.value = k; o.textContent = nome; cat.append(o);
      });
    }
    const tipo = $('#brain-filtro-tipo');
    if (tipo && tipo.options.length <= 1) {
      Object.entries(estado.dados.tipos || {}).forEach(([k, nome]) => {
        const o = document.createElement('option'); o.value = k; o.textContent = nome; tipo.append(o);
      });
    }
  }

  function renderResumo() {
    const box = $('#brain-resumo');
    if (!box || !estado.dados) return;
    const r = estado.dados.resumo || {};
    box.replaceChildren();
    const proj = estado.dados.projeto || {};
    let rotuloProjeto = proj.existe
      ? 'Projeto ativo: ' + proj.caminho
      : 'Projeto ativo: ' + (proj.caminho || '—') + ' (pasta não encontrada)';
    if (proj.pessoal) rotuloProjeto += ' — pasta pessoal: defina o workspace no Laboratório para separar as memórias';
    $('#brain-projeto').textContent = rotuloProjeto;
    const cartoes = [
      ['Memórias', r.total || 0, 'total'],
      ['Confirmadas', r.fatos || 0, 'fato'],
      ['Inferências', r.inferencias || 0, 'inferencia'],
      ['Fixadas', r.fixados || 0, 'fixado'],
      ['Precisam revisão', r.revisar || 0, 'revisar'],
    ];
    cartoes.forEach(([rotulo, n, classe]) => {
      const c = el('div', 'brain-stat ' + classe);
      c.append(el('strong', '', String(n)), el('span', '', rotulo));
      box.append(c);
    });
    if ((r.total || 0) > 0) {
      const limpar = botao('Esquecer tudo', () => {
        if (box.querySelector('.brain-confirmar')) return;
        const avisoBox = el('div', 'brain-confirmar');
        avisoBox.append(el('p', '', 'Isto apaga TODAS as memórias e o histórico deste projeto. Para confirmar, digite APAGAR:'));
        const entrada = document.createElement('input');
        entrada.type = 'text';
        entrada.placeholder = 'APAGAR';
        entrada.autocomplete = 'off';
        entrada.setAttribute('aria-label', 'Digite APAGAR para confirmar');
        const apagar = botao('Apagar tudo', async () => {
          if (entrada.value.trim() !== 'APAGAR') { entrada.focus(); aviso('Digite APAGAR para confirmar.'); return; }
          apagar.disabled = true;
          try {
            const x = await api('/api/memoria/limpar', { confirmar: 'APAGAR' });
            estado.sel = null; renderDetalhe(null); await carregar();
            aviso(x.apagadas + ' memória(s) esquecida(s) neste projeto.');
          } catch (e) { apagar.disabled = false; aviso(e.message); }
        }, 'hud perigo');
        apagar.disabled = true;
        entrada.addEventListener('input', () => { apagar.disabled = entrada.value.trim() !== 'APAGAR'; });
        avisoBox.append(entrada, apagar, botao('Cancelar', () => avisoBox.remove(), 'hud sec'));
        limpar.replaceWith(avisoBox);
        entrada.focus();
      }, 'hud perigo brain-limpar');
      box.append(limpar);
    }
    const obs = el('div', 'brain-obs');
    obs.append(el('span', '', 'SQLite local · separado por projeto · busca offline'));
    box.append(obs);
  }

  // ---------- grafo ----------

  function layout() {
    const grupos = new Map();
    estado.itens.forEach((item) => {
      if (!grupos.has(item.categoria)) grupos.set(item.categoria, []);
      grupos.get(item.categoria).push(item);
    });
    const presentes = ORDEM.filter((c) => grupos.has(c)).concat(Array.from(grupos.keys()).filter((c) => !ORDEM.includes(c)));
    const W = 920;
    const H = presentes.length <= 2 ? 520 : 640;
    const cx = W / 2, cy = H / 2;
    const centros = new Map();
    presentes.forEach((cat, i) => {
      if (presentes.length === 1) { centros.set(cat, { x: cx, y: cy }); return; }
      if (presentes.length === 2) {
        // Duas categorias ficam lado a lado: usa a largura da tela e deixa os rótulos respirando.
        centros.set(cat, { x: cx + (i === 0 ? -205 : 205), y: cy });
        return;
      }
      const ang = (i / presentes.length) * Math.PI * 2 - Math.PI / 2;
      const raioX = Math.min(330, 150 + presentes.length * 30);
      const raioY = Math.min(228, 132 + presentes.length * 22);
      centros.set(cat, { x: cx + Math.cos(ang) * raioX, y: cy + Math.sin(ang) * raioY });
    });
    const pos = new Map();
    centros.forEach((c, cat) => {
      const lista = grupos.get(cat) || [];
      lista.forEach((item, i) => {
        if (lista.length === 1) { pos.set(item.id, { x: c.x, y: c.y }); return; }
        const anel = Math.floor(i / 8), k = i % 8, noAnel = Math.min(8, lista.length - anel * 8);
        const ang = (k / Math.max(1, noAnel)) * Math.PI * 2 - Math.PI / 2;
        const raio = 72 + anel * 56;
        pos.set(item.id, { x: c.x + Math.cos(ang) * raio, y: c.y + Math.sin(ang) * raio * .78 });
      });
    });
    // mantém os nós dentro da área visível
    pos.forEach((p) => { p.x = Math.max(34, Math.min(W - 34, p.x)); p.y = Math.max(30, Math.min(H - 30, p.y)); });
    return { W, H, centros, pos };
  }

  function svgEl(tag, attrs) {
    const e = document.createElementNS(SVG_NS, tag);
    Object.entries(attrs || {}).forEach(([k, v]) => e.setAttribute(k, String(v)));
    return e;
  }

  // Mantém rótulos dentro da área visível, medindo o texto real (fonte e escala variam).
  function ajustarRotulo(t, largura) {
    try {
      const b = t.getBBox();
      const x = parseFloat(t.getAttribute('x')) || 0;
      if (b.x < 6) t.setAttribute('x', String(x + (6 - b.x)));
      else if (b.x + b.width > largura - 6) t.setAttribute('x', String(x - (b.x + b.width - (largura - 6))));
    } catch (e) { /* elemento ainda sem layout */ }
  }

  function renderGrafo() {
    const svg = $('#brain-svg');
    if (!svg) return;
    svg.replaceChildren();
    estado.noEls.clear();
    const l = layout();
    svg.setAttribute('viewBox', '0 0 ' + l.W + ' ' + l.H);
    svg.setAttribute('role', 'group');
    svg.setAttribute('aria-label', 'Grafo com ' + estado.itens.length + ' memória(s). Use Tab e as setas para navegar.');
    // grupos por categoria (rótulos discretos)
    l.centros.forEach((c, cat) => {
      const quantos = estado.itens.filter((i) => i.categoria === cat).length;
      const g = svgEl('g', { class: 'brain-grupo', 'data-categoria': cat });
      const area = Math.min(150, 62 + quantos * 15);
      g.append(svgEl('circle', { cx: c.x, cy: c.y, r: area, class: 'brain-grupo-area' }));
      const t = svgEl('text', { x: c.x, y: c.y - area - 10, class: 'brain-grupo-nome', 'text-anchor': 'middle' });
      t.textContent = (estado.dados.categorias && estado.dados.categorias[cat]) || cat;
      g.append(t);
      svg.append(g);
      ajustarRotulo(t, l.W);
    });
    // conexões primeiro, para ficarem atrás dos nós
    const ids = new Set(estado.itens.map((i) => i.id));
    estado.itens.forEach((item) => {
      const a = l.pos.get(item.id);
      (item.relacoes || []).forEach((destino) => {
        if (!ids.has(destino) || destino === item.id) return;
        const b = l.pos.get(destino);
        if (!a || !b) return;
        svg.append(svgEl('line', { x1: a.x, y1: a.y, x2: b.x, y2: b.y, class: 'brain-aresta' }));
      });
    });
    estado.itens.forEach((item) => {
      const p = l.pos.get(item.id);
      if (!p) return;
      const g = svgEl('g', { class: 'brain-no cat-' + item.categoria + (item.fixado ? ' fixado' : '') + (item.precisa_revisao ? ' revisar' : ''), tabindex: '0', role: 'button', 'aria-label': item.titulo + '. ' + metaTexto(item) + (item.precisa_revisao ? '. Precisa revisão.' : '') });
      g.dataset.id = item.id;
      const dica = svgEl('title', {});
      dica.textContent = item.titulo + '\n' + metaTexto(item) + (item.fonte ? '\nFonte: ' + item.fonte : '');
      g.append(dica);
      g.append(svgEl('circle', { cx: p.x, cy: p.y, r: item.fixado ? 26 : 22, class: 'brain-no-circulo' }));
      if (item.fixado) {
        const marca = svgEl('text', { x: p.x, y: p.y + 5, class: 'brain-no-pino', 'text-anchor': 'middle' });
        marca.textContent = '★';
        g.append(marca);
      }
      const rotulo = svgEl('text', { class: 'brain-no-rotulo' });
      const centro = l.centros.get(item.categoria) || { x: p.x, y: p.y };
      let dx = p.x - centro.x, dy = p.y - centro.y;
      const dist = Math.hypot(dx, dy);
      let lx = p.x, ly = p.y + (item.fixado ? 44 : 40), ancora = 'middle';
      if (dist > 1 && dy >= -.6) {
        dx /= dist; dy /= dist;
        lx = p.x + dx * 33;
        ly = p.y + dy * 33 + 4;
        ancora = dx > .25 ? 'start' : (dx < -.25 ? 'end' : 'middle');
        if (ancora === 'start') lx = Math.min(l.W - 185, lx);
        if (ancora === 'end') lx = Math.max(185, lx);
        ly = Math.max(14, Math.min(l.H - 10, ly));
      }
      rotulo.setAttribute('x', lx.toFixed(1));
      rotulo.setAttribute('y', ly.toFixed(1));
      rotulo.setAttribute('text-anchor', ancora);
      rotulo.textContent = item.titulo.length > 20 ? item.titulo.slice(0, 19) + '…' : item.titulo;
      g.append(rotulo);
      g.addEventListener('click', () => selecionar(item.id));
      g.addEventListener('keydown', (e) => {
        if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); selecionar(item.id); }
        else if (['ArrowLeft', 'ArrowRight', 'ArrowUp', 'ArrowDown'].includes(e.key)) {
          e.preventDefault();
          const vizinho = vizinhoNaDirecao(item.id, e.key, l.pos);
          if (vizinho) { const alvo = estado.noEls.get(vizinho); if (alvo) alvo.focus(); }
        }
      });
      estado.noEls.set(item.id, g);
      svg.append(g);
      ajustarRotulo(rotulo, l.W);
    });
    marcarSelecionado();
  }

  function vizinhoNaDirecao(id, tecla, pos) {
    const p = pos.get(id);
    if (!p) return null;
    let melhor = null, dist = Infinity;
    pos.forEach((q, outro) => {
      if (outro === id) return;
      const dx = q.x - p.x, dy = q.y - p.y;
      const valido = (tecla === 'ArrowLeft' && dx < -8) || (tecla === 'ArrowRight' && dx > 8) || (tecla === 'ArrowUp' && dy < -8) || (tecla === 'ArrowDown' && dy > 8);
      if (!valido) return;
      const d = dx * dx + dy * dy;
      if (d < dist) { dist = d; melhor = outro; }
    });
    return melhor;
  }

  function marcarSelecionado() {
    estado.noEls.forEach((g, id) => g.classList.toggle('sel', id === estado.sel));
    $$('#brain-lista .brain-item').forEach((b) => {
      const ativo = b.dataset.id === estado.sel;
      b.classList.toggle('sel', ativo);
      b.setAttribute('aria-current', ativo ? 'true' : 'false');
    });
  }

  // ---------- lista acessível ----------

  function renderLista() {
    const ul = $('#brain-lista');
    if (!ul) return;
    ul.replaceChildren();
    estado.itens.forEach((item) => {
      const li = el('li');
      const b = el('button', 'brain-item');
      b.type = 'button';
      b.dataset.id = item.id;
      const topo = el('span', 'brain-item-topo');
      if (item.fixado) topo.append(el('span', 'brain-pino', '★'));
      topo.append(el('strong', '', item.titulo));
      b.append(topo);
      b.append(el('span', 'brain-item-meta', metaTexto(item) + (item.fonte ? ' · ' + item.fonte : '')));
      if (item.precisa_revisao) b.append(el('span', 'brain-alerta', 'Revisar: ' + (item.tipo === 'desatualizado' ? 'informação desatualizada' : 'arquivo de origem ausente')));
      if (item.tags && item.tags.length) {
        const tags = el('span', 'brain-tags');
        item.tags.slice(0, 6).forEach((t) => tags.append(el('span', 'brain-tag', '#' + t)));
        b.append(tags);
      }
      b.addEventListener('click', () => selecionar(item.id));
      li.append(b);
      ul.append(li);
    });
    marcarSelecionado();
  }

  function renderVazio(semItens) {
    const box = $('#brain-vazio');
    if (!box) return;
    const h3 = box.querySelector('h3');
    const nota = box.querySelector('p.nota');
    const acoes = box.querySelector('.linha');
    const filtrando = !!((($('#brain-busca') || {}).value || '').trim()
      || ($('#brain-filtro-categoria') || {}).value
      || ($('#brain-filtro-tipo') || {}).value);
    if (semItens && filtrando) {
      if (h3) h3.textContent = 'Nenhuma memória encontrada';
      if (nota) nota.textContent = 'Nada corresponde a esta busca ou aos filtros. Ajuste os termos ou limpe a busca para ver todas as memórias.';
      if (acoes) acoes.hidden = true;
      return;
    }
    if (h3) h3.textContent = 'Ainda não há memórias neste projeto';
    if (nota) {
      nota.replaceChildren(
        document.createTextNode('O Brain começa vazio. Clique em '),
        Object.assign(document.createElement('b'), { textContent: 'Analisar projeto' }),
        document.createTextNode(' para registrar fatos reais dos arquivos, ou crie uma memória manualmente.'),
      );
    }
    if (acoes) acoes.hidden = false;
  }

  function renderVisual() {
    const vazio = $('#brain-vazio');
    const grafo = $('#brain-grafo');
    const lista = $('#brain-lista');
    const semItens = estado.itens.length === 0;
    renderVazio(semItens);
    if (vazio) vazio.hidden = !semItens;
    if (grafo) grafo.hidden = semItens || estado.vista !== 'grafo';
    if (lista) lista.hidden = semItens || estado.vista !== 'lista';
    if (semItens) {
      // Não deixa nós/linhas antigos focáveis escondidos depois de uma busca sem resultado.
      if (lista) lista.replaceChildren();
      if ($('#brain-svg')) $('#brain-svg').replaceChildren();
      estado.noEls.clear();
    }
    if (!semItens && estado.vista === 'grafo') renderGrafo();
    if (!semItens && estado.vista === 'lista') renderLista();
    $('#brain-vista-grafo').classList.toggle('ativa', estado.vista === 'grafo');
    $('#brain-vista-lista').classList.toggle('ativa', estado.vista === 'lista');
    $('#brain-vista-grafo').setAttribute('aria-pressed', estado.vista === 'grafo' ? 'true' : 'false');
    $('#brain-vista-lista').setAttribute('aria-pressed', estado.vista === 'lista' ? 'true' : 'false');
  }

  function mudarVista(vista) {
    estado.vista = vista;
    try { localStorage.setItem('lundercode_brain_vista', vista); } catch (e) { /* sem storage */ }
    renderVisual();
  }

  // ---------- detalhe ----------

  function nomesRelacoes() {
    const mapa = new Map();
    estado.itens.forEach((i) => mapa.set(i.id, i.titulo));
    return mapa;
  }

  async function selecionar(id) {
    try {
      const r = await api('/api/memoria/item?id=' + encodeURIComponent(id));
      estado.sel = id;
      renderDetalhe(r.item);
      marcarSelecionado();
      if (window.matchMedia('(max-width: 900px)').matches) {
        const det = $('#brain-detalhe');
        if (det) det.scrollIntoView({ behavior: 'smooth', block: 'start' });
      }
    } catch (e) { aviso(e.message); }
  }

  function renderDetalhe(item) {
    const box = $('#brain-detalhe');
    if (!box) return;
    box.replaceChildren();
    if (!item) {
      const vazio = el('div', 'brain-detalhe-vazio');
      vazio.append(el('h3', '', 'Selecione uma memória'));
      vazio.append(el('p', 'nota', 'Abra um nó do grafo ou um item da lista para ver origem, datas, arquivos e relações.'));
      box.append(vazio);
      return;
    }
    const topo = el('div', 'brain-det-topo');
    const titulo = el('div');
    titulo.append(el('p', 'olho', item.categoria_nome));
    titulo.append(el('h3', '', item.titulo));
    const badges = el('div', 'brain-badges');
    badges.append(el('span', 'brain-badge ' + item.tipo, item.tipo_nome));
    if (item.fixado) badges.append(el('span', 'brain-badge fixado', '★ Fixada'));
    if (item.precisa_revisao) badges.append(el('span', 'brain-badge revisar', 'Precisa revisão'));
    titulo.append(badges);
    topo.append(titulo);
    box.append(topo);

    if (item.precisa_revisao) {
      const a = el('div', 'brain-alerta detalhe');
      a.textContent = item.tipo === 'desatualizado'
        ? 'Esta memória foi marcada como desatualizada. Confirme antes de usar.'
        : 'Arquivo(s) de origem ausente(s): ' + (item.arquivos_ausentes || []).join(', ');
      box.append(a);
    }

    const conteudo = el('div', 'brain-conteudo-texto');
    conteudo.textContent = item.conteudo;
    box.append(conteudo);

    if (item.fonte || item.arquivos.length) {
      const origem = el('section', 'brain-secao');
      origem.append(el('h4', '', 'Origem'));
      if (item.fonte) origem.append(el('p', '', item.fonte));
      if (item.arquivos.length) {
        const ul = el('ul', 'brain-arquivos');
        item.arquivos.forEach((a) => {
          const li = el('li');
          const ausente = (item.arquivos_ausentes || []).includes(a);
          li.append(el('code', ausente ? 'ausente' : '', a));
          if (ausente) li.append(el('span', 'brain-mini', ' não encontrado'));
          ul.append(li);
        });
        origem.append(ul);
      }
      box.append(origem);
    }

    if (item.tags.length) {
      const tags = el('section', 'brain-secao');
      tags.append(el('h4', '', 'Tags'));
      const t = el('div', 'brain-tags');
      item.tags.forEach((tag) => t.append(el('span', 'brain-tag', '#' + tag)));
      tags.append(t);
      box.append(tags);
    }

    if (item.relacoes.length) {
      const rel = el('section', 'brain-secao');
      rel.append(el('h4', '', 'Relações'));
      const nomes = nomesRelacoes();
      const lista = el('div', 'brain-relacoes');
      item.relacoes.forEach((id) => {
        const b = botao(nomes.get(id) || id, () => selecionar(id), 'brain-relacao');
        lista.append(b);
      });
      rel.append(lista);
      box.append(rel);
    }

    const datas = el('dl', 'brain-datas');
    [['Criada', item.criado_em], ['Atualizada', item.atualizado_em]].forEach(([k, v]) => {
      datas.append(el('dt', '', k), el('dd', '', bacana(v)));
    });
    box.append(datas);

    const acoes = el('div', 'brain-det-acoes');
    acoes.append(botao('Editar', () => editar(item), 'hud forte'));
    acoes.append(botao(item.fixado ? 'Desafixar' : 'Fixar', async () => {
      try {
        const r = await api('/api/memoria/fixar', { id: item.id, fixado: !item.fixado });
        aviso(r.item.fixado ? 'Memória fixada.' : 'Memória desafixada.');
        await carregar();
        await selecionar(item.id);
      } catch (e) { aviso(e.message); }
    }));
    acoes.append(botao('Excluir', async () => {
      if (!confirm('Excluir a memória "' + item.titulo + '"? O histórico fica disponível apenas enquanto ela existir.')) return;
      try {
        await api('/api/memoria/apagar', { id: item.id });
        estado.sel = null; renderDetalhe(null); await carregar();
        aviso('Memória excluída.');
      } catch (e) { aviso(e.message); }
    }, 'hud perigo'));
    box.append(acoes);

    if (item.historico && item.historico.length) {
      const det = el('details', 'brain-historico');
      det.append(el('summary', '', 'Histórico (' + item.historico.length + ')'));
      item.historico.forEach((h) => {
        const linha = el('div', 'brain-hist-linha');
        linha.append(el('span', '', bacana(h.quando) + ' · ' + h.acao));
        if (h.acao !== 'restaurar') {
          linha.append(botao('Restaurar', async () => {
            try {
              await api('/api/memoria/restaurar', { historico_id: h.id });
              await carregar();
              await selecionar(item.id);
              aviso('Versão restaurada.');
            } catch (e) { aviso(e.message); }
          }, 'hud sec'));
        }
        det.append(linha);
      });
      box.append(det);
    }
  }

  // ---------- formulário ----------

  function campo(rotulo, controle) {
    const l = el('label', 'brain-campo');
    l.append(el('span', '', rotulo), controle);
    return l;
  }

  function editar(item) {
    const box = $('#brain-detalhe');
    if (!box) return;
    const novo = !item;
    item = item || { categoria: 'contexto', tipo: 'fato', titulo: '', conteudo: '', fonte: '', tags: [], arquivos: [], relacoes: [], fixado: false };
    estado.formRel = (item.relacoes || []).filter((id) => id !== item.id);
    box.replaceChildren();
    const form = el('form', 'brain-form');
    form.autocomplete = 'off';

    const topo = el('div', 'brain-det-topo');
    topo.append(el('h3', '', novo ? 'Nova memória' : 'Editar memória'));
    form.append(topo);

    const cat = document.createElement('select');
    Object.entries((estado.dados && estado.dados.categorias) || {}).forEach(([k, v]) => {
      const o = document.createElement('option'); o.value = k; o.textContent = v; o.selected = k === item.categoria; cat.append(o);
    });
    const tipo = document.createElement('select');
    Object.entries((estado.dados && estado.dados.tipos) || {}).forEach(([k, v]) => {
      const o = document.createElement('option'); o.value = k; o.textContent = v; o.selected = k === item.tipo; tipo.append(o);
    });
    const titulo = document.createElement('input'); titulo.type = 'text'; titulo.maxLength = 160; titulo.required = true; titulo.value = item.titulo;
    const conteudo = document.createElement('textarea'); conteudo.rows = 8; conteudo.required = true; conteudo.value = item.conteudo;
    const fonte = document.createElement('input'); fonte.type = 'text'; fonte.maxLength = 500; fonte.value = item.fonte || ''; fonte.placeholder = 'Ex.: LEIAME.md, conversa, decisão da equipe';
    const tags = document.createElement('input'); tags.type = 'text'; tags.value = (item.tags || []).join(', '); tags.placeholder = 'sqlite, arquitetura, preferência';
    const arquivos = document.createElement('textarea'); arquivos.rows = 3; arquivos.value = (item.arquivos || []).join('\n'); arquivos.placeholder = 'Um caminho relativo ao projeto por linha';
    const fixado = document.createElement('input'); fixado.type = 'checkbox'; fixado.checked = !!item.fixado;

    form.append(campo('Categoria', cat), campo('Tipo', tipo), campo('Título', titulo), campo('Conteúdo', conteudo),
      campo('Fonte', fonte), campo('Tags (separadas por vírgula)', tags), campo('Arquivos de origem', arquivos));

    const relBox = el('div', 'brain-rel-editor');
    relBox.append(el('h4', '', 'Relações'));
    const relSelect = document.createElement('select');
    const opcaoVazia = document.createElement('option'); opcaoVazia.value = ''; opcaoVazia.textContent = 'Escolher memória…'; relSelect.append(opcaoVazia);
    estado.itens.filter((i) => i.id !== item.id).forEach((i) => {
      const o = document.createElement('option'); o.value = i.id; o.textContent = i.titulo; relSelect.append(o);
    });
    const chips = el('div', 'brain-relacoes');
    const desenharChips = () => {
      chips.replaceChildren();
      const nomes = nomesRelacoes();
      estado.formRel.forEach((id) => {
        const b = el('button', 'brain-relacao', (nomes.get(id) || id) + ' ×');
        b.type = 'button'; b.title = 'Remover relação';
        b.addEventListener('click', () => { estado.formRel = estado.formRel.filter((x) => x !== id); desenharChips(); });
        chips.append(b);
      });
    };
    const adicionar = botao('Adicionar', () => {
      if (relSelect.value && !estado.formRel.includes(relSelect.value)) { estado.formRel.push(relSelect.value); desenharChips(); }
    }, 'hud sec');
    const linhaRel = el('div', 'linha');
    linhaRel.append(relSelect, adicionar);
    relBox.append(linhaRel, chips);
    desenharChips();
    form.append(relBox);

    const linha = el('label', 'chk brain-fixar');
    linha.append(fixado, el('span', '', 'Fixar no topo e usar como contexto prioritário'));
    form.append(linha);

    const acoes = el('div', 'brain-form-acoes');
    const salvar = el('button', 'hud forte', novo ? 'Criar memória' : 'Salvar alterações');
    salvar.type = 'submit';
    acoes.append(salvar, botao('Cancelar', () => { if (novo) renderDetalhe(null); else selecionar(item.id); }, 'hud sec'));
    form.append(acoes);

    form.addEventListener('submit', async (e) => {
      e.preventDefault();
      const dados = {
        categoria: cat.value, tipo: tipo.value, titulo: titulo.value.trim(), conteudo: conteudo.value.trim(),
        fonte: fonte.value.trim(), tags: tags.value.split(',').map((x) => x.trim()).filter(Boolean),
        arquivos: arquivos.value.split('\n').map((x) => x.trim()).filter(Boolean),
        relacoes: estado.formRel.slice(), fixado: fixado.checked,
      };
      if (novo) {
        try {
          const r = await api('/api/memoria/criar', dados);
          await carregar(); await selecionar(r.item.id); aviso('Memória criada.');
        } catch (x) { aviso(x.message); }
        return;
      }
      try {
        const r = await api('/api/memoria/atualizar', Object.assign({ id: item.id }, dados));
        await carregar(); await selecionar(r.item.id); aviso('Memória atualizada.');
      } catch (x) { aviso(x.message); }
    });
    box.append(form);
    titulo.focus();
  }

  // ---------- ações ----------

  async function analisar() {
    const b = $('#brain-analisar');
    if (b) { b.disabled = true; b.textContent = 'Analisando…'; }
    try {
      const r = await api('/api/memoria/analisar', {});
      await carregar();
      if (r.demo) { aviso('Modo de teste: a análise real do projeto só funciona com o servidor da LunderCode.', 6000); return; }
      const acoes = r.acoes || {};
      const novas = Object.values(acoes).filter((x) => x === 'criada').length;
      const atualizadas = Object.values(acoes).filter((x) => x === 'atualizada').length;
      aviso('Análise real concluída: ' + r.arquivos + ' arquivo(s), ' + novas + ' memória(s) criada(s), ' + atualizadas + ' atualizada(s).', 6000);
    } catch (e) { aviso(e.message, 6000); }
    finally { if (b) { b.disabled = false; b.textContent = 'Analisar projeto'; } }
  }

  async function exportar() {
    try {
      const r = await api('/api/memoria/exportar');
      const nome = 'brain-' + ((r.projeto && r.projeto.nome) || 'projeto').replace(/[^\w.-]+/g, '-') + '.json';
      const a = document.createElement('a');
      a.href = URL.createObjectURL(new Blob([JSON.stringify(r, null, 2)], { type: 'application/json' }));
      a.download = nome; a.click();
      setTimeout(() => URL.revokeObjectURL(a.href), 2000);
      aviso('Exportei ' + (r.itens || []).length + ' memória(s) deste projeto.');
    } catch (e) { aviso(e.message); }
  }

  function ligar() {
    if (estado.ligado) return;
    estado.ligado = true;
    $('#brain-busca').addEventListener('input', () => {
      clearTimeout(estado.buscaTimer);
      estado.buscaTimer = setTimeout(carregar, 220);
    });
    $('#brain-filtro-categoria').addEventListener('change', carregar);
    $('#brain-filtro-tipo').addEventListener('change', carregar);
    $('#brain-vista-grafo').addEventListener('click', () => mudarVista('grafo'));
    $('#brain-vista-lista').addEventListener('click', () => mudarVista('lista'));
    $('#brain-nova').addEventListener('click', () => editar(null));
    $('#brain-vazio-nova').addEventListener('click', () => editar(null));
    $('#brain-analisar').addEventListener('click', analisar);
    $('#brain-vazio-analisar').addEventListener('click', analisar);
    $('#brain-exportar').addEventListener('click', exportar);
    try { const v = localStorage.getItem('lundercode_brain_vista'); if (v === 'lista' || v === 'grafo') estado.vista = v; } catch (e) { /* sem storage */ }
  }

  async function abrir() {
    ligar();
    await carregar();
  }

  window.LunderCodeBrain = { abrir, selecionar, atualizar: carregar };
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', ligar);
  else ligar();
})();
