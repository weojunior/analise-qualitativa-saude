"""Testes que refazem as saídas do R gravadas em ``tests/fixtures/synth``.

Rodam o ``r/afc_reference.R`` (pacote ca) e o ``r/specif_reference.R`` (pacote
textometry) sobre as tabelas sintéticas e comparam o resultado com os CSVs
gravados. Sem o R ou sem os dois pacotes, os testes são pulados, e a suíte segue
sem R. Com ``AQS_EXIGIR_R=1``, que o workflow ``referencia-r.yml`` define, a
falta do R vira falha, para que um R mal instalado não passe como pulado.
"""

from __future__ import annotations

import os
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from labiialex_pipeline.rscript import run_rscript

REPO_ROOT = Path(__file__).resolve().parents[1]
R_DIR = REPO_ROOT / "r"
SYNTH_DIR = REPO_ROOT / "tests" / "fixtures" / "synth"

#: Variável de ambiente que transforma o pulo por falta do R em falha.
REQUIRE_R_ENV = "AQS_EXIGIR_R"

#: Expressão que carrega os dois pacotes. Código 0 quando ambos existem.
R_PACKAGES_CHECK = "suppressMessages({library(ca); library(textometry)})"

#: Colunas que identificam a linha e precisam ser iguais nas duas saídas.
KEY_COLUMNS = {
    "afc_reference.R": ["eixo"],
    "specif_reference.R": ["forma", "parte"],
}

#: Tolerância de um dígito do arredondamento de cada script (8 casas no
#: autovalor, 4 na inércia e no escore), com folga para o erro de ponto
#: flutuante. Um valor na fronteira do arredondamento pode mudar um dígito
#: entre plataformas.
TOLERANCES = {"autovalor": 1.5e-8, "inercia_pct": 1.5e-4, "score": 1.5e-4}

#: Script do R, tabela de entrada e saída gravada, como no README da pasta.
CASES = [
    ("afc_reference.R", "table_classes_k3.csv", "afc_classes_k3_r.csv"),
    ("afc_reference.R", "table_uci.csv", "afc_uci_r.csv"),
    ("specif_reference.R", "table_tema.csv", "spec_tema_r.csv"),
    ("specif_reference.R", "table_uci.csv", "spec_uci_r.csv"),
]


def _read_output(path: Path) -> pd.DataFrame:
    """Lê uma saída dos scripts R sem converter formas como ``na`` em nulo."""
    return pd.read_csv(path, sep=";", encoding="utf-8", keep_default_na=False)


@pytest.fixture(scope="module")
def r_available() -> None:
    """Pula o módulo sem R, ou falha quando ``AQS_EXIGIR_R=1``."""
    proc = run_rscript("-e", R_PACKAGES_CHECK)
    if proc.returncode == 0:
        return
    reason = f"R, ca ou textometry indisponível: {proc.stderr.strip()}"
    if os.environ.get(REQUIRE_R_ENV) == "1":
        pytest.fail(reason)
    pytest.skip(reason)


@pytest.mark.parametrize(("script", "table_name", "recorded_name"), CASES)
def test_r_reference_matches_recorded_output(
    r_available: None,
    tmp_path: Path,
    script: str,
    table_name: str,
    recorded_name: str,
) -> None:
    # Arrange
    recorded = _read_output(SYNTH_DIR / recorded_name)
    out_path = tmp_path / recorded_name
    keys = KEY_COLUMNS[script]

    # Act
    proc = run_rscript(R_DIR / script, SYNTH_DIR / table_name, out_path)

    # Assert
    assert proc.returncode == 0, proc.stderr
    fresh = _read_output(out_path)
    assert list(fresh.columns) == list(recorded.columns)
    pd.testing.assert_frame_equal(fresh[keys], recorded[keys])
    for column in recorded.columns.difference(keys):
        diff = np.abs(fresh[column].to_numpy() - recorded[column].to_numpy())
        assert diff.max() <= TOLERANCES[column], (
            f"{recorded_name}, coluna {column}: diferença máxima {diff.max():.2e}"
        )
