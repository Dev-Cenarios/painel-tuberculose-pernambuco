"""O patch de cache do Dockerfile acha a âncora no Streamlit do lock."""

from scripts import cache_componentes as cc


def test_ancora_existe_duas_vezes() -> None:
    # se o Streamlit mudar a rota, o build quebra; aqui avisa antes
    texto = cc.ROTAS.read_text(encoding="utf-8")
    assert texto.count(cc.ANCORA) + texto.count(cc.NOVO) == 2
