// Mente: rede de neurônios, estudos autônomos, curiosidade, autoaperfeiçoamento e vídeos.
// Tudo é dado real de /api/...; nada é simulado na interface.
(function () {
  'use strict';

  const TOKEN = window.LUNDERCODE.token;
  const H = { 'Content-Type': 'application/json', 'X-LunderCode-Token': TOKEN };
  const $ = (s, r) => (r || document).querySelector(s);
  const el = (tag, classe, texto) => {
    const e = document.createElement(tag);
    if (classe) e.className = classe;
    if (texto !== undefined) e.textContent = texto;
    return e;
  };
  const chip = (texto, classe) => el('span', 'mente-chip' + (classe ? ' ' + classe : ''), texto);

  function aviso(msg, ms) {
    const t = $('#toast');
    if (!t) return;
    t.textContent = msg; t.hidden = false;
    clearTimeout(aviso.t);
    aviso.t = setTimeout(() => { t.hidden = true; }, ms || 4200);
  }

  async function api(caminho, corpo) {
    const metodo = corpo !== undefined ? 'POST' : 'GET';
    let ultimo = null;
    for (let tentativa = 0; tentativa < (metodo === 'GET' ? 2 : 1); tentativa++) {
      try {
        const r = await fetch(caminho, {
          method: metodo,
          headers: H,
          body: corpo !== undefined ? JSON.stringify(corpo) : undefined,
        });
        let dados = {};
        try { dados = await r.json(); } catch (e) { dados = {}; }
        if (!r.ok) throw new Error(dados.erro || ('erro ' + r.status));
        return dados;
      } catch (e) {
        ultimo = e;
        // GET é idempotente: uma nova tentativa cobre uma conexão local fechada sem resposta.
        if (metodo !== 'GET' || tentativa === 1) break;
        await new Promise((ok) => setTimeout(ok, 250));
      }
    }
    throw ultimo || new Error('falha de rede');
  }

  const estado = { visao: null, aba: 'neuronios', neu: null, sel: null, grafo: null,
    estudo: null, video: null, diag: null, comparacao: null, timer: 0, ocupado: false };

  function pararTimer() { if (estado.timer) { clearTimeout(estado.timer); estado.timer = 0; } }

  function cartao(titulo) {
    const c = el('div', 'mente-cartao');
    if (titulo) c.appendChild(el('h3', '', titulo));
    return c;
  }

  function campo(rotulo, input) {
    const l = el('label');
    l.appendChild(el('span', '', rotulo));
    l.appendChild(input);
    return l;
  }

  function botao(texto, aoClicar, classe) {
    const b = el('button', 'hud' + (classe ? ' ' + classe : ''), texto);
    b.type = 'button';
    b.addEventListener('click', aoClicar);
    return b;
  }

  function kpi(rotulo, valor) {
    const k = el('div', 'mente-kpi');
    k.appendChild(el('b', '', String(valor)));
    k.appendChild(document.createTextNode(rotulo));
    return k;
  }

  function corEstado(e) {
    return e === 'validado' ? 'ok' : e === 'precisa_revisar' ? 'ruim' : e === 'experimentado' ? 'aviso' : '';
  }

  function barra(fracao) {
    const b = el('div', 'mente-barra');
    const i = el('i');
    i.style.width = Math.max(0, Math.min(100, Math.round(fracao * 100))) + '%';
    b.appendChild(i);
    return b;
  }

  // ---------------- visão geral ----------------

  function renderResumo() {
    const v = estado.visao;
    if (!v) return;
    const n = v.neuronios || {}, c = (v.curiosidade && v.curiosidade.resumo) || {};
    $('#mente-resumo').textContent =
      `${n.total || 0} neurônio(s) · ${n.conexoes || 0} conexão(ões) · ` +
      `${(c.por_estado || {}).proposta || 0} oportunidade(s) · ` +
      `${(v.estudos || {}).itens ? v.estudos.itens.length : 0} estudo(s) · ` +
      `${(v.videos || {}).itens ? v.videos.itens.length : 0} vídeo(s)`;
    const badge = $('#badge-mente');
    if (badge) badge.textContent = (n.precisa_revisar || 0) ? String(n.precisa_revisar) : '';
  }

  async function carregar() {
    try {
      estado.visao = await api('/api/mente');
      renderResumo();
      render();
    } catch (e) {
      $('#mente-painel').replaceChildren(el('div', 'mente-erro', 'não consegui carregar a Mente: ' + e.message));
    }
  }

  function render() {
    pararTimer();
    const painel = $('#mente-painel');
    painel.replaceChildren();
    const v = estado.visao || {};
    if (estado.aba === 'neuronios') return renderNeuronios(painel, v);
    if (estado.aba === 'estudos') return renderEstudos(painel, v);
    if (estado.aba === 'curiosidade') return renderCuriosidade(painel, v);
    if (estado.aba === 'aperfeicoamento') return renderAperfeicoamento(painel, v);
    if (estado.aba === 'videos') return renderVideos(painel, v);
  }

  // ---------------- neurônios ----------------

  async function renderNeuronios(painel, v) {
    const resumo = v.neuronios || {};
    if (!estado.neu || !estado.neu.itens) {
      estado.neu = { itens: [], categorias: resumo.categorias || {}, estados: resumo.estados || {},
        tipos_conexao: resumo.tipos_conexao || {} };
    }
    const kpis = el('div', 'mente-kpis');
    kpis.appendChild(kpi('neurônios', resumo.total || 0));
    kpis.appendChild(kpi('conexões', resumo.conexoes || 0));
    kpis.appendChild(kpi('confiança média', Math.round((resumo.confianca_media || 0) * 100) + '%'));
    kpis.appendChild(kpi('precisa revisar', resumo.precisa_revisar || 0));
    painel.appendChild(kpis);

    const grade = el('div', 'mente-grade');
    const esquerda = cartao();
    const direita = cartao();
    grade.append(esquerda, direita);
    painel.appendChild(grade);

    // busca e filtros
    const form = el('div', 'mente-form');
    const busca = el('input'); busca.type = 'search'; busca.placeholder = 'Buscar título, conteúdo, tag ou área…';
    const filtros = el('div', 'mente-acoes');
    const cat = el('select');
    const optTodas = el('option', '', 'Todas as categorias'); optTodas.value = ''; cat.appendChild(optTodas);
    Object.entries(v.neuronios && v.neuronios.categorias || {}).forEach(([k, nome]) => {
      const o = el('option', '', nome); o.value = k; cat.appendChild(o);
    });
    const est = el('select');
    const optE = el('option', '', 'Todos os estados'); optE.value = ''; est.appendChild(optE);
    Object.entries(v.neuronios && v.neuronios.estados || {}).forEach(([k, nome]) => {
      const o = el('option', '', nome); o.value = k; est.appendChild(o);
    });
    const bBuscar = botao('Buscar', () => carregarNeuronios(busca.value, cat.value, est.value, esquerda, direita));
    const bNovo = botao('Novo neurônio', () => formNeuronio(direita, null), 'forte');
    filtros.append(cat, est, bBuscar, bNovo);
    form.append(busca, filtros);
    busca.addEventListener('keydown', (e) => { if (e.key === 'Enter') carregarNeuronios(busca.value, cat.value, est.value, esquerda, direita); });
    esquerda.appendChild(form);

    const lista = el('div', 'mente-lista');
    lista.id = 'mente-lista-neu';
    esquerda.appendChild(lista);
    const grafo = el('div');
    grafo.id = 'mente-grafo';
    esquerda.appendChild(el('h4', '', 'Rede de conexões'));
    esquerda.appendChild(grafo);

    direita.appendChild(el('div', 'mente-vazio', 'Selecione um neurônio para ver o conteúdo, as fontes e as conexões.'));

    await carregarNeuronios('', '', '', esquerda, direita);
  }

  async function carregarNeuronios(q, categoria, estadoFiltro, esquerda, direita) {
    try {
      const lista = await api(`/api/neuronios?q=${encodeURIComponent(q)}&categoria=${encodeURIComponent(categoria)}&estado=${encodeURIComponent(estadoFiltro)}&limite=300`);
      estado.neu = lista;
      const cont = $('#mente-lista-neu');
      if (!cont) return;
      cont.replaceChildren();
      if (!lista.itens.length) {
        cont.appendChild(el('div', 'mente-vazio', 'Nenhum neurônio. Crie um ou rode um estudo.'));
      }
      lista.itens.forEach((item) => {
        const d = el('div', 'mente-item' + (estado.sel === item.id ? ' sel' : ''));
        d.appendChild(el('b', '', item.titulo));
        const linha = el('small', '', `${item.categoria_nome} · ${item.estado_nome} · ${Math.round(item.confianca * 100)}% · ${item.area || 'sem área'}`);
        d.appendChild(linha);
        d.addEventListener('click', () => detalharNeuronio(item.id, direita));
        cont.appendChild(d);
      });
      // o grafo é secundário: se falhar, a lista continua utilizável
      try {
        const tudo = await api('/api/neuronios/exportar');
        estado.grafo = tudo;
        const g = $('#mente-grafo');
        if (g) { g.replaceChildren(); desenharRede(g, tudo); }
      } catch (e) {
        const g = $('#mente-grafo');
        if (g) g.replaceChildren(el('div', 'mente-erro', 'grafo indisponível: ' + e.message));
      }
    } catch (e) {
      aviso('neurônios: ' + e.message);
    }
  }

  function desenharRede(cont, dados) {
    const ns = 'http://www.w3.org/2000/svg';
    const svg = document.createElementNS(ns, 'svg');
    svg.setAttribute('class', 'mente-rede');
    svg.setAttribute('viewBox', '0 0 800 430');
    svg.setAttribute('role', 'img');
    svg.setAttribute('aria-label', 'Rede de neurônios e conexões');
    const nos = (dados.neuronios || []).slice(0, 140);
    if (!nos.length) { cont.appendChild(el('div', 'mente-vazio', 'A rede ainda está vazia.')); return; }
    const pos = new Map();
    nos.forEach((n, i) => {
      const ang = (i / nos.length) * Math.PI * 2;
      const raio = 90 + 90 * ((i % 5) / 4);
      pos.set(n.id, { x: 400 + Math.cos(ang) * raio, y: 215 + Math.sin(ang) * raio * 0.72 });
    });
    (dados.conexoes || []).forEach((c) => {
      const a = pos.get(c.origem_id), b = pos.get(c.destino_id);
      if (!a || !b) return;
      const l = document.createElementNS(ns, 'line');
      l.setAttribute('x1', a.x); l.setAttribute('y1', a.y);
      l.setAttribute('x2', b.x); l.setAttribute('y2', b.y);
      l.setAttribute('stroke', c.tipo === 'contradiz' ? '#ff6b6b' : '#415A77');
      l.setAttribute('stroke-width', String(0.6 + (c.intensidade || 0.5)));
      l.setAttribute('opacity', '0.65');
      svg.appendChild(l);
    });
    nos.forEach((n) => {
      const p = pos.get(n.id);
      const g = document.createElementNS(ns, 'g');
      g.style.cursor = 'pointer';
      const cir = document.createElementNS(ns, 'circle');
      cir.setAttribute('cx', p.x); cir.setAttribute('cy', p.y);
      cir.setAttribute('r', String(5 + (n.confianca || 0.5) * 6));
      cir.setAttribute('fill', n.estado === 'validado' ? '#59ff8c' : n.estado === 'precisa_revisar' ? '#ff6b6b' : n.estado === 'experimentado' ? '#ffb74d' : '#94A4B7');
      cir.setAttribute('stroke', '#0A1622'); cir.setAttribute('stroke-width', '1.5');
      g.appendChild(cir);
      const t = document.createElementNS(ns, 'text');
      t.setAttribute('x', p.x + 9); t.setAttribute('y', p.y + 3);
      t.textContent = String(n.titulo || '').slice(0, 26);
      g.appendChild(t);
      g.addEventListener('click', () => detalharNeuronio(n.id, $('#mente-painel .mente-grade .mente-cartao:last-child')));
      svg.appendChild(g);
    });
    cont.appendChild(svg);
  }

  async function detalharNeuronio(id, direita) {
    estado.sel = id;
    document.querySelectorAll('#mente-lista-neu .mente-item').forEach((n) => n.classList.remove('sel'));
    try {
      const r = await api('/api/neuronios/item?id=' + encodeURIComponent(id));
      const item = r.item;
      direita.replaceChildren();
      const topo = el('div', 'mente-acoes');
      topo.appendChild(botao('Editar', () => formNeuronio(direita, item)));
      topo.appendChild(botao('Apagar', async () => {
        if (!confirm('Apagar este neurônio e suas conexões?')) return;
        try { await api('/api/neuronios/apagar', { id: item.id }); estado.sel = null; await carregar(); aviso('neurônio apagado'); }
        catch (e) { aviso(e.message); }
      }, 'perigo'));
      direita.appendChild(topo);

      const det = el('div', 'mente-detalhe');
      const h = el('h3', '', item.titulo);
      det.appendChild(h);
      const tags = el('div');
      tags.appendChild(chip(item.categoria_nome));
      tags.appendChild(chip(item.estado_nome, corEstado(item.estado)));
      tags.appendChild(chip('confiança ' + Math.round(item.confianca * 100) + '%'));
      tags.appendChild(chip('v' + item.versao));
      tags.appendChild(chip('usos ' + item.usos));
      det.appendChild(tags);
      if (item.descricao) det.appendChild(el('p', '', item.descricao));
      det.appendChild(el('h4', '', 'Conteúdo'));
      det.appendChild(el('p', '', item.conteudo));
      if (item.procedimento) { det.appendChild(el('h4', '', 'Procedimento')); det.appendChild(el('p', '', item.procedimento)); }
      if (item.limitacoes) { det.appendChild(el('h4', '', 'Limitações')); det.appendChild(el('p', '', item.limitacoes)); }
      if (item.fontes && item.fontes.length) {
        det.appendChild(el('h4', '', 'Fontes'));
        item.fontes.forEach((f) => det.appendChild(el('div', 'fonte', f)));
      }
      if (item.exemplos && item.exemplos.length) {
        det.appendChild(el('h4', '', 'Exemplos'));
        item.exemplos.slice(0, 6).forEach((x) => det.appendChild(el('div', 'fonte', x)));
      }
      det.appendChild(el('h4', '', 'Conexões (' + (item.conexoes || []).length + ')'));
      (item.conexoes || []).forEach((c) => {
        const outro = c.origem_id === item.id ? c.destino_titulo : c.origem_titulo;
        const d = el('div', 'mente-item');
        d.appendChild(el('b', '', c.tipo_nome + ' · ' + outro));
        d.appendChild(el('small', '', c.justificativa));
        d.addEventListener('click', () => detalharNeuronio(c.origem_id === item.id ? c.destino_id : c.origem_id, direita));
        det.appendChild(d);
      });
      det.appendChild(el('h4', '', 'Conectar a outro neurônio'));
      det.appendChild(formConexao(item));
      det.appendChild(el('h4', '', 'Consolidar / dividir'));
      det.appendChild(formConsolidar(item, direita));
      direita.appendChild(det);
    } catch (e) { aviso(e.message); }
  }

  function formConexao(item) {
    const f = el('div', 'mente-form');
    const alvo = el('select');
    const op = el('option', '', 'Escolha o destino…'); op.value = ''; alvo.appendChild(op);
    ((estado.neu && estado.neu.itens) || []).forEach((n) => {
      if (n.id === item.id) return;
      const o = el('option', '', n.titulo); o.value = n.id; alvo.appendChild(o);
    });
    const tipo = el('select');
    Object.entries((estado.neu && estado.neu.tipos_conexao) || {}).forEach(([k, nome]) => {
      const o = el('option', '', nome); o.value = k; tipo.appendChild(o);
    });
    const just = el('input'); just.placeholder = 'Justificativa verificável (obrigatória)';
    const inten = el('input'); inten.type = 'number'; inten.min = '0'; inten.max = '1'; inten.step = '0.1'; inten.value = '0.6';
    f.append(campo('Destino', alvo), campo('Tipo', tipo), campo('Justificativa', just), campo('Intensidade', inten));
    f.appendChild(botao('Conectar', async () => {
      try {
        await api('/api/neuronios/conectar', { origem: item.id, destino: alvo.value, tipo: tipo.value,
          justificativa: just.value, intensidade: Number(inten.value) });
        aviso('conexão criada'); await carregar();
      } catch (e) { aviso(e.message); }
    }));
    return f;
  }

  function formConsolidar(item, direita) {
    const f = el('div', 'mente-form');
    const alvo = el('select');
    const op = el('option', '', 'Escolha o neurônio equivalente…'); op.value = ''; alvo.appendChild(op);
    ((estado.neu && estado.neu.itens) || []).forEach((n) => {
      if (n.id === item.id) return;
      const o = el('option', '', n.titulo); o.value = n.id; alvo.appendChild(o);
    });
    f.appendChild(campo('Consolidar com', alvo));
    const acoes = el('div', 'mente-acoes');
    acoes.appendChild(botao('Consolidar', async () => {
      if (!alvo.value) return aviso('escolha o neurônio');
      try { await api('/api/neuronios/consolidar', { principal: item.id, secundario: alvo.value }); aviso('consolidado'); await carregar(); }
      catch (e) { aviso(e.message); }
    }));
    acoes.appendChild(botao('Dividir em dois', async () => {
      try { await api('/api/neuronios/dividir', { id: item.id }); aviso('dividido; revise as partes'); await carregar(); }
      catch (e) { aviso(e.message); }
    }));
    acoes.appendChild(botao('Ajudou', async () => {
      try { await api('/api/neuronios/uso', { id: item.id, sucesso: true }); await detalharNeuronio(item.id, direita); }
      catch (e) { aviso(e.message); }
    }));
    acoes.appendChild(botao('Atrapalhou', async () => {
      try { await api('/api/neuronios/uso', { id: item.id, sucesso: false }); await detalharNeuronio(item.id, direita); }
      catch (e) { aviso(e.message); }
    }));
    f.appendChild(acoes);
    return f;
  }

  function formNeuronio(direita, item) {
    direita.replaceChildren();
    const c = cartao(item ? 'Editar neurônio' : 'Novo neurônio');
    const f = el('div', 'mente-form');
    const titulo = el('input'); titulo.value = item ? item.titulo : '';
    const desc = el('input'); desc.value = item ? item.descricao : '';
    const area = el('input'); area.value = item ? item.area : '';
    const cat = el('select');
    Object.entries((estado.neu && estado.neu.categorias) || {}).forEach(([k, nome]) => {
      const o = el('option', '', nome); o.value = k; if (item && item.categoria === k) o.selected = true; cat.appendChild(o);
    });
    const est = el('select');
    Object.entries((estado.neu && estado.neu.estados) || {}).forEach(([k, nome]) => {
      const o = el('option', '', nome); o.value = k; if (item && item.estado === k) o.selected = true; est.appendChild(o);
    });
    const conf = el('input'); conf.type = 'number'; conf.min = '0'; conf.max = '1'; conf.step = '0.05';
    conf.value = String(item ? item.confianca : 0.5);
    const tags = el('input'); tags.value = item ? (item.tags || []).join(', ') : '';
    const conteudo = el('textarea'); conteudo.value = item ? item.conteudo : '';
    const proc = el('textarea'); proc.value = item ? item.procedimento : '';
    const fontes = el('input'); fontes.value = item ? (item.fontes || []).join(', ') : '';
    const lim = el('textarea'); lim.value = item ? item.limitacoes : '';
    f.append(campo('Título', titulo), campo('Descrição', desc), campo('Área', area), campo('Categoria', cat),
      campo('Estado', est), campo('Confiança (0 a 1)', conf), campo('Tags (vírgula)', tags),
      campo('Conteúdo', conteudo), campo('Procedimento (opcional)', proc),
      campo('Fontes (vírgula)', fontes), campo('Limitações', lim));
    const acoes = el('div', 'mente-acoes');
    acoes.appendChild(botao('Salvar', async () => {
      const dados = { titulo: titulo.value, descricao: desc.value, area: area.value, categoria: cat.value,
        estado: est.value, confianca: Number(conf.value), tags: tags.value, conteudo: conteudo.value,
        procedimento: proc.value, fontes: fontes.value, limitacoes: lim.value };
      try {
        if (item) { dados.id = item.id; await api('/api/neuronios/atualizar', dados); }
        else { const r = await api('/api/neuronios/criar', dados); estado.sel = r.item.id; }
        aviso('salvo'); await carregar();
      } catch (e) { aviso(e.message); await carregar(); }
    }, 'forte'));
    acoes.appendChild(botao('Cancelar', () => render()));
    f.appendChild(acoes);
    c.appendChild(f);
    direita.appendChild(c);
    direita.appendChild(cartaoContexto());
  }

  function cartaoContexto() {
    const c = cartao('Testar recuperação de contexto');
    const f = el('div', 'mente-form');
    const q = el('input'); q.placeholder = 'Ex.: como configurar o Blender para exportar GLB';
    const saida = el('div', 'mente-detalhe');
    f.appendChild(campo('Consulta', q));
    f.appendChild(botao('Recuperar', async () => {
      saida.replaceChildren();
      try {
        const r = await api('/api/neuronios/contexto?q=' + encodeURIComponent(q.value) + '&limite=8');
        if (!r.usados.length) saida.appendChild(el('p', '', 'Nenhum conhecimento relevante.'));
        r.usados.forEach((u) => saida.appendChild(el('div', 'fonte', `${u.titulo} · ${u.estado} · ${Math.round(u.confianca * 100)}%`)));
        if (r.texto) { const p = el('p', '', r.texto); saida.appendChild(p); }
      } catch (e) { saida.appendChild(el('div', 'mente-erro', e.message)); }
    }));
    f.appendChild(saida);
    c.appendChild(f);
    return c;
  }

  // ---------------- estudos ----------------

  function renderEstudos(painel, v) {
    const grade = el('div', 'mente-grade');
    const esq = cartao('Novo estudo autônomo');
    const dir = cartao('Estudos');
    grade.append(esq, dir);
    painel.appendChild(grade);

    const f = el('div', 'mente-form');
    const tema = el('input'); tema.placeholder = 'Tema (ex.: testes com pytest em projetos grandes)';
    const objetivo = el('input'); objetivo.placeholder = 'Objetivo observável (opcional)';
    f.append(campo('Tema', tema), campo('Objetivo', objetivo));
    const acoes = el('div', 'mente-acoes');
    acoes.appendChild(botao('Iniciar estudo', async () => {
      if (estado.ocupado) return;
      estado.ocupado = true;
      try {
        const r = await api('/api/estudo/iniciar', { tema: tema.value, objetivo: objetivo.value });
        estado.estudo = r.estudo.id;
        aviso('estudo iniciado');
        await atualizarVisao();
        render();
      } catch (e) { aviso(e.message); }
      finally { estado.ocupado = false; }
    }, 'forte'));
    acoes.appendChild(botao('Interromper', async () => {
      try { await api('/api/estudo/parar', {}); aviso('interrompido'); await atualizarVisao(); render(); }
      catch (e) { aviso(e.message); }
    }));
    f.appendChild(acoes);
    f.appendChild(el('p', 'nota', 'Sem modelo/pesquisa/sandbox, o estudo registra apenas o que foi realmente obtido e marca as limitações.'));
    esq.appendChild(f);
    esq.appendChild(cartaoSandboxInfo(v));

    const lista = el('div', 'mente-lista');
    ((v.estudos && v.estudos.itens) || []).forEach((e) => {
      const d = el('div', 'mente-item' + (estado.estudo === e.id ? ' sel' : ''));
      d.appendChild(el('b', '', e.tema));
      d.appendChild(el('small', '', `${e.estado_nome} · ${e.criado_em}`));
      d.addEventListener('click', () => { estado.estudo = e.id; mostrarEstudo(); });
      lista.appendChild(d);
    });
    if (!lista.children.length) lista.appendChild(el('div', 'mente-vazio', 'Nenhum estudo ainda.'));
    dir.appendChild(lista);

    const detalhe = el('div');
    detalhe.id = 'mente-estudo-detalhe';
    dir.appendChild(detalhe);
    if (estado.estudo) mostrarEstudo();
  }

  function cartaoSandboxInfo(v) {
    const c = cartao('Capacidades reais');
    const cfg = (v.config || {});
    const d = el('div', 'mente-detalhe');
    d.appendChild(chip(cfg.modelo_disponivel ? 'modelo configurado' : 'modelo não configurado', cfg.modelo_disponivel ? 'ok' : 'ruim'));
    d.appendChild(chip(cfg.sandbox ? 'sandbox autorizado' : 'sandbox desligado', cfg.sandbox ? 'aviso' : ''));
    d.appendChild(chip('pesquisa: DuckDuckGo', 'ok'));
    d.appendChild(el('p', 'nota', 'O sandbox executa código em pasta temporária, com tempo limite, mas sem isolar rede. Autorize apenas se aceitar esse risco.'));
    c.appendChild(d);
    return c;
  }

  async function mostrarEstudo() {
    const alvo = $('#mente-estudo-detalhe');
    if (!alvo || !estado.estudo) return;
    try {
      const r = await api('/api/estudo?id=' + encodeURIComponent(estado.estudo));
      const e = r.item;
      alvo.replaceChildren();
      const c = cartao(e.tema);
      c.appendChild(el('p', 'nota', `${e.estado_nome} · ${e.criado_em} · ${e.objetivo || 'sem objetivo declarado'}`));
      const tl = el('div', 'mente-timeline');
      (e.passos || []).forEach((p) => {
        const d = el('div', 'mente-passo ' + p.estado);
        d.appendChild(el('i', '', p.estado === 'concluido' ? '✓' : p.estado === 'falhou' ? '!' : p.estado === 'em_andamento' ? '…' : '·'));
        const txt = el('div');
        txt.appendChild(el('b', '', p.titulo));
        if (p.evidencia) txt.appendChild(el('small', '', p.evidencia));
        if (p.limitacao) txt.appendChild(el('small', 'mente-erro', p.limitacao));
        d.appendChild(txt);
        tl.appendChild(d);
      });
      c.appendChild(tl);
      const res = e.resultado || {};
      if (res.neuronio) {
        c.appendChild(el('h4', '', 'Conhecimento registrado'));
        c.appendChild(el('p', '', `neurônio ${res.neuronio} · estado ${res.estado_neuronio} · confiança ${Math.round((res.confianca || 0) * 100)}%`));
      }
      if (res.limitacoes && res.limitacoes.length) {
        c.appendChild(el('h4', '', 'Limitações'));
        res.limitacoes.forEach((l) => c.appendChild(el('div', 'fonte', l)));
      }
      if (res.experimento && res.experimento.saida) {
        c.appendChild(el('h4', '', 'Saída do experimento'));
        c.appendChild(el('p', '', res.experimento.saida));
      }
      if (res.erro) c.appendChild(el('p', 'mente-erro', res.erro));
      alvo.appendChild(c);
      if (!['concluido', 'interrompido', 'falhou'].includes(e.estado)) {
        estado.timer = setTimeout(mostrarEstudo, 2200);
      }
    } catch (e) { aviso(e.message); }
  }

  // ---------------- curiosidade ----------------

  function renderCuriosidade(painel, v) {
    const c = (v.curiosidade && v.curiosidade.resumo) || {};
    const kpis = el('div', 'mente-kpis');
    kpis.appendChild(kpi('propostas', (c.por_estado || {}).proposta || 0));
    kpis.appendChild(kpi('em estudo', (c.por_estado || {}).em_estudo || 0));
    kpis.appendChild(kpi('execuções hoje', c.execucoes_hoje || 0));
    kpis.appendChild(kpi('pausada', c.pausado ? 'sim' : 'não'));
    painel.appendChild(kpis);

    const grade = el('div', 'mente-grade');
    const esq = cartao('Gerar oportunidades');
    const dir = cartao('Fila de curiosidade');
    grade.append(esq, dir);
    painel.appendChild(grade);

    const f = el('div', 'mente-form');
    const ideia = el('input'); ideia.placeholder = 'Ideia para estudar (opcional)';
    f.appendChild(campo('Ideia', ideia));
    const acoes = el('div', 'mente-acoes');
    acoes.appendChild(botao('Do Brain', async () => {
      try { const r = await api('/api/curiosidade/gerar', {}); aviso((r.itens || []).length + ' oportunidade(s)'); await atualizarVisao(); render(); }
      catch (e) { aviso(e.message); }
    }, 'forte'));
    acoes.appendChild(botao('Com ideia', async () => {
      try { await api('/api/curiosidade/gerar', { ideia: ideia.value }); await atualizarVisao(); render(); }
      catch (e) { aviso(e.message); }
    }));
    acoes.appendChild(botao(c.pausado ? 'Retomar' : 'Pausar', async () => {
      try { await api('/api/config', { mente_curiosidade_ativa: !c.pausado }); await carregar(); }
      catch (e) { aviso(e.message); }
    }));
    f.appendChild(acoes);
    esq.appendChild(f);
    esq.appendChild(el('p', 'nota', `Limite atual: ${c.por_estado ? (v.config || {}).max_dia : '—'} estudo(s) autônomo(s) por dia. A curiosidade só propõe perguntas a partir de fatos observáveis.`));

    const lista = el('div', 'mente-lista');
    const itens = (v.curiosidade && v.curiosidade.itens) || [];
    if (!itens.length) lista.appendChild(el('div', 'mente-vazio', 'Nenhuma oportunidade. Gere a partir do Brain.'));
    itens.forEach((o) => {
      const d = el('div', 'mente-item');
      d.appendChild(el('b', '', o.pergunta));
      d.appendChild(el('small', '', `${o.origem_nome} · prioridade ${o.prioridade} · ${o.estado_nome}`));
      const ac = el('div', 'mente-acoes');
      ac.appendChild(botao('Estudar', async () => {
        try {
          await api('/api/curiosidade/acao', { id: o.id, acao: 'iniciar' });
          const r = await api('/api/estudo/iniciar', { tema: o.pergunta, objetivo: o.hipotese, oportunidade: o.id });
          estado.estudo = r.estudo.id; estado.aba = 'estudos'; await atualizarVisao(); render();
        } catch (e) { aviso(e.message); }
      }, 'forte'));
      ac.appendChild(botao('Descartar', async () => {
        try { await api('/api/curiosidade/acao', { id: o.id, acao: 'descartar' }); await atualizarVisao(); render(); }
        catch (e) { aviso(e.message); }
      }));
      d.appendChild(ac);
      lista.appendChild(d);
    });
    dir.appendChild(lista);
  }

  // ---------------- autoaperfeiçoamento ----------------

  function renderAperfeicoamento(painel, v) {
    const ap = v.aperfeicoamento || {};
    const cfg = v.config || {};
    const grade = el('div', 'mente-grade');
    const esq = cartao('Diagnóstico e decisão');
    const dir = cartao('Versões e experimentos');
    grade.append(esq, dir);
    painel.appendChild(grade);

    const f = el('div', 'mente-form');
    const modelo = el('input'); modelo.value = cfg.modelo || ''; modelo.placeholder = 'ex.: 9router/arsenal';
    f.appendChild(campo('Modelo avaliado', modelo));
    const acoes = el('div', 'mente-acoes');
    const saida = el('div', 'mente-detalhe');
    acoes.appendChild(botao('Analisar modelo', async () => {
      saida.replaceChildren(el('p', '', 'analisando…'));
      try {
        const r = await api('/api/aperfeicoamento/analisar', { modelo: modelo.value });
        saida.replaceChildren();
        saida.appendChild(chip(r.hospedado ? 'hospedado/roteado' : 'pesos locais declarados', r.hospedado ? 'aviso' : 'ok'));
        saida.appendChild(chip(r.pode_treinar ? 'pode treinar' : 'não pode treinar', r.pode_treinar ? 'ok' : 'ruim'));
        saida.appendChild(el('p', '', 'Licença: ' + r.licenca));
        (r.motivos || []).forEach((m) => saida.appendChild(el('div', 'fonte', '• ' + m)));
        if (r.metodo_recomendado) saida.appendChild(el('p', '', 'Método: ' + r.metodo_recomendado));
        if ((r.alternativas || []).length) {
          saida.appendChild(el('h4', '', 'Alternativas honestas'));
          r.alternativas.forEach((a) => saida.appendChild(el('div', 'fonte', '• ' + a)));
        }
      } catch (e) { saida.replaceChildren(el('div', 'mente-erro', e.message)); }
    }, 'forte'));
    acoes.appendChild(botao('Diagnosticar (6 tarefas)', async () => {
      if (!confirm('O diagnóstico faz 6 chamadas reais ao modelo e pode levar alguns minutos. Continuar?')) return;
      saida.replaceChildren(el('p', '', 'diagnosticando… não feche a aba.'));
      try {
        const r = await api('/api/aperfeicoamento/diagnosticar', { modelo: modelo.value });
        estado.diag = r.id;
        saida.replaceChildren();
        saida.appendChild(el('h4', '', 'Resultado: ' + Math.round((r.taxa_geral || 0) * 100) + '% de acerto'));
        Object.entries(r.areas || {}).forEach(([area, a]) => {
          saida.appendChild(el('div', 'fonte', `${area}: ${a.acertos}/${a.total}`));
          saida.appendChild(barra(a.taxa));
        });
        if ((r.falhas || []).length) {
          saida.appendChild(el('h4', '', 'Falhas classificadas'));
          r.falhas.forEach((x) => saida.appendChild(el('div', 'fonte', `[${x.classe}] ${x.area}: ${String(x.resposta || x.erro).slice(0, 160)}`)));
        }
        await atualizarVisao();
      } catch (e) { saida.replaceChildren(el('div', 'mente-erro', e.message)); }
    }));
    acoes.appendChild(botao('Registrar no Brain', async () => {
      if (!estado.diag) return aviso('faça um diagnóstico primeiro');
      try {
        const r = await api('/api/aperfeicoamento/registrar', { resultado: { diagnostico_id: estado.diag, modelo: modelo.value }, origem: 'diagnóstico' });
        aviso('registrado no neurônio ' + r.item.id);
      } catch (e) { aviso(e.message); }
    }));
    f.appendChild(acoes);
    f.appendChild(saida);
    esq.appendChild(f);
    esq.appendChild(el('p', 'nota', 'O diagnóstico mede o modelo atual em tarefas pequenas e reproduzíveis. Ele não prova capacidade geral nem "consciência".'));

    // datasets e versões
    const ds = el('div', 'mente-detalhe');
    ds.appendChild(el('h4', '', 'Datasets'));
    if (!(ap.datasets || []).length) ds.appendChild(el('div', 'mente-vazio', 'Nenhum dataset montado.'));
    (ap.datasets || []).forEach((d) => {
      const item = el('div', 'mente-item');
      item.appendChild(el('b', '', d.nome));
      item.appendChild(el('small', '', `${(d.meta || {}).total || 0} exemplos · ${d.criado_em}`));
      item.appendChild(el('div', 'fonte', d.pasta));
      const ac = el('div', 'mente-acoes');
      ac.appendChild(botao('Treinar', async () => {
        if (!cfg.treino_permitido) return aviso('autorize o treino nos Ajustes e configure um comando');
        if (!confirm('Executar o comando de treino configurado? Ele pode demorar e consumir GPU.')) return;
        try {
          const r = await api('/api/aperfeicoamento/treinar', { modelo_base: modelo.value, dataset_pasta: d.pasta, nome: d.nome });
          aviso(r.ok ? 'treino concluído: versão candidata' : ('não treinou: ' + (r.motivo || r.estado)));
          await carregar();
        } catch (e) { aviso(e.message); }
      }));
      ac.appendChild(botao('Montar dataset', async () => {
        if (!estado.diag) return aviso('faça um diagnóstico primeiro');
        try { const r = await api('/api/aperfeicoamento/dataset', { diagnostico_id: estado.diag, nome: 'mente' }); aviso('dataset: ' + r.pasta); await carregar(); }
        catch (e) { aviso(e.message); }
      }));
      item.appendChild(ac);
      ds.appendChild(item);
    });
    ds.appendChild(el('h4', '', 'Versões treinadas'));
    if (!(ap.versoes || []).length) ds.appendChild(el('div', 'mente-vazio', 'Nenhuma versão. O modelo-base nunca é sobrescrito.'));
    (ap.versoes || []).forEach((x) => {
      const item = el('div', 'mente-item');
      item.appendChild(el('b', '', `${x.nome} · ${x.estado_nome}`));
      item.appendChild(el('small', '', `${x.modelo_base} · ${x.criado_em}`));
      const ac = el('div', 'mente-acoes');
      ac.appendChild(botao('Reverter', async () => {
        try { const r = await api('/api/aperfeicoamento/reverter', { versao_id: x.id }); aviso('revertido; use o modelo-base ' + r.modelo_base); await carregar(); }
        catch (e) { aviso(e.message); }
      }));
      item.appendChild(ac);
      ds.appendChild(item);
    });
    const comp = el('div', 'mente-detalhe');
    comp.appendChild(el('h4', '', 'Comparar antes/depois'));
    const selBase = el('select');
    const selAjust = el('select');
    const opcaoDiag = (d) => {
      const o = el('option', '', `${d.modelo} · ${d.criado_em} · ${Math.round((d.taxa_geral || 0) * 100)}%`);
      o.value = d.id;
      return o;
    };
    (ap.diagnosticos || []).forEach((d) => { selBase.appendChild(opcaoDiag(d)); selAjust.appendChild(opcaoDiag(d)); });
    comp.append(campo('Diagnóstico base', selBase), campo('Diagnóstico ajustado', selAjust));
    const resComp = el('div', 'mente-detalhe');
    comp.appendChild(botao('Comparar', async () => {
      if (!selBase.value || !selAjust.value) return aviso('faça dois diagnósticos primeiro');
      try {
        const r = await api('/api/aperfeicoamento/comparar', { base_id: selBase.value, ajustado_id: selAjust.value });
        estado.comparacao = r;
        resComp.replaceChildren();
        resComp.appendChild(el('p', '', `ganho geral: ${(Number(r.ganho_geral || 0) * 100).toFixed(1)} pontos · ${r.melhorou ? 'melhorou' : 'NÃO melhorou'} (${r.motivo})`));
        (r.ganhos || []).forEach((g) => resComp.appendChild(el('div', 'fonte', `ganho em ${g.area}: ${(g.delta * 100).toFixed(0)} pontos`)));
        (r.regressoes || []).forEach((g) => resComp.appendChild(el('div', 'fonte', `regressão em ${g.area}: ${(g.delta * 100).toFixed(0)} pontos`)));
      } catch (e) { aviso(e.message); }
    }));
    comp.appendChild(resComp);
    comp.appendChild(el('h4', '', 'Promover candidato'));
    const selVer = el('select');
    (ap.versoes || []).forEach((x) => { const o = el('option', '', `${x.nome} · ${x.estado_nome}`); o.value = x.id; selVer.appendChild(o); });
    comp.appendChild(campo('Versão', selVer));
    comp.appendChild(botao('Promover', async () => {
      if (!estado.comparacao) return aviso('compare os dois diagnósticos primeiro');
      if (!selVer.value) return aviso('nenhuma versão candidata');
      try {
        const r = await api('/api/aperfeicoamento/promover', { versao_id: selVer.value, comparacao: estado.comparacao });
        aviso(r.ok ? 'versão promovida' : ('não promovida: ' + (r.motivo || r.estado)));
        await carregar();
      } catch (e) { aviso(e.message); }
    }, 'forte'));
    dir.appendChild(comp);
    dir.appendChild(ds);
  }

  // ---------------- vídeos ----------------

  function renderVideos(painel, v) {
    const vv = v.videos || {};
    const kpis = el('div', 'mente-kpis');
    kpis.appendChild(kpi('vídeos', (vv.itens || []).length));
    kpis.appendChild(kpi('ffmpeg', vv.ffmpeg ? 'sim' : 'não'));
    kpis.appendChild(kpi('transcritor', vv.transcritor ? 'sim' : 'não'));
    kpis.appendChild(kpi('modelo', vv.modelo ? 'sim' : 'não'));
    painel.appendChild(kpis);

    const grade = el('div', 'mente-grade');
    const esq = cartao('Enviar vídeo');
    const dir = cartao('Vídeos');
    grade.append(esq, dir);
    painel.appendChild(grade);

    const f = el('div', 'mente-form');
    const arq = el('input'); arq.type = 'file'; arq.accept = 'video/*';
    const transcricao = el('textarea'); transcricao.placeholder = 'Transcrição ou legendas (opcional; use [00:12] texto por linha)';
    f.append(campo('Arquivo', arq), campo('Transcrição (opcional)', transcricao));
    const acoes = el('div', 'mente-acoes');
    acoes.appendChild(botao('Enviar', async () => {
      if (!arq.files || !arq.files[0]) return aviso('escolha um vídeo');
      const fd = new FormData();
      fd.append('arquivo', arq.files[0]);
      if (transcricao.value.trim()) fd.append('transcricao', transcricao.value);
      try {
        const r = await fetch('/api/videos/enviar', { method: 'POST', headers: { 'X-LunderCode-Token': TOKEN }, body: fd });
        const d = await r.json();
        if (!r.ok) throw new Error(d.erro || ('erro ' + r.status));
        estado.video = d.video.id;
        aviso('vídeo recebido'); await carregar();
      } catch (e) { aviso(e.message); }
    }, 'forte'));
    f.appendChild(acoes);
    f.appendChild(el('p', 'nota', 'Sem Whisper/ffmpeg, o app não finge que assistiu: ele aceita a transcrição acima ou informa a limitação.'));
    esq.appendChild(f);

    const lista = el('div', 'mente-lista');
    if (!(vv.itens || []).length) lista.appendChild(el('div', 'mente-vazio', 'Nenhum vídeo.'));
    (vv.itens || []).forEach((x) => {
      const d = el('div', 'mente-item' + (estado.video === x.id ? ' sel' : ''));
      d.appendChild(el('b', '', x.nome));
      d.appendChild(el('small', '', `${x.estado_nome} · ${x.duracao_texto} · ${Math.round((x.tamanho || 0) / 1024 / 1024)} MB`));
      d.addEventListener('click', () => { estado.video = x.id; mostrarVideo(); });
      lista.appendChild(d);
    });
    dir.appendChild(lista);
    const det = el('div');
    det.id = 'mente-video-detalhe';
    dir.appendChild(det);
    if (estado.video) mostrarVideo();
  }

  async function mostrarVideo() {
    const alvo = $('#mente-video-detalhe');
    if (!alvo || !estado.video) return;
    try {
      const r = await api('/api/video?id=' + encodeURIComponent(estado.video));
      const x = r.item;
      alvo.replaceChildren();
      const c = cartao(x.nome);
      c.appendChild(el('p', 'nota', `${x.estado_nome} · ${x.duracao_texto} · ${x.formato}`));
      const ac = el('div', 'mente-acoes');
      ac.appendChild(botao('Processar', async () => {
        try {
          await api('/api/videos/processar', { id: x.id });
          aviso('processando…'); estado.timer = setTimeout(mostrarVideo, 2200);
        } catch (e) { aviso(e.message); }
      }, 'forte'));
      ac.appendChild(botao('Salvar no Brain', async () => {
        try { const s = await api('/api/videos/salvar', { id: x.id, aprovado: true }); aviso('salvo no neurônio ' + (s.neuronio || {}).id); await carregar(); }
        catch (e) { aviso(e.message); }
      }));
      ac.appendChild(botao('Apagar', async () => {
        if (!confirm('Apagar o vídeo e os arquivos extraídos?')) return;
        try { await api('/api/videos/apagar', { id: x.id }); estado.video = null; await carregar(); }
        catch (e) { aviso(e.message); }
      }, 'perigo'));
      c.appendChild(ac);
      if (x.erro) c.appendChild(el('p', 'mente-erro', x.erro));
      const res = x.resumo || {};
      if (res.resumo) {
        c.appendChild(el('h4', '', 'Resumo'));
        c.appendChild(el('p', '', res.resumo));
      }
      if ((res.conceitos || []).length) {
        c.appendChild(el('h4', '', 'Conceitos'));
        const t = el('div'); res.conceitos.forEach((k) => t.appendChild(chip(k))); c.appendChild(t);
      }
      if ((res.procedimentos || []).length) {
        c.appendChild(el('h4', '', 'Procedimentos'));
        res.procedimentos.forEach((p) => c.appendChild(el('div', 'fonte', '• ' + p)));
      }
      if ((res.timestamps || []).length) {
        c.appendChild(el('h4', '', 'Trechos'));
        res.timestamps.slice(0, 12).forEach((t) => c.appendChild(el('div', 'fonte', `${t.inicio} ${t.texto}`)));
      }
      if (res.limitacoes) { c.appendChild(el('h4', '', 'Limitações')); c.appendChild(el('p', 'nota', res.limitacoes)); }
      if ((x.transcricao || []).length) {
        c.appendChild(el('h4', '', 'Transcrição'));
        const box = el('div', 'mente-lista');
        x.transcricao.slice(0, 60).forEach((t) => box.appendChild(el('div', 'fonte', `${t.inicio} ${t.texto}`)));
        c.appendChild(box);
      }
      alvo.appendChild(c);
      if (!['validando', 'concluido', 'falhou', 'cancelado', 'recebido'].includes(x.estado)) {
        estado.timer = setTimeout(mostrarVideo, 2200);
      }
    } catch (e) { aviso(e.message); }
  }

  // ---------------- navegação ----------------

  async function atualizarVisao() {
    try { estado.visao = await api('/api/mente'); renderResumo(); } catch (e) { /* mantém a visão anterior */ }
  }

  function ligar() {
    document.querySelectorAll('.mente-aba').forEach((b) => {
      b.addEventListener('click', () => {
        estado.aba = b.dataset.maba;
        document.querySelectorAll('.mente-aba').forEach((x) => {
          const ativo = x === b;
          x.classList.toggle('ativa', ativo);
          x.setAttribute('aria-selected', ativo ? 'true' : 'false');
        });
        render();
      });
    });
    const atualizar = $('#mente-atualizar');
    if (atualizar) atualizar.addEventListener('click', carregar);
  }

  function abrir() {
    if (!estado.visao) carregar();
    else render();
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', ligar);
  else ligar();

  window.LunderCodeMente = { abrir, carregar };
})();
