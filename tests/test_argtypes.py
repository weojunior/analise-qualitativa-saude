# Requisitos: RNF-06, RNF-08
"""Testes dos tipos de argumento das CLIs (labiialex_pipeline/argtypes.py)."""

from __future__ import annotations

import argparse

import pytest

from labiialex_pipeline.argtypes import finite_float, non_negative_int, positive_int


@pytest.mark.parametrize(("text", "expected"), [("1", 1), ("40", 40)])
def test_positive_int_accepts_an_integer_from_one(text: str, expected: int) -> None:
    # Act / Assert
    assert positive_int(text) == expected


@pytest.mark.parametrize("text", ["0", "-5", "dois", "1.5"])
def test_positive_int_rejects_zero_negative_and_non_integer(text: str) -> None:
    """RNF-08 zero, negativo e texto não passam."""
    # Act / Assert
    with pytest.raises(argparse.ArgumentTypeError, match=repr(text)):
        positive_int(text)


@pytest.mark.parametrize(("text", "expected"), [("0", 0), ("6", 6)])
def test_non_negative_int_accepts_zero_and_up(text: str, expected: int) -> None:
    # Act / Assert
    assert non_negative_int(text) == expected


@pytest.mark.parametrize("text", ["-1", "seis"])
def test_non_negative_int_rejects_negative_and_non_integer(text: str) -> None:
    """RNF-08 negativo e texto não passam."""
    # Act / Assert
    with pytest.raises(argparse.ArgumentTypeError, match=repr(text)):
        non_negative_int(text)


def test_positive_int_as_argparse_type_stops_with_the_option_name(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """RNF-08 o argparse para com o nome da opção e código 2."""
    # Arrange
    parser = argparse.ArgumentParser()
    parser.add_argument("--uce-size", type=positive_int)

    # Act
    with pytest.raises(SystemExit) as stop:
        parser.parse_args(["--uce-size", "0"])

    # Assert
    assert stop.value.code == 2
    assert "--uce-size" in capsys.readouterr().err


@pytest.mark.parametrize(("text", "expected"),
                         [("0.5", 0.5), ("-2", -2.0), ("3", 3.0), ("1e-3", 0.001)])
def test_finite_float_accepts_any_finite_number(text: str, expected: float) -> None:
    # Act / Assert
    assert finite_float(text) == expected


@pytest.mark.parametrize("text", ["nan", "inf", "-inf", "meio", ""])
def test_finite_float_rejects_non_finite_and_non_number(text: str) -> None:
    """RNF-08 NaN, infinito e texto não passam."""
    # Act / Assert
    with pytest.raises(argparse.ArgumentTypeError, match=repr(text)):
        finite_float(text)
