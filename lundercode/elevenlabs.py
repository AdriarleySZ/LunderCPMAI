"""ElevenLabs (API oficial): voz clonada e síntese de voz para a reprodução das respostas.

A chave e o modelo ficam em Ajustes → ElevenLabs. Quando há chave e `voz_clone_id`, o `/api/tts` fala
com a voz da ElevenLabs; sem isso, a LunderCode usa a voz neural do edge-tts como sempre.
Clonar voz exige consentimento explícito e a amostra vai direto para a ElevenLabs (não fica guardada aqui).
"""

from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request
import uuid
from datetime import datetime, timezone

ELEVEN_PADRAO = "https://api.elevenlabs.io/v1"
MODELOS_CLONE = ("eleven_flash_v2_5", "eleven_turbo_v2_5", "eleven_multilingual_v2")
LIMITE_AMOSTRA = 12 * 1024 * 1024
LIMITE_TEXTO = 900

_EXT = {"audio/wav": "wav", "audio/x-wav": "wav", "audio/wave": "wav", "audio/webm": "webm",
        "audio/ogg": "ogg", "audio/mp4": "m4a", "audio/mpeg": "mp3"}


class ErroElevenLabs(Exception):
    def __init__(self, mensagem: str, codigo: int = 502):
        super().__init__(mensagem)
        self.codigo = codigo


def _base_eleven() -> str:
    return (os.environ.get("LUNDERCODE_ELEVENLABS") or ELEVEN_PADRAO).rstrip("/")


def _chave(cfg) -> str:
    return str(cfg["voz_clone_chave"] or "").strip()


def _multipart(campos: dict, arquivos: list[tuple[str, str, bytes, str]]) -> tuple[bytes, str]:
    fronteira = "----LunderCode" + uuid.uuid4().hex
    corpo = bytearray()
    for nome, valor in campos.items():
        corpo += ("--" + fronteira + "\r\n"
                  'Content-Disposition: form-data; name="' + nome + '"\r\n\r\n' + str(valor) + "\r\n").encode()
    for nome, arquivo, dados, mime in arquivos:
        corpo += ("--" + fronteira + "\r\n"
                  'Content-Disposition: form-data; name="' + nome + '"; filename="' + arquivo + '"\r\n'
                  "Content-Type: " + mime + "\r\n\r\n").encode()
        corpo += dados + b"\r\n"
    corpo += ("--" + fronteira + "--\r\n").encode()
    return bytes(corpo), "multipart/form-data; boundary=" + fronteira


def _erro_http(e: urllib.error.HTTPError) -> str:
    try:
        d = json.loads(e.read().decode("utf-8", "replace"))
        detalhe = (d.get("detail") or d.get("error") or d.get("message") or "") if isinstance(d, dict) else str(d)
        if isinstance(detalhe, dict):
            detalhe = detalhe.get("message") or detalhe.get("status") or str(detalhe)
    except Exception:
        detalhe = ""
    if e.code in (401, 403):
        dica = " Confira a chave da ElevenLabs nos Ajustes."
    elif e.code == 429:
        dica = " Limite da ElevenLabs atingido; espere um pouco."
    elif e.code == 422:
        dica = " A amostra pode estar curta, com ruído ou em formato não aceito."
    else:
        dica = ""
    return ("ElevenLabs respondeu " + str(e.code) + ": " + str(detalhe)[:200] + dica).strip()


def clonar_voz(nome: str, amostras: list[tuple[bytes, str]], cfg, consentimento: bool) -> dict:
    """Cria uma voz clonada. 'amostras' é [(bytes, mime)]. Exige consentimento explícito."""
    if not consentimento:
        raise ErroElevenLabs("é preciso confirmar que a voz é sua e que você autoriza a clonagem", 400)
    chave = _chave(cfg)
    if not chave:
        raise ErroElevenLabs("falta a chave da ElevenLabs (Ajustes → ElevenLabs)", 400)
    limpas = [(d, (m or "audio/wav").split(";")[0].lower()) for d, m in amostras if d]
    total = sum(len(d) for d, _ in limpas)
    if not limpas or total < 4000:
        raise ErroElevenLabs("grave pelo menos 10 segundos de fala limpa", 400)
    if total > LIMITE_AMOSTRA:
        raise ErroElevenLabs("a amostra passa de 12 MB; grave no máximo 60 segundos", 400)
    nome = re.sub(r"[^\w À-ÿ.'-]", "", str(nome or "")).strip()[:60] or "Minha voz"
    arquivos = []
    for i, (dados, mime) in enumerate(limpas):
        ext = _EXT.get(mime, "wav")
        arquivos.append(("files", "amostra" + (str(i + 1) if len(limpas) > 1 else "") + "." + ext, dados, mime))
    corpo, tipo = _multipart({"name": nome, "description": "Voz pessoal criada na LunderCode com consentimento"},
                             arquivos)
    req = urllib.request.Request(_base_eleven() + "/voices/add", data=corpo,
                                 headers={"xi-api-key": chave, "Content-Type": tipo, "Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            d = json.loads(r.read().decode("utf-8", "replace"))
    except urllib.error.HTTPError as e:
        raise ErroElevenLabs(_erro_http(e)) from None
    except (urllib.error.URLError, OSError, TimeoutError, ValueError) as e:
        raise ErroElevenLabs("não consegui falar com a ElevenLabs: " + str(e)[:140]) from e
    voz_id = str(d.get("voice_id") or "").strip()
    if not voz_id:
        raise ErroElevenLabs("a ElevenLabs não devolveu o id da voz")
    anterior = str(cfg["voz_clone_id"] or "").strip()
    cfg.atualizar({"voz_clone_id": voz_id, "voz_clone_nome": nome,
                   "voz_clone_consentimento": datetime.now(timezone.utc).isoformat(timespec="seconds")})
    if anterior and anterior != voz_id:
        try:
            apagar_voz_id(anterior, cfg)
        except ErroElevenLabs:
            pass  # a voz nova já funciona; a antiga pode ser apagada depois
    return {"ok": True, "voz_id": voz_id, "nome": nome}


def apagar_voz_id(voz_id: str, cfg) -> bool:
    chave = _chave(cfg)
    if not chave:
        raise ErroElevenLabs("falta a chave da ElevenLabs", 400)
    req = urllib.request.Request(_base_eleven() + "/voices/" + urllib.parse.quote(voz_id),
                                 method="DELETE", headers={"xi-api-key": chave, "Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=30):
            pass
    except urllib.error.HTTPError as e:
        if e.code != 404:
            raise ErroElevenLabs(_erro_http(e)) from None
    except (urllib.error.URLError, OSError, TimeoutError) as e:
        raise ErroElevenLabs("não consegui falar com a ElevenLabs: " + str(e)[:140]) from e
    return True


def apagar_voz(cfg, forcar: bool = False) -> dict:
    voz_id = str(cfg["voz_clone_id"] or "").strip()
    aviso = ""
    if voz_id and _chave(cfg):
        try:
            apagar_voz_id(voz_id, cfg)
        except ErroElevenLabs as e:
            if not forcar:
                raise
            aviso = "A voz foi removida daqui, mas a ElevenLabs não confirmou: " + str(e)
    cfg.atualizar({"voz_clone_id": "", "voz_clone_nome": "", "voz_clone_consentimento": ""})
    return {"ok": True, "aviso": aviso}


def listar_vozes(cfg) -> list[dict]:
    chave = _chave(cfg)
    if not chave:
        raise ErroElevenLabs("falta a chave da ElevenLabs", 400)
    req = urllib.request.Request(_base_eleven() + "/voices", headers={"xi-api-key": chave, "Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            d = json.loads(r.read().decode("utf-8", "replace"))
    except urllib.error.HTTPError as e:
        raise ErroElevenLabs(_erro_http(e)) from None
    except (urllib.error.URLError, OSError, TimeoutError, ValueError) as e:
        raise ErroElevenLabs("não consegui falar com a ElevenLabs: " + str(e)[:140]) from e
    itens = d.get("voices") if isinstance(d, dict) else []
    return [{"id": str(v.get("voice_id", "")), "nome": str(v.get("name", "")), "categoria": str(v.get("category", ""))}
            for v in (itens or []) if isinstance(v, dict) and v.get("voice_id")]


def _eleven_tts(texto: str, voz_id: str, cfg) -> bytes:
    chave = _chave(cfg)
    modelo = str(cfg["voz_clone_modelo"] or MODELOS_CLONE[0]).strip()
    if modelo not in MODELOS_CLONE:
        modelo = MODELOS_CLONE[0]
    dados = {"text": texto, "model_id": modelo,
             "voice_settings": {"stability": 0.5, "similarity_boost": 0.8, "use_speaker_boost": True}}
    req = urllib.request.Request(
        _base_eleven() + "/text-to-speech/" + urllib.parse.quote(voz_id) + "?output_format=mp3_44100_128",
        data=json.dumps(dados).encode(), headers={"xi-api-key": chave, "Content-Type": "application/json",
                                                  "Accept": "audio/mpeg"})
    try:
        with urllib.request.urlopen(req, timeout=45) as r:
            audio = r.read()
    except urllib.error.HTTPError as e:
        raise ErroElevenLabs(_erro_http(e)) from None
    except (urllib.error.URLError, OSError, TimeoutError) as e:
        raise ErroElevenLabs("não consegui falar com a ElevenLabs: " + str(e)[:140]) from e
    if not audio:
        raise ErroElevenLabs("a ElevenLabs devolveu áudio vazio")
    return audio


def pronto(cfg) -> bool:
    """Há chave e voz configuradas: o `/api/tts` pode falar pela ElevenLabs."""
    return bool(_chave(cfg) and str(cfg["voz_clone_id"] or "").strip())


def sintetizar(texto: str, cfg) -> tuple[bytes, str]:
    """(áudio mp3, mime) com a voz da ElevenLabs configurada."""
    texto = str(texto or "").strip()
    if not texto:
        raise ErroElevenLabs("sem texto", 400)
    if not pronto(cfg):
        raise ErroElevenLabs("a ElevenLabs não está configurada (chave e id da voz nos Ajustes)", 400)
    return _eleven_tts(texto[:LIMITE_TEXTO], str(cfg["voz_clone_id"]).strip(), cfg), "audio/mpeg"
