"""Compatibilidade interna para exceções e resolução do workspace; sem cliente externo."""
from pathlib import Path
from ..config import pasta_dados

class ErroOpenCode(RuntimeError):
    """Alias histórico de erro do motor; mantido para compatibilidade com módulos antigos."""


def pasta_de_trabalho(cfg) -> Path:
    bruto=str(cfg.get('lab_pasta','') or '').strip() or str(cfg.get('pasta_trabalho','') or '').strip()
    base=Path(bruto).expanduser() if bruto else pasta_dados()
    try: base.mkdir(parents=True,exist_ok=True)
    except OSError: base=pasta_dados()
    return base.resolve()
