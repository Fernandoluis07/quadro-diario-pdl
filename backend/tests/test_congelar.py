import datetime
import json
import os

import pytest

from backend import congelar

# ---- HTML sintético fiel à estrutura real (seção Início + 4 painéis + cards +
# constantes HISTORICO_*), o suficiente pra exercitar congelar_dia() fim a fim. ----
INDEX_HTML_SINTETICO = """<!doctype html>
<html><body>
<main class="content">

    <!-- ===================== INÍCIO ===================== -->
    <section class="screen active" id="screen-inicio">
      <div class="inicio-body">
        <div class="panels-col">
        <div class="panel p-alert">
          <div class="panel-head">Pontos de Atenção</div>
          <ul class="bullet-list">
            <li>Item velho 1</li>
          </ul>
        </div>

        <div class="panel p-notice">
          <div class="panel-head">Avisos Importantes</div>
          <ul class="bullet-list">
            <li>Aviso velho</li>
          </ul>
        </div>

        <div class="panel p-receipt">
          <div class="panel-empty">Fonte de dado ainda não definida</div>
        </div>

        <div class="panel p-vacation">
          <div class="panel-head">Datas Importantes</div>
          <div class="bullet-list vacation-list">
            <div class="vacation-row">
              <div class="vacation-row-top"><span class="name">Fulano Velho</span><span class="vacation-status vacation-status--done">Quitada</span></div>
              <span class="period">01/01/20 a 02/01/20</span>
            </div>
          </div>
        </div>
      </div>
      </div>
    </section>

    <!-- ===================== PLACEHOLDERS ===================== -->
    <section class="screen" id="screen-calendario">
      <div class="panel p-alert">
        <ul class="bullet-list" id="calAttentionList"></ul>
      </div>
      <div class="panel p-notice">
        <ul class="bullet-list" id="calNoticeList"></ul>
      </div>
      <div class="bullet-list vacation-list" id="calVacationList"></div>
    </section>

<script>
const BLOCK1 = [
  { n:1, title:'Linhas Atendidas D009',    value:'0',  yesterday:'0',  deltaPct:0.0, dir:'flat', color:'blue', icon:'trendUp', spark:[0,0] },
  { n:2, title:'Linhas Atendidas D016',    value:'0',  yesterday:'0',  deltaPct:0.0, dir:'flat', color:'blue', icon:'check',   spark:[0,0] },
  { n:3, title:'Recebimentos D009',        value:'0',  yesterday:'0',  deltaPct:0.0, dir:'flat', color:'green',  icon:'truck',   spark:[0,0] },
  { n:4, title:'Recebimentos D016',        value:'0',  yesterday:'0',  deltaPct:0.0, dir:'flat',   color:'green',  icon:'truck',   spark:[0,0] },
  { n:5, title:'Estornos D009',            value:'0',  yesterday:'0',  deltaPct:0.0, dir:'flat',   color:'red',   icon:'undo',    spark:[0,0] },
  { n:6, title:'Estornos D016',            value:'0',  yesterday:'0',  deltaPct:0.0,    dir:'flat', color:'red',   icon:'undo',    spark:[0,0] },
  { n:7, title:'Inventário Rotativo D009', value:'0', yesterday:'0', deltaPct:0.0,dir:'flat', color:'violet',  icon:'refresh', spark:[0,0] },
  { n:8, title:'Inventário Rotativo D016', value:'0',  yesterday:'0',  deltaPct:0.0,dir:'flat',   color:'violet',  icon:'refresh', spark:[0,0] },
];
const BLOCK2 = [
  { n:9,  title:'Pendências Atendimento Linhas', value:'0', yesterday:'0', deltaPct:0.0,  dir:'flat',   color:'magenta', icon:'alertCircle',    spark:[0,0] },
  { n:10, title:'Reservas Pendentes',            value:'0', yesterday:'0', deltaPct:0.0,  dir:'flat',   color:'aqua',    icon:'clipboard',      spark:[0,0] },
  { n:11, title:'Notas Aguardando Lançamento',   value:'0',  yesterday:'0',  deltaPct:0,     dir:'flat', color:'yellow', icon:'clipboardCheck', spark:[0,0] },
  { n:12, title:'NF com Divergência',            value:'0',  yesterday:'0',  deltaPct:0, dir:'flat', color:'magenta', icon:'doc',            spark:[0,0] },
  { n:13, title:'Devolução',                     value:'0',  yesterday:'0',  deltaPct:0,   dir:'flat',   color:'magenta',   icon:'refresh',        spark:[0,0] },
];
const BLOCK3 = [
  { n:14, title:'Itens em Estoque com Saldo', value:'0', yesterday:'0', deltaPct:0, dir:'flat',   color:'aqua',  icon:'box',     spark:[0,0] },
  { n:15, title:'Valor do Estoque Total',     value:'0', yesterday:'0', deltaPct:0, dir:'flat', color:'orange', icon:'cash',    spark:[0,0] },
  { n:16, title:'Itens MRP Saldo Zero',       value:'0',   yesterday:'0',   deltaPct:0, dir:'flat', color:'yellow',    icon:'warnTri', spark:[0,0] },
  { n:17, title:'Curva ABC',                  value:'30',    yesterday:'30',    deltaPct:0,    dir:'flat', color:'yellow', icon:'abcBars', spark:[30,30] },
  { n:18, title:'Itens sem Endereço',         value:'0',     yesterday:'0',     deltaPct:0,    dir:'flat', color:'aqua', icon:'pin',     spark:[0,0] },
];
const LOOSE = [
  { n:19, title:'Intercompany',            value:'0', yesterday:'0', deltaPct:0, dir:'flat', color:'orange',  icon:'docLine', spark:[0,0] },
  { n:20, title:'Scanner de Documentos',   value:'0', yesterday:'0', deltaPct:0, dir:'flat', color:'orange', icon:'scan',    spark:[0,0] },
];

const HISTORICO_MB51 = {"2026-08-09":{"linhas_atendidas_d009":10,"linhas_atendidas_d016":0,"estornos_d009":0,"estornos_d016":0,"recebimentos_d009":1,"recebimentos_d016":0,"inventario_rotativo_d009":10,"inventario_rotativo_d016":0,"intercompany":3}};
const HISTORICO_MANUAL = {"2026-08-09":{"notas_aguardando_lancamento":1,"devolucao":0,"scanner_documentos":2,"nf_pendente_faturamento":0,"reservas_pendentes":5,"pendencias_atendimento_linhas":9}};
const HISTORICO_ZMM028 = {"2026-08-09":{"itens_estoque_com_saldo":100,"itens_mrp_saldo_zero":5,"valor_estoque_total":1000.0,"itens_sem_endereco":0}};
const HISTORICO_MENSAL = {"2026-08":{"linhas_atendidas_mes":10}};
const HISTORICO_PAINEIS = {"2026-08-09":{"pontos_atencao":["Ponto velho"],"avisos_importantes":[],"datas_importantes":[]}};
const CHECKLIST_RESERVAS = {"rows":[]};
const CLASSIFICACAO_MRP = {"total":0,"itens":[]};
const MATERIAIS_ABAIXO_MINIMO = {"itens":[]};
const MATERIAIS_ACIMA_MAXIMO = {"itens":[]};
const MATERIAIS_NUNCA_MOVIMENTADOS = {"itens":[]};
const MATERIAIS_PT1_MAX1 = {"qtd":0,"itens":[]};
const AVALIACAO_MRP = {"qtd":0,"itens":[]};
</script>
</body></html>
"""

INDICADORES_HOJE = {
    "data_referencia": "2026-08-10",
    "data_referencia_ontem": "2026-08-09",
    "linhas_atendidas_d009": 116,
    "linhas_atendidas_d016": 0,
    "estornos_d009": 5,
    "estornos_d016": 0,
    "recebimentos_d009": 7,
    "recebimentos_d016": 0,
    "inventario_rotativo_d009": 115,
    "inventario_rotativo_d016": 0,
    "pendencias_atendimento_linhas": 76,
    "reservas_pendentes": 26,
    "itens_estoque_com_saldo": 5323,
    "valor_estoque_total": 28095123.45,
    "itens_mrp_saldo_zero": 173,
    "itens_sem_endereco": 1,
    "total_materiais_vb_d009": 5412,
    "materiais_abaixo_estoque_minimo_qtd": 342,
    "materiais_abaixo_estoque_minimo_valor_total": -1249850.72,
    "materiais_abaixo_estoque_minimo_pct_valor_vb": 3.96,
    "materiais_acima_estoque_maximo_qtd": 278,
    "materiais_acima_estoque_maximo_valor_total": 2873420.55,
    "materiais_acima_estoque_maximo_pct_valor_vb": 3.44,
    "materiais_abaixo_estoque_minimo_itens": [
        {"material": "100245", "descricao": "Garrafa 500ml", "unidade": "UN", "classe": "VB",
         "saldo_atual": 9.0, "pt_reabast": 15.0, "estoque_maximo": 400.0,
         "quantidade": -6.0, "valor": -73.0, "endereco": "A-01"},
    ],
    "materiais_acima_estoque_maximo_itens": [
        {"material": "100381", "descricao": "Tampa rosca 28mm", "unidade": "UN", "classe": "VB",
         "saldo_atual": 60.0, "pt_reabast": 5.0, "estoque_maximo": 50.0,
         "quantidade": 10.0, "valor": 120.0, "endereco": "B-02"},
    ],
    "materiais_nunca_movimentados_qtd": 325,
    "materiais_nunca_movimentados_valor_total": 458210.30,
    "materiais_nunca_movimentados_pct_valor_vb": 2.37,
    "materiais_nunca_movimentados_pct_distribuicao": 6.50,
    "materiais_nunca_movimentados_itens": [
        {"material": "100512", "descricao": "Rótulo principal", "unidade": "UN", "classe": "VB",
         "quantidade": 200.0, "endereco": "C-03", "valor": 2000.0,
         "data_entrada": "2022-03-01", "tempo_parado": "4 anos e 5 meses"},
    ],
    "materiais_pt1_max1": {
        "qtd": 635, "total_vb": 2831, "zerados": 39, "saldo_um": 344, "saldo_acima": 252,
        "itens": [
            {"material": "700100", "descricao": "Selo mecânico", "unidade": "UN", "classe": "VB",
             "saldo_atual": 0.0, "pt_reabast": 1.0, "estoque_maximo": 1.0, "endereco": "D-04"},
        ],
    },
    "classificacao_mrp": {
        "total": 3052,
        "itens": [
            {"classe": "VB", "qtd": 1258, "valor_total": 4258650.45},
            {"classe": "ND", "qtd": 865, "valor_total": 2987540.32},
            {"classe": "PD", "qtd": 542, "valor_total": 1684320.10},
            {"classe": "Vazios", "qtd": 387, "valor_total": 1023180.24},
        ],
    },
    "checklist_reservas": [
        {"numero_reserva": "R1", "material": "100", "descricao": "Item A", "data_necessidade": "20/08/2026",
         "qtd_necessaria": 5.0, "centro_custo": "", "ordem": "O1", "saldo_atual": 42.0, "endereco": "A-01"},
    ],
    "avaliacao_mrp": {
        "qtd": 1,
        "itens": [
            {"material": "805280", "descricao": "Pincel pintura", "classe": "VB", "consumo": 9.78,
             "vezesZerou": 3, "ultimoZerou": "14/08/2026", "tempoReposicao": 5.0,
             "min": 10.0, "max": 24.0, "criticidade": 41, "nivel": "medio"},
        ],
    },
    "ontem": {
        "linhas_atendidas_d009": 2, "linhas_atendidas_d016": 0,
        "estornos_d009": 0, "estornos_d016": 0,
        "recebimentos_d009": 0, "recebimentos_d016": 0,
        "inventario_rotativo_d009": 2, "inventario_rotativo_d016": 0,
    },
}

MANUAL_HOJE = {
    "notas_aguardando_lancamento": 0,
    "nf_pendente_faturamento": 6,
    "devolucao": 2,
    "scanner_documentos": 0,
    "intercompany": 2,
}


def _preparar_repo(tmp_path):
    index_path = tmp_path / "index.html"
    index_path.write_text(INDEX_HTML_SINTETICO, encoding="utf-8")

    # espelha o dia 09/08 que já vem embutido no HTML sintético acima, como no repo
    # real (JSON solto e constante embutida sempre começam em sincronia).
    (tmp_path / "historico_mb51.json").write_text(json.dumps({
        "2026-08-09": {
            "linhas_atendidas_d009": 10, "linhas_atendidas_d016": 0,
            "estornos_d009": 0, "estornos_d016": 0,
            "recebimentos_d009": 1, "recebimentos_d016": 0,
            "inventario_rotativo_d009": 10, "inventario_rotativo_d016": 0,
            "intercompany": 3,
        }
    }), encoding="utf-8")
    (tmp_path / "historico_manuais.json").write_text(json.dumps({
        "2026-08-09": {
            "notas_aguardando_lancamento": 1, "devolucao": 0, "scanner_documentos": 2,
            "nf_pendente_faturamento": 0, "reservas_pendentes": 5, "pendencias_atendimento_linhas": 9,
        }
    }), encoding="utf-8")
    (tmp_path / "historico_zmm028.json").write_text(json.dumps({
        "2026-08-09": {
            "itens_estoque_com_saldo": 100, "itens_mrp_saldo_zero": 5,
            "valor_estoque_total": 1000.0, "itens_sem_endereco": 0,
        }
    }), encoding="utf-8")
    (tmp_path / "historico_mensal.json").write_text(json.dumps({"2026-08": {"linhas_atendidas_mes": 10}}), encoding="utf-8")
    (tmp_path / "historico_paineis.json").write_text(json.dumps({
        "2026-08-09": {"pontos_atencao": ["Ponto velho"], "avisos_importantes": [], "datas_importantes": []},
    }), encoding="utf-8")

    return str(tmp_path), str(index_path)


# ---- montagem de entradas (sem IO) -----------------------------------------

def test_montar_entrada_mb51_injeta_intercompany_manual():
    entrada = congelar.montar_entrada_mb51(INDICADORES_HOJE, intercompany_manual=2)
    assert entrada == {
        "linhas_atendidas_d009": 116, "linhas_atendidas_d016": 0,
        "estornos_d009": 5, "estornos_d016": 0,
        "recebimentos_d009": 7, "recebimentos_d016": 0,
        "inventario_rotativo_d009": 115, "inventario_rotativo_d016": 0,
        "intercompany": 2,
    }


def test_montar_entrada_manual_combina_planilha_com_mb25():
    entrada = congelar.montar_entrada_manual(INDICADORES_HOJE, MANUAL_HOJE)
    assert entrada == {
        "notas_aguardando_lancamento": 0, "devolucao": 2, "scanner_documentos": 0,
        "nf_pendente_faturamento": 6, "reservas_pendentes": 26, "pendencias_atendimento_linhas": 76,
    }
    assert "intercompany" not in entrada


def test_montar_entrada_zmm028():
    entrada = congelar.montar_entrada_zmm028(INDICADORES_HOJE)
    assert entrada == {
        "itens_estoque_com_saldo": 5323, "itens_mrp_saldo_zero": 173,
        "valor_estoque_total": 28095123.45, "itens_sem_endereco": 1,
        "total_materiais_vb_d009": 5412,
        "materiais_abaixo_estoque_minimo_qtd": 342,
        "materiais_abaixo_estoque_minimo_valor_total": -1249850.72,
        "materiais_abaixo_estoque_minimo_pct_valor_vb": 3.96,
        "materiais_acima_estoque_maximo_qtd": 278,
        "materiais_acima_estoque_maximo_valor_total": 2873420.55,
        "materiais_acima_estoque_maximo_pct_valor_vb": 3.44,
        "materiais_nunca_movimentados_qtd": 325,
        "materiais_nunca_movimentados_valor_total": 458210.30,
        "materiais_nunca_movimentados_pct_valor_vb": 2.37,
        "materiais_nunca_movimentados_pct_distribuicao": 6.50,
    }


def test_montar_entrada_paineis_omite_status_vazio():
    registros = [
        {"nome": "Ana Silva", "periodo_inicio": datetime.date(2026, 9, 1), "periodo_fim": datetime.date(2026, 9, 10), "duracao_dias": 10, "aprovacao": "OK", "status": "Programada"},
        {"nome": "Milton Junior", "periodo_inicio": datetime.date(2026, 12, 28), "periodo_fim": datetime.date(2027, 1, 16), "duracao_dias": 20, "aprovacao": "", "status": ""},
    ]
    entrada = congelar.montar_entrada_paineis(["Ponto 1"], ["Aviso 1"], registros)
    assert entrada == {
        "pontos_atencao": ["Ponto 1"],
        "avisos_importantes": ["Aviso 1"],
        "datas_importantes": [
            {"name": "Ana Silva", "period": "01/09/26 a 10/09/26 · 10 dias", "statusLabel": "Programada", "statusClasse": "scheduled"},
            {"name": "Milton Junior", "period": "28/12/26 a 16/01/27 · 20 dias"},
        ],
    }


def test_ja_congelado():
    assert congelar.ja_congelado({"2026-08-09": {}}, "2026-08-09") is True
    assert congelar.ja_congelado({"2026-08-09": {}}, "2026-08-10") is False


# ---- constante HISTORICO_* embutida -----------------------------------------

def test_atualizar_constante_historico_js_substitui_bloco_inteiro():
    html = "const HISTORICO_MB51 = {\"2026-08-09\":{\"x\":1}};\nresto do arquivo"
    novo = congelar.atualizar_constante_historico_js(html, "HISTORICO_MB51", {"2026-08-10": {"x": 2}})
    assert '"2026-08-10":{"x":2}' in novo
    assert "2026-08-09" not in novo
    assert novo.endswith("\nresto do arquivo")


def test_atualizar_constante_historico_js_erro_se_nao_achar():
    with pytest.raises(ValueError, match="não encontrada"):
        congelar.atualizar_constante_historico_js("sem const nenhuma aqui", "HISTORICO_MB51", {})


# ---- painéis estáticos da tela Início ----------------------------------------

def test_atualizar_painel_pontos_avisos_troca_bullets_da_tela_inicio_sem_tocar_calendario():
    novo = congelar.atualizar_painel_pontos_avisos(INDEX_HTML_SINTETICO, ["Novo ponto 1", "Novo ponto 2"], ["Novo aviso"])
    assert "Item velho 1" not in novo
    assert "<li>Novo ponto 1</li>" in novo
    assert "<li>Novo ponto 2</li>" in novo
    assert "<li>Novo aviso</li>" in novo
    # tela Calendário (ul com id) não foi tocada
    assert 'id="calAttentionList"></ul>' in novo
    assert 'id="calNoticeList"></ul>' in novo


def test_atualizar_painel_pontos_avisos_escapa_html():
    novo = congelar.atualizar_painel_pontos_avisos(INDEX_HTML_SINTETICO, ["Item com <tag> & \"aspas\""], [])
    assert "<li>Item com &lt;tag&gt; &amp; \"aspas\"</li>" in novo


def test_atualizar_painel_datas_importantes_regenera_linhas():
    registros = [
        {"nome": "Ana Silva", "periodo_inicio": datetime.date(2026, 9, 1), "periodo_fim": datetime.date(2026, 9, 10), "duracao_dias": 10, "aprovacao": "OK", "status": "Programada"},
        {"nome": "Beto Souza", "periodo_inicio": datetime.date(2026, 10, 1), "periodo_fim": datetime.date(2026, 10, 5), "duracao_dias": None, "aprovacao": "OK", "status": "Aguardando aprovação"},
    ]
    novo = congelar.atualizar_painel_datas_importantes(INDEX_HTML_SINTETICO, registros)
    assert "Fulano Velho" not in novo
    assert '<span class="name">Ana Silva</span>' in novo
    assert 'vacation-status--scheduled">Programada</span>' in novo
    assert '<span class="period">01/09/26 a 10/09/26 · 10 dias</span>' in novo
    assert '<span class="name">Beto Souza</span>' in novo
    assert 'vacation-status--pending">Aguardando aprovação</span>' in novo
    assert '<span class="period">01/10/26 a 05/10/26</span>' in novo
    assert 'id="calVacationList"></div>' in novo


# ---- congelar_dia fim a fim --------------------------------------------------

def test_congelar_dia_grava_os_5_json_e_atualiza_index_html(tmp_path):
    repo_root, index_path = _preparar_repo(tmp_path)

    resultado = congelar.congelar_dia(
        repo_root=repo_root,
        index_path=index_path,
        data_ref=datetime.date(2026, 8, 10),
        indicadores=INDICADORES_HOJE,
        manual_hoje=MANUAL_HOJE,
        pontos_atencao=["Ponto novo"],
        avisos_importantes=["Aviso novo"],
        datas_importantes=[],
        resumo_mes={"2026-08": {"linhas_atendidas_mes": 999}},
    )

    assert resultado["data"] == "2026-08-10"

    historico_mb51 = json.loads((tmp_path / "historico_mb51.json").read_text(encoding="utf-8"))
    assert historico_mb51["2026-08-10"]["intercompany"] == 2
    assert historico_mb51["2026-08-09"]["linhas_atendidas_d009"] == 10  # dia antigo intocado

    historico_manuais = json.loads((tmp_path / "historico_manuais.json").read_text(encoding="utf-8"))
    assert historico_manuais["2026-08-10"]["reservas_pendentes"] == 26

    historico_zmm028 = json.loads((tmp_path / "historico_zmm028.json").read_text(encoding="utf-8"))
    assert historico_zmm028["2026-08-10"]["itens_estoque_com_saldo"] == 5323

    historico_mensal = json.loads((tmp_path / "historico_mensal.json").read_text(encoding="utf-8"))
    assert historico_mensal["2026-08"]["linhas_atendidas_mes"] == 999

    historico_paineis = json.loads((tmp_path / "historico_paineis.json").read_text(encoding="utf-8"))
    assert historico_paineis["2026-08-10"] == {"pontos_atencao": ["Ponto novo"], "avisos_importantes": ["Aviso novo"], "datas_importantes": []}
    assert historico_paineis["2026-08-09"]["pontos_atencao"] == ["Ponto velho"]  # dia antigo intocado

    html_novo = (tmp_path / "index.html").read_text(encoding="utf-8")
    assert '"2026-08-10":{"linhas_atendidas_d009":116' in html_novo
    assert "title:'Linhas Atendidas D009',    value:'116'" in html_novo
    assert "yesterday:'2'" in html_novo
    assert "title:'Intercompany',            value:'2'" in html_novo
    assert "<li>Ponto novo</li>" in html_novo
    assert "{ n:17, title:'Curva ABC',                  value:'30',    yesterday:'30',    deltaPct:0,    dir:'flat', color:'yellow', icon:'abcBars', spark:[30,30] }," in html_novo
    assert '"2026-08-10":{"pontos_atencao":["Ponto novo"],"avisos_importantes":["Aviso novo"],"datas_importantes":[]}' in html_novo

    assert '"rows":[{"numero_reserva":"R1","material":"100","descricao":"Item A","data_necessidade":"20/08/2026","qtd_necessaria":5.0,"centro_custo":"","ordem":"O1","saldo_atual":42.0,"endereco":"A-01"}]' in html_novo
    assert '"materiais_abaixo_estoque_minimo_qtd":342' in html_novo
    assert 'const CLASSIFICACAO_MRP = {"itens":[{"classe":"VB","qtd":1258,"valor_total":4258650.45}' in html_novo
    assert 'const MATERIAIS_ABAIXO_MINIMO = {"itens":[{"material":"100245"' in html_novo
    assert 'const MATERIAIS_ACIMA_MAXIMO = {"itens":[{"material":"100381"' in html_novo
    assert 'const MATERIAIS_NUNCA_MOVIMENTADOS = {"itens":[{"material":"100512"' in html_novo
    assert 'const MATERIAIS_PT1_MAX1 = {"itens":[{"material":"700100"' in html_novo
    assert '"qtd":635,"saldo_acima":252,"saldo_um":344,"total_vb":2831,"zerados":39}' in html_novo
    assert 'const AVALIACAO_MRP = {"itens":[{"material":"805280"' in html_novo


def test_congelar_dia_recusa_sobrescrever_dia_ja_congelado(tmp_path):
    repo_root, index_path = _preparar_repo(tmp_path)
    kwargs = dict(
        repo_root=repo_root,
        index_path=index_path,
        data_ref=datetime.date(2026, 8, 10),
        indicadores=INDICADORES_HOJE,
        manual_hoje=MANUAL_HOJE,
        pontos_atencao=[],
        avisos_importantes=[],
        datas_importantes=[],
        resumo_mes={},
    )
    congelar.congelar_dia(**kwargs)

    html_antes = (tmp_path / "index.html").read_text(encoding="utf-8")
    with pytest.raises(congelar.DiaJaCongeladoError, match="2026-08-10"):
        congelar.congelar_dia(**kwargs)
    html_depois = (tmp_path / "index.html").read_text(encoding="utf-8")
    assert html_antes == html_depois  # nada foi reescrito na segunda tentativa


def test_congelar_dia_com_forcar_sobrescreve_dia_ja_congelado(tmp_path):
    repo_root, index_path = _preparar_repo(tmp_path)
    kwargs = dict(
        repo_root=repo_root,
        index_path=index_path,
        data_ref=datetime.date(2026, 8, 10),
        indicadores=INDICADORES_HOJE,
        manual_hoje=MANUAL_HOJE,
        pontos_atencao=[],
        avisos_importantes=[],
        datas_importantes=[],
        resumo_mes={},
    )
    congelar.congelar_dia(**kwargs)

    kwargs_recalculado = {**kwargs, "indicadores": {**INDICADORES_HOJE, "linhas_atendidas_d009": 999}}
    resultado = congelar.congelar_dia(**kwargs_recalculado, forcar=True)

    assert resultado["data"] == "2026-08-10"
    historico_mb51 = json.loads((tmp_path / "historico_mb51.json").read_text(encoding="utf-8"))
    assert historico_mb51["2026-08-10"]["linhas_atendidas_d009"] == 999


# ---- remover_dia ----------------------------------------------------------------

def _repo_com_dois_dias(tmp_path):
    for nome, chave in (("mb51", "a"), ("manuais", "b"), ("zmm028", "c"), ("paineis", "d")):
        (tmp_path / f"historico_{nome}.json").write_text(json.dumps({"2026-09-17": {chave: 1}, "2026-09-18": {chave: 2}}))
    linhas = [f'const {c} = {{"2026-09-17":{{"k":1}},"2026-09-18":{{"k":2}}}};'
              for c in ("HISTORICO_MB51", "HISTORICO_MANUAL", "HISTORICO_ZMM028", "HISTORICO_PAINEIS")]
    html = os.linesep.join(["x", *linhas, "y"]) + os.linesep
    (tmp_path / "index.html").write_text(html, encoding="utf-8")
    return str(tmp_path), str(tmp_path / "index.html")


def test_remover_dia_tira_o_ultimo_dia_dos_4_json_e_das_4_constantes(tmp_path):
    repo, index = _repo_com_dois_dias(tmp_path)
    congelar.remover_dia(repo, index, "2026-09-18")

    for nome in ("mb51", "manuais", "zmm028", "paineis"):
        assert list(json.loads((tmp_path / f"historico_{nome}.json").read_text())) == ["2026-09-17"]
    html = (tmp_path / "index.html").read_text(encoding="utf-8")
    assert "2026-09-18" not in html and html.count('"2026-09-17"') == 4


def test_remover_dia_recusa_dia_do_meio_e_dia_inexistente_sem_alterar_nada(tmp_path):
    repo, index = _repo_com_dois_dias(tmp_path)
    antes = (tmp_path / "index.html").read_text(encoding="utf-8")
    with pytest.raises(ValueError, match="Só o último"):
        congelar.remover_dia(repo, index, "2026-09-17")
    with pytest.raises(ValueError, match="não está congelado"):
        congelar.remover_dia(repo, index, "2026-09-30")
    assert (tmp_path / "index.html").read_text(encoding="utf-8") == antes
    assert "2026-09-18" in (tmp_path / "historico_mb51.json").read_text()



def test_congelar_fim_de_semana_grava_so_os_8_da_mb51(tmp_path):
    repo_root, index_path = _preparar_repo(tmp_path)
    entrada = {c: 1 for c in congelar.CAMPOS_MB51} | {"intercompany": 9}
    resultado = congelar.congelar_fim_de_semana(
        repo_root=repo_root, index_path=index_path, data_ref=datetime.date(2026, 8, 15),
        entrada_mb51=entrada,
    )
    h = json.loads((tmp_path / "historico_mb51.json").read_text(encoding="utf-8"))
    assert h["2026-08-15"] == {c: 1 for c in congelar.CAMPOS_MB51}  # sem intercompany (card 19 é manual)
    assert "2026-08-15" not in json.loads((tmp_path / "historico_manuais.json").read_text(encoding="utf-8"))
    assert "2026-08-15" not in json.loads((tmp_path / "historico_zmm028.json").read_text(encoding="utf-8"))
    html = (tmp_path / "index.html").read_text(encoding="utf-8")
    assert '"2026-08-15":{"linhas_atendidas_d009":1' in html
    # Resumo do Mês NÃO muda no fim de semana: copia a sexta (Fernando 2026-09-28)
    assert json.loads((tmp_path / "historico_mensal.json").read_text(encoding="utf-8")) == {"2026-08": {"linhas_atendidas_mes": 10}}
    assert [os.path.basename(a) for a in resultado["arquivos_json_atualizados"]] == ["historico_mb51.json"]
    with pytest.raises(congelar.DiaJaCongeladoError):
        congelar.congelar_fim_de_semana(repo_root=repo_root, index_path=index_path, data_ref=datetime.date(2026, 8, 15),
                                        entrada_mb51=entrada)


def test_gravar_texto_troca_o_arquivo_inteiro_e_nao_deixa_tmp(tmp_path, monkeypatch):
    """Gravação atômica: se a escrita quebrar no meio, o arquivo antigo continua inteiro."""
    from backend import congelar as cg
    alvo = tmp_path / "x.json"
    alvo.write_text('{"ok": 1}', encoding="utf-8")
    cg.gravar_texto(str(alvo), '{"ok": 2}')
    assert alvo.read_text(encoding="utf-8") == '{"ok": 2}' and not (tmp_path / "x.json.tmp").exists()

    def quebra(*a, **k):
        raise OSError("rede caiu")
    monkeypatch.setattr(cg.os, "replace", quebra)
    try:
        cg.gravar_texto(str(alvo), '{"ok": 3, "cortado')
    except OSError:
        pass
    assert alvo.read_text(encoding="utf-8") == '{"ok": 2}'
