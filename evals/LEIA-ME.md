# Evals da LunderCode

Responde com dados: **agente único**, **agente + revisor independente** ou **Modo Empresa completo** — qual resolve
mais tarefas, a que custo? E alimenta o roteador: o resultado dos testes ocultos vira métrica de cada modelo.

## O conjunto (36 tarefas)
`python -m evals listar` mostra o inventário. Hoje: **bugfix** (bugs reais de comparação de versão, redação de segredos,
paginação, CSV, token-bucket, caminho seguro, retry…), **feature** (duração, template, intervalo de Wilson, CPF, média móvel,
caminho JSON, fila de prioridade, classificação de risco de comando, código de pareamento…), **design** (emissor de eventos,
cache com TTL, máquina de estados), **seguranca** (SQL injection, path traversal, XSS, mascarar cabeçalhos), **perf** e
**testes**. Nas tarefas de *testes* o juiz é por mutação: os testes que o agente escreve precisam passar na versão correta e
FALHAR em cada versão defeituosa escondida. São tarefas de partida, genéricas: o ideal é você somar as suas, tiradas de bugs
reais do seu projeto, até 50–100.

## Como funciona
- Cada tarefa tem `base/` (o que o agente recebe), `verificacao/` (testes **ocultos**, copiados só depois que o agente
  termina) e `solucao/` (referência).
- O juiz é o ambiente: passou nos testes ocultos = sucesso. O que o sistema diz ("concluído") é registrado à parte, para
  medir quantas vezes ele disse que terminou e estava errado.
- Ordem intercalada (repetição → tarefa → modo), para uma queda da API no meio não punir um modo só.

## Uso
```
python -m evals validar                      # toda tarefa precisa: base falha + solução passa
python -m evals rodar --modos oraculo --repeticoes 1          # ensaio sem gastar IA
python -m evals rodar --modos unico,unico_revisor,empresa --repeticoes 3 --modelo-revisor <outro/modelo> --auto-permissao
python -m evals relatorio evals/resultados/<arquivo>.jsonl --base unico
```
Precisa do 9Router acessível e configurado em Ajustes. Usa o LunderCode Core e a sua configuração real de modelos.

## Adicionar tarefas suas (o que mais importa)
Copie uma pasta de `evals/tarefas/`, troque `tarefa.json`, `base/`, `verificacao/`, `solucao/` e rode `validar`.
Use bugs e features REAIS do seu trabalho. Alvo: 30+ tarefas, 3+ repetições. Com poucas tarefas o relatório dirá
"INCONCLUSIVO" — isso é o comportamento correto.

## Limites honestos
- `--auto-permissao` aprova pedidos de instalação do Core (uma vez) no workspace descartável `evals/_ws`. Sem ele, tarefas podem
  travar esperando permissão; o relatório avisa. O modo `empresa` não responde permissões sozinho.
- A contagem de custo só é apresentada quando o provedor devolve valores confiáveis; caso contrário fica `n/d`.
- Só tarefas de código verificáveis por teste.
