"""Tipos de argumento das CLIs que recusam número fora do intervalo.

Usados como ``type=`` do ``argparse``. O valor inválido para a linha de
comando com a mensagem do ``argparse`` (nome da opção e código 2), antes de
qualquer etapa rodar.
"""

from __future__ import annotations

import argparse
import math


def positive_int(text: str) -> int:
    """Converte o texto num inteiro maior que zero.

    Args:
        text: Valor da opção, como veio da linha de comando.

    Returns:
        O inteiro.

    Raises:
        argparse.ArgumentTypeError: se o texto não é inteiro ou é menor que 1.
    """
    value = _to_int(text)
    if value < 1:
        raise argparse.ArgumentTypeError(
            f"deve ser um inteiro maior que zero: {text!r}"
        )
    return value


def non_negative_int(text: str) -> int:
    """Converte o texto num inteiro maior ou igual a zero.

    Args:
        text: Valor da opção, como veio da linha de comando.

    Returns:
        O inteiro.

    Raises:
        argparse.ArgumentTypeError: se o texto não é inteiro ou é negativo.
    """
    value = _to_int(text)
    if value < 0:
        raise argparse.ArgumentTypeError(
            f"deve ser um inteiro maior ou igual a zero: {text!r}"
        )
    return value


def finite_float(text: str) -> float:
    """Converte o texto num número real finito.

    Args:
        text: Valor da opção, como veio da linha de comando.

    Returns:
        O número.

    Raises:
        argparse.ArgumentTypeError: se o texto não é número, é NaN ou infinito.
    """
    try:
        value = float(text)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"não é um número: {text!r}") from exc
    if not math.isfinite(value):
        raise argparse.ArgumentTypeError(f"deve ser um número finito: {text!r}")
    return value


def _to_int(text: str) -> int:
    """Converte o texto em inteiro ou levanta o erro de tipo do argparse."""
    try:
        return int(text)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"não é um inteiro: {text!r}") from exc
