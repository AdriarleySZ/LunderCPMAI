import json
import pytest

from lundercode.cpm.calibracao import (
    ErroCalibracao, validar_faixas, salvar_calibracao, carregar_calibracao, registrar_teste_gesto,
)


CAMERA = [0.08, 0.15, 0.92, 0.62]
CATALOGO = [0.08, 0.70, 0.92, 0.91]


def test_valida_faixas_separadas():
    r = validar_faixas(CAMERA, CATALOGO)
    assert r["faixa_camera"] == CAMERA
    assert r["faixa_catalogo"] == CATALOGO


def test_recusa_faixas_sobrepostas():
    with pytest.raises(ErroCalibracao, match="separadas"):
        validar_faixas([0.1, 0.2, 0.9, 0.75], CATALOGO)


def test_recusa_catalogo_fora_da_parte_inferior():
    with pytest.raises(ErroCalibracao):
        validar_faixas(CAMERA, [0.1, 0.2, 0.9, 0.4])


def test_exige_confirmacao_explicita(tmp_path):
    with pytest.raises(ErroCalibracao, match="Confirme"):
        salvar_calibracao(tmp_path / "cal.json", CAMERA, CATALOGO, 960, 432)


def test_salva_e_recarrega_sem_liberar_gestos(tmp_path):
    path = tmp_path / "cal.json"
    salvo = salvar_calibracao(path, CAMERA, CATALOGO, 960, 432, confirmar=True)
    lido = carregar_calibracao(path)
    assert salvo["status"] == "areas_salvas_aguardando_testes"
    assert lido["faixa_camera"] == CAMERA
    assert lido["gestos_liberados"] is False
    assert json.loads(path.read_text())["captura"] == {"largura": 960, "altura": 432}


def test_arquivo_corrompido_nao_carrega(tmp_path):
    path = tmp_path / "cal.json"
    path.write_text("{")
    assert carregar_calibracao(path) is None


def test_registra_apenas_testes_visuais_confirmados(tmp_path):
    path = tmp_path / "cal.json"
    salvar_calibracao(path, CAMERA, CATALOGO, 960, 432, confirmar=True)
    visual = {"verificado": True, "mudou": True, "diferenca": 12.5}
    parcial = registrar_teste_gesto(path, "camera", visual, reconhecido=True)
    assert parcial["areas_calibradas"] is True
    assert parcial["testes_completos"] is False
    completo = registrar_teste_gesto(path, "vinyls", visual)
    assert completo["testes_completos"] is True
    assert carregar_calibracao(path)["testes"]["camera"]["verificado"] is True


def test_nao_registra_gesto_sem_mudanca_visual(tmp_path):
    path = tmp_path / "cal.json"
    salvar_calibracao(path, CAMERA, CATALOGO, 960, 432, confirmar=True)
    with pytest.raises(ErroCalibracao, match="confirmado visualmente"):
        registrar_teste_gesto(path, "vinyls", {"verificado": True, "mudou": False})


def test_camera_exige_reconhecimento_da_lateral(tmp_path):
    path = tmp_path / "cal.json"
    salvar_calibracao(path, CAMERA, CATALOGO, 960, 432, confirmar=True)
    with pytest.raises(ErroCalibracao, match="nova lateral"):
        registrar_teste_gesto(path, "camera", {"verificado": True, "mudou": True}, reconhecido=False)

def test_aceita_catalogo_encostado_na_borda_inferior():
    faixa = [0.0, 0.62, 1.0, 1.0]
    assert validar_faixas(CAMERA, faixa)["faixa_catalogo"] == faixa

 

def test_faixa_salva_tambem_serve_para_deslizar():
    from lundercode.cpm.vinyls import ErroVinyls, deslizar_catalogo

    class SemJogo:
        def status(self):
            return {"cpm_na_frente": False}

    with pytest.raises(ErroVinyls, match="primeiro plano"):
        deslizar_catalogo(SemJogo(), [0.0, 0.62, 1.0, 1.0])
