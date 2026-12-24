/* Escritório "jogo" da aba Empresa: pixel art em vista de cima, agentes sentados nas mesas, caminhando até a
   sala de reuniões e conversando por balões. O que aparece vem do estado e dos eventos reais de /api/empresa/*.
   Só o botão "Demonstração" usa um roteiro simulado, e ele é marcado como SIMULAÇÃO na tela. */
(function () {
  'use strict';
  const S = 2;                       // densidade do canvas (nítido ao escalar)
  const W = 1000, H = 620;

  const CARGOS = {
    ceo:          { nome: 'CEO',          cor: '#f2b93b', pele: '#f0c9a0', cabelo: '#2b2118', casa: [150, 150], mesa: 'grande' },
    operacoes:    { nome: 'Operações',    cor: '#4FB3BF', pele: '#d9a679', cabelo: '#0D1A29', casa: [120, 345] },
    qualidade:    { nome: 'Qualidade',    cor: '#3ddc97', pele: '#f0c9a0', cabelo: '#7a3b1e', casa: [870, 345] },
    programador:  { nome: 'Programador',  cor: '#778DA9', pele: '#c68e63', cabelo: '#0A1521', casa: [360, 345] },
    arquiteto:    { nome: 'Arquiteto',    cor: '#ff8a4d', pele: '#f0c9a0', cabelo: '#b0402a', casa: [460, 345] },
    designer:     { nome: 'Designer',     cor: '#9D8DF1', pele: '#e8b98f', cabelo: '#889BB2', casa: [560, 345] },
    pesquisador:  { nome: 'Pesquisador',  cor: '#9fd84f', pele: '#8d5a3b', cabelo: '#2a2a2a', casa: [660, 345] },
    testador:     { nome: 'Testador',     cor: '#E88FB0', pele: '#f0c9a0', cabelo: '#e0c04a', casa: [410, 505] },
    seguranca:    { nome: 'Segurança',    cor: '#ff5a5a', pele: '#b87a55', cabelo: '#09131E', casa: [510, 505] },
    documentador: { nome: 'Documentador', cor: '#E0E1DD', pele: '#f0c9a0', cabelo: '#48607D', casa: [610, 505] },
    voce:         { nome: 'Você (dono)',  cor: '#ffffff', pele: '#f0c9a0', cabelo: '#3b2a1a', casa: [275, 178], empe: true, humano: true },
  };
  const ORDEM = ['ceo', 'operacoes', 'qualidade', 'programador', 'arquiteto', 'designer', 'pesquisador', 'testador', 'seguranca', 'documentador'];
  const REUNIAO = { ceo: [430, 92], operacoes: [430, 192], qualidade: [550, 192], arquiteto: [550, 92] };
  // Grafo de salas: cada porta liga duas salas e tem um ponto em cada lado. O caminho de qualquer ponto a qualquer ponto passa por elas.
  const PORTAS = [
    ['ceo', 'reuniao', [304, 125], [356, 125]], ['reuniao', 'copa', [624, 125], [676, 125]],
    ['ceo', 'operacoes', [130, 216], [130, 266]], ['reuniao', 'programacao', [490, 216], [490, 266]],
    ['copa', 'qualidade', [870, 216], [870, 266]], ['operacoes', 'programacao', [264, 360], [316, 360]],
    ['programacao', 'qualidade', [724, 360], [776, 360]],
  ];
  const CAFE = [878, 118], SOFA = [[735, 172], [795, 172]];

  const SALAS = [
    { id: 'ceo', nome: 'SALA DO CEO', x: 20, y: 20, w: 300, h: 210, a: '#efe3c9', b: '#e8d9b8' },
    { id: 'reuniao', nome: 'SALA DE REUNIÕES', x: 340, y: 20, w: 300, h: 210, a: '#E2E3DF', b: '#D9DCDA' },
    { id: 'copa', nome: 'COPA', x: 660, y: 20, w: 320, h: 210, a: '#f1ecd0', b: '#eae4c3' },
    { id: 'operacoes', nome: 'OPERAÇÕES', x: 20, y: 250, w: 260, h: 200, a: '#E1E2DE', b: '#D8DAD9' },
    { id: 'programacao', nome: 'ÁREA DE PRODUÇÃO', x: 300, y: 250, w: 440, h: 350, a: '#d2ead6', b: '#c8e4cd' },
    { id: 'qualidade', nome: 'QUALIDADE', x: 760, y: 250, w: 220, h: 200, a: '#cfeee3', b: '#c4e8da' },
    { id: 'quadro', nome: 'QUADRO DE TAREFAS', x: 20, y: 470, w: 260, h: 130, a: '#E8E9E5', b: '#E3E4E0' },
    { id: 'arquivo', nome: 'ARQUIVO · BRAIN', x: 760, y: 470, w: 220, h: 130, a: '#E8E9E5', b: '#E3E4E0' },
  ];

  const ESTADO_NOTA = { pendente: '#ffe27a', planejada: '#ffe27a', aguardando_execucao: '#ffe27a', em_execucao: '#B5BEC8', em_correcao: '#ff9e7a',
    aguardando_revisao: '#CDD1D3', aprovada: '#9be89b', concluida: '#9be89b', reprovada: '#ff7a7a', bloqueada: '#ff7a7a', falha: '#ff7a7a', cancelada: '#cfcfcf' };

  let raiz = null, cv = null, cx = null, fundo = null, bolhasEl = null, cartoesEl = null, logEl = null, wrap = null, cena = null;
  let agentes = {}, tarefas = [], feixes = [], bolhas = [], ultimaSeq = null, rafId = 0, tUlt = 0;
  let demoAtiva = false, demoTimers = [], quadroNotas = [];
  const reduzido = () => window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  const esc = (s) => String(s == null ? '' : s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
  const cortar = (s, n) => { s = String(s || '').replace(/\s+/g, ' ').trim(); return s.length > n ? s.slice(0, n - 1) + '…' : s; };
  const hora = (t) => new Date((t || Date.now() / 1000) * 1000).toLocaleTimeString('pt-BR');

  // ---------- desenho ----------
  function R(c, x, y, w, h, cor) { c.fillStyle = cor; c.fillRect(Math.round(x), Math.round(y), Math.round(w), Math.round(h)); }
  function escurecer(hex, f) {
    const n = parseInt(hex.slice(1), 16); const r = (n >> 16) & 255, g = (n >> 8) & 255, b = n & 255;
    const k = (v) => Math.max(0, Math.min(255, Math.round(v * f)));
    return `rgb(${k(r)},${k(g)},${k(b)})`;
  }

  function desenharFundo() {
    fundo = document.createElement('canvas'); fundo.width = W * S; fundo.height = H * S;
    const c = fundo.getContext('2d'); c.scale(S, S);
    // corredor
    for (let y = 0; y < H; y += 20) for (let x = 0; x < W; x += 20) R(c, x, y, 20, 20, ((x + y) / 20) % 2 ? '#c3cdc8' : '#bcc7c2');
    for (const s of SALAS) {
      for (let y = 0; y < s.h; y += 20) for (let x = 0; x < s.w; x += 20) R(c, s.x + x, s.y + y, 20, 20, ((x + y) / 20) % 2 ? s.a : s.b);
      // paredes
      const p = '#334660', pc = '#5C7390';
      R(c, s.x - 4, s.y - 4, s.w + 8, 8, p); R(c, s.x - 4, s.y + s.h - 4, s.w + 8, 8, p);
      R(c, s.x - 4, s.y - 4, 8, s.h + 8, p); R(c, s.x + s.w - 4, s.y - 4, 8, s.h + 8, p);
      R(c, s.x - 4, s.y - 4, s.w + 8, 3, pc);
      c.font = 'bold 10px "Courier New", monospace'; c.fillStyle = '#364C66'; c.textBaseline = 'top'; c.fillText(s.nome, s.x + 12, s.y + 10);
    }
    // portas (abrem lacunas nas paredes)
    const porta = (x, y, w, h, cor) => R(c, x, y, w, h, cor);
    porta(316, 100, 8, 50, '#e8d9b8'); porta(636, 100, 8, 50, '#D9DCDA');                 // CEO↔reunião↔copa
    porta(100, 246, 60, 8, '#D8DAD9'); porta(100, 226, 60, 8, '#e8d9b8');                  // CEO↔operações
    porta(460, 226, 60, 8, '#D9DCDA'); porta(460, 246, 60, 8, '#c8e4cd');                  // reunião↔produção
    porta(840, 226, 60, 8, '#eae4c3'); porta(840, 246, 60, 8, '#c4e8da');                  // copa↔qualidade
    porta(276, 330, 8, 60, '#D8DAD9'); porta(296, 330, 8, 60, '#c8e4cd');                  // operações↔produção
    porta(736, 330, 8, 60, '#c8e4cd'); porta(756, 330, 8, 60, '#c4e8da');                  // produção↔qualidade
    // decoração fixa
    planta(c, 40, 190); planta(c, 290, 60); planta(c, 610, 190); planta(c, 960, 200); planta(c, 40, 410); planta(c, 720, 580); planta(c, 280, 430);
    // sofá, café e janelas na copa
    R(c, 700, 150, 130, 34, '#445D7A'); R(c, 696, 140, 138, 14, '#5D7591'); R(c, 696, 140, 6, 44, '#394F6B'); R(c, 828, 140, 6, 44, '#394F6B');
    R(c, 860, 44, 36, 48, '#DADCDA'); R(c, 864, 48, 28, 14, '#1C273C'); R(c, 874, 66, 8, 12, '#4b2e1a'); R(c, 710, 44, 130, 40, '#C7CDD1'); R(c, 710, 62, 130, 3, '#A1AFBE'); R(c, 774, 44, 3, 40, '#A1AFBE');
    // quadro branco da reunião
    R(c, 490, 30, 140, 38, '#F3F4F1'); R(c, 490, 30, 140, 3, '#8EA0B4'); R(c, 490, 65, 140, 3, '#8EA0B4');
    // estante do Arquivo/Brain e servidores
    for (let i = 0; i < 4; i++) { R(c, 780 + i * 44, 490, 38, 56, '#6b4f35'); for (let j = 0; j < 4; j++) { R(c, 784 + i * 44, 494 + j * 13, 30, 9, ['#A7B4C1', '#ffb86a', '#7be0a0', '#BDC5CC'][(i + j) % 4]); } }
    for (let i = 0; i < 2; i++) { R(c, 790 + i * 60, 560, 40, 32, '#1F2B41'); R(c, 794 + i * 60, 564, 32, 4, '#3ddc97'); R(c, 794 + i * 60, 574, 32, 4, '#ffb84d'); }
    // porta/janela de produção
    R(c, 330, 252, 90, 8, '#C7CDD1'); R(c, 560, 252, 90, 8, '#C7CDD1');
  }
  function planta(c, x, y) {
    R(c, x - 8, y + 12, 16, 10, '#a86b3c'); R(c, x - 10, y + 6, 20, 8, '#3fa85e'); R(c, x - 7, y - 2, 14, 10, '#4cc26f'); R(c, x - 3, y - 8, 7, 8, '#63da86');
  }

  function mesa(c, cx0, cy0, cargo, ag, t) {
    // cx0,cy0 = centro do assento; a mesa fica acima.
    const grande = cargo === 'ceo';
    const w = grande ? 130 : 88, x = cx0 - w / 2, y = cy0 - 62;
    R(c, x + 3, y + 5, w, 36, 'rgba(0,0,0,.15)');
    R(c, x, y, w, 34, '#b98b5a'); R(c, x, y, w, 4, '#d8ad7a'); R(c, x, y + 30, w, 4, '#8d6740');
    const trab = ag && ag.estado === 'trabalhando', esp = ag && (ag.estado === 'aguardando');
    const cor = CARGOS[cargo].cor;
    // monitor
    R(c, cx0 - 20, y + 4, 40, 22, '#111E2E'); R(c, cx0 - 17, y + 7, 34, 14, trab ? escurecer(cor, .55) : esp ? '#5a4a12' : '#0A1520');
    if (trab) {
      for (let i = 0; i < 4; i++) { const o = ((t * 14 + i * 5) % 14); R(c, cx0 - 15, y + 8 + ((i * 3 + Math.floor(o / 5)) % 12), 8 + ((i * 7 + Math.floor(t * 3)) % 20), 2, cor); }
      c.fillStyle = 'rgba(255,255,255,.07)'; c.beginPath(); c.arc(cx0, y + 30, 30, 0, 6.3); c.fill();
    } else if (esp) { R(c, cx0 - 12, y + 12, 5, 3, '#ffb84d'); R(c, cx0 - 4, y + 12, 5, 3, '#ffb84d'); R(c, cx0 + 4, y + 12, 5, 3, '#ffb84d'); }
    R(c, cx0 - 6, y + 26, 12, 4, '#1F2B41');
    R(c, x + 6, y + 24, 22, 7, '#ECEDEA'); R(c, w + x - 24, y + 22, 14, 9, '#ECEDE9'); R(c, w + x - 22, y + 24, 10, 2, '#ff8a8a');
  }

  function pessoa(c, x, y, cfg, ag, t) {
    const sentado = !cfg.empe && ag && !ag.andando && ag.sentado;
    const acord = !ag || ag.estado !== 'ocioso' || ag.cafe || ag.andando || ag.sofa === false && ag.chave && ag.chave[0] === 'v';
    const andando = ag && ag.andando;
    const bob = andando ? Math.abs(Math.sin(t * 12)) * -3 : 0;
    const yy = y + bob;
    if (sentado && !ag.sofa) { R(c, x - 15, y + 8, 30, 16, escurecer(cfg.cor, .5)); R(c, x - 15, y + 8, 30, 3, escurecer(cfg.cor, .7)); }
    // sombra
    c.fillStyle = 'rgba(0,0,0,.18)'; c.beginPath(); c.ellipse(x, y + (sentado ? 22 : 30), 16, 5, 0, 0, 6.3); c.fill();
    const pernas = !sentado;
    if (pernas) {
      const a = andando ? Math.sin(t * 12) * 4 : 0;
      R(c, x - 9, yy + 14, 7, 12 + a, '#1D293E'); R(c, x + 2, yy + 14, 7, 12 - a, '#1D293E');
      R(c, x - 10, yy + 24 + a, 9, 4, '#0A1622'); R(c, x + 1, yy + 24 - a, 9, 4, '#0A1622');
    }
    const cabecaY = yy - 20 + (acord ? 0 : 3);
    // corpo
    const cor = cfg.cor;
    R(c, x - 13, yy - 5, 26, 21, '#0C1A28'); R(c, x - 12, yy - 4, 24, 19, cor); R(c, x - 12, yy + 8, 24, 7, escurecer(cor, .82));
    R(c, x - 4, yy - 4, 8, 4, '#ffffffcc');
    // braços
    const dig = ag && ag.estado === 'trabalhando' && sentado;
    const ba = dig ? Math.sin(t * 16) * 2.5 : (andando ? Math.sin(t * 12) * 4 : 0);
    const bb = dig ? Math.sin(t * 16 + 2) * 2.5 : -ba;
    R(c, x - 17, yy - 2 + ba, 6, 15, '#0C1A28'); R(c, x - 16, yy - 1 + ba, 4, 13, escurecer(cor, .9)); R(c, x - 16, yy + 11 + ba, 4, 3, cfg.pele);
    R(c, x + 11, yy - 2 + bb, 6, 15, '#0C1A28'); R(c, x + 12, yy - 1 + bb, 4, 13, escurecer(cor, .9)); R(c, x + 12, yy + 11 + bb, 4, 3, cfg.pele);
    // cabeça
    R(c, x - 10, cabecaY - 1, 20, 18, '#0C1A28'); R(c, x - 9, cabecaY, 18, 16, cfg.pele);
    R(c, x - 11, cabecaY - 4, 22, 9, cfg.cabelo); R(c, x - 11, cabecaY + 2, 4, 8, cfg.cabelo); R(c, x + 7, cabecaY + 2, 4, 8, cfg.cabelo);
    if (acord) { R(c, x - 5, cabecaY + 8, 3, 3, '#0A1622'); R(c, x + 2, cabecaY + 8, 3, 3, '#0A1622'); }
    else { R(c, x - 6, cabecaY + 10, 5, 2, '#0A1622'); R(c, x + 1, cabecaY + 10, 5, 2, '#0A1622'); }
    if (cfg.humano) { R(c, x - 8, cabecaY - 9, 16, 5, '#ffd34d'); R(c, x - 8, cabecaY - 12, 4, 4, '#ffd34d'); R(c, x - 2, cabecaY - 12, 4, 4, '#ffd34d'); R(c, x + 4, cabecaY - 12, 4, 4, '#ffd34d'); }
    if (ag && ag.cafe && !andando) { R(c, x + 16, yy + 6, 8, 8, '#f4f4f4'); R(c, x + 24, yy + 8, 3, 4, '#f4f4f4'); R(c, x + 17, yy + 7, 6, 3, '#6b3f1d'); for (let k = 0; k < 2; k++) R(c, x + 18 + k * 3, yy - 2 - ((t * 10 + k * 4) % 8), 1.5, 4, 'rgba(255,255,255,.6)'); }
    if (!acord) {
      c.font = 'bold 12px "Courier New", monospace'; c.fillStyle = '#91A2B6'; c.textBaseline = 'alphabetic';
      const f = (t * 0.8) % 1; c.globalAlpha = 1 - f; c.fillText('z', x + 12 + f * 8, y - 26 - f * 12); c.fillText('Z', x + 20 + f * 8, y - 36 - f * 12); c.globalAlpha = 1;
    }
  }

  function rotulo(c, x, y, texto, cor) {
    c.font = 'bold 10px "Courier New", monospace'; c.textBaseline = 'middle';
    const w = c.measureText(texto).width + 10;
    R(c, x - w / 2, y - 7, w, 14, 'rgba(10, 21, 32,.88)'); R(c, x - w / 2, y - 7, 3, 14, cor);
    c.fillStyle = '#EFF0EC'; c.textAlign = 'center'; c.fillText(texto, x + 1, y + 1); c.textAlign = 'left';
  }

  function quadros(c, t) {
    // quadro de tarefas (real)
    R(c, 40, 498, 220, 90, '#f6f4ea'); R(c, 40, 498, 220, 4, '#8b6b45'); R(c, 40, 584, 220, 4, '#8b6b45');
    c.font = 'bold 8px "Courier New", monospace'; c.fillStyle = '#6F85A1'; c.textBaseline = 'top';
    ['FILA', 'FAZENDO', 'REVISÃO', 'PRONTO'].forEach((n, i) => { c.fillText(n, 46 + i * 54, 505); R(c, 40 + i * 54 + 50, 504, 1, 78, '#d9d6c8'); });
    const col = (e) => (['pendente', 'planejada', 'aguardando_execucao'].includes(e) ? 0 : ['em_execucao', 'em_correcao'].includes(e) ? 1 : e === 'aguardando_revisao' ? 2 : 3);
    const cont = [0, 0, 0, 0];
    tarefas.slice(0, 12).forEach((tf) => {
      const i = col(tf.estado), k = cont[i]++; if (k > 2) return;
      const x = 44 + i * 54, y = 516 + k * 22;
      R(c, x + 1, y + 1, 46, 19, 'rgba(0,0,0,.15)'); R(c, x, y, 46, 19, ESTADO_NOTA[tf.estado] || '#ffe27a');
      c.font = 'bold 7px "Courier New", monospace'; c.fillStyle = '#1b1b1b'; c.fillText(cortar(tf.titulo, 9), x + 3, y + 3); c.fillText(cortar(tf.titulo.slice(9), 9), x + 3, y + 11);
    });
    if (!tarefas.length) { c.font = 'bold 9px "Courier New", monospace'; c.fillStyle = '#98A7B9'; c.fillText('nenhuma tarefa ainda', 80, 540); }
    // plano na lousa da reunião
    c.font = 'bold 8px "Courier New", monospace'; c.fillStyle = '#475F7C'; c.textBaseline = 'top';
    if (tarefas.length) tarefas.slice(0, 3).forEach((tf, i) => c.fillText('· ' + cortar(tf.titulo, 24), 495, 36 + i * 10)); else c.fillText('PLANO DO PROJETO', 497, 44);
  }

  // ---------- agentes ----------
  let msgs = [], vistas = new Set(), selecionado = '', hover = '', ultEst = null, ambiente = true, painelEl = null;
  try { ambiente = localStorage.getItem('lc-esc-ambiente') !== '0'; } catch (e) { /* sem storage */ }
  const agora = () => performance.now();
  // ATENÇÃO: Math.random() só existe para a "vida ambiente" (pausas na Copa e no sofá). É enfeite DECORATIVO, desligável
  // na caixinha do escritório, e NUNCA representa trabalho real: o que os agentes fazem de verdade vem só dos eventos do servidor.
  const rnd = (a, b) => a + Math.random() * (b - a);

  function criarAgentes() {
    agentes = {};
    [...ORDEM, 'voce'].forEach((id) => {
      const cfg = CARGOS[id];
      agentes[id] = { id, cfg, x: cfg.casa[0], y: cfg.casa[1], rota: [], chave: 'c', base: 'casa', visita: null, pausa: null, proxPausa: agora() + rnd(12000, 35000),
        estado: 'ocioso', modelo: '', tarefa: '', sentado: true, andando: false, sofa: false, cafe: false, fala: '', falaAte: 0 };
    });
    agentes.voce.estado = 'supervisionando'; agentes.voce.sentado = false;
  }

  function salaDe(x, y) {
    let melhor = 'programacao', d0 = 1e9;
    for (const s of SALAS) {
      if (['quadro', 'arquivo'].includes(s.id)) continue;
      if (x >= s.x - 6 && x <= s.x + s.w + 6 && y >= s.y - 6 && y <= s.y + s.h + 6) return s.id;
      const d = Math.hypot(x - (s.x + s.w / 2), y - (s.y + s.h / 2)); if (d < d0) { d0 = d; melhor = s.id; }
    }
    return melhor;
  }
  function caminho(x1, y1, x2, y2) {
    const a = salaDe(x1, y1), b = salaDe(x2, y2), alvo = [{ x: x2, y: y2 }];
    if (a === b) return alvo;
    const ant = { [a]: null }, fila = [a];
    while (fila.length) {
      const r = fila.shift(); if (r === b) break;
      PORTAS.forEach(([p, q, pa, pb]) => {
        const outro = p === r ? q : q === r ? p : null;
        if (outro && !(outro in ant)) { ant[outro] = { de: r, pa: p === r ? pa : pb, pb: p === r ? pb : pa }; fila.push(outro); }
      });
    }
    const pts = []; let r = b;
    while (ant[r]) { pts.unshift({ x: ant[r].pb[0], y: ant[r].pb[1] }, { x: ant[r].pa[0], y: ant[r].pa[1] }); r = ant[r].de; }
    return [...pts, ...alvo];
  }

  // Destino desejado, por prioridade: reunião (estado real) > visita (conversa) > pausa (ambiente) > mesa.
  function desejo(ag) {
    const id = ag.id, t = agora();
    if (ag.base === 'reuniao' && REUNIAO[id]) return { chave: 'r', p: REUNIAO[id], sentado: true };
    if (ag.visita && t < ag.visita.ate) {
      const alvo = agentes[ag.visita.a];
      if (alvo && alvo.base !== 'reuniao') { const c = alvo.cfg.casa; return { chave: 'v' + ag.visita.a, p: [c[0] + (alvo.id === 'ceo' ? 80 : 50), c[1] + 6], sentado: false }; }
    }
    if (ag.pausa && t < ag.pausa.ate && ag.estado === 'ocioso') return { chave: 'p', p: ag.pausa.p, sentado: !!ag.pausa.sofa, sofa: !!ag.pausa.sofa, cafe: !ag.pausa.sofa };
    return { chave: 'c', p: CARGOS[id].casa, sentado: !CARGOS[id].empe };
  }
  function passo(dt) {
    const t = agora();
    const emPausa = Object.values(agentes).filter((a) => a.pausa && t < a.pausa.ate).length;
    for (const id in agentes) {
      const ag = agentes[id];
      if (ag.visita && t >= ag.visita.ate) ag.visita = null;
      if (ag.pausa && t >= ag.pausa.ate) { ag.pausa = null; ag.proxPausa = t + rnd(30000, 70000); }
      if (ambiente && !ag.pausa && !ag.visita && !ag.cfg.humano && ag.estado === 'ocioso' && ag.base === 'casa' && t > ag.proxPausa && emPausa < 2) {
        const ocupados = Object.values(agentes).filter((a) => a.pausa).map((a) => a.pausa.p);
        const sofa = Math.random() < .45; const livres = (sofa ? SOFA : [CAFE]).filter((p) => !ocupados.includes(p));
        if (livres.length) ag.pausa = { p: livres[Math.floor(Math.random() * livres.length)], sofa, ate: t + rnd(9000, 16000) }; else ag.proxPausa = t + 8000;
      }
      const d = desejo(ag);
      if (d.chave !== ag.chave) {
        ag.chave = d.chave;
        if (reduzido()) { ag.x = d.p[0]; ag.y = d.p[1]; ag.rota = []; } else ag.rota = caminho(ag.x, ag.y, d.p[0], d.p[1]);
      }
      ag.destSentado = d.sentado; ag.destSofa = !!d.sofa; ag.destCafe = !!d.cafe;
      if (ag.rota.length) {
        const p = ag.rota[0], dx = p.x - ag.x, dy = p.y - ag.y, dd = Math.hypot(dx, dy), v = 150 * dt;
        if (dd <= v) { ag.x = p.x; ag.y = p.y; ag.rota.shift(); } else { ag.x += dx / dd * v; ag.y += dy / dd * v; }
        ag.andando = true; ag.sentado = false; ag.sofa = false; ag.cafe = false;
      } else { ag.andando = false; ag.sentado = ag.destSentado; ag.sofa = ag.destSofa; ag.cafe = ag.destCafe; }
    }
  }

  function desenhar(t) {
    cx.setTransform(S, 0, 0, S, 0, 0); cx.clearRect(0, 0, W, H);
    cx.drawImage(fundo, 0, 0, W, H);
    quadros(cx, t);
    const itens = [];
    ORDEM.forEach((id) => { const cfg = CARGOS[id]; itens.push({ z: cfg.casa[1] - 26, f: () => mesa(cx, cfg.casa[0], cfg.casa[1], id, agentes[id], t) }); });
    itens.push({ z: 170, f: () => { R(cx, 408, 108, 164, 60, 'rgba(0,0,0,.18)'); cx.fillStyle = '#b98b5a'; cx.beginPath(); cx.ellipse(490, 138, 84, 32, 0, 0, 6.3); cx.fill(); cx.strokeStyle = '#d8ad7a'; cx.lineWidth = 3; cx.stroke();
      cx.fillStyle = 'rgba(255,255,255,.15)'; cx.beginPath(); cx.ellipse(490, 132, 60, 18, 0, 0, 6.3); cx.fill(); } });
    for (const id in agentes) {
      const ag = agentes[id];
      itens.push({ z: ag.y + 16 + (ag.sentado ? 20 : 0), f: () => {
        if (id === selecionado || id === hover) { cx.save(); cx.strokeStyle = id === selecionado ? '#ffffff' : ag.cfg.cor; cx.lineWidth = 2; cx.setLineDash([5, 4]); cx.lineDashOffset = -t * 20;
          cx.beginPath(); cx.ellipse(ag.x, ag.y + (ag.sentado ? 22 : 30), 26 + (id === selecionado ? Math.sin(t * 6) * 2 : 0), 9, 0, 0, 6.3); cx.stroke(); cx.restore(); }
        pessoa(cx, ag.x, ag.y, ag.cfg, ag, t); } });
    }
    itens.sort((a, b) => a.z - b.z).forEach((i) => i.f());
    for (const id in agentes) { const ag = agentes[id]; rotulo(cx, ag.x, ag.y + (ag.sentado ? 32 : 40), ag.cfg.nome, ag.cfg.cor); }
    const ag0 = agora();
    feixes = feixes.filter((f) => ag0 < f.ate);
    feixes.forEach((f) => {
      const a = agentes[f.de], b = agentes[f.para]; if (!a || !b) return;
      const k = Math.min(1, (f.ate - ag0) / 600);
      cx.save(); cx.globalAlpha = k; cx.strokeStyle = a.cfg.cor; cx.lineWidth = 3; cx.setLineDash([4, 8]); cx.lineDashOffset = -t * 40;
      cx.beginPath(); cx.moveTo(a.x, a.y - 30); cx.lineTo(b.x, b.y - 30); cx.stroke(); cx.setLineDash([]);
      cx.fillStyle = a.cfg.cor; cx.beginPath(); cx.arc(b.x, b.y - 30, 5 + Math.sin(t * 10) * 1.5, 0, 6.3); cx.fill(); cx.restore();
    });
    bolhas = bolhas.filter((b) => { if (ag0 > b.ate) { b.el.classList.remove('on'); setTimeout(() => b.el.remove(), 300); return false; } return true; });
    bolhas.forEach((b) => { const ag = agentes[b.de]; const x = Math.max(120, Math.min(870, ag.x)); b.el.style.left = x + 'px'; b.el.style.top = Math.max(b.el.offsetHeight + 14, ag.y - 30) + 'px'; b.el.style.setProperty('--dx', (ag.x - x) + 'px'); });
  }

  let tPainel = 0, ultimoQuadro = 0;
  function laco(ts) {
    if (ts - ultimoQuadro < 33) { rafId = requestAnimationFrame(laco); return; }
    ultimoQuadro = ts;
    const t = ts / 1000, dt = Math.min(.1, t - (tUlt || t)); tUlt = t;
    if (!raiz || !raiz.isConnected) { rafId = 0; return; }
    if (!document.hidden && raiz.offsetParent) { passo(dt); desenhar(t); if (selecionado && t - tPainel > 1) { tPainel = t; painel(); } }
    rafId = requestAnimationFrame(laco);
  }

  // ---------- conversa ----------
  function registrar(de, para, txt, chave, quando) {
    if (chave && vistas.has(chave)) return false;
    if (chave) vistas.add(chave);
    msgs.push({ de, para, txt, t: quando || Date.now() / 1000, real: !demoAtiva });
    if (msgs.length > 300) msgs.shift();
    if (logEl) {
      const alvos = (Array.isArray(para) ? para : [para]).filter((p) => CARGOS[p] && p !== de);
      const nomes = alvos.map((p) => `<span class="esc-chip" style="--cor:${CARGOS[p].cor}">${esc(CARGOS[p].nome)}</span>`).join(' ');
      const l = document.createElement('div'); l.className = 'esc-linha';
      l.innerHTML = `<time>${hora(quando)}</time><span class="esc-chip" style="--cor:${CARGOS[de].cor}">${esc(CARGOS[de].nome)}</span>${alvos.length ? '<span class="esc-seta">→</span>' + nomes : ''}<span>${esc(cortar(txt, 400))}</span>`;
      logEl.insertBefore(l, logEl.children[1] || null);
      while (logEl.children.length > 40) logEl.lastChild.remove();
    }
    return true;
  }
  function falar(de, para, txt, ms, chave, quando) {
    if (!agentes[de]) return;
    const alvos = (Array.isArray(para) ? para : [para]).filter((p) => agentes[p] && p !== de);
    if (!registrar(de, para, txt, chave, quando)) return;
    const cfg = agentes[de].cfg;
    const el = document.createElement('div'); el.className = 'esc-bolha'; el.style.setProperty('--cor', cfg.cor);
    el.innerHTML = (alvos.length ? `<span class="para">para ${esc(alvos.map((p) => CARGOS[p].nome).join(', '))}</span>` : '') + esc(cortar(txt, 150));
    bolhasEl.appendChild(el); requestAnimationFrame(() => el.classList.add('on'));
    const dur = ms || Math.max(4000, Math.min(8500, 2200 + txt.length * 45));
    bolhas = bolhas.filter((b) => { if (b.de === de) { b.el.remove(); return false; } return true; });
    bolhas.push({ de, el, ate: agora() + dur });
    alvos.forEach((p) => feixes.push({ de, para: p, ate: agora() + 2800 }));
    const ag = agentes[de]; ag.fala = txt; ag.falaAte = agora() + dur;
    // Quem fala com UM interlocutor anda até a mesa dele (se não estiverem na mesma reunião).
    if (alvos.length === 1 && !ag.cfg.humano && ag.base !== 'reuniao') {
      const alvo = agentes[alvos[0]];
      if (alvo && alvo.base !== 'reuniao' && Math.hypot(alvo.cfg.casa[0] - ag.x, alvo.cfg.casa[1] - ag.y) > 120) ag.visita = { a: alvos[0], ate: agora() + dur + 1200 };
    }
    pintarCartoes(); if (selecionado) painel();
  }

  const lista = (est) => (est && est.projeto && est.projeto.tarefas) || [];
  function cargoDeTarefa(est, id) { const t = lista(est).find((x) => x.id === id) || tarefas.find((x) => x.id === id); return t ? t.cargo : ''; }
  function dialogo(ev, est) {
    const t = ev.texto || '', alvo = cargoDeTarefa(est, ev.tarefa), trab = agentes[alvo] ? alvo : 'programador';
    const real = !!(est && est.conversas);                 // servidor novo: conversas reais chegam como eventos "mensagem"
    if (ev.tipo === 'mensagem' && ev.dados && agentes[ev.dados.de]) return { de: ev.dados.de, para: ev.dados.para, txt: t };
    if (real && ['ceo', 'operacoes', 'execucao', 'qualidade', 'falha'].includes(ev.tipo)) return null;
    switch (ev.tipo) {
      case 'projeto': return { de: 'voce', para: 'ceo', txt: 'Novo projeto: ' + (t.split('criado:')[1] || t).trim() };
      case 'ceo': return { de: 'ceo', para: 'operacoes', txt: 'Resultado esperado definido' + (est && est.projeto && est.projeto.resultado_esperado ? ': ' + est.projeto.resultado_esperado : '. Monte o plano.') };
      case 'operacoes': return { de: 'operacoes', para: ['ceo', ...new Set(lista(est).map((x) => x.cargo))], txt: t.replace(/^Operações \([^)]*\)\s*/, 'Plano pronto: ') };
      case 'execucao': return { de: 'operacoes', para: trab, txt: 'Pegue: ' + t.split(' → ')[0] };
      case 'qualidade': return { de: 'qualidade', para: trab, txt: t.replace(/^Qualidade \([^)]*\):?\s*/, '') };
      case 'falha': return { de: trab, para: 'operacoes', txt: t };
      case 'substituicao': return { de: 'operacoes', para: trab, txt: t };
      case 'decisao': return /usuário/.test(t) ? { de: 'voce', para: 'ceo', txt: t } : (real ? null : { de: 'ceo', para: 'voce', txt: t });
      case 'aprendizado': return { de: 'qualidade', para: 'operacoes', txt: t };
      case 'aviso': case 'erro': case 'bloqueio': return { de: 'operacoes', para: 'ceo', txt: t };
      case 'fim': return { de: 'ceo', para: ['operacoes', 'qualidade'], txt: t };
      default: return null;
    }
  }

  // ---------- cartões e painel de detalhes ----------
  function textoCartao(ag) {
    const a = agora();
    if (ag.fala && a < ag.falaAte) return '“' + cortar(ag.fala, 60) + '”';
    if (ag.pausa && a < ag.pausa.ate && ag.estado === 'ocioso') return ag.pausa.sofa ? 'ocioso · descansando na Copa' : 'ocioso · pausa para o café';
    return ag.tarefa || (ag.estado === 'ocioso' ? 'ocioso' : ag.estado);
  }
  function pintarCartoes() {
    if (!cartoesEl) return;
    const a = agora();
    cartoesEl.innerHTML = ORDEM.map((id) => {
      const ag = agentes[id], cfg = ag.cfg;
      return `<div class="esc-cartao ${esc(ag.estado)}${ag.fala && a < ag.falaAte ? ' fala' : ''}${id === selecionado ? ' sel' : ''}" data-id="${id}" tabindex="0" role="button" style="--cor:${cfg.cor}">
        <canvas width="34" height="44" data-av="${id}"></canvas>
        <div><b>${esc(cfg.nome)}</b><small><i class="st"></i>${esc(ag.modelo ? cortar(ag.modelo, 22) : ag.estado)}</small><small>${esc(textoCartao(ag))}</small></div></div>`;
    }).join('');
    cartoesEl.querySelectorAll('canvas[data-av]').forEach((cvv) => {
      const c = cvv.getContext('2d'); c.imageSmoothingEnabled = false; c.scale(.8, .8);
      pessoa(c, 21, 28, CARGOS[cvv.dataset.av], { estado: 'supervisionando', sentado: false, andando: false }, 0);
    });
  }

  function selecionar(id) {
    selecionado = (id && id === selecionado) ? '' : (id || '');
    pintarCartoes(); painel();
  }
  function painel() {
    if (!painelEl) return;
    if (!selecionado) { painelEl.hidden = true; return; }
    const ag = agentes[selecionado], cfg = ag.cfg, id = selecionado, est = ultEst, p = est && est.projeto;
    const minhas = (demoAtiva ? tarefas : lista(est)).filter((x) => x.cargo === id);
    const blocoTarefas = (minhas.length ? minhas : []).map((x) => `<div class="esc-p-tarefa"><b>${esc(x.titulo)}</b>
      <div><span class="esc-p-selo">${esc(x.estado)}</span>${x.tentativas != null ? ` tentativas ${x.tentativas} · correções ${x.correcoes}` : ''}</div>
      ${x.criterios_aceitacao ? `<small>Critérios: ${esc(x.criterios_aceitacao.join(' · '))}</small>` : ''}
      ${(x.problemas || []).length ? `<small class="ruim">Problemas: ${esc(x.problemas.map((q) => q.descricao).join(' · '))}</small>` : ''}
      ${x.erro ? `<small class="ruim">Erro: ${esc(x.erro)}</small>` : ''}</div>`).join('');
    let extra = '';
    if (id === 'ceo' && p) extra = `<div class="esc-p-tarefa"><b>Resultado esperado</b><small>${esc(p.resultado_esperado || '—')}</small><small>Critérios: ${esc((p.criterios_sucesso || []).join(' · ') || '—')}</small></div>`;
    if (id === 'operacoes' && p) extra = `<div class="esc-p-tarefa"><b>Plano</b><small>${esc((p.tarefas || []).map((x) => x.titulo).join(' · ') || '—')}</small></div>`;
    if (id === 'qualidade') { const L = demoAtiva ? tarefas : lista(est); extra = `<div class="esc-p-tarefa"><b>Revisões</b><small>${L.filter((x) => ['aprovada', 'concluida'].includes(x.estado)).length} aprovada(s) · ${L.filter((x) => ['reprovada', 'em_correcao'].includes(x.estado)).length} em correção · ${L.filter((x) => x.estado === 'aguardando_revisao').length} na fila</small></div>`; }
    const conv = msgs.filter((m) => m.de === id || (Array.isArray(m.para) ? m.para.includes(id) : m.para === id)).slice(-8).reverse().map((m) => {
      const env = m.de === id, outros = (Array.isArray(m.para) ? m.para : [m.para]).filter((q) => CARGOS[q] && q !== id), o = env ? outros : [m.de];
      return `<div class="esc-p-msg"><span class="esc-chip" style="--cor:${CARGOS[env ? (outros[0] || id) : m.de].cor}">${env ? '→ ' : '← '}${esc(o.map((q) => CARGOS[q].nome).join(', ') || '—')}</span><time>${hora(m.t)}</time><p>${esc(m.txt)}</p></div>`;
    }).join('');
    painelEl.hidden = false; painelEl.style.setProperty('--cor', cfg.cor);
    painelEl.innerHTML = `<header><b>${esc(cfg.nome)}</b><button type="button" class="esc-p-x" aria-label="Fechar">×</button></header>
      <div class="esc-p-linha"><span class="esc-p-selo">${esc(ag.estado)}</span>${ag.modelo ? `<span class="esc-p-selo">${esc(ag.modelo)}</span>` : ''}<span class="esc-p-selo">${esc(ag.rota.length ? 'andando' : ag.chave === 'r' ? 'na reunião' : ag.chave[0] === 'v' ? 'em visita' : ag.chave === 'p' ? 'na Copa' : 'na mesa')}</span></div>
      <small>${esc(textoCartao(ag))}</small>
      ${extra}${blocoTarefas}
      <h6>Conversas</h6>${conv || '<small>Nenhuma conversa ainda.</small>'}
      <small class="esc-p-rodape">${demoAtiva ? 'SIMULAÇÃO: dados do roteiro de demonstração.' : 'Dados do servidor: estado, tarefas e mensagens reais do fluxo.'}</small>`;
    painelEl.querySelector('.esc-p-x').onclick = () => selecionar('');
  }
  function agenteEm(ev) {
    const r = cv.getBoundingClientRect(), k = W / r.width, x = (ev.clientX - r.left) * k, y = (ev.clientY - r.top) * k;
    let achado = '', melhor = 1e9;
    for (const id in agentes) { const ag = agentes[id]; if (Math.abs(x - ag.x) < 24 && y > ag.y - 28 && y < ag.y + 40) { const d = Math.abs(y - ag.y); if (d < melhor) { melhor = d; achado = id; } } }
    return achado;
  }

  // ---------- API ----------
  function aplicarEscritorio(esc0) {
    if (!esc0 || !esc0.salas) return;
    const mapa = {};
    Object.keys(esc0.salas).forEach((sid) => (esc0.salas[sid].agentes || []).forEach((a) => {
      const k = mapa[a.cargo];
      if (!k || a.estado === 'trabalhando') mapa[a.cargo] = { estado: a.estado, sala: sid, modelo: a.modelo || '', tarefa: a.tarefa || '' };
    }));
    ORDEM.forEach((id) => {
      const ag = agentes[id], m = mapa[id];
      ag.estado = m ? m.estado : 'ocioso'; ag.modelo = m ? m.modelo : ''; ag.tarefa = m ? m.tarefa : '';
      ag.base = m && m.sala === 'reuniao' ? 'reuniao' : 'casa';
    });
    pintarCartoes();
  }

  function render(escritorio, est) {
    if (!raiz || demoAtiva) return;
    ultEst = est;
    tarefas = lista(est).map((x) => ({ id: x.id, titulo: x.titulo, estado: x.estado, cargo: x.cargo }));
    aplicarEscritorio(escritorio);
    // primeira carga: preenche o registro e o painel com conversas passadas, sem balões
    if (est && est.conversas && !render.semeado) {
      render.semeado = true;
      est.conversas.forEach((e) => { if (e.dados && agentes[e.dados.de]) registrar(e.dados.de, e.dados.para, e.texto, 'seq' + e.seq, e.t); });
    }
    if (selecionado) painel();
  }
  function eventos(lst, est) {
    if (!raiz || demoAtiva || !lst || !lst.length) return;
    ultEst = est || ultEst;
    const max = Math.max(...lst.map((e) => e.seq));
    if (ultimaSeq === null) { ultimaSeq = max; return; }
    lst.filter((e) => e.seq > ultimaSeq).sort((a, b) => a.seq - b.seq).forEach((e, i) => {
      const d = dialogo(e, est);
      if (d) setTimeout(() => falar(d.de, d.para, d.txt, 0, 'seq' + e.seq, e.t), i * 900);
    });
    ultimaSeq = Math.max(ultimaSeq, max);
  }

  function ajustar() { if (!wrap) return; const k = wrap.clientWidth / W; cena.style.transform = `scale(${k})`; wrap.style.height = Math.round(H * k) + 'px'; }

  function montar(alvo) {
    if (raiz === alvo && alvo.querySelector('canvas.esc-cv')) return;
    raiz = alvo; raiz.classList.add('jogo');
    raiz.innerHTML = `<div class="esc-barra"><button type="button" class="hud" id="esc-demo">▶ Demonstração (simulada)</button>
      <label class="chk"><input type="checkbox" id="esc-amb" ${ambiente ? 'checked' : ''}> Vida ambiente (decorativa: pausas na Copa NÃO são trabalho real)</label>
      <span class="esc-aviso-demo">SIMULAÇÃO · não são agentes reais</span>
      <span class="nota">Clique num agente para ver tarefa, modelo e conversas.</span></div>
      <div class="esc-wrap"><div class="esc-cena"><canvas class="esc-cv" width="${W * S}" height="${H * S}"></canvas><div class="esc-bolhas"></div></div><aside class="esc-painel" hidden></aside></div>
      <div class="esc-cartoes"></div><div class="esc-conversas"><h5>Conversas da empresa</h5></div>`;
    wrap = raiz.querySelector('.esc-wrap'); cena = raiz.querySelector('.esc-cena'); cv = raiz.querySelector('canvas');
    cx = cv.getContext('2d'); bolhasEl = raiz.querySelector('.esc-bolhas'); cartoesEl = raiz.querySelector('.esc-cartoes'); logEl = raiz.querySelector('.esc-conversas'); painelEl = raiz.querySelector('.esc-painel');
    msgs = []; vistas = new Set(); selecionado = ''; render.semeado = false;
    criarAgentes(); desenharFundo(); pintarCartoes(); ajustar();
    if (window.ResizeObserver) new ResizeObserver(ajustar).observe(wrap); else window.addEventListener('resize', ajustar);
    raiz.querySelector('#esc-demo').addEventListener('click', () => (demoAtiva ? pararDemo() : iniciarDemo()));
    raiz.querySelector('#esc-amb').addEventListener('change', (e) => { ambiente = e.target.checked; try { localStorage.setItem('lc-esc-ambiente', ambiente ? '1' : '0'); } catch (x) { /* ok */ } });
    cv.addEventListener('click', (ev) => selecionar(agenteEm(ev)));
    cv.addEventListener('mousemove', (ev) => { const h = agenteEm(ev); if (h !== hover) { hover = h; cv.style.cursor = h ? 'pointer' : 'default'; } });
    cv.addEventListener('mouseleave', () => { hover = ''; });
    cartoesEl.addEventListener('click', (ev) => { const c = ev.target.closest('.esc-cartao'); if (c) selecionar(c.dataset.id); });
    cartoesEl.addEventListener('keydown', (ev) => { if (ev.key === 'Enter' || ev.key === ' ') { const c = ev.target.closest('.esc-cartao'); if (c) { ev.preventDefault(); selecionar(c.dataset.id); } } });
    document.addEventListener('keydown', (ev) => { if (ev.key === 'Escape' && selecionado) selecionar(''); });
    if (!rafId) rafId = requestAnimationFrame(laco);
  }

  // ---------- demonstração simulada ----------
  function iniciarDemo() {
    pararDemo(true); demoAtiva = true; raiz.classList.add('esc-demo-on'); raiz.querySelector('#esc-demo').textContent = '■ Parar demonstração';
    criarAgentes(); tarefas = []; msgs = []; vistas = new Set(); logEl.querySelectorAll('.esc-linha').forEach((l) => l.remove()); selecionado = '';
    const set = (m, tf) => { ORDEM.forEach((id) => { const a = agentes[id], x = m[id]; a.estado = x ? x[0] : 'ocioso'; a.tarefa = x ? (x[2] || '') : ''; a.modelo = x ? 'modelo-demo' : ''; a.base = x && x[1] === 'reu' ? 'reuniao' : 'casa'; });
      if (tf) tarefas = tf; pintarCartoes(); };
    const T = (id, titulo, cargo, estado, crit) => ({ id, titulo, cargo, estado, tentativas: 0, correcoes: 0, criterios_aceitacao: crit || [], problemas: [] });
    const base = [T('1', 'Desenhar a arquitetura do parser', 'arquiteto', 'pendente', ['validação em etapas definida']), T('2', 'Implementar validação de entrada', 'programador', 'pendente', ['rejeita entrada vazia', 'rejeita entrada acima do limite']),
      T('3', 'Escrever testes de regressão', 'testador', 'pendente', ['cobre casos de borda']), T('4', 'Revisar segurança da entrada', 'seguranca', 'pendente', ['sem injeção']), T('5', 'Documentar o uso', 'documentador', 'pendente', ['limites documentados'])];
    const com = (...e) => base.map((b, i) => ({ ...b, estado: e[i] || b.estado }));
    const passos = [
      [200, () => { set({ ceo: ['supervisionando', 'casa', 'aguardando o dono'] }); falar('voce', 'ceo', 'Novo projeto: adicionar validação de entrada no parser e cobrir com testes de regressão.'); }],
      [5500, () => { set({ ceo: ['trabalhando', 'reu', 'definindo o resultado'], operacoes: ['trabalhando', 'reu', 'montando o plano'] }); }],
      [12000, () => falar('ceo', 'operacoes', 'Resultado esperado: parser rejeita entradas inválidas e tem testes cobrindo os casos de borda.')],
      [18000, () => { falar('operacoes', 'ceo', 'Plano com 5 tarefas: arquitetura, validação, testes, segurança e documentação.'); set({ ceo: ['trabalhando', 'reu', 'definindo o resultado'], operacoes: ['trabalhando', 'reu', 'montando o plano'] }, com()); }],
      [25000, () => { set({ ceo: ['supervisionando', 'casa', 'acompanhando'], operacoes: ['trabalhando', 'casa', 'distribuindo tarefas'], arquiteto: ['trabalhando', 'casa', 'Desenhar a arquitetura'], programador: ['aguardando', 'casa', 'fila: validação'] }, com('em_execucao')); falar('operacoes', 'arquiteto', 'Desenhar a arquitetura do parser. Critério: validação em etapas definida.'); }],
      [33000, () => falar('arquiteto', 'qualidade', 'Entrega pronta: validação em duas etapas (formato e limites), com diagrama no README.')],
      [38000, () => { set({ ceo: ['supervisionando', 'casa', 'acompanhando'], qualidade: ['trabalhando', 'casa', 'revisando a arquitetura'], programador: ['trabalhando', 'casa', 'Implementar validação'], testador: ['trabalhando', 'casa', 'Escrever testes'] }, com('aguardando_revisao', 'em_execucao', 'em_execucao')); falar('operacoes', 'programador', 'Implementar validação de entrada. Critérios: rejeita vazia e acima do limite.'); }],
      [46000, () => falar('qualidade', 'arquiteto', 'Aprovado. Só documente o limite máximo de entrada.')],
      [52000, () => { set({ ceo: ['supervisionando', 'casa', 'acompanhando'], qualidade: ['trabalhando', 'casa', 'revisando implementação'], testador: ['trabalhando', 'casa', 'Escrever testes'] }, com('aprovada', 'aguardando_revisao', 'em_execucao')); falar('programador', 'qualidade', 'Entrega pronta: validate() rejeita formato inválido e valor acima do limite.'); }],
      [60000, () => { set({ ceo: ['supervisionando', 'casa', 'acompanhando'], programador: ['trabalhando', 'casa', 'Corrigir apontamento'], testador: ['trabalhando', 'casa', 'Escrever testes'] }, com('aprovada', 'em_correcao', 'em_execucao')); falar('qualidade', 'programador', 'Reprovado. Entrada vazia ainda passa. Corrigir: rejeitar string vazia e rodar os testes.'); }],
      [69000, () => falar('programador', 'qualidade', 'Corrigido: entrada vazia agora é rejeitada. Testes passam.')],
      [75000, () => { set({ ceo: ['supervisionando', 'casa', 'acompanhando'], qualidade: ['trabalhando', 'casa', 'revisando'], seguranca: ['trabalhando', 'casa', 'Revisar segurança'], documentador: ['trabalhando', 'casa', 'Documentar'] }, com('aprovada', 'aguardando_revisao', 'aprovada', 'em_execucao', 'em_execucao')); falar('qualidade', 'programador', 'Aprovado. Testes passam e a entrada vazia falha como esperado.'); }],
      [83000, () => falar('seguranca', 'qualidade', 'Entrega pronta: sem achados críticos, limite de tamanho já aplicado.')],
      [89000, () => { set({ ceo: ['trabalhando', 'reu', 'avaliando a entrega'], operacoes: ['trabalhando', 'reu', 'resumindo o projeto'] }, com('aprovada', 'aprovada', 'aprovada', 'aprovada', 'aprovada')); }],
      [97000, () => falar('operacoes', 'ceo', 'Todas as tarefas aprovadas pela Qualidade. Entrega pronta.')],
      [104000, () => falar('ceo', 'voce', 'Entrega aprovada. Os critérios de sucesso foram atendidos.')],
      [110000, () => { set({}, com('concluida', 'concluida', 'concluida', 'concluida', 'concluida')); }],
      [118000, () => pararDemo()],
    ];
    passos.forEach(([ms, fn]) => demoTimers.push(setTimeout(fn, ms)));
  }
  function pararDemo(silencioso) {
    demoTimers.forEach(clearTimeout); demoTimers = [];
    if (!demoAtiva && !silencioso) return;
    demoAtiva = false;
    if (raiz) { raiz.classList.remove('esc-demo-on'); const b = raiz.querySelector('#esc-demo'); if (b) b.textContent = '▶ Demonstração (simulada)'; }
    bolhas.forEach((b) => b.el.remove()); bolhas = []; feixes = [];
    if (!silencioso && agentes.ceo) { ORDEM.forEach((id) => { const a = agentes[id]; a.estado = 'ocioso'; a.tarefa = ''; a.modelo = ''; a.base = 'casa'; a.visita = null; }); tarefas = []; pintarCartoes(); if (selecionado) painel(); }
  }

  window.LunderEscritorio = { montar, render, eventos, demo: iniciarDemo, parar: pararDemo };
})();
