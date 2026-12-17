"""Roda o `app.py` inteiro, de verdade.

**O buraco que este arquivo fecha.** O resto da suíte nunca executou o
`app.py`: importá-lo dispara o script, então `test_app.py` faz checagem
estática com `ast`. São 950 linhas de
orquestração que nenhum teste percorria, e é exatamente onde os erros deste
projeto têm acontecido: uma constante usada antes de existir, uma variável
definida depois do primeiro uso, um `zip` que trunca.

O `AppTest` do Streamlit resolve isso sem contradizer a armadilha: ele executa
o script num contexto controlado, em vez de importá-lo. A aplicação inteira
sobe em cerca de 1,5 s.

**O que se verifica em cada estado:** nenhuma exceção, e nenhum painel caído.
A segunda parte importa mais que parece — `resiliencia.painel` contém a falha
de um painel no próprio painel, o que é ótimo em produção e péssimo num teste
ingênuo: sem olhar o aviso, a página "sobe" com metade dos gráficos quebrados
e o teste passa.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

pytest.importorskip("duckdb")

from streamlit.testing.v1 import AppTest  # noqa: E402

from cenarios_core import resiliencia  # noqa: E402
from src.estado import Navegacao  # noqa: E402

#: Generoso porque a primeira execução paga a leitura de geometria; as demais
#: pegam cache. Um teste que falha por lentidão de máquina vira ruído.
LIMITE = 180

#: Caminho absoluto: o `AppTest` resolve relativo ao diretório do teste, não à
#: raiz do repositório.
APLICACAO = str(Path(__file__).resolve().parents[1] / "app.py")


def _rodar(**estado) -> AppTest:
    """Sobe a aplicação, opcionalmente com a navegação já posicionada.

    Entrar numa UF é clique no mapa, que o `AppTest` não alcança — o deck.gl é
    componente externo. Então o recorte é posto direto no estado, que é o
    mesmo objeto que o clique manipularia.
    """
    at = AppTest.from_file(APLICACAO, default_timeout=LIMITE)
    if estado:
        nav = Navegacao(doenca="TUBERCULOSE", ano=estado.pop("ano", 2024))
        for chave, valor in estado.items():
            setattr(nav, chave, valor)
        at.session_state["nav"] = nav
    return at.run()


def _conferir(at: AppTest, contexto: str) -> None:
    assert not at.exception, (
        f"{contexto}: {[e.value for e in at.exception]}"
    )
    caidos = [w.value for w in at.warning if resiliencia.AVISO in w.value]
    assert not caidos, f"{contexto}: painel caído — {caidos}"


def test_a_aplicacao_sobe_em_pernambuco() -> None:
    """O caso mais simples, e o que pega erro de importação e de ordem."""
    at = _rodar()
    _conferir(at, "PE")
    assert at.markdown, "a página subiu vazia"
    assert any("Painel de Monitoramento da Tuberculose de PE" in m.value for m in at.markdown)


@pytest.mark.parametrize("metrica", ["incid", "casos", "mortalidade", "cura_pct"])
def test_toda_metrica_do_mapa_monta(metrica: str) -> None:
    _conferir(_rodar(metrica=metrica), metrica)


@pytest.mark.parametrize("recorte", ["MUN", "MACRO", "MICRO"])
def test_todo_recorte_de_saude_monta(recorte: str) -> None:
    _conferir(_rodar(recorte=recorte), recorte)


def test_entrar_numa_macrorregiao_recorta_as_regioes() -> None:
    at = _rodar(recorte="MICRO", macro="Vale S.Francisco/Araripe")
    _conferir(at, "macro")


def test_a_aplicacao_sobe_com_municipio_selecionado() -> None:
    """Nível de município, que tem painéis com dado escasso."""
    _conferir(_rodar(nivel="MUN", mun="261160", nome_mun="Recife"), "Recife")


def test_a_aplicacao_sobe_com_municipio_pequeno() -> None:
    """Município sem caso no ano: nada pode cair por série vazia."""
    _conferir(_rodar(nivel="MUN", mun="260030", nome_mun="Agrestina"), "Agrestina")


def test_a_aplicacao_sobe_com_municipio_destacado() -> None:
    _conferir(_rodar(destacado="261160", nome_destacado="Recife"), "PE com destaque")


@pytest.mark.parametrize("ano", [2010, 2019, 2025])
def test_a_aplicacao_sobe_em_anos_extremos(ano: int) -> None:
    """2010 não tem ano anterior nem anos de referência para o canal; 2025 é
    o último e não tem SIM."""
    _conferir(_rodar(ano=ano), str(ano))


def test_ano_fechado_nao_recebe_aviso_de_incompleto() -> None:
    """Ano parcial se detecta pelos meses com dado. 2025 está fechado no SINAN
    nacional (dez/2026) e não pode ser marcado como incompleto."""
    at = _rodar(ano=2025)
    _conferir(at, "2025")
    assert not any("incompleto" in w.value for w in at.warning)


def test_as_duas_vistas_da_evolucao_montam() -> None:
    at = _rodar()
    radio = next(r for r in at.radio if "Todos os anos" in r.options)
    radio.set_value("Todos os anos").run()
    _conferir(at, "todos os anos")


def test_a_piramide_por_100_mil_monta() -> None:
    at = _rodar()
    at.session_state["abas_graficos"] = "Pirâmide etária"
    at.run()
    toggle = next(t for t in at.toggle if "100 mil" in t.label)
    toggle.set_value(True).run()
    _conferir(at, "pirâmide por 100 mil")


def test_toda_variavel_da_composicao_monta() -> None:
    from src.doencas import tuberculose as pack

    at = _rodar()
    multi = next(m for m in at.multiselect if m.label == "Variáveis")
    multi.set_value(list(pack.variaveis_planas())).run()
    _conferir(at, "todas as variáveis")


def test_os_oito_cards_aparecem_com_numero() -> None:
    at = _rodar(ano=2024)
    _conferir(at, "cards")
    html = " ".join(m.value for m in at.markdown)
    # PE 2024 na régua do Boletim (silver.tuberculose, dez/2026): incidência
    # 55,40 com 5.285 casos novos, mortalidade 4,97, cura 56,48, interrupção
    # 10,98, HIV 80,72, TARV 50,95, contatos 80,20, oportuno 83,38.
    for texto in ("55,40", "5.285", "4,97", "56,48", "10,98", "80,72", "50,95", "80,20", "83,38"):
        assert texto in html, f"card com {texto} não apareceu"


def test_um_clique_na_metrica_realca_o_card_na_mesma_passada() -> None:
    """Os cards ficam acima do seletor de métrica. Lendo o valor onde o widget
    é criado, os cards realçavam a métrica antiga e só o rerun seguinte — um
    segundo clique em qualquer coisa — os punha em dia (21/set/2026). A
    métrica muda num callback, antes do script, e o card acompanha no
    primeiro clique."""
    import re

    at = AppTest.from_file(APLICACAO, default_timeout=LIMITE).run()
    from src import doencas

    pack = doencas.carregar()
    seletor = next(w for w in at.segmented_control if w.label == "Métrica")
    # `options` do AppTest são os rótulos formatados; o valor é a chave.
    # a métrica tem que ter card (casos não tem) e estar no seletor do ano aberto
    alvo = next(m for m in pack.METRICAS_MAPA
                if m != seletor.value and m in pack.LAYOUT_KPI and m not in pack.DEPENDE_DE_DESFECHO)
    seletor.set_value(alvo).run()
    assert not at.exception, [e.value for e in at.exception]
    assert at.session_state.nav.metrica == alvo
    html = " ".join(m.value for m in at.markdown)
    cards = re.findall(r'class="kpi-card is-selected[^"]*"(.{0,1500})', html)
    assert len(cards) == 1
    assert pack.rotulo_curto(alvo) in cards[0]


@pytest.mark.parametrize("janela", [5, 15])
def test_toda_janela_de_tempo_monta(janela: int) -> None:
    """A janela recorta a epicurva e a série anual, que têm formatos
    diferentes. Um recorte que esvazie qualquer uma delas aparece aqui."""
    at = _rodar()
    botoes = next(c for c in at.segmented_control if c.label == "Janela")
    botoes.set_value(janela).run()
    _conferir(at, f"janela {janela}")


def test_a_janela_abre_em_dez_anos() -> None:
    """Dez anos é o recorte que o Boletim publica, e o que segura o custo da
    epicurva — ver docs/performance.md. Se o padrão mudar sem discussão, é
    aqui que a mudança encosta."""
    at = _rodar()
    botoes = next(c for c in at.segmented_control if c.label == "Janela")
    assert botoes.value == 10


def test_ano_aberto_deixa_desfecho_em_curso_e_sankey_no_ano_fechado() -> None:
    at = _rodar(ano=2025)
    _conferir(at, "ano aberto")
    html = " ".join(m.value for m in at.markdown)
    assert "Tratamentos de 2025 ainda em curso" in html
    at.session_state["abas_graficos"] = "Desfechos"
    at.run()
    html = " ".join(m.value for m in at.markdown)
    assert "Caminho dos casos novos de 2024" in html
    seletor = next(w for w in at.segmented_control if w.label == "Métrica")
    assert "cura_pct" not in seletor.options and "Cura" not in seletor.options


def test_municipio_abre_a_aba_dele_com_posicao_entre_os_municipios() -> None:
    at = _rodar(ano=2024)
    at.session_state.nav.entrar_municipio("261160", nome="Recife")
    at.run()
    _conferir(at, "município")
    html = " ".join(m.value for m in at.markdown)
    assert "maior incidência entre 18" in html
    assert "Os indicadores contra Pernambuco" in html
    assert "Recife, 2024." in html
    assert dict(at.query_params).get("mun") == ["261160"] or at.query_params.get("mun") in ("261160", ["261160"])


GRAFICOS_DA_ABA = {
    "Evolução temporal": {"canal", "epicurva"},
    "Desfechos": {"sankey", "linha-desfechos"},
    "Ranking de municípios": {"ranking"},
    "Pirâmide etária": {"piramide"},
}


@pytest.mark.parametrize("aba", list(GRAFICOS_DA_ABA))
def test_so_a_aba_aberta_desenha(aba: str) -> None:
    """Aba fechada não desenha: o gráfico nasce visível e anima a entrada."""
    at = _rodar()
    at.session_state["abas_graficos"] = aba
    at.run()
    _conferir(at, aba)
    nomes = {re.search(r"[0-9a-f]{32}-(.+)$", c.proto.id).group(1)
             for c in at.get("component_instance")}
    nomes = {n for n in nomes if not n.startswith(("mapa", "topico"))}
    assert nomes == GRAFICOS_DA_ABA[aba]


def test_botao_de_tema_vai_na_pagina() -> None:
    at = _rodar()
    html = [h for h in at.get("html") if "tema-alternar" in h.proto.body]
    assert len(html) == 1 and html[0].proto.unsafe_allow_javascript


def test_mapa_de_municipios_leva_a_receita_do_voo_no_clique() -> None:
    # sem ela a câmera esperava o rerun (~1 s) pra voar; macro e micro ficam sem
    at = _rodar()
    m = next(c for c in at.get("component_instance") if c.proto.id.endswith("mapa"))
    assert '\\"clique\\":{' in m.proto.json_args
