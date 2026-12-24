def contar_unicas(palavras):
    return len({p.strip().lower() for p in palavras if p and p.strip()})
