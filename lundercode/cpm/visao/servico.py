"""Ações da visão chamadas por /api/cpm."""
import base64
import binascii
import threading
import time

from ...config import pasta_dados
from . import nuvem, controles_editor
from .base import abrir, jpg, ocr, selo
from .telas import PALAVRAS, Reconhecedor, assinatura, semelhanca
from .templates import Templates
from ..motor import MotorPlotagem
from ..veiculos import adaptar_plot as adaptar_veiculo_plot
from ..vinyls import deslizar_catalogo
from ..camera import mover_camera_lateral
from ..bilateral import criar_plano_dois_lados, ajustar_lado_oposto
from ..calibracao import salvar_calibracao, carregar_calibracao, registrar_teste_gesto
from ..zoom import ajustar_enquadramento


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
    global motor_plotagem, ultima_referencia_plot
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
    if nome == "calibrar_faixas_editor":
        if not corpo.get("imagem"):
            raise ValueError("Envie uma captura de tela real do editor CPM.")
        img = _imagem(corpo, driver)
        dados = salvar_calibracao(
            pasta_dados() / "cpm-calibracao-editor.json",
            corpo.get("faixa_camera"), corpo.get("faixa_catalogo"),
            img.width, img.height, corpo.get("confirmar_calibracao") is True,
        )
        return {"ok": True, "calibracao": dados,
                "aviso": "Áreas salvas; ainda falta testar os gestos no CPM real."}
    if nome == "calibrar_faixas_editor_auto":
        if corpo.get("permitir_nuvem") is not True:
            raise ValueError("Autorize o envio da captura atual ao Gemini para reconhecer o editor.")
        if not driver.status().get("cpm_na_frente"):
            raise ValueError("Abra o Car Parking Multiplayer e deixe o editor de Vinyls visível.")
        img = _imagem({}, driver)
        preview = base64.b64encode(jpg(img)).decode("ascii")
        resultado = nuvem.analisar_editor_diagnostico(gemini, img)
        diagnostico = resultado.get("diagnostico") or {}
        if not resultado.get("ok"):
            return {"ok": False,
                    "motivo_rejeicao": resultado.get("motivo_rejeicao", "Áreas não validadas."),
                    "diagnostico": diagnostico,
                    "preview_image": preview,
                    "calibracao_salva": False}
        faixas = resultado
        # Só persiste depois de validar editor, geometria e confiança >= 0,85 nas duas áreas.
        try:
            dados = salvar_calibracao(
                pasta_dados() / "cpm-calibracao-editor.json",
                faixas["faixa_camera"], faixas["faixa_catalogo"],
                img.width, img.height, confirmar=True,
            )
        except ValueError as exc:
            return {"ok": False, "motivo_rejeicao": str(exc),
                    "diagnostico": diagnostico, "preview_image": preview,
                    "calibracao_salva": False}
        return {"ok": True, "calibracao": dados,
                "confiancas": {"camera": faixas["confianca_camera"], "catalogo": faixas["confianca_catalogo"]},
                "diagnostico": diagnostico,
                "preview_image": preview,
                "aviso": "Captura analisada. As áreas foram salvas; os gestos continuam bloqueados até os testes visuais reais."}
    if nome == "analisar_controles_editor":
        if corpo.get("permitir_nuvem") is not True:
            raise ValueError("Autorize o envio da captura atual ao Gemini para reconhecer os controles.")
        if not driver.status().get("cpm_na_frente"):
            raise ValueError("Abra o Car Parking Multiplayer e deixe o editor de Vinyls visível.")
        img = _imagem({}, driver)
        try:
            controles = controles_editor.analisar(gemini, img)
        except ValueError as exc:
            return {"ok": False, "motivo_rejeicao": str(exc),
                    "preview_image": base64.b64encode(jpg(img)).decode("ascii")}
        return {"ok": True, "controles": controles,
                "preview_image": base64.b64encode(jpg(img)).decode("ascii"),
                "aviso": "Mapa visual somente para diagnóstico. Nenhum toque foi executado e a plotagem continua bloqueada até validar cada ação no CPM real."}
    if nome == "status_calibracao_editor":
        dados = carregar_calibracao(pasta_dados() / "cpm-calibracao-editor.json")
        testes = (dados or {}).get("testes") or {}
        return {"calibrada": bool(dados), "areas_calibradas": bool(dados),
                "teste_camera_aprovado": bool((testes.get("camera") or {}).get("verificado")),
                "teste_vinyls_aprovado": bool((testes.get("vinyls") or {}).get("verificado")),
                "testes_completos": all(bool((testes.get(k) or {}).get("verificado")) for k in ("camera", "vinyls")),
                "calibracao": dados, "gestos_liberados": False}
    if nome == "mover_camera_lateral":
        if corpo.get("confirmar_tela_editor") is not True:
            raise ValueError("Confirme que o editor do carro está aberto antes de mover a câmera.")
        calibracao = carregar_calibracao(pasta_dados() / "cpm-calibracao-editor.json")
        faixa = corpo.get("faixa_camera") or (calibracao or {}).get("faixa_camera")
        return mover_camera_lateral(driver, faixa, corpo.get("direcao", "esquerda"),
                                    corpo.get("duracao_ms", 650))
    if nome == "girar_camera_e_reconhecer":
        if corpo.get("confirmar_tela_editor") is not True or corpo.get("permitir_nuvem") is not True:
            raise ValueError("Confirme o editor aberto e autorize a análise da captura pelo Gemini.")
        lado_atual = corpo.get("lado_atual")
        if lado_atual not in ("left", "right"):
            raise ValueError("Informe se a câmera mostra atualmente a lateral esquerda ou direita.")
        calibracao = carregar_calibracao(pasta_dados() / "cpm-calibracao-editor.json")
        faixa = corpo.get("faixa_camera") or (calibracao or {}).get("faixa_camera")
        movimento = mover_camera_lateral(driver, faixa, corpo.get("direcao", "esquerda"),
                                         corpo.get("duracao_ms", 650))
        if not movimento.get("validacao_visual", {}).get("mudou"):
            detalhe = movimento.get("validacao_visual", {}).get("motivo", "Mudança visual não confirmada.")
            raise ValueError("CÂMERA NÃO VALIDADA: " + detalhe + " Ajuste a área azul para cobrir somente a visualização do carro e repita.")
        time.sleep(1.0)
        img = _imagem({}, driver)
        vista = nuvem.analisar_carroceria(gemini, img)
        esperada = "lateral_direita" if lado_atual == "left" else "lateral_esquerda"
        reconhecida = vista.get("vista") == esperada and vista.get("confianca", 0) >= 0.75
        if reconhecida:
            registrar_teste_gesto(
                pasta_dados() / "cpm-calibracao-editor.json", "camera",
                movimento.get("validacao_visual", {}), reconhecido=True,
            )
        return {"ok": reconhecida, "movimento": movimento, "carroceria": vista,
                "lado_esperado": esperada,
                "aviso": None if reconhecida else "A nova lateral não foi reconhecida com confiança suficiente. Não prossiga com os adesivos."}
    if nome == "deslizar_catalogo_vinyls":
        if corpo.get("confirmar_tela_vinyls") is not True:
            raise ValueError("Confirme que o editor Vinyls está aberto antes de deslizar.")
        calibracao = carregar_calibracao(pasta_dados() / "cpm-calibracao-editor.json")
        faixa = corpo.get("faixa_catalogo") or (calibracao or {}).get("faixa_catalogo")
        resultado = deslizar_catalogo(driver, faixa, corpo.get("direcao", "esquerda"),
                                     corpo.get("duracao_ms", 420))
        if not resultado.get("validacao_visual", {}).get("mudou"):
            detalhe = resultado.get("validacao_visual", {}).get("motivo", "Mudança visual não confirmada.")
            raise ValueError("CATÁLOGO VINYLS NÃO VALIDADO: " + detalhe + " Refaça a marcação roxa sobre os itens do catálogo.")
        registrar_teste_gesto(
            pasta_dados() / "cpm-calibracao-editor.json", "vinyls",
            resultado.get("validacao_visual", {}),
        )
        return resultado
    if nome == "preparar_plot":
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
    if nome == "ajustar_zoom_enquadramento":
        if corpo.get("confirmar_tela_editor") is not True or corpo.get("permitir_nuvem") is not True:
            raise ValueError("Confirme o editor aberto e autorize a análise visual pelo Gemini.")
        calibracao = carregar_calibracao(pasta_dados() / "cpm-calibracao-editor.json")
        faixa = corpo.get("faixa_camera") or (calibracao or {}).get("faixa_camera")
        if not faixa:
            raise ValueError("Calibre primeiro a área central da câmera.")
        vista = corpo.get("vista_esperada")
        resultado = ajustar_enquadramento(
            driver, faixa, lambda: _imagem({}, driver),
            lambda img: nuvem.analisar_carroceria(gemini, img),
            vista_esperada=vista, max_ajustes=corpo.get("max_ajustes", 4),
        )
        img = resultado.pop("imagem")
        resultado.pop("carroceria", None)
        return {**resultado, "preview_image": base64.b64encode(jpg(img)).decode("ascii")}
    if nome == "validar_lado_oposto":
        if corpo.get("permitir_nuvem") is not True or corpo.get("confirmar_tela_editor") is not True:
            raise ValueError("Confirme o editor aberto e autorize a análise da captura pelo Gemini.")
        with trava_plotagem:
            referencia = ultima_referencia_plot
        if referencia is None:
            raise ValueError("Prepare primeiro o plot bilateral.")
        calibracao = carregar_calibracao(pasta_dados() / "cpm-calibracao-editor.json")
        faixa = corpo.get("faixa_camera") or (calibracao or {}).get("faixa_camera")
        if not faixa:
            raise ValueError("Calibre a área da câmera antes de ajustar o segundo lado.")
        lado = referencia.get("bilateral", {}).get("generated_side")
        vista_esperada = "lateral_esquerda" if lado == "left" else "lateral_direita"
        enquadramento = ajustar_enquadramento(
            driver, faixa, lambda: _imagem({}, driver),
            lambda img: nuvem.analisar_carroceria(gemini, img),
            vista_esperada=vista_esperada, max_ajustes=4,
        )
        img, carroceria = enquadramento.pop("imagem"), enquadramento.pop("carroceria")
        ajustada = ajustar_lado_oposto(referencia, carroceria)
        with trava_plotagem:
            ultima_referencia_plot = ajustada
            motor_plotagem = MotorPlotagem(ajustada)
            estado = motor_plotagem.status()
        return {"referencia": ajustada, "carroceria_lado_oposto": carroceria,
                "ajuste_zoom": enquadramento,
                "preview_image": base64.b64encode(jpg(img)).decode("ascii"),
                "plot": estado, "execucao_habilitada": False,
                "revisao_visual_obrigatoria": True}
    if nome == "adaptar_plot":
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
        adaptada = adaptar_veiculo_plot(referencia, carroceria)
        with trava_plotagem:
            ultima_referencia_plot = adaptada
            motor_plotagem = MotorPlotagem(adaptada)
            estado = motor_plotagem.status()
        return {"referencia": adaptada, "carroceria_destino": carroceria, "plot": estado,
                "aviso": adaptada["adaptation"]["warning"],
                "foto_adaptada": base64.b64encode(jpg(imagem_destino)).decode("ascii")}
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
