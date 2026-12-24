// LunderCode One — Núcleo: esfera de pontos ligados por linhas, brilho central e anel de marcas.
// Desenhado em canvas 2D (sem WebGL, sem arquivos externos) nas cores da paleta do projeto.
// Reage aos estados do assistente (em espera, ouvindo, processando, falando) e ao nível da voz.
// A geometria é pura e testável no Node (tests/teste_nucleo.js).
(function (raiz, fabrica) {
  'use strict';
  const api = fabrica();
  if (typeof module === 'object' && module.exports) module.exports = api;
  else { raiz.LunderCodeNucleo = api; if (raiz.document) api.iniciarAuto(raiz); }
})(typeof window !== 'undefined' ? window : globalThis, function () {
  'use strict';

  // ---------- geometria (pura) ----------
  function sorteador(semente) {            // mulberry32: mesma semente, mesma esfera
    let a = semente | 0;
    return function () {
      a = (a + 0x6D2B79F5) | 0;
      let t = Math.imul(a ^ (a >>> 15), 1 | a);
      t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
  }

  // Pontos espalhados numa casca irregular (mais densa perto da borda), em esfera de raio <= 1.
  function gerarPontos(n, semente) {
    const rnd = sorteador(semente || 7), pts = [], ouro = Math.PI * (3 - Math.sqrt(5));
    for (let i = 0; i < n; i++) {
      const y = 1 - ((i + 0.5) / n) * 2, r0 = Math.sqrt(Math.max(0, 1 - y * y)), th = ouro * i;
      const raio = 0.8 + 0.2 * Math.pow(rnd(), 0.45);
      pts.push({ x: Math.cos(th) * r0 * raio, y: y * raio, z: Math.sin(th) * r0 * raio, t: rnd() });
    }
    return pts;
  }

  // Liga cada ponto aos k vizinhos mais próximos (até a distância máxima), sem repetir arestas.
  function ligar(pts, k, distMax) {
    const vistos = new Set(), arestas = [], lim = distMax * distMax;
    for (let i = 0; i < pts.length; i++) {
      const d = [];
      for (let j = 0; j < pts.length; j++) {
        if (i === j) continue;
        const dx = pts[i].x - pts[j].x, dy = pts[i].y - pts[j].y, dz = pts[i].z - pts[j].z;
        d.push([dx * dx + dy * dy + dz * dz, j]);
      }
      d.sort((p, q) => p[0] - q[0]);
      for (let q = 0; q < k && q < d.length; q++) {
        if (d[q][0] > lim) break;
        const a = Math.min(i, d[q][1]), b = Math.max(i, d[q][1]), chave = a * 100000 + b;
        if (!vistos.has(chave)) { vistos.add(chave); arestas.push([a, b]); }
      }
    }
    return arestas;
  }

  // Parâmetros de cada estado (a animação suaviza a troca entre eles).
  const ESTADOS = {
    PARADO:   { rot: 0.10, brilho: 0.92, anel: 0.30, pulso: 0.8 },
    OUVINDO:  { rot: 0.20, brilho: 1.00, anel: 0.85, pulso: 1.4 },
    PENSANDO: { rot: 0.90, brilho: 1.10, anel: 0.55, pulso: 2.6 },
    FALANDO:  { rot: 0.24, brilho: 1.05, anel: 1.00, pulso: 1.9 }
  };
  const ROTULOS = { PARADO: 'em espera', OUVINDO: 'ouvindo', PENSANDO: 'processando', FALANDO: 'falando' };

  // ---------- desenho ----------
  const COR = { luar: [224, 225, 221], nevoa: [119, 141, 169], aco: [65, 90, 119], claro: [190, 203, 218] };
  const COR_PADRAO = { luar: COR.luar.slice(), nevoa: COR.nevoa.slice(), aco: COR.aco.slice(), claro: COR.claro.slice() };
  // Personalização (cor dos pixels, brilho e luz do efeito). Só muda cor e intensidade: geometria e animação são as mesmas.
  const PERS = { cor: null, base: null, brilho: 1, intensidade: 1 };

  // Aceita #RGB, #RRGGBB, rgb(r, g, b) ou «r, g, b». Devolve [r, g, b] ou null se não for uma cor válida.
  function lerCor(texto) {
    const t = String(texto == null ? '' : texto).trim().toLowerCase();
    let m = /^#?([0-9a-f]{3}|[0-9a-f]{6})$/.exec(t);
    if (m) {
      const h = m[1].length === 3 ? m[1].replace(/./g, (c) => c + c) : m[1];
      return [parseInt(h.slice(0, 2), 16), parseInt(h.slice(2, 4), 16), parseInt(h.slice(4, 6), 16)];
    }
    m = /^(?:rgb\(\s*)?(\d{1,3})\s*[,\s]\s*(\d{1,3})\s*[,\s]\s*(\d{1,3})\s*\)?$/.exec(t);
    if (m && [m[1], m[2], m[3]].every((n) => Number(n) <= 255)) return [Number(m[1]), Number(m[2]), Number(m[3])];
    return null;
  }
  const misturar = (c, alvo, k) => c.map((v, i) => Math.round(v + (alvo[i] - v) * k));
  // Paleta do núcleo a partir de uma cor-base: mesma estrutura de tons da original (escuro, base, claro, luar).
  function paletaDe(rgb) {
    return { aco: misturar(rgb, [0, 0, 0], 0.45), nevoa: rgb.slice(), claro: misturar(rgb, [255, 255, 255], 0.45), luar: misturar(rgb, [255, 255, 255], 0.78) };
  }
  function personalizar(o) {
    o = o || {};
    const cor = o.cor == null || o.cor === '' ? null : (Array.isArray(o.cor) ? o.cor : lerCor(o.cor));
    PERS.cor = cor && cor.length === 3 ? cor.map((n) => Math.max(0, Math.min(255, Math.round(n)))) : null;
    const base = Array.isArray(o.base) && o.base.length === 3 ? o.base.map((n) => Math.max(0, Math.min(255, Math.round(n)))) : null;   // cor do fundo; vale se não houver cor própria
    PERS.base = base;
    const lim = (v, a, b) => Math.max(a, Math.min(b, Number.isFinite(Number(v)) ? Number(v) : 1));
    PERS.brilho = lim(o.brilho, 0.2, 2);
    PERS.intensidade = lim(o.intensidade, 0, 2.5);
    Object.assign(COR, PERS.cor || PERS.base ? paletaDe(PERS.cor || PERS.base) : COR_PADRAO);
    return personalizacao();
  }
  const personalizacao = () => ({ cor: PERS.cor ? PERS.cor.slice() : null, base: PERS.base ? PERS.base.slice() : null, brilho: PERS.brilho, intensidade: PERS.intensidade });
  const rgba = (c, a) => 'rgba(' + c[0] + ',' + c[1] + ',' + c[2] + ',' + Math.max(0, Math.min(1, a)).toFixed(3) + ')';

  function criar(container, opcoes) {
    opcoes = opcoes || {};
    const canvas = document.createElement('canvas');
    canvas.setAttribute('aria-hidden', 'true');
    container.appendChild(canvas);
    const ctx = canvas.getContext('2d');
    const reduzido = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    const pts = gerarPontos(opcoes.pontos || 520, 11);
    const arestas = ligar(pts, 4, 0.30);
    const miolo = gerarPontos(70, 5).map((p) => ({ x: p.x * 0.55, y: p.y * 0.55, z: p.z * 0.55, t: p.t }));
    const rnd = sorteador(99), poeira = [];
    for (let i = 0; i < 64; i++) poeira.push({ a: rnd() * 6.2832, r: 1.05 + rnd() * 1.0, v: (rnd() - 0.5) * 0.12, t: rnd() * 6.2832, s: 0.6 + rnd() * 1.2 });

    let L = 0, dpr = 1, rodando = false, quadro = 0, ultimo = 0, t0 = 0;
    let estado = 'PARADO', alvo = ESTADOS.PARADO;
    const cur = Object.assign({}, ESTADOS.PARADO);
    let nivelAlvo = 0, nivel = 0, nivelEm = 0, yaw = 0, anelRot = 0, varre = 0;

    function medir() {
      const r = container.getBoundingClientRect();
      const eco = document.documentElement.classList.contains('eco');
      dpr = Math.min(window.devicePixelRatio || 1, eco ? 1 : 2);
      L = Math.max(60, Math.round(Math.min(r.width, r.height)));
      canvas.width = Math.round(L * dpr); canvas.height = Math.round(L * dpr);
      canvas.style.width = L + 'px'; canvas.style.height = L + 'px';
    }

    function desenhar(agora) {
      const t = (agora - t0) / 1000, dt = Math.min(0.05, (agora - ultimo) / 1000 || 0.016);
      ultimo = agora;
      const k = Math.min(1, dt * 3);
      for (const c in alvo) cur[c] += (alvo[c] - cur[c]) * k;
      if (agora - nivelEm > 350) nivelAlvo = 0;
      nivel += (nivelAlvo - nivel) * Math.min(1, dt * 12);
      const vel = reduzido ? 0.3 : 1;
      yaw += cur.rot * dt * vel; anelRot += (0.05 + 0.25 * nivel) * dt * vel; varre += (estado === 'PENSANDO' ? 2.4 : 0.6) * dt * vel;

      const W = L * dpr, cx = W / 2, cy = W / 2, R = W * 0.285, F = 3.2;
      ctx.setTransform(1, 0, 0, 1, 0, 0);
      ctx.clearRect(0, 0, W, W);
      ctx.globalCompositeOperation = 'lighter';
      ctx.lineCap = 'round';

      const cyw = Math.cos(yaw), syw = Math.sin(yaw), pit = 0.35 + 0.06 * Math.sin(t * 0.4), cp = Math.cos(pit), sp = Math.sin(pit);
      const proj = (p, out) => {
        const x1 = p.x * cyw + p.z * syw, z1 = -p.x * syw + p.z * cyw;
        const y2 = p.y * cp - z1 * sp, z2 = p.y * sp + z1 * cp, s = F / (F - z2);
        out.x = cx + x1 * R * s; out.y = cy + y2 * R * s; out.d = Math.max(0, Math.min(1, (z2 + 1) / 2)); out.s = s;
      };
      const P = pts.map(() => ({ x: 0, y: 0, d: 0, s: 1 }));
      for (let i = 0; i < pts.length; i++) proj(pts[i], P[i]);
      const M = miolo.map(() => ({ x: 0, y: 0, d: 0, s: 1 }));
      for (let i = 0; i < miolo.length; i++) proj(miolo[i], M[i]);

      const br = cur.brilho * PERS.brilho, bi = br * PERS.intensidade;   // bi: luz do halo e do centro
      // --- poeira e halo de fundo ---
      const halo = ctx.createRadialGradient(cx, cy, R * 0.2, cx, cy, R * 1.9);
      halo.addColorStop(0, rgba(COR.aco, 0.20 * bi)); halo.addColorStop(1, rgba(COR.aco, 0));
      ctx.fillStyle = halo; ctx.fillRect(0, 0, W, W);
      for (const d of poeira) {
        d.a += d.v * dt * vel;
        const tw = 0.35 + 0.65 * (0.5 + 0.5 * Math.sin(t * 0.9 + d.t));
        ctx.fillStyle = rgba(COR.nevoa, 0.5 * tw * br);
        const sz = d.s * dpr; ctx.fillRect(cx + Math.cos(d.a) * d.r * R * 1.05 - sz / 2, cy + Math.sin(d.a) * d.r * R * 1.05 - sz / 2, sz, sz);
      }

      // --- anel de marcas (equalizador) ---
      const Rr = R * 1.22, N = 150, mod = cur.anel;
      const grupos = [[], [], []];
      for (let i = 0; i < N; i++) {
        const a = (i / N) * 6.2832 + anelRot;
        const n1 = 0.5 + 0.5 * Math.sin(a * 5 + t * 1.3) * Math.sin(a * 2 - t * 0.9);
        const n2 = 0.5 + 0.5 * Math.sin(a * 11 + t * 3.1 + i);
        const maior = i % 5 === 0;
        let len = R * (0.045 + 0.07 * n1) + mod * nivel * R * 0.42 * n2;
        if (maior) len *= 1.6;
        len = Math.min(len, R * 0.55);
        const g = maior ? 2 : n1 > 0.55 ? 1 : 0;
        grupos[g].push(a, len);
      }
      const larg = [0.7, 1, 1.5], alfa = [0.22, 0.45, 0.8];
      for (let g = 0; g < 3; g++) {
        ctx.beginPath();
        for (let i = 0; i < grupos[g].length; i += 2) {
          const a = grupos[g][i], len = grupos[g][i + 1], c = Math.cos(a), s = Math.sin(a);
          ctx.moveTo(cx + c * Rr, cy + s * Rr); ctx.lineTo(cx + c * (Rr + len), cy + s * (Rr + len));
        }
        ctx.lineWidth = larg[g] * dpr; ctx.strokeStyle = rgba(g === 2 ? COR.claro : COR.nevoa, alfa[g] * (0.5 + 0.5 * mod) * br); ctx.stroke();
      }
      ctx.lineWidth = dpr; ctx.strokeStyle = rgba(COR.nevoa, 0.26 * br);
      ctx.beginPath(); ctx.arc(cx, cy, Rr - R * 0.05, 0, 6.2832); ctx.stroke();
      // arcos de HUD girando em sentidos opostos
      ctx.lineWidth = 1.4 * dpr;
      for (let q = 0; q < 3; q++) {
        const r = Rr + R * (0.30 + q * 0.07), ini = (q % 2 ? -1 : 1) * t * (0.18 + q * 0.07) * vel + q * 2.1;
        ctx.strokeStyle = rgba(q === 1 ? COR.luar : COR.nevoa, (q === 1 ? 0.28 : 0.35) * br);
        ctx.beginPath(); ctx.arc(cx, cy, r, ini, ini + 0.9 + q * 0.35); ctx.stroke();
      }
      // varredura (só no processamento): rastro que desvanece
      if (estado === 'PENSANDO') {
        ctx.lineWidth = 2.2 * dpr;
        for (let q = 0; q < 18; q++) {
          ctx.strokeStyle = rgba(COR.claro, (1 - q / 18) * 0.55);
          ctx.beginPath(); ctx.arc(cx, cy, Rr + R * 0.17, varre - q * 0.05, varre - (q - 1) * 0.05); ctx.stroke();
        }
      }

      // --- núcleo: metade de trás, brilho, metade da frente ---
      const baldes = 5, bA = [], bP = [];
      for (let i = 0; i < baldes; i++) { bA.push([]); bP.push([]); }
      for (const e of arestas) {
        const a = P[e[0]], b = P[e[1]], d = (a.d + b.d) / 2;
        bA[Math.min(baldes - 1, Math.floor(d * baldes))].push(a.x, a.y, b.x, b.y);
      }
      for (let i = 0; i < pts.length; i++) bP[Math.min(baldes - 1, Math.floor(P[i].d * baldes))].push(i);

      const linhas = (b) => {
        const d = (b + 0.5) / baldes, v = bA[b];
        if (!v.length) return;
        ctx.beginPath();
        for (let i = 0; i < v.length; i += 4) { ctx.moveTo(v[i], v[i + 1]); ctx.lineTo(v[i + 2], v[i + 3]); }
        ctx.lineWidth = (0.5 + 0.7 * d) * dpr; ctx.strokeStyle = rgba(COR.nevoa, (0.07 + 0.46 * d) * br); ctx.stroke();
      };
      const pontos = (b) => {
        const d = (b + 0.5) / baldes;
        for (const i of bP[b]) {
          const p = P[i], bril = pts[i].t > 0.93, sz = (0.7 + 1.5 * d + (bril ? 0.9 : 0)) * dpr;
          ctx.fillStyle = rgba(bril ? COR.luar : COR.claro, (0.18 + 0.7 * d) * br * (bril ? 1 : 0.85));
          ctx.beginPath(); ctx.arc(p.x, p.y, sz / 1.6, 0, 6.2832); ctx.fill();
          if (bril) { ctx.fillStyle = rgba(COR.nevoa, 0.16 * d * bi); ctx.beginPath(); ctx.arc(p.x, p.y, sz * 2.4, 0, 6.2832); ctx.fill(); }
        }
      };
      for (let b = 0; b < 2; b++) { linhas(b); pontos(b); }
      for (let i = 0; i < M.length; i++) { ctx.fillStyle = rgba(COR.nevoa, 0.10 + 0.22 * M[i].d); ctx.fillRect(M[i].x, M[i].y, dpr * 1.2, dpr * 1.2); }

      const pulso = 0.5 + 0.5 * Math.sin(t * cur.pulso * 2);
      const Rg = R * (0.74 + 0.10 * pulso + 0.40 * nivel);
      const g = ctx.createRadialGradient(cx, cy, 0, cx, cy, Rg);
      g.addColorStop(0, rgba([244, 245, 242], 0.98 * bi)); g.addColorStop(0.16, rgba(COR.claro, 0.80 * bi));
      g.addColorStop(0.45, rgba(COR.nevoa, 0.42 * bi)); g.addColorStop(1, rgba(COR.aco, 0));
      ctx.fillStyle = g; ctx.beginPath(); ctx.arc(cx, cy, Rg, 0, 6.2832); ctx.fill();

      for (let b = 2; b < baldes; b++) { linhas(b); pontos(b); }
      ctx.globalCompositeOperation = 'source-over';
    }

    function visivel() {
      if (document.hidden) return false;
      const pag = document.getElementById('pag-chat');
      return container.offsetParent !== null && (!pag || pag.classList.contains('ativa'));
    }
    function ciclo(agora) {
      if (!rodando) return;
      if (!visivel()) { rodando = false; setTimeout(iniciar, 400); return; }
      const eco = document.documentElement.classList.contains('eco');
      quadro = (quadro + 1) | 0;
      if (!eco || quadro % 2 === 0) desenhar(agora);
      requestAnimationFrame(ciclo);
    }
    function iniciar() {
      if (rodando) return;
      if (!visivel()) { setTimeout(iniciar, 500); return; }
      rodando = true; medir(); t0 = t0 || performance.now(); ultimo = performance.now();
      requestAnimationFrame(ciclo);
    }
    const ro = window.ResizeObserver ? new ResizeObserver(() => { if (rodando) medir(); }) : null;
    if (ro) ro.observe(container);

    return {
      iniciar,
      definirEstado(e) { estado = ESTADOS[e] ? e : 'PARADO'; alvo = ESTADOS[estado]; container.setAttribute('aria-label', 'Núcleo da LunderCode: ' + ROTULOS[estado]); },
      definirNivel(v) { nivelAlvo = Math.max(0, Math.min(1, Number(v) || 0)); nivelEm = performance.now(); },
      desenharAgora() { medir(); t0 = t0 || performance.now(); desenhar(performance.now() + 1); }
    };
  }

  // ---------- ligação com a página ----------
  function iniciarAuto(janela) {
    const doc = janela.document;
    function montar() {
      const area = doc.querySelector('#pag-chat .orbe-area');
      if (!area || area.querySelector('.nucleo')) return;
      const caixa = doc.createElement('div');
      caixa.className = 'nucleo'; caixa.setAttribute('role', 'button'); caixa.tabIndex = 0;
      caixa.setAttribute('aria-label', 'Núcleo da LunderCode: em espera. Toque para ligar ou desligar o microfone.');
      caixa.title = 'Toque para falar';
      area.appendChild(caixa);
      const n = criar(caixa);
      const hud = doc.getElementById('hud');
      n.definirEstado(hud ? hud.getAttribute('data-estado') : 'PARADO');
      const E = janela.LunderCode;
      if (E && E.on) { E.on('estado', (e) => n.definirEstado(e)); E.on('nivel', (v) => n.definirNivel(v)); }
      const mic = () => { const b = doc.getElementById('btn-mic'); if (b) b.click(); };
      caixa.addEventListener('click', mic);
      caixa.addEventListener('keydown', (e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); mic(); } });
      janela.LunderCodeNucleoAtivo = n;
      n.iniciar();
    }
    if (doc.readyState === 'loading') doc.addEventListener('DOMContentLoaded', montar); else montar();
  }

  return { gerarPontos, ligar, sorteador, ESTADOS, ROTULOS, criar, iniciarAuto, lerCor, paletaDe, personalizar, personalizacao };
});
