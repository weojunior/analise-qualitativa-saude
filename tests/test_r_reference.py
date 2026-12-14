# Requisitos: RNF-05
"""Testes que refazem as saídas do R gravadas em ``tests/fixtures/synth``.

Rodam o ``r/afc_reference.R`` (pacote ca) e o ``r/specif_reference.R`` (pacote
textometry) sobre as tabelas sintéticas e comparam o resultado com os CSVs
gravados. Os casos, a comparação e as tolerâncias vêm do
``labiialex_pipeline/preflight.py``, a mesma checagem que o ``run_all.py`` roda
antes de cada estudo. Sem o R ou sem os dois pacotes, os testes são pulados, e
a suíte segue sem R. Com ``AQS_EXIGIR_R=1``, que o workflow ``referencia-r.yml``
define, a falta do R vira falha, para que um R mal instalado não passe como
pulado.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from labiialex_pipeline import preflight
from labiialex_pipeline.preflight import ParityCase

#: Variável de ambiente que transforma o pulo por falta do R em falha.
REQUIRE_R_ENV = "AQS_EXIGIR_R"


@pytest.fixture(scope="module")
def r_available() -> None:
    """Pula o módulo sem R, ou falha quando ``AQS_EXIGIR_R=1``."""
    reason = preflight.missing_r_reason(preflight.query_r())
    if not reason:
        return
    reason = f"R, ca ou textometry indisponível: {reason}"
    if os.environ.get(REQUIRE_R_ENV) == "1":
        pytest.fail(reason)
    pytest.skip(reason)


@pytest.mark.parametrize("case", preflight.CASES, ids=lambda c: c.recorded)
def test_r_reference_matches_recorded_output(
    r_available: None, tmp_path: Path, case: ParityCase,
) -> None:
    """RNF-05 O R do computador refaz as saídas gravadas de ca e textometry."""
    # Act
    problems = preflight.check_case(case, tmp_path)

    # Assert
    assert problems == []
