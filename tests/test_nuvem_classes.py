# Requisitos: RN-26, RN-38
"""Testes da nuvem por classe (labiialex_pipeline/nuvem_classes.py).

Sem referência externa: a nuvem é desenho, e o que se confere é a escolha das
formas e o tamanho de cada uma, sobre perfis sintéticos montados à mão.
"""

from __future__ import annotations

import csv
import io
import math
import unicodedata

import pytest

from labiialex_pipeline.corpus_colorido import PALETA_DAS_CLASSES
from labiialex_pipeline.errors import ChdError, ConfigError
from labiialex_pipeline.nuvem_classes import (
    COLUNAS_DO_CSV,
    TAMANHO_PADRAO,
    TAMANHOS,
    TOP_PADRAO,
    PalavraDaNuvem,
    cor_da_classe,
    frequencias_da_nuvem,
    montar_nuvens,
    selecionar_palavras,
    texto_do_csv,
    validar_opcoes,
)
from labiialex_pipeline.reinert import CharacteristicTerm


def _termo(forma: str, qui2: float, sinal: str = "+", n_classe: int = 5,
           n_total: int = 9) -> CharacteristicTerm:
    return CharacteristicTerm(form=forma, chi2=qui2, sign=sinal,
                              n_in_class=n_classe, n_total=n_total)


def test_padroes_sao_qui2_e_top_100() -> None:
    # Assert
    assert TOP_PADRAO == 100
    assert TAMANHO_PADRAO == "qui2"
    assert TAMANHOS == ("qui2", "frequencia")
    assert COLUNAS_DO_CSV == ("classe", "forma", "tamanho")


def test_selecionar_palavras_keeps_only_positive_sign() -> None:
    """RN-38 Só a forma de sinal +, ao contrário do valor absoluto do 1.20.1."""
    # Arrange
    termos = [_termo("sonda", 9.0), _termo("comida", 30.0, "-"),
              _termo("dieta", 4.0)]

    # Act
    palavras = selecionar_palavras(termos, 100, "qui2")

    # Assert
    assert palavras == [PalavraDaNuvem("sonda", 9.0), PalavraDaNuvem("dieta", 4.0)]


@pytest.mark.parametrize("forma", ["_ctx", "ctx_", "_", "2024", "7", ""])
def test_selecionar_palavras_drops_marker_and_digit_forms(forma: str) -> None:
    """RN-26 RN-38 Sai a forma com sublinhado na ponta e a forma só de dígitos."""
    # Arrange
    termos = [_termo(forma, 50.0), _termo("sonda", 9.0)]

    # Act
    palavras = selecionar_palavras(termos, 100, "qui2")

    # Assert
    assert [p.forma for p in palavras] == ["sonda"]


def test_selecionar_palavras_keeps_underscore_in_the_middle() -> None:
    # Act
    palavras = selecionar_palavras([_termo("plano_de_saúde", 6.0)], 100, "qui2")

    # Assert
    assert [p.forma for p in palavras] == ["plano_de_saúde"]


def test_selecionar_palavras_sizes_by_frequency_in_class() -> None:
    """RN-38 Com --tamanho frequencia, o tamanho é o n_classe."""
    # Arrange: a ordem pelo qui2 seria a inversa
    termos = [_termo("sonda", 30.0, n_classe=2), _termo("dieta", 4.0, n_classe=11)]

    # Act
    palavras = selecionar_palavras(termos, 100, "frequencia")

    # Assert
    assert palavras == [PalavraDaNuvem("dieta", 11.0), PalavraDaNuvem("sonda", 2.0)]


def test_selecionar_palavras_breaks_tie_by_code_point_after_nfc() -> None:
    """RN-38 Empate pela forma em ordem de ponto de código."""
    # Arrange: "Zeta" < "alfa" < "ábaco" em ponto de código
    termos = [_termo("ábaco", 5.0), _termo("alfa", 5.0), _termo("Zeta", 5.0)]

    # Act
    palavras = selecionar_palavras(termos, 100, "qui2")

    # Assert
    assert [p.forma for p in palavras] == ["Zeta", "alfa", "ábaco"]


def test_selecionar_palavras_orders_by_exact_value_not_rounded() -> None:
    """RN-38 A ordem usa o valor exato, não o arredondado do CSV."""
    # Arrange: as duas dão 5.000000 com seis casas, e a forma "a" viria antes
    termos = [_termo("a", 5.0000001), _termo("b", 5.0000004)]

    # Act
    palavras = selecionar_palavras(termos, 100, "qui2")
    texto = texto_do_csv({1: palavras}, "qui2")

    # Assert
    assert [p.forma for p in palavras] == ["b", "a"]
    assert texto == "classe;forma;tamanho\n1;b;5.000000\n1;a;5.000000\n"


def test_selecionar_palavras_cuts_at_top_inside_a_tie() -> None:
    # Arrange
    termos = [_termo("c", 3.0), _termo("b", 3.0), _termo("a", 3.0),
              _termo("d", 8.0)]

    # Act
    palavras = selecionar_palavras(termos, 2, "qui2")

    # Assert
    assert [p.forma for p in palavras] == ["d", "a"]


def test_selecionar_palavras_writes_forms_in_nfc() -> None:
    # Arrange
    em_nfd = unicodedata.normalize("NFD", "criança")

    # Act
    palavras = selecionar_palavras([_termo(em_nfd, 6.0)], 100, "qui2")

    # Assert
    assert palavras[0].forma == unicodedata.normalize("NFC", "criança")


def test_selecionar_palavras_without_positive_form_gives_empty_list() -> None:
    # Act
    palavras = selecionar_palavras(
        [_termo("sonda", 9.0, "-"), _termo("_ctx", 5.0)], 100, "qui2")

    # Assert
    assert palavras == []


@pytest.mark.parametrize(("qui2", "n_classe", "tamanho"), [
    (math.nan, 5, "qui2"), (math.inf, 5, "qui2"), (0.0, 5, "qui2"),
    (-1.0, 5, "qui2"), (6.0, 0, "frequencia"),
])
def test_selecionar_palavras_with_invalid_size_raises_without_form(
    qui2: float, n_classe: int, tamanho: str,
) -> None:
    # Act
    with pytest.raises(ChdError) as erro:
        selecionar_palavras([_termo("zzmarca", qui2, n_classe=n_classe)], 100,
                            tamanho)

    # Assert
    assert "zzmarca" not in str(erro.value)


def test_montar_nuvens_gives_each_class_above_zero_in_order() -> None:
    """RN-38 Uma nuvem por classe maior que 0, a classe 0 fora."""
    # Arrange
    perfis = {2: [_termo("b", 4.0)], 0: [_termo("z", 9.0)],
              1: [_termo("a", 5.0)], 3: [_termo("c", 6.0, "-")]}

    # Act
    nuvens = montar_nuvens(perfis, 100, "qui2")

    # Assert
    assert list(nuvens) == [1, 2, 3]
    assert nuvens[3] == []
    assert nuvens[1] == [PalavraDaNuvem("a", 5.0)]


@pytest.mark.parametrize("perfis", [
    {}, {0: [_termo("z", 9.0)]},
    {1: [_termo("a", 5.0, "-")], 2: [_termo("_b", 5.0)]},
], ids=["vazio", "so_classe_zero", "sem_forma_positiva"])
def test_montar_nuvens_without_any_cloud_raises_chd_error(
    perfis: dict[int, list[CharacteristicTerm]],
) -> None:
    # Act / Assert
    with pytest.raises(ChdError):
        montar_nuvens(perfis, 100, "qui2")


def test_montar_nuvens_with_repeated_form_after_nfc_raises_without_form() -> None:
    # Arrange
    forma = "zzmarcaç"
    perfis = {1: [_termo(forma, 5.0),
                  _termo(unicodedata.normalize("NFD", forma), 4.0)]}

    # Act
    with pytest.raises(ChdError) as erro:
        montar_nuvens(perfis, 100, "qui2")

    # Assert
    assert "zzmarca" not in unicodedata.normalize("NFC", str(erro.value))
    assert "classe 1" in str(erro.value)


def test_montar_nuvens_same_form_in_two_classes_is_fine() -> None:
    # Act
    nuvens = montar_nuvens({1: [_termo("a", 5.0)], 2: [_termo("a", 3.0)]},
                           100, "qui2")

    # Assert
    assert nuvens == {1: [PalavraDaNuvem("a", 5.0)], 2: [PalavraDaNuvem("a", 3.0)]}


@pytest.mark.parametrize(("top", "tamanho", "trecho"), [
    (0, "qui2", "--top"), (-3, "qui2", "--top"),
    (10, "chi2", "--tamanho"), (10, "", "--tamanho"),
])
def test_validar_opcoes_rejects_invalid_values(
    top: int, tamanho: str, trecho: str,
) -> None:
    # Act / Assert
    with pytest.raises(ConfigError, match=trecho):
        validar_opcoes(top, tamanho)


def test_frequencias_da_nuvem_keep_the_order_of_the_words() -> None:
    # Arrange
    palavras = [PalavraDaNuvem("b", 9.0), PalavraDaNuvem("a", 9.0),
                PalavraDaNuvem("c", 1.5)]

    # Act
    frequencias = frequencias_da_nuvem(palavras)

    # Assert
    assert list(frequencias.items()) == [("b", 9.0), ("a", 9.0), ("c", 1.5)]


@pytest.mark.parametrize(("classe", "indice"), [(1, 0), (10, 9), (11, 0), (23, 2)])
def test_cor_da_classe_follows_the_class_palette(classe: int, indice: int) -> None:
    # Act / Assert
    assert cor_da_classe(classe) == PALETA_DAS_CLASSES[indice]


def test_texto_do_csv_writes_frequency_as_integer_and_quotes_when_needed() -> None:
    # Arrange
    nuvens = {1: [PalavraDaNuvem('a;"b"', 12.0)], 2: [],
              3: [PalavraDaNuvem("c", 3.0)]}

    # Act
    texto = texto_do_csv(nuvens, "frequencia")

    # Assert
    assert list(csv.reader(io.StringIO(texto), delimiter=";")) == [
        ["classe", "forma", "tamanho"], ["1", 'a;"b"', "12"], ["3", "c", "3"]]
    assert texto.endswith("\n") and "\r" not in texto


def test_montar_nuvens_gives_empty_cloud_to_class_without_profile_line() -> None:
    """RN-38 Classe da CHD sem linha no perfil entra com a nuvem vazia."""
    # Act
    nuvens = montar_nuvens({1: [_termo("a", 5.0)], 3: [_termo("c", 4.0)]},
                           100, "qui2", classes=[0, 3, 2, 1])

    # Assert
    assert nuvens == {1: [PalavraDaNuvem("a", 5.0)], 2: [],
                      3: [PalavraDaNuvem("c", 4.0)]}


def test_montar_nuvens_with_profile_class_outside_the_chd_raises() -> None:
    # Act / Assert
    with pytest.raises(ChdError, match="classe 4"):
        montar_nuvens({1: [_termo("a", 5.0)], 4: [_termo("b", 4.0)]},
                      100, "qui2", classes=[1, 2])


def test_montar_nuvens_without_chd_class_above_zero_raises() -> None:
    # Act / Assert
    with pytest.raises(ChdError, match="não tem classe maior que 0"):
        montar_nuvens({1: [_termo("a", 5.0)]}, 100, "qui2", classes=[0])


def test_selecionar_palavras_filters_the_nfc_form() -> None:
    """RN-38 O filtro do rótulo recebe a forma já em NFC."""
    # Arrange: o filtro registra o que recebe
    from labiialex_pipeline import nuvem_classes

    vistas: list[str] = []

    def _filtro(forma: str) -> bool:
        vistas.append(forma)
        return True

    original = nuvem_classes.forma_entra_no_rotulo
    nuvem_classes.forma_entra_no_rotulo = _filtro
    try:
        # Act
        selecionar_palavras([_termo(unicodedata.normalize("NFD", "ação"), 5.0)],
                            100, "qui2")
    finally:
        nuvem_classes.forma_entra_no_rotulo = original

    # Assert
    assert vistas == [unicodedata.normalize("NFC", "ação")]
