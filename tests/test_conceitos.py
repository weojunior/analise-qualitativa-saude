# Requisitos: RN-32, RNF-01
"""Testes da análise de conceitos com dicionário (labiialex_pipeline/conceitos.py).

A referência é o que o ``r/conceitos_reference.R`` calcula por laço explícito
sobre as sequências sintéticas de ``tests/fixtures/conceitos``: frequência de
cada conceito e janelas com cada par de conceitos, nas janelas de 10 e de 3
lemas. Todos os valores são inteiros e a igualdade é exata. O teste roda sem
o R.
"""

from __future__ import annotations

import csv
import unicodedata
from pathlib import Path
from random import Random

import pytest

from labiialex_pipeline.conceitos import (
    COLUNAS_DA_FREQUENCIA,
    COLUNAS_DAS_ARESTAS,
    JANELA_PADRAO,
    ArestaDeConceitos,
    FrequenciaDoConceito,
    TermoDoDicionario,
    analisar_conceitos,
    contar_janelas,
    grafo_dos_conceitos,
    ler_dicionario,
    resolver_dicionario,
    texto_das_arestas,
    texto_da_frequencia,
)
from labiialex_pipeline.errors import ConfigError

#: Pasta do fixture gerado pelo R.
FIXTURE = Path(__file__).resolve().parent / "fixtures" / "conceitos"
#: Tamanhos de janela do fixture e o arquivo de referência de cada um.
REFERENCIAS = {10: "conceitos_r_j10.csv", 3: "conceitos_r_j3.csv"}
#: Sementes das permutações da entrada nos testes de ordem.
SEMENTES = (0, 1, 2, 3, 4)


def _ler(nome: str) -> list[dict[str, str]]:
    """Linhas de um CSV do fixture, com o cabeçalho como chave."""
    with (FIXTURE / nome).open(encoding="utf-8", newline="") as arquivo:
        return list(csv.DictReader(arquivo, delimiter=";"))


def _sequencias() -> dict[str, list[str]]:
    """Lemas de cada UCE do ``sequencias.csv``, na ordem da posição."""
    por_uce: dict[str, list[tuple[int, str]]] = {}
    for linha in _ler("sequencias.csv"):
        por_uce.setdefault(linha["uce_id"], []).append(
            (int(linha["posicao"]), linha["lema"]))
    return {uce: [lema for _, lema in sorted(posicoes)]
            for uce, posicoes in por_uce.items()}


def _mapa() -> dict[str, str]:
    """Conceito de cada lema do ``dicionario.csv``, já resolvido."""
    return {linha["lema"]: linha["conceito"] for linha in _ler("dicionario.csv")}


def _referencia(janela: int, tipo: str) -> list[dict[str, str]]:
    """Linhas de um tipo (``freq``, ``aresta``, ``uce``, ``total``)."""
    return [linha for linha in _ler(REFERENCIAS[janela]) if linha["tipo"] == tipo]


# ------------------------------------------------------- igualdade com o R

@pytest.mark.parametrize("janela", sorted(REFERENCIAS))
def test_analisar_conceitos_frequencies_equal_r_reference(janela: int) -> None:
    """RN-32 Frequências iguais às do R, sem tolerância."""
    # Act
    rede = analisar_conceitos(list(_sequencias().values()), _mapa(), janela)

    # Assert
    assert [(f.conceito, f.n_termos, f.ocorrencias, f.n_uce)
            for f in rede.frequencias] == [
        (linha["item_1"], int(linha["v1"]), int(linha["v2"]), int(linha["v3"]))
        for linha in _referencia(janela, "freq")]


@pytest.mark.parametrize("janela", sorted(REFERENCIAS))
def test_analisar_conceitos_edges_equal_r_reference_in_order(janela: int) -> None:
    """RN-32 Arestas e ordem iguais às do R, sem tolerância."""
    # Act
    rede = analisar_conceitos(list(_sequencias().values()), _mapa(), janela)

    # Assert
    assert [(a.conceito_a, a.conceito_b, a.janelas) for a in rede.arestas] == [
        (linha["item_1"], linha["item_2"], int(linha["v1"]))
        for linha in _referencia(janela, "aresta")]


@pytest.mark.parametrize("janela", sorted(REFERENCIAS))
def test_analisar_conceitos_totals_equal_r_reference(janela: int) -> None:
    """RN-32 UCEs, janelas e arestas no total iguais às do R."""
    # Act
    rede = analisar_conceitos(list(_sequencias().values()), _mapa(), janela)

    # Assert
    total = _referencia(janela, "total")[0]
    assert (rede.n_uces, rede.n_janelas, len(rede.arestas)) == (
        int(total["v1"]), int(total["v2"]), int(total["v3"]))


@pytest.mark.parametrize("janela", sorted(REFERENCIAS))
def test_analisar_conceitos_each_uce_alone_equals_r_reference(janela: int) -> None:
    """RN-32 Janelas e conceitos distintos de cada UCE, uma de cada vez."""
    # Arrange
    sequencias = _sequencias()

    # Act
    por_uce = {uce: analisar_conceitos([lemas], _mapa(), janela)
               for uce, lemas in sequencias.items()}

    # Assert
    assert {uce: (len(sequencias[uce]), rede.n_janelas,
                  sum(f.n_uce for f in rede.frequencias))
            for uce, rede in por_uce.items()} == {
        linha["item_1"]: (int(linha["v1"]), int(linha["v2"]), int(linha["v3"]))
        for linha in _referencia(janela, "uce")}


def test_analisar_conceitos_hand_count_of_uce_0007() -> None:
    """RN-32 Contagem à mão do README do fixture: 3 janelas de bússola;éter."""
    # Arrange
    lemas = _sequencias()["CON01__uce0007"]

    # Act
    rede = analisar_conceitos([lemas], _mapa(), 10)

    # Assert
    janelas = {(a.conceito_a, a.conceito_b): a.janelas for a in rede.arestas}
    assert janelas["bússola", "éter"] == 3
    assert janelas["bússola", "âncora"] == 3
    assert rede.n_janelas == 6


# ------------------------------------------------------------ ordem e NFC

@pytest.mark.parametrize("semente", SEMENTES)
def test_analisar_conceitos_ignores_order_of_uces_and_dictionary(
    semente: int,
) -> None:
    """RN-32 RNF-01 Permutar UCEs e dicionário não muda nenhuma saída."""
    # Arrange
    sequencias = list(_sequencias().values())
    pares = list(_mapa().items())
    esperado = analisar_conceitos(sequencias, dict(pares), 10)
    gerador = Random(semente)
    gerador.shuffle(sequencias)
    gerador.shuffle(pares)

    # Act
    rede = analisar_conceitos(sequencias, dict(pares), 10)

    # Assert
    assert rede == esperado
    assert texto_da_frequencia(rede) == texto_da_frequencia(esperado)
    assert texto_das_arestas(rede) == texto_das_arestas(esperado)


def test_analisar_conceitos_nfd_concept_names_give_the_nfc_result() -> None:
    # Arrange
    sequencias = list(_sequencias().values())
    em_nfd = {lema: unicodedata.normalize("NFD", conceito)
              for lema, conceito in _mapa().items()}

    # Act
    rede = analisar_conceitos(sequencias, em_nfd, 10)

    # Assert
    assert rede == analisar_conceitos(sequencias, _mapa(), 10)
    assert all(unicodedata.is_normalized("NFC", f.conceito)
               for f in rede.frequencias)


def test_analisar_conceitos_orders_by_code_point_not_locale() -> None:
    """RN-32 dínamo (U+0064) vem antes de âncora (U+00E2) no par e na lista."""
    # Act
    rede = analisar_conceitos(list(_sequencias().values()), _mapa(), 10)

    # Assert
    assert [f.conceito for f in rede.frequencias] == [
        "bússola", "cântaro", "dínamo", "âncora", "éter"]
    assert ArestaDeConceitos("dínamo", "âncora", 1) in rede.arestas


# --------------------------------------------------------- regra da janela

@pytest.mark.parametrize(("n", "janela", "esperado"), [
    (0, 10, 0), (1, 10, 1), (3, 10, 1), (10, 10, 1), (11, 10, 2), (15, 3, 13),
    (2, 2, 1), (5, 2, 4),
])
def test_contar_janelas_follows_n_minus_w_plus_one_or_one(
    n: int, janela: int, esperado: int,
) -> None:
    """RN-32 n - w + 1 janelas, 1 com n < w e 0 sem lema."""
    # Act / Assert
    assert contar_janelas(n, janela) == esperado


@pytest.mark.parametrize("janela", [1, 0, -3])
def test_analisar_conceitos_with_window_below_two_raises(janela: int) -> None:
    """RN-32 Janela menor que 2 para com ConfigError."""
    # Act / Assert
    with pytest.raises(ConfigError, match="janela"):
        analisar_conceitos([["a", "b"]], {"a": "A", "b": "B"}, janela)


def test_analisar_conceitos_window_does_not_cross_uces() -> None:
    """RN-32 A janela não atravessa UCE."""
    # Act
    separadas = analisar_conceitos([["a"], ["b"]], {"a": "A", "b": "B"}, 10)
    juntas = analisar_conceitos([["a", "b"]], {"a": "A", "b": "B"}, 10)

    # Assert
    assert separadas.arestas == []
    assert juntas.arestas == [ArestaDeConceitos("A", "B", 1)]


def test_analisar_conceitos_lemma_without_concept_takes_a_position() -> None:
    """RN-32 Com janela 2, x entre a e b separa os dois conceitos."""
    # Act
    rede = analisar_conceitos([["a", "x", "b"]], {"a": "A", "b": "B"}, 2)

    # Assert
    assert rede.arestas == []
    assert rede.n_janelas == 2


def test_analisar_conceitos_repeated_concept_counts_once_without_self_edge() -> None:
    # Arrange: a1 e a2 são do mesmo conceito, numa janela única
    mapa = {"a1": "A", "a2": "A", "b": "B"}

    # Act
    rede = analisar_conceitos([["a1", "a1", "a2", "b"]], mapa, 10)

    # Assert
    assert rede.arestas == [ArestaDeConceitos("A", "B", 1)]
    assert rede.frequencias == [
        FrequenciaDoConceito("A", n_termos=2, ocorrencias=3, n_uce=1),
        FrequenciaDoConceito("B", n_termos=1, ocorrencias=1, n_uce=1)]


def test_analisar_conceitos_pair_in_every_window_gets_one_per_window() -> None:
    # Act
    rede = analisar_conceitos([["x", "a", "b", "y"]], {"a": "A", "b": "B"}, 3)

    # Assert
    assert rede.arestas == [ArestaDeConceitos("A", "B", 2)]



@pytest.mark.parametrize("janela", [2, 10])
def test_analisar_conceitos_uce_of_one_lemma_counts_occurrence_and_uce(
    janela: int,
) -> None:
    """RN-32 UCE de um lema só vale uma janela e conta a ocorrência."""
    # Arrange: a segunda UCE tem um lema, do conceito A
    sequencias = [["a", "b"], ["a"], ["x"]]

    # Act
    rede = analisar_conceitos(sequencias, {"a": "A", "b": "B"}, janela)

    # Assert
    assert rede.frequencias == [
        FrequenciaDoConceito("A", n_termos=1, ocorrencias=2, n_uce=2),
        FrequenciaDoConceito("B", n_termos=1, ocorrencias=1, n_uce=1)]
    assert rede.arestas == [ArestaDeConceitos("A", "B", 1)]
    assert (rede.n_uces, rede.n_janelas) == (3, 3)


# ------------------------------------------------------- textos das saídas

def test_texto_da_frequencia_is_header_and_rows_of_reference() -> None:
    # Arrange
    rede = analisar_conceitos(list(_sequencias().values()), _mapa(), 10)

    # Act
    texto = texto_da_frequencia(rede)

    # Assert
    assert texto == "".join(
        [";".join(COLUNAS_DA_FREQUENCIA) + "\n"]
        + [f"{linha['item_1']};{linha['v1']};{linha['v2']};{linha['v3']}\n"
           for linha in _referencia(10, "freq")])


def test_texto_das_arestas_is_header_and_rows_of_reference() -> None:
    # Arrange
    rede = analisar_conceitos(list(_sequencias().values()), _mapa(), 3)

    # Act
    texto = texto_das_arestas(rede)

    # Assert
    assert texto == "".join(
        [";".join(COLUNAS_DAS_ARESTAS) + "\n"]
        + [f"{linha['item_1']};{linha['item_2']};{linha['v1']}\n"
           for linha in _referencia(3, "aresta")])


def test_texto_das_arestas_without_pair_is_header_only() -> None:
    # Arrange
    rede = analisar_conceitos([["a"], ["b"]], {"a": "A", "b": "B"}, 10)

    # Act / Assert
    assert texto_das_arestas(rede) == "conceito_a;conceito_b;janelas\n"


def test_grafo_dos_conceitos_has_concepts_occurrences_and_window_weights() -> None:
    # Arrange
    rede = analisar_conceitos(list(_sequencias().values()), _mapa(), 10)

    # Act
    grafo = grafo_dos_conceitos(rede)

    # Assert
    assert grafo.formas == [f.conceito for f in rede.frequencias]
    assert grafo.frequencias == [f.ocorrencias for f in rede.frequencias]
    assert grafo.comunidades is None
    assert [(grafo.formas[i], grafo.formas[j], w) for i, j, w in grafo.arestas] == [
        (a.conceito_a, a.conceito_b, float(a.janelas)) for a in rede.arestas]


# ------------------------------------------------------ leitura do arquivo

def _gravar(tmp_path: Path, texto: str, nome: str = "conceitos.csv") -> Path:
    """Grava o dicionário de conceitos em UTF-8 e devolve o caminho."""
    caminho = tmp_path / nome
    caminho.write_bytes(texto.encode("utf-8"))
    return caminho


def test_ler_dicionario_reads_pairs_with_line_numbers_skipping_blank_lines(
    tmp_path: Path,
) -> None:
    """RN-32 Pares com o número da linha, sem as linhas vazias."""
    # Arrange
    caminho = _gravar(tmp_path, "conceito;termo\nDor;dor\n\n  \nDor;febre alta\n"
                                "Família; Mãe \n")

    # Act
    termos = ler_dicionario(caminho)

    # Assert
    assert termos == [TermoDoDicionario(2, "Dor", "dor"),
                      TermoDoDicionario(5, "Dor", "febre alta"),
                      TermoDoDicionario(6, "Família", "Mãe")]


def test_ler_dicionario_accepts_comma_when_it_is_the_only_separator(
    tmp_path: Path,
) -> None:
    # Arrange
    caminho = _gravar(tmp_path, "conceito,termo\nDor,dor\r\nFamília,mãe\n")

    # Act
    termos = ler_dicionario(caminho)

    # Assert
    assert termos == [TermoDoDicionario(2, "Dor", "dor"),
                      TermoDoDicionario(3, "Família", "mãe")]


def test_ler_dicionario_keeps_comma_inside_term_with_semicolon_separator(
    tmp_path: Path,
) -> None:
    # Arrange
    caminho = _gravar(tmp_path, "Conceito ; Termo\nDor;dor, febre\n")

    # Act / Assert
    assert ler_dicionario(caminho) == [TermoDoDicionario(2, "Dor", "dor, febre")]


def test_ler_dicionario_nfd_file_gives_the_nfc_pairs(tmp_path: Path) -> None:
    # Arrange
    texto = "conceito;termo\nâncora;cálice\néter;jangada\n"
    nfc = _gravar(tmp_path, texto, "nfc.csv")
    nfd = _gravar(tmp_path, unicodedata.normalize("NFD", texto), "nfd.csv")

    # Act
    termos = ler_dicionario(nfd)

    # Assert
    assert termos == ler_dicionario(nfc)
    assert all(unicodedata.is_normalized("NFC", t.conceito + t.termo)
               for t in termos)


def test_ler_dicionario_drops_byte_order_mark(tmp_path: Path) -> None:
    # Arrange
    caminho = tmp_path / "com_bom.csv"
    caminho.write_bytes("conceito;termo\nDor;dor\n".encode("utf-8-sig"))

    # Act / Assert
    assert ler_dicionario(caminho) == [TermoDoDicionario(2, "Dor", "dor")]


def test_ler_dicionario_ignores_trailing_empty_cells(tmp_path: Path) -> None:
    # Arrange: o Excel grava separadores sobrando no fim da linha
    caminho = _gravar(tmp_path, "conceito;termo;;\nDor;dor;;\n")

    # Act / Assert
    assert ler_dicionario(caminho) == [TermoDoDicionario(2, "Dor", "dor")]


def test_ler_dicionario_with_header_only_returns_empty_list(tmp_path: Path) -> None:
    # Act / Assert
    assert ler_dicionario(_gravar(tmp_path, "conceito;termo\n")) == []


@pytest.mark.parametrize("texto", [
    "", "\n\n", "Dor;dor\n", "conceito;palavra\nDor;dor\n", "conceito\nDor\n",
])
def test_ler_dicionario_without_header_raises(tmp_path: Path, texto: str) -> None:
    # Act / Assert
    with pytest.raises(ConfigError, match="conceito;termo"):
        ler_dicionario(_gravar(tmp_path, texto))


@pytest.mark.parametrize("linha", [
    "Dor", "Dor;", ";dor", "Dor;dor;febre", "Dor;;febre",
])
def test_ler_dicionario_line_without_pair_raises_with_line_number_only(
    tmp_path: Path, linha: str,
) -> None:
    # Arrange
    caminho = _gravar(tmp_path, f"conceito;termo\nFamília;mãe\n{linha}\n")

    # Act
    with pytest.raises(ConfigError) as erro:
        ler_dicionario(caminho)

    # Assert
    assert "linha 3" in str(erro.value)
    assert "Dor" not in str(erro.value)
    assert "febre" not in str(erro.value)


def test_ler_dicionario_concept_with_semicolon_raises(tmp_path: Path) -> None:
    # Arrange: com vírgula, o conceito entre aspas pode trazer ponto e vírgula
    caminho = _gravar(tmp_path, 'conceito,termo\n"Dor;aguda",dor\n')

    # Act
    with pytest.raises(ConfigError) as erro:
        ler_dicionario(caminho)

    # Assert
    assert "linha 2" in str(erro.value)
    assert "aguda" not in str(erro.value)



@pytest.mark.parametrize("controle", ["\x01", "\x1f", "\x7f", "\t"])
def test_ler_dicionario_concept_with_control_character_raises(
    tmp_path: Path, controle: str,
) -> None:
    """RN-32 Caractere de controle no conceito quebraria o GEXF: erro."""
    # Arrange
    caminho = _gravar(tmp_path, f"conceito;termo\nDor{controle}aguda;dor\n")

    # Act
    with pytest.raises(ConfigError) as erro:
        ler_dicionario(caminho)

    # Assert
    assert "linha 2" in str(erro.value)
    assert "aguda" not in str(erro.value)


def test_ler_dicionario_missing_file_raises(tmp_path: Path) -> None:
    # Act / Assert
    with pytest.raises(ConfigError):
        ler_dicionario(tmp_path / "nao_existe.csv")


def test_ler_dicionario_rtf_file_raises(tmp_path: Path) -> None:
    # Arrange
    caminho = tmp_path / "conceitos.csv"
    caminho.write_bytes(b"{\\rtf1 conceito;termo}")

    # Act / Assert
    with pytest.raises(ConfigError, match="RTF"):
        ler_dicionario(caminho)


# ---------------------------------------------------------- resolução

def _termos(*pares: tuple[str, str]) -> list[TermoDoDicionario]:
    """Termos do dicionário a partir da linha 2, como no arquivo."""
    return [TermoDoDicionario(linha, conceito, termo)
            for linha, (conceito, termo) in enumerate(pares, start=2)]


def test_resolver_dicionario_maps_resolved_form_to_concept() -> None:
    """RN-32 Cada forma resolvida aponta para o seu conceito."""
    # Arrange: o resolvedor faz o papel do lemma(query_form(termo))
    termos = _termos(("Dor", "Dores"), ("Dor", "febre"), ("Família", "mãe"))
    resolver = {"Dores": "dor", "febre": "febre", "mãe": "mãe"}.__getitem__

    # Act
    resolvido = resolver_dicionario(termos, resolver, {"dor", "febre", "mãe"})

    # Assert
    assert resolvido.conceito_da_forma == {
        "dor": "Dor", "febre": "Dor", "mãe": "Família"}
    assert resolvido.linhas_fora == ()
    assert resolvido.conceitos_fora == ()


def test_resolver_dicionario_term_outside_vocabulary_goes_to_lines_out() -> None:
    # Arrange
    termos = _termos(("Dor", "dor"), ("Dor", "pontada"), ("Família", "avó"),
                     ("Família", "tia"), ("Sono", "insônia"))

    # Act
    resolvido = resolver_dicionario(termos, str.lower, {"dor", "insônia"})

    # Assert
    assert resolvido.conceito_da_forma == {"dor": "Dor", "insônia": "Sono"}
    assert resolvido.linhas_fora == (3, 4, 5)
    assert resolvido.conceitos_fora == (4,)


def test_resolver_dicionario_two_terms_of_one_form_in_same_concept_count_once(
) -> None:
    # Arrange
    termos = _termos(("Dor", "Dor"), ("Dor", "dor"))

    # Act
    resolvido = resolver_dicionario(termos, str.lower, {"dor"})
    rede = analisar_conceitos([["dor"]], resolvido.conceito_da_forma, 10)

    # Assert
    assert resolvido.conceito_da_forma == {"dor": "Dor"}
    assert rede.frequencias[0].n_termos == 1


def test_resolver_dicionario_form_in_two_concepts_raises_with_lines_only() -> None:
    # Arrange: Mãe e mãe caem na mesma forma
    termos = _termos(("Família", "Mãe"), ("Dor", "dor"), ("Cuidado", "mãe"))

    # Act
    with pytest.raises(ConfigError) as erro:
        resolver_dicionario(termos, str.lower, {"mãe", "dor"})

    # Assert
    assert "linhas 2 e 4" in str(erro.value)
    assert "mãe" not in str(erro.value).lower()
    assert "Cuidado" not in str(erro.value)


def test_resolver_dicionario_form_in_two_concepts_raises_even_out_of_vocabulary(
) -> None:
    # Act / Assert
    with pytest.raises(ConfigError, match="linhas 2 e 3"):
        resolver_dicionario(_termos(("A", "x"), ("B", "x"), ("C", "y")),
                            str.lower, {"y"})


@pytest.mark.parametrize("vocabulario", [set(), {"outra"}])
def test_resolver_dicionario_without_resolved_term_raises(
    vocabulario: set[str],
) -> None:
    # Act / Assert
    with pytest.raises(ConfigError, match="nenhum termo"):
        resolver_dicionario(_termos(("Dor", "dor")), str.lower, vocabulario)


def test_resolver_dicionario_empty_dictionary_raises() -> None:
    # Act / Assert
    with pytest.raises(ConfigError, match="nenhum termo"):
        resolver_dicionario([], str.lower, {"dor"})


def test_janela_padrao_is_ten() -> None:
    # Assert
    assert JANELA_PADRAO == 10
