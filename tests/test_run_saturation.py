# Requisitos: RNF-01, RN-03, RN-13
"""Testes do run_saturation.py: critérios de saturação, ordem e saída.

Os testes unitários usam linhas de métricas escritas à mão. Os testes do
``main()`` rodam sobre uma pasta preparada sintética (matriz e metadados
escritos em ``tmp_path``, sem o dicionário nem o corpus), com ``--runs 1``.
"""

from __future__ import annotations

import json
import math
import re
from collections.abc import Callable, Iterator
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from matplotlib import pyplot
from matplotlib.figure import Figure

pytest.importorskip("sklearn")

import run_saturation  # noqa: E402
from labiialex_pipeline import errors, figuras  # noqa: E402

#: Guarda o ``plt.close`` verdadeiro, para fechar as figuras capturadas.
_REAL_CLOSE = pyplot.close
NAN = float("nan")
#: Categorias do estudo de oncologia pediátrica que o código trazia fixas (D8).
CATEGORIAS_DO_ESTUDO = {"alimentacao", "higiene", "sintomas_gi", "terapias_sne"}
#: Critérios de saturação que o ``saturation_breakdown`` devolve.
CRITERIOS = {"vocabulario", "chd_estabilidade", "formas_caracteristicas",
             "estrutural", "combinada"}

#: Seis UCEs com a mesma partição nos dois passos.
SAME_PARTITION = {"u0": 1, "u1": 1, "u2": 2, "u3": 2, "u4": 1, "u5": 2}


def test_chd_ari_ignores_uces_in_class_zero() -> None:
    # Arrange: u6 sai da classificação no passo anterior e u7 no atual.
    previous = {**SAME_PARTITION, "u6": 0, "u7": 2}
    current = {**SAME_PARTITION, "u6": 1, "u7": 0}

    # Act
    ari = run_saturation._chd_ari(previous, current)

    # Assert
    assert ari == 1.0


def test_chd_ari_with_fewer_than_five_classified_uces_returns_nan() -> None:
    # Arrange: cinco UCEs em comum, mas só quatro classificadas nos dois passos.
    previous = {"u0": 1, "u1": 1, "u2": 2, "u3": 2, "u4": 0}
    current = {"u0": 1, "u1": 1, "u2": 2, "u3": 2, "u4": 1}

    # Act
    ari = run_saturation._chd_ari(previous, current)

    # Assert
    assert math.isnan(ari)


# ---------------------------------------------- _first_sustained (unitário)


def _rows(key: str, values: list[float], **extra: list[float]) -> list[dict]:
    """Linhas k = 1, 2, ... com a métrica ``key`` e outras colunas opcionais."""
    rows = []
    for i, value in enumerate(values):
        row = {"k": i + 1, key: value}
        row.update({name: column[i] for name, column in extra.items()})
        rows.append(row)
    return rows


@pytest.mark.parametrize(
    ("values", "expected"),
    [
        ([NAN, 0.50, 0.04, 0.03, 0.02], 3),
        ([NAN, 0.04, 0.06, 0.03, 0.02], 4),
        ([NAN, 0.50, 0.04, NAN, 0.03], 3),
        ([NAN, 0.50, 0.40, 0.30], None),
        ([NAN, 0.04, 0.03, 0.06], None),
    ],
    ids=["cai-e-fica", "volta-a-subir", "nan-no-meio", "nunca", "sobe-no-fim"],
)
def test_first_sustained_below_threshold_stays_to_the_end(
    values: list[float], expected: int | None,
) -> None:
    # Act
    result = run_saturation._first_sustained(
        _rows("new_ratio", values), "new_ratio", run_saturation.THR_NEW_RATIO, "<")

    # Assert
    assert result == expected


@pytest.mark.parametrize(
    ("values", "expected"),
    [
        ([NAN, 0.90, 0.85, 0.95], 2),
        ([NAN, 0.90, 0.50, 0.95], 4),
        ([NAN, NAN, 0.90, 0.90], 3),
        ([NAN, 0.50, 0.60], None),
    ],
    ids=["sobe-e-fica", "cai-no-meio", "inicio-sem-valor", "nunca"],
)
def test_first_sustained_at_or_above_threshold_stays_to_the_end(
    values: list[float], expected: int | None,
) -> None:
    # Act
    result = run_saturation._first_sustained(
        _rows("chd_ari", values), "chd_ari", run_saturation.THR_ARI, ">=")

    # Assert
    assert result == expected


def test_first_sustained_never_starts_at_the_first_step() -> None:
    # Arrange: o passo 1 não tem métrica de comparação com o anterior
    rows = _rows("new_ratio", [0.01, 0.01, 0.01])

    # Act
    result = run_saturation._first_sustained(rows, "new_ratio", 0.05, "<")

    # Assert
    assert result == 2


# ---------------------------------------------- saturation_breakdown (unitário)


def _breakdown_rows(
    new: list[float], ari: list[float], jac: list[float],
) -> list[dict]:
    return _rows("new_ratio", new, chd_ari=ari, char_jaccard=jac)


def test_saturation_breakdown_structural_is_the_later_of_ari_and_jaccard() -> None:
    # Arrange
    rows = _breakdown_rows(
        new=[NAN, 0.02, 0.02, 0.02, 0.02], ari=[NAN, 0.90, 0.90, 0.90, 0.90],
        jac=[NAN, 0.50, 0.85, 0.85, 0.85])

    # Act
    result = run_saturation.saturation_breakdown(rows)

    # Assert
    assert result == {
        "vocabulario": 2, "chd_estabilidade": 2, "formas_caracteristicas": 3,
        "estrutural": 3, "combinada": 3,
    }


def test_saturation_breakdown_structural_needs_both_criteria() -> None:
    # Arrange: o Jaccard das formas nunca chega ao limiar
    rows = _breakdown_rows(
        new=[NAN, 0.02, 0.02, 0.02], ari=[NAN, 0.90, 0.90, 0.90],
        jac=[NAN, 0.50, 0.60, 0.70])

    # Act
    result = run_saturation.saturation_breakdown(rows)

    # Assert
    assert result["chd_estabilidade"] == 2
    assert result["estrutural"] is None
    assert result["combinada"] is None


def test_saturation_breakdown_combined_needs_a_real_signal_at_its_start() -> None:
    # Arrange: no passo 2 só o vocabulário tem valor, e a CHD ainda não
    rows = _breakdown_rows(
        new=[NAN, 0.01, 0.01, 0.01], ari=[NAN, NAN, 0.90, 0.90],
        jac=[NAN, NAN, 0.90, 0.90])

    # Act
    result = run_saturation.saturation_breakdown(rows)

    # Assert
    assert result["combinada"] == 3


def test_saturation_breakdown_combined_is_the_first_step_where_all_hold() -> None:
    # Arrange: o vocabulário só estabiliza no passo 4
    rows = _breakdown_rows(
        new=[NAN, 0.20, 0.10, 0.02, 0.02], ari=[NAN, 0.90, 0.90, 0.90, 0.90],
        jac=[NAN, 0.90, 0.90, 0.90, 0.90])

    # Act
    result = run_saturation.saturation_breakdown(rows)

    # Assert
    assert result["estrutural"] == 2
    assert result["combinada"] == 4
    assert run_saturation.saturation_point(rows) == 4


# ------------------------------------------- pasta preparada sintética


def _write_prepared(
    root: Path, labels: list[str], *, per_group: int = 4,
    group_column: str | None = "grupo", extra: dict[str, list[str]] | None = None,
) -> Path:
    """Grava ``dtm.csv`` e ``uce_meta.csv`` de um estudo sintético.

    Cada grupo tem ``per_group`` UCEs de um de três temas, em rodízio, e cada
    UCE traz cinco das oito formas do tema (``t<tema>_<n>``) mais uma forma
    comum a todos os temas.

    Args:
        root: pasta preparada a criar.
        labels: rótulo de cada grupo, na ordem do corpus.
        per_group: UCEs por grupo.
        group_column: nome da coluna do grupo no ``uce_meta.csv``, ou None
            para o arquivo sem ela (o ``uci_id`` é o rótulo).
        extra: colunas extras do ``uce_meta.csv``, uma lista de valores por
            grupo.

    Returns:
        A pasta preparada.
    """
    rng = np.random.default_rng(3)
    forms = [f"t{t}_{n}" for t in range(3) for n in range(8)] + ["comum"]
    rows, meta = [], []
    for g, label in enumerate(labels):
        for u in range(per_group):
            present = {f"t{g % 3}_{n}" for n in rng.choice(8, 5, replace=False)}
            present.add("comum")
            uce_id = f"{label}__uce{u:04d}"
            rows.append([uce_id, *(int(f in present) for f in forms)])
            line = {"uce_id": uce_id, "uci_id": label}
            if group_column:
                line[group_column] = label
            for name, values in (extra or {}).items():
                line[name] = values[g]
            meta.append({**line, "n_tokens": 8, "n_active": 6})
    root.mkdir(parents=True)
    (root / "prepared.json").write_text("{}", encoding="utf-8")
    pd.DataFrame(rows, columns=["uce_id", *forms]).to_csv(
        root / "dtm.csv", sep=";", index=False, encoding="utf-8")
    pd.DataFrame(meta).to_csv(
        root / "uce_meta.csv", sep=";", index=False, encoding="utf-8")
    return root


@pytest.fixture
def sem_manifesto(monkeypatch: pytest.MonkeyPatch) -> None:
    """Troca o registro do manifesto, que exige o prepared.json da preparação."""
    monkeypatch.setattr(
        run_saturation.manifesto, "registrar_etapa_cli", lambda *args, **kw: (0, []))


@pytest.fixture
def figures(monkeypatch: pytest.MonkeyPatch) -> Iterator[list[Figure]]:
    """Guarda as figuras que o ``plot`` fecharia no fim."""
    caught: list[Figure] = []
    monkeypatch.setattr(figuras.plt, "close", caught.append)
    yield caught
    for fig in caught:
        _REAL_CLOSE(fig)


def _nomes_dos_marcos(fig: Figure) -> list[str]:
    """Nomes das linhas verticais, na legenda da figura."""
    return [t.get_text() for legenda in fig.legends for t in legenda.get_texts()]


def _saturar(
    rodar: Callable[..., int], prepared: Path, *args: str,
) -> int:
    return rodar(run_saturation, "--prepared", str(prepared), "--runs", "1",
                 "--min-freq", "2", *args)


def _summary(prepared: Path) -> dict:
    path = prepared / "saturation" / "saturation_summary.json"
    return json.loads(path.read_text(encoding="utf-8"))


def _chrono(prepared: Path) -> pd.DataFrame:
    return pd.read_csv(prepared / "saturation" / "saturation_chronological.csv",
                       sep=";", dtype={"grupos": str})


#: Rótulos em ordem de texto igual à ordem natural, para os testes que não são
#: sobre a ordem.
LABELS = [f"g{i:02d}" for i in range(1, 7)]


# ---------------------------------------------------- caracterização do main()


def test_main_writes_the_curve_the_table_and_the_summary(
    tmp_path: Path, rodar: Callable[..., int], sem_manifesto: None,
) -> None:
    # Arrange
    prepared = _write_prepared(tmp_path / "prep", LABELS)

    # Act
    code = _saturar(rodar, prepared)

    # Assert
    saida = prepared / "saturation"
    assert code == 0
    assert {p.name for p in saida.iterdir()} == {
        "saturation_chronological.csv", "saturation_curve.png",
        "saturation_summary.json",
    }


def test_main_chronological_table_adds_one_group_per_step(
    tmp_path: Path, rodar: Callable[..., int], sem_manifesto: None,
) -> None:
    # Arrange
    prepared = _write_prepared(tmp_path / "prep", LABELS)

    # Act
    _saturar(rodar, prepared)

    # Assert
    table = _chrono(prepared)
    assert {"k", "grupos", "vocab", "novas", "new_ratio", "chd_ari",
            "char_jaccard"} <= set(table.columns)
    assert table["k"].tolist() == [1, 2, 3, 4, 5, 6]
    assert table["grupos"].iloc[-1] == "+".join(LABELS)
    assert table["grupos"].iloc[1] == "g01+g02"
    assert table["vocab"].is_monotonic_increasing
    assert table.loc[0, ["novas", "new_ratio", "chd_ari", "char_jaccard"]
                     ].isna().all()


def test_main_summary_has_the_criteria_and_the_thresholds(
    tmp_path: Path, rodar: Callable[..., int], sem_manifesto: None,
) -> None:
    # Arrange
    prepared = _write_prepared(tmp_path / "prep", LABELS)

    # Act
    _saturar(rodar, prepared)

    # Assert
    summary = _summary(prepared)
    assert set(summary["saturacao_por_criterio"]) == CRITERIOS
    assert summary["limiares"] == {
        "new_ratio": run_saturation.THR_NEW_RATIO,
        "chd_ari": run_saturation.THR_ARI,
        "char_jaccard": run_saturation.THR_JACCARD,
    }
    assert "saturacao_lexical_aleatoria" in summary


def test_main_repeats_the_same_files_with_the_same_seed(
    tmp_path: Path, rodar: Callable[..., int], sem_manifesto: None,
) -> None:
    """RNF-01 Duas rodadas com a mesma semente dão a mesma tabela e o mesmo JSON."""
    # Arrange
    prepared = _write_prepared(tmp_path / "prep", LABELS)
    _saturar(rodar, prepared, "--seed", "5")
    first = [(prepared / "saturation" / n).read_bytes()
             for n in ("saturation_chronological.csv", "saturation_summary.json")]

    # Act
    _saturar(rodar, prepared, "--seed", "5")

    # Assert
    second = [(prepared / "saturation" / n).read_bytes()
              for n in ("saturation_chronological.csv", "saturation_summary.json")]
    assert first == second


def test_main_ignores_the_uces_without_a_group_label(
    tmp_path: Path, rodar: Callable[..., int], sem_manifesto: None,
    capsys: pytest.CaptureFixture[str],
) -> None:
    # Arrange: uma UCE com o grupo em branco
    prepared = _write_prepared(tmp_path / "prep", LABELS)
    meta = pd.read_csv(prepared / "uce_meta.csv", sep=";", dtype=str)
    meta.loc[0, "grupo"] = ""
    meta.to_csv(prepared / "uce_meta.csv", sep=";", index=False)

    # Act
    _saturar(rodar, prepared)

    # Assert
    assert "(1 sem grupo, ignoradas)" in capsys.readouterr().out
    assert _chrono(prepared)["k"].tolist() == [1, 2, 3, 4, 5, 6]


def test_main_without_the_group_column_uses_the_uci_id_as_group(
    tmp_path: Path, rodar: Callable[..., int], sem_manifesto: None,
) -> None:
    # Arrange
    prepared = _write_prepared(tmp_path / "prep", LABELS, group_column=None)

    # Act
    code = _saturar(rodar, prepared)

    # Assert
    assert code == 0
    assert _chrono(prepared)["grupos"].iloc[-1] == "+".join(LABELS)


def test_main_reports_the_coverage_of_each_category_in_the_summary(
    tmp_path: Path, rodar: Callable[..., int], sem_manifesto: None,
) -> None:
    # Arrange: "fora" não tem semente no vocabulário, "comum" está em todo grupo
    prepared = _write_prepared(tmp_path / "prep", LABELS)
    path = (tmp_path / "categorias.csv")
    path.write_text("categoria;semente\nfora;sonda\nfora;suplemento\n"
                    "geral;comum\n", encoding="utf-8")

    # Act
    _saturar(rodar, prepared, "--categorias", str(path))

    # Assert
    summary = _summary(prepared)
    assert summary["cobertura_categorias_no_corpus_completo"] == {
        "fora": 0.0, "geral": 1.0}
    assert summary["categoria_totalmente_coberta_no_grupo"] == {
        "fora": None, "geral": 1}
    table = _chrono(prepared)
    assert {"cat_fora", "cat_geral"} <= set(table.columns)


def test_main_with_thematic_k_records_it_in_the_summary_and_the_figure(
    tmp_path: Path, rodar: Callable[..., int], sem_manifesto: None,
    figures: list[Figure], capsys: pytest.CaptureFixture[str],
) -> None:
    # Arrange
    prepared = _write_prepared(tmp_path / "prep", LABELS)

    # Act
    _saturar(rodar, prepared, "--thematic-k", "4")

    # Assert
    labels = _nomes_dos_marcos(figures[0])
    assert _summary(prepared)["saturacao_tematica_declarada"] == 4
    out = capsys.readouterr().out
    assert ("Saturação TEMÁTICA declarada (manual):  "
            "após 4 grupos acumulados (último: g04)") in out
    assert any("temática" in label for label in labels)


# ------------------------------------------------------- D5: ordem dos grupos


def test_main_orders_numeric_group_labels_by_number(
    tmp_path: Path, rodar: Callable[..., int], sem_manifesto: None,
) -> None:
    """RN-13 Os grupos seguem a ordem natural pelos números do rótulo."""
    # Arrange: rótulos 1 a 10, que em ordem de texto dão 1, 10, 2, 3...
    prepared = _write_prepared(tmp_path / "prep", [str(i) for i in range(1, 11)])

    # Act
    _saturar(rodar, prepared)

    # Assert
    grupos = _chrono(prepared)["grupos"].tolist()
    assert grupos[:3] == ["1", "1+2", "1+2+3"]
    assert grupos[-1] == "+".join(str(i) for i in range(1, 11))


def test_main_ordem_option_sets_the_order_of_the_groups(
    tmp_path: Path, rodar: Callable[..., int], sem_manifesto: None,
) -> None:
    """RN-13 O --ordem dá a ordem explícita dos grupos."""
    # Arrange
    prepared = _write_prepared(tmp_path / "prep", ["1", "2", "3"], per_group=6)

    # Act
    code = _saturar(rodar, prepared, "--ordem", "3,1,2")

    # Assert
    assert code == 0
    assert _chrono(prepared)["grupos"].tolist() == ["3", "3+1", "3+1+2"]


@pytest.mark.parametrize(
    ("ordem", "mensagem"),
    [
        ("3,1,1,2", "repete o rótulo: 1"),
        ("3,1,2,9", "não é grupo do corpus: 9"),
        ("3,1", "deixa de fora o grupo: 2"),
        ("3,,1,2", "rótulo vazio"),
    ],
    ids=["repetido", "desconhecido", "faltando", "vazio"],
)
def test_main_invalid_ordem_stops_with_config_error(
    tmp_path: Path, rodar: Callable[..., int], sem_manifesto: None,
    capsys: pytest.CaptureFixture[str], ordem: str, mensagem: str,
) -> None:
    # Arrange
    prepared = _write_prepared(tmp_path / "prep", ["1", "2", "3"], per_group=6)

    # Act
    code = _saturar(rodar, prepared, "--ordem", ordem)

    # Assert
    err = capsys.readouterr().err
    assert code == errors.EXIT_PIPELINE_ERROR
    assert err.startswith("ERRO: ")
    assert mensagem in err
    assert "Traceback" not in err
    assert not (prepared / "saturation").exists()


@pytest.mark.parametrize(
    ("grupos", "esperado"),
    [
        (["10", "2", "1"], ["1", "2", "10"]),
        (["G10", "G2", "G1"], ["G1", "G2", "G10"]),
        (["beta", "alfa"], ["alfa", "beta"]),
        (["1", "01"], ["01", "1"]),
    ],
    ids=["numeros", "prefixo", "sem-numero", "zero-a-esquerda"],
)
def test_ordenar_grupos_without_ordem_uses_the_natural_order(
    grupos: list[str], esperado: list[str],
) -> None:
    # Act
    result = run_saturation.ordenar_grupos(grupos)

    # Assert
    assert result == esperado


# ------------------------------------------------------ D6: saturação temática


def test_main_without_thematic_k_records_null_in_the_summary(
    tmp_path: Path, rodar: Callable[..., int], sem_manifesto: None,
) -> None:
    """RN-13 Sem --thematic-k o JSON grava null na temática declarada."""
    # Arrange
    prepared = _write_prepared(tmp_path / "prep", LABELS)

    # Act
    _saturar(rodar, prepared)

    # Assert
    assert _summary(prepared)["saturacao_tematica_declarada"] is None


def test_main_without_thematic_k_does_not_print_the_declared_line(
    tmp_path: Path, rodar: Callable[..., int], sem_manifesto: None,
    capsys: pytest.CaptureFixture[str],
) -> None:
    # Arrange
    prepared = _write_prepared(tmp_path / "prep", LABELS)

    # Act
    _saturar(rodar, prepared)

    # Assert
    assert "declarada" not in capsys.readouterr().out


def test_main_without_thematic_k_draws_no_thematic_line(
    tmp_path: Path, rodar: Callable[..., int], sem_manifesto: None,
    figures: list[Figure],
) -> None:
    # Arrange
    prepared = _write_prepared(tmp_path / "prep", LABELS)

    # Act
    _saturar(rodar, prepared)

    # Assert
    labels = _nomes_dos_marcos(figures[0])
    assert not any("temática" in label for label in labels)


def test_main_thematic_k_beyond_the_groups_stops_with_config_error(
    tmp_path: Path, rodar: Callable[..., int], sem_manifesto: None,
    capsys: pytest.CaptureFixture[str],
) -> None:
    # Arrange: seis grupos
    prepared = _write_prepared(tmp_path / "prep", LABELS)

    # Act
    code = _saturar(rodar, prepared, "--thematic-k", "7")

    # Assert
    err = capsys.readouterr().err
    assert code == errors.EXIT_PIPELINE_ERROR
    assert "--thematic-k 7 passa do número de grupos (6)" in err
    assert not (prepared / "saturation").exists()


def test_main_thematic_k_zero_stops_in_argparse(
    tmp_path: Path, rodar: Callable[..., int], sem_manifesto: None,
) -> None:
    # Arrange
    prepared = _write_prepared(tmp_path / "prep", LABELS)

    # Act / Assert
    with pytest.raises(SystemExit) as saida:
        _saturar(rodar, prepared, "--thematic-k", "0")
    assert saida.value.code == 2


# --------------------------------------------- D7: falha da CHD num passo


def _chd_que_falha_com(n_uces: int) -> Callable[..., object]:
    """``run_chd`` que levanta erro quando a matriz tem ``n_uces`` linhas."""
    original = run_saturation.run_chd

    def falho(dtm: object, *args: object, **kwargs: object) -> object:
        if dtm.shape[0] == n_uces:
            raise errors.ChdError("falha simulada")
        return original(dtm, *args, **kwargs)

    return falho


def test_saturation_breakdown_a_failed_step_breaks_the_sustained_run() -> None:
    """RN-13 O passo em que a CHD falhou quebra a sustentação estrutural."""
    # Arrange: a CHD falhou no passo 5, e o 6 fica sem valor por causa dela
    rows = _breakdown_rows(
        new=[NAN, 0.02, 0.02, 0.02, 0.02, 0.02],
        ari=[NAN, 0.90, 0.90, 0.90, NAN, NAN],
        jac=[NAN, 0.90, 0.90, 0.90, NAN, NAN])
    for row in rows:
        row["chd_erro"] = ""
    rows[4]["chd_erro"] = "falha simulada"

    # Act
    result = run_saturation.saturation_breakdown(rows)

    # Assert
    assert result["estrutural"] is None


def test_main_records_the_chd_error_of_the_failed_step(
    tmp_path: Path, rodar: Callable[..., int], sem_manifesto: None,
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    """RN-13 A falha da CHD fica em chd_erro e gera aviso no console."""
    # Arrange: 4 UCEs por grupo, e o passo 5 tem 20 UCEs
    prepared = _write_prepared(tmp_path / "prep", [f"g{i:02d}" for i in range(1, 8)])
    monkeypatch.setattr(run_saturation, "run_chd", _chd_que_falha_com(20))

    # Act
    code = _saturar(rodar, prepared)

    # Assert
    table = _chrono(prepared)
    avisos = [line for line in capsys.readouterr().out.splitlines()
              if line.startswith(">>>") and not line.startswith(">>> Saturação")]
    assert code == 0
    assert "chd_erro" in table.columns
    assert table["chd_erro"].fillna("").tolist()[:4] == [""] * 4
    assert "falha simulada" in table.loc[table["k"] == 5, "chd_erro"].item()
    assert any(re.search(r"\b5\b", line) for line in avisos)


def _rows_com_falha(n: int, falha: int) -> list[dict]:
    """``n`` passos com Rand e Jaccard 0,90, e a CHD falha no passo ``falha``.

    O passo da falha fica sem valor, e o seguinte também, porque compara com
    a partição vazia do passo que falhou.
    """
    sem_valor = {1, falha, falha + 1}
    valores = [NAN if k in sem_valor else 0.90 for k in range(1, n + 1)]
    rows = _breakdown_rows(new=[NAN] + [0.02] * (n - 1), ari=valores,
                           jac=list(valores))
    for row in rows:
        row["chd_erro"] = "falha simulada" if row["k"] == falha else ""
    return rows


@pytest.mark.parametrize(
    ("falha", "esperado"),
    [(3, 5), (8, None), (1, 3)],
    ids=["recupera-em-k-mais-2", "ultimo-passo", "primeiro-passo"],
)
def test_saturation_breakdown_after_a_failed_step(
    falha: int, esperado: int | None,
) -> None:
    """RN-13 A sustentação recomeça depois da falha, nunca no passo dela."""
    # Arrange
    rows = _rows_com_falha(8, falha)

    # Act
    result = run_saturation.saturation_breakdown(rows)

    # Assert
    assert result["estrutural"] == esperado
    assert result["combinada"] == esperado
    assert result["vocabulario"] == 2


def test_saturation_breakdown_a_failed_step_keeps_the_vocabulary_criterion() -> None:
    # Arrange: a CHD falhou no passo 3, e o vocabulário não depende dela
    rows = _breakdown_rows(
        new=[NAN, 0.02, 0.02, 0.02], ari=[NAN, 0.90, NAN, NAN],
        jac=[NAN, 0.90, NAN, NAN])
    for row in rows:
        row["chd_erro"] = ""
    rows[2]["chd_erro"] = "falha simulada"

    # Act
    result = run_saturation.saturation_breakdown(rows)

    # Assert
    assert result["vocabulario"] == 2
    assert result["chd_estabilidade"] is None
    assert result["combinada"] is None


def test_main_warns_about_chd_failures_in_the_random_orderings(
    tmp_path: Path, rodar: Callable[..., int], sem_manifesto: None,
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    # Arrange: todo passo com 20 UCEs falha, também nas ordens aleatórias
    prepared = _write_prepared(tmp_path / "prep", LABELS)
    monkeypatch.setattr(run_saturation, "run_chd", _chd_que_falha_com(20))

    # Act
    _saturar(rodar, prepared)

    # Assert
    out = capsys.readouterr().out
    assert ">>> AVISO: a CHD falhou em 1 passo(s) das 1 ordens aleatórias" in out


def test_main_records_a_svd_that_does_not_converge_as_chd_error(
    tmp_path: Path, rodar: Callable[..., int], sem_manifesto: None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Arrange: o SVD da CHD não converge no passo 5 (20 UCEs)
    prepared = _write_prepared(tmp_path / "prep", [f"g{i:02d}" for i in range(1, 8)])
    original = run_saturation.run_chd

    def svd_falho(dtm: object, *args: object, **kwargs: object) -> object:
        if dtm.shape[0] == 20:
            raise np.linalg.LinAlgError("SVD did not converge")
        return original(dtm, *args, **kwargs)

    monkeypatch.setattr(run_saturation, "run_chd", svd_falho)

    # Act
    code = _saturar(rodar, prepared)

    # Assert
    erro = _chrono(prepared).loc[lambda t: t["k"] == 5, "chd_erro"].item()
    assert code == 0
    assert erro == "LinAlgError: SVD did not converge"


def test_main_lets_an_unexpected_chd_exception_propagate(
    tmp_path: Path, rodar: Callable[..., int], sem_manifesto: None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Arrange: erro que não é falha esperada da CHD
    prepared = _write_prepared(tmp_path / "prep", LABELS)

    def quebrado(*args: object, **kwargs: object) -> object:
        raise RuntimeError("defeito no código")

    monkeypatch.setattr(run_saturation, "run_chd", quebrado)

    # Act / Assert
    with pytest.raises(RuntimeError, match="defeito no código"):
        _saturar(rodar, prepared)


# ----------------------------------------------- D8: categorias e variável


def _write_categories(tmp_path: Path, lines: list[str]) -> Path:
    path = tmp_path / "categorias.csv"
    path.write_text("categoria;semente\n" + "\n".join(lines) + "\n",
                    encoding="utf-8")
    return path


def test_main_without_categories_records_no_study_category(
    tmp_path: Path, rodar: Callable[..., int], sem_manifesto: None,
) -> None:
    """RN-13 Sem --categorias nenhuma categoria entra no JSON."""
    # Arrange
    prepared = _write_prepared(tmp_path / "prep", LABELS)

    # Act
    _saturar(rodar, prepared)

    # Assert
    summary = _summary(prepared)
    assert not CATEGORIAS_DO_ESTUDO & set(
        summary["cobertura_categorias_no_corpus_completo"])
    assert not CATEGORIAS_DO_ESTUDO & set(
        summary["categoria_totalmente_coberta_no_grupo"])


def test_main_categories_file_sets_the_categories_of_the_summary(
    tmp_path: Path, rodar: Callable[..., int], sem_manifesto: None,
) -> None:
    """RN-13 As categorias e as sementes vêm do arquivo de --categorias."""
    # Arrange: "tema_a" tem 2 das 3 sementes no vocabulário, "tema_b" tem 1 de 1
    prepared = _write_prepared(tmp_path / "prep", LABELS)
    path = _write_categories(tmp_path, [
        "tema_a;t0_0", "tema_a;t0_1", "tema_a;ausente",
        "tema_b;comum",
    ])

    # Act
    code = _saturar(rodar, prepared, "--categorias", str(path))

    # Assert
    summary = _summary(prepared)
    coverage = summary["cobertura_categorias_no_corpus_completo"]
    assert code == 0
    assert set(coverage) == {"tema_a", "tema_b"}
    assert coverage["tema_b"] == 1.0
    assert coverage["tema_a"] < 1.0


def test_main_warns_about_a_seed_missing_from_the_vocabulary(
    tmp_path: Path, rodar: Callable[..., int], sem_manifesto: None,
    capsys: pytest.CaptureFixture[str],
) -> None:
    # Arrange
    prepared = _write_prepared(tmp_path / "prep", LABELS)
    path = _write_categories(tmp_path, ["tema_a;t0_0", "tema_a;semente_fantasma"])

    # Act
    _saturar(rodar, prepared, "--categorias", str(path))

    # Assert
    avisos = [line for line in capsys.readouterr().out.splitlines()
              if ">>> AVISO" in line and "semente_fantasma" in line]
    assert len(avisos) == 1


def test_main_variavel_option_groups_by_that_column_of_the_meta(
    tmp_path: Path, rodar: Callable[..., int], sem_manifesto: None,
) -> None:
    # Arrange: a coluna "tema" junta os grupos de dois em dois
    prepared = _write_prepared(
        tmp_path / "prep", LABELS,
        extra={"tema": ["alfa", "alfa", "beta", "beta", "gama", "gama"]})

    # Act
    code = _saturar(rodar, prepared, "--variavel", "tema")

    # Assert
    assert code == 0
    assert _chrono(prepared)["grupos"].tolist() == [
        "alfa", "alfa+beta", "alfa+beta+gama"]


def test_main_warns_when_it_falls_back_to_the_uci_id(
    tmp_path: Path, rodar: Callable[..., int], sem_manifesto: None,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """RN-13 Sem a variável de grupo, o uci_id entra com aviso."""
    # Arrange
    prepared = _write_prepared(tmp_path / "prep", LABELS, group_column=None)

    # Act
    _saturar(rodar, prepared)

    # Assert
    avisos = [line for line in capsys.readouterr().out.splitlines()
              if ">>> AVISO" in line and "uci_id" in line]
    assert len(avisos) == 1


def test_main_without_categories_writes_no_coverage_column(
    tmp_path: Path, rodar: Callable[..., int], sem_manifesto: None,
) -> None:
    # Arrange
    prepared = _write_prepared(tmp_path / "prep", LABELS)

    # Act
    _saturar(rodar, prepared)

    # Assert
    summary = _summary(prepared)
    assert summary["cobertura_categorias_no_corpus_completo"] == {}
    assert summary["categoria_totalmente_coberta_no_grupo"] == {}
    assert not any(c.startswith("cat_") for c in _chrono(prepared).columns)


@pytest.mark.parametrize(
    "conteudo",
    [
        "categoria\tsemente\nTema_A\tT0_0\ntema_a\tt0_0\ntema_b\tcomum\n",
        "tema_a,t0_0\ntema_b,comum\n",
        "tema_a;\uff54\uff10_0\ntema_b;comum\nsem_semente;\n",
    ],
    ids=["tab-cabecalho-caixa", "virgula-sem-cabecalho", "nfkc-linha-incompleta"],
)
def test_load_categorias_reads_like_the_synonyms(tmp_path: Path, conteudo: str) -> None:
    # Arrange
    path = tmp_path / "categorias.csv"
    path.write_text(conteudo, encoding="utf-8")

    # Act
    result = run_saturation.load_categorias(path)

    # Assert
    assert result == {"tema_a": ["t0_0"], "tema_b": ["comum"]}


@pytest.mark.parametrize(
    ("conteudo", "mensagem"),
    [
        (b"", "nenhuma linha com categoria e semente"),
        (b"categoria;semente\n", "nenhuma linha com categoria e semente"),
        (b"{\\rtf1\\ansi tema;semente}", "RTF"),
        (b"tema;cora\xe7\xe3o\n", "UTF-8"),
    ],
    ids=["vazio", "so-cabecalho", "rtf", "latin1"],
)
def test_main_invalid_categories_file_stops_with_config_error(
    tmp_path: Path, rodar: Callable[..., int], sem_manifesto: None,
    capsys: pytest.CaptureFixture[str], conteudo: bytes, mensagem: str,
) -> None:
    # Arrange
    prepared = _write_prepared(tmp_path / "prep", LABELS)
    path = tmp_path / "categorias.csv"
    path.write_bytes(conteudo)

    # Act
    code = _saturar(rodar, prepared, "--categorias", str(path))

    # Assert
    err = capsys.readouterr().err
    assert code == errors.EXIT_PIPELINE_ERROR
    assert err.startswith("ERRO: ")
    assert mensagem in err


def test_main_warns_about_a_seed_below_min_freq(
    tmp_path: Path, rodar: Callable[..., int], sem_manifesto: None,
    capsys: pytest.CaptureFixture[str],
) -> None:
    # Arrange: "rara" está em 2 UCEs da matriz, abaixo do --min-freq 3
    prepared = _write_prepared(tmp_path / "prep", LABELS)
    dtm = pd.read_csv(prepared / "dtm.csv", sep=";")
    dtm["rara"] = [1, 1] + [0] * (len(dtm) - 2)
    dtm.to_csv(prepared / "dtm.csv", sep=";", index=False)
    path = _write_categories(tmp_path, ["tema;rara", "tema;t0_0", "tema;fantasma"])

    # Act
    rodar(run_saturation, "--prepared", str(prepared), "--runs", "1",
          "--categorias", str(path))

    # Assert
    avisos = [line for line in capsys.readouterr().out.splitlines()
              if line.startswith(">>> AVISO: sementes")]
    assert len(avisos) == 1
    assert "fora da matriz: tema: fantasma" in avisos[0]
    assert "abaixo de --min-freq 3: tema: rara" in avisos[0]
    coverage = _summary(prepared)["cobertura_categorias_no_corpus_completo"]
    assert coverage == {"tema": 0.33}


@pytest.mark.parametrize("com_categorias", [False, True], ids=["sem", "com"])
def test_main_without_a_valid_group_stops_with_config_error(
    tmp_path: Path, rodar: Callable[..., int], sem_manifesto: None,
    capsys: pytest.CaptureFixture[str], com_categorias: bool,
) -> None:
    # Arrange: a coluna tema existe, mas todo rótulo é "?"
    prepared = _write_prepared(
        tmp_path / "prep", LABELS, extra={"tema": ["?"] * len(LABELS)})
    extra = []
    if com_categorias:
        extra = ["--categorias", str(_write_categories(tmp_path, ["tema_a;t0_0"]))]

    # Act
    code = _saturar(rodar, prepared, "--variavel", "tema", *extra)

    # Assert
    err = capsys.readouterr().err
    assert code == errors.EXIT_PIPELINE_ERROR
    assert "nenhum grupo válido na variável 'tema'" in err
    assert "Traceback" not in err
    assert not (prepared / "saturation").exists()


def test_main_warns_when_the_chosen_variable_is_missing(
    tmp_path: Path, rodar: Callable[..., int], sem_manifesto: None,
    capsys: pytest.CaptureFixture[str],
) -> None:
    # Arrange
    prepared = _write_prepared(tmp_path / "prep", LABELS)

    # Act
    code = _saturar(rodar, prepared, "--variavel", "turma")

    # Assert
    avisos = [line for line in capsys.readouterr().out.splitlines()
              if ">>> AVISO" in line and "'turma'" in line and "uci_id" in line]
    assert code == 0
    assert len(avisos) == 1
    assert _chrono(prepared)["grupos"].iloc[-1] == "+".join(LABELS)


# ----------------------------------------------- D9: nomes da saturação


def _breakdown_falso(rows: list[dict]) -> dict[str, int | None]:
    """Critérios fixos: estrutural no passo 5 e combinada no passo 6."""
    return {"vocabulario": 3, "chd_estabilidade": 4, "formas_caracteristicas": 5,
            "estrutural": 5, "combinada": 6}


def test_main_summary_names_the_structural_and_the_combined_saturation(
    tmp_path: Path, rodar: Callable[..., int], sem_manifesto: None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """RN-13 O JSON grava a saturação estrutural e a combinada pelo nome."""
    # Arrange
    prepared = _write_prepared(tmp_path / "prep", LABELS)
    monkeypatch.setattr(run_saturation, "saturation_breakdown", _breakdown_falso)

    # Act
    _saturar(rodar, prepared)

    # Assert
    summary = _summary(prepared)
    assert summary.get("saturacao_estrutural") == 5
    assert summary.get("saturacao_combinada") == 6
    assert "saturacao_lexical_cronologica" not in summary


def test_main_figure_labels_the_structural_line_as_structural(
    tmp_path: Path, rodar: Callable[..., int], sem_manifesto: None,
    monkeypatch: pytest.MonkeyPatch, figures: list[Figure],
) -> None:
    # Arrange
    prepared = _write_prepared(tmp_path / "prep", LABELS)
    monkeypatch.setattr(run_saturation, "saturation_breakdown", _breakdown_falso)

    # Act
    _saturar(rodar, prepared)

    # Assert
    labels = _nomes_dos_marcos(figures[0])
    assert any("saturação estrutural" in label for label in labels)
    assert not any("saturação lexical" in label for label in labels)


def test_main_console_says_how_many_groups_were_accumulated_and_the_last_one(
    tmp_path: Path, rodar: Callable[..., int], sem_manifesto: None,
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    """RN-13 O console diz quantos grupos foram acumulados e o último."""
    # Arrange
    prepared = _write_prepared(tmp_path / "prep", LABELS)
    monkeypatch.setattr(run_saturation, "saturation_breakdown", _breakdown_falso)

    # Act
    _saturar(rodar, prepared)

    # Assert
    out = capsys.readouterr().out
    assert "após 5 grupos acumulados (último: g05)" in out
    assert "após 6 grupos acumulados (último: g06)" in out


def test_main_figure_labels_the_combined_line_when_there_is_no_structural(
    tmp_path: Path, rodar: Callable[..., int], sem_manifesto: None,
    monkeypatch: pytest.MonkeyPatch, figures: list[Figure],
) -> None:
    # Arrange: só a combinada foi atingida
    prepared = _write_prepared(tmp_path / "prep", LABELS)
    monkeypatch.setattr(
        run_saturation, "saturation_breakdown",
        lambda rows: {**_breakdown_falso(rows), "estrutural": None})

    # Act
    _saturar(rodar, prepared)

    # Assert
    labels = _nomes_dos_marcos(figures[0])
    assert "saturação combinada (6 grupos acumulados)" in labels
    assert not any("saturação estrutural" in label for label in labels)


@pytest.mark.parametrize(
    ("k", "esperado"),
    [
        (None, "não atingida"),
        (1, "após 1 grupo acumulado (último: 3)"),
        (3, "após 3 grupos acumulados (último: 2)"),
    ],
    ids=["nao-atingida", "singular", "plural"],
)
def test_descrever_passo_names_the_accumulated_groups_and_the_last_one(
    k: int | None, esperado: str,
) -> None:
    # Act
    result = run_saturation.descrever_passo(k, ["3", "1", "2"])

    # Assert
    assert result == esperado


# ------------------------------- UCE sem valor na variável de grupo (RN-13)


def _trocar_valor(
    prepared: Path, grupos: list[str], valor: str, coluna: str = "grupo",
) -> None:
    """Grava ``valor`` na coluna do ``uce_meta.csv`` das UCEs dos ``grupos``."""
    path = prepared / "uce_meta.csv"
    meta = pd.read_csv(path, sep=";", dtype=str, keep_default_na=False)
    meta.loc[meta["uci_id"].isin(grupos), coluna] = valor
    meta.to_csv(path, sep=";", index=False, encoding="utf-8")


def _avisos_sem_valor(out: str) -> list[str]:
    """Linhas ``>>> AVISO`` do console que falam de UCE sem valor."""
    return [line for line in out.splitlines()
            if line.startswith(">>> AVISO") and "sem valor" in line]


@pytest.mark.parametrize(
    "valor", ["", "   ", "NA", "null", "None", "nan"],
    ids=["vazio", "espaco", "NA", "null", "None", "nan"],
)
def test_main_leaves_the_uces_without_value_out_of_the_curve(
    tmp_path: Path, rodar: Callable[..., int], sem_manifesto: None,
    capsys: pytest.CaptureFixture[str], valor: str,
) -> None:
    """RN-13 A UCE sem valor na variável sai da curva, sem grupo "sem valor"."""
    # Arrange: os documentos g02 e g05 ficam sem valor no grupo
    prepared = _write_prepared(tmp_path / "prep", LABELS)
    _trocar_valor(prepared, ["g02", "g05"], valor)

    # Act
    code = _saturar(rodar, prepared)

    # Assert
    restantes = ["g01", "g03", "g04", "g06"]
    assert code == 0
    assert _summary(prepared)["ordem_dos_grupos"] == restantes
    assert _chrono(prepared)["grupos"].iloc[-1] == "+".join(restantes)


@pytest.mark.parametrize(
    "valor", ["", "   ", "NA", "nan"], ids=["vazio", "espaco", "NA", "nan"],
)
def test_main_warns_with_the_count_of_uces_without_value(
    tmp_path: Path, rodar: Callable[..., int], sem_manifesto: None,
    capsys: pytest.CaptureFixture[str], valor: str,
) -> None:
    """RN-13 O aviso traz a contagem e o nome da variável, sem valor."""
    # Arrange: 2 documentos de 4 UCEs sem valor, em 24 UCEs
    prepared = _write_prepared(tmp_path / "prep", LABELS)
    _trocar_valor(prepared, ["g02", "g05"], valor)

    # Act
    _saturar(rodar, prepared)

    # Assert
    avisos = _avisos_sem_valor(capsys.readouterr().out)
    assert len(avisos) == 1
    assert "8 de 24 UCEs sem valor em grupo" in avisos[0]
    assert not any(label in avisos[0] for label in LABELS)


def test_main_records_the_count_of_uces_without_value_in_the_summary(
    tmp_path: Path, rodar: Callable[..., int], sem_manifesto: None,
) -> None:
    """RN-13 O JSON grava a contagem em uces_sem_valor, como a AFC (RN-05)."""
    # Arrange
    prepared = _write_prepared(tmp_path / "prep", LABELS)
    _trocar_valor(prepared, ["g02", "g05"], "")

    # Act
    _saturar(rodar, prepared)

    # Assert
    assert _summary(prepared)["uces_sem_valor"] == 8


def test_main_without_uces_without_value_has_no_warning_and_records_zero(
    tmp_path: Path, rodar: Callable[..., int], sem_manifesto: None,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """RN-13 Sem UCE sem valor, não há aviso e o JSON grava zero, como a AFC."""
    # Arrange
    prepared = _write_prepared(tmp_path / "prep", LABELS)

    # Act
    _saturar(rodar, prepared)

    # Assert
    assert _avisos_sem_valor(capsys.readouterr().out) == []
    assert _summary(prepared)["uces_sem_valor"] == 0


@pytest.mark.parametrize("valor", ["none", "NONE", "Nan", "NAN", "nOnE"])
def test_main_keeps_a_label_that_pandas_does_not_read_as_na(
    tmp_path: Path, rodar: Callable[..., int], sem_manifesto: None,
    valor: str,
) -> None:
    """RN-13 Só conta como sem valor o que a regra da AFC (RN-05) conta."""
    # Arrange
    prepared = _write_prepared(tmp_path / "prep", LABELS)
    _trocar_valor(prepared, ["g06"], valor)

    # Act
    _saturar(rodar, prepared)

    # Assert
    assert valor in _summary(prepared)["ordem_dos_grupos"]
    assert _summary(prepared)["uces_sem_valor"] == 0


def test_main_keeps_the_spaces_around_a_label(
    tmp_path: Path, rodar: Callable[..., int], sem_manifesto: None,
) -> None:
    """RN-13 O rótulo com espaço em volta é grupo e não é aparado."""
    # Arrange
    prepared = _write_prepared(tmp_path / "prep", LABELS)
    _trocar_valor(prepared, ["g06"], " g06 ")

    # Act
    _saturar(rodar, prepared)

    # Assert
    ordem = _summary(prepared)["ordem_dos_grupos"]
    assert " g06 " in ordem
    assert "g06" not in ordem


def test_main_uce_outside_the_meta_is_ignored_without_the_warning(
    tmp_path: Path, rodar: Callable[..., int], sem_manifesto: None,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """RN-13 A UCE fora do uce_meta.csv segue ignorada, fora da contagem."""
    # Arrange: as UCEs de g06 somem do uce_meta.csv
    prepared = _write_prepared(tmp_path / "prep", LABELS)
    path = prepared / "uce_meta.csv"
    meta = pd.read_csv(path, sep=";", dtype=str)
    meta[meta["uci_id"] != "g06"].to_csv(path, sep=";", index=False)

    # Act
    _saturar(rodar, prepared)

    # Assert
    out = capsys.readouterr().out
    assert "(4 sem grupo, ignoradas)" in out
    assert _avisos_sem_valor(out) == []
    assert _summary(prepared)["ordem_dos_grupos"] == LABELS[:5]


@pytest.mark.parametrize("valor", ["", "   ", "NA"], ids=["vazio", "espaco", "NA"])
def test_main_variable_without_any_value_stops_with_config_error(
    tmp_path: Path, rodar: Callable[..., int], sem_manifesto: None,
    capsys: pytest.CaptureFixture[str], valor: str,
) -> None:
    """RN-13 Sem nenhum valor, a etapa para com código 2 e sem traceback."""
    # Arrange
    prepared = _write_prepared(tmp_path / "prep", LABELS)
    _trocar_valor(prepared, LABELS, valor)

    # Act
    code = _saturar(rodar, prepared)

    # Assert
    err = capsys.readouterr().err
    assert code == errors.EXIT_PIPELINE_ERROR
    assert "nenhum grupo válido na variável 'grupo'" in err
    assert "(todas as UCEs estão sem valor ou com o rótulo ?)" in err
    assert "Traceback" not in err
    assert not (prepared / "saturation").exists()


def test_main_literal_question_mark_stays_out_without_the_warning(
    tmp_path: Path, rodar: Callable[..., int], sem_manifesto: None,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """RN-13 O rótulo ? do uce_meta.csv segue fora da curva, sem o aviso."""
    # Arrange
    prepared = _write_prepared(tmp_path / "prep", LABELS)
    _trocar_valor(prepared, ["g06"], "?")

    # Act
    _saturar(rodar, prepared)

    # Assert
    out = capsys.readouterr().out
    assert "(4 sem grupo, ignoradas)" in out
    assert _avisos_sem_valor(out) == []
    assert _summary(prepared)["ordem_dos_grupos"] == LABELS[:5]
    assert _summary(prepared)["uces_sem_valor"] == 0


def test_main_fallback_to_the_uci_id_counts_no_uce_without_value(
    tmp_path: Path, rodar: Callable[..., int], sem_manifesto: None,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """RN-13 No uci_id, a variável pedida sem valor não tira UCE da curva."""
    # Arrange: a coluna tema existe vazia, e a variável pedida não existe
    prepared = _write_prepared(
        tmp_path / "prep", LABELS, group_column=None,
        extra={"tema": [""] * len(LABELS)})

    # Act
    code = _saturar(rodar, prepared, "--variavel", "turma")

    # Assert
    out = capsys.readouterr().out
    assert code == 0
    assert _avisos_sem_valor(out) == []
    assert _summary(prepared)["ordem_dos_grupos"] == LABELS
    assert _summary(prepared)["uces_sem_valor"] == 0


def test_main_without_a_prepared_folder_stops_before_writing(
    rodar: Callable[..., int], tmp_path: Path, capsys: pytest.CaptureFixture[str],
) -> None:
    """RNF-08 pasta inexistente para com ERRO: e código 2, e não é criada."""
    # Arrange
    prepared = tmp_path / "nao_existe"

    # Act
    code = rodar(run_saturation, "--prepared", str(prepared))

    # Assert
    err = capsys.readouterr().err
    assert code == 2
    assert err.startswith("ERRO: ")
    assert "prepared.json" in err
    assert not prepared.exists()


# ------------------------------------------- CHD que não divide o corpus


def test_step_state_with_one_class_records_the_reason() -> None:
    """RN-13 CHD com 1 classe não é estrutura: o passo sai sem partição."""
    # Arrange: 12 UCEs iguais, que a CHD não divide
    matrix = np.ones((12, 3), dtype=int)
    ids = np.array([f"u{i}" for i in range(12)])
    groups = np.array(["g1"] * 12)

    # Act
    vocab, assign, charset, erro = run_saturation.step_state(
        matrix, np.array(["a", "b", "c"]), ids, groups, ["g1"], 1, 3, 10)

    # Assert
    assert vocab == {"a", "b", "c"}
    assert assign == {} and charset == set()
    assert "não dividiu" in erro


def test_metrics_with_undivided_chd_never_claim_saturation() -> None:
    """RN-13 Sem classes em nenhum passo, só o vocabulário pode saturar."""
    # Arrange: 4 grupos de 12 UCEs iguais
    matrix = np.ones((48, 3), dtype=int)
    ids = np.array([f"u{i}" for i in range(48)])
    order = ["g1", "g2", "g3", "g4"]
    groups = np.repeat(np.array(order), 12)

    # Act
    rows = run_saturation.metrics_for_ordering(
        matrix, np.array(["a", "b", "c"]), ids, groups, order, 1, 3, 10)
    result = run_saturation.saturation_breakdown(rows)

    # Assert
    assert all(np.isnan(r["chd_ari"]) for r in rows)
    assert all(r["chd_erro"] for r in rows)
    assert result == {"vocabulario": 2, "chd_estabilidade": None,
                      "formas_caracteristicas": None, "estrutural": None,
                      "combinada": None}


def test_metrics_with_empty_vocabulary_have_no_new_ratio() -> None:
    """RN-13 Vocabulário vazio não é vocabulário saturado."""
    # Arrange
    matrix = np.ones((24, 2), dtype=int)
    ids = np.array([f"u{i}" for i in range(24)])
    groups = np.repeat(np.array(["g1", "g2"]), 12)

    # Act
    rows = run_saturation.metrics_for_ordering(
        matrix, np.array(["a", "b"]), ids, groups, ["g1", "g2"], 9999, 3, 10)

    # Assert
    assert np.isnan(rows[1]["new_ratio"])
    assert run_saturation.saturation_breakdown(rows)["vocabulario"] is None


@pytest.mark.parametrize("ausente", ["new_ratio", "chd_ari", "char_jaccard"])
def test_saturation_breakdown_combined_needs_the_three_criteria(ausente: str) -> None:
    """RN-13 Critério sem valor em nenhum passo deixa a combinada não atingida."""
    # Arrange
    rows = _breakdown_rows(new=[NAN, 0.02, 0.02], ari=[NAN, 0.90, 0.90],
                           jac=[NAN, 0.90, 0.90])
    for row in rows:
        row[ausente] = NAN

    # Act / Assert
    assert run_saturation.saturation_breakdown(rows)["combinada"] is None


def test_saturation_breakdown_combined_is_never_before_the_structural() -> None:
    """RN-13 O Jaccard só tem valor no passo 4, e a combinada espera por ele."""
    # Arrange
    rows = _breakdown_rows(new=[NAN, 0.02, 0.02, 0.02], ari=[NAN, 0.90, 0.90, 0.90],
                           jac=[NAN, NAN, NAN, 0.90])

    # Act
    result = run_saturation.saturation_breakdown(rows)

    # Assert
    assert result["estrutural"] == 4
    assert result["combinada"] == 4


# ------------------------------------------- faixa dos números e grupo com vírgula


@pytest.mark.parametrize(("opcao", "valor"), [
    ("--n-classes", "1"), ("--n-classes", "-3"), ("--min-freq", "0"),
    ("--min-freq", "-1"), ("--topn", "0"), ("--topn", "-5"), ("--runs", "-5"),
    ("--runs", "x"),
])
def test_main_refuses_number_out_of_range(
    rodar: Callable[..., int], tmp_path: Path, capsys: pytest.CaptureFixture[str],
    opcao: str, valor: str,
) -> None:
    """RNF-08 Número fora da faixa para no argparse, com o nome da opção."""
    # Act
    with pytest.raises(SystemExit) as saida:
        rodar(run_saturation, "--prepared", str(tmp_path), f"{opcao}={valor}")

    # Assert
    assert saida.value.code == 2
    assert opcao in capsys.readouterr().err


def test_ordenar_grupos_accepts_a_quoted_label_with_comma() -> None:
    """RN-13 Entre aspas, a vírgula faz parte do nome do grupo."""
    # Arrange
    grupos = ["Pronto-socorro, noite", "UTI", 'Sala "B"']

    # Act
    ordem = run_saturation.ordenar_grupos(
        grupos, 'UTI, "Pronto-socorro, noite", Sala "B"')

    # Assert
    assert ordem == ["UTI", "Pronto-socorro, noite", 'Sala "B"']


def test_ordenar_grupos_without_quotes_explains_the_comma() -> None:
    """RN-13 O erro diz que o grupo com vírgula no nome vai entre aspas."""
    with pytest.raises(errors.ConfigError, match="entre aspas"):
        run_saturation.ordenar_grupos(["Pronto, noite", "UTI"], "UTI,Pronto, noite")


def test_main_prints_the_median_with_one_decimal(
    tmp_path: Path, rodar: Callable[..., int], sem_manifesto: None,
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    """RN-13 O console e o json dizem a mesma mediana."""
    # Arrange: duas ordens aleatórias, saturadas nos passos 2 e 3
    prepared = _write_prepared(tmp_path / "prep", LABELS)
    pontos = iter([2, 2, 3])
    original = run_saturation.saturation_breakdown
    monkeypatch.setattr(run_saturation, "saturation_breakdown",
                        lambda rows: {**original(rows), "estrutural": next(pontos)})

    # Act
    code = rodar(run_saturation, "--prepared", str(prepared), "--runs", "2")

    # Assert
    assert code == 0
    assert "mediana de 2.5 grupos acumulados" in capsys.readouterr().out


def test_main_figure_has_integer_steps_and_the_legend_outside(
    tmp_path: Path, rodar: Callable[..., int], sem_manifesto: None,
    monkeypatch: pytest.MonkeyPatch, figures: list[Figure],
) -> None:
    """RN-13 O eixo só tem número inteiro de grupos, e a legenda não cobre ponto."""
    # Arrange
    monkeypatch.setattr(run_saturation, "saturation_breakdown", lambda rows: dict.fromkeys(_breakdown_falso(rows), 2))
    prepared = _write_prepared(tmp_path / "prep", ["1", "2", "3"], per_group=6)

    # Act
    _saturar(rodar, prepared)

    # Assert
    fig = figures[0]
    fig.canvas.draw()
    legenda = fig.legends[0]
    assert all(float(t).is_integer() for t in fig.axes[-1].get_xticks())
    assert not any(t.get_parse_math() for t in legenda.get_texts())
    assert legenda.get_window_extent().y0 > fig.axes[0].get_window_extent().y1


def test_plot_names_the_threshold_of_each_measure(
    tmp_path: Path, figures: list[Figure],
) -> None:
    """RN-13 Um painel por medida, com o limiar escrito, e passo sem valor."""
    # Arrange
    rows = [{"k": k, "new_ratio": None if k == 1 else 0.3 / k,
             "chd_ari": None if k < 3 else 0.9, "char_jaccard": None}
            for k in range(1, 6)]

    # Act
    run_saturation.plot(rows, {"estrutural": None, "combinada": None}, None,
                        tmp_path / "s.png")

    # Assert
    textos = [ax.texts[0].get_text() for ax in figures[0].axes]
    assert textos == ["satura abaixo de 0,05", "satura a partir de 0,80",
                      "satura a partir de 0,80"]
    assert not figures[0].legends


def test_main_records_its_warnings_in_the_manifest_without_labels(
    tmp_path: Path, rodar: Callable[..., int], monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """RNF-06 Os avisos vão ao manifesto, sem nome de grupo e sem semente."""
    # Arrange: uma UCE sem valor, uma semente de fora e a CHD que falha no passo 5
    prepared = _write_prepared(tmp_path / "prep", [f"g{i:02d}" for i in range(1, 8)])
    meta = pd.read_csv(prepared / "uce_meta.csv", sep=";", dtype=str)
    meta.loc[len(meta) - 1, "grupo"] = ""
    meta.to_csv(prepared / "uce_meta.csv", sep=";", index=False)
    path = _write_categories(tmp_path, ["tema;fantasma"])
    monkeypatch.setattr(run_saturation, "run_chd", _chd_que_falha_com(20))
    options: dict = {}

    def registrar(*args: object, **kwargs: object) -> tuple[int, list[str]]:
        options.update(kwargs)
        return 0, []

    monkeypatch.setattr(run_saturation.manifesto, "registrar_etapa_cli", registrar)

    # Act
    code = _saturar(rodar, prepared, "--categorias", str(path))

    # Assert
    warnings = options["avisos_da_etapa"]
    printed = [line for line in capsys.readouterr().out.splitlines()
               if line.startswith(">>> AVISO: ")]
    assert code == 0
    assert len(warnings) == len(printed) == 4
    for part, warning in zip(("UCEs sem valor em grupo", "1 semente", "no passo 5",
                              "ordens aleatórias"), warnings):
        assert part in warning
    assert not any("g0" in w or "fantasma" in w for w in warnings)
    assert not any("g0" in line for line in printed)


# ------------------------------------------------------ o que a figura diz


def _passos(*novas: float | None) -> list[dict]:
    return [{"k": k, "new_ratio": valor, "chd_ari": valor, "char_jaccard": valor}
            for k, valor in enumerate(novas, 1)]


def _texto_da_figura(fig: Figure) -> str:
    return " ".join(fig.get_supxlabel().split())


@pytest.mark.parametrize(("k_sat", "ressalva"), [(3, True), (2, False), (None, False)])
def test_plot_warns_when_only_the_last_step_reaches_the_threshold(
    tmp_path: Path, figures: list[Figure], k_sat: int | None, ressalva: bool,
) -> None:
    """RN-13 No último grupo não há passo seguinte que confirme a saturação."""
    # Act
    run_saturation.plot(_passos(None, 0.3, 0.1),
                        {"estrutural": k_sat, "combinada": k_sat}, None,
                        tmp_path / "s.png")

    # Assert
    nota = _texto_da_figura(figures[0])
    assert ("último grupo, sem passo seguinte que a confirme" in nota) is ressalva


def test_plot_names_and_explains_the_measures(
    tmp_path: Path, figures: list[Figure],
) -> None:
    """RN-13 O nome da medida é o da conta, e a nota diz o que ela mede."""
    # Act
    run_saturation.plot(_passos(None, 0.3), {"estrutural": None, "combinada": None},
                        None, tmp_path / "s.png")

    # Assert
    assert [ax.get_title(loc="left") for ax in figures[0].axes] == [
        "Palavras novas (proporção)", "Estabilidade das classes (Rand ajustado)",
        "Palavras características em comum (Jaccard)"]
    nota = _texto_da_figura(figures[0])
    assert "Rand ajustado:" in nota and "Jaccard:" in nota


def test_main_with_one_group_writes_no_figure_and_warns(
    tmp_path: Path, rodar: Callable[..., int], capsys: pytest.CaptureFixture[str],
) -> None:
    """RN-13 Com um grupo só não há passo a comparar, e a figura antiga sai."""
    # Arrange
    prepared = _write_prepared(tmp_path / "prep", ["g01"], per_group=12)
    antiga = prepared / "saturation" / "saturation_curve.png"
    antiga.parent.mkdir()
    antiga.write_bytes(b"velha")

    # Act
    code = _saturar(rodar, prepared)

    # Assert
    assert code == 0
    assert not antiga.exists()
    assert (prepared / "saturation" / "saturation_chronological.csv").is_file()
    avisos = [li for li in capsys.readouterr().out.splitlines()
              if li.startswith(">>> AVISO: ") and "saturation_curve.png" in li]
    assert len(avisos) == 1
