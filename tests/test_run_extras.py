# Requisitos: RNF-01, RNF-08, RN-17, RN-25, RN-27, RN-28, RN-29, RN-31, RN-32, RN-33,
# RN-34, RN-35, RN-36, RN-38, RN-39, RN-54
"""Testes do run_extras.py: n-gramas, YAKE, heatmap e nuvem de palavras."""

from __future__ import annotations

import csv
import io
import inspect
import json
import re
import shutil
import sys
import types
import unicodedata
from collections.abc import Callable, Iterator
from html.parser import HTMLParser
from pathlib import Path
from random import Random

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import pytest
from matplotlib.figure import Figure
from matplotlib.text import Text

import run_extras
from labiialex_pipeline import figuras, lda_mapa, mapa_tematico
from labiialex_pipeline.corpus import Uce
from labiialex_pipeline.errors import ChdError
from labiialex_pipeline.preprocess import PreprocessConfig

#: Guarda o ``plt.close`` verdadeiro, para fechar as figuras capturadas.
_REAL_CLOSE = plt.close


@pytest.mark.parametrize(("n", "name"), [(2, "bigramas"), (3, "trigramas")])
def test_do_ngrams_without_ngrams_writes_header(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, n: int, name: str,
) -> None:
    # Arrange: a única UCE tem uma forma ativa, menos que n
    uce = Uce(uci_id="ALI01", index=0, text="comida", active_lemmas=["comida"])
    monkeypatch.setattr(run_extras, "_segment", lambda ucis, processor, info: [uce])

    # Act
    run_extras.do_ngrams(tmp_path, tmp_path, None, [], {}, n, [])

    # Assert
    csv_path = tmp_path / f"{name}.csv"
    assert csv_path.read_text(encoding="utf-8").splitlines() == ["ngrama;frequencia"]


def test_do_ngrams_ties_are_alphabetical_not_in_the_order_of_the_text(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    """RN-54 Na ordem do texto, os n-gramas de uma vez só remontam a fala."""
    # Arrange: "sonda dor" sai duas vezes, os outros uma
    lemas = ["sonda", "dor", "comida", "ânimo", "sonda", "dor"]
    uce = Uce(uci_id="ALI01", index=0, text="", active_lemmas=lemas)
    monkeypatch.setattr(run_extras, "_segment", lambda ucis, processor, info: [uce])

    # Act
    run_extras.do_ngrams(tmp_path, tmp_path, None, [], {}, 2, [])

    # Assert
    linhas = (tmp_path / "bigramas.csv").read_text(encoding="utf-8").splitlines()
    assert linhas == ["ngrama;frequencia", "sonda dor;2", "ânimo sonda;1",
                      "comida ânimo;1", "dor comida;1"]


def test_do_ngrams_cut_does_not_depend_on_the_order_of_the_text(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    """RN-54 No corte de 200, ficam os mesmos em qualquer ordem do corpus."""
    # Arrange: 300 bigramas de uma vez só, em duas ordens de documento
    uces = [Uce(uci_id="ALI01", index=i, text="",
                active_lemmas=[f"a{i:03d}", f"b{i:03d}"]) for i in range(300)]
    lidos = []
    for ordem in (uces, uces[::-1]):
        monkeypatch.setattr(run_extras, "_segment", lambda *_, o=ordem: o)

        # Act
        run_extras.do_ngrams(tmp_path, tmp_path, None, [], {}, 2, [])
        lidos.append((tmp_path / "bigramas.csv").read_text(encoding="utf-8"))

    # Assert
    assert lidos[0] == lidos[1]
    assert lidos[0].count("\n") == run_extras.LIMITE_DE_NGRAMAS + 1


def test_do_yake_without_keyphrases_writes_header(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    # Arrange: o YAKE não acha candidato (a biblioteca fica fora do teste)
    monkeypatch.setattr(run_extras.extras, "yake_keyphrases",
                        lambda text, **kwargs: [])

    # Act
    run_extras.do_yake(tmp_path, tmp_path, None, [], {}, 3, [])

    # Assert
    csv_path = tmp_path / "yake_keyphrases.csv"
    assert csv_path.read_text(encoding="utf-8").splitlines() == [
        "expressao;score_yake",
    ]


def _gravar_meta_da_chd(
    prepared: Path, uce_ids: list[str], n_formas: int,
) -> None:
    """Grava o que a conferência da CHD lê além do dtm e das classes."""
    (prepared / "uce_meta.csv").write_text(
        "uce_id\n" + "".join(f"{u}\n" for u in uce_ids), encoding="utf-8")
    (prepared / "chd" / "comparison.json").write_text(
        json.dumps({"n_forms": n_formas}), encoding="utf-8")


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
    _gravar_meta_da_chd(prepared, uce_ids, n_formas=2)


def test_do_heatmap_with_one_class_keeps_every_text_inside_figure(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    # Arrange: guarda a figura que o do_heatmap fecharia no fim
    _write_one_class_study(tmp_path)
    figures = []
    monkeypatch.setattr(figuras.plt, "close", figures.append)

    # Act
    run_extras.do_heatmap(tmp_path, tmp_path, 30)

    # Assert
    fig = figures[0]
    fig.canvas.draw()
    texts = [fig._supxlabel, *fig.axes[0].get_xticklabels(),
             *fig.axes[0].get_yticklabels()]
    boxes = [t.get_window_extent() for t in texts]
    _REAL_CLOSE(fig)
    assert all(b.x0 >= 0 and b.x1 <= fig.bbox.width for b in boxes)
    assert not boxes[0].overlaps(boxes[-1])


def _por_no_lugar(frequencias: dict[str, float]) -> list[tuple]:
    """``layout_`` como o do ``wordcloud``: palavra, corpo, lugar, sentido e cor."""
    return [(par, 20, (0, 0), None, run_extras.figuras.COR_PRINCIPAL)
            for par in frequencias.items()]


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
            self.layout_ = _por_no_lugar(frequencies)
            return self

        def to_image(self) -> np.ndarray:
            tons = np.array([int(255 * sorteio) for sorteio in self.layout], np.uint8)
            return np.tile(tons[None, :, None], (400, 400, 3))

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


# ------------------------------------------------- heatmap com duas classes


@pytest.fixture
def figures(monkeypatch: pytest.MonkeyPatch) -> Iterator[list[Figure]]:
    """Guarda as figuras que o ``do_heatmap`` fecharia no fim."""
    caught: list[Figure] = []
    monkeypatch.setattr(figuras.plt, "close", caught.append)
    yield caught
    for fig in caught:
        _REAL_CLOSE(fig)


def _write_study(
    prepared: Path, forms: list[str], rows: list[tuple[list[int], int]],
) -> None:
    """Grava o dtm.csv e o chd/chd_classes.csv de um estudo mínimo.

    Args:
        prepared: pasta preparada.
        forms: formas, na ordem das colunas do dtm.csv.
        rows: presença de cada forma e classe de cada UCE.
    """
    uce_ids = [f"ALI01__uce{i:04d}" for i in range(len(rows))]
    (prepared / "dtm.csv").write_text(
        "uce_id;" + ";".join(forms) + "\n"
        + "".join(f"{u};" + ";".join(map(str, present)) + "\n"
                  for u, (present, _) in zip(uce_ids, rows)),
        encoding="utf-8")
    (prepared / "chd").mkdir()
    (prepared / "chd" / "chd_classes.csv").write_text(
        "uce_id;classe_py\n"
        + "".join(f"{u};{cls}\n" for u, (_, cls) in zip(uce_ids, rows)),
        encoding="utf-8")
    _gravar_meta_da_chd(prepared, uce_ids, n_formas=len(forms))


def test_do_heatmap_with_two_classes_shows_the_share_of_uces_per_class(
    tmp_path: Path, figures: list[Figure],
) -> None:
    # Arrange: "comida" em todas as UCEs, "sonda" só em 2 das 3 da classe 2
    _write_study(tmp_path, ["comida", "sonda"], [
        ([1, 0], 1), ([1, 0], 1), ([1, 1], 2), ([1, 1], 2), ([1, 0], 2),
    ])

    # Act
    run_extras.do_heatmap(tmp_path, tmp_path, 30)

    # Assert
    ax = figures[0].axes[0]
    assert [t.get_text() for t in ax.get_xticklabels()] == [
        "Classe 1\n(n = 2)", "Classe 2\n(n = 3)"]
    assert [t.get_text() for t in ax.get_yticklabels()] == ["comida", "sonda"]
    assert np.asarray(ax.collections[0].get_array()).ravel() == pytest.approx(
        np.array([1.0, 1.0, 0.0, 2 / 3]))
    assert (tmp_path / "heatmap_forms_classes.png").is_file()
    assert (tmp_path / "heatmap_forms_classes.csv").read_text(encoding="utf-8") == (
        "forma;classe;proporcao\ncomida;1;1.000000\ncomida;2;1.000000\n"
        "sonda;1;0.000000\nsonda;2;0.666667\n")


@pytest.mark.parametrize(("alvo", "nome", "ficam"), [
    ("extras", "form_class_proportions", True), ("Figure", "savefig", False)])
def test_do_heatmap_that_stops_keeps_or_removes_the_whole_previous_run(
    tmp_path: Path, figures: list[Figure], monkeypatch: pytest.MonkeyPatch,
    alvo: str, nome: str, ficam: bool,
) -> None:
    """RN-01 A parada antes da gravação mantém tudo, e na gravação não deixa nada."""
    # Arrange
    _write_study(tmp_path, ["comida", "sonda"], [([1, 0], 1), ([1, 1], 2)])
    run_extras.do_heatmap(tmp_path, tmp_path, 30)
    manifesto = tmp_path / "manifesto_extras_heatmap.json"
    manifesto.write_text("{}", encoding="utf-8")

    def falhar(*args: object, **kwargs: object) -> None:
        raise ChdError("falha simulada")

    monkeypatch.setattr({"extras": run_extras.extras, "Figure": Figure}[alvo],
                        nome, falhar)

    # Act
    with pytest.raises(ChdError):
        run_extras.do_heatmap(tmp_path, tmp_path, 30)

    # Assert
    assert len(list(tmp_path.glob("heatmap_forms_classes.*"))) == (2 if ficam else 0)
    assert manifesto.exists() is ficam


def test_do_heatmap_without_the_chd_raises_and_writes_nothing(
    tmp_path: Path,
) -> None:
    # Act
    with pytest.raises(ChdError, match="run_chd.py"):
        run_extras.do_heatmap(tmp_path, tmp_path, 30)

    # Assert
    assert not (tmp_path / "heatmap_forms_classes.png").exists()


def test_ordenar_por_classe_groups_the_forms_by_their_strongest_class() -> None:
    """RN-26 Primeiro as formas da classe 1, da maior proporção à menor."""
    # Arrange: a última empata entre as classes e fica com a primeira
    proporcoes = np.array([[0.1, 0.9], [0.5, 0.2], [0.8, 0.0], [0.3, 0.3]])

    # Act / Assert
    assert run_extras.ordenar_por_classe(proporcoes) == [2, 1, 3, 0]


def test_desenhar_heatmap_with_100_forms_draws_80_and_says_so(
    tmp_path: Path, figures: list[Figure],
) -> None:
    """RN-26 A figura para em 80 formas, com o critério na nota."""
    # Arrange
    proporcoes = np.random.default_rng(0).random((100, 12))

    # Act
    run_extras._desenhar_heatmap(
        proporcoes, [f"forma_{i}" for i in range(100)], np.arange(13),
        tmp_path / "h.png")

    # Assert
    fig = figures[0]
    assert len(fig.axes[0].get_yticklabels()) == 80
    assert "80 de 100 palavras" in fig.get_supxlabel().replace("\n", " ")
    assert fig.get_size_inches()[1] <= figuras.ALTURA_MAXIMA


def _nota(fig: Figure) -> str:
    return " ".join(fig.get_supxlabel().split())


def test_do_heatmap_says_how_many_forms_and_the_criterion(
    tmp_path: Path, figures: list[Figure],
) -> None:
    """RN-17 A nota diz o corte e que a palavra característica pode faltar."""
    # Arrange
    _write_study(tmp_path, ["comida", "sonda", "rara"], [
        ([1, 1, 0], 1), ([1, 1, 0], 1), ([1, 0, 1], 2), ([1, 1, 0], 2)])

    # Act
    run_extras.do_heatmap(tmp_path, tmp_path, 2)
    run_extras.do_heatmap(tmp_path, tmp_path, 3)

    # Assert
    corte, inteira = map(_nota, figures)
    assert "2 de 3 palavras, as presentes em mais trechos do corpus" in corte
    assert "A palavra característica de uma classe pode não estar aqui." in corte
    assert " de 3 palavras" not in inteira and "UCE" not in inteira


def test_desenhar_heatmap_says_the_two_cuts(
    tmp_path: Path, figures: list[Figure],
) -> None:
    """RN-17 Com mais de 80 linhas, a nota diz os dois critérios."""
    # Act
    run_extras._desenhar_heatmap(
        np.random.default_rng(0).random((100, 3)), [f"f{i}" for i in range(100)],
        np.arange(4), tmp_path / "h.png", total=133)

    # Assert
    assert ("80 de 133 palavras. Das 100 presentes em mais trechos do corpus, "
            "ficaram as de maior proporção em alguma classe.") in _nota(figures[0])


@pytest.mark.parametrize("n_classes", [2, 12, 20])
def test_desenhar_heatmap_keeps_the_class_names_readable(
    tmp_path: Path, figures: list[Figure], n_classes: int,
) -> None:
    """RF-06 O nome da coluna não passa da menor letra nem cobre o vizinho."""
    # Act
    run_extras._desenhar_heatmap(
        np.random.default_rng(0).random((30, n_classes)),
        [f"forma_{i}" for i in range(30)], np.arange(n_classes + 1) * 11,
        tmp_path / "h.png")

    # Assert
    fig = figures[0]
    fig.canvas.draw()
    nomes = fig.axes[0].get_xticklabels()
    caixas = [n.get_window_extent() for n in nomes]
    assert all(n.get_fontsize() >= figuras.CORPO_MINIMO for n in nomes)
    assert not any(a.overlaps(b) for a, b in zip(caixas, caixas[1:]))


def test_the_smallest_cloud_letter_is_the_smallest_of_the_figures() -> None:
    """RF-06 A menor letra da nuvem, no papel, não é menor que a das figuras."""
    no_papel = (run_extras.MENOR_LETRA_DA_NUVEM * run_extras.ESCALA_DA_NUVEM
                * 72 / figuras.DPI)
    assert no_papel >= figuras.CORPO_MINIMO


def test_do_ngram_net_says_the_tie_at_the_cut(
    uces_ngramas: list[Uce], tmp_path: Path, figures: list[Figure],
) -> None:
    """RN-25 Quando o próximo n-grama tem o mesmo valor, a nota diz o empate."""
    # Act
    run_extras.do_ngram_net(tmp_path, tmp_path, None, [], {}, 2, "frequencia", 200, 1)
    linhas = _ler_csv(tmp_path / "ngram_net_n2_frequencia.csv")[1:]
    valores = [linha[3] for linha in linhas]
    empate = next(i for i in range(1, len(valores)) if valores[i] == valores[i - 1])
    degrau = next(i for i in range(1, len(valores)) if valores[i] != valores[i - 1])
    for top in (empate, degrau):
        run_extras.do_ngram_net(
            tmp_path, tmp_path, None, [], {}, 2, "frequencia", top, 1)

    # Assert
    dito = ["Empate no corte" in _nota(fig) for fig in figures]
    assert dito == [False, True, False]


# --------------------------------------------------- mapas de círculos


def _ponto(topico: int, x: float) -> lda_mapa.PontoDoMapa:
    return lda_mapa.PontoDoMapa(topico, x, 0.0, 0.4, "casa, dia")


def test_mapa_topicos_marks_the_unused_topic(
    tmp_path: Path, figures: list[Figure],
) -> None:
    """RN-35 O tópico vazio não mostra palavra como se fosse dele."""
    # Act
    run_extras._desenhar_mapa_topicos(
        lda_mapa.MapaDeTopicos((_ponto(1, 0.0), _ponto(2, 0.5)), ()),
        tmp_path / "m.png", {2})

    # Assert
    textos = [t.get_text() for t in figures[0].axes[0].texts]
    assert textos == ["1. casa, dia", "2. sem uso"]
    assert "Sem uso: nenhuma palavra chega a uma ocorrência" in _nota(figures[0])


@pytest.mark.parametrize(("conteudo", "vazios"), [
    ("topico;rank;forma;peso\n1;1;a;9\n2;1;b;0.3\n", {2}), (None, set()),
    ("topico;peso\n1;texto\n", set())])
def test_topicos_sem_uso_reads_the_words_of_the_lda(
    tmp_path: Path, conteudo: str | None, vazios: set[int],
) -> None:
    """RN-35 Sem a tabela das palavras, nenhum tópico é marcado."""
    # Arrange
    if conteudo:
        (tmp_path / "lda").mkdir()
        (tmp_path / "lda" / "lda_topics_py.csv").write_text(conteudo, "utf-8")

    # Act / Assert
    assert run_extras._ler_topicos_sem_uso(tmp_path) == vazios


def _mapa_tematico(
    *medidas: tuple[float, float],
) -> mapa_tematico.MapaTematico:
    comunidades = tuple(mapa_tematico.Comunidade(
        i, (f"a{i}", f"b{i}"), c, d, mapa_tematico.MOTOR, (f"a{i}", f"b{i}"))
        for i, (c, d) in enumerate(medidas, 1))
    return mapa_tematico.MapaTematico(
        9, 9, 9, (), (), comunidades,
        float(np.median([c for c, _ in medidas])),
        float(np.median([d for _, d in medidas])))


@pytest.mark.parametrize(("medidas", "igual", "eixo"), [
    ([(0, 3), (0, 9), (0, 5)], "a mesma centralidade", "densidade (coesão do tema)"),
    ([(4, 2), (1, 2)], "a mesma densidade",
     "centralidade (ligação com os outros temas)"),
    ([(4, 2), (4, 2)], "a mesma centralidade e a mesma densidade",
     "palavras do tema")])
def test_mapa_tematico_without_separation_has_no_quadrant(
    tmp_path: Path, figures: list[Figure], medidas: list[tuple[float, float]],
    igual: str, eixo: str,
) -> None:
    """RN-36 Com todos iguais num eixo, uma barra por tema e nenhum quadrante."""
    # Act
    run_extras._desenhar_mapa_tematico(_mapa_tematico(*medidas), tmp_path / "m.png")

    # Assert
    ax = figures[0].axes[0]
    textos = " ".join(t.get_text() for t in figures[0].findobj(Text))
    assert ax.get_xlabel() == eixo
    assert len(ax.patches) == len(medidas)
    dito = re.sub(r" \([0-9,]+\)", "", _nota(figures[0]))
    assert f"Todos os temas têm {igual}." in dito
    assert not any(nome in textos for nome, *_ in run_extras.CANTOS_DO_TEMATICO)


def test_mapa_tematico_keeps_the_label_off_the_circle(
    tmp_path: Path, figures: list[Figure],
) -> None:
    """RN-36 Tirar marcas do eixo não anda com o círculo para cima do nome."""
    # Act: medidas de um caso em que as marcas de fora esticavam o eixo
    run_extras._desenhar_mapa_tematico(
        _mapa_tematico((167, 259), (90.5, 295), (76, 287.7)), tmp_path / "m.png")

    # Assert
    ax = figures[0].axes[0]
    figures[0].canvas.draw()
    circulos = ax.collections[0]
    centros = ax.transData.transform(circulos.get_offsets())
    raios = np.sqrt(circulos.get_sizes()) / 2 * figures[0].dpi / 72
    nomes = [t for t in ax.texts if t.get_text()[0].isdigit()]
    for nome in nomes:
        caixa = nome.get_window_extent()
        for (x, y), raio in zip(centros, raios):
            perto = (np.clip(x, caixa.x0, caixa.x1), np.clip(y, caixa.y0, caixa.y1))
            assert np.hypot(perto[0] - x, perto[1] - y) >= raio


@pytest.mark.parametrize("n_temas", [3, 4, 5])
def test_mapa_tematico_table_and_figure_agree_on_the_median(
    tmp_path: Path, figures: list[Figure], n_temas: int,
) -> None:
    """RN-36 Os temas sem quadrante na tabela são os que a figura cita na nota."""
    # Arrange: o tema i tem densidade i, e cada um se liga ao primeiro
    nos = [(f"{letra}{i}", 9) for i in range(1, n_temas + 1) for letra in "ab"]
    arestas = [mapa_tematico.Aresta(f"a{i}", f"b{i}", 3, i / 10)
               for i in range(1, n_temas + 1)]
    arestas += [mapa_tematico.Aresta("a1", f"a{i}", 2, i / 100)
                for i in range(2, n_temas + 1)]
    medidas = mapa_tematico.medir_comunidades(
        nos, arestas, {forma: int(forma[1:]) for forma, _ in nos})
    mapa = mapa_tematico.MapaTematico(
        9, 9, 9, (), (), medidas.comunidades, medidas.mediana_centralidade,
        medidas.mediana_densidade)

    # Act
    run_extras._desenhar_mapa_tematico(mapa, tmp_path / "m.png")
    tabela = csv.DictReader(
        io.StringIO(mapa_tematico.texto_das_comunidades(mapa)), delimiter=";")

    # Assert
    achado = re.search(r"sem quadrante: temas? ([^.]+)", _nota(figures[0]))
    na_figura = re.findall(r"\d+", achado[1]) if achado else []
    assert [linha["comunidade"] for linha in tabela
            if linha["quadrante"] == mapa_tematico.SEM_QUADRANTE] == na_figura
    assert bool(na_figura) == bool(n_temas % 2)


def test_mapa_tematico_names_the_themes_on_the_median(
    tmp_path: Path, figures: list[Figure],
) -> None:
    """RN-36 O tema na linha sai na nota, e o eixo não tem número negativo."""
    # Act
    run_extras._desenhar_mapa_tematico(
        _mapa_tematico((0, 9), (4, 5), (9, 1)), tmp_path / "m.png")

    # Assert
    ax = figures[0].axes[0]
    assert "Na linha tracejada, sem quadrante: tema 2." in _nota(figures[0])
    assert min([*ax.get_xticks(), *ax.get_yticks()]) >= 0
    assert len(ax.get_xticks()) >= 2
    assert mapa_tematico.MOTOR in [t.get_text() for t in ax.texts]


@pytest.mark.parametrize("proporcional", [True, False])
@pytest.mark.parametrize("pontos", [
    [(0.0, 0.0)], [(0.0, 5.0), (0.0, 9.0)], [(1.0, -2.0), (4.0, 7.0), (0.0, 0.0)]])
def test_limites_do_mapa_leave_room_around_every_circle(
    pontos: list[tuple[float, float]], proporcional: bool,
) -> None:
    """RN-35 Todo centro fica a pelo menos a margem da borda do gráfico."""
    # Arrange
    tamanho, margem = np.array([400.0, 300.0]), 40.0

    # Act
    limites = run_extras.limites_do_mapa(
        np.array(pontos), tamanho, margem, proporcional)

    # Assert
    escala = tamanho / (limites[:, 1] - limites[:, 0])
    em_pontos = (np.array(pontos) - limites[:, 0]) * escala
    assert (em_pontos >= margem - 1e-6).all()
    assert (em_pontos <= tamanho - margem + 1e-6).all()
    assert not proporcional or escala[0] == pytest.approx(escala[1])


@pytest.mark.parametrize("n", [1, 5, 25])
def test_por_circulos_names_or_numbers_every_circle(
    tmp_path: Path, figures: list[Figure], n: int,
) -> None:
    """RN-35 Nenhum círculo fica sem nome nem número, nem o de proporção zero."""
    # Arrange: todos no mesmo lugar, o caso mais apertado
    numeros = [str(i + 1) for i in range(n)]
    with figuras.estilo():
        fig, ax = figuras.nova(altura=run_extras.ALTURA_DO_MAPA)

        # Act
        run_extras._por_circulos(
            fig, ax, np.zeros((n, 2)), [0.0, *[1.0] * (n - 1)],
            [f"{i}. $palavra$ comprida, outra palavra comprida, mais uma"
             for i in numeros], numeros, "Nota.")
        figuras.salvar(fig, tmp_path / "m.png")

    # Assert
    textos = [t.get_text().split(".")[0] for t in ax.texts]
    raio = np.sqrt(ax.collections[0].get_sizes()).min() / 2
    assert sorted(textos, key=int) == numeros
    assert raio == pytest.approx(run_extras.RAIOS_DO_MAPA[0])


# ------------------------------------------------------- main() do wordtree


def test_main_wordtree_without_query_returns_2(
    preparada: Path, rodar: Callable[..., int],
    capsys: pytest.CaptureFixture[str],
) -> None:
    # Act
    code = rodar(run_extras, "--prepared", str(preparada), "--what", "wordtree")

    # Assert
    erro = capsys.readouterr().err
    assert code == 2
    assert erro.startswith("ERRO: ")
    assert "--query" in erro
    assert not (preparada / "extras").exists()


def test_main_wordtree_writes_the_tree_named_after_query_and_direction(
    preparada: Path, rodar: Callable[..., int],
) -> None:
    # Act
    code = rodar(run_extras, "--prepared", str(preparada), "--what", "wordtree",
                 "--query", "comida", "--direction", "left")

    # Assert
    tree = preparada / "extras" / "wordtree_comida_left.txt"
    assert code == 0
    assert tree.read_text(encoding="utf-8").startswith("[comida] (")


# ------------------------------------------------ D14: nome do arquivo da árvore


def test_main_wordtree_names_the_file_after_the_query_in_nfc(
    preparada: Path, rodar: Callable[..., int],
) -> None:
    # Arrange: a consulta chega em NFD
    query = unicodedata.normalize("NFD", "alimentação")

    # Act
    rodar(run_extras, "--prepared", str(preparada), "--what", "wordtree",
          "--query", query)

    # Assert
    files = (preparada / "extras").glob("wordtree_*.txt")
    assert {unicodedata.normalize("NFC", p.name) for p in files} == {
        "wordtree_alimentação_both.txt",
    }


# -------------------------------------------- D18: argumento inválido na CLI


@pytest.mark.parametrize(
    ("args", "option"),
    [
        (["--what", "ngrams", "--n", "0"], "--n"),
        (["--what", "ngrams", "--n", "-1"], "--n"),
        (["--what", "wordtree", "--query", "comida", "--depth", "-1"], "--depth"),
    ],
    ids=["n-zero", "n-negativo", "depth-negativo"],
)
def test_main_with_invalid_number_stops_at_argparse(
    preparada: Path, rodar: Callable[..., int],
    capsys: pytest.CaptureFixture[str], args: list[str], option: str,
) -> None:
    """RNF-08 --n e --depth inválidos param no argparse."""
    # Act
    with pytest.raises(SystemExit) as stop:
        rodar(run_extras, "--prepared", str(preparada), *args)

    # Assert
    assert stop.value.code == 2
    assert option in capsys.readouterr().err


# ------------------------------------------------- D20: empate no heatmap


def test_do_heatmap_breaks_a_tie_by_the_form_alphabetically(
    tmp_path: Path, figures: list[Figure],
) -> None:
    """RN-17 O heatmap decide o empate pela forma em ordem alfabética."""
    # Arrange: as quatro formas aparecem em duas UCEs cada uma, e as colunas
    # ficam numa ordem em que nem o índice crescente nem o decrescente dá a, b
    _write_study(tmp_path, ["c", "a", "d", "b"], [
        ([1, 0, 0, 0], 1), ([1, 0, 0, 0], 1), ([0, 1, 0, 0], 1), ([0, 1, 0, 0], 1),
        ([0, 0, 1, 0], 2), ([0, 0, 1, 0], 2), ([0, 0, 0, 1], 2), ([0, 0, 0, 1], 2),
    ])

    # Act
    run_extras.do_heatmap(tmp_path, tmp_path, 2)

    # Assert
    labels = [t.get_text() for t in figures[0].axes[0].get_yticklabels()]
    assert labels == ["a", "b"]


# --------------------------------------------- D21: nome do parâmetro do dicionário


@pytest.mark.parametrize("function", ["do_ngrams", "do_wordtree"])
def test_do_functions_name_the_preprocessor_parameter_processor(
    function: str,
) -> None:
    # Act
    parameters = inspect.signature(getattr(run_extras, function)).parameters

    # Assert
    assert "processor" in parameters
    assert "lexique" not in parameters


# ------------------------------------------- B3-5: rede de n-gramas (RN-25)

#: Sequências sintéticas do fixture da associação de n-gramas.
FIXTURE_NGRAMAS = (Path(__file__).resolve().parent / "fixtures" / "ngramas"
                   / "entrada_formas.csv")


def _uces_do_fixture() -> list[Uce]:
    """UCEs com as formas do fixture como lemas ativos, na ordem do texto."""
    linhas = FIXTURE_NGRAMAS.read_text(encoding="utf-8").splitlines()[1:]
    por_uce: dict[str, list[tuple[int, str]]] = {}
    for linha in linhas:
        uce, posicao, forma = linha.split(";")
        por_uce.setdefault(uce, []).append((int(posicao), forma))
    return [Uce(uci_id="SIN01", index=i, text="",
                active_lemmas=[forma for _, forma in sorted(formas)])
            for i, (_, formas) in enumerate(sorted(por_uce.items()))]


@pytest.fixture
def uces_ngramas(monkeypatch: pytest.MonkeyPatch) -> list[Uce]:
    """Troca a segmentação pelas UCEs do fixture de n-gramas."""
    uces = _uces_do_fixture()
    monkeypatch.setattr(run_extras, "_segment", lambda ucis, processor, info: uces)
    return uces


def _ler_csv(path: Path) -> list[list[str]]:
    """Linhas do CSV separadas por ponto e vírgula, com o cabeçalho."""
    return [linha.split(";")
            for linha in path.read_text(encoding="utf-8").splitlines()]


def test_do_ngram_net_writes_csv_and_png_with_own_names(
    uces_ngramas: list[Uce], tmp_path: Path,
) -> None:
    """RN-25 CSV com n-grama, frequência e índice, e PNG da rede, em extras/."""
    # Act
    run_extras.do_ngram_net(tmp_path, tmp_path, None, [], {}, 2, "pmi", 5, 2)

    # Assert
    linhas = _ler_csv(tmp_path / "ngram_net_n2_pmi.csv")
    assert linhas[0] == ["ngrama", "frequencia", "indice", "valor"]
    assert len(linhas) == 6
    assert {linha[2] for linha in linhas[1:]} == {"pmi"}
    assert all(int(linha[1]) >= 2 for linha in linhas[1:])
    valores = [float(linha[3]) for linha in linhas[1:]]
    assert valores == sorted(valores, reverse=True)
    assert (tmp_path / "ngram_net_n2_pmi.png").read_bytes().startswith(b"\x89PNG")
    assert not (tmp_path / "bigramas.csv").exists()


@pytest.mark.parametrize("n", [2, 3])
def test_do_ngram_net_frequencies_equal_do_ngrams_counts(
    uces_ngramas: list[Uce], tmp_path: Path, n: int,
) -> None:
    """RN-25 A frequência da rede é a mesma contagem do ``--what ngrams``."""
    # Act
    run_extras.do_ngrams(tmp_path, tmp_path, None, [], {}, n, [])
    run_extras.do_ngram_net(tmp_path, tmp_path, None, [], {}, n,
                            "frequencia", 200, 1)

    # Assert
    nome = {2: "bigramas", 3: "trigramas"}[n]
    contagem = {linha[0]: linha[1]
                for linha in _ler_csv(tmp_path / f"{nome}.csv")[1:]}
    rede = {linha[0]: linha[1]
            for linha in _ler_csv(tmp_path / f"ngram_net_n{n}_frequencia.csv")[1:]}
    assert rede == contagem


def test_do_ngram_net_repeats_same_bytes(
    uces_ngramas: list[Uce], tmp_path: Path,
) -> None:
    """RNF-01 Duas rodadas gravam o mesmo CSV e o mesmo PNG."""
    # Arrange
    primeira, segunda = tmp_path / "r1", tmp_path / "r2"
    primeira.mkdir()
    segunda.mkdir()

    # Act
    for pasta in (primeira, segunda):
        run_extras.do_ngram_net(tmp_path, pasta, None, [], {}, 3, "pmi", 10, 2)

    # Assert
    for nome in ("ngram_net_n3_pmi.csv", "ngram_net_n3_pmi.png"):
        assert (primeira / nome).read_bytes() == (segunda / nome).read_bytes()


def test_do_ngram_net_without_ngrams_writes_header_and_no_png(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """RN-25 Sem n-grama na frequência mínima: só o cabeçalho, com aviso."""
    # Arrange: um PNG de rodada anterior não pode ficar
    uce = Uce(uci_id="A", index=0, text="", active_lemmas=["ana", "bia"])
    monkeypatch.setattr(run_extras, "_segment", lambda ucis, processor, info: [uce])
    (tmp_path / "ngram_net_n2_g2.png").write_bytes(b"antigo")

    # Act
    run_extras.do_ngram_net(tmp_path, tmp_path, None, [], {}, 2, "g2", 30, 2)

    # Assert
    assert _ler_csv(tmp_path / "ngram_net_n2_g2.csv") == [
        ["ngrama", "frequencia", "indice", "valor"]]
    assert not (tmp_path / "ngram_net_n2_g2.png").exists()
    assert ">>> AVISO" in capsys.readouterr().out


def test_main_ngram_net_writes_outputs_and_manifest(
    preparada: Path, rodar: Callable[..., int],
) -> None:
    """RN-25 A entrada nova grava as saídas e o manifesto com nome próprio."""
    # Act
    code = rodar(run_extras, "--prepared", str(preparada), "--what", "ngram_net",
                 "--n", "2", "--indice", "g2", "--top", "10", "--min-freq", "1")

    # Assert
    extras_dir = preparada / "extras"
    assert code == 0
    assert (extras_dir / "ngram_net_n2_g2.csv").is_file()
    manifesto = preparada / run_extras.manifesto.caminho_relativo_manifesto(
        "extras", "ngram_net_n2_g2")
    assert manifesto.is_file()
    assert not (extras_dir / "bigramas.csv").exists()


@pytest.mark.parametrize(
    ("args", "trecho"),
    [(["--n", "3", "--indice", "g2"], "g2"), (["--n", "4"], "--n 4")],
    ids=["g2-em-trigramas", "n-4"],
)
def test_main_ngram_net_with_invalid_option_prints_error_and_returns_2(
    preparada: Path, rodar: Callable[..., int],
    capsys: pytest.CaptureFixture[str], args: list[str], trecho: str,
) -> None:
    """RNF-08 Combinação inválida para com ERRO e código 2, sem saída."""
    # Act
    code = rodar(run_extras, "--prepared", str(preparada), "--what", "ngram_net",
                 *args)

    # Assert
    err = capsys.readouterr().err
    assert code == 2
    assert err.startswith("ERRO:")
    assert trecho in err
    assert not list((preparada / "extras").glob("ngram_net_*"))


@pytest.mark.parametrize(
    ("args", "option"),
    [(["--min-freq", "0"], "--min-freq"), (["--indice", "dice"], "--indice")],
    ids=["min-freq-zero", "indice-desconhecido"],
)
def test_main_ngram_net_invalid_argument_stops_at_argparse(
    preparada: Path, rodar: Callable[..., int],
    capsys: pytest.CaptureFixture[str], args: list[str], option: str,
) -> None:
    """RNF-08 --min-freq e --indice inválidos param no argparse."""
    # Act
    with pytest.raises(SystemExit) as stop:
        rodar(run_extras, "--prepared", str(preparada), "--what", "ngram_net",
              *args)

    # Assert
    assert stop.value.code == 2
    assert option in capsys.readouterr().err


def test_parametros_do_manifesto_of_other_subcommands_skip_ngram_net_options(
) -> None:
    """RN-25 O manifesto do ``--what ngrams`` fica igual ao de antes do B3-5."""
    # Arrange
    args = run_extras.argparse.Namespace(
        prepared="x", what="ngrams", n=2, query="", direction="right", depth=2,
        top=30, indice="frequencia", min_freq=2)

    # Act
    parametros = run_extras._parametros_do_manifesto(args)

    # Assert
    assert set(parametros) == {"prepared", "what", "n", "query", "direction",
                               "depth", "top"}


def test_parametros_do_manifesto_of_ngram_net_keep_its_options() -> None:
    # Arrange
    args = run_extras.argparse.Namespace(
        prepared="x", what="ngram_net", n=3, query="", direction="right", depth=2,
        top=10, indice="pmi", min_freq=2)

    # Act
    parametros = run_extras._parametros_do_manifesto(args)

    # Assert
    assert parametros["indice"] == "pmi"
    assert parametros["min_freq"] == 2


# ---------------------------------------------------------- corpus colorido

#: Trechos inventados que entram no texto de algumas UCEs da cópia preparada,
#: para a releitura conferir o escape de ``<``, ``&`` e aspas.
TRECHOS_ESPECIAIS = ('<b>negrito</b> & "aspas"', "x < y & d'água", "<script>")
#: Marca única no texto de uma UCE, que não pode aparecer no console.
MARCA_NO_TEXTO = "zzmarcaquenaopodevazarzz"


class _LeitorDoCorpus(HTMLParser):
    """Relê o corpus colorido: UCEs, variáveis de cada UCI e legenda.

    Attributes:
        uces: [id, selo, texto] de cada ``div.uce``, na ordem do arquivo.
        variaveis: texto do ``p.variaveis`` de cada UCI, na ordem do arquivo.
        legenda: células de cada linha da tabela da legenda, sem o cabeçalho.
    """

    def __init__(self) -> None:
        super().__init__()
        self.uces: list[list[str]] = []
        self.variaveis: list[str] = []
        self.legenda: list[list[str]] = []
        self._campo: int | None = None
        self._na_variavel = False
        self._celula: list[str] | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        atributos = dict(attrs)
        classes = (atributos.get("class") or "").split()
        if tag == "div" and "uce" in classes:
            self.uces.append([atributos.get("data-uce") or "", "", ""])
        elif tag == "span" and self.uces and "selo" in classes:
            self._campo = 1
        elif tag == "span" and self.uces and "texto" in classes:
            self._campo = 2
        elif tag == "p" and "variaveis" in classes:
            self.variaveis.append("")
            self._na_variavel = True
        elif tag == "tr" and not self.uces:
            self.legenda.append([])
        elif tag == "td" and self.legenda:
            self._celula = []

    def handle_endtag(self, tag: str) -> None:
        if tag == "span":
            self._campo = None
        elif tag == "p":
            self._na_variavel = False
        elif tag == "td" and self._celula is not None:
            self.legenda[-1].append("".join(self._celula))
            self._celula = None

    def handle_data(self, data: str) -> None:
        if self._campo is not None:
            self.uces[-1][self._campo] += data
        elif self._na_variavel:
            self.variaveis[-1] += data
        elif self._celula is not None:
            self._celula.append(data)


def _reler(preparada: Path) -> _LeitorDoCorpus:
    """Relê o ``extras/corpus_colorido.html`` da pasta preparada."""
    leitor = _LeitorDoCorpus()
    leitor.feed((preparada / "extras" / "corpus_colorido.html")
                .read_text(encoding="utf-8"))
    leitor.close()
    return leitor


def _ler_tabela(caminho: Path) -> list[dict[str, str]]:
    """Lê um CSV com ``;`` e cabeçalho, uma linha por registro."""
    with caminho.open(encoding="utf-8", newline="") as arquivo:
        return list(csv.DictReader(arquivo, delimiter=";"))


def _marcar_textos(preparada: Path) -> None:
    """Põe os trechos especiais e a marca em UCEs da cópia preparada."""
    caminho = preparada / "uce_texts.csv"
    linhas = _ler_tabela(caminho)
    for linha, trecho in zip(linhas, TRECHOS_ESPECIAIS):
        linha["texto"] = f"{trecho} {linha['texto']}"
    linhas[-1]["texto"] += f" {MARCA_NO_TEXTO}"
    with caminho.open("w", encoding="utf-8", newline="") as arquivo:
        escritor = csv.writer(arquivo, delimiter=";")
        escritor.writerow(["uce_id", "texto"])
        escritor.writerows([linha["uce_id"], linha["texto"]] for linha in linhas)


def _tirar_uma_uce_da_matriz(preparada: Path) -> str:
    """Apaga a última UCE da matriz e do chd_classes.csv e devolve o id dela."""
    for caminho in (preparada / "dtm.csv", preparada / "chd" / "chd_classes.csv"):
        linhas = caminho.read_text(encoding="utf-8").splitlines()
        caminho.write_text("\n".join(linhas[:-1]) + "\n", encoding="utf-8")
    return linhas[-1].split(";")[0]


def _selo_esperado(classe: str | None) -> str:
    """Selo que a UCE de classe ``classe`` (None fora da matriz) deve ter."""
    if classe is None:
        return "Fora da matriz"
    return "Sem classe" if int(classe) == 0 else f"Classe {int(classe)}"


def test_main_corpus_colorido_matches_texts_and_classes_uce_by_uce(
    preparada: Path, rodar: Callable[..., int],
) -> None:
    """RN-27 Texto e selo de cada UCE batem com o uce_texts e o chd_classes."""
    # Arrange
    _marcar_textos(preparada)
    fora = _tirar_uma_uce_da_matriz(preparada)
    textos = {linha["uce_id"]: linha["texto"]
              for linha in _ler_tabela(preparada / "uce_texts.csv")}
    classes = {linha["uce_id"]: linha["classe_py"]
               for linha in _ler_tabela(preparada / "chd" / "chd_classes.csv")}
    ordem = [linha["uce_id"] for linha in _ler_tabela(preparada / "uce_meta.csv")]

    # Act
    code = rodar(run_extras, "--prepared", str(preparada), "--what",
                 "corpus_colorido")

    # Assert
    leitor = _LeitorDoCorpus()
    leitor.feed((preparada / "extras" / "corpus_colorido.html")
                .read_text(encoding="utf-8"))
    assert code == 0
    assert [u for u, _, _ in leitor.uces] == ordem
    for uce_id, selo, texto in leitor.uces:
        assert texto == textos[uce_id]
        assert selo == _selo_esperado(classes.get(uce_id))
    assert dict((u, s) for u, s, _ in leitor.uces)[fora] == "Fora da matriz"
    assert any(TRECHOS_ESPECIAIS[0] in texto for _, _, texto in leitor.uces)


def test_main_corpus_colorido_console_shows_no_uce_text(
    preparada: Path, rodar: Callable[..., int],
    capsys: pytest.CaptureFixture[str],
) -> None:
    """RN-27 O console mostra caminho e contagens, nunca texto de UCE."""
    # Arrange
    _marcar_textos(preparada)
    textos = [linha["texto"] for linha in _ler_tabela(preparada / "uce_texts.csv")]

    # Act
    code = rodar(run_extras, "--prepared", str(preparada), "--what",
                 "corpus_colorido")

    # Assert
    saida = capsys.readouterr()
    console = saida.out + saida.err
    assert code == 0
    assert MARCA_NO_TEXTO not in console
    assert not any(trecho in console for trecho in TRECHOS_ESPECIAIS)
    assert not any(texto in console for texto in textos)
    assert "corpus_colorido.html" in console
    assert "Sem classe: " in console and "Fora da matriz: " in console
    assert any(linha.startswith(">>> AVISO") and "texto do corpus" in linha
               for linha in saida.out.splitlines())


def test_main_corpus_colorido_writes_manifest_without_reading_dictionary(
    preparada: Path, rodar: Callable[..., int], monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Arrange: reler o corpus ou o dicionário quebra o teste
    def _nao_carregar(prepared: Path) -> None:
        raise AssertionError("o corpus colorido não relê o dicionário")

    monkeypatch.setattr(run_extras, "_load", _nao_carregar)

    # Act
    code = rodar(run_extras, "--prepared", str(preparada), "--what",
                 "corpus_colorido")

    # Assert
    manifesto = preparada / run_extras.manifesto.caminho_relativo_manifesto(
        "extras", "corpus_colorido")
    assert code == 0
    assert manifesto.is_file()
    assert "corpus_colorido" not in run_extras.LEEM_O_DICIONARIO


def test_main_corpus_colorido_repeats_same_bytes(
    preparada: Path, rodar: Callable[..., int],
) -> None:
    # Arrange
    html = preparada / "extras" / "corpus_colorido.html"
    rodar(run_extras, "--prepared", str(preparada), "--what", "corpus_colorido")
    primeira = html.read_bytes()

    # Act
    code = rodar(run_extras, "--prepared", str(preparada), "--what",
                 "corpus_colorido")

    # Assert
    assert code == 0
    assert html.read_bytes() == primeira


def test_main_corpus_colorido_without_chd_prints_error_and_returns_2(
    preparada: Path, rodar: Callable[..., int],
    capsys: pytest.CaptureFixture[str],
) -> None:
    """RNF-08 Sem a CHD, para com ERRO e código 2, antes de gravar."""
    # Arrange
    (preparada / "chd" / "chd_classes.csv").unlink()

    # Act
    code = rodar(run_extras, "--prepared", str(preparada), "--what",
                 "corpus_colorido")

    # Assert
    err = capsys.readouterr().err
    assert code == 2
    assert err.startswith("ERRO:")
    assert "chd_classes.csv" in err
    assert not (preparada / "extras").exists()
    assert not (preparada / run_extras.manifesto.caminho_relativo_manifesto(
        "extras", "corpus_colorido")).exists()


def test_main_corpus_colorido_without_labels_warns_and_writes(
    preparada: Path, rodar: Callable[..., int],
    capsys: pytest.CaptureFixture[str],
) -> None:
    # Arrange
    (preparada / "chd" / "rotulos_classes.csv").unlink()

    # Act
    code = rodar(run_extras, "--prepared", str(preparada), "--what",
                 "corpus_colorido")

    # Assert
    html = (preparada / "extras" / "corpus_colorido.html").read_text(
        encoding="utf-8")
    assert code == 0
    avisos = [linha for linha in capsys.readouterr().out.splitlines()
              if linha.startswith(">>> AVISO")]
    assert any("rotulos_classes.csv" in linha for linha in avisos)
    assert run_extras.corpus_colorido.SEM_ROTULO in html


def test_main_corpus_colorido_legend_uses_labels_of_rotulos_csv(
    preparada: Path, rodar: Callable[..., int],
) -> None:
    # Arrange
    rotulos = _ler_tabela(preparada / "chd" / "rotulos_classes.csv")

    # Act
    rodar(run_extras, "--prepared", str(preparada), "--what", "corpus_colorido")

    # Assert
    html = (preparada / "extras" / "corpus_colorido.html").read_text(
        encoding="utf-8")
    assert rotulos
    for linha in rotulos:
        assert run_extras.corpus_colorido.html.escape(linha["rotulo"]) in html


def test_parametros_do_manifesto_of_corpus_colorido_skip_ngram_net_options(
) -> None:
    # Arrange
    args = run_extras.argparse.Namespace(
        prepared="x", what="corpus_colorido", n=2, query="", direction="right",
        depth=2, top=30, indice="frequencia", min_freq=2)

    # Act
    parametros = run_extras._parametros_do_manifesto(args)

    # Assert
    assert "indice" not in parametros and "min_freq" not in parametros


def _inverter_ucis(preparada: Path) -> list[str]:
    """Inverte a ordem das UCIs no ``uce_meta.csv`` e devolve a ordem nova.

    Dentro de cada UCI as UCEs ficam na ordem original. A ordem nova não é a
    alfabética do id, que é a do ``corpus_synth``.
    """
    caminho = preparada / "uce_meta.csv"
    cabecalho, *linhas = caminho.read_text(encoding="utf-8").splitlines()
    ucis: dict[str, list[str]] = {}
    for linha in linhas:
        ucis.setdefault(linha.split(";")[1], []).append(linha)
    novas = [linha for uci in reversed(list(ucis)) for linha in ucis[uci]]
    caminho.write_text("\n".join([cabecalho, *novas]) + "\n", encoding="utf-8")
    return [linha.split(";")[0] for linha in novas]


def test_main_corpus_colorido_follows_uce_meta_order_not_alphabetical(
    preparada: Path, rodar: Callable[..., int],
) -> None:
    """RN-27 UCIs e UCEs saem na ordem do uce_meta.csv, não na do id."""
    # Arrange
    ordem = _inverter_ucis(preparada)
    assert ordem != sorted(ordem)

    # Act
    code = rodar(run_extras, "--prepared", str(preparada), "--what",
                 "corpus_colorido")

    # Assert
    assert code == 0
    assert [u for u, _, _ in _reler(preparada).uces] == ordem


def test_main_corpus_colorido_legend_ties_each_label_to_its_class(
    preparada: Path, rodar: Callable[..., int],
) -> None:
    """RN-27 Cada linha "Classe N" da legenda traz o rótulo da classe N."""
    # Arrange
    rotulos = {f"Classe {int(linha['classe'])}": linha["rotulo"]
               or run_extras.corpus_colorido.SEM_ROTULO
               for linha in _ler_tabela(preparada / "chd" / "rotulos_classes.csv")}

    # Act
    rodar(run_extras, "--prepared", str(preparada), "--what", "corpus_colorido")

    # Assert
    legenda = {linha[0]: linha[1] for linha in _reler(preparada).legenda
               if linha and linha[0].startswith("Classe ")}
    assert len(set(rotulos.values())) > 1
    assert legenda == rotulos


def test_main_corpus_colorido_shows_uci_variables_without_counts(
    preparada: Path, rodar: Callable[..., int],
) -> None:
    """RN-27 Variáveis da UCI são as colunas do corpus, sem n_tokens e n_active."""
    # Arrange
    meta = _ler_tabela(preparada / "uce_meta.csv")
    fora = {"uce_id", "uci_id", "n_tokens", "n_active"}
    esperado: dict[str, str] = {}
    for linha in meta:
        esperado.setdefault(linha["uci_id"], "; ".join(
            f"{nome}: {valor}" for nome, valor in linha.items() if nome not in fora))

    # Act
    rodar(run_extras, "--prepared", str(preparada), "--what", "corpus_colorido")

    # Assert
    variaveis = _reler(preparada).variaveis
    assert variaveis == list(esperado.values())
    assert all(v and "n_tokens" not in v and "n_active" not in v for v in variaveis)


def _avisos(saida: str) -> list[str]:
    """Linhas ``>>> AVISO`` do console."""
    return [linha for linha in saida.splitlines() if linha.startswith(">>> AVISO")]


def test_main_corpus_colorido_without_mismatch_gives_no_preparation_warning(
    preparada: Path, rodar: Callable[..., int],
    capsys: pytest.CaptureFixture[str],
) -> None:
    # Act
    rodar(run_extras, "--prepared", str(preparada), "--what", "corpus_colorido")

    # Assert
    assert not any("outra preparação" in a for a in _avisos(capsys.readouterr().out))


def test_main_corpus_colorido_with_chd_uces_missing_from_meta_stops(
    preparada: Path, rodar: Callable[..., int],
    capsys: pytest.CaptureFixture[str],
) -> None:
    """RN-27 UCE do chd_classes ausente do uce_meta para, só com o número."""
    # Arrange
    caminho = preparada / "chd" / "chd_classes.csv"
    linhas = caminho.read_text(encoding="utf-8").splitlines()
    estranhas = [linhas[1].replace(linhas[1].split(";")[0], f"ZZZ{i}__uce0000", 1)
                 for i in range(2)]
    caminho.write_text("\n".join([*linhas, *estranhas]) + "\n", encoding="utf-8")

    # Act
    code = rodar(run_extras, "--prepared", str(preparada), "--what",
                 "corpus_colorido")

    # Assert
    erro = capsys.readouterr().err
    assert code == 2
    assert erro.startswith("ERRO: ") and "2 UCEs classificadas fora" in erro
    assert "ZZZ0" not in erro
    assert not (preparada / "extras").exists()


def test_main_corpus_colorido_with_other_n_tokens_stops(
    preparada: Path, rodar: Callable[..., int],
    capsys: pytest.CaptureFixture[str],
) -> None:
    """RN-27 n_tokens diferente entre chd_classes e uce_meta para com ERRO."""
    # Arrange: três UCEs do uce_meta ganham outro n_tokens
    caminho = preparada / "uce_meta.csv"
    cabecalho, *linhas = caminho.read_text(encoding="utf-8").splitlines()
    coluna = cabecalho.split(";").index("n_tokens")
    for k in range(3):
        campos = linhas[k].split(";")
        campos[coluna] = str(int(campos[coluna]) + 1)
        linhas[k] = ";".join(campos)
    caminho.write_text("\n".join([cabecalho, *linhas]) + "\n", encoding="utf-8")

    # Act
    code = rodar(run_extras, "--prepared", str(preparada), "--what",
                 "corpus_colorido")

    # Assert
    erro = capsys.readouterr().err
    assert code == 2
    assert erro.startswith("ERRO: ") and "3 UCEs com n_tokens diferente" in erro
    assert not (preparada / "extras").exists()


def test_main_corpus_colorido_with_missing_column_prints_error_and_returns_2(
    preparada: Path, rodar: Callable[..., int],
    capsys: pytest.CaptureFixture[str],
) -> None:
    """RNF-08 CSV sem coluna esperada para com ERRO e código 2, sem traceback."""
    # Arrange
    (preparada / "chd" / "rotulos_classes.csv").write_text(
        "classe;n_uce\n1;10\n", encoding="utf-8")

    # Act
    code = rodar(run_extras, "--prepared", str(preparada), "--what",
                 "corpus_colorido")

    # Assert
    err = capsys.readouterr().err
    assert code == 2
    assert err.startswith("ERRO:") and "rotulo" in err
    assert not (preparada / "extras").exists()


def test_main_corpus_colorido_writes_lf_line_endings_on_any_platform(
    preparada: Path, rodar: Callable[..., int], monkeypatch: pytest.MonkeyPatch,
) -> None:
    """RN-27 O HTML grava LF, para os bytes não mudarem no Windows."""
    # Arrange: guarda o newline pedido na gravação do HTML
    pedidos: list[object] = []
    original = Path.write_text

    def _espiar(self: Path, data: str, *args: object, **kwargs: object) -> int:
        if self.name == "corpus_colorido.html":
            pedidos.append(kwargs.get("newline"))
        return original(self, data, *args, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(Path, "write_text", _espiar)

    # Act
    rodar(run_extras, "--prepared", str(preparada), "--what", "corpus_colorido")

    # Assert
    assert pedidos == ["\n"]


# ------------------------------------------------- associações por G2

#: Dois focos presentes na matriz do corpus_synth da preparação de teste.
FOCOS_DO_SYNTH = ("comida", "criança")
#: Dicionário sintético das preparações de teste (lexique e key.cfg).
FIXTURE_LEMA = Path(__file__).resolve().parent / "fixtures" / "lema"


def _manifesto_do_foco(preparada: Path, nome: str) -> Path:
    """Manifesto do foco de nome seguro ``nome``, o mesmo do CSV."""
    return preparada / run_extras.manifesto.caminho_relativo_manifesto(
        "extras", f"associacoes_{nome}")


def _esperado_das_associacoes(
    preparada: Path, foco: str, top: int, min_freq: int,
) -> str:
    """CSV que a função pura dá sobre o dtm.csv da pasta preparada."""
    matriz, formas = run_extras._ler_matriz(preparada)
    selecionadas = run_extras.associacoes.selecionar_associacoes(
        run_extras.associacoes.associar_foco(matriz, formas, foco), top, min_freq)
    return "\n".join(run_extras.associacoes.linhas_do_csv(selecionadas)) + "\n"


def _apontar_sinonimos(preparada: Path, linhas: str) -> None:
    """Grava um sinônimos.csv e o liga ao prepared.json da cópia."""
    sinonimos = preparada / "sinonimos.csv"
    sinonimos.write_text(linhas, encoding="utf-8")
    info_path = preparada / "prepared.json"
    info = json.loads(info_path.read_text(encoding="utf-8"))
    info["preprocess"]["synonyms"] = str(sinonimos)
    info_path.write_text(json.dumps(info), encoding="utf-8")


def test_main_associacoes_writes_one_csv_per_focus_and_manifest(
    preparada: Path, rodar: Callable[..., int],
) -> None:
    """RN-28 Um CSV por foco, igual ao da função pura, e o manifesto."""
    # Act
    code = rodar(run_extras, "--prepared", str(preparada), "--what",
                 "associacoes", "--query", ",".join(FOCOS_DO_SYNTH))

    # Assert
    extras_dir = preparada / "extras"
    assert code == 0
    assert sorted(p.name for p in extras_dir.glob("associacoes_*.csv")) == [
        "associacoes_comida.csv", "associacoes_crianca.csv"]
    for foco, nome in zip(FOCOS_DO_SYNTH, ("comida", "crianca")):
        assert (extras_dir / f"associacoes_{nome}.csv").read_text(
            encoding="utf-8") == _esperado_das_associacoes(preparada, foco, 30, 2)
    assert _manifesto_do_foco(preparada, "comida").is_file()
    assert _manifesto_do_foco(preparada, "crianca").is_file()
    # a figura do foco com palavra que passa do corte do p tem o nome do CSV
    assert {p.stem for p in extras_dir.glob("*.png")} <= {
        "associacoes_comida", "associacoes_crianca"}


def test_main_associacoes_csv_has_header_order_and_both_signs(
    preparada: Path, rodar: Callable[..., int],
) -> None:
    # Act
    rodar(run_extras, "--prepared", str(preparada), "--what", "associacoes",
          "--query", "comida", "--min-freq", "1", "--top", "1000")

    # Assert
    caminho = preparada / "extras" / "associacoes_comida.csv"
    assert caminho.read_text(encoding="utf-8").splitlines()[0] == (
        "foco;colocado;g2;sinal;conjunto;n_foco;n_colocado;n_uce;esperado;p_valor")
    linhas = _ler_tabela(caminho)
    chaves = [(-float(linha["g2"]), linha["colocado"]) for linha in linhas]
    assert chaves == sorted(chaves)
    assert {linha["sinal"] for linha in linhas} == {"+", "-"}
    assert {linha["foco"] for linha in linhas} == {"comida"}
    assert "comida" not in {linha["colocado"] for linha in linhas}


def test_main_associacoes_applies_top_and_min_freq(
    preparada: Path, rodar: Callable[..., int],
) -> None:
    # Act
    code = rodar(run_extras, "--prepared", str(preparada), "--what",
                 "associacoes", "--query", "comida", "--top", "4",
                 "--min-freq", "5")

    # Assert
    caminho = preparada / "extras" / "associacoes_comida.csv"
    linhas = _ler_tabela(caminho)
    assert code == 0
    assert len(linhas) == 4
    assert all(int(linha["n_colocado"]) >= 5 for linha in linhas)
    assert caminho.read_text(encoding="utf-8") == _esperado_das_associacoes(
        preparada, "comida", 4, 5)


def test_main_associacoes_resolves_query_like_kwic(
    preparada: Path, rodar: Callable[..., int],
) -> None:
    """RN-28 O termo passa pelo sinônimo, pela NFKC e pelas minúsculas."""
    # Arrange: sinônimo do estudo, maiúscula e consulta em NFD
    _apontar_sinonimos(preparada, "variante;canonico\ncomidinha;comida\n")
    consulta = ",".join(["Comidinha", unicodedata.normalize("NFD", "criança")])

    # Act
    code = rodar(run_extras, "--prepared", str(preparada), "--what",
                 "associacoes", "--query", consulta)

    # Assert
    extras_dir = preparada / "extras"
    assert code == 0
    assert {linha["foco"] for linha in _ler_tabela(
        extras_dir / "associacoes_comida.csv")} == {"comida"}
    assert {linha["foco"] for linha in _ler_tabela(
        extras_dir / "associacoes_crianca.csv")} == {"criança"}


def test_main_associacoes_resolves_study_expression_and_dictionary_lemma(
    preparada: Path, rodar: Callable[..., int], tmp_path: Path,
) -> None:
    """RN-28 "plano de saúde" vira a expressão e "comidas" o lema comida."""
    # Arrange: dicionário com comidas -> comida, expressão do estudo e uma
    # matriz inventada com as duas formas resolvidas
    dicionario = tmp_path / "dicionario_lema"
    dicionario.mkdir()
    for nome in ("lexique_pt.txt", "key.cfg"):
        (dicionario / nome).write_text(
            (FIXTURE_LEMA / nome).read_text(encoding="utf-8"), encoding="utf-8")
    with (dicionario / "lexique_pt.txt").open("a", encoding="utf-8") as lexico:
        lexico.write("comidas\tcomida\tnom\n")
    expressoes = preparada / "expressoes.txt"
    expressoes.write_text("plano de saúde\n", encoding="utf-8")
    info_path = preparada / "prepared.json"
    info = json.loads(info_path.read_text(encoding="utf-8"))
    info["dictionaries"] = str(dicionario)
    info["preprocess"]["expressions"] = str(expressoes)
    info_path.write_text(json.dumps(info), encoding="utf-8")
    (preparada / "dtm.csv").write_text(
        "uce_id;comida;dor;plano_de_saúde\n"
        "A__uce0000;1;0;1\nA__uce0001;1;1;1\nA__uce0002;0;1;0\n",
        encoding="utf-8")

    # Act
    code = rodar(run_extras, "--prepared", str(preparada), "--what",
                 "associacoes", "--query", "plano de saúde,comidas",
                 "--min-freq", "1")

    # Assert
    extras_dir = preparada / "extras"
    assert code == 0
    assert {linha["foco"] for linha in _ler_tabela(
        extras_dir / "associacoes_plano_de_saude.csv")} == {"plano_de_saúde"}
    assert {linha["foco"] for linha in _ler_tabela(
        extras_dir / "associacoes_comida.csv")} == {"comida"}


def test_main_associacoes_term_outside_matrix_warns_and_goes_on(
    preparada: Path, rodar: Callable[..., int],
    capsys: pytest.CaptureFixture[str],
) -> None:
    """RN-28 Termo fora da matriz dá aviso, e os outros focos seguem."""
    # Act
    code = rodar(run_extras, "--prepared", str(preparada), "--what",
                 "associacoes", "--query", "comida,palavrainexistente")

    # Assert
    saida = capsys.readouterr().out
    assert code == 0
    assert any(linha.startswith(">>> AVISO") and "palavrainexistente" in linha
               for linha in saida.splitlines())
    assert [p.name for p in (preparada / "extras").glob("associacoes_*.csv")] == [
        "associacoes_comida.csv"]


def test_main_associacoes_repeated_focus_is_written_once(
    preparada: Path, rodar: Callable[..., int],
    capsys: pytest.CaptureFixture[str],
) -> None:
    # Act
    code = rodar(run_extras, "--prepared", str(preparada), "--what",
                 "associacoes", "--query", "comida,COMIDA")

    # Assert
    assert code == 0
    assert ">>> AVISO" in capsys.readouterr().out
    assert [p.name for p in (preparada / "extras").glob("associacoes_*.csv")] == [
        "associacoes_comida.csv"]


def test_main_associacoes_without_any_term_in_matrix_prints_error_and_returns_2(
    preparada: Path, rodar: Callable[..., int],
    capsys: pytest.CaptureFixture[str],
) -> None:
    """RNF-08 Sem termo na matriz, para com ERRO e código 2, sem gravar."""
    # Act
    code = rodar(run_extras, "--prepared", str(preparada), "--what",
                 "associacoes", "--query", "palavrainexistente,outrainexistente")

    # Assert
    saida = capsys.readouterr()
    assert code == 2
    assert saida.err.startswith("ERRO:")
    assert "matriz" in saida.err
    assert not (preparada / "extras").exists()
    assert not list(preparada.rglob("manifesto_extras_associacoes*"))


@pytest.mark.parametrize(
    "args",
    [[], ["--query", ""], ["--query", " , "],
     ["--query", ",".join(f"t{i}" for i in range(7))]],
    ids=["sem-query", "query-vazia", "so-virgulas", "sete-termos"],
)
def test_main_associacoes_with_bad_query_stops_before_dictionary(
    preparada: Path, rodar: Callable[..., int],
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch,
    args: list[str],
) -> None:
    """RNF-08 Consulta inválida para com ERRO antes de ler o dicionário."""
    # Arrange: ler o dicionário quebra o teste
    def _nao_carregar(*_: object, **__: object) -> None:
        raise AssertionError("a consulta inválida para antes do dicionário")

    monkeypatch.setattr(run_extras.Lexique, "load", _nao_carregar)

    # Act
    code = rodar(run_extras, "--prepared", str(preparada), "--what",
                 "associacoes", *args)

    # Assert
    err = capsys.readouterr().err
    assert code == 2
    assert err.startswith("ERRO:")
    assert "--query" in err or "6" in err
    assert not (preparada / "extras").exists()


def test_main_associacoes_with_two_focuses_on_same_file_name_returns_2(
    preparada: Path, rodar: Callable[..., int],
    capsys: pytest.CaptureFixture[str],
) -> None:
    # Arrange: duas formas da matriz com o mesmo nome seguro
    (preparada / "dtm.csv").write_text(
        "uce_id;acao;ação;comida\nA__uce0000;1;0;1\nA__uce0001;0;1;1\n",
        encoding="utf-8")

    # Act
    code = rodar(run_extras, "--prepared", str(preparada), "--what",
                 "associacoes", "--query", "acao,ação")

    # Assert
    err = capsys.readouterr().err
    assert code == 2
    assert err.startswith("ERRO:") and "associacoes_acao.csv" in err
    assert "copie o CSV do primeiro" in err
    assert not (preparada / "extras").exists()


def test_main_associacoes_without_collocate_writes_header_and_warns(
    preparada: Path, rodar: Callable[..., int],
    capsys: pytest.CaptureFixture[str],
) -> None:
    # Act
    code = rodar(run_extras, "--prepared", str(preparada), "--what",
                 "associacoes", "--query", "comida", "--min-freq", "100000")

    # Assert
    caminho = preparada / "extras" / "associacoes_comida.csv"
    assert code == 0
    assert caminho.read_text(encoding="utf-8").splitlines() == [
        ";".join(run_extras.associacoes.COLUNAS_DAS_ASSOCIACOES)]
    assert ">>> AVISO" in capsys.readouterr().out


def test_main_associacoes_repeats_same_bytes(
    preparada: Path, rodar: Callable[..., int],
) -> None:
    """RNF-01 Duas rodadas gravam os mesmos bytes nos CSV."""
    # Arrange
    argumentos = ("--prepared", str(preparada), "--what", "associacoes",
                  "--query", ",".join(FOCOS_DO_SYNTH))
    rodar(run_extras, *argumentos)
    extras_dir = preparada / "extras"
    primeira = {p.name: p.read_bytes() for p in extras_dir.glob("associacoes_*")}

    # Act
    code = rodar(run_extras, *argumentos)

    # Assert
    segunda = {p.name: p.read_bytes() for p in extras_dir.glob("associacoes_*")}
    assert code == 0
    assert segunda == primeira


def test_main_associacoes_reads_dictionary_but_not_corpus(
    preparada: Path, rodar: Callable[..., int], monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    # Arrange: reler o corpus quebra o teste
    def _nao_reler(*_: object, **__: object) -> None:
        raise AssertionError("as associações não releem o corpus")

    monkeypatch.setattr(run_extras, "import_prepared", _nao_reler)
    monkeypatch.setattr(run_extras, "_load", _nao_reler)
    textos = [linha["texto"] for linha in _ler_tabela(preparada / "uce_texts.csv")]

    # Act
    code = rodar(run_extras, "--prepared", str(preparada), "--what",
                 "associacoes", "--query", "comida")

    # Assert
    console = capsys.readouterr()
    manifesto = json.loads(_manifesto_do_foco(preparada, "comida")
                           .read_text(encoding="utf-8"))
    assert code == 0
    assert "associacoes" in run_extras.LEEM_O_DICIONARIO
    assert manifesto["dicionario"]["fonte"] == "em uso"
    assert not any(texto in console.out + console.err for texto in textos)


def test_main_associacoes_manifest_follows_the_csv_of_each_focus(
    preparada: Path, rodar: Callable[..., int],
) -> None:
    """RN-28 O manifesto do foco traz os parâmetros do CSV que está no disco."""
    # Arrange: a primeira chamada grava comida com o --top padrão
    rodar(run_extras, "--prepared", str(preparada), "--what", "associacoes",
          "--query", "comida")

    # Act: a segunda regrava comida com --top 4
    code = rodar(run_extras, "--prepared", str(preparada), "--what",
                 "associacoes", "--query", "comida,criança", "--top", "4")

    # Assert
    extras_dir = preparada / "extras"
    manifesto = json.loads(_manifesto_do_foco(preparada, "comida")
                           .read_text(encoding="utf-8"))
    assert code == 0
    assert len(_ler_tabela(extras_dir / "associacoes_comida.csv")) == 4
    assert manifesto["parametros"]["top"] == 4
    assert sorted(p.name for p in extras_dir.glob("manifesto_extras_associacoes*")
                  ) == ["manifesto_extras_associacoes_comida.json",
                        "manifesto_extras_associacoes_crianca.json"]


def test_parametros_do_manifesto_of_associacoes_keep_min_freq_only() -> None:
    # Arrange
    args = run_extras.argparse.Namespace(
        prepared="x", what="associacoes", n=2, query="comida", direction="right",
        depth=2, top=30, indice="frequencia", min_freq=2)

    # Act
    parametros = run_extras._parametros_do_manifesto(args)

    # Assert
    assert set(parametros) == {"prepared", "what", "n", "query", "direction",
                               "depth", "top", "min_freq"}


@pytest.mark.parametrize(
    "what", ["wordcloud", "ngrams", "wordtree", "heatmap", "yake",
             "corpus_colorido"])
def test_parametros_do_manifesto_of_other_extras_skip_associacoes_options(
    what: str,
) -> None:
    """RN-28 O manifesto dos outros extras não ganha o --min-freq."""
    # Arrange
    args = run_extras.argparse.Namespace(
        prepared="x", what=what, n=2, query="", direction="right", depth=2,
        top=30, indice="frequencia", min_freq=2)

    # Act
    parametros = run_extras._parametros_do_manifesto(args)

    # Assert
    assert set(parametros) == {"prepared", "what", "n", "query", "direction",
                               "depth", "top"}


# ------------------------------------------------------- candidatos a expressão

#: Arquivos dos candidatos a expressão, na pasta ``extras``.
CSV_DAS_EXPRESSOES = "expressoes_candidatas.csv"
TXT_DAS_EXPRESSOES = "expressoes_candidatas.txt"


def _esperado_das_expressoes(
    preparada: Path, top: int, min_freq: int,
) -> tuple[str, str]:
    """CSV e TXT que a função pura dá sobre as UCEs relidas da preparação."""
    info, processor, ucis = run_extras._load(preparada)
    uces = [run_extras.expressoes.pares_da_uce(uce, processor)
            for uce in run_extras._segment(ucis, processor, info)]
    selecionados = [
        candidato
        for n in run_extras.expressoes.TAMANHOS_DOS_CANDIDATOS
        for candidato in run_extras.expressoes.selecionar_candidatos(
            run_extras.expressoes.associar_candidatos(uces, n), top, min_freq)
    ]
    csv_texto = "\n".join(run_extras.expressoes.linhas_do_csv(selecionados)) + "\n"
    linhas_txt = run_extras.expressoes.linhas_do_txt(selecionados)
    txt_texto = "\n".join(linhas_txt) + "\n" if linhas_txt else ""
    return csv_texto, txt_texto


def _manifesto_das_expressoes(preparada: Path) -> Path:
    """Manifesto dos candidatos, com o mesmo nome dos arquivos."""
    return preparada / run_extras.manifesto.caminho_relativo_manifesto(
        "extras", "expressoes_candidatas")


def test_main_expressoes_writes_csv_txt_and_manifest(
    preparada: Path, rodar: Callable[..., int],
) -> None:
    """RN-29 CSV e TXT iguais aos da função pura, e o manifesto de mesmo nome."""
    # Act
    code = rodar(run_extras, "--prepared", str(preparada), "--what", "expressoes")

    # Assert
    extras_dir = preparada / "extras"
    csv_esperado, txt_esperado = _esperado_das_expressoes(preparada, 30, 2)
    assert code == 0
    assert (extras_dir / CSV_DAS_EXPRESSOES).read_text(
        encoding="utf-8") == csv_esperado
    assert (extras_dir / TXT_DAS_EXPRESSOES).read_text(
        encoding="utf-8") == txt_esperado
    assert _manifesto_das_expressoes(preparada).is_file()
    assert sorted(p.name for p in extras_dir.glob("manifesto_extras_*")) == [
        "manifesto_extras_expressoes_candidatas.json"]
    assert not list(extras_dir.glob("*.png"))


def test_main_expressoes_csv_has_both_sizes_in_order_and_active_borders(
    preparada: Path, rodar: Callable[..., int],
) -> None:
    # Act
    rodar(run_extras, "--prepared", str(preparada), "--what", "expressoes")

    # Assert
    caminho = preparada / "extras" / CSV_DAS_EXPRESSOES
    linhas = _ler_tabela(caminho)
    assert caminho.read_text(encoding="utf-8").splitlines()[0] == (
        "expressao;n;frequencia;n_uce;pmi;g2")
    tamanhos = [int(linha["n"]) for linha in linhas]
    assert tamanhos == sorted(tamanhos) and set(tamanhos) == {2, 3}
    for n in (2, 3):
        do_tamanho = [linha for linha in linhas if linha["n"] == str(n)]
        chaves = [(-int(linha["frequencia"]), -int(linha["n_uce"]),
                   linha["expressao"]) for linha in do_tamanho]
        assert chaves == sorted(chaves)
        assert all(len(linha["expressao"].split(" ")) == n for linha in do_tamanho)
        assert all(int(linha["frequencia"]) >= 2 for linha in do_tamanho)
    assert all(linha["g2"] == "" for linha in linhas if linha["n"] == "3")
    assert all(linha["g2"] != "" for linha in linhas if linha["n"] == "2")


def test_main_expressoes_txt_reloads_as_the_csv_expressions(
    preparada: Path, rodar: Callable[..., int],
) -> None:
    """RN-29 O .txt relido pelo load_expressions dá as expressões do CSV."""
    # Act
    rodar(run_extras, "--prepared", str(preparada), "--what", "expressoes")

    # Assert
    extras_dir = preparada / "extras"
    expressoes = [linha["expressao"]
                  for linha in _ler_tabela(extras_dir / CSV_DAS_EXPRESSOES)]
    relidas = PreprocessConfig.load_expressions(
        extras_dir / TXT_DAS_EXPRESSOES)
    assert expressoes
    assert [" ".join(partes) for partes in relidas] == expressoes


def test_main_expressoes_applies_top_and_min_freq(
    preparada: Path, rodar: Callable[..., int],
) -> None:
    # Act
    code = rodar(run_extras, "--prepared", str(preparada), "--what",
                 "expressoes", "--top", "3", "--min-freq", "3")

    # Assert
    extras_dir = preparada / "extras"
    linhas = _ler_tabela(extras_dir / CSV_DAS_EXPRESSOES)
    csv_esperado, txt_esperado = _esperado_das_expressoes(preparada, 3, 3)
    assert code == 0
    assert all(int(linha["frequencia"]) >= 3 for linha in linhas)
    assert sum(linha["n"] == "2" for linha in linhas) <= 3
    assert sum(linha["n"] == "3" for linha in linhas) <= 3
    assert (extras_dir / CSV_DAS_EXPRESSOES).read_text(
        encoding="utf-8") == csv_esperado
    assert (extras_dir / TXT_DAS_EXPRESSOES).read_text(
        encoding="utf-8") == txt_esperado


def test_main_expressoes_study_expression_arrives_fused_and_is_not_a_candidate(
    preparada: Path, rodar: Callable[..., int],
) -> None:
    # Arrange: o primeiro bigrama de uma rodada vira expressão do estudo
    rodar(run_extras, "--prepared", str(preparada), "--what", "expressoes")
    primeiro = next(linha["expressao"] for linha in _ler_tabela(
        preparada / "extras" / CSV_DAS_EXPRESSOES) if linha["n"] == "2")
    expressoes = preparada / "expressoes.txt"
    expressoes.write_text(f"{primeiro}\n", encoding="utf-8")
    info_path = preparada / "prepared.json"
    info = json.loads(info_path.read_text(encoding="utf-8"))
    info["preprocess"]["expressions"] = str(expressoes)
    info_path.write_text(json.dumps(info), encoding="utf-8")

    # Act
    code = rodar(run_extras, "--prepared", str(preparada), "--what", "expressoes")

    # Assert
    linhas = _ler_tabela(preparada / "extras" / CSV_DAS_EXPRESSOES)
    assert code == 0
    assert not any(primeiro in linha["expressao"] for linha in linhas)


def test_main_expressoes_without_candidates_writes_header_and_warns(
    preparada: Path, rodar: Callable[..., int], capsys: pytest.CaptureFixture[str],
) -> None:
    # Act
    code = rodar(run_extras, "--prepared", str(preparada), "--what",
                 "expressoes", "--min-freq", "100000")

    # Assert
    extras_dir = preparada / "extras"
    console = capsys.readouterr().out
    assert code == 0
    assert (extras_dir / CSV_DAS_EXPRESSOES).read_text(encoding="utf-8") == (
        "expressao;n;frequencia;n_uce;pmi;g2\n")
    assert (extras_dir / TXT_DAS_EXPRESSOES).read_text(encoding="utf-8") == ""
    assert ">>> AVISO: nenhum candidato" in console


def test_main_expressoes_console_shows_only_counts(
    preparada: Path, rodar: Callable[..., int], capsys: pytest.CaptureFixture[str],
) -> None:
    """RN-29 O console não mostra texto de UCE nem os candidatos, só contagens."""
    # Arrange
    textos = [linha["texto"] for linha in _ler_tabela(preparada / "uce_texts.csv")]

    # Act
    code = rodar(run_extras, "--prepared", str(preparada), "--what", "expressoes")

    # Assert
    console = capsys.readouterr()
    saida = console.out + console.err
    expressoes = [linha["expressao"] for linha in _ler_tabela(
        preparada / "extras" / CSV_DAS_EXPRESSOES)]
    assert code == 0
    assert expressoes
    assert not any(texto in saida for texto in textos)
    assert not any(expressao in saida for expressao in expressoes)
    bigramas = sum(len(e.split(" ")) == 2 for e in expressoes)
    assert f"{bigramas} bigramas" in saida
    assert f"{len(expressoes) - bigramas} trigramas" in saida


def test_main_expressoes_repeats_same_bytes(
    preparada: Path, rodar: Callable[..., int],
) -> None:
    """RNF-01 Duas rodadas gravam os mesmos bytes no CSV e no TXT."""
    # Arrange
    argumentos = ("--prepared", str(preparada), "--what", "expressoes")
    rodar(run_extras, *argumentos)
    extras_dir = preparada / "extras"
    primeira = {p.name: p.read_bytes()
                for p in extras_dir.glob("expressoes_candidatas.*")}

    # Act
    code = rodar(run_extras, *argumentos)

    # Assert
    segunda = {p.name: p.read_bytes()
               for p in extras_dir.glob("expressoes_candidatas.*")}
    assert code == 0
    assert sorted(segunda) == [CSV_DAS_EXPRESSOES, TXT_DAS_EXPRESSOES]
    assert segunda == primeira


def test_main_expressoes_manifest_reads_dictionary_and_keeps_min_freq(
    preparada: Path, rodar: Callable[..., int],
) -> None:
    # Act
    code = rodar(run_extras, "--prepared", str(preparada), "--what",
                 "expressoes", "--top", "5", "--min-freq", "3")

    # Assert
    manifesto = json.loads(_manifesto_das_expressoes(preparada)
                           .read_text(encoding="utf-8"))
    assert code == 0
    assert "expressoes" in run_extras.LEEM_O_DICIONARIO
    assert manifesto["dicionario"]["fonte"] == "em uso"
    assert manifesto["parametros"]["top"] == 5
    assert manifesto["parametros"]["min_freq"] == 3
    assert "indice" not in manifesto["parametros"]


def test_parametros_do_manifesto_of_expressoes_keep_min_freq_only() -> None:
    # Arrange
    args = run_extras.argparse.Namespace(
        prepared="x", what="expressoes", n=2, query="", direction="right",
        depth=2, top=30, indice="frequencia", min_freq=2)

    # Act
    parametros = run_extras._parametros_do_manifesto(args)

    # Assert
    assert set(parametros) == {"prepared", "what", "n", "query", "direction",
                               "depth", "top", "min_freq"}


def _preparar_textos(
    tmp_path: Path, rodar: Callable[..., int], monkeypatch: pytest.MonkeyPatch,
    textos: list[str], stopwords: tuple[str, ...] = (),
) -> Path:
    """Prepara um corpus inventado, um documento por texto, sem o R."""
    import run_prepare
    from labiialex_pipeline import rscript

    corpus = tmp_path / "corpus"
    corpus.mkdir()
    for indice, texto in enumerate(textos, start=1):
        (corpus / f"d{indice:02d}.txt").write_text(texto, encoding="utf-8")
    dicionario = tmp_path / "dicionario"
    dicionario.mkdir()
    for nome in ("lexique_pt.txt", "key.cfg"):
        (dicionario / nome).write_text(
            (FIXTURE_LEMA / nome).read_text(encoding="utf-8"), encoding="utf-8")
    argumentos = ["--corpus", str(corpus), "--out", str(tmp_path / "saida"),
                  "--dictionaries", str(dicionario), "--min-freq", "1"]
    if stopwords:
        caminho = tmp_path / "stopwords.txt"
        caminho.write_text("\n".join(stopwords) + "\n", encoding="utf-8")
        argumentos += ["--stopwords", str(caminho)]
    monkeypatch.setattr(rscript, "RSCRIPT", "rscript_que_nao_existe")
    assert rodar(run_prepare, *argumentos) == 0
    return tmp_path / "saida"


def test_main_expressoes_does_not_join_words_across_a_full_stop(
    tmp_path: Path, rodar: Callable[..., int], monkeypatch: pytest.MonkeyPatch,
) -> None:
    """RN-29 "febre. Dor" não vira candidato no pipeline."""
    # Arrange
    preparada = _preparar_textos(
        tmp_path, rodar, monkeypatch, ["Tive febre. Dor forte depois.",
                          "Tive febre. Dor forte, febre 12 dor.",
                          "Hoje sem queixa.", "Amanhã volto."])

    # Act
    code = rodar(run_extras, "--prepared", str(preparada), "--what", "expressoes")

    # Assert
    expressoes = {linha["expressao"] for linha in _ler_tabela(
        preparada / "extras" / CSV_DAS_EXPRESSOES)}
    assert code == 0
    assert {"tive febre", "dor forte"} <= expressoes
    assert not any("febre dor" in e or "forte febre" in e for e in expressoes)


def test_main_expressoes_never_writes_the_anonymization_marker(
    tmp_path: Path, rodar: Callable[..., int], monkeypatch: pytest.MonkeyPatch,
) -> None:
    """RN-29 Nenhum candidato do CSV nem do TXT traz o marcador anonmae."""
    # Arrange
    preparada = _preparar_textos(
        tmp_path, rodar, monkeypatch,
        ["A criança anonmae chorou ontem.", "A criança anonmae chorou hoje.",
         "A criança anonmae chorou cedo.", "Amanhã volto."])

    # Act
    code = rodar(run_extras, "--prepared", str(preparada), "--what", "expressoes")

    # Assert
    extras_dir = preparada / "extras"
    expressoes = [linha["expressao"]
                  for linha in _ler_tabela(extras_dir / CSV_DAS_EXPRESSOES)]
    txt = (extras_dir / TXT_DAS_EXPRESSOES).read_text(encoding="utf-8")
    assert code == 0
    assert expressoes
    assert not any("anon" in e for e in expressoes)
    assert "anon" not in txt


def test_main_expressoes_reloaded_txt_has_no_marker_form(
    tmp_path: Path, rodar: Callable[..., int], monkeypatch: pytest.MonkeyPatch,
) -> None:
    """O .txt relido pelo load_expressions não traz forma com marcador."""
    # Arrange
    preparada = _preparar_textos(
        tmp_path, rodar, monkeypatch,
        ["A criança anonmae chorou ontem.", "A criança anonmae chorou hoje.",
         "A criança anonmae chorou cedo.", "Amanhã volto."])
    rodar(run_extras, "--prepared", str(preparada), "--what", "expressoes")

    # Act
    relidas = PreprocessConfig.load_expressions(
        preparada / "extras" / TXT_DAS_EXPRESSOES)

    # Assert
    assert relidas
    assert not any(parte.startswith("anon")
                   for partes in relidas for parte in partes)
    assert not any("anon" in forma for forma in relidas.values())


#: Corpus inventado com palavras vazias na borda e CSV escrito à mão. N = 15
#: posições de bigrama e 9 de trigrama. dor forte e tive febre: pmi =
#: log2(2 x 15 / (2 x 2)), g2 da tabela (2, 0, 0, 13). plano de saúde: pmi =
#: log2(2 x 9² / (2 x 2 x 2)). o plano, plano de e de saúde (f = 2) têm borda
#: em palavra vazia e ficam fora.
TEXTOS_DA_BORDA = [
    "O plano de saúde cobre a consulta.", "O plano de saúde atrasou.",
    "Tive febre. Dor forte depois.", "Tive febre. Dor forte, febre.",
]
CSV_DA_BORDA = (
    "expressao;n;frequencia;n_uce;pmi;g2\n"
    "dor forte;2;2;2;2.906891;11.780234\n"
    "tive febre;2;2;2;2.906891;11.780234\n"
    "plano de saúde;3;2;2;4.339850;\n"
)


def test_main_expressoes_matches_hand_written_csv_with_inactive_borders(
    tmp_path: Path, rodar: Callable[..., int], monkeypatch: pytest.MonkeyPatch,
) -> None:
    """RN-29 Borda em palavra vazia fica fora, com o CSV escrito à mão."""
    # Arrange
    preparada = _preparar_textos(tmp_path, rodar, monkeypatch, TEXTOS_DA_BORDA,
                                 stopwords=("o", "a", "de"))

    # Act
    code = rodar(run_extras, "--prepared", str(preparada), "--what", "expressoes")

    # Assert
    extras_dir = preparada / "extras"
    assert code == 0
    assert (extras_dir / CSV_DAS_EXPRESSOES).read_text(
        encoding="utf-8") == CSV_DA_BORDA
    assert (extras_dir / TXT_DAS_EXPRESSOES).read_text(encoding="utf-8") == (
        "dor forte\ntive febre\nplano de saúde\n")


def test_main_expressoes_error_shows_uce_position_not_document_id(
    preparada: Path, rodar: Callable[..., int], monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """O erro dos trechos mostra a posição da UCE e o motivo, sem o id."""
    # Arrange: a segunda UCE tem tokens que o texto não reproduz
    segmentar = run_extras._segment

    def _segmentar_com_defeito(ucis, processor, info):  # noqa: ANN001, ANN202
        uces = segmentar(ucis, processor, info)
        uces[1] = Uce(uci_id="paciente_joao", index=0, text="dor forte",
                      tokens=["febre"])
        return uces

    monkeypatch.setattr(run_extras, "_segment", _segmentar_com_defeito)

    # Act
    code = rodar(run_extras, "--prepared", str(preparada), "--what", "expressoes")

    # Assert
    erro = capsys.readouterr().err
    assert code == 2
    assert "UCE 2 " in erro
    assert "joao" not in erro
    assert not (preparada / "extras" / CSV_DAS_EXPRESSOES).exists()


# ------------------------------------------------------------- resumo extrativo

#: CSV do resumo extrativo, na pasta ``extras``.
CSV_DO_RESUMO = "resumo_classes.csv"


def _manifesto_do_resumo(preparada: Path) -> Path:
    """Manifesto do resumo extrativo."""
    return preparada / run_extras.manifesto.caminho_relativo_manifesto(
        "extras", "resumo")


def _esperado_do_resumo(preparada: Path, n_frases: int) -> str:
    """CSV que as funções puras dão sobre os CSV da pasta preparada."""
    from labiialex_pipeline import resumo
    from labiialex_pipeline.corpus import text_tokens
    from labiialex_pipeline.reinert import CharacteristicTerm

    _, processor, _ = run_extras._load(preparada)
    classes = {linha["uce_id"]: int(linha["classe_py"])
               for linha in _ler_tabela(preparada / "chd" / "chd_classes.csv")}
    textos = _ler_tabela(preparada / "uce_texts.csv")
    termos: dict[int, list[CharacteristicTerm]] = {}
    for linha in _ler_tabela(preparada / "chd" / "characteristic_terms.csv"):
        termos.setdefault(int(linha["classe"]), []).append(CharacteristicTerm(
            form=linha["forma"], chi2=float(linha["qui2"]), sign=linha["sinal"],
            n_in_class=int(linha["n_classe"]), n_total=int(linha["n_total"])))

    def _lematizar(frase: str) -> list[str]:
        return [processor.lemma(t) for t in text_tokens(frase, processor)
                if processor.is_active(t)]

    blocos = []
    for classe in sorted({c for c in classes.values() if c > 0}):
        uces = [(linha["uce_id"], linha["texto"]) for linha in textos
                if classes.get(linha["uce_id"]) == classe]
        candidatas = resumo.montar_candidatas(uces, _lematizar)
        pontuadas = resumo.pontuar_frases(
            candidatas, resumo.termos_do_tema(termos[classe]))
        blocos.append((classe, resumo.selecionar_frases(pontuadas, n_frases)))
    return resumo.texto_do_csv(blocos)


def test_main_resumo_writes_csv_of_pure_functions_and_manifest(
    preparada: Path, rodar: Callable[..., int],
) -> None:
    """RN-31 O CSV é o das funções puras, e o manifesto tem o nome resumo."""
    # Act
    code = rodar(run_extras, "--prepared", str(preparada), "--what", "resumo")

    # Assert
    extras_dir = preparada / "extras"
    assert code == 0
    assert (extras_dir / CSV_DO_RESUMO).read_text(
        encoding="utf-8") == _esperado_do_resumo(preparada, 3)
    assert _manifesto_do_resumo(preparada).is_file()
    assert sorted(p.name for p in extras_dir.iterdir()) == [
        "manifesto_extras_resumo.json", CSV_DO_RESUMO]


@pytest.mark.parametrize("n_frases", [1, 2, 4])
def test_main_resumo_keeps_up_to_frases_per_class_ranked_from_one(
    preparada: Path, rodar: Callable[..., int], n_frases: int,
) -> None:
    # Act
    code = rodar(run_extras, "--prepared", str(preparada), "--what", "resumo",
                 "--frases", str(n_frases))

    # Assert
    linhas = _ler_tabela(preparada / "extras" / CSV_DO_RESUMO)
    classes = [int(linha["classe"]) for linha in linhas]
    assert code == 0
    assert classes == sorted(classes)
    assert set(classes) == {1, 2, 3}
    for classe in set(classes):
        posicoes = [int(linha["posicao"]) for linha in linhas
                    if int(linha["classe"]) == classe]
        assert posicoes == list(range(1, len(posicoes) + 1))
        assert len(posicoes) <= n_frases
    assert (preparada / "extras" / CSV_DO_RESUMO).read_text(
        encoding="utf-8") == _esperado_do_resumo(preparada, n_frases)


def test_main_resumo_takes_each_sentence_from_an_uce_of_its_class(
    preparada: Path, rodar: Callable[..., int],
) -> None:
    # Arrange
    classes = {linha["uce_id"]: linha["classe_py"]
               for linha in _ler_tabela(preparada / "chd" / "chd_classes.csv")}
    textos = {linha["uce_id"]: linha["texto"]
              for linha in _ler_tabela(preparada / "uce_texts.csv")}

    # Act
    code = rodar(run_extras, "--prepared", str(preparada), "--what", "resumo")

    # Assert
    linhas = _ler_tabela(preparada / "extras" / CSV_DO_RESUMO)
    assert code == 0
    assert linhas
    for linha in linhas:
        assert classes[linha["uce_id"]] == linha["classe"]
        assert linha["frase"] in textos[linha["uce_id"]]
        escore = float(linha["escore"])
        soma = float(linha["pagerank"]) + float(linha["sobreposicao"])
        assert escore == pytest.approx(soma, abs=2e-6)


#: Palavras seguidas de cada frase que não podem aparecer no console.
JANELA_DO_CONSOLE = 3


def _janelas(texto: str, tamanho: int = JANELA_DO_CONSOLE) -> list[str]:
    """Trechos de ``tamanho`` palavras seguidas do texto (o texto, se menor)."""
    palavras = texto.split()
    if len(palavras) <= tamanho:
        return [" ".join(palavras)] if palavras else []
    return [" ".join(palavras[k:k + tamanho])
            for k in range(len(palavras) - tamanho + 1)]


def _marcar_todas_as_frases(preparada: Path) -> list[str]:
    """Põe uma marca única no começo de cada frase de cada UCE.

    Returns:
        As marcas, na ordem do ``uce_texts.csv``.
    """
    from labiialex_pipeline.tokenize import split_sentences

    marcas: list[str] = []

    def _marcar(linha: dict[str, str]) -> dict[str, str]:
        frases = []
        for frase in split_sentences(linha["texto"]):
            marcas.append(f"zzmarca{len(marcas):04d}zz")
            frases.append(f"{marcas[-1]} {frase}")
        return {**linha, "texto": " ".join(frases)}

    _reescrever_tabela(preparada / "uce_texts.csv", lambda linha: True, _marcar)
    return marcas


@pytest.mark.parametrize("n_frases", ["3", "500"])
def test_main_resumo_console_shows_counts_and_warning_but_no_sentence(
    preparada: Path, rodar: Callable[..., int],
    capsys: pytest.CaptureFixture[str], n_frases: str,
) -> None:
    """RN-31 O console mostra caminho e contagens, nunca trecho de frase."""
    # Arrange: marca em cada frase e trechos especiais em algumas UCEs
    marcas = _marcar_todas_as_frases(preparada)
    _marcar_textos(preparada)
    textos = [linha["texto"] for linha in _ler_tabela(preparada / "uce_texts.csv")]

    # Act
    code = rodar(run_extras, "--prepared", str(preparada), "--what", "resumo",
                 "--frases", n_frases)

    # Assert
    saida = capsys.readouterr()
    console = saida.out + saida.err
    frases = [linha["frase"]
              for linha in _ler_tabela(preparada / "extras" / CSV_DO_RESUMO)]
    trechos = {janela for texto in textos + frases for janela in _janelas(texto)}
    assert code == 0
    assert frases
    assert any(marca in frase for marca in marcas for frase in frases)
    assert not [marca for marca in marcas if marca in console]
    assert not [trecho for trecho in trechos if trecho in console]
    assert not any(trecho in console for trecho in TRECHOS_ESPECIAIS)
    assert MARCA_NO_TEXTO not in console
    assert CSV_DO_RESUMO in console
    assert "classe 1: " in console
    assert any(linha.startswith(">>> AVISO") and "texto do corpus" in linha
               for linha in saida.out.splitlines())


@pytest.mark.parametrize("arquivo", ["chd_classes.csv", "characteristic_terms.csv"])
def test_main_resumo_without_chd_prints_error_and_returns_2(
    preparada: Path, rodar: Callable[..., int],
    capsys: pytest.CaptureFixture[str], arquivo: str,
) -> None:
    """RNF-08 Sem a CHD, para com ERRO e código 2, antes de gravar."""
    # Arrange
    (preparada / "chd" / arquivo).unlink()

    # Act
    code = rodar(run_extras, "--prepared", str(preparada), "--what", "resumo")

    # Assert
    err = capsys.readouterr().err
    assert code == 2
    assert err.startswith("ERRO:")
    assert arquivo in err
    assert not (preparada / "extras").exists()
    assert not _manifesto_do_resumo(preparada).exists()


def test_main_resumo_without_chd_does_not_read_dictionary(
    preparada: Path, rodar: Callable[..., int], monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Arrange: reler o corpus ou o dicionário quebra o teste
    def _nao_carregar(prepared: Path) -> None:
        raise AssertionError("sem a CHD, o resumo não relê o dicionário")

    monkeypatch.setattr(run_extras, "_load", _nao_carregar)
    (preparada / "chd" / "chd_classes.csv").unlink()

    # Act
    code = rodar(run_extras, "--prepared", str(preparada), "--what", "resumo")

    # Assert
    assert code == 2


def test_main_resumo_without_uce_texts_prints_error_and_returns_2(
    preparada: Path, rodar: Callable[..., int],
    capsys: pytest.CaptureFixture[str],
) -> None:
    # Arrange
    (preparada / "uce_texts.csv").unlink()

    # Act
    code = rodar(run_extras, "--prepared", str(preparada), "--what", "resumo")

    # Assert
    err = capsys.readouterr().err
    assert code == 2
    assert err.startswith("ERRO:")
    assert "uce_texts.csv" in err
    assert not (preparada / "extras").exists()


def test_main_resumo_with_class_uce_missing_text_returns_2_without_id(
    preparada: Path, rodar: Callable[..., int],
    capsys: pytest.CaptureFixture[str],
) -> None:
    """A CHD de outra preparação para antes de gravar, só com a contagem."""
    # Arrange: tira do uce_texts.csv uma UCE que está numa classe
    classes = {linha["uce_id"]: linha["classe_py"]
               for linha in _ler_tabela(preparada / "chd" / "chd_classes.csv")}
    caminho = preparada / "uce_texts.csv"
    linhas = _ler_tabela(caminho)
    tirada = next(linha["uce_id"] for linha in linhas
                  if classes.get(linha["uce_id"], "0") != "0")
    with caminho.open("w", encoding="utf-8", newline="") as arquivo:
        escritor = csv.writer(arquivo, delimiter=";")
        escritor.writerow(["uce_id", "texto"])
        escritor.writerows([linha["uce_id"], linha["texto"]] for linha in linhas
                           if linha["uce_id"] != tirada)

    # Act
    code = rodar(run_extras, "--prepared", str(preparada), "--what", "resumo")

    # Assert
    err = capsys.readouterr().err
    assert code == 2
    assert err.startswith("ERRO: 1 UCEs")
    assert tirada not in err
    assert not (preparada / "extras").exists()


def _reescrever_tabela(
    caminho: Path, manter: Callable[[dict[str, str]], bool],
    trocar: Callable[[dict[str, str]], dict[str, str]] = lambda linha: linha,
) -> None:
    """Regrava um CSV com ``;``, só com as linhas mantidas e trocadas."""
    with caminho.open(encoding="utf-8", newline="") as arquivo:
        leitor = csv.DictReader(arquivo, delimiter=";")
        colunas = list(leitor.fieldnames or [])
        linhas = [trocar(linha) for linha in leitor if manter(linha)]
    with caminho.open("w", encoding="utf-8", newline="") as arquivo:
        escritor = csv.DictWriter(arquivo, colunas, delimiter=";")
        escritor.writeheader()
        escritor.writerows(linhas)


def test_main_resumo_class_without_candidate_warns_and_goes_on(
    preparada: Path, rodar: Callable[..., int],
    capsys: pytest.CaptureFixture[str],
) -> None:
    # Arrange: as UCEs da classe 1 ficam sem texto
    classes = {linha["uce_id"]: linha["classe_py"]
               for linha in _ler_tabela(preparada / "chd" / "chd_classes.csv")}

    def _sem_texto(linha: dict[str, str]) -> dict[str, str]:
        if classes.get(linha["uce_id"]) == "1":
            return {**linha, "texto": ""}
        return linha

    _reescrever_tabela(preparada / "uce_texts.csv", lambda linha: True, _sem_texto)

    # Act
    code = rodar(run_extras, "--prepared", str(preparada), "--what", "resumo")

    # Assert
    out = capsys.readouterr().out
    linhas = _ler_tabela(preparada / "extras" / CSV_DO_RESUMO)
    assert code == 0
    assert {linha["classe"] for linha in linhas} == {"2", "3"}
    assert any(linha.startswith(">>> AVISO: classe 1 sem frase candidata")
               for linha in out.splitlines())


def test_main_resumo_class_without_theme_term_warns_and_goes_on(
    preparada: Path, rodar: Callable[..., int],
    capsys: pytest.CaptureFixture[str],
) -> None:
    # Arrange: a classe 2 perde as formas positivas
    _reescrever_tabela(
        preparada / "chd" / "characteristic_terms.csv",
        lambda linha: not (linha["classe"] == "2" and linha["sinal"] == "+"))

    # Act
    code = rodar(run_extras, "--prepared", str(preparada), "--what", "resumo")

    # Assert
    out = capsys.readouterr().out
    linhas = _ler_tabela(preparada / "extras" / CSV_DO_RESUMO)
    assert code == 0
    assert {linha["classe"] for linha in linhas} == {"1", "3"}
    assert any(linha.startswith(">>> AVISO: classe 2 sem termo do tema")
               for linha in out.splitlines())


def test_main_resumo_repeats_same_bytes(
    preparada: Path, rodar: Callable[..., int],
) -> None:
    # Arrange
    caminho = preparada / "extras" / CSV_DO_RESUMO
    rodar(run_extras, "--prepared", str(preparada), "--what", "resumo")
    primeira = caminho.read_bytes()

    # Act
    code = rodar(run_extras, "--prepared", str(preparada), "--what", "resumo")

    # Assert
    assert code == 0
    assert caminho.read_bytes() == primeira
    assert b"\r" not in primeira


def test_main_resumo_reads_dictionary_and_records_frases_in_manifest(
    preparada: Path, rodar: Callable[..., int],
) -> None:
    # Act
    code = rodar(run_extras, "--prepared", str(preparada), "--what", "resumo",
                 "--frases", "2")

    # Assert
    dados = json.loads(_manifesto_do_resumo(preparada).read_text(encoding="utf-8"))
    assert code == 0
    assert "resumo" in run_extras.LEEM_O_DICIONARIO
    assert '"frases": 2' in json.dumps(dados, ensure_ascii=False)


def test_parametros_do_manifesto_of_resumo_keep_frases_only() -> None:
    # Arrange
    args = run_extras.argparse.Namespace(
        prepared="x", what="resumo", n=2, query="", direction="right", depth=2,
        top=30, indice="frequencia", min_freq=2, frases=5)

    # Act
    parametros = run_extras._parametros_do_manifesto(args)

    # Assert
    assert set(parametros) == {"prepared", "what", "n", "query", "direction",
                               "depth", "top", "frases"}
    assert parametros["frases"] == 5


@pytest.mark.parametrize(
    "what", ["wordcloud", "ngrams", "wordtree", "heatmap", "yake",
             "corpus_colorido"])
def test_parametros_do_manifesto_of_other_extras_skip_frases(what: str) -> None:
    """O manifesto dos extras do run_all não ganha o --frases."""
    # Arrange
    args = run_extras.argparse.Namespace(
        prepared="x", what=what, n=2, query="", direction="right", depth=2,
        top=30, indice="frequencia", min_freq=2, frases=3)

    # Act
    parametros = run_extras._parametros_do_manifesto(args)

    # Assert
    assert set(parametros) == {"prepared", "what", "n", "query", "direction",
                               "depth", "top"}


def _cenario_do_lema(preparada: Path) -> dict[str, str]:
    """Troca textos, termos e a ordem da CHD por formas do fixture do lema.

    Classe 1: a primeira UCE ganha "fadez fasup. fasup fasupb." e a segunda
    "fadezum.", as outras ficam sem texto. ``fadez`` e ``fadezum`` têm o lema
    ``lemahom`` (ativo) e ``fasup`` e ``fasupb`` o lema ``lemasup``
    (suplementar). Classe 2: a primeira UCE ganha "fadez." e a segunda
    "fadezum.", com os mesmos lemas, e as outras ficam sem texto. As classes
    1 e 2 têm um termo só, ``lemahom``. Uma UCE da classe 3 vai para a classe
    0 com o texto "fadez fadezum.", e a classe 0 também ganha o termo. O
    ``chd_classes.csv`` fica em ordem inversa à do ``uce_texts.csv``.

    Returns:
        O ``uce_id`` de cada papel: ``u1a``, ``u1b``, ``u2a``, ``u2b``, ``z``.
    """
    caminho_chd = preparada / "chd" / "chd_classes.csv"
    classes = {linha["uce_id"]: linha["classe_py"]
               for linha in _ler_tabela(caminho_chd)}
    ordem = [linha["uce_id"] for linha in _ler_tabela(preparada / "uce_texts.csv")]
    da_classe = {c: [u for u in ordem if classes.get(u) == c] for c in "123"}
    papeis = {"u1a": da_classe["1"][0], "u1b": da_classe["1"][1],
              "u2a": da_classe["2"][0], "u2b": da_classe["2"][1],
              "z": da_classe["3"][0]}
    textos = {papeis["u1a"]: "fadez fasup. fasup fasupb.",
              papeis["u1b"]: "fadezum.", papeis["u2a"]: "fadez.",
              papeis["u2b"]: "fadezum.", papeis["z"]: "fadez fadezum."}

    def _texto(linha: dict[str, str]) -> dict[str, str]:
        if linha["uce_id"] in textos:
            return {**linha, "texto": textos[linha["uce_id"]]}
        if classes.get(linha["uce_id"]) in ("1", "2"):
            return {**linha, "texto": ""}
        return linha

    _reescrever_tabela(preparada / "uce_texts.csv", lambda linha: True, _texto)
    caminho_termos = preparada / "chd" / "characteristic_terms.csv"
    _reescrever_tabela(caminho_termos,
                       lambda linha: linha["classe"] not in ("1", "2"))
    with caminho_termos.open("a", encoding="utf-8", newline="") as arquivo:
        # a classe 0 ganha termo também, para entrar no resumo se não fosse
        # filtrada
        for classe in ("0", "1", "2"):
            arquivo.write(f"{classe};lemahom;50.0;+;2;2\n")
    with caminho_chd.open(encoding="utf-8", newline="") as arquivo:
        leitor = csv.DictReader(arquivo, delimiter=";")
        colunas = list(leitor.fieldnames or [])
        linhas = list(leitor)
    for linha in linhas:
        if linha["uce_id"] == papeis["z"]:
            linha["classe_py"] = "0"
    with caminho_chd.open("w", encoding="utf-8", newline="") as arquivo:
        escritor = csv.DictWriter(arquivo, colunas, delimiter=";")
        escritor.writeheader()
        escritor.writerows(reversed(linhas))
    return papeis


def test_main_resumo_gives_each_sentence_active_lemmas_of_the_preparation(
    preparada: Path, rodar: Callable[..., int],
    capsys: pytest.CaptureFixture[str],
) -> None:
    """RN-31 Lema do dicionário, só das formas ativas, na própria frase."""
    # Arrange: fasup e fasupb são suplementares, fadez e fadezum dão lemahom
    papeis = _cenario_do_lema(preparada)

    # Act
    code = rodar(run_extras, "--prepared", str(preparada), "--what", "resumo",
                 "--frases", "5")

    # Assert
    linhas = [linha for linha in _ler_tabela(preparada / "extras" / CSV_DO_RESUMO)
              if linha["classe"] == "1"]
    assert code == 0
    assert [(linha["uce_id"], linha["frase"], linha["termos_casados"],
             linha["pagerank"], linha["escore"]) for linha in linhas] == [
        (papeis["u1a"], "fadez fasup.", "lemahom", "0.500000", "1.500000"),
        (papeis["u1b"], "fadezum.", "lemahom", "0.500000", "1.500000"),
    ]
    assert "classe 1: " in capsys.readouterr().out


def test_main_resumo_skips_class_zero_and_follows_uce_texts_order(
    preparada: Path, rodar: Callable[..., int],
    capsys: pytest.CaptureFixture[str],
) -> None:
    """RN-31 Classe 0 fora, e o empate segue o uce_texts.csv, não a CHD."""
    # Arrange: o chd_classes.csv fica em ordem inversa à do uce_texts.csv
    papeis = _cenario_do_lema(preparada)

    # Act
    code = rodar(run_extras, "--prepared", str(preparada), "--what", "resumo",
                 "--frases", "500")

    # Assert
    linhas = _ler_tabela(preparada / "extras" / CSV_DO_RESUMO)
    assert code == 0
    assert {linha["classe"] for linha in linhas} == {"1", "2", "3"}
    assert papeis["z"] not in {linha["uce_id"] for linha in linhas}
    assert "classe 0" not in capsys.readouterr().out
    assert [linha["uce_id"] for linha in linhas if linha["classe"] == "2"] == [
        papeis["u2a"], papeis["u2b"]]


@pytest.mark.parametrize(("arquivo", "coluna"), [
    ("chd_classes.csv", "classe_py"), ("characteristic_terms.csv", "qui2"),
    ("characteristic_terms.csv", "n_total")])
def test_main_resumo_with_non_numeric_cell_prints_error_and_returns_2(
    preparada: Path, rodar: Callable[..., int],
    capsys: pytest.CaptureFixture[str], arquivo: str, coluna: str,
) -> None:
    """RNF-08 Célula não numérica para com ERRO e código 2, sem traceback."""
    # Arrange
    _reescrever_tabela(preparada / "chd" / arquivo, lambda linha: True,
                       lambda linha: {**linha, coluna: "não é número"})

    # Act
    code = rodar(run_extras, "--prepared", str(preparada), "--what", "resumo")

    # Assert
    err = capsys.readouterr().err
    assert code == 2
    assert err.startswith("ERRO:")
    assert coluna in err and arquivo in err
    assert "não é número" not in err
    assert not (preparada / "extras").exists()


# ------------------------------------------------- conceitos com dicionário

#: Arquivos dos conceitos, na pasta ``extras``.
CSV_DA_FREQUENCIA_DOS_CONCEITOS = "conceitos_frequencia.csv"
CSV_DAS_ARESTAS_DOS_CONCEITOS = "conceitos_arestas.csv"
GEXF_DOS_CONCEITOS = "conceitos.gexf"
ARQUIVOS_DOS_CONCEITOS = (CSV_DA_FREQUENCIA_DOS_CONCEITOS,
                          CSV_DAS_ARESTAS_DOS_CONCEITOS, GEXF_DOS_CONCEITOS)
#: Textos do corpus inventado do fixture do lema. fasup e fasupb têm o lema
#: suplementar lemasup, fadez e fadezum o lema ativo lemahom, faum o lema
#: ativo lemaum, e zebu e gnu ficam fora do léxico (ativas, sem conceito).
TEXTOS_DOS_CONCEITOS = [
    "fadez fasup fasup fasupb faum.", "fadezum zebu faum.", "faum fadez.",
    "zebu gnu.",
]
#: Dicionário dos textos acima: fadezum vira lemahom, que também é o lema de
#: fadez, FAUM vira lemaum, e fasup cai em lemasup, fora da matriz.
DICIONARIO_DOS_TEXTOS = "conceito;termo\nCalor;fadezum\nUnidade;FAUM\nSombra;fasup\n"


def _gravar_dicionario(pasta: Path, texto: str, nome: str = "conceitos.csv") -> Path:
    """Grava o dicionário de conceitos em UTF-8 e devolve o caminho."""
    caminho = pasta / nome
    caminho.write_bytes(texto.encode("utf-8"))
    return caminho


def _manifesto_dos_conceitos(preparada: Path) -> Path:
    """Manifesto dos conceitos."""
    return preparada / run_extras.manifesto.caminho_relativo_manifesto(
        "extras", "conceitos")


def _formas_mais_frequentes(preparada: Path, quantas: int) -> list[dict[str, str]]:
    """Linhas do forms.csv de maior frequência, desempate pela forma."""
    linhas = _ler_tabela(preparada / "forms.csv")
    return sorted(linhas, key=lambda l: (-int(l["frequencia"]), l["forme"]))[:quantas]


def _dicionario_do_synth(preparada: Path, tmp_path: Path) -> tuple[Path, dict]:
    """Dicionário com três conceitos das formas mais frequentes do synth.

    ``Ação`` tem as duas primeiras formas, ``Bem`` a terceira e ``Zelo`` a
    quarta. ``Nada`` tem só um termo fora da matriz.

    Returns:
        O caminho do dicionário e o conceito de cada forma da matriz.
    """
    formas = [linha["forme"] for linha in _formas_mais_frequentes(preparada, 4)]
    mapa = {formas[0]: "Ação", formas[1]: "Ação", formas[2]: "Bem",
            formas[3]: "Zelo"}
    linhas = [f"{conceito};{forma}" for forma, conceito in mapa.items()]
    linhas.append("Nada;palavrainexistentenocorpus")
    caminho = _gravar_dicionario(tmp_path, "conceito;termo\n"
                                 + "\n".join(linhas) + "\n")
    return caminho, mapa


def _sequencias_ativas(preparada: Path) -> list[list[str]]:
    """Lemas ativos de cada UCE, como a preparação os vê."""
    info, processor, ucis = run_extras._load(preparada)
    return [list(uce.active_lemmas)
            for uce in run_extras._segment(ucis, processor, info)]


def _arestas_em_laco(
    sequencias: list[list[str]], mapa: dict[str, str], janela: int,
) -> list[str]:
    """Linhas do CSV das arestas por predicado, janela a janela, par a par."""
    conceitos = sorted(set(mapa.values()))
    contagem = {(a, b): 0 for a in conceitos for b in conceitos if a < b}
    for lemas in sequencias:
        n = len(lemas)
        inicios = range(n - janela + 1) if n >= janela else range(min(n, 1))
        for inicio in inicios:
            trecho = lemas[inicio:inicio + janela]
            for a, b in contagem:
                if (any(mapa.get(lema) == a for lema in trecho)
                        and any(mapa.get(lema) == b for lema in trecho)):
                    contagem[a, b] += 1
    pares = sorted(((-n, a, b) for (a, b), n in contagem.items() if n > 0))
    return [f"{a};{b};{-n}" for n, a, b in pares]


def test_main_conceitos_writes_csvs_gexf_and_manifest_with_file_hash(
    preparada: Path, rodar: Callable[..., int], tmp_path: Path,
) -> None:
    """RN-32 Três saídas e o manifesto com o SHA-256 do dicionário."""
    # Arrange
    dicionario, _ = _dicionario_do_synth(preparada, tmp_path)

    # Act
    code = rodar(run_extras, "--prepared", str(preparada), "--what", "conceitos",
                 "--conceitos", str(dicionario))

    # Assert
    import hashlib

    extras_dir = preparada / "extras"
    dados = json.loads(_manifesto_dos_conceitos(preparada).read_text(
        encoding="utf-8"))
    assert code == 0
    assert all((extras_dir / nome).is_file() for nome in ARQUIVOS_DOS_CONCEITOS)
    assert {p.name for p in extras_dir.glob("*.png")} <= {
        "conceitos_frequencia.png", "conceitos_rede.png"}
    assert "conceitos" in run_extras.LEEM_O_DICIONARIO
    assert dados["dicionario"]["fonte"] == "em uso"
    assert dados["parametros"]["janela"] == 10
    assert "conceitos" not in dados["parametros"]
    assert dados["configuracao"]["conceitos"] == {
        "nome": "conceitos.csv", "tamanho": dicionario.stat().st_size,
        "sha256": hashlib.sha256(dicionario.read_bytes()).hexdigest()}
    assert str(tmp_path) not in json.dumps(dados, ensure_ascii=False)


def test_main_conceitos_frequencies_match_forms_csv_of_the_matrix(
    preparada: Path, rodar: Callable[..., int], tmp_path: Path,
) -> None:
    """RN-32 Ocorrências e UCEs batem com a frequência das formas da preparação."""
    # Arrange
    dicionario, _ = _dicionario_do_synth(preparada, tmp_path)
    formas = _formas_mais_frequentes(preparada, 4)

    # Act
    rodar(run_extras, "--prepared", str(preparada), "--what", "conceitos",
          "--conceitos", str(dicionario))

    # Assert
    linhas = {linha["conceito"]: linha for linha in _ler_tabela(
        preparada / "extras" / CSV_DA_FREQUENCIA_DOS_CONCEITOS)}
    assert list(linhas) == ["Ação", "Bem", "Zelo"]
    assert [linhas[c]["n_termos"] for c in linhas] == ["2", "1", "1"]
    assert int(linhas["Ação"]["ocorrencias"]) == (
        int(formas[0]["frequencia"]) + int(formas[1]["frequencia"]))
    assert (linhas["Bem"]["ocorrencias"], linhas["Bem"]["n_uce"]) == (
        formas[2]["frequencia"], formas[2]["n_uce"])
    assert (linhas["Zelo"]["ocorrencias"], linhas["Zelo"]["n_uce"]) == (
        formas[3]["frequencia"], formas[3]["n_uce"])
    assert max(int(formas[0]["n_uce"]), int(formas[1]["n_uce"])) <= int(
        linhas["Ação"]["n_uce"]) <= int(formas[0]["n_uce"]) + int(
        formas[1]["n_uce"])


@pytest.mark.parametrize("janela", [10, 3])
def test_main_conceitos_edges_equal_window_loop_over_active_lemmas(
    preparada: Path, rodar: Callable[..., int], tmp_path: Path, janela: int,
) -> None:
    """RN-32 Arestas iguais às de um laço por predicado sobre os lemas."""
    # Arrange
    dicionario, mapa = _dicionario_do_synth(preparada, tmp_path)

    # Act
    code = rodar(run_extras, "--prepared", str(preparada), "--what", "conceitos",
                 "--conceitos", str(dicionario), "--janela", str(janela))

    # Assert
    linhas = (preparada / "extras" / CSV_DAS_ARESTAS_DOS_CONCEITOS).read_text(
        encoding="utf-8").splitlines()
    esperado = _arestas_em_laco(_sequencias_ativas(preparada), mapa, janela)
    assert code == 0
    assert esperado
    assert linhas == ["conceito_a;conceito_b;janelas", *esperado]


def test_main_conceitos_gexf_reopens_with_concepts_and_window_weights(
    preparada: Path, rodar: Callable[..., int], tmp_path: Path,
) -> None:
    """RN-32 O GEXF reaberto traz os conceitos e as janelas."""
    # Arrange
    import networkx as nx

    dicionario, _ = _dicionario_do_synth(preparada, tmp_path)

    # Act
    rodar(run_extras, "--prepared", str(preparada), "--what", "conceitos",
          "--conceitos", str(dicionario))

    # Assert
    extras_dir = preparada / "extras"
    lido = nx.read_gexf(extras_dir / GEXF_DOS_CONCEITOS)
    rotulo = {no: d["label"] for no, d in lido.nodes(data=True)}
    frequencias = _ler_tabela(extras_dir / CSV_DA_FREQUENCIA_DOS_CONCEITOS)
    arestas = _ler_tabela(extras_dir / CSV_DAS_ARESTAS_DOS_CONCEITOS)
    assert [(d["label"], d["frequencia"]) for _, d in lido.nodes(data=True)] == [
        (linha["conceito"], int(linha["ocorrencias"])) for linha in frequencias]
    assert {frozenset((rotulo[u], rotulo[v])): d["weight"]
            for u, v, d in lido.edges(data=True)} == {
        frozenset((linha["conceito_a"], linha["conceito_b"])):
            float(linha["janelas"]) for linha in arestas}


def test_main_conceitos_uce_of_one_lemma_counts_its_concept(
    tmp_path: Path, rodar: Callable[..., int], monkeypatch: pytest.MonkeyPatch,
) -> None:
    """RN-32 A UCE de um lema ativo só conta a ocorrência e a UCE do conceito.

    "fadez fasup." tem um lema ativo (lemahom), e "faum." outro (lemaum).
    """
    # Arrange
    preparada = _preparar_textos(
        tmp_path, rodar, monkeypatch,
        ["fadez fasup.", "faum.", "fadez faum.", "zebu gnu."])
    dicionario = _gravar_dicionario(tmp_path, DICIONARIO_DOS_TEXTOS)

    # Act
    code = rodar(run_extras, "--prepared", str(preparada), "--what", "conceitos",
                 "--conceitos", str(dicionario))

    # Assert
    extras_dir = preparada / "extras"
    assert code == 0
    assert (extras_dir / CSV_DA_FREQUENCIA_DOS_CONCEITOS).read_text(
        encoding="utf-8") == (
        "conceito;n_termos;ocorrencias;n_uce\nCalor;1;2;2\nUnidade;1;2;2\n")
    assert (extras_dir / CSV_DAS_ARESTAS_DOS_CONCEITOS).read_text(
        encoding="utf-8") == "conceito_a;conceito_b;janelas\nCalor;Unidade;1\n"


@pytest.mark.parametrize(("janela", "janelas_do_par"), [(2, 2), (10, 3)])
def test_main_conceitos_inactive_form_takes_no_position_and_lemma_resolves(
    tmp_path: Path, rodar: Callable[..., int], monkeypatch: pytest.MonkeyPatch,
    janela: int, janelas_do_par: int,
) -> None:
    """RN-32 Na janela 2, fasup não separa fadez de faum, e zebu separa.

    fadezum resolve para lemahom, que também conta fadez. Com a janela 2, o
    par Calor;Unidade aparece no texto 1 (fasup é suplementar e não ocupa
    posição) e no 3, e não no 2 (zebu é ativa e fica entre os dois).
    """
    # Arrange
    preparada = _preparar_textos(tmp_path, rodar, monkeypatch,
                                 TEXTOS_DOS_CONCEITOS)
    dicionario = _gravar_dicionario(tmp_path, DICIONARIO_DOS_TEXTOS)

    # Act
    code = rodar(run_extras, "--prepared", str(preparada), "--what", "conceitos",
                 "--conceitos", str(dicionario), "--janela", str(janela))

    # Assert
    extras_dir = preparada / "extras"
    assert code == 0
    assert (extras_dir / CSV_DA_FREQUENCIA_DOS_CONCEITOS).read_text(
        encoding="utf-8") == (
        "conceito;n_termos;ocorrencias;n_uce\nCalor;1;3;3\nUnidade;1;3;3\n")
    assert (extras_dir / CSV_DAS_ARESTAS_DOS_CONCEITOS).read_text(
        encoding="utf-8") == (
        f"conceito_a;conceito_b;janelas\nCalor;Unidade;{janelas_do_par}\n")


def test_main_conceitos_term_outside_matrix_warns_with_lines_and_goes_on(
    tmp_path: Path, rodar: Callable[..., int], monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """RN-32 Termo fora da matriz dá aviso com o número da linha."""
    # Arrange
    preparada = _preparar_textos(tmp_path, rodar, monkeypatch,
                                 TEXTOS_DOS_CONCEITOS)
    dicionario = _gravar_dicionario(tmp_path, DICIONARIO_DOS_TEXTOS)
    capsys.readouterr()

    # Act
    code = rodar(run_extras, "--prepared", str(preparada), "--what", "conceitos",
                 "--conceitos", str(dicionario))

    # Assert
    avisos = [linha for linha in capsys.readouterr().out.splitlines()
              if linha.startswith(">>> AVISO")]
    assert code == 0
    assert any("1 termo" in aviso and "linha 4" in aviso for aviso in avisos)
    assert any("1 conceito" in aviso and "linha 4" in aviso for aviso in avisos)
    assert not any("fasup" in aviso or "Sombra" in aviso for aviso in avisos)


def test_main_conceitos_never_shows_terms_or_corpus_text(
    tmp_path: Path, rodar: Callable[..., int], monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """RN-32 Termos (que podem ser nomes) e texto do corpus ficam fora do console.

    As saídas só trazem nomes de conceito e números.
    """
    # Arrange: joaozinho está no corpus e no dicionário, mariazinha só no
    # dicionário
    textos = ["joaozinho chorou cedo.", "joaozinho chorou hoje.",
              "mamãe chegou cedo.", "mamãe chegou hoje."]
    preparada = _preparar_textos(tmp_path, rodar, monkeypatch, textos)
    dicionario = _gravar_dicionario(
        tmp_path, "conceito;termo\nPessoa;joaozinho\nPessoa;mariazinha\n"
                  "Família;mamãe\nTempo;cedo\n")
    capsys.readouterr()

    # Act
    code = rodar(run_extras, "--prepared", str(preparada), "--what", "conceitos",
                 "--conceitos", str(dicionario))

    # Assert
    saida = capsys.readouterr()
    console = saida.out + saida.err
    extras_dir = preparada / "extras"
    gravado = "".join((extras_dir / nome).read_text(encoding="utf-8")
                      for nome in ARQUIVOS_DOS_CONCEITOS)
    trechos = {janela for texto in textos for janela in _janelas(texto, 2)}
    assert code == 0
    for palavra in ("joaozinho", "mariazinha", "mamãe", "chorou", "cedo"):
        assert palavra not in console
        assert palavra not in gravado
    assert not [trecho for trecho in trechos if trecho in console]
    linhas = _ler_tabela(extras_dir / CSV_DA_FREQUENCIA_DOS_CONCEITOS)
    assert {linha["conceito"] for linha in linhas} == {"Pessoa", "Família", "Tempo"}
    assert all(linha[c].isdigit() for linha in linhas
               for c in ("n_termos", "ocorrencias", "n_uce"))


def test_main_conceitos_form_in_two_concepts_returns_2_and_writes_nothing(
    preparada: Path, rodar: Callable[..., int], tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """RN-32 RNF-08 ERRO com as linhas, sem o termo, e nada gravado."""
    # Arrange
    dicionario = _gravar_dicionario(
        tmp_path, "conceito;termo\nAlimento;comida\nCasa;criança\n"
                  "Cuidado;COMIDA\n")

    # Act
    code = rodar(run_extras, "--prepared", str(preparada), "--what", "conceitos",
                 "--conceitos", str(dicionario))

    # Assert
    err = capsys.readouterr().err
    assert code == 2
    assert err.startswith("ERRO:")
    assert "linhas 2 e 4" in err
    assert "comida" not in err.lower()
    assert not (preparada / "extras").exists()
    assert not _manifesto_dos_conceitos(preparada).exists()


@pytest.mark.parametrize("texto", [
    "conceito;termo\nNada;palavrainexistentenocorpus\n", "conceito;termo\n",
    "conceito;palavra\nAlimento;comida\n", "conceito;termo\nAlimento\n",
    "conceito;termo\nAli\x01mento;comida\n",
])
def test_main_conceitos_with_unusable_dictionary_returns_2_and_writes_nothing(
    preparada: Path, rodar: Callable[..., int], tmp_path: Path,
    capsys: pytest.CaptureFixture[str], texto: str,
) -> None:
    """RN-32 RNF-08 Dicionário sem uso ou inválido: ERRO e código 2."""
    # Arrange
    dicionario = _gravar_dicionario(tmp_path, texto)

    # Act
    code = rodar(run_extras, "--prepared", str(preparada), "--what", "conceitos",
                 "--conceitos", str(dicionario))

    # Assert
    assert code == 2
    assert capsys.readouterr().err.startswith("ERRO:")
    assert not (preparada / "extras").exists()


@pytest.mark.parametrize("argumentos", [
    (), ("--conceitos", "nao_existe.csv"), ("--janela", "1"),
])
def test_main_conceitos_without_file_or_with_window_1_returns_2(
    preparada: Path, rodar: Callable[..., int], tmp_path: Path,
    capsys: pytest.CaptureFixture[str], argumentos: tuple[str, ...],
) -> None:
    """RN-32 RNF-08 Sem --conceitos, arquivo ausente ou --janela 1: ERRO e código 2."""
    # Arrange
    dicionario, _ = _dicionario_do_synth(preparada, tmp_path)
    if "--conceitos" not in argumentos and "--janela" in argumentos:
        argumentos = (*argumentos, "--conceitos", str(dicionario))
    elif "--conceitos" in argumentos:
        argumentos = ("--conceitos", str(tmp_path / argumentos[1]))

    # Act
    code = rodar(run_extras, "--prepared", str(preparada), "--what", "conceitos",
                 *argumentos)

    # Assert
    assert code == 2
    assert capsys.readouterr().err.startswith("ERRO:")
    assert not (preparada / "extras").exists()


@pytest.mark.parametrize("janela", ["0", "-2", "dez"])
def test_main_conceitos_invalid_window_stops_at_argparse(
    preparada: Path, rodar: Callable[..., int], janela: str,
    capsys: pytest.CaptureFixture[str],
) -> None:
    # Act
    with pytest.raises(SystemExit) as saida:
        rodar(run_extras, "--prepared", str(preparada), "--what", "conceitos",
              "--conceitos", "x.csv", "--janela", janela)

    # Assert
    err = capsys.readouterr().err
    assert saida.value.code == 2
    assert "argument --janela" in err.splitlines()[-1]


def _bytes_dos_conceitos(preparada: Path) -> dict[str, bytes]:
    """Bytes das três saídas dos conceitos."""
    return {nome: (preparada / "extras" / nome).read_bytes()
            for nome in ARQUIVOS_DOS_CONCEITOS}


def test_main_conceitos_nfd_dictionary_gives_the_same_bytes(
    preparada: Path, rodar: Callable[..., int], tmp_path: Path,
) -> None:
    """RN-32 Conceito e termo em NFD dão os mesmos arquivos que em NFC."""
    # Arrange
    texto = "conceito;termo\nAção;comida\nCriação;criança\n"
    nfc = _gravar_dicionario(tmp_path, texto, "nfc.csv")
    nfd = _gravar_dicionario(tmp_path, unicodedata.normalize("NFD", texto),
                             "nfd.csv")
    rodar(run_extras, "--prepared", str(preparada), "--what", "conceitos",
          "--conceitos", str(nfc))
    esperado = _bytes_dos_conceitos(preparada)

    # Act
    code = rodar(run_extras, "--prepared", str(preparada), "--what", "conceitos",
                 "--conceitos", str(nfd))

    # Assert
    assert code == 0
    assert nfc.read_bytes() != nfd.read_bytes()
    assert _bytes_dos_conceitos(preparada) == esperado
    assert "Ação;" in esperado[CSV_DA_FREQUENCIA_DOS_CONCEITOS].decode("utf-8")


def test_main_conceitos_resolves_terms_like_the_query(
    preparada: Path, rodar: Callable[..., int], tmp_path: Path,
) -> None:
    """RN-32 Sinônimo do estudo e maiúsculas dão o mesmo resultado que a forma."""
    # Arrange
    _apontar_sinonimos(preparada, "variante;canonico\ncomidinha;comida\n")
    direto = _gravar_dicionario(tmp_path, "conceito;termo\nA;comida\nB;criança\n",
                                "direto.csv")
    variante = _gravar_dicionario(
        tmp_path, "conceito;termo\nA;Comidinha\nB;CRIANÇA\n", "variante.csv")
    rodar(run_extras, "--prepared", str(preparada), "--what", "conceitos",
          "--conceitos", str(direto))
    esperado = _bytes_dos_conceitos(preparada)

    # Act
    code = rodar(run_extras, "--prepared", str(preparada), "--what", "conceitos",
                 "--conceitos", str(variante))

    # Assert
    assert code == 0
    assert _bytes_dos_conceitos(preparada) == esperado


@pytest.mark.parametrize("semente", [0, 1, 2])
def test_main_conceitos_permuted_dictionary_gives_the_same_bytes(
    preparada: Path, rodar: Callable[..., int], tmp_path: Path, semente: int,
) -> None:
    """RN-32 RNF-01 A ordem das linhas do dicionário não muda as saídas."""
    # Arrange
    dicionario, _ = _dicionario_do_synth(preparada, tmp_path)
    cabecalho, *linhas = dicionario.read_text(encoding="utf-8").splitlines()
    rodar(run_extras, "--prepared", str(preparada), "--what", "conceitos",
          "--conceitos", str(dicionario))
    esperado = _bytes_dos_conceitos(preparada)
    Random(semente).shuffle(linhas)
    permutado = _gravar_dicionario(tmp_path, "\n".join([cabecalho, *linhas]) + "\n",
                                   "permutado.csv")

    # Act
    code = rodar(run_extras, "--prepared", str(preparada), "--what", "conceitos",
                 "--conceitos", str(permutado))

    # Assert
    assert code == 0
    assert _bytes_dos_conceitos(preparada) == esperado


def test_main_conceitos_repeats_same_bytes(
    preparada: Path, rodar: Callable[..., int], tmp_path: Path,
) -> None:
    """RNF-01 Duas rodadas gravam os mesmos bytes."""
    # Arrange
    dicionario, _ = _dicionario_do_synth(preparada, tmp_path)
    argumentos = ("--prepared", str(preparada), "--what", "conceitos",
                  "--conceitos", str(dicionario))
    rodar(run_extras, *argumentos)
    primeira = _bytes_dos_conceitos(preparada)

    # Act
    code = rodar(run_extras, *argumentos)

    # Assert
    assert code == 0
    assert _bytes_dos_conceitos(preparada) == primeira
    assert all(b"\r" not in dados for dados in primeira.values())


def test_main_conceitos_without_pair_writes_header_and_warns(
    preparada: Path, rodar: Callable[..., int], tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """RN-32 Sem par na janela, o CSV das arestas sai só com o cabeçalho."""
    # Arrange: um conceito só não forma par
    dicionario = _gravar_dicionario(tmp_path, "conceito;termo\nA;comida\n")

    # Act
    code = rodar(run_extras, "--prepared", str(preparada), "--what", "conceitos",
                 "--conceitos", str(dicionario))

    # Assert
    extras_dir = preparada / "extras"
    assert code == 0
    assert (extras_dir / CSV_DAS_ARESTAS_DOS_CONCEITOS).read_text(
        encoding="utf-8") == "conceito_a;conceito_b;janelas\n"
    assert (extras_dir / GEXF_DOS_CONCEITOS).is_file()
    assert any(linha.startswith(">>> AVISO") and "par" in linha
               for linha in capsys.readouterr().out.splitlines())


def test_parametros_do_manifesto_of_conceitos_keep_janela_and_conceitos() -> None:
    """RN-32 A janela fica nos parâmetros, e o arquivo sai deles pelo caminho."""
    # Arrange
    args = run_extras.argparse.Namespace(
        prepared="x", what="conceitos", n=2, query="", direction="right",
        depth=2, top=30, indice="frequencia", min_freq=2, frases=3,
        conceitos="d.csv", janela=7)

    # Act
    parametros = run_extras._parametros_do_manifesto(args)

    # Assert
    assert set(parametros) == {"prepared", "what", "n", "query", "direction",
                               "depth", "top", "conceitos", "janela"}
    assert "conceitos" in run_extras.manifesto.PARAMETROS_DE_CAMINHO
    assert set(run_extras.manifesto.parametros_efetivos(parametros)) == {
        "what", "n", "query", "direction", "depth", "top", "janela"}


@pytest.mark.parametrize(
    "what", ["wordcloud", "ngrams", "wordtree", "heatmap", "yake",
             "corpus_colorido", "associacoes", "resumo"])
def test_parametros_do_manifesto_of_other_extras_skip_conceitos_options(
    what: str,
) -> None:
    """RN-32 O manifesto dos outros extras não ganha o --janela nem o --conceitos."""
    # Arrange
    args = run_extras.argparse.Namespace(
        prepared="x", what=what, n=2, query="", direction="right", depth=2,
        top=30, indice="frequencia", min_freq=2, frases=3, conceitos=None,
        janela=10)

    # Act
    parametros = run_extras._parametros_do_manifesto(args)

    # Assert
    assert not {"janela", "conceitos"} & set(parametros)


# ------------------------------------------------------------------ keyness

#: Opções que só o keyness usa, fora do manifesto dos outros subcomandos.
OPCOES_DO_KEYNESS = {"classe", "variavel", "valor", "medida", "correcao"}


def _keyness(preparada: Path, nome: str) -> Path:
    """CSV do keyness na pasta ``extras``."""
    return preparada / "extras" / f"keyness_{nome}.csv"


def _manifesto_do_keyness(preparada: Path, nome: str) -> Path:
    """Manifesto do keyness, com o mesmo nome do CSV."""
    return preparada / run_extras.manifesto.caminho_relativo_manifesto(
        "extras", f"keyness_{nome}")


def _vocabulario(preparada: Path) -> list[str]:
    """Formas da matriz, na ordem das colunas do ``dtm.csv``."""
    with (preparada / "dtm.csv").open(encoding="utf-8", newline="") as arquivo:
        return next(csv.reader(arquivo, delimiter=";"))[1:]


def _ocorrencias_por_uce(preparada: Path) -> dict[str, dict[str, int]]:
    """Ocorrências das formas da matriz em cada UCE, por laço nos lemas."""
    vocabulario = set(_vocabulario(preparada))
    info, processor, ucis = run_extras._load(preparada)
    contagens: dict[str, dict[str, int]] = {}
    for uce in run_extras._segment(ucis, processor, info):
        por_forma = contagens.setdefault(uce.uce_id, {})
        for lema in uce.active_lemmas:
            if lema in vocabulario:
                por_forma[lema] = por_forma.get(lema, 0) + 1
    return contagens


def _esperado_por_laco(
    preparada: Path, alvo: set[str], referencia: set[str], min_freq: int = 3,
) -> tuple[dict[str, tuple[int, int]], int, int]:
    """Contagens (a, b) de cada forma que passa o corte e as margens."""
    por_uce = _ocorrencias_por_uce(preparada)
    soma: dict[str, list[int]] = {}
    for uce_id, por_forma in por_uce.items():
        lado = 0 if uce_id in alvo else 1 if uce_id in referencia else None
        if lado is None:
            continue
        for forma, n in por_forma.items():
            soma.setdefault(forma, [0, 0])[lado] += n
    mantidas = {f: (a, b) for f, (a, b) in soma.items() if a + b >= min_freq}
    return (mantidas, sum(a for a, _ in mantidas.values()),
            sum(b for _, b in mantidas.values()))


def _classes(preparada: Path) -> dict[str, str]:
    """Classe de cada UCE do ``chd_classes.csv``."""
    return {linha["uce_id"]: linha["classe_py"]
            for linha in _ler_tabela(preparada / "chd" / "chd_classes.csv")}


def _corpus_synth() -> Path:
    """Pasta do corpus sintético do repositório."""
    return Path(run_extras.__file__).resolve().parent / "corpus_synth"


def _nada_do_keyness_gravado(preparada: Path) -> bool:
    """Sem a pasta ``extras`` e sem CSV nem manifesto do keyness."""
    return (not (preparada / "extras").exists()
            and not list(preparada.rglob("*keyness*")))


def test_main_keyness_classe_writes_csv_and_manifest_with_the_same_name(
    preparada: Path, rodar: Callable[..., int],
) -> None:
    """RN-33 Um CSV e um manifesto com o mesmo nome, sem PNG, com o dicionário."""
    # Act
    code = rodar(run_extras, "--prepared", str(preparada), "--what", "keyness",
                 "--classe", "1")

    # Assert
    dados = json.loads(_manifesto_do_keyness(preparada, "classe_1").read_text(
        encoding="utf-8"))
    assert code == 0
    assert _keyness(preparada, "classe_1").is_file()
    assert [p.name for p in (preparada / "extras").glob("*.png")] == [
        "keyness_classe_1.png"]
    assert "keyness" in run_extras.LEEM_O_DICIONARIO
    assert dados["dicionario"]["fonte"] == "em uso"
    assert {chave: dados["parametros"][chave] for chave in (
        "classe", "variavel", "valor", "medida", "correcao", "min_freq", "top")} == {
        "classe": 1, "variavel": None, "valor": None, "medida": "lr",
        "correcao": "padrao", "min_freq": 3, "top": 20}


def test_main_keyness_classe_counts_equal_a_loop_with_class_0_in_reference(
    preparada: Path, rodar: Callable[..., int],
) -> None:
    """RN-33 Classe 0 entra na referência, e as contagens são as de um laço."""
    # Arrange: duas UCEs da classe 3 vão para a classe 0
    classes = _classes(preparada)
    da_classe_3 = [u for u, c in classes.items() if c == "3"][:2]
    _reescrever_tabela(
        preparada / "chd" / "chd_classes.csv", lambda linha: True,
        lambda linha: ({**linha, "classe_py": "0"}
                       if linha["uce_id"] in da_classe_3 else linha))
    classes = _classes(preparada)
    alvo = {u for u, c in classes.items() if c == "1"}
    esperado, tokens_alvo, tokens_ref = _esperado_por_laco(
        preparada, alvo, set(classes) - alvo)
    sem_classe_0, _, _ = _esperado_por_laco(
        preparada, alvo, {u for u, c in classes.items() if c not in ("0", "1")})

    # Act
    code = rodar(run_extras, "--prepared", str(preparada), "--what", "keyness",
                 "--classe", "1", "--medida", "chi2", "--correcao", "nenhuma")

    # Assert
    from scipy.stats import chi2_contingency

    linhas = _ler_tabela(_keyness(preparada, "classe_1"))
    assert code == 0
    assert {l["forma"]: (int(l["n_alvo"]), int(l["n_referencia"]))
            for l in linhas} == esperado
    assert esperado != sem_classe_0
    for linha in linhas:
        a, b = esperado[linha["forma"]]
        valor = chi2_contingency([[a, b], [tokens_alvo - a, tokens_ref - b]],
                                 correction=False).statistic
        assert abs(float(linha["estatistica"])) == pytest.approx(valor, abs=1e-6)
        assert float(linha["por_milhao_alvo"]) == pytest.approx(
            a / tokens_alvo * 1e6, abs=1e-6)


def test_main_keyness_recount_totals_equal_forms_csv(preparada: Path) -> None:
    """RN-33 A recontagem por UCE soma a frequência de cada forma do forms.csv."""
    # Act
    por_uce = _ocorrencias_por_uce(preparada)

    # Assert
    total: dict[str, int] = {}
    for por_forma in por_uce.values():
        for forma, n in por_forma.items():
            total[forma] = total.get(forma, 0) + n
    assert total == {linha["forme"]: int(linha["frequencia"])
                     for linha in _ler_tabela(preparada / "forms.csv")}


def test_main_keyness_variavel_drops_empty_values_from_both_sides(
    preparada: Path, rodar: Callable[..., int],
    capsys: pytest.CaptureFixture[str],
) -> None:
    """RN-33 UCE de valor vazio fica fora do alvo e da referência, com aviso."""
    # Arrange: três UCEs ficam sem tema, uma de cada valor
    meta = _ler_tabela(preparada / "uce_meta.csv")
    vazias = {next(l["uce_id"] for l in meta if l["tema"] == valor)
              for valor in {l["tema"] for l in meta}}
    _reescrever_tabela(preparada / "uce_meta.csv", lambda linha: True,
                       lambda linha: ({**linha, "tema": ""}
                                      if linha["uce_id"] in vazias else linha))
    matriz = set(_classes(preparada))
    tema = {l["uce_id"]: l["tema"] for l in _ler_tabela(preparada / "uce_meta.csv")}
    alvo = {u for u in matriz if tema[u] == "familia"}
    referencia = {u for u in matriz if tema[u] not in ("familia", "")}
    esperado, _, _ = _esperado_por_laco(preparada, alvo, referencia)

    # Act
    code = rodar(run_extras, "--prepared", str(preparada), "--what", "keyness",
                 "--variavel", "tema", "--valor", "familia")

    # Assert
    out = capsys.readouterr().out
    linhas = _ler_tabela(_keyness(preparada, "tema_familia"))
    assert code == 0
    assert {l["forma"]: (int(l["n_alvo"]), int(l["n_referencia"]))
            for l in linhas} == esperado
    assert f"{len(vazias & matriz)} UCEs da matriz sem valor de tema" in out
    assert _manifesto_do_keyness(preparada, "tema_familia").is_file()


def test_main_keyness_nfd_value_gives_the_same_bytes(
    preparada: Path, rodar: Callable[..., int],
) -> None:
    """RNF-01 O valor pedido em NFD acha as UCEs gravadas em NFC."""
    # Arrange
    _reescrever_tabela(
        preparada / "uce_meta.csv", lambda linha: True,
        lambda linha: {**linha, "tema": linha["tema"].replace(
            "familia", "família")})
    nfd = unicodedata.normalize("NFD", "família")

    # Act
    code_nfc = rodar(run_extras, "--prepared", str(preparada), "--what",
                     "keyness", "--variavel", "tema", "--valor", "família")
    nfc = _keyness(preparada, "tema_familia").read_bytes()
    code_nfd = rodar(run_extras, "--prepared", str(preparada), "--what",
                     "keyness", "--variavel", "tema", "--valor", nfd)

    # Assert
    assert (code_nfc, code_nfd) == (0, 0)
    assert _keyness(preparada, "tema_familia").read_bytes() == nfc
    assert len(nfc.splitlines()) > 1


def test_main_keyness_warns_when_another_target_had_the_same_file(
    preparada: Path, rodar: Callable[..., int],
    capsys: pytest.CaptureFixture[str],
) -> None:
    """RN-33 F e f dão o mesmo keyness_tema_f.csv: a segunda chamada avisa."""
    # Arrange
    trocas = {"familia": "F", "alimentacao": "f"}
    _reescrever_tabela(preparada / "uce_meta.csv", lambda linha: True,
                       lambda linha: {**linha, "tema": trocas.get(
                           linha["tema"], linha["tema"])})
    rodar(run_extras, "--prepared", str(preparada), "--what", "keyness",
          "--variavel", "tema", "--valor", "F")
    capsys.readouterr()

    # Act
    code = rodar(run_extras, "--prepared", str(preparada), "--what", "keyness",
                 "--variavel", "tema", "--valor", "f")
    segunda = capsys.readouterr().out
    rodar(run_extras, "--prepared", str(preparada), "--what", "keyness",
          "--variavel", "tema", "--valor", "f")
    terceira = capsys.readouterr().out

    # Assert
    aviso = "eram de outro alvo com o mesmo nome de arquivo"
    assert code == 0
    assert aviso in segunda
    assert aviso not in terceira


def test_main_keyness_manifest_keeps_variable_and_value_in_nfc(
    preparada: Path, rodar: Callable[..., int],
) -> None:
    """RN-33 Variável e valor digitados em NFD entram em NFC no manifesto."""
    # Arrange
    _reescrever_tabela(
        preparada / "uce_meta.csv", lambda linha: True,
        lambda linha: {**linha, "tema": linha["tema"].replace(
            "familia", "família")})

    # Act
    code = rodar(run_extras, "--prepared", str(preparada), "--what", "keyness",
                 "--variavel", unicodedata.normalize("NFD", "tema"),
                 "--valor", unicodedata.normalize("NFD", "família"))

    # Assert
    dados = json.loads(_manifesto_do_keyness(preparada, "tema_familia").read_text(
        encoding="utf-8"))
    assert code == 0
    assert dados["parametros"]["valor"] == "família"
    assert unicodedata.is_normalized("NFC", dados["parametros"]["valor"])


def test_main_keyness_nfd_cells_of_uce_meta_match_the_nfc_value(
    preparada: Path, rodar: Callable[..., int],
) -> None:
    """RN-33 Células do uce_meta.csv em NFD acham o valor pedido em NFC."""
    # Arrange
    def _com_acento(forma: str) -> Callable[[dict[str, str]], dict[str, str]]:
        return lambda linha: {**linha, "tema": unicodedata.normalize(
            forma, linha["tema"].replace("familia", "família"))}

    _reescrever_tabela(preparada / "uce_meta.csv", lambda linha: True,
                       _com_acento("NFC"))
    rodar(run_extras, "--prepared", str(preparada), "--what", "keyness",
          "--variavel", "tema", "--valor", "família")
    com_nfc = _keyness(preparada, "tema_familia").read_bytes()
    _reescrever_tabela(preparada / "uce_meta.csv", lambda linha: True,
                       _com_acento("NFD"))

    # Act
    code = rodar(run_extras, "--prepared", str(preparada), "--what", "keyness",
                 "--variavel", "tema", "--valor", "família")

    # Assert
    assert code == 0
    assert _keyness(preparada, "tema_familia").read_bytes() == com_nfc
    assert len(com_nfc.splitlines()) > 1


@pytest.mark.parametrize("semente", [0, 1, 2])
def test_main_keyness_permuted_tables_give_the_same_bytes(
    preparada: Path, rodar: Callable[..., int], semente: int,
) -> None:
    """RNF-01 A ordem das linhas do chd_classes.csv e do uce_meta.csv não conta."""
    # Arrange
    rodar(run_extras, "--prepared", str(preparada), "--what", "keyness",
          "--classe", "2")
    rodar(run_extras, "--prepared", str(preparada), "--what", "keyness",
          "--variavel", "tema", "--valor", "sintomas")
    antes = {nome: _keyness(preparada, nome).read_bytes()
             for nome in ("classe_2", "tema_sintomas")}
    for caminho in (preparada / "chd" / "chd_classes.csv",
                    preparada / "uce_meta.csv"):
        cabecalho, *linhas = caminho.read_text(encoding="utf-8").splitlines()
        Random(semente).shuffle(linhas)
        caminho.write_text("\n".join([cabecalho, *linhas]) + "\n",
                           encoding="utf-8")

    # Act
    rodar(run_extras, "--prepared", str(preparada), "--what", "keyness",
          "--classe", "2")
    rodar(run_extras, "--prepared", str(preparada), "--what", "keyness",
          "--variavel", "tema", "--valor", "sintomas")

    # Assert
    assert {nome: _keyness(preparada, nome).read_bytes() for nome in antes} == antes


def test_main_keyness_repeats_same_bytes(
    preparada: Path, rodar: Callable[..., int],
) -> None:
    """RNF-01 Duas rodadas dão o mesmo CSV."""
    # Act
    rodar(run_extras, "--prepared", str(preparada), "--what", "keyness",
          "--classe", "3")
    primeira = _keyness(preparada, "classe_3").read_bytes()
    rodar(run_extras, "--prepared", str(preparada), "--what", "keyness",
          "--classe", "3")

    # Assert
    assert _keyness(preparada, "classe_3").read_bytes() == primeira


def test_main_keyness_counts_lemmas_and_skips_inactive_forms(
    tmp_path: Path, rodar: Callable[..., int], monkeypatch: pytest.MonkeyPatch,
) -> None:
    """RN-33 Conta o lema ativo (fadez e fadezum somam em lemahom), não o suplementar.

    Alvo: textos 1 e 3. Referência: texto 2 (classe 2) e texto 4 (classe 0).
    """
    # Arrange
    preparada = _preparar_textos(tmp_path, rodar, monkeypatch,
                                 TEXTOS_DOS_CONCEITOS)
    cabecalho, *uces = (preparada / "uce_meta.csv").read_text(
        encoding="utf-8").splitlines()
    (preparada / "chd").mkdir()
    (preparada / "chd" / "chd_classes.csv").write_text(
        f"{cabecalho};classe_py\n" + "".join(
            f"{u};{c}\n" for u, c in zip(uces, ("1", "2", "1", "0"))),
        encoding="utf-8")
    (preparada / "chd" / "comparison.json").write_text(
        json.dumps({"n_forms": len(_vocabulario(preparada))}), encoding="utf-8")
    (preparada / "chd" / "manifesto_chd.json").write_text("{}", encoding="utf-8")

    # Act
    code = rodar(run_extras, "--prepared", str(preparada), "--what", "keyness",
                 "--classe", "1", "--min-freq", "1")

    # Assert
    linhas = _ler_tabela(_keyness(preparada, "classe_1"))
    assert code == 0
    assert len(uces) == 4
    assert {l["forma"]: (l["n_alvo"], l["n_referencia"]) for l in linhas} == {
        "lemahom": ("2", "1"), "lemaum": ("2", "1"), "zebu": ("0", "2"),
        "gnu": ("0", "1")}


def test_main_keyness_console_lists_top_forms_of_each_side_without_text(
    preparada: Path, rodar: Callable[..., int],
    capsys: pytest.CaptureFixture[str],
) -> None:
    """RN-33 O console traz caminho, contagens e até --top formas de cada lado."""
    # Act
    code = rodar(run_extras, "--prepared", str(preparada), "--what", "keyness",
                 "--classe", "1", "--top", "3")

    # Assert
    out, err = capsys.readouterr()
    linhas = _ler_tabela(_keyness(preparada, "classe_1"))
    do_alvo = [l["forma"] for l in linhas if l["lado"] == "alvo"][:3]
    da_ref = [l["forma"] for l in reversed(linhas) if l["lado"] == "referencia"][:3]
    listadas = [linha.split()[-1] for linha in out.splitlines()
                if linha.startswith("    ")]
    assert code == 0
    assert str(_keyness(preparada, "classe_1")) in out
    assert listadas == do_alvo + da_ref
    textos = [p.read_text(encoding="utf-8").lower()
              for p in _corpus_synth().glob("*.txt")]
    janelas = {j for texto in textos for j in _janelas(texto)}
    assert not [j for j in janelas if j in out or j in err]


@pytest.mark.parametrize("argumentos", [
    (),
    ("--classe", "1", "--variavel", "tema", "--valor", "familia"),
    ("--variavel", "tema"),
    ("--valor", "familia"),
    ("--classe", "1", "--valor", "familia"),
    ("--variavel", "inexistente", "--valor", "x"),
    ("--variavel", "n_tokens", "--valor", "40"),
    ("--variavel", "tema", "--valor", "valor_que_nao_existe"),
    ("--variavel", "tema", "--valor", ""),
    ("--classe", "99"),
    ("--classe", "1", "--medida", "chi2", "--correcao", "williams"),
    ("--classe", "1", "--min-freq", "1000000"),
])
def test_main_keyness_invalid_target_or_options_return_2_and_write_nothing(
    preparada: Path, rodar: Callable[..., int],
    capsys: pytest.CaptureFixture[str], argumentos: tuple[str, ...],
) -> None:
    """RN-33 Alvo inválido, chi2 com Williams ou alvo vazio no corte: código 2."""
    # Act
    code = rodar(run_extras, "--prepared", str(preparada), "--what", "keyness",
                 *argumentos)

    # Assert
    assert code == 2
    assert capsys.readouterr().err.startswith("ERRO: ")
    assert _nada_do_keyness_gravado(preparada)


def test_main_keyness_uce_without_chd_line_returns_2_and_writes_nothing(
    preparada: Path, rodar: Callable[..., int],
    capsys: pytest.CaptureFixture[str],
) -> None:
    """RN-33 UCE da matriz sem linha no chd_classes.csv: a CHD é de outra
    preparação, e o keyness para."""
    # Arrange: uma UCE da classe 2 some do chd_classes.csv
    tirada = next(u for u, c in _classes(preparada).items() if c == "2")
    _reescrever_tabela(preparada / "chd" / "chd_classes.csv",
                       lambda linha: linha["uce_id"] != tirada)

    # Act
    code = rodar(run_extras, "--prepared", str(preparada), "--what", "keyness",
                 "--classe", "1")

    # Assert
    err = capsys.readouterr().err
    assert code == 2
    assert err.startswith("ERRO: ") and "run_chd.py" in err
    assert tirada not in err
    assert _nada_do_keyness_gravado(preparada)


def test_main_keyness_matrix_uce_missing_from_resegmentation_returns_2(
    preparada: Path, rodar: Callable[..., int],
    capsys: pytest.CaptureFixture[str],
) -> None:
    """RN-33 UCE da matriz que o corpus não produz: ERRO, código 2, nada gravado."""
    # Arrange: uma UCE inventada entra no dtm.csv, no uce_meta.csv e na classe 1
    falsa = "ZZZ99__uce0000"
    dtm = preparada / "dtm.csv"
    n_formas = len(_vocabulario(preparada))
    with dtm.open("a", encoding="utf-8") as arquivo:
        arquivo.write(";".join([falsa, *["1"] * n_formas]) + "\n")
    for caminho in (preparada / "uce_meta.csv",
                    preparada / "chd" / "chd_classes.csv"):
        colunas = list(_ler_tabela(caminho)[0])
        with caminho.open("a", encoding="utf-8", newline="") as arquivo:
            csv.DictWriter(arquivo, colunas, delimiter=";").writerow(
                {c: falsa if c == "uce_id" else "1" if c == "classe_py" else ""
                 for c in colunas})

    # Act
    code = rodar(run_extras, "--prepared", str(preparada), "--what", "keyness",
                 "--classe", "1")

    # Assert
    err = capsys.readouterr().err
    assert code == 2
    assert err.startswith("ERRO: 1 UCEs da matriz não aparecem na resegmentação")
    assert falsa not in err
    assert _nada_do_keyness_gravado(preparada)


def test_main_keyness_one_form_after_the_cut_returns_2(
    preparada: Path, rodar: Callable[..., int],
    capsys: pytest.CaptureFixture[str],
) -> None:
    """RN-33 Corte que deixa uma forma só: ERRO, código 2, nada gravado."""
    # Arrange: o corte logo acima da segunda maior frequência
    frequencias = sorted((int(l["frequencia"]) for l in _ler_tabela(
        preparada / "forms.csv")), reverse=True)
    assert frequencias[0] > frequencias[1]

    # Act
    code = rodar(run_extras, "--prepared", str(preparada), "--what", "keyness",
                 "--classe", "1", "--min-freq", str(frequencias[1] + 1))

    # Assert
    err = capsys.readouterr().err
    assert code == 2
    assert err.startswith("ERRO: ")
    assert "Traceback" not in err
    assert _nada_do_keyness_gravado(preparada)


def test_main_keyness_empty_reference_returns_2(
    preparada: Path, rodar: Callable[..., int],
    capsys: pytest.CaptureFixture[str],
) -> None:
    """RN-33 Com todas as UCEs no mesmo valor, a referência fica vazia: código 2."""
    # Arrange
    _reescrever_tabela(preparada / "uce_meta.csv", lambda linha: True,
                       lambda linha: {**linha, "tema": "unico"})

    # Act
    code = rodar(run_extras, "--prepared", str(preparada), "--what", "keyness",
                 "--variavel", "tema", "--valor", "unico")

    # Assert
    assert code == 2
    assert "referência" in capsys.readouterr().err
    assert _nada_do_keyness_gravado(preparada)


def test_main_keyness_classe_without_chd_returns_2(
    preparada: Path, rodar: Callable[..., int],
    capsys: pytest.CaptureFixture[str],
) -> None:
    """RN-33 Sem a CHD, o alvo por classe para antes de ler o dicionário."""
    # Arrange
    (preparada / "chd" / "chd_classes.csv").unlink()

    # Act
    code = rodar(run_extras, "--prepared", str(preparada), "--what", "keyness",
                 "--classe", "1")

    # Assert
    assert code == 2
    assert "run_chd.py" in capsys.readouterr().err
    assert _nada_do_keyness_gravado(preparada)


def test_main_keyness_invalid_class_stops_at_argparse(
    preparada: Path, rodar: Callable[..., int],
) -> None:
    """RN-33 --classe 0 para no argparse: a classe 0 só entra na referência."""
    # Act / Assert
    with pytest.raises(SystemExit) as saida:
        rodar(run_extras, "--prepared", str(preparada), "--what", "keyness",
              "--classe", "0")
    assert saida.value.code == 2
    assert _nada_do_keyness_gravado(preparada)


def test_main_other_subcommands_keep_top_30_and_min_freq_2(
    preparada: Path, rodar: Callable[..., int],
) -> None:
    """RN-33 Os padrões do keyness (20 e 3) não mudam os dos outros subcomandos."""
    # Act
    rodar(run_extras, "--prepared", str(preparada), "--what", "ngram_net")

    # Assert
    caminho = preparada / run_extras.manifesto.caminho_relativo_manifesto(
        "extras", run_extras._nome_da_rede_ngramas(2, "frequencia"))
    dados = json.loads(caminho.read_text(encoding="utf-8"))
    assert (dados["parametros"]["top"], dados["parametros"]["min_freq"]) == (30, 2)
    assert not OPCOES_DO_KEYNESS & set(dados["parametros"])


def test_parametros_do_manifesto_of_keyness_keep_its_options() -> None:
    # Arrange
    args = run_extras.argparse.Namespace(
        prepared="x", what="keyness", n=2, query="", direction="right", depth=2,
        top=20, indice="frequencia", min_freq=3, frases=3, conceitos=None,
        janela=10, classe=None, variavel="tema", valor="familia", medida="lr",
        correcao="padrao")

    # Act
    parametros = run_extras._parametros_do_manifesto(args)

    # Assert
    assert set(parametros) == {"prepared", "what", "n", "query", "direction",
                               "depth", "top", "min_freq", *OPCOES_DO_KEYNESS}


@pytest.mark.parametrize(
    "what", ["wordcloud", "ngrams", "wordtree", "heatmap", "yake",
             "corpus_colorido", "associacoes", "resumo", "conceitos",
             "ngram_net", "expressoes"])
def test_parametros_do_manifesto_of_other_extras_skip_keyness_options(
    what: str,
) -> None:
    """RN-33 O manifesto dos outros extras não ganha as opções do keyness."""
    # Arrange
    args = run_extras.argparse.Namespace(
        prepared="x", what=what, n=2, query="", direction="right", depth=2,
        top=30, indice="frequencia", min_freq=2, frases=3, conceitos=None,
        janela=10, classe=None, variavel=None, valor=None, medida="lr",
        correcao="padrao")

    # Act
    parametros = run_extras._parametros_do_manifesto(args)

    # Assert
    assert not OPCOES_DO_KEYNESS & set(parametros)


# --------------------------------------------------------------------- ppmi

#: Opções que só o PPMI usa, fora do manifesto dos outros subcomandos.
OPCOES_DO_PPMI = {"alpha", "min_cooc"}
#: Nome do CSV e do manifesto do PPMI.
NOME_DO_PPMI = "ppmi_pares"


def _ppmi(preparada: Path) -> Path:
    """CSV dos pares do PPMI na pasta ``extras``."""
    return preparada / "extras" / f"{NOME_DO_PPMI}.csv"


def _manifesto_do_ppmi(preparada: Path) -> Path:
    """Manifesto do PPMI, com o mesmo nome do CSV."""
    return preparada / run_extras.manifesto.caminho_relativo_manifesto(
        "extras", NOME_DO_PPMI)


def _esperado_do_ppmi(
    preparada: Path, alpha: float = 0.75, min_cooc: int = 2, top: int = 200,
) -> str:
    """CSV que a função pura dá sobre o dtm.csv da pasta preparada."""
    with (preparada / "dtm.csv").open(encoding="utf-8", newline="") as arquivo:
        cabecalho, *linhas = list(csv.reader(arquivo, delimiter=";"))
    matriz = np.array([[int(v) for v in linha[1:]] for linha in linhas])
    resultado = run_extras.ppmi.calcular_ppmi(matriz, cabecalho[1:], alpha,
                                              min_cooc, top)
    return run_extras.ppmi.texto_do_csv(resultado.pares)


def _nada_do_ppmi_gravado(preparada: Path) -> bool:
    """Sem a pasta ``extras`` e sem CSV nem manifesto do PPMI."""
    return (not (preparada / "extras").exists()
            and not list(preparada.rglob("*ppmi*")))


def _regravar_dtm(
    preparada: Path, linhas: list[list[str]],
) -> None:
    """Regrava o ``dtm.csv`` da cópia com as linhas dadas (cabeçalho junto)."""
    (preparada / "dtm.csv").write_text(
        "\n".join(";".join(linha) for linha in linhas) + "\n", encoding="utf-8")


def _ler_dtm(preparada: Path) -> list[list[str]]:
    """Linhas do ``dtm.csv`` da cópia, com o cabeçalho."""
    with (preparada / "dtm.csv").open(encoding="utf-8", newline="") as arquivo:
        return list(csv.reader(arquivo, delimiter=";"))


def test_main_ppmi_writes_csv_and_manifest_with_the_same_name(
    preparada: Path, rodar: Callable[..., int], monkeypatch: pytest.MonkeyPatch,
) -> None:
    """RN-34 CSV igual ao da função pura, manifesto, sem PNG e sem reler o corpus."""
    # Arrange: reler o corpus ou o dicionário quebra o teste
    def _nao_carregar(prepared: Path) -> None:
        raise AssertionError("o PPMI não relê o corpus nem o dicionário")

    monkeypatch.setattr(run_extras, "_load", _nao_carregar)

    # Act
    code = rodar(run_extras, "--prepared", str(preparada), "--what", "ppmi")

    # Assert
    texto = _ppmi(preparada).read_text(encoding="utf-8")
    dados = json.loads(_manifesto_do_ppmi(preparada).read_text(encoding="utf-8"))
    assert code == 0
    assert texto == _esperado_do_ppmi(preparada)
    assert texto.startswith("forma_a;forma_b;coocorrencia;ppmi;pmi\n")
    assert len(texto.splitlines()) > 1
    assert sorted(p.name for p in (preparada / "extras").iterdir()) == [
        f"manifesto_extras_{NOME_DO_PPMI}.json", f"{NOME_DO_PPMI}.csv",
        f"{NOME_DO_PPMI}.png"]
    assert "ppmi" not in run_extras.LEEM_O_DICIONARIO
    assert {chave: dados["parametros"][chave]
            for chave in ("alpha", "min_cooc", "top")} == {
        "alpha": 0.75, "min_cooc": 2, "top": 200}
    assert "min_freq" not in dados["parametros"]
    assert not OPCOES_DO_KEYNESS & set(dados["parametros"])


def test_main_ppmi_applies_alpha_min_cooc_and_top(
    preparada: Path, rodar: Callable[..., int],
) -> None:
    # Act
    code = rodar(run_extras, "--prepared", str(preparada), "--what", "ppmi",
                 "--alpha", "1", "--min-cooc", "3", "--top", "5")

    # Assert
    dados = json.loads(_manifesto_do_ppmi(preparada).read_text(encoding="utf-8"))
    assert code == 0
    assert _ppmi(preparada).read_text(encoding="utf-8") == _esperado_do_ppmi(
        preparada, 1.0, 3, 5)
    assert len(_ppmi(preparada).read_text(encoding="utf-8").splitlines()) == 6
    assert {chave: dados["parametros"][chave]
            for chave in ("alpha", "min_cooc", "top")} == {
        "alpha": 1.0, "min_cooc": 3, "top": 5}


def test_main_ppmi_min_cooc_boundary_keeps_the_pair_at_the_cut(
    preparada: Path, rodar: Callable[..., int],
) -> None:
    """RN-34 O par com coocorrência igual ao --min-cooc entra, e com 1 a mais sai."""
    # Arrange
    rodar(run_extras, "--prepared", str(preparada), "--what", "ppmi",
          "--min-cooc", "1", "--top", "1000000")
    linhas = _ppmi(preparada).read_text(encoding="utf-8").splitlines()[1:]
    maior = max(int(linha.split(";")[2]) for linha in linhas)
    no_maior = {tuple(linha.split(";")[:2]) for linha in linhas
                if int(linha.split(";")[2]) == maior}

    # Act
    rodar(run_extras, "--prepared", str(preparada), "--what", "ppmi",
          "--min-cooc", str(maior), "--top", "1000000")
    no_corte = {tuple(linha.split(";")[:2]) for linha in _ppmi(
        preparada).read_text(encoding="utf-8").splitlines()[1:]}
    rodar(run_extras, "--prepared", str(preparada), "--what", "ppmi",
          "--min-cooc", str(maior + 1), "--top", "1000000")
    acima = _ppmi(preparada).read_text(encoding="utf-8").splitlines()[1:]

    # Assert
    assert no_maior and no_maior <= no_corte
    assert acima == []


@pytest.mark.parametrize("semente", [0, 1, 2])
def test_main_ppmi_permuted_rows_and_columns_of_dtm_give_the_same_bytes(
    preparada: Path, rodar: Callable[..., int], semente: int,
) -> None:
    """RNF-01 A ordem das linhas e das colunas do dtm.csv não muda o CSV."""
    # Arrange
    rodar(run_extras, "--prepared", str(preparada), "--what", "ppmi",
          "--min-cooc", "1")
    antes = _ppmi(preparada).read_bytes()
    cabecalho, *linhas = _ler_dtm(preparada)
    gerador = Random(semente)
    colunas = list(range(1, len(cabecalho)))
    gerador.shuffle(colunas)
    gerador.shuffle(linhas)
    _regravar_dtm(preparada, [[linha[0], *(linha[k] for k in colunas)]
                              for linha in [cabecalho, *linhas]])

    # Act
    rodar(run_extras, "--prepared", str(preparada), "--what", "ppmi",
          "--min-cooc", "1")

    # Assert
    assert _ler_dtm(preparada)[0] != cabecalho
    assert _ppmi(preparada).read_bytes() == antes


def test_main_ppmi_nfd_header_gives_the_same_bytes(
    preparada: Path, rodar: Callable[..., int],
) -> None:
    # Arrange
    rodar(run_extras, "--prepared", str(preparada), "--what", "ppmi")
    antes = _ppmi(preparada).read_bytes()
    cabecalho, *linhas = _ler_dtm(preparada)
    em_nfd = [unicodedata.normalize("NFD", nome) for nome in cabecalho]
    _regravar_dtm(preparada, [em_nfd, *linhas])

    # Act
    rodar(run_extras, "--prepared", str(preparada), "--what", "ppmi")

    # Assert
    assert em_nfd != cabecalho
    assert _ppmi(preparada).read_bytes() == antes


def test_main_ppmi_repeats_same_bytes(
    preparada: Path, rodar: Callable[..., int],
) -> None:
    """RNF-01 Duas rodadas dão o mesmo CSV."""
    # Act
    rodar(run_extras, "--prepared", str(preparada), "--what", "ppmi")
    primeira = _ppmi(preparada).read_bytes()
    rodar(run_extras, "--prepared", str(preparada), "--what", "ppmi")

    # Assert
    assert _ppmi(preparada).read_bytes() == primeira


def test_main_ppmi_console_shows_counts_and_warns_about_names(
    preparada: Path, rodar: Callable[..., int],
    capsys: pytest.CaptureFixture[str],
) -> None:
    # Act
    code = rodar(run_extras, "--prepared", str(preparada), "--what", "ppmi")

    # Assert
    saida = capsys.readouterr().out
    uces = {linha[0] for linha in _ler_dtm(preparada)[1:]}
    assert code == 0
    assert str(_ppmi(preparada)) in saida
    assert "nome próprio" in saida
    assert not any(uce in saida for uce in uces)


@pytest.mark.parametrize("argumentos", [
    ("--min-cooc", "1000000"),
])
def test_main_ppmi_without_pair_writes_header_and_warns(
    preparada: Path, rodar: Callable[..., int],
    capsys: pytest.CaptureFixture[str], argumentos: tuple[str, ...],
) -> None:
    # Act
    code = rodar(run_extras, "--prepared", str(preparada), "--what", "ppmi",
                 *argumentos)

    # Assert
    assert code == 0
    assert _ppmi(preparada).read_text(encoding="utf-8") == (
        "forma_a;forma_b;coocorrencia;ppmi;pmi\n")
    assert ">>> AVISO: nenhum par" in capsys.readouterr().out
    assert _manifesto_do_ppmi(preparada).is_file()


@pytest.mark.parametrize("colunas", [1, 0])
def test_main_ppmi_matrix_with_one_or_no_form_writes_header_and_warns(
    preparada: Path, rodar: Callable[..., int],
    capsys: pytest.CaptureFixture[str], colunas: int,
) -> None:
    """RN-34 Matriz degenerada: só o cabeçalho e o aviso, sem traceback."""
    # Arrange
    _regravar_dtm(preparada, [linha[:1 + colunas] for linha in _ler_dtm(preparada)])

    # Act
    code = rodar(run_extras, "--prepared", str(preparada), "--what", "ppmi")

    # Assert
    assert code == 0
    assert _ppmi(preparada).read_text(encoding="utf-8") == (
        "forma_a;forma_b;coocorrencia;ppmi;pmi\n")
    assert ">>> AVISO: nenhum par" in capsys.readouterr().out


@pytest.mark.parametrize("alpha", ["0", "-0.5", "1.5", "1.0000001", "nan", "inf"])
def test_main_ppmi_alpha_outside_zero_to_one_returns_2_and_writes_nothing(
    preparada: Path, rodar: Callable[..., int],
    capsys: pytest.CaptureFixture[str], alpha: str,
) -> None:
    # Act
    code = rodar(run_extras, "--prepared", str(preparada), "--what", "ppmi",
                 "--alpha", alpha)

    # Assert
    assert code == 2
    assert capsys.readouterr().err.startswith("ERRO: ")
    assert _nada_do_ppmi_gravado(preparada)


@pytest.mark.parametrize("argumentos", [
    ("--min-cooc", "0"), ("--top", "0"), ("--alpha", "meio"),
])
def test_main_ppmi_invalid_argument_stops_at_argparse(
    preparada: Path, rodar: Callable[..., int], argumentos: tuple[str, ...],
) -> None:
    # Act / Assert
    with pytest.raises(SystemExit) as saida:
        rodar(run_extras, "--prepared", str(preparada), "--what", "ppmi",
              *argumentos)
    assert saida.value.code == 2
    assert _nada_do_ppmi_gravado(preparada)


def test_main_ppmi_without_dtm_returns_2_and_names_the_ppmi(
    preparada: Path, rodar: Callable[..., int],
    capsys: pytest.CaptureFixture[str],
) -> None:
    # Arrange
    (preparada / "dtm.csv").unlink()

    # Act
    code = rodar(run_extras, "--prepared", str(preparada), "--what", "ppmi")

    # Assert
    erro = capsys.readouterr().err
    assert code == 2
    assert erro.startswith("ERRO: o PPMI requer a preparação")
    assert _nada_do_ppmi_gravado(preparada)


@pytest.mark.parametrize("celula", ["2", "x", "", "0.5"])
def test_main_ppmi_dtm_with_cell_outside_0_and_1_returns_2(
    preparada: Path, rodar: Callable[..., int],
    capsys: pytest.CaptureFixture[str], celula: str,
) -> None:
    # Arrange
    linhas = _ler_dtm(preparada)
    linhas[1][1] = celula
    _regravar_dtm(preparada, linhas)

    # Act
    code = rodar(run_extras, "--prepared", str(preparada), "--what", "ppmi")

    # Assert
    assert code == 2
    assert capsys.readouterr().err.startswith("ERRO: ")
    assert _nada_do_ppmi_gravado(preparada)


def test_main_other_subcommands_keep_top_30_without_ppmi_options(
    preparada: Path, rodar: Callable[..., int],
) -> None:
    """RN-34 O padrão 200 do --top vale só no PPMI."""
    # Act
    rodar(run_extras, "--prepared", str(preparada), "--what", "ngram_net")

    # Assert
    caminho = preparada / run_extras.manifesto.caminho_relativo_manifesto(
        "extras", run_extras._nome_da_rede_ngramas(2, "frequencia"))
    dados = json.loads(caminho.read_text(encoding="utf-8"))
    assert dados["parametros"]["top"] == 30
    assert not OPCOES_DO_PPMI & set(dados["parametros"])


def test_parametros_do_manifesto_of_ppmi_keep_its_options() -> None:
    # Arrange
    args = run_extras.argparse.Namespace(
        prepared="x", what="ppmi", n=2, query="", direction="right", depth=2,
        top=200, indice="frequencia", min_freq=2, frases=3, conceitos=None,
        janela=10, classe=None, variavel=None, valor=None, medida="lr",
        correcao="padrao", alpha=0.75, min_cooc=2)

    # Act
    parametros = run_extras._parametros_do_manifesto(args)

    # Assert
    assert set(parametros) == {"prepared", "what", "n", "query", "direction",
                               "depth", "top", *OPCOES_DO_PPMI}


@pytest.mark.parametrize(
    "what", ["wordcloud", "ngrams", "wordtree", "heatmap", "yake",
             "corpus_colorido", "associacoes", "resumo", "conceitos",
             "ngram_net", "expressoes", "keyness"])
def test_parametros_do_manifesto_of_other_extras_skip_ppmi_options(
    what: str,
) -> None:
    # Arrange
    args = run_extras.argparse.Namespace(
        prepared="x", what=what, n=2, query="", direction="right", depth=2,
        top=30, indice="frequencia", min_freq=2, frases=3, conceitos=None,
        janela=10, classe=None, variavel=None, valor=None, medida="lr",
        correcao="padrao", alpha=0.75, min_cooc=2)

    # Act
    parametros = run_extras._parametros_do_manifesto(args)

    # Assert
    assert not OPCOES_DO_PPMI & set(parametros)


def test_main_ppmi_checks_alpha_before_reading_the_matrix(
    preparada: Path, rodar: Callable[..., int],
    capsys: pytest.CaptureFixture[str],
) -> None:
    # Arrange
    (preparada / "dtm.csv").unlink()

    # Act
    code = rodar(run_extras, "--prepared", str(preparada), "--what", "ppmi",
                 "--alpha", "2")

    # Assert
    assert code == 2
    assert capsys.readouterr().err.startswith("ERRO: o --alpha")


def test_main_ppmi_form_without_cooccurrence_warns_and_stays_out(
    preparada: Path, rodar: Callable[..., int],
    capsys: pytest.CaptureFixture[str],
) -> None:
    """RN-34 Forma só numa UCE sem outra forma: aviso da contagem, mesmos pares."""
    # Arrange
    rodar(run_extras, "--prepared", str(preparada), "--what", "ppmi")
    antes = _ppmi(preparada).read_bytes()
    sem_aviso = capsys.readouterr().out
    cabecalho, *linhas = _ler_dtm(preparada)
    _regravar_dtm(preparada, [
        [*cabecalho, "xilema"], *([*linha, "0"] for linha in linhas),
        ["UCE_SO_XILEMA", *(["0"] * (len(cabecalho) - 1)), "1"]])

    # Act
    code = rodar(run_extras, "--prepared", str(preparada), "--what", "ppmi")

    # Assert
    assert code == 0
    assert _ppmi(preparada).read_bytes() == antes
    assert "não coocorrem" not in sem_aviso
    assert (">>> AVISO: 1 formas não coocorrem com nenhuma outra"
            in capsys.readouterr().out)


def test_main_ppmi_dtm_with_the_same_column_twice_returns_2(
    preparada: Path, rodar: Callable[..., int],
    capsys: pytest.CaptureFixture[str],
) -> None:
    """RN-34 Coluna repetida no dtm.csv para, sem o renome do pandas (a.1)."""
    # Arrange
    linhas = _ler_dtm(preparada)
    _regravar_dtm(preparada, [[*linha, linha[1]] for linha in linhas])

    # Act
    code = rodar(run_extras, "--prepared", str(preparada), "--what", "ppmi")

    # Assert
    erro = capsys.readouterr().err
    assert code == 2
    assert erro.startswith("ERRO: ")
    assert linhas[0][1] in erro
    assert _nada_do_ppmi_gravado(preparada)


def test_ler_matriz_keeps_the_header_as_written(preparada: Path) -> None:
    """RN-28 As formas saem como no cabeçalho, sem sufixo de coluna repetida."""
    # Arrange
    linhas = _ler_dtm(preparada)

    # Act
    _, formas = run_extras._ler_matriz(preparada)

    # Assert
    assert formas == linhas[0][1:]


@pytest.mark.parametrize("conteudo", ["", "\n", '"uce_id;a\n1;1\n'])
def test_main_ppmi_empty_or_unreadable_dtm_returns_2(
    preparada: Path, rodar: Callable[..., int],
    capsys: pytest.CaptureFixture[str], conteudo: str,
) -> None:
    """RN-34 dtm.csv vazio ou ilegível: ERRO e código 2, sem traceback."""
    # Arrange
    (preparada / "dtm.csv").write_text(conteudo, encoding="utf-8")

    # Act
    code = rodar(run_extras, "--prepared", str(preparada), "--what", "ppmi")

    # Assert
    assert code == 2
    assert capsys.readouterr().err.startswith("ERRO: ")
    assert _nada_do_ppmi_gravado(preparada)


# ------------------------------------------------------ mapa entre tópicos

#: Arquivos do mapa entre tópicos, na pasta ``extras``.
CSV_DO_MAPA = "mapa_topicos.csv"
CSV_DAS_DISTANCIAS_DO_MAPA = "mapa_topicos_distancias.csv"
PNG_DO_MAPA = "mapa_topicos.png"
CSV_DAS_FRASES_DO_MAPA = "mapa_topicos_frases.csv"
#: Tópicos da LDA dos testes do mapa.
K_DO_MAPA = 4


def _rodar_lda(pasta: Path, k: int = K_DO_MAPA, nivel: str = "uce") -> None:
    """Roda a LDA sem o R na pasta preparada, no nível pedido."""
    import run_lda
    from labiialex_pipeline import rscript

    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(rscript, "RSCRIPT", "rscript_que_nao_existe")
        mp.setattr(sys, "argv", ["run_lda.py", "--prepared", str(pasta), "--k",
                                 str(k), "--level", nivel])
        assert run_lda.main() == 0


@pytest.fixture(scope="module")
def base_com_lda(base: Path, tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Pasta preparada, com a CHD e a LDA no nível da UCE feitas."""
    import shutil

    destino = tmp_path_factory.mktemp("mapa") / "saida"
    shutil.copytree(base, destino)
    _rodar_lda(destino)
    return destino


@pytest.fixture()
def com_lda(
    base_com_lda: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> Path:
    """Cópia da pasta com a LDA, com o Rscript fora do caminho."""
    import shutil

    from labiialex_pipeline import rscript

    destino = tmp_path / "saida"
    shutil.copytree(base_com_lda, destino)
    monkeypatch.setattr(rscript, "RSCRIPT", "rscript_que_nao_existe")
    return destino


def _manifesto_do_mapa(preparada: Path) -> Path:
    """Manifesto do mapa entre tópicos."""
    return preparada / run_extras.manifesto.caminho_relativo_manifesto(
        "extras", "mapa_topicos")


def _insumos_do_mapa(preparada: Path):  # noqa: ANN202
    """Phi, theta e tokens relidos da pasta lda/, pelas funções puras."""
    from labiialex_pipeline import lda_mapa

    lda = preparada / "lda"
    phi = lda_mapa.montar_phi(
        (int(r["topico"]), r["forma"], float(r["peso"]))
        for r in _ler_tabela(lda / "lda_phi.csv"))
    theta = lda_mapa.montar_theta(
        ((r["doc_id"], int(r["topico"]), float(r["peso"]))
         for r in _ler_tabela(lda / "lda_theta.csv")), phi.topicos)
    with (lda / "_counts.csv").open(encoding="utf-8", newline="") as arquivo:
        _, *linhas = list(csv.reader(arquivo, delimiter=";"))
    tokens = {linha[0]: sum(int(c) for c in linha[1:]) for linha in linhas}
    return phi, theta, tokens


def _esperado_das_frases(preparada: Path, n_frases: int) -> str:
    """CSV das frases que as funções puras dão, com o tópico do doc_topics."""
    from labiialex_pipeline import lda_mapa, resumo
    from labiialex_pipeline.corpus import text_tokens

    phi, _theta, _ = _insumos_do_mapa(preparada)
    _, processor, _ = run_extras._load(preparada)
    dominante = {r["doc_id"]: int(r["topico_dominante"])
                 for r in _ler_tabela(preparada / "lda" / "lda_doc_topics.csv")}
    textos = _ler_tabela(preparada / "uce_texts.csv")

    def _lematizar(frase: str) -> list[str]:
        return [processor.lemma(t) for t in text_tokens(frase, processor)
                if processor.is_active(t)]

    blocos = []
    for topico in phi.topicos:
        uces = [(r["uce_id"], r["texto"]) for r in textos
                if dominante.get(r["uce_id"]) == topico]
        candidatas = resumo.montar_candidatas(uces, _lematizar)
        if not candidatas:
            continue
        pontuadas = resumo.pontuar_frases(
            candidatas, lda_mapa.termos_do_tema(phi, topico))
        blocos.append((topico, resumo.selecionar_frases(pontuadas, n_frases)))
    return lda_mapa.texto_das_frases(blocos)


def test_main_mapa_topicos_writes_csv_of_pure_functions_and_manifest(
    com_lda: Path, rodar: Callable[..., int],
) -> None:
    """RN-35 O mapa e as distâncias são os das funções puras sobre a lda/."""
    # Arrange
    from labiialex_pipeline import lda_mapa

    phi, theta, tokens = _insumos_do_mapa(com_lda)
    mapa = lda_mapa.calcular_mapa(phi, theta, tokens)

    # Act
    code = rodar(run_extras, "--prepared", str(com_lda), "--what", "mapa_topicos")

    # Assert
    extras_dir = com_lda / "extras"
    assert code == 0
    assert (extras_dir / CSV_DO_MAPA).read_text(
        encoding="utf-8") == lda_mapa.texto_do_mapa(mapa)
    assert (extras_dir / CSV_DAS_DISTANCIAS_DO_MAPA).read_text(
        encoding="utf-8") == lda_mapa.texto_das_distancias(mapa)
    assert len(mapa.pontos) == K_DO_MAPA
    assert len(mapa.distancias) == K_DO_MAPA * (K_DO_MAPA - 1) // 2
    assert sorted(p.name for p in extras_dir.iterdir()) == sorted([
        "manifesto_extras_mapa_topicos.json", CSV_DO_MAPA,
        CSV_DAS_DISTANCIAS_DO_MAPA, PNG_DO_MAPA, CSV_DAS_FRASES_DO_MAPA])
    assert _manifesto_do_mapa(com_lda).is_file()


def test_main_mapa_topicos_label_follows_the_topics_of_run_lda(
    com_lda: Path, rodar: Callable[..., int],
) -> None:
    """RN-35 O rótulo traz as 3 primeiras formas do lda_topics_py.csv."""
    # Act
    rodar(run_extras, "--prepared", str(com_lda), "--what", "mapa_topicos")

    # Assert
    topicos = _ler_tabela(com_lda / "lda" / "lda_topics_py.csv")
    mapa = _ler_tabela(com_lda / "extras" / CSV_DO_MAPA)
    assert [int(r["topico"]) for r in mapa] == list(range(1, K_DO_MAPA + 1))
    for linha in mapa:
        formas = [r["forma"] for r in topicos if r["topico"] == linha["topico"]]
        assert linha["rotulo"].split(", ") == formas[:3]
    assert sum(float(r["proporcao"]) for r in mapa) == pytest.approx(1, abs=1e-5)


@pytest.mark.parametrize("n_frases", [1, 3])
def test_main_mapa_topicos_writes_sentences_of_pure_functions(
    com_lda: Path, rodar: Callable[..., int], n_frases: int,
) -> None:
    # Act
    code = rodar(run_extras, "--prepared", str(com_lda), "--what", "mapa_topicos",
                 "--frases", str(n_frases))

    # Assert
    caminho = com_lda / "extras" / CSV_DAS_FRASES_DO_MAPA
    linhas = _ler_tabela(caminho)
    assert code == 0
    assert caminho.read_text(encoding="utf-8") == _esperado_das_frases(
        com_lda, n_frases)
    assert linhas
    for topico in {linha["topico"] for linha in linhas}:
        posicoes = [int(r["posicao"]) for r in linhas if r["topico"] == topico]
        assert posicoes == list(range(1, len(posicoes) + 1))
        assert len(posicoes) <= n_frases


def test_main_mapa_topicos_takes_each_sentence_from_an_uce_of_its_topic(
    com_lda: Path, rodar: Callable[..., int],
) -> None:
    # Arrange
    dominante = {r["doc_id"]: r["topico_dominante"]
                 for r in _ler_tabela(com_lda / "lda" / "lda_doc_topics.csv")}
    textos = {r["uce_id"]: r["texto"]
              for r in _ler_tabela(com_lda / "uce_texts.csv")}

    # Act
    rodar(run_extras, "--prepared", str(com_lda), "--what", "mapa_topicos")

    # Assert
    linhas = _ler_tabela(com_lda / "extras" / CSV_DAS_FRASES_DO_MAPA)
    assert len({linha["topico"] for linha in linhas}) > 1
    for linha in linhas:
        assert dominante[linha["uce_id"]] == linha["topico"]
        assert linha["frase"] in textos[linha["uce_id"]]


@pytest.mark.parametrize("n_frases", ["3", "500"])
def test_main_mapa_topicos_console_shows_counts_and_warning_but_no_sentence(
    com_lda: Path, rodar: Callable[..., int],
    capsys: pytest.CaptureFixture[str], n_frases: str,
) -> None:
    """RN-35 O console mostra caminho, contagens e números, nunca frase."""
    # Arrange: marca em cada frase e trechos especiais em algumas UCEs
    marcas = _marcar_todas_as_frases(com_lda)
    _marcar_textos(com_lda)
    textos = [r["texto"] for r in _ler_tabela(com_lda / "uce_texts.csv")]

    # Act
    code = rodar(run_extras, "--prepared", str(com_lda), "--what", "mapa_topicos",
                 "--frases", n_frases)

    # Assert
    saida = capsys.readouterr()
    console = saida.out + saida.err
    frases = [r["frase"] for r in _ler_tabela(
        com_lda / "extras" / CSV_DAS_FRASES_DO_MAPA)]
    rotulos = [r["rotulo"] for r in _ler_tabela(com_lda / "extras" / CSV_DO_MAPA)]
    trechos = {janela for texto in textos + frases for janela in _janelas(texto)}
    assert code == 0
    assert any(marca in frase for marca in marcas for frase in frases)
    assert not [marca for marca in marcas if marca in console]
    assert not [trecho for trecho in trechos if trecho in console]
    assert not any(trecho in console for trecho in TRECHOS_ESPECIAIS)
    assert MARCA_NO_TEXTO not in console
    assert not [rotulo for rotulo in rotulos if rotulo in console]
    assert CSV_DAS_FRASES_DO_MAPA in console
    assert "tópico 1: " in console
    assert any(linha.startswith(">>> AVISO") and "texto do corpus" in linha
               for linha in saida.out.splitlines())


def test_main_mapa_topicos_repeats_same_bytes(
    com_lda: Path, rodar: Callable[..., int],
) -> None:
    """RNF-01 Duas rodadas gravam os mesmos bytes, figura inclusive."""
    # Arrange
    nomes = (CSV_DO_MAPA, CSV_DAS_DISTANCIAS_DO_MAPA, PNG_DO_MAPA,
             CSV_DAS_FRASES_DO_MAPA)
    rodar(run_extras, "--prepared", str(com_lda), "--what", "mapa_topicos")
    antes = {n: (com_lda / "extras" / n).read_bytes() for n in nomes}

    # Act
    rodar(run_extras, "--prepared", str(com_lda), "--what", "mapa_topicos")

    # Assert
    assert {n: (com_lda / "extras" / n).read_bytes() for n in nomes} == antes


def test_main_mapa_topicos_reads_dictionary_and_records_frases_in_manifest(
    com_lda: Path, rodar: Callable[..., int],
) -> None:
    # Act
    code = rodar(run_extras, "--prepared", str(com_lda), "--what", "mapa_topicos",
                 "--frases", "2")

    # Assert
    dados = json.loads(_manifesto_do_mapa(com_lda).read_text(encoding="utf-8"))
    assert code == 0
    assert dados["parametros"]["frases"] == 2
    assert dados["dicionario"]["fonte"] == run_extras.manifesto.FONTE_EM_USO


def test_parametros_do_manifesto_of_mapa_topicos_keep_frases_only() -> None:
    # Arrange
    args = run_extras.argparse.Namespace(
        prepared="x", what="mapa_topicos", n=2, query="", direction="right",
        depth=2, top=30, indice="frequencia", min_freq=2, frases=5, janela=10,
        alpha=0.75, min_cooc=2)

    # Act
    parametros = run_extras._parametros_do_manifesto(args)

    # Assert
    assert set(parametros) == {"prepared", "what", "n", "query", "direction",
                               "depth", "top", "frases"}


def test_main_mapa_topicos_at_uci_level_writes_no_sentence_nor_reads_dictionary(
    com_lda: Path, rodar: Callable[..., int], monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    # Arrange: frases de uma rodada anterior no nível da UCE
    rodar(run_extras, "--prepared", str(com_lda), "--what", "mapa_topicos")
    _rodar_lda(com_lda, nivel="uci")
    capsys.readouterr()

    def _nao_carregar(prepared: Path) -> None:
        raise AssertionError("no nível da UCI, o mapa não relê o dicionário")

    monkeypatch.setattr(run_extras, "_load", _nao_carregar)

    # Act
    code = rodar(run_extras, "--prepared", str(com_lda), "--what", "mapa_topicos")

    # Assert
    saida = capsys.readouterr().out
    dados = json.loads(_manifesto_do_mapa(com_lda).read_text(encoding="utf-8"))
    mapa = _ler_tabela(com_lda / "extras" / CSV_DO_MAPA)
    assert code == 0
    assert len(mapa) == K_DO_MAPA
    assert not (com_lda / "extras" / CSV_DAS_FRASES_DO_MAPA).exists()
    assert any(linha.startswith(">>> AVISO") and "uci" in linha
               for linha in saida.splitlines())
    assert dados["dicionario"]["fonte"] == run_extras.manifesto.FONTE_PREPARACAO


@pytest.mark.parametrize(("nivel", "fonte"), [
    ("uce", run_extras.manifesto.FONTE_EM_USO),
    ("uci", run_extras.manifesto.FONTE_PREPARACAO),
])
def test_main_mapa_topicos_reads_the_lda_json_once_and_records_the_dictionary(
    com_lda: Path, rodar: Callable[..., int], monkeypatch: pytest.MonkeyPatch,
    nivel: str, fonte: str,
) -> None:
    """RN-35 O nível vem da única leitura do JSON, dentro do tratamento de erro."""
    # Arrange
    if nivel == "uci":
        _rodar_lda(com_lda, nivel="uci")
    leituras: list[Path] = []
    original = run_extras._comparacao_da_lda

    def _contar(prepared: Path) -> dict[str, object]:
        leituras.append(prepared)
        return original(prepared)

    monkeypatch.setattr(run_extras, "_comparacao_da_lda", _contar)

    # Act
    code = rodar(run_extras, "--prepared", str(com_lda), "--what", "mapa_topicos")

    # Assert
    dados = json.loads(_manifesto_do_mapa(com_lda).read_text(encoding="utf-8"))
    assert code == 0
    assert leituras == [com_lda]
    assert dados["dicionario"]["fonte"] == fonte


@pytest.mark.parametrize("anterior", [True, False])
def test_main_mapa_topicos_at_uci_level_warns_only_when_it_removes_old_sentences(
    com_lda: Path, rodar: Callable[..., int],
    capsys: pytest.CaptureFixture[str], anterior: bool,
) -> None:
    """RN-35 Apagar as frases de uma rodada anterior aparece no console."""
    # Arrange: com ou sem as frases de uma rodada no nível da UCE
    if anterior:
        rodar(run_extras, "--prepared", str(com_lda), "--what", "mapa_topicos")
    _rodar_lda(com_lda, nivel="uci")
    capsys.readouterr()

    # Act
    code = rodar(run_extras, "--prepared", str(com_lda), "--what", "mapa_topicos")

    # Assert
    avisos = [linha for linha in capsys.readouterr().out.splitlines()
              if linha.startswith(">>> AVISO") and "apagad" in linha]
    assert code == 0
    assert not (com_lda / "extras" / CSV_DAS_FRASES_DO_MAPA).exists()
    assert len(avisos) == int(anterior)
    assert all(CSV_DAS_FRASES_DO_MAPA in linha for linha in avisos)


@pytest.mark.parametrize("nivel", ["uce", "uci"])
def test_main_mapa_topicos_with_sentences_path_that_is_a_dir_returns_2(
    com_lda: Path, rodar: Callable[..., int],
    capsys: pytest.CaptureFixture[str], nivel: str,
) -> None:
    """RNF-08 O caminho das frases ocupado por uma pasta para antes de gravar."""
    # Arrange
    if nivel == "uci":
        _rodar_lda(com_lda, nivel="uci")
    (com_lda / "extras" / CSV_DAS_FRASES_DO_MAPA).mkdir(parents=True)

    # Act
    code = rodar(run_extras, "--prepared", str(com_lda), "--what", "mapa_topicos")

    # Assert
    erro = capsys.readouterr().err
    assert code == 2
    assert erro.startswith("ERRO: ")
    assert "Traceback" not in erro
    assert CSV_DAS_FRASES_DO_MAPA in erro
    assert sorted(p.name for p in (com_lda / "extras").iterdir()) == [
        CSV_DAS_FRASES_DO_MAPA]
    assert not _manifesto_do_mapa(com_lda).exists()


@pytest.mark.parametrize("k", [1, 2])
def test_main_mapa_topicos_with_one_or_two_topics(
    preparada: Path, rodar: Callable[..., int], k: int,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """RN-35 K = 1 fica na origem, sem distância; K = 2 tem o eixo 2 zero."""
    # Arrange
    import run_lda

    # o run_lda.py recusa --k 1, mas uma pasta antiga pode ter K = 1
    monkeypatch.setattr(run_lda, "MINIMO_DE_K_E_TERMOS", 1)
    _rodar_lda(preparada, k=k)

    # Act
    code = rodar(run_extras, "--prepared", str(preparada), "--what",
                 "mapa_topicos")

    # Assert
    mapa = _ler_tabela(preparada / "extras" / CSV_DO_MAPA)
    distancias = _ler_tabela(preparada / "extras" / CSV_DAS_DISTANCIAS_DO_MAPA)
    assert code == 0
    assert len(mapa) == k
    assert len(distancias) == k * (k - 1) // 2
    assert [r["y"] for r in mapa] == ["0.000000"] * k
    assert (preparada / "extras" / PNG_DO_MAPA).is_file()
    if k == 1:
        assert mapa[0]["x"] == "0.000000"
        assert mapa[0]["proporcao"] == "1.000000"
    else:
        assert float(mapa[0]["x"]) == -float(mapa[1]["x"]) > 0


def _nada_do_mapa_gravado(preparada: Path) -> bool:
    return (not (preparada / "extras").exists()
            and not _manifesto_do_mapa(preparada).exists())


def _apagar_lda(pasta: Path) -> None:
    import shutil

    shutil.rmtree(pasta / "lda")


@pytest.mark.parametrize("apagar", [
    "lda", "lda_phi.csv", "lda_theta.csv", "_counts.csv", "lda_comparison.json",
])
def test_main_mapa_topicos_without_lda_input_returns_2_before_writing(
    com_lda: Path, rodar: Callable[..., int], monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str], apagar: str,
) -> None:
    """RNF-08 Sem a LDA ou sem arquivo dela: ERRO e código 2, sem o corpus."""
    # Arrange
    if apagar == "lda":
        _apagar_lda(com_lda)
    else:
        (com_lda / "lda" / apagar).unlink()

    def _nao_carregar(prepared: Path) -> None:
        raise AssertionError("sem a LDA, o mapa não relê o dicionário")

    monkeypatch.setattr(run_extras, "_load", _nao_carregar)

    # Act
    code = rodar(run_extras, "--prepared", str(com_lda), "--what", "mapa_topicos")

    # Assert
    erro = capsys.readouterr().err
    assert code == 2
    assert erro.startswith("ERRO: ")
    assert "Traceback" not in erro
    assert "run_lda.py" in erro
    assert _nada_do_mapa_gravado(com_lda)


def _regravar(caminho: Path, texto: str) -> None:
    caminho.write_text(texto, encoding="utf-8")


def _trocar_linhas(caminho: Path, trocar: Callable[[list[str]], list[str]]) -> None:
    linhas = caminho.read_text(encoding="utf-8").split("\n")
    _regravar(caminho, "\n".join(trocar(linhas)))


@pytest.mark.parametrize(("arquivo", "trocar"), [
    ("lda_phi.csv", lambda linhas: [""]),
    ("lda_phi.csv", lambda linhas: linhas[:1] + [""]),
    ("lda_phi.csv", lambda linhas: linhas[:2] + [""]),
    ("lda_phi.csv", lambda linhas: [linhas[0] + ";peso"]
     + [linha + ";0.5" for linha in linhas[1:-1]] + [""]),
    ("lda_phi.csv", lambda linhas: [linhas[0]] + [linhas[1] + ";x"]
     + linhas[2:]),
    ("lda_phi.csv", lambda linhas: [linhas[0], "1;a;não_é_número", *linhas[2:]]),
    ("lda_phi.csv", lambda linhas: [*linhas[:-1], linhas[1], ""]),
    ("lda_theta.csv", lambda linhas: [""]),
    ("lda_theta.csv", lambda linhas: [linhas[0]] + [linhas[1].replace(
        ";1;", ";9;", 1)] + linhas[2:]),
    ("lda_theta.csv", lambda linhas: [*linhas[:-4], ""]),
    ("_counts.csv", lambda linhas: [linhas[0] + ";" + linhas[0].split(";")[1]]
     + [linha + ";0" for linha in linhas[1:-1]] + [""]),
    ("_counts.csv", lambda linhas: [linhas[0].replace(";", ";zz", 1)]
     + linhas[1:]),
    ("_counts.csv", lambda linhas: [*linhas[:-2], ""]),
    ("_counts.csv", lambda linhas: [linhas[0], linhas[1].rsplit(";", 1)[0]
                                    + ";-1", *linhas[2:]]),
    ("lda_comparison.json", lambda linhas: ["{"]),
    ("lda_comparison.json", lambda linhas: ['{"k": 4, "level": "doc", '
                                            '"n_docs": 1}']),
])
def test_main_mapa_topicos_with_degenerate_lda_returns_2_before_writing(
    com_lda: Path, rodar: Callable[..., int],
    capsys: pytest.CaptureFixture[str], arquivo: str,
    trocar: Callable[[list[str]], list[str]],
) -> None:
    """RNF-08 Vazio, coluna repetida, uma linha só, outra rodada: código 2."""
    # Arrange
    _trocar_linhas(com_lda / "lda" / arquivo, trocar)

    # Act
    code = rodar(run_extras, "--prepared", str(com_lda), "--what", "mapa_topicos")

    # Assert
    erro = capsys.readouterr().err
    assert code == 2
    assert erro.startswith("ERRO: ")
    assert "Traceback" not in erro
    assert _nada_do_mapa_gravado(com_lda)


@pytest.mark.parametrize("chave", ["k", "n_docs"])
def test_main_mapa_topicos_with_one_count_of_another_run_returns_2(
    com_lda: Path, rodar: Callable[..., int],
    capsys: pytest.CaptureFixture[str], chave: str,
) -> None:
    """RN-35 Só o K ou só o número de documentos de outra rodada: código 2."""
    # Arrange: o JSON da própria rodada com uma única contagem trocada
    caminho = com_lda / "lda" / "lda_comparison.json"
    dados = json.loads(caminho.read_text(encoding="utf-8"))
    dados[chave] += 1
    _regravar(caminho, json.dumps(dados))

    # Act
    code = rodar(run_extras, "--prepared", str(com_lda), "--what", "mapa_topicos")

    # Assert
    erro = capsys.readouterr().err
    assert code == 2
    assert erro.startswith("ERRO: ")
    assert "outra rodada" in erro
    assert _nada_do_mapa_gravado(com_lda)


def test_main_mapa_topicos_with_undecodable_phi_returns_2(
    com_lda: Path, rodar: Callable[..., int],
    capsys: pytest.CaptureFixture[str],
) -> None:
    # Arrange
    (com_lda / "lda" / "lda_phi.csv").write_bytes(b"topico;forma;peso\n1;\xff;1\n")

    # Act
    code = rodar(run_extras, "--prepared", str(com_lda), "--what", "mapa_topicos")

    # Assert
    assert code == 2
    assert capsys.readouterr().err.startswith("ERRO: ")
    assert _nada_do_mapa_gravado(com_lda)


def test_main_mapa_topicos_without_uce_texts_returns_2(
    com_lda: Path, rodar: Callable[..., int],
    capsys: pytest.CaptureFixture[str],
) -> None:
    # Arrange
    (com_lda / "uce_texts.csv").unlink()

    # Act
    code = rodar(run_extras, "--prepared", str(com_lda), "--what", "mapa_topicos")

    # Assert
    assert code == 2
    assert capsys.readouterr().err.startswith("ERRO: ")
    assert _nada_do_mapa_gravado(com_lda)


def test_main_mapa_topicos_with_uce_missing_text_returns_2_without_id(
    com_lda: Path, rodar: Callable[..., int],
    capsys: pytest.CaptureFixture[str],
) -> None:
    # Arrange: a primeira UCE da LDA some do uce_texts.csv
    primeira = _ler_tabela(com_lda / "lda" / "lda_doc_topics.csv")[0]["doc_id"]
    _reescrever_tabela(com_lda / "uce_texts.csv",
                       lambda linha: linha["uce_id"] != primeira)

    # Act
    code = rodar(run_extras, "--prepared", str(com_lda), "--what", "mapa_topicos")

    # Assert
    erro = capsys.readouterr().err
    assert code == 2
    assert erro.startswith("ERRO: 1 ")
    assert primeira not in erro
    assert _nada_do_mapa_gravado(com_lda)


def test_main_mapa_topicos_phi_in_nfd_gives_the_same_map(
    com_lda: Path, rodar: Callable[..., int],
) -> None:
    """RN-35 Formas do phi em NFD casam com as do _counts.csv, mesmo mapa."""
    # Arrange
    rodar(run_extras, "--prepared", str(com_lda), "--what", "mapa_topicos")
    antes = (com_lda / "extras" / CSV_DO_MAPA).read_bytes()
    caminho = com_lda / "lda" / "lda_phi.csv"
    _regravar(caminho, unicodedata.normalize(
        "NFD", caminho.read_text(encoding="utf-8")))

    # Act
    code = rodar(run_extras, "--prepared", str(com_lda), "--what", "mapa_topicos")

    # Assert
    assert code == 0
    assert (com_lda / "extras" / CSV_DO_MAPA).read_bytes() == antes


def test_main_mapa_topicos_topic_without_candidate_warns_and_goes_on(
    com_lda: Path, rodar: Callable[..., int],
    capsys: pytest.CaptureFixture[str],
) -> None:
    # Arrange: as UCEs do tópico 1 ficam sem texto
    dominante = {r["doc_id"]: r["topico_dominante"]
                 for r in _ler_tabela(com_lda / "lda" / "lda_doc_topics.csv")}

    def _sem_texto(linha: dict[str, str]) -> dict[str, str]:
        if dominante.get(linha["uce_id"]) == "1":
            return {**linha, "texto": ""}
        return linha

    _reescrever_tabela(com_lda / "uce_texts.csv", lambda linha: True, _sem_texto)

    # Act
    code = rodar(run_extras, "--prepared", str(com_lda), "--what", "mapa_topicos")

    # Assert
    saida = capsys.readouterr().out
    topicos = {r["topico"] for r in _ler_tabela(
        com_lda / "extras" / CSV_DAS_FRASES_DO_MAPA)}
    assert code == 0
    assert "1" not in topicos
    assert topicos
    assert ">>> AVISO: tópico 1 sem frase candidata" in saida


# ------------------------------------------------------ mapa temático

#: Arquivos do mapa temático, na pasta ``extras``.
CSV_DAS_COMUNIDADES_DO_TEMATICO = "mapa_tematico_comunidades.csv"
CSV_DOS_NOS_DO_TEMATICO = "mapa_tematico_nos.csv"
CSV_DAS_ARESTAS_DO_TEMATICO = "mapa_tematico_arestas.csv"
PNG_DO_TEMATICO = "mapa_tematico.png"
SAIDAS_DO_TEMATICO = (CSV_DAS_COMUNIDADES_DO_TEMATICO, CSV_DOS_NOS_DO_TEMATICO,
                      CSV_DAS_ARESTAS_DO_TEMATICO, PNG_DO_TEMATICO)
#: Opções que só o mapa temático grava no manifesto (o min_cooc com o PPMI).
OPCOES_DO_TEMATICO = {"min_cooc", "max_arestas", "resolucao"}
#: Prefixo das formas trocadas no teste do console.
MARCA_DA_FORMA = "zzformamarcada"
#: Fixture do R do mapa temático.
FIXTURE_DO_TEMATICO = Path(__file__).resolve().parent / "fixtures" / "mapa_tematico"


def _manifesto_do_tematico(preparada: Path) -> Path:
    """Manifesto do mapa temático."""
    return preparada / run_extras.manifesto.caminho_relativo_manifesto(
        "extras", "mapa_tematico")


def _esperado_do_tematico(
    preparada: Path, top: int = 120, min_cooc: int = 2, max_arestas: int = 400,
    resolucao: float = 0.5,
) -> dict[str, str]:
    """Os três CSV que as funções puras dão sobre o dtm.csv da pasta."""
    from labiialex_pipeline import mapa_tematico

    cabecalho, *linhas = _ler_dtm(preparada)
    matriz = np.array([[int(v) for v in linha[1:]] for linha in linhas])
    mapa = mapa_tematico.calcular_mapa(matriz, cabecalho[1:], top, min_cooc,
                                       max_arestas, resolucao)
    return {
        CSV_DAS_COMUNIDADES_DO_TEMATICO: mapa_tematico.texto_das_comunidades(mapa),
        CSV_DOS_NOS_DO_TEMATICO: mapa_tematico.texto_dos_nos(mapa),
        CSV_DAS_ARESTAS_DO_TEMATICO: mapa_tematico.texto_das_arestas(mapa),
    }


def _bytes_do_tematico(preparada: Path) -> dict[str, bytes]:
    """Bytes das quatro saídas do mapa temático."""
    return {nome: (preparada / "extras" / nome).read_bytes()
            for nome in SAIDAS_DO_TEMATICO}


def _nada_do_tematico_gravado(preparada: Path) -> bool:
    """Sem a pasta ``extras`` e sem saída nem manifesto do mapa temático."""
    return (not (preparada / "extras").exists()
            and not list(preparada.rglob("*mapa_tematico*")))


def test_main_mapa_tematico_writes_csvs_of_pure_functions_png_and_manifest(
    preparada: Path, rodar: Callable[..., int], monkeypatch: pytest.MonkeyPatch,
) -> None:
    """RN-36 CSV das funções puras, sem reler o corpus nem o dicionário."""
    # Arrange: reler o corpus ou o dicionário quebra o teste
    def _nao_carregar(prepared: Path) -> None:
        raise AssertionError("o mapa temático não relê o corpus nem o dicionário")

    monkeypatch.setattr(run_extras, "_load", _nao_carregar)

    # Act
    code = rodar(run_extras, "--prepared", str(preparada), "--what",
                 "mapa_tematico")

    # Assert
    extras_dir = preparada / "extras"
    dados = json.loads(_manifesto_do_tematico(preparada).read_text(
        encoding="utf-8"))
    assert code == 0
    for nome, texto in _esperado_do_tematico(preparada).items():
        assert (extras_dir / nome).read_text(encoding="utf-8") == texto
    assert sorted(p.name for p in extras_dir.iterdir()) == sorted([
        "manifesto_extras_mapa_tematico.json", *SAIDAS_DO_TEMATICO])
    assert (extras_dir / PNG_DO_TEMATICO).read_bytes().startswith(b"\x89PNG")
    assert "mapa_tematico" not in run_extras.LEEM_O_DICIONARIO
    assert {chave: dados["parametros"][chave]
            for chave in ("top", *sorted(OPCOES_DO_TEMATICO))} == {
        "top": 120, "max_arestas": 400, "min_cooc": 2, "resolucao": 0.5}
    assert not {"min_freq", "frases", "alpha"} & set(dados["parametros"])
    assert dados["dicionario"]["fonte"] == run_extras.manifesto.FONTE_PREPARACAO


def test_main_mapa_tematico_applies_top_min_cooc_max_arestas_and_resolucao(
    preparada: Path, rodar: Callable[..., int],
) -> None:
    """RN-36 As quatro opções chegam às funções puras e ao manifesto."""
    # Act
    code = rodar(run_extras, "--prepared", str(preparada), "--what",
                 "mapa_tematico", "--top", "20", "--min-cooc", "3",
                 "--max-arestas", "50", "--resolucao", "1")

    # Assert
    dados = json.loads(_manifesto_do_tematico(preparada).read_text(
        encoding="utf-8"))
    nos = (preparada / "extras" / CSV_DOS_NOS_DO_TEMATICO).read_text(
        encoding="utf-8")
    assert code == 0
    for nome, texto in _esperado_do_tematico(preparada, 20, 3, 50, 1.0).items():
        assert (preparada / "extras" / nome).read_text(encoding="utf-8") == texto
    assert len(nos.splitlines()) == 21
    assert len((preparada / "extras" / CSV_DAS_ARESTAS_DO_TEMATICO).read_text(
        encoding="utf-8").splitlines()) <= 51
    assert {chave: dados["parametros"][chave]
            for chave in ("top", *sorted(OPCOES_DO_TEMATICO))} == {
        "top": 20, "max_arestas": 50, "min_cooc": 3, "resolucao": 1.0}


def test_main_mapa_tematico_passes_resolucao_to_louvain(
    preparada: Path, rodar: Callable[..., int],
) -> None:
    """RN-36 Com o dtm do fixture, --resolucao 0.4 funde as comunidades 3 e 4.

    Valores fixos, não as funções puras, para que a resolução ignorada nas
    duas pontas não passe: em 0,5 o fixture tem 4 comunidades no diagrama, e
    em 0,4 tem 3, com a fundida (6 formas) em primeiro.
    """
    # Arrange
    shutil.copyfile(FIXTURE_DO_TEMATICO / "dtm.csv", preparada / "dtm.csv")

    # Act
    code = rodar(run_extras, "--prepared", str(preparada), "--what",
                 "mapa_tematico", "--resolucao", "0.4")

    # Assert
    linhas = (preparada / "extras" / CSV_DAS_COMUNIDADES_DO_TEMATICO).read_text(
        encoding="utf-8").splitlines()
    assert code == 0
    assert [linha.split(";")[:5] for linha in linhas[1:]] == [
        ["1", "6", "0.740741", "48.500000", "sem quadrante"],
        ["2", "5", "6.349206", "96.560847", "sem quadrante"],
        ["3", "4", "7.089947", "34.722222", "básico"],
    ]


def test_main_mapa_tematico_repeats_same_bytes(
    preparada: Path, rodar: Callable[..., int],
) -> None:
    """RNF-01 Duas rodadas gravam os mesmos bytes, figura inclusive."""
    # Arrange
    rodar(run_extras, "--prepared", str(preparada), "--what", "mapa_tematico")
    antes = _bytes_do_tematico(preparada)

    # Act
    rodar(run_extras, "--prepared", str(preparada), "--what", "mapa_tematico")

    # Assert
    assert _bytes_do_tematico(preparada) == antes


@pytest.mark.parametrize("semente", [0, 1, 2])
def test_main_mapa_tematico_permuted_rows_and_columns_give_the_same_bytes(
    preparada: Path, rodar: Callable[..., int], semente: int,
) -> None:
    """RNF-01 A ordem das linhas e das colunas do dtm.csv não muda as saídas."""
    # Arrange
    rodar(run_extras, "--prepared", str(preparada), "--what", "mapa_tematico")
    antes = _bytes_do_tematico(preparada)
    cabecalho, *linhas = _ler_dtm(preparada)
    gerador = Random(semente)
    colunas = list(range(1, len(cabecalho)))
    gerador.shuffle(colunas)
    gerador.shuffle(linhas)
    _regravar_dtm(preparada, [[linha[0], *(linha[k] for k in colunas)]
                              for linha in [cabecalho, *linhas]])

    # Act
    rodar(run_extras, "--prepared", str(preparada), "--what", "mapa_tematico")

    # Assert
    assert _ler_dtm(preparada)[0] != cabecalho
    assert _bytes_do_tematico(preparada) == antes


def test_main_mapa_tematico_nfd_header_gives_the_same_bytes(
    preparada: Path, rodar: Callable[..., int],
) -> None:
    # Arrange
    rodar(run_extras, "--prepared", str(preparada), "--what", "mapa_tematico")
    antes = _bytes_do_tematico(preparada)
    cabecalho, *linhas = _ler_dtm(preparada)
    em_nfd = [unicodedata.normalize("NFD", nome) for nome in cabecalho]
    _regravar_dtm(preparada, [em_nfd, *linhas])

    # Act
    rodar(run_extras, "--prepared", str(preparada), "--what", "mapa_tematico")

    # Assert
    assert em_nfd != cabecalho
    assert _bytes_do_tematico(preparada) == antes


def test_main_mapa_tematico_console_shows_numbers_but_no_form(
    preparada: Path, rodar: Callable[..., int],
    capsys: pytest.CaptureFixture[str],
) -> None:
    """RN-36 O console mostra caminhos, contagens e medidas, nunca uma forma."""
    # Arrange
    _marcar_formas(preparada)

    # Act
    code = rodar(run_extras, "--prepared", str(preparada), "--what",
                 "mapa_tematico")

    # Assert
    saida = capsys.readouterr()
    console = saida.out + saida.err
    rotulos = (preparada / "extras" / CSV_DAS_COMUNIDADES_DO_TEMATICO).read_text(
        encoding="utf-8")
    assert code == 0
    assert MARCA_DA_FORMA in rotulos
    assert MARCA_DA_FORMA not in console
    assert "comunidade 1: " in console
    assert CSV_DAS_COMUNIDADES_DO_TEMATICO in console
    assert any(linha.startswith(">>> AVISO") and "nome próprio" in linha
               for linha in saida.out.splitlines())


def _marcar_formas(preparada: Path) -> None:
    """Troca cada forma do dtm.csv por uma marca que não aparece em outro lugar."""
    cabecalho, *linhas = _ler_dtm(preparada)
    _regravar_dtm(preparada, [
        [cabecalho[0], *(f"{MARCA_DA_FORMA}{k:03d}"
                         for k in range(1, len(cabecalho)))], *linhas])


def _uma_comunidade_so(preparada: Path) -> None:
    """Três formas sempre juntas e uma solta: uma comunidade no diagrama."""
    xa, xb, xc, xd = (f"{MARCA_DA_FORMA}{letra}" for letra in "abcd")
    _regravar_dtm(preparada, [["uce_id", xa, xb, xc, xd],
                              ["u1", "1", "1", "1", "0"],
                              ["u2", "1", "1", "1", "0"],
                              ["u3", "1", "1", "1", "1"]])


def _coluna_repetida(preparada: Path) -> None:
    linhas = _ler_dtm(preparada)
    _regravar_dtm(preparada, [[*linha, linha[1]] for linha in linhas])


def _coluna_repetida_depois_da_nfc(preparada: Path) -> None:
    forma = f"{MARCA_DA_FORMA}ê"
    _regravar_dtm(preparada, [["uce_id", forma,
                               unicodedata.normalize("NFD", forma), "xb"],
                              ["u1", "1", "1", "1"], ["u2", "1", "1", "1"]])


def _so_o_cabecalho(preparada: Path) -> None:
    _regravar_dtm(preparada, [_ler_dtm(preparada)[0]])


@pytest.mark.parametrize(("estragar", "opcoes", "trecho"), [
    (_uma_comunidade_so, (), "1 comunidade"),
    (_coluna_repetida, (), "mais de uma coluna"),
    (_coluna_repetida_depois_da_nfc, (), "depois da NFC"),
    (_so_o_cabecalho, (), "nenhum par"),
    (lambda p: None, ("--min-cooc", "1000"), "nenhum par"),
    (lambda p: (p / "dtm.csv").unlink(), (), "o mapa temático requer"),
    (lambda p: (p / "dtm.csv").write_text("", encoding="utf-8"), (), "vazio"),
    (lambda p: (p / "dtm.csv").write_text("\n", encoding="utf-8"), (), "vazio"),
    (lambda p: None, ("--resolucao", "0"), "--resolucao"),
    (lambda p: None, ("--resolucao", "-1"), "--resolucao"),
], ids=["uma_comunidade", "coluna_repetida", "repetida_na_nfc", "sem_uce",
        "sem_aresta", "sem_dtm", "dtm_vazio", "dtm_so_quebra",
        "resolucao_zero", "resolucao_negativa"])
def test_main_mapa_tematico_degenerate_input_returns_2_and_writes_nothing(
    preparada: Path, rodar: Callable[..., int],
    capsys: pytest.CaptureFixture[str],
    estragar: Callable[[Path], None], opcoes: tuple[str, ...], trecho: str,
) -> None:
    """RN-36 ERRO e código 2, sem traceback, sem forma na mensagem e sem gravar."""
    # Arrange
    _marcar_formas(preparada)
    estragar(preparada)

    # Act
    code = rodar(run_extras, "--prepared", str(preparada), "--what",
                 "mapa_tematico", *opcoes)

    # Assert
    erro = capsys.readouterr().err
    assert code == 2
    assert erro.startswith("ERRO: ")
    assert trecho in erro
    assert "Traceback" not in erro
    assert MARCA_DA_FORMA not in unicodedata.normalize("NFC", erro)
    assert _nada_do_tematico_gravado(preparada)


def test_main_mapa_tematico_checks_options_before_reading_the_matrix(
    preparada: Path, rodar: Callable[..., int],
    capsys: pytest.CaptureFixture[str],
) -> None:
    # Arrange
    (preparada / "dtm.csv").unlink()

    # Act
    code = rodar(run_extras, "--prepared", str(preparada), "--what",
                 "mapa_tematico", "--resolucao", "-0.5")

    # Assert
    assert code == 2
    assert "--resolucao" in capsys.readouterr().err


@pytest.mark.parametrize("opcoes", [
    ("--max-arestas", "0"), ("--resolucao", "nan"), ("--resolucao", "inf"),
    ("--resolucao", "abc"), ("--top", "0"), ("--min-cooc", "0"),
])
def test_main_mapa_tematico_invalid_argument_stops_at_argparse(
    preparada: Path, rodar: Callable[..., int], opcoes: tuple[str, ...],
) -> None:
    # Act
    with pytest.raises(SystemExit) as saida:
        rodar(run_extras, "--prepared", str(preparada), "--what",
              "mapa_tematico", *opcoes)

    # Assert
    assert saida.value.code == 2
    assert _nada_do_tematico_gravado(preparada)


@pytest.mark.parametrize("ocupado", [*SAIDAS_DO_TEMATICO])
def test_main_mapa_tematico_output_path_that_is_a_dir_returns_2(
    preparada: Path, rodar: Callable[..., int],
    capsys: pytest.CaptureFixture[str], ocupado: str,
) -> None:
    """RN-36 Caminho de saída ocupado por pasta para antes de gravar."""
    # Arrange
    (preparada / "extras" / ocupado).mkdir(parents=True)

    # Act
    code = rodar(run_extras, "--prepared", str(preparada), "--what",
                 "mapa_tematico")

    # Assert
    assert code == 2
    assert capsys.readouterr().err.startswith("ERRO: ")
    assert sorted(p.name for p in (preparada / "extras").iterdir()) == [ocupado]


def test_main_mapa_tematico_extras_that_is_a_file_returns_2(
    preparada: Path, rodar: Callable[..., int],
    capsys: pytest.CaptureFixture[str],
) -> None:
    # Arrange
    (preparada / "extras").write_text("", encoding="utf-8")

    # Act
    code = rodar(run_extras, "--prepared", str(preparada), "--what",
                 "mapa_tematico")

    # Assert
    assert code == 2
    assert capsys.readouterr().err.startswith("ERRO: ")
    assert (preparada / "extras").is_file()


def test_main_other_subcommands_keep_top_30_without_mapa_tematico_options(
    preparada: Path, rodar: Callable[..., int],
) -> None:
    """RN-36 O padrão 120 do --top vale só no mapa temático."""
    # Act
    rodar(run_extras, "--prepared", str(preparada), "--what", "ngram_net")
    rodar(run_extras, "--prepared", str(preparada), "--what", "ppmi")

    # Assert
    rede = json.loads((preparada / run_extras.manifesto.caminho_relativo_manifesto(
        "extras", run_extras._nome_da_rede_ngramas(2, "frequencia"))).read_text(
            encoding="utf-8"))
    ppmi_ = json.loads(_manifesto_do_ppmi(preparada).read_text(encoding="utf-8"))
    assert rede["parametros"]["top"] == 30
    assert ppmi_["parametros"]["top"] == 200
    assert not OPCOES_DO_TEMATICO & set(rede["parametros"])
    assert not {"max_arestas", "resolucao"} & set(ppmi_["parametros"])


def _args_de_todas_as_opcoes(what: str, top: int = 30) -> run_extras.argparse.Namespace:
    return run_extras.argparse.Namespace(
        prepared="x", what=what, n=2, query="", direction="right", depth=2,
        top=top, indice="frequencia", min_freq=2, frases=3, conceitos=None,
        janela=10, classe=None, variavel=None, valor=None, medida="lr",
        correcao="padrao", alpha=0.75, min_cooc=2, max_arestas=400,
        resolucao=0.5)


def test_parametros_do_manifesto_of_mapa_tematico_keep_its_options() -> None:
    # Act
    parametros = run_extras._parametros_do_manifesto(
        _args_de_todas_as_opcoes("mapa_tematico", 120))

    # Assert
    assert set(parametros) == {"prepared", "what", "n", "query", "direction",
                               "depth", "top", *OPCOES_DO_TEMATICO}


@pytest.mark.parametrize(
    "what", ["wordcloud", "ngrams", "wordtree", "heatmap", "yake",
             "corpus_colorido", "associacoes", "resumo", "conceitos",
             "ngram_net", "expressoes", "keyness", "ppmi", "mapa_topicos"])
def test_parametros_do_manifesto_of_other_extras_skip_mapa_tematico_options(
    what: str,
) -> None:
    # Act
    parametros = run_extras._parametros_do_manifesto(
        _args_de_todas_as_opcoes(what))

    # Assert
    assert not {"max_arestas", "resolucao"} & set(parametros)


# ------------------------------------------------------- nuvem por classe

#: Saídas fixas da nuvem por classe, na pasta ``extras``.
CSV_DA_NUVEM = "nuvem_classes.csv"
#: Marca que substitui as formas do perfil nos testes de vazamento.
MARCA_DA_NUVEM = "zzformadanuvem"
#: Assinatura de todo arquivo PNG.
ASSINATURA_PNG = b"\x89PNG\r\n\x1a\n"


def _caminho_do_perfil(preparada: Path) -> Path:
    return preparada / "chd" / "characteristic_terms.csv"


def _ler_perfil(preparada: Path) -> list[list[str]]:
    with _caminho_do_perfil(preparada).open(encoding="utf-8", newline="") as f:
        return list(csv.reader(f, delimiter=";"))


def _regravar_perfil(preparada: Path, linhas: list[list[str]]) -> None:
    with _caminho_do_perfil(preparada).open("w", encoding="utf-8", newline="") as f:
        csv.writer(f, delimiter=";", lineterminator="\n").writerows(linhas)


def _manifesto_da_nuvem(preparada: Path) -> Path:
    return preparada / run_extras.manifesto.caminho_relativo_manifesto(
        "extras", "nuvem_classes")


def _esperado_da_nuvem(
    preparada: Path, top: int = 100, tamanho: str = "qui2",
) -> tuple[str, dict[int, list[str]]]:
    """CSV das funções puras sobre o perfil, lido aqui por conta própria."""
    from labiialex_pipeline import nuvem_classes
    from labiialex_pipeline.reinert import CharacteristicTerm

    cabecalho, *linhas = _ler_perfil(preparada)
    col = {nome: k for k, nome in enumerate(cabecalho)}
    perfis: dict[int, list[CharacteristicTerm]] = {}
    for linha in linhas:
        perfis.setdefault(int(linha[col["classe"]]), []).append(CharacteristicTerm(
            form=linha[col["forma"]], chi2=float(linha[col["qui2"]]),
            sign=linha[col["sinal"]], n_in_class=int(linha[col["n_classe"]]),
            n_total=int(linha[col["n_total"]])))
    nuvens = nuvem_classes.montar_nuvens(perfis, top, tamanho)
    return (nuvem_classes.texto_do_csv(nuvens, tamanho),
            {c: [p.forma for p in palavras] for c, palavras in nuvens.items()})


def _dimensao_png(caminho: Path) -> tuple[int, int]:
    """Largura e altura gravadas no cabeçalho IHDR do PNG."""
    dados = caminho.read_bytes()
    return (int.from_bytes(dados[16:20], "big"), int.from_bytes(dados[20:24], "big"))


def _bytes_da_nuvem(preparada: Path) -> dict[str, bytes]:
    """Bytes do CSV e das PNG da nuvem por classe."""
    return {p.name: p.read_bytes()
            for p in sorted((preparada / "extras").iterdir())
            if p.name == CSV_DA_NUVEM or p.name.startswith("nuvem_classe_")}


def _nada_da_nuvem_gravado(preparada: Path) -> bool:
    """Sem a pasta ``extras`` e sem saída nem manifesto da nuvem por classe."""
    return (not (preparada / "extras").exists()
            and not list(preparada.rglob("*nuvem_classe*")))


def test_main_nuvem_classes_writes_csv_of_pure_functions_pngs_and_manifest(
    preparada: Path, rodar: Callable[..., int], monkeypatch: pytest.MonkeyPatch,
) -> None:
    """RN-38 CSV das funções puras e uma PNG por classe, sem reler o dicionário."""
    # Arrange: reler o corpus ou o dicionário quebra o teste
    def _nao_carregar(prepared: Path) -> None:
        raise AssertionError("a nuvem por classe não relê o corpus nem o dicionário")

    monkeypatch.setattr(run_extras, "_load", _nao_carregar)
    texto, formas = _esperado_da_nuvem(preparada)

    # Act
    code = rodar(run_extras, "--prepared", str(preparada), "--what",
                 "nuvem_classes")

    # Assert
    extras_dir = preparada / "extras"
    dados = json.loads(_manifesto_da_nuvem(preparada).read_text(encoding="utf-8"))
    pngs = [f"nuvem_classe_{c}.png" for c in formas]
    assert code == 0
    assert len(formas) == 3 and all(formas.values())
    assert (extras_dir / CSV_DA_NUVEM).read_text(encoding="utf-8") == texto
    assert sorted(p.name for p in extras_dir.iterdir()) == sorted([
        "manifesto_extras_nuvem_classes.json", CSV_DA_NUVEM, *pngs])
    for nome in pngs:
        assert (extras_dir / nome).read_bytes().startswith(ASSINATURA_PNG)
        assert _dimensao_png(extras_dir / nome) == (
            run_extras.LARGURA_DA_NUVEM * run_extras.ESCALA_DA_NUVEM,
            run_extras.ALTURA_DA_NUVEM * run_extras.ESCALA_DA_NUVEM
            + round(run_extras.ALTURA_DA_NOTA_DA_NUVEM * figuras.DPI))
    assert "nuvem_classes" not in run_extras.LEEM_O_DICIONARIO
    assert (dados["parametros"]["top"], dados["parametros"]["tamanho"]) == (
        100, "qui2")
    assert not {"min_freq", "frases", "alpha", "max_arestas"} & set(
        dados["parametros"])
    assert dados["dicionario"]["fonte"] == run_extras.manifesto.FONTE_PREPARACAO


def test_main_nuvem_classes_applies_top_and_tamanho_frequencia(
    preparada: Path, rodar: Callable[..., int],
) -> None:
    """RN-38 O --top e o --tamanho chegam às funções puras e ao manifesto."""
    # Arrange
    texto, formas = _esperado_da_nuvem(preparada, 5, "frequencia")

    # Act
    code = rodar(run_extras, "--prepared", str(preparada), "--what",
                 "nuvem_classes", "--top", "5", "--tamanho", "frequencia")

    # Assert
    dados = json.loads(_manifesto_da_nuvem(preparada).read_text(encoding="utf-8"))
    assert code == 0
    assert (preparada / "extras" / CSV_DA_NUVEM).read_text(encoding="utf-8") == texto
    assert texto != _esperado_da_nuvem(preparada, 5, "qui2")[0]
    assert all(len(lista) == 5 for lista in formas.values())
    assert (dados["parametros"]["top"], dados["parametros"]["tamanho"]) == (
        5, "frequencia")


def test_main_nuvem_classes_repeats_same_bytes(
    preparada: Path, rodar: Callable[..., int],
) -> None:
    """RNF-01 Duas rodadas gravam os mesmos bytes, PNG inclusive."""
    # Arrange
    rodar(run_extras, "--prepared", str(preparada), "--what", "nuvem_classes")
    antes = _bytes_da_nuvem(preparada)

    # Act
    rodar(run_extras, "--prepared", str(preparada), "--what", "nuvem_classes")

    # Assert
    assert len(antes) == 4
    assert _bytes_da_nuvem(preparada) == antes


@pytest.mark.parametrize("mudar", ["embaralhar", "nfd"])
def test_main_nuvem_classes_row_order_and_nfd_give_the_same_bytes(
    preparada: Path, rodar: Callable[..., int], mudar: str,
) -> None:
    """RNF-01 A ordem das linhas e a forma Unicode do perfil não mudam a saída."""
    # Arrange
    rodar(run_extras, "--prepared", str(preparada), "--what", "nuvem_classes")
    antes = _bytes_da_nuvem(preparada)
    cabecalho, *linhas = _ler_perfil(preparada)
    original = [list(linha) for linha in linhas]
    if mudar == "embaralhar":
        Random(7).shuffle(linhas)
    else:
        linhas = [[unicodedata.normalize("NFD", c) for c in linha]
                  for linha in linhas]
    _regravar_perfil(preparada, [cabecalho, *linhas])

    # Act
    rodar(run_extras, "--prepared", str(preparada), "--what", "nuvem_classes")

    # Assert
    assert _ler_perfil(preparada)[1:] != original
    assert _bytes_da_nuvem(preparada) == antes


def test_main_nuvem_classes_uses_size_and_seed_of_the_global_cloud(
    preparada: Path, rodar: Callable[..., int], monkeypatch: pytest.MonkeyPatch,
) -> None:
    """RN-38 A nuvem da classe usa o tamanho e a semente do do_wordcloud."""
    # Arrange: um wordcloud falso que guarda o que recebe
    chamadas: list[dict[str, object]] = []
    fake = types.ModuleType("wordcloud")

    class WordCloud:
        def __init__(self, **kwargs: object) -> None:
            self.registro = dict(kwargs)
            chamadas.append(self.registro)

        def generate_from_frequencies(self, frequencies: dict) -> WordCloud:
            self.registro["frequencias"] = list(frequencies.items())
            self.layout_ = _por_no_lugar(frequencies)
            return self

        def to_image(self) -> np.ndarray:
            return np.full((400, 400, 3), 255, np.uint8)

    fake.WordCloud = WordCloud
    monkeypatch.setitem(sys.modules, "wordcloud", fake)
    (preparada / "extras").mkdir()
    run_extras.do_wordcloud(preparada, preparada / "extras")
    _, formas = _esperado_da_nuvem(preparada)

    # Act
    code = rodar(run_extras, "--prepared", str(preparada), "--what",
                 "nuvem_classes")

    # Assert
    global_, *das_classes = chamadas
    assert code == 0
    assert len(das_classes) == len(formas)
    for classe, registro in zip(formas, das_classes):
        iguais = ("width", "height", "scale", "random_state", "font_path",
                  "background_color", "prefer_horizontal", "min_font_size")
        assert {chave: registro[chave] for chave in iguais} == {
            chave: global_[chave] for chave in iguais}
        assert registro["background_color"] == "white"
        maior = max(registro["frequencias"], key=lambda par: par[1])[0]
        assert registro["color_func"](maior, 10, (0, 0), None, None) == (
            figuras.cor(classe - 1, len(formas)))
        assert registro["max_words"] == len(formas[classe])
        assert [f for f, _ in registro["frequencias"]] == formas[classe]


def _marcar_formas_do_perfil(preparada: Path) -> None:
    """Troca cada forma do perfil por uma marca, mantendo o resto."""
    cabecalho, *linhas = _ler_perfil(preparada)
    k = cabecalho.index("forma")
    for numero, linha in enumerate(linhas, start=1):
        linha[k] = f"{MARCA_DA_NUVEM}{numero:04d}"
    _regravar_perfil(preparada, [cabecalho, *linhas])


def test_main_nuvem_classes_console_shows_counts_but_no_form(
    preparada: Path, rodar: Callable[..., int],
    capsys: pytest.CaptureFixture[str],
) -> None:
    """RN-38 O console mostra caminhos e contagens, nunca uma forma."""
    # Arrange
    _marcar_formas_do_perfil(preparada)

    # Act
    code = rodar(run_extras, "--prepared", str(preparada), "--what",
                 "nuvem_classes")

    # Assert
    saida = capsys.readouterr()
    console = saida.out + saida.err
    assert code == 0
    assert MARCA_DA_NUVEM in (preparada / "extras" / CSV_DA_NUVEM).read_text(
        encoding="utf-8")
    assert MARCA_DA_NUVEM not in console
    assert "classe 1: " in console and CSV_DA_NUVEM in console
    assert any(linha.startswith(">>> AVISO") and "nome próprio" in linha
               for linha in saida.out.splitlines())


def test_main_nuvem_classes_class_without_positive_form_warns_and_drops_old_png(
    preparada: Path, rodar: Callable[..., int],
    capsys: pytest.CaptureFixture[str],
) -> None:
    """RN-38 Classe sem forma + fica sem PNG, e a PNG antiga dela sai."""
    # Arrange
    cabecalho, *linhas = _ler_perfil(preparada)
    col_classe, col_sinal = cabecalho.index("classe"), cabecalho.index("sinal")
    for linha in linhas:
        if linha[col_classe] == "2":
            linha[col_sinal] = "-"
    _regravar_perfil(preparada, [cabecalho, *linhas])
    extras_dir = preparada / "extras"
    extras_dir.mkdir()
    ficam = ("nuvem_classe_x.png", "nuvem_classe_0.png", "nuvem_classe_007.png",
             "nuvem_classe_9.png.bak", "minha_nuvem_classe_9.png")
    for nome in ("nuvem_classe_2.png", "nuvem_classe_9.png", *ficam):
        (extras_dir / nome).write_bytes(b"antiga")
    (extras_dir / "nuvem_classe_8.png").mkdir()

    # Act
    code = rodar(run_extras, "--prepared", str(preparada), "--what",
                 "nuvem_classes")

    # Assert
    saida = capsys.readouterr().out
    texto = (extras_dir / CSV_DA_NUVEM).read_text(encoding="utf-8")
    assert code == 0
    assert texto == _esperado_da_nuvem(preparada)[0]
    assert not [linha for linha in texto.splitlines() if linha.startswith("2;")]
    assert sorted(p.name for p in extras_dir.iterdir()) == sorted([
        "manifesto_extras_nuvem_classes.json", CSV_DA_NUVEM, "nuvem_classe_1.png",
        "nuvem_classe_3.png", "nuvem_classe_8.png", *ficam])
    assert (extras_dir / "nuvem_classe_8.png").is_dir()
    assert any(linha.startswith(">>> AVISO: classe 2 sem forma")
               for linha in saida.splitlines())
    assert any(linha.startswith(">>> AVISO") and "2 nuvens" in linha
               for linha in saida.splitlines())


def _so_cabecalho_no_perfil(preparada: Path) -> None:
    _regravar_perfil(preparada, _ler_perfil(preparada)[:1])


def _so_classe_zero(preparada: Path) -> None:
    cabecalho, *linhas = _ler_perfil(preparada)
    k = cabecalho.index("classe")
    _regravar_perfil(preparada, [cabecalho, *[[*linha[:k], "0", *linha[k + 1:]]
                                              for linha in linhas]])


def _reescrever_classes_da_chd(preparada: Path, classe: str) -> None:
    caminho = preparada / "chd" / "chd_classes.csv"
    with caminho.open(encoding="utf-8", newline="") as f:
        cabecalho, *linhas = list(csv.reader(f, delimiter=";"))
    k = cabecalho.index("classe_py")
    for linha in linhas:
        linha[k] = classe
    with caminho.open("w", encoding="utf-8", newline="") as f:
        csv.writer(f, delimiter=";", lineterminator="\n").writerows(
            [cabecalho, *linhas])


def _chd_sem_classe(preparada: Path) -> None:
    _reescrever_classes_da_chd(preparada, "0")


def _classe_do_perfil_fora_da_chd(preparada: Path) -> None:
    cabecalho, *linhas = _ler_perfil(preparada)
    linhas[0][cabecalho.index("classe")] = "9"
    _regravar_perfil(preparada, [cabecalho, *linhas])


def _todo_sinal_negativo(preparada: Path) -> None:
    cabecalho, *linhas = _ler_perfil(preparada)
    k = cabecalho.index("sinal")
    _regravar_perfil(preparada, [cabecalho, *[[*linha[:k], "-", *linha[k + 1:]]
                                              for linha in linhas]])


def _trocar_primeira_celula(coluna: str, valor: str) -> Callable[[Path], None]:
    def _trocar(preparada: Path) -> None:
        cabecalho, *linhas = _ler_perfil(preparada)
        k = cabecalho.index(coluna)
        sinal = cabecalho.index("sinal")
        alvo = next(linha for linha in linhas if linha[sinal] == "+")
        alvo[k] = valor
        _regravar_perfil(preparada, [cabecalho, *linhas])
    return _trocar


def _tirar_coluna_qui2(preparada: Path) -> None:
    cabecalho, *linhas = _ler_perfil(preparada)
    k = cabecalho.index("qui2")
    _regravar_perfil(preparada, [linha[:k] + linha[k + 1:]
                                 for linha in [cabecalho, *linhas]])


def _forma_repetida_na_nfc(preparada: Path) -> None:
    cabecalho, *linhas = _ler_perfil(preparada)
    forma = f"{MARCA_DA_NUVEM}ç"
    k = cabecalho.index("forma")
    primeira, segunda = [linha for linha in linhas
                         if linha[cabecalho.index("classe")] == "1"][:2]
    primeira[k] = forma
    segunda[k] = unicodedata.normalize("NFD", forma)
    _regravar_perfil(preparada, [cabecalho, *linhas])


@pytest.mark.parametrize(("estragar", "trecho"), [
    (lambda p: _caminho_do_perfil(p).unlink(), "requer a Parte 2"),
    (lambda p: shutil.rmtree(p / "chd"), "requer a Parte 2"),
    (_so_cabecalho_no_perfil, "nenhuma das 3 classes"),
    (_so_classe_zero, "nenhuma das 3 classes"),
    (_chd_sem_classe, "não tem classe maior que 0"),
    (lambda p: (p / "chd" / "chd_classes.csv").unlink(), "requer a Parte 2"),
    (_classe_do_perfil_fora_da_chd, "classe 9"),
    (_todo_sinal_negativo, "nenhuma das 3 classes"),
    (_tirar_coluna_qui2, "falta a coluna qui2"),
    (_trocar_primeira_celula("qui2", "abc"), "não numérico na coluna qui2"),
    (_trocar_primeira_celula("qui2", "nan"), "não finito"),
    (_trocar_primeira_celula("classe", "x"), "não numérico na coluna classe"),
    (_forma_repetida_na_nfc, "mais de uma linha"),
], ids=["sem_perfil", "sem_chd", "perfil_vazio", "so_classe_zero",
        "chd_sem_classe", "sem_chd_classes", "classe_fora_da_chd",
        "sem_forma_positiva", "sem_coluna", "qui2_texto", "qui2_nan",
        "classe_texto", "repetida_na_nfc"])
def test_main_nuvem_classes_degenerate_input_returns_2_and_writes_nothing(
    preparada: Path, rodar: Callable[..., int],
    capsys: pytest.CaptureFixture[str],
    estragar: Callable[[Path], None], trecho: str,
) -> None:
    """RNF-08 RN-38 ERRO e código 2, sem traceback, sem forma e sem gravar."""
    # Arrange
    _marcar_formas_do_perfil(preparada)
    estragar(preparada)

    # Act
    code = rodar(run_extras, "--prepared", str(preparada), "--what",
                 "nuvem_classes")

    # Assert
    erro = capsys.readouterr().err
    assert code == 2
    assert erro.startswith("ERRO: ")
    assert trecho in erro
    assert "Traceback" not in erro
    assert MARCA_DA_NUVEM not in unicodedata.normalize("NFC", erro)
    assert _nada_da_nuvem_gravado(preparada)


@pytest.mark.parametrize("opcoes", [
    ("--top", "0"), ("--top", "-1"), ("--top", "x"), ("--tamanho", "chi2"),
])
def test_main_nuvem_classes_invalid_argument_stops_at_argparse(
    preparada: Path, rodar: Callable[..., int], opcoes: tuple[str, ...],
) -> None:
    # Act
    with pytest.raises(SystemExit) as saida:
        rodar(run_extras, "--prepared", str(preparada), "--what",
              "nuvem_classes", *opcoes)

    # Assert
    assert saida.value.code == 2
    assert _nada_da_nuvem_gravado(preparada)


@pytest.mark.parametrize("ocupado", [CSV_DA_NUVEM, "nuvem_classe_1.png"])
def test_main_nuvem_classes_output_path_that_is_a_dir_returns_2(
    preparada: Path, rodar: Callable[..., int],
    capsys: pytest.CaptureFixture[str], ocupado: str,
) -> None:
    # Arrange
    (preparada / "extras" / ocupado).mkdir(parents=True)

    # Act
    code = rodar(run_extras, "--prepared", str(preparada), "--what",
                 "nuvem_classes")

    # Assert
    assert code == 2
    assert capsys.readouterr().err.startswith("ERRO: ")
    assert sorted(p.name for p in (preparada / "extras").iterdir()) == [ocupado]


def test_main_nuvem_classes_extras_that_is_a_file_returns_2(
    preparada: Path, rodar: Callable[..., int],
    capsys: pytest.CaptureFixture[str],
) -> None:
    # Arrange
    (preparada / "extras").write_text("", encoding="utf-8")

    # Act
    code = rodar(run_extras, "--prepared", str(preparada), "--what",
                 "nuvem_classes")

    # Assert
    assert code == 2
    assert capsys.readouterr().err.startswith("ERRO: ")
    assert (preparada / "extras").is_file()


def test_main_wordcloud_keeps_top_30_without_tamanho(
    preparada: Path, rodar: Callable[..., int],
) -> None:
    """RN-38 O padrão 100 do --top e o --tamanho valem só na nuvem por classe."""
    # Act
    code = rodar(run_extras, "--prepared", str(preparada), "--what", "wordcloud")

    # Assert
    dados = json.loads((preparada / run_extras.manifesto.caminho_relativo_manifesto(
        "extras", "wordcloud")).read_text(encoding="utf-8"))
    assert code == 0
    assert dados["parametros"]["top"] == 30
    assert "tamanho" not in dados["parametros"]


def test_parametros_do_manifesto_of_nuvem_classes_keep_tamanho() -> None:
    # Arrange
    args = _args_de_todas_as_opcoes("nuvem_classes", 100)
    args.tamanho = "qui2"

    # Act
    parametros = run_extras._parametros_do_manifesto(args)

    # Assert
    assert set(parametros) == {"prepared", "what", "n", "query", "direction",
                               "depth", "top", "tamanho"}


@pytest.mark.parametrize(
    "what", ["wordcloud", "ngrams", "wordtree", "heatmap", "yake",
             "corpus_colorido", "associacoes", "resumo", "conceitos",
             "ngram_net", "expressoes", "keyness", "ppmi", "mapa_topicos",
             "mapa_tematico"])
def test_parametros_do_manifesto_of_other_extras_skip_tamanho(what: str) -> None:
    # Arrange
    args = _args_de_todas_as_opcoes(what)
    args.tamanho = "qui2"

    # Act
    parametros = run_extras._parametros_do_manifesto(args)

    # Assert
    assert "tamanho" not in parametros


def test_main_nuvem_classes_class_without_profile_line_warns_and_drops_old_png(
    preparada: Path, rodar: Callable[..., int],
    capsys: pytest.CaptureFixture[str],
) -> None:
    """RN-38 Classe da CHD sem linha no perfil dá aviso próprio e fica sem PNG."""
    # Arrange
    cabecalho, *linhas = _ler_perfil(preparada)
    k = cabecalho.index("classe")
    _regravar_perfil(preparada, [cabecalho, *[l for l in linhas if l[k] != "2"]])
    extras_dir = preparada / "extras"
    extras_dir.mkdir()
    (extras_dir / "nuvem_classe_2.png").write_bytes(b"antiga")

    # Act
    code = rodar(run_extras, "--prepared", str(preparada), "--what",
                 "nuvem_classes")

    # Assert
    saida = capsys.readouterr().out
    assert code == 0
    assert not (extras_dir / "nuvem_classe_2.png").exists()
    assert (extras_dir / "nuvem_classe_1.png").is_file()
    assert (extras_dir / "nuvem_classe_3.png").is_file()
    assert any(linha.startswith(">>> AVISO: classe 2 sem forma")
               for linha in saida.splitlines())


def _wordcloud_sem_espaco(
    monkeypatch: pytest.MonkeyPatch, classe_que_falha: int,
) -> None:
    """WordCloud falso que levanta ValueError na n-ésima nuvem, como o real."""
    fake = types.ModuleType("wordcloud")
    contagem = [0]

    class WordCloud:
        def __init__(self, **kwargs: object) -> None:
            pass

        def generate_from_frequencies(self, frequencies: dict) -> WordCloud:
            contagem[0] += 1
            if contagem[0] == classe_que_falha:
                raise ValueError(f"Couldn't find space to draw {list(frequencies)}")
            self.layout_ = list(frequencies)
            return self

    fake.WordCloud = WordCloud
    monkeypatch.setitem(sys.modules, "wordcloud", fake)


@pytest.mark.parametrize("classe_que_falha", [1, 3])
def test_main_nuvem_classes_wordcloud_error_returns_2_and_writes_nothing(
    preparada: Path, rodar: Callable[..., int], monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str], classe_que_falha: int,
) -> None:
    """RNF-08 RN-38 Erro do WordCloud vira ERRO e código 2, sem gravar nada."""
    # Arrange
    _marcar_formas_do_perfil(preparada)
    _wordcloud_sem_espaco(monkeypatch, classe_que_falha)

    # Act
    code = rodar(run_extras, "--prepared", str(preparada), "--what",
                 "nuvem_classes")

    # Assert
    erro = capsys.readouterr().err
    assert code == 2
    assert erro.startswith("ERRO: ")
    assert f"classe {classe_que_falha}" in erro
    assert "Traceback" not in erro and MARCA_DA_NUVEM not in erro
    assert _nada_da_nuvem_gravado(preparada)


def test_main_nuvem_classes_real_wordcloud_without_space_returns_2(
    preparada: Path, rodar: Callable[..., int],
    capsys: pytest.CaptureFixture[str],
) -> None:
    """RN-38 Formas que não cabem na figura param o wordcloud real sem gravar."""
    # Arrange: duas formas de 1500 letras na classe 1, como na revisão
    cabecalho, *linhas = _ler_perfil(preparada)
    col = {nome: k for k, nome in enumerate(cabecalho)}
    longas = []
    for letra in "ab":
        linha = [""] * len(cabecalho)
        linha[col["classe"]], linha[col["forma"]] = "1", letra * 1500
        linha[col["qui2"]], linha[col["sinal"]] = "999.0", "+"
        linha[col["n_classe"]], linha[col["n_total"]] = "5", "5"
        longas.append(linha)
    _regravar_perfil(preparada, [cabecalho, *[l for l in linhas
                                              if l[col["classe"]] != "1"],
                                 *longas])

    # Act
    code = rodar(run_extras, "--prepared", str(preparada), "--what",
                 "nuvem_classes")

    # Assert
    erro = capsys.readouterr().err
    assert code == 2
    assert erro.startswith("ERRO: ") and "classe 1" in erro
    assert "Traceback" not in erro and "a" * 50 not in erro
    assert _nada_da_nuvem_gravado(preparada)


# ------------------------------------- B5-9: árvore de palavras dos dois lados

#: Cabeçalho do CSV das arestas da árvore dos dois lados.
COLUNAS_DA_ARVORE = ["lado", "profundidade", "pai", "filho", "contagem"]


def _rodar_arvore(
    rodar: Callable[..., int], preparada: Path, consulta: str, direcao: str,
    *extra: str,
) -> int:
    """Roda o ``--what wordtree`` com a consulta e a direção dadas."""
    return rodar(run_extras, "--prepared", str(preparada), "--what", "wordtree",
                 "--query", consulta, "--direction", direcao, *extra)


def _trocar_documentos(
    monkeypatch: pytest.MonkeyPatch, textos: list[str],
) -> None:
    """Faz o ``_load`` devolver documentos sintéticos, com o mesmo dicionário."""
    from labiialex_pipeline.corpus import Uci

    carregar = run_extras._load

    def _load(prepared: Path):
        info, processor, _ucis = carregar(prepared)
        return info, processor, [Uci(f"D{i:02d}", {}, texto)
                                 for i, texto in enumerate(textos)]

    monkeypatch.setattr(run_extras, "_load", _load)


def _ramos(no, caminho: tuple[str, ...]) -> dict[tuple[str, ...], int]:
    """Cada ramo da árvore pelo caminho a partir da raiz, com a contagem."""
    ramos: dict[tuple[str, ...], int] = {}
    for palavra, filho in no.children.items():
        ramos[(*caminho, palavra)] = filho.count
        ramos.update(_ramos(filho, (*caminho, palavra)))
    return ramos


def test_main_wordtree_both_halves_equal_the_left_and_right_files(
    preparada: Path, rodar: Callable[..., int],
) -> None:
    """RN-39 As metades do TXT são os TXT de left e de right."""
    # Arrange
    for direcao in ("left", "right"):
        assert _rodar_arvore(rodar, preparada, "comida", direcao, "--depth",
                             "3") == 0
    extras_dir = preparada / "extras"
    esquerda = (extras_dir / "wordtree_comida_left.txt").read_text(
        encoding="utf-8").split("\n")
    direita = (extras_dir / "wordtree_comida_right.txt").read_text(
        encoding="utf-8").split("\n")

    # Act
    code = _rodar_arvore(rodar, preparada, "comida", "both", "--depth", "3")

    # Assert
    linhas = (extras_dir / "wordtree_comida_both.txt").read_text(
        encoding="utf-8").split("\n")
    cabecalhos = run_extras.extras.WORD_TREE_BOTH_HEADERS
    assert code == 0
    assert len(esquerda) > 2 and len(direita) > 2
    assert linhas == [cabecalhos["esquerda"], *esquerda, "",
                      cabecalhos["direita"], *direita]


def test_main_wordtree_both_csv_read_back_gives_the_two_trees(
    preparada: Path, rodar: Callable[..., int],
) -> None:
    """RN-39 O CSV relido dá cada ramo das duas árvores, com a contagem."""
    # Arrange
    info, processor, ucis = run_extras._load(preparada)
    esperado = {
        (lado, *caminho): contagem
        for lado, direcao in (("esquerda", "left"), ("direita", "right"))
        for caminho, contagem in _ramos(run_extras.extras.word_tree(
            ucis, processor, "comida", direction=direcao, depth=3), ()).items()
    }

    # Act
    code = _rodar_arvore(rodar, preparada, "comida", "both", "--depth", "3")

    # Assert
    caminho = preparada / "extras" / "wordtree_comida_both.csv"
    with caminho.open(encoding="utf-8", newline="") as arquivo:
        cabecalho, *linhas = list(csv.reader(arquivo, delimiter=";"))
    lido = {}
    for lado, profundidade, pai, filho, contagem in linhas:
        trecho = pai.split(" ")
        assert trecho[0] == "comida"
        assert len(trecho) == int(profundidade)
        lido[(lado, *trecho[1:], filho)] = int(contagem)
    assert code == 0
    assert cabecalho == COLUNAS_DA_ARVORE
    assert len(lido) == len(linhas)
    assert lido == esperado
    assert [linha[0] for linha in linhas] == sorted(
        (linha[0] for linha in linhas), key=["esquerda", "direita"].index)


def test_main_wordtree_both_csv_keeps_the_order_of_the_txt(
    preparada: Path, rodar: Callable[..., int],
) -> None:
    """RN-39 Cada linha da árvore no TXT, fora a raiz, é a do CSV na mesma ordem."""
    # Act
    _rodar_arvore(rodar, preparada, "comida", "both", "--depth", "3")

    # Assert
    extras_dir = preparada / "extras"
    txt = (extras_dir / "wordtree_comida_both.txt").read_text(
        encoding="utf-8").split("\n")
    linhas = _ler_tabela(extras_dir / "wordtree_comida_both.csv")
    ramos = [(len(t) - len(t.lstrip(" "))) // 2 for t in txt if t.startswith("  ")]
    assert [f"{l['filho']} ({l['contagem']})" for l in linhas] == [
        t.strip() for t in txt if t.startswith("  ")]
    assert [int(l["profundidade"]) for l in linhas] == ramos


def test_texto_das_arestas_quotes_a_field_and_reads_back_whole() -> None:
    """RN-39 O CSV sai do csv.writer: ``;`` e aspas voltam inteiros na releitura."""
    # Arrange
    arestas = [("esquerda", 1, 'a;b "c"', "d", 2), ("direita", 2, "a e", "f", 1)]

    # Act
    texto = run_extras._texto_das_arestas(arestas)

    # Assert
    cabecalho, *linhas = list(csv.reader(texto.splitlines(), delimiter=";"))
    assert cabecalho == COLUNAS_DA_ARVORE
    assert linhas == [[str(campo) for campo in a] for a in arestas]
    assert texto.endswith("\n") and "\r" not in texto


def test_main_wordtree_both_names_the_files_and_the_manifest(
    preparada: Path, rodar: Callable[..., int],
) -> None:
    """RN-39 TXT, CSV, figura e manifesto com o nome wordtree_<consulta>_both."""
    # Act
    code = _rodar_arvore(rodar, preparada, "comida", "both", "--depth", "1")

    # Assert
    extras_dir = preparada / "extras"
    assert code == 0
    assert sorted(p.name for p in extras_dir.iterdir()) == [
        "manifesto_extras_wordtree_comida_both.json",
        "wordtree_comida_both.csv",
        "wordtree_comida_both.png",
        "wordtree_comida_both.txt",
    ]
    dados = json.loads((extras_dir / "manifesto_extras_wordtree_comida_both.json")
                       .read_text(encoding="utf-8"))
    parametros = dados["parametros"]
    assert parametros["what"] == "wordtree"
    assert parametros["direction"] == "both"
    assert parametros["depth"] == 1
    assert parametros["query"] == "comida"


def test_main_wordtree_both_with_the_query_in_nfd_names_everything_in_nfc(
    preparada: Path, rodar: Callable[..., int], monkeypatch: pytest.MonkeyPatch,
) -> None:
    """RN-39 Consulta em NFD: nomes, raiz e pai em NFC."""
    # Arrange
    _trocar_documentos(monkeypatch, ["muita alimentação boa"])
    consulta = unicodedata.normalize("NFD", "alimentação")
    nfc = unicodedata.normalize("NFC", "alimentação")

    # Act
    code = _rodar_arvore(rodar, preparada, consulta, "both")

    # Assert
    extras_dir = preparada / "extras"
    nomes = {unicodedata.normalize("NFC", p.name) for p in extras_dir.iterdir()}
    assert code == 0
    assert f"wordtree_{nfc}_both.txt" in nomes
    assert f"manifesto_extras_wordtree_{nfc}_both.json" in nomes
    txt = next(p for p in extras_dir.glob("wordtree_*_both.txt"))
    assert f"[{nfc}] (1)" in txt.read_text(encoding="utf-8").split("\n")
    csv_ = next(p for p in extras_dir.glob("wordtree_*_both.csv"))
    assert {linha["pai"] for linha in _ler_tabela(csv_)} == {nfc}


def test_main_wordtree_both_console_shows_counts_but_no_branch(
    preparada: Path, rodar: Callable[..., int], monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """RN-39 O console mostra a raiz, as contagens e o aviso, e nenhum ramo."""
    # Arrange: cada palavra de contexto é uma marca que não ocorre no console
    _trocar_documentos(monkeypatch, [
        "zqumesq zqdoisesq sonda zqumdir zqdoisdir",
        "zqtresesq sonda zqtresdir",
        "sonda zqquatrodir",
    ])

    # Act
    code = _rodar_arvore(rodar, preparada, "sonda", "both")

    # Assert
    saida = capsys.readouterr()
    console = saida.out + saida.err
    extras_dir = preparada / "extras"
    assert code == 0
    assert "zqumesq" in (extras_dir / "wordtree_sonda_both.txt").read_text(
        encoding="utf-8")
    assert "zqquatrodir" in (extras_dir / "wordtree_sonda_both.csv").read_text(
        encoding="utf-8")
    assert "zq" not in console
    assert "3 ocorrências" in console
    assert "esquerda: 3 ramos" in console
    assert "direita: 4 ramos" in console
    assert any(linha.startswith(">>> AVISO") and "trechos do corpus" in linha
               for linha in saida.out.splitlines())


def test_main_wordtree_both_repeats_the_same_bytes(
    preparada: Path, rodar: Callable[..., int],
) -> None:
    """RN-39 RNF-01 Duas rodadas gravam os mesmos bytes no TXT, no CSV e no PNG."""
    # Arrange
    _rodar_arvore(rodar, preparada, "comida", "both")
    extras_dir = preparada / "extras"
    primeira = {p.name: p.read_bytes() for p in extras_dir.glob("wordtree_*")}

    # Act
    _rodar_arvore(rodar, preparada, "comida", "both")

    # Assert
    segunda = {p.name: p.read_bytes() for p in extras_dir.glob("wordtree_*")}
    assert len(primeira) == 3
    assert segunda == primeira


@pytest.mark.parametrize(
    ("textos", "ocorrencias", "ramos", "avisos"),
    [
        (["muita comida boa"], 0, {"esquerda": 0, "direita": 0},
         ["não foi achada"]),
        (["sonda azul", "sonda verde"], 2, {"esquerda": 0, "direita": 2},
         ["à esquerda"]),
        (["azul sonda", "verde sonda"], 2, {"esquerda": 2, "direita": 0},
         ["à direita"]),
        (["sonda"], 1, {"esquerda": 0, "direita": 0},
         ["à esquerda", "à direita"]),
        (["sonda azul. verde", "sonda"], 2, {"esquerda": 0, "direita": 2},
         ["à esquerda"]),
    ],
    ids=["consulta-ausente", "sempre-no-inicio", "sempre-no-fim",
         "documento-de-uma-palavra", "inicio-em-todos-os-documentos"],
)
def test_main_wordtree_both_empty_side_writes_the_files_and_warns(
    preparada: Path, rodar: Callable[..., int], monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str], textos: list[str], ocorrencias: int,
    ramos: dict[str, int], avisos: list[str],
) -> None:
    """RN-39 Consulta ausente ou lado sem ramo gravam, com 0 ramos e aviso."""
    # Arrange
    _trocar_documentos(monkeypatch, textos)

    # Act
    code = _rodar_arvore(rodar, preparada, "sonda", "both")

    # Assert
    saida = capsys.readouterr()
    extras_dir = preparada / "extras"
    linhas = _ler_tabela(extras_dir / "wordtree_sonda_both.csv")
    txt = (extras_dir / "wordtree_sonda_both.txt").read_text(
        encoding="utf-8").split("\n")
    cabecalhos = run_extras.extras.WORD_TREE_BOTH_HEADERS
    assert code == 0
    assert saida.err == ""
    assert (extras_dir / "wordtree_sonda_both.csv").read_text(
        encoding="utf-8").startswith(";".join(COLUNAS_DA_ARVORE) + "\n")
    assert {lado: sum(linha["lado"] == lado for linha in linhas)
            for lado in ramos} == ramos
    assert txt.count(f"[sonda] ({ocorrencias})") == 2
    assert txt[0] == cabecalhos["esquerda"]
    assert cabecalhos["direita"] in txt
    assert f"{ocorrencias} ocorrências" in saida.out
    for lado, n in ramos.items():
        assert f"{lado}: {n} ramos" in saida.out
    linhas_de_aviso = [linha for linha in saida.out.splitlines()
                       if linha.startswith(">>> AVISO")]
    for trecho in avisos:
        assert any(trecho in linha for linha in linhas_de_aviso)
    assert not any("sonda" in linha for linha in linhas_de_aviso
                   if "trechos do corpus" not in linha)
    for palavra in ("azul", "verde", "boa", "comida"):
        assert palavra not in saida.out
    assert (extras_dir / "manifesto_extras_wordtree_sonda_both.json").exists()


def test_main_wordtree_both_with_branches_on_both_sides_has_no_empty_warning(
    preparada: Path, rodar: Callable[..., int], monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """RN-39 Com ramo dos dois lados, só o aviso dos trechos do corpus."""
    # Arrange
    _trocar_documentos(monkeypatch, ["azul sonda verde"] * 2)

    # Act
    _rodar_arvore(rodar, preparada, "sonda", "both")

    # Assert
    avisos = [linha for linha in capsys.readouterr().out.splitlines()
              if linha.startswith(">>> AVISO")]
    assert len(avisos) == 1
    assert "trechos do corpus" in avisos[0]


def test_main_wordtree_both_without_query_stops_before_reading_the_corpus(
    preparada: Path, rodar: Callable[..., int], monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """RN-39 RNF-08 Sem --query, o both para com ERRO antes de ler o corpus."""
    # Arrange
    def _nao_ler(prepared: Path):
        raise AssertionError("leu o corpus")

    monkeypatch.setattr(run_extras, "_load", _nao_ler)

    # Act
    code = rodar(run_extras, "--prepared", str(preparada), "--what", "wordtree",
                 "--direction", "both")

    # Assert
    assert code == 2
    assert capsys.readouterr().err.startswith("ERRO: ")
    assert not (preparada / "extras").exists()


@pytest.mark.parametrize("ocupado", ["extras", "txt", "csv", "png"])
def test_main_wordtree_both_with_an_output_path_taken_stops_without_writing(
    preparada: Path, rodar: Callable[..., int],
    capsys: pytest.CaptureFixture[str], ocupado: str,
) -> None:
    """RN-39 RNF-08 Pasta extras que é arquivo ou saída que é pasta: ERRO."""
    # Arrange
    extras_dir = preparada / "extras"
    if ocupado == "extras":
        extras_dir.write_text("", encoding="utf-8")
    else:
        (extras_dir / f"wordtree_comida_both.{ocupado}").mkdir(parents=True)

    # Act
    code = _rodar_arvore(rodar, preparada, "comida", "both")

    # Assert
    assert code == 2
    assert capsys.readouterr().err.startswith("ERRO: ")
    if ocupado != "extras":
        assert sorted(p.name for p in extras_dir.iterdir()) == [
            f"wordtree_comida_both.{ocupado}"]


def test_main_wordtree_rejects_an_unknown_direction_at_argparse(
    preparada: Path, rodar: Callable[..., int],
    capsys: pytest.CaptureFixture[str],
) -> None:
    """RN-39 Direção fora de right, left e both para no argparse."""
    # Act
    with pytest.raises(SystemExit) as stop:
        _rodar_arvore(rodar, preparada, "comida", "ambos")

    # Assert
    assert stop.value.code == 2
    assert "both" in capsys.readouterr().err


@pytest.mark.parametrize("direcao", ["left", "right"])
def test_main_wordtree_one_side_keeps_the_txt_and_the_console(
    preparada: Path, rodar: Callable[..., int], monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str], direcao: str,
) -> None:
    """RN-39 Um lado: o TXT, o console, o aviso do texto e a figura, sem CSV."""
    # Arrange
    _trocar_documentos(monkeypatch, ["azul sonda verde"] * 2)

    # Act
    code = _rodar_arvore(rodar, preparada, "sonda", direcao)

    # Assert
    extras_dir = preparada / "extras"
    caminho = extras_dir / f"wordtree_sonda_{direcao}.txt"
    vizinha = "azul" if direcao == "left" else "verde"
    assert code == 0
    assert caminho.read_text(encoding="utf-8") == f"[sonda] (2)\n  {vizinha} (2)"
    assert not list(extras_dir.glob("*.csv"))
    assert caminho.with_suffix(".png").is_file()
    console = capsys.readouterr().out
    assert (f"Árvore de palavras ('sonda', {direcao}) -> {caminho}\n\n"
            f"[sonda] (2)\n  {vizinha} (2)\n") in console
    avisos = [li for li in console.splitlines() if li.startswith(">>> AVISO")]
    assert len(avisos) == 1
    assert caminho.name in avisos[0]
    assert "trechos do corpus" in avisos[0]


@pytest.mark.parametrize("direcao", ["left", "right"])
def test_main_wordtree_one_side_without_occurrence_writes_the_root_with_zero(
    preparada: Path, rodar: Callable[..., int], monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str], direcao: str,
) -> None:
    """RN-39 Right e left sem ocorrência gravam a raiz com 0 e saem com 0."""
    # Arrange
    _trocar_documentos(monkeypatch, ["azul verde"])

    # Act
    code = _rodar_arvore(rodar, preparada, "sonda", direcao)

    # Assert
    caminho = preparada / "extras" / f"wordtree_sonda_{direcao}.txt"
    saida = capsys.readouterr()
    assert code == 0
    assert caminho.read_text(encoding="utf-8") == "[sonda] (0)"
    assert "ERRO" not in saida.err
    avisos = [li for li in saida.out.splitlines() if li.startswith(">>> AVISO")]
    assert len(avisos) == 1
    assert "não foi achada" in avisos[0]
    assert "sonda" not in avisos[0]
    assert (preparada / "extras"
            / f"manifesto_extras_wordtree_sonda_{direcao}.json").exists()


def test_main_wordtree_both_puts_the_search_form_of_the_query_in_the_parent(
    preparada: Path, rodar: Callable[..., int], monkeypatch: pytest.MonkeyPatch,
) -> None:
    """RN-39 O pai traz a consulta em minúsculas, e o TXT a consulta digitada."""
    # Arrange
    _trocar_documentos(monkeypatch, ["azul sonda verde"])

    # Act
    code = _rodar_arvore(rodar, preparada, "Sonda", "both")

    # Assert
    extras_dir = preparada / "extras"
    linhas = _ler_tabela(extras_dir / "wordtree_Sonda_both.csv")
    txt = (extras_dir / "wordtree_Sonda_both.txt").read_text(encoding="utf-8")
    assert code == 0
    assert {linha["pai"] for linha in linhas} == {"sonda"}
    assert txt.split("\n").count("[Sonda] (1)") == 2


# ----------------------------------------------- F4-09: pasta preparada errada


@pytest.mark.parametrize("argumentos", [
    ["wordcloud"], ["ngrams"], ["wordtree", "--query", "comida"], ["heatmap"],
    ["yake"], ["ngram_net"], ["corpus_colorido"],
    ["associacoes", "--query", "comida"], ["expressoes"], ["resumo"],
    ["keyness", "--classe", "1"], ["ppmi"], ["mapa_topicos"],
    ["mapa_tematico"], ["nuvem_classes"],
], ids=lambda a: a[0])
def test_main_with_missing_prepared_folder_returns_2_and_creates_nothing(
    tmp_path: Path, rodar: Callable[..., int],
    capsys: pytest.CaptureFixture[str], argumentos: list[str],
) -> None:
    """RNF-08 A pasta inexistente dá ERRO, sem traceback e sem criar pasta."""
    # Act
    code = rodar(run_extras, "--prepared", str(tmp_path / "nada"), "--what",
                 *argumentos)

    # Assert
    erro = capsys.readouterr().err
    assert code == 2
    assert erro.startswith("ERRO: ")
    assert "run_prepare.py" in erro
    assert not (tmp_path / "nada").exists()


def test_main_wordcloud_without_forms_csv_returns_2_and_creates_nothing(
    preparada: Path, rodar: Callable[..., int],
    capsys: pytest.CaptureFixture[str],
) -> None:
    # Arrange
    (preparada / "forms.csv").unlink()

    # Act
    code = rodar(run_extras, "--prepared", str(preparada), "--what", "wordcloud")

    # Assert
    assert code == 2
    assert "forms.csv" in capsys.readouterr().err
    assert not (preparada / "extras").exists()


# ------------------------------- F4-10: consulta da árvore vazia, longa, ausente


@pytest.mark.parametrize("direcao", ["left", "right", "both"])
def test_main_wordtree_with_blank_query_returns_2_and_writes_nothing(
    preparada: Path, rodar: Callable[..., int],
    capsys: pytest.CaptureFixture[str], direcao: str,
) -> None:
    """RNF-08 Consulta só de espaço é erro nas três direções."""
    # Act
    code = _rodar_arvore(rodar, preparada, "  ", direcao)

    # Assert
    assert code == 2
    assert capsys.readouterr().err.startswith("ERRO: ")
    assert not (preparada / "extras").exists()


@pytest.mark.parametrize("direcao", ["left", "right", "both"])
def test_main_wordtree_with_a_long_query_writes_the_tree(
    preparada: Path, rodar: Callable[..., int], direcao: str,
) -> None:
    # Act
    code = _rodar_arvore(rodar, preparada, "alimentação boa " * 20, direcao)

    # Assert
    assert code == 0
    assert len(list((preparada / "extras").glob(
        f"wordtree_*_{direcao}.txt"))) == 1


@pytest.mark.parametrize("direcao", ["right", "both"])
def test_main_wordtree_without_occurrence_suggests_the_accent(
    preparada: Path, rodar: Callable[..., int], monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str], direcao: str,
) -> None:
    # Arrange
    _trocar_documentos(monkeypatch, ["a mãe chegou"])

    # Act
    code = _rodar_arvore(rodar, preparada, "mae", direcao)

    # Assert
    avisos = [li for li in capsys.readouterr().out.splitlines()
              if li.startswith(">>> AVISO")]
    assert code == 0
    assert sum("só difere no acento" in aviso for aviso in avisos) == 1
    assert not any("mãe" in aviso for aviso in avisos)


# ------------------------------- F4-06, F4-07, F4-08, F4-11 e F3-01 (B8-1d)


def _avisos_do_console(capsys: pytest.CaptureFixture[str]) -> list[str]:
    """Avisos do console desde a última leitura, sem o marcador."""
    return [linha.removeprefix(">>> AVISO: ")
            for linha in capsys.readouterr().out.splitlines()
            if linha.startswith(">>> AVISO: ")]


def _avisos_do_manifesto(preparada: Path, variante: str) -> list[str]:
    """Campo ``avisos`` do manifesto de uma chamada do extras."""
    caminho = preparada / "extras" / f"manifesto_extras_{variante}.json"
    return json.loads(caminho.read_text(encoding="utf-8"))["avisos"]


def test_main_yake_with_another_n_warns_and_removes_the_orphan_manifest(
    preparada: Path, rodar: Callable[..., int],
    capsys: pytest.CaptureFixture[str],
) -> None:
    """RNF-06 Só fica o manifesto da configuração que está no CSV."""
    # Arrange
    base = ("--prepared", str(preparada), "--what", "yake", "--n")
    rodar(run_extras, *base, "3")
    vizinho = preparada / "extras" / "manifesto_extras_yake_n3_copia.json"
    vizinho.write_text("{}", encoding="utf-8")
    capsys.readouterr()

    # Act
    code = rodar(run_extras, *base, "1")

    # Assert
    avisos = _avisos_do_console(capsys)
    assert code == 0
    assert len(avisos) == 1
    assert "--n 3" in avisos[0]
    assert "manifesto_extras_yake_n3.json" in avisos[0]
    assert sorted(p.name for p in (preparada / "extras").iterdir()) == [
        "manifesto_extras_yake_n1.json", vizinho.name, "yake_keyphrases.csv",
        "yake_keyphrases.png"]
    assert _avisos_do_manifesto(preparada, "yake_n1") == avisos


def test_main_yake_interrupted_does_not_leave_the_csv_with_the_other_manifest(
    preparada: Path, rodar: Callable[..., int], monkeypatch: pytest.MonkeyPatch,
) -> None:
    """RNF-06 O manifesto do outro --n sai antes de o CSV dele ser trocado."""
    # Arrange
    base = ("--prepared", str(preparada), "--what", "yake", "--n")
    assert rodar(run_extras, *base, "3") == 0
    outro = preparada / "extras" / "manifesto_extras_yake_n3.json"
    na_gravacao: list[bool] = []

    def parar(self: object, *args: object, **kwargs: object) -> None:
        na_gravacao.append(outro.exists())
        raise KeyboardInterrupt

    # Act
    with monkeypatch.context() as contexto, pytest.raises(KeyboardInterrupt):
        contexto.setattr(run_extras.pd.DataFrame, "to_csv", parar)
        rodar(run_extras, *base, "1")

    # Assert
    assert na_gravacao == [False]


def test_main_yake_with_the_same_n_does_not_warn(
    preparada: Path, rodar: Callable[..., int],
    capsys: pytest.CaptureFixture[str],
) -> None:
    # Arrange
    argumentos = ("--prepared", str(preparada), "--what", "yake", "--n", "3")
    rodar(run_extras, *argumentos)
    capsys.readouterr()

    # Act
    code = rodar(run_extras, *argumentos)

    # Assert
    assert code == 0
    assert _avisos_do_console(capsys) == []


def test_main_yake_with_top_warns_that_it_has_no_effect(
    preparada: Path, rodar: Callable[..., int],
    capsys: pytest.CaptureFixture[str],
) -> None:
    # Act
    code = rodar(run_extras, "--prepared", str(preparada), "--what", "yake",
                 "--top", "5")

    # Assert
    avisos = _avisos_do_console(capsys)
    assert code == 0
    assert len(avisos) == 1
    assert "--top não tem efeito" in avisos[0]
    assert _avisos_do_manifesto(preparada, "yake_n2") == avisos


def test_main_heatmap_without_the_chd_returns_2_and_writes_nothing(
    preparada: Path, rodar: Callable[..., int],
    capsys: pytest.CaptureFixture[str],
) -> None:
    """RNF-08 Sem a CHD, ERRO e código 2, sem pasta e sem manifesto."""
    # Arrange
    (preparada / "chd" / "chd_classes.csv").unlink()

    # Act
    code = rodar(run_extras, "--prepared", str(preparada), "--what", "heatmap")

    # Assert
    erro = capsys.readouterr().err
    assert code == 2
    assert erro.startswith("ERRO: ")
    assert "run_chd.py" in erro
    assert not (preparada / "extras").exists()


def test_main_associacoes_warns_when_it_replaces_the_csv_of_another_focus(
    preparada: Path, rodar: Callable[..., int],
    capsys: pytest.CaptureFixture[str],
) -> None:
    """RN-28 A troca do CSV de outro foco sai no console e no manifesto."""
    # Arrange
    argumentos = ("--prepared", str(preparada), "--what", "associacoes",
                  "--query", "comida")
    rodar(run_extras, *argumentos)
    capsys.readouterr()
    rodar(run_extras, *argumentos)
    sem_troca = _avisos_do_console(capsys)
    caminho = preparada / "extras" / "associacoes_comida.csv"
    texto = caminho.read_text(encoding="utf-8")
    caminho.write_text(texto.replace("\ncomida;", "\ncomidá;"), encoding="utf-8")

    # Act
    code = rodar(run_extras, *argumentos)

    # Assert
    avisos = _avisos_do_console(capsys)
    assert code == 0
    assert sem_troca == []
    assert len(avisos) == 1
    assert "associacoes_comida.csv" in avisos[0]
    assert "outro foco" in avisos[0]
    assert "comidá" not in avisos[0]
    assert _avisos_do_manifesto(preparada, "associacoes_comida") == avisos
    assert caminho.read_text(encoding="utf-8") == texto


@pytest.mark.parametrize(("palavras", "corta"), [(201, False), (202, True)])
def test_main_ngrams_warns_when_the_csv_is_cut(
    preparada: Path, rodar: Callable[..., int], monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str], palavras: int, corta: bool,
) -> None:
    # Arrange: k palavras distintas em sequência dão k - 1 bigramas
    uce = Uce(uci_id="ALI01", index=0, text="",
              active_lemmas=[f"zz{i:03d}" for i in range(palavras)])
    monkeypatch.setattr(run_extras, "_segment", lambda *_args: [uce])

    # Act
    code = rodar(run_extras, "--prepared", str(preparada), "--what", "ngrams")

    # Assert
    *avisos, da_figura = _avisos_do_console(capsys)
    linhas = _ler_tabela(preparada / "extras" / "bigramas.csv")
    assert code == 0
    assert len(linhas) == 200
    assert bool(avisos) is corta
    assert "figura" in da_figura and "zz" not in da_figura
    if corta:
        assert "200 de 201 bigramas" in avisos[0]
        assert "zz" not in avisos[0]
        assert _avisos_do_manifesto(preparada, "ngrams_n2") == [
            *avisos, da_figura]


@pytest.mark.parametrize(("total", "esperado"), [
    (3, r"\(3 formas\)"), (201, r"\(1\d\d de 201 formas\)")])
def test_main_wordcloud_says_how_many_forms_were_drawn(
    preparada: Path, rodar: Callable[..., int],
    capsys: pytest.CaptureFixture[str], total: int, esperado: str,
) -> None:
    # Arrange
    linhas = [f"z{i:03d};{total - i}" for i in range(total)]
    (preparada / "forms.csv").write_text(
        "forme;frequencia\n" + "\n".join(linhas) + "\n", encoding="utf-8")

    # Act
    code = rodar(run_extras, "--prepared", str(preparada), "--what", "wordcloud")

    # Assert: com a menor letra em 6 pontos, nem as 200 do wordcloud cabem
    assert code == 0
    assert re.search(esperado, capsys.readouterr().out)


def test_do_wordcloud_reads_nan_and_null_as_forms(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    """As formas "nan" e "null" do corpus não viram valor ausente."""
    # Arrange
    _install_fake_wordcloud(monkeypatch)
    recebidas: list[dict[str, int]] = []
    falso = sys.modules["wordcloud"].WordCloud
    original = falso.generate_from_frequencies
    monkeypatch.setattr(
        falso, "generate_from_frequencies",
        lambda self, freq: recebidas.append(freq) or original(self, freq))
    (tmp_path / "forms.csv").write_text(
        "forme;frequencia\nnan;9\nnull;7\nNA;5\n", encoding="utf-8")

    # Act
    run_extras.do_wordcloud(tmp_path, tmp_path)

    # Assert
    assert recebidas == [{"nan": 9, "null": 7, "NA": 5}]


# ----------------------- F4-02: CHD ou LDA de outra preparação para a etapa


def _refazer_preparacao(preparada: Path, tamanho: str) -> None:
    """Refaz a preparação na mesma pasta, com outro tamanho de UCE.

    A CHD e a LDA que já estão nela ficam como estavam.
    """
    import run_prepare

    info = json.loads((preparada / "prepared.json").read_text(encoding="utf-8"))
    antes = sys.argv
    corpus = Path(run_extras.__file__).parent / "corpus_synth"
    sys.argv = ["run_prepare.py", "--corpus", str(corpus), "--out",
                str(preparada), "--dictionaries", info["dictionaries"],
                "--uce-size", tamanho]
    try:
        assert run_prepare.main() == 0
    finally:
        sys.argv = antes


@pytest.mark.parametrize("tamanho", ["30", "60"])
@pytest.mark.parametrize("argumentos", [
    ["heatmap"], ["keyness", "--classe", "1"], ["resumo"], ["nuvem_classes"],
    ["corpus_colorido"],
], ids=lambda a: a[0])
def test_main_with_the_chd_of_another_preparation_returns_2_before_writing(
    preparada: Path, rodar: Callable[..., int],
    capsys: pytest.CaptureFixture[str], argumentos: list[str], tamanho: str,
) -> None:
    """RNF-08 A CHD de outra preparação para a etapa, sem gravar nada."""
    # Arrange
    _refazer_preparacao(preparada, tamanho)
    capsys.readouterr()

    # Act
    code = rodar(run_extras, "--prepared", str(preparada), "--what", *argumentos)

    # Assert
    erro = capsys.readouterr().err
    assert code == 2
    assert erro.startswith("ERRO: ")
    assert "run_chd.py" in erro
    assert not (preparada / "extras").exists()


def test_main_keyness_by_variable_still_runs_with_an_old_chd(
    preparada: Path, rodar: Callable[..., int],
) -> None:
    """RN-33 O keyness por variável não lê a CHD."""
    # Arrange
    _refazer_preparacao(preparada, "60")

    # Act
    code = rodar(run_extras, "--prepared", str(preparada), "--what", "keyness",
                 "--variavel", "tema", "--valor", "alimentacao")

    # Assert
    assert code == 0


@pytest.mark.parametrize("tamanho", ["30", "60"])
def test_main_mapa_topicos_with_the_lda_of_another_preparation_returns_2(
    com_lda: Path, rodar: Callable[..., int],
    capsys: pytest.CaptureFixture[str], tamanho: str,
) -> None:
    """RNF-08 A LDA de outra preparação para o mapa, sem gravar nada."""
    # Arrange
    _refazer_preparacao(com_lda, tamanho)
    capsys.readouterr()

    # Act
    code = rodar(run_extras, "--prepared", str(com_lda), "--what", "mapa_topicos")

    # Assert
    erro = capsys.readouterr().err
    assert code == 2
    assert erro.startswith("ERRO: ")
    assert "run_lda.py" in erro
    assert not (com_lda / "extras").exists()


@pytest.mark.parametrize("nivel", ["uce", "uci"])
def test_main_mapa_topicos_with_another_vocabulary_returns_2(
    com_lda: Path, rodar: Callable[..., int],
    capsys: pytest.CaptureFixture[str], nivel: str,
) -> None:
    """A troca do vocabulário aparece nos dois níveis, sem citar a forma."""
    # Arrange
    _rodar_lda(com_lda, nivel=nivel)
    dtm = com_lda / "dtm.csv"
    texto = dtm.read_text(encoding="utf-8")
    dtm.write_text(texto.replace(";comida;", ";zzoutra;", 1), encoding="utf-8")
    capsys.readouterr()

    # Act
    code = rodar(run_extras, "--prepared", str(com_lda), "--what", "mapa_topicos")

    # Assert
    erro = capsys.readouterr().err
    assert code == 2
    assert "outra preparação" in erro
    assert "zzoutra" not in erro


@pytest.mark.parametrize("direcao", ["right", "both"])
def test_main_wordtree_with_a_phrase_says_that_it_needs_the_expression(
    preparada: Path, rodar: Callable[..., int], monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str], direcao: str,
) -> None:
    """RN-15 A frase está no corpus, e o aviso não diz que ela não ocorre."""
    # Arrange
    _trocar_documentos(monkeypatch, ["a mãe chegou cedo"])

    # Act
    code = _rodar_arvore(rodar, preparada, "mãe chegou", direcao)

    # Assert
    avisos = [li for li in capsys.readouterr().out.splitlines()
              if li.startswith(">>> AVISO")]
    assert code == 0
    assert sum("--expressions" in aviso for aviso in avisos) == 1
    assert not any("não ocorre" in aviso for aviso in avisos)


# ------------------------------------------- RF-06: figuras das análises de palavras


def _dicionario_de_conceitos(pasta: Path) -> str:
    """Dicionário de conceitos com formas do corpus sintético."""
    caminho = pasta / "conceitos_do_teste.csv"
    caminho.write_text("conceito;termo\nalimento;comida\nserviço;prato\n",
                       encoding="utf-8")
    return str(caminho)


#: Opções de cada subcomando e as figuras que ele grava.
FIGURAS_DE_PALAVRAS: dict[str, tuple[list[str], list[str]]] = {
    "wordtree": (["--query", "comida"], ["wordtree_comida_both.png"]),
    "wordtree_um_lado": (["--query", "comida", "--direction", "right"],
                         ["wordtree_comida_right.png"]),
    "keyness": (["--variavel", "tema", "--valor", "alimentacao"],
                ["keyness_tema_alimentacao.png"]),
    "associacoes": (["--query", "comida,dor"],
                    ["associacoes_comida.png", "associacoes_dor.png"]),
    "conceitos": ([], ["conceitos_frequencia.png", "conceitos_rede.png"]),
    "ngrams": (["--n", "2"], ["bigramas.png"]),
    "ngrams_n3": (["--n", "3"], ["trigramas.png"]),
    "ppmi": ([], ["ppmi_pares.png"]),
    "yake": (["--n", "3"], ["yake_keyphrases.png"]),
}


def _rodar_figura(
    rodar: Callable[..., int], preparada: Path, tmp_path: Path, caso: str,
) -> int:
    """Roda o subcomando do caso com as opções da tabela."""
    what = "wordtree" if caso.startswith("wordtree") else caso.split("_n")[0]
    opcoes = FIGURAS_DE_PALAVRAS[caso][0]
    if caso == "conceitos":
        opcoes = ["--conceitos", _dicionario_de_conceitos(tmp_path), "--janela", "30"]
    return rodar(run_extras, "--prepared", str(preparada), "--what", what, *opcoes)


@pytest.mark.parametrize("caso", FIGURAS_DE_PALAVRAS)
def test_main_word_analyses_write_their_figures(
    preparada: Path, rodar: Callable[..., int], tmp_path: Path, caso: str,
) -> None:
    """RF-06 Cada análise de palavras grava a figura ao lado da tabela."""
    assert _rodar_figura(rodar, preparada, tmp_path, caso) == 0
    pngs = sorted(p.name for p in (preparada / "extras").glob("*.png"))
    assert pngs == FIGURAS_DE_PALAVRAS[caso][1]


@pytest.mark.parametrize("caso", FIGURAS_DE_PALAVRAS)
def test_main_word_analyses_drop_the_old_figure_and_warn(
    preparada: Path, rodar: Callable[..., int], tmp_path: Path, caso: str,
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    """RF-06 Sem o que desenhar, a figura antiga sai e o aviso vai ao manifesto."""
    # Arrange: cada figura devolve o motivo, e a de antes ainda está na pasta
    extras_dir = preparada / "extras"
    extras_dir.mkdir()
    nomes = FIGURAS_DE_PALAVRAS[caso][1]
    for nome in nomes:
        (extras_dir / nome).write_bytes(b"\x89PNG")

    def nada(caminho: Path, *_args: object) -> str:
        caminho.unlink(missing_ok=True)
        return "sem figura nesta rodada."

    for nome in dir(run_extras.figuras_palavras):
        if nome.startswith("figura_d"):
            monkeypatch.setattr(run_extras.figuras_palavras, nome, nada)

    # Act
    assert _rodar_figura(rodar, preparada, tmp_path, caso) == 0

    # Assert
    assert not list(extras_dir.glob("*.png"))
    avisos = _avisos_do_console(capsys)
    assert avisos.count("sem figura nesta rodada.") == len(nomes)
    for manifesto in extras_dir.glob("manifesto_*.json"):
        assert "sem figura nesta rodada." in json.loads(
            manifesto.read_text(encoding="utf-8"))["avisos"]


def test_main_wordtree_min_ramo_changes_the_figure_and_not_the_tables(
    preparada: Path, rodar: Callable[..., int], monkeypatch: pytest.MonkeyPatch,
) -> None:
    """RN-39 O --min-ramo corta só a figura, e o TXT e o CSV seguem completos."""
    # Arrange
    _trocar_documentos(monkeypatch, ["azul sonda verde", "azul sonda roxa",
                                     "cinza sonda verde"])
    extras_dir = preparada / "extras"
    saidas = []

    # Act
    for corte in ("1", "2", "3"):
        rodar(run_extras, "--prepared", str(preparada), "--what", "wordtree",
              "--query", "sonda", "--min-ramo", corte)
        saidas.append({p.suffix: p.read_bytes()
                       for p in extras_dir.glob("wordtree_*")})

    # Assert
    um, dois, tres = saidas
    assert um[".txt"] == dois[".txt"] == tres[".txt"]
    assert um[".csv"] == dois[".csv"] == tres[".csv"]
    assert um[".png"] != dois[".png"]
    assert ".png" not in tres
    assert any("3 ocorrências ou mais" in aviso
               for aviso in _avisos_do_manifesto(preparada, "wordtree_sonda_both"))


def test_min_ramo_stays_out_of_the_other_manifests(
    preparada: Path, rodar: Callable[..., int],
) -> None:
    """RNF-06 O --min-ramo só entra no manifesto da árvore."""
    for what, opcoes, variante in (("ngrams", [], "ngrams_n2"),
                                   ("wordtree", ["--query", "comida"],
                                    "wordtree_comida_both")):
        rodar(run_extras, "--prepared", str(preparada), "--what", what, *opcoes)
        parametros = json.loads(
            (preparada / "extras" / f"manifesto_extras_{variante}.json").read_text(
                encoding="utf-8"))["parametros"]
        assert parametros.get("min_ramo") == (2 if what == "wordtree" else None)


def test_main_wordtree_figure_has_the_warning_of_the_corpus_text(
    preparada: Path, rodar: Callable[..., int], monkeypatch: pytest.MonkeyPatch,
) -> None:
    """RN-39 A figura entra no aviso de não compartilhar, dos dois jeitos."""
    _trocar_documentos(monkeypatch, ["azul sonda verde", "azul sonda verde"])
    for direcao in ("both", "left"):
        _rodar_arvore(rodar, preparada, "sonda", direcao)
        avisos = _avisos_do_manifesto(preparada, f"wordtree_sonda_{direcao}")
        assert len([a for a in avisos if "trechos do corpus" in a]) == 1
        assert f"wordtree_sonda_{direcao}.png" in " ".join(avisos)


# --------------------------------------------- cores da nuvem do corpus (RN-53)


def _cores_da_nuvem(
    preparada: Path, rodar: Callable[..., int], monkeypatch: pytest.MonkeyPatch,
    *opcoes: str,
) -> tuple[dict[str, str], str, list[tuple[str, str]]]:
    """Cor de cada palavra desenhada, nota e legenda da figura."""
    guardadas: list[tuple[Any, str, list[tuple[str, str]]]] = []
    monkeypatch.setattr(run_extras, "_gravar_nuvem",
                        lambda nuvem, caminho, nota, legenda: (
                            guardadas.append((nuvem, nota, legenda)),
                            caminho.touch()))
    assert rodar(run_extras, "--prepared", str(preparada), "--what", "wordcloud",
                 *opcoes) == 0
    nuvem, nota, legenda = guardadas[0]
    return ({palavra: cor for (palavra, _), _, _, _, cor in nuvem.layout_}, nota,
            legenda)


def test_wordcloud_has_one_flat_color(
    preparada: Path, rodar: Callable[..., int], monkeypatch: pytest.MonkeyPatch,
) -> None:
    """RN-53 A nuvem do corpus sai numa cor só, sem tom por tamanho."""
    cores, nota, legenda = _cores_da_nuvem(preparada, rodar, monkeypatch)
    assert not legenda
    assert set(cores.values()) == {figuras.COR_PRINCIPAL}
    assert nota.startswith("Tamanho: frequência da palavra.")


def test_wordcloud_paints_each_word_with_its_class(
    preparada: Path, rodar: Callable[..., int], monkeypatch: pytest.MonkeyPatch,
) -> None:
    """RN-53 Vale a classe de maior qui-quadrado com sinal +, e sem ela, cinza."""
    formas = pd.read_csv(preparada / "forms.csv", sep=";")["forme"].tolist()[:4]
    _regravar_perfil(preparada, [
        ["classe", "forma", "qui2", "sinal", "n_classe", "n_total"],
        ["1", formas[0], "5.0", "+", "3", "4"], ["2", formas[0], "9.0", "+", "3", "4"],
        ["3", formas[0], "30.0", "-", "0", "4"], ["1", formas[1], "7.0", "+", "3", "4"],
        ["2", formas[1], "7.0", "+", "3", "4"], ["2", formas[2], "8.0", "-", "0", "4"]])

    cores, nota, legenda = _cores_da_nuvem(
        preparada, rodar, monkeypatch, "--cores", "classes")

    esperadas = dict(zip(formas, [figuras.CORES[1], figuras.CORES[0],
                                  run_extras.COR_SEM_CLASSE,
                                  run_extras.COR_SEM_CLASSE]))
    assert {f: cores[f] for f in formas if f in cores} == {
        f: c for f, c in esperadas.items() if f in cores}
    assert len(set(cores.values())) == 3
    assert "Cor: classe de maior qui-quadrado." in nota
    assert legenda == [("Classe 1", figuras.CORES[0]), ("Classe 2", figuras.CORES[1]),
                       ("sem classe típica", run_extras.COR_SEM_CLASSE)]


def test_wordcloud_by_class_keeps_the_one_color_file(
    preparada: Path, rodar: Callable[..., int],
) -> None:
    """RN-53 As duas nuvens ficam na pasta, cada uma com o seu manifesto."""
    base = ("--prepared", str(preparada), "--what", "wordcloud")
    assert rodar(run_extras, *base) == 0
    assert rodar(run_extras, *base, "--cores", "classes") == 0
    nomes = {p.name for p in (preparada / "extras").iterdir()}
    assert {"wordcloud.png", "wordcloud_classes.png",
            "manifesto_extras_wordcloud.json",
            "manifesto_extras_wordcloud_classes.json"} <= nomes


def test_wordcloud_by_class_without_the_chd_returns_2(
    preparada: Path, rodar: Callable[..., int], capsys: pytest.CaptureFixture[str],
) -> None:
    """RN-53 Sem as classes, a mensagem diz o que rodar, e nada é gravado."""
    _caminho_do_perfil(preparada).unlink()
    assert rodar(run_extras, "--prepared", str(preparada), "--what", "wordcloud",
                 "--cores", "classes") == 2
    assert "run_chd.py" in capsys.readouterr().err
    assert not (preparada / "extras").exists()
