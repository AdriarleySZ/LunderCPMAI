// LunderCode — imagem de fundo da tela inicial + paleta automática.
// - A imagem aparece só na tela inicial (aba "Início"); as outras abas mantêm o fundo liso.
// - As cores do app inteiro (as 5 variáveis --paleta-*) saem da imagem: tom dominante + escurecimento.
// - A imagem é reduzida (máx. 1600 px) e guardada neste navegador (IndexedDB). Nada vai para o servidor.
(function () {
  'use strict';
  var raiz = document.documentElement;
  var $ = function (s, r) { return (r || document).querySelector(s); };
  var CHAVE_CFG = 'lundercode_fundo_cfg';
  var DB = 'lundercode-fundo', LOJA = 'img', ID = 'atual';
  var PALETA_PADRAO = null;          // null = usa as cores do tema-one.css
  var VARS = ['--paleta-abismo', '--paleta-casco', '--paleta-aco', '--paleta-nevoa', '--paleta-luar'];

  var ORB_PADRAO = { cor: '', brilho: 100, intensidade: 100 };
  var CAIXA_PADRAO = { fundo: '', borda: '', transparencia: 0, brilho: 0, texto: '', placeholder: '' };
  var cfg = { ativo: false, cores: true, escurecer: 0.55, paleta: null, orb: Object.assign({}, ORB_PADRAO), caixa: Object.assign({}, CAIXA_PADRAO) };
  var urlAtual = '';
  var camada = null, pop = null, input = null;

  function lerCfg() { try { var v = JSON.parse(localStorage.getItem(CHAVE_CFG) || 'null'); if (v && typeof v === 'object') { Object.assign(cfg, v); cfg.orb = Object.assign({}, ORB_PADRAO, v.orb); cfg.caixa = Object.assign({}, CAIXA_PADRAO, v.caixa); } } catch (e) { /* sem storage */ } }
  function salvarCfg() { try { localStorage.setItem(CHAVE_CFG, JSON.stringify(cfg)); } catch (e) { /* sem storage */ } }

  // ---------------- IndexedDB (a imagem em si) ----------------
  function abrirDb() {
    return new Promise(function (ok, erro) {
      if (!window.indexedDB) return erro(new Error('sem indexedDB'));
      var r = indexedDB.open(DB, 1);
      r.onupgradeneeded = function () { r.result.createObjectStore(LOJA); };
      r.onsuccess = function () { ok(r.result); };
      r.onerror = function () { erro(r.error); };
    });
  }
  function dbPegar() {
    return abrirDb().then(function (db) {
      return new Promise(function (ok, erro) {
        var q = db.transaction(LOJA, 'readonly').objectStore(LOJA).get(ID);
        q.onsuccess = function () { ok(q.result || null); };
        q.onerror = function () { erro(q.error); };
      });
    });
  }
  function dbGuardar(blob) {
    return abrirDb().then(function (db) {
      return new Promise(function (ok, erro) {
        var t = db.transaction(LOJA, 'readwrite');
        if (blob) t.objectStore(LOJA).put(blob, ID); else t.objectStore(LOJA).delete(ID);
        t.oncomplete = function () { ok(); };
        t.onerror = function () { erro(t.error); };
      });
    });
  }

  // ---------------- cor: tom dominante da imagem -> 5 cores da paleta ----------------
  function rgb2hsl(r, g, b) {
    r /= 255; g /= 255; b /= 255;
    var mx = Math.max(r, g, b), mn = Math.min(r, g, b), l = (mx + mn) / 2, h = 0, s = 0, d = mx - mn;
    if (d) {
      s = l > .5 ? d / (2 - mx - mn) : d / (mx + mn);
      h = mx === r ? (g - b) / d + (g < b ? 6 : 0) : mx === g ? (b - r) / d + 2 : (r - g) / d + 4;
      h *= 60;
    }
    return [h, s, l];
  }
  function hsl(h, s, l) { return 'hsl(' + Math.round(h) + ' ' + Math.round(s * 100) + '% ' + Math.round(l * 100) + '%)'; }

  // Histograma de matiz (36 faixas) pesado por saturação e por luminosidade "boa" (nem preto, nem branco).
  function extrairPaleta(img) {
    var n = 64, c = document.createElement('canvas'); c.width = n; c.height = n;
    var g = c.getContext('2d', { willReadFrequently: true });
    g.drawImage(img, 0, 0, n, n);
    var d = g.getImageData(0, 0, n, n).data;
    var bins = new Array(36).fill(0), sat = new Array(36).fill(0), cnt = new Array(36).fill(0), lum = 0, total = 0;
    for (var i = 0; i < d.length; i += 4) {
      if (d[i + 3] < 200) continue;
      var x = rgb2hsl(d[i], d[i + 1], d[i + 2]);
      lum += x[2]; total++;
      var peso = x[1] * (1 - Math.abs(x[2] - .5) * 1.6);
      if (peso <= 0.02) continue;
      var k = Math.floor(x[0] / 10) % 36;
      bins[k] += peso; sat[k] += x[1]; cnt[k]++;
    }
    var melhor = 0;
    for (var j = 1; j < 36; j++) if (bins[j] > bins[melhor]) melhor = j;
    var forca = bins[melhor] / Math.max(1, total);
    var h, s;
    if (!cnt[melhor] || forca < 0.02) {            // imagem quase cinza: usa um azul-aço neutro
      h = 212; s = 0.18;
    } else {
      // média circular entre a faixa vencedora e as vizinhas (evita pular de laranja para amarelo)
      var sx = 0, sy = 0, w = 0;
      [-1, 0, 1].forEach(function (o) {
        var kk = (melhor + o + 36) % 36, a = (kk * 10 + 5) * Math.PI / 180;
        sx += Math.cos(a) * bins[kk]; sy += Math.sin(a) * bins[kk]; w += bins[kk];
      });
      h = (Math.atan2(sy / w, sx / w) * 180 / Math.PI + 360) % 360;
      s = Math.min(.72, Math.max(.28, sat[melhor] / cnt[melhor]));
    }
    return {
      h: Math.round(h), s: +s.toFixed(2), media: +(lum / Math.max(1, total)).toFixed(2),
      cores: {
        '--paleta-abismo': hsl(h, Math.min(.5, s * .62), .075),
        '--paleta-casco': hsl(h, Math.min(.5, s * .55), .15),
        '--paleta-aco': hsl(h, s * .5, .30),
        '--paleta-nevoa': hsl(h, Math.min(.65, s * .8), .66),
        '--paleta-luar': hsl(h, .14, .89)
      }
    };
  }

  function aplicarPaleta(p) {
    var st = raiz.style;
    if (p && p.cores && cfg.cores) {
      VARS.forEach(function (v) { st.setProperty(v, p.cores[v]); });
      // Matiz e saturação do fundo: o CSS (build_css.py) deriva daqui as cores azul-acinzentadas de todas as abas e da caixa de texto.
      st.setProperty('--matiz', String(Math.round(p.h)));
      st.setProperty('--sat', String(Math.max(0.7, Math.min(2.6, p.s / 0.18)).toFixed(2)));
      raiz.classList.add('fundo-cores');
      var m = $('meta[name="theme-color"]'); if (m) m.setAttribute('content', '#' + corHex(p.cores['--paleta-abismo']));
    } else {
      VARS.forEach(function (v) { st.removeProperty(v); });
      st.removeProperty('--matiz'); st.removeProperty('--sat');
      raiz.classList.remove('fundo-cores');
      var m2 = $('meta[name="theme-color"]'); if (m2) m2.setAttribute('content', '#0D1B2A');
    }
    aplicarOrb(p || null);
  }
  function corHex(cssHsl) {
    var t = document.createElement('canvas'); t.width = t.height = 1;
    var g = t.getContext('2d'); g.fillStyle = cssHsl; g.fillRect(0, 0, 1, 1);
    var d = g.getImageData(0, 0, 1, 1).data;
    return [d[0], d[1], d[2]].map(function (n) { return ('0' + n.toString(16)).slice(-2); }).join('');
  }

  // ---------------- camada da imagem ----------------
  function garantirCamada() {
    if (camada) return camada;
    camada = document.createElement('div');
    camada.id = 'fundo-img';
    camada.setAttribute('aria-hidden', 'true');
    document.body.insertBefore(camada, document.body.firstChild);
    return camada;
  }
  function pintar() {
    var c = garantirCamada();
    c.style.setProperty('--fundo-escuro', String(cfg.escurecer));
    if (urlAtual && cfg.ativo) { c.style.backgroundImage = 'url("' + urlAtual + '")'; raiz.classList.add('fundo-on'); }
    else { c.style.backgroundImage = 'none'; raiz.classList.remove('fundo-on'); }
  }
  // ---------------- personalização: ORB e caixa de texto (mesmo armazenamento do fundo, aplicada na hora) ----------------
  function lerCor(t) { var N = window.LunderCodeNucleo; return N && N.lerCor ? N.lerCor(t) : null; }
  // 'hsl(212 12% 66%)' (formato da paleta) -> [r, g, b]
  function hslParaRgb(t) {
    var m = /hsl\(\s*([\d.]+)\s+([\d.]+)%\s+([\d.]+)%/.exec(String(t || '')); if (!m) return null;
    var h = Number(m[1]) / 360, S = Number(m[2]) / 100, L = Number(m[3]) / 100;
    var q = L < .5 ? L * (1 + S) : L + S - L * S, p = 2 * L - q;
    var f = function (x) { x = (x + 1) % 1; return x < 1 / 6 ? p + (q - p) * 6 * x : x < .5 ? q : x < 2 / 3 ? p + (q - p) * (2 / 3 - x) * 6 : p; };
    return [f(h + 1 / 3), f(h), f(h - 1 / 3)].map(function (v) { return Math.round(v * 255); });
  }
  // O ORB segue a cor do fundo; uma cor escolhida por você no painel tem prioridade sobre ela.
  function aplicarOrb(pal) {
    var N = window.LunderCodeNucleo; if (!N || !N.personalizar) return;
    var p = pal === undefined ? (cfg.ativo ? cfg.paleta : null) : pal;
    var base = p && p.cores && cfg.cores ? hslParaRgb(p.cores['--paleta-nevoa']) : null;
    N.personalizar({ cor: lerCor(cfg.orb.cor), base: base, brilho: cfg.orb.brilho / 100, intensidade: cfg.orb.intensidade / 100 });
  }
  function aplicarCaixa() {
    var c = cfg.caixa, fundo = lerCor(c.fundo), borda = lerCor(c.borda), texto = lerCor(c.texto), ph = lerCor(c.placeholder);
    var alfa = 1 - Math.max(0, Math.min(90, Number(c.transparencia) || 0)) / 100, glow = Math.max(0, Math.min(100, Number(c.brilho) || 0));
    var base = '#pag-chat .composer', r = [], reg = [];
    var rgba = function (v, a) { return 'rgba(' + v[0] + ',' + v[1] + ',' + v[2] + ',' + a + ')'; };
    if (fundo) reg.push('background:' + rgba(fundo, alfa) + ' !important');
    else if (Number(c.transparencia) > 0) reg.push('opacity:' + alfa.toFixed(2));
    if (borda) reg.push('border-color:' + rgba(borda, 1) + ' !important');
    if (glow > 0) { var gc = borda || fundo || [181, 191, 200]; reg.push('box-shadow:0 0 ' + Math.round(8 + glow * 0.4) + 'px ' + Math.round(glow / 12) + 'px ' + rgba(gc, (0.15 + glow / 160).toFixed(2)) + ' !important'); }
    if (reg.length) r.push('html body ' + base + '{' + reg.join(';') + '}');
    if (texto) r.push('html body ' + base + ' #txt{color:' + rgba(texto, 1) + ' !important;caret-color:' + rgba(texto, 1) + '}');
    if (ph) r.push('html body ' + base + ' #txt::placeholder{color:' + rgba(ph, 1) + ' !important;opacity:1}');
    var st = $('#pers-caixa');
    if (!r.length) { if (st) st.remove(); return; }
    if (!st) { st = document.createElement('style'); st.id = 'pers-caixa'; document.head.appendChild(st); }
    st.textContent = r.join('\n');
  }
  function usarBlob(blob) {
    if (urlAtual) URL.revokeObjectURL(urlAtual);
    urlAtual = blob ? URL.createObjectURL(blob) : '';
    pintar();
  }

  // Só mostra a imagem enquanto a aba Início está aberta.
  function marcarHome() {
    var pag = $('#pag-chat');
    raiz.classList.toggle('na-home', !!(pag && pag.classList.contains('ativa')));
  }

  // ---------------- escolher / remover ----------------
  function reduzir(arquivo) {
    return new Promise(function (ok, erro) {
      var u = URL.createObjectURL(arquivo), im = new Image();
      im.onload = function () {
        var max = 1600, k = Math.min(1, max / Math.max(im.naturalWidth, im.naturalHeight));
        var c = document.createElement('canvas');
        c.width = Math.max(1, Math.round(im.naturalWidth * k)); c.height = Math.max(1, Math.round(im.naturalHeight * k));
        c.getContext('2d').drawImage(im, 0, 0, c.width, c.height);
        var pal = extrairPaleta(im);
        URL.revokeObjectURL(u);
        c.toBlob(function (b) { b ? ok({ blob: b, paleta: pal }) : erro(new Error('não consegui reduzir a imagem')); }, 'image/jpeg', .84);
      };
      im.onerror = function () { URL.revokeObjectURL(u); erro(new Error('arquivo não é uma imagem válida')); };
      im.src = u;
    });
  }
  function aviso(t) {
    var m = $('#fundo-aviso'); if (m) m.textContent = t || '';
    if (t && window.LunderCode && typeof window.LunderCode.toast === 'function') window.LunderCode.toast(t);
  }
  function escolher(arquivo) {
    if (!arquivo) return;
    if (!/^image\//.test(arquivo.type)) { aviso('Escolha um arquivo de imagem (jpg, png, webp).'); return; }
    aviso('Lendo a imagem…');
    reduzir(arquivo).then(function (r) {
      cfg.ativo = true; cfg.paleta = r.paleta; salvarCfg();
      usarBlob(r.blob); aplicarPaleta(cfg.paleta); atualizarPop();
      return dbGuardar(r.blob).then(function () { aviso('Fundo aplicado.'); }, function () { aviso('Fundo aplicado, mas este navegador não deixou salvar: ele some ao recarregar.'); });
    }).catch(function (e) { aviso(String(e && e.message || e)); });
  }
  function remover() {
    cfg.ativo = false; cfg.paleta = null; salvarCfg();
    usarBlob(null); aplicarPaleta(null); atualizarPop();
    dbGuardar(null).catch(function () { /* nada guardado */ });
    aviso('Fundo removido.');
  }

  // ---------------- popover ----------------
  function campoCor(id, rotulo) {
    return '<div class="fp-cor"><span>' + rotulo + '</span><input type="color" id="fp-' + id + '-c" aria-label="' + rotulo + '">' +
      '<input type="text" id="fp-' + id + '" placeholder="padrão · #RRGGBB ou rgb(r,g,b)" spellcheck="false" autocomplete="off" aria-label="' + rotulo + ' (HEX ou RGB)"></div>';
  }
  function campoSlider(id, rotulo, min, max) {
    return '<label class="fp-slider"><span>' + rotulo + '</span><input type="range" id="fp-' + id + '" min="' + min + '" max="' + max + '" step="1"><output id="fp-' + id + '-v"></output></label>';
  }
  function hex(v) { return '#' + v.map(function (n) { return ('0' + n.toString(16)).slice(-2); }).join(''); }
  // liga um campo de cor (texto HEX/RGB + seletor) a cfg[grupo][chave]; texto inválido fica marcado e não é aplicado
  function ligarCor(id, grupo, chave, aplicar) {
    var t = $('#fp-' + id), c = $('#fp-' + id + '-c');
    function definir(valor) { cfg[grupo][chave] = valor; salvarCfg(); aplicar(); }
    t.addEventListener('input', function () {
      var v = t.value.trim();
      if (!v) { t.classList.remove('invalido'); definir(''); return; }
      var rgb = lerCor(v);
      t.classList.toggle('invalido', !rgb);
      if (rgb) { c.value = hex(rgb); definir(v); }
    });
    c.addEventListener('input', function () { t.value = c.value; t.classList.remove('invalido'); definir(c.value); });
  }
  function ligarSlider(id, grupo, chave, aplicar) {
    var el = $('#fp-' + id);
    el.addEventListener('input', function () { cfg[grupo][chave] = Number(el.value); $('#fp-' + id + '-v').textContent = el.value + '%'; aplicar(); });
    el.addEventListener('change', salvarCfg);
  }
  function montarPop() {
    pop = document.createElement('div');
    pop.id = 'fundo-pop'; pop.className = 'fundo-pop'; pop.hidden = true;
    pop.setAttribute('role', 'dialog'); pop.setAttribute('aria-label', 'Imagem de fundo');
    pop.innerHTML =
      '<p class="fp-rot">TELA INICIAL</p><h3>Imagem de fundo</h3>' +
      '<p class="fp-nota">A imagem aparece só no Início. As cores do app inteiro acompanham a imagem.</p>' +
      '<div class="fp-previa" id="fp-previa"><span>sem imagem</span></div>' +
      '<div class="fp-linha"><button type="button" class="hud forte" id="fp-escolher">Escolher imagem</button>' +
      '<button type="button" class="hud sec" id="fp-remover">Remover</button></div>' +
      '<label class="fp-op"><input type="checkbox" id="fp-cores"> Cores automáticas pela imagem</label>' +
      '<label class="fp-slider"><span>Escurecer fundo</span><input type="range" id="fp-escuro" min="20" max="90" step="1"><output id="fp-escuro-v"></output></label>' +
      '<h3 class="fp-sub">ORB</h3>' + campoCor('orb-cor', 'Cor dos pixels') +
      campoSlider('orb-brilho', 'Brilho', 20, 200) + campoSlider('orb-intensidade', 'Intensidade da luz', 0, 250) +
      '<div class="fp-linha"><button type="button" class="hud sec" id="fp-orb-reset">Restaurar ORB</button></div>' +
      '<h3 class="fp-sub">Caixa de texto</h3>' + campoCor('cx-fundo', 'Cor de fundo') + campoSlider('cx-transparencia', 'Transparência', 0, 90) +
      campoCor('cx-borda', 'Cor da borda') + campoSlider('cx-brilho', 'Brilho / destaque', 0, 100) +
      campoCor('cx-texto', 'Cor do texto digitado') + campoCor('cx-placeholder', 'Cor do texto de exemplo (placeholder)') +
      '<div class="fp-linha"><button type="button" class="hud sec" id="fp-cx-reset">Restaurar caixa</button></div>' +
      '<p class="fp-aviso" id="fundo-aviso" role="status"></p>';
    document.body.appendChild(pop);
    input = document.createElement('input');
    input.type = 'file'; input.accept = 'image/*'; input.hidden = true;
    document.body.appendChild(input);
    input.addEventListener('change', function () { var f = input.files && input.files[0]; input.value = ''; escolher(f); });
    $('#fp-escolher').addEventListener('click', function () { input.click(); });
    $('#fp-remover').addEventListener('click', remover);
    $('#fp-cores').addEventListener('change', function (e) { cfg.cores = e.target.checked; salvarCfg(); aplicarPaleta(cfg.paleta); });
    $('#fp-escuro').addEventListener('input', function (e) { cfg.escurecer = e.target.value / 100; $('#fp-escuro-v').textContent = e.target.value + '%'; if (camada) camada.style.setProperty('--fundo-escuro', String(cfg.escurecer)); });
    $('#fp-escuro').addEventListener('change', salvarCfg);
    document.addEventListener('pointerdown', function (e) {
      if (pop.hidden) return;
      if (pop.contains(e.target) || (e.target.closest && e.target.closest('#btn-fundo'))) return;
      fecharPop();
    });
    document.addEventListener('keydown', function (e) { if (e.key === 'Escape' && !pop.hidden) { fecharPop(); var b = $('#btn-fundo'); if (b) b.focus(); } });
    ligarCor('orb-cor', 'orb', 'cor', aplicarOrb); ligarSlider('orb-brilho', 'orb', 'brilho', aplicarOrb); ligarSlider('orb-intensidade', 'orb', 'intensidade', aplicarOrb);
    ligarCor('cx-fundo', 'caixa', 'fundo', aplicarCaixa); ligarSlider('cx-transparencia', 'caixa', 'transparencia', aplicarCaixa);
    ligarCor('cx-borda', 'caixa', 'borda', aplicarCaixa); ligarSlider('cx-brilho', 'caixa', 'brilho', aplicarCaixa);
    ligarCor('cx-texto', 'caixa', 'texto', aplicarCaixa); ligarCor('cx-placeholder', 'caixa', 'placeholder', aplicarCaixa);
    $('#fp-orb-reset').addEventListener('click', function () { cfg.orb = Object.assign({}, ORB_PADRAO); salvarCfg(); aplicarOrb(); atualizarPop(); aviso('ORB restaurado.'); });
    $('#fp-cx-reset').addEventListener('click', function () { cfg.caixa = Object.assign({}, CAIXA_PADRAO); salvarCfg(); aplicarCaixa(); atualizarPop(); aviso('Caixa de texto restaurada.'); });
    atualizarPop();
  }
  function atualizarCampos() {
    [['orb-cor', cfg.orb.cor], ['cx-fundo', cfg.caixa.fundo], ['cx-borda', cfg.caixa.borda], ['cx-texto', cfg.caixa.texto], ['cx-placeholder', cfg.caixa.placeholder]].forEach(function (x) {
      var t = $('#fp-' + x[0]), c = $('#fp-' + x[0] + '-c'), rgb = lerCor(x[1]);
      t.value = x[1] || ''; t.classList.remove('invalido'); c.value = rgb ? hex(rgb) : '#808080';
    });
    [['orb-brilho', cfg.orb.brilho], ['orb-intensidade', cfg.orb.intensidade], ['cx-transparencia', cfg.caixa.transparencia], ['cx-brilho', cfg.caixa.brilho]].forEach(function (x) {
      $('#fp-' + x[0]).value = x[1]; $('#fp-' + x[0] + '-v').textContent = x[1] + '%';
    });
  }
  function atualizarPop() {
    if (pop) atualizarCampos();
    if (!pop) return;
    var prev = $('#fp-previa');
    prev.style.backgroundImage = urlAtual ? 'url("' + urlAtual + '")' : 'none';
    prev.classList.toggle('tem', !!urlAtual);
    $('#fp-remover').disabled = !urlAtual;
    $('#fp-cores').checked = !!cfg.cores;
    $('#fp-escuro').value = Math.round(cfg.escurecer * 100);
    $('#fp-escuro-v').textContent = Math.round(cfg.escurecer * 100) + '%';
  }
  function abrirPop() { if (!pop) montarPop(); pop.hidden = false; $('#btn-fundo').setAttribute('aria-expanded', 'true'); atualizarPop(); }
  function fecharPop() { if (!pop) return; pop.hidden = true; var b = $('#btn-fundo'); if (b) b.setAttribute('aria-expanded', 'false'); }

  // ---------------- barra de abas do celular: a aba ativa sempre à vista ----------------
  function centralizarAba() {
    var b = $('#barra-abas button.ativa');
    if (!b || !b.scrollIntoView) return;
    try { b.scrollIntoView({ inline: 'center', block: 'nearest', behavior: 'smooth' }); } catch (e) { b.scrollIntoView(); }
  }

  // ---------------- início ----------------
  function iniciar() {
    lerCfg();
    aplicarOrb(); aplicarCaixa();           // personalização salva vale desde a primeira pintura
    garantirCamada();
    var btn = $('#btn-fundo');
    if (btn) btn.addEventListener('click', function () { if (!pop || pop.hidden) abrirPop(); else fecharPop(); });

    var pag = $('#pag-chat');
    if (pag && window.MutationObserver) new MutationObserver(marcarHome).observe(pag, { attributes: true, attributeFilter: ['class'] });
    marcarHome();

    var main = $('#conteudo-principal');
    if (main && window.MutationObserver) new MutationObserver(function () { setTimeout(centralizarAba, 60); }).observe(main, { attributes: true, attributeFilter: ['class'], subtree: true });

    // pausa animações CSS quando a janela some (economiza bateria)
    document.addEventListener('visibilitychange', function () { raiz.classList.toggle('oculto', document.hidden); });

    if (cfg.ativo) {
      aplicarPaleta(cfg.paleta);            // cores já na primeira pintura (sem piscar)
      dbPegar().then(function (blob) {
        if (blob) { usarBlob(blob); atualizarPop(); }
        else { cfg.ativo = false; aplicarPaleta(null); salvarCfg(); }
      }).catch(function () { cfg.ativo = false; aplicarPaleta(null); });
    }
  }

  window.LunderFundo = { escolher: escolher, remover: remover, extrairPaleta: extrairPaleta, aplicarOrb: aplicarOrb, aplicarCaixa: aplicarCaixa, cfg: function () { return cfg; } };
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', iniciar); else iniciar();
})();
