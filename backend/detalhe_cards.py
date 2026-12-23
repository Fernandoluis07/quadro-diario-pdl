r"""Listas que abrem no clique dos cards do site (Fernando 2026-12-22): Linhas Atendidas, Estornos
e Recebimentos (D009/D016) e Itens sem Endereço.

Um arquivo por dia em detalhe/AAAA-MM-DD.js, carregado pelo index.html só quando alguém clica —
embutir tudo no index.html dobraria o tamanho da página. É .js (window.DETALHE_DIA[dia] = {...})
e não .json porque o site também é aberto direto da pasta, onde o navegador bloqueia fetch().

As listas usam os MESMOS filtros dos indicadores (config.BWART_*, indicadores.itens_sem_endereco),
então o total da lista é o número do card. Itens sem Endereço vem da ZMM028, que é foto do dia:
não existe para dias anteriores à entrada desta função (lista = None).

As colunas "Hora do registro", "Fornecedor" e "Pedido" só aparecem se estiverem no layout da MB51 no SAP.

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
COL_HORA, COL_FORNECEDOR, COL_PEDIDO = "Hora do registro", "Fornecedor", "Pedido"
FORNECEDORES = os.path.join(REPO_ROOT, "Bases", "fornecedores.json")  # {código: nome}, opcional
_SISTEMA = {"RFCUSER": "Recebimento", "JOBUSER": "Estorno NF"}
ABA_SAP = "Todos SAP"  # aba extra da Matricula.xlsx: usuário, nome completo e setor de todo mundo
SEM_CADASTRO = "Sem cadastro"


class Pessoas:
    """Nome publicado de cada usuário do SAP. O site é público: quem não está na aba Data sai só
    com o primeiro nome (e a inicial do sobrenome, se já houver outro igual) e o setor; usuário
    antigo (LOSOUZA) vira o nome de quem está na aba Data com o mesmo nome completo."""

    def __init__(self, cad: dict, sap: dict | None = None):
        self.cad, self.sap = cad, sap or {}
        self._por_nome = {self.sap[m][0]: exib for m, (exib, _) in cad.items() if m in self.sap and self.sap[m][0]}
        self._usados: dict[str, str] = {exib: "" for exib, _ in cad.values()}

    def nome(self, usuario: str) -> str:
        if usuario in _SISTEMA or usuario in self.cad:
            return _SISTEMA.get(usuario) or self.cad[usuario][0] or SEM_CADASTRO
        completo = self.sap.get(usuario, ("", ""))[0]
        if not completo:
            return SEM_CADASTRO
        if completo in self._por_nome:
            return self._por_nome[completo]
        partes = completo.title().split()
        for nome in (partes[0], f"{partes[0]} {partes[-1][0]}.", f"{partes[0]} {partes[-1]}"):
            if self._usados.setdefault(nome, completo) == completo:
                break
        return nome

    def setor(self, usuario: str) -> str:
        if usuario in _SISTEMA:
            return ""
        s = self.sap.get(usuario, ("", ""))[1].replace("|", " - ").split(" - ")[-1].strip()
        return s if len(s) <= 4 else s.capitalize()


def ler_pessoas() -> Pessoas:
    caminho = os.path.join(config.MM60_DIR, config.MATRICULA_FILENAME)
    abas = pd.read_excel(caminho, sheet_name=None, dtype=str)
    sap = {_cod(r.iloc[0]): (_cod(r.iloc[1]).upper(), _cod(r.iloc[2])) for _, r in abas[ABA_SAP].iterrows()} if ABA_SAP in abas else {}
    return Pessoas(carregar_matriculas(caminho), sap)


def sem_cadastro(df_mb51: pd.DataFrame, dia: datetime.date, pessoas: Pessoas) -> list[tuple[str, int, float]]:
    """(usuário, linhas, valor) de quem movimentou o estoque no dia e não está em nenhuma aba."""
    d = df_mb51.loc[(df_mb51["_data_norm"] == dia) & df_mb51["_bwart_norm"].isin([*config.BWART_ATENDIMENTO, *config.BWART_ESTORNO])]
    return [(u, len(g), sum(abs(_num(v)) for v in g["Montante em MI"])) for u, g in d.groupby(d["Nome do usuário"].map(_cod))
            if pessoas.nome(u) == SEM_CADASTRO]


def _num(v) -> float:
    n = pd.to_numeric(v, errors="coerce")
    return 0.0 if pd.isna(n) else float(n)


def _hora(v) -> str:
    return "" if pd.isna(v) else str(v).strip().split(" ")[-1][:5]


def _linhas(df: pd.DataFrame, pessoas: Pessoas) -> list[dict]:
    """Uma entrada por linha da MB51. Chaves curtas: são milhares de linhas publicadas."""
    linhas = []
    for r in df.to_dict("records"):
        usuario = _cod(r["Nome do usuário"])
        linha = {
            "m": _cod(r["Material"]), "d": _cod(r["Texto breve material"]),
            "q": abs(_num(r["Qtd.  UM registro"])), "u": _cod(r["UM registro"]),
            "v": round(abs(_num(r["Montante em MI"])), 2),
            "p": pessoas.nome(usuario),
            "t": r["_bwart_norm"],
        }
        opcionais = {
            "r": _cod(r.get("Reserva")), "o": _cod(r.get("Ordem")), "c": _cod(r.get("Centro custo")),
            "h": _hora(r.get(COL_HORA)), "f": _cod(r.get(COL_FORNECEDOR)), "b": _cod(r.get(COL_PEDIDO)), "s": pessoas.setor(usuario),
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


def _mrp_zero(zmm028_d009: pd.DataFrame, df_mb51: pd.DataFrame, dia: datetime.date) -> list[dict]:
    """Mesmo filtro de indicadores.itens_mrp_saldo_zero, com as saídas dos últimos 90 dias
    (n = quantas, s = data da última); os que mais saem primeiro."""
    z = zmm028_d009
    zerados = z.loc[(z["Tp.MRP"].astype(str).str.strip() == "VB") & (indicadores._util_livre(z) == 0)]
    saidas = df_mb51.loc[(df_mb51["_deposito_norm"] == config.DEPOSITO_D009) & df_mb51["_bwart_norm"].isin(["201", "261"])
                         & (df_mb51["_data_norm"] > dia - datetime.timedelta(days=90)) & (df_mb51["_data_norm"] <= dia)]
    por_mat = {m: (len(g), max(g)) for m, g in saidas["_data_norm"].groupby(saidas["Material"].map(_cod))}
    itens = []
    for r in zerados.to_dict("records"):
        n, ultima = por_mat.get(_cod(r["Material"]), (0, None))
        itens.append({"m": _cod(r["Material"]), "d": _cod(r.get("Denom.")), "u": _cod(r.get("Unidade")), "e": _cod(r.get("Pos.dpst.")),
                      "min": _num(r.get("Pt.reabast")), "max": _num(r.get("Estq.máx.")), "n": n, "s": ultima.isoformat() if ultima else ""})
    return sorted(itens, key=lambda i: (i["n"], i["s"]), reverse=True)


def montar_dia(df_mb51: pd.DataFrame, dia: datetime.date, cad: dict | Pessoas,
               zmm028_d009: pd.DataFrame | None = None, anterior: dict | None = None,
               fornecedores: dict | None = None) -> dict:
    cad = cad if isinstance(cad, Pessoas) else Pessoas(cad)
    do_dia = df_mb51.loc[df_mb51["_data_norm"] == dia]
    grupos = {"atendidas": config.BWART_ATENDIMENTO, "estornos": config.BWART_ESTORNO, "recebimentos": config.BWART_RECEBIMENTO}
    out: dict = {}
    for nome, bwarts in grupos.items():
        out[nome] = {}
        for dep in (config.DEPOSITO_D009, config.DEPOSITO_D016):
            sel = do_dia.loc[(do_dia["_deposito_norm"] == dep) & do_dia["_bwart_norm"].isin(bwarts)]
            out[nome][dep] = _com_nota(sel, cad) if nome == "recebimentos" else _linhas(sel, cad)
    ends = {} if zmm028_d009 is None else {_cod(m): _cod(e) for m, e in zip(zmm028_d009["Material"], zmm028_d009["Pos.dpst."])}
    for dep, linhas in out["recebimentos"].items():
        for l in linhas:
            if "f" in l:
                l["f"] = (fornecedores or {}).get(l["f"], l["f"])
            if dep == config.DEPOSITO_D009 and l["m"] in ends:
                l["e"] = ends[l["m"]]  # "" = sem endereço
    out["sem_endereco"] = None if zmm028_d009 is None else _sem_endereco(zmm028_d009, dia, anterior)
    out["mrp_zero"] = None if zmm028_d009 is None else _mrp_zero(zmm028_d009, df_mb51, dia)
    return out


def _com_nota(sel: pd.DataFrame, cad: Pessoas) -> list[dict]:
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


def gravar_dia(repo_root: str, df_mb51: pd.DataFrame, dia: datetime.date, cad: dict | Pessoas,
               zmm028_d009: pd.DataFrame | None = None) -> str:
    """Regravar um dia sem passar a ZMM028 preserva a lista de endereço que ele já tinha."""
    iso = dia.isoformat()
    dado = montar_dia(df_mb51, dia, cad, zmm028_d009, _anterior(repo_root, iso) if zmm028_d009 is not None else None,
                      congelar._carregar_json(FORNECEDORES) if os.path.exists(FORNECEDORES) else None)
    if dado["sem_endereco"] is None:
        velho = ler_dia(repo_root, iso) or {}
        dado["sem_endereco"], dado["mrp_zero"] = velho.get("sem_endereco"), velho.get("mrp_zero")
        ends = {l["m"]: l["e"] for l in velho.get("recebimentos", {}).get(config.DEPOSITO_D009, []) if "e" in l}
        for l in dado["recebimentos"][config.DEPOSITO_D009]:
            if l["m"] in ends:
                l["e"] = ends[l["m"]]
    caminho = caminho_do_dia(repo_root, iso)
    os.makedirs(os.path.dirname(caminho), exist_ok=True)
    corpo = json.dumps(dado, ensure_ascii=False, separators=(",", ":"))
    congelar.gravar_texto(caminho, f'(window.DETALHE_DIA=window.DETALHE_DIA||{{}})["{iso}"]={corpo};\n')
    return caminho


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--data-inicio", required=True, help="dd/mm/aaaa")
    p.add_argument("--arquivo-mb51", default=None)
    args = p.parse_args()
    inicio = datetime.datetime.strptime(args.data_inicio, "%d/%m/%Y").date().isoformat()
    mb51 = extratos.carregar_mb51(args.arquivo_mb51 or os.path.join(config.BASES_DIR, config.MB51_FILENAME))
    cad = ler_pessoas()
    dias = [d for d in sorted(congelar._carregar_json(os.path.join(REPO_ROOT, "historico_mb51.json"))) if d >= inicio]
    por_dia = {d: g for d, g in mb51.groupby("_data_norm")}
    for iso in dias:
        dia = datetime.date.fromisoformat(iso)
        gravar_dia(REPO_ROOT, por_dia.get(dia, mb51.iloc[0:0]), dia, cad)
    print(f"{len(dias)} dia(s) gravado(s) em {PASTA}/")


if __name__ == "__main__":
    main()
