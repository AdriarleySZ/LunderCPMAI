// O Laboratório passa a morar dentro do Modo Empresa; Esquadrão, chat e tarefa manual ficam ocultos.
(function () {
  const lab = document.getElementById('pag-laboratorio'), emp = document.getElementById('pag-empresa');
  if (!lab || !emp) return;
  const caixa = document.createElement('details');
  caixa.className = 'cartao';
  const titulo = document.createElement('summary');
  titulo.textContent = 'Pasta do projeto, arquivos, testes e prévia';
  caixa.append(titulo);
  ['.lab-topo', '.lab-grade'].forEach((s) => { const e = lab.querySelector(s); if (e) caixa.append(e); });
  emp.append(caixa);
  const perm = document.getElementById('lab-permissoes');
  const antes = document.getElementById('emp-aprovacao');
  if (perm && antes) antes.before(perm);
  caixa.querySelectorAll('.lab-agentes').forEach((e) => { e.style.display = 'none'; });
  document.querySelectorAll('[data-pag="laboratorio"],[data-ir="laboratorio"],#home-lab').forEach((b) => { b.style.display = 'none'; });
})();
