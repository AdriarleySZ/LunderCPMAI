// LunderCode - página auxiliar do celular.
// Processa a câmera localmente (MediaPipe) e envia apenas posição/pinça ao PC.
// O controle por toque é uma alternativa real quando a câmera não está disponível.

const $ = (s, r) => (r || document).querySelector(s);
const tokenKey = 'lc.celular.token';
let token = '';
try { token = sessionStorage.getItem(tokenKey) || ''; } catch (_) { token = ''; }

let stream = null;
let landmarker = null;
let cameraAtiva = false;
let rodando = false;
let quadro = 0;
let ultimoVideo = -1;
let ultimoEnvio = 0;
let maoAtiva = false;
let ultimoMao = { x: 0.5, y: 0.5, pinca: false, aberta: false, confianca: 0 };
let emVoo = false;
let objetosVistos = new Set();
let toqueUsado = false;
let toque = { x: 0.5, y: 0.5, pinca: false };
let timerToque = null;
let timerObjetos = null;
let cameraErro = '';
let calibrando = false;
let calibFim = 0;
let calibAmostras = null;
let calibTimerUi = null;
const CALIB_SEGUNDOS = 6;

const CONEXOES = [
  [0, 1], [1, 2], [2, 3], [3, 4],
  [0, 5], [5, 6], [6, 7], [7, 8],
  [5, 9], [9, 10], [10, 11], [11, 12],
  [9, 13], [13, 14], [14, 15], [15, 16],
  [13, 17], [17, 18], [18, 19], [19, 20],
  [0, 17],
];

function selo(id, texto, tipo) {
  const e = $(id);
  if (!e) return;
  e.textContent = texto;
  e.className = 'selo ' + (tipo || 'apagado');
}

function aviso(id, texto, tipo) {
  const e = $(id);
  if (!e) return;
  e.textContent = String(texto || '');
  e.className = 'aviso' + (tipo ? ' ' + tipo : '');
}

function guardarToken(novo) {
  token = novo || '';
  try {
    if (token) sessionStorage.setItem(tokenKey, token);
    else sessionStorage.removeItem(tokenKey);
  } catch (_) { /* sem sessionStorage: a sessão fica só na memória */ }
}

function corpoJson(dados) {
  return {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', 'X-Celular-Token': token },
    body: JSON.stringify(dados || {}),
  };
}

async function lerJson(r) {
  try { return await r.json(); } catch (_) { return {}; }
}

async function parear(ev) {
  ev.preventDefault();
  const form = ev.currentTarget;
  const codigo = String(form.codigo.value || '').replace(/\D+/g, '').slice(0, 6);
  if (codigo.length !== 6) return aviso('#aviso-parear', 'Digite os 6 dígitos.', 'erro');
  const botao = $('button[type="submit"]', form);
  if (botao) botao.disabled = true;
  try {
    const r = await fetch('/api/celular/parear', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ codigo: codigo, dispositivo: String(form.dispositivo.value || '').slice(0, 60) }),
    });
    const dados = await lerJson(r);
    if (!r.ok || !dados.token) throw new Error(dados.erro || 'código inválido ou expirado');
    guardarToken(dados.token);
    aviso('#aviso-parear', 'Pareado. Autorize a câmera quando quiser.', 'ok');
    mostrarApp();
  } catch (e) {
    aviso('#aviso-parear', e.message, 'erro');
  } finally {
    if (botao) botao.disabled = false;
  }
}

function mostrarApp() {
  const parear = $('#tela-parear');
  const app = $('#tela-app');
  if (parear) parear.hidden = true;
  if (app) app.hidden = false;
  selo('#selo', 'pareado', 'ok');
  iniciarPolling();
}

function mostrarPareamento() {
  const parear = $('#tela-parear');
  const app = $('#tela-app');
  if (parear) parear.hidden = false;
  if (app) app.hidden = true;
  selo('#selo', 'não pareado', 'apagado');
  selo('#status-conexao', 'desconectado', 'apagado');
}

async function verificarSessao() {
  if (!token) return false;
  try {
    const r = await fetch('/api/celular/estado', { headers: { 'X-Celular-Token': token }, cache: 'no-store' });
    if (r.status === 401) {
      guardarToken('');
      mostrarPareamento();
      aviso('#aviso-parear', 'A sessão expirou. Digite um código novo no PC.', 'erro');
      return false;
    }
    if (!r.ok) throw new Error('servidor indisponível');
    selo('#status-conexao', 'conectado', 'ok');
    return true;
  } catch (e) {
    selo('#status-conexao', 'sem conexão', 'erro');
    return false;
  }
}

async function enviarMao(dados, ativa) {
  if (!token || emVoo) return;
  emVoo = true;
  try {
    const r = await fetch('/api/celular/mao', corpoJson(Object.assign({ ativa: ativa !== false }, dados)));
    if (r.status === 401) {
      guardarToken('');
      pararCamera();
      mostrarPareamento();
      aviso('#aviso-parear', 'Sessão encerrada. Pareie novamente.', 'erro');
    }
  } catch (_) {
    /* rede instável: o PC marca a mão como ausente depois do tempo limite */
  } finally {
    emVoo = false;
  }
}

function iniciarPolling() {
  if (timerObjetos) clearInterval(timerObjetos);
  timerObjetos = setInterval(buscarObjetos, 750);
  if (!timerToque) timerToque = setInterval(enviarToque, 100);
  buscarObjetos();
}

function pararPolling() {
  if (timerObjetos) { clearInterval(timerObjetos); timerObjetos = null; }
  if (timerToque) { clearInterval(timerToque); timerToque = null; }
}

async function buscarObjetos() {
  if (!token) return;
  try {
    const r = await fetch('/api/celular/objetos', { headers: { 'X-Celular-Token': token }, cache: 'no-store' });
    if (r.status === 401) return verificarSessao();
    if (!r.ok) return;
    const dados = await lerJson(r);
    const lista = Array.isArray(dados.objetos) ? dados.objetos : [];
    selo('#status-conexao', 'conectado', 'ok');
    for (const obj of lista) {
      if (!obj || !obj.id || objetosVistos.has(obj.id)) continue;
      objetosVistos.add(obj.id);
      mostrarObjeto(obj);
      fetch('/api/celular/confirmar', corpoJson({ id: obj.id })).catch(() => {});
    }
  } catch (_) {
    selo('#status-conexao', 'sem conexão', 'erro');
  }
}

function mostrarObjeto(obj) {
  const caixa = $('#objetos');
  if (!caixa) return;
  const vazio = caixa.querySelector('.vazio');
  if (vazio) vazio.remove();
  const d = document.createElement('div');
  d.className = 'objeto';
  const b = document.createElement('b');
  b.textContent = String(obj.titulo || 'Objeto do PC');
  const s = document.createElement('small');
  const tipo = obj.tipo ? String(obj.tipo) : 'cartão';
  const texto = obj.texto ? ' · ' + String(obj.texto) : '';
  s.textContent = 'recebido (' + tipo + ')' + texto;
  d.appendChild(b);
  d.appendChild(s);
  caixa.prepend(d);
  while (caixa.querySelectorAll('.objeto').length > 30) {
    const ultimo = caixa.querySelector('.objeto:last-child');
    if (ultimo) ultimo.remove();
  }
}

async function desconectar() {
  try {
    if (token) await fetch('/api/celular/desconectar', corpoJson({}));
  } catch (_) { /* a sessão local também será apagada */ }
  guardarToken('');
  pararCamera();
  pararPolling();
  objetosVistos = new Set();
  const caixa = $('#objetos');
  if (caixa) caixa.textContent = 'Nenhum objeto recebido.';
  mostrarPareamento();
  aviso('#aviso-parear', 'Celular desconectado.', 'ok');
}

async function iniciarCamera() {
  if (cameraAtiva) return;
  cameraErro = '';
  aviso('#aviso-app', '', '');
  if (!window.isSecureContext) {
    aviso('#aviso-app', 'A câmera exige HTTPS. Use o endereço https:// mostrado no PC e aceite o certificado local; o controle por toque continua funcionando.', 'erro');
    return;
  }
  if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
    aviso('#aviso-app', 'Este navegador não oferece acesso à câmera.', 'erro');
    return;
  }
  const botao = $('#btn-camera');
  if (botao) botao.disabled = true;
  try {
    selo('#status-camera', 'preparando', '');
    const mod = await import('https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@0.10.14');
    const visao = await mod.FilesetResolver.forVisionTasks(
      'https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@0.10.14/wasm');
    const opcoes = {
      baseOptions: {
        modelAssetPath: 'https://storage.googleapis.com/mediapipe-models/hand_landmarker/hand_landmarker/float16/1/hand_landmarker.task',
        delegate: 'GPU',
      },
      runningMode: 'VIDEO',
      numHands: 1,
      minHandDetectionConfidence: 0.55,
      minHandPresenceConfidence: 0.55,
      minTrackingConfidence: 0.55,
    };
    try {
      landmarker = await mod.HandLandmarker.createFromOptions(visao, opcoes);
    } catch (_) {
      opcoes.baseOptions.delegate = 'CPU';
      landmarker = await mod.HandLandmarker.createFromOptions(visao, opcoes);
    }
    stream = await navigator.mediaDevices.getUserMedia({
      audio: false,
      video: { facingMode: { ideal: 'user' }, width: { ideal: 640 }, height: { ideal: 480 }, frameRate: { ideal: 60, min: 24 } },
    });
    const video = $('#video');
    video.srcObject = stream;
    await video.play();
    const caixa = $('#camera-caixa');
    if (caixa) caixa.classList.add('ativa');
    cameraAtiva = true;
    rodando = true;
    ultimoVideo = -1;
    selo('#status-camera', 'câmera ativa', 'ok');
    aviso('#aviso-app', 'Câmera ativa. O vídeo não é enviado ao PC.', 'ok');
    if (botao) botao.disabled = true;
    loopCamera();
  } catch (e) {
    const msg = e && e.name === 'NotAllowedError'
      ? 'Permissão da câmera negada. Autorize a câmera nas configurações do navegador.'
      : e && e.name === 'NotFoundError'
        ? 'Nenhuma câmera encontrada neste celular.'
        : 'Não consegui iniciar o rastreamento: ' + (e && e.message ? e.message : e);
    cameraErro = msg;
    aviso('#aviso-app', msg + ' Use o controle por toque enquanto isso.', 'erro');
    selo('#status-camera', 'câmera indisponível', 'erro');
    pararCamera();
  } finally {
    if (botao) botao.disabled = false;
  }
}

function aplicarEspelho() {
  const v = $('#video');
  const inv = $('#inverter');
  if (v && inv) v.style.transform = inv.checked ? 'scaleX(-1)' : '';
}

function desenhar(resultados) {
  const video = $('#video');
  const canvas = $('#canvas');
  if (!video || !canvas) return;
  const largura = video.videoWidth || 640;
  const altura = video.videoHeight || 480;
  if (canvas.width !== largura || canvas.height !== altura) {
    canvas.width = largura;
    canvas.height = altura;
  }
  const ctx = canvas.getContext('2d');
  ctx.clearRect(0, 0, largura, altura);
  const pontos = resultados && resultados.landmarks && resultados.landmarks[0];
  if (!pontos) return;
  const inverter = $('#inverter') && $('#inverter').checked;
  ctx.save();
  if (inverter) { ctx.translate(largura, 0); ctx.scale(-1, 1); }
  ctx.lineWidth = Math.max(2, largura / 220);
  ctx.strokeStyle = 'rgba(77, 217, 255, .85)';
  ctx.fillStyle = 'rgba(89, 255, 140, .95)';
  for (const [a, b] of CONEXOES) {
    if (!pontos[a] || !pontos[b]) continue;
    ctx.beginPath();
    ctx.moveTo(pontos[a].x * largura, pontos[a].y * altura);
    ctx.lineTo(pontos[b].x * largura, pontos[b].y * altura);
    ctx.stroke();
  }
  for (const p of pontos) {
    ctx.beginPath();
    ctx.arc(p.x * largura, p.y * altura, Math.max(2, largura / 180), 0, Math.PI * 2);
    ctx.fill();
  }
  ctx.restore();
}

function loopCamera() {
  if (!rodando) return;
  const video = $('#video');
  if (!video || !landmarker) return;
  const agora = performance.now();
  if (video.readyState >= 2 && video.currentTime !== ultimoVideo) {
    ultimoVideo = video.currentTime;
    try {
      const resultados = landmarker.detectForVideo(video, agora);
      desenhar(resultados);
      const pontos = resultados && resultados.landmarks && resultados.landmarks[0];
      if (pontos && window.LCGestos) {
        const mao = window.LCGestos.detectarGesto(pontos);
        const inverter = $('#inverter') && $('#inverter').checked;
        if (inverter) mao.x = 1 - mao.x;
        const suave = 0.18;
        mao.x = ultimoMao.x * suave + mao.x * (1 - suave);
        mao.y = ultimoMao.y * suave + mao.y * (1 - suave);
        ultimoMao = mao;
        maoAtiva = true;
        selo('#status-mao', mao.pinca ? 'pinça' : (mao.rolar ? 'rolando' : 'mão detectada'), 'ok');
        if (calibrando && calibAmostras) {
          calibAmostras.minX = Math.min(calibAmostras.minX, mao.x);
          calibAmostras.maxX = Math.max(calibAmostras.maxX, mao.x);
          calibAmostras.minY = Math.min(calibAmostras.minY, mao.y);
          calibAmostras.maxY = Math.max(calibAmostras.maxY, mao.y);
          const ponto = $('#calib-ponto');
          if (ponto) {
            ponto.hidden = false;
            ponto.style.left = (mao.x * 100).toFixed(1) + '%';
            ponto.style.top = (mao.y * 100).toFixed(1) + '%';
          }
        }
        if (agora - ultimoEnvio > 30) {
          ultimoEnvio = agora;
          enviarMao({ x: mao.x, y: mao.y, pinca: mao.pinca, aberta: mao.aberta, rolar: mao.rolar, confianca: mao.confianca }, true);
        }
      } else if (maoAtiva) {
        maoAtiva = false;
        selo('#status-mao', 'sem mão', 'apagado');
        enviarMao({ x: ultimoMao.x, y: ultimoMao.y, pinca: false, aberta: false, confianca: 0 }, false);
      }
    } catch (_) {
      aviso('#aviso-app', 'O rastreamento falhou. Pare a câmera e tente de novo.', 'erro');
    }
  }
  quadro = requestAnimationFrame(loopCamera);
}

function pararCamera() {
  rodando = false;
  if (calibrando) {
    calibrando = false;
    if (calibTimerUi) { cancelAnimationFrame(calibTimerUi); calibTimerUi = null; }
    const overlay = $('#calib-overlay');
    if (overlay) overlay.hidden = true;
    const pontoCal = $('#calib-ponto');
    if (pontoCal) pontoCal.hidden = true;
    const btnCal = $('#btn-calibrar');
    if (btnCal) btnCal.disabled = false;
    calibAmostras = null;
  }
  if (quadro) { cancelAnimationFrame(quadro); quadro = 0; }
  if (stream) {
    stream.getTracks().forEach((t) => { try { t.stop(); } catch (_) {} });
    stream = null;
  }
  if (landmarker) {
    try { landmarker.close(); } catch (_) {}
    landmarker = null;
  }
  const video = $('#video');
  if (video) video.srcObject = null;
  const canvas = $('#canvas');
  if (canvas) {
    const ctx = canvas.getContext('2d');
    if (ctx) ctx.clearRect(0, 0, canvas.width, canvas.height);
  }
  const caixa = $('#camera-caixa');
  if (caixa) caixa.classList.remove('ativa');
  cameraAtiva = false;
  maoAtiva = false;
  selo('#status-camera', 'câmera parada', 'apagado');
  selo('#status-mao', 'sem mão', 'apagado');
  const botao = $('#btn-camera');
  if (botao) botao.disabled = false;
}

// ---------- calibração: "mostre os cantos" ajusta a área útil da câmera para a mão desta pessoa ----------
function iniciarCalibracao() {
  if (!cameraAtiva) {
    aviso('#aviso-app', 'Ative a câmera antes de calibrar.', 'erro');
    return;
  }
  if (calibrando) return;
  calibrando = true;
  calibAmostras = { minX: 1, maxX: 0, minY: 1, maxY: 0 };
  calibFim = performance.now() + CALIB_SEGUNDOS * 1000;
  const overlay = $('#calib-overlay');
  const tempo = $('#calib-tempo');
  if (overlay) overlay.hidden = false;
  const btn = $('#btn-calibrar');
  if (btn) btn.disabled = true;
  const passo = () => {
    const restante = Math.max(0, calibFim - performance.now());
    if (tempo) tempo.textContent = String(Math.ceil(restante / 1000));
    if (restante <= 0) { finalizarCalibracao(); return; }
    calibTimerUi = requestAnimationFrame(passo);
  };
  calibTimerUi = requestAnimationFrame(passo);
}

async function finalizarCalibracao() {
  calibrando = false;
  if (calibTimerUi) { cancelAnimationFrame(calibTimerUi); calibTimerUi = null; }
  const overlay = $('#calib-overlay');
  if (overlay) overlay.hidden = true;
  const ponto = $('#calib-ponto');
  if (ponto) ponto.hidden = true;
  const btn = $('#btn-calibrar');
  if (btn) btn.disabled = false;
  const a = calibAmostras;
  calibAmostras = null;
  if (!a) return;
  const largX = a.maxX - a.minX;
  const largY = a.maxY - a.minY;
  if (!(largX >= 0.22 && largY >= 0.22)) {
    selo('#calib-status', '', 'apagado');
    aviso('#aviso-app', 'Não deu para medir uma amplitude boa — mova a mão com mais calma pelos 4 cantos e tente de novo.', 'erro');
    return;
  }
  const folga = 0.015;   // margem pequena para não cortar o próprio canto calibrado
  const corpo = {
    x0: Math.max(0, a.minX - folga),
    x1: Math.min(1, a.maxX + folga),
    y0: Math.max(0, a.minY - folga),
    y1: Math.min(1, a.maxY + folga),
  };
  try {
    const r = await fetch('/api/celular/calibrar', corpoJson(corpo));
    const d = await lerJson(r);
    if (!r.ok) throw new Error(d.erro || 'falha ao salvar');
    aviso('#aviso-app', 'Calibração salva. A área da câmera agora segue o alcance da sua mão.', 'ok');
  } catch (_) {
    aviso('#aviso-app', 'Calibrei aqui, mas não consegui salvar no PC — tente de novo com conexão estável.', 'erro');
  }
}

function atualizarToque(ev) {
  if (cameraAtiva) {
    aviso('#aviso-app', 'Pare a câmera para usar o controle por toque.', '');
    return;
  }
  const palco = $('#toque-palco');
  if (!palco) return;
  const r = palco.getBoundingClientRect();
  const x = Math.max(0, Math.min(1, (ev.clientX - r.left) / Math.max(1, r.width)));
  const y = Math.max(0, Math.min(1, (ev.clientY - r.top) / Math.max(1, r.height)));
  toque.x = x;
  toque.y = y;
  toqueUsado = true;
  const ponto = $('#toque-ponto');
  if (ponto) {
    ponto.style.left = (x * 100) + '%';
    ponto.style.top = (y * 100) + '%';
  }
  selo('#status-mao', toque.pinca ? 'pinça' : 'mão (toque)', 'ok');
}

function enviarToque() {
  if (!token || cameraAtiva || !toqueUsado) return;
  enviarMao({ x: toque.x, y: toque.y, pinca: toque.pinca, aberta: !toque.pinca, confianca: 1 }, true);
}

function ligarToque() {
  const palco = $('#toque-palco');
  if (palco) {
    palco.addEventListener('pointerdown', (ev) => {
      palco.setPointerCapture(ev.pointerId);
      atualizarToque(ev);
    });
    palco.addEventListener('pointermove', (ev) => {
      if (palco.hasPointerCapture && palco.hasPointerCapture(ev.pointerId)) atualizarToque(ev);
    });
    palco.addEventListener('pointerup', () => {});
    palco.addEventListener('pointercancel', () => {});
  }
  const pinca = $('#btn-pinca');
  if (pinca) {
    const apertar = (ev) => {
      ev.preventDefault();
      toque.pinca = true;
      toqueUsado = true;
      selo('#status-mao', 'pinça', 'ok');
      enviarToque();
    };
    const soltar = (ev) => {
      if (ev) ev.preventDefault();
      toque.pinca = false;
      selo('#status-mao', toqueUsado ? 'mão (toque)' : 'sem mão', toqueUsado ? 'ok' : 'apagado');
      enviarToque();
    };
    pinca.addEventListener('pointerdown', apertar);
    pinca.addEventListener('pointerup', soltar);
    pinca.addEventListener('pointerleave', soltar);
    pinca.addEventListener('pointercancel', soltar);
  }
}

function ligarEventos() {
  const form = $('#form-parear');
  if (form) form.addEventListener('submit', parear);
  const camera = $('#btn-camera');
  if (camera) camera.addEventListener('click', iniciarCamera);
  const parar = $('#btn-parar');
  if (parar) parar.addEventListener('click', pararCamera);
  const calibrar = $('#btn-calibrar');
  if (calibrar) calibrar.addEventListener('click', iniciarCalibracao);
  const desconectarBtn = $('#btn-desconectar');
  if (desconectarBtn) desconectarBtn.addEventListener('click', desconectar);
  const inverter = $('#inverter');
  if (inverter) {
    try { const salvo = localStorage.getItem('lc.celular.inverter'); inverter.checked = salvo === null ? true : salvo === '1'; } catch (_) { inverter.checked = true; }
    aplicarEspelho();
    inverter.addEventListener('change', () => {
      try { localStorage.setItem('lc.celular.inverter', inverter.checked ? '1' : '0'); } catch (_) {}
      aplicarEspelho();
    });
  }
  ligarToque();
  document.addEventListener('visibilitychange', () => {
    if (document.hidden && cameraAtiva) pararCamera();
  });
  window.addEventListener('pagehide', () => {
    pararCamera();
    pararPolling();
    if (token) {
      try {
        fetch('/api/celular/desconectar', Object.assign(corpoJson({}), { keepalive: true }));
      } catch (_) {}
    }
  });
}

function iniciar() {
  const rodape = $('#rodape-https');
  if (rodape) rodape.textContent = location.protocol.replace(':', '') + ' · ' + (window.isSecureContext ? 'contexto seguro' : 'sem contexto seguro');
  ligarEventos();
  if (token) {
    mostrarApp();
    verificarSessao();
  } else {
    mostrarPareamento();
  }
}

iniciar();
