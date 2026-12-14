# Requisitos: RNF-06
"""Testes das exceções do pacote (labiialex_pipeline/errors.py).

Toda exceção esperada do pipeline herda de ``PipelineError``, para o ``main()``
de cada script capturar uma classe só e sair com mensagem em vez de traceback.
"""

from __future__ import annotations

import pytest

from labiialex_pipeline import errors
from labiialex_pipeline.errors import (
    ChdError,
    CorpusImportError,
    LabbeError,
    LexiqueError,
    ManifestoError,
    MatrixError,
    PipelineError,
)


def test_pipeline_error_inherits_from_exception() -> None:
    # Assert
    assert issubclass(PipelineError, Exception)


@pytest.mark.parametrize(
    "error_class",
    [CorpusImportError, LexiqueError, MatrixError, ChdError, LabbeError,
     ManifestoError],
)
def test_error_classes_inherit_from_pipeline_error(
    error_class: type[Exception],
) -> None:
    """RNF-06 A ``ManifestoError`` e as demais herdam de ``PipelineError``."""
    # Assert
    assert issubclass(error_class, PipelineError)


def test_pipeline_error_is_caught_with_the_message_of_a_subclass() -> None:
    # Act
    with pytest.raises(PipelineError, match="sem léxico") as info:
        raise LexiqueError("sem léxico")

    # Assert
    assert isinstance(info.value, LexiqueError)


@pytest.mark.xfail(
    strict=True, raises=AttributeError,
    reason="D17: errors.py não tem classe de configuração inválida (ConfigError)",
)
def test_config_error_inherits_from_pipeline_error() -> None:
    # Act
    config_error = errors.ConfigError

    # Assert
    assert issubclass(config_error, PipelineError)


@pytest.mark.xfail(
    strict=True, raises=AttributeError,
    reason="D17: errors.py não tem classe de falha do R (RscriptError)",
)
def test_rscript_error_inherits_from_pipeline_error() -> None:
    # Act
    rscript_error = errors.RscriptError

    # Assert
    assert issubclass(rscript_error, PipelineError)
