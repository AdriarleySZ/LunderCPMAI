// LunderCode — tradutor de voz bidirecional (pt-BR <-> inglês).
// Camadas separadas: captura/STT no navegador (Web Speech), tradução no LunderCode Core,
// síntese no edge-tts do servidor e reprodução em um elemento <audio> (com setSinkId quando disponível).
(function () {
  'use strict';
  const E = window.LunderCode;
  if (!E) return;
  const $ = (s) => document.querySelector(s);
  const H = () => ({ 'Content-Type': 'application/json', 'X-LunderCode-Token': window.LUNDERCODE.token });
  const SR = window.SpeechRecognition || window.webkitSpeechRecognition;

  let rec = null;
  let ativo = false;
  let fila = Promise.resolve();
  let audioAtual = null;
  let urlAudio = '';
  let transcrito = '';
  let reinicio = null;

  function estado(texto, classe) {
    const el = $('#tr-estado');
    if (!el) return;
    el.textContent = texto;
    el.className = 'nota' + (classe ? ' ' + classe : '');
  }
  function aviso(texto) { const el = $('#tr-aviso'); if (el) el.textContent = texto || ''; }
  function original(texto, vazio) {
    const el = $('#tr-original');
    if (!el) return;
    el.textContent = texto || 'O texto reconhecido aparece aqui.';
    el.classList.toggle('tr-vazio', !texto);
  }
  function traducao(texto, vazio) {
    const el = $('#tr-traducao');
    if (!el) return;
    el.textContent = texto || 'A tradução aparece aqui.';
    el.classList.toggle('tr-vazio', !texto);
  }

  function direcao() { return ($('#tr-direcao') && $('#tr-direcao').value) || 'pt-en'; }
  function idiomaFala() { return direcao() === 'en-pt' ? 'en-US' : 'pt-BR'; }
  function vozSaida() { return direcao() === 'pt-en' ? 'en-US-AriaNeural' : 'pt-BR-FranciscaNeural'; }

  async function listarDispositivos() {
    const selSaida = $('#tr-saida');
    if (!navigator.mediaDevices || !navigator.mediaDevices.enumerateDevices) return;
    try {
      const devs = await navigator.mediaDevices.enumerateDevices();
      if (selSaida) {
        const atual = selSaida.value;
        selSaida.textContent = '';
        selSaida.appendChild(new Option('Padrão do sistema', ''));
        devs.filter((d) => d.kind === 'audiooutput').forEach((d, i) => selSaida.appendChild(new Option(d.label || ('Saída ' + (i + 1)), d.deviceId)));
        selSaida.value = atual;
      }
    } catch (e) {
      aviso('Não consegui listar os dispositivos: ' + e.message);
    }
  }

  async function pedirMicrofone() {
    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) return;
    try {
      // O Web Speech não aceita deviceId; pedimos o padrão só para liberar/listar dispositivos.
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      stream.getTracks().forEach((t) => t.stop());
      await listarDispositivos();
    } catch (e) {
      aviso('Microfone indisponível: ' + e.message + '. O Web Speech usa o microfone padrão do Windows.');
    }
  }

  function iniciarEscuta() {
    if (!SR) {
      aviso('Este navegador não oferece reconhecimento de fala. Use o Edge ou o Chrome no Windows 11.');
      return;
    }
    pararEscuta(false);
    transcrito = '';
    original('');
    traducao('');
    aviso('');
    ativo = true;
    $('#tr-iniciar').disabled = true;
    $('#tr-parar').disabled = false;
    estado('Ouvindo em ' + (idiomaFala() === 'pt-BR' ? 'português' : 'inglês') + '…', 'ok');
    pedirMicrofone();
    novoReconhecedor();
  }

  function novoReconhecedor() {
    if (!ativo) return;
    try { if (rec) rec.abort(); } catch (e) { /* já parado */ }
    rec = new SR();
    rec.lang = idiomaFala();
    rec.continuous = true;
    rec.interimResults = true;
    rec.maxAlternatives = 1;

    rec.onresult = (ev) => {
      let interim = '';
      for (let i = ev.resultIndex; i < ev.results.length; i++) {
        const r = ev.results[i];
        const txt = r[0] && r[0].transcript ? r[0].transcript : '';
        if (r.isFinal) {
          transcrito = (transcrito + ' ' + txt).replace(/\s+/g, ' ').trim();
          const frase = txt.trim();
          if (frase.length > 1) enfileirar(frase);
        } else {
          interim += txt;
        }
      }
      original(transcrito || interim);
    };
    rec.onerror = (ev) => {
      const erro = ev.error || 'erro';
      if (erro === 'no-speech' || erro === 'aborted') return;
      if (erro === 'not-allowed' || erro === 'service-not-allowed') {
        aviso('Permissão de microfone negada. Autorize o microfone para 127.0.0.1 no Edge/Chrome.');
        estado('Microfone bloqueado.', 'erro');
        pararEscuta(true);
        return;
      }
      aviso('Reconhecimento falhou: ' + erro + '.');
      estado('Reconhecimento falhou: ' + erro, 'erro');
    };
    rec.onend = () => {
      if (!ativo) return;
      clearTimeout(reinicio);
      reinicio = setTimeout(() => { if (ativo) novoReconhecedor(); }, 350);
    };
    try { rec.start(); } catch (e) { /* o onend tenta de novo */ }
  }

  function pararEscuta(mostrar) {
    ativo = false;
    clearTimeout(reinicio);
    if (rec) { try { rec.abort(); } catch (e) { /* já parado */ } }
    rec = null;
    const ini = $('#tr-iniciar'), par = $('#tr-parar');
    if (ini) ini.disabled = false;
    if (par) par.disabled = true;
    if (mostrar !== false) estado('Parado.');
    if (audioAtual) { try { audioAtual.pause(); } catch (e) { /* sem áudio */ } }
  }

  function enfileirar(frase) {
    fila = fila.then(() => traduzirEfalar(frase)).catch((e) => {
      estado('Erro: ' + e.message, 'erro');
      aviso('A tradução falhou: ' + e.message);
    });
  }

  async function traduzirEfalar(frase) {
    estado('Traduzindo…', '');
    const r = await E.api('/api/traduzir', { texto: frase, direcao: direcao() });
    const texto = (r.texto || '').trim();
    if (!texto) throw new Error('o LunderCode Core não devolveu tradução');
    traducao(texto);
    estado('Falando…', 'ok');
    try {
      await falar(texto);
      estado(ativo ? 'Ouvindo…' : 'Parado.', ativo ? 'ok' : '');
    } catch (e) {
      aviso('Tradução pronta, mas a voz falhou: ' + e.message);
      estado(ativo ? 'Ouvindo… (sem voz)' : 'Parado (sem voz).', 'erro');
    }
  }

  async function falar(texto) {
    try {
      const r = await fetch('/api/tts', {
        method: 'POST', headers: H(),
        body: JSON.stringify({ texto: texto.slice(0, 1500), voz: vozSaida() }),
      });
      if (!r.ok) {
        let msg = 'erro ' + r.status;
        try { msg = (await r.json()).erro || msg; } catch (e) { /* sem JSON */ }
        throw new Error(msg);
      }
      const blob = await r.blob();
      if (urlAudio) URL.revokeObjectURL(urlAudio);
      urlAudio = URL.createObjectURL(blob);
      if (audioAtual) { try { audioAtual.pause(); } catch (e) { /* sem áudio */ } }
      audioAtual = new Audio(urlAudio);
      const saida = ($('#tr-saida') && $('#tr-saida').value) || '';
      if (saida && audioAtual.setSinkId) {
        try { await audioAtual.setSinkId(saida); } catch (e) { aviso('Não consegui usar a saída escolhida: ' + e.message); }
      }
      await audioAtual.play();
    } catch (e) {
      // Sem edge-tts/internet: a voz do próprio navegador mantém o tradutor utilizável.
      aviso('Voz neural indisponível (' + e.message + '). Usando a voz do navegador; a saída escolhida não se aplica a ela.');
      falarNavegador(texto);
    }
  }

  function falarNavegador(texto) {
    if (!window.speechSynthesis) throw new Error('este navegador não tem síntese de voz');
    window.speechSynthesis.cancel();
    const u = new SpeechSynthesisUtterance(texto);
    u.lang = direcao() === 'pt-en' ? 'en-US' : 'pt-BR';
    u.rate = 1;
    const vozes = window.speechSynthesis.getVoices() || [];
    const v = vozes.find((x) => x.lang && x.lang.toLowerCase().startsWith(u.lang.toLowerCase()));
    if (v) u.voice = v;
    window.speechSynthesis.speak(u);
  }

  function ligar() {
    if (!$('#tr-iniciar')) return;
    $('#tr-iniciar').addEventListener('click', iniciarEscuta);
    $('#tr-parar').addEventListener('click', () => pararEscuta(true));
    $('#tr-atualizar').addEventListener('click', pedirMicrofone);
    $('#tr-direcao').addEventListener('change', () => {
      if (ativo) novoReconhecedor();
    });
    window.addEventListener('pagehide', () => pararEscuta(false));
    listarDispositivos();
    if (!SR) {
      aviso('Reconhecimento de fala indisponível neste navegador. Use Edge ou Chrome atualizado.');
      $('#tr-iniciar').disabled = true;
    }
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', ligar);
  else ligar();
})();
