def formatar_duracao(segundos):
    h = segundos // 3600
    m = (segundos % 3600) // 60
    s = segundos % 60
    return f'{h}h {m}m {s}s'
