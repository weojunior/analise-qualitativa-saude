# Requisitos: RN-05, RNF-06, RNF-08
"""Testes da conferência da pasta preparada (labiialex_pipeline/pasta_preparada.py).

A conferência acontece antes de qualquer escrita da etapa: pasta inexistente,
sem o ``prepared.json`` ou com ele ilegível para numa ``PastaPreparadaError``,
que o ``main()`` do script transforma em "ERRO: ..." e código 2.

A segunda parte cobre a conferência da CHD: a etapa que lê a pasta ``chd/`` só
pode seguir quando a CHD foi feita sobre a preparação que está na pasta.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

from labiialex_pipeline.errors import PastaPreparadaError
from labiialex_pipeline.pasta_preparada import (
    exigir_chd_atual,
    ler_pasta_preparada,
    motivo_chd_de_outra_preparacao,
)


def _gravar_prepared(pasta: Path, conteudo: str) -> None:
    pasta.mkdir(parents=True, exist_ok=True)
    (pasta / "prepared.json").write_text(conteudo, encoding="utf-8")


def test_ler_pasta_preparada_returns_the_prepared_json(tmp_path: Path) -> None:
    # Arrange
    _gravar_prepared(tmp_path, json.dumps({"lang": "pt"}))

    # Act
    info = ler_pasta_preparada(tmp_path)

    # Assert
    assert info == {"lang": "pt"}


@pytest.mark.parametrize("criar_pasta", [False, True])
def test_ler_pasta_preparada_without_prepared_json_names_the_file(
    tmp_path: Path, criar_pasta: bool,
) -> None:
    """RNF-08 pasta inexistente ou vazia: a mensagem diz o arquivo e o remédio."""
    # Arrange
    pasta = tmp_path / "saida"
    if criar_pasta:
        pasta.mkdir()

    # Act
    with pytest.raises(PastaPreparadaError) as info:
        ler_pasta_preparada(pasta)

    # Assert
    mensagem = str(info.value)
    assert str(pasta / "prepared.json") in mensagem
    assert "run_prepare.py" in mensagem
    assert pasta.exists() is criar_pasta


def test_ler_pasta_preparada_without_a_required_file_names_it(
    tmp_path: Path,
) -> None:
    # Arrange
    _gravar_prepared(tmp_path, "{}")

    # Act
    with pytest.raises(PastaPreparadaError, match="forms.csv") as info:
        ler_pasta_preparada(tmp_path, exigidos=("forms.csv",))

    # Assert
    assert "run_prepare.py" in str(info.value)


@pytest.mark.parametrize("conteudo", ["{não é json", "[1, 2]"])
def test_ler_pasta_preparada_with_invalid_prepared_json_raises(
    tmp_path: Path, conteudo: str,
) -> None:
    # Arrange
    _gravar_prepared(tmp_path, conteudo)

    # Act
    with pytest.raises(PastaPreparadaError, match="prepared.json") as info:
        ler_pasta_preparada(tmp_path)

    # Assert
    assert "run_prepare.py" in str(info.value)


def test_ler_pasta_preparada_chains_the_json_error(tmp_path: Path) -> None:
    # Arrange
    _gravar_prepared(tmp_path, "{não é json")

    # Act
    with pytest.raises(PastaPreparadaError) as info:
        ler_pasta_preparada(tmp_path)

    # Assert
    assert isinstance(info.value.__cause__, ValueError)


def test_ler_pasta_preparada_with_a_file_says_it_is_not_a_dir(
    tmp_path: Path,
) -> None:
    """RNF-08 caminho que é arquivo: a mensagem diz que não é uma pasta."""
    # Arrange
    arquivo = tmp_path / "arquivo.txt"
    arquivo.write_text("x", encoding="utf-8")

    # Act
    with pytest.raises(PastaPreparadaError, match="não é uma pasta") as info:
        ler_pasta_preparada(arquivo)

    # Assert
    mensagem = str(info.value)
    assert str(arquivo) in mensagem
    assert "prepared.json" not in mensagem


# --------------------------------------------------- CHD da preparação atual
#: Matriz de três UCEs e duas formas, e o uce_meta.csv com uma UCE a mais, sem
#: forma ativa, que a CHD não classifica.
DTM = "uce_id;comida;enjoo\nA__uce0000;1;0\nA__uce0001;0;1\nB__uce0000;1;1\n"
META = ("uce_id;uci_id;tema;n_tokens;n_active\n"
        "A__uce0000;A;casa;12;5\nA__uce0001;A;casa;10;4\n"
        "B__uce0000;B;NA;11;6\nB__uce0001;B;NA;2;0\n")
CHD = ("uce_id;uci_id;tema;n_tokens;n_active;classe_py;classe_r\n"
       "A__uce0000;A;casa;12;5;1;1\nA__uce0001;A;casa;10;4;2;2\n"
       "B__uce0000;B;;11;6;1;0\n")


def _gravar_estudo(
    pasta: Path, *, dtm: str = DTM, meta: str = META, chd: str = CHD,
    comparison: str = '{"n_forms": 2}',
) -> Path:
    """Grava a matriz, o uce_meta.csv e a pasta chd/ de um estudo mínimo."""
    (pasta / "chd").mkdir()
    (pasta / "dtm.csv").write_text(dtm, encoding="utf-8")
    (pasta / "uce_meta.csv").write_text(meta, encoding="utf-8")
    (pasta / "chd" / "chd_classes.csv").write_text(chd, encoding="utf-8")
    (pasta / "chd" / "comparison.json").write_text(comparison, encoding="utf-8")
    return pasta


def test_chd_of_the_current_preparation_has_no_reason(tmp_path: Path) -> None:
    """RN-05 A CHD da pasta passa, com o "NA" que ela mesma grava vazio."""
    # Arrange
    pasta = _gravar_estudo(tmp_path)

    # Act
    motivo = motivo_chd_de_outra_preparacao(pasta)

    # Assert
    assert motivo is None
    exigir_chd_atual(pasta)


def test_chd_with_a_variable_named_like_a_chd_column_has_no_reason(
    tmp_path: Path,
) -> None:
    """A CHD sobrescreve a variável classe_py, e isso não é outra preparação."""
    # Arrange
    pasta = _gravar_estudo(
        tmp_path, meta=META.replace(";tema;", ";classe_py;"),
        chd=CHD.replace(";tema;", ";").replace(";casa;", ";")
        .replace("B;;", "B;"))

    # Act
    motivo = motivo_chd_de_outra_preparacao(pasta)

    # Assert
    assert motivo is None


@pytest.mark.parametrize(
    ("troca", "trecho"),
    [
        ({"dtm": DTM + "B__uce0001;1;0\n"}, "1 UCE da matriz sem classe"),
        ({"dtm": "".join(DTM.splitlines(keepends=True)[:-1])},
         "1 UCE classificada fora da matriz"),
        ({"meta": META.replace(";12;5", ";30;5")}, "n_tokens"),
        ({"meta": META.replace(";12;5", ";12;9")}, "n_active"),
        ({"meta": META.replace("A;casa;12", "A;rua;12")}, "tema"),
        ({"meta": META.replace(";tema;", ";grupo;")}, "variáveis"),
        ({"dtm": DTM.replace(";enjoo", "").replace(";0\n", "\n")
          .replace(";1\n", "\n")}, "1 forma"),
        ({"comparison": "{"}, "comparison.json"),
        ({"comparison": "{}"}, "comparison.json"),
    ],
    ids=["uce_nova", "uce_que_saiu", "n_tokens", "n_active", "valor_da_variavel",
         "coluna_nova", "min_freq", "comparison_ilegivel", "comparison_sem_chave"],
)
def test_chd_of_another_preparation_says_what_differs(
    tmp_path: Path, troca: dict[str, str], trecho: str,
) -> None:
    """RN-05 Cada diferença entre a CHD e a preparação sai no motivo."""
    # Arrange
    pasta = _gravar_estudo(tmp_path, **troca)

    # Act
    motivo = motivo_chd_de_outra_preparacao(pasta)

    # Assert
    assert motivo is not None
    assert trecho in motivo
    assert not any(valor in motivo for valor in ("casa", "rua", "A__uce"))


def test_exigir_chd_atual_with_another_preparation_asks_for_the_chd_again(
    tmp_path: Path,
) -> None:
    """RNF-08 A mensagem diz o motivo e manda refazer a CHD."""
    # Arrange
    pasta = _gravar_estudo(tmp_path, meta=META.replace(";12;5", ";30;5"))

    # Act
    with pytest.raises(PastaPreparadaError) as info:
        exigir_chd_atual(pasta)

    # Assert
    assert "n_tokens" in str(info.value)
    assert "run_chd.py" in str(info.value)


@pytest.mark.parametrize("ausente", [
    "chd/chd_classes.csv", "dtm.csv", "uce_meta.csv"])
def test_exigir_chd_atual_without_a_file_names_it(
    tmp_path: Path, ausente: str,
) -> None:
    """RNF-08 Sem a CHD ou sem a matriz, a mensagem diz o arquivo."""
    # Arrange
    pasta = _gravar_estudo(tmp_path)
    (pasta / ausente).unlink()

    # Act
    with pytest.raises(PastaPreparadaError) as info:
        exigir_chd_atual(pasta)

    # Assert
    assert ausente in str(info.value)
    assert ("run_chd.py" if "chd" in ausente else "run_prepare.py") in str(info.value)


def test_exigir_chd_atual_with_a_table_out_of_utf8_stops_with_error(
    tmp_path: Path,
) -> None:
    """RNF-08 Tabela ilegível para com PastaPreparadaError, sem traceback."""
    # Arrange
    pasta = _gravar_estudo(tmp_path)
    (pasta / "chd" / "chd_classes.csv").write_bytes(
        CHD.replace("casa", "praça").encode("latin-1"))

    # Act
    with pytest.raises(PastaPreparadaError) as info:
        exigir_chd_atual(pasta)

    # Assert
    assert "chd_classes.csv" in str(info.value)


def test_module_imports_without_pandas() -> None:
    """O ``run_embeddings.py`` usa o módulo num ambiente sem o pandas."""
    # Act
    process = subprocess.run(
        [sys.executable, "-c",
         "import sys; sys.modules['pandas'] = None; "
         "import labiialex_pipeline.pasta_preparada"],
        cwd=Path(__file__).resolve().parents[1],
        capture_output=True, text=True, check=False)

    # Assert
    assert process.returncode == 0, process.stderr
