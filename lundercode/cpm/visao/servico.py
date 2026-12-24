"""Ações da visão chamadas por /api/cpm."""
import base64
import binascii
import threading

from ...config import pasta_dados
from . import nuvem
from .base import abrir, jpg, ocr, selo
from .telas import PALAVRAS, Reconhecedor, assinatura, semelhanca
from .templates import Templates
from ..motor import MotorPlotagem
from ..veiculos import adaptar_plot as adaptar_veiculo_plot
from ..vinyls import deslizar_catalogo
from ..camera import mover_camera_lateral
from ..bilateral import criar_plano_dois_lados


ultimo = {}
ocupado = threading.Lock()   # uma análise por vez
vista_anterior = {}
motor_plotagem = None
ultima_referencia_plot = None
trava_plotagem = threading.RLock()


def _imagem(corpo, driver):
    if corpo.get("imagem"):
        try:
            return abrir(base64.b64decode(corpo["imagem"], validate=True))
        except binascii.Error:
            raise ValueError("Imagem em base64 inválida.") from None
    try:
        dados = driver.quadro()
    except Exception as e:   # exceções Java chegam aqui
        raise ValueError(f"Falha na captura: {e}") from None
    if not dados:
        raise ValueError("Sem captura. Autorize a captura de tela ou envie uma imagem.")
    return abrir(dados)


def _analisar(img, driver):
    return Reconhecedor(pasta_dados() / "cpm-telas.json").reconhecer(img, ocr(jpg(img), driver), _templates())


def _templates():
    return Templates(pasta_dados() / "cpm-icones.json")


def _carroceria(gemini, img):
    r, sig = nuvem.analisar_carroceria(gemini, img), assinatura(img)
    antes = vista_anterior.get("v")
    mudou = None if antes is None else (antes[0] != r["vista"] or semelhanca(antes[1], sig) < .85)
    vista_anterior["v"] = (r["vista"], sig)
    return {**r, "perspectiva_mudou": mudou}


def _depois(driver):
    try:
        if not driver.status()["cpm_na_frente"]:
            raise ValueError("O Car Parking não estava na frente.")
        ultimo.update(resultado=_analisar(_imagem({}, driver), driver))
    except Exception as e:
        ultimo.update(resultado=selo({"erro": str(e)}, 0))


def acao(nome, corpo, driver, gemini):
    if nome in ("analisar", "calibrar", "calibrar_icone"):
        if not ocupado.acquire(blocking=False):
            raise ValueError("Já há uma análise em andamento.")
        try:
            return _acao(nome, corpo, driver, gemini)
        finally:
            ocupado.release()
    return _acao(nome, corpo, driver, gemini)


def _acao(nome, corpo, driver, gemini):
    if nome == "calibrar_icone":
        if not corpo.get("imagem"):
            raise ValueError("Escolha a captura usada para marcar o ícone.")
        if corpo.get("rotulo") not in PALAVRAS:
            raise ValueError("Tela desconhecida.")
        _templates().calibrar(corpo.get("nome"), corpo["rotulo"], _imagem(corpo, driver), corpo.get("caixa"))
        return {"ok": True, "icone": corpo.get("nome")}
    if nome == "analisar":
        return _analisar(_imagem(corpo, driver), driver)
    if nome == "analisar_em_8s":
        ultimo.clear()
        threading.Timer(8, _depois, [driver]).start()
        return {"ok": True, "aviso": "Abra o CPM; depois volte e toque em Ver último resultado."}
    if nome == "resultado":
        return ultimo.get("resultado") or {"aviso": "Ainda sem resultado."}
    if nome == "calibrar":
        img = _imagem(corpo, driver)
        Reconhecedor(pasta_dados() / "cpm-telas.json").calibrar(corpo.get("rotulo"), img, ocr(jpg(img), driver))
        return {"ok": True, "calibrado": corpo.get("rotulo")}
    if nome == "mover_camera_lateral":
        if corpo.get("confirmar_tela_editor") is not True:
            raise ValueError("Confirme que o editor do carro está aberto antes de mover a câmera.")
        return mover_camera_lateral(driver, corpo.get("faixa_camera"),
                                    corpo.get("direcao", "esquerda"),
                                    corpo.get("duracao_ms", 650))
    if nome == "deslizar_catalogo_vinyls":
        if corpo.get("confirmar_tela_vinyls") is not True:
            raise ValueError("Confirme que o editor Vinyls está aberto antes de deslizar.")
        return deslizar_catalogo(driver, corpo.get("faixa_catalogo"),
                                 corpo.get("direcao", "esquerda"),
                                 corpo.get("duracao_ms", 420))
    if nome == "preparar_plot":
        global motor_plotagem, ultima_referencia_plot
        if corpo.get("permitir_nuvem") is not True:
            raise ValueError("Marque a permissão para enviar a imagem ao Gemini.")
        if not corpo.get("imagem"):
            raise ValueError("Escolha a imagem de referência do plot.")
        referencia = nuvem.analisar_referencia(gemini, _imagem(corpo, driver))
        if corpo.get("plotar_dois_lados", True):
            referencia = criar_plano_dois_lados(referencia)
        with trava_plotagem:
            ultima_referencia_plot = referencia
            motor_plotagem = MotorPlotagem(referencia)
            estado = motor_plotagem.status()
        return {"referencia": referencia, "plot": estado}
    if nome == "adaptar_plot":
        global motor_plotagem, ultima_referencia_plot
        if corpo.get("permitir_nuvem") is not True:
            raise ValueError("Marque a permissão para enviar a imagem do veículo ao Gemini.")
        if not corpo.get("imagem_destino"):
            raise ValueError("Envie uma imagem do veículo de destino.")
        with trava_plotagem:
            referencia = ultima_referencia_plot
        if referencia is None:
            raise ValueError("Analise primeiro a imagem do plot de origem.")
        imagem_destino = _imagem({"imagem": corpo["imagem_destino"]}, driver)
        carroceria = nuvem.analisar_carroceria(gemini, imagem_destino)
        adaptada = adaptar_veiculo_plot(
            referencia, carroceria,
            corpo.get("veiculo_origem", "nissan_gtr_r35"),
            corpo.get("veiculo_destino", "nissan_silvia_s12"),
        )
        with trava_plotagem:
            ultima_referencia_plot = adaptada
            motor_plotagem = MotorPlotagem(adaptada)
            estado = motor_plotagem.status()
        return {"referencia": adaptada, "carroceria_destino": carroceria, "plot": estado}
    if nome in ("status_plot", "comecar_plot", "pausar_plot", "cancelar_plot"):
        with trava_plotagem:
            if motor_plotagem is None:
                raise ValueError("Nenhum plano foi preparado. Gere primeiro o plano do plot.")
            if nome == "comecar_plot":
                estado = motor_plotagem.iniciar()
            elif nome == "pausar_plot":
                estado = motor_plotagem.pausar()
            elif nome == "cancelar_plot":
                estado = motor_plotagem.cancelar()
            else:
                estado = motor_plotagem.status()
            return {"plot": estado}
    if nome in ("carroceria", "referencia"):
        if corpo.get("permitir_nuvem") is not True:
            raise ValueError("Marque a permissão para enviar a imagem ao Gemini.")
        if nome == "referencia" and not corpo.get("imagem"):
            raise ValueError("Escolha a imagem de referência.")
        f = nuvem.analisar_referencia if nome == "referencia" else _carroceria
        return f(gemini, _imagem(corpo, driver))
    return None
