// LunderCode - Modo Holográfico no PC.
// A ponte com o celular é opcional. O celular só manda posição/pinça; quem decide
// o painel e executa o atalho é esta interface, com a lista autorizada pelo servidor.
(function () {
  'use strict';

  const $ = (s, r) => (r || document).querySelector(s);
  const $$ = (s, r) => Array.from((r || document).querySelectorAll(s));
  const token = () => (window.LUNDERCODE && window.LUNDERCODE.token) || '';
  const H = () => ({ 'Content-Type': 'application/json', 'X-LunderCode-Token': token() });

  const ACOES_FALLBACK = [
    { id: 'interno:chat', nome: 'Chat', icone: 'message-circle', tipo: 'interno', pagina: 'chat' },
    { id: 'interno:laboratorio', nome: 'Laboratório', icone: 'flask-conical', tipo: 'interno', pagina: 'laboratorio' },
    { id: 'interno:brain', nome: 'Brain', icone: 'brain', tipo: 'interno', pagina: 'brain' },
    { id: 'interno:terminal', nome: 'Terminal', icone: 'terminal', tipo: 'interno', pagina: 'terminal' },
    { id: 'interno:ajustes', nome: 'Ajustes', icone: 'sliders-horizontal', tipo: 'interno', pagina: 'ajustes' },
    { id: 'app:navegador', nome: 'Navegador', icone: 'globe', tipo: 'app' },
    { id: 'app:explorador', nome: 'Explorador', icone: 'folder', tipo: 'app' },
    { id: 'app:terminal', nome: 'Terminal do Windows', icone: 'terminal', tipo: 'app' },
    { id: 'app:notepad', nome: 'Bloco de notas', icone: 'file-text', tipo: 'app' },
    { id: 'app:calculadora', nome: 'Calculadora', icone: 'calculator', tipo: 'app' },
    { id: 'app:configuracoes', nome: 'Configurações', icone: 'settings', tipo: 'app' },
  ];

  let estadoServidor = null;
  let acoes = ACOES_FALLBACK.slice();
  let assinaturaAcoes = '';
  let estadoGesto = (window.LCGestos && window.LCGestos.novoEstado()) || {};
  let timer = null;
  let ativo = false;
  let buscando = false;
  let bloqueioAteSoltar = false;
  let holdMs = 450;
  let indiceFoco = 0;

  function esc(s) {
    return String(s == null ? '' : s);
  }

  function nota(msg, tipo) {
    const alvo = $('#holo-resultado');
    if (!alvo) return;
    alvo.textContent = esc(msg);
    alvo.className = 'nota' + (tipo ? ' ' + tipo : '');
  }

  function notaCustom(msg, tipo) {
    const alvo = $('#holo-custom-msg');
    if (!alvo) return;
    alvo.textContent = esc(msg);
    alvo.className = 'nota' + (tipo ? ' ' + tipo : '');
  }

  async function lerJson(r) {
    try {
      return await r.json();
    } catch (_) {
      return {};
    }
  }

  async function api(acao, extra) {
    const corpo = Object.assign({ acao: acao }, extra || {});
    const r = await fetch('/api/celular', { method: 'POST', headers: H(), body: JSON.stringify(corpo) });
    const dados = await lerJson(r);
    if (!r.ok || dados.erro) throw new Error(dados.erro || ('erro ' + r.status));
    return dados;
  }

  function carregarPreferencias() {
    try {
      const salvo = Number(localStorage.getItem('lc.holo.hold'));
      if (Number.isFinite(salvo) && salvo >= 250 && salvo <= 900) holdMs = salvo;
    } catch (_) { /* sem armazenamento: usa o padrão */ }
    const chkGlobal = $('#holo-global');
    if (chkGlobal) chkGlobal.addEventListener('change', () => { if (window.LunderCodeHoloGlobal) window.LunderCodeHoloGlobal.definir(chkGlobal.checked); });
    const chkSis = $('#holo-sistema');
    if (chkSis) chkSis.addEventListener('change', () => {
      if (chkSis.checked && !confirm('A mão vai mover o mouse e clicar no Windows inteiro (inclusive fora da LunderCode). Mover o mouse ao canto superior esquerdo interrompe. Ligar?')) { chkSis.checked = false; return; }
      if (window.LunderCodeHoloGlobal) window.LunderCodeHoloGlobal.sistema(chkSis.checked);
    });
    const slider = $('#holo-hold');
    const saida = $('#holo-hold-saida');
    if (slider) slider.value = String(holdMs);
    if (saida) saida.textContent = holdMs + ' ms';
  }

  function salvarHold() {
    try { localStorage.setItem('lc.holo.hold', String(holdMs)); } catch (_) { /* ignore */ }
  }

  function tipoRotulo(item) {
    if (item.tipo === 'interno') return 'painel interno';
    if (item.custom) return 'atalho personalizado';
    return 'aplicativo do Windows';
  }

  function assinatura(lista) {
    return (lista || []).map((a) => a.id + ':' + a.nome + ':' + a.icone).join('|');
  }

  function renderCartoes() {
    const caixa = $('#holo-cartoes');
    if (!caixa) return;
    const sig = assinatura(acoes);
    if (sig === assinaturaAcoes && caixa.children.length) {
      aplicarFoco(indiceFoco, false);
      return;
    }
    assinaturaAcoes = sig;
    caixa.textContent = '';
    acoes.forEach((item, i) => {
      const b = document.createElement('button');
      b.type = 'button';
      b.className = 'holo-cartao';
      b.dataset.id = item.id;
      b.dataset.indice = String(i);
      b.title = item.nome + ' — ' + tipoRotulo(item);
      const ic = document.createElement('span');
      ic.dataset.ic = item.icone || 'sparkles';
      ic.dataset.tam = '22';
      const nome = document.createElement('span');
      nome.className = 'holo-nome';
      nome.textContent = esc(item.nome);
      const pequeno = document.createElement('small');
      pequeno.textContent = tipoRotulo(item);
      b.appendChild(ic);
      b.appendChild(nome);
      b.appendChild(pequeno);
      b.addEventListener('click', () => executarAcao(item));
      b.addEventListener('mouseenter', () => {
        indiceFoco = i;
        aplicarFoco(i, true);
      });
      caixa.appendChild(b);
    });
    if (window.Icones) window.Icones.hidratar(caixa);
    if (indiceFoco >= acoes.length) indiceFoco = Math.max(0, acoes.length - 1);
    aplicarFoco(indiceFoco, false);
  }

  function aplicarFoco(indice, rolar) {
    const cartoes = $$('#holo-cartoes .holo-cartao');
    if (!cartoes.length) {
      const foco = $('#holo-foco');
      if (foco) foco.textContent = 'Nenhum painel disponível';
      return;
    }
    indiceFoco = Math.max(0, Math.min(cartoes.length - 1, Number(indice) || 0));
    cartoes.forEach((c, i) => c.classList.toggle('focado', i === indiceFoco));
    const item = acoes[indiceFoco];
    const foco = $('#holo-foco');
    if (foco && item) foco.textContent = item.nome + ' · ' + tipoRotulo(item);
    if (rolar) {
      const c = cartoes[indiceFoco];
      if (c && c.scrollIntoView) c.scrollIntoView({ block: 'nearest', inline: 'nearest' });
    }
  }

  function avancar(delta) {
    if (!acoes.length) return;
    indiceFoco = (indiceFoco + delta + acoes.length) % acoes.length;
    estadoGesto = window.LCGestos ? window.LCGestos.cancelar(estadoGesto) : estadoGesto;
    aplicarFoco(indiceFoco, true);
    nota('Painel: ' + acoes[indiceFoco].nome, '');
  }

  function interno(pagina) {
    const botao = $$('#menu nav button').find((b) => b.dataset.pag === pagina);
    if (botao) botao.click();
  }

  async function executarAcao(item, confirmado) {
    if (!item) return;
    if (item.tipo === 'interno') {
      nota('Abrindo ' + item.nome + '…', 'ok');
      interno(item.pagina || item.id.replace('interno:', ''));
      return;
    }
    try {
      const r = await api('executar', { id: item.id, confirmado: !!confirmado });
      if (r.precisa_confirmar) {
        if (window.confirm('Abrir "' + item.nome + '"? Este atalho está marcado como sensível.')) {
          return executarAcao(item, true);
        }
        nota('Ação cancelada.', '');
        return;
      }
      nota('Abrindo ' + item.nome + '…', 'ok');
    } catch (e) {
      nota('Não consegui abrir ' + item.nome + ': ' + e.message, 'erro');
    }
  }

  function renderMao(mao) {
    const caixa = $('#holo-mao');
    const cursor = $('#holo-cursor');
    if (!caixa || !cursor) return;
    const ativa = !!(mao && mao.ativa);
    const pinca = !!(ativa && mao.pinca);
    caixa.classList.toggle('ativa', ativa);
    caixa.classList.toggle('pinca', pinca);
    const b = $('b', caixa);
    const small = $('small', caixa);
    if (b) b.textContent = ativa ? (pinca ? 'Pinça detectada' : 'Mão ativa') : 'Sem sinal da mão';
    if (small) {
      small.textContent = ativa
        ? 'Posição ' + Math.round((mao.x || 0) * 100) + '%, ' + Math.round((mao.y || 0) * 100) + '%'
        : 'Conecte o celular e ative a câmera (frontal).';
    }
    if (!ativa || !mao) {
      cursor.hidden = true;
      return;
    }
    cursor.hidden = false;
    cursor.classList.toggle('pinca', pinca);
    cursor.style.left = Math.round(Math.max(0, Math.min(1, mao.x || 0)) * 1000) / 10 + '%';
    cursor.style.top = Math.round(Math.max(0, Math.min(1, mao.y || 0)) * 1000) / 10 + '%';
  }

  function atualizarProgresso(p) {
    const barra = $('#holo-progresso i');
    if (barra) barra.style.width = Math.round(Math.max(0, Math.min(1, Number(p) || 0)) * 100) + '%';
  }

  function passoGesto(mao) {
    // Com o cursor global ligado, a pinça já clica nos cartões como um dedo na tela: não duplica a ação.
    if (window.LunderCodeHoloGlobal && window.LunderCodeHoloGlobal.ativo()) { renderMao(mao); atualizarProgresso(0); return; }
    if (!window.LCGestos) return;
    if (bloqueioAteSoltar) {
      if (!mao || mao.ativa === false || !mao.pinca) bloqueioAteSoltar = false;
      else {
        renderMao(mao);
        atualizarProgresso(0);
        return;
      }
    }
    const r = window.LCGestos.passo(estadoGesto, mao || { ativa: false }, Date.now(), {
      total: Math.max(1, acoes.length),
      holdMs: holdMs,
    });
    estadoGesto = r.estado;
    renderMao(mao);
    atualizarProgresso(r.progresso || 0);
    if (typeof r.indice === 'number') aplicarFoco(r.indice, false);
    if (r.acao === 'pausado') nota('Mão fora da câmera. Ações pausadas.', '');
    if (r.acao === 'proximo' || r.acao === 'anterior') {
      indiceFoco = r.indice;
      aplicarFoco(indiceFoco, true);
    }
    if (r.acao === 'selecionar') {
      const item = acoes[r.indice];
      bloqueioAteSoltar = true;
      if (item) executarAcao(item);
    }
  }

  function renderDispositivos(dados) {
    const alvo = $('#holo-dispositivos');
    if (!alvo) return;
    const n = Number(dados.dispositivos || 0);
    if (n <= 0) alvo.textContent = 'Nenhum dispositivo conectado.';
    else alvo.textContent = n + (n === 1 ? ' dispositivo autorizado.' : ' dispositivos autorizados.') +
      (dados.conectado ? ' Recebendo gestos.' : ' Sem gestos recentes.');
  }

  function renderObjetos(lista) {
    const alvo = $('#holo-objetos');
    if (!alvo) return;
    const objetos = Array.isArray(lista) ? lista : [];
    if (!objetos.length) {
      alvo.textContent = 'Nenhum objeto enviado nesta sessão.';
      return;
    }
    alvo.textContent = '';
    objetos.forEach((o) => {
      const d = document.createElement('div');
      d.className = 'holo-objeto';
      const b = document.createElement('b');
      b.textContent = esc(o.titulo || 'Objeto');
      const s = document.createElement('small');
      s.textContent = esc(o.texto || 'Aguardando confirmação do celular.');
      d.appendChild(b);
      d.appendChild(s);
      alvo.appendChild(d);
    });
  }

  function renderCustom() {
    const alvo = $('#holo-custom-lista');
    if (!alvo) return;
    const custom = acoes.filter((a) => a.custom);
    if (!custom.length) {
      alvo.textContent = 'Nenhum atalho personalizado.';
      return;
    }
    alvo.textContent = '';
    custom.forEach((item) => {
      const d = document.createElement('div');
      d.className = 'holo-custom-item';
      const ic = document.createElement('span');
      ic.dataset.ic = item.icone || 'app-window';
      ic.dataset.tam = '14';
      const nome = document.createElement('span');
      nome.textContent = esc(item.nome) + (item.sensivel ? ' · confirmação' : '');
      nome.title = item.caminho || '';
      const remover = document.createElement('button');
      remover.type = 'button';
      remover.className = 'hud sec';
      remover.title = 'Remover atalho';
      remover.textContent = '×';
      remover.addEventListener('click', () => removerCustom(item.id));
      d.appendChild(ic);
      d.appendChild(nome);
      d.appendChild(remover);
      alvo.appendChild(d);
    });
    if (window.Icones) window.Icones.hidratar(alvo);
  }

  async function salvarLista(lista) {
    try {
      await api('salvar_acoes', { acoes: lista });
      notaCustom('Atalhos salvos.', 'ok');
      await buscar(true);
    } catch (e) {
      notaCustom('Não salvei: ' + e.message, 'erro');
    }
  }

  async function removerCustom(id) {
    const lista = acoes.filter((a) => a.custom && a.id !== id).map((a) => ({
      id: a.id, nome: a.nome, tipo: a.tipo, caminho: a.caminho,
      args: a.args || [], sensivel: !!a.sensivel,
    }));
    await salvarLista(lista);
  }

  async function adicionarCustom(ev) {
    ev.preventDefault();
    const f = ev.currentTarget;
    const nome = String(f.nome.value || '').trim();
    const caminho = String(f.caminho.value || '').trim();
    if (!nome || !caminho) return notaCustom('Preencha o nome e o caminho.', 'erro');
    const args = String(f.args.value || '').split(/\r?\n/).map((s) => s.trim()).filter(Boolean);
    const tipo = /^(https?:\/\/|ms-settings:|mailto:)/i.test(caminho) ? 'uri' : 'app';
    let id = 'custom:' + nome.toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, '')
      .replace(/[^a-z0-9]+/g, '-').replace(/^-+|-+$/g, '').slice(0, 30);
    if (!id || id === 'custom:') id = 'custom:atalho';
    let n = 2;
    const base = id;
    while (acoes.some((a) => a.id === id)) id = base + '-' + n++;
    const lista = acoes.filter((a) => a.custom).map((a) => ({
      id: a.id, nome: a.nome, tipo: a.tipo, caminho: a.caminho,
      args: a.args || [], sensivel: !!a.sensivel,
    }));
    lista.push({ id: id, nome: nome, tipo: tipo, caminho: caminho, args: args, sensivel: !!f.sensivel.checked });
    const antes = notaCustom;
    try {
      await api('salvar_acoes', { acoes: lista });
      antes('Atalho adicionado.', 'ok');
      f.reset();
      await buscar(true);
    } catch (e) {
      antes('Não adicionei: ' + e.message, 'erro');
    }
  }

  function aplicarEstado(dados) {
    estadoServidor = dados || {};
    const url = $('#holo-url');
    const code = $('#holo-codigo');
    const status = $('#holo-status');
    const conexao = $('#holo-conexao');
    const iniciar = $('#holo-iniciar');
    const parar = $('#holo-parar');
    const aviso = $('#holo-aviso');
    if (url) url.textContent = dados.url || 'Ative a ponte para ver o endereço';
    if (code) {
      code.textContent = dados.codigo || '------';
      code.classList.toggle('expirado', !!dados.codigo && !dados.codigo_valido);
    }
    if (status) {
      status.textContent = dados.ativo ? 'Ponte ativa' : 'Ponte parada';
      status.className = 'holo-selo' + (dados.ativo ? ' ok' : ' apagado');
    }
    if (conexao) {
      conexao.textContent = dados.conectado ? 'Celular conectado' : 'Celular desconectado';
      conexao.className = 'holo-selo' + (dados.conectado ? ' ok' : ' apagado');
    }
    if (iniciar) iniciar.disabled = !!dados.ativo;
    if (parar) parar.disabled = !dados.ativo;
    if (aviso) {
      aviso.textContent = dados.aviso || (dados.ativo && !dados.rede_local
        ? 'Este PC parece estar sem rede local; o celular não vai encontrar este endereço.'
        : '');
      aviso.className = 'nota' + (dados.aviso ? ' erro' : '');
    }
    renderDispositivos(dados);
    if (Array.isArray(dados.acoes) && dados.acoes.length) acoes = dados.acoes.slice();
    renderCartoes();
    renderCustom();
    renderObjetos(dados.objetos);
    passoGesto(dados.mao || null);
  }

  async function buscar(forcar) {
    if (buscando) return;
    buscando = true;
    try {
      const r = await fetch('/api/celular', { headers: H(), cache: 'no-store' });
      const dados = await lerJson(r);
      if (!r.ok) throw new Error(dados.erro || ('erro ' + r.status));
      aplicarEstado(dados);
    } catch (e) {
      const status = $('#holo-status');
      if (status) {
        status.textContent = 'Servidor indisponível';
        status.className = 'holo-selo erro';
      }
      if (forcar) nota('Não consegui falar com o servidor: ' + e.message, 'erro');
      renderCartoes();
      passoGesto(null);
    } finally {
      buscando = false;
    }
  }

  async function iniciarPonte() {
    try {
      nota('Abrindo a ponte local…', '');
      aplicarEstado(await api('iniciar'));
      nota('Ponte ativa. Digite o código no celular.', 'ok');
    } catch (e) {
      nota('Não abri a ponte: ' + e.message, 'erro');
    }
  }

  async function pararPonte() {
    try {
      aplicarEstado(await api('parar'));
      nota('Ponte parada. O PC continua funcionando normalmente.', '');
    } catch (e) {
      nota('Não parei a ponte: ' + e.message, 'erro');
    }
  }

  async function novoCodigo() {
    try {
      const r = await api('codigo');
      aplicarEstado(r.estado || estadoServidor || {});
      nota('Novo código temporário gerado.', 'ok');
    } catch (e) {
      nota('Não gerei outro código: ' + e.message, 'erro');
    }
  }

  function copiarUrl() {
    const texto = (estadoServidor && estadoServidor.url) || '';
    if (!texto) return nota('Ative a ponte primeiro.', 'erro');
    const feito = () => nota('Endereço copiado.', 'ok');
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(texto).then(feito).catch(() => copiarAntigo(texto, feito));
    } else {
      copiarAntigo(texto, feito);
    }
  }

  function copiarAntigo(texto, feito) {
    const t = document.createElement('textarea');
    t.value = texto;
    t.style.position = 'fixed';
    t.style.opacity = '0';
    document.body.appendChild(t);
    t.select();
    try { document.execCommand('copy'); feito(); } catch (_) { nota('Copie manualmente: ' + texto, ''); }
    t.remove();
  }

  async function enviarObjeto() {
    const item = acoes[indiceFoco];
    const titulo = item ? item.nome : 'Cartão LunderCode';
    try {
      await api('transferir', {
        tipo: 'cartao',
        titulo: titulo,
        texto: item ? 'Aberto pelo Modo Holográfico em ' + new Date().toLocaleTimeString('pt-BR') : 'Objeto do PC',
      });
      nota('Cartão enviado para a fila do celular.', 'ok');
      await buscar(true);
    } catch (e) {
      nota('Não enviei o cartão: ' + e.message, 'erro');
    }
  }

  function cancelarInteracao() {
    estadoGesto = window.LCGestos ? window.LCGestos.cancelar(estadoGesto) : estadoGesto;
    bloqueioAteSoltar = true;
    atualizarProgresso(0);
    nota('Seleção cancelada. Solte a pinça para recomeçar.', '');
  }

  function teclado(ev) {
    if (ev.key === 'ArrowLeft') { ev.preventDefault(); avancar(-1); }
    else if (ev.key === 'ArrowRight') { ev.preventDefault(); avancar(1); }
    else if (ev.key === 'Enter' || ev.key === ' ') {
      ev.preventDefault();
      const item = acoes[indiceFoco];
      if (item) executarAcao(item);
    } else if (ev.key === 'Escape') {
      ev.preventDefault();
      cancelarInteracao();
    }
  }

  function ligarEventos() {
    const palco = $('#holo-palco');
    if (palco) {
      palco.addEventListener('keydown', teclado);
      palco.addEventListener('click', () => palco.focus({ preventScroll: true }));
    }
    const anterior = $('#holo-anterior');
    const proximo = $('#holo-proximo');
    if (anterior) anterior.addEventListener('click', () => avancar(-1));
    if (proximo) proximo.addEventListener('click', () => avancar(1));
    const cancelar = $('#holo-cancelar');
    if (cancelar) cancelar.addEventListener('click', cancelarInteracao);
    const iniciar = $('#holo-iniciar');
    if (iniciar) iniciar.addEventListener('click', iniciarPonte);
    const parar = $('#holo-parar');
    if (parar) parar.addEventListener('click', pararPonte);
    const novo = $('#holo-novo-codigo');
    if (novo) novo.addEventListener('click', novoCodigo);
    const copiar = $('#holo-copiar');
    if (copiar) copiar.addEventListener('click', copiarUrl);
    const enviar = $('#holo-enviar');
    if (enviar) enviar.addEventListener('click', enviarObjeto);
    const recarregar = $('#holo-recarregar');
    if (recarregar) recarregar.addEventListener('click', () => buscar(true));
    const form = $('#holo-form-acao');
    if (form) form.addEventListener('submit', adicionarCustom);
    const slider = $('#holo-hold');
    const saida = $('#holo-hold-saida');
    if (slider) {
      slider.addEventListener('input', () => {
        holdMs = Math.max(250, Math.min(900, Number(slider.value) || 450));
        if (saida) saida.textContent = holdMs + ' ms';
        salvarHold();
      });
    }
  }

  function abrir() {
    if (!ativo) {
      ativo = true;
      if (!timer) timer = setInterval(() => { if (ativo) buscar(false); }, 600);
    }
    carregarPreferencias();
    renderCartoes();
    renderCustom();
    buscar(false);
    setTimeout(() => { const p = $('#holo-palco'); if (p) p.focus({ preventScroll: true }); }, 40);
  }

  function sair() {
    ativo = false;
    if (timer) { clearInterval(timer); timer = null; }
  }

  ligarEventos();
  carregarPreferencias();
  renderCartoes();
  renderCustom();

  window.LunderCodeHolo = { abrir: abrir, sair: sair, estado: () => estadoServidor };
})();
