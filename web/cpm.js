const token = document.querySelector('meta[name=token]').content, saida = document.getElementById('s');
async function api(corpo) {
  const r = await fetch('/api/cpm', {method: corpo ? 'POST' : 'GET', body: corpo && JSON.stringify(corpo),
    headers: {'X-LunderCode-Token': token, 'Content-Type': 'application/json'}});
  saida.textContent = JSON.stringify(await r.json(), null, 2);
}
document.querySelectorAll('button[data-a]').forEach(b => b.onclick = () => api({acao: b.dataset.a}));
const rotulos = ['menu_principal','garagem','veiculo_selecionado','editor','adesivos','cores','tamanho','rotacao','posicao','confirmacao'];
for (const r of rotulos) document.getElementById('rotulo').add(new Option(r, r));
const lerImagem = f => new Promise(ok => { if (!f) return ok(''); const l = new FileReader(); l.onload = () => ok(l.result.split(',')[1]); l.readAsDataURL(f); });
document.querySelectorAll('button[data-v]').forEach(b => b.onclick = async () => api({acao: b.dataset.v,
  imagem: await lerImagem(document.getElementById('img').files[0]),
  rotulo: document.getElementById('rotulo').value, permitir_nuvem: document.getElementById('nuvem').checked,
  nome: document.getElementById('nome').value, caixa}));
api();

// Marcação do ícone: caixa em coordenadas 0..1 da imagem
let caixa = null, inicio = null, foto = null;
const tela = document.getElementById('c'), g = tela.getContext('2d');
document.getElementById('img').onchange = async e => {
  caixa = null;
  if (!e.target.files[0]) return;
  foto = await createImageBitmap(e.target.files[0]);
  tela.width = foto.width; tela.height = foto.height; g.drawImage(foto, 0, 0);
};
const ponto = e => { const r = tela.getBoundingClientRect();
  return [(e.clientX - r.left) / r.width, (e.clientY - r.top) / r.height].map(v => Math.min(1, Math.max(0, v))); };
tela.onpointerdown = e => { if (foto) { inicio = ponto(e); tela.setPointerCapture(e.pointerId); } };
tela.onpointermove = e => {
  if (!inicio) return;
  const [x, y] = ponto(e), [a, b] = inicio;
  caixa = [Math.min(a, x), Math.min(b, y), Math.max(a, x), Math.max(b, y)];
  g.drawImage(foto, 0, 0); g.strokeStyle = '#a78bfa'; g.lineWidth = tela.width / 300;
  g.strokeRect(caixa[0] * tela.width, caixa[1] * tela.height, (caixa[2] - caixa[0]) * tela.width, (caixa[3] - caixa[1]) * tela.height);
};
tela.onpointerup = tela.onpointercancel = () => { inicio = null; };
