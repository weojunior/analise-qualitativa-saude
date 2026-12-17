# Requisitos: RNF-06, RNF-08
"""Testes das exceções do pacote (labiialex_pipeline/errors.py).

Toda exceção esperada do pipeline herda de ``PipelineError``, para o ``main()``
de cada script capturar uma classe só e sair com mensagem em vez de traceback.
"""

from __future__ import annotations

import importlib
import sys
from pathlib import Path

import pytest

from labiialex_pipeline import errors
from labiialex_pipeline.errors import (
    ChdError,
    CorpusImportError,
    EmbeddingError,
    LabbeError,
    LexiqueError,
    ManifestoError,
    MatrixError,
    NgramaError,
    PastaPreparadaError,
    PipelineError,
    SimilitudeError,
)


def test_pipeline_error_inherits_from_exception() -> None:
    # Assert
    assert issubclass(PipelineError, Exception)


@pytest.mark.parametrize(
    "error_class",
    [CorpusImportError, LexiqueError, MatrixError, ChdError, LabbeError,
     ManifestoError, SimilitudeError, NgramaError, PastaPreparadaError,
     EmbeddingError],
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


def test_config_error_inherits_from_pipeline_error() -> None:
    """RNF-08 a ConfigError é capturada como PipelineError."""
    # Act
    config_error = errors.ConfigError

    # Assert
    assert issubclass(config_error, PipelineError)


def test_rscript_error_inherits_from_pipeline_error() -> None:
    # Act
    rscript_error = errors.RscriptError

    # Assert
    assert issubclass(rscript_error, PipelineError)


# -------------------------------------------- D17: main() de cada script


#: Script e argumentos obrigatórios da linha de comando, além de --prepared.
SCRIPTS_COM_PREPARED: list[tuple[str, list[str]]] = [
    ("run_afc_spec", []),
    ("run_chd", []),
    ("run_emotions", []),
    ("run_extras", ["--what", "ngrams"]),
    ("run_kwic", ["--query", "comida"]),
    ("run_labbe", []),
    ("run_lda", []),
    ("run_sentiment", []),
    ("run_simi", []),
]


@pytest.mark.parametrize(
    ("nome", "extras"), SCRIPTS_COM_PREPARED,
    ids=[nome for nome, _ in SCRIPTS_COM_PREPARED],
)
def test_main_of_each_script_prints_the_pipeline_error_and_returns_2(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str], nome: str, extras: list[str],
) -> None:
    """RNF-08 cada script sai com ERRO no stderr e código 2."""
    # Arrange
    script = importlib.import_module(nome)

    def _falhar(args: object) -> int:
        raise errors.ConfigError("arquivo de teste inválido")

    monkeypatch.setattr(script, "_executar", _falhar)
    monkeypatch.setattr(sys, "argv", [
        f"{nome}.py", "--prepared", str(tmp_path), *extras,
    ])

    # Act
    codigo = script.main()

    # Assert
    captured = capsys.readouterr()
    assert codigo == errors.EXIT_PIPELINE_ERROR == 2
    assert "ERRO: arquivo de teste inválido" in captured.err
    assert "Traceback" not in captured.err + captured.out
