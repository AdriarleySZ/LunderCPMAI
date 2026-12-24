// Living Core em tela inteira: só o anel, o que ela está fazendo e mini abas.
(function () {
  const $ = (s) => document.querySelector(s);
  const app = $('#lc-app');
  if (!app || !window.LunderCodeNucleo) return;
  const el = (tag, cls, texto, pai) => { const e = document.createElement(tag); e.className = cls; e.textContent = texto || ''; if (pai) pai.append(e); return e; };
  const tela = el('div', 'lt', '', document.body);
  const abas = el('div', 'lt-abas', '', tela);
  const anel = el('button', 'lt-anel', '', tela); anel.type = 'button'; anel.setAttribute('aria-label', 'Falar');
  const fazendo = el('p', 'lt-fazendo', '', tela); fazendo.setAttribute('aria-live', 'polite');
  const barra = el('form', 'lt-barra', '', tela);
  const campo = el('input', '', '', barra); campo.placeholder = 'Escreva ou toque no anel'; campo.setAttribute('aria-label', 'Mensagem');
  el('button', '', 'Enviar', barra);
  const calar = el('button', '', '⏹', barra); calar.type = 'button'; calar.setAttribute('aria-label', 'Parar de falar');
  const sair = el('button', '', '⋯', barra); sair.type = 'button'; sair.setAttribute('aria-label', 'Tela antiga');
  const volta = el('button', 'lt-volta', '◉ Anel', '', document.body); document.body.append(volta); volta.type = 'button';
  let simples = true, visto = null;
  let nucleo = null;      // criado só com a tela visível, senão o desenho não começa
  anel.onclick = () => $('#lc-microfone').click();
  calar.onclick = () => window.speechSynthesis && speechSynthesis.cancel();
  sair.onclick = () => { simples = false; };
  volta.onclick = () => { simples = true; };
  barra.onsubmit = (e) => {
    e.preventDefault(); if (!campo.value.trim()) return;
    $('#lc-texto').value = campo.value; $('#lc-form-mensagem').requestSubmit(); campo.value = '';
  };
  function aba(titulo, texto) {
    const a = el('article', 'lt-aba', '', abas); el('b', '', titulo, a); el('p', '', texto, a);
    const x = el('button', '', 'Fechar', a); x.type = 'button'; x.onclick = () => a.remove();
    while (abas.children.length > 3) abas.firstChild.remove();
  }
  setInterval(() => {
    tela.hidden = app.hidden || !simples; volta.hidden = app.hidden || simples;
    if (app.hidden) return;
    const falando = window.speechSynthesis && speechSynthesis.speaking;
    const estado = $('#lc-core').dataset.state;
    if (tela.hidden) return;
    if (!nucleo) { nucleo = window.LunderCodeNucleo.criar(anel); nucleo.iniciar(); }
    nucleo.definirEstado(falando ? 'FALANDO' : estado === 'working' ? 'PENSANDO' : estado === 'listening' ? 'OUVINDO' : 'PARADO');
    const tarefa = $('#lc-tarefas').firstElementChild;
    fazendo.textContent = $('#lc-frase').textContent + (estado === 'working' && tarefa ? ' · ' + tarefa.textContent.trim().slice(0, 140) : '');
    const msgs = $('#lc-mensagens'), ultima = msgs.lastElementChild, chave = ultima ? ultima.textContent : '';
    if (visto === null) { if (msgs.children.length) visto = chave; return; }
    if (chave && chave !== visto) { visto = chave; aba('LunderCode', chave.slice(0, 1500)); }
  }, 400);
  setTimeout(() => { if (visto === null) visto = ''; }, 2500);
})();
