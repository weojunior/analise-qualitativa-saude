# Requisitos: RN-09
"""Testes da distância de Labbé portada do script oficial do IRaMuTeQ 0.8a7.

O fixture ``tests/fixtures/labbe`` traz uma tabela forma x texto sintética e a
matriz que o ``distance-labbe.R`` da 0.8 alpha 7 devolve para ela, gravada com
17 algarismos significativos. O port em Python precisa coincidir com ela até
1e-12. Os demais testes isolam cada regra do script com vetores pequenos cujo
valor foi calculado à mão em frações exatas (contagens escolhidas para que o
reescalonamento dê valores exatos em ponto flutuante).

Nos pares, ``distancia_labbe_par(primeiro, segundo)`` segue o
``compute.labbe(x, y, tab)`` do script: ``primeiro`` é o texto 1 e ``segundo``
o texto 2. No empate de totais o texto 2 é tratado como o maior.
"""

from __future__ import annotations

from itertools import combinations
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from labiialex_pipeline.errors import LabbeError, PipelineError
from labiialex_pipeline.labbe import distancia_labbe, distancia_labbe_par

LABBE_DIR = Path(__file__).resolve().parent / "fixtures" / "labbe"
#: Tolerância contra o R: o CSV do fixture tem 17 algarismos significativos.
TOLERANCIA_R = 1e-12
#: Pares do triângulo inferior do fixture (linha, coluna), como no R. Saem das
#: colunas da tabela, para que um texto novo no fixture entre sem mudar o teste.
PARES_FIXTURE = [
    (linha, coluna)
    for coluna, linha in combinations(
        pd.read_csv(LABBE_DIR / "tabela.csv", sep=";", index_col=0,
                    encoding="utf-8", nrows=0).columns,
        2,
    )
]


def _ler_tabela() -> pd.DataFrame:
    """Lê a tabela forma x texto do fixture."""
    return pd.read_csv(LABBE_DIR / "tabela.csv", sep=";", index_col=0,
                       encoding="utf-8")


def _ler_esperado(nome: str) -> pd.DataFrame:
    """Lê uma matriz esperada do fixture (triângulo inferior, resto NA).

    ``round_trip`` lê os 17 algarismos sem perder o último bit do double.
    """
    return pd.read_csv(LABBE_DIR / nome, sep=";", index_col=0, encoding="utf-8",
                       float_precision="round_trip")


@pytest.fixture(scope="module")
def matriz_fixture() -> pd.DataFrame:
    """Matriz calculada pelo port em Python sobre a tabela do fixture."""
    return distancia_labbe(_ler_tabela())


@pytest.mark.parametrize(("linha", "coluna"), PARES_FIXTURE)
def test_distancia_labbe_coincide_com_o_script_oficial(
    matriz_fixture: pd.DataFrame, linha: str, coluna: str
) -> None:
    """RN-09 Cada par do fixture coincide com o ``distance-labbe.R`` até 1e-12."""
    # Arrange
    esperado = _ler_esperado("esperado_oficial.csv")

    # Act
    valor = matriz_fixture.loc[linha, coluna]

    # Assert
    assert valor == pytest.approx(esperado.loc[linha, coluna], abs=TOLERANCIA_R)


@pytest.mark.parametrize(("linha", "coluna"), [
    ("t2", "t1"), ("t4", "t1"), ("t4", "t2"), ("t4", "t3"),
])
def test_distancia_labbe_difere_da_versao_1_0_9_nos_pares_divergentes(
    matriz_fixture: pd.DataFrame, linha: str, coluna: str
) -> None:
    """Nos pares em que ``>1`` e ``>=1`` divergem, o port segue a 0.8a7.

    O fixture registra o que a 1.0.9 daria. O port não pode coincidir com ela
    nesses quatro pares, o que mostra que a linha 32 foi portada com ``>=1``.
    """
    # Arrange
    versao_1_0_9 = _ler_esperado("esperado_1.0.9.csv")

    # Act
    valor = matriz_fixture.loc[linha, coluna]

    # Assert
    assert abs(valor - versao_1_0_9.loc[linha, coluna]) > 1e-3


def test_distancia_labbe_matriz_e_simetrica_com_diagonal_zero(
    matriz_fixture: pd.DataFrame,
) -> None:
    """A matriz devolvida é simétrica e tem diagonal exatamente zero."""
    # Arrange
    valores = matriz_fixture.to_numpy()

    # Act
    diagonal = np.diag(valores)

    # Assert
    assert np.array_equal(valores, valores.T)
    assert np.all(diagonal == 0.0)


def test_distancia_labbe_rotulos_seguem_as_colunas_da_tabela(
    matriz_fixture: pd.DataFrame,
) -> None:
    """Linhas e colunas da matriz são os textos, na ordem das colunas da tabela."""
    # Arrange
    textos = [str(coluna) for coluna in _ler_tabela().columns]

    # Act
    linhas, colunas = list(matriz_fixture.index), list(matriz_fixture.columns)

    # Assert
    assert linhas == textos
    assert colunas == textos


def test_distancia_labbe_aceita_array_e_rotula_por_posicao() -> None:
    """Um array numpy forma x texto vira matriz rotulada ``0``, ``1``, ..."""
    # Arrange
    tabela = np.array([[2, 2], [2, 2]])

    # Act
    matriz = distancia_labbe(tabela)

    # Assert
    assert list(matriz.columns) == ["0", "1"]
    assert matriz.loc["1", "0"] == 0.0


def test_distancia_labbe_par_textos_identicos_da_zero() -> None:
    """Dois textos com as mesmas contagens têm distância zero."""
    # Arrange
    texto = [3, 1, 4, 1, 5]

    # Act
    valor = distancia_labbe_par(texto, texto)

    # Assert
    assert valor == 0.0


def test_distancia_labbe_par_texto_1_maior_e_reescalado() -> None:
    """Com N1 > N2 o texto 1 é reescalado por U = N2/N1.

    Texto 1 = [4, 2, 1, 1] (N1 = 8), texto 2 = [2, 0, 1, 1] (N2 = 4), U = 1/2,
    texto 1 reescalado = [2, 1, 0,5, 0,5]. Numerador: 0 + 1 (só do maior com
    1,0) + 0,5 + 0,5 (comuns abaixo de 1) = 2. Denominador: 4 + (2 + 1) = 7.
    """
    # Arrange
    primeiro, segundo = [4, 2, 1, 1], [2, 0, 1, 1]

    # Act
    valor = distancia_labbe_par(primeiro, segundo)

    # Assert
    assert valor == pytest.approx(2 / 7, abs=TOLERANCIA_R)


def test_distancia_labbe_par_texto_2_maior_e_reescalado() -> None:
    """Com N1 < N2 o texto 2 é reescalado, e o valor é o mesmo do caso trocado.

    É o par do teste anterior com os textos invertidos. Como os totais são
    diferentes, o papel de maior e menor vem dos totais e não da posição.
    """
    # Arrange
    primeiro, segundo = [2, 0, 1, 1], [4, 2, 1, 1]

    # Act
    valor = distancia_labbe_par(primeiro, segundo)

    # Assert
    assert valor == pytest.approx(2 / 7, abs=TOLERANCIA_R)


def test_distancia_labbe_par_no_empate_o_texto_2_e_o_maior() -> None:
    """No empate (N1 == N2) o texto 2 faz o papel de maior, como no script.

    Texto 1 = [0,5, 1,5], texto 2 = [2, 0], totais 2 e 2, U = 1. Com o texto 2
    como maior: comum |0,5 - 2| = 1,5, só do menor 1,5, numerador 3,
    denominador 2 + 2 = 4, valor 0,75. Na ordem inversa o maior é [0,5, 1,5]:
    comum |2 - 0,5| = 1,5, só do maior 1,5, numerador 3, denominador 2 + 1,5
    (o 0,5 fica abaixo de 1) = 3,5, valor 6/7. Os valores fracionários existem
    só para tornar o empate observável: com contagens inteiras e U = 1 as
    duas ordens dão o mesmo resultado.
    """
    # Arrange
    primeiro, segundo = [0.5, 1.5], [2.0, 0.0]

    # Act
    direto = distancia_labbe_par(primeiro, segundo)
    invertido = distancia_labbe_par(segundo, primeiro)

    # Assert
    assert direto == pytest.approx(0.75, abs=TOLERANCIA_R)
    assert invertido == pytest.approx(6 / 7, abs=TOLERANCIA_R)


def test_distancia_labbe_par_comum_abaixo_de_1_entra_so_no_numerador() -> None:
    """RN-09 Forma comum com reescalado entre 0 e 1 entra só no numerador.

    Maior = [1, 7] (N = 8), menor = [2, 2] (N = 4), U = 1/2, maior reescalado
    = [0,5, 3,5]. Numerador |2 - 0,5| + |2 - 3,5| = 3. Denominador 4 + 3,5 =
    7,5 (o 0,5 fica de fora). Valor 0,4. Se o 0,5 entrasse, seria 3/8.
    """
    # Arrange
    menor, maior = [2, 2], [1, 7]

    # Act
    valor = distancia_labbe_par(menor, maior)

    # Assert
    assert valor == pytest.approx(0.4, abs=TOLERANCIA_R)


@pytest.mark.parametrize("ordem", ["maior_primeiro", "maior_segundo"])
def test_distancia_labbe_par_so_do_maior_igual_a_1_entra_nos_dois(
    ordem: str,
) -> None:
    """Forma só do maior com reescalado 1,0 exato entra nos dois termos.

    Maior = [2, 6] (N = 8), menor = [0, 4] (N = 4), maior reescalado = [1, 3].
    Numerador 1 + |4 - 3| = 2, denominador 4 + 1 + 3 = 8, valor 0,25. É o caso
    em que a 1.0.9 (``>1`` no ramo do texto 2 maior) daria 2/7. O resultado não
    depende da posição do maior.
    """
    # Arrange
    menor, maior = [0, 4], [2, 6]
    par = (maior, menor) if ordem == "maior_primeiro" else (menor, maior)

    # Act
    valor = distancia_labbe_par(*par)

    # Assert
    assert valor == pytest.approx(0.25, abs=TOLERANCIA_R)


def test_distancia_labbe_par_so_do_maior_abaixo_de_1_fica_fora() -> None:
    """RN-09 Forma só do maior com reescalado abaixo de 1 fica fora dos dois termos.

    Maior = [1, 7] (N = 8), menor = [0, 4] (N = 4), maior reescalado =
    [0,5, 3,5]. Numerador só |4 - 3,5| = 0,5, denominador 4 + 3,5 = 7,5,
    valor 1/15.
    """
    # Arrange
    menor, maior = [0, 4], [1, 7]

    # Act
    valor = distancia_labbe_par(menor, maior)

    # Assert
    assert valor == pytest.approx(1 / 15, abs=TOLERANCIA_R)


def test_distancia_labbe_par_so_do_menor_entra_so_no_numerador() -> None:
    """Forma só do menor soma a contagem inteira no numerador.

    Menor = [2, 2] (N = 4), maior = [0, 8] (N = 8), maior reescalado = [0, 4].
    Numerador 2 + |2 - 4| = 4, denominador 4 + 4 = 8, valor 0,5.
    """
    # Arrange
    menor, maior = [2, 2], [0, 8]

    # Act
    valor = distancia_labbe_par(menor, maior)

    # Assert
    assert valor == pytest.approx(0.5, abs=TOLERANCIA_R)


def test_distancia_labbe_par_comum_e_qualquer_valor_acima_de_zero() -> None:
    """Forma comum vale para qualquer reescalado acima de zero, sem piso.

    Maior = [1, 1023] (N = 1024), menor = [1, 0] (N = 1), U = 1/1024. A forma
    1 tem reescalado 1/1024 no maior e é comum (|1 - 1/1024|), não "só do
    menor", porque só o zero exato tira a forma do maior. A forma 2 é só do
    maior com 1023/1024 < 1 e fica fora. Valor 1023/1024 sobre denominador 1.
    """
    # Arrange
    menor, maior = [1, 0], [1, 1023]

    # Act
    valor = distancia_labbe_par(menor, maior)

    # Assert
    assert valor == 1023 / 1024


def test_distancia_labbe_par_forma_ausente_nos_dois_nao_conta() -> None:
    """Acrescentar uma forma zerada nos dois textos não muda a distância."""
    # Arrange
    primeiro, segundo = [4, 2, 1, 1], [2, 0, 1, 1]

    # Act
    sem_zero = distancia_labbe_par(primeiro, segundo)
    com_zero = distancia_labbe_par(primeiro + [0], segundo + [0])

    # Assert
    assert com_zero == sem_zero


@pytest.mark.parametrize("tabela", [
    pd.DataFrame({"t1": [1, 2]}),
    pd.DataFrame(index=["f01", "f02"]),
])
def test_distancia_labbe_menos_de_dois_textos_levanta_labbe_error(
    tabela: pd.DataFrame,
) -> None:
    """Tabela com menos de dois textos levanta LabbeError."""
    # Act / Assert
    with pytest.raises(LabbeError, match="dois textos"):
        distancia_labbe(tabela)


def test_distancia_labbe_texto_com_total_zero_levanta_labbe_error() -> None:
    """Texto sem nenhuma ocorrência levanta LabbeError com o nome do texto."""
    # Arrange
    tabela = pd.DataFrame({"t1": [1, 2], "vazio": [0, 0], "t3": [3, 0]})

    # Act / Assert
    with pytest.raises(LabbeError, match="vazio"):
        distancia_labbe(tabela)


def test_distancia_labbe_contagem_negativa_levanta_labbe_error() -> None:
    """Contagem negativa levanta LabbeError."""
    # Arrange
    tabela = pd.DataFrame({"t1": [1, -2], "t2": [3, 1]})

    # Act / Assert
    with pytest.raises(LabbeError, match="negativ"):
        distancia_labbe(tabela)


@pytest.mark.parametrize("valor", [np.nan, np.inf])
def test_distancia_labbe_valor_nao_finito_levanta_labbe_error(valor: float) -> None:
    """Valor ausente ou infinito na tabela levanta LabbeError."""
    # Arrange
    tabela = pd.DataFrame({"t1": [1.0, valor], "t2": [3.0, 1.0]})

    # Act / Assert
    with pytest.raises(LabbeError, match="finit"):
        distancia_labbe(tabela)


def test_distancia_labbe_valor_nao_numerico_levanta_labbe_error() -> None:
    """Célula que não é número levanta LabbeError."""
    # Arrange
    tabela = pd.DataFrame({"t1": [1, "x"], "t2": [3, 1]})

    # Act / Assert
    with pytest.raises(LabbeError, match="numér"):
        distancia_labbe(tabela)


def test_distancia_labbe_par_total_zero_levanta_labbe_error() -> None:
    """No par, um texto com total zero levanta LabbeError."""
    # Act / Assert
    with pytest.raises(LabbeError, match="total zero"):
        distancia_labbe_par([0, 0], [1, 2])


def test_distancia_labbe_par_tamanhos_diferentes_levanta_labbe_error() -> None:
    """No par, vetores de tamanhos diferentes levantam LabbeError."""
    # Act / Assert
    with pytest.raises(LabbeError, match="mesmo número de formas"):
        distancia_labbe_par([1, 2, 3], [1, 2])


def test_labbe_error_e_subclasse_da_excecao_base() -> None:
    """LabbeError herda de PipelineError, a exceção-base do projeto."""
    # Act / Assert
    assert issubclass(LabbeError, PipelineError)
