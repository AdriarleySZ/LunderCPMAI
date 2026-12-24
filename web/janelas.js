// Mini janelas de contexto da LunderCode.
// Elas só aparecem depois de uma resposta real e usam o texto devolvido pelo agente.
// As ilustrações são SVG locais (sem internet); quando a resposta traz uma imagem
// gerada de verdade, essa imagem é usada no lugar da ilustração.
(function (raiz) {
  'use strict';

  var LIMITE = 3;

  function limparTexto(t) {
    return String(t || '')
      .replace(/```[\s\S]*?```/g, ' ')
      .replace(/!\[[^\]]*\]\([^)]*\)/g, ' ')
      .replace(/\[([^\]]+)\]\([^)]*\)/g, '$1')
      .replace(/<[^>]+>/g, ' ')
      .replace(/[`*_~>#]/g, '')
      .replace(/\s+/g, ' ')
      .trim();
  }

  function cortar(t, n) {
    var s = String(t || '').trim();
    if (s.length <= n) return s;
    var corte = s.slice(0, n);
    var espaco = corte.lastIndexOf(' ');
    if (espaco > n * 0.6) corte = corte.slice(0, espaco);
    return corte.replace(/[.,;:!?-]+$/, '') + '…';
  }

  function extrairLinks(texto) {
    var achados = [];
    var vistos = {};
    var re = /\[([^\]]+)\]\((https?:\/\/[^)\s]+)\)/g;
    var m;
    while ((m = re.exec(texto))) {
      var url = m[2].replace(/[.,;:!?]+$/, '');
      if (vistos[url]) continue;
      vistos[url] = true;
      achados.push({ rotulo: limparTexto(m[1]) || url, url: url });
    }
    var soltos = String(texto || '').match(/https?:\/\/[^\s<>"')]+/g) || [];
    soltos.forEach(function (url) {
      url = url.replace(/[.,;:!?]+$/, '');
      if (vistos[url]) return;
      vistos[url] = true;
      achados.push({ rotulo: url, url: url });
    });
    return achados.slice(0, 3);
  }

  function extrairDestaques(texto) {
    var linhas = String(texto || '').split(/\r?\n/);
    var itens = [];
    linhas.forEach(function (linha) {
      var m = linha.match(/^\s*(?:[-*+]|\d+[.)])\s+(.+)$/);
      if (m) {
        var t = limparTexto(m[1]);
        if (t && t.length > 2) itens.push(cortar(t, 120));
      }
    });
    if (itens.length < 2) {
      var limpo = limparTexto(texto);
      var frases = limpo.match(/[^.!?]+[.!?]+/g) || [];
      frases.forEach(function (f) {
        var t = f.trim();
        if (t.length > 20 && itens.indexOf(cortar(t, 120)) < 0) itens.push(cortar(t, 120));
      });
    }
    return itens.slice(0, 3);
  }

  // Quantos itens de lista de verdade a resposta tem (não conta frases soltas).
  function contarItens(texto) {
    var m = String(texto || '').replace(/```[\s\S]*?```/g, ' ').match(/^\s*(?:[-*+]|\d+[.)])\s+\S/gm);
    return m ? m.length : 0;
  }

  // Primeiro parágrafo de texto corrido: sem título, sem código e sem os itens de lista
  // (os itens ganham o cartão "O que importa" e não precisam se repetir no resumo).
  function resumoPrincipal(texto) {
    var blocos = String(texto || '').replace(/```[\s\S]*?```/g, '\n\n').split(/\n\s*\n/);
    for (var i = 0; i < blocos.length; i++) {
      var linhas = blocos[i].split(/\r?\n/).filter(function (l) { return l.trim() && !/^\s*#{1,6}\s/.test(l); });
      var corrido = [];
      for (var j = 0; j < linhas.length; j++) {
        if (/^\s*(?:[-*+]|\d+[.)])\s+/.test(linhas[j])) break;
        corrido.push(linhas[j]);
      }
      var t = limparTexto(corrido.join(' '));
      if (t) return t;
    }
    return limparTexto(texto);
  }

  function extrairCodigo(texto) {
    var m = String(texto || '').match(/```([\w+-]*)\r?\n([\s\S]*?)```/);
    if (!m) return null;
    var linhas = m[2].trim().split(/\r?\n/).slice(0, 5);
    return { linguagem: m[1] || 'código', trecho: linhas.join('\n') };
  }

  function detectarTipo(texto, erro) {
    if (erro) return 'erro';
    var s = String(texto || '').toLowerCase();
    if (/```|function\s|class\s|const\s|let\s|def\s|import\s|npm\s|python|javascript|typescript|html|css/.test(s)) return 'editor';
    if (/cpu|mem[oó]ria|ram|disco|sistema|desempenho|processo|rede|lat[eê]ncia|servidor/.test(s)) return 'dash';
    if (/imagem|foto|arte|ilustra|neon|visual|p[oô]r do sol|paisagem/.test(s)) return 'neon';
    if (/site|p[aá]gina|interface|projeto|design|layout|tela|frontend|front-end/.test(s)) return 'sunset';
    return 'orb';
  }

  function rotuloDoTipo(tipo) {
    return ({ erro: 'ATENÇÃO', editor: 'CÓDIGO', dash: 'SISTEMA', neon: 'VISUAL', sunset: 'PROJETO', orb: 'RESPOSTA' })[tipo] || 'RESPOSTA';
  }

  function altDoTipo(tipo) {
    return ({
      erro: 'Ilustração de alerta com linhas vermelhas',
      editor: 'Ilustração de um editor de código',
      dash: 'Ilustração de um painel com gráficos',
      neon: 'Ilustração de uma cena neon',
      sunset: 'Ilustração de uma paisagem ao pôr do sol',
      orb: 'Ilustração de um núcleo luminoso'
    })[tipo] || 'Ilustração de contexto';
  }

  function analisarResposta(texto, erro) {
    var bruto = String(texto || '');
    var limpo = limparTexto(bruto);
    var titulo = '';
    var cabecalho = bruto.match(/^\s*#{1,6}\s+(.+)$/m);
    if (cabecalho) titulo = limparTexto(cabecalho[1]);
    if (!titulo) {
      var primeira = (limpo.match(/^[^.!?]+[.!?]?/) || [''])[0].trim();
      titulo = cortar(primeira || 'Resposta da LunderCode', 68);
    }
    var tipo = detectarTipo(bruto, !!erro);
    var destaques = extrairDestaques(bruto);
    var links = extrairLinks(bruto);
    var codigo = extrairCodigo(bruto);
    var corrido = resumoPrincipal(bruto);
    var resumo = cortar(corrido, 260);
    if (titulo && corrido.indexOf(titulo) === 0) resumo = cortar(corrido.slice(titulo.length).trim(), 260);
    return {
      tamanho: limpo.length,
      itens: contarItens(bruto),
      tipo: tipo,
      rotulo: rotuloDoTipo(tipo),
      alt: altDoTipo(tipo),
      titulo: titulo,
      resumo: resumo,
      destaques: destaques,
      links: links,
      codigo: codigo,
      erro: !!erro
    };
  }

  // Painéis só aparecem quando a resposta traz algo que vale destacar: erro, imagem gerada,
  // código, links, lista de verdade ou um texto longo. Conversa curta fica só na prévia.
  var TAMANHO_LONGO = 320;
  function precisaPainel(dados, temImagem) {
    if (!dados) return false;
    if (dados.erro || temImagem) return true;
    if (dados.codigo) return true;
    if (dados.links && dados.links.length) return true;
    if (dados.itens >= 2) return true;
    return dados.tamanho >= TAMANHO_LONGO;
  }

  // ---- ilustrações locais (SVG em data URI; nenhuma imagem externa) ----
  var VISUAIS = {
    sunset: '<svg xmlns="http://www.w3.org/2000/svg" width="400" height="220" viewBox="0 0 400 220"><defs><linearGradient id="sk" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#2F425B"/><stop offset=".4" stop-color="#788DA9"/><stop offset=".78" stop-color="#ffb067"/><stop offset="1" stop-color="#ffe3a6"/></linearGradient><linearGradient id="lk" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#ffb067"/><stop offset=".5" stop-color="#677E9B"/><stop offset="1" stop-color="#2C3D56"/></linearGradient><radialGradient id="sun"><stop offset="0" stop-color="#fff6d6"/><stop offset=".5" stop-color="#ffd58a" stop-opacity=".8"/><stop offset="1" stop-color="#ffb067" stop-opacity="0"/></radialGradient></defs><rect width="400" height="220" fill="url(#sk)"/><circle cx="262" cy="122" r="70" fill="url(#sun)"/><circle cx="262" cy="122" r="26" fill="#fff3cf"/><path d="M0 142 48 104 86 128 140 86 196 132 240 110 300 138 352 100 400 130V160H0Z" fill="#48617E" fill-opacity=".9"/><path d="M0 156 60 126 112 150 170 120 236 154 300 128 360 152 400 138V166H0Z" fill="#2D3F58"/><rect y="158" width="400" height="62" fill="url(#lk)"/><g stroke="#ffe3a6" stroke-opacity=".35" stroke-width="2" stroke-linecap="round"><path d="M230 172H296M244 182H282M220 192H304"/></g><g fill="#0F1C2C"><path d="M18 168 30 126 42 168Z"/><path d="M36 170 46 138 56 170Z"/><path d="M356 172 370 120 384 172Z"/></g><g><rect x="96" y="146" width="74" height="24" fill="#0C1927"/><path d="M90 146 133 128 176 146Z" fill="#162234"/><rect x="108" y="154" width="14" height="10" fill="#ffd27a"/><rect x="138" y="154" width="22" height="10" fill="#ffd27a" fill-opacity=".85"/></g></svg>',
    neon: '<svg xmlns="http://www.w3.org/2000/svg" width="400" height="220" viewBox="0 0 400 220"><defs><linearGradient id="bg" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#0A1520"/><stop offset=".6" stop-color="#2C3E56"/><stop offset="1" stop-color="#0D1B2A"/></linearGradient><linearGradient id="sun" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#ffe45c"/><stop offset="1" stop-color="#899CB2"/></linearGradient></defs><rect width="400" height="220" fill="url(#bg)"/><circle cx="200" cy="112" r="52" fill="url(#sun)"/><g fill="#1A263A"><rect x="140" y="104" width="120" height="4"/><rect x="140" y="116" width="120" height="6"/><rect x="140" y="130" width="120" height="8"/></g><rect y="140" width="400" height="80" fill="#0A1622"/><g stroke="#95A5B8" stroke-opacity=".7"><path d="M200 140-60 220M200 140 40 220M200 140 120 220M200 140 200 220M200 140 280 220M200 140 360 220M200 140 460 220M0 154H400M0 170H400M0 192H400"/></g><rect x="22" y="26" width="86" height="34" rx="8" fill="none" stroke="#95A5B8" stroke-width="3"/><rect x="292" y="40" width="82" height="30" rx="8" fill="none" stroke="#A0AEBD" stroke-width="3"/><path d="M38 43H92M308 55H358" stroke="#fff" stroke-opacity=".8" stroke-width="3" stroke-linecap="round"/><path d="M110 186q10-28 48-30h64q34 3 52 30Z" fill="#08121C" stroke="#A0AEBD" stroke-width="2"/><path d="M150 158q8-12 28-12h36q20 2 30 12Z" fill="#0C1A28" stroke="#95A5B8" stroke-width="1.5"/><circle cx="142" cy="188" r="12" fill="#08121C" stroke="#A0AEBD" stroke-width="2"/><circle cx="244" cy="188" r="12" fill="#08121C" stroke="#A0AEBD" stroke-width="2"/></svg>',
    dash: '<svg xmlns="http://www.w3.org/2000/svg" width="400" height="220" viewBox="0 0 400 220"><defs><linearGradient id="bar" x1="0" y1="1" x2="0" y2="0"><stop offset="0" stop-color="#94A4B7"/><stop offset="1" stop-color="#A0AEBD"/></linearGradient></defs><rect width="400" height="220" fill="#0F1D2D"/><g fill="#1F2C42"><rect x="16" y="16" width="112" height="52" rx="8"/><rect x="144" y="16" width="112" height="52" rx="8"/><rect x="272" y="16" width="112" height="52" rx="8"/></g><g fill="#A0AEBD"><rect x="28" y="30" width="40" height="5" rx="2.5" fill-opacity=".6"/><rect x="156" y="30" width="40" height="5" rx="2.5" fill-opacity=".6"/><rect x="284" y="30" width="40" height="5" rx="2.5" fill-opacity=".6"/></g><g fill="#fff"><rect x="28" y="44" width="62" height="12" rx="3"/><rect x="156" y="44" width="52" height="12" rx="3"/><rect x="284" y="44" width="70" height="12" rx="3"/></g><rect x="16" y="82" width="204" height="124" rx="10" fill="#192539"/><g fill="url(#bar)"><rect x="32" y="150" width="18" height="44" rx="3"/><rect x="58" y="124" width="18" height="70" rx="3"/><rect x="84" y="136" width="18" height="58" rx="3"/><rect x="110" y="106" width="18" height="88" rx="3"/><rect x="136" y="128" width="18" height="66" rx="3"/><rect x="162" y="98" width="18" height="96" rx="3"/><rect x="188" y="116" width="18" height="78" rx="3"/></g><rect x="232" y="82" width="152" height="124" rx="10" fill="#192539"/><polyline points="246,170 272,146 298,156 324,118 350,130 372,100" fill="none" stroke="#A0AEBD" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/><polyline points="246,186 272,172 298,178 324,158 350,166 372,148" fill="none" stroke="#BEC6CC" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" stroke-opacity=".8"/></svg>',
    editor: '<svg xmlns="http://www.w3.org/2000/svg" width="400" height="220" viewBox="0 0 400 220"><rect width="400" height="220" fill="#0C1826"/><rect width="400" height="26" fill="#162235"/><g><circle cx="16" cy="13" r="4.5" fill="#ff6b8b"/><circle cx="32" cy="13" r="4.5" fill="#ffd27a"/><circle cx="48" cy="13" r="4.5" fill="#6cf0b0"/></g><rect y="26" width="64" height="194" fill="#101D2E"/><g fill="#3C536E"><rect x="12" y="42" width="40" height="6" rx="3"/><rect x="12" y="58" width="32" height="6" rx="3"/><rect x="12" y="74" width="38" height="6" rx="3"/><rect x="12" y="90" width="28" height="6" rx="3"/></g><g fill="#4A6380"><rect x="82" y="40" width="10" height="6" rx="3"/><rect x="82" y="58" width="10" height="6" rx="3"/><rect x="82" y="76" width="10" height="6" rx="3"/><rect x="82" y="94" width="10" height="6" rx="3"/><rect x="82" y="112" width="10" height="6" rx="3"/><rect x="82" y="130" width="10" height="6" rx="3"/><rect x="82" y="148" width="10" height="6" rx="3"/><rect x="82" y="166" width="10" height="6" rx="3"/></g><g><rect x="104" y="40" width="46" height="6" rx="3" fill="#BDC5CC"/><rect x="156" y="40" width="70" height="6" rx="3" fill="#A0AEBD"/><rect x="120" y="58" width="60" height="6" rx="3" fill="#B5BFC8"/><rect x="186" y="58" width="90" height="6" rx="3" fill="#ffd27a"/><rect x="120" y="76" width="34" height="6" rx="3" fill="#BDC5CC"/><rect x="160" y="76" width="110" height="6" rx="3" fill="#6cf0b0"/><rect x="136" y="94" width="96" height="6" rx="3" fill="#B5BFC8"/><rect x="238" y="94" width="40" height="6" rx="3" fill="#C0C7CD"/><rect x="136" y="112" width="70" height="6" rx="3" fill="#A0AEBD"/><rect x="212" y="112" width="100" height="6" rx="3" fill="#ffd27a"/><rect x="120" y="130" width="50" height="6" rx="3" fill="#BDC5CC"/><rect x="104" y="148" width="26" height="6" rx="3" fill="#B5BFC8"/><rect x="104" y="166" width="80" height="6" rx="3" fill="#6cf0b0"/><rect x="190" y="166" width="54" height="6" rx="3" fill="#A0AEBD"/></g><rect x="150" y="186" width="3" height="12" fill="#A0AEBD"/></svg>',
    orb: '<svg xmlns="http://www.w3.org/2000/svg" width="400" height="220" viewBox="0 0 400 220"><defs><radialGradient id="h"><stop offset="0" stop-color="#C8CED1" stop-opacity=".8"/><stop offset=".5" stop-color="#92A3B6" stop-opacity=".25"/><stop offset="1" stop-color="#94A4B7" stop-opacity="0"/></radialGradient></defs><rect width="400" height="220" fill="#0B1724"/><circle cx="200" cy="110" r="92" fill="url(#h)"/><g fill="none" stroke="#C8CED1"><circle cx="200" cy="110" r="56" stroke-opacity=".7"/><ellipse cx="200" cy="110" rx="92" ry="28" stroke-opacity=".45"/><ellipse cx="200" cy="110" rx="92" ry="28" stroke-opacity=".35" transform="rotate(60 200 110)"/><ellipse cx="200" cy="110" rx="92" ry="28" stroke-opacity=".3" transform="rotate(-60 200 110)"/></g><circle cx="200" cy="110" r="12" fill="#fff"/><circle cx="200" cy="110" r="26" fill="#C8CED1" fill-opacity=".18"/><g fill="#fff"><circle cx="94" cy="52" r="1.6"/><circle cx="318" cy="168" r="1.4"/><circle cx="330" cy="52" r="1.2"/><circle cx="72" cy="176" r="1.3"/></g></svg>',
    erro: '<svg xmlns="http://www.w3.org/2000/svg" width="400" height="220" viewBox="0 0 400 220"><rect width="400" height="220" fill="#0A1520"/><g stroke="#ff6b8b" stroke-opacity=".18"><path d="M0 40H400M0 80H400M0 120H400M0 160H400M0 200H400M40 0V220M80 0V220M120 0V220M160 0V220M200 0V220M240 0V220M280 0V220M320 0V220M360 0V220"/></g><circle cx="200" cy="110" r="66" fill="#ff4a59" fill-opacity=".08" stroke="#ff8a9a" stroke-opacity=".5"/><path d="M200 68 246 150H154Z" fill="none" stroke="#ff8a9a" stroke-width="3" stroke-linejoin="round"/><path d="M200 98v22" stroke="#ffd0d6" stroke-width="4" stroke-linecap="round"/><circle cx="200" cy="134" r="2.6" fill="#ffd0d6"/></svg>'
  };

  function dataUri(tipo) {
    var svg = VISUAIS[tipo] || VISUAIS.orb;
    return 'data:image/svg+xml;charset=utf-8,' + encodeURIComponent(svg);
  }

  function iniciar() {
    var caixa = document.getElementById('mini-janelas');
    var E = raiz.LunderCode;
    if (!caixa || !E || !E.on) return;

    var TEMPO_VISIVEL = 28000;   // quanto tempo os painéis ficam na tela
    var TEMPO_APOS_SAIR = 9000;  // depois de o mouse sair de cima deles
    var timerSaida = null;
    var timerRemover = null;

    function cancelarSaida() {
      if (timerSaida !== null) { clearTimeout(timerSaida); timerSaida = null; }
      if (timerRemover !== null) { clearTimeout(timerRemover); timerRemover = null; }
      Array.prototype.forEach.call(caixa.children, function (c) { c.classList.remove('saindo'); });
    }

    function limpar() {
      cancelarSaida();
      caixa.textContent = '';
      caixa.hidden = true;
      caixa.dataset.estado = 'vazio';
    }

    // Os painéis recolhem sozinhos; os fixados ficam até o usuário fechar ou fazer outra pergunta.
    function agendarSaida(ms) {
      cancelarSaida();
      timerSaida = setTimeout(function () {
        timerSaida = null;
        var soltos = Array.prototype.filter.call(caixa.children, function (c) { return c.dataset.fixado !== 'sim'; });
        if (!soltos.length) return;
        soltos.forEach(function (c) { c.classList.add('saindo'); });
        timerRemover = setTimeout(function () {
          timerRemover = null;
          soltos.forEach(function (c) { if (c.parentNode === caixa) c.remove(); });
          if (!caixa.children.length) limpar();
        }, 480);
      }, ms);
    }

    caixa.addEventListener('pointerenter', cancelarSaida);
    caixa.addEventListener('focusin', cancelarSaida);
    caixa.addEventListener('pointerleave', function () { if (caixa.children.length) agendarSaida(TEMPO_APOS_SAIR); });
    caixa.addEventListener('focusout', function (ev) {
      if (!caixa.contains(ev.relatedTarget) && caixa.children.length) agendarSaida(TEMPO_APOS_SAIR);
    });

    function imagemGerada() {
      var mensagens = document.querySelectorAll('#msgs .msg.assistant');
      if (!mensagens.length) return null;
      var ultima = mensagens[mensagens.length - 1];
      var img = ultima.querySelector('img.gen-img, .gen-img img, img');
      if (!img || !img.src) return null;
      if (!/^(data:|blob:|\/)/.test(img.src)) return null;
      return img.src;
    }

    // Ícone de cada tipo de painel (nomes do icones.js).
    var ICONE_TIPO = { erro: 'circle-alert', editor: 'code-xml', dash: 'activity', neon: 'image', sunset: 'layout-dashboard', orb: 'sparkles' };

    function el(tag, classe, texto) {
      var e = document.createElement(tag);
      if (classe) e.className = classe;
      if (texto != null) e.textContent = texto;
      return e;
    }

    // Painel de vidro estilo HUD: cabeçalho (ícone + rótulo + título), corpo e rodapé.
    function criarCard(dados, indice, imgGerada) {
      var artigo = el('article', 'mini-janela jv');
      artigo.dataset.pos = String(indice);
      artigo.dataset.tipo = dados.tipo || 'orb';
      artigo.style.animationDelay = (indice * 90) + 'ms';

      var cab = el('header', 'jv-cab');
      var ico = el('span', 'jv-ico');
      ico.setAttribute('aria-hidden', 'true');
      var nomeIco = document.createElement('span');
      nomeIco.setAttribute('data-ic', ICONE_TIPO[dados.tipo] || 'sparkles');
      nomeIco.setAttribute('data-tam', '16');
      ico.appendChild(nomeIco);
      cab.appendChild(ico);

      var tit = el('div', 'jv-tit');
      tit.appendChild(el('p', 'mini-rotulo', dados.rotulo || 'RESPOSTA'));
      tit.appendChild(el('h2', 'mini-titulo', dados.titulo || 'Resposta da LunderCode'));
      cab.appendChild(tit);

      var acoes = el('div', 'jv-acoes');
      var fixar = el('button', 'mini-fixar');
      fixar.type = 'button';
      fixar.setAttribute('aria-label', 'Fixar painel');
      fixar.setAttribute('aria-pressed', 'false');
      fixar.title = 'Fixar: não some sozinho';
      fixar.innerHTML = '<span data-ic="pin" data-tam="13"></span>';
      fixar.addEventListener('click', function () {
        var ligado = artigo.dataset.fixado !== 'sim';
        artigo.dataset.fixado = ligado ? 'sim' : 'nao';
        fixar.setAttribute('aria-pressed', String(ligado));
        fixar.setAttribute('aria-label', ligado ? 'Desafixar painel' : 'Fixar painel');
      });
      var fechar = el('button', 'mini-x');
      fechar.type = 'button';
      fechar.setAttribute('aria-label', 'Fechar painel');
      fechar.innerHTML = '<span data-ic="x" data-tam="14"></span>';
      fechar.addEventListener('click', function () {
        artigo.remove();
        if (!caixa.children.length) limpar();
      });
      acoes.appendChild(fixar);
      acoes.appendChild(fechar);
      cab.appendChild(acoes);
      artigo.appendChild(cab);

      var corpo = el('div', 'mini-corpo jv-corpo');

      // Imagem gerada de verdade (só no primeiro painel): aparece como a captura do painel de referência.
      if (indice === 0 && imgGerada) {
        var visual = el('div', 'mini-visual');
        var img = el('img', 'mini-img');
        img.loading = 'eager';
        img.alt = 'Imagem gerada na resposta';
        img.src = imgGerada;
        visual.appendChild(img);
        corpo.appendChild(visual);
      }
      if (dados.texto) corpo.appendChild(el('p', 'mini-texto', dados.texto));
      if (dados.destaques && dados.destaques.length) {
        var lista = el('ul', 'mini-lista');
        dados.destaques.forEach(function (item, i) {
          var li = el('li');
          li.appendChild(el('i', 'jv-n', String(i + 1).padStart(2, '0')));
          li.appendChild(el('span', '', item));
          lista.appendChild(li);
        });
        corpo.appendChild(lista);
      }
      if (dados.codigo) {
        var pre = el('pre', 'mini-codigo', dados.codigo.trecho);
        pre.setAttribute('aria-label', 'Trecho de ' + dados.codigo.linguagem);
        corpo.appendChild(pre);
      }
      if (dados.links && dados.links.length) {
        var links = el('div', 'mini-links');
        dados.links.forEach(function (l) {
          var a = el('a', '', l.rotulo);
          a.href = l.url;
          a.target = '_blank';
          a.rel = 'noopener noreferrer';
          links.appendChild(a);
        });
        corpo.appendChild(links);
      }
      artigo.appendChild(corpo);

      var rodape = el('footer', 'mini-rodape');
      rodape.appendChild(el('span', '', 'LUNDERCODE · AGORA'));
      var abrir = el('button', 'mini-abrir');
      abrir.type = 'button';
      abrir.innerHTML = 'Abrir conversa <span data-ic="arrow-up-right" data-tam="13"></span>';
      abrir.addEventListener('click', function () {
        var b = document.getElementById('btn-conversa');
        if (b) b.click();
      });
      rodape.appendChild(abrir);
      artigo.appendChild(rodape);

      if (raiz.Icones && raiz.Icones.hidratar) raiz.Icones.hidratar(artigo);
      return artigo;
    }

    function montar(resp) {
      limpar();
      if (!resp) return;
      var erro = !!resp.erro;
      var dados = analisarResposta(resp.content || '', erro);
      var imgGerada = imagemGerada();
      if (!precisaPainel(dados, !!imgGerada)) return;
      var cartoes = [];
      cartoes.push({
        tipo: dados.tipo,
        visual: dados.tipo,
        alt: dados.alt,
        rotulo: dados.rotulo,
        titulo: erro ? 'Não consegui concluir' : dados.titulo,
        texto: dados.resumo
      });

      if (!erro && dados.codigo) {
        cartoes.push({
          tipo: 'editor',
          visual: 'editor',
          alt: altDoTipo('editor'),
          rotulo: 'TRECHO · ' + String(dados.codigo.linguagem || 'código').toUpperCase(),
          titulo: 'Trecho da resposta',
          codigo: dados.codigo
        });
      } else if (!erro && dados.destaques.length >= 2) {
        cartoes.push({
          tipo: dados.tipo === 'editor' ? 'dash' : 'editor',
          visual: dados.tipo === 'editor' ? 'dash' : 'editor',
          alt: altDoTipo(dados.tipo === 'editor' ? 'dash' : 'editor'),
          rotulo: 'DESTAQUES',
          titulo: 'O que importa',
          destaques: dados.destaques.slice(0, 3)
        });
      }

      if (!erro && dados.links.length) {
        cartoes.push({
          tipo: 'dash',
          visual: 'dash',
          alt: altDoTipo('dash'),
          rotulo: 'FONTES',
          titulo: 'Links citados',
          links: dados.links
        });
      }

      cartoes.slice(0, LIMITE).forEach(function (dadosCard, i) {
        caixa.appendChild(criarCard(dadosCard, i, imgGerada));
      });
      caixa.hidden = false;
      caixa.dataset.estado = 'aberto';
      agendarSaida(TEMPO_VISIVEL);
    }

    E.on('resposta-inicio', limpar);
    E.on('conversa-trocada', limpar);
    E.on('resposta-fim', function (resp) {
      // A imagem gerada pode ser anexada ao DOM um instante depois do fim do texto.
      setTimeout(function () { montar(resp); }, 120);
    });
    limpar();
  }

  var api = { analisarResposta: analisarResposta, dataUri: dataUri, precisaPainel: precisaPainel };
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
  else {
    raiz.LunderCodeJanelas = api;
    if (typeof document !== 'undefined') {
      if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', iniciar);
      else iniciar();
    }
  }
})(typeof window !== 'undefined' ? window : globalThis);
