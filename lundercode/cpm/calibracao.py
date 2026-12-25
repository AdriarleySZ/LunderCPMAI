"""Calibração explícita das áreas de câmera e catálogo a partir de captura real."""
import json
from pathlib import Path


class ErroCalibracao(ValueError):
    pass


def _faixa(valor, nome, tipo):
    try:
        if not isinstance(valor, (list, tuple)) or len(valor) != 4:
            raise ValueError
        x1, y1, x2, y2 = map(float, valor)
    except (TypeError, ValueError):
        raise ErroCalibracao(f"Faixa de {nome} inválida.") from None
    if not (0 <= x1 < x2 <= 1 and 0 <= y1 < y2 <= 1):
        raise ErroCalibracao(f"Coordenadas de {nome} fora da tela.")
    largura, altura = x2 - x1, y2 - y1
    if tipo == "camera" and (y1 < 0.03 or y2 > 0.82 or largura < 0.30 or altura < 0.18):
        raise ErroCalibracao("Marque a área central do carro, sem incluir a faixa inferior. "
                             f"Seu quadrado vai de {y1:.0%} a {y2:.0%} da altura (permitido: 3% a 82%).")
    if tipo == "catalogo" and (y1 < 0.50 or largura < 0.30 or altura < 0.05 or altura > 0.45):
        raise ErroCalibracao("Marque somente a faixa inferior do catálogo Vinyls. "
                             f"Seu quadrado vai de {y1:.0%} a {y2:.0%} da altura, com {largura:.0%} da largura "
                             "(o topo precisa estar na metade de baixo; altura de 5% a 45%; largura mínima de 30%).")
    return [round(x1, 6), round(y1, 6), round(x2, 6), round(y2, 6)]


def validar_faixas(faixa_camera, faixa_catalogo):
    camera = _faixa(faixa_camera, "câmera", "camera")
    catalogo = _faixa(faixa_catalogo, "catálogo", "catalogo")
    separados = camera[3] <= catalogo[1] or catalogo[3] <= camera[1]
    if not separados:
        raise ErroCalibracao("As áreas da câmera e do catálogo precisam ficar separadas.")
    return {"faixa_camera": camera, "faixa_catalogo": catalogo}


def salvar_calibracao(caminho, faixa_camera, faixa_catalogo, largura, altura, confirmar=False):
    if confirmar is not True:
        raise ErroCalibracao("Confirme que as duas áreas foram marcadas na captura real do editor.")
    if isinstance(largura, bool) or isinstance(altura, bool) or not isinstance(largura, int) or not isinstance(altura, int):
        raise ErroCalibracao("Dimensões da captura inválidas.")
    if largura < 300 or altura < 300 or largura > 10000 or altura > 10000:
        raise ErroCalibracao("A captura precisa ter dimensões válidas.")
    faixas = validar_faixas(faixa_camera, faixa_catalogo)
    dados = {"schema": "lundercode.cpm.calibracao/1", **faixas,
             "captura": {"largura": largura, "altura": altura},
             "status": "areas_salvas_aguardando_testes",
             "testes": {"camera": None, "vinyls": None},
             "gestos_liberados": False}
    destino = Path(caminho)
    destino.parent.mkdir(parents=True, exist_ok=True)
    temporario = destino.with_suffix(destino.suffix + ".tmp")
    temporario.write_text(json.dumps(dados, ensure_ascii=False, indent=2), encoding="utf-8")
    temporario.replace(destino)
    return dados


def carregar_calibracao(caminho):
    try:
        dados = json.loads(Path(caminho).read_text(encoding="utf-8"))
        if dados.get("schema") != "lundercode.cpm.calibracao/1":
            return None
        testes = dados.get("testes") if isinstance(dados.get("testes"), dict) else {}
        return {**validar_faixas(dados["faixa_camera"], dados["faixa_catalogo"]),
                "captura": dados["captura"], "status": dados.get("status"),
                "testes": {"camera": testes.get("camera"), "vinyls": testes.get("vinyls")},
                "gestos_liberados": False}
    except (OSError, ValueError, TypeError, KeyError):
        return None


def registrar_teste_gesto(caminho, nome, validacao, reconhecido=True):
    """Persiste somente testes confirmados por mudança visual real."""
    if nome not in ("camera", "vinyls"):
        raise ErroCalibracao("Tipo de teste de gesto desconhecido.")
    if not isinstance(validacao, dict) or validacao.get("verificado") is not True or validacao.get("mudou") is not True:
        raise ErroCalibracao("O gesto não foi confirmado visualmente; teste não registrado.")
    if nome == "camera" and reconhecido is not True:
        raise ErroCalibracao("A câmera se moveu, mas a nova lateral não foi reconhecida.")
    dados = carregar_calibracao(caminho)
    if dados is None:
        raise ErroCalibracao("As áreas da câmera e dos Vinyls ainda não foram salvas.")
    testes = dados.get("testes") or {"camera": None, "vinyls": None}
    testes[nome] = {"verificado": True, "mudou": True}
    completo = all(isinstance(testes.get(k), dict) and testes[k].get("verificado") is True for k in ("camera", "vinyls"))
    bruto = json.loads(Path(caminho).read_text(encoding="utf-8"))
    bruto["testes"] = testes
    bruto["status"] = "testes_visuais_aprovados" if completo else "aguardando_teste_" + ("vinyls" if nome == "camera" else "camera")
    destino = Path(caminho)
    temporario = destino.with_suffix(destino.suffix + ".tmp")
    temporario.write_text(json.dumps(bruto, ensure_ascii=False, indent=2), encoding="utf-8")
    temporario.replace(destino)
    return {"testes": testes, "areas_calibradas": True, "testes_completos": completo, "gestos_liberados": False}
