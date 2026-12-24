SENSIVEIS = {"authorization", "proxy-authorization", "cookie", "set-cookie", "x-api-key", "x-auth-token"}


def mascarar_headers(headers):
    saida = {}
    for nome, valor in headers.items():
        n = str(nome).lower()
        sensivel = n in SENSIVEIS or "token" in n or "secret" in n
        saida[nome] = "***" if sensivel else valor
    return saida
