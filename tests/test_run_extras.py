"""Testes do run_extras.py: n-gramas e YAKE sem resultado."""

from __future__ import annotations

from pathlib import Path

import pytest

import run_extras
from labiialex_pipeline.corpus import Uce


@pytest.mark.parametrize(("n", "name"), [(2, "bigramas"), (3, "trigramas")])
def test_do_ngrams_without_ngrams_writes_header(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, n: int, name: str,
) -> None:
    # Arrange: a única UCE tem uma forma ativa, menos que n
    uce = Uce(uci_id="ALI01", index=0, text="comida", active_lemmas=["comida"])
    monkeypatch.setattr(run_extras, "_segment", lambda ucis, processor, info: [uce])

    # Act
    run_extras.do_ngrams(tmp_path, tmp_path, None, [], {}, n)

    # Assert
    csv_path = tmp_path / f"{name}.csv"
    assert csv_path.read_text(encoding="utf-8").splitlines() == ["ngrama;frequencia"]


def test_do_yake_without_keyphrases_writes_header(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    # Arrange: o YAKE não acha candidato (a biblioteca fica fora do teste)
    monkeypatch.setattr(run_extras.extras, "yake_keyphrases",
                        lambda text, **kwargs: [])

    # Act
    run_extras.do_yake(tmp_path, tmp_path, None, [], {}, 3)

    # Assert
    csv_path = tmp_path / "yake_keyphrases.csv"
    assert csv_path.read_text(encoding="utf-8").splitlines() == [
        "expressao;score_yake",
    ]
