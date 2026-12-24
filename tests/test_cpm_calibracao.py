import json
import pytest

from lundercode.cpm.calibracao import (
    ErroCalibracao, validar_faixas, salvar_calibracao, carregar_calibracao,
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
    assert salvo["status"] == "aguardando_teste_no_aparelho"
    assert lido["faixa_camera"] == CAMERA
    assert lido["gestos_liberados"] is False
    assert json.loads(path.read_text())["captura"] == {"largura": 960, "altura": 432}


def test_arquivo_corrompido_nao_carrega(tmp_path):
    path = tmp_path / "cal.json"
    path.write_text("{")
    assert carregar_calibracao(path) is None
