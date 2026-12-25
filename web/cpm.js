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
function mostrarAdaptado(d){
  const canvas=document.getElementById('preview-adaptado'),img=new Image();
  img.onload=()=>{
    canvas.width=img.naturalWidth;canvas.height=img.naturalHeight;
    const ctx=canvas.getContext('2d');ctx.drawImage(img,0,0);
    ctx.lineWidth=Math.max(2,canvas.width/400);ctx.strokeStyle=ctx.fillStyle='#c084fc';
    ctx.font='bold '+Math.max(14,canvas.width/60)+'px system-ui';
    for(const x of d.referencia.elements){
      const w=x.size.w*canvas.width,h=x.size.h*canvas.height;
      const px=x.position.x*canvas.width-w/2,py=x.position.y*canvas.height-h/2;
      ctx.strokeRect(px,py,w,h);ctx.fillText(x.content||x.id,px,Math.max(14,py-4));
    }
  };
  img.src='data:image/jpeg;base64,'+d.foto_adaptada;
}
function mostrarPreviewLado(d){
  const canvas=document.getElementById('preview-lado');
  if(!canvas)return;
  const img=new Image();
  img.onload=()=>{
    canvas.width=img.naturalWidth;canvas.height=img.naturalHeight;
    const ctx=canvas.getContext('2d');ctx.drawImage(img,0,0);
    const camadas=(d.referencia?.elements||[]).filter(x=>String(x.id).endsWith('_lado_oposto'));
    ctx.lineWidth=Math.max(2,canvas.width/500);
    ctx.font='bold '+Math.max(12,canvas.width/75)+'px system-ui';
    for(const x of camadas){
      const p=x.position,s=x.size;
      const w=s.w*canvas.width,h=s.h*canvas.height;
      const px=(p.x*canvas.width)-w/2,py=(p.y*canvas.height)-h/2;
      ctx.strokeStyle='#c084fc';ctx.strokeRect(px,py,w,h);
      ctx.fillStyle='#c084fc';ctx.fillText(x.id,px,Math.max(14,py-4));
    }
  };
  img.src='data:image/jpeg;base64,'+d.preview_image;
}
async function api(corpo){
  try{
    const r=await fetch('/api/cpm',{method:corpo?'POST':'GET',body:corpo&&JSON.stringify(corpo),
      headers:{'X-LunderCode-Token':token,'Content-Type':'application/json'}});
    const d=await r.json();ultimoResultado=d;
    saida.textContent=JSON.stringify(d,null,2);
    if(d.plot)mostrarPlot(d.plot);
    if(d.foto_adaptada)mostrarAdaptado(d);
  if(d.preview_image&&!d.calibracao)mostrarPreviewLado(d);
  if(d.preview_image&&(d.calibracao||d.diagnostico))mostrarCapturaEditor(d);
    if(d.estado)statusEl.textContent=JSON.stringify(d,null,2);
    if(d.erro){plotStatus.textContent='Atenção: '+d.erro;if(calStatus)calStatus.textContent=d.erro;}
    const visual=d.validacao_visual||d.movimento?.validacao_visual||d.ajuste_zoom?.historico?.at(-1)?.gesto?.validacao_visual;
    if(visual&&calStatus){calStatus.textContent=(visual.mudou?'Movimento confirmado visualmente. ':'Nenhuma mudança visual detectada. ')+(visual.motivo||'Diferença média: '+visual.diferenca);}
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



function mostrarCapturaEditor(d){
  if(!d.preview_image||!calCanvas||!calCtx)return;
  const img=new Image();
  img.onload=()=>{
    calFoto=img;calCanvas.width=img.naturalWidth;calCanvas.height=img.naturalHeight;
    const diag=d.diagnostico||{};
    if(d.calibracao){
      calCaixas.camera=d.calibracao.faixa_camera?.slice()||null;
      calCaixas.catalogo=d.calibracao.faixa_catalogo?.slice()||null;
    }else{
      // Não reaproveita caixas antigas quando a nova captura foi rejeitada.
      calCaixas.camera=diag.faixa_camera?.slice()||null;
      calCaixas.catalogo=diag.faixa_catalogo?.slice()||null;
    }
    calibracaoSalva=!!d.calibracao;editarCalibracao=false;desenharCal();
    const cc=d.confiancas?.camera??diag.confianca_camera??0;
    const cv=d.confiancas?.catalogo??diag.confianca_catalogo??0;
    const motivo=d.motivo_rejeicao||'';
    calStatus.textContent='Captura automática ('+img.naturalWidth+'×'+img.naturalHeight+'). Câmera (azul): '+Math.round(cc*100)+'%; Vinyls (roxo): '+Math.round(cv*100)+'%.'+
      (motivo?' REJEITADO: '+motivo:' Áreas validadas. Teste os dois gestos antes de plotar.');
  };
  img.src='data:image/jpeg;base64,'+d.preview_image;
}

// Calibração geométrica baseada em captura real do editor.
const calCanvas=document.getElementById('cal-canvas');
const calCtx=calCanvas?.getContext('2d');
const calFile=document.getElementById('img-calibracao');
const calModo=document.getElementById('cal-modo');
const calStatus=document.getElementById('cal-status');
let calFoto=null,calInicio=null,calCaixa=null,calibracaoSalva=false,editarCalibracao=false;
const calCaixas={camera:null,catalogo:null};
document.getElementById('ver-janelas')?.addEventListener('click',()=>api());
function desenharCal(){
  if(!calFoto||!calCtx)return;
  calCtx.drawImage(calFoto,0,0);
  for(const [nome,cor] of [['camera','#60a5fa'],['catalogo','#c084fc']]){
    const b=calCaixas[nome];if(!b)continue;
    calCtx.strokeStyle=cor;calCtx.lineWidth=Math.max(3,calCanvas.width/300);
    calCtx.strokeRect(b[0]*calCanvas.width,b[1]*calCanvas.height,(b[2]-b[0])*calCanvas.width,(b[3]-b[1])*calCanvas.height);
    calCtx.fillStyle=cor;calCtx.font='bold '+Math.max(16,calCanvas.width/45)+'px system-ui';
    calCtx.fillText(nome==='camera'?'CÂMERA':'VINYLS',b[0]*calCanvas.width+5,b[1]*calCanvas.height+22);
  }
}
calFile?.addEventListener('change',async e=>{
  calInicio=null;calCaixa=null;
  if(!e.target.files[0])return;
  calFoto=await createImageBitmap(e.target.files[0]);
  calCanvas.width=calFoto.width;calCanvas.height=calFoto.height;desenharCal();
  calStatus.textContent=(calibracaoSalva?'Calibração existente carregada. As áreas salvas estão destacadas; use Recalibrar áreas somente se quiser alterá-las.':'Captura carregada ('+calFoto.width+'×'+calFoto.height+'). Marque as duas áreas.');
});
function pontoCal(e){
  const r=calCanvas.getBoundingClientRect();
  return [Math.max(0,Math.min(1,(e.clientX-r.left)/r.width)),Math.max(0,Math.min(1,(e.clientY-r.top)/r.height))];
}
calCanvas?.addEventListener('pointerdown',e=>{
  if(!calFoto)return;
  if(calibracaoSalva&&!editarCalibracao){calStatus.textContent='As áreas já estão salvas. Toque em Recalibrar áreas para modificá-las.';return;}
  calInicio=pontoCal(e);calCanvas.setPointerCapture(e.pointerId);
});
calCanvas?.addEventListener('pointermove',e=>{
  if(!calInicio)return;
  const [x,y]=pontoCal(e),[a,b]=calInicio;
  calCaixa=[Math.min(a,x),Math.min(b,y),Math.max(a,x),Math.max(b,y)];
  desenharCal();calCtx.strokeStyle='#facc15';calCtx.lineWidth=Math.max(3,calCanvas.width/250);
  calCtx.strokeRect(calCaixa[0]*calCanvas.width,calCaixa[1]*calCanvas.height,(calCaixa[2]-calCaixa[0])*calCanvas.width,(calCaixa[3]-calCaixa[1])*calCanvas.height);
});
calCanvas?.addEventListener('pointerup',()=>{
  if(!calInicio||!calCaixa)return;
  const nome=calModo.value;calCaixas[nome]=calCaixa.slice();calInicio=null;calCaixa=null;desenharCal();
  const falta=!calCaixas.camera?'camera':!calCaixas.catalogo?'catalogo':null;
  if(falta)calModo.value=falta;
  calStatus.textContent='Área '+nome+' marcada. '+(falta?'Agora marque a outra: '+(falta==='camera'?'o carro':'a faixa de Vinyls')+'.':'As duas áreas estão marcadas.');
});
calCanvas?.addEventListener('pointercancel',()=>{calInicio=null;calCaixa=null;});
document.querySelectorAll('button[data-cal]').forEach(b=>b.addEventListener('click',async()=>{
  const acao=b.dataset.cal;
  if(acao==='auto'){
    if(!document.getElementById('cal-auto-nuvem').checked){calStatus.textContent='Autorize o envio da captura atual ao Gemini.';return;}
    if(!confirm('Confirma que o editor de Vinyls está aberto no Car Parking? O aplicativo fará uma captura automática e analisará as áreas, sem precisar enviar print.'))return;
    await api({acao:'calibrar_faixas_editor_auto',permitir_nuvem:true});
    return;
  }
  if(acao==='editar'){
    editarCalibracao=true;calibracaoSalva=false;
    calStatus.textContent='Modo de recalibração ativado. Selecione cada área que deseja substituir.';return;
  }
  if(acao==='limpar'){
    calCaixas[calModo.value]=null;desenharCal();calStatus.textContent='Marcação removida: '+calModo.value;return;
  }
  if(acao==='salvar'){
    if(!calFoto||!calCaixas.camera||!calCaixas.catalogo){calStatus.textContent='Envie a captura e marque as duas áreas.';return;}
    if(!document.getElementById('cal-confirmo').checked){calStatus.textContent='Confirme que as áreas estão corretas.';return;}
    calCtx.drawImage(calFoto,0,0); // remove as marcações antes de serializar, seja captura automática ou arquivo
    const imagem=calCanvas.toDataURL('image/jpeg',0.9).split(',')[1];
    desenharCal();
    const salvo=await api({acao:'calibrar_faixas_editor',imagem,faixa_camera:calCaixas.camera,faixa_catalogo:calCaixas.catalogo,confirmar_calibracao:true});
    if(salvo?.ok){calibracaoSalva=true;editarCalibracao=false;calStatus.textContent='Calibração salva. As duas áreas foram preservadas e não precisam ser marcadas novamente.';}
    return;
  }
  if(acao==='status'){
    const d=await api({acao:'status_calibracao_editor'});
    const c=d?.calibracao;
    if(c?.faixa_camera&&c?.faixa_catalogo){
      calCaixas.camera=c.faixa_camera.slice();calCaixas.catalogo=c.faixa_catalogo.slice();
      calibracaoSalva=true;editarCalibracao=false;desenharCal();
      calStatus.textContent='Áreas recuperadas do servidor: câmera e Vinyls. Teste da câmera: '+(d.teste_camera_aprovado?'aprovado':'pendente')+'; teste dos Vinyls: '+(d.teste_vinyls_aprovado?'aprovado':'pendente')+'.';
    }else{calibracaoSalva=false;calStatus.textContent='Nenhuma calibração salva foi encontrada neste dispositivo.';}
    return;
  }
  if(acao==='camera'){
    if(!document.getElementById('nuvem').checked){calStatus.textContent='Autorize o envio da captura ao Gemini na seção Referência.';return;}
    if(!confirm('Confirma que o editor do carro está aberto e que posso fazer um movimento horizontal de teste?'))return;
    await api({acao:'girar_camera_e_reconhecer',confirmar_tela_editor:true,permitir_nuvem:true,lado_atual:document.getElementById('lado-atual').value,direcao:'esquerda',duracao_ms:650});
    return;
  }
  if(acao==='zoom'){
    if(!document.getElementById('nuvem').checked){calStatus.textContent='Autorize o envio da captura ao Gemini.';return;}
    if(!confirm('Confirma que o editor está aberto e que posso ampliar/reduzir a câmera do carro para ajustar o enquadramento?'))return;
    await api({acao:'ajustar_zoom_enquadramento',confirmar_tela_editor:true,permitir_nuvem:true,max_ajustes:4});
    return;
  }
  if(acao==='vinyls'){
    if(!confirm('Confirma que a tela Vinyls está aberta? Será feito um deslize horizontal de teste no catálogo.'))return;
    await api({acao:'deslizar_catalogo_vinyls',confirmar_tela_vinyls:true,direcao:'esquerda',duracao_ms:420});
    return;
  }
  if(acao==='validar'){
    if(!document.getElementById('nuvem').checked){calStatus.textContent='Autorize o envio da captura ao Gemini.';return;}
    if(!confirm('Confirma que a câmera já está mostrando a lateral oposta e que posso ajustar o zoom automaticamente?'))return;
    await api({acao:'validar_lado_oposto',confirmar_tela_editor:true,permitir_nuvem:true});
  }
}));

// Recupera as marcações persistidas no servidor ao abrir a tela.
(async()=>{
  const d=await api({acao:'status_calibracao_editor'});
  const c=d?.calibracao;
  if(c?.faixa_camera&&c?.faixa_catalogo){
    calCaixas.camera=c.faixa_camera.slice();calCaixas.catalogo=c.faixa_catalogo.slice();
    calibracaoSalva=true;editarCalibracao=false;
    if(calFoto)desenharCal();
    calStatus.textContent='Calibração existente encontrada: câmera e Vinyls já estão marcados. Não é necessário desenhar novamente.';
  }
})();
