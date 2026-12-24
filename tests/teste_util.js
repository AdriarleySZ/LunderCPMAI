const assert = require('assert');
const U = require('../web/util.js');

// blocos de código
const md = 'Plano:\n```python\n# arquivo: app/main.py\nprint("oi")\n```\nDepois:\n```kotlin:Foo.kt\nclass Foo\n```\nfim';
const b = U.dividirBlocos(md);
assert.strictEqual(b.length, 5);
assert.deepStrictEqual([b[1].codigo, b[1].arquivo, b[1].lang], [true, 'app/main.py', 'python']);
assert.strictEqual(b[3].arquivo, 'Foo.kt');
assert.strictEqual(U.nomePadrao({ lang: 'python', arquivo: '' }), 'codigo.py');
// bloco ainda aberto durante o streaming
const aberto = U.dividirBlocos('veja:\n```js\nlet a = 1;');
assert.strictEqual(aberto[1].codigo, true);
assert.strictEqual(aberto[1].texto, 'let a = 1;');
// HTML não passa
assert.ok(!U.inlineMd('<img src=x onerror=alert(1)> **ok** `a<b`').includes('<img'));
assert.ok(U.inlineMd('**ok** `x`').includes('<strong>ok</strong>'));
// links: só https vira link
assert.ok(U.inlineMd('[x](https://a.org/p?q=1&r=2)').includes('<a href="https://a.org/p?q=1&amp;r=2"'));
assert.ok(!U.inlineMd('[x](javascript:alert(1))').includes('<a '));
// voz: não lê código
assert.strictEqual(U.limparParaFala('Olá **mundo**!\n```js\ncodigo()\n```\nFim.'), 'Olá mundo ! Fim.');
assert.ok(U.dividirFrases('Primeira frase. Segunda frase! Terceira?', 25).length >= 2);
// chamada pelo nome
assert.deepStrictEqual(U.chamada('LunderCode, abre o chat'), { chamou: true, resto: 'abre o chat' });
assert.deepStrictEqual(U.chamada('LunderCode abrir terminal'), { chamou: true, resto: 'abrir terminal' });
assert.strictEqual(U.chamada('bom dia a todos').chamou, false);
// bytes e ANSI
assert.deepStrictEqual(Array.from(U.b64ParaBytes(Buffer.from('oi').toString('base64'))), [111, 105]);
assert.strictEqual(U.semAnsi('\x1b[32mverde\x1b[0m\x1b]0;titulo\x07 ok'), 'verde ok');
// anexos
assert.ok(U.montarConteudo('veja', [{ tipo: 'txt', nome: 'a.py', texto: 'x=1' }]).includes('[Arquivo: a.py]'));
// conversas salvas: título automático, busca sem acento, datas
assert.strictEqual(U.tituloDe([]), 'Nova conversa');
assert.strictEqual(U.tituloDe([{ role: 'assistant', content: 'oi' }, { role: 'user', content: 'Crie uma **calculadora** em Python\n```py\nx=1\n```' }]), 'Crie uma calculadora em Python');
assert.ok(U.tituloDe([{ role: 'user', content: 'a'.repeat(200) }]).length <= 46);
const convs = [
  { id: 'a', titulo: 'Receita de bolo', atualizado: 1, msgs: [{ role: 'user', content: 'como faço bolo' }] },
  { id: 'b', titulo: 'Calculadora', atualizado: 3, msgs: [{ role: 'user', content: 'crie em python' }, { role: 'assistant', content: 'Pronto, até o açaí' }] },
  { id: 'c', titulo: 'Outra', atualizado: 2, msgs: [] }];
assert.deepStrictEqual(U.filtrarConversas(convs, '').map((c) => c.id), ['b', 'c', 'a']);
assert.deepStrictEqual(U.filtrarConversas(convs, 'ACAI').map((c) => c.id), ['b']);
assert.deepStrictEqual(U.filtrarConversas(convs, 'bolo').map((c) => c.id), ['a']);
const agora = new Date(2026, 9, 10, 12, 0).getTime();
assert.strictEqual(U.dataCurta(new Date(2026, 9, 10, 9, 5).getTime(), agora), 'hoje 09:05');
assert.strictEqual(U.dataCurta(new Date(2026, 9, 9, 23, 0).getTime(), agora), 'ontem');
assert.strictEqual(U.dataCurta(new Date(2026, 9, 1, 8, 0).getTime(), agora), '01/10');

// Fala: a primeira frase vira o primeiro trecho (pode ser pedida enquanto a resposta ainda escreve) e não muda quando o texto cresce.
assert.strictEqual(U.primeiroTrecho('Claro! Vou explicar. Depois mostro.'), 'Claro!');
assert.strictEqual(U.primeiroTrecho('Sem ponto final ainda'), 'Sem ponto final ainda');
assert.ok(U.primeiroTrecho('a'.repeat(100) + ', ' + 'b'.repeat(200) + '.').length <= 221);
const parcial = 'Claro, posso ajudar com isso. Primeiro vamos ver o que';
const final = 'Claro, posso ajudar com isso. Primeiro vamos ver o que você precisa. Depois fazemos o resto.';
assert.strictEqual(U.partesFala(final, 450)[0], U.primeiroTrecho(parcial));
assert.deepStrictEqual(U.partesFala(final, 450), ['Claro, posso ajudar com isso.', 'Primeiro vamos ver o que você precisa. Depois fazemos o resto.']);
assert.deepStrictEqual(U.partesFala('', 450), []);

// Fala incremental: cada frase fechada sai uma vez só, na ordem, e o resto sai ao terminar.
{
  const texto = 'Claro, posso ajudar. Primeiro vamos ver o que você precisa! Depois fazemos o resto sem pressa';
  let enviado = 0; const falado = [];
  for (let i = 1; i <= texto.length; i++) {       // simula a resposta chegando letra a letra
    const r = U.novosTrechos(texto.slice(0, i), enviado, false);
    enviado = r.enviado; falado.push(...r.trechos);
  }
  assert.deepStrictEqual(falado, ['Claro, posso ajudar.', 'Primeiro vamos ver o que você precisa!']);   // sem pontuação final: ainda não fala o resto
  const fim = U.novosTrechos(texto, enviado, true);
  falado.push(...fim.trechos);
  assert.strictEqual(falado.join(' '), 'Claro, posso ajudar. Primeiro vamos ver o que você precisa! Depois fazemos o resto sem pressa');
  assert.deepStrictEqual(U.novosTrechos(texto, fim.enviado, true).trechos, []);                          // nada repetido
  assert.deepStrictEqual(U.novosTrechos('Veja o código. ```js\nconst a = 1;\n', 0, false).trechos, ['Veja o código.']);   // bloco de código aberto não é falado
  assert.deepStrictEqual(U.novosTrechos('Sem fim ainda', 0, false).trechos, []);
  assert.ok(U.novosTrechos('a. '.repeat(600), 0, true).enviado <= 900);                                    // mesmo limite da fala normal
}

console.log('util.js: todos os testes passaram');
