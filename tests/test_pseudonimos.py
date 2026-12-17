# Requisitos: RN-45, RN-10, RNF-08
"""Testes da tabela de pseudônimos dos arquivos do corpus (pseudonimos.py).

A tabela é função pura dos nomes. Os testes de chave gravam só em ``tmp_path``.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from labiialex_pipeline import pseudonimos
from labiialex_pipeline.errors import PipelineError, PseudonimizacaoError


# ------------------------------------------------------------ ordem natural


def test_ordenar_natural_compara_numeros_como_inteiros() -> None:
    # Arrange
    nomes = ["entrevista10.txt", "entrevista2.txt", "entrevista1.txt"]

    # Act
    ordenados = sorted(nomes, key=pseudonimos.chave_natural)

    # Assert
    assert ordenados == ["entrevista1.txt", "entrevista2.txt", "entrevista10.txt"]


def test_ordenar_natural_ignora_a_caixa_e_desempata_pelo_nome_cru() -> None:
    # Arrange
    nomes = ["b.txt", "A.txt", "a.txt"]

    # Act
    ordenados = sorted(nomes, key=pseudonimos.chave_natural)

    # Assert: "A" e "a" empatam no casefold, e o nome cru desempata
    assert ordenados == ["A.txt", "a.txt", "b.txt"]


@pytest.mark.parametrize(
    ("total", "largura"), [(0, 2), (1, 2), (9, 2), (99, 2), (100, 3), (1000, 4)],
)
def test_largura_do_codigo_tem_no_minimo_dois_digitos(
    total: int, largura: int,
) -> None:
    # Act / Assert
    assert pseudonimos.largura_do_codigo(total) == largura


# ------------------------------------------------------------ mapa do topo


def test_mapear_arquivos_numera_os_documentos_pela_ordem_natural() -> None:
    # Arrange
    nomes = ["entrevista10.txt", "entrevista2.txt", "grupo.docx"]

    # Act
    mapa = pseudonimos.mapear_arquivos(nomes)

    # Assert
    assert mapa == {
        "entrevista2.txt": "E01", "entrevista10.txt": "E02", "grupo.docx": "E03",
    }


def test_mapear_arquivos_separa_metadata_e_sufixo_nao_lido() -> None:
    # Arrange
    nomes = ["notas.rtf", "a.txt", "metadata.csv", "lote.zip", "r.xlsx"]

    # Act
    mapa = pseudonimos.mapear_arquivos(nomes)

    # Assert: planilha e .zip são documentos lidos, o resto vira O
    assert mapa == {
        "a.txt": "E01", "lote.zip": "E02", "r.xlsx": "E03",
        "metadata.csv": "O01", "notas.rtf": "O02",
    }


def test_mapear_arquivos_deixa_fora_os_arquivos_do_sistema() -> None:
    # Act
    mapa = pseudonimos.mapear_arquivos([".DS_Store", "~$a.docx", "a.docx"])

    # Assert
    assert mapa == {"a.docx": "E01"}


def test_mapear_arquivos_alarga_o_codigo_com_cem_documentos() -> None:
    # Arrange
    nomes = [f"d{i}.txt" for i in range(1, 101)]

    # Act
    mapa = pseudonimos.mapear_arquivos(nomes)

    # Assert
    assert mapa["d1.txt"] == "E001"
    assert mapa["d100.txt"] == "E100"


def test_mapear_arquivos_nao_depende_da_ordem_da_entrada() -> None:
    # Arrange
    nomes = ["c.txt", "a.txt", "b.txt"]

    # Act / Assert
    assert pseudonimos.mapear_arquivos(nomes) == pseudonimos.mapear_arquivos(
        list(reversed(nomes))
    )


def test_mapear_membros_numera_pelo_caminho_dentro_do_zip() -> None:
    # Arrange
    membros = ["x10.txt", "sub/y.md", "x2.txt"]

    # Act
    mapa = pseudonimos.mapear_membros("E03", membros)

    # Assert
    assert mapa == {"sub/y.md": "E03_01", "x2.txt": "E03_02", "x10.txt": "E03_03"}


def test_codigo_da_linha_usa_quatro_digitos() -> None:
    # Act / Assert
    assert pseudonimos.codigo_da_linha("E02", 7) == "E02_lin0007"


# ------------------------------------------------------------ caminho da chave


def _pastas(tmp_path: Path) -> tuple[Path, Path]:
    """Cria a pasta do corpus e devolve ela e a de saída (que não existe)."""
    corpus = tmp_path / "corpus"
    corpus.mkdir()
    return corpus, tmp_path / "saida"


def test_conferir_chave_sem_a_opcao_e_sem_chave_devolve_none(tmp_path: Path) -> None:
    # Arrange
    corpus, saida = _pastas(tmp_path)

    # Act
    caminho = pseudonimos.conferir_caminho_da_chave(
        None, pseudonimizar=False, saida=saida, corpus=corpus,
    )

    # Assert
    assert caminho is None


def test_conferir_chave_aceita_caminho_fora_das_pastas(tmp_path: Path) -> None:
    # Arrange
    corpus, saida = _pastas(tmp_path)
    chave = tmp_path / "guarda" / "chave.csv"

    # Act
    caminho = pseudonimos.conferir_caminho_da_chave(
        chave, pseudonimizar=True, saida=saida, corpus=corpus,
    )

    # Assert
    assert caminho == chave.resolve()


def test_conferir_chave_com_a_opcao_exige_a_chave(tmp_path: Path) -> None:
    # Arrange
    corpus, saida = _pastas(tmp_path)

    # Act / Assert
    with pytest.raises(PseudonimizacaoError, match="--chave"):
        pseudonimos.conferir_caminho_da_chave(
            None, pseudonimizar=True, saida=saida, corpus=corpus,
        )


def test_conferir_chave_sem_a_opcao_recusa_a_chave(tmp_path: Path) -> None:
    # Arrange
    corpus, saida = _pastas(tmp_path)

    # Act / Assert
    with pytest.raises(PseudonimizacaoError, match="--pseudonimizar"):
        pseudonimos.conferir_caminho_da_chave(
            tmp_path / "chave.csv", pseudonimizar=False, saida=saida, corpus=corpus,
        )


@pytest.mark.parametrize(
    ("relativo", "trecho"),
    [("saida/chave.csv", "saída"), ("saida/sub/chave.csv", "saída"),
     ("corpus/chave.csv", "corpus")],
)
def test_conferir_chave_recusa_caminho_na_saida_ou_no_corpus(
    tmp_path: Path, relativo: str, trecho: str,
) -> None:
    # Arrange
    corpus, saida = _pastas(tmp_path)

    # Act / Assert
    with pytest.raises(PseudonimizacaoError, match=trecho):
        pseudonimos.conferir_caminho_da_chave(
            tmp_path / relativo, pseudonimizar=True, saida=saida, corpus=corpus,
        )


@pytest.mark.parametrize("git_e_arquivo", [False, True], ids=["pasta", "arquivo"])
def test_conferir_chave_recusa_caminho_dentro_de_repositorio_git(
    tmp_path: Path, git_e_arquivo: bool,
) -> None:
    # Arrange: worktree do Git tem .git arquivo, clone comum tem .git pasta
    corpus, saida = _pastas(tmp_path)
    repositorio = tmp_path / "repo"
    repositorio.mkdir()
    if git_e_arquivo:
        (repositorio / ".git").write_text("gitdir: x\n", encoding="utf-8")
    else:
        (repositorio / ".git").mkdir()

    # Act / Assert
    with pytest.raises(PseudonimizacaoError, match="Git"):
        pseudonimos.conferir_caminho_da_chave(
            repositorio / "docs" / "chave.csv",
            pseudonimizar=True, saida=saida, corpus=corpus,
        )


def test_conferir_chave_recusa_pasta(tmp_path: Path) -> None:
    # Arrange
    corpus, saida = _pastas(tmp_path)
    pasta = tmp_path / "uma_pasta"
    pasta.mkdir()

    # Act / Assert
    with pytest.raises(PseudonimizacaoError, match="pasta"):
        pseudonimos.conferir_caminho_da_chave(
            pasta, pseudonimizar=True, saida=saida, corpus=corpus,
        )


def test_erro_da_chave_e_do_pipeline() -> None:
    # Act / Assert
    assert issubclass(PseudonimizacaoError, PipelineError)


# ------------------------------------------------------------ gravação da chave

LINHAS = [("E01", "Maria.txt", ""), ("E02_lin0001", "planilha.csv", "P;7")]


def test_gravar_chave_escreve_aviso_cabecalho_e_linhas(tmp_path: Path) -> None:
    # Arrange
    chave = tmp_path / "guarda" / "chave.csv"

    # Act
    pseudonimos.gravar_chave(chave, LINHAS)

    # Assert
    assert chave.read_bytes().decode("utf-8") == (
        f"{pseudonimos.LINHA_DE_AVISO_DA_CHAVE}\n"
        "codigo;arquivo;id_original\n"
        "E01;Maria.txt;\n"
        'E02_lin0001;planilha.csv;"P;7"\n'
    )


def test_gravar_chave_igual_a_existente_segue(tmp_path: Path) -> None:
    # Arrange
    chave = tmp_path / "chave.csv"
    pseudonimos.gravar_chave(chave, LINHAS)

    # Act
    pseudonimos.gravar_chave(chave, LINHAS)

    # Assert
    assert chave.read_text(encoding="utf-8").count("Maria.txt") == 1


def test_gravar_chave_diferente_da_existente_nao_sobrescreve(tmp_path: Path) -> None:
    # Arrange
    chave = tmp_path / "chave.csv"
    chave.write_text("chave de outro estudo\n", encoding="utf-8")

    # Act / Assert
    with pytest.raises(PseudonimizacaoError, match="outro"):
        pseudonimos.gravar_chave(chave, LINHAS)
    assert chave.read_text(encoding="utf-8") == "chave de outro estudo\n"


def _sem_diferenca_de_caixa(pasta: Path) -> bool:
    """Diz se o sistema de arquivos da pasta trata ``Aa`` e ``aA`` como iguais."""
    sonda = pasta / "SondaCaixa"
    sonda.mkdir()
    return (pasta / "sONDAcAIXA").exists()


@pytest.mark.parametrize("alvo", ["saida", "corpus"])
def test_conferir_chave_recusa_a_pasta_com_a_caixa_trocada(
    tmp_path: Path, alvo: str,
) -> None:
    """RN-45 Sem diferença de caixa, Corpus/ e corpus/ são a mesma pasta."""
    # Arrange
    if not _sem_diferenca_de_caixa(tmp_path):
        pytest.skip("o sistema de arquivos do tmp_path diferencia caixa")
    corpus, saida = _pastas(tmp_path)
    saida.mkdir()
    chave = tmp_path / alvo.upper() / "sub" / "chave.csv"

    # Act / Assert
    with pytest.raises(PseudonimizacaoError, match="dentro da pasta"):
        pseudonimos.conferir_caminho_da_chave(
            chave, pseudonimizar=True, saida=saida, corpus=corpus,
        )


def test_conferir_chave_recusa_saida_ainda_inexistente_com_a_caixa_trocada(
    tmp_path: Path,
) -> None:
    """RN-45 A saída que ainda não existe é comparada pelo pai que existe."""
    # Arrange
    if not _sem_diferenca_de_caixa(tmp_path):
        pytest.skip("o sistema de arquivos do tmp_path diferencia caixa")
    corpus, _ = _pastas(tmp_path)
    saida = tmp_path / "estudo" / "saida"
    (tmp_path / "estudo").mkdir()
    chave = tmp_path / "ESTUDO" / "Saida" / "chave.csv"

    # Act / Assert
    with pytest.raises(PseudonimizacaoError, match="saída"):
        pseudonimos.conferir_caminho_da_chave(
            chave, pseudonimizar=True, saida=saida, corpus=corpus,
        )


def _pasta_trancada(tmp_path: Path) -> Path:
    """Pasta sem permissão de escrita, para a chave não poder ser gravada."""
    if hasattr(os, "geteuid") and os.geteuid() == 0:
        pytest.skip("como root, a permissão da pasta não impede a gravação")
    pasta = tmp_path / "trancada"
    pasta.mkdir()
    pasta.chmod(0o555)
    return pasta


def test_gravar_chave_sem_permissao_levanta_erro_sem_o_caminho(
    tmp_path: Path,
) -> None:
    """RN-45 RNF-08 Falha de gravação vira erro do pipeline, sem o caminho."""
    # Arrange
    chave = _pasta_trancada(tmp_path) / "segredo_chave.csv"

    # Act / Assert
    try:
        with pytest.raises(PseudonimizacaoError, match="--chave") as erro:
            pseudonimos.gravar_chave(chave, LINHAS)
        assert "segredo_chave" not in str(erro.value)
        assert "trancada" not in str(erro.value)
    finally:
        chave.parent.chmod(0o755)
