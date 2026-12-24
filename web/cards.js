// LunderCode — cards 3D: planeta de fundo, carrossel que só gira com o mouse,
// mini-cards no menu lateral e animação "gira → centro → tela cheia" ao abrir.
(function () {
  'use strict';
  var $ = function (s, r) { return (r || document).querySelector(s); };
  var $$ = function (s, r) { return Array.prototype.slice.call((r || document).querySelectorAll(s)); };
  var LEGENDA = {
    terminal: 'LINHA DE COMANDO', brain: 'MEMÓRIA DO PROJETO', mente: 'NEURÔNIOS E ESTUDO',
    laboratorio: 'CORE EM AÇÃO', empresa: 'MODO EMPRESA', holo: 'GESTOS E HOLOGRAMA',
    tradutor: 'VOZ EM TEMPO REAL', ajustes: 'AJUSTES DO SISTEMA'
  };
  var reduzir = window.matchMedia && matchMedia('(prefers-reduced-motion: reduce)').matches;
  function el(t, c, h) { var e = document.createElement(t); if (c) e.className = c; if (h != null) e.innerHTML = h; return e; }
  function ic(nome, tam) { return window.Icones ? window.Icones.svg(nome, tam) : document.createTextNode(''); }

  // ------- páginas (lidas do menu atual, então qualquer aba nova entra sozinha) -------
  var PAGS = $$('#menu nav button[data-pag]').filter(function (b) { return b.dataset.pag !== 'chat'; }).map(function (b, i) {
    var p = b.dataset.pag, s = b.querySelector('[data-ic]');
    return { pag: p, nome: (b.querySelector('.nav-txt') || b).textContent.trim(), icone: s ? s.dataset.ic : 'sparkles', hue: (i * 41 + 200) % 360, n: i };
  });
  var POR_PAG = {}; PAGS.forEach(function (p) { POR_PAG[p.pag] = p; });

  // ------- planeta de fundo: mesmo vídeo e enquadramento do arquivo de referência -------
  // Fontes em ordem: /planeta.mp4 (coloque o arquivo na pasta web/ para funcionar offline) e a URL original.
  var PLANETA_SRC = ['/planeta.mp4', 'https://d8j0ntlcm91z4.cloudfront.net/user_38xzZboKViGWJOttwIXH07lWA1P/hf_20260912_104036_bd6924f6-3c8e-417e-8465-6d03c8c2e9e6.mp4'];
  var PLANETA_POSTER = 'https://d2ol7oe51mr4n9.cloudfront.net/user_38xzZboKViGWJOttwIXH07lWA1P/82e7eb75-c65f-490a-99b5-f3d1cad54200.webp';
  (function planeta() {
    var host = $('#planeta'); if (!host) return;
    var ok = false, caiu = false;
    function eco() { return document.documentElement.classList.contains('eco'); }
    function mk(ativo) {
      var v = el('video', 'pl-video' + (ativo ? ' ativo' : ''));
      v.muted = true; v.loop = true; v.playsInline = true; v.preload = ativo ? 'auto' : 'none'; v.poster = PLANETA_POSTER; v.setAttribute('muted', '');
      PLANETA_SRC.forEach(function (u) { var o = document.createElement('source'); o.src = u; o.type = 'video/mp4'; v.appendChild(o); });
      v.lastChild.addEventListener('error', function () { if (!ok) fallback(); });
      v.addEventListener('loadeddata', function () { ok = true; });
      host.appendChild(v); return v;
    }
    var a = mk(true), b = mk(false), ativo = a, espera = b, trocando = false;
    function cruzar() {
      if (eco() || trocando || !ativo.duration || ativo.duration - ativo.currentTime > .9) return;
      trocando = true; espera.preload = 'auto'; espera.load(); espera.currentTime = 0;
      var p = espera.play(); (p && p.then ? p : Promise.resolve()).then(function () {
        espera.classList.add('ativo'); ativo.classList.remove('ativo');
        var velho = ativo; ativo = espera; espera = velho;
        setTimeout(function () { espera.pause(); trocando = false; }, 950);
      }).catch(function () { trocando = false; });
    }
    [a, b].forEach(function (e) { e.addEventListener('timeupdate', cruzar); });
    var p0 = eco() ? null : a.play(); if (p0 && p0.catch) p0.catch(function () {});
    addEventListener('lundercode-eco', function (e) { if (e.detail.eco) { a.pause(); b.pause(); } else if (!caiu && visivel()) ativo.play().catch(function () {}); });
    function visivel() { return !!host.getClientRects().length; }
    document.addEventListener('visibilitychange', function () { if (document.hidden) { a.pause(); b.pause(); } else if (!caiu && !eco() && visivel()) ativo.play().catch(function () {}); });
    new MutationObserver(function () { if (caiu) return; if (!visivel()) { a.pause(); b.pause(); } else if (!document.hidden && !eco()) ativo.play().catch(function () {}); })
      .observe($('#pag-chat'), { attributes: true, attributeFilter: ['class'] });
    setTimeout(function () { if (!ok && !caiu && a.networkState !== 2) fallback(); }, 25000);   // só cai para o planeta desenhado se o vídeo realmente não carregar   // sem vídeo (offline): usa o planeta desenhado

    // Fallback offline: planeta em WebGL, posicionado embaixo à direita como no arquivo de referência.
    function fallback() {
      if (caiu) return; caiu = true; a.pause(); b.pause(); a.remove(); b.remove();
      var cv = el('canvas', 'pl-canvas'); host.appendChild(cv);
      var gl = cv.getContext('webgl', { antialias: false, alpha: false, powerPreference: 'low-power' });
      if (!gl) { host.classList.add('sem-gl'); return; }
      var VS = 'attribute vec2 p;void main(){gl_Position=vec4(p,0.,1.);}';
      var FS = 'precision mediump float;uniform vec2 R;uniform float T,E;' +
        'float h(vec3 p){p=fract(p*.3183099+.1);p*=17.;return fract(p.x*p.y*p.z*(p.x+p.y+p.z));}' +
        'float n(vec3 x){vec3 i=floor(x),f=fract(x);f=f*f*(3.-2.*f);return mix(mix(mix(h(i),h(i+vec3(1,0,0)),f.x),mix(h(i+vec3(0,1,0)),h(i+vec3(1,1,0)),f.x),f.y),mix(mix(h(i+vec3(0,0,1)),h(i+vec3(1,0,1)),f.x),mix(h(i+vec3(0,1,1)),h(i+vec3(1,1,1)),f.x),f.y),f.z);}' +
        'float fb(vec3 p){float a=.5,s=0.;for(int i=0;i<5;i++){s+=a*n(p);p*=2.03;a*=.5;}return s;}' +
        'void main(){vec2 u=(gl_FragCoord.xy-.5*R)/R.y;float ar=R.x/R.y;u.x-=(ar<1.?0.:.30*ar);u.y+=.20;vec3 col=vec3(.022,.045,.072);' +
        'vec2 g=floor(gl_FragCoord.xy/2.);col+=step(.9972,fract(sin(dot(g,vec2(12.9,78.2)))*43758.5))*.7;' +
        'float r=min(.34,.42*ar),d=length(u);vec3 acc=vec3(.42,.55,.72)+vec3(E*.10,E*.12,E*.14);' +
        'if(d<r){vec3 nr=vec3(u/r,sqrt(1.-(d/r)*(d/r)));float a=T*.05;mat2 m=mat2(cos(a),-sin(a),sin(a),cos(a));vec3 q=nr;q.xz=m*q.xz;' +
        'float t=fb(q*2.6+vec3(0,0,T*.01));float bd=fb(vec3(q.y*7.,q.x*1.5,T*.02));' +
        'vec3 base=mix(vec3(.040,.085,.150),vec3(.47,.58,.72),t);base=mix(base,vec3(.88,.88,.86),smoothstep(.55,.8,bd)*.42);' +
        'float lit=clamp(dot(nr,normalize(vec3(-.6,.45,.7))),0.,1.);float rim=pow(1.-nr.z,3.);col=base*(.12+lit*1.1)+acc*rim*(.5+E*.4);}' +
        'col+=acc*exp(-max(d-r,0.)*7.5)*(.38+E*.35)*step(r,d)+acc*exp(-abs(d-r)*55.)*.5;gl_FragColor=vec4(col,1.);}';
      function sh(t, c) { var o = gl.createShader(t); gl.shaderSource(o, c); gl.compileShader(o); return o; }
      var pr = gl.createProgram(); gl.attachShader(pr, sh(gl.VERTEX_SHADER, VS)); gl.attachShader(pr, sh(gl.FRAGMENT_SHADER, FS)); gl.linkProgram(pr);
      if (!gl.getProgramParameter(pr, gl.LINK_STATUS)) { host.classList.add('sem-gl'); return; }
      gl.useProgram(pr);
      gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer()); gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);
      var lp = gl.getAttribLocation(pr, 'p'); gl.enableVertexAttribArray(lp); gl.vertexAttribPointer(lp, 2, gl.FLOAT, false, 0, 0);
      var uR = gl.getUniformLocation(pr, 'R'), uT = gl.getUniformLocation(pr, 'T'), uE = gl.getUniformLocation(pr, 'E');
      var en = 0, alvoE = 0, t0 = performance.now(), ult = 0, hud = $('#hud');
      function est() { var e = hud && hud.dataset.estado; alvoE = e === 'PENSANDO' ? 1 : e === 'FALANDO' ? 1.5 : e === 'OUVINDO' ? .6 : 0; }
      if (hud) new MutationObserver(est).observe(hud, { attributes: true, attributeFilter: ['data-estado'] });
      function tam() { var k = (window.__plEscala || .8); cv.width = Math.max(2, innerWidth * k | 0); cv.height = Math.max(2, innerHeight * k | 0); gl.viewport(0, 0, cv.width, cv.height); }
      tam(); addEventListener('resize', tam);
      (function quadro(now) {
        requestAnimationFrame(quadro);
        if (document.hidden || eco() || !visivel() || now - ult < 33) return;
        ult = now; en += (alvoE - en) * .05;
        gl.uniform2f(uR, cv.width, cv.height); gl.uniform1f(uT, (now - t0) / 1000); gl.uniform1f(uE, en); gl.drawArrays(gl.TRIANGLES, 0, 3);
      })(0);
    }
    if (window.__plForcaFallback) fallback();
  })();

  // pausa animações CSS quando a janela some (economiza bateria)
  document.addEventListener('visibilitychange', function () { document.documentElement.classList.toggle('oculto', document.hidden); });

  // ------- animação: gira, vai ao centro e amplia até a tela cheia -------
  var ocupado = false, livre = false;
  function voar(origem, info, fim) {
    var r = origem.getBoundingClientRect();
    if (reduzir || !r.width || !el('div').animate) { setTimeout(function () { fim(); ocupado = false; }, 0); return; }   // sem animação: navega logo depois do clique atual (evita reentrada no mesmo botão)
    var cena = el('div', 'cv-cena'), carta = el('div', 'cv-carta');
    var f = el('div', 'cv-face cv-frente'), v = el('div', 'cv-face cv-verso');
    f.appendChild(ic(info.icone, 44));
    f.appendChild(el('b', '', info.nome));
    f.appendChild(el('small', '', 'LUNDERCODE · ' + String(info.n + 1).padStart(2, '0')));
    v.appendChild(el('i', 'cv-faixa')); v.appendChild(el('span', 'cv-l', 'L'));
    carta.append(f, v); cena.appendChild(carta); document.body.appendChild(cena);
    var vw = innerWidth, vh = innerHeight, w = Math.min(380, vw * .8), h = w * .63;
    var ini = { left: r.left + 'px', top: r.top + 'px', width: r.width + 'px', height: r.height + 'px' };
    var ant = origem.style.opacity; origem.style.opacity = '0';
    var anim = carta.animate([
      Object.assign({ transform: 'rotateY(0deg)', borderRadius: '12px', easing: 'cubic-bezier(.45,.05,.2,1)' }, ini),
      { offset: .55, left: (vw - w) / 2 + 'px', top: (vh - h) / 2 + 'px', width: w + 'px', height: h + 'px', transform: 'rotateY(540deg)', borderRadius: '18px', easing: 'cubic-bezier(.7,0,.25,1)' },
      { left: '0px', top: '0px', width: vw + 'px', height: vh + 'px', transform: 'rotateY(720deg)', borderRadius: '0px' }
    ], { duration: 1300, fill: 'forwards' });
    var feito = false;
    function terminar() {
      if (feito) return; feito = true; origem.style.opacity = ant;
      fim();
      var s = cena.animate([{ opacity: 1 }, { opacity: 0 }], { duration: 420, fill: 'forwards' });
      s.onfinish = function () { cena.remove(); ocupado = false; };
    }
    anim.onfinish = terminar; setTimeout(terminar, 2200);
  }

  function navegar(pag, origem) {
    var btn = $('#menu nav button[data-pag="' + pag + '"]'), info = POR_PAG[pag];
    if (!btn || ocupado) return; ocupado = true;
    function ir() { try { if (navigator.vibrate && matchMedia('(pointer: coarse)').matches) navigator.vibrate(14); } catch (x) {} livre = true; try { btn.click(); } finally { livre = false; } if (!info) ocupado = false; }
    if (!info) return ir();
    voar(origem || btn, info, ir);
  }

  // intercepta os cliques do menu (captura) para tocar a animação antes de navegar
  document.addEventListener('click', function (e) {
    var b = e.target.closest && e.target.closest('#menu nav button[data-pag]');
    if (!b || livre || b.dataset.pag === 'chat') return;
    e.preventDefault(); e.stopImmediatePropagation();
    navegar(b.dataset.pag, b);
  }, true);

  // ------- carrossel dentro do menu lateral (aparece ao encostar o mouse na lateral) -------
  var space = $('#cardsEspaco'), orbit = $('#cardsOrbita');
  if (!space || !orbit || !PAGS.length) return;
  var dots = $('#cardsDots'), contador = $('#cardsContador'), cards = [];
  PAGS.forEach(function (p, i) {
    var c = el('article', 'cd'); c.tabIndex = 0; c.setAttribute('role', 'button'); c.setAttribute('aria-label', 'Abrir ' + p.nome);
    var f = el('div', 'face front');
    f.appendChild(el('div', 'front-aura')); f.appendChild(el('div', 'front-wash'));
    f.appendChild(el('span', 'card-kicker', 'LUNDERCODE · ' + String(i + 1).padStart(2, '0')));
    f.appendChild(el('div', 'card-word', p.nome + '<span>.</span>'));
    f.appendChild(el('span', 'card-caption', LEGENDA[p.pag] || 'ABRIR'));
    var sim = el('span', 'card-symbol'); sim.appendChild(ic(p.icone, 22)); f.appendChild(sim);
    var k = el('div', 'face back', '<div class="stripe"></div><span class="back-kicker">LUNDERCODE / ' + p.nome.toUpperCase() + '</span><strong>' + p.nome + '</strong><span class="back-mark">L</span>');
    c.append(f, k); orbit.appendChild(c); cards.push(c);
    dots.appendChild(el('i', i ? '' : 'selected'));
  });
  var pontos = $$('i', dots), N = cards.length;
  var progress = 0, alvo = 0, mouse = { x: 0, y: 0, tx: 0, ty: 0 };
  var horizontal = function () { return false; }, menu = $('#menu'), primeiro = true, sujo = true;
  var suave = function (t) { return t * t * (3 - 2 * t); };
  var mod = function (n) { return ((n % N) + N) % N; };

  var rafCards = 0, menuVisivel = false;
  function render() {
    rafCards = 0;
    if (document.hidden || !menu.classList.contains('aberto')) return;
    primeiro = false;
    progress += (alvo - progress) * .11; if (Math.abs(alvo - progress) < .0005) progress = alvo;
    mouse.x += (mouse.tx - mouse.x) * .08; mouse.y += (mouse.ty - mouse.y) * .08;
    if (progress === alvo && Math.abs(mouse.tx - mouse.x) < .003 && Math.abs(mouse.ty - mouse.y) < .003 && !sujo) return;   // nada mudou: não mexe no DOM
    sujo = false;
    var hor = horizontal(), w = cards[0].offsetWidth, h = cards[0].offsetHeight;
    cards.forEach(function (card, i) {
      var off = i - progress;
      while (off > N / 2) off -= N; while (off < -N / 2) off += N;
      var abs = Math.abs(off), sign = Math.sign(off), t = suave(Math.min(abs, 1)), x = 0, y = 0, z = 0, rot = 0;
      if (abs <= 1) { if (hor) { x = -sign * t * (w + 25); z = 360 - t * 180; rot = sign * t * 42; } else { y = -sign * t * (h + 30); z = 400 - t * 180; rot = -sign * t * 132; } }
      else if (abs <= 2) { var q = suave(abs - 1); if (hor) { x = -sign * ((w + 25) + q * w * .95); z = 180 - q * 260; rot = sign * (42 + q * 115); } else { y = -sign * ((h + 30) + q * innerHeight * .34); z = 220 - q * 280; rot = -sign * (132 + q * 43); } }
      else { var q2 = suave(Math.min(abs - 2, 1)); if (hor) { x = -sign * (w * 1.95 + q2 * w); z = -80 - q2 * 180; rot = sign * (157 + q2 * 35); } else { y = -sign * (innerHeight * .55 + q2 * innerHeight * .4); z = -60 - q2 * 190; rot = -sign * (175 + q2 * 20); } }
      var centro = Math.max(0, 1 - abs), tx = -mouse.y * 12 * centro, ty = mouse.x * 15 * centro;
      x = Math.round(x * 100) / 100; y = Math.round(y * 100) / 100; z = Math.round(z * 100) / 100; rot = Math.round(rot * 100) / 100; tx = Math.round(tx * 100) / 100; ty = Math.round(ty * 100) / 100;
      card.style.visibility = abs > 2.4 ? 'hidden' : 'visible';
      card.style.zIndex = String(Math.round(z + 500));
      card.style.transform = hor
        ? 'translate3d(calc(-50% + ' + x + 'px),-50%,' + z + 'px) rotateY(' + (rot + ty) + 'deg) rotateX(' + tx + 'deg) rotateZ(-2deg)'
        : 'translate3d(-50%,calc(-50% + ' + y + 'px),' + z + 'px) rotateX(' + (rot + tx) + 'deg) rotateY(' + ty + 'deg) rotateZ(-2deg)';
      card.classList.toggle('ativo', i === mod(alvo));
    });
    rafCards = requestAnimationFrame(render);
  }
  function iniciarRender() { if (!rafCards && !document.hidden && menu.classList.contains('aberto')) { sujo = true; rafCards = requestAnimationFrame(render); } }
  new MutationObserver(iniciarRender).observe(menu, { attributes: true, attributeFilter: ['class'] });
  document.addEventListener('visibilitychange', function () { if (document.hidden && rafCards) { cancelAnimationFrame(rafCards); rafCards = 0; } else iniciarRender(); });
  addEventListener('resize', function () { sujo = true; iniciarRender(); });
  function atualizarUI() {
    var a = mod(alvo); contador.textContent = String(a + 1).padStart(2, '0');
    pontos.forEach(function (d, i) { d.classList.toggle('selected', i === a); });
  }
  var ultimo = 0;
  function toque(ms) { try { if (navigator.vibrate && matchMedia('(pointer: coarse)').matches) navigator.vibrate(ms); } catch (x) {} }
  function passo(n) { toque(6); alvo += n; ultimo = performance.now(); atualizarUI(); }

  // O carrossel NÃO anda sozinho: só gira quando o mouse passa para baixo (próximo) ou para cima (anterior).
  // Zonas: parte de baixo do carrossel = próximo, parte de cima = anterior. O meio fica livre para clicar.
  var acc = 0, lx = null, ly = null;
  space.addEventListener('pointermove', function (e) {
    if (e.pointerType !== 'mouse') return;
    var r = space.getBoundingClientRect(), hor = horizontal();
    var pos = hor ? (e.clientX - r.left) / r.width : (e.clientY - r.top) / r.height;
    var d = lx === null ? 0 : (hor ? e.clientX - lx : e.clientY - ly); lx = e.clientX; ly = e.clientY;
    var zona = pos > .72 ? 1 : pos < .28 ? -1 : 0;
    space.dataset.zona = zona;
    if (!zona) { acc = 0; return; }
    if (d * zona > 0) acc += Math.abs(d); else acc = Math.max(0, acc - Math.abs(d));
    var now = performance.now();
    if (acc >= 22 && now - ultimo > 700) { passo(zona); acc = 0; }
  });
  space.addEventListener('pointerleave', function () { lx = ly = null; acc = 0; space.dataset.zona = 0; });
  // toque: arrastar curto muda de card
  var tx0 = 0, ty0 = 0, arrastou = false;
  space.addEventListener('pointerdown', function (e) { if (e.pointerType === 'mouse') return; tx0 = e.clientX; ty0 = e.clientY; arrastou = false; });
  space.addEventListener('pointerup', function (e) {
    if (e.pointerType === 'mouse') return;
    var dx = e.clientX - tx0, dy = e.clientY - ty0;
    // Gesto horizontal troca o card; gesto vertical fica livre para rolar o próprio menu.
    if (Math.abs(dx) > 42 && Math.abs(dx) > Math.abs(dy) * 1.2) { arrastou = true; passo(dx < 0 ? 1 : -1); setTimeout(function () { arrastou = false; }, 80); }
  });
  window.addEventListener('pointermove', function (e) {
    mouse.tx = Math.max(-1, Math.min(1, (e.clientX - innerWidth / 2) / (innerWidth / 2)));
    mouse.ty = Math.max(-1, Math.min(1, (e.clientY - innerHeight / 2) / (innerHeight / 2)));
  }, { passive: true });
  document.addEventListener('mouseleave', function () { mouse.tx = 0; mouse.ty = 0; });
  $('#cardsAnt').addEventListener('click', function () { passo(-1); });
  $('#cardsProx').addEventListener('click', function () { passo(1); });
  pontos.forEach(function (d, i) { d.addEventListener('click', function () { var df = i - mod(alvo); if (df > N / 2) df -= N; if (df < -N / 2) df += N; passo(df); }); });

  // clique: card da frente abre a interface; os outros primeiro vêm para a frente
  cards.forEach(function (c, i) {
    function acao() {
      if (arrastou) return;
      if (i === mod(alvo)) navegar(PAGS[i].pag, c);
      else { var df = i - mod(alvo); if (df > N / 2) df -= N; if (df < -N / 2) df += N; passo(df); }
    }
    c.addEventListener('click', acao);
    c.addEventListener('keydown', function (e) { if (/^Arrow/.test(e.key)) e.stopPropagation(); if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); acao(); } else if (e.key === 'ArrowDown') passo(1); else if (e.key === 'ArrowUp') passo(-1); });
  });
  atualizarUI(); iniciarRender();
})();
