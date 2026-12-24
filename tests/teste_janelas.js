// Testes das regras das mini janelas: quando aparecem e o que mostram.
const assert = require('assert');
const J = require('../web/janelas.js');
const analisar = (t, e) => J.analisarResposta(t, e);
const precisa = (t, e, img) => J.precisaPainel(analisar(t, e), !!img);

// Conversa curta não abre painel.
assert.strictEqual(precisa('Oi! Tudo bem? Posso ajudar em algo hoje?'), false);
assert.strictEqual(precisa('Claro, pode contar comigo para isso.'), false);

// Código, links, lista de verdade, erro, imagem gerada e texto longo abrem.
assert.strictEqual(precisa('Veja:\n```python\nprint(1)\n```'), true);
assert.strictEqual(precisa('Fonte: [Docs](https://exemplo.org/docs)'), true);
assert.strictEqual(precisa('Passos:\n- primeiro\n- segundo'), true);
assert.strictEqual(precisa('Falhou', true), true);
assert.strictEqual(precisa('Aqui está.', false, true), true);
assert.strictEqual(precisa('Uma frase longa. '.repeat(30)), true);

// Um único item de lista, sozinho, não basta.
assert.strictEqual(precisa('Só um ponto:\n- único'), false);

// O resumo é o texto corrido: sem título, sem código e sem os itens da lista.
const d = analisar('## Calculadora\n\nFiz uma calculadora simples. O que ela faz:\n- soma\n- divisão\n\n```py\nx=1\n```');
assert.strictEqual(d.titulo, 'Calculadora');
assert.strictEqual(d.resumo, 'Fiz uma calculadora simples. O que ela faz:');
assert.strictEqual(d.itens, 2);
assert.ok(d.codigo && d.codigo.linguagem === 'py');
assert.ok(d.destaques.indexOf('soma') >= 0);

// Sem título explícito, o resumo não repete a primeira frase.
const e = analisar('Primeira frase importante. Segunda frase com mais detalhes para o resumo.');
assert.strictEqual(e.titulo, 'Primeira frase importante.');
assert.ok(e.resumo.indexOf('Segunda frase') === 0);

// Erro sempre vira tipo "erro".
assert.strictEqual(analisar('qualquer coisa', true).tipo, 'erro');
console.log('janelas: todos os testes passaram');
