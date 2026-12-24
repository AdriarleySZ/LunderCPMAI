"""Voz natural embutida: vozes neurais da Microsoft (as mesmas do Edge) pelo pacote `edge-tts`.

Soa bem mais humana que a voz padrão do Windows e não precisa de chave nem de servidor — só de internet na hora de falar.
Se o pacote não estiver instalado ou a internet cair, a LunderCode usa a voz do navegador como antes.
"""

import asyncio

VOZ_PADRAO = "pt-BR-FranciscaNeural"
VOZES = {   # vozes femininas; inclui inglês para o tradutor bidirecional
    "pt-BR-FranciscaNeural": "Francisca (clara e calma)",
    "pt-BR-ThalitaMultilingualNeural": "Thalita (jovem, multilíngue)",
    "en-US-AriaNeural": "Aria (inglês dos EUA)",
    "en-US-JennyNeural": "Jenny (inglês dos EUA)",
    "en-GB-SoniaNeural": "Sonia (inglês do Reino Unido)",
}


class ErroVoz(Exception):
    pass


def ajuste_velocidade(v) -> str:
    """1.0 -> '+0%', 1.2 -> '+20%', 0.8 -> '-20%' (limitado entre -50% e +100%)."""
    try:
        pct = round((float(v) - 1.0) * 100)
    except (TypeError, ValueError):
        pct = 0
    pct = max(-50, min(100, pct))
    return f"{pct:+d}%"


def sintetizar(texto: str, voz: str, velocidade=1.0, limite: float = 25.0) -> bytes:
    """Devolve o áudio (mp3) do texto na voz pedida."""
    if voz not in VOZES:   # qualquer outra voz salva antes (masculina, inglês...) vira a padrão feminina
        voz = VOZ_PADRAO
    return _sintetizar_com(texto, voz, velocidade, limite)


def _sintetizar_com(texto: str, voz: str, velocidade=1.0, limite: float = 25.0) -> bytes:
    try:
        import edge_tts
    except ImportError as e:
        raise ErroVoz("o pacote edge-tts não está instalado (pip install edge-tts)") from e

    async def gerar() -> bytes:
        com = edge_tts.Communicate(texto, voz, rate=ajuste_velocidade(velocidade))
        audio = bytearray()
        async for pedaco in com.stream():
            if pedaco.get("type") == "audio":
                audio += pedaco["data"]
        return bytes(audio)

    try:
        dados = asyncio.run(asyncio.wait_for(gerar(), limite))
    except Exception as e:   # sem internet, serviço fora do ar, voz inexistente...
        raise ErroVoz(f"a voz natural falhou: {e}") from e
    if not dados:
        raise ErroVoz("a voz natural não devolveu áudio")
    return dados
