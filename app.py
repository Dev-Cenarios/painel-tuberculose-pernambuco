"""Painel de Monitoramento da Tuberculose — Pernambuco.

O RecifeTB ampliado para o estado: a mesma tela do painel em R da equipe
parceira (cabeçalho com bandeira, faixa de seis KPIs, mapa à esquerda e abas
à direita, tópicos de interesse embaixo), sobre o core do painel nacional
(`../sinan`) e a navegação PE → macrorregião → região de saúde → município
do hansepe. Página única.

**Este arquivo é composição, não lógica.** Toda conta vive em ``src/data/``;
o que está aqui é arranjo de tela e fiação de estado.
"""

from __future__ import annotations

import logging
import threading
from html import escape

import numpy as np
import pandas as pd
import streamlit as st

from cenarios_core import grafico_componente, mapa, mapa_componente, resiliencia

from src import doencas
from src.data import canal, config, geo, indicadores, leitura, recortes
from src.data.escopo import Escopo
from src.estado import RECORTES, UF_FIXA, Navegacao
from src.theme import componentes as ui
from src.theme import tema

#: A doença vem do ambiente (``SINAN_DOENCA``), não de um import fixo.
pack = doencas.carregar()

st.set_page_config(
    page_title=f"{pack.TITULO} — Pernambuco",
    layout="wide",
    initial_sidebar_state="collapsed",
)

#: cards por linha: oito em 4 + 4, carga e desfecho em cima, cuidado embaixo
POR_LINHA = 4

#: linha de Pernambuco ao lado do local, nos gráficos de comparação
CINZA_REFERENCIA = "#7A8B95"
AZUL_PE = "#12346B"

#: meta do Plano Nacional pelo Fim da TB: menos de 10 por 100 mil até 2035
META_INCID = 10.0

ROTULO_RECORTE = {
    "MUN": "Municípios",
    "MACRO": "Macrorregiões",
    "MICRO": "Regiões de saúde",
}

#: Nome da unidade listada, para o título do ranking dizer a verdade.
UNIDADE_RECORTE = {
    "MUN": "municípios",
    "MACRO": "macrorregiões",
    "MICRO": "regiões de saúde",
}

ROTULO_CLASSIFICACAO = {
    "NATURAL": "Quebras naturais",
    "QUARTIL": "Quintis",
    "FIXA": "Escala fixa",
}

AJUDA_CLASSIFICACAO = """Como as cores repartem os valores.

**Quebras naturais** agrupam municípios parecidos e separam os diferentes.

**Quintis** põem um quinto dos municípios em cada cor. Fácil de explicar, mas a régua muda a cada ano.

**Escala fixa** usa cortes ancorados em referências conhecidas — para a incidência, metade do Brasil (20), o Brasil (40), Pernambuco (55) e o dobro de Pernambuco (110 por 100 mil); para a cura, a meta de 85% da OMS. É a única que deixa dois anos comparáveis."""

TODO_O_ESTADO = "— todo o estado —"

#: Rodapé do canal endêmico; fala do lugar, então mora no painel e não no core.
AVISO_CANAL = (
    "A faixa azul é o intervalo interquartil dos {n} anos anteriores "
    "({anos}): metade dos meses históricos caiu dentro dela. Mês acima do "
    "topo da faixa está fora do padrão deste lugar para aquele mês."
)

#: Altura do mapa. A coluna da direita empilha o canal e a epicurva; o mapa
#: precisa fechar na mesma altura.
ALTURA_MAPA = 640

#: o clique no município aproxima 2× (o padrão do core dava 3,6× e perdia o entorno)
FOCO_VIZINHANCA = 3.0
FOCO_MINIMO = 0.5
ALTURA_LINHA_1 = ALTURA_MAPA

MESES = (
    "janeiro", "fevereiro", "março", "abril", "maio", "junho",
    "julho", "agosto", "setembro", "outubro", "novembro", "dezembro",
)


# ---------------------------------------------------------------------------
# Cache — só valores primitivos como chave, nunca `Escopo` nem `Navegacao`.
# ---------------------------------------------------------------------------

#: Sem prazo: o dado só muda quando entra extração nova, e isso reinicia o
#: processo. Com 24 h, quem abria o painel uma vez por dia pegava o cache
#: vencido **toda** vez — 4 s a mais no primeiro acesso (medido em 16/nov).
TTL_DADOS = None


def _escopo(ano: int, nivel: str, mun: str | None, macro: str | None, micro: str | None) -> Escopo:
    """Escopo do recorte corrente, região de saúde e macro inclusive.

    Município aberto manda sobre a região; região sobre a macro; macro sobre
    o estado. É o que faz cards, evolução, pirâmide e composição responderem
    ao clique no mapa — o painel de origem só muda dois cards.
    """
    if nivel == "MUN":
        return Escopo(pack.DOENCA, ano, "MUN", uf=UF_FIXA, mun=mun)
    if micro:
        muns = recortes.municipios_de(micro=micro, uf=UF_FIXA)
    elif macro:
        muns = recortes.municipios_de(macro=macro, uf=UF_FIXA)
    else:
        muns = None
    return Escopo(pack.DOENCA, ano, "UF", uf=UF_FIXA, municipios=tuple(muns) if muns else None)


@st.cache_resource
def _anos() -> list[int]:
    # o banco já traz o ano corrente, incompleto
    return [a for a in leitura.anos_disponiveis(pack.DOENCA) if a <= config.ANO_MAX]


def _muns(nivel: str, mun: str | None, macro: str | None, micro: str | None) -> tuple | None:
    """Municípios do recorte; ``None`` é o estado inteiro."""
    if nivel == "MUN":
        return (mun,)
    if micro:
        return tuple(recortes.municipios_de(micro=micro, uf=UF_FIXA))
    if macro:
        return tuple(recortes.municipios_de(macro=macro, uf=UF_FIXA))
    return None


@st.cache_data(ttl=TTL_DADOS, show_spinner=False)
def _kpis(ano: int, nivel: str, mun: str | None, macro: str | None, micro: str | None):
    """KPIs na régua do Boletim: o município, a soma da região/macro ou PE."""
    return indicadores.do_recorte(ano, _muns(nivel, mun, macro, micro))


@st.cache_data(ttl=TTL_DADOS, show_spinner=False)
def _serie_local(nivel: str, mun: str | None, macro: str | None, micro: str | None) -> pd.DataFrame:
    return indicadores.serie(_muns(nivel, mun, macro, micro))


#: anos da linhazinha dos cards
ANOS_SPARK = 8


def _serie_kpi(metrica: str) -> list | None:
    """Valores do card nos últimos anos, até o escolhido (e o desfecho só até o fechado)."""
    teto = min(nav.ano, config.ANO_MAX_DESFECHO) if metrica in pack.DEPENDE_DE_DESFECHO else nav.ano
    s = _serie_local(nav.nivel, nav.mun, nav.macro, nav.micro)
    if s.empty or metrica not in s:
        return None
    vals = s[(s["ano"] <= teto) & (s["ano"] > teto - ANOS_SPARK)][metrica].tolist()
    return vals if sum(pd.notna(v) for v in vals) >= 2 else None


@st.cache_data(ttl=TTL_DADOS, show_spinner=False)
def _metricas_municipios(ano: int) -> pd.DataFrame:
    return indicadores.metricas(ano)


@st.cache_data(ttl=TTL_DADOS, show_spinner=False)
def _procedencia() -> tuple[str, str] | None:
    """(dados até, processado em) da extração do Boletim."""
    import datetime as dt

    fonte = config.dashboard_dir() / "indicadores_sinan" / "municipios_mensal.parquet"
    if not fonte.is_file():
        return None
    m = pd.read_parquet(fonte)
    m = m[m["ano"] <= config.ANO_MAX]
    ano, mes = m[["ano", "mes"]].drop_duplicates().max()
    fim = (pd.Timestamp(int(ano), int(mes), 1) + pd.offsets.MonthEnd(0)).strftime("%d/%m/%Y")
    feito = dt.datetime.fromtimestamp(fonte.stat().st_mtime).strftime("%d/%m/%Y")
    return fim, feito


@st.cache_data(ttl=TTL_DADOS, show_spinner=False)
def _camada(recorte: str, mun: str | None, detalhe: bool, micro: str | None, macro: str | None):
    """Geometria a desenhar: municípios, macrorregiões ou regiões de saúde."""
    uf = UF_FIXA
    if recorte == "MACRO":
        return geo.regioes(uf, "macro")
    if recorte == "MICRO":
        camada = geo.regioes(uf, "micro")
        # Dentro de uma macro só as regiões de saúde dela, como na origem.
        if macro:
            dentro = {recortes._chave(m) for m in recortes.micros(macro, uf=uf)}
            parte = camada[camada["regiao"].map(recortes._chave).isin(dentro)]
            if not parte.empty:
                return parte
        return camada

    municipios = geo.municipios(uf)
    if detalhe and mun:
        return municipios[municipios["cod_mun6"] == mun]
    if micro:
        dentro = set(recortes.municipios_de(micro=micro, uf=uf))
        parte = municipios[municipios["cod_mun6"].isin(dentro)]
        if not parte.empty:
            return parte
    return municipios


@st.cache_data(ttl=TTL_DADOS, show_spinner=False)
def _geojson(recorte, mun, detalhe, micro, macro):
    return mapa.geometrias_geojson(_camada(recorte, mun, detalhe, micro, macro))


@st.cache_data(ttl=TTL_DADOS, show_spinner=False)
def _valores_mapa(ano: int, metrica: str, recorte: str, macro: str | None) -> pd.Series:
    """Mesma régua dos cards: contagens do Boletim por município, somadas na região."""
    return indicadores.valores(ano, metrica, recorte, macro=macro)


#: anos da linhazinha no tooltip do mapa
ANOS_MINISSERIE = 10


@st.cache_data(ttl=TTL_DADOS, show_spinner=False)
def _minisserie(ano: int, metrica: str, recorte: str, macro: str | None) -> pd.Series:
    """Chave → valores dos últimos anos até o escolhido, pra dica do mapa."""
    anos = [a for a in range(ano - ANOS_MINISSERIE + 1, ano + 1) if a in _anos()]
    tabela = pd.concat({a: _valores_mapa(a, metrica, recorte, macro) for a in anos}, axis=1)
    return tabela.apply(lambda linha: linha.tolist(), axis=1)


#: Linhas do tooltip do mapa: casos e população. A métrica pintada não repete.
_COMPONENTES_TOOLTIP = (("casos", 0), ("pop", 0))


@st.cache_data(ttl=TTL_DADOS, show_spinner=False)
def _detalhes_tooltip(ano: int, metrica: str, recorte: str, macro: str | None):
    return [
        (pack.rotulo(m), _valores_mapa(ano, m, recorte, macro), pack.cor(m), casas)
        for m, casas in _COMPONENTES_TOOLTIP
        if m != metrica
    ]


@st.cache_data(ttl=TTL_DADOS, show_spinner=False)
def _ranking(ano: int, metrica: str, top_n: int, recorte: str, macro: str | None):
    """Os ``top_n`` maiores do recorte do mapa, da mesma série que ele pinta."""
    v = _valores_mapa(ano, metrica, recorte, macro).dropna()
    nomes = _municipios() if recorte == "MUN" else {k: k for k in v.index}
    v = v[v.index.isin(nomes)]
    tabela = pd.DataFrame({"chave": v.index, "nome": [nomes[k] for k in v.index], "valor": v.to_numpy()})
    return (tabela.sort_values(["valor", "nome"], ascending=[False, True])
            .head(int(top_n)).reset_index(drop=True))


@st.cache_data(ttl=TTL_DADOS, show_spinner=False)
def _canal(ano: int, nivel: str, mun: str | None, macro, micro):
    return canal.montar(_escopo(ano, nivel, mun, macro, micro))


@st.cache_data(ttl=TTL_DADOS, show_spinner=False)
def _epicurva(
    ano: int, nivel: str, mun: str | None, macro, micro, ano_min: int | None = None
) -> pd.DataFrame:
    # Aqui a janela entra no leitor, e não no `_recortar`: a epicurva monta a
    # série ano a ano, uma consulta por ano, e cortar antes economiza as idas
    # ao disco em vez de jogar fora o que já custou.
    return canal.epicurva(_escopo(ano, nivel, mun, macro, micro), ano_min=ano_min)


@st.cache_data(ttl=TTL_DADOS, show_spinner=False)
def _serie_anual(nivel: str, mun: str | None, macro, micro, metrica: str) -> pd.DataFrame:
    return leitura.serie_anual(_escopo(_anos()[-1], nivel, mun, macro, micro), metrica)


@st.cache_data(ttl=TTL_DADOS, show_spinner=False)
def _piramide(ano: int, nivel: str, mun: str | None, macro, micro) -> pd.DataFrame:
    # casos novos do banco; a população por faixa segue da pirâmide antiga
    pop = leitura.piramide_completa(_escopo(ano, nivel, mun, macro, micro), "CASOS")
    return indicadores.piramide(ano, _muns(nivel, mun, macro, micro), pop)


@st.cache_data(ttl=TTL_DADOS, show_spinner=False)
def _composicao(ano: int, nivel: str, mun: str | None, macro, micro, variavel: str) -> pd.DataFrame:
    return indicadores.topicos(ano, variavel, _muns(nivel, mun, macro, micro))


@st.cache_data(ttl=TTL_DADOS)
def _meses_com_dado(ano: int) -> int:
    return indicadores.meses_com_dado(ano)


@st.cache_data(ttl=TTL_DADOS)
def _municipios() -> dict[str, str]:
    """Código de 6 dígitos → nome."""
    camada = geo.municipios(UF_FIXA)
    return dict(zip(camada["cod_mun6"], camada["nome_mun"], strict=True))


# ---------------------------------------------------------------------------
# Estado
# ---------------------------------------------------------------------------

def _ano_inicial() -> int:
    """O último ano do painel; o corrente, incompleto, nem entra no seletor."""
    return config.ANO_MAX if config.ANO_MAX in _anos() else _anos()[-1]


def _aquecer() -> None:
    """Enche o cache da tela de abertura antes de alguém pedir.

    O primeiro acesso depois de subir o container pagava sozinho a leitura de
    tudo: 12,5 s até a tela de cima, contra 7,6 s nos seguintes. Como o
    processo é um só e o cache é dele, dá para fazer esse trabalho enquanto
    ninguém está olhando.
    """
    ano = _ano_inicial()
    _municipios()
    for metrica in pack.METRICAS_MAPA:
        _valores_mapa(ano, metrica, "MUN", None)
    _kpis(ano, "UF", None, None, None)
    _kpis(ano - 1, "UF", None, None, None)
    _geojson("MUN", None, False, None, None)
    _canal(ano, "UF", None, None, None)
    _epicurva(ano, "UF", None, None, None)
    _piramide(ano, "UF", None, None, None)
    for variavel in pack.VARIAVEIS_DESTAQUE:
        _composicao(ano, "UF", None, None, None, variavel)


@st.cache_resource(show_spinner=False)
def _aquecimento():
    """Dispara o aquecimento uma vez por processo, fora do caminho do usuário.

    Ligado por `AQUECER_CACHE=1`, que o `docker-compose.yml` define — e só
    ele. Na suíte a thread concorre com o teste pelas mesmas chaves de cache e
    derrubava o painel de indicadores; `streamlit.runtime.exists()` não serve
    de porteiro porque fica verdadeiro depois que qualquer teste sobe runtime.
    """
    import os

    from streamlit.runtime.scriptrunner import add_script_run_ctx, get_script_run_ctx

    if os.environ.get("AQUECER_CACHE") != "1":
        return None

    def tentar() -> None:
        try:
            _aquecer()
        except Exception:  # aquecer é conforto, não pode derrubar o painel
            logging.getLogger(__name__).exception("falhou ao aquecer o cache")

    tarefa = threading.Thread(target=tentar, name="aquecer-cache", daemon=True)
    add_script_run_ctx(tarefa, get_script_run_ctx())
    tarefa.start()
    return tarefa


_aquecimento()

if "nav" not in st.session_state:
    st.session_state.nav = Navegacao(doenca=pack.DOENCA, ano=_ano_inicial())
nav: Navegacao = st.session_state.nav


def _desfecho_aberto() -> bool:
    """Ano com tratamento ainda em curso: cura e companhia não fecharam."""
    return nav.ano > config.ANO_MAX_DESFECHO


def _metricas_do_mapa() -> tuple[str, ...]:
    if _desfecho_aberto():
        return tuple(m for m in pack.METRICAS_MAPA if m not in pack.DEPENDE_DE_DESFECHO)
    return pack.METRICAS_MAPA


def _ler_endereco() -> None:
    """Abre o painel no que o link diz; o que não reconhece, ignora."""
    q = st.query_params
    if (ano := q.get("ano", "")).isdigit() and int(ano) in _anos():
        nav.ano = int(ano)
    if q.get("metrica") in pack.METRICAS_MAPA:
        nav.metrica = q["metrica"]
    macro, micro = q.get("macro"), q.get("micro")
    if macro in recortes.macros():
        nav.entrar_macro(macro)
        if micro in recortes.micros(macro):
            nav.entrar_micro(micro)
    elif q.get("recorte") in RECORTES:
        nav.definir_recorte(q["recorte"])
    if (mun := q.get("mun")) in _municipios():
        nav.entrar_municipio(mun, nome=_municipios()[mun])


def _endereco() -> dict[str, str]:
    """O estado da tela no link; o que é padrão fica de fora."""
    e = {"ano": str(nav.ano), "metrica": nav.metrica}
    if nav.recorte != "MUN":
        e["recorte"] = nav.recorte
    if nav.macro:
        e["macro"] = nav.macro
    if nav.micro:
        e["micro"] = nav.micro
    if nav.nivel == "MUN" and nav.mun:
        e["mun"] = nav.mun
    return e


if not st.session_state.get("_endereco_lido"):
    _ler_endereco()
    st.session_state["_endereco_lido"] = True

# cura e companhia saem do mapa no ano aberto
if nav.metrica not in _metricas_do_mapa():
    nav.metrica = "incid"


def _ao_mudar_metrica() -> None:
    """Aplica a métrica **antes** do rerun, não durante.

    O seletor fica abaixo dos cards de KPI. Lendo o valor no ponto em que o
    widget é criado, os cards — já desenhados — realçavam a métrica antiga,
    e só o rerun seguinte (um segundo clique em qualquer coisa) os punha em
    dia. O callback roda antes do script, então todo mundo vê o valor novo
    na mesma passada. Desmarcar o botão (o `segmented_control` permite)
    devolve a métrica que estava.
    """
    escolhida = st.session_state.get("metrica_sel")
    if escolhida:
        nav.metrica = escolhida
    else:
        st.session_state["metrica_sel"] = nav.metrica


if st.session_state.get("metrica_sel") != nav.metrica:
    # Primeira passada, ou a métrica mudou por outro caminho: o widget
    # segue `nav`, nunca o contrário.
    st.session_state["metrica_sel"] = nav.metrica

if dict(st.query_params) != _endereco():
    st.query_params.from_dict(_endereco())

st.markdown(ui.css_base(), unsafe_allow_html=True)
st.markdown(ui.css_layout(), unsafe_allow_html=True)
tema.botao_tema()
st.markdown(
    f"<style>:root{{--intro-accent:{pack.CORES['primary']};}}</style>",
    unsafe_allow_html=True,
)


# ---------------------------------------------------------------------------
# Cabeçalho e faixa de KPIs
# ---------------------------------------------------------------------------

st.markdown(
    ui.faixa_intro(
        f"Painel de Monitoramento da {pack.TITULO} de PE",
        # o lugar está na trilha logo abaixo; aqui só o ano
        escopo=f"Ano: {nav.ano}",
        cor=pack.CORES["primary"],
        procedencia=_procedencia(),
        ajuda_procedencia="Último mês do SINAN nacional incluído nesta versão e "
                          "data em que a extração foi processada.",
    ),
    unsafe_allow_html=True,
)

# Ano parcial se **detecta** pelos meses com dado, não se presume.
if (meses := _meses_com_dado(nav.ano)) < 12:
    st.warning(
        f"**{nav.ano} está incompleto** — dado até "
        f"{MESES[meses - 1] if meses else '—'} ({meses} de 12 meses). "
        f"Não compare o total com anos fechados.",
        icon=":material/schedule:",
    )


#: Janelas de tempo oferecidas para as séries, em anos.
#:
#: Medido em 30/set/2026: a epicurva varrendo de 2010 até o ano selecionado
#: custava 329 ms em PE e 585 ms numa macrorregião — 90% do tempo do painel,
#: porque ela monta a série com uma consulta por ano e a série mensal daqui
#: ainda busca a população da região no `incidence`. Dez anos é o recorte que
#: o Boletim publica, e é o padrão aqui pelo mesmo motivo.
JANELAS = (5, 10, 15)
JANELA_PADRAO = 10


def _janela() -> int:
    """Quantos anos as séries mostram."""
    return int(st.session_state.get("janela") or JANELA_PADRAO)


def _ano_inicial_da_janela() -> int:
    """Primeiro ano da janela, contando de trás para frente a partir do ano
    selecionado."""
    return nav.ano - _janela() + 1


def _recortar(dados: pd.DataFrame) -> pd.DataFrame:
    """Deixa na série só os anos da janela.

    Filtrar aqui, e não no leitor, é de propósito: os leitores são cacheados
    por recorte geográfico, e pôr a janela na chave multiplicaria o cache por
    três para devolver sempre o mesmo subconjunto.
    """
    if dados.empty or "ano" not in dados:
        return dados
    return dados[(dados["ano"] <= nav.ano) & (dados["ano"] >= _ano_inicial_da_janela())]


def _lugar_do_mun() -> tuple[str, str] | None:
    """(macro, região de saúde) do município aberto."""
    t = recortes.lookup(UF_FIXA)
    linha = t[t["cod_mun6"] == nav.mun]
    return None if linha.empty else (linha["macro"].iloc[0], linha["micro"].iloc[0])


def _trilha() -> None:
    """PE › macro › região › município, como no RecifeTB: cada elo de cima é um botão."""
    macro, micro = nav.macro, nav.micro
    if nav.nivel == "MUN" and (lugar := _lugar_do_mun()):
        macro, micro = lugar
    elos: list[tuple[str, object]] = [("Pernambuco", nav.reset)]
    if macro:
        elos.append((macro, lambda m=macro: nav.ir_para_macro(m)))
    if micro:
        elos.append((f"Região {micro}", lambda m=macro, r=micro: nav.ir_para_micro(m, r)))
    if nav.nivel == "MUN":
        elos.append((nav.nome_mun or nav.mun, None))
    else:
        elos[-1] = (elos[-1][0], None)
    with st.container(horizontal=True, key="trilha", vertical_alignment="center", gap=None):
        for i, (rotulo, ir) in enumerate(elos):
            if i:
                st.markdown('<span class="trilha-sep">›</span>', unsafe_allow_html=True)
            if ir is None:
                st.markdown(f'<span class="trilha-atual">{escape(rotulo)}</span>',
                            unsafe_allow_html=True)
            else:
                st.button(rotulo, key=f"trilha-{i}", type="tertiary", on_click=ir)


def _nome_local() -> str:
    if nav.nivel == "MUN":
        return nav.nome_mun or nav.mun or "Pernambuco"
    if nav.micro:
        return f"Região {nav.micro}"
    return nav.macro or "Pernambuco"


def _comparado(valor: float, ref: float, nome_ref: str) -> str:
    razao = valor / ref
    ref_txt = ui.formatar_decimal(ref, 1)
    if razao >= 1.05:
        return f"{ui.formatar_decimal(razao, 1)}× a de {nome_ref} ({ref_txt})"
    if razao <= 0.95:
        return f"{ui.formatar_inteiro((1 - razao) * 100)}% abaixo da de {nome_ref} ({ref_txt})"
    return f"igual à de {nome_ref} ({ref_txt})"


def _manchete(atual, anterior) -> str | None:
    """A frase do topo: casos, incidência com comparação e cura contra a meta."""
    casos = getattr(atual, "casos", None)
    if not casos:
        return None
    rotulo = "caso novo" if casos == 1 else "casos novos"
    texto = f"<b>{escape(_nome_local())}, {nav.ano}.</b> {ui.formatar_inteiro(casos)} {rotulo}"
    if (incid := getattr(atual, "incid", None)) is not None:
        texto += f", o que dá <b>{ui.formatar_decimal(incid, 1)} por 100 mil hab.</b>"
        pe = _kpis(nav.ano, "UF", None, None, None)
        if _nome_local() != "Pernambuco" and pe and pe.incid:
            texto += f", {_comparado(incid, pe.incid, 'Pernambuco')}"
        elif anterior is not None and getattr(anterior, "incid", None):
            # o valor de antes, e não %: o card mostra a diferença em pontos
            texto += f" ({ui.formatar_decimal(anterior.incid, 1)} em {nav.ano - 1})"
    texto += "."
    if not _desfecho_aberto() and (cura := getattr(atual, "cura_pct", None)) is not None:
        lado = "abaixo da" if cura < 85 else "dentro da"
        texto += f" Cura de <b>{ui.formatar_decimal(cura, 1)}%</b>, {lado} meta de 85%."
    return texto


def _card(metrica: str, atual, anterior) -> None:
    """Um card de KPI, no formato do RecifeTB: valor, fração, variação e linhazinha."""
    valor = getattr(atual, metrica, None)
    antes = getattr(anterior, metrica, None) if anterior else None
    em_aberto = _desfecho_aberto() and metrica in pack.DEPENDE_DE_DESFECHO
    if em_aberto:
        valor = antes = None
    taxa = metrica in pack.TAXAS
    partes = [nav.nome_mun or nav.mun] if nav.nivel == "MUN" else []
    if em_aberto:
        partes = [f"Tratamentos de {nav.ano} ainda em curso"]
    elif metrica == "mortalidade" and valor is None:
        partes.append("SIM ainda sem este ano")
    if metrica == "incid" and getattr(atual, "casos", None):
        partes.append(f"{ui.formatar_inteiro(atual.casos)} casos")
    if not em_aberto and (fracao := pack.FRACAO_KPI.get(metrica)):
        num, den = (getattr(atual, campo, None) for campo in fracao)
        if num is not None and den:
            partes.append(f"{ui.formatar_inteiro(num)} de {ui.formatar_inteiro(den)}")
    st.markdown(
        ui.kpi_card(
            pack.rotulo_curto(metrica),
            ui.formatar_decimal(valor) if taxa else ui.formatar_inteiro(valor),
            cor=pack.cor(metrica),
            subtitulo=" • ".join(partes),
            selecionado=metrica == nav.metrica,
            badge_delta=ui.delta(
                valor, antes, taxa=taxa, bom_se_cai=metrica in pack.BOM_SE_CAI, sufixo="",
            ),
            ajuda=" — ".join(
                parte for parte in
                (pack.rotulo(metrica), pack.descricao(metrica),
                 "A variação é contra o mesmo recorte no ano anterior.")
                if parte
            ),
            icone=pack.icone(metrica),
            serie=None if em_aberto else _serie_kpi(metrica),
        ),
        unsafe_allow_html=True,
    )


atual = anterior = None
with resiliencia.painel("Indicadores"):
    atual = _kpis(nav.ano, nav.nivel, nav.mun, nav.macro, nav.micro)
    anterior = (
        _kpis(nav.ano - 1, nav.nivel, nav.mun, nav.macro, nav.micro)
        if nav.ano > min(_anos()) else None
    )
    _trilha()
    if manchete := _manchete(atual, anterior):
        st.markdown(ui.manchete(manchete), unsafe_allow_html=True)
    faixa = st.container(key="faixa-kpis")
    for inicio in range(0, len(pack.LAYOUT_KPI), POR_LINHA):
        linha = pack.LAYOUT_KPI[inicio : inicio + POR_LINHA]
        for coluna, metrica in zip(faixa.columns(len(linha)), linha, strict=True):
            with coluna:
                _card(metrica, atual, anterior)


# ---------------------------------------------------------------------------
# Linha 1: mapa à esquerda, abas à direita
# ---------------------------------------------------------------------------

# Os controles numa faixa própria, acima das duas colunas — como no RecifeTB.
# Dentro da coluna do mapa eles comiam um terço da altura e quebravam em três
# linhas; numa faixa de largura inteira cabem os cinco lado a lado.
with resiliencia.painel("Controles"), st.container(border=True, key="cartao-controles"):
    col_ano, col_metrica, col_recorte, col_cores, col_busca = st.columns(
        [1.6, 3.7, 3.2, 3.2, 2.3], vertical_alignment="top"
    )
    with col_ano:
        escolhido = st.selectbox("Ano", _anos(), index=_anos().index(nav.ano), key="ano")
        if escolhido != nav.ano:
            nav.ano = escolhido
            st.rerun()
    with col_metrica:
        st.segmented_control(
            "Métrica",
            _metricas_do_mapa(),
            format_func=pack.rotulo_curto,
            key="metrica_sel",
            on_change=_ao_mudar_metrica,
            help="Define o que o mapa pinta e o que o ranking ordena.",
        )
    with col_recorte:
        # **Sem `key`**: o clique no mapa também move o recorte, e um widget
        # dono do valor entraria em laço com a navegação.
        recorte = st.segmented_control(
            "Nível do mapa",
            RECORTES,
            format_func=lambda r: ROTULO_RECORTE[r],
            default=nav.recorte,
            help="Municípios, ou agregado por macrorregião e região de saúde.",
        )
        if recorte and recorte != nav.recorte:
            nav.definir_recorte(recorte)
            st.rerun()
    with col_cores:
        classificacao = st.segmented_control(
            "Cores",
            mapa.CLASSIFICACOES,
            format_func=lambda c: ROTULO_CLASSIFICACAO[c],
            default=st.session_state.get("classificacao", "FIXA"),
            help=AJUDA_CLASSIFICACAO,
        )
        if classificacao:
            st.session_state["classificacao"] = classificacao
        classificacao = st.session_state.get("classificacao", "FIXA")
    with col_busca:
        nomes = _municipios()
        opcoes = [TODO_O_ESTADO, *sorted(nomes, key=lambda c: nomes[c])]
        selecionado = nav.mun if nav.mun in nomes else None
        municipio = st.selectbox(
            "Buscar município",
            opcoes,
            index=0 if selecionado is None else opcoes.index(selecionado),
            format_func=lambda c: c if c == TODO_O_ESTADO else nomes[c],
        )
        if municipio == TODO_O_ESTADO:
            if nav.nivel == "MUN":
                nav.voltar()
                st.rerun()
        elif municipio != nav.mun:
            nav.entrar_municipio(municipio, nome=nomes[municipio])
            st.rerun()


esquerda, direita = st.columns([5, 6], gap="medium")

with esquerda:
    with resiliencia.painel("Mapa"), st.container(border=True, key="cartao-mapa"):
        recorte_mapa = nav.recorte
        serie_mapa = _valores_mapa(nav.ano, nav.metrica, recorte_mapa, nav.macro)
        camada = _camada(recorte_mapa, nav.mun, nav.detalhe, nav.micro, nav.macro)
        chave = "regiao" if recorte_mapa in ("MACRO", "MICRO") else "cod_mun6"
        if chave == "cod_mun6":
            # região aberta: a legenda conta só os municípios que estão na tela
            serie_mapa = serie_mapa[serie_mapa.index.isin(camada["cod_mun6"])]

        if serie_mapa.dropna().empty:
            st.markdown(
                ui.painel_vazio("Mapa", "Sem dado para este recorte.", mapa=True),
                unsafe_allow_html=True,
            )
        else:
            desenho, escala = mapa.deck(
                camada,
                serie_mapa,
                chave=chave,
                rampa=pack.rampa_mapa(nav.metrica),
                rotulo_metrica=pack.rotulo(nav.metrica),
                coluna_nome="regiao" if chave == "regiao" else "nome_mun",
                decimais=1 if nav.metrica in pack.TAXAS else 0,
                altura=ALTURA_MAPA,
                geometrias=_geojson(recorte_mapa, nav.mun, nav.detalhe, nav.micro, nav.macro),
                destacado=nav.destacado or (nav.mun if nav.nivel == "MUN" and not nav.detalhe else None),
                # voa até o município sem perder os vizinhos
                foco_vizinhanca=FOCO_VIZINHANCA,
                foco_minimo=FOCO_MINIMO,
                # só município aproxima no mesmo mapa; macro e micro trocam de camada
                voo_no_clique=chave == "cod_mun6" and not nav.detalhe,
                minisserie=_minisserie(nav.ano, nav.metrica, recorte_mapa, nav.macro),
                metodo=classificacao,
                cortes_fixos=pack.cortes_fixos(nav.metrica),
                detalhes=_detalhes_tooltip(nav.ano, nav.metrica, recorte_mapa, nav.macro),
            )
            # Componente próprio, com `key` **estável**: é o que mantém o deck
            # vivo entre reruns e faz a câmera voar de um recorte ao outro em
            # vez de trocar de slide. O clique volta com um nonce; o último
            # tratado fica em `session_state` para o mesmo evento não navegar
            # duas vezes.
            evento = mapa_componente.desenhar(
                desenho, altura=ALTURA_MAPA, key="mapa",
                titulo=f"Mapa de Pernambuco: {pack.rotulo(nav.metrica)}",
            )
            # O N de cada classe vai na própria legenda. O painel de origem
            # tem uma segunda caixa, "regiões por classe", que repete as faixas
            # só para acrescentar a contagem — em quintis ela é sempre 37, e
            # em endemicidade é onde o número diz algo ("9 hiperendêmicos").
            contagem = mapa.classificar(serie_mapa, escala).value_counts()
            st.markdown(
                mapa.legenda(
                    escala,
                    pack.rotulo(nav.metrica),
                    contagem=contagem,
                    nomes=pack.nomes_fixos(nav.metrica) if classificacao == "FIXA" else None,
                ),
                unsafe_allow_html=True,
            )

            alvo, nonce = mapa_componente.alvo_do_clique(
                evento, st.session_state.get("clique_mapa")
            )
            if nonce:
                st.session_state["clique_mapa"] = nonce
            if alvo:
                if recorte_mapa == "MACRO" and alvo != nav.macro:
                    nav.entrar_macro(alvo)
                    st.rerun()
                elif recorte_mapa == "MICRO" and alvo != nav.micro:
                    nav.entrar_micro(alvo)
                    st.rerun()
                elif recorte_mapa == "MUN":
                    if alvo == nav.mun and not nav.detalhe:
                        nav.abrir_detalhe()
                        st.rerun()
                    elif alvo != nav.mun and alvo in nomes:
                        nav.entrar_municipio(alvo, nome=nomes[alvo])
                        st.rerun()

        if nav.pode_voltar:
            b1, b2 = st.columns(2)
            if b1.button("◀ Voltar", key="voltar"):
                nav.voltar()
                st.rerun()
            if b2.button("Ver Pernambuco inteiro", key="voltar_pe"):
                nav.reset()
                st.rerun()


with direita, st.container(border=True, key="cartao-graficos"):
    no_mun = nav.nivel == "MUN"
    nome_lugar = _nome_local()
    no_estado = nome_lugar == "Pernambuco"
    abas = [
        *(["Município"] if no_mun else []),
        "Evolução temporal",
        "Desfechos",
        f"Ranking de {UNIDADE_RECORTE[nav.recorte]}",
        "Pirâmide etária",
    ]
    # município novo abre direto na aba dele; sem município ela some
    if no_mun and st.session_state.get("_retrato_de") != nav.mun:
        st.session_state["abas_graficos"] = "Município"
        st.session_state["_retrato_de"] = nav.mun
    if not no_mun:
        st.session_state.pop("_retrato_de", None)
        if st.session_state.get("abas_graficos") not in abas:
            st.session_state["abas_graficos"] = abas[0]
    paineis = dict(zip(abas, st.tabs(abas, key="abas_graficos", on_change="rerun"), strict=True))
    estado = _kpis(nav.ano, "UF", None, None, None)
    serie_pe = _serie_local("UF", None, None, None)

    if no_mun:
        # só a aba aberta roda: o gráfico nasce visível e anima a entrada
        if paineis["Município"].open is not False:
            with paineis["Município"], resiliencia.painel("Município"):
                k = atual
                casos = int(getattr(k, "casos", 0) or 0)
                razao, apoio = 1.0, None
                if k is not None and k.incid is not None and estado.incid:
                    razao = k.incid / estado.incid
                    apoio = f"Incidência de {ui.formatar_decimal(k.incid, 1)} por 100 mil — " + \
                        _comparado(k.incid, estado.incid, "Pernambuco") + "."
                rotulo_casos = "caso novo" if casos == 1 else "casos novos"
                st.markdown(ui.frase(
                    ui.formatar_inteiro(casos),
                    f"{rotulo_casos} de tuberculose em {nome_lugar} em {nav.ano}.",
                    apoio, pack.cor("incid") if razao >= 1.05 else AZUL_PE,
                ), unsafe_allow_html=True)

                tabela_m = _metricas_municipios(nav.ano)
                nomes = _municipios()
                incid_m = tabela_m["incid"].dropna()
                incid_m = incid_m[incid_m.index.isin(nomes)]
                pos = indicadores.posicao(incid_m, nav.mun)
                # município pequeno com 3 casos passa de 300: o ponto fica no fim da faixa
                teto = float(np.ceil(incid_m.quantile(0.97) / 10) * 10)
                if pos is not None:
                    st.markdown(ui.titulo_painel(
                        f"{pos}ª maior incidência entre {len(incid_m)} municípios",
                        ajuda=f"Cada ponto é um município. Acima de {ui.formatar_inteiro(teto)} por 100 mil "
                              "o ponto fica no fim da faixa: em município pequeno um caso pesa muito.",
                    ), unsafe_allow_html=True)
                    evento_faixa = grafico_componente.desenhar(
                        grafico_componente.faixa(
                            incid_m.clip(upper=teto).rename(index=nomes), destaque=nomes.get(nav.mun),
                            rotulo=pack.rotulo("incid"), cor=pack.cor("incid"), casas=1, maximo=teto,
                            texto_destaque=f"{pos}º de {len(incid_m)}",
                            referencia=("PE", float(estado.incid)),
                        ),
                        altura=170, key="faixa",
                    )
                    clicado, nonce = grafico_componente.alvo_do_clique(
                        evento_faixa, st.session_state.get("clique_faixa"))
                    if nonce:
                        st.session_state["clique_faixa"] = nonce
                    chaves = {v: c for c, v in nomes.items()}
                    if clicado and chaves.get(clicado) and chaves[clicado] != nav.mun:
                        nav.entrar_municipio(chaves[clicado], nome=clicado)
                        st.rerun()
                    st.caption("Clique em outro ponto para trocar de município.")

                st.markdown(ui.titulo_painel(
                    "Os indicadores contra Pernambuco",
                    ajuda="Cada eixo vai até o valor que 95% dos municípios não passam. Leitura de "
                          "formato: o valor exato está nos cards. Interrupção, não avaliados e "
                          "coinfecção são melhores quanto menores.",
                ), unsafe_allow_html=True)
                eixos, do_mun, do_estado = [], [], []
                for m in indicadores.EIXOS_TEIA:
                    if _desfecho_aberto() and m in pack.DEPENDE_DE_DESFECHO:
                        continue
                    topo = float(np.ceil(tabela_m[m].quantile(0.95) / 10) * 10) or 1.0
                    eixos.append((pack.rotulo_curto(m), topo))
                    do_mun.append(min(getattr(k, m, None) or 0.0, topo))
                    do_estado.append(min(getattr(estado, m, None) or 0.0, topo))
                grafico_componente.desenhar(
                    grafico_componente.teia(eixos, [(nome_lugar, do_mun, pack.cor("incid")),
                                                    ("Pernambuco", do_estado, CINZA_REFERENCIA)]),
                    altura=330, key="teia",
                )

                juntas = _serie_local(nav.nivel, nav.mun, nav.macro, nav.micro)[["ano", "incid"]].merge(
                    serie_pe[["ano", "incid"]].rename(columns={"incid": "pe"}), on="ano", how="left")
                st.markdown(ui.titulo_painel(
                    f"Como chegou aqui: {nome_lugar} e Pernambuco",
                    ajuda="Incidência por ano (casos novos por 100 mil). Em município pequeno um ou "
                          "dois casos mexem muito a linha: olhe a direção, não o ano solto.",
                ), unsafe_allow_html=True)
                grafico_componente.desenhar(
                    grafico_componente.linhas_anuais(
                        juntas, series={"incid": (nome_lugar, pack.cor("incid")),
                                        "pe": ("Pernambuco", CINZA_REFERENCIA)},
                        rotulo=pack.rotulo("incid"), ano=nav.ano,
                    ),
                    altura=230, key="linha-retrato",
                )

    if paineis["Evolução temporal"].open is not False:
        with paineis["Evolução temporal"], resiliencia.painel("Evolução temporal"):
            horizonte = st.radio(
                "Horizonte", ["Meses do ano", "Todos os anos"],
                horizontal=True, label_visibility="collapsed",
            )
            if horizonte == "Meses do ano":
                canal_atual = _canal(nav.ano, nav.nivel, nav.mun, nav.macro, nav.micro)
                figura = grafico_componente.canal_endemico(
                    canal_atual, rotulo=pack.rotulo("incid"), cor=pack.cor("incid"), anos_agrupados=True,
                )
                titulo_serie = "Canal endêmico"
                rodape = ""
                if canal_atual.anos:
                    fora = canal.meses_fora_da_faixa(canal_atual)
                    acima = int((fora["posicao"] == "acima").sum())
                    rodape = AVISO_CANAL.format(
                        n=len(canal_atual.anos), anos=", ".join(str(a) for a in canal_atual.anos),
                    )
                    if acima:
                        rodape += f" Em {nav.ano}, **{acima} de 12 meses** ficaram acima do topo da faixa."
            else:
                local = _recortar(_serie_local(nav.nivel, nav.mun, nav.macro, nav.micro))[["ano", "incid"]]
                series = {"incid": (nome_lugar, pack.cor("incid"))}
                if not no_estado:
                    local = local.merge(serie_pe[["ano", "incid"]].rename(columns={"incid": "pe"}),
                                        on="ano", how="left")
                    series["pe"] = ("Pernambuco", CINZA_REFERENCIA)
                figura = grafico_componente.linhas_anuais(
                    local, series=series, rotulo=pack.rotulo("incid"), ano=nav.ano,
                    referencias=[("Meta 2035", META_INCID)],
                )
                titulo_serie = "Incidência por ano"
                rodape = ("Casos novos por 100 mil habitantes, na definição do Boletim. A meta é a do "
                          "Plano Nacional pelo Fim da Tuberculose: menos de 10 por 100 mil até 2035.")
            st.markdown(ui.titulo_painel(titulo_serie, ajuda=rodape), unsafe_allow_html=True)
            grafico_componente.desenhar(
                figura, altura=ALTURA_LINHA_1 - 200,
                key="canal" if horizonte == "Meses do ano" else "anual",
            )
            titulo_epi, botoes_epi = st.columns([4, 6], vertical_alignment="center")
            with titulo_epi:
                st.markdown(
                    ui.titulo_painel(
                        "Epicurva por mês",
                        ajuda="Casos por mês de diagnóstico, em série contínua. "
                              "A janela vale também para a série anual.",
                    ),
                    unsafe_allow_html=True,
                )
            with botoes_epi:
                st.segmented_control(
                    "Janela", JANELAS, format_func=lambda j: f"{j}a",
                    default=st.session_state.get("janela", JANELA_PADRAO),
                    key="janela", label_visibility="collapsed",
                )
            grafico_componente.desenhar(
                grafico_componente.epicurva(
                    _epicurva(nav.ano, nav.nivel, nav.mun, nav.macro, nav.micro, _ano_inicial_da_janela()),
                    rotulo="Casos", cor=pack.cor("casos"), ano_em_foco=nav.ano,
                ),
                altura=220, key="epicurva",
            )

    if paineis["Desfechos"].open is not False:
        with paineis["Desfechos"], resiliencia.painel("Desfechos"):
            cores_desf = indicadores.DESFECHOS
            # ano com tratamento em curso mostra o último ano fechado, e diz
            ano_desf = min(nav.ano, config.ANO_MAX_DESFECHO)
            if ano_desf != nav.ano:
                st.caption(f"ⓘ Os tratamentos de {nav.ano} ainda estão em curso; "
                           f"aqui vai {ano_desf}, o último ano com desfecho fechado.")
            k_desf = _kpis(ano_desf, nav.nivel, nav.mun, nav.macro, nav.micro)
            estado_desf = _kpis(ano_desf, "UF", None, None, None)
            if not no_estado and k_desf is not None:
                linhas = []
                for nome_linha, contagens in ((nome_lugar, k_desf), ("Pernambuco", estado_desf)):
                    partes = indicadores.desfechos(contagens)
                    base = partes.sum() or 1.0
                    linhas.append({"nome": nome_linha, **(partes / base * 100).to_dict()})
                st.markdown(ui.titulo_painel(
                    f"Como terminou o tratamento: {nome_lugar} e Pernambuco",
                    ajuda="Casos novos do ano por desfecho, em % da coorte (sem falência, mudança de "
                          "esquema e TB-DR). A meta de cura é 85%.",
                ), unsafe_allow_html=True)
                grafico_componente.desenhar(
                    grafico_componente.barras_por_grupo(
                        pd.DataFrame(linhas),
                        partes={c: (c, cor) for c, cor in cores_desf.items()},
                        rotulo="% dos casos novos", casas=1, sufixo="%", largura_rotulo=130,
                    ),
                    altura=230, key="desfecho-local",
                )
            if k_desf is not None:
                desf = indicadores.desfechos(k_desf)
                st.markdown(ui.titulo_painel(
                    f"Caminho dos casos novos de {ano_desf}",
                    ajuda="Para onde foram os casos novos do ano: cada fita é um desfecho, com o N. "
                          "Cura abaixo de 85% e interrupção acima de 5% estão fora das metas.",
                ), unsafe_allow_html=True)
                coorte = f"Coorte de {ano_desf}"
                fluxos = pd.DataFrame({"origem": coorte, "destino": desf.index, "valor": desf.to_numpy()})
                grafico_componente.desenhar(
                    grafico_componente.sankey(
                        fluxos, cores={coorte: pack.cor("casos"), **cores_desf},
                        lados=(nome_lugar, "desfecho"), rotulo="casos", margens=(110, 170),
                    ),
                    altura=340, key="sankey",
                )
            st.markdown(ui.titulo_painel(
                "Cura e interrupção por ano",
                ajuda="Em % dos casos novos de cada ano. Metas do Ministério da Saúde: cura de "
                      "85% ou mais, interrupção de 5% ou menos.",
            ), unsafe_allow_html=True)
            serie_desf = _serie_local(nav.nivel, nav.mun, nav.macro, nav.micro)
            serie_desf = serie_desf[serie_desf["ano"] <= config.ANO_MAX_DESFECHO]
            grafico_componente.desenhar(
                grafico_componente.linhas_anuais(
                    serie_desf,
                    series={"cura_pct": ("Cura", pack.cor("cura_pct")),
                            "interrupcao_trat_pct": ("Interrupção", pack.cor("interrupcao_trat_pct"))},
                    rotulo="% dos casos novos", ano=min(nav.ano, config.ANO_MAX_DESFECHO), maximo=100,
                    referencias=[("Meta de cura 85%", 85.0), ("Meta de interrupção 5%", 5.0)],
                ),
                altura=280, key="linha-desfechos",
            )

    if paineis[abas[-2]].open is not False:
        with paineis[abas[-2]], resiliencia.painel("Ranking"):
            maximo = {"MUN": 30, "MACRO": 4, "MICRO": 12}[nav.recorte]
            top_n = (
                st.slider("Quantos exibir", 5, maximo, min(15, maximo), step=5, key=f"top_n_{nav.recorte}")
                if maximo > 5 else maximo
            )
            tabela = _ranking(nav.ano, nav.metrica, top_n, nav.recorte, nav.macro)
            escala_mapa = mapa.escala(
                _valores_mapa(nav.ano, nav.metrica, nav.recorte, nav.macro),
                pack.rampa_mapa(nav.metrica),
                metodo=classificacao,
                cortes_fixos=pack.cortes_fixos(nav.metrica),
                decimais=1 if nav.metrica in pack.TAXAS else 0,
            )
            evento_rank = grafico_componente.desenhar(
                grafico_componente.ranking(
                    tabela,
                    rotulo=pack.rotulo(nav.metrica),
                    cor=pack.cor(nav.metrica),
                    escala=escala_mapa,
                    selecionado=(nav.destacado or (nav.mun if no_mun else None)) if nav.recorte == "MUN" else None,
                    largura_rotulo=grafico_componente.LARGURA_ROTULO_RANKING,
                ),
                altura=max(
                    ALTURA_LINHA_1 - 200,
                    grafico_componente.ALTURA_MIN_RANKING,
                    grafico_componente.ALTURA_BARRA_RANKING * len(tabela) + grafico_componente.ALTURA_EIXO_RANKING,
                ),
                key="ranking",
            )
            clicado, nonce_rank = grafico_componente.alvo_do_clique(
                evento_rank, st.session_state.get("clique_ranking")
            )
            if nonce_rank:
                st.session_state["clique_ranking"] = nonce_rank
            if clicado:
                if nav.recorte == "MACRO" and clicado != nav.macro:
                    nav.entrar_macro(clicado)
                    st.rerun()
                elif nav.recorte == "MICRO" and clicado != nav.micro:
                    nav.entrar_micro(clicado)
                    st.rerun()
                elif nav.recorte == "MUN" and clicado != nav.mun:
                    nav.entrar_municipio(clicado, nome=_municipios().get(clicado))
                    st.rerun()

    if paineis["Pirâmide etária"].open is not False:
        with paineis["Pirâmide etária"], resiliencia.painel("Pirâmide etária"):
            dados_pir = _piramide(nav.ano, nav.nivel, nav.mun, nav.macro, nav.micro)
            por_100mil = st.toggle(
                "Por 100 mil habitantes",
                help="Desconta o tamanho de cada faixa etária na população.",
            )
            grafico_componente.desenhar(
                grafico_componente.piramide(dados_pir, rotulo="Casos", por_100mil=por_100mil),
                altura=max(ALTURA_LINHA_1 - 160, 280, 30 * dados_pir["faixa_etaria"].nunique() + 80),
                key="piramide",
            )


# ---------------------------------------------------------------------------
# Linha 2: tópicos de interesse
# ---------------------------------------------------------------------------

TOPICOS_POR_LINHA = 2
ALTURA_MINIMA_TOPICO = 175
LARGURA_ROTULO_TOPICO = 150

AJUDA_TOPICOS = (
    "Distribuição de cada variável da ficha de tuberculose no recorte corrente. "
    "As dez que abrem são as que a vigilância olha primeiro; as demais estão "
    "no seletor. Abaixo de cinco registros o percentual não é publicável e só "
    "a contagem aparece."
)


def _desenhar_topico(variavel: str, rotulo: str, altura: int) -> None:
    dados = _composicao(nav.ano, nav.nivel, nav.mun, nav.macro, nav.micro, variavel)
    # ECharts vivo, uma instância por variável (`key` leva o código): ao
    # clicar no mapa, as barras das dez deslizam juntas para o recorte novo.
    grafico_componente.desenhar(
        grafico_componente.composicao(
            dados,
            rotulo=rotulo,
            cor=pack.cor("casos"),
            largura_rotulo=LARGURA_ROTULO_TOPICO,
            ordem_dos_dados=variavel in pack.VARIAVEIS_NUMERICAS,
        ),
        altura=altura,
        key=f"topico-{variavel}",
    )
    if not dados.empty and dados["pct"].isna().all():
        st.caption(
            f"Base de {int(dados['total'].iloc[0])} registros — pequena demais "
            f"para percentual. Só a contagem aparece."
        )


with resiliencia.painel("Tópicos de interesse"), st.container(border=True, key="cartao-composicao"):
    st.markdown(ui.titulo_painel("Tópicos de interesse", ajuda=AJUDA_TOPICOS), unsafe_allow_html=True)
    planas = pack.variaveis_planas()
    escolhidas = st.multiselect(
        "Variáveis",
        list(planas),
        default=list(pack.VARIAVEIS_DESTAQUE),
        format_func=lambda v: planas[v],
        label_visibility="collapsed",
        placeholder="Escolha as variáveis a exibir",
    )
    if not escolhidas:
        st.caption("Nenhuma variável escolhida. Use o campo acima para trazer as que interessam.")
    else:
        for inicio in range(0, len(escolhidas), TOPICOS_POR_LINHA):
            linha = escolhidas[inicio : inicio + TOPICOS_POR_LINHA]
            altura = max(
                grafico_componente.altura_composicao(len(_composicao(nav.ano, nav.nivel, nav.mun, nav.macro, nav.micro, v)))
                for v in linha
            )
            altura = max(altura, ALTURA_MINIMA_TOPICO)
            for coluna, variavel in zip(st.columns(TOPICOS_POR_LINHA, gap="medium"), linha, strict=False):
                with coluna:
                    _desenhar_topico(variavel, planas[variavel], altura)


st.caption(
    f"Fonte: Sinan/Ministério da Saúde; população IBGE. Recorte por município de "
    f"residência. Série exibida: {_anos()[0]}–{_anos()[-1]}. Dados preliminares, "
    f"sujeitos a alteração — o Sinan é atualizado retroativamente.  \n"
    f"O painel de monitoramento da tuberculose do Recife da equipe parceira, "
    f"ampliado para o estado. Como cada número é calculado, e onde difere do "
    f"Ministério da Saúde: docs/metodologia.md e docs/contrato-dados.md."
)
