# Requisitos: RN-04
"""Testes de caracterização da AFC (labiialex_pipeline.afc) contra o pacote ca.

Dois níveis de referência. A tabela pequena (5 formas x 4 partes) fica escrita
aqui, e autovalores, massas e coordenadas principais foram conferidos com o
``ca`` 0.71.1 no R 4.4.3 em 15/10/2026. As tabelas do corpus sintético
(formas x 3 classes e formas x 12 entrevistas) trazem a saída do
``r/afc_reference.R`` gravada em ``fixtures/synth``.

O sinal de cada eixo é arbitrário (depende da SVD), então as coordenadas são
comparadas depois de alinhar o sinal eixo a eixo.
"""

from __future__ import annotations

from collections.abc import Callable

import numpy as np
import pandas as pd
import pytest

from labiialex_pipeline.afc import class_form_table, correspondence_analysis

SMALL_TABLE = np.array(
    [
        [12, 3, 1, 4],
        [2, 9, 3, 1],
        [1, 2, 11, 3],
        [5, 4, 3, 6],
        [0, 1, 2, 9],
    ],
    dtype=float,
)
SMALL_FORMS = ["fome", "dor", "fe", "casa", "sonda"]
SMALL_PARTS = ["p1", "p2", "p3", "p4"]

#: Saída do ca para SMALL_TABLE: res$sv^2, 100 * res$sv^2 / sum(res$sv^2).
CA_EIGENVALUES = [0.317611702327, 0.233605029124, 0.137133315662]
CA_INERTIA_PCT = [46.1410155573, 33.9369525874, 19.9220318553]
#: res$rowmass e res$colmass.
CA_ROW_MASS = [0.243902439024, 0.182926829268, 0.207317073171, 0.219512195122,
               0.146341463415]
CA_COL_MASS = [0.243902439024, 0.231707317073, 0.243902439024, 0.280487804878]
#: Coordenadas principais: res$colcoord e res$rowcoord multiplicadas por res$sv.
CA_COL_COORDS = [
    [-0.841332535364, -0.0166186331782, 0.345443336001],
    [-0.112258884403, 0.5847883965908, -0.498510610011],
    [0.737469850548, 0.2652060482286, 0.386011595561],
    [0.183050978260, -0.6992490363580, -0.224234653957],
]
CA_ROW_COORDS = [
    [-0.7952060479282, -0.101054609150, 0.2887893109484],
    [-0.0351963659475, 0.734661620126, -0.5152203701141],
    [0.7927888619083, 0.240061248480, 0.4641270372892],
    [-0.1325854831174, -0.131474775024, -0.0681399925704],
    [0.4450995409541, -0.892777282719, -0.3925933695756],
]
#: Tolerância das saídas impressas pelo R com 12 dígitos significativos.
CA_PRINT_TOLERANCE = 1e-9

#: O afc_reference.R arredonda autovalores em 8 casas e a % de inércia em 4.
R_FILE_EIGEN_TOLERANCE = 1e-8
R_FILE_PCT_TOLERANCE = 1e-4

#: Tabelas do corpus sintético e a saída do ca correspondente.
SYNTH_CASES = [
    ("table_classes_k3.csv", "afc_classes_k3_r.csv"),
    ("table_uci.csv", "afc_uci_r.csv"),
]


def _align_axis_signs(coords: np.ndarray, reference: np.ndarray) -> np.ndarray:
    """Inverte os eixos de ``coords`` que estão com sinal oposto à referência."""
    signs = np.sign((coords * reference).sum(axis=0))
    return coords * np.where(signs == 0, 1.0, signs)


def test_correspondence_analysis_small_table_matches_ca_eigenvalues() -> None:
    """RN-04 Os autovalores coincidem com os do pacote ca."""
    # Act
    result = correspondence_analysis(SMALL_TABLE, SMALL_FORMS, SMALL_PARTS)

    # Assert
    assert result.n_axes == 3
    assert result.eigenvalues == pytest.approx(CA_EIGENVALUES, abs=CA_PRINT_TOLERANCE)
    assert result.total_inertia == pytest.approx(sum(CA_EIGENVALUES))


def test_correspondence_analysis_small_table_matches_ca_inertia_pct() -> None:
    # Act
    result = correspondence_analysis(SMALL_TABLE, SMALL_FORMS, SMALL_PARTS)

    # Assert
    assert result.inertia_pct == pytest.approx(CA_INERTIA_PCT, abs=CA_PRINT_TOLERANCE)
    assert result.inertia_pct.sum() == pytest.approx(100.0)


def test_correspondence_analysis_small_table_matches_ca_masses() -> None:
    # Act
    result = correspondence_analysis(SMALL_TABLE, SMALL_FORMS, SMALL_PARTS)

    # Assert
    assert result.row_mass == pytest.approx(CA_ROW_MASS, abs=CA_PRINT_TOLERANCE)
    assert result.col_mass == pytest.approx(CA_COL_MASS, abs=CA_PRINT_TOLERANCE)


@pytest.mark.parametrize(
    ("attribute", "reference"),
    [("col_coords", CA_COL_COORDS), ("row_coords", CA_ROW_COORDS)],
)
def test_correspondence_analysis_small_table_matches_ca_coords_up_to_sign(
    attribute: str, reference: list[list[float]]
) -> None:
    """RN-04 As coordenadas coincidem com as do pacote ca, a menos do sinal."""
    # Arrange
    expected = np.array(reference)

    # Act
    result = correspondence_analysis(SMALL_TABLE, SMALL_FORMS, SMALL_PARTS)

    # Assert
    aligned = _align_axis_signs(getattr(result, attribute), expected)
    assert aligned == pytest.approx(expected, abs=CA_PRINT_TOLERANCE)


@pytest.mark.parametrize("attribute", ["row_contrib", "col_contrib"])
def test_correspondence_analysis_contributions_sum_to_one_per_axis(
    attribute: str,
) -> None:
    # Act
    result = correspondence_analysis(SMALL_TABLE, SMALL_FORMS, SMALL_PARTS)

    # Assert
    assert getattr(result, attribute).sum(axis=0) == pytest.approx(np.ones(3))


@pytest.mark.parametrize("attribute", ["row_cor", "col_cor"])
def test_correspondence_analysis_cos2_sums_to_one_per_point(attribute: str) -> None:
    # Act
    result = correspondence_analysis(SMALL_TABLE, SMALL_FORMS, SMALL_PARTS)

    # Assert
    cos2 = getattr(result, attribute)
    assert cos2.sum(axis=1) == pytest.approx(np.ones(cos2.shape[0]))


def test_correspondence_analysis_keeps_labels() -> None:
    # Act
    result = correspondence_analysis(SMALL_TABLE, SMALL_FORMS, SMALL_PARTS)

    # Assert
    assert result.row_labels == SMALL_FORMS
    assert result.col_labels == SMALL_PARTS


@pytest.mark.parametrize(("table_name", "r_name"), SYNTH_CASES)
def test_correspondence_analysis_synth_table_matches_ca(
    synth_table: Callable,
    synth_r_output: Callable[[str], pd.DataFrame],
    table_name: str,
    r_name: str,
) -> None:
    """RN-04 A AFC da tabela sintética coincide com a do pacote ca."""
    # Arrange
    table, forms, parts = synth_table(table_name)
    reference = synth_r_output(r_name)

    # Act
    result = correspondence_analysis(table, forms, parts)

    # Assert
    assert result.n_axes == len(reference)
    assert result.eigenvalues == pytest.approx(
        reference["autovalor"].to_numpy(), abs=R_FILE_EIGEN_TOLERANCE
    )
    assert result.inertia_pct == pytest.approx(
        reference["inercia_pct"].to_numpy(), abs=R_FILE_PCT_TOLERANCE
    )


def test_correspondence_analysis_empty_table_raises_value_error() -> None:
    # Arrange
    empty = np.zeros((3, 2))

    # Act / Assert
    with pytest.raises(ValueError, match="Tabela vazia"):
        correspondence_analysis(empty, ["a", "b", "c"], ["p1", "p2"])


def test_class_form_table_counts_uces_with_form_per_class() -> None:
    # Arrange
    dtm = np.array([[2, 0, 1], [1, 1, 0], [0, 3, 1], [0, 1, 1]])
    assignments = np.array([1, 1, 2, 2])
    forms = ["comida", "enjoo", "sonda"]

    # Act
    table, labels = class_form_table(dtm, assignments, forms, n_classes=2)

    # Assert
    assert table.tolist() == [[2.0, 0.0], [1.0, 2.0], [1.0, 2.0]]
    assert labels == forms
