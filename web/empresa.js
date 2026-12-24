/* Aba Empresa: escritório virtual + RH de modelos, dirigida por eventos reais do servidor.
   Tudo que aparece aqui veio de /api/empresa/* — nenhum personagem "trabalha" de mentira. */
(function () {
  'use strict';
  const $ = (s) => document.querySelector(s);
  const token = () => (window.LUNDERCODE && window.LUNDERCODE.token) || '';
  const H = () => ({ 'Content-Type': 'application/json', 'X-LunderCode-Token': token() });

  let estado = null;
  let fonte = null;
  let timer = null;
  let desde = 0;
  let atualizandoCatalogo = false;

  function esc(s) {
    return String(s == null ? '' : s).replace(/&/g, '&amp;').replace(/</g, '&lt;')
      .replace(/>/g, '&gt;').replace(/"/g, '&quot;');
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

  function acao(erro, fn) {
    return async (...a) => { try { await fn(...a); } catch (e) { avisar(erro + ': ' + e.message); } };
  }

  const hora = (t) => (t ? new Date(t * 1000).toLocaleTimeString('pt-BR') : '');

  // ---------- conexão: SSE com queda para polling ----------

  function abrir() {
    if (typeof EventSource === 'undefined') { polling(); return; }
    try {
      fonte = new EventSource('/api/empresa/eventos?t=' + encodeURIComponent(token()) + '&desde=' + desde);
      fonte.addEventListener('estado', (ev) => {
        try {
          const d = JSON.parse(ev.data);
          if (d.eventos_novos && d.eventos_novos.length) {
            desde = Math.max(...d.eventos_novos.map((e) => e.seq));
          }
          render(d);
        } catch (e) { /* ignora pacote quebrado */ }
      });
      fonte.onerror = () => { fonte.close(); fonte = null; polling(); };
    } catch (e) { polling(); }
  }

  function polling() {
    if (timer) return;
    const ciclo = async () => {
      try { render(await api('/api/empresa/estado')); } catch (e) { /* servidor reiniciando */ }
      timer = setTimeout(ciclo, 4000);
    };
    ciclo();
  }

  // ---------- renderização ----------

  const ROTULO_ESTADO = {
    planejando: 'planejando', executando: 'em execução', aguardando_aprovacao: 'aguardando você',
    aprovado: 'aprovado', concluido: 'concluído', rejeitado: 'rejeitado', bloqueado: 'bloqueado',
    cancelado: 'cancelado', falhou: 'falhou', interrompido: 'interrompido (app fechado)',
  };

  function render(d) {
    if (!d) return;
    estado = d;
    const oc = d.core || {};
    const nModelos = (d.rh && d.rh.modelos ? d.rh.modelos.length : 0);
    $('#emp-status').textContent = d.ativa === false
      ? 'Modo Empresa desativado nos Ajustes (empresa_ativa).'
      : (oc.ok
        ? `LunderCode Core ${oc.versao || ''} no ar · ${nModelos} modelo(s) no catálogo · seleção: ${d.modo_selecao}`
        : ('LunderCode Core fora do ar: ' + (oc.erro || 'sem resposta') + ' — a empresa não inicia sem ele.'));

    const p = d.projeto;
    $('#emp-parar').hidden = !(p && ['planejando', 'executando', 'aguardando_aprovacao'].includes(p.estado));
    $('#emp-iniciar').disabled = !!(p && ['planejando', 'executando', 'aguardando_aprovacao'].includes(p.estado));
    $('#emp-aprovacao').hidden = !(p && p.estado === 'aguardando_aprovacao');
    $('#emp-resumo').textContent = p
      ? `Projeto ${p.id}: ${ROTULO_ESTADO[p.estado] || p.estado}`
      : (d.historico && d.historico.length
        ? `Último projeto: ${ROTULO_ESTADO[d.historico[0].estado] || d.historico[0].estado}` : '');

    const dec = p && p.decisao_final;
    $('#emp-decisao').textContent = dec
      ? `Decisão (${dec.origem}): ${dec.aprovado ? 'APROVADA' : 'REJEITADA'} — ${dec.justificativa || ''}`
      : (p && p.erro ? 'Problema: ' + p.erro : '');

    renderEscritorio(d.escritorio);
    if (window.LunderEscritorio) window.LunderEscritorio.eventos(d.eventos || [], d);
    renderProjeto(p);
    renderRH(d.rh);
    renderEventos(d.eventos || []);
  }

  function renderEscritorio(escritorio) {
    const cx = $('#emp-escritorio');
    if (window.LunderEscritorio) { window.LunderEscritorio.montar(cx); window.LunderEscritorio.render(escritorio, estado); return; }
    if (!escritorio || !escritorio.salas) { cx.innerHTML = '<p class="nota">—</p>'; return; }
    // Guarda posições anteriores por identidade estável para animar a mudança real de sala.
    const antes = new Map();
    cx.querySelectorAll('[data-agent-id]').forEach((el) => {
      const r = el.getBoundingClientRect();
      antes.set(el.dataset.agentId, { left: r.left, top: r.top });
    });
    const salas = escritorio.salas;
    cx.innerHTML = Object.keys(salas).map((id) => {
      const sala = salas[id];
      const agentes = (sala.agentes || []).map((a) => {
        const inicial = (a.nome || '?').trim()[0].toUpperCase();
        const detalhe = [a.modelo, a.tarefa].filter(Boolean).map(esc).join(' · ');
        const identidade = `${a.cargo || a.nome || 'agente'}::${a.modelo || 'padrao'}`;
        return `<div class="emp-agente ${esc(a.estado)}" data-agent-id="${esc(identidade)}" title="${esc(a.tarefa || a.estado)}">
          <div class="emp-avatar">${esc(inicial)}</div>
          <div class="emp-quem"><div class="emp-nome">${esc(a.nome)}</div>
          <div class="emp-detalhe">${detalhe || esc(a.estado)}</div></div></div>`;
      }).join('');
      return `<div class="emp-sala${agentes ? '' : ' vazia'}" data-room-id="${esc(id)}"><h4>${esc(sala.nome)}</h4>
        ${agentes || '<p class="nota" style="margin:0">vazia</p>'}</div>`;
    }).join('');
    if (window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches) return;
    if (typeof Element !== 'undefined' && Element.prototype.animate) {
      cx.querySelectorAll('[data-agent-id]').forEach((el) => {
        const pos = antes.get(el.dataset.agentId);
        if (!pos) return;
        const atual = el.getBoundingClientRect();
        const dx = pos.left - atual.left;
        const dy = pos.top - atual.top;
        if (Math.abs(dx) < 2 && Math.abs(dy) < 2) return;
        el.animate([
          { transform: `translate(${dx}px, ${dy}px)` },
          { transform: 'translate(0, 0)' },
        ], { duration: 480, easing: 'cubic-bezier(.2,.8,.2,1)' });
      });
    }
  }

  const SELO_ESTADO = {
    pendente: '', planejada: '', aguardando_execucao: '', em_execucao: 'ok',
    aguardando_revisao: 'ok', aprovada: 'ok', concluida: 'ok', reprovada: 'ruim',
    em_correcao: 'ruim', bloqueada: 'ruim', cancelada: '', falha: 'ruim',
  };

  function renderProjeto(p) {
    const info = $('#emp-projeto-info');
    const cx = $('#emp-tarefas');
    if (!p) { info.textContent = ''; cx.innerHTML = '<p class="nota">Nenhum projeto nesta sessão.</p>'; return; }
    info.innerHTML = `<b>Objetivo:</b> ${esc(p.objetivo)}<br>
      <b>Resultado esperado (CEO):</b> ${esc(p.resultado_esperado || '—')}<br>
      <b>Critérios de sucesso:</b> ${esc((p.criterios_sucesso || []).join(' · ') || '—')}`;
    cx.innerHTML = (p.tarefas || []).map((t) => {
      const problemas = (t.problemas || []).map((pr) =>
        `<li>[${esc(pr.gravidade || '?')}] ${esc(pr.descricao || '')} — <i>${esc(pr.correcao || '')}</i></li>`).join('');
      return `<div class="emp-tarefa">
        <h5><span class="emp-selo ${SELO_ESTADO[t.estado] || ''}">${esc(t.estado)}</span>
          ${esc(t.titulo)} <span class="nota">· ${esc(t.cargo)} · ${esc(t.modelo || 'modelo padrão')}</span></h5>
        <div class="emp-crit">Critérios: ${esc((t.criterios_aceitacao || []).join(' · '))}</div>
        <div class="nota">Tentativas: ${t.tentativas} · Correções: ${t.correcoes}${t.motivo_modelo ? ' · ' + esc(t.motivo_modelo) : ''}</div>
        ${t.erro ? `<div class="emp-problemas">Erro: ${esc(t.erro)}</div>` : ''}
        ${problemas ? `<ul class="emp-problemas">${problemas}</ul>` : ''}
        ${t.resultado ? `<details><summary>Resumo do responsável</summary><p>${esc(t.resultado.slice(0, 1500))}</p></details>` : ''}
      </div>`;
    }).join('') || '<p class="nota">O plano de tarefas ainda não foi criado.</p>';
  }

  function seloFonte(fonte) {
    return `<span class="emp-selo ${esc(fonte)}">${esc(fonte)}</span>`;
  }

  function renderRH(rh) {
    if (!rh) return;
    const modo = $('#emp-modo');
    if (modo && modo.value !== rh.modo) modo.value = rh.modo;
    const chk = $('#emp-aprovacao-humana');
    if (chk && estado) chk.checked = !!estado.aprovacao_humana;

    const espSel = $('#emp-filtro-esp');
    if (espSel && espSel.options.length <= 1 && rh.especialidades) {
      rh.especialidades.forEach((e) => {
        const o = document.createElement('option'); o.value = e; o.textContent = e; espSel.appendChild(o);
      });
    }
    const esp = espSel ? espSel.value : '';
    const disp = $('#emp-filtro-disp') ? $('#emp-filtro-disp').value : '';
    $('#emp-rh-info').textContent = rh.ultima_verificacao
      ? `Última verificação: ${hora(rh.ultima_verificacao)}`
      : 'Catálogo ainda não verificado nesta sessão.';

    const linhas = (rh.modelos || []).filter((m) => {
      if (disp === 'conectado' && !m.conectado) return false;
      if (disp === 'testado' && !m.testado) return false;
      if (disp === 'fora' && m.conectado) return false;
      return true;
    }).map((m) => {
      let melhores = '';
      if (m.notas) {
        const ord = Object.keys(m.notas)
          .filter((e) => !esp || e === esp)
          .sort((a, b) => m.notas[b].nota - m.notas[a].nota).slice(0, 3);
        melhores = ord.map((e) => {
          const status = m.avaliacao_status && m.avaliacao_status[e];
          const seloStatus = status ? `<span class="emp-selo ${status === 'passou' ? 'ok' : 'ruim'}">${esc(status)}</span>` : '';
          return `${esc(e)} ${m.notas[e].nota} ${seloFonte(m.notas[e].fonte)} ${seloStatus}`;
        }).join(' ');
      }
      const selos = [
        m.conectado ? '<span class="emp-selo ok">conectado</span>' : '<span class="emp-selo ruim">indisponível</span>',
        m.testado ? '<span class="emp-selo ok">testado</span>' : '<span class="emp-selo">não testado</span>',
      ].join('');
      return `<tr><td><code>${esc(m.id)}</code><br><span class="nota">${esc(m.nome || '')}</span></td>
        <td>${esc(m.provedor)}</td><td>${selos}</td><td>${melhores || '<span class="nota">—</span>'}</td></tr>`;
    }).join('');
    $('#emp-rh-tabela').innerHTML = linhas
      ? `<table><thead><tr><th>Modelo</th><th>Provedor</th><th>Situação</th><th>Melhores notas</th></tr></thead><tbody>${linhas}</tbody></table>`
      : '<p class="nota">Nenhum modelo no catálogo. Clique em “Atualizar catálogo” com o 9Router aberto.</p>';

    const fixados = rh.fixados || {};
    $('#emp-cargos').innerHTML = Object.keys(rh.cargos || {}).map((cargo) => {
      const c = rh.cargos[cargo];
      const escolha = (rh.escolhas || {})[cargo] || {};
      const fixado = fixados[cargo];
      const opcoes = (rh.modelos || []).filter((m) => m.conectado).map((m) =>
        `<option value="${esc(m.id)}"${fixado === m.id ? ' selected' : ''}>${esc(m.id)}</option>`).join('');
      return `<div class="emp-cargo">
        <h5>${esc(c.nome)}${c.executivo ? ' <span class="emp-selo">executivo</span>' : ''}${fixado ? ' <span class="emp-selo ok">fixado</span>' : ''}</h5>
        <div class="emp-motivo">${esc(escolha.modelo || '—')} — ${esc(escolha.motivo || 'sem escolha')}</div>
        <div class="linha">
          <select data-cargo="${esc(cargo)}" class="emp-sel-fixar">
            <option value="">(automático)</option>${opcoes}
          </select>
          <button class="hud emp-btn-fixar" data-cargo="${esc(cargo)}" type="button">${fixado ? 'Desafixar' : 'Fixar'}</button>
          <button class="hud emp-btn-terminal" data-cargo="${esc(cargo)}" type="button" title="Abre um terminal do LunderCode Core com o modelo deste cargo">Terminal</button>
        </div>
      </div>`;
    }).join('');
  }

  function renderEventos(eventos) {
    const cx = $('#emp-eventos');
    cx.innerHTML = eventos.slice(-40).reverse().map((e) =>
      `<div>[${hora(e.t)}] <b>${esc(e.tipo)}</b> ${esc(e.texto)}</div>`).join('') || '—';
  }

  // ---------- ações ----------

  function ligar() {
    $('#emp-form').addEventListener('submit', acao('Não consegui iniciar o projeto', async (ev) => {
      ev.preventDefault();
      const objetivo = $('#emp-objetivo').value.trim();
      await api('/api/empresa', { acao: 'iniciar', objetivo });
      avisar('Projeto iniciado; acompanhe pelo escritório e pelos eventos.');
    }));
    $('#emp-parar').addEventListener('click', acao('Não consegui parar', () =>
      api('/api/empresa', { acao: 'parar' })));
    $('#emp-aprovar').addEventListener('click', acao('Falha ao aprovar', () =>
      api('/api/empresa', { acao: 'decidir', aprovado: true })));
    $('#emp-rejeitar').addEventListener('click', acao('Falha ao rejeitar', async () => {
      const justificativa = prompt('Por quê? (vai para o histórico)') || '';
      await api('/api/empresa', { acao: 'decidir', aprovado: false, justificativa });
    }));
    $('#emp-rh-descobrir').addEventListener('click', acao('Falha na descoberta', async () => {
      const r = await atualizarCatalogo(true);
      avisar(r.ok ? `Catálogo atualizado: ${r.modelos} modelo(s), ${r.novos} novo(s).` + (r.aviso ? ' ' + r.aviso : '')
                  : (('Sem catálogo: ' + (r.erro || 'nada encontrado') + (r.desatualizado ? ' (mostrando o último catálogo válido)' : ''))));
    }));
    $('#emp-rh-avaliar').addEventListener('click', acao('Falha na avaliação', async () => {
      if (!confirm('Isto envia um prompt curto por especialidade a cada modelo conectado (consome o combo). Continuar?')) return;
      avisar('Avaliação em andamento… pode levar alguns minutos.', 8000);
      const r = await api('/api/empresa', { acao: 'rh_avaliar' });
      const oks = (r.resultados || []).filter((x) => x.ok).length;
      avisar(`Avaliação concluída: ${oks}/${(r.resultados || []).length} mini-testes passaram.`);
      render(await api('/api/empresa/estado'));
    }));
    $('#emp-modo').addEventListener('change', acao('Falha ao salvar', async () => {
      await api('/api/config', { empresa_modo_selecao: $('#emp-modo').value });
      avisar('Modo de seleção salvo.');
      render(await api('/api/empresa/estado'));
    }));
    $('#emp-aprovacao-humana').addEventListener('change', acao('Falha ao salvar', async () => {
      await api('/api/config', { empresa_aprovacao_humana: $('#emp-aprovacao-humana').checked });
      avisar('Preferência salva.');
    }));
    $('#emp-filtro-esp').addEventListener('change', () => renderRH(estado && estado.rh));
    $('#emp-filtro-disp').addEventListener('change', () => renderRH(estado && estado.rh));
    $('#emp-cargos').addEventListener('click', acao('Falha ao abrir o terminal', async (ev) => {
      const t = ev.target.closest('.emp-btn-terminal');
      if (!t) return;
      const r = await api('/api/empresa', { acao: 'terminal_cargo', cargo: t.dataset.cargo });
      avisar(`Terminal aberto com ${r.modelo}.`);
      if (window.LunderCode) await window.LunderCode.irTerminalSessao(r.sessao);
    }));
    $('#emp-cargos').addEventListener('click', acao('Falha ao fixar', async (ev) => {
      const btn = ev.target.closest('.emp-btn-fixar');
      if (!btn) return;
      const cargo = btn.dataset.cargo;
      const sel = document.querySelector(`.emp-sel-fixar[data-cargo="${cargo}"]`);
      const era_fixado = btn.textContent === 'Desafixar';
      await api('/api/empresa', { acao: 'rh_fixar', cargo, modelo: era_fixado ? '' : sel.value });
      avisar(era_fixado ? 'Cargo liberado para a seleção automática.' : 'Modelo fixado no cargo.');
      render(await api('/api/empresa/estado'));
    }));
  }

  async function atualizarCatalogo(manual) {
    if (atualizandoCatalogo) return { ok: false, desatualizado: true, ignorado: true };
    atualizandoCatalogo = true;
    try {
      const r = await api('/api/empresa', { acao: 'rh_descobrir' });
      if (manual || r.ok) render(await api('/api/empresa/estado'));
      return r;
    } finally {
      atualizandoCatalogo = false;
    }
  }

  function iniciarMonitoramentoCatalogo() {
    // O combo é consultado pela API suportada do LunderCode Core; não lemos a janela do 9Router.
    // Só atualiza enquanto a aba está visível e evita requisições concorrentes.
    setInterval(() => {
      if (document.visibilityState === 'visible') atualizarCatalogo(false).catch(() => {});
    }, 60000);
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', () => { ligar(); abrir(); iniciarMonitoramentoCatalogo(); });
  } else {
    ligar(); abrir(); iniciarMonitoramentoCatalogo();
  }
})();
