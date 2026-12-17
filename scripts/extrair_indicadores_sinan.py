"""Indicadores dos casos novos de cada município de PE, do SINAN nacional (`silver.tuberculose`).

Mesmo SQL do RecifeTB, agrupado por município de residência (`cod_mun6`):
estado, macro e região de saúde são a soma dos municípios.

É a base do Boletim Epidemiológico do MS, e por isso é a régua dos KPIs da
cidade. As definições são as do quadro de métodos do Boletim de TB 2024:

- casos novos: caso novo, não sabe e pós-óbito;
- testagem HIV: realizou o exame (positivo, negativo ou em andamento);
- coinfecção: HIV positivo sobre os casos novos;
- TRM: pulmonares que realizaram TRM-TB sobre os pulmonares;
- desfechos: sem falência, mudança de esquema e TB-DR no denominador
  (vão pro Site-TB); interrupção = abandono + abandono primário; não avaliados
  = transferência + sem encerramento.

Só contagens por ano (casos novos por mês, tópicos e pirâmide) saem do banco — a agregação é
no SQL. Exige VPN e o
`.env` com `CENARIOS_USER` e `CENARIOS_PASSWORD`.

Uso::

    python -m scripts.extrair_indicadores_sinan
"""

from __future__ import annotations

import argparse
import os
from pathlib import Path

import pandas as pd

RAIZ = Path(__file__).resolve().parents[1]
DESTINO = RAIZ / "data" / "parquet" / "dashboard" / "indicadores_sinan" / "municipios.parquet"
#: casos novos por mês, pro canal endêmico e a epicurva
DESTINO_MENSAL = DESTINO.with_name("municipios_mensal.parquet")
#: tópicos de interesse e pirâmide, na mesma base dos cards
DESTINO_TOPICOS = DESTINO.with_name("topicos.parquet")
DESTINO_PIRAMIDE = DESTINO.with_name("piramide.parquet")

#: variável do SINAN (o nome que o pack usa) -> coluna do silver
COLUNAS_TOPICOS = {
    "CS_RACA": "raca_cor", "CS_ESCOL_N": "escolaridade", "CS_GESTANT": "gestante",
    "POP_RUA": "populacao_situacao_rua", "POP_LIBER": "populacao_privada_liberdade",
    "POP_IMIG": "populacao_imigrante", "POP_SAUDE": "profissional_saude",
    "BENEF_GOV": "beneficiario_programa_governo",
    "AGRAVAIDS": "agravo_aids", "AGRAVALCOO": "agravo_alcoolismo",
    "AGRAVDIABE": "agravo_diabetes", "AGRAVDOENC": "agravo_doenca_mental",
    "AGRAVDROGA": "agravo_drogas_ilicitas", "AGRAVTABAC": "agravo_tabagismo",
    "AGRAVOUTRA": "agravo_outros",
    "FORMA": "forma_clinica", "HIV": "resultado_hiv",
    "BACILOSC_E": "baciloscopia_diagnostico_1a_amostra", "CULTURA_ES": "cultura_escarro",
    "RAIOX_TORA": "raio_x_torax", "HISTOPATOL": "histopatologia",
    "TRATAMENTO": "tipo_entrada", "TRATSUP_AT": "tratamento_diretamente_observado_atual",
    "SITUA_ENCE": "situacao_encerramento", "TRANSF": "tipo_transferencia",
}


#: Prazos do encerramento oportuno, em dias da data de início do tratamento
#: (ou do diagnóstico, quando aquela falta). Confirmados pela área técnica de
#: Recife em nov/2026, do Caderno de Indicadores do MS.
PRAZO_OPORTUNO = 270       # esquema básico, 6 meses de tratamento
PRAZO_OPORTUNO_LONGO = 450  # meningoencefálica e osteoarticular, 12 meses

_CASOS_NOVOS = """
WITH t AS (
    SELECT * FROM (
        SELECT *, row_number() OVER (PARTITION BY sk_sinan_tube ORDER BY dt_notificacao) AS _o
        FROM silver.tuberculose
        WHERE municipio_residencia_id::text LIKE '26%%'
    ) x
    WHERE _o = 1 AND tipo_entrada IN ('Caso novo', 'Nao sabe', 'Pos-obito')
)
"""

SQL = _CASOS_NOVOS + """
SELECT
    ano_notificacao::int AS ano,
    left(municipio_residencia_id::text, 6) AS cod_mun6,
    count(*) AS casos_novos,
    count(*) FILTER (WHERE resultado_hiv IN ('Positivo', 'Negativo', 'Em andamento')) AS hiv_testados,
    count(*) FILTER (WHERE resultado_hiv = 'Positivo') AS hiv_positivos,
    count(*) FILTER (WHERE forma_clinica IN ('Pulmonar', 'Pulmonar + Extrapulmonar')) AS pulmonares,
    count(*) FILTER (
        WHERE forma_clinica IN ('Pulmonar', 'Pulmonar + Extrapulmonar')
          AND teste_molecular_rapido IN ('Detectavel sensivel a Rifampicina',
              'Detectavel resistente a Rifampicina', 'Nao detectavel', 'Inconclusivo')
    ) AS trm_realizados,
    count(*) FILTER (
        WHERE situacao_encerramento IS NULL
           OR situacao_encerramento NOT IN ('Falencia', 'Mudanca de esquema', 'TB-DR')
    ) AS desfecho_base,
    count(*) FILTER (WHERE situacao_encerramento = 'Cura') AS curas,
    count(*) FILTER (WHERE situacao_encerramento IN ('Abandono', 'Abandono primario')) AS interrupcoes,
    count(*) FILTER (WHERE situacao_encerramento = 'Obito por TB') AS obitos_tb_sinan,
    count(*) FILTER (WHERE situacao_encerramento = 'Obito por outras causas') AS obitos_outras,
    count(*) FILTER (WHERE situacao_encerramento = 'Transferencia') AS transferencias,
    count(*) FILTER (
        WHERE situacao_encerramento IS NULL
           OR situacao_encerramento IN ('Transferencia', 'Nao informado')
    ) AS nao_avaliados,
    -- pedido da área técnica de Recife (nov/2026)
    count(*) FILTER (WHERE resultado_hiv = 'Positivo'
                       AND uso_antirretroviral_tratamento = 'Sim') AS tarv,
    coalesce(sum(numero_contatos_identificados) FILTER (
        WHERE forma_clinica IN ('Pulmonar', 'Pulmonar + Extrapulmonar')), 0)
        AS contatos_identificados,
    coalesce(sum(numero_contatos_examinados) FILTER (
        WHERE forma_clinica IN ('Pulmonar', 'Pulmonar + Extrapulmonar')), 0)
        AS contatos_examinados
FROM t
GROUP BY 1, 2
ORDER BY 1, 2
"""

#: Encerramento oportuno, na regra do Caderno de Indicadores que a área
#: técnica de Recife mandou em nov/2026:
#:
#: - prazo conta da **data de início do tratamento**, e da data de diagnóstico
#:   quando aquela não foi preenchida;
#: - 270 dias no esquema básico, 450 na meningoencefálica e na osteoarticular;
#: - **todos os tipos de entrada**, não só os casos novos — por isso não usa
#:   o CTE `_CASOS_NOVOS`.
SQL_OPORTUNO = """
WITH t AS (
    SELECT * FROM (
        SELECT *, row_number() OVER (PARTITION BY sk_sinan_tube ORDER BY dt_notificacao) AS _o
        FROM silver.tuberculose
        WHERE municipio_residencia_id::text LIKE '26%%'
    ) x
    WHERE _o = 1
), b AS (
    SELECT
        ano_notificacao::int AS ano,
        left(municipio_residencia_id::text, 6) AS cod_mun6,
        coalesce(dt_inicio_tratamento, dt_diagnostico) AS inicio,
        dt_encerramento,
        CASE WHEN extrapulmonar_localizacao_1 IN ('Meningoencefalico', 'Ossea')
               OR extrapulmonar_localizacao_2 IN ('Meningoencefalico', 'Ossea')
             THEN %(prazo_longo)s ELSE %(prazo)s END AS prazo
    FROM t
)
SELECT ano, cod_mun6,
       count(*) AS notificados,
       count(*) FILTER (
           WHERE dt_encerramento IS NOT NULL AND inicio IS NOT NULL
             AND dt_encerramento - inicio <= prazo
       ) AS encerrados_oportuno
FROM b
GROUP BY 1, 2
ORDER BY 1, 2
"""

SQL_MENSAL = _CASOS_NOVOS + """
SELECT ano_notificacao::int AS ano, left(municipio_residencia_id::text, 6) AS cod_mun6,
       extract(month FROM dt_notificacao)::int AS mes,
       count(*) AS casos_novos
FROM t
GROUP BY 1, 2, 3
ORDER BY 1, 2, 3
"""


SQL_TOPICOS = _CASOS_NOVOS + """
SELECT ano_notificacao::int AS ano, left(municipio_residencia_id::text, 6) AS cod_mun6,
       v.variavel, coalesce(v.valor, 'Nao informado') AS valor, count(*) AS n
FROM t, LATERAL (VALUES """ + ", ".join(
    f"('{k}', {c}::text)" for k, c in COLUNAS_TOPICOS.items()
) + """) AS v(variavel, valor)
GROUP BY 1, 2, 3, 4
"""

SQL_PIRAMIDE = _CASOS_NOVOS + """
, i AS (
    SELECT ano_notificacao::int AS ano, left(municipio_residencia_id::text, 6) AS cod_mun6,
           CASE sexo WHEN 'Masculino' THEN 'M' WHEN 'Feminino' THEN 'F' END AS sexo,
           -- dígitos do começo: no Brasil tem "3 ano(s)" além de "003 ano(s)"
           CASE WHEN idade_notificada LIKE '%%ano%%' THEN substring(idade_notificada from '^[0-9]+')::int ELSE 0 END AS idade
    FROM t
)
SELECT ano, cod_mun6, sexo,
       CASE WHEN idade < 20 THEN idade / 5 * 5 WHEN idade >= 80 THEN 80 ELSE idade / 10 * 10 END AS faixa_ord,
       count(*) AS n
FROM i WHERE sexo IS NOT NULL
GROUP BY 1, 2, 3, 4
"""


def _carregar_env() -> None:
    caminho = RAIZ / ".env"
    if not caminho.is_file():
        return
    for linha in caminho.read_text(encoding="utf-8").splitlines():
        linha = linha.strip()
        if linha and not linha.startswith("#") and "=" in linha:
            chave, valor = linha.split("=", 1)
            os.environ.setdefault(chave.strip(), valor.strip())


def extrair(sql: str = SQL) -> pd.DataFrame:
    import psycopg2

    _carregar_env()
    if not (os.environ.get("CENARIOS_USER") and os.environ.get("CENARIOS_PASSWORD")):
        raise RuntimeError("Credenciais ausentes: preencha CENARIOS_USER e CENARIOS_PASSWORD no .env.")
    conexao = psycopg2.connect(
        host=os.environ["CENARIOS_HOST"],
        port=int(os.environ.get("CENARIOS_PORT", "5432")),
        dbname=os.environ.get("CENARIOS_DB", "cenarios_ai"),
        user=os.environ["CENARIOS_USER"],
        password=os.environ["CENARIOS_PASSWORD"],
        connect_timeout=10,
        options="-c default_transaction_read_only=on",
    )
    try:
        conexao.set_session(readonly=True, autocommit=True)
        with conexao.cursor() as cur:
            cur.execute(sql, {"prazo": PRAZO_OPORTUNO,
                              "prazo_longo": PRAZO_OPORTUNO_LONGO})
            colunas = [c.name for c in cur.description]
            return pd.DataFrame(cur.fetchall(), columns=colunas)
    finally:
        conexao.close()


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--destino", type=Path, default=DESTINO)
    a = p.parse_args()
    a.destino.parent.mkdir(parents=True, exist_ok=True)
    df = extrair().merge(extrair(SQL_OPORTUNO), on=["ano", "cod_mun6"], how="outer").fillna(0)
    df.to_parquet(a.destino, index=False)
    print(f"{len(df)} linhas (ano × município) em {a.destino}")
    print(df.groupby("ano")[["casos_novos", "curas", "desfecho_base"]].sum().tail(4).to_string())
    mensal = extrair(SQL_MENSAL)
    destino_mensal = a.destino.with_name(DESTINO_MENSAL.name)
    mensal.to_parquet(destino_mensal, index=False)
    print(f"{len(mensal)} meses em {destino_mensal}")
    topicos = extrair(SQL_TOPICOS)
    topicos.to_parquet(a.destino.with_name(DESTINO_TOPICOS.name), index=False)
    print(f"{len(topicos)} linhas de tópicos")
    piramide = extrair(SQL_PIRAMIDE)
    piramide.to_parquet(a.destino.with_name(DESTINO_PIRAMIDE.name), index=False)
    print(f"{len(piramide)} linhas de pirâmide")


if __name__ == "__main__":
    main()
