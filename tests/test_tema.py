"""Botão sol/lua e claro como padrão."""

from __future__ import annotations

import re

from scripts import tema_padrao_claro as padrao
from src.theme import tema


def test_script_sobrevive_ao_dompurify() -> None:
    # "<" seguido de letra ou "/" no meio do script faz o st.html apagar tudo
    miolo = tema._JS[len("<script>"):-len("</script>")]
    assert not re.search(r"<(?=[A-Za-z/!])", miolo)


def test_chave_do_streamlit_bate_com_a_nossa() -> None:
    assert padrao.VERSAO == tema.VERSAO_CHAVE
    assert padrao.versao_no_bundle()


def test_claro_e_o_padrao_e_os_dois_icones_existem() -> None:
    assert 'JSON.stringify("Light")' in tema._JS
    assert 'class="sol"' in tema._JS and 'class="lua"' in tema._JS


def test_index_ganha_o_script_uma_vez(tmp_path, monkeypatch) -> None:
    index = tmp_path / "index.html"
    index.write_text("<html><head><title>x</title></head></html>", encoding="utf-8")
    monkeypatch.setattr(padrao, "INDEX", index)
    padrao.main()
    padrao.main()
    html = index.read_text(encoding="utf-8")
    assert html.count(padrao.MARCA) == 1
    assert html.index(padrao.MARCA) < html.index("<title>")
