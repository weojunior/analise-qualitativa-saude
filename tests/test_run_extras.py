# Requisitos: RNF-01
"""Testes do run_extras.py: n-gramas, YAKE, heatmap e nuvem de palavras."""

from __future__ import annotations

import sys
import types
from pathlib import Path
from random import Random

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


def _write_one_class_study(prepared: Path) -> None:
    """Grava o dtm.csv e o chd/chd_classes.csv de 6 UCEs numa classe só."""
    uce_ids = [f"ALI01__uce{i:04d}" for i in range(6)]
    (prepared / "dtm.csv").write_text(
        "uce_id;comida;nutricionista\n"
        + "".join(f"{u};1;{i % 2}\n" for i, u in enumerate(uce_ids)),
        encoding="utf-8")
    (prepared / "chd").mkdir()
    (prepared / "chd" / "chd_classes.csv").write_text(
        "uce_id;classe_py\n" + "".join(f"{u};1\n" for u in uce_ids),
        encoding="utf-8")


def test_do_heatmap_with_one_class_keeps_title_inside_figure(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    # Arrange: guarda a figura que o do_heatmap fecharia no fim
    _write_one_class_study(tmp_path)
    figures = []
    monkeypatch.setattr(run_extras.plt, "close", figures.append)

    # Act
    run_extras.do_heatmap(tmp_path, tmp_path, 30)

    # Assert
    fig = figures[0]
    title = fig.axes[0].title.get_window_extent(fig.canvas.get_renderer())
    assert title.x0 >= 0
    assert title.x1 <= fig.bbox.width


def _install_fake_wordcloud(monkeypatch: pytest.MonkeyPatch) -> None:
    """Põe um wordcloud falso em sys.modules.

    Como o original, sem ``random_state`` sorteia por um ``Random()`` novo e,
    com um inteiro, por ``Random(random_state)``. A imagem é o sorteio salvo.
    """
    fake = types.ModuleType("wordcloud")

    class WordCloud:
        def __init__(self, random_state: int | None = None, **kwargs: object) -> None:
            self.random_state = random_state

        def generate_from_frequencies(self, frequencies: dict[str, int]) -> WordCloud:
            rng = (Random(self.random_state) if isinstance(self.random_state, int)
                   else Random())
            self.layout = [rng.random() for _ in frequencies]
            return self

        def to_file(self, filename: str) -> None:
            Path(filename).write_text(repr(self.layout), encoding="utf-8")

    fake.WordCloud = WordCloud
    monkeypatch.setitem(sys.modules, "wordcloud", fake)


def test_do_wordcloud_repeats_same_image(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    """RNF-01 A nuvem de palavras se repete igual em duas chamadas."""
    # Arrange
    _install_fake_wordcloud(monkeypatch)
    (tmp_path / "forms.csv").write_text(
        "forme;frequencia\ncomida;9\nsonda;7\ncriança;5\n", encoding="utf-8")
    first_dir = tmp_path / "rodada1"
    second_dir = tmp_path / "rodada2"
    first_dir.mkdir()
    second_dir.mkdir()

    # Act
    run_extras.do_wordcloud(tmp_path, first_dir)
    run_extras.do_wordcloud(tmp_path, second_dir)

    # Assert
    first = (first_dir / "wordcloud.png").read_bytes()
    assert first == (second_dir / "wordcloud.png").read_bytes()
