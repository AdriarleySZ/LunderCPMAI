const token=document.querySelector('meta[name=token]').content;
const saida=document.getElementById('s');
const statusEl=document.getElementById('status');
const plotStatus=document.getElementById('plot-status');
const camadasEl=document.getElementById('camadas');
const progresso=document.getElementById('progresso');
let ultimoResultado=null, caixa=null, inicio=null, foto=null;

async function lerImagem(){
  const f=document.getElementById('img').files[0];
  if(!f)return '';
  return await new Promise((ok,fail)=>{
    const l=new FileReader();l.onload=()=>ok(l.result.split(',')[1]);l.onerror=fail;l.readAsDataURL(f);
  });
}
function mostrarPlot(p){
  if(!p)return;
  const pct=p.total?Math.round((p.concluidas/p.total)*100):0;
  plotStatus.textContent='Pintura base: '+(p.pintura_base||'não identificada')+' · Estado: '+p.estado+' · '+p.concluidas+'/'+p.total+' camadas Vinyls'+(p.aviso?' · '+p.aviso:'');
  progresso.style.width=pct+'%';
  camadasEl.replaceChildren();
  for(const c of (p.camadas||[])){
    const el=document.createElement('div');el.className='layer';
    const titulo=document.createElement('strong');titulo.textContent=(c.ordem+1)+'. '+c.id+' · '+c.tipo;
    const detalhe=document.createElement('small');
    detalhe.textContent=(c.conteudo||'Sem texto')+' · '+c.cor+' · confiança '+Math.round(c.confianca*100)+'% · '+c.estado;
    el.append(titulo,detalhe);camadasEl.append(el);
  }
}
async function api(corpo){
  try{
    const r=await fetch('/api/cpm',{method:corpo?'POST':'GET',body:corpo&&JSON.stringify(corpo),
      headers:{'X-LunderCode-Token':token,'Content-Type':'application/json'}});
    const d=await r.json();ultimoResultado=d;
    saida.textContent=JSON.stringify(d,null,2);
    if(d.plot)mostrarPlot(d.plot);
    if(d.estado)statusEl.textContent=JSON.stringify(d,null,2);
    if(d.erro)plotStatus.textContent='Atenção: '+d.erro;
    return d;
  }catch(e){saida.textContent='Falha de comunicação: '+e;plotStatus.textContent='Não foi possível falar com o servidor.';return null;}
}
document.querySelectorAll('button[data-a]').forEach(b=>b.addEventListener('click',()=>api({acao:b.dataset.a})));
const rotulos=['menu_principal','garagem','veiculo_selecionado','editor','adesivos','cores','tamanho','rotacao','posicao','confirmacao'];
const seletor=document.getElementById('rotulo');
for(const r of rotulos)seletor.add(new Option(r,r));
document.querySelectorAll('button[data-v]').forEach(b=>b.addEventListener('click',async()=>{
  const corpo={acao:b.dataset.v};
  const acao=b.dataset.v;
  if(['preparar_plot','calibrar_icone','analisar','calibrar','carroceria','referencia'].includes(acao)){
    corpo.imagem=await lerImagem();
    corpo.rotulo=seletor.value;
    corpo.nome=document.getElementById('nome').value;
  }
  if(acao==='adaptar_plot'){
    const arquivo=document.getElementById('img-destino').files[0];
    if(!arquivo){plotStatus.textContent='Escolha uma imagem do veículo de destino.';return;}
    corpo.imagem_destino=await new Promise((ok,fail)=>{
      const l=new FileReader();l.onload=()=>ok(l.result.split(',')[1]);l.onerror=fail;l.readAsDataURL(arquivo);
    });
    corpo.veiculo_origem=document.getElementById('veiculo-origem').value;
    corpo.veiculo_destino=document.getElementById('veiculo-destino').value;
  }
  if(acao==='preparar_plot'||acao==='carroceria'||acao==='referencia'||acao==='adaptar_plot'){
    if(!document.getElementById('nuvem').checked){plotStatus.textContent='Autorize o envio da imagem ao Gemini antes de analisar.';return;}
    corpo.permitir_nuvem=true;
  }
  if(acao==='preparar_plot'&&!corpo.imagem){plotStatus.textContent='Escolha uma imagem de referência primeiro.';return;}
  if(acao==='calibrar_icone'){
    if(!corpo.imagem||!caixa||!corpo.nome){plotStatus.textContent='Escolha uma imagem, marque um retângulo sobre o ícone e informe o nome.';return;}
    corpo.caixa=caixa;
  }
  await api(corpo);
}));
const tela=document.getElementById('c'),g=tela.getContext('2d');
document.getElementById('img').addEventListener('change',async e=>{
  caixa=null;foto=null;
  if(!e.target.files[0])return;
  foto=await createImageBitmap(e.target.files[0]);
  tela.width=foto.width;tela.height=foto.height;g.drawImage(foto,0,0);
});
const ponto=e=>{const r=tela.getBoundingClientRect();return[(e.clientX-r.left)/r.width,(e.clientY-r.top)/r.height].map(v=>Math.min(1,Math.max(0,v)));};
tela.addEventListener('pointerdown',e=>{if(foto){inicio=ponto(e);tela.setPointerCapture(e.pointerId);}});
tela.addEventListener('pointermove',e=>{
  if(!inicio)return;const[x,y]=ponto(e),[a,b]=inicio;
  caixa=[Math.min(a,x),Math.min(b,y),Math.max(a,x),Math.max(b,y)];
  g.drawImage(foto,0,0);g.strokeStyle='#a78bfa';g.lineWidth=tela.width/300;
  g.strokeRect(caixa[0]*tela.width,caixa[1]*tela.height,(caixa[2]-caixa[0])*tela.width,(caixa[3]-caixa[1])*tela.height);
});
tela.addEventListener('pointerup',()=>{inicio=null;});
tela.addEventListener('pointercancel',()=>{inicio=null;});
api();
