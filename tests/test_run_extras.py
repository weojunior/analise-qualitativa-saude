# Requisitos: RNF-01, RNF-08, RN-17, RN-25, RN-27
"""Testes do run_extras.py: n-gramas, YAKE, heatmap e nuvem de palavras."""

from __future__ import annotations

import csv
import inspect
import sys
import types
import unicodedata
from collections.abc import Callable, Iterator
from html.parser import HTMLParser
from pathlib import Path
from random import Random

import matplotlib.pyplot as plt
import numpy as np
import pytest
from matplotlib.figure import Figure

import run_extras
from labiialex_pipeline.corpus import Uce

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


# ------------------------------------------------- heatmap com duas classes


@pytest.fixture
def figures(monkeypatch: pytest.MonkeyPatch) -> Iterator[list[Figure]]:
    """Guarda as figuras que o ``do_heatmap`` fecharia no fim."""
    caught: list[Figure] = []
    monkeypatch.setattr(run_extras.plt, "close", caught.append)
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
    assert [t.get_text() for t in ax.get_xticklabels()] == ["classe1", "classe2"]
    assert [t.get_text() for t in ax.get_yticklabels()] == ["comida", "sonda"]
    assert np.asarray(ax.images[0].get_array()) == pytest.approx(
        np.array([[1.0, 1.0], [0.0, 2 / 3]]))
    assert (tmp_path / "heatmap_forms_classes.png").is_file()


def test_do_heatmap_without_the_chd_prints_a_notice_and_writes_nothing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str],
) -> None:
    # Act
    run_extras.do_heatmap(tmp_path, tmp_path, 30)

    # Assert
    assert "Heatmap requer a Parte 2" in capsys.readouterr().out
    assert not (tmp_path / "heatmap_forms_classes.png").exists()


# ------------------------------------------------------- main() do wordtree


def test_main_wordtree_without_query_returns_2(
    preparada: Path, rodar: Callable[..., int],
    capsys: pytest.CaptureFixture[str],
) -> None:
    # Act
    code = rodar(run_extras, "--prepared", str(preparada), "--what", "wordtree")

    # Assert
    assert code == 2
    assert "Informe --query" in capsys.readouterr().out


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
        "wordtree_alimentação_right.txt",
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
    run_extras.do_ngrams(tmp_path, tmp_path, None, [], {}, n)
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
    """Apaga a última UCE do chd_classes.csv e devolve o id dela."""
    caminho = preparada / "chd" / "chd_classes.csv"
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


def test_main_corpus_colorido_warns_count_of_chd_uces_missing_from_meta(
    preparada: Path, rodar: Callable[..., int],
    capsys: pytest.CaptureFixture[str],
) -> None:
    """RN-27 UCE do chd_classes ausente do uce_meta dá aviso só com o número."""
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
    saida = capsys.readouterr().out
    assert code == 0
    assert any("fora do uce_meta.csv: 2." in a for a in _avisos(saida))
    assert "ZZZ0" not in saida
    assert (preparada / "extras" / "corpus_colorido.html").is_file()


def test_main_corpus_colorido_warns_count_of_uces_with_other_n_tokens(
    preparada: Path, rodar: Callable[..., int],
    capsys: pytest.CaptureFixture[str],
) -> None:
    """RN-27 n_tokens diferente entre chd_classes e uce_meta dá aviso e segue."""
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
    saida = capsys.readouterr().out
    assert code == 0
    assert any("n_tokens diferente" in a and ": 3." in a for a in _avisos(saida))
    assert (preparada / "extras" / "corpus_colorido.html").is_file()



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
