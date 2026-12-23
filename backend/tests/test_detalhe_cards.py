"""Listas que abrem no clique dos cards — o total da lista tem que ser o número do card."""

import datetime

import pandas as pd

from backend import detalhe_cards as D
from backend import historico, indicadores

DIA = datetime.date(2026, 12, 18)
CAD = {"6036": ("Lucas Amancio", "LUCAS AMANCIO"), "5427": ("Rogerio", "")}


def _mb51(linhas, **extra):
    """linhas: (data, depósito, bwart, material, qtd, valor, referência, usuário, reserva, ordem)"""
    return pd.DataFrame([{
        "Material": m, "Texto breve material": f"MAT {m}", "UM registro": "UN", "Qtd.  UM registro": q, "Montante em MI": v,
        "Referência": ref, "Nome do usuário": u, "Reserva": r, "Ordem": o, "Centro custo": None,
        "_bwart_norm": b, "_data_norm": d, "_deposito_norm": dep, **{k: x[i] for k, x in extra.items()},
    } for i, (d, dep, b, m, q, v, ref, u, r, o) in enumerate(linhas)])


LINHAS = [
    (DIA, "D009", "201", 100.0, -3, -187.47, None, 6036, 368555.0, None),
    (DIA, "D009", "261", 200.0, -1, -10.0, None, "9999", 365778.0, 40169491.0),
    (DIA, "D016", "601", 300.0, 0, 0, None, "JOBUSER", None, None),
    (DIA, "D009", "202", 100.0, 1, 62.49, None, 5427, 368047.0, None),
    (DIA, "D009", "101", 400.0, 2, 50.0, "4417-1", "RFCUSER", None, None),
    (DIA, "D009", "101", 401.0, 1, 5.0, "4417-1", "RFCUSER", None, None),
    (DIA, "D009", "835", 402.0, 1, 5.0, "99-1", "RFCUSER", None, None),
    (DIA + datetime.timedelta(days=1), "D009", "201", 500.0, -1, -1.0, None, 6036, None, None),
]


def _zmm(linhas):
    return pd.DataFrame([{"Material": m, "Denom.": f"MAT {m}", "Unidade": "UN", "Util.livre": q, "Val.total": v, "Pos.dpst.": e, "Tp.MRP": "VB", "Pt.reabast": 2, "Estq.máx.": 5}
                         for m, q, v, e in linhas])


def test_total_da_lista_e_o_numero_do_card():
    mb = _mb51(LINHAS)
    lista, card = D.montar_dia(mb, DIA, CAD), historico._calcular_dia(mb, DIA)
    for dep in ("D009", "D016"):
        s = dep.lower()
        assert len(lista["atendidas"][dep]) == card[f"linhas_atendidas_{s}"]
        assert len(lista["estornos"][dep]) == card[f"estornos_{s}"]
        assert len({x["n"] for x in lista["recebimentos"][dep]}) == card[f"recebimentos_{s}"]


def test_linha_sem_sinal_e_matricula_fora_do_cadastro_e_marcada():
    a, b = D.montar_dia(_mb51(LINHAS), DIA, CAD)["atendidas"]["D009"]
    assert a == {"m": "100", "d": "MAT 100", "q": 3.0, "u": "UN", "v": 187.47, "p": "Lucas Amancio", "t": "201", "r": "368555"}
    assert b["p"] == "Sem cadastro" and b["o"] == "40169491"


def test_recebimento_com_pedido_fornecedor_e_endereco():
    n = len(LINHAS)
    mb = _mb51(LINHAS, **{D.COL_PEDIDO: [4500192161.0] * n, D.COL_FORNECEDOR: [101750.0] * n})
    zmm = _zmm([(400.0, 1, 1.0, "0200408202"), (401.0, 1, 1.0, None)])
    rec = {x["m"]: x for x in D.montar_dia(mb, DIA, CAD, zmm, fornecedores={"101750": "Vtech"})["recebimentos"]["D009"]}
    assert (rec["400"]["f"], rec["400"]["b"], rec["400"]["e"]) == ("Vtech", "4500192161", "0200408202")
    assert rec["401"]["e"] == "" and "e" not in rec["402"]


def test_nomes_do_sap_sem_sobrenome_nem_matricula():
    p = D.Pessoas({"1869": ("Luiz Sergio", "LUIZ SOUZA"), "4236": ("Milton", "")}, {
        "1869": ("LUIZ SERGIO DE SOUZA", "ALMOXARIFADO"), "LOSOUZA": ("LUIZ SERGIO DE SOUZA", "ALMOXARIFADO"),
        "6109": ("GABRIELE REIS DE JESUS", "COE - TRIBUTÁRIO"), "7": ("MILTON DIAS", "CSC"), "8": ("GABRIELE ALVES", "")})
    assert [p.nome(u) for u in ("LOSOUZA", "6109", "7", "8", "9999", "RFCUSER")] == \
        ["Luiz Sergio", "Gabriele", "Milton D.", "Gabriele A.", "Sem cadastro", "Recebimento"]
    assert (p.setor("6109"), p.setor("7"), p.setor("9999")) == ("Tributário", "CSC", "")
    assert D.sem_cadastro(_mb51(LINHAS), DIA, D.Pessoas(CAD)) == [("9999", 1, 10.0)]


def test_hora_aparece_e_ordena_so_quando_a_mb51_traz():
    mb = _mb51(LINHAS[:2], **{D.COL_HORA: [datetime.time(14, 3, 6), datetime.time(7, 52, 4)]})
    assert [x["h"] for x in D.montar_dia(mb, DIA, CAD)["atendidas"]["D009"]] == ["07:52", "14:03"]


def test_sem_endereco_igual_ao_indicador_e_conta_desde_quando(tmp_path):
    z = _zmm([("1", 2, 10, None), ("2", 0, 0, None), ("3", 1, 5, "0300101101")])
    mb = _mb51(LINHAS)
    D.gravar_dia(str(tmp_path), mb, DIA, CAD, z)
    segunda = datetime.date(2026, 12, 21)
    z2 = _zmm([("1", 2, 10, " "), ("4", 1, 99, None)])
    D.gravar_dia(str(tmp_path), mb, segunda, CAD, z2)
    itens = D.ler_dia(str(tmp_path), "2026-12-21")["sem_endereco"]
    assert len(itens) == indicadores.itens_sem_endereco(z2)
    assert [(i["m"], i["desde"]) for i in itens] == [("1", "2026-12-18"), ("4", "2026-12-21")]


def test_regravar_sem_zmm_preserva_a_lista_de_endereco(tmp_path):
    mb = _mb51(LINHAS)
    D.gravar_dia(str(tmp_path), mb, DIA, CAD, _zmm([("1", 2, 10, None)]))
    D.gravar_dia(str(tmp_path), mb, DIA, CAD)
    assert len(D.ler_dia(str(tmp_path), "2026-12-18")["sem_endereco"]) == 1
    assert D.ler_dia(str(tmp_path), "2026-01-01") is None


def test_mrp_zero_igual_ao_indicador_com_saidas_recentes_primeiro():
    antigo = (DIA - datetime.timedelta(days=90), "D009", "201", 700.0, -1, -1.0, None, 6036, None, None)
    zmm = _zmm([(700.0, 0, 0, "A1"), (100.0, 0, 0, None), (200.0, 3, 9.0, "A2")])
    itens = D.montar_dia(_mb51([*LINHAS, antigo]), DIA, CAD, zmm)["mrp_zero"]
    assert len(itens) == indicadores.itens_mrp_saldo_zero(zmm)
    assert [(i["m"], i["n"], i["s"]) for i in itens] == [("100", 1, "2026-12-18"), ("700", 0, "")]
    assert D.montar_dia(_mb51(LINHAS), DIA, CAD)["mrp_zero"] is None
