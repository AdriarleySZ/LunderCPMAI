// LunderCode — aba Laboratório: agentes do LunderCode Core, arquivos, testes e pré-visualização real.
// Conversa só com /api/lab/* (o token vem de window.LUNDERCODE, injetado no index.html).
(function () {
  'use strict';

  const $ = (s, r) => (r || document).querySelector(s);
  const $$ = (s, r) => Array.from((r || document).querySelectorAll(s));
  const token = () => (window.LUNDERCODE && window.LUNDERCODE.token) || '';
  const H = () => ({ 'Content-Type': 'application/json', 'X-LunderCode-Token': token() });

  let estado = null;
  let fonte = null;          // EventSource
  let timer = null;
  let iniciado = false;
  let tarefaAberta = '';
  let ultimaRevisao = -1;
  let arquivoAberto = '';
  let intervaloReconexao = null;

  const ROTULOS = {
    aguardando: 'aguardando', planejando: 'planejando', executando: 'executando',
    revisando: 'revisando', concluido: 'concluído', falhou: 'falhou', cancelado: 'cancelado',
    preparando: 'preparando', integrando: 'integrando', verificando: 'verificando',
    revisar: 'revisar', parado: 'parado', interrompido: 'interrompido',
  };

  function esc(s) {
    return String(s == null ? '' : s);
  }

  function el(tag, classe, texto) {
    const e = document.createElement(tag);
    if (classe) e.className = classe;
    if (texto !== undefined) e.textContent = esc(texto);
    return e;
  }

  function dur(seg) {
    const s = Math.max(0, Math.round(Number(seg) || 0));
    if (s < 60) return s + ' s';
    const m = Math.floor(s / 60);
    if (m < 60) return m + ' min ' + (s % 60) + ' s';
    return Math.floor(m / 60) + ' h ' + (m % 60) + ' min';
  }

  async function api(caminho, corpo) {
    const r = await fetch(caminho, {
      method: corpo !== undefined ? 'POST' : 'GET',
      headers: H(),
      body: corpo !== undefined ? JSON.stringify(corpo) : undefined,
    });
    let dados = null;
    try { dados = await r.json(); } catch (e) { dados = null; }
    if (!r.ok) throw new Error((dados && dados.erro) || ('erro ' + r.status));
    return dados;
  }

  function avisar(msg, ms) {
    const t = $('#toast');
    if (!t) return;
    t.textContent = msg;
    t.hidden = false;
    clearTimeout(avisar.t);
    avisar.t = setTimeout(() => { t.hidden = true; }, ms || 4200);
  }

  // ---------- conexão ----------

  function abrir() {
    iniciado = true;
    carregar();          // uma leitura imediata, mesmo antes do SSE
    if (fonte || timer) return;
    conectar();
  }

  function conectar() {
    if (typeof EventSource === 'undefined') { iniciarPolling(); return; }
    try {
      fonte = new EventSource('/api/lab/eventos?t=' + encodeURIComponent(token()));
      fonte.addEventListener('estado', (ev) => {
        try {
          estado = JSON.parse(ev.data);
          render();
        } catch (e) { /* evento quebrado: ignora */ }
      });
      fonte.onerror = () => {
        if (fonte) { fonte.close(); fonte = null; }
        iniciarPolling();
      };
    } catch (e) {
      iniciarPolling();
    }
  }

  function iniciarPolling() {
    if (timer) return;
    timer = setInterval(carregar, 3000);
  }

  function pararPolling() {
    if (timer) { clearInterval(timer); timer = null; }
  }

  async function carregar() {
    try {
      estado = await api('/api/lab/estado');
      render();
    } catch (e) {
      const alvo = $('#lab-status');
      if (alvo) alvo.textContent = 'Sem resposta do servidor da LunderCode: ' + e.message;
    }
  }

  // ---------- render ----------

  function render() {
    if (!estado) return;
    renderStatus();
    renderTarefas();
    renderEsquadrao();
    renderPermissoes();
    renderArquivos();
    renderCheckpoints();
    renderTestes();
    renderPreview();
    renderEventos();
    const abertas = (estado.tarefas || []).filter((t) => ['planejando', 'executando', 'revisando', 'aguardando'].indexOf(t.estado) >= 0).length;
    const badge = $('#badge-lab');
    if (badge) badge.textContent = abertas ? String(abertas) : '';
  }

  function renderStatus() {
    const alvo = $('#lab-status');
    if (!alvo) return;
    alvo.textContent = '';
    const oc = estado.core || {};
    const ok = !!oc.ok;
    const p = el('span', 'lab-estado ' + (ok ? 'concluido' : 'falhou'),
      ok ? 'LunderCode Core conectado diretamente ao 9Router' : '9Router indisponível');
    alvo.appendChild(p);
    alvo.appendChild(el('span', '', ok
      ? ('motor nativo · ' + (oc.provedores || []).join(', ') + ' · ' + (oc.agentes || []).join(', '))
      : (oc.erro || 'sem conexão')));
    if (ok && oc.router9_injetado === false) {
      const avisoR9 = el('span', 'lab-estado falhou', 'O 9Router não está conectado. Inicie-o no Termux e confira a chave/modelo em Ajustes.');
      alvo.appendChild(avisoR9);
    }
    const ws = $('#lab-workspace');
    if (ws) { ws.textContent = (estado.workspace || '—'); ws.title = estado.workspace || ''; }
    $('#lab-op-iniciar').disabled = true;
    $('#lab-op-parar').disabled = true;
    const form = $('#lab-form');
    $$('button, textarea, input', form).forEach((b) => { b.disabled = !ok; });
    $('#lab-op-verificar').disabled = false;
  }

  function chip(estadoNome) {
    return el('span', 'lab-estado ' + estadoNome, ROTULOS[estadoNome] || estadoNome);
  }

  function renderTarefas() {
    const alvo = $('#lab-tarefas');
    if (!alvo) return;
    const tarefas = (estado.tarefas || []).slice(0, 5);
    alvo.textContent = '';
    if (!tarefas.length) {
      alvo.appendChild(el('p', 'lab-vazio', 'Nenhuma tarefa ainda. Descreva o que precisa e inicie.'));
      $('#lab-cancelar').hidden = true;
      return;
    }
    const emAndamento = tarefas.find((t) => ['aguardando', 'planejando', 'executando', 'revisando'].indexOf(t.estado) >= 0);
    $('#lab-cancelar').hidden = !emAndamento;
    $('#lab-cancelar').dataset.id = emAndamento ? emAndamento.id : '';
    $('#lab-resumo').textContent = emAndamento
      ? ('Tarefa ' + emAndamento.id + ': ' + emAndamento.concluidos + '/' + emAndamento.total + ' papéis concluídos · ' + dur(emAndamento.duracao_s))
      : (tarefas[0] ? ('Última: ' + tarefas[0].id + ' · ' + (ROTULOS[tarefas[0].estado] || tarefas[0].estado)) : '');

    tarefas.forEach((t) => {
      const caixa = el('div', 'lab-tarefa');
      const cab = el('header');
      cab.appendChild(el('h4', '', 'Tarefa ' + t.id));
      cab.appendChild(chip(t.estado));
      cab.appendChild(el('span', 'nota', t.concluidos + '/' + t.total + ' papéis · ' + dur(t.duracao_s)));
      caixa.appendChild(cab);
      caixa.appendChild(el('p', 'lab-objetivo', t.objetivo));
      if (t.retomavel) {
        const retomar = el('button', 'hud', 'Retomar tarefa');
        retomar.type = 'button';
        retomar.addEventListener('click', () => acao('Não consegui retomar a tarefa', async () => {
          await api('/api/core/resume', { id: t.id });
          avisar('Retomada solicitada para a tarefa ' + t.id + '.');
          carregar();
        }));
        caixa.appendChild(retomar);
      }
      if (t.modo) caixa.appendChild(el('p', 'nota', 'Coordenador: ' + t.modo + (t.motivo_modo ? ' — ' + t.motivo_modo : '')));
      if (t.erro) caixa.appendChild(el('p', 'nota', 'Erro: ' + t.erro));
      if (t.permissao) {
        const pedido=el('div','lab-permissao');
        pedido.appendChild(el('b','','Autorização necessária para instalar dependências'));
        pedido.appendChild(el('pre','lab-log',t.permissao.comando || 'comando de instalação'));
        pedido.appendChild(el('p','nota','A instalação pode executar scripts de terceiros e alterar dependências. Autorize somente se confiar no pacote e no projeto.'));
        const permitir=el('button','hud forte','Autorizar uma vez'); permitir.type='button';
        permitir.addEventListener('click',()=>acao('Não consegui autorizar',async()=>{await api('/api/core/approve',{id:t.id,approval_id:t.permissao.id,approved:true});avisar('Autorização enviada ao agente.');}));
        const negar=el('button','hud perigo','Recusar'); negar.type='button';
        negar.addEventListener('click',()=>acao('Não consegui recusar',async()=>{await api('/api/core/approve',{id:t.id,approval_id:t.permissao.id,approved:false});avisar('Instalação recusada.');}));
        pedido.appendChild(permitir); pedido.appendChild(negar); caixa.appendChild(pedido);
      }
      if (t.arquivos && t.arquivos.length) {
        caixa.appendChild(el('p', 'nota', 'Arquivos modificados: ' + t.arquivos.join(', ')));
        const acoesRevisao = el('div', 'linha');
        const verDiff = el('button', 'hud', 'Ver diff'); verDiff.type='button';
        verDiff.addEventListener('click', async () => {
          try {
            const r=await api('/api/core/diff',{id:t.id});
            const det=el('details'); det.open=true; det.appendChild(el('summary','','Diferenças do workspace'));
            (r.files||[]).forEach((f)=>{det.appendChild(el('b','',f.path));det.appendChild(el('pre','lab-log',f.diff||'(sem diferenças de texto)'));});
            caixa.appendChild(det);
          } catch(e) { avisar('Não consegui gerar o diff: '+e.message); }
        });
        acoesRevisao.appendChild(verDiff);
        if (!t.revisado && t.estado==='revisar') {
          const manter=el('button','hud forte','Manter alterações'); manter.type='button';
          manter.addEventListener('click',()=>acao('Não consegui confirmar as alterações',async()=>{await api('/api/core/accept',{id:t.id});avisar('Alterações mantidas no workspace.');}));
          const reverter=el('button','hud perigo','Reverter alterações'); reverter.type='button';
          reverter.addEventListener('click',()=>{if(window.confirm('Reverter todos os arquivos alterados por esta tarefa?')) acao('Não consegui reverter',async()=>{await api('/api/core/rollback',{id:t.id});avisar('Alterações revertidas.');});});
          acoesRevisao.appendChild(manter); acoesRevisao.appendChild(reverter);
        } else if (t.revisado) acoesRevisao.appendChild(el('span','nota','Alterações revisadas'));
        caixa.appendChild(acoesRevisao);
      }

      const grade = el('div', 'lab-agentes-grade');
      (t.papeis || []).forEach((p) => {
        const card = el('div', 'lab-agente');
        const h = el('header');
        h.appendChild(el('span', 'lab-papel-nome', p.nome));
        h.appendChild(chip(p.estado));
        card.appendChild(h);
        card.appendChild(el('div', 'lab-meta', p.escopo + (p.duracao_s ? ' · ' + dur(p.duracao_s) : '')));
        if (p.sessao) card.appendChild(el('div', 'lab-meta', 'sessão ' + p.sessao.slice(0, 12)));
        if (p.ferramentas && p.ferramentas.length) card.appendChild(el('div', 'lab-meta', 'ferramentas: ' + p.ferramentas.slice(-4).join(', ')));
        if (p.arquivos && p.arquivos.length) card.appendChild(el('div', 'lab-meta', 'arquivos: ' + p.arquivos.slice(-3).join(', ')));
        if (p.erro) card.appendChild(el('div', 'lab-meta', '⚠ ' + p.erro));
        if (p.resultado) {
          const det = el('details');
          det.appendChild(el('summary', '', 'ver resposta'));
          det.appendChild(el('pre', 'lab-log', p.resultado));
          card.appendChild(det);
        }
        grade.appendChild(card);
      });
      caixa.appendChild(grade);
      if (t.resumo_final) {
        const det = el('details');
        det.appendChild(el('summary', '', 'Resumo da integração'));
        det.appendChild(el('pre', 'lab-log', t.resumo_final));
        caixa.appendChild(det);
      }
      alvo.appendChild(caixa);
    });
  }

  function renderEsquadrao() {
    const alvo = $('#lab-esq-lista');
    const resumo = $('#lab-esq-resumo');
    const esq = estado.esquadrao || {};
    const iniciar = $('#lab-esq-iniciar');
    const parar = $('#lab-esq-parar');
    const pastaEntrega = $('#lab-esq-pasta');
    const pacote = $('#lab-esq-pacote');
    const pacoteInfo = $('#lab-esq-pacote-info');
    if (!alvo) return;
    const ativo = !!esq.ativo;
    const t = esq.trabalho;
    if (iniciar) iniciar.disabled = !esq.ok || ativo;
    if (parar) parar.disabled = !ativo;

    if (pastaEntrega) {
      pastaEntrega.disabled = !t || ativo || ['concluido', 'revisar'].indexOf(t.estado) < 0;
    }
    if (pacote) {
      pacote.disabled = !t || ativo || ['concluido', 'revisar'].indexOf(t.estado) < 0;
    }
    if (pacoteInfo) {
      if (!t) {
        pacoteInfo.textContent = '';
      } else if (t.pacote) {
        const p = t.pacote;
        const mb = p.bytes >= 1048576
          ? (p.bytes / 1048576).toFixed(1) + ' MB'
          : Math.max(1, Math.round(p.bytes / 1024)) + ' KB';
        const tipo = p.formato === 'pasta' ? 'Pasta de entrega' : 'Zip final';
        pacoteInfo.textContent = tipo + ': ' + p.caminho + ' · ' + p.arquivos +
          ' arquivo(s)' + (p.extras ? ' + ' + p.extras + ' extra(s)' : '') + ' · ' + mb +
          (p.sha256 ? ' · SHA-256 ' + p.sha256.slice(0, 16) + '…' : '') +
          (p.ignorados ? ' · ' + p.ignorados + ' item(ns) ignorado(s)' : '') +
          (p.teste_ok ? '' : ' · atenção: a verificação final não passou') +
          (p.relatorio ? ' · relatório: ' + p.relatorio : '');
      } else {
        pacoteInfo.textContent = 'Entrega final ainda não gerada. A pasta do workspace acima já contém os arquivos.';
      }
    }
    if (resumo) {
      resumo.textContent = !esq.ok
        ? (esq.erro || 'LunderCode Core não encontrado.')
        : (!esq.terminal_ok ? (esq.terminal_erro || 'terminal completo indisponível')
          : (ativo ? 'Rodando agora — acompanhe os terminais na aba Terminal.' : 'Pronto para abrir terminais.'));
    }
    alvo.textContent = '';
    if (!t) {
      alvo.appendChild(el('p', 'lab-vazio', 'Nenhum esquadrão iniciado. Cada linha vira um terminal LunderCode Core independente.'));
      return;
    }
    const caixa = el('div', 'lab-tarefa');
    const cab = el('header');
    cab.appendChild(el('h4', '', 'Esquadrão ' + t.id));
    cab.appendChild(chip(t.estado));
    cab.appendChild(el('span', 'nota', t.concluidas + '/' + t.total + ' tarefas · ' + dur(t.duracao_s)));
    caixa.appendChild(cab);
    caixa.appendChild(el('p', 'lab-objetivo', t.objetivo));
    if (t.erro) caixa.appendChild(el('p', 'nota', 'Aviso: ' + t.erro));

    const grade = el('div', 'lab-agentes-grade');
    (t.tarefas || []).forEach((tr) => {
      const card = el('div', 'lab-agente');
      const h = el('header');
      h.appendChild(el('span', 'lab-papel-nome', tr.titulo));
      h.appendChild(chip(tr.estado));
      card.appendChild(h);
      card.appendChild(el('div', 'lab-meta', tr.texto));
      card.appendChild(el('div', 'lab-meta',
        (tr.terminal_id ? 'terminal ' + tr.terminal_id : 'sem terminal') +
        (tr.codigo == null ? '' : ' · código ' + tr.codigo) +
        (tr.duracao_s ? ' · ' + dur(tr.duracao_s) : '')));
      if (tr.erro) card.appendChild(el('div', 'lab-meta', '⚠ ' + tr.erro));
      if (tr.log) {
        const det = el('details');
        det.appendChild(el('summary', '', 'ver saída do terminal'));
        det.appendChild(el('pre', 'lab-log', tr.log));
        card.appendChild(det);
      }
      grade.appendChild(card);
    });
    caixa.appendChild(grade);

    if (t.integrador) {
      const det = el('details');
      det.appendChild(el('summary', '', 'Integrador: ' + (ROTULOS[t.integrador.estado] || t.integrador.estado)));
      if (t.integrador.log) det.appendChild(el('pre', 'lab-log', t.integrador.log));
      caixa.appendChild(det);
    }
    if (t.teste) {
      const teste = t.teste;
      const p = el('p', 'nota', teste.executado
        ? ('Verificação final: ' + (teste.comando || '') + ' · ' +
           (teste.ok ? 'passou' : 'falhou') +
           (teste.total != null ? ' · ' + teste.total + ' testes' : '') +
           (teste.falhas ? ' · ' + teste.falhas + ' falha(s)' : ''))
        : ('Verificação final não executada: ' + (teste.erro || 'sem comando')));
      caixa.appendChild(p);
      if (teste.log) {
        const det = el('details');
        det.appendChild(el('summary', '', 'log da verificação final'));
        det.appendChild(el('pre', 'lab-log', teste.log));
        caixa.appendChild(det);
      }
    }
    alvo.appendChild(caixa);
  }

  function renderPermissoes() {
    const caixa = $('#lab-permissoes');
    const lista = $('#lab-perm-lista');
    if (!caixa || !lista) return;
    const pendentes = [];
    (estado.tarefas || []).forEach((t) => (t.permissoes || []).forEach((p) => pendentes.push({ tarefa: t.id, p })));
    caixa.hidden = pendentes.length === 0;
    lista.textContent = '';
    pendentes.forEach(({ tarefa, p: perm }) => {
      const bloco = el('div', 'lab-perm');
      bloco.appendChild(el('p', '', perm.titulo || 'O LunderCode Core pede autorização'));
      bloco.appendChild(el('p', 'nota', (perm.papel || '?') + ' · ' + (perm.tipo || '') + ' · tarefa ' + tarefa));
      if (perm.detalhe) bloco.appendChild(el('pre', 'lab-log', perm.detalhe));
      const linha = el('div', 'linha');
      [['uma', 'Permitir esta vez'], ['sempre', 'Permitir sempre'], ['nao', 'Negar']].forEach(([valor, texto]) => {
        const b = el('button', 'hud' + (valor === 'nao' ? ' perigo' : ' forte'), texto);
        b.type = 'button';
        b.addEventListener('click', async () => {
          b.disabled = true;
          try {
            await api('/api/lab/permissao', { id: tarefa, permissao: perm.id, resposta: valor });
            avisar('Decisão registrada.');
            carregar();
          } catch (e) { avisar('Não consegui responder: ' + e.message); b.disabled = false; }
        });
        linha.appendChild(b);
      });
      bloco.appendChild(linha);
      lista.appendChild(bloco);
    });
  }

  function renderArquivos() {
    const alvo = $('#lab-arquivos-lista');
    if (!alvo) return;
    const arqs = estado.arquivos || {};
    const fonte = $('#lab-arquivos-fonte');
    if (fonte) {
      fonte.textContent = arqs.fonte === 'git' ? ('git · ' + (arqs.total || 0) + ' arquivo(s)') :
        arqs.fonte === 'checkpoint' ? ('desde o checkpoint · ' + (arqs.total || 0)) :
          (arqs.aviso || 'sem alterações rastreadas');
    }
    alvo.textContent = '';
    const lista = arqs.lista || [];
    if (!lista.length) { alvo.appendChild(el('p', 'lab-vazio', arqs.aviso || 'Nenhum arquivo alterado.')); return; }
    lista.forEach((item) => {
      const b = el('button', 'lab-linha');
      b.type = 'button';
      b.appendChild(el('span', 'lab-tag ' + item.estado, item.estado));
      b.appendChild(el('span', 'lab-caminho', item.caminho));
      b.addEventListener('click', () => mostrarDiff(item.caminho));
      alvo.appendChild(b);
    });
  }

  async function mostrarDiff(caminho) {
    const alvo = $('#lab-diff');
    if (!alvo) return;
    arquivoAberto = caminho;
    alvo.hidden = false;
    alvo.textContent = 'Carregando…';
    try {
      const r = await api('/api/lab/diff', { caminho });
      alvo.textContent = r.diff || '(sem diferenças)';
    } catch (e) {
      alvo.textContent = 'Não consegui abrir o diff: ' + e.message;
    }
  }

  function renderCheckpoints() {
    const alvo = $('#lab-checkpoints');
    if (!alvo) return;
    alvo.textContent = '';
    const lista = estado.checkpoints || [];
    if (!lista.length) { alvo.appendChild(el('p', 'lab-vazio', 'Nenhum checkpoint ainda.')); return; }
    lista.forEach((cp) => {
      const linha = el('div', 'lab-linha');
      linha.appendChild(el('span', 'lab-caminho', new Date((cp.criado || 0) * 1000).toLocaleString('pt-BR') + ' · ' + cp.id));
      linha.appendChild(el('span', 'lab-tag', (cp.arquivos || 0) + ' arq.'));
      const abrir = el('button', 'hud sec', 'Restaurar');
      abrir.type = 'button';
      abrir.addEventListener('click', async () => {
        const ok = window.confirm('Restaurar o checkpoint ' + cp.id + '?\n\nIsso sobrescreve arquivos do workspace. A LunderCode cria um checkpoint do estado atual antes de restaurar.');
        if (!ok) return;
        try {
          const r = await api('/api/lab/restaurar', { id: cp.id, confirmar: true });
          avisar(r.restaurados + ' arquivo(s) restaurado(s).');
          carregar();
        } catch (e) { avisar('Falha ao restaurar: ' + e.message); }
      });
      linha.appendChild(abrir);
      alvo.appendChild(linha);
    });
  }

  function renderTestes() {
    const alvo = $('#lab-testes-resumo');
    if (!alvo) return;
    const t = estado.testes;
    alvo.textContent = '';
    if (!t) {
      alvo.appendChild(el('p', 'lab-vazio', 'Ainda não executados nesta sessão.'));
    } else {
      const bloco = (valor, rotulo, classe) => {
        const d = el('div', '');
        d.appendChild(el('span', 'lab-num ' + classe, valor == null ? '—' : String(valor)));
        d.appendChild(el('span', 'nota', rotulo));
        return d;
      };
      alvo.appendChild(bloco(t.aprovados, 'aprovados', 'ok'));
      alvo.appendChild(bloco(t.falhas, 'reprovados', t.falhas ? 'ruim' : 'neutro'));
      alvo.appendChild(bloco(t.ignorados, 'ignorados', 'neutro'));
      alvo.appendChild(bloco(t.executado ? t.total : 0, 'total', 'neutro'));
      alvo.appendChild(el('span', 'nota', (t.quando ? new Date(t.quando * 1000).toLocaleString('pt-BR') : '') + (t.duracao_s ? ' · ' + dur(t.duracao_s) : '')));
    }
    const cmd = $('#lab-comando-testes');
    if (cmd) cmd.textContent = estado.comando_testes || 'sem comando detectado';
    const log = $('#lab-testes-log');
    if (log) {
      log.hidden = !(t && t.log);
      if (t && t.log) log.textContent = t.log;
    }
  }

  function renderPreview() {
    const pv = estado.preview || {};
    const status = $('#lab-pv-estado');
    if (status) {
      status.textContent = pv.estado === 'rodando'
        ? ('Rodando em ' + pv.url + ' · ' + dur(pv.duracao_s) + (pv.tipo ? ' · ' + pv.tipo : ''))
        : pv.estado === 'iniciando'
          ? ('Iniciando o servidor de verdade…' + (pv.tipo ? ' · ' + pv.tipo : '') + (pv.url ? ' · ' + pv.url : ''))
          : pv.estado === 'erro' ? ('Erro: ' + (pv.erro || 'o servidor encerrou'))
            : ('Parada' + (pv.pasta ? ' · ' + pv.pasta : '') + (pv.erro ? ' · ' + pv.erro : ''));
    }
    const frame = $('#lab-pv-frame');
    const vazio = $('#lab-pv-vazio');
    const externo = $('#lab-pv-externo');
    const log = $('#lab-pv-log');
    if (frame) {
      const ativo = pv.estado === 'rodando' && pv.url;
      frame.hidden = !ativo;
      if (vazio) {
        vazio.hidden = !!ativo;
        vazio.textContent = pv.estado === 'iniciando'
          ? 'O servidor ainda está subindo. A página aparece automaticamente quando responder.'
          : 'A pré-visualização mostra o projeto rodando de verdade.';
      }
      if (ativo) {
        if (ultimaRevisao !== pv.revisao || !frame.src) {
          const sep = pv.url.indexOf('?') >= 0 ? '&' : '?';
          frame.src = pv.url + sep + 'lundercode_r=' + encodeURIComponent(pv.revisao || 0);
          ultimaRevisao = pv.revisao;
        }
      } else {
        frame.removeAttribute('src');
        ultimaRevisao = -1;
      }
    }
    if (externo) {
      externo.hidden = !(pv.estado === 'rodando' && pv.url);
      if (pv.url) externo.href = pv.url;
    }
    if (log) {
      const linhas = pv.logs || [];
      log.hidden = !linhas.length;
      if (linhas.length) { log.textContent = linhas.join('\n'); log.scrollTop = log.scrollHeight; }
    }
    $('#lab-pv-iniciar').disabled = pv.estado === 'rodando' || pv.estado === 'iniciando';
    $('#lab-pv-reiniciar').disabled = !pv.pasta;
    $('#lab-pv-parar').disabled = pv.estado === 'parado' || pv.estado === 'erro';
  }

  function renderEventos() {
    const alvo = $('#lab-eventos');
    if (!alvo) return;
    alvo.textContent = '';
    const lista = (estado.eventos || []).slice(-60).reverse();
    if (!lista.length) { alvo.appendChild(el('p', 'lab-vazio', 'Sem eventos.')); return; }
    lista.forEach((ev) => {
      const linha = el('div', 'lab-evento');
      linha.appendChild(el('time', '', new Date((ev.t || 0) * 1000).toLocaleTimeString('pt-BR')));
      linha.appendChild(el('span', 'tipo ' + (ev.tipo || ''), (ev.tipo || 'evento')));
      linha.appendChild(el('span', '', ev.texto || ''));
      alvo.appendChild(linha);
    });
  }

  // ---------- chat do Laboratório (LunderCode Core) ----------

  const chatLab = [];
  const conversaChatLab = 'lab-' + Math.random().toString(36).slice(2) + Date.now().toString(36);

  function renderChatLab() {
    const alvo = $('#lab-chat-msgs');
    if (!alvo) return;
    alvo.textContent = '';
    if (!chatLab.length) {
      alvo.appendChild(el('p', 'lab-vazio', 'Pergunte alguma coisa sobre o projeto, por exemplo: “o que falta para os testes passarem?”.'));
      return;
    }
    chatLab.forEach((m) => {
      const bloco = el('div', 'lab-chat-msg ' + m.role);
      bloco.appendChild(el('div', 'lab-chat-autor', m.role === 'user' ? 'Você' : 'LunderCode Core'));
      bloco.appendChild(el('div', 'lab-chat-texto', m.content || (m.carregando ? '…' : '')));
      if (m.erro) bloco.classList.add('erro');
      alvo.appendChild(bloco);
    });
    alvo.scrollTop = alvo.scrollHeight;
  }

  async function enviarChatLab(texto) {
    texto = (texto || '').trim();
    if (!texto) return;
    const botao = $('#lab-chat-enviar');
    if (botao) botao.disabled = true;
    chatLab.push({ role: 'user', content: texto });
    const resp = { role: 'assistant', content: '', carregando: true };
    chatLab.push(resp);
    renderChatLab();
    const mensagens = chatLab.slice(0, -1).map((m) => ({ role: m.role, content: m.content }));
    try {
      const r = await fetch('/api/chat', {
        method: 'POST', headers: H(),
        body: JSON.stringify({ mensagens, motor: 'core', conversa_id: conversaChatLab, modo_codigo: true }),
      });
      if (!r.ok || !r.body) throw new Error('servidor respondeu ' + r.status);
      const leitor = r.body.getReader();
      const dec = new TextDecoder();
      let buffer = '';
      while (true) {
        const { value, done } = await leitor.read();
        if (done) break;
        buffer += dec.decode(value, { stream: true });
        let corte;
        while ((corte = buffer.indexOf('\n\n')) >= 0) {
          const bloco = buffer.slice(0, corte);
          buffer = buffer.slice(corte + 2);
          let evento = 'message', dados = '';
          bloco.split(/\r?\n/).forEach((linha) => {
            if (linha.startsWith('event:')) evento = linha.slice(6).trim();
            else if (linha.startsWith('data:')) dados += linha.slice(5).trim();
          });
          if (!dados) continue;
          let d = {};
          try { d = JSON.parse(dados); } catch (e) { continue; }
          if (evento === 'texto') { resp.content += d.t || ''; resp.carregando = false; renderChatLab(); }
          else if (evento === 'aviso') { resp.content += (resp.content ? '\n\n' : '') + 'ℹ ' + (d.msg || ''); renderChatLab(); }
          else if (evento === 'erro') { resp.erro = true; resp.content += (resp.content ? '\n\n' : '') + '⚠ ' + (d.msg || 'erro'); renderChatLab(); }
        }
      }
      if (!resp.content) resp.content = 'O O Core terminou sem texto de resposta.';
    } catch (e) {
      resp.erro = true;
      resp.content = 'Não consegui falar com o LunderCode Core: ' + e.message;
    } finally {
      resp.carregando = false;
      renderChatLab();
      if (botao) botao.disabled = false;
    }
  }

  // ---------- ações ----------

  async function acao(rotulo, fn) {
    try {
      await fn();
      await carregar();
    } catch (e) {
      avisar(rotulo + ': ' + e.message, 6000);
    }
  }

  function papeisMarcados() {
    if ($('#lab-papeis-auto').checked) return null;
    return $$('#lab-form .lab-papeis input:checked').map((i) => i.value);
  }

  function ligarControles() {
    const atualizarPapeis = () => {
      $('#lab-papeis-campo').disabled = $('#lab-papeis-auto').checked;
    };
    $('#lab-papeis-auto').addEventListener('change', atualizarPapeis);
    atualizarPapeis();
    $('#lab-form').addEventListener('submit', (ev) => {
      ev.preventDefault();
      const objetivo = $('#lab-objetivo').value.trim();
      if (objetivo.length < 8) { avisar('Descreva a tarefa com um pouco mais de detalhe.'); return; }
      const papeis = papeisMarcados();
      if (papeis && !papeis.length) { avisar('Escolha pelo menos um papel.'); return; }
      acao('Não consegui iniciar', async () => {
        const t = await api('/api/core/start', {
          objetivo, papeis, modo: $('#lab-modo').value,
        });
        tarefaAberta = t.id;
        avisar('Tarefa ' + t.id + ' iniciada pelo LunderCode Core.');
      });
    });
    $('#lab-cancelar').addEventListener('click', (ev) => {
      const id = ev.currentTarget.dataset.id;
      if (!id) return;
      if (!window.confirm('Cancelar a tarefa ' + id + '? O agente e seus processos serão interrompidos.')) return;
      acao('Não consegui cancelar', () => api('/api/core/cancel', { id }));
    });
    $('#lab-esq-iniciar').addEventListener('click', () => {
      const tarefas = $('#lab-esq-tarefas').value.split(/\r?\n/).map((x) => x.trim()).filter(Boolean);
      if (!tarefas.length) { avisar('Escreva pelo menos uma tarefa, uma por linha.'); return; }
      const objetivo = ($('#lab-objetivo').value || '').trim() || tarefas.join('; ');
      if (objetivo.length < 8) { avisar('Descreva o objetivo com um pouco mais de detalhe.'); return; }
      if (tarefas.length > 6) { avisar('Use no máximo 6 tarefas.'); return; }
      if (!window.confirm('Iniciar ' + tarefas.length + ' trabalhador(es) do Core em sequência? Eles podem alterar arquivos do projeto.')) return;
      acao('Não consegui abrir o esquadrão', async () => {
        const r = await api('/api/lab/esquadrao', {
          acao: 'iniciar', objetivo, tarefas, tentativas: 1,
          modelo: $('#lab-esq-modelo').value.trim(),
          comando_final: $('#lab-esq-comando').value.trim(),
        });
        avisar('Esquadrão ' + r.id + ' iniciado com ' + r.total + ' tarefa(s).');
      });
    });
    $('#lab-esq-parar').addEventListener('click', () => {
      if (!window.confirm('Parar o Esquadrão e cancelar o trabalhador atual?')) return;
      acao('Não consegui parar o esquadrão', () => api('/api/lab/esquadrao', { acao: 'parar' }));
    });
    $('#lab-esq-pasta').addEventListener('click', () => {
      if (!window.confirm('Copiar o workspace para uma pasta de entrega agora? Ela inclui o projeto, o relatório do esquadrão e os logs; .lundercode, dependências e credenciais ficam de fora.')) return;
      acao('Não consegui gerar a pasta de entrega', async () => {
        const r = await api('/api/lab/esquadrao', { acao: 'empacotar', formato: 'pasta' });
        avisar('Pasta criada: ' + r.caminho + ' (' + r.arquivos + ' arquivo(s), ' +
          r.bytes + ' bytes).', 8000);
      });
    });
    $('#lab-esq-pacote').addEventListener('click', () => {
      if (!window.confirm('Gerar o zip final do workspace agora? Ele inclui o projeto, o relatório do esquadrão e os logs; .lundercode, dependências e credenciais ficam de fora.')) return;
      acao('Não consegui gerar o zip final', async () => {
        const r = await api('/api/lab/esquadrao', { acao: 'empacotar', formato: 'zip' });
        avisar('Zip criado: ' + r.caminho + ' (' + r.arquivos + ' arquivo(s), ' +
          r.bytes + ' bytes).', 8000);
      });
    });
    $('#lab-op-iniciar').addEventListener('click', () => carregar());
    $('#lab-op-verificar').addEventListener('click', () => carregar());
    $('#lab-op-parar').addEventListener('click', () => carregar());
    $('#lab-trocar-pasta').addEventListener('click', () => {
      const atual = (estado && estado.workspace) || '';
      const nova = window.prompt('Pasta do workspace (caminho completo):', atual);
      if (!nova) return;
      acao('Não consegui trocar a pasta', () => api('/api/lab/workspace', { pasta: nova }));
    });
    $('#lab-atualizar-arquivos').addEventListener('click', () => carregar());
    $('#lab-checkpoint').addEventListener('click', () => {
      const msg = window.prompt('Nome do checkpoint (opcional):', 'antes de mudanças');
      if (msg === null) return;
      acao('Não consegui criar o checkpoint', async () => {
        const r = await api('/api/lab/checkpoint', { mensagem: msg });
        avisar('Checkpoint ' + r.id + ' criado (' + r.arquivos + ' arquivos).');
      });
    });
    $('#lab-rodar-testes').addEventListener('click', () => acao('Não consegui rodar os testes', async () => {
      const r = await api('/api/lab/testes', {});
      avisar(r.ok ? 'Testes passaram.' : 'Testes falharam — veja o log.', 5000);
    }));
    $('#lab-pv-iniciar').addEventListener('click', () => acao('Não consegui iniciar a pré-visualização',
      () => api('/api/lab/preview', { acao: 'iniciar' })));
    $('#lab-pv-reiniciar').addEventListener('click', () => acao('Não consegui reiniciar',
      () => api('/api/lab/preview', { acao: 'reiniciar' })));
    $('#lab-pv-parar').addEventListener('click', () => acao('Não consegui parar',
      () => api('/api/lab/preview', { acao: 'parar' })));
    const formChat = $('#lab-chat-form');
    if (formChat) formChat.addEventListener('submit', (ev) => {
      ev.preventDefault();
      const campo = $('#lab-chat-texto');
      const texto = campo ? campo.value : '';
      if (campo) campo.value = '';
      enviarChatLab(texto);
    });
    const campoChat = $('#lab-chat-texto');
    if (campoChat) campoChat.addEventListener('keydown', (ev) => {
      if (ev.key === 'Enter' && !ev.shiftKey) { ev.preventDefault(); if (formChat) formChat.requestSubmit(); }
    });
  }

  window.LunderCodeLab = { abrir, carregar };

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', ligarControles);
  } else {
    ligarControles();
  }

  // desliga o SSE quando a página é fechada
  window.addEventListener('beforeunload', () => {
    if (fonte) fonte.close();
    pararPolling();
  });
})();
