(() => {
  'use strict';
  const $ = (s) => document.querySelector(s);
  const tokenKey = 'lc.celular.token';
  let token = '';
  try { token = sessionStorage.getItem(tokenKey) || ''; } catch (_) {}
  let timer = null;
  let ultimaMensagemFalado = '';
  let vozAtiva = true;
  let recognition = null;
  let compacto = false;
  let buscando = false;
  let carregouHistorico = false;
  const vistos = new Set();

  function guardarToken(v) {
    token = v || '';
    try { if (token) sessionStorage.setItem(tokenKey, token); else sessionStorage.removeItem(tokenKey); } catch (_) {}
  }
  function headers(json = false) {
    const h = { 'X-Celular-Token': token };
    if (json) h['Content-Type'] = 'application/json';
    return h;
  }
  async function json(r) { try { return await r.json(); } catch (_) { return {}; } }
  function status(texto, online = false) {
    const el = $('#lc-conexao'); if (!el) return;
    el.textContent = texto; el.className = 'lc-selo' + (online ? ' online' : '');
  }
  function mostrarApp() { $('#lc-parear').hidden = true; $('#lc-app').hidden = false; status('conectado', true); iniciar(); }
  function mostrarParear(msg = '') { $('#lc-parear').hidden = false; $('#lc-app').hidden = true; status('desconectado'); $('#lc-erro-parear').textContent = msg; }

  async function parear(ev) {
    ev.preventDefault();
    const codigo = String($('#lc-codigo').value || '').replace(/\D/g, '').slice(0, 6);
    if (codigo.length !== 6) { $('#lc-erro-parear').textContent = 'Digite os seis números do código.'; return; }
    const btn = $('#lc-form-parear button'); btn.disabled = true;
    try {
      const r = await fetch('/api/celular/parear', { method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ codigo, dispositivo: $('#lc-dispositivo').value || 'Living Core' }) });
      const d = await json(r); if (!r.ok || !d.token) throw new Error(d.erro || 'Não consegui parear.');
      guardarToken(d.token); mostrarApp();
    } catch (e) { $('#lc-erro-parear').textContent = e.message; }
    finally { btn.disabled = false; }
  }

  function definirEstado(estado, frase, detalhe) {
    const core = $('#lc-core'); core.dataset.state = estado;
    $('#lc-estado').textContent = detalhe || ({ idle: 'Aguardando você', listening: 'Estou ouvindo', thinking: 'Estou pensando', working: 'Trabalhando no computador', done: 'Tarefa concluída', error: 'Preciso da sua atenção' }[estado] || 'Conectado');
    if (frase) $('#lc-frase').textContent = frase;
  }
  function escaparTexto(texto) { return String(texto == null ? '' : texto); }
  function renderMensagens(lista) {
    const caixa = $('#lc-mensagens');
    if (!Array.isArray(lista)) return;
    const primeiraCarga = !carregouHistorico;
    const novas = lista.filter(x => x && x.id && !vistos.has(x.id));
    if (!novas.length) { carregouHistorico = true; return; }
    const boas = caixa.querySelector('.lc-boas-vindas'); if (boas) boas.remove();
    for (const item of novas) {
      vistos.add(item.id);
      const bolha = document.createElement('div'); bolha.className = 'lc-msg ' + (item.role === 'user' ? 'user' : 'assistant');
      const texto = document.createElement('div'); texto.textContent = escaparTexto(item.texto); bolha.appendChild(texto);
      if (item.role === 'user' && item.estado === 'enviado') { const small = document.createElement('small'); small.textContent = 'Enviado'; bolha.appendChild(small); }
      caixa.appendChild(bolha);
      if (item.role === 'assistant' && !primeiraCarga && vozAtiva && item.id !== ultimaMensagemFalado) {
        ultimaMensagemFalado = item.id; falar(item.texto);
      }
    }
    carregouHistorico = true;
    caixa.scrollTop = caixa.scrollHeight;
  }
  function renderTarefas(dados) {
    const caixa = $('#lc-tarefas'); const lista = Array.isArray(dados && dados.tarefas) ? dados.tarefas : [];
    const ativas = lista.filter(t => ['queued', 'running'].includes(t.estado));
    $('#lc-tarefas-contagem').textContent = `${ativas.length} ativa${ativas.length === 1 ? '' : 's'}`;
    if (ativas.length) {
      definirEstado('working', 'Estou trabalhando nisso.', 'Executando uma tarefa no PC');
      $('#lc-core').classList.add('compacto'); $('#lc-mini-info').hidden = false;
    } else {
      $('#lc-mini-info').hidden = true;
      if ($('#lc-core').dataset.state === 'working') definirEstado('done', 'Terminei o trabalho.', 'Sem tarefas em andamento');
      else if (!['listening', 'thinking'].includes($('#lc-core').dataset.state)) definirEstado('idle', 'Estou aqui.', 'Aguardando você');
      if (!compacto) $('#lc-core').classList.remove('compacto');
    }
    caixa.textContent = '';
    if (!lista.length) {
      const vazio = document.createElement('div'); vazio.className = 'lc-vazio';
      vazio.textContent = 'Nenhuma tarefa registrada ainda. Quando eu começar a trabalhar no PC, você verá as etapas aqui.'; caixa.appendChild(vazio); return;
    }
    for (const tarefa of lista.slice(0, 4)) {
      const card = document.createElement('article'); card.className = 'lc-tarefa';
      const topo = document.createElement('div'); topo.className = 'lc-tarefa-topo';
      const titulo = document.createElement('strong'); titulo.textContent = escaparTexto(tarefa.objetivo || 'Tarefa do LunderCode');
      const selo = document.createElement('small'); selo.textContent = ({ queued: 'Na fila', running: 'Executando', completed: 'Concluída', error: 'Erro', limit: 'Limite', cancelled: 'Cancelada', interrupted: 'Interrompida' }[tarefa.estado] || tarefa.estado);
      topo.append(titulo, selo); card.appendChild(topo);
      if (['queued', 'running'].includes(tarefa.estado)) { const barra = document.createElement('div'); barra.className = 'lc-barra'; barra.innerHTML = '<i></i>'; card.appendChild(barra); }
      const eventos = document.createElement('div'); eventos.className = 'lc-tarefa-eventos';
      for (const ev of (tarefa.eventos || []).slice(-3)) { const linha = document.createElement('span'); linha.textContent = '· ' + escaparTexto(ev.texto); eventos.appendChild(linha); }
      if (eventos.children.length) card.appendChild(eventos);
      caixa.appendChild(card);
    }
  }
  async function atualizar() {
    if (!token || buscando) return; buscando = true;
    try {
      const r = await fetch('/api/living-core/estado', { headers: headers(), cache: 'no-store' });
      if (r.status === 401) { guardarToken(''); parar(); mostrarParear('A sessão expirou. Gere um novo código no PC.'); return; }
      const d = await json(r); if (!r.ok) throw new Error(d.erro || 'Sem conexão');
      status('conectado', true); renderMensagens(d.mensagens); renderTarefas(d.tarefas || {});
      const pendente = (d.mensagens || []).some(m => m.role === 'user' && m.estado === 'enviado');
      const temAtiva = (d.tarefas && d.tarefas.tem_tarefa_ativa) === true;
      const ultimaResposta = (d.mensagens || []).slice().reverse().find(m => m.role === 'assistant');
      if (pendente && !temAtiva) definirEstado('thinking', 'Estou pensando…', 'Preparando uma resposta');
      else if (!temAtiva && ultimaResposta && $('#lc-core').dataset.state === 'thinking') definirEstado('done', 'Aqui está.', 'Resposta pronta');
    } catch (_) { status('reconectando'); }
    finally { buscando = false; }
  }
  function iniciar() { parar(); atualizar(); timer = setInterval(atualizar, 1400); }
  function parar() { if (timer) clearInterval(timer); timer = null; }

  async function enviar(texto) {
    const mensagem = String(texto || '').trim(); if (!mensagem || !token) return;
    $('#lc-texto').value = ''; definirEstado('thinking', 'Deixe comigo.', 'Preparando uma resposta');
    try {
      const r = await fetch('/api/living-core/mensagem', { method: 'POST', headers: headers(true), body: JSON.stringify({ texto: mensagem }) });
      const d = await json(r); if (!r.ok) throw new Error(d.erro || 'Não consegui enviar a mensagem.');
      await atualizar();
    } catch (e) { definirEstado('error', 'Tive um problema.', e.message); }
  }
  const calar = document.createElement('button');
  calar.type = 'button'; calar.textContent = '⏹ Parar de falar'; calar.className = 'lc-voz-toggle'; calar.hidden = true;
  calar.onclick = () => window.speechSynthesis.cancel();
  if ('speechSynthesis' in window) {
    $('#lc-voz-toggle').after(calar);
    setInterval(() => { calar.hidden = !window.speechSynthesis.speaking; }, 300);
  }
  function falar(texto) {
    if (!vozAtiva || !('speechSynthesis' in window)) return;
    window.speechSynthesis.cancel();
    const fala = new SpeechSynthesisUtterance(String(texto || '').slice(0, 2500));
    fala.lang = 'pt-BR'; fala.rate = 1.02; fala.pitch = 1.02;
    const vozes = window.speechSynthesis.getVoices(); const pt = vozes.find(v => /^pt(-|_)?BR/i.test(v.lang)) || vozes.find(v => /^pt/i.test(v.lang));
    if (pt) fala.voice = pt;
    window.speechSynthesis.speak(fala);
  }
  function configurarReconhecimento() {
    const API = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!API) { $('#lc-voz-status').textContent = 'Seu navegador não oferece reconhecimento de voz. Você ainda pode conversar digitando.'; return; }
    recognition = new API(); recognition.lang = 'pt-BR'; recognition.interimResults = false; recognition.continuous = false;
    recognition.onstart = () => { $('#lc-microfone').classList.add('ouvindo'); $('#lc-voz-status').textContent = 'Estou ouvindo…'; definirEstado('listening', 'Pode falar comigo.', 'Ouvindo você'); };
    recognition.onresult = (ev) => { const texto = ev.results && ev.results[0] && ev.results[0][0] ? ev.results[0][0].transcript : ''; if (texto) enviar(texto); };
    recognition.onerror = (ev) => { $('#lc-voz-status').textContent = ev.error === 'not-allowed' ? 'Permita o microfone nas configurações do navegador.' : 'Não consegui ouvir. Tente novamente ou digite sua mensagem.'; };
    recognition.onend = () => { $('#lc-microfone').classList.remove('ouvindo'); if ($('#lc-core').dataset.state === 'listening') definirEstado('idle', 'Estou aqui.', 'Aguardando você'); };
  }
  async function desconectar() {
    try { await fetch('/api/celular/desconectar', { method: 'POST', headers: headers(true), body: '{}' }); } catch (_) {}
    parar(); if (recognition) { try { recognition.stop(); } catch (_) {} }
    if ('speechSynthesis' in window) window.speechSynthesis.cancel(); guardarToken(''); vistos.clear(); mostrarParear('Celular desconectado.');
  }

  $('#lc-form-parear').addEventListener('submit', parear);
  $('#lc-form-mensagem').addEventListener('submit', ev => { ev.preventDefault(); enviar($('#lc-texto').value); });
  $('#lc-microfone').addEventListener('click', () => { if (!recognition) configurarReconhecimento(); if (!recognition) return; try { recognition.start(); } catch (_) {} });
  if ('speechSynthesis' in window) {
    const parar = document.createElement('button');
    parar.type = 'button'; parar.className = 'lc-voz-toggle'; parar.textContent = '⏹ Parar de falar'; parar.hidden = true;
    parar.addEventListener('click', () => { window.speechSynthesis.cancel(); parar.hidden = true; });
    $('#lc-voz-toggle').after(parar);
    setInterval(() => { parar.hidden = !window.speechSynthesis.speaking; }, 300);
  }
  $('#lc-voz-toggle').addEventListener('click', () => { vozAtiva = !vozAtiva; $('#lc-voz-toggle').textContent = vozAtiva ? 'Voz ligada' : 'Voz desligada'; $('#lc-voz-toggle').classList.toggle('ativo', vozAtiva); if (!vozAtiva && 'speechSynthesis' in window) speechSynthesis.cancel(); });
  $('#lc-minimizar').addEventListener('click', () => { compacto = !compacto; $('#lc-core').classList.toggle('compacto', compacto); $('#lc-mini-info').hidden = !compacto; $('#lc-minimizar').textContent = compacto ? '↙' : '↗'; });
  $('#lc-desconectar').addEventListener('click', desconectar);
  document.addEventListener('visibilitychange', () => { if (!document.hidden) atualizar(); });
  configurarReconhecimento();
  if (token) { fetch('/api/living-core/estado', { headers: headers(), cache: 'no-store' }).then(r => { if (!r.ok) throw new Error('sessão'); return r.json(); }).then(() => mostrarApp()).catch(() => { guardarToken(''); mostrarParear(); }); }
  else mostrarParear();
})();
