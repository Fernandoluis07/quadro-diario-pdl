"""Baixar extrações do SAP: conferência, troca da planilha oficial e filtros — sem abrir o SAP."""

import pandas as pd
import pytest

from backend import extrair_sap as E


class _Campo:
    def __init__(self, id_, texto):
        self.Id, self.Type, self.text = f"/app/con[0]/ses[0]/wnd[0]/usr/{id_}", "GuiCTextField", texto

    @property
    def Text(self):  # o COM do SAP não diferencia maiúscula: Text e text são o mesmo campo
        return self.text


class _Filhos(list):
    Count = property(len)

    def __call__(self, i):
        return self[i]


class _Tela:
    def __init__(self, campos):
        self.Children = _Filhos(_Campo(k, v) for k, v in campos.items())

    def findById(self, _):
        return self


ESPERADO = {"WERKS-LOW": "2003", "ALV_DEF": "/QUADROPDL"}


def test_limpa_material_que_o_sap_preencheu_da_memoria():
    tela = _Tela({"ctxtMATNR-LOW": "804427", "ctxtWERKS-LOW": "2003", "ctxtALV_DEF": "/QUADROPDL"})
    E._acertar_filtros(tela, ESPERADO)
    assert tela.Children(0).Text == "" and tela.Children(1).Text == "2003"


def test_recusa_filtro_esperado_com_valor_errado():
    with pytest.raises(E.ExtracaoError, match="filtros"):
        E._acertar_filtros(_Tela({"ctxtWERKS-LOW": "2001", "ctxtALV_DEF": "/QUADROPDL"}), ESPERADO)


@pytest.mark.parametrize("nome,nova,atual,passa", [
    ("ZMM028", 95, 100, True), ("ZMM028", 80, 100, False), ("MB25", 40, 100, True), ("MB25", 1, 169, False)])
def test_conferir_recusa_planilha_que_encolheu(tmp_path, monkeypatch, nome, nova, atual, passa):
    oficial = tmp_path / "oficial.xlsx"
    oficial.write_text("x")
    linhas = {"nova": nova, str(oficial): atual}
    monkeypatch.setattr(E, "_ler", lambda n, c: pd.DataFrame({"Reserva": range(linhas[c])}))
    if passa:
        E.conferir(nome, "nova", str(oficial))
    else:
        with pytest.raises(E.ExtracaoError, match="linhas"):
            E.conferir(nome, "nova", str(oficial))


def test_publicar_troca_e_falha_mantem_a_oficial(tmp_path, monkeypatch):
    local, oficial = tmp_path / "SAP_MB51.xlsx", tmp_path / "MB51.xlsx"
    local.write_text("nova")
    oficial.write_text("antiga")

    def aberta(*_):
        raise PermissionError
    with monkeypatch.context() as m:
        m.setattr(E.os, "replace", aberta)
        with pytest.raises(E.ExtracaoError, match="ABERTA"):
            E.publicar(str(local), str(oficial))
    assert oficial.read_text() == "antiga" and not (tmp_path / "MB51.xlsx.tmp").exists()
    E.publicar(str(local), str(oficial))
    assert oficial.read_text() == "nova"
