# Requisitos: RNF-01, RNF-06, RN-11, RNF-08, RN-16, RN-35
"""Testes do run_lda.py: LDA do sklearn, cruzamento com o R e estabilidade.

O R é trocado por uma função que grava os tópicos esperados, e o sklearn roda
de verdade sobre o ``corpus_synth`` preparado (fixture ``preparada``), exceto
no teste da estabilidade, que troca a LDA por uma com componentes fixos.
"""

from __future__ import annotations

import argparse
import csv
import json
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

pytest.importorskip("sklearn")
from scipy.optimize import linear_sum_assignment  # noqa: E402

import run_lda  # noqa: E402
from labiialex_pipeline import figuras  # noqa: E402

#: Processo do R que falhou: código 127 do shell e nenhuma saída gravada.
R_AUSENTE = subprocess.CompletedProcess(
    ["Rscript"], 127, "", "Rscript não encontrado no PATH.")
#: Argumentos da LDA nos testes: poucos tópicos, no nível da UCE.
BASE_ARGS = ("--level", "uce", "--n-terms", "10")


def _topics(path: Path, name: str) -> dict[int, list[str]]:
    """Formas de cada tópico de um CSV de tópicos (``topico``, ``forma``)."""
    frame = pd.read_csv(path / name, sep=";")
    return {int(t): g["forma"].astype(str).tolist()
            for t, g in frame.groupby("topico")}


def _write_r_topics(out: Path, topics: dict[int, list[str]]) -> None:
    rows = [{"topico": t, "rank": i + 1, "forma": w}
            for t, words in topics.items() for i, w in enumerate(words)]
    pd.DataFrame(rows).to_csv(out, sep=";", index=False, encoding="utf-8")


def _r_igual_ao_python(monkeypatch: pytest.MonkeyPatch) -> None:
    """R falso que devolve os mesmos tópicos que o sklearn gravou."""

    def falso(
        _script: Path, _counts: Path, _k: str, out: Path, *_rest: str,
    ) -> object:
        _write_r_topics(Path(out), _topics(Path(out).parent, "lda_topics_py.csv"))
        return subprocess.CompletedProcess(["Rscript"], 0, "ok", "")

    monkeypatch.setattr(run_lda, "run_rscript", falso)


def _comparison(prepared: Path) -> dict:
    return json.loads(
        (prepared / "lda" / "lda_comparison.json").read_text(encoding="utf-8"))


# ------------------------------------------------------ caracterização


def test_main_writes_the_topics_of_sklearn_with_rank_and_weight(
    preparada: Path, rodar: Callable[..., int],
) -> None:
    # Act
    code = rodar(run_lda, "--prepared", str(preparada), "--k", "3", *BASE_ARGS)

    # Assert
    frame = pd.read_csv(preparada / "lda" / "lda_topics_py.csv", sep=";")
    assert code == 0
    assert list(frame.columns) == ["topico", "rank", "forma", "peso"]
    assert sorted(frame["topico"].unique()) == [1, 2, 3]
    assert len(frame) == 3 * 10
    assert frame.groupby("topico")["rank"].apply(list).tolist() == [
        list(range(1, 11))] * 3


def test_main_n_terms_sets_the_number_of_forms_per_topic(
    preparada: Path, rodar: Callable[..., int],
) -> None:
    # Act
    rodar(run_lda, "--prepared", str(preparada), "--k", "2", "--level", "uce",
          "--n-terms", "4")

    # Assert
    topics = _topics(preparada / "lda", "lda_topics_py.csv")
    assert {t: len(words) for t, words in topics.items()} == {1: 4, 2: 4}


def test_main_writes_the_dominant_topic_of_each_document(
    preparada: Path, rodar: Callable[..., int],
) -> None:
    # Act
    rodar(run_lda, "--prepared", str(preparada), "--k", "3", *BASE_ARGS)

    # Assert
    frame = pd.read_csv(preparada / "lda" / "lda_doc_topics.csv", sep=";")
    assert list(frame.columns) == ["doc_id", "topico_dominante"]
    assert set(frame["topico_dominante"]) <= {1, 2, 3}
    assert frame["doc_id"].is_unique


def test_main_without_r_writes_the_comparison_without_the_jaccard(
    preparada: Path, rodar: Callable[..., int],
    capsys: pytest.CaptureFixture[str],
) -> None:
    # Act
    code = rodar(run_lda, "--prepared", str(preparada), "--k", "3", *BASE_ARGS)

    # Assert
    comparison = _comparison(preparada)
    assert code == 0
    assert comparison["k"] == 3
    assert comparison["level"] == "uce"
    assert comparison["n_docs"] > 0
    assert "mean_topic_top_terms_jaccard" not in comparison
    assert "Rscript não encontrado" in capsys.readouterr().out


def test_main_with_the_same_topics_in_r_gives_jaccard_one(
    preparada: Path, rodar: Callable[..., int], monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Arrange
    _r_igual_ao_python(monkeypatch)

    # Act
    rodar(run_lda, "--prepared", str(preparada), "--k", "3", *BASE_ARGS)

    # Assert
    assert _comparison(preparada)["mean_topic_top_terms_jaccard"] == 1.0


def test_main_stability_option_adds_the_stability_between_seeds(
    preparada: Path, rodar: Callable[..., int],
) -> None:
    # Act
    rodar(run_lda, "--prepared", str(preparada), "--k", "3", "--stability",
          *BASE_ARGS)

    # Assert
    stability = _comparison(preparada)["topic_stability_jaccard"]
    assert 0.0 <= stability <= 1.0


def test_main_repeats_the_topics_with_the_same_seed(
    preparada: Path, rodar: Callable[..., int],
) -> None:
    """RNF-01 Duas rodadas com a mesma semente gravam os mesmos tópicos."""
    # Arrange
    args = ("--prepared", str(preparada), "--k", "3", "--seed", "7", *BASE_ARGS)
    rodar(run_lda, *args)
    first = (preparada / "lda" / "lda_topics_py.csv").read_bytes()

    # Act
    rodar(run_lda, *args)

    # Assert
    assert (preparada / "lda" / "lda_topics_py.csv").read_bytes() == first


# ---------------------------------------- D3: saída do R de uma rodada anterior


def test_main_second_run_without_r_does_not_reuse_the_old_r_topics(
    preparada: Path, rodar: Callable[..., int], monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    # Arrange: a 1ª rodada (k=3) tem o R, e na 2ª (k=4) o R falha sem gravar
    _r_igual_ao_python(monkeypatch)
    rodar(run_lda, "--prepared", str(preparada), "--k", "3", *BASE_ARGS)
    capsys.readouterr()
    monkeypatch.setattr(run_lda, "run_rscript", lambda *args: R_AUSENTE)

    # Act
    rodar(run_lda, "--prepared", str(preparada), "--k", "4", *BASE_ARGS)

    # Assert
    assert _comparison(preparada)["k"] == 4
    assert "mean_topic_top_terms_jaccard" not in _comparison(preparada)
    assert "Tópicos (R / topicmodels)" not in capsys.readouterr().out


# ------------------------------------------- D4: pareamento um a um dos tópicos


def _jaccard_matrix(
    left: dict[int, list[str]], right: dict[int, list[str]],
) -> np.ndarray:
    return np.array([[len(set(a) & set(b)) / len(set(a) | set(b))
                      for b in right.values()] for a in left.values()])


def test_main_jaccard_python_x_r_pairs_the_topics_one_to_one(
    preparada: Path, rodar: Callable[..., int], monkeypatch: pytest.MonkeyPatch,
) -> None:
    """RN-16 O Jaccard Python x R pareia os tópicos um a um."""
    # Arrange: R1 = P1, R2 = metade de P2 e metade de P3, R3 sem sobreposição
    def falso(
        _script: Path, _counts: Path, _k: str, out: Path, *_rest: str,
    ) -> object:
        py = _topics(Path(out).parent, "lda_topics_py.csv")
        _write_r_topics(Path(out), {
            1: py[1], 2: py[2][:5] + py[3][:5],
            3: [f"zzz{i}" for i in range(10)],
        })
        return subprocess.CompletedProcess(["Rscript"], 0, "ok", "")

    monkeypatch.setattr(run_lda, "run_rscript", falso)

    # Act
    rodar(run_lda, "--prepared", str(preparada), "--k", "3", *BASE_ARGS)

    # Assert
    lda_dir = preparada / "lda"
    matrix = _jaccard_matrix(_topics(lda_dir, "lda_topics_py.csv"),
                             _topics(lda_dir, "lda_topics_r.csv"))
    rows, cols = linear_sum_assignment(-matrix)
    paired = round(float(matrix[rows, cols].mean()), 4)
    assert paired < round(float(matrix.max(axis=1).mean()), 4)
    assert _comparison(preparada)["mean_topic_top_terms_jaccard"] == paired


def test_parear_topicos_does_not_reuse_a_topic_of_the_other_side() -> None:
    """RN-16 Cada tópico casa com no máximo um tópico do outro lado."""
    # Arrange: os dois tópicos da esquerda casam melhor com o mesmo da direita
    esquerda = [{"a", "b"}, {"a", "c"}]
    direita = [{"a", "b", "c"}, {"x", "y"}]

    # Act
    media, pares = run_lda.parear_topicos(esquerda, direita)

    # Assert
    assert sorted(j for _, j, _ in pares) == [0, 1]
    assert media == pytest.approx((2 / 3 + 0.0) / 2)


@pytest.mark.parametrize(
    ("esquerda", "direita", "esperado"),
    [
        pytest.param([{"a"}, {"b"}, {"c"}], [{"a"}, {"b"}], 2 / 3,
                     id="esquerda-maior"),
        pytest.param([{"a"}], [{"a"}, {"b"}], 1 / 2, id="direita-maior"),
    ],
)
def test_parear_topicos_with_different_sizes_counts_the_unpaired_as_zero(
    esquerda: list[set[str]], direita: list[set[str]], esperado: float,
) -> None:
    """RN-16 O tópico sem par conta 0 na média."""
    # Arrange: feito pelos parâmetros

    # Act
    media, pares = run_lda.parear_topicos(esquerda, direita)

    # Assert
    assert len(pares) == min(len(esquerda), len(direita))
    assert media == pytest.approx(esperado)


def test_parear_topicos_without_topics_returns_zero() -> None:
    """RN-16 Sem tópicos, o Jaccard médio é 0."""
    # Arrange
    esquerda: list[set[str]] = []

    # Act
    media, pares = run_lda.parear_topicos(esquerda, [])

    # Assert
    assert (media, pares) == (0.0, [])


class _LdaComComponentesFixos:
    """LDA falsa: a semente 0 devolve os tópicos de referência e as outras, outros.

    Nos tópicos de referência (sementes 0), as formas 0 e 1 definem o tópico 1 e
    as formas 2 e 3 o tópico 2. Nas demais sementes, o tópico 1 traz as formas 0
    e 2, e o tópico 2 só formas que não estão na referência.
    """

    def __init__(
        self, n_components: int, random_state: int, **_kwargs: object,
    ) -> None:
        self.n_components = n_components
        self.random_state = random_state

    def _components(self, n_forms: int) -> np.ndarray:
        weights = np.zeros((self.n_components, n_forms))
        if self.random_state == 0:
            tops = [(0, 1), (2, 3)]
        else:
            tops = [(0, 2), (8, 9)]
        for topic, (first, second) in enumerate(tops):
            weights[topic, first], weights[topic, second] = 2.0, 1.0
        return weights

    def fit(self, counts: np.ndarray) -> _LdaComComponentesFixos:
        self.components_ = self._components(counts.shape[1])
        return self

    def fit_transform(self, counts: np.ndarray) -> np.ndarray:
        self.fit(counts)
        return np.full((counts.shape[0], self.n_components), 0.5)


def test_main_stability_between_seeds_pairs_the_topics_one_to_one(
    preparada: Path, rodar: Callable[..., int], monkeypatch: pytest.MonkeyPatch,
) -> None:
    """RN-16 A estabilidade entre sementes pareia os tópicos um a um."""
    # Arrange: dois tópicos de referência casam melhor com o mesmo tópico novo
    monkeypatch.setattr(
        "sklearn.decomposition.LatentDirichletAllocation", _LdaComComponentesFixos)

    # Act
    rodar(run_lda, "--prepared", str(preparada), "--k", "2", "--n-terms", "2",
          "--level", "uce", "--stability")

    # Assert: pareados um a um, os tópicos dão (1/3 + 0) / 2 em cada semente
    assert _comparison(preparada)["topic_stability_jaccard"] == pytest.approx(
        1 / 6, abs=1e-4)


# ------------------------------------ D3: k-tuning de uma rodada anterior


def _r_com_ktuning(monkeypatch: pytest.MonkeyPatch) -> None:
    """R falso: tópicos iguais aos do Python e métricas do ldatuning."""

    def falso(script: Path, *args: object) -> object:
        if Path(script).name == "lda_ktuning.R":
            _counts, k_min, k_max, out, *_rest = args
            ks = range(int(k_min), int(k_max) + 1)
            pd.DataFrame({
                "topics": list(ks),
                "Griffiths2004": [float(k) for k in ks],
                "CaoJuan2009": [1.0 / k for k in ks],
                "Arun2010": [1.0 / k for k in ks],
                "Deveaud2014": [float(k) for k in ks],
            }).to_csv(out, sep=";", index=False)
            return subprocess.CompletedProcess(["Rscript"], 0, "ok", "")
        _counts, _k, out, *_rest = args
        _write_r_topics(Path(out), _topics(Path(out).parent, "lda_topics_py.csv"))
        return subprocess.CompletedProcess(["Rscript"], 0, "ok", "")

    monkeypatch.setattr(run_lda, "run_rscript", falso)


def test_main_without_ktuning_clears_the_ktuning_of_another_run(
    preparada: Path, rodar: Callable[..., int], monkeypatch: pytest.MonkeyPatch,
) -> None:
    """RNF-06 A sugestão de k de outra rodada não aparece ao lado da LDA nova."""
    _r_com_ktuning(monkeypatch)
    args = ("--prepared", str(preparada), "--k", "3", *BASE_ARGS)
    rodar(run_lda, *args, "--ktuning", "--k-min", "2", "--k-max", "4")
    assert (preparada / "lda" / "lda_ktuning.png").exists()

    rodar(run_lda, *args)

    assert not list((preparada / "lda").glob("lda_ktuning.*"))


def test_main_second_ktuning_run_without_r_does_not_reuse_the_old_metrics(
    preparada: Path, rodar: Callable[..., int], monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Arrange: a 1ª rodada grava o k-tuning, e na 2ª o R falha sem gravar
    ktuning = ("--ktuning", "--k-min", "2", "--k-max", "4")
    _r_com_ktuning(monkeypatch)
    rodar(run_lda, "--prepared", str(preparada), "--k", "3", *BASE_ARGS, *ktuning)
    assert "ktuning" in _comparison(preparada)
    monkeypatch.setattr(run_lda, "run_rscript", lambda *args: R_AUSENTE)

    # Act
    code = rodar(run_lda, "--prepared", str(preparada), "--k", "3", *BASE_ARGS,
                 *ktuning)

    # Assert
    assert code == 0
    assert "ktuning" not in _comparison(preparada)
    assert not (preparada / "lda" / "lda_ktuning.csv").exists()
    assert not (preparada / "lda" / "lda_ktuning.png").exists()


def test_main_ignores_the_r_output_when_the_r_exits_with_error(
    preparada: Path, rodar: Callable[..., int], monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    # Arrange: o R grava o CSV e sai com código 1
    def falso(_script: Path, _counts: Path, _k: str, out: Path, *_rest: str) -> object:
        _write_r_topics(Path(out), _topics(Path(out).parent, "lda_topics_py.csv"))
        return subprocess.CompletedProcess(["Rscript"], 1, "", "erro no R")

    monkeypatch.setattr(run_lda, "run_rscript", falso)

    # Act
    code = rodar(run_lda, "--prepared", str(preparada), "--k", "3", *BASE_ARGS)

    # Assert
    assert code == 0
    assert "mean_topic_top_terms_jaccard" not in _comparison(preparada)
    assert "Tópicos (R / topicmodels)" not in capsys.readouterr().out


@pytest.mark.parametrize(
    ("opcao", "valor"),
    [("--k", "0"), ("--k", "1"), ("--n-terms", "0"), ("--n-terms", "1"),
     ("--n-terms", "abc"), ("--seed", "-1"),
     ("--k-min", "0"), ("--k-max", "abc")],
)
def test_main_with_invalid_number_stops_at_argparse(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
    capsys: pytest.CaptureFixture[str], opcao: str, valor: str,
) -> None:
    """RNF-08 número fora do intervalo para no argparse, com código 2."""
    # Arrange
    monkeypatch.setattr(sys, "argv", [
        "run_lda.py", "--prepared", str(tmp_path / "nao_existe"), opcao, valor,
    ])

    # Act
    with pytest.raises(SystemExit) as stop:
        run_lda.main()

    # Assert
    err = capsys.readouterr().err
    assert stop.value.code == 2
    assert opcao in err
    assert "Traceback" not in err


@pytest.mark.parametrize("opcao", ["--k", "--n-terms"])
def test_main_with_one_says_the_minimum(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
    capsys: pytest.CaptureFixture[str], opcao: str,
) -> None:
    """RNF-08 --k 1 e --n-terms 1 param com a frase do limite."""
    # Arrange
    monkeypatch.setattr(sys, "argv", [
        "run_lda.py", "--prepared", str(tmp_path / "nao_existe"), opcao, "1",
    ])

    # Act
    with pytest.raises(SystemExit):
        run_lda.main()

    # Assert
    assert "deve ser um inteiro maior ou igual a 2: '1'" in capsys.readouterr().err


def _rodar_main_com(
    monkeypatch: pytest.MonkeyPatch, pasta: Path,
) -> int:
    """Roda o ``main`` do run_lda com ``--prepared`` apontando para a pasta."""
    monkeypatch.setattr(sys, "argv", ["run_lda.py", "--prepared", str(pasta)])
    return run_lda.main()


def test_main_with_missing_prepared_dir_exits_2_without_creating_it(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """RNF-08 pasta inexistente sai com "ERRO:" e código 2, sem criar nada."""
    # Arrange
    pasta = tmp_path / "nao_existe"

    # Act
    codigo = _rodar_main_com(monkeypatch, pasta)

    # Assert
    err = capsys.readouterr().err
    assert codigo == 2
    assert err.startswith("ERRO:")
    assert "prepared.json" in err
    assert "run_prepare.py" in err
    assert "Traceback" not in err
    assert not pasta.exists()


def _montar_vazia(pasta: Path) -> str:
    """Pasta vazia: falta o prepared.json."""
    pasta.mkdir()
    return "prepared.json"


def _montar_sem_forms(pasta: Path) -> str:
    """Pasta com o prepared.json e sem o forms.csv."""
    pasta.mkdir()
    (pasta / "prepared.json").write_text("{}", encoding="utf-8")
    return "forms.csv"


def _montar_json_ilegivel(pasta: Path) -> str:
    """Pasta com um prepared.json que não é JSON."""
    pasta.mkdir()
    (pasta / "prepared.json").write_text("{não é json", encoding="utf-8")
    return "prepared.json"


@pytest.mark.parametrize(
    "montar", [_montar_vazia, _montar_sem_forms, _montar_json_ilegivel],
    ids=["vazia", "sem_forms", "json_ilegivel"],
)
def test_main_with_invalid_prepared_dir_exits_2_without_writing(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
    capsys: pytest.CaptureFixture[str], montar: Callable[[Path], str],
) -> None:
    """RNF-08 pasta inválida sai com "ERRO:", o arquivo e código 2, sem lda/."""
    # Arrange
    pasta = tmp_path / "saida"
    arquivo = montar(pasta)
    antes = sorted(pasta.iterdir())

    # Act
    codigo = _rodar_main_com(monkeypatch, pasta)

    # Assert
    err = capsys.readouterr().err
    assert codigo == 2
    assert err.startswith("ERRO:")
    assert arquivo in err
    assert "run_prepare.py" in err
    assert "Traceback" not in err
    assert sorted(pasta.iterdir()) == antes


def test_main_with_prepared_path_that_is_a_file_says_it_is_not_a_dir(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """RNF-08 --prepared que é um arquivo sai com "ERRO:" e diz que não é pasta."""
    # Arrange
    arquivo = tmp_path / "arquivo.txt"
    arquivo.write_text("x", encoding="utf-8")

    # Act
    codigo = _rodar_main_com(monkeypatch, arquivo)

    # Assert
    err = capsys.readouterr().err
    assert codigo == 2
    assert err.startswith("ERRO:")
    assert "não é uma pasta" in err
    assert "Traceback" not in err


@pytest.mark.parametrize("chave", ["dictionaries", "corpus_dir"])
def test_main_with_missing_source_exits_2_without_creating_lda(
    preparada: Path, monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str], chave: str,
) -> None:
    """RNF-08 dicionário ou corpus de origem que sumiu: código 2 e nenhum lda/."""
    # Arrange
    caminho = preparada / "prepared.json"
    info = json.loads(caminho.read_text(encoding="utf-8"))
    info[chave] = str(preparada / "origem_que_sumiu")
    caminho.write_text(json.dumps(info), encoding="utf-8")

    # Act
    codigo = _rodar_main_com(monkeypatch, preparada)

    # Assert
    err = capsys.readouterr().err
    assert codigo == 2
    assert err.startswith("ERRO:")
    assert "Traceback" not in err
    assert not (preparada / "lda").exists()


# ------------------------------------------- B5-5: phi e theta completos


@pytest.fixture()
def lda_guardada(monkeypatch: pytest.MonkeyPatch) -> list[tuple[object, np.ndarray]]:
    """Troca a LDA do sklearn por uma subclasse que guarda cada ajuste.

    Returns:
        A lista, em ordem de ajuste, de cada LDA e do theta que ela devolveu.
    """
    from sklearn.decomposition import LatentDirichletAllocation as Lda

    ajustadas: list[tuple[object, np.ndarray]] = []

    class _LdaQueGuarda(Lda):
        def fit_transform(self, counts, *args, **kwargs):  # type: ignore[override]
            theta = super().fit_transform(counts, *args, **kwargs)
            ajustadas.append((self, theta.copy()))
            return theta

    monkeypatch.setattr(
        "sklearn.decomposition.LatentDirichletAllocation", _LdaQueGuarda)
    return ajustadas


def _ler_longo(caminho: Path, colunas: tuple[str, str, str]) -> list[list[str]]:
    """Lê um CSV longo com ``;`` como texto, conferindo o cabeçalho."""
    linhas = caminho.read_text(encoding="utf-8").split("\n")
    assert linhas[0] == ";".join(colunas)
    assert linhas[-1] == ""
    return [linha.split(";") for linha in linhas[1:-1]]


def _formas(preparada: Path) -> list[str]:
    return pd.read_csv(preparada / "forms.csv", sep=";", encoding="utf-8")[
        "forme"].astype(str).tolist()


def test_main_writes_phi_that_rereads_as_the_normalized_components(
    preparada: Path, rodar: Callable[..., int],
    lda_guardada: list[tuple[object, np.ndarray]],
) -> None:
    """RN-35 O phi relido é o components_ normalizado, bit a bit."""
    # Act
    code = rodar(run_lda, "--prepared", str(preparada), "--k", "3", *BASE_ARGS)

    # Assert: a releitura dá, bit a bit, components_ com as linhas somando 1
    lda, _theta = lda_guardada[0]
    esperado = lda.components_ / lda.components_.sum(axis=1, keepdims=True)
    formas = _formas(preparada)
    linhas = _ler_longo(preparada / "lda" / "lda_phi.csv",
                        ("topico", "forma", "peso"))
    relido = np.full((3, len(formas)), np.nan)
    for topico, forma, peso in linhas:
        relido[int(topico) - 1, formas.index(forma)] = float(peso)
        assert peso == repr(float(peso))
    assert code == 0
    assert len(linhas) == 3 * len(formas)
    assert [(t, f) for t, f, _ in linhas] == [
        (str(t), f) for t in (1, 2, 3) for f in formas]
    assert np.array_equal(relido, esperado)
    assert np.allclose(relido.sum(axis=1), 1.0, rtol=0, atol=1e-12)


def test_main_writes_theta_of_every_document_in_the_order_of_doc_topics(
    preparada: Path, rodar: Callable[..., int],
    lda_guardada: list[tuple[object, np.ndarray]],
) -> None:
    """RN-35 O theta relido é o do fit_transform, bit a bit."""
    # Act
    rodar(run_lda, "--prepared", str(preparada), "--k", "3", *BASE_ARGS)

    # Assert
    _lda, theta = lda_guardada[0]
    docs = pd.read_csv(preparada / "lda" / "lda_doc_topics.csv", sep=";",
                       dtype={"doc_id": str})
    linhas = _ler_longo(preparada / "lda" / "lda_theta.csv",
                        ("doc_id", "topico", "peso"))
    ids = docs["doc_id"].tolist()
    assert [(d, t) for d, t, _ in linhas] == [
        (d, str(t)) for d in ids for t in (1, 2, 3)]
    relido = np.array([float(p) for _, _, p in linhas]).reshape(len(ids), 3)
    assert all(p == repr(float(p)) for _, _, p in linhas)
    assert np.array_equal(relido, theta)
    assert (relido.argmax(axis=1) + 1).tolist() == docs[
        "topico_dominante"].tolist()


def test_main_keeps_the_old_lda_files_and_adds_only_phi_and_theta(
    preparada: Path, rodar: Callable[..., int],
    lda_guardada: list[tuple[object, np.ndarray]],
) -> None:
    """RN-35 A LDA só ganha o phi e o theta."""
    # Act
    rodar(run_lda, "--prepared", str(preparada), "--k", "3", *BASE_ARGS)

    # Assert: o peso do lda_topics_py.csv segue o components_ sem normalizar
    lda, _theta = lda_guardada[0]
    nomes = {p.name for p in (preparada / "lda").iterdir()}
    topicos = pd.read_csv(preparada / "lda" / "lda_topics_py.csv", sep=";")
    formas = _formas(preparada)
    assert nomes == {"_counts.csv", "lda_comparison.json", "lda_doc_topics.csv",
                     "lda_topics_py.csv", "manifesto_lda.json", "lda_phi.csv",
                     "lda_theta.csv", "lda_palavras.png",
                     "lda_topicos_por_tema.csv", "lda_topicos_por_tema.png"}
    for linha in topicos.itertuples():
        bruto = lda.components_[linha.topico - 1, formas.index(linha.forma)]
        assert linha.peso == round(float(bruto), 3)


def test_main_phi_and_theta_carry_no_text_and_repeat_byte_for_byte(
    preparada: Path, rodar: Callable[..., int],
) -> None:
    """RNF-01 A mesma semente grava o mesmo phi e o mesmo theta."""
    # Arrange
    args = ("--prepared", str(preparada), "--k", "3", *BASE_ARGS)
    rodar(run_lda, *args)
    lda = preparada / "lda"
    antes = {n: (lda / n).read_bytes() for n in ("lda_phi.csv", "lda_theta.csv")}

    # Act
    rodar(run_lda, *args)

    # Assert: só identificador, forma da matriz e número
    textos = set(pd.read_csv(preparada / "uce_texts.csv", sep=";")["texto"])
    for nome, conteudo in antes.items():
        assert (lda / nome).read_bytes() == conteudo
        assert not any(t in conteudo.decode("utf-8") for t in textos)


@pytest.mark.parametrize("colunas", [run_lda.COLUNAS_PHI, run_lda.COLUNAS_THETA])
def test_gravar_longo_quotes_a_label_with_semicolon_and_quotes(
    tmp_path: Path, colunas: tuple[str, str, str],
) -> None:
    """RN-35 Rótulo com ``;`` e aspas volta inteiro na releitura do CSV."""
    # Arrange
    rotulos = ['ent;01', 'fala "a"', "simples"]
    matriz = np.array([[0.25, 0.5, 0.25], [0.1, 0.2, 0.7], [0.3, 0.3, 0.4]])
    caminho = tmp_path / "longo.csv"

    # Act
    run_lda._gravar_longo(caminho, colunas, rotulos, matriz)

    # Assert: o csv.reader com o mesmo separador devolve cada rótulo inteiro
    with caminho.open(encoding="utf-8", newline="") as arquivo:
        linhas = list(csv.reader(arquivo, delimiter=";"))
    assert tuple(linhas[0]) == colunas
    assert all(len(linha) == 3 for linha in linhas)
    rotulo, topico = (1, 0) if colunas[0] == "topico" else (0, 1)
    assert sorted({linha[rotulo] for linha in linhas[1:]}) == sorted(rotulos)
    for linha in linhas[1:]:
        i = rotulos.index(linha[rotulo])
        t = int(linha[topico]) - 1
        peso = matriz[t, i] if colunas[0] == "topico" else matriz[i, t]
        assert linha[2] == repr(float(peso))
    assert caminho.read_bytes().count(b"\r") == 0


# ------------------------------------------- formas "nan", "null" e "na"


def _trocar_formas(preparada: Path, novas: list[str]) -> list[str]:
    """Troca as formas do forms.csv e devolve as que estavam lá, na ordem."""
    caminho = preparada / "forms.csv"
    quadro = pd.read_csv(caminho, sep=";", dtype=str, keep_default_na=False)
    antigas = quadro["forme"].tolist()
    quadro.loc[: len(novas) - 1, "forme"] = novas
    quadro.to_csv(caminho, sep=";", index=False, encoding="utf-8")
    return antigas


def test_main_keeps_forms_that_pandas_reads_as_missing(
    preparada: Path, rodar: Callable[..., int], monkeypatch: pytest.MonkeyPatch,
) -> None:
    """RN-35 "nan", "null" e "na" entram na LDA com o nome e as contagens."""
    # Arrange: as três primeiras formas passam a se chamar nan, null e na, e a
    # contagem usa o nome antigo, para a matriz ser a mesma
    novas = ["nan", "null", "na"]
    antigas = _trocar_formas(preparada, novas)
    nome_antigo = dict(zip(novas, antigas))
    contar = run_lda.build_count_matrix
    recebidas: list[list[str]] = []

    def _contar(uces: object, forms: list[str], **kwargs: object) -> object:
        recebidas.append(list(forms))
        return contar(uces, [nome_antigo.get(f, f) for f in forms], **kwargs)

    monkeypatch.setattr(run_lda, "build_count_matrix", _contar)
    _r_igual_ao_python(monkeypatch)

    # Act
    code = rodar(run_lda, "--prepared", str(preparada), "--k", "3", "--level",
                 "uce", "--n-terms", "500")

    # Assert
    cabecalho = (preparada / "lda" / "_counts.csv").read_text(
        encoding="utf-8").splitlines()[0].split(";")
    topicos = pd.read_csv(preparada / "lda" / "lda_topics_py.csv", sep=";",
                          dtype=str, keep_default_na=False)
    assert code == 0
    assert recebidas[0][:3] == novas
    assert cabecalho[1:4] == novas
    assert set(novas) <= set(topicos["forma"])


def test_main_compares_forms_that_pandas_reads_as_missing_by_name(
    preparada: Path, rodar: Callable[..., int], monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """A forma "null" que o R devolve é lida como texto na comparação."""
    # Arrange
    def falso(_s: Path, _c: Path, _k: str, out: Path, *_rest: str) -> object:
        _write_r_topics(Path(out), {1: ["null", "nan"], 2: ["na", "febre"]})
        return subprocess.CompletedProcess(["Rscript"], 0, "ok", "")

    monkeypatch.setattr(run_lda, "run_rscript", falso)

    # Act
    rodar(run_lda, "--prepared", str(preparada), "--k", "2", *BASE_ARGS)

    # Assert
    assert "Tópico 1: null, nan" in capsys.readouterr().out


# ------------------------------------------- saída do R sem dados


@pytest.mark.parametrize(
    "conteudo", ["", "topico;rank;forma\n"], ids=["vazio", "so_cabecalho"])
def test_main_with_r_topics_without_data_warns_and_does_not_compare(
    preparada: Path, rodar: Callable[..., int], monkeypatch: pytest.MonkeyPatch,
    conteudo: str,
) -> None:
    """R com código 0 e saída sem dados: aviso, e nenhum Jaccard."""
    # Arrange
    def falso(_script: Path, _counts: Path, _k: str, out: Path, *_rest: str) -> object:
        Path(out).write_text(conteudo, encoding="utf-8")
        return subprocess.CompletedProcess(["Rscript"], 0, "", "")

    monkeypatch.setattr(run_lda, "run_rscript", falso)

    # Act
    code = rodar(run_lda, "--prepared", str(preparada), "--k", "3", *BASE_ARGS)

    # Assert
    assert code == 0
    assert "mean_topic_top_terms_jaccard" not in _comparison(preparada)
    assert [a for a in _avisos(preparada) if "lda_topics_r.csv" in a]


def test_main_with_ktuning_without_data_warns_and_suggests_no_k(
    preparada: Path, rodar: Callable[..., int], monkeypatch: pytest.MonkeyPatch,
) -> None:
    """O ldatuning que grava 0 bytes não derruba a etapa."""
    # Arrange
    def falso(script: Path, *args: object) -> object:
        if Path(script).name == "lda_ktuning.R":
            Path(str(args[3])).write_text("", encoding="utf-8")
        else:
            out = Path(str(args[2]))
            _write_r_topics(out, _topics(out.parent, "lda_topics_py.csv"))
        return subprocess.CompletedProcess(["Rscript"], 0, "", "")

    monkeypatch.setattr(run_lda, "run_rscript", falso)

    # Act
    code = rodar(run_lda, "--prepared", str(preparada), "--k", "3", *BASE_ARGS,
                 "--ktuning")

    # Assert
    assert code == 0
    assert "ktuning" not in _comparison(preparada)
    assert len(_avisos(preparada)) == 1


def test_main_that_breaks_does_not_keep_the_comparison_of_a_previous_run(
    preparada: Path, rodar: Callable[..., int], monkeypatch: pytest.MonkeyPatch,
) -> None:
    """O json antigo não fica ao lado dos tópicos novos."""
    # Arrange
    _r_igual_ao_python(monkeypatch)
    rodar(run_lda, "--prepared", str(preparada), "--k", "3", *BASE_ARGS)
    assert (preparada / "lda" / "lda_comparison.json").is_file()

    def quebrado(*_args: object) -> object:
        raise OSError("falha inesperada")

    monkeypatch.setattr(run_lda, "run_rscript", quebrado)

    # Act
    with pytest.raises(OSError):
        rodar(run_lda, "--prepared", str(preparada), "--k", "2", *BASE_ARGS)

    # Assert
    assert not (preparada / "lda" / "lda_comparison.json").exists()


# ------------------------------------------- parâmetro que esvazia a medida


def _avisos(prepared: Path) -> list[str]:
    """Campo ``avisos`` do manifesto_lda.json."""
    return json.loads((prepared / "lda" / "manifesto_lda.json").read_text(
        encoding="utf-8"))["avisos"]


@pytest.mark.parametrize(
    ("extra", "trecho"),
    [
        (("--k", "3", "--n-terms", "500"), "vale 1 por construção"),
        (("--k", "12", "--n-terms", "5"), "para 12 documentos"),
    ],
    ids=["n_terms", "k"],
)
def test_main_warns_when_the_parameter_empties_the_measure(
    preparada: Path, rodar: Callable[..., int], monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str], extra: tuple[str, ...], trecho: str,
) -> None:
    """--n-terms do tamanho do vocabulário ou K do nº de documentos avisa."""
    # Arrange
    _r_igual_ao_python(monkeypatch)

    # Act: por documento (o corpus_synth tem 12)
    code = rodar(run_lda, "--prepared", str(preparada), *extra)

    # Assert
    linhas = [linha for linha in capsys.readouterr().out.splitlines()
              if trecho in linha]
    assert code == 0
    assert len(linhas) == 1
    assert linhas[0].startswith(">>> AVISO: ")
    assert [a for a in _avisos(preparada) if trecho in a]


def test_main_with_usual_parameters_does_not_warn(
    preparada: Path, rodar: Callable[..., int], monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    # Arrange
    _r_igual_ao_python(monkeypatch)

    # Act
    rodar(run_lda, "--prepared", str(preparada), "--k", "3", *BASE_ARGS)

    # Assert
    assert ">>> AVISO" not in capsys.readouterr().out
    assert _avisos(preparada) == []


def test_main_warns_when_the_suggested_k_is_the_top_of_the_range(
    preparada: Path, rodar: Callable[..., int], monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    # Arrange: as métricas falsas crescem com o K, e o melhor é o teto
    _r_com_ktuning(monkeypatch)

    # Act
    rodar(run_lda, "--prepared", str(preparada), "--k", "3", *BASE_ARGS,
          "--ktuning", "--k-min", "2", "--k-max", "4")

    # Assert: o comando inteiro, porque o run_all.py não tem o --k-max
    saida = capsys.readouterr().out
    comando = ("run_lda.py --prepared PASTA --k 3 --level uce --n-terms 10 "
               "--seed 0 --ktuning --k-min 2 --k-max 8")
    assert ">>> AVISO: o K sugerido (4) é o maior da faixa" in saida
    assert comando in saida
    assert any(comando in a for a in _avisos(preparada))


@pytest.mark.parametrize(
    ("sugerido", "minimo", "maximo", "trecho"),
    [(10, 2, 10, "--stability --ktuning --k-min 2 --k-max 20"),
     (4, 4, 10, "--stability --ktuning --k-min 2 --k-max 10"),
     (2, 2, 10, None), (5, 2, 10, None)],
)
def test_aviso_de_borda_only_when_the_optimum_may_be_outside(
    sugerido: int, minimo: int, maximo: int, trecho: str | None,
) -> None:
    """K = 2 é o menor que o ldatuning aceita, então não é borda da faixa."""
    # Arrange
    args = argparse.Namespace(
        k=4, level="uce", n_terms=10, seed=0, stability=True)

    # Act
    aviso = run_lda.aviso_de_borda(sugerido, minimo, maximo, 71, args)

    # Assert
    assert (aviso is None) if trecho is None else (trecho in aviso)


@pytest.mark.parametrize(
    ("sugerido", "minimo", "maximo", "documentos", "faixa"),
    [(10, 2, 10, 12, "--k-min 2 --k-max 11"),
     (10, 2, 10, 200, "--k-min 2 --k-max 20"),
     (4, 4, 10, 9, "--k-min 2 --k-max 8")],
)
def test_aviso_de_borda_keeps_the_suggested_range_below_the_documents(
    sugerido: int, minimo: int, maximo: int, documentos: int, faixa: str,
) -> None:
    """O --k-max sugerido para no número de documentos menos 1."""
    # Arrange
    args = argparse.Namespace(
        k=4, level="uci", n_terms=10, seed=0, stability=False)

    # Act
    aviso = run_lda.aviso_de_borda(sugerido, minimo, maximo, documentos, args)

    # Assert
    assert aviso is not None
    assert aviso.endswith(faixa)


@pytest.mark.parametrize("documentos", [9, 11])
def test_aviso_de_borda_without_room_for_more_topics_suggests_no_command(
    documentos: int,
) -> None:
    """Se a faixa já chega aos documentos menos 1, não há o que alargar."""
    # Arrange
    args = argparse.Namespace(
        k=4, level="uci", n_terms=10, seed=0, stability=False)

    # Act
    aviso = run_lda.aviso_de_borda(10, 2, 10, documentos, args)

    # Assert
    assert aviso is not None
    assert "não comporta mais tópicos" in aviso
    assert "run_lda.py" not in aviso


def test_main_when_the_ktuning_fails_says_that_the_choice_of_k_is_missing(
    preparada: Path, rodar: Callable[..., int], monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    # Arrange: os tópicos do R saem, e o script do ldatuning falha
    def falso(script: Path, *args: object) -> object:
        if Path(script).name == "lda_ktuning.R":
            return subprocess.CompletedProcess(["Rscript"], 1, "", "sem ldatuning")
        out = Path(str(args[2]))
        _write_r_topics(out, _topics(out.parent, "lda_topics_py.csv"))
        return subprocess.CompletedProcess(["Rscript"], 0, "ok", "")

    monkeypatch.setattr(run_lda, "run_rscript", falso)

    # Act
    rodar(run_lda, "--prepared", str(preparada), "--k", "3", *BASE_ARGS,
          "--ktuning")

    # Assert
    linhas = [linha for linha in capsys.readouterr().out.splitlines()
              if linha.startswith(">>> AVISO: ")]
    assert len(linhas) == 1
    assert "escolha do K" in linhas[0]
    assert "ldatuning" in linhas[0]
    assert "comparação com o R" not in linhas[0]
    assert len(_avisos(preparada)) == 1


# ------------------------------------------------- figuras dos tópicos (RF-06)


def _mudar_meta(preparada: Path, mudar: Callable[[pd.DataFrame], None]) -> pd.DataFrame:
    caminho = preparada / "uce_meta.csv"
    meta = pd.read_csv(caminho, sep=";", dtype=str, keep_default_na=False)
    mudar(meta)
    meta.to_csv(caminho, sep=";", index=False)
    return meta


@pytest.mark.parametrize("nivel", ["uci", "uce"])
def test_main_writes_the_mean_weight_of_each_group(
    preparada: Path, rodar: Callable[..., int], nivel: str,
) -> None:
    """RF-06 A média sai do theta gravado, com o n de cada grupo, nos dois níveis."""
    rodar(run_lda, "--prepared", str(preparada), "--k", "3", "--level", nivel)

    lda = preparada / "lda"
    theta = pd.read_csv(lda / "lda_theta.csv", sep=";")
    meta = pd.read_csv(preparada / "uce_meta.csv", sep=";", dtype=str)
    chave = {"uce": "uce_id", "uci": "uci_id"}[nivel]
    temas = meta.drop_duplicates(chave).set_index(chave)["tema"]
    theta["grupo"] = theta["doc_id"].map(temas)
    esperado = theta.groupby(["grupo", "topico"])["peso"].mean()
    saida = pd.read_csv(lda / "lda_topicos_por_tema.csv", sep=";")
    assert list(saida.columns) == ["grupo", "n", "topico", "peso_medio"]
    for linha in saida.itertuples():
        assert linha.peso_medio == pytest.approx(
            esperado[linha.grupo, linha.topico], abs=1e-5)
        assert linha.n == (temas == linha.grupo).sum()
    assert (lda / "lda_topicos_por_tema.png").is_file()


def test_main_leaves_out_the_uce_without_value(
    preparada: Path, rodar: Callable[..., int],
) -> None:
    """RN-05 A UCE sem valor na variável não vira um grupo."""
    def esvaziar(meta: pd.DataFrame) -> None:
        meta.loc[:4, "tema"] = " "
    meta = _mudar_meta(preparada, esvaziar)

    rodar(run_lda, "--prepared", str(preparada), "--k", "3", *BASE_ARGS)

    saida = pd.read_csv(preparada / "lda" / "lda_topicos_por_tema.csv", sep=";")
    assert saida.drop_duplicates("grupo")["n"].sum() == len(meta) - 5


def test_main_clears_the_files_of_a_variable_that_left(
    preparada: Path, rodar: Callable[..., int],
) -> None:
    """RF-06 Variável que saiu, ou ficou com um grupo só, não deixa figura velha."""
    args = ("--prepared", str(preparada), "--k", "3", *BASE_ARGS)
    rodar(run_lda, *args)
    (preparada / "lda" / "lda_topicos_por_sexo.png").write_bytes(b"velha")
    (preparada / "lda" / "lda_topicos_por_sexo.csv").write_text("x", encoding="utf-8")
    _mudar_meta(preparada, lambda meta: meta.__setitem__("tema", "um só"))

    rodar(run_lda, *args)

    assert not list((preparada / "lda").glob("lda_topicos_por_*"))


def test_main_skips_the_source_that_the_import_creates(
    preparada: Path, rodar: Callable[..., int],
) -> None:
    """RF-06 Sem o metadata.csv, cada documento seria um grupo, já no lda_theta."""
    def trocar(meta: pd.DataFrame) -> None:
        meta["source"] = meta["uci_id"]
        meta.drop(columns="tema", inplace=True)
    _mudar_meta(preparada, trocar)
    caminho = preparada / "prepared.json"
    caminho.write_text(
        caminho.read_text(encoding="utf-8").replace('"tema"', '"source"'),
        encoding="utf-8")

    rodar(run_lda, "--prepared", str(preparada), "--k", "3", *BASE_ARGS)

    assert not list((preparada / "lda").glob("lda_topicos_por_*"))


def test_main_draws_the_same_bytes_twice(
    preparada: Path, rodar: Callable[..., int],
) -> None:
    """RF-06 As figuras dos tópicos repetem byte a byte."""
    args = ("--prepared", str(preparada), "--k", "3", *BASE_ARGS)
    rodar(run_lda, *args)
    figuras = {p: p.read_bytes() for p in (preparada / "lda").glob("*.png")}

    rodar(run_lda, *args)

    assert {p: p.read_bytes() for p in figuras} == figuras


# ------------------------------------------------ figura da escolha de k


@pytest.mark.parametrize("ks", [[3], [2, 3, 4], list(range(2, 41))])
def test_desenhar_escolha_de_k_names_every_measure_and_the_suggested_k(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, ks: list[int],
) -> None:
    """RN-11 O nome fica na ponta da linha, e o k sugerido, escrito em cima."""
    # Arrange: a medida sem valor (NaN) não tem ponta onde pôr o nome
    abertas: list = []
    fechar = figuras.plt.close
    monkeypatch.setattr(figuras.plt, "close", abertas.append)
    norm = pd.DataFrame({"k": ks, "Griffiths2004": 0.5, "CaoJuan2009": 1.0,
                         "Arun2010": 1.0, "Deveaud2014": np.nan,
                         "suporte_medio": 0.8})

    # Act
    run_lda._desenhar_escolha_de_k(norm, ks[-1], tmp_path / "k.png")

    # Assert
    fig = abertas[0]
    fig.canvas.draw()
    textos = {t.get_text(): t.get_window_extent() for t in fig.axes[0].texts}
    caixas = list(textos.values())
    borda = fig.bbox.x1
    fechar(fig)
    assert set(textos) == {f"k sugerido = {ks[-1]}", "Griffiths2004", "CaoJuan2009",
                           "Arun2010", "média das quatro"}
    assert all(c.x1 <= borda for c in caixas)
    assert not any(a.overlaps(b) for i, a in enumerate(caixas) for b in caixas[:i])


@pytest.mark.parametrize(("ks", "sugerido", "trecho"), [
    ([2, 3, 4], 4, "é o maior testado, e o melhor pode estar acima dele"),
    ([3, 4, 5], 3, "é o menor testado, e o melhor pode estar abaixo dele"),
    ([2, 3, 4], 2, None), ([2, 3, 4], 3, None)])
def test_nota_da_escolha_de_k_diz_o_k_na_ponta_da_faixa(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, ks: list[int], sugerido: int,
    trecho: str | None,
) -> None:
    """RN-11 O k na ponta da faixa pode não ser o melhor, e a figura avisa."""
    # Arrange
    abertas: list = []
    fechar = figuras.plt.close
    monkeypatch.setattr(figuras.plt, "close", abertas.append)
    norm = pd.DataFrame({"k": ks, "Griffiths2004": 0.5, "suporte_medio": 0.8})

    # Act
    run_lda._desenhar_escolha_de_k(norm, sugerido, tmp_path / "k.png")

    # Assert
    nota = " ".join(abertas[0].get_supxlabel().split())
    fechar(abertas[0])
    assert ("pode estar" in nota) is (trecho is not None)
    assert (trecho or "") in nota
    assert "ldatuning" in nota
