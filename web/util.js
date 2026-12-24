// Funções puras da LunderCode (sem tocar na página), para poderem ser testadas no Node.
(function (raiz) {
  'use strict';

  function esc(s) {
    return String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
  }

  const EXT = { kotlin: 'kt', kt: 'kt', java: 'java', python: 'py', py: 'py', javascript: 'js', js: 'js', typescript: 'ts',
    ts: 'ts', tsx: 'tsx', jsx: 'jsx', html: 'html', css: 'css', json: 'json', xml: 'xml', bash: 'sh', sh: 'sh', shell: 'sh',
    powershell: 'ps1', ps1: 'ps1', yaml: 'yml', yml: 'yml', sql: 'sql', c: 'c', cpp: 'cpp', csharp: 'cs', go: 'go', rust: 'rs',
    php: 'php', markdown: 'md', md: 'md', swift: 'swift', dart: 'dart' };

  // Separa o texto em blocos de texto e de código. Um bloco ainda aberto (resposta chegando) também vira código.
  function dividirBlocos(md) {
    const saida = [];
    let atual = [];
    let dentro = false;
    let info = '';
    const fechar = (codigo) => {
      const texto = atual.join('\n').replace(/^\n+|\n+$/g, '');
      if (codigo) saida.push(blocoCodigo(info, texto));
      else if (texto.trim()) saida.push({ codigo: false, texto });
      atual = [];
    };
    for (const linha of String(md).split('\n')) {
      const t = linha.trim();
      if (t.startsWith('```')) {
        if (!dentro) { fechar(false); dentro = true; info = t.slice(3).trim(); }
        else { fechar(true); dentro = false; }
      } else atual.push(linha);
    }
    fechar(dentro);
    return saida;
  }

  function blocoCodigo(info, texto) {
    const partes = info.split(/[\s:]+/).filter(Boolean);
    const lang = (partes[0] || '').toLowerCase();
    let arquivo = '';
    const mi = partes.slice(1).join(' ').match(/([\w./-]+\.[A-Za-z0-9]{1,6})/);
    if (mi) arquivo = mi[1];
    if (!arquivo) {
      const ml = (texto.split('\n')[0] || '').match(/^\s*(?:\/\/|#|--|<!--|\/\*|\*)\s*(?:arquivo|file|filename|path|caminho)?\s*:?\s*([\w./-]+\.[A-Za-z0-9]{1,6})\b/i);
      if (ml) arquivo = ml[1];
    }
    return { codigo: true, lang, arquivo, texto };
  }

  function nomePadrao(b) { return b.arquivo || ('codigo.' + (EXT[b.lang] || 'txt')); }

  // Texto com **negrito**, `código` e listas, já protegido contra HTML.
  function inlineMd(texto) {
    let h = esc(texto);
    h = h.replace(/`([^`\n]+)`/g, '<code>$1</code>');
    h = h.replace(/\*\*([^*\n]+)\*\*/g, '<strong>$1</strong>');
    // links: só https (nada de javascript:), abrindo em outra aba
    h = h.replace(/\[([^\]\n]+)\]\((https:\/\/[^\s)"<>]+)\)/g, '<a href="$2" target="_blank" rel="noopener noreferrer">$1</a>');
    h = h.replace(/^(\s*)[-*]\s+/gm, '$1• ');
    return h;
  }

  // Tira o que não se lê em voz alta (código, links, símbolos de markdown).
  function limparParaFala(md) {
    return String(md).replace(/```[\s\S]*?(```|$)/g, ' ').replace(/`([^`]*)`/g, '$1').replace(/\[([^\]]+)\]\([^)]*\)/g, '$1')
      .replace(/[*#_>|~]/g, ' ').replace(/https?:\/\/\S+/g, ' ').replace(/\s+/g, ' ').trim();
  }

  function dividirFrases(texto, max) {
    max = max || 220;
    const frases = String(texto).split(/(?<=[.!?…])\s+/);
    const saida = [];
    let atual = '';
    for (const f of frases) {
      if ((atual + ' ' + f).trim().length > max && atual) { saida.push(atual.trim()); atual = f; }
      else atual = (atual + ' ' + f).trim();
    }
    if (atual) saida.push(atual.trim());
    return saida;
  }

  // Primeira frase da fala (limitada a ~220 caracteres). É conhecida assim que a frase fecha, ainda durante a escrita da resposta.
  function primeiroTrecho(texto) {
    texto = String(texto || '');
    const m = texto.match(/^[\s\S]*?[.!?…](?=\s|$)/);
    let p = (m ? m[0] : texto).trim();
    if (p.length > 220) { const corte = Math.max(p.lastIndexOf(', ', 200), p.lastIndexOf(' ', 200)); if (corte > 60) p = p.slice(0, corte + 1).trim(); }
    return p;
  }
  // Trechos que a voz da nuvem fala em sequência: primeira frase sozinha (sai logo) e o resto em blocos maiores.
  function partesFala(texto, max) {
    texto = String(texto || '').trim();
    const primeiro = primeiroTrecho(texto);
    return [primeiro].concat(dividirFrases(texto.slice(primeiro.length).trim(), max)).filter(Boolean);
  }

  // Fala incremental: devolve os trechos novos (frases já fechadas) de uma resposta que ainda está escrevendo.
  // `enviado` = quantos caracteres do texto limpo já foram entregues; `final` libera também o resto sem pontuação.
  function novosTrechos(conteudo, enviado, final) {
    let c = String(conteudo || '');
    const codigoAberto = (c.split('```').length - 1) % 2 === 1;
    if (codigoAberto) c = c.slice(0, c.lastIndexOf('```'));   // bloco de código ainda aberto: não fala; o texto antes dele já está fechado
    const limpo = limparParaFala(c).slice(0, 900);
    let ate = limpo.length;
    if (!final && !codigoAberto) {
      const fim = [...limpo.matchAll(/[.!?…](?=\s)/g)];
      ate = fim.length ? fim[fim.length - 1].index + 1 : 0;
    }
    if (ate <= enviado) return { trechos: [], enviado };
    return { trechos: dividirFrases(limpo.slice(enviado, ate).trim(), 200), enviado: ate };
  }

  function semAcento(s) { return String(s).normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase(); }

  // "LunderCode, abre o chat" -> { chamou: true, resto: "abre o chat" }
  const RX_CHAMADA = /\b(?:ei\s+|oi\s+|ola\s+|hey\s+)?(?:lunder\s?code)\b[\s,.!:;-]*/i;
  function chamada(transcricao) {
    const n = semAcento(transcricao);
    const m = n.match(RX_CHAMADA);
    if (!m) return { chamou: false, resto: transcricao.trim() };
    return { chamou: true, resto: transcricao.slice(m.index + m[0].length).trim() };
  }

  function b64ParaBytes(b64) {
    const bin = atob(b64);
    const b = new Uint8Array(bin.length);
    for (let i = 0; i < bin.length; i++) b[i] = bin.charCodeAt(i);
    return b;
  }

  function semAnsi(s) {
    return String(s).replace(/\x1b\[[0-9;?]*[ -\/]*[@-~]/g, '').replace(/\x1b\][^\x07\x1b]*(\x07|\x1b\\)/g, '').replace(/\r(?!\n)/g, '');
  }

  // Junta o texto digitado com o conteúdo dos arquivos anexados (imagens vão à parte).
  function montarConteudo(texto, anexos) {
    let c = texto;
    for (const a of anexos) if (a.tipo === 'txt') c += '\n\n[Arquivo: ' + a.nome + ']\n```\n' + a.texto + '\n```';
    return c.trim() || '(arquivo anexado)';
  }

  function parecerTexto(s) { return s.indexOf('\u0000') === -1; }

  // ---- várias conversas salvas ----
  // Título automático: a primeira coisa que a pessoa escreveu (sem código, anexos ou marcações).
  function tituloDe(msgs) {
    const u = (msgs || []).find((m) => m && m.role === 'user');
    if (!u) return 'Nova conversa';
    const t = String(u.exibir || u.content || '').replace(/```[\s\S]*?```/g, ' ').replace(/\[Arquivo:[^\]]*\]/g, ' ').replace(/[`*_#>~]/g, '').replace(/\s+/g, ' ').trim();
    if (!t) return 'Nova conversa';
    return t.length > 46 ? t.slice(0, 45).trimEnd() + '…' : t;
  }
  // Mais recentes primeiro; a busca olha o título e o texto de todas as mensagens, sem ligar para acento ou maiúscula.
  function filtrarConversas(lista, busca) {
    const n = semAcento(String(busca || '')).toLowerCase().trim();
    const ord = (lista || []).slice().sort((a, b) => (b.atualizado || 0) - (a.atualizado || 0));
    if (!n) return ord;
    return ord.filter((c) => semAcento(String(c.titulo || '')).toLowerCase().includes(n) || (c.msgs || []).some((m) => semAcento(String(m.content || '')).toLowerCase().includes(n)));
  }
  function dataCurta(ts, agora) {
    const d = new Date(ts), a = new Date(agora || Date.now()), p = (n) => String(n).padStart(2, '0');
    const dia = (x) => new Date(x.getFullYear(), x.getMonth(), x.getDate()).getTime();
    const dif = Math.round((dia(a) - dia(d)) / 86400000);
    if (dif === 0) return 'hoje ' + p(d.getHours()) + ':' + p(d.getMinutes());
    if (dif === 1) return 'ontem';
    return p(d.getDate()) + '/' + p(d.getMonth() + 1);
  }

  const api = { tituloDe, filtrarConversas, dataCurta, esc, dividirBlocos, blocoCodigo, nomePadrao, inlineMd, limparParaFala, dividirFrases, primeiroTrecho, partesFala, novosTrechos, semAcento, chamada,
    b64ParaBytes, semAnsi, montarConteudo, parecerTexto };
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
  else raiz.LunderCodeUtil = api;
})(typeof window !== 'undefined' ? window : globalThis);
