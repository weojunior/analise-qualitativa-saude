"""Configuração do pytest: põe a raiz do repositório no caminho de importação.

O pacote labiialex_pipeline e os scripts run_*.py ficam na raiz do repositório.
Aqui também ficam as fixtures dos insumos sintéticos congelados em
``tests/fixtures/synth``, usados pelos testes da CHD, da AFC e das
especificidades.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from types import ModuleType

import numpy as np
import pandas as pd
import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]

if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

#: Insumos sintéticos congelados e saídas do R (origem no README da pasta).
SYNTH_DIR = Path(__file__).resolve().parent / "fixtures" / "synth"
#: Dicionário sintético (lexique e key.cfg) usado nas preparações dos testes.
FIXTURE_LEMA = Path(__file__).resolve().parent / "fixtures" / "lema"
#: Corpus sintético do repositório: 12 documentos e o metadata.csv.
CORPUS_SYNTH = REPO_ROOT / "corpus_synth"


def _read_csv(name: str, **kwargs: object) -> pd.DataFrame:
    """Lê um CSV da pasta de insumos sintéticos (separador ``;``, UTF-8)."""
    return pd.read_csv(SYNTH_DIR / name, sep=";", encoding="utf-8", **kwargs)


def _read_dtm(name: str) -> tuple[np.ndarray, list[str], list[str]]:
    """Lê uma matriz UCE x forma (coluna ``uce_id`` e uma coluna por forma)."""
    frame = _read_csv(name, dtype=str)
    matrix = frame.iloc[:, 1:].to_numpy(dtype=int)
    return matrix, list(frame.columns[1:]), frame["uce_id"].tolist()


@pytest.fixture(scope="session")
def synth_dtm() -> tuple[np.ndarray, list[str], list[str]]:
    """Matriz UCE x forma do corpus sintético.

    Returns:
        A matriz binária (60 UCEs x 50 formas), as formas e os IDs das UCEs.
    """
    return _read_dtm("dtm.csv")


@pytest.fixture(scope="session")
def aleat_dtm() -> tuple[np.ndarray, list[str], list[str]]:
    """Matriz aleatória com temas plantados, gerada por ``gerar_aleat.py``.

    Returns:
        A matriz binária (59 UCEs x 47 formas), as formas e os IDs das UCEs.
    """
    return _read_dtm("aleat_dtm.csv")


@pytest.fixture(scope="session")
def aleat_r_partitions() -> pd.DataFrame:
    """Partições do CHD.R da matriz aleatória para 2 a 6 classes.

    As classes vêm numeradas como no ``chd_reference.R``, com 0 para a UCE que
    ficou sem forma e saiu da classificação.
    """
    return _read_csv("aleat_chd_r_partitions.csv", dtype={"uce_id": str})


@pytest.fixture(scope="session")
def p35_dtm() -> tuple[np.ndarray, list[str], list[str]]:
    """Matriz pequena com empate exato de qui-quadrado no ``find.max``.

    Returns:
        A matriz binária (22 UCEs x 43 formas), as formas e os IDs das UCEs.
    """
    return _read_dtm("p35_dtm.csv")


@pytest.fixture(scope="session")
def p35_r_partitions() -> pd.DataFrame:
    """Partições do CHD.R da matriz p35 para 2 a 6 classes, numeradas como no
    ``chd_reference.R``."""
    return _read_csv("p35_chd_r_partitions.csv", dtype={"uce_id": str})


@pytest.fixture(scope="session")
def synth_r_selection() -> pd.DataFrame:
    """Seleção de classes do IRaMuTeQ no CHD.R sobre a matriz do corpus sintético.

    Saída do ``chd_reference.R`` com ``nbcl_p1`` 10 e ``mincl`` 6, classes
    numeradas por tamanho e 0 para a UCE que saiu da classificação.
    """
    return _read_csv("chd_r_selecao.csv", dtype={"uce_id": str})


@pytest.fixture(scope="session")
def aleat_r_selection() -> pd.DataFrame:
    """Seleção de classes do IRaMuTeQ no CHD.R sobre a matriz aleatória.

    Saída do ``chd_reference.R`` com ``nbcl_p1`` 10 e ``mincl`` 6, classes
    numeradas por tamanho e 0 para a UCE que saiu da classificação.
    """
    return _read_csv("aleat_chd_r_selecao.csv", dtype={"uce_id": str})


@pytest.fixture(scope="session")
def synth_meta() -> pd.DataFrame:
    """Metadados das UCEs do corpus sintético: entrevista (UCI) e tema."""
    return _read_csv("uce_meta.csv", dtype=str)


@pytest.fixture(scope="session")
def synth_r_partitions() -> pd.DataFrame:
    """Partições do CHD.R para 2 a 6 classes, colunas ``k2`` a ``k6``."""
    return _read_csv("chd_r_partitions.csv", dtype={"uce_id": str})


@pytest.fixture(scope="session")
def synth_table() -> Callable[[str], tuple[np.ndarray, list[str], list[str]]]:
    """Leitor das tabelas de contingência entregues ao R.

    Returns:
        Função que recebe o nome do arquivo e devolve a tabela, as formas
        (linhas) e as partes (colunas).
    """

    def _read(name: str) -> tuple[np.ndarray, list[str], list[str]]:
        frame = _read_csv(name, index_col=0)
        return frame.to_numpy(dtype=float), list(frame.index), list(frame.columns)

    return _read


@pytest.fixture(scope="session")
def synth_r_output() -> Callable[[str], pd.DataFrame]:
    """Leitor das saídas do R (ca e textometry) gravadas na pasta."""
    return _read_csv


@pytest.fixture(scope="module")
def base(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Pasta preparada e com a CHD feita, sem o R, para as etapas seguintes."""
    import run_chd
    import run_prepare
    from labiialex_pipeline import rscript

    raiz = tmp_path_factory.mktemp("manifesto_etapas")
    dicionario = raiz / "dicionario"
    dicionario.mkdir()
    for nome in ("lexique_pt.txt", "key.cfg"):
        shutil.copy(FIXTURE_LEMA / nome, dicionario / nome)
    saida = raiz / "saida"
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(rscript, "RSCRIPT", "rscript_que_nao_existe")
        mp.setattr(sys, "argv", [
            "run_prepare.py", "--corpus", str(CORPUS_SYNTH), "--out", str(saida),
            "--dictionaries", str(dicionario),
        ])
        assert run_prepare.main() == 0
        mp.setattr(sys, "argv", [
            "run_chd.py", "--prepared", str(saida), "--n-classes", "3",
        ])
        assert run_chd.main() == 0
    return saida


@pytest.fixture()
def preparada(base: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Cópia da pasta preparada, com o Rscript fora do caminho."""
    from labiialex_pipeline import rscript

    destino = tmp_path / "saida"
    shutil.copytree(base, destino)
    monkeypatch.setattr(rscript, "RSCRIPT", "rscript_que_nao_existe")
    return destino


@pytest.fixture()
def rodar(monkeypatch: pytest.MonkeyPatch) -> Callable[..., int]:
    """Roda o ``main()`` de um script run_*.py com ``sys.argv`` trocado.

    Returns:
        Função que recebe o módulo e os argumentos da linha de comando e
        devolve o código de saída do ``main()``.
    """

    def _rodar(modulo: ModuleType, *args: str) -> int:
        monkeypatch.setattr(sys, "argv", [modulo.__name__ + ".py", *args])
        return modulo.main()

    return _rodar


#: Variável de ambiente que transforma o pulo por falta do R em falha.
EXIGIR_R_ENV = "AQS_EXIGIR_R"


def _r_com_syuzhet() -> bool:
    """Diz se o Rscript está no PATH e tem o pacote syuzhet."""
    if shutil.which("Rscript") is None:
        return False
    check = subprocess.run(
        ["Rscript", "-e",
         "quit(status = !requireNamespace('syuzhet', quietly = TRUE))"],
        capture_output=True, text=True, check=False,
    )
    return check.returncode == 0


@pytest.fixture
def r_com_syuzhet(monkeypatch: pytest.MonkeyPatch) -> None:
    """Pula o teste sem o R e o syuzhet, e fixa o locale UTF-8 do processo.

    Com ``AQS_EXIGIR_R=1``, que o workflow ``referencia-r.yml`` define, a falta
    do R ou do syuzhet vira falha, para que um R mal instalado não passe como
    pulado.
    """
    if not _r_com_syuzhet():
        motivo = "sem o Rscript no PATH ou sem o pacote syuzhet"
        if os.environ.get(EXIGIR_R_ENV) == "1":
            pytest.fail(motivo)
        pytest.skip(motivo)
    monkeypatch.setenv("LC_ALL", "en_US.UTF-8")


#: Dimensão dos vetores do codificador falso dos embeddings.
DIMENSAO_FALSA = 16


class CodificadorFalso:
    """Codificador determinístico, sem modelo, no protocolo de ``embeddings``.

    Cada palavra (separada por espaço, em minúsculas) é um token, com id tirado
    do SHA-256 dela. O vetor de um bloco é a média de vetores pseudoaleatórios
    dos tokens, com semente igual ao id. Serve para a suíte rodar sem torch.

    Attributes:
        capacidade: tokens de conteúdo por bloco.
        descricao: o que vai para o JSON da etapa no lugar do modelo.
        blocos_recebidos: tamanho de cada bloco codificado, na ordem.
    """

    def __init__(self, capacidade: int = 1000) -> None:
        self.capacidade = capacidade
        self.descricao = {"id": "codificador-falso", "revisao": None,
                          "sha256_model_safetensors": None, "versoes": {}}
        self.blocos_recebidos: list[int] = []

    def tokenizar(self, texto: str) -> list[int]:
        import hashlib

        return [int(hashlib.sha256(p.lower().encode("utf-8")).hexdigest()[:8], 16)
                for p in texto.split()]

    def codificar_blocos(self, blocos: list[list[int]]) -> np.ndarray:
        saida = np.zeros((len(blocos), DIMENSAO_FALSA), dtype=np.float32)
        for i, bloco in enumerate(blocos):
            self.blocos_recebidos.append(len(bloco))
            for token in bloco:
                saida[i] += np.random.default_rng(token).standard_normal(DIMENSAO_FALSA)
            saida[i] /= max(len(bloco), 1)
        return saida


@pytest.fixture()
def codificador_falso() -> Callable[..., CodificadorFalso]:
    """Fábrica do codificador falso dos embeddings (recebe a capacidade)."""
    return CodificadorFalso


def pytest_configure(config: pytest.Config) -> None:
    """Registra a marca ``notebook`` do teste que executa o caderno."""
    config.addinivalue_line(
        "markers",
        "notebook: executa o caderno passo a passo com o nbclient (job do CI "
        "do caderno)",
    )
