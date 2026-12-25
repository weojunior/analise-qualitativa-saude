# Requisitos: RF-02
"""Testes das listas de calibração: leitura, validação e diferença."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from aqs_interface import listas
from aqs_interface.erros import DadosInvalidos
from labiialex_pipeline.preprocess import PreprocessConfig

CONFIG_MED = Path(__file__).resolve().parents[1] / "config_med"


def test_ler_lista_reads_the_project_lists() -> None:
    """As listas do repositório abrem sem problema e com todos os itens."""
    palavras = listas.ler_lista(CONFIG_MED / "stopwords.txt", "stopwords")
    pares = listas.ler_lista(CONFIG_MED / "synonyms.csv", "sinonimos")
    assert palavras.problemas == [] and pares.problemas == []
    assert {i["palavra"] for i in palavras.itens} == set(
        PreprocessConfig.load_stopwords(CONFIG_MED / "stopwords.txt"))
    assert {i["variante"]: i["canonico"] for i in pares.itens} == (
        PreprocessConfig.load_synonyms(CONFIG_MED / "synonyms.csv"))
    assert pares.itens[0]["linha"] == 2


def test_ler_lista_missing_file_is_empty(tmp_path: Path) -> None:
    """Rodada sem a lista mostra a lista vazia."""
    assert listas.ler_lista(tmp_path / "x.csv", "sinonimos").itens == []


def test_ler_lista_rtf_becomes_problem(tmp_path: Path) -> None:
    """Lista salva pelo TextEdit em RTF vira problema com a explicação."""
    caminho = tmp_path / "stopwords.txt"
    caminho.write_bytes(rb"{\rtf1 casa}")
    lida = listas.ler_lista(caminho, "stopwords")
    assert lida.itens == [] and "RTF" in lida.problemas[0]["mensagem"]


def test_ler_lista_reports_invalid_line(tmp_path: Path) -> None:
    """Linha inválida aparece com o número dela no arquivo."""
    caminho = tmp_path / "synonyms.csv"
    caminho.write_text("variante,canonico\nquimio,quimioterapia\nsolta\n",
                       encoding="utf-8")
    lida = listas.ler_lista(caminho, "sinonimos")
    assert len(lida.itens) == 1
    assert lida.problemas[0]["linha"] == 3


def test_gravar_lista_keeps_comments_and_backs_up(tmp_path: Path) -> None:
    """A gravação guarda a versão anterior e mantém os comentários."""
    # Arrange
    caminho = tmp_path / "stopwords.txt"
    caminho.write_text("# do estudo 8\ncasa\n", encoding="utf-8")

    # Act
    listas.gravar_lista(caminho, "stopwords", [{"palavra": " Mãe "},
                                               {"palavra": "casa"},
                                               {"palavra": "CASA"}])

    # Assert
    assert caminho.read_text(encoding="utf-8") == "# do estudo 8\nmãe\ncasa\n"
    copia = next((tmp_path / "copias").iterdir())
    assert copia.read_text(encoding="utf-8") == "# do estudo 8\ncasa\n"


@pytest.mark.parametrize(("lista", "arquivo", "itens", "lida"), [
    ("sinonimos", "synonyms.csv",
     [{"variante": "a, b", "canonico": "c, d"}, {"variante": "x", "canonico": "y"}],
     {"a, b": "c, d", "x": "y"}),
    ("expressoes", "expressions.txt",
     [{"expressao": "Plano de saúde"}, {"expressao": "dor forte", "forma": "dor"}],
     {("plano", "de", "saúde"): "plano_de_saúde", ("dor", "forte"): "dor"}),
])
def test_gravar_lista_is_read_back_by_the_pipeline(
    tmp_path: Path, lista: str, arquivo: str, itens: list[dict[str, str]],
    lida: dict[Any, str],
) -> None:
    """O arquivo gravado dá ao pipeline o que está na tela."""
    caminho = tmp_path / arquivo
    listas.gravar_lista(caminho, lista, itens)
    leitor = {"sinonimos": PreprocessConfig.load_synonyms,
              "expressoes": PreprocessConfig.load_expressions}[lista]
    assert leitor(caminho) == lida
    assert listas.ler_lista(caminho, lista).problemas == []


@pytest.mark.parametrize(("lista", "itens", "trecho", "linha"), [
    ("stopwords", [{"palavra": "casa"}, {"palavra": ""}], "vazia", 2),
    ("stopwords", [{"palavra": "dor forte"}], "expressões", 1),
    ("stopwords", [{"palavra": "#casa"}], "#", 1),
    ("stopwords", [{"palavra": "a\nb"}], "quebra", 1),
    ("sinonimos", [{"variante": "a", "canonico": ""}], "Preencha", 1),
    ("sinonimos", [{"variante": "a", "canonico": "a"}], "si mesma", 1),
    ("sinonimos", [{"variante": "a", "canonico": "b;c"}], "ponto e vírgula", 1),
    ("expressoes", [{"expressao": "dor forte", "forma": "d;f"}],
     "ponto e vírgula", 1),
    ("sinonimos", [{"variante": "a", "canonico": "b"},
                   {"variante": "a", "canonico": "c"}], "duas", 2),
    ("sinonimos", [{"variante": "a", "canonico": "b"},
                   {"variante": "b", "canonico": "a"}], "ciclo", 1),
    ("expressoes", [{"expressao": "sozinha"}], "duas palavras", 1),
])
def test_gravar_lista_refuses_invalid_item(
    tmp_path: Path, lista: str, itens: list[dict[str, str]], trecho: str, linha: int,
) -> None:
    """Item inválido para a gravação e diz a posição dele."""
    caminho = tmp_path / "lista"
    with pytest.raises(DadosInvalidos) as erro:
        listas.gravar_lista(caminho, lista, itens)
    problema = erro.value.problemas[0]
    assert trecho in problema["mensagem"] and problema["linha"] == linha
    assert not caminho.exists()


@pytest.mark.parametrize("itens", ["texto", [1], [{"variante": 3, "canonico": "x"}]])
def test_gravar_lista_refuses_wrong_shape(tmp_path: Path, itens: Any) -> None:
    """Corpo fora do formato é recusado sem gravar."""
    with pytest.raises(DadosInvalidos):
        listas.gravar_lista(tmp_path / "x", "sinonimos", itens)


def test_gravar_lista_tolerates_old_problem_of_the_file(tmp_path: Path) -> None:
    """Problema que já estava no arquivo não impede tirar outra palavra."""
    caminho = tmp_path / "synonyms.csv"
    caminho.write_text("variante,canonico\na,b\nb,a\n", encoding="utf-8")
    itens = [{"variante": "a", "canonico": "b"}, {"variante": "b", "canonico": "a"},
             {"variante": "x", "canonico": "y"}]
    listas.gravar_lista(caminho, "sinonimos", itens)
    lida = listas.ler_lista(caminho, "sinonimos")
    assert len(lida.itens) == 3
    assert "ciclo" in lida.problemas[0]["mensagem"]


def test_comparar_listas_lists_pending_changes() -> None:
    """A diferença entre a lista aplicada e a atual é a mudança pendente."""
    antes = [{"linha": 1, "palavra": "a"}, {"linha": 2, "palavra": "b"}]
    depois = [{"linha": 1, "palavra": "b"}, {"linha": 2, "palavra": "c"}]
    assert listas.comparar("stopwords", antes, depois) == {
        "incluir": [{"palavra": "c"}], "retirar": [{"palavra": "a"}]}
