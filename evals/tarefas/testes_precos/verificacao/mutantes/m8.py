def total_com_desconto(itens, cupom=None):
    if not itens:
        return None
    subtotal = sum(preco * qtd for preco, qtd in itens)
    if cupom == "DEZ" and subtotal >= 50:
        subtotal *= 0.90
    elif cupom == "VINTE" and subtotal >= 100:
        subtotal *= 0.80
    return round(subtotal, 2)
