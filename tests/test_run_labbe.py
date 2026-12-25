# Requisitos: RN-09, RNF-08
"""Testes da etapa de Labbé (run_labbe.py), que roda em Python, sem o R.

O ``prepared`` dos testes é sintético e mínimo: a matriz de ocorrências
(``dtm_contagens.csv``) e a binária (``dtm.csv``) de UCEs com duas formas e um
``uce_meta`` com a variável ``grupo``. Não usa dicionário nem Rscripts.
"""

from __future__ import annotations

import json
import sys
import unicodedata
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

import run_labbe
from labiialex_pipeline import figuras
from labiialex_pipeline.labbe import distancia_labbe
from labiialex_pipeline.manifesto import NOME_PREPARED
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
    (folder / NOME_PREPARED).write_text("{}", encoding="utf-8")
    if com_contagens:
        (folder / NOME_DTM_CONTAGENS).write_text(DTM_CSV, encoding="utf-8")
        (folder / NOME_DTM).write_text(DTM_BINARIA_CSV, encoding="utf-8")
    else:
        (folder / NOME_DTM).write_text(DTM_CSV, encoding="utf-8")
    (folder / "uce_meta.csv").write_text(meta_csv, encoding="utf-8")
    return folder


def _run_main(monkeypatch: pytest.MonkeyPatch, prepared: Path, *extra: str) -> int:
    """Roda ``run_labbe.main()`` com ``--prepared`` apontando para a pasta."""
    monkeypatch.setattr(
        sys, "argv", ["run_labbe.py", "--prepared", str(prepared), *extra])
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
    (folder / NOME_PREPARED).write_text("{}", encoding="utf-8")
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
#: Contagens com uma forma a mais que a binária (preparação misturada).
DTM_CONTAGENS_OUTRAS_FORMAS_CSV = (
    "uce_id;forma_a;forma_b;forma_c\n1;5;1;1\n2;1;4;0\n3;2;2;0\n")
#: Contagens com as UCEs em outra ordem que a binária.
DTM_CONTAGENS_OUTRAS_UCES_CSV = "uce_id;forma_a;forma_b\n2;1;4\n1;5;1\n3;2;2\n"
#: Marcadores dos avisos.
TRECHO_AVISO_ANTIGA = "não tem o dtm_contagens.csv"
TRECHO_AVISO_SINCRONIA = "não correspondem"
TRECHO_AVISO_TAMANHO = "Labbé e Labbé 2003"
#: Fecho do aviso de tamanho quando o cálculo termina.
TRECHO_CALCULADO = "foram calculadas"


def _meta_com_tokens(a: int, b: int, c: int) -> str:
    """``uce_meta.csv`` dos três grupos com o ``n_tokens`` de cada UCE."""
    return (
        "uce_id;uci_id;grupo;n_tokens;n_active\n"
        f"1;1;grupo_a;{a};1\n2;2;grupo_b;{b};1\n3;3;grupo_c;{c};1\n"
    )


def _write_repetida(
    folder: Path, contagens_csv: str = DTM_REPETIDA_CSV, meta_csv: str = META_CSV,
) -> Path:
    """Pasta com ocorrências repetidas na mesma UCE e a binária correspondente.

    Args:
        folder: pasta a criar.
        contagens_csv: conteúdo do ``dtm_contagens.csv``.
        meta_csv: conteúdo do ``uce_meta.csv``.

    Returns:
        A pasta criada.
    """
    folder.mkdir()
    (folder / NOME_PREPARED).write_text("{}", encoding="utf-8")
    (folder / NOME_DTM_CONTAGENS).write_text(contagens_csv, encoding="utf-8")
    (folder / NOME_DTM).write_text(DTM_REPETIDA_BINARIA_CSV, encoding="utf-8")
    (folder / "uce_meta.csv").write_text(meta_csv, encoding="utf-8")
    return folder


def _manifesto(prepared: Path) -> dict:
    """Lê o ``manifesto_labbe.json`` da pasta preparada."""
    caminho = prepared / "labbe" / "manifesto_labbe.json"
    return json.loads(caminho.read_text(encoding="utf-8"))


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
    """RN-09 Com as duas matrizes em sincronia, vale a de ocorrências."""
    # Arrange
    prepared = _write_repetida(tmp_path / "prepared")

    # Act
    caminho, motivo = run_labbe.escolher_matriz(prepared)

    # Assert
    assert caminho == prepared / NOME_DTM_CONTAGENS
    assert motivo is None


def test_escolher_matriz_sem_contagens_volta_ao_dtm(tmp_path: Path) -> None:
    """RN-09 Preparação antiga, sem o dtm_contagens.csv: volta ao dtm.csv."""
    # Arrange
    prepared = _write_prepared(tmp_path / "prepared", com_contagens=False)

    # Act
    caminho, motivo = run_labbe.escolher_matriz(prepared)

    # Assert
    assert caminho == prepared / NOME_DTM
    assert motivo == run_labbe.MOTIVO_SEM_CONTAGENS


@pytest.mark.parametrize(
    "contagens_csv",
    [DTM_CONTAGENS_OUTRAS_FORMAS_CSV, DTM_CONTAGENS_OUTRAS_UCES_CSV],
    ids=["formas", "uces"],
)
def test_escolher_matriz_fora_de_sincronia_volta_ao_dtm(
    tmp_path: Path, contagens_csv: str,
) -> None:
    """RN-09 Formas ou UCEs diferentes das do dtm.csv: volta ao dtm.csv."""
    # Arrange
    prepared = _write_repetida(tmp_path / "prepared", contagens_csv)

    # Act
    caminho, motivo = run_labbe.escolher_matriz(prepared)

    # Assert
    assert caminho == prepared / NOME_DTM
    assert motivo == run_labbe.MOTIVO_FORA_DE_SINCRONIA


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
    saida = capsys.readouterr().out
    tabela = pd.read_csv(prepared / "labbe" / "_labbe_table.csv", sep=";",
                         index_col=0, encoding="utf-8")

    # Assert
    assert code == 0
    assert tabela.loc["forma_a"].tolist() == [5, 1, 2]
    assert TRECHO_AVISO_ANTIGA not in saida
    assert TRECHO_AVISO_SINCRONIA not in saida


def test_main_registra_a_matriz_de_ocorrencias_no_manifesto(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    """RN-09 O manifesto diz que a tabela somou o dtm_contagens.csv."""
    # Arrange
    prepared = _write_repetida(tmp_path / "prepared")

    # Act
    _run_main(monkeypatch, prepared)

    # Assert
    parametros = _manifesto(prepared)["parametros"]
    assert parametros["matriz"] == NOME_DTM_CONTAGENS
    assert parametros["matriz_motivo"] is None


def test_main_com_preparacao_antiga_usa_o_dtm_e_avisa(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """RN-09 Sem o dtm_contagens.csv, soma o dtm.csv, avisa e registra."""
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
    parametros = _manifesto(prepared)["parametros"]
    assert parametros["matriz"] == NOME_DTM
    assert parametros["matriz_motivo"] == run_labbe.MOTIVO_SEM_CONTAGENS


@pytest.mark.parametrize(
    "contagens_csv",
    [DTM_CONTAGENS_OUTRAS_FORMAS_CSV, DTM_CONTAGENS_OUTRAS_UCES_CSV],
    ids=["formas", "uces"],
)
@pytest.mark.filterwarnings("ignore:Attempting to set identical")
def test_main_com_contagens_fora_de_sincronia_usa_o_dtm_e_avisa(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    contagens_csv: str,
) -> None:
    """RN-09 Contagens que não batem com a matriz: soma o dtm.csv e avisa."""
    # Arrange
    prepared = _write_repetida(tmp_path / "prepared", contagens_csv)

    # Act
    code = _run_main(monkeypatch, prepared)
    saida = capsys.readouterr().out
    tabela = pd.read_csv(prepared / "labbe" / "_labbe_table.csv", sep=";",
                         index_col=0, encoding="utf-8")

    # Assert
    linhas = [ln for ln in saida.splitlines() if TRECHO_AVISO_SINCRONIA in ln]
    assert code == 0
    assert len(linhas) == 1
    assert linhas[0].startswith(">>> AVISO: ")
    assert "run_prepare.py" in linhas[0]
    assert tabela.to_numpy().tolist() == [[1, 1, 1], [1, 1, 1]]
    parametros = _manifesto(prepared)["parametros"]
    assert parametros["matriz"] == NOME_DTM
    assert parametros["matriz_motivo"] == run_labbe.MOTIVO_FORA_DE_SINCRONIA


def _avisos_de_tamanho(saida: str) -> list[str]:
    """Linhas do console com o aviso de tamanho."""
    return [ln for ln in saida.splitlines() if TRECHO_AVISO_TAMANHO in ln]


def test_main_mede_o_tamanho_pelo_n_tokens_do_uce_meta(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """RN-09 O aviso usa as palavras do texto (n_tokens) e cita os tamanhos."""
    # Arrange: grupo_a no limite de 1000 palavras
    prepared = _write_repetida(
        tmp_path / "prepared", meta_csv=_meta_com_tokens(1000, 2000, 3000))

    # Act
    code = _run_main(monkeypatch, prepared)

    # Assert
    linhas = _avisos_de_tamanho(capsys.readouterr().out)
    assert code == 0
    assert len(linhas) == 1
    assert linhas[0].startswith(">>> AVISO: ")
    assert "n_tokens" in linhas[0]
    assert "aproximação" not in linhas[0]
    assert "grupo_a=1000, grupo_b=2000, grupo_c=3000" in linhas[0]
    assert TRECHO_CALCULADO in linhas[0]


def test_main_sem_aviso_quando_o_texto_passa_de_mil_palavras(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """RN-09 Com mais de 1000 palavras e razão até 10, não há aviso de tamanho.

    A tabela tem só 15 ocorrências, e o aviso não olha para elas.
    """
    # Arrange
    prepared = _write_repetida(
        tmp_path / "prepared", meta_csv=_meta_com_tokens(1001, 2000, 10010))

    # Act
    code = _run_main(monkeypatch, prepared)

    # Assert
    assert code == 0
    assert _avisos_de_tamanho(capsys.readouterr().out) == []


def test_main_sem_n_tokens_avisa_com_a_aproximacao_da_tabela(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """RN-09 Sem n_tokens, o aviso usa os totais da tabela e diz que aproxima."""
    # Arrange
    prepared = _write_repetida(tmp_path / "prepared")

    # Act
    code = _run_main(monkeypatch, prepared)

    # Assert
    linhas = _avisos_de_tamanho(capsys.readouterr().out)
    assert code == 0
    assert len(linhas) == 1
    assert "aproximação" in linhas[0]
    assert "grupo_a=6, grupo_b=5, grupo_c=4" in linhas[0]
    assert (prepared / "labbe" / "labbe_distance.csv").is_file()


def test_main_com_grupo_de_total_zero_nao_diz_que_calculou(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Com a falha (código 3), o aviso de tamanho não diz que o cálculo seguiu."""
    # Arrange
    folder = tmp_path / "prepared"
    folder.mkdir()
    (folder / NOME_PREPARED).write_text("{}", encoding="utf-8")
    (folder / NOME_DTM_CONTAGENS).write_text(DTM_TOTAL_ZERO_CSV, encoding="utf-8")
    (folder / NOME_DTM).write_text(DTM_TOTAL_ZERO_CSV, encoding="utf-8")
    (folder / "uce_meta.csv").write_text(META_TOTAL_ZERO_CSV, encoding="utf-8")

    # Act
    code = _run_main(monkeypatch, folder)

    # Assert
    saida = capsys.readouterr().out
    linhas = _avisos_de_tamanho(saida)
    assert code == 3
    assert len(linhas) == 1
    assert TRECHO_CALCULADO not in linhas[0]
    assert "segue" not in linhas[0]


def test_medir_grupos_soma_o_n_tokens_de_todas_as_uces_do_grupo(
    tmp_path: Path,
) -> None:
    """RN-09 O tamanho conta todas as UCEs do grupo no uce_meta.csv."""
    # Arrange: a UCE 4 do grupo_a não está na matriz
    prepared = _write_repetida(
        tmp_path / "prepared",
        meta_csv=_meta_com_tokens(10, 20, 30) + "4;1;grupo_a;5;0\n")
    tabela = run_labbe.aggregate_form_by_group(prepared, "grupo")

    # Act
    tamanhos, em_palavras = run_labbe.medir_grupos(prepared, "grupo", tabela)

    # Assert
    assert em_palavras is True
    assert tamanhos.to_dict() == {"grupo_a": 15, "grupo_b": 20, "grupo_c": 30}


#: Pasta antiga: a variável n_tokens do pesquisador antes da coluna da preparação.
META_COM_VARIAVEL_N_TOKENS = (
    "uce_id;uci_id;n_tokens;grupo;n_tokens;n_active\n"
    "1;1;X;grupo_a;10;1\n2;2;Y;grupo_b;20;1\n3;3;Z;grupo_c;30;1\n"
)


def test_medir_grupos_le_o_n_tokens_da_preparacao(tmp_path: Path) -> None:
    """RN-09 Com uma variável n_tokens, vale a última coluna com esse nome."""
    # Arrange
    prepared = _write_prepared(
        tmp_path / "prepared", META_COM_VARIAVEL_N_TOKENS)
    tabela = run_labbe.aggregate_form_by_group(prepared, "grupo")

    # Act
    tamanhos, em_palavras = run_labbe.medir_grupos(prepared, "grupo", tabela)

    # Assert
    assert em_palavras
    assert tamanhos.tolist() == [10, 20, 30]


def test_main_nao_escolhe_a_contagem_repetida_como_grupo(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """RN-09 O segundo n_tokens, que o pandas renomeia, não vira variável."""
    # Arrange
    prepared = _write_prepared(
        tmp_path / "prepared",
        "uce_id;uci_id;n_tokens;n_tokens;n_active\n"
        "1;1;X;10;1\n2;2;Y;20;1\n3;3;Z;30;1\n")

    # Act
    code = _run_main(monkeypatch, prepared)

    # Assert
    saida = capsys.readouterr().out
    assert code == 0
    assert "[pulado]" in saida
    assert "disponíveis: nenhuma" in saida


def test_medir_grupos_sem_n_tokens_usa_a_tabela(tmp_path: Path) -> None:
    """Sem a coluna n_tokens, o tamanho é o total da tabela."""
    # Arrange
    prepared = _write_repetida(tmp_path / "prepared")
    tabela = run_labbe.aggregate_form_by_group(prepared, "grupo")

    # Act
    tamanhos, em_palavras = run_labbe.medir_grupos(prepared, "grupo", tabela)

    # Assert
    assert em_palavras is False
    assert tamanhos.to_dict() == {"grupo_a": 6, "grupo_b": 5, "grupo_c": 4}


def _totais(*valores: int) -> pd.Series:
    """Tamanhos por grupo com rótulos g1, g2, ..."""
    return pd.Series(valores, index=[f"g{i}" for i in range(1, len(valores) + 1)])


def test_aviso_de_tamanho_constantes_do_artigo() -> None:
    """RN-09 Os limites são os do parágrafo 24 de Labbé e Labbé (2003)."""
    # Assert
    assert run_labbe.MIN_PALAVRAS_POR_GRUPO == 1000
    assert run_labbe.MAX_RAZAO_ENTRE_TAMANHOS == 10


@pytest.mark.parametrize(
    "tamanhos", [(1001, 1001), (1001, 10010), (5000, 2000, 1500)])
def test_aviso_de_tamanho_dentro_dos_limites_nao_avisa(
    tamanhos: tuple[int, ...],
) -> None:
    """RN-09 Menor acima de 1000 e razão de até 10 não geram aviso."""
    # Act
    aviso = run_labbe.aviso_de_tamanho(_totais(*tamanhos), "palavras")

    # Assert
    assert aviso is None


def test_aviso_de_tamanho_menor_igual_a_mil_avisa() -> None:
    """RN-09 O menor precisa passar de 1000: com 1000 exatos, avisa."""
    # Act
    aviso = run_labbe.aviso_de_tamanho(_totais(1000, 1200), "palavras")

    # Assert
    assert aviso is not None
    assert "menor tamanho é 1000" in aviso
    assert "g1=1000, g2=1200" in aviso
    assert "palavras" in aviso


def test_aviso_de_tamanho_razao_acima_de_dez() -> None:
    """RN-09 Razão 10,001 entre o maior e o menor gera o aviso."""
    # Act
    aviso = run_labbe.aviso_de_tamanho(_totais(1001, 10011), "palavras")

    # Assert
    assert aviso is not None
    assert "razão é 10.001" in aviso
    assert "g1=1001, g2=10011" in aviso


def test_aviso_de_tamanho_com_grupo_vazio_nao_divide_por_zero() -> None:
    """Um grupo de tamanho zero avisa sem erro, e a falha fica com o cálculo."""
    # Act
    aviso = run_labbe.aviso_de_tamanho(_totais(0, 20), "palavras")

    # Assert
    assert aviso is not None
    assert "menor tamanho é 0" in aviso


# ------------------------------------------- forma com o nome da variável


def test_aggregate_form_by_group_mantem_a_forma_com_o_nome_da_variavel(
    tmp_path: Path,
) -> None:
    """RN-09 A forma "grupo" soma as ocorrências dela com --by grupo."""
    # Arrange
    prepared = _write_repetida(
        tmp_path / "prepared", DTM_REPETIDA_CSV.replace("forma_b", "grupo"))
    (prepared / NOME_DTM).write_text(
        DTM_REPETIDA_BINARIA_CSV.replace("forma_b", "grupo"), encoding="utf-8")

    # Act
    tabela = run_labbe.aggregate_form_by_group(prepared, "grupo")

    # Assert
    assert list(tabela.index) == ["forma_a", "grupo"]
    assert tabela.loc["grupo"].tolist() == [1, 4, 2]


def test_aggregate_form_by_group_mantem_as_formas_que_o_pandas_le_como_na(
    tmp_path: Path,
) -> None:
    """RN-09 As formas "nan", "null" e "na" são texto, não valor ausente."""
    # Arrange
    cabecalho = "uce_id;na;nan;null\n"
    prepared = _write_repetida(
        tmp_path / "prepared", cabecalho + "1;5;1;2\n2;1;4;2\n3;2;2;2\n")
    (prepared / NOME_DTM).write_text(
        cabecalho + "1;1;1;1\n2;1;1;1\n3;1;1;1\n", encoding="utf-8")

    # Act
    tabela = run_labbe.aggregate_form_by_group(prepared, "grupo")

    # Assert
    assert list(tabela.index) == ["na", "nan", "null"]
    assert tabela.loc["nan"].tolist() == [1, 4, 2]


# --------------------------------------------- UCE sem valor na variável

#: Quatro UCEs: duas com valor, uma com "NA" e uma só com espaço.
META_COM_FALTAS = "uce_id;uci_id;setor\n1;1;x\n2;2;y\n3;3;NA\n4;4; \n"
DTM_QUATRO_UCES = "uce_id;forma_a;forma_b\n1;2;1\n2;1;3\n3;1;1\n4;1;1\n"


def test_main_com_uce_sem_valor_calcula_sem_ela_e_avisa(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """RN-09 "NA" e só espaço ficam fora, como na AFC, com a contagem."""
    # Arrange
    prepared = _write_prepared(tmp_path / "prepared", META_COM_FALTAS)
    for nome in (NOME_DTM, NOME_DTM_CONTAGENS):
        (prepared / nome).write_text(DTM_QUATRO_UCES, encoding="utf-8")

    # Act
    code = _run_main(monkeypatch, prepared, "--by", "setor")

    # Assert
    linhas = [ln for ln in capsys.readouterr().out.splitlines()
              if "sem valor" in ln]
    avisos = [a for a in _manifesto(prepared)["avisos"] if "sem valor" in a]
    distancia = pd.read_csv(
        prepared / "labbe" / "labbe_distance.csv", sep=";", index_col=0)
    assert code == 0
    assert list(distancia.columns) == ["x", "y"]
    assert len(linhas) == 1
    assert linhas[0].startswith(">>> AVISO: 2 de 4 UCEs sem valor em setor ")
    assert len(avisos) == 1
    assert avisos[0].startswith("2 de 4 UCEs sem valor")


# --------------------------------------------- pasta errada e prefixo n_


def test_main_com_pasta_inexistente_sai_com_codigo_2_sem_criar_nada(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """RNF-08 --prepared inexistente: ERRO, código 2 e nenhuma pasta criada."""
    # Act
    code = _run_main(monkeypatch, tmp_path / "nao_existe")

    # Assert
    assert code == 2
    assert capsys.readouterr().err.startswith("ERRO: ")
    assert not (tmp_path / "nao_existe").exists()


@pytest.mark.parametrize("ausente", [NOME_DTM, "uce_meta.csv"])
def test_main_sem_arquivo_da_preparacao_sai_com_codigo_2(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    ausente: str,
) -> None:
    """RNF-08 Falta a matriz ou o metadata: ERRO e código 2, sem a labbe/."""
    # Arrange
    prepared = _write_prepared(tmp_path / "prepared")
    (prepared / ausente).unlink()

    # Act
    code = _run_main(monkeypatch, prepared)

    # Assert
    assert code == 2
    assert ausente in capsys.readouterr().err
    assert not (prepared / "labbe").exists()


def test_main_aceita_variavel_que_comeca_com_n(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    """RN-09 n_sessao é variável do pesquisador, não contagem da preparação."""
    # Arrange
    meta = ("uce_id;uci_id;n_sessao;n_tokens;n_active\n"
            "1;1;1;9;1\n2;2;2;9;1\n3;3;2;9;1\n")
    prepared = _write_prepared(tmp_path / "prepared", meta)

    # Act
    code = _run_main(monkeypatch, prepared, "--by", "n_sessao")

    # Assert
    assert code == 0
    assert (prepared / "labbe" / "labbe_distance.csv").is_file()


def test_main_sem_by_deixa_as_variaveis_n_por_ultimo(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """RN-09 A escolha automática segue em hospital, com n_sessao antes dele."""
    # Arrange
    meta = ("uce_id;uci_id;n_sessao;hospital;n_tokens;n_active\n"
            "1;1;1;A;9;1\n2;2;2;B;9;1\n3;3;2;B;9;1\n")
    prepared = _write_prepared(tmp_path / "prepared", meta)

    # Act
    _run_main(monkeypatch, prepared)

    # Assert
    assert "detectada automaticamente: 'hospital'" in capsys.readouterr().out


def test_main_sem_by_usa_a_variavel_n_quando_so_ha_ela(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """RN-09 Sem outra variável, a que começa com n_ serve."""
    # Arrange
    meta = ("uce_id;uci_id;n_sessao;n_tokens;n_active\n"
            "1;1;1;9;1\n2;2;2;9;1\n3;3;2;9;1\n")
    prepared = _write_prepared(tmp_path / "prepared", meta)

    # Act
    _run_main(monkeypatch, prepared)

    # Assert
    assert "detectada automaticamente: 'n_sessao'" in capsys.readouterr().out


@pytest.mark.parametrize("contagem", ["n_tokens", "n_active"])
def test_main_recusa_as_contagens_da_preparacao_como_grupo(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    contagem: str,
) -> None:
    """RN-09 As contagens que a preparação grava não são variáveis de grupo."""
    # Arrange
    prepared = _write_prepared(tmp_path / "prepared", _meta_com_tokens(1, 2, 3))

    # Act
    code = _run_main(monkeypatch, prepared, "--by", contagem)

    # Assert
    assert code == 2
    assert capsys.readouterr().err.startswith("ERRO: ")


# ------------------------------------------- saídas de uma rodada anterior

#: Início do aviso das saídas antigas que saíram da pasta.
TRECHO_AVISO_APAGADAS = "de uma rodada anterior"


def _saidas(prepared: Path) -> set[str]:
    """Nomes dos arquivos da ``labbe/``, sem o manifesto."""
    return {p.name for p in (prepared / "labbe").iterdir()
            if p.name != "manifesto_labbe.json"}


def test_main_pulado_apaga_as_saidas_da_rodada_anterior_e_avisa(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """RN-09 A variável de um grupo só não deixa o resultado de outra na pasta."""
    # Arrange: rodada completa e um arquivo que a etapa não grava
    prepared = _write_prepared(
        tmp_path / "prepared",
        "uce_id;uci_id;grupo;setor\n1;1;a;S\n2;2;b;S\n3;3;c;S\n")
    _run_main(monkeypatch, prepared)
    assert _saidas(prepared) == set(run_labbe.SAIDAS)
    (prepared / "labbe" / "anotacao.txt").write_text("minha", encoding="utf-8")
    capsys.readouterr()

    # Act
    code = _run_main(monkeypatch, prepared, "--by", "setor")

    # Assert
    linhas = [ln for ln in capsys.readouterr().out.splitlines()
              if TRECHO_AVISO_APAGADAS in ln]
    assert code == 0
    assert _saidas(prepared) == {"anotacao.txt"}
    assert len(linhas) == 1
    assert linhas[0].startswith(">>> AVISO: ")
    assert "setor" not in linhas[0]
    assert linhas[0].removeprefix(">>> AVISO: ") in _manifesto(prepared)["avisos"]


def test_main_com_by_que_nao_existe_para_sem_tocar_na_pasta(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """RN-09 RNF-08 O nome digitado errado apagava o resultado, com código 0."""
    # Arrange
    prepared = _write_prepared(tmp_path / "prepared")
    _run_main(monkeypatch, prepared)
    antes = {p.name: p.read_bytes() for p in (prepared / "labbe").iterdir()}
    capsys.readouterr()

    # Act
    code = _run_main(monkeypatch, prepared, "--by", "zzsetor")

    # Assert
    erro = capsys.readouterr().err
    assert code == 2
    assert erro.startswith("ERRO: ") and "'zzsetor'" in erro and "grupo" in erro
    assert {p.name: p.read_bytes()
            for p in (prepared / "labbe").iterdir()} == antes


@pytest.mark.parametrize(("no_corpus", "no_terminal"), [
    ("NFD", "NFC"), ("NFC", "NFD")])
def test_main_com_by_aceita_o_acento_nas_duas_formas(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, no_corpus: str,
    no_terminal: str,
) -> None:
    """RN-09 A planilha feita no macOS guarda a letra e o acento separados."""
    # Arrange
    regiao = unicodedata.normalize(no_corpus, "região")
    meta = f"uce_id;uci_id;{regiao}\n1;1;a\n2;2;b\n3;3;c\n"
    prepared = _write_prepared(tmp_path / "prepared", meta)

    # Act
    code = _run_main(monkeypatch, prepared, "--by",
                     unicodedata.normalize(no_terminal, "região"))

    # Assert
    assert code == 0
    assert (prepared / "labbe" / run_labbe.NOME_TABELA).is_file()


def test_main_com_dois_grupos_apaga_o_dendrograma_da_rodada_anterior(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """RN-09 Com dois grupos não há dendrograma, e o antigo sai com aviso."""
    # Arrange
    meta = ("uce_id;uci_id;grupo;sexo\n1;1;grupo_a;F\n2;2;grupo_b;M\n"
            "3;3;grupo_c;M\n")
    prepared = _write_prepared(tmp_path / "prepared", meta)
    _run_main(monkeypatch, prepared)
    capsys.readouterr()

    # Act
    _run_main(monkeypatch, prepared, "--by", "sexo")

    # Assert
    linhas = [ln for ln in capsys.readouterr().out.splitlines()
              if TRECHO_AVISO_APAGADAS in ln]
    assert _saidas(prepared) == set(run_labbe.SAIDAS) - {"labbe_clusters.png"}
    assert len(linhas) == 1
    assert "labbe_clusters.png" in linhas[0]
    assert "labbe_heatmap.png" not in linhas[0]


def test_main_que_falha_nao_deixa_as_saidas_da_rodada_anterior(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    """RN-09 Na falha do cálculo (código 3), a distância antiga também sai."""
    # Arrange
    prepared = _write_prepared(tmp_path / "prepared")
    _run_main(monkeypatch, prepared)
    for nome in (NOME_DTM, NOME_DTM_CONTAGENS):
        (prepared / nome).write_text(DTM_TOTAL_ZERO_CSV, encoding="utf-8")
    (prepared / "uce_meta.csv").write_text(META_TOTAL_ZERO_CSV, encoding="utf-8")

    # Act
    code = _run_main(monkeypatch, prepared)

    # Assert
    assert code == 3
    assert not {"labbe_distance.csv", "labbe_heatmap.png",
                "labbe_clusters.png"} & _saidas(prepared)
    assert not (prepared / "labbe" / "manifesto_labbe.json").exists()


def test_main_que_quebra_avisa_das_saidas_apagadas(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """RN-09 No erro inesperado, o aviso das saídas apagadas sai do mesmo jeito."""
    # Arrange
    prepared = _write_prepared(tmp_path / "prepared")
    _run_main(monkeypatch, prepared)
    capsys.readouterr()

    def _quebrar(*_args: object) -> None:
        raise ValueError("erro inesperado")

    monkeypatch.setattr(run_labbe, "desenhar_heatmap", _quebrar)

    # Act
    with pytest.raises(ValueError):
        _run_main(monkeypatch, prepared)

    # Assert
    linhas = [ln for ln in capsys.readouterr().out.splitlines()
              if TRECHO_AVISO_APAGADAS in ln]
    assert len(linhas) == 1
    assert "labbe_heatmap.png" in linhas[0]
    assert "manifesto_labbe.json" in linhas[0]
    assert "labbe_distance.csv" not in linhas[0]
    assert not (prepared / "labbe" / "manifesto_labbe.json").exists()


def test_main_repetido_com_a_mesma_variavel_nao_avisa_de_arquivo_antigo(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """A rodada que regrava as quatro saídas não tem o que avisar."""
    # Arrange
    prepared = _write_prepared(tmp_path / "prepared")
    _run_main(monkeypatch, prepared)
    capsys.readouterr()

    # Act
    _run_main(monkeypatch, prepared)

    # Assert
    assert TRECHO_AVISO_APAGADAS not in capsys.readouterr().out


def test_main_escreve_a_variavel_na_nota_das_duas_figuras(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    """RN-09 As figuras dizem de qual variável são os grupos."""
    # Arrange
    prepared = _write_prepared(tmp_path / "prepared")
    notas: list[str] = []
    fechar = figuras.plt.close

    def _guardar(fig: object) -> None:
        notas.append(fig.get_supxlabel())  # type: ignore[attr-defined]
        fechar(fig)

    monkeypatch.setattr(figuras.plt, "close", _guardar)

    # Act
    _run_main(monkeypatch, prepared)

    # Assert
    assert len(notas) == 2
    assert all(nota.replace("\n", " ").endswith("variável: grupo.")
               for nota in notas)
    assert all("nenhuma palavra em comum" in nota.replace("\n", " ")
               for nota in notas)


def test_figuras_escrevem_o_nome_do_grupo_em_duas_linhas(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    """RF-06 O nome que cabe em duas linhas sai inteiro nas duas figuras."""
    # Arrange
    nome = "Assistentes sociais do ambulatório central"
    prepared = _write_prepared(
        tmp_path / "prepared", META_CSV.replace("grupo_a", nome))
    vistos: list[str] = []
    fechar = figuras.plt.close

    def _guardar(fig: object) -> None:
        eixo = fig.axes[0]  # type: ignore[attr-defined]
        vistos.append(" | ".join(" ".join(t.get_text().split())
                                 for t in eixo.get_yticklabels()))
        fechar(fig)

    monkeypatch.setattr(figuras.plt, "close", _guardar)

    # Act
    _run_main(monkeypatch, prepared)

    # Assert
    assert len(vistos) == 2
    assert all(nome in texto for texto in vistos)


def test_main_com_cifrao_no_nome_do_grupo_desenha_as_duas_figuras(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    """RN-09 O texto entre cifrões é nome de grupo, não fórmula."""
    # Arrange
    meta = META_CSV
    for i, letra in enumerate("abc"):
        meta = meta.replace(f"grupo_{letra}", f"R$ {i}% a R$ {i + 5}%")
    prepared = _write_prepared(tmp_path / "prepared", meta)

    # Act
    code = _run_main(monkeypatch, prepared)

    # Assert
    assert code == 0
    assert _saidas(prepared) == set(run_labbe.SAIDAS)


def test_main_com_nome_de_variavel_longo_encurta_na_nota(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    """A nota das duas figuras cabe na largura, com reticências no nome."""
    # Arrange
    longo = "tempo de acompanhamento em meses desde o diagnóstico " * 2 + "fim"
    prepared = _write_prepared(
        tmp_path / "prepared", META_CSV.replace(";grupo\n", f";{longo}\n"))
    sobras: list[float] = []
    notas: list[str] = []
    fechar = figuras.plt.close

    def _guardar(fig: object) -> None:
        fig.canvas.draw()  # type: ignore[attr-defined]
        caixa = fig._supxlabel.get_window_extent()  # type: ignore[attr-defined]
        largura = fig.bbox.width  # type: ignore[attr-defined]
        sobras.extend([caixa.x0, largura - caixa.x1])
        notas.append(fig.get_supxlabel())  # type: ignore[attr-defined]
        fechar(fig)

    monkeypatch.setattr(figuras.plt, "close", _guardar)

    # Act
    _run_main(monkeypatch, prepared, "--by", longo)

    # Assert
    notas = [nota.replace("\n", " ") for nota in notas]
    assert len(notas) == 2
    assert min(sobras) >= 0
    assert all("variável: tempo de acomp" in nota for nota in notas)
    assert all(nota.endswith("…") for nota in notas)


# ------------------------------------------- cautela no manifesto


def test_main_grava_a_cautela_de_tamanho_no_manifesto_sem_nome_de_grupo(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """RN-09 O campo avisos traz a cautela só com contagens (F5-08)."""
    # Arrange
    prepared = _write_repetida(
        tmp_path / "prepared", meta_csv=_meta_com_tokens(786, 2000, 3000))

    # Act
    _run_main(monkeypatch, prepared)

    # Assert
    avisos = _manifesto(prepared)["avisos"]
    assert len(avisos) == 1
    assert "menor tamanho é 786" in avisos[0]
    assert "cautela" in avisos[0]
    assert "grupo_" not in avisos[0]
    assert len(_avisos_de_tamanho(capsys.readouterr().out)) == 1


def test_main_sem_cautela_grava_o_manifesto_sem_avisos(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    """Com grupos dentro dos limites, o campo avisos fica vazio."""
    # Arrange
    prepared = _write_repetida(
        tmp_path / "prepared", meta_csv=_meta_com_tokens(1001, 2000, 3000))

    # Act
    _run_main(monkeypatch, prepared)

    # Assert
    assert _manifesto(prepared)["avisos"] == []


# ------------------------------------------- heatmap com muitos grupos


def _heatmap(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, n_grupos: int,
) -> tuple[tuple[float, float], int]:
    """Desenha o heatmap de ``n_grupos`` e devolve o tamanho e os números."""
    guardadas: list[tuple[tuple[float, float], int]] = []
    fechar = figuras.plt.close

    def _guardar(fig: object) -> None:
        largura, altura = fig.get_size_inches()  # type: ignore[attr-defined]
        numeros = len(fig.axes[0].texts)  # type: ignore[attr-defined]
        guardadas.append(((float(largura), float(altura)), numeros))
        fechar(fig)

    monkeypatch.setattr(figuras.plt, "close", _guardar)
    matriz = 0.5 * (1 - np.eye(n_grupos))
    rotulos = [f"grupo {i}" for i in range(n_grupos)]
    run_labbe.desenhar_heatmap(matriz, rotulos, "título", tmp_path / "h.png")
    assert (tmp_path / "h.png").is_file()
    return guardadas[0]


@pytest.mark.parametrize("n_grupos", [2, 12])
def test_desenhar_heatmap_ate_doze_grupos_cabe_na_pagina_com_numeros(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, n_grupos: int,
) -> None:
    """RN-09 Até 12 grupos há um número por par, e a diagonal fica em branco."""
    # Act
    tamanho, numeros = _heatmap(monkeypatch, tmp_path, n_grupos)

    # Assert
    assert tamanho[0] <= figuras.LARGURA_DA_PAGINA
    assert numeros == n_grupos * (n_grupos - 1)


def test_desenhar_heatmap_com_doze_grupos_escreve_o_nome_inteiro(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    """RF-06 Com 12 grupos a linha comporta o nome em duas linhas, sem corte."""
    # Arrange
    nomes = [f"Assistentes sociais do ambulatório {i:02d}" for i in range(12)]
    abertas: list = []
    fechar = figuras.plt.close
    monkeypatch.setattr(figuras.plt, "close", abertas.append)

    # Act
    run_labbe.desenhar_heatmap(0.5 * (1 - np.eye(12)), nomes, "tema",
                               tmp_path / "h.png")

    # Assert
    eixo = abertas[0].axes[0]
    escritos = [" ".join(t.get_text().split()) for t in eixo.get_yticklabels()]
    fechar(abertas[0])
    assert escritos == nomes


def test_desenhar_heatmap_com_vinte_grupos_nao_passa_da_pagina(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    """RN-09 Com 20 grupos a figura para na largura da página."""
    # Act
    tamanho, _numeros = _heatmap(monkeypatch, tmp_path, 20)

    # Assert
    assert tamanho[0] == figuras.LARGURA_DA_PAGINA
    assert tamanho[1] <= figuras.ALTURA_MAXIMA


def test_desenhar_heatmap_a_diagonal_nao_tem_cor(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    """RN-09 O zero da diagonal não vira a cor mais forte, e a escala é fixa."""
    # Arrange
    abertas: list = []
    fechar = figuras.plt.close
    monkeypatch.setattr(figuras.plt, "close", abertas.append)

    # Act
    run_labbe.desenhar_heatmap(0.3 * (1 - np.eye(3)), ["a", "b", "$c$ e $d$"],
                               "v", tmp_path / "h.png")

    # Assert
    malha = abertas[0].axes[0].collections[0]
    valores = np.ma.filled(malha.get_array(), np.nan).reshape(3, 3)
    fechar(abertas[0])
    assert np.isnan(np.diag(valores)).all()
    assert malha.get_clim() == (0.0, 1.0)


def test_juncoes_do_agrupamento_deixam_o_numero_no_vao() -> None:
    """RN-09 A distância fica entre o fim de um lado e o começo do outro."""
    # Arrange: a e c se juntam em 0,2, e b entra em 0,6
    ligacoes = np.array([[0, 2, 0.2, 2], [1, 3, 0.6, 3]])

    # Act
    juncoes = run_labbe.juncoes_do_agrupamento(ligacoes, [1, 0, 2])

    # Assert
    assert juncoes[0] == (0.2, (1.0, 0.0), (2.0, 0.0), 1.5)
    assert juncoes[1] == (0.6, (0.0, 0.0), (1.5, 0.2), 0.5)


@pytest.mark.parametrize("n_grupos", [3, 40])
def test_desenhar_agrupamento_escreve_uma_distancia_por_juncao(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, n_grupos: int,
) -> None:
    """RN-09 Há uma distância escrita em cada junção, com poucos e muitos grupos."""
    # Arrange
    abertas: list = []
    fechar = figuras.plt.close
    monkeypatch.setattr(figuras.plt, "close", abertas.append)
    pontos = np.random.default_rng(1).random((n_grupos, 1))
    link = run_labbe.linkage(pontos, method="average")

    # Act
    run_labbe.desenhar_agrupamento(
        link, [f"Grupo {i} da unidade de internação" for i in range(n_grupos)],
        "v", tmp_path / "d.png")

    # Assert
    textos = [t.get_text() for t in abertas[0].axes[0].texts]
    altura = abertas[0].get_size_inches()[1]
    fechar(abertas[0])
    assert textos == [figuras.escrever_numero(d, 2) for d in link[:, 2]]
    assert altura <= figuras.ALTURA_MAXIMA


def test_desenhar_heatmap_tira_os_numeros_que_nao_cabem(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    """Na largura da página, a célula fica menor que o número, e ele sai."""
    # Act
    _tamanho, numeros = _heatmap(monkeypatch, tmp_path, 40)

    # Assert
    assert numeros == 0
