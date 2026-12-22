r"""Listas que abrem no clique dos cards do site (Fernando 2026-12-22): Linhas Atendidas, Estornos
e Recebimentos (D009/D016) e Itens sem Endereço.

Um arquivo por dia em detalhe/AAAA-MM-DD.js, carregado pelo index.html só quando alguém clica —
embutir tudo no index.html dobraria o tamanho da página. É .js (window.DETALHE_DIA[dia] = {...})
e não .json porque o site também é aberto direto da pasta, onde o navegador bloqueia fetch().

As listas usam os MESMOS filtros dos indicadores (config.BWART_*, indicadores.itens_sem_endereco),
então o total da lista é o número do card. Itens sem Endereço vem da ZMM028, que é foto do dia:
não existe para dias anteriores à entrada desta função (lista = None).

As colunas "Hora do registro" e "Fornecedor" só aparecem se estiverem no layout da MB51 no SAP.

Uso (preencher dias já congelados):
    python -m backend.detalhe_cards --data-inicio 01/04/2026
"""

from __future__ import annotations

import argparse
import datetime
import json
import os

import pandas as pd

from . import config, congelar, extratos, indicadores
from .checklist_bipagem import _cod, carregar_matriculas

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PASTA = "detalhe"
COL_HORA, COL_FORNECEDOR = "Hora do registro", "Fornecedor"
_SISTEMA = {"RFCUSER": "Recebimento", "JOBUSER": "Estorno NF"}


def _num(v) -> float:
    n = pd.to_numeric(v, errors="coerce")
    return 0.0 if pd.isna(n) else float(n)


def _hora(v) -> str:
    return "" if pd.isna(v) else str(v).strip().split(" ")[-1][:5]


def _linhas(df: pd.DataFrame, cad: dict) -> list[dict]:
    """Uma entrada por linha da MB51. Chaves curtas: são milhares de linhas publicadas."""
    linhas = []
    for r in df.to_dict("records"):
        usuario = _cod(r["Nome do usuário"])
        linha = {
            "m": _cod(r["Material"]), "d": _cod(r["Texto breve material"]),
            "q": abs(_num(r["Qtd.  UM registro"])), "u": _cod(r["UM registro"]),
            "v": round(abs(_num(r["Montante em MI"])), 2),
            # matrícula fora do cadastro não é publicada
            "p": _SISTEMA.get(usuario) or cad.get(usuario, ("",))[0] or "Outro usuário",
            "t": r["_bwart_norm"],
        }
        opcionais = {
            "r": _cod(r.get("Reserva")), "o": _cod(r.get("Ordem")), "c": _cod(r.get("Centro custo")),
            "h": _hora(r.get(COL_HORA)), "f": _cod(r.get(COL_FORNECEDOR)),
        }
        linhas.append({**linha, **{k: v for k, v in opcionais.items() if v}})
    return sorted(linhas, key=lambda x: x.get("h", ""))  # estável: sem hora, fica a ordem da MB51


def _sem_endereco(zmm028_d009: pd.DataFrame, dia: datetime.date, anterior: dict | None) -> list[dict]:
    """Mesmo filtro de indicadores.itens_sem_endereco. `desde`: primeiro dia seguido em que o
    material apareceu nesta lista (herdado do dia útil anterior)."""
    end = zmm028_d009["Pos.dpst."]
    sem = zmm028_d009.loc[(indicadores._util_livre(zmm028_d009) != 0) & (end.isna() | end.astype(str).str.strip().isin(["", "nan"]))]
    desde = {i["m"]: i["desde"] for i in (anterior or {}).get("sem_endereco") or []}
    itens = [{
        "m": _cod(r["Material"]), "d": _cod(r.get("Denom.")), "q": _num(r["Util.livre"]), "u": _cod(r.get("Unidade")),
        "v": round(_num(r["Val.total"]), 2), "desde": desde.get(_cod(r["Material"]), dia.isoformat()),
    } for r in sem.to_dict("records")]
    return sorted(itens, key=lambda i: (i["desde"], -i["v"]))


def montar_dia(df_mb51: pd.DataFrame, dia: datetime.date, cad: dict,
               zmm028_d009: pd.DataFrame | None = None, anterior: dict | None = None) -> dict:
    do_dia = df_mb51.loc[df_mb51["_data_norm"] == dia]
    grupos = {"atendidas": config.BWART_ATENDIMENTO, "estornos": config.BWART_ESTORNO, "recebimentos": config.BWART_RECEBIMENTO}
    out: dict = {}
    for nome, bwarts in grupos.items():
        out[nome] = {}
        for dep in (config.DEPOSITO_D009, config.DEPOSITO_D016):
            sel = do_dia.loc[(do_dia["_deposito_norm"] == dep) & do_dia["_bwart_norm"].isin(bwarts)]
            out[nome][dep] = _com_nota(sel, cad) if nome == "recebimentos" else _linhas(sel, cad)
    out["sem_endereco"] = None if zmm028_d009 is None else _sem_endereco(zmm028_d009, dia, anterior)
    return out


def _com_nota(sel: pd.DataFrame, cad: dict) -> list[dict]:
    linhas = []
    for nota, g in sel.groupby("Referência", sort=False):
        linhas += [{**l, "n": _cod(nota)} for l in _linhas(g, cad)]
    return linhas


def caminho_do_dia(repo_root: str, iso: str) -> str:
    return os.path.join(repo_root, PASTA, f"{iso}.js")


def ler_dia(repo_root: str, iso: str) -> dict | None:
    caminho = caminho_do_dia(repo_root, iso)
    if not os.path.exists(caminho):
        return None
    with open(caminho, encoding="utf-8") as f:
        return json.loads(f.read().split("=", 2)[2].strip().removesuffix(";"))


def _anterior(repo_root: str, iso: str) -> dict | None:
    """Último dia com lista de endereço antes de `iso` (fim de semana não tem ZMM028)."""
    pasta = os.path.join(repo_root, PASTA)
    dias = sorted((f[:-3] for f in os.listdir(pasta) if f.endswith(".js") and f[:-3] < iso), reverse=True) if os.path.isdir(pasta) else []
    for d in dias[:7]:
        dado = ler_dia(repo_root, d)
        if dado and dado.get("sem_endereco") is not None:
            return dado
    return None


def gravar_dia(repo_root: str, df_mb51: pd.DataFrame, dia: datetime.date, cad: dict,
               zmm028_d009: pd.DataFrame | None = None) -> str:
    """Regravar um dia sem passar a ZMM028 preserva a lista de endereço que ele já tinha."""
    iso = dia.isoformat()
    dado = montar_dia(df_mb51, dia, cad, zmm028_d009, _anterior(repo_root, iso) if zmm028_d009 is not None else None)
    if dado["sem_endereco"] is None:
        dado["sem_endereco"] = (ler_dia(repo_root, iso) or {}).get("sem_endereco")
    caminho = caminho_do_dia(repo_root, iso)
    os.makedirs(os.path.dirname(caminho), exist_ok=True)
    corpo = json.dumps(dado, ensure_ascii=False, separators=(",", ":"))
    congelar.gravar_texto(caminho, f'(window.DETALHE_DIA=window.DETALHE_DIA||{{}})["{iso}"]={corpo};\n')
    return caminho


def ler_cadastro() -> dict:
    return carregar_matriculas(os.path.join(config.MM60_DIR, config.MATRICULA_FILENAME))


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--data-inicio", required=True, help="dd/mm/aaaa")
    p.add_argument("--arquivo-mb51", default=None)
    args = p.parse_args()
    inicio = datetime.datetime.strptime(args.data_inicio, "%d/%m/%Y").date().isoformat()
    mb51 = extratos.carregar_mb51(args.arquivo_mb51 or os.path.join(config.BASES_DIR, config.MB51_FILENAME))
    cad = ler_cadastro()
    dias = [d for d in sorted(congelar._carregar_json(os.path.join(REPO_ROOT, "historico_mb51.json"))) if d >= inicio]
    por_dia = {d: g for d, g in mb51.groupby("_data_norm")}
    for iso in dias:
        dia = datetime.date.fromisoformat(iso)
        gravar_dia(REPO_ROOT, por_dia.get(dia, mb51.iloc[0:0]), dia, cad)
    print(f"{len(dias)} dia(s) gravado(s) em {PASTA}/")


if __name__ == "__main__":
    main()
