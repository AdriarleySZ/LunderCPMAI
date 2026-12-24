// Mini aba de clima e mapa: responde "quantos graus em Recife?" ou "mostra o mapa de Natal".
window.cartaoMapa = async function (texto, api, falar) {
  const clima = /(quantos graus|temperatura|\bclima\b|previs[aã]o do tempo|vai chover|como (est[aá]|t[aá]) o tempo|tempo (hoje|agora))/i.test(texto);
  if (!clima && !/\bmapa (de|da|do)\b/i.test(texto)) return false;
  const m = texto.match(/(?:\bem|\bna cidade de|\bmapa d[eao])\s+([^?.!,]+)/i);
  let cidade = m ? m[1].replace(/\b(agora|hoje|amanh[aã])\b/gi, '').trim() : '';
  if (/^(minha cidade|graus( celsius)?|celsius)$/i.test(cidade)) cidade = '';
  let pos = null;
  if (!cidade) {      // sem cidade na pergunta: GPS; se negado, a cidade guardada ou perguntada
    pos = await new Promise((ok) => {
      if (!navigator.geolocation) return ok(null);
      navigator.geolocation.getCurrentPosition((p) => ok(p.coords), () => ok(null), { timeout: 8000, maximumAge: 600000 });
    });
    if (!pos) {
      cidade = localStorage.getItem('lc_cidade') || (window.prompt('Qual é a sua cidade?') || '').trim();
      if (!cidade) return false;
      localStorage.setItem('lc_cidade', cidade);
    }
  }
  let d;
  try {
    d = await api('/api/clima?' + new URLSearchParams(pos ? { lat: pos.latitude.toFixed(3), lon: pos.longitude.toFixed(3) } : { cidade }));
  } catch (e) { d = { erro: 'Não consegui consultar o clima agora.' }; }
  document.getElementById('cartao-mapa')?.remove();
  const c = document.createElement('div'); c.id = 'cartao-mapa';
  c.style.cssText = 'position:fixed;left:50%;top:50%;translate:-50% -50%;width:min(340px,92vw);z-index:9998;background:#0d1628;color:#e6edf7;border:1px solid #2a3a5c;border-radius:16px;overflow:hidden;box-shadow:0 20px 60px #0009';
  const frase = d.erro || `Em ${d.cidade} faz ${Math.round(d.temp)} graus, com sensação de ${Math.round(d.sensacao)}. Chance de chuva hoje: ${d.chuva ?? '?'}%.`;
  if (!d.erro) {
    const Z = 11, n = 2 ** Z, x = (d.lon + 180) / 360 * n, r = d.lat * Math.PI / 180, y = (1 - Math.asinh(Math.tan(r)) / Math.PI) / 2 * n;
    const janela = document.createElement('div'), mapa = document.createElement('div'), pino = document.createElement('div');
    janela.style.cssText = 'height:220px;overflow:hidden;position:relative';
    mapa.style.cssText = `position:absolute;left:50%;top:50%;margin:${-(y - Math.floor(y) + 1) * 256}px 0 0 ${-(x - Math.floor(x) + 1) * 256}px;width:768px;height:768px`;
    for (let j = -1; j <= 1; j++) for (let i = -1; i <= 1; i++) {
      const img = new Image(); img.referrerPolicy = 'origin'; img.alt = '';
      img.src = `https://tile.openstreetmap.org/${Z}/${Math.floor(x) + i}/${Math.floor(y) + j}.png`;
      img.style.cssText = `position:absolute;left:${(i + 1) * 256}px;top:${(j + 1) * 256}px;width:256px`; mapa.append(img);
    }
    pino.textContent = '📍'; pino.style.cssText = 'position:absolute;left:50%;top:50%;translate:-50% -90%;font-size:32px';
    const credito = document.createElement('small'); credito.textContent = '© OpenStreetMap';
    credito.style.cssText = 'position:absolute;right:4px;bottom:2px;background:#000a;padding:0 4px';
    janela.append(mapa, pino, credito); c.append(janela);
    janela.animate([{ transform: 'scale(2.2)', opacity: 0 }, { transform: 'scale(1)', opacity: 1 }], { duration: 900, easing: 'ease-out' });
    pino.animate([{ transform: 'translateY(-60px)' }, { transform: 'translateY(0)' }], { duration: 600, delay: 700, fill: 'backwards' });
  }
  const p = document.createElement('p'); p.textContent = frase; p.style.cssText = 'margin:12px';
  const b = document.createElement('button'); b.type = 'button'; b.textContent = 'Fechar'; b.onclick = () => c.remove();
  b.style.cssText = 'margin:0 12px 12px;padding:6px 14px';
  c.append(p, b); document.body.append(c); falar(frase);
  return true;
};
