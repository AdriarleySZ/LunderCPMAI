// LunderCode — buraco negro animado que fica atrás do anel da LunderCode (código próprio, inspirado em imagens de buracos negros).
// Disco de acreção com milhares de fios de luz, arco "lenteado" por cima, anel de fótons, pedras escuras e poeira.
// VERSÃO PARADA: o desenho é feito uma vez (e de novo só ao redimensionar a janela ou trocar a cor do tema), sem loop de
// animação — não gasta CPU/GPU enquanto a LunderCode está aberta.
(function () {
  'use strict';
  const cv = document.getElementById('buraco'); if (!cv) return;
  const g = cv.getContext('2d');
  const reduz = matchMedia('(prefers-reduced-motion: reduce)').matches;
  let W = 0, H = 0, D = 1, Rh = 100, cx = 0, cy = 0;
  let B = null, F = null;            // camadas com rastro: atrás e na frente do buraco
  const ROT = -0.43, PI2 = Math.PI * 2, RMAX = 2.15;
  let tilt = 0.3, tiltAlvo = 0.3;
  let nivelExt = 0, nivelMs = -1e9;      // volume real da voz (0..1)
  let leve = false, par = 0;           // modo leve: metade das partículas, sem DPR alto e metade dos quadros
  let cor = { azul: [30, 84, 255], gelo: [190, 218, 255] };

  const ESTADOS = { PARADO: [1, 1], OUVINDO: [1.5, 1.1], PENSANDO: [3.2, 1.25], FALANDO: [2, 1.2] };
  let vel = 1, velAlvo = 1, brilho = 1, brilhoAlvo = 1, pulso = 0, falando = false;

  function camada() { const c = document.createElement('canvas'); return { c, g: c.getContext('2d') }; }
  function medir() {
    D = leve ? 1 : Math.min(1.5, window.devicePixelRatio || 1);
    W = cv.clientWidth; H = cv.clientHeight; if (!W || !H) return;
    cv.width = Math.round(W * D); cv.height = Math.round(H * D);
    B = B || camada(); F = F || camada();
    [B, F].forEach((l) => { l.c.width = cv.width; l.c.height = cv.height; l.g.setTransform(D, 0, 0, D, 0, 0); });
    g.setTransform(D, 0, 0, D, 0, 0);
    cx = W / 2; cy = H / 2; Rh = Math.min(W, H) * 0.272;
    criar();
    pintar();
  }
  let agendado = 0;
  function repintar() { clearTimeout(agendado); agendado = setTimeout(pintar, 120); }

  // ---------- partículas do disco ----------
  let P = [], ARCO = [], PEDRAS = [], POEIRA = [];
  function criar() {
    const n = Math.round(Math.max(1200, Math.min(3400, Math.round(W * H / 130))) * (leve ? 0.45 : 1));
    P = []; for (let i = 0; i < n; i++) {
      const u = Math.random(), r = 1.04 + Math.pow(u, 1.7) * RMAX;      // mais fios perto do buraco
      P.push({ r, th: Math.random() * PI2, w: 0.95 * Math.pow(r, -1.5) * (0.85 + Math.random() * 0.3), a: 0.35 + Math.random() * 0.65, m: Math.random(), lw: 0.5 + Math.random() * 1.1, dy: (Math.random() - 0.5) * 0.05 });
    }
    ARCO = []; for (let i = 0; i < 1100; i++) {
      const r = 1.02 + Math.pow(Math.random(), 1.3) * 0.8;
      ARCO.push({ r, ph: Math.PI + Math.random() * Math.PI, w: 0.55 * Math.pow(r, -1.5) * (0.85 + Math.random() * 0.3), a: 0.4 + Math.random() * 0.6, m: Math.random(), lw: 0.6 + Math.random() * 1.5 });
    }
    PEDRAS = []; for (let i = 0; i < 34; i++) {
      PEDRAS.push({ r: 1.25 + Math.random() * 1.3, th: Math.random() * PI2, s: 1.6 + Math.random() * 5, rot: Math.random() * 6, v: (Math.random() - .5) * 2, lados: 5 + Math.floor(Math.random() * 3), f: 0.75 + Math.random() * .5 });
      PEDRAS[i].w = 0.8 * Math.pow(PEDRAS[i].r, -1.5);
    }
    POEIRA = []; for (let i = 0; i < 70; i++) {
      POEIRA.push({ x: Math.random(), y: 0.35 + Math.random() * 0.65, r: 0.6 + Math.random() * 2.4, f: Math.random() * 6.3, v: 0.4 + Math.random() * 1.6 });
    }
  }

  const mix = (m, a) => {   // 0 = azul elétrico, .65 = azul-gelo, 1 = branco quente
    const A = cor.azul, C = cor.gelo, k = m < 0.65 ? [A, C, m / 0.65] : [C, [255, 255, 255], (m - 0.65) / 0.35];
    return 'rgba(' + Math.round(k[0][0] + (k[1][0] - k[0][0]) * k[2]) + ',' + Math.round(k[0][1] + (k[1][1] - k[0][1]) * k[2]) + ',' + Math.round(k[0][2] + (k[1][2] - k[0][2]) * k[2]) + ',' + a.toFixed(3) + ')';
  };
  const cr = Math.cos(ROT), sr = Math.sin(ROT);
  function pos(rx, ry) { return [cx + rx * cr - ry * sr, cy + rx * sr + ry * cr]; }

  let t = 0;
  // Pré-roda alguns quadros de uma vez (para os fios deixarem rastro) e congela a imagem.
  function pintar() {
    if (!W || !H || !B || !F || !cv.offsetParent) return;
    vel = velAlvo = 1; brilho = brilhoAlvo = 1; pulso = 0; falando = false; nivelMs = -1e9; t = 0; tilt = tiltAlvo = 0.3;
    for (const l of [B, F]) { l.g.globalCompositeOperation = 'source-over'; l.g.clearRect(0, 0, W, H); }
    const n = leve ? 55 : 85;
    for (let i = 0; i < n; i++) passo(1000, 1 / 60);
  }
  function passo(ms, dt) {
    const k = 1;
    vel += (velAlvo - vel) * 0.05; brilho += (brilhoAlvo - brilho) * 0.05; tilt += (tiltAlvo - tilt) * 0.04;
    t += dt * vel * k;
    if (falando) pulso += ((0.35 + 0.65 * Math.abs(Math.sin(ms / 130) * Math.sin(ms / 310))) - pulso) * 0.25; else pulso *= 0.9;
    const fresco = performance.now() - nivelMs < 500;
    const luz = brilho * (1 + pulso * 0.35 + (fresco ? nivelExt * 0.3 : 0));

    // rastros: apaga um pouco a cada quadro e acende por cima
    for (const l of [B, F]) { l.g.globalCompositeOperation = 'destination-out'; l.g.fillStyle = 'rgba(0,0,0,0.105)'; l.g.fillRect(0, 0, W, H); l.g.globalCompositeOperation = 'lighter'; l.g.lineCap = 'round'; }

    // disco de acreção
    for (const p of P) {
      const passo = p.w * dt * vel * k * 2.4, a0 = p.th; p.th += passo;
      p.r -= dt * vel * k * 0.018 * p.r; if (p.r < 1.03) { p.r = 1.04 + RMAX * (0.55 + Math.random() * 0.45); p.th = Math.random() * PI2; }
      const rr = p.r * Rh, x0 = rr * Math.cos(a0), y0 = rr * Math.sin(a0) * tilt, x1 = rr * Math.cos(p.th), y1 = rr * Math.sin(p.th) * tilt;
      const frente = Math.sin(p.th) > 0, L = frente ? F.g : B.g;
      const d = 0.5 + 0.5 * Math.cos(p.th - 2.35);              // lado que vem na nossa direção brilha mais
      const q = Math.min(1, (p.r - 1.04) / (RMAX + 0.4));
      const al = Math.pow(1 - q, 1.25) * p.a * (0.35 + 0.8 * d) * luz * (frente ? 1 : 0.8);
      if (al < 0.02) continue;
      const A = pos(x0, y0 + p.dy * rr), Bp = pos(x1, y1 + p.dy * rr);
      L.strokeStyle = mix(Math.min(1, (1 - q) * 0.95 + p.m * 0.18 + d * 0.12), Math.min(1, al));
      L.lineWidth = p.lw * (1.15 - q * 0.5);
      L.beginPath(); L.moveTo(A[0], A[1]); L.lineTo(Bp[0], Bp[1]); L.stroke();
    }
    // arco de luz "dobrado" pela gravidade, por cima do buraco
    for (const p of ARCO) {
      const a0 = p.ph; p.ph += p.w * dt * vel * k * 2.4; if (p.ph > PI2) p.ph = Math.PI + (p.ph - PI2);
      const rr = p.r * Rh, x0 = rr * Math.cos(a0), y0 = rr * Math.sin(a0), x1 = rr * Math.cos(p.ph), y1 = rr * Math.sin(p.ph);
      const borda = Math.sin(p.ph - Math.PI);                    // some nas pontas do arco
      const q = Math.min(1, (p.r - 1.02) / 0.8), al = Math.pow(1 - q, 0.9) * p.a * Math.pow(Math.abs(borda), 0.5) * luz * 1.25;
      if (al < 0.02) continue;
      const A = pos(x0, y0), Bp = pos(x1, y1);
      B.g.strokeStyle = mix(Math.min(1, 0.55 + (1 - q) * 0.45), Math.min(1, al)); B.g.lineWidth = p.lw;
      B.g.beginPath(); B.g.moveTo(A[0], A[1]); B.g.lineTo(Bp[0], Bp[1]); B.g.stroke();
    }

    // ---- montagem ----
    g.globalCompositeOperation = 'source-over'; g.clearRect(0, 0, W, H);
    const halo = g.createRadialGradient(cx, cy, Rh * 0.6, cx, cy, Rh * 3.1);
    halo.addColorStop(0, mix(0.35, 0.0)); halo.addColorStop(0.35, mix(0.2, 0.16 * luz)); halo.addColorStop(1, mix(0, 0));
    g.fillStyle = halo; g.fillRect(0, 0, W, H);
    g.drawImage(B.c, 0, 0, W, H);
    desenharPedras(false);
    // o vazio
    const v = g.createRadialGradient(cx, cy, 0, cx, cy, Rh * 1.03);
    v.addColorStop(0, 'rgba(0,1,8,1)'); v.addColorStop(0.9, 'rgba(0,1,8,1)'); v.addColorStop(1, 'rgba(0,1,8,0)');
    g.fillStyle = v; g.beginPath(); g.arc(cx, cy, Rh * 1.03, 0, PI2); g.fill();
    g.drawImage(F.c, 0, 0, W, H);
    desenharPedras(true);
    // anel de fótons
    g.globalCompositeOperation = 'lighter';
    let stroke = mix(0.9, 0.85 * luz);
    try { const c = g.createConicGradient(ROT + 2.35 + Math.PI, cx, cy); c.addColorStop(0, mix(1, Math.min(1, 1 * luz))); c.addColorStop(0.5, mix(0.5, 0.35 * luz)); c.addColorStop(1, mix(1, Math.min(1, 1 * luz))); stroke = c; } catch (e) { /* sem gradiente cônico */ }
    for (const [w, bl, aa] of [[2.2, 16, 1], [5, 30, 0.35]]) {
      g.save(); g.globalAlpha = aa; g.strokeStyle = stroke; g.lineWidth = w; g.shadowBlur = bl; g.shadowColor = 'rgba(110,165,255,.95)';
      g.beginPath(); g.arc(cx, cy, Rh * 1.005, 0, PI2); g.stroke(); g.restore();
    }
    // clarão ao longo do disco
    g.save(); g.translate(cx, cy); g.rotate(ROT); g.scale(1, 0.09 + tilt * 0.14);
    const fl = g.createRadialGradient(0, 0, 0, 0, 0, Rh * 3.4);
    fl.addColorStop(0, 'rgba(255,255,255,' + (0.7 * luz).toFixed(3) + ')'); fl.addColorStop(0.16, mix(0.75, 0.4 * luz)); fl.addColorStop(1, mix(0, 0));
    g.fillStyle = fl; g.beginPath(); g.arc(0, 0, Rh * 3.4, 0, PI2); g.fill(); g.restore();
    // poeira brilhante
    for (const d of POEIRA) {
      const b = 0.25 + 0.75 * Math.abs(Math.sin(ms / 1000 * d.v + d.f));
      const x = d.x * W, y = d.y * H, gr = g.createRadialGradient(x, y, 0, x, y, d.r * 3);
      gr.addColorStop(0, mix(0.8, 0.5 * b * luz)); gr.addColorStop(1, mix(0.3, 0));
      g.fillStyle = gr; g.beginPath(); g.arc(x, y, d.r * 3, 0, PI2); g.fill();
    }
    g.globalCompositeOperation = 'source-over';
  }

  function desenharPedras(frente) {
    g.fillStyle = 'rgba(1,3,16,0.92)';
    for (const s of PEDRAS) {
      s.th += s.w * 0.016 * vel * (reduz ? 0.12 : 1) * 2.4; s.rot += s.v * 0.01;
      if ((Math.sin(s.th) > 0) !== frente) continue;
      const rr = s.r * Rh, p = pos(rr * Math.cos(s.th), rr * Math.sin(s.th) * tilt);
      g.beginPath();
      for (let i = 0; i < s.lados; i++) {
        const a = s.rot + i / s.lados * PI2, m = s.s * (i % 2 ? 0.7 : 1) * s.f * (1 + 0.5 * (1 - Math.min(1, Math.abs(Math.sin(s.th)))));
        const x = p[0] + Math.cos(a) * m, y = p[1] + Math.sin(a) * m * 0.8; if (i) g.lineTo(x, y); else g.moveTo(x, y);
      }
      g.closePath(); g.fill();
    }
  }

  new ResizeObserver(() => { clearTimeout(agendado); agendado = setTimeout(medir, 120); }).observe(cv);
  medir();

  function hex(h) { const m = /^#?([0-9a-f]{6})$/i.exec(String(h).trim()); if (!m) return null; const v = parseInt(m[1], 16); return [(v >> 16) & 255, (v >> 8) & 255, v & 255]; }
  window.buraco = {
    setNivel() { /* parado: não reage à voz */ },
    setLeve(v) { v = !!v; if (v !== leve) { leve = v; repintar(); } },
    setState() { /* parado: não muda com o estado da LunderCode */ },
    setAccent(h, h2) { const c = hex(h); if (!c) return; cor = { gelo: c, azul: hex(h2 || '') || [Math.round(c[0] * 0.18 + 10), Math.round(c[1] * 0.4 + 20), Math.min(255, Math.round(c[2] * 0.9 + 30))] }; repintar(); }
  };
})();
