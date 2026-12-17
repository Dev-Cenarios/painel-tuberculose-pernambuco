"""KPIs na definição do Boletim do MS, por município de PE.

As contagens vêm de `indicadores_sinan/municipios.parquet`, do SINAN nacional
(`python -m scripts.extrair_indicadores_sinan`, com VPN) — o mesmo SQL do
RecifeTB, agrupado por município de residência. Estado, macrorregião e região
de saúde são a **soma** dos municípios, e a taxa é refeita da soma.

População do `incidence` (MUN) e óbitos do SIM (`cache_ts_sim_obitos`), que
fecha um ano depois: no ano sem SIM a mortalidade fica vazia.
"""

from __future__ import annotations

from functools import lru_cache
from types import SimpleNamespace

import pandas as pd

from . import config
from .conexao import ParticaoAusente, caminho, conectar

POR_100K = 100_000

#: denominador menor que isto vira "sem dado": 3 de 3 não é 100% de cura
MINIMO_PARA_PROPORCAO = 5

#: (numerador, denominador) de cada proporção
PROPORCOES = {
    "cura_pct": ("curas", "desfecho_base"),
    "interrupcao_trat_pct": ("interrupcoes", "desfecho_base"),
    "nao_avaliados_pct": ("nao_avaliados", "desfecho_base"),
    "testagem_hiv_pct": ("hiv_testados", "casos"),
    "coinfeccao_pct": ("hiv_positivos", "casos"),
    "trm_pct": ("trm_realizados", "pulmonares"),
    "tarv_pct": ("tarv", "hiv_positivos"),
    "contatos_exam_pct": ("contatos_examinados", "contatos_identificados"),
    "encerramento_oportuno_pct": ("encerrados_oportuno", "notificados"),
}

CONTAGENS = (
    "casos", "hiv_testados", "hiv_positivos", "pulmonares", "trm_realizados",
    "desfecho_base", "curas", "interrupcoes", "nao_avaliados",
    "obitos_tb", "obitos_outras", "transferencias",
    "tarv", "contatos_identificados", "contatos_examinados",
    "notificados", "encerrados_oportuno",
)

#: métricas que este módulo sabe dar por município e por região
METRICAS = frozenset({"casos", "incid", "mortalidade", "obitos", *PROPORCOES})

DESFECHOS = {
    "Cura": "#16A34A",
    "Interrupção": "#C2410C",
    "Óbito por TB": "#7F1D1D",
    "Óbito por outras causas": "#9CA3AF",
    "Transferência": "#0E7490",
    "Sem encerramento": "#D5DADF",
}


def _fonte() -> str:
    fonte = config.dashboard_dir() / "indicadores_sinan" / "municipios.parquet"
    if not fonte.is_file():
        raise FileNotFoundError(
            f"{fonte} não existe. Gere com: python -m scripts.extrair_indicadores_sinan"
        )
    return fonte.as_posix()


@lru_cache(maxsize=64)
def _tabela(ano: int) -> pd.DataFrame:
    """Uma linha por município de PE: contagens, ``pop`` e ``obitos``."""
    con = conectar()
    pop = con.execute(
        f"SELECT cod_mun6, pop_total AS pop FROM read_parquet('{caminho('incidence', doenca='TUBERCULOSE', nivel='MUN', ano=ano)}', "
        "hive_partitioning=true) WHERE uf = 'PE'"
    ).fetchdf().set_index("cod_mun6")
    cont = con.execute(
        "SELECT * FROM read_parquet(?) WHERE ano = ?", [_fonte(), ano]
    ).fetchdf().rename(columns={"casos_novos": "casos", "obitos_tb_sinan": "obitos_tb"})
    cont = cont.set_index("cod_mun6")[list(CONTAGENS)].astype(float)
    # município sem caso no ano entra com zero, não some
    tabela = pop.join(cont, how="left")
    tabela[list(CONTAGENS)] = tabela[list(CONTAGENS)].fillna(0.0)
    try:
        sim = caminho("cache_ts_sim_obitos", nivel="MUN", doenca=config.cod_sim("TUBERCULOSE"), ano=ano)
    except ParticaoAusente:
        tabela["obitos"] = float("nan")
    else:
        obitos = con.execute(
            f"SELECT geo_id AS cod_mun6, sum(casos_obitos) AS obitos "
            f"FROM read_parquet('{sim}', hive_partitioning=true) WHERE uf = 'PE' GROUP BY 1"
        ).fetchdf().set_index("cod_mun6")["obitos"]
        tabela["obitos"] = obitos.reindex(tabela.index).fillna(0.0).astype(float)
    return tabela


def tabela(ano: int) -> pd.DataFrame:
    # cópia: o cache não pode sentir quem mexe
    return _tabela(int(ano)).copy()


def _metricas(somas: pd.DataFrame) -> pd.DataFrame:
    """Taxas e proporções refeitas das somas, linha a linha."""
    m = somas.copy()
    pop = m["pop"].where(m["pop"] > 0)
    m["incid"] = m["casos"] / pop * POR_100K
    m["mortalidade"] = m["obitos"] / pop * POR_100K
    for pct, (num, den) in PROPORCOES.items():
        base = m[den].where(m[den] >= MINIMO_PARA_PROPORCAO)
        m[pct] = m[num] / base * 100
    return m


#: eixos da teia do município, como no RecifeTB (mortalidade fora: SIM é ruidoso em município pequeno)
EIXOS_TEIA = (
    "incid", "cura_pct", "interrupcao_trat_pct", "nao_avaliados_pct",
    "testagem_hiv_pct", "coinfeccao_pct", "trm_pct",
)


def metricas(ano: int) -> pd.DataFrame:
    """Todos os indicadores de cada município (índice ``cod_mun6``)."""
    return _metricas(tabela(ano))


def posicao(serie: pd.Series, chave: str) -> int | None:
    """Posição do maior para o menor (1 = maior)."""
    limpa = serie.dropna()
    if chave not in limpa.index:
        return None
    return int((limpa > limpa[chave]).sum()) + 1


def valores(ano: int, metrica: str, nivel: str = "MUN", macro: str | None = None) -> pd.Series:
    """A métrica por município (``cod_mun6``) ou por região (nome), para mapa e ranking."""
    from . import recortes

    t = tabela(ano)
    if nivel == "MUN":
        return _metricas(t)[metrica]
    coluna = "macro" if nivel == "MACRO" else "micro"
    regioes = recortes.lookup().set_index("cod_mun6")[coluna]
    somas = t.join(regioes, how="inner").groupby(coluna).sum(min_count=1, numeric_only=True)
    serie = _metricas(somas)[metrica]
    if macro and nivel == "MICRO":
        dentro = {recortes._chave(m) for m in recortes.micros(macro)}
        serie = serie[[recortes._chave(i) in dentro for i in serie.index]]
    return serie


def do_recorte(ano: int, municipios: tuple[str, ...] | None = None) -> SimpleNamespace | None:
    """KPIs do estado (``None``) ou da soma de uma lista de municípios."""
    t = tabela(ano)
    if municipios is not None:
        t = t[t.index.isin(municipios)]
    if t.empty:
        return None
    somas = t.sum(min_count=1, numeric_only=True).to_frame().T
    linha = _metricas(somas).iloc[0]
    return SimpleNamespace(**{k: (None if pd.isna(v) else float(v)) for k, v in linha.items()})


@lru_cache(maxsize=512)
def _serie(municipios: tuple[str, ...] | None) -> pd.DataFrame:
    linhas = []
    for ano in anos():
        if ano > config.ANO_MAX:
            continue
        try:
            k = do_recorte(ano, municipios)
        except ParticaoAusente:  # ano sem população
            continue
        if k is not None:
            linhas.append({"ano": ano, **vars(k)})
    return pd.DataFrame(linhas)


def serie(municipios: tuple[str, ...] | None = None) -> pd.DataFrame:
    """Todos os indicadores por ano, do estado ou da soma dos municípios."""
    return _serie(tuple(municipios) if municipios is not None else None).copy()


MESES = ("janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho",
         "agosto", "setembro", "outubro", "novembro", "dezembro")


@lru_cache(maxsize=1)
def _mensal_bruto() -> pd.DataFrame:
    fonte = config.dashboard_dir() / "indicadores_sinan" / "municipios_mensal.parquet"
    return pd.read_parquet(fonte).rename(columns={"casos_novos": "casos"})


def meses_com_dado(ano: int) -> int:
    """Meses de ``ano`` com algum caso novo no estado."""
    m = _mensal_bruto()
    return int(m.loc[(m["ano"] == ano) & (m["casos"] > 0), "mes"].nunique())


def mensal(ano: int, municipios: tuple[str, ...] | None = None) -> pd.DataFrame:
    """Casos novos por mês de diagnóstico: ``mes``, ``mes_nome``, ``casos``, ``incid``.

    Mesma fonte dos cards; a taxa usa a população do ano inteiro, como o card.
    """
    m = _mensal_bruto()
    m = m[m["ano"] == ano]
    if municipios is not None:
        m = m[m["cod_mun6"].isin(municipios)]
    if m.empty:
        return pd.DataFrame(columns=["mes", "mes_nome", "casos", "incid"])
    casos = m.groupby("mes")["casos"].sum().reindex(range(1, 13), fill_value=0)
    try:
        t = _tabela(int(ano))
    except ParticaoAusente:
        pop = float("nan")
    else:
        pop = float(t["pop"].sum() if municipios is None else t.loc[t.index.isin(municipios), "pop"].sum())
    return pd.DataFrame({
        "mes": casos.index, "mes_nome": [MESES[i - 1] for i in casos.index],
        "casos": casos.to_numpy(dtype=float),
        "incid": casos.to_numpy(dtype=float) / pop * POR_100K if pop else float("nan"),
    })


#: o silver vem sem acento; a tela não
ACENTOS = {
    "1a a 4a serie incompleta do EF": "1ª a 4ª série incompleta do EF",
    "1o Trimestre": "1º trimestre", "2o Trimestre": "2º trimestre", "3o Trimestre": "3º trimestre",
    "4a serie completa do EF": "4ª série completa do EF",
    "5a a 8a serie incompleta do EF": "5ª a 8ª série incompleta do EF",
    "Abandono primario": "Abandono primário",
    "Educacao superior completa": "Educação superior completa",
    "Educacao superior incompleta": "Educação superior incompleta",
    "Ensino medio completo": "Ensino médio completo", "Ensino medio incompleto": "Ensino médio incompleto",
    "Falencia": "Falência", "Indigena": "Indígena", "Mesmo municipio": "Mesmo município",
    "Mudanca de esquema": "Mudança de esquema",
    "Municipio diferente (mesma UF)": "Município diferente (mesma UF)",
    "Nao": "Não", "Nao informado": "Não informado", "Nao realizada": "Não realizada",
    "Nao realizado": "Não realizado", "Nao sabe": "Não sabe", "Nao se aplica": "Não se aplica",
    "Nao sugestivo de TB": "Não sugestivo de TB", "Obito por TB": "Óbito por TB",
    "Obito por outras causas": "Óbito por outras causas", "Pais diferente": "País diferente",
    "Pos-obito": "Pós-óbito", "Transferencia": "Transferência",
}


@lru_cache(maxsize=1)
def _topicos_bruto() -> pd.DataFrame:
    t = pd.read_parquet(config.dashboard_dir() / "indicadores_sinan" / "topicos.parquet")
    t["valor"] = t["valor"].map(lambda v: ACENTOS.get(v, v))
    return t


def topicos(ano: int, variavel: str, municipios: tuple[str, ...] | None = None) -> pd.DataFrame:
    """Casos novos por categoria de uma variável: ``categoria``, ``n``, ``pct``, ``total``.

    Percentual só com ``total`` de 5 ou mais, como no resto do painel.
    """
    t = _topicos_bruto()
    t = t[(t["ano"] == ano) & (t["variavel"] == variavel)]
    if municipios is not None:
        t = t[t["cod_mun6"].isin(municipios)]
    dados = t.groupby("valor", as_index=False)["n"].sum().rename(columns={"valor": "categoria"})
    dados = dados[dados["n"] > 0]
    if dados.empty:
        return pd.DataFrame(columns=["categoria", "n", "pct", "total"])
    total = float(dados["n"].sum())
    dados["n"] = dados["n"].astype(float)
    dados["pct"] = dados["n"] / total * 100 if total >= MINIMO_PARA_PROPORCAO else pd.NA
    dados["total"] = total
    return dados.sort_values("n", ascending=False)[["categoria", "n", "pct", "total"]].reset_index(drop=True)


@lru_cache(maxsize=1)
def _piramide_bruta() -> pd.DataFrame:
    return pd.read_parquet(config.dashboard_dir() / "indicadores_sinan" / "piramide.parquet")


def piramide(ano: int, municipios: tuple[str, ...] | None, pop: pd.DataFrame) -> pd.DataFrame:
    """Casos novos por sexo e faixa, no formato de `leitura.piramide_completa`.

    ``pop`` traz ``sexo``, ``faixa_ord``, ``faixa_etaria`` e ``pop`` (a da
    pirâmide antiga, que tem a população por faixa); só ``valor`` muda.
    """
    b = _piramide_bruta()
    b = b[b["ano"] == ano]
    if municipios is not None:
        b = b[b["cod_mun6"].isin(municipios)]
    casos = b.groupby(["sexo", "faixa_ord"], as_index=False)["n"].sum().rename(columns={"n": "valor"})
    base = pop[["sexo", "faixa_ord", "faixa_etaria", "pop"]]
    out = base.merge(casos, on=["sexo", "faixa_ord"], how="left")
    out["valor"] = out["valor"].fillna(0).astype(float)
    return out[["sexo", "faixa_ord", "faixa_etaria", "valor", "pop"]]


def anos() -> list[int]:
    return [int(a) for a in conectar().execute(
        "SELECT DISTINCT ano FROM read_parquet(?) ORDER BY 1", [_fonte()]
    ).fetchdf()["ano"]]


def desfechos(k) -> pd.Series:
    """Os casos novos da coorte por desfecho (``DESFECHOS``), das contagens de ``k``."""
    partes = {
        "Cura": k.curas,
        "Interrupção": k.interrupcoes,
        "Óbito por TB": k.obitos_tb,
        "Óbito por outras causas": k.obitos_outras,
        "Transferência": k.transferencias,
    }
    # o que sobra da base é quem não foi encerrado
    partes["Sem encerramento"] = max((k.desfecho_base or 0) - sum(v or 0 for v in partes.values()), 0)
    return pd.Series(partes, dtype=float)
