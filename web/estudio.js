// Estúdio ao vivo: quando a LunderCode explica matemática ou programação, este painel
// acompanha a explicação em tempo real (mostrando a conta ou o código sendo "escrito")
// e, quando o usuário assume o controle, confere o que ele digita e aponta erros na hora.
// Conferência é local (contas e balanceamento de código): não depende de internet nem
// faz uma pergunta nova ao modelo sozinho. Para uma revisão mais profunda, o botão
// "Perguntar à LunderCode" manda o trecho como uma mensagem de chat normal.
(function (raiz) {
  'use strict';

  function el(tag, classe) { var e = document.createElement(tag); if (classe) e.className = classe; return e; }

  var RE_ENSINO = /\b(ensina|ensine|ensinar|explica|explique|explicar|mostra|mostre|demonstr|como (eu )?fa[cç]o|passo a passo|aula|tutorial)\b/i;
  var RE_MATE = /\b(matem[aá]tica|c[aá]lculo|conta|equa[cç][aã]o|f[oó]rmula|deriv|integral|fra[cç][aã]o|m[uú]ltiplo|divisor)\b/i;
  var RE_CODE = /\b(c[oó]digo|programa[cç][aã]o|fun[cç][aã]o|classe|algoritmo|javascript|typescript|python|java\b|html|css|sql|script)\b/i;

  // ---------- achar, dentro do texto que está chegando, o trecho "ao vivo" ----------
  function trechoAoVivo(texto) {
    texto = String(texto || '');
    var fences = texto.match(/```/g);
    if (fences && fences.length % 2 === 1) {
      // o bloco ainda está aberto: é o que está "sendo escrito" agora
      var ultimo = texto.lastIndexOf('```');
      var resto = texto.slice(ultimo + 3);
      var cabecalho = resto.match(/^([\w+-]*)\r?\n?/);
      return { tipo: 'codigo', linguagem: (cabecalho && cabecalho[1]) || '', corpo: resto.slice(cabecalho[0].length), vivo: true };
    }
    var fechado = null, m, re = /```([\w+-]*)\r?\n([\s\S]*?)```/g;
    while ((m = re.exec(texto))) fechado = m;
    if (fechado) return { tipo: 'codigo', linguagem: fechado[1] || '', corpo: fechado[2], vivo: false };

    var linhas = texto.split(/\r?\n/).filter(function (l) {
      return /[0-9][^\n]*[=+\-*/^][^\n]*[0-9=]/.test(l) || /\\\(|\\\[|\$\$/.test(l);
    });
    if (linhas.length) return { tipo: 'matematica', linguagem: '', corpo: linhas.slice(-10).join('\n'), vivo: true };
    return null;
  }

  function tituloPara(trecho, textoUsuario) {
    if (trecho.tipo === 'codigo') return 'CÓDIGO' + (trecho.linguagem ? ' · ' + trecho.linguagem.toUpperCase() : '');
    if (RE_MATE.test(textoUsuario || '')) return 'MATEMÁTICA · acompanhando';
    return 'CONTA · acompanhando';
  }

  // ---------- avaliador seguro de expressões (+ - * / ^ parênteses, números) ----------
  function avaliarExpressao(s) {
    s = String(s || '').trim().replace(/,/g, '.').replace(/\s+/g, '');
    if (!s || /[^0-9+\-*/^().]/.test(s)) return null;
    var i = 0;
    function erro() { throw new Error('sintaxe'); }
    function numero() {
      var ini = i;
      if (s[i] === '-' || s[i] === '+') i++;
      var comDigitos = false;
      while (i < s.length && /[0-9]/.test(s[i])) { i++; comDigitos = true; }
      if (s[i] === '.') { i++; while (i < s.length && /[0-9]/.test(s[i])) { i++; comDigitos = true; } }
      if (!comDigitos) erro();
      return parseFloat(s.slice(ini, i));
    }
    function fator() {
      if (s[i] === '(') {
        i++;
        var v = expressao();
        if (s[i] !== ')') erro();
        i++;
        return v;
      }
      return numero();
    }
    function potencia() {
      var v = fator();
      if (s[i] === '^') { i++; return Math.pow(v, potencia()); }
      return v;
    }
    function termo() {
      var v = potencia();
      for (;;) {
        if (s[i] === '*') { i++; v *= potencia(); }
        else if (s[i] === '/') { i++; var d = potencia(); if (d === 0) erro(); v /= d; }
        else break;
      }
      return v;
    }
    function expressao() {
      var v = termo();
      for (;;) {
        if (s[i] === '+') { i++; v += termo(); }
        else if (s[i] === '-') { i++; v -= termo(); }
        else break;
      }
      return v;
    }
    try {
      var r = expressao();
      if (i !== s.length) return null;
      return isFinite(r) ? r : null;
    } catch (e) { return null; }
  }

  function conferirMatematica(texto) {
    var avisos = [];
    texto.split(/\r?\n/).forEach(function (linha, idx) {
      var partes = linha.split('=');
      if (partes.length < 2) return;
      var direita = partes.pop();
      var esquerda = partes.join('=');
      var ve = avaliarExpressao(esquerda), vd = avaliarExpressao(direita);
      if (ve === null || vd === null) return;
      if (Math.abs(ve - vd) > 1e-6) {
        avisos.push({ linha: idx + 1, tipo: 'erro', msg: esquerda.trim() + ' = ' + arred(ve) + ', não ' + arred(vd) + '.' });
      }
    });
    return avisos;
  }
  function arred(n) { return Math.round(n * 1e6) / 1e6; }

  // ---------- conferência leve de código: parênteses/colchetes/chaves e aspas ----------
  var PARES = { ')': '(', ']': '[', '}': '{' };
  function conferirCodigo(texto) {
    var avisos = [];
    var pilha = [];
    var aspa = null;
    var linha = 1;
    for (var i = 0; i < texto.length; i++) {
      var c = texto[i];
      if (c === '\n') { linha++; continue; }
      if (aspa) {
        if (c === '\\') { i++; continue; }
        if (c === aspa) aspa = null;
        continue;
      }
      if (c === '"' || c === "'" || c === '`') { aspa = c; continue; }
      if (c === '/' && texto[i + 1] === '/') { while (i < texto.length && texto[i] !== '\n') i++; linha++; continue; }
      if (c === '#' ) { while (i < texto.length && texto[i] !== '\n') i++; linha++; continue; }
      if (c === '(' || c === '[' || c === '{') { pilha.push({ c: c, linha: linha }); continue; }
      if (c === ')' || c === ']' || c === '}') {
        var topo = pilha.pop();
        if (!topo || topo.c !== PARES[c]) {
          avisos.push({ linha: linha, tipo: 'erro', msg: 'fecha com "' + c + '" aqui, mas não há "' + PARES[c] + '" correspondente aberto.' });
          if (topo) pilha.push(topo);
        }
      }
    }
    if (aspa) avisos.push({ linha: linha, tipo: 'pendente', msg: 'tem uma aspa ' + aspa + ' aberta sem fechar.' });
    pilha.forEach(function (p) {
      avisos.push({ linha: p.linha, tipo: 'pendente', msg: '"' + p.c + '" aberto aqui ainda não foi fechado.' });
    });
    return avisos;
  }

  function iniciar() {
    var E = raiz.LunderCode;
    if (!E || !E.on) return;

    var painel = el('div', 'estudio');
    painel.id = 'estudio-vivo';
    painel.hidden = true;
    painel.setAttribute('aria-live', 'polite');
    painel.innerHTML =
      '<header class="estudio-topo">' +
        '<span class="estudio-ic" data-ic="sparkles" data-tam="15"></span>' +
        '<h2 class="estudio-titulo">Estúdio</h2>' +
        '<div class="estudio-acoes">' +
          '<button type="button" class="estudio-fixar" aria-pressed="false" title="Fixar: não fecha sozinho"><span data-ic="pin" data-tam="13"></span></button>' +
          '<button type="button" class="estudio-min" aria-pressed="false" title="Minimizar"><span data-ic="chevron-down" data-tam="13"></span></button>' +
          '<button type="button" class="estudio-x" title="Fechar"><span data-ic="x" data-tam="13"></span></button>' +
        '</div>' +
      '</header>' +
      '<div class="estudio-corpo">' +
        '<pre class="estudio-leitura"><code></code></pre>' +
        '<textarea class="estudio-editor" hidden spellcheck="false" placeholder="Digite aqui para treinar junto — eu confiro em tempo real."></textarea>' +
        '<ul class="estudio-avisos"></ul>' +
        '<div class="estudio-rodape">' +
          '<span class="estudio-estado">Acompanhando a explicação…</span>' +
          '<button type="button" class="estudio-assumir hud sec" hidden>Continuar escrevendo aqui</button>' +
          '<button type="button" class="estudio-perguntar hud sec" hidden>Perguntar à LunderCode</button>' +
        '</div>' +
      '</div>';
    document.body.appendChild(painel);
    if (raiz.Icones && raiz.Icones.hidratar) raiz.Icones.hidratar(painel);

    var titulo = painel.querySelector('.estudio-titulo');
    var leitura = painel.querySelector('.estudio-leitura');
    var leituraCode = leitura.querySelector('code');
    var editor = painel.querySelector('.estudio-editor');
    var avisosEl = painel.querySelector('.estudio-avisos');
    var estadoEl = painel.querySelector('.estudio-estado');
    var btnFixar = painel.querySelector('.estudio-fixar');
    var btnMin = painel.querySelector('.estudio-min');
    var btnX = painel.querySelector('.estudio-x');
    var btnAssumir = painel.querySelector('.estudio-assumir');
    var btnPerguntar = painel.querySelector('.estudio-perguntar');

    var estado = { aberto: false, assumiu: false, fixado: false, tipo: null, textoUsuario: '', timerConferir: null };

    function limparAvisos() { avisosEl.innerHTML = ''; }
    function mostrarAvisos(avisos) {
      limparAvisos();
      if (!avisos.length) {
        var li = el('li', 'ok');
        li.innerHTML = '<b>✓</b><span>Tudo certo até aqui.</span>';
        avisosEl.appendChild(li);
        return;
      }
      avisos.slice(0, 6).forEach(function (a) {
        var li = el('li', a.tipo);
        li.innerHTML = '<b>L' + a.linha + '</b><span></span>';
        li.querySelector('span').textContent = a.msg;
        avisosEl.appendChild(li);
      });
    }

    function abrir(trecho, textoUsuario) {
      estado.aberto = true;
      estado.tipo = trecho.tipo;
      estado.textoUsuario = textoUsuario || '';
      painel.hidden = false;
      painel.classList.remove('saindo', 'minimizado');
      titulo.textContent = tituloPara(trecho, textoUsuario);
    }

    function atualizarLeitura(trecho) {
      if (estado.assumiu) return; // o usuário já assumiu: pare de sobrescrever
      var corpo = trecho.corpo || '';
      leituraCode.textContent = corpo;
      leituraCode.className = trecho.linguagem ? 'language-' + trecho.linguagem : '';
      if (raiz.hljs) { try { leituraCode.removeAttribute('data-highlighted'); raiz.hljs.highlightElement(leituraCode); } catch (e) { /* segue sem destaque */ } }
      if (trecho.vivo) {
        var cursor = el('span', 'estudio-cursor');
        leitura.appendChild(cursor);
      }
      leitura.scrollTop = leitura.scrollHeight;
    }

    function assumirControle() {
      if (estado.assumiu || !estado.aberto) return;
      estado.assumiu = true;
      var texto = leituraCode.textContent || '';
      leitura.hidden = true;
      editor.hidden = false;
      editor.value = texto;
      editor.focus();
      editor.setSelectionRange(texto.length, texto.length);
      btnAssumir.hidden = true;
      btnPerguntar.hidden = false;
      estadoEl.textContent = 'Sua vez — digite à vontade, eu confiro em tempo real.';
      conferir();
    }

    function conferir() {
      var texto = editor.value;
      var avisos = estado.tipo === 'matematica' ? conferirMatematica(texto) : conferirCodigo(texto);
      mostrarAvisos(avisos);
    }

    editor.addEventListener('input', function () {
      clearTimeout(estado.timerConferir);
      estado.timerConferir = setTimeout(conferir, 600);
    });
    leitura.addEventListener('click', assumirControle);
    btnAssumir.addEventListener('click', assumirControle);

    btnPerguntar.addEventListener('click', function () {
      var texto = editor.value.trim();
      if (!texto) return;
      var pedido = (estado.tipo === 'matematica'
        ? 'Confira esta conta que eu fiz e me explique se tiver algum erro:\n\n'
        : 'Revise este código que eu escrevi, aponte erros e sugira correções:\n\n') +
        (estado.tipo === 'codigo' ? '```\n' + texto + '\n```' : texto);
      if (E.enviar) E.enviar(pedido);
    });

    btnFixar.addEventListener('click', function () {
      estado.fixado = !estado.fixado;
      btnFixar.setAttribute('aria-pressed', String(estado.fixado));
    });
    btnMin.addEventListener('click', function () {
      var minimizado = painel.classList.toggle('minimizado');
      btnMin.setAttribute('aria-pressed', String(minimizado));
    });
    btnX.addEventListener('click', fechar);

    function fechar() {
      if (!estado.aberto) return;
      painel.classList.add('saindo');
      setTimeout(function () {
        painel.hidden = true;
        painel.classList.remove('saindo');
        estado.aberto = false;
        estado.assumiu = false;
        leitura.hidden = false;
        editor.hidden = true;
        editor.value = '';
        limparAvisos();
        btnAssumir.hidden = true;
        btnPerguntar.hidden = true;
        estadoEl.textContent = 'Acompanhando a explicação…';
      }, 260);
    }

    // ---------- ganchos na conversa ----------
    function aoIniciar(d) {
      if (estado.fixado) return; // painel fixado: não mexe até o usuário fechar
      if (estado.aberto) fechar();
      estado._pergunta = (d && d.user && (d.user.exibir || d.user.content)) || '';
    }
    function aoToken(resp) {
      var trecho = trechoAoVivo(resp && resp.content);
      if (!trecho) return;
      if (!estado.aberto) abrir(trecho, estado._pergunta);
      atualizarLeitura(trecho);
    }
    function aoFim(resp) {
      if (!estado.aberto) return;
      var trecho = trechoAoVivo(resp && resp.content);
      if (trecho) atualizarLeitura({ tipo: trecho.tipo, linguagem: trecho.linguagem, corpo: trecho.corpo, vivo: false });
      if (!estado.assumiu) {
        btnAssumir.hidden = false;
        estadoEl.textContent = 'Pronto — quer treinar junto?';
      }
    }

    E.on('resposta-inicio', aoIniciar);
    E.on('resposta-token', aoToken);
    E.on('resposta-fim', aoFim);
    E.on('conversa-trocada', fechar);
  }

  if (typeof document !== 'undefined') {
    if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', iniciar);
    else iniciar();
  }
})(typeof window !== 'undefined' ? window : globalThis);
