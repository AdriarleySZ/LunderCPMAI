// Navegação lateral da LunderCode.
// A barra esquerda fica fora do fluxo e abre quando o ponteiro encosta na borda.
// A barra direita (status do sistema) usa a mesma máquina de estados.
// A máquina pura também é exportada para os testes em Node.
(function (raiz) {
  'use strict';

  function criarMaquina(opcoes) {
    var o = Object.assign({
      atrasoFechar: 320,
      duracao: 260,
      agendar: function (f, ms) { return setTimeout(f, ms); },
      cancelar: function (id) { clearTimeout(id); },
      aoMudar: function () {}
    }, opcoes || {});
    var estado = 'fechado';
    var timerFechar = null;
    var timerEstado = null;
    var fixado = false;

    function notificar() {
      o.aoMudar(estado, estado === 'aberto' || estado === 'abrindo');
    }
    function limparFechar() {
      if (timerFechar !== null) { o.cancelar(timerFechar); timerFechar = null; }
    }
    function limparEstado() {
      if (timerEstado !== null) { o.cancelar(timerEstado); timerEstado = null; }
    }
    function abrir() {
      limparFechar();
      if (estado === 'aberto' || estado === 'abrindo') return;
      limparEstado();
      estado = 'abrindo';
      notificar();
      timerEstado = o.agendar(function () {
        timerEstado = null;
        if (estado === 'abrindo') { estado = 'aberto'; notificar(); }
      }, o.duracao);
    }
    function fechar(forcar) {
      if (fixado && !forcar) return;
      limparFechar();
      if (estado === 'fechado' || estado === 'fechando') return;
      limparEstado();
      estado = 'fechando';
      notificar();
      timerEstado = o.agendar(function () {
        timerEstado = null;
        if (estado === 'fechando') { estado = 'fechado'; notificar(); }
      }, o.duracao);
    }
    function agendarFechar() {
      if (fixado || estado === 'fechado' || estado === 'fechando') return;
      limparFechar();
      timerFechar = o.agendar(function () {
        timerFechar = null;
        if (!fixado) fechar(true);
      }, o.atrasoFechar);
    }
    function cancelarFechar() {
      limparFechar();
      if (estado === 'fechando') abrir();
    }
    function alternar() {
      if (estado === 'fechado' || estado === 'fechando') abrir();
      else fechar(true);
    }
    function definirFixado(v) {
      fixado = !!v;
      if (!fixado) agendarFechar();
    }
    return {
      abrir: abrir,
      fechar: fechar,
      agendarFechar: agendarFechar,
      cancelarFechar: cancelarFechar,
      alternar: alternar,
      fixar: definirFixado,
      estado: function () { return estado; },
      fixado: function () { return fixado; }
    };
  }

  var api = { criarMaquina: criarMaquina };
  if (typeof module !== 'undefined' && module.exports) {
    module.exports = api;
    return;
  }
  raiz.LunderCodeNavegacao = api;
  if (typeof document === 'undefined') return;

  var $ = function (s, r) { return (r || document).querySelector(s); };
  var $$ = function (s, r) { return Array.prototype.slice.call((r || document).querySelectorAll(s)); };

  function focaveis(el) {
    return $$('button, a[href], input, select, textarea, [tabindex]', el).filter(function (f) {
      return !f.disabled && f.getAttribute('aria-hidden') !== 'true' && f.offsetParent !== null;
    });
  }

  function travar(el, travado) {
    if (!el) return;
    try { el.inert = !!travado; } catch (e) { /* navegador antigo */ }
    el.setAttribute('aria-hidden', String(!!travado));
    focaveis(el).forEach(function (f) {
      if (travado) {
        if (!Object.prototype.hasOwnProperty.call(f.dataset, 'tabOriginal')) {
          f.dataset.tabOriginal = f.getAttribute('tabindex') == null ? '' : f.getAttribute('tabindex');
        }
        f.setAttribute('tabindex', '-1');
      } else if (Object.prototype.hasOwnProperty.call(f.dataset, 'tabOriginal')) {
        var original = f.dataset.tabOriginal;
        if (original === '') f.removeAttribute('tabindex');
        else f.setAttribute('tabindex', original);
        delete f.dataset.tabOriginal;
      }
    });
  }

  function clicar(seletor) {
    var b = $(seletor);
    if (b) b.click();
    return !!b;
  }

  function acao(nome) {
    if (nome === 'conversa') return clicar('#btn-conversa');
    if (nome === 'historico') {
      clicar('#btn-conversa');
      setTimeout(function () { clicar('#btn-historico'); }, 70);
      return true;
    }
    if (nome === 'nova') return clicar('#btn-limpar');
    if (nome === 'comandos') {
      document.dispatchEvent(new KeyboardEvent('keydown', { key: 'k', ctrlKey: true, bubbles: true }));
      return true;
    }
    if (nome === 'tema') return clicar('#btn-tema');
    if (nome === 'ajuda') {
      if (raiz.LunderCode && raiz.LunderCode.ir) raiz.LunderCode.ir('ajustes');
      setTimeout(function () {
        var alvo = $('#sg-card') || $('#pag-ajustes');
        if (alvo) alvo.scrollIntoView({ behavior: 'smooth', block: 'start' });
        if (raiz.LunderCode && raiz.LunderCode.toast) raiz.LunderCode.toast('Ajuda, segurança e limites ficam em Ajustes.', 4500);
      }, 90);
      return true;
    }
    return false;
  }

  function ligar(opcoes) {
    var painel = $(opcoes.painel);
    if (!painel) return null;
    var zona = $(opcoes.zona);
    var alca = $(opcoes.alca);
    var menuBtn = opcoes.menu ? $(opcoes.menu) : null;
    var fixarBtn = opcoes.fixar ? $(opcoes.fixar) : null;
    var fecharBtn = opcoes.fechar ? $(opcoes.fechar) : null;
    var classeCorpo = 'dock-' + opcoes.nome + '-aberto';
    // Em telas touch, o painel é fechado apenas por ação explícita ou ao escolher uma página.
    // pointerleave/focusout podem disparar no fim de um gesto e fechavam o menu durante a rolagem.
    var toque = !!(window.matchMedia && window.matchMedia('(pointer: coarse)').matches);

    var maquina = criarMaquina({
      aoMudar: function (estado, aberto) {
        painel.classList.toggle('aberto', aberto);
        document.body.classList.toggle(classeCorpo, aberto);
        travar(painel, !aberto);
        if (alca) {
          alca.classList.toggle('oculta', aberto);
          alca.tabIndex = aberto ? -1 : 0;
          alca.setAttribute('aria-expanded', String(aberto));
        }
        if (fixarBtn) fixarBtn.setAttribute('aria-pressed', String(maquina.fixado()));
      }
    });
    travar(painel, true);
    painel.classList.remove('aberto');
    if (alca) alca.setAttribute('aria-expanded', 'false');

    if (zona) {
      zona.addEventListener('pointerenter', function (ev) {
        if (toque || (ev.pointerType && ev.pointerType !== 'mouse')) return;
        if (document.hasFocus && !document.hasFocus()) return;
        maquina.abrir();
      });
      zona.addEventListener('pointerleave', function (ev) {
        if (toque || (ev.pointerType && ev.pointerType !== 'mouse')) return;
        if (!painel.contains(ev.relatedTarget)) maquina.agendarFechar();
      });
    }
    if (alca) {
      alca.addEventListener('click', function () { maquina.alternar(); });
      // A dica da borda também abre ao passar o mouse, caso fique por cima da zona sensível.
      alca.addEventListener('pointerenter', function (ev) {
        if (toque || (ev.pointerType && ev.pointerType !== 'mouse')) return;
        if (document.hasFocus && !document.hasFocus()) return;
        maquina.abrir();
      });
    }
    if (menuBtn) {
      menuBtn.addEventListener('click', function () { maquina.alternar(); });
    }
    painel.addEventListener('pointerenter', function (ev) {
      if (!ev.pointerType || ev.pointerType === 'mouse') maquina.cancelarFechar();
    });
    painel.addEventListener('pointerleave', function (ev) {
      if (toque || (ev.pointerType && ev.pointerType !== 'mouse')) return;
      if (!painel.contains(ev.relatedTarget)) maquina.agendarFechar();
    });
    painel.addEventListener('pointerdown', function () { maquina.cancelarFechar(); });
    painel.addEventListener('focusin', function () { maquina.cancelarFechar(); });
    painel.addEventListener('focusout', function (ev) {
      if (toque) return;
      if (!painel.contains(ev.relatedTarget)) maquina.agendarFechar();
    });
    if (fecharBtn) {
      fecharBtn.addEventListener('click', function () {
        maquina.fixar(false);
        if (fixarBtn) {
          fixarBtn.setAttribute('aria-pressed', 'false');
          fixarBtn.title = 'Fixar menu aberto';
        }
        painel.classList.remove('fixado');
        maquina.fechar(true);
      });
    }
    if (fixarBtn) {
      fixarBtn.addEventListener('click', function () {
        var novo = !maquina.fixado();
        maquina.fixar(novo);
        painel.classList.toggle('fixado', novo);
        fixarBtn.setAttribute('aria-pressed', String(novo));
        fixarBtn.title = novo ? 'Desafixar menu' : 'Fixar menu aberto';
        if (novo) maquina.abrir();
      });
    }

    // Setas percorrem os botões do menu; Home/End vão às pontas.
    painel.addEventListener('keydown', function (ev) {
      if (['ArrowDown', 'ArrowUp', 'Home', 'End'].indexOf(ev.key) < 0) return;
      var botoes = $$('nav button:not([disabled])', painel).filter(function (b) { return b.offsetParent !== null; });
      if (!botoes.length) return;
      var atual = botoes.indexOf(document.activeElement);
      var i = atual;
      if (ev.key === 'ArrowDown') i = atual < 0 ? 0 : (atual + 1) % botoes.length;
      else if (ev.key === 'ArrowUp') i = atual <= 0 ? botoes.length - 1 : atual - 1;
      else if (ev.key === 'Home') i = 0;
      else if (ev.key === 'End') i = botoes.length - 1;
      ev.preventDefault();
      botoes[i].focus();
    });

    $$('nav button', painel).forEach(function (b) {
      b.addEventListener('click', function () {
        if (b.dataset.acao) acao(b.dataset.acao);
        setTimeout(function () { if (!maquina.fixado()) maquina.fechar(true); }, 110);
      });
    });

    return maquina;
  }

  function iniciar() {
    var esq = ligar({
      nome: 'esq',
      painel: '#menu',
      zona: '#zona-esq',
      alca: '#alca-esq',
      menu: '#btn-menu',
      fixar: '#dock-fixar',
      fechar: '#dock-fechar'
    });
    var dir = ligar({
      nome: 'dir',
      painel: '#dock-dir',
      zona: '#zona-dir',
      alca: '#alca-dir',
      fixar: '#dock-dir-fixar',
      fechar: '#dock-dir-fechar'
    });

    document.addEventListener('keydown', function (ev) {
      var tecla = (ev.key || '').toLowerCase();
      if (ev.ctrlKey && !ev.altKey && !ev.metaKey && tecla === 'b') {
        ev.preventDefault();
        if (esq) esq.alternar();
        return;
      }
      if (ev.key === 'Escape') {
        if (esq && esq.estado() !== 'fechado') esq.fechar(true);
        if (dir && dir.estado() !== 'fechado') dir.fechar(true);
      }
    });

    window.addEventListener('blur', function () {
      if (esq) esq.fechar(false);
      if (dir) dir.fechar(false);
    });
    document.addEventListener('visibilitychange', function () {
      if (!document.hidden) return;
      if (esq) esq.fechar(false);
      if (dir) dir.fechar(false);
    });
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', iniciar);
  else iniciar();
})(typeof window !== 'undefined' ? window : globalThis);
