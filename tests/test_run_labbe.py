# Requisitos: RN-09
"""Testes da etapa de Labbé (run_labbe.py), que roda em Python, sem o R.

O ``prepared`` dos testes é sintético e mínimo: a matriz de ocorrências
(``dtm_contagens.csv``) e a binária (``dtm.csv``) de UCEs com duas formas e um
``uce_meta`` com a variável ``grupo``. Não usa dicionário nem Rscripts.
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

import run_labbe
from labiialex_pipeline.labbe import distancia_labbe
from labiialex_pipeline.matrix import NOME_DTM, NOME_DTM_CONTAGENS

#: Ocorrências de três grupos: grupo_a = [2, 0], grupo_b = [0, 3], grupo_c = [1, 1].
DTM_CSV = "uce_id;forma_a;forma_b\n1;2;0\n2;0;3\n3;1;1\n"
#: Presença das mesmas UCEs, como o dtm.csv da preparação.
DTM_BINARIA_CSV = "uce_id;forma_a;forma_b\n1;1;0\n2;0;1\n3;1;1\n"
META_CSV = "uce_id;uci_id;grupo\n1;1;grupo_a\n2;2;grupo_b\n3;3;grupo_c\n"
#: Um grupo só: não há par para a distância.
META_UM_GRUPO_CSV = "uce_id;uci_id;grupo\n1;1;grupo_a\n2;2;grupo_a\n3;3;grupo_a\n"
#: Sem variável de grupo no metadata.
META_SEM_GRUPO_CSV = "uce_id;uci_id\n1;1\n2;2\n3;3\n"
#: grupo_a = [2, 3] e grupo_z = [0, 0]: um grupo sem nenhuma ocorrência.
DTM_TOTAL_ZERO_CSV = "uce_id;forma_a;forma_b\n1;2;0\n2;0;3\n3;0;0\n"
META_TOTAL_ZERO_CSV = "uce_id;uci_id;grupo\n1;1;grupo_a\n2;2;grupo_a\n3;3;grupo_z\n"


def _write_prepared(
    folder: Path, meta_csv: str = META_CSV, com_contagens: bool = True,
) -> Path:
    """Grava as matrizes e o ``uce_meta.csv`` sintéticos numa pasta nova.

    Args:
        folder: pasta a criar.
        meta_csv: conteúdo do ``uce_meta.csv``.
        com_contagens: se False, grava só o ``dtm.csv`` com as ocorrências,
            como uma preparação anterior ao ``dtm_contagens.csv``.

    Returns:
        A pasta criada.
    """
    folder.mkdir()
    if com_contagens:
        (folder / NOME_DTM_CONTAGENS).write_text(DTM_CSV, encoding="utf-8")
        (folder / NOME_DTM).write_text(DTM_BINARIA_CSV, encoding="utf-8")
    else:
        (folder / NOME_DTM).write_text(DTM_CSV, encoding="utf-8")
    (folder / "uce_meta.csv").write_text(meta_csv, encoding="utf-8")
    return folder


def _run_main(monkeypatch: pytest.MonkeyPatch, prepared: Path) -> int:
    """Roda ``run_labbe.main()`` com ``--prepared`` apontando para a pasta."""
    monkeypatch.setattr(sys, "argv", ["run_labbe.py", "--prepared", str(prepared)])
    return run_labbe.main()


def test_main_calcula_a_distancia_sem_rscripts(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    """Sem R e sem Rscripts, a etapa grava a matriz, o heatmap e o dendrograma."""
    # Arrange
    prepared = _write_prepared(tmp_path / "prepared")

    # Act
    code = _run_main(monkeypatch, prepared)

    # Assert
    out_dir = prepared / "labbe"
    assert code == 0
    assert (out_dir / "labbe_distance.csv").is_file()
    assert (out_dir / "labbe_heatmap.png").is_file()
    assert (out_dir / "labbe_clusters.png").is_file()


def test_main_grava_a_matriz_do_modulo_python(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    """O CSV (separador ``;``) traz a matriz de ``distancia_labbe`` da tabela.

    grupo_a = [2, 0] e grupo_b = [0, 3] não têm forma comum: o par vale 1,0
    (numerador 2 + 2, denominador 2 + 2).
    """
    # Arrange
    prepared = _write_prepared(tmp_path / "prepared")
    tabela = run_labbe.aggregate_form_by_group(prepared, "grupo")

    # Act
    _run_main(monkeypatch, prepared)
    gravada = pd.read_csv(prepared / "labbe" / "labbe_distance.csv", sep=";",
                          index_col=0, encoding="utf-8",
                          float_precision="round_trip")

    # Assert
    esperada = distancia_labbe(tabela)
    assert list(gravada.columns) == ["grupo_a", "grupo_b", "grupo_c"]
    assert np.array_equal(gravada.to_numpy(), esperada.to_numpy())
    assert gravada.loc["grupo_b", "grupo_a"] == 1.0


def test_main_grava_a_tabela_forma_por_grupo(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    """A tabela forma x grupo usada no cálculo fica em ``_labbe_table.csv``."""
    # Arrange
    prepared = _write_prepared(tmp_path / "prepared")

    # Act
    _run_main(monkeypatch, prepared)
    tabela = pd.read_csv(prepared / "labbe" / "_labbe_table.csv", sep=";",
                         index_col=0, encoding="utf-8")

    # Assert
    assert tabela.loc["forma_a"].tolist() == [2, 0, 1]
    assert tabela.loc["forma_b"].tolist() == [0, 3, 1]


def test_main_com_um_grupo_so_pula_com_aviso(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Com um grupo só não há par: a etapa é pulada com aviso e código 0."""
    # Arrange
    prepared = _write_prepared(tmp_path / "prepared", META_UM_GRUPO_CSV)

    # Act
    code = _run_main(monkeypatch, prepared)

    # Assert
    saida = capsys.readouterr().out
    assert code == 0
    assert "[pulado]" in saida
    assert "grupo_a" in saida
    assert not (prepared / "labbe" / "labbe_distance.csv").exists()


def test_main_com_grupo_de_total_zero_falha_com_codigo_3(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Um grupo sem nenhuma ocorrência não pode ser reescalado: código 3."""
    # Arrange
    folder = tmp_path / "prepared"
    folder.mkdir()
    (folder / "dtm.csv").write_text(DTM_TOTAL_ZERO_CSV, encoding="utf-8")
    (folder / "uce_meta.csv").write_text(META_TOTAL_ZERO_CSV, encoding="utf-8")

    # Act
    code = _run_main(monkeypatch, folder)

    # Assert
    assert code == 3
    assert "Falha ao calcular a distância de Labbé" in capsys.readouterr().out
    assert not (folder / "labbe" / "labbe_distance.csv").exists()


def test_main_sem_variavel_de_grupo_pula_com_aviso(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Sem variável de grupo no metadata, a etapa é pulada com aviso e código 0."""
    # Arrange
    prepared = _write_prepared(tmp_path / "prepared", META_SEM_GRUPO_CSV)

    # Act
    code = _run_main(monkeypatch, prepared)

    # Assert
    assert code == 0
    assert "[pulado]" in capsys.readouterr().out


# --------------------------------------------- ocorrências e preparação antiga

#: Presença por UCE diferente das ocorrências: uma UCE repete a forma.
DTM_REPETIDA_CSV = "uce_id;forma_a;forma_b\n1;5;1\n2;1;4\n3;2;2\n"
DTM_REPETIDA_BINARIA_CSV = "uce_id;forma_a;forma_b\n1;1;1\n2;1;1\n3;1;1\n"
#: Marcador do aviso da preparação antiga.
TRECHO_AVISO_ANTIGA = "não tem o dtm_contagens.csv"
#: Marcador do aviso de condições de uso.
TRECHO_AVISO_TAMANHO = "Labbé e Labbé 2003"


def _write_repetida(folder: Path) -> Path:
    """Pasta com ocorrências repetidas na mesma UCE e a binária correspondente."""
    folder.mkdir()
    (folder / NOME_DTM_CONTAGENS).write_text(DTM_REPETIDA_CSV, encoding="utf-8")
    (folder / NOME_DTM).write_text(DTM_REPETIDA_BINARIA_CSV, encoding="utf-8")
    (folder / "uce_meta.csv").write_text(META_CSV, encoding="utf-8")
    return folder


def test_aggregate_form_by_group_usa_o_dtm_contagens(tmp_path: Path) -> None:
    """RN-09 A tabela forma x grupo soma o dtm_contagens.csv, não a binária."""
    # Arrange
    prepared = _write_repetida(tmp_path / "prepared")

    # Act
    tabela = run_labbe.aggregate_form_by_group(prepared, "grupo")

    # Assert
    assert tabela.loc["forma_a"].tolist() == [5, 1, 2]
    assert tabela.loc["forma_b"].tolist() == [1, 4, 2]


def test_aggregate_form_by_group_aceita_a_matriz_escolhida(tmp_path: Path) -> None:
    """Com ``matriz`` apontando para a binária, a tabela conta UCEs."""
    # Arrange
    prepared = _write_repetida(tmp_path / "prepared")

    # Act
    tabela = run_labbe.aggregate_form_by_group(
        prepared, "grupo", prepared / NOME_DTM)

    # Assert
    assert tabela.to_numpy().tolist() == [[1, 1, 1], [1, 1, 1]]


def test_escolher_matriz_prefere_as_contagens(tmp_path: Path) -> None:
    """RN-09 Com as duas matrizes na pasta, vale a de ocorrências."""
    # Arrange
    prepared = _write_repetida(tmp_path / "prepared")

    # Act
    caminho, ocorrencias = run_labbe.escolher_matriz(prepared)

    # Assert
    assert caminho == prepared / NOME_DTM_CONTAGENS
    assert ocorrencias is True


def test_escolher_matriz_sem_contagens_volta_ao_dtm(tmp_path: Path) -> None:
    """RN-09 Preparação antiga, sem o dtm_contagens.csv: volta ao dtm.csv."""
    # Arrange
    prepared = _write_prepared(tmp_path / "prepared", com_contagens=False)

    # Act
    caminho, ocorrencias = run_labbe.escolher_matriz(prepared)

    # Assert
    assert caminho == prepared / NOME_DTM
    assert ocorrencias is False


def test_main_grava_a_tabela_de_ocorrencias_sem_aviso_de_preparacao(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """RN-09 A etapa usa as ocorrências e não avisa de preparação antiga."""
    # Arrange
    prepared = _write_repetida(tmp_path / "prepared")

    # Act
    code = _run_main(monkeypatch, prepared)
    tabela = pd.read_csv(prepared / "labbe" / "_labbe_table.csv", sep=";",
                         index_col=0, encoding="utf-8")

    # Assert
    assert code == 0
    assert tabela.loc["forma_a"].tolist() == [5, 1, 2]
    assert TRECHO_AVISO_ANTIGA not in capsys.readouterr().out


def test_main_com_preparacao_antiga_usa_o_dtm_e_avisa(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """RN-09 Sem o dtm_contagens.csv, soma o dtm.csv e pede nova preparação."""
    # Arrange
    prepared = _write_prepared(tmp_path / "prepared", com_contagens=False)

    # Act
    code = _run_main(monkeypatch, prepared)
    saida = capsys.readouterr().out
    tabela = pd.read_csv(prepared / "labbe" / "_labbe_table.csv", sep=";",
                         index_col=0, encoding="utf-8")

    # Assert
    linhas = [ln for ln in saida.splitlines() if TRECHO_AVISO_ANTIGA in ln]
    assert code == 0
    assert len(linhas) == 1
    assert linhas[0].startswith(">>> AVISO: ")
    assert "conta UCEs" in linhas[0]
    assert "run_prepare.py" in linhas[0]
    assert tabela.loc["forma_a"].tolist() == [2, 0, 1]


def test_main_avisa_das_condicoes_de_uso_com_os_totais(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """RN-09 Com totais abaixo de 1000, a etapa avisa e calcula mesmo assim."""
    # Arrange
    prepared = _write_repetida(tmp_path / "prepared")

    # Act
    code = _run_main(monkeypatch, prepared)
    saida = capsys.readouterr().out

    # Assert
    linhas = [ln for ln in saida.splitlines() if TRECHO_AVISO_TAMANHO in ln]
    assert code == 0
    assert len(linhas) == 1
    assert linhas[0].startswith(">>> AVISO: ")
    assert "grupo_a=6, grupo_b=5, grupo_c=4" in linhas[0]
    assert (prepared / "labbe" / "labbe_distance.csv").is_file()


def _totais(*valores: int) -> pd.Series:
    """Totais por grupo com rótulos g1, g2, ..."""
    return pd.Series(valores, index=[f"g{i}" for i in range(1, len(valores) + 1)])


def test_aviso_de_tamanho_constantes_do_artigo() -> None:
    """RN-09 Os limites são os do parágrafo 24 de Labbé e Labbé (2003)."""
    # Assert
    assert run_labbe.MIN_OCORRENCIAS_POR_GRUPO == 1000
    assert run_labbe.MAX_RAZAO_ENTRE_TOTAIS == 10


@pytest.mark.parametrize("totais", [(1000, 1000), (1000, 10000), (5000, 2000, 1500)])
def test_aviso_de_tamanho_dentro_dos_limites_nao_avisa(totais: tuple[int, ...]) -> None:
    """RN-09 Menor total de 1000 e razão de até 10 não geram aviso."""
    # Act
    aviso = run_labbe.aviso_de_tamanho(_totais(*totais), ocorrencias=True)

    # Assert
    assert aviso is None


def test_aviso_de_tamanho_menor_total_abaixo_de_mil() -> None:
    """RN-09 Um grupo com 999 ocorrências gera o aviso com os totais."""
    # Act
    aviso = run_labbe.aviso_de_tamanho(_totais(999, 1200), ocorrencias=True)

    # Assert
    assert aviso is not None
    assert "menor total é 999" in aviso
    assert "g1=999, g2=1200" in aviso
    assert "ocorrências" in aviso


def test_aviso_de_tamanho_razao_acima_de_dez() -> None:
    """RN-09 Razão 10,001 entre o maior e o menor total gera o aviso."""
    # Act
    aviso = run_labbe.aviso_de_tamanho(_totais(1000, 10001), ocorrencias=True)

    # Assert
    assert aviso is not None
    assert "razão é 10.001" in aviso
    assert "g1=1000, g2=10001" in aviso


def test_aviso_de_tamanho_com_a_binaria_diz_que_conta_uces() -> None:
    """Na preparação antiga, o aviso diz que os totais são de UCEs com a forma."""
    # Act
    aviso = run_labbe.aviso_de_tamanho(_totais(10, 20), ocorrencias=False)

    # Assert
    assert aviso is not None
    assert "UCEs com a forma" in aviso


def test_aviso_de_tamanho_com_grupo_vazio_nao_divide_por_zero() -> None:
    """Um grupo de total zero avisa sem erro, e a falha fica com o cálculo."""
    # Act
    aviso = run_labbe.aviso_de_tamanho(_totais(0, 20), ocorrencias=True)

    # Assert
    assert aviso is not None
    assert "menor total é 0" in aviso
