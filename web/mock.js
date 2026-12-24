// Servidor de mentira: deixa o HTML de teste funcionar sem Python, LunderCode Core ou internet. Só entra no arquivo de teste.
(function () {
  'use strict';
  const dorme = (ms) => new Promise((r) => setTimeout(r, ms));
  const enc = new TextEncoder();
  const F = { git: true, uv: false };
  const cfg = { nome: 'LunderCode', motor: 'core', modelo: '', pasta_trabalho: '/home/demo', temperatura: 0.7, voz_ligada: false, voz_nome: '', voz_velocidade: 1, tts_url: '', tts_chave: '', tts_modelo: '', tts_voz: '' };
  const MODELO_TESTE = '9router/arsenal';
  const sess = [];
  const json = (o, c) => new Response(JSON.stringify(o), { status: c || 200, headers: { 'Content-Type': 'application/json' } });
  function sse(ev) {
    return new Response(new ReadableStream({ async start(ctl) {
      for (const [e, d, t] of ev) { await dorme(t || 0); ctl.enqueue(enc.encode('event: ' + e + '\ndata: ' + JSON.stringify(d) + '\n\n')); }
      ctl.close();
    } }), { status: 200, headers: { 'Content-Type': 'text/event-stream' } });
  }
  function efeito(c) {
    setTimeout(() => {
      if (/astral\.sh/.test(c)) F.uv = true;
    }, 2500);
  }
  const diag = () => ({ so: 'posix', winpty: false, terminal_completo: false, git: F.git, uv: F.uv, node: true, casa: '/home/demo' });
  const RESP = '## Calculadora em Python\n\nFiz uma calculadora simples. Este é o **modo de teste**: nada aqui é real, serve só para você ver o painel flutuante.\n\nO que ela faz:\n\n- soma e subtração\n- multiplicação e divisão\n- trata divisão por zero\n\n```python\n# arquivo: calc.py\ndef calcular(a, b, op):\n    if op == "/" and b == 0:\n        return "erro"\n    return {"+": a + b, "-": a - b, "*": a * b, "/": a / b if b else 0}[op]\n\nprint(calcular(6, 3, "/"))\n```\n\nNo programa de verdade, quem responde é o seu modelo do LunderCode Core.';
  let cpu = 30;
  const sistema = () => { cpu = Math.max(5, Math.min(95, cpu + (Math.random() - 0.5) * 20)); return { cpu, ram: 58, ram_total: 16 * 2 ** 30, disco: 41, bateria: 82, na_tomada: true, nucleos: 8, ligado_ha: 93600, t: Date.now() / 1000 }; };
  // Brain: dados fixos de demonstração para o HTML de teste.
  const CATS = { contexto: 'Contexto e objetivo', arquitetura: 'Arquitetura e tecnologias', preferencias: 'Preferências e convenções', decisoes: 'Decisões técnicas', tarefas: 'Tarefas e próximos passos', erros: 'Erros e aprendizados', referencias: 'Referências e documentação' };
  const TIPOS = { fato: 'Confirmado', inferencia: 'Inferência', desatualizado: 'Desatualizado' };
  const MEM = { itens: [], seq: 1 };
  function memProjeto() { return { chave: 'demo', caminho: 'C:/Users/voce/LunderCodeProjetos/demo', nome: 'demo', existe: true, pessoal: false }; }
  function memItem(d) {
    const agora = new Date().toISOString();
    const item = Object.assign({ id: 'm' + (MEM.seq++), categoria: 'contexto', tipo: 'fato', titulo: '', conteudo: '', fonte: '', arquivos: [], tags: [], relacoes: [], fixado: false, criado_em: agora, atualizado_em: agora, historico: [] }, d);
    item.categoria = CATS[item.categoria] ? item.categoria : 'contexto';
    item.tipo = TIPOS[item.tipo] ? item.tipo : 'fato';
    item.categoria_nome = CATS[item.categoria];
    item.tipo_nome = TIPOS[item.tipo];
    item.arquivos_ausentes = [];
    item.precisa_revisao = item.tipo === 'desatualizado';
    return item;
  }
  MEM.itens = [
    memItem({ titulo: 'LunderCode é uma assistente pessoal para Windows', conteudo: 'O produto roda no PC (Windows) e usa o navegador como interface. Este é o modo de teste: as memórias abaixo são exemplos fixos e não vêm do seu projeto.', categoria: 'contexto', fonte: 'LEIAME.md', arquivos: ['LEIAME.md'], tags: ['produto', 'windows'], fixado: true }),
    memItem({ titulo: 'Servidor local em Python com interface web', conteudo: 'O backend fica em lundercode/servidor.py e serve a interface a partir de web/. O Brain guarda memórias em SQLite, separadas por projeto.', categoria: 'arquitetura', fonte: 'lundercode/servidor.py', arquivos: ['lundercode/servidor.py'], tags: ['python', 'http', 'sqlite'] }),
  ];
  function memoriaLista(url) {
    const pars = new URLSearchParams(url.split('?')[1] || '');
    const q = (pars.get('q') || '').toLowerCase();
    const cat = pars.get('categoria') || '', tipo = pars.get('tipo') || '';
    let itens = MEM.itens.slice();
    if (CATS[cat]) itens = itens.filter((i) => i.categoria === cat);
    if (TIPOS[tipo]) itens = itens.filter((i) => i.tipo === tipo);
    if (q) itens = itens.filter((i) => (i.titulo + ' ' + i.conteudo + ' ' + i.tags.join(' ') + ' ' + i.fonte).toLowerCase().includes(q));
    const resumo = {
      total: MEM.itens.length,
      fatos: MEM.itens.filter((i) => i.tipo === 'fato').length,
      inferencias: MEM.itens.filter((i) => i.tipo === 'inferencia').length,
      desatualizados: MEM.itens.filter((i) => i.tipo === 'desatualizado').length,
      fixados: MEM.itens.filter((i) => i.fixado).length,
      revisar: MEM.itens.filter((i) => i.precisa_revisao).length,
      por_categoria: {},
    };
    Object.keys(CATS).forEach((k) => { resumo.por_categoria[k] = MEM.itens.filter((i) => i.categoria === k).length; });
    return json({ projeto: memProjeto(), itens, resumo, categorias: CATS, tipos: TIPOS });
  }
  const real = window.fetch;
  window.fetch = async function (url, opt) {
    url = String(url);
    if (!url.startsWith('/api/')) return real.apply(this, arguments);
    const p = url.split('?')[0], corpo = JSON.parse((opt && opt.body) || '{}');
    await dorme(120);
    if (p === '/api/estado') return json({ core: {ok:true,api:'LunderCode Core',versao:'demo',provedores:['9Router']}, router9:{respondendo:true,url:'http://127.0.0.1:20128'}, diagnostico: diag(), sessoes: sess, config: cfg });
    if (p === '/api/comando' && /pesquis/i.test(String(corpo.texto || ''))) return json({ acao: 'pesquisar', consulta: 'teste', aberto: true, contexto: '1. Exemplo | https://exemplo.org\n   texto', fontes: [{ titulo: 'Exemplo', url: 'https://exemplo.org', trecho: 'texto' }] });
    if (p === '/api/janelas') return json({ lista: [{ id: '1', titulo: 'Música', processo: 'spotify.exe', minimizada: false }, { id: '2', titulo: 'Notas', processo: 'notepad.exe', minimizada: true }] });
    if (p === '/api/janelas/acao') return json({ ok: true, mensagem: 'Feito (modo de teste).' });
    if (p === '/api/seguranca') return json({ auditoria: [{ ok: true, titulo: 'Servidor só aceita conexões deste computador (127.0.0.1)', dica: '' }, { ok: true, titulo: 'Brain local: a memória do projeto fica neste computador', dica: '' }, { ok: false, titulo: 'Gemini ligado: o que você manda para ele sai do computador', dica: 'Exemplo de alerta no modo de teste.' }], eventos: [] });
    if (p === '/api/memoria') return memoriaLista(url);
    if (p === '/api/memoria/item') return json({ item: MEM.itens.find((i) => i.id === new URLSearchParams(url.split('?')[1] || '').get('id')) || null, historico: [] });
    if (p === '/api/memoria/contexto') return json({ projeto: memProjeto(), texto: '', usados: [] });
    if (p === '/api/memoria/exportar') return json({ projeto: memProjeto(), itens: MEM.itens });
    if (p === '/api/memoria/criar') { const item = memItem(corpo); MEM.itens.unshift(item); return json({ item }); }
    if (p === '/api/memoria/atualizar') { const item = MEM.itens.find((i) => i.id === corpo.id); if (!item) return json({ erro: 'memória não encontrada' }, 404); Object.assign(item, corpo, { atualizado_em: new Date().toISOString() }); return json({ item }); }
    if (p === '/api/memoria/apagar') { MEM.itens = MEM.itens.filter((i) => i.id !== corpo.id); return json({ ok: true }); }
    if (p === '/api/memoria/fixar') { const item = MEM.itens.find((i) => i.id === corpo.id); if (!item) return json({ erro: 'memória não encontrada' }, 404); item.fixado = !!corpo.fixado; return json({ item }); }
    if (p === '/api/memoria/analisar') return json({ arquivos: 0, acoes: {}, demo: true });
    if (p === '/api/memoria/restaurar') return json({ item: null, demo: true });
    if (p === '/api/memoria/limpar') { const apagadas = MEM.itens.length; MEM.itens = []; return json({ apagadas }); }
    if (p === '/api/sistema') { const r = sistema(); if (url.includes('detalhe=1')) Object.assign(r, { ram_usada: 9.4 * 2 ** 30, disco_total: 512 * 2 ** 30, disco_livre: 180 * 2 ** 30, rede: { baixa: 1.4e6, sobe: 90e3 }, temperatura: 52, lundercode: { cpu: 1.1, ram: 96 * 2 ** 20 }, top: [{ nome: 'chrome.exe', cpu: 14.2, ram: 2.1 * 2 ** 30, n: 18 }, { nome: 'node.exe', cpu: 12.4, ram: 4.6 * 2 ** 30, n: 1 }, { nome: 'Code.exe', cpu: 5.3, ram: 0.9 * 2 ** 30, n: 6 }, { nome: 'spotify.exe', cpu: 2.1, ram: 0.4 * 2 ** 30, n: 5 }, { nome: 'explorer.exe', cpu: 0.8, ram: 0.2 * 2 ** 30, n: 1 }], ligado_ha: 93000 }); return json(r); }
    if (p === '/api/inicializacao') { if (opt && opt.method === 'POST') cfg.__inicio = !!corpo.ativo; return json({ suportado: true, ativo: !!cfg.__inicio, bandeja: true, versao: '1.1.0' }); }
    if (p === '/api/atualizacao') return json(cfg.repositorio_github ? { configurado: true, atual: '1.1.0', ultima: 'v1.2.0', nova: true, url: 'https://github.com/' + cfg.repositorio_github + '/releases', arquivo: '' } : { configurado: false, atual: '1.1.0', ultima: '', nova: false, url: '', arquivo: '' });
    if (p === '/api/modelo') { const n = decodeURIComponent((url.split('nome=')[1] || '')); return json({ nome: n, contexto: /llama3\.2:3b/.test(n) ? 8192 : 131072 }); }
    if (p === '/api/config') { if (opt && opt.method === 'POST') Object.assign(cfg, corpo); return json(cfg); }
    if (p === '/api/term') return json({ sessoes: sess });
    if (p === '/api/term/start') { const c = corpo.comando || ''; if (c) efeito(c); return json(Object.assign({}, info(nova(c.split(' ')[0] || 'Terminal', c)))); }
    if (/^\/api\/term\//.test(p)) return json({ ok: true });
    if (p === '/api/comando') return json({ acao: null });
    if (p === '/api/chat') {
      const ev = [['meta', { modelo: MODELO_TESTE, nivel: 'simples', auto: true, motor: 'core' }, 300]];
      (RESP.match(/[\s\S]{1,16}/g) || []).forEach((t) => ev.push(['texto', { t }, 30]));
      ev.push(['fim', { tokens: 60, tps: 42.5 }, 50]);
      return sse(ev);
    }
    if (p === '/api/modelos') return json({ padrao: cfg.programador_modelo || '9router/arsenal', modelos: [
      { id: '9router/arsenal', nome: 'arsenal', provedor: '9router' },
      { id: '9router/arsenal', nome: 'DeepSeek V4.1 Flash Free', provedor: 'core' },
      { id: 'openrouter/recursive/flint-v1.0:free', nome: 'Flint 40B Free', provedor: 'openrouter' },
    ] });
    if (p === '/api/testar') return json({ ok: corpo.o === '9router', texto: corpo.o === '9router'
      ? '9Router conectado (modo de teste): 508 modelos, combo «arsenal» respondeu.'
      : 'Teste de exemplo no modo de teste.' });
    return json({ erro: 'não existe no modo de teste' }, 404);
  };
  function nova(titulo, comando) { const id = Math.random().toString(16).slice(2, 10).padEnd(8, '0'); sess.push({ id, titulo, tipo: 'custom', viva: true, modo: 'demo', comando }); return id; }
  function info(id) { return sess.find((s) => s.id === id); }
  window.EventSource = function (url) {
    const ouv = {}, id = url.split('/')[3], s = info(id);
    this.addEventListener = (n, f) => { ouv[n] = f; };
    this.close = () => {};
    setTimeout(() => { if (ouv.d) { const t = '$ ' + (s && s.comando || '') + '\r\n[modo de teste: este comando não roda de verdade]\r\n'; ouv.d({ data: JSON.stringify({ pos: t.length, b: btoa(unescape(encodeURIComponent(t))) }) }); } }, 200);
  };
})();
