r"""Baixa do SAP as 3 extrações do Quadro Diário (MB51, MB25, ZMM028) e sobrescreve as planilhas
da pasta 03. Bases — o "botão" Baixar Extrações SAP.bat (pedido de Fernando 2026-12-21).

Usa o SAP GUI JÁ ABERTO e logado no computador (SAP GUI Scripting): nunca guarda nem digita
senha. Abre uma sessão nova só para isto (não mexe na janela de quem está usando o SAP) e fecha
no fim. Caminho aprendido em 21/12/2026:

    MB51   variante QUADRODIAROPDL  -> Lista > Exportar > Planilha eletrônica
    MB25   variante FERNANDO        -> Lista > Exportar > Planilha eletrônica
    ZMM028 variante QUADRODIAROPDL  -> botão direito na grade > Planilha (&XXL)

Cada planilha é baixada numa pasta LOCAL (%TEMP%\\quadro_diario_sap), com nome único, conferida com
o mesmo leitor que o Cabeçalho usa (backend/extratos.py) e só então copiada por cima da oficial.
O SAP abre sozinho no Excel cada arquivo que exporta; como o aberto é o local, a oficial nunca
fica travada por isso. Se o download ou a conferência falhar, a oficial continua como estava.

Uso:
    python -m backend.extrair_sap            # as 3
    python -m backend.extrair_sap MB51       # só uma (MB51, MB25 ou ZMM028)
"""

from __future__ import annotations

import argparse
import datetime
import os
import shutil
import sys
import tempfile
import time

from . import config, extratos, saude

# "filtros": o que a tela de seleção TEM que mostrar depois da variante, e nada além disso.
EXTRACOES = {
    "MB51": {"transacao": "MB51", "variante": "QUADRODIAROPDL", "arquivo": config.MB51_FILENAME, "exportar": "menu",
             "filtros": {"WERKS-LOW": "2003", "LGORT-LOW": "D009", "ALV_DEF": "/QUADROPDL"}},
    "MB25": {"transacao": "MB25", "variante": "FERNANDO", "arquivo": config.MB25_FILENAME, "exportar": "menu",
             "filtros": {"WERKS-LOW": "2003", "ALV_DEF": "/QUADROPDL"}},
    "ZMM028": {"transacao": "ZMM028", "variante": "QUADRODIAROPDL", "arquivo": config.ZMM028_FILENAME, "exportar": "grade",
               "filtros": {"S_WERKS-LOW": "2003", "S_LGORT-LOW": "D009", "P_VARI": "/QUADROPDL"}},
}
TEMPO_LIMITE_S = 600
PASTA_LOCAL = os.path.join(tempfile.gettempdir(), "quadro_diario_sap")
# planilha nova com tantos % menos linhas que a atual = filtro errado no SAP. A MB25 (reservas em
# aberto) sobe e desce de verdade, por isso a folga maior.
QUEDA_MAXIMA = {"MB51": 0.10, "ZMM028": 0.10, "MB25": 0.70}


class ExtracaoError(Exception):
    """Falha que impede baixar uma extração — a planilha oficial não é tocada."""


# ---- SAP GUI Scripting ---------------------------------------------------------------

def _esperar(sessao, tempo_limite: int = TEMPO_LIMITE_S) -> None:
    inicio = time.time()
    while sessao.Busy:
        if time.time() - inicio > tempo_limite:
            raise ExtracaoError(f"o SAP não respondeu em {tempo_limite} s.")
        time.sleep(0.2)
    time.sleep(0.2)


def _status(sessao) -> str:
    return sessao.findById("wnd[0]/sbar").Text.strip()


def abrir_sessao():
    """Sessão NOVA no SAP já logado. Devolve (sessão, conexão)."""
    import win32com.client

    try:
        motor = win32com.client.GetObject("SAPGUI").GetScriptingEngine
    except Exception:
        raise ExtracaoError("o SAP não está aberto. Abra o SAP Logon, faça login e clique no botão de novo.")
    if motor.Children.Count == 0 or motor.Children(0).Children.Count == 0:
        raise ExtracaoError("o SAP está aberto mas sem login. Faça login e clique no botão de novo.")
    conexao = motor.Children(0)
    antes = {conexao.Children(i).Id for i in range(conexao.Children.Count)}
    conexao.Children(0).CreateSession()
    for _ in range(60):
        time.sleep(0.5)
        novas = [conexao.Children(i) for i in range(conexao.Children.Count) if conexao.Children(i).Id not in antes]
        if novas:
            sessao = novas[0]
            _esperar(sessao)
            return sessao
    raise ExtracaoError("o SAP não abriu uma sessão nova (limite de 6 sessões abertas?). Feche uma janela do SAP e tente de novo.")


def fechar_sessao(sessao) -> None:
    try:
        sessao.findById("wnd[0]/tbar[0]/okcd").text = "/i"
        sessao.findById("wnd[0]").sendVKey(0)
    except Exception:
        pass


def _abrir_transacao(sessao, transacao: str) -> None:
    sessao.findById("wnd[0]/tbar[0]/okcd").text = f"/n{transacao}"
    sessao.findById("wnd[0]").sendVKey(0)
    _esperar(sessao)
    if sessao.Info.Transaction != transacao:
        raise ExtracaoError(f"não consegui abrir a transação {transacao} ({_status(sessao) or 'sem mensagem'}).")


def _carregar_variante(sessao, variante: str) -> None:
    sessao.findById("wnd[0]").sendVKey(17)  # Shift+F5: Obter variante
    _esperar(sessao)
    janela = sessao.findById("wnd[1]")
    janela.findById("usr/txtV-LOW").text = variante
    janela.findById("usr/txtENAME-LOW").text = ""
    janela.findById("tbar[0]/btn[8]").press()
    _esperar(sessao)
    if variante not in _status(sessao):
        raise ExtracaoError(f"a variante {variante} não carregou ({_status(sessao) or sessao.ActiveWindow.Text}).")


def _campos_selecao(sessao) -> dict[str, object]:
    """Campos de filtro (-LOW/-HIGH) e de layout da tela de seleção: {nome sem prefixo: campo}."""
    campos = {}

    def andar(obj):
        for k in range(obj.Children.Count):
            filho = obj.Children(k)
            if filho.Type in ("GuiCTextField", "GuiTextField") and "%_APP_%" not in filho.Id:
                nome = filho.Id.split("/")[-1].removeprefix("ctxt").removeprefix("txt")
                if nome.endswith(("-LOW", "-HIGH")) or nome in ("ALV_DEF", "P_VARI"):
                    campos[nome] = filho
            elif filho.Type in ("GuiUserArea", "GuiScrollContainer", "GuiSimpleContainer"):
                andar(filho)

    andar(sessao.findById("wnd[0]/usr"))
    return campos


def _acertar_filtros(sessao, esperado: dict[str, str]) -> None:
    """O SAP preenche Material (e outros) com o último valor consultado pelo usuário em QUALQUER
    janela, por cima da variante: em 21/12/2026 a MB51 veio com 285 linhas em vez de 89 mil.
    Limpa o que sobrou e só deixa seguir se os filtros forem exatamente os esperados."""
    for nome, campo in _campos_selecao(sessao).items():
        if nome not in esperado and campo.Text.strip():
            campo.text = ""
    atual = {n: c.Text.strip() for n, c in _campos_selecao(sessao).items() if c.Text.strip()}
    if atual != esperado:
        raise ExtracaoError(f"os filtros do SAP estão diferentes do esperado: {atual} (esperado {esperado}).")


def _grade(sessao):
    achadas = []

    def andar(obj):
        for k in range(obj.Children.Count):
            filho = obj.Children(k)
            if filho.Type == "GuiShell" and filho.SubType == "GridView":
                achadas.append(filho)
            try:
                andar(filho)
            except Exception:
                pass

    andar(sessao.findById("wnd[0]/usr"))
    if not achadas:
        raise ExtracaoError("o relatório não trouxe a lista de resultado.")
    return achadas[0]


def _pedir_exportacao(sessao, modo: str) -> None:
    if modo == "menu":
        lista = sessao.findById("wnd[0]/mbar/menu[0]")
        exportar = next(lista.Children(k) for k in range(lista.Children.Count) if lista.Children(k).Text.startswith("Exportar"))
        planilha = next(exportar.Children(k) for k in range(exportar.Children.Count) if exportar.Children(k).Text.startswith("Planilha"))
        planilha.select()
    else:
        grade = _grade(sessao)
        grade.setCurrentCell(0, list(grade.ColumnOrder)[0])
        grade.contextMenu()
        grade.selectContextMenuItem("&XXL")
    _esperar(sessao)


def _gravar_arquivo(sessao, pasta: str, nome: str) -> None:
    base = "wnd[1]/usr/ssubSUB_CONFIGURATION:SAPLSALV_GUI_CUL_EXPORT_AS:0512/"
    sessao.findById(base + "txtGS_EXPORT-FILE_NAME").text = os.path.splitext(nome)[0]
    sessao.findById("wnd[1]/tbar[0]/btn[20]").press()  # Exportar para...
    _esperar(sessao)
    sessao.findById("wnd[1]/usr/ctxtDY_PATH").text = pasta
    sessao.findById("wnd[1]/usr/ctxtDY_FILENAME").text = nome
    sessao.findById("wnd[1]/tbar[0]/btn[11]").press()  # Substituir
    _esperar(sessao)
    if "Download" not in _status(sessao):
        raise ExtracaoError(f"o SAP não confirmou o download ({_status(sessao) or 'sem mensagem'}).")


def _pids_excel() -> set[int]:
    import win32gui
    import win32process

    pids = set()
    win32gui.EnumWindows(lambda h, _: pids.add(win32process.GetWindowThreadProcessId(h)[1])
                         if win32gui.GetClassName(h) == "XLMAIN" else None, None)
    return pids


def fechar_no_excel(nomes: list[str], pids_antes: set[int], espera_s: float = 8) -> int:
    """Limpeza no fim: fecha os arquivos LOCAIS que o SAP abriu sozinho no Excel. Só mexe em pasta
    de trabalho com um desses nomes (únicos por download), nunca nas outras planilhas abertas, e
    só encerra o Excel que nasceu durante o download e ficou vazio. Falhar aqui não é erro."""
    import pythoncom

    from .checklist_bipagem import _excel_da_janela

    pythoncom.CoInitialize()
    faltam, limite = {n.lower() for n in nomes}, time.time() + espera_s
    total = len(faltam)
    while faltam and time.time() < limite:
        for pid in _pids_excel():
            try:
                xl = _excel_da_janela(pid)
                if xl is None:
                    continue
                for i in range(xl.Workbooks.Count, 0, -1):
                    nome = xl.Workbooks(i).Name.lower()
                    if nome in faltam:
                        xl.Workbooks(i).Close(False)
                        faltam.discard(nome)
                if xl.Workbooks.Count == 0 and pid not in pids_antes:
                    xl.Quit()
            except Exception:  # noqa: BLE001 — Excel ainda abrindo ou ocupado: tenta de novo
                pass
        if faltam:
            time.sleep(0.5)
    return total - len(faltam)


# ---- Conferência e troca -------------------------------------------------------------

def _ler(nome: str, caminho: str):
    leitor = {"MB51": extratos.carregar_mb51, "MB25": extratos.carregar_mb25, "ZMM028": extratos.carregar_zmm028}
    return leitor[nome](caminho)


def conferir(nome: str, caminho: str, oficial: str | None = None) -> str:
    """Lê a planilha baixada com o leitor do Cabeçalho. Devolve um resumo; ExtracaoError se não serve."""
    try:
        df = _ler(nome, caminho)
    except Exception as e:  # noqa: BLE001 — qualquer leitura quebrada = planilha não serve
        raise ExtracaoError(f"a planilha baixada não está no formato esperado ({type(e).__name__}: {e}).")
    if df.empty:
        raise ExtracaoError("a planilha baixada veio vazia.")
    if oficial and os.path.exists(oficial):
        try:
            atual = len(_ler(nome, oficial))
        except Exception:  # noqa: BLE001 — oficial ilegível: não há com o que comparar
            atual = 0
        if len(df) < atual * (1 - QUEDA_MAXIMA[nome]):
            raise ExtracaoError(f"veio com {len(df)} linhas e a atual tem {atual} — algum filtro mudou no SAP?")
    if nome == "MB51":
        ultima = df["_data_norm"].dropna().max()
        esperado = saude.dia_util_anterior(datetime.date.today())
        aviso = "" if ultima >= esperado else f" — ATENÇÃO: esperado até {esperado:%d/%m}"
        return f"{len(df)} linhas, até {ultima:%d/%m/%Y}{aviso}"
    if nome == "MB25":
        return f"{len(df)} linhas no D009, {df['Reserva'].nunique()} reservas"
    return f"{len(df)} materiais no D009"


def publicar(local: str, oficial: str) -> None:
    """Copia a planilha conferida por cima da oficial: .tmp ao lado e troca de uma vez só."""
    tmp = oficial + ".tmp"
    try:
        shutil.copyfile(local, tmp)
        os.replace(tmp, oficial)
    except OSError as e:
        if os.path.exists(tmp):
            os.remove(tmp)
        if isinstance(e, PermissionError):
            raise ExtracaoError(f"{os.path.basename(oficial)} está ABERTA em algum computador. Feche e clique no botão de novo.")
        raise ExtracaoError(f"não consegui gravar na pasta ({e}).")


def _limpar_locais() -> None:
    """Apaga downloads antigos da pasta local (o que ainda estiver aberto fica pra próxima)."""
    os.makedirs(PASTA_LOCAL, exist_ok=True)
    for f in os.listdir(PASTA_LOCAL):
        if f.startswith("SAP_") and f.endswith(".xlsx"):
            try:
                os.remove(os.path.join(PASTA_LOCAL, f))
            except OSError:
                pass


def baixar(sessao, nome: str, local: str) -> None:
    e = EXTRACOES[nome]
    _abrir_transacao(sessao, e["transacao"])
    _carregar_variante(sessao, e["variante"])
    _acertar_filtros(sessao, e["filtros"])
    sessao.findById("wnd[0]/tbar[1]/btn[8]").press()  # Executar (F8)
    _esperar(sessao)
    _pedir_exportacao(sessao, e["exportar"])
    _gravar_arquivo(sessao, os.path.dirname(local), os.path.basename(local))


def executar(nomes: list[str], pasta: str | None = None) -> int:
    pasta = pasta or config.BASES_DIR
    print("=== Baixar extrações do SAP — Quadro Diário PDL ===")
    print(f"Pasta: {pasta}\n")
    if not os.path.isdir(pasta):
        print("ERRO — não achei a pasta. Confira a rede/VPN.")
        return 1
    _limpar_locais()
    pids_antes, inicio = _pids_excel(), time.time()
    try:
        sessao = abrir_sessao()
    except ExtracaoError as e:
        print(f"ERRO — {e}")
        return 1
    carimbo = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    locais, falhas = {}, 0
    try:
        for nome in nomes:
            t0 = time.time()
            local = os.path.join(PASTA_LOCAL, f"SAP_{nome}_{carimbo}.xlsx")
            print(f"• {nome}: baixando do SAP...", flush=True)
            try:
                baixar(sessao, nome, local)
                locais[nome] = local
                print(f"  baixada em {time.time() - t0:.0f} s", flush=True)
            except ExtracaoError as e:
                falhas += 1
                print(f"  ❌ {nome}: {e}")
            except Exception as e:  # noqa: BLE001 — tela inesperada do SAP: avisa e segue pra próxima
                falhas += 1
                print(f"  ❌ {nome}: o SAP mostrou uma tela inesperada ({type(e).__name__}: {e}).")
    finally:
        fechar_sessao(sessao)
    print("\nConferindo e substituindo...", flush=True)
    for nome, local in locais.items():
        oficial = os.path.join(pasta, EXTRACOES[nome]["arquivo"])
        try:
            resumo = conferir(nome, local, oficial)
            publicar(local, oficial)
            print(f"  ✅ {nome} atualizada — {resumo}", flush=True)
        except ExtracaoError as e:
            falhas += 1
            print(f"  ❌ {nome}: {e}")
    try:
        fechar_no_excel([os.path.basename(c) for c in locais.values()], pids_antes)
    except Exception:  # noqa: BLE001 — só limpeza de tela
        pass
    print(f"\nTempo total: {time.time() - inicio:.0f} s")
    if falhas:
        print(f"{falhas} planilha(s) com problema — essas continuam como estavam.")
        return 1
    print("✅ Tudo pronto. Agora preencha a planilha manual e rode o Cabeçalho.")
    return 0


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("extracoes", nargs="*", help="quais baixar: MB51, MB25, ZMM028 (padrão: as 3)")
    p.add_argument("--pasta", default=None, help="pasta de destino (padrão: 03. Bases)")
    args = p.parse_args()
    nomes = [n.upper() for n in args.extracoes] or list(EXTRACOES)
    invalidas = [n for n in nomes if n not in EXTRACOES]
    if invalidas:
        p.error(f"extração desconhecida: {', '.join(invalidas)} (use MB51, MB25 ou ZMM028)")
    sys.exit(executar(nomes, args.pasta))


if __name__ == "__main__":
    main()
