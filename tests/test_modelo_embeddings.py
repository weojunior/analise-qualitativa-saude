# Requisitos: RN-41, RIA-01, RNF-08
"""Testes da identidade, da conferência e da carga do modelo de embeddings.

Nenhum teste daqui baixa nem carrega o modelo real: a pasta do modelo é
montada com arquivos pequenos e o ``ARQUIVOS_DO_MODELO`` é trocado por uma
lista com os hashes deles. O teste com o modelo real fica em
``tests/test_embeddings_modelo_real.py``, pulado sem ``AQS_MODELO_EMBEDDINGS``.
"""

from __future__ import annotations

import hashlib
import os
import sys
import types
from pathlib import Path

import pytest

from labiialex_pipeline import modelo_embeddings
from labiialex_pipeline.errors import EmbeddingError, PipelineError
from labiialex_pipeline.modelo_embeddings import (
    ARQUIVO_DOS_PESOS,
    ARQUIVOS_DO_MODELO,
    DISTRIBUICOES_DO_MODELO,
    MODELO_ID,
    MODELO_REVISAO,
    VARIAVEIS_OFFLINE,
    ArquivoDoModelo,
    carregar_codificador,
    conferir_pasta_do_modelo,
    fixar_modo_offline,
    pasta_padrao_do_modelo,
    sha256_do_arquivo,
    versoes_das_dependencias,
)

#: Conteúdo dos arquivos do modelo falso.
CONTEUDO_PESOS = b"pesos falsos do modelo"
CONTEUDO_CONFIG = b'{"falso": true}'
#: Extensões de arquivo de modelo que não podem entrar na lista (pickle,
#: TensorFlow, ONNX, OpenVINO).
EXTENSOES_PROIBIDAS = (".bin", ".h5", ".onnx", ".xml", ".pt", ".pth", ".pkl")


def _arquivo(caminho: str, conteudo: bytes) -> ArquivoDoModelo:
    return ArquivoDoModelo(caminho, len(conteudo), hashlib.sha256(conteudo).hexdigest())


@pytest.fixture()
def modelo_falso(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Pasta com dois arquivos pequenos e a lista do modelo apontando para eles."""
    pasta = tmp_path / "modelo"
    (pasta / "1_Pooling").mkdir(parents=True)
    (pasta / ARQUIVO_DOS_PESOS).write_bytes(CONTEUDO_PESOS)
    (pasta / "1_Pooling" / "config.json").write_bytes(CONTEUDO_CONFIG)
    monkeypatch.setattr(modelo_embeddings, "ARQUIVOS_DO_MODELO", (
        _arquivo(ARQUIVO_DOS_PESOS, CONTEUDO_PESOS),
        _arquivo("1_Pooling/config.json", CONTEUDO_CONFIG),
    ))
    return pasta


# ------------------------------------------------------------ identidade


def test_modelo_fixa_id_e_revisao_do_brief() -> None:
    # Assert
    assert MODELO_ID == "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
    assert MODELO_REVISAO == "e8f8c211226b894fcb81acc59f3b34ba3efd5f42"


def test_lista_do_modelo_traz_os_nove_arquivos_com_safetensors() -> None:
    # Act
    caminhos = {arquivo.caminho for arquivo in ARQUIVOS_DO_MODELO}

    # Assert
    assert caminhos == {
        "modules.json", "config_sentence_transformers.json",
        "sentence_bert_config.json", "1_Pooling/config.json", "config.json",
        "tokenizer_config.json", "special_tokens_map.json", "tokenizer.json",
        "model.safetensors",
    }


def test_lista_do_modelo_nao_traz_pickle_tensorflow_nem_onnx() -> None:
    """RIA-01 Só safetensors, sem pickle, TensorFlow nem ONNX."""
    # Assert
    for arquivo in ARQUIVOS_DO_MODELO:
        assert not arquivo.caminho.endswith(EXTENSOES_PROIBIDAS), arquivo.caminho


def test_lista_do_modelo_traz_os_hashes_conferidos_dos_pesos() -> None:
    # Arrange
    por_caminho = {arquivo.caminho: arquivo for arquivo in ARQUIVOS_DO_MODELO}

    # Assert
    assert por_caminho["model.safetensors"] == ArquivoDoModelo(
        "model.safetensors", 470_641_600,
        "eaa086f0ffee582aeb45b36e34cdd1fe2d6de2bef61f8a559a1bbc9bd955917b")
    assert por_caminho["tokenizer.json"] == ArquivoDoModelo(
        "tokenizer.json", 9_081_518,
        "2c3387be76557bd40970cec13153b3bbf80407865484b209e655e5e4729076b8")
    assert all(len(a.sha256) == 64 for a in ARQUIVOS_DO_MODELO)


def test_pasta_padrao_fica_no_cache_do_usuario_com_id_e_revisao() -> None:
    # Act
    pasta = pasta_padrao_do_modelo()

    # Assert
    assert pasta == (Path.home() / ".cache" / "aqs" / "modelos" / MODELO_ID
                     / MODELO_REVISAO)


# ------------------------------------------------------------ conferência


def test_sha256_do_arquivo_bate_com_hashlib(tmp_path: Path) -> None:
    # Arrange
    caminho = tmp_path / "a.bin"
    caminho.write_bytes(b"x" * 3_000_000)

    # Act
    obtido = sha256_do_arquivo(caminho)

    # Assert
    assert obtido == hashlib.sha256(b"x" * 3_000_000).hexdigest()


def test_conferir_pasta_devolve_o_hash_dos_pesos(modelo_falso: Path) -> None:
    # Act
    obtido = conferir_pasta_do_modelo(modelo_falso)

    # Assert
    assert obtido == hashlib.sha256(CONTEUDO_PESOS).hexdigest()


def test_conferir_pasta_ausente_para_e_sugere_o_download(tmp_path: Path) -> None:
    # Act / Assert
    with pytest.raises(EmbeddingError, match="baixar_modelo_embeddings.py"):
        conferir_pasta_do_modelo(tmp_path / "nao_existe")


def test_conferir_pasta_sem_um_arquivo_diz_qual(modelo_falso: Path) -> None:
    # Arrange
    (modelo_falso / "1_Pooling" / "config.json").unlink()

    # Act / Assert
    with pytest.raises(EmbeddingError, match=r"1_Pooling/config\.json"):
        conferir_pasta_do_modelo(modelo_falso)


def test_conferir_pasta_com_hash_errado_para(modelo_falso: Path) -> None:
    # Arrange: mesmo tamanho, conteúdo diferente
    (modelo_falso / ARQUIVO_DOS_PESOS).write_bytes(b"P" * len(CONTEUDO_PESOS))

    # Act / Assert
    with pytest.raises(EmbeddingError, match="SHA-256"):
        conferir_pasta_do_modelo(modelo_falso)


def test_conferir_pasta_com_tamanho_errado_para(modelo_falso: Path) -> None:
    # Arrange
    (modelo_falso / ARQUIVO_DOS_PESOS).write_bytes(CONTEUDO_PESOS + b"!")

    # Act / Assert
    with pytest.raises(EmbeddingError, match="tamanho"):
        conferir_pasta_do_modelo(modelo_falso)


def test_conferir_pasta_que_e_arquivo_para(tmp_path: Path) -> None:
    # Arrange
    caminho = tmp_path / "modelo"
    caminho.write_text("x", encoding="utf-8")

    # Act / Assert
    with pytest.raises(EmbeddingError, match="não é uma pasta"):
        conferir_pasta_do_modelo(caminho)


def test_embedding_error_e_pipeline_error() -> None:
    # Assert
    assert issubclass(EmbeddingError, PipelineError)


# ------------------------------------------------------------ sem rede


def test_fixar_modo_offline_liga_as_duas_variaveis(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Arrange
    for nome in VARIAVEIS_OFFLINE:
        monkeypatch.delenv(nome, raising=False)

    # Act
    fixar_modo_offline()

    # Assert
    assert VARIAVEIS_OFFLINE == ("HF_HUB_OFFLINE", "TRANSFORMERS_OFFLINE")
    assert all(os.environ[nome] == "1" for nome in VARIAVEIS_OFFLINE)


def test_fixar_modo_offline_sobrescreve_valor_zero(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Arrange
    for nome in VARIAVEIS_OFFLINE:
        monkeypatch.setenv(nome, "0")

    # Act
    fixar_modo_offline()

    # Assert
    assert all(os.environ[nome] == "1" for nome in VARIAVEIS_OFFLINE)


# ------------------------------------------------------------ dependências


def test_versoes_das_dependencias_traz_as_quatro_em_ordem() -> None:
    # Act
    versoes = versoes_das_dependencias()

    # Assert
    assert DISTRIBUICOES_DO_MODELO == (
        "sentence-transformers", "tokenizers", "torch", "transformers")
    assert list(versoes) == list(DISTRIBUICOES_DO_MODELO)


def test_versoes_das_dependencias_da_none_sem_o_pacote(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Arrange
    import importlib.metadata

    def _sem_pacote(nome: str) -> str:
        raise importlib.metadata.PackageNotFoundError(nome)

    monkeypatch.setattr(importlib.metadata, "version", _sem_pacote)

    # Act
    versoes = versoes_das_dependencias()

    # Assert
    assert set(versoes.values()) == {None}


def test_carregar_sem_sentence_transformers_pede_o_requirements(
    modelo_falso: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Arrange: None em sys.modules faz o import levantar ImportError
    monkeypatch.setitem(sys.modules, "sentence_transformers", None)

    # Act / Assert
    with pytest.raises(EmbeddingError,
                       match="instale requirements_embeddings.txt"):
        carregar_codificador(modelo_falso, threads=1)


def test_carregar_confere_a_pasta_antes_da_dependencia(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Arrange
    monkeypatch.setitem(sys.modules, "sentence_transformers", None)

    # Act / Assert
    with pytest.raises(EmbeddingError, match="baixar_modelo_embeddings.py"):
        carregar_codificador(tmp_path / "nao_existe", threads=1)


def test_carregar_liga_o_modo_offline_antes_de_importar(
    modelo_falso: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """RIA-01 O modo offline vale antes da importação."""
    # Arrange
    for nome in VARIAVEIS_OFFLINE:
        monkeypatch.delenv(nome, raising=False)
    monkeypatch.setitem(sys.modules, "sentence_transformers", None)

    # Act
    with pytest.raises(EmbeddingError):
        carregar_codificador(modelo_falso, threads=1)

    # Assert
    assert all(os.environ[nome] == "1" for nome in VARIAVEIS_OFFLINE)


def test_carregar_passa_as_threads_ao_torch_e_abre_so_arquivo_local(
    modelo_falso: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """RIA-01 O torch recebe o --threads e o modelo abre só do disco."""
    # Arrange
    threads_recebidas: list[int] = []
    argumentos: list[dict[str, object]] = []

    def _abrir(caminho: str, **kwargs: object) -> None:
        argumentos.append(kwargs)
        raise OSError("modelo falso")

    monkeypatch.setitem(sys.modules, "torch", types.SimpleNamespace(
        set_num_threads=threads_recebidas.append))
    monkeypatch.setitem(sys.modules, "sentence_transformers",
                        types.SimpleNamespace(SentenceTransformer=_abrir))

    # Act
    with pytest.raises(EmbeddingError, match="não abriu"):
        carregar_codificador(modelo_falso, threads=3)

    # Assert
    assert threads_recebidas == [3]
    assert argumentos == [{"device": "cpu", "local_files_only": True,
                           "trust_remote_code": False,
                           "model_kwargs": {"use_safetensors": True}}]


@pytest.mark.parametrize("threads", [0, -1])
def test_carregar_com_threads_menor_que_um_para(
    modelo_falso: Path, threads: int,
) -> None:
    # Act / Assert
    with pytest.raises(EmbeddingError, match="threads"):
        carregar_codificador(modelo_falso, threads=threads)


def test_requirements_embeddings_fixa_os_sete_diretos_nas_versoes_do_lock() -> None:
    # Arrange
    raiz = Path(__file__).resolve().parents[1]
    diretos = [linha for linha in (raiz / "requirements_embeddings.txt")
               .read_text(encoding="utf-8").splitlines()
               if linha and not linha.startswith("#")]
    texto_do_lock = (raiz / "requirements_embeddings.lock.txt").read_text(
        encoding="utf-8")
    lock = {linha.split(" ", 1)[0] for linha in texto_do_lock.splitlines()
            if linha and not linha.startswith("#")}
    requirements = (raiz / "requirements.txt").read_text(encoding="utf-8")

    # Assert
    assert len(diretos) == 7
    assert all("==" in linha for linha in diretos)
    assert set(diretos) <= lock
    assert {d.split("==")[0] for d in diretos} >= set(DISTRIBUICOES_DO_MODELO)
    assert "torch" not in requirements
    assert "sentence-transformers" not in requirements
