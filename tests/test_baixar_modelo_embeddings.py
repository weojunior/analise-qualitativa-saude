# Requisitos: RIA-01, RNF-08
"""Testes do ``baixar_modelo_embeddings.py`` sem rede.

O download é trocado por uma função que devolve bytes de memória, e a lista do
modelo por arquivos pequenos com os hashes deles.
"""

from __future__ import annotations

import hashlib
import http.client
import io
import sys
import urllib.error
from collections.abc import Callable
from pathlib import Path

import pytest

import baixar_modelo_embeddings as baixar
from labiialex_pipeline import modelo_embeddings
from labiialex_pipeline.errors import EmbeddingError
from labiialex_pipeline.modelo_embeddings import (
    MODELO_ID,
    MODELO_REVISAO,
    ArquivoDoModelo,
)

#: Conteúdo dos dois arquivos falsos.
PESOS = b"pesos" * 1000
CONFIG = b'{"pooling": "mean"}'


def _arquivo(caminho: str, conteudo: bytes) -> ArquivoDoModelo:
    return ArquivoDoModelo(caminho, len(conteudo), hashlib.sha256(conteudo).hexdigest())


class _Resposta(io.BytesIO):
    """Resposta falsa do ``urlopen``, com o protocolo de contexto."""


def _abridor(
    conteudos: dict[str, bytes], chamadas: list[str],
) -> Callable[..., _Resposta]:
    """Devolve um ``urlopen`` falso que serve o conteúdo pela URL."""

    def _abrir(url: str, timeout: float) -> _Resposta:
        chamadas.append(url)
        nome = url.split(f"/resolve/{MODELO_REVISAO}/", 1)[1]
        return _Resposta(conteudos[nome])

    return _abrir


@pytest.fixture()
def lista_pequena(monkeypatch: pytest.MonkeyPatch) -> tuple[ArquivoDoModelo, ...]:
    """Troca a lista do modelo por dois arquivos pequenos."""
    lista = (_arquivo("model.safetensors", PESOS),
             _arquivo("1_Pooling/config.json", CONFIG))
    monkeypatch.setattr(modelo_embeddings, "ARQUIVOS_DO_MODELO", lista)
    return lista


def test_url_usa_a_revisao_fixada() -> None:
    # Act
    url = baixar.url_do_arquivo("1_Pooling/config.json")

    # Assert
    assert url == ("https://huggingface.co/" + MODELO_ID + "/resolve/"
                   + MODELO_REVISAO + "/1_Pooling/config.json")


def test_baixar_arquivo_grava_e_confere(tmp_path: Path) -> None:
    # Arrange
    arquivo = _arquivo("1_Pooling/config.json", CONFIG)
    chamadas: list[str] = []
    abrir = _abridor({arquivo.caminho: CONFIG}, chamadas)

    # Act
    baixou = baixar.baixar_arquivo(arquivo, tmp_path, abrir)

    # Assert
    assert baixou is True
    assert (tmp_path / "1_Pooling" / "config.json").read_bytes() == CONFIG
    assert len(chamadas) == 1
    assert not list(tmp_path.rglob("*.parcial"))


def test_baixar_arquivo_ja_conferido_nao_baixa_de_novo(tmp_path: Path) -> None:
    # Arrange
    arquivo = _arquivo("config.json", CONFIG)
    (tmp_path / "config.json").write_bytes(CONFIG)
    chamadas: list[str] = []

    # Act
    baixou = baixar.baixar_arquivo(arquivo, tmp_path, _abridor({}, chamadas))

    # Assert
    assert baixou is False
    assert chamadas == []


def test_baixar_arquivo_divergente_no_disco_e_trocado(tmp_path: Path) -> None:
    # Arrange
    arquivo = _arquivo("config.json", CONFIG)
    (tmp_path / "config.json").write_bytes(b"antigo")
    chamadas: list[str] = []
    abrir = _abridor({"config.json": CONFIG}, chamadas)

    # Act
    baixou = baixar.baixar_arquivo(arquivo, tmp_path, abrir)

    # Assert
    assert baixou is True
    assert (tmp_path / "config.json").read_bytes() == CONFIG


@pytest.mark.parametrize("servido", [b'{"pooling": "max!"}', CONFIG + b"\n"])
def test_baixar_arquivo_com_hash_ou_tamanho_errado_apaga_e_para(
    tmp_path: Path, servido: bytes,
) -> None:
    # Arrange
    arquivo = _arquivo("config.json", CONFIG)

    # Act / Assert
    with pytest.raises(EmbeddingError, match="apagado"):
        baixar.baixar_arquivo(arquivo, tmp_path,
                              _abridor({"config.json": servido}, []))
    assert list(tmp_path.iterdir()) == []


def test_baixar_arquivo_com_erro_de_rede_para_sem_deixar_parcial(
    tmp_path: Path,
) -> None:
    """RIA-01 Falha de rede não deixa arquivo com o nome final."""
    # Arrange
    arquivo = _arquivo("config.json", CONFIG)

    def _falha(url: str, timeout: float) -> _Resposta:
        raise urllib.error.URLError("CERTIFICATE_VERIFY_FAILED")

    # Act / Assert
    with pytest.raises(EmbeddingError, match="CERTIFICATE_VERIFY_FAILED"):
        baixar.baixar_arquivo(arquivo, tmp_path, _falha)
    assert list(tmp_path.rglob("*")) == []


class _RespostaQueCai(io.BytesIO):
    """Resposta que corta a conexão no meio da leitura."""

    def read(self, tamanho: int | None = -1) -> bytes:
        raise http.client.IncompleteRead(b"meio")


class _RespostaSemFim:
    """Resposta que nunca termina e conta os bytes entregues."""

    def __init__(self) -> None:
        self.entregues = 0

    def __enter__(self) -> _RespostaSemFim:
        return self

    def __exit__(self, *args: object) -> None:
        return None

    def read(self, tamanho: int) -> bytes:
        self.entregues += tamanho
        if self.entregues > 50 * tamanho:
            raise AssertionError("o download não parou no tamanho esperado")
        return b"x" * tamanho


def test_baixar_arquivo_com_conexao_cortada_para_sem_deixar_parcial(
    tmp_path: Path,
) -> None:
    """RNF-08 IncompleteRead vira EmbeddingError, sem arquivo no disco."""
    # Arrange
    arquivo = _arquivo("1_Pooling/config.json", CONFIG)

    # Act / Assert
    with pytest.raises(EmbeddingError, match="falha ao baixar"):
        baixar.baixar_arquivo(arquivo, tmp_path,
                              lambda url, timeout: _RespostaQueCai())
    assert list(tmp_path.rglob("*")) == []


def test_baixar_arquivo_que_nao_renomeia_para_sem_deixar_parcial(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """RNF-08 Falha ao trocar o .parcial pelo nome final vira EmbeddingError."""
    # Arrange
    arquivo = _arquivo("1_Pooling/config.json", CONFIG)

    def _falha(origem: object, alvo: object) -> None:
        raise PermissionError("sem permissão")

    monkeypatch.setattr(baixar.os, "replace", _falha)

    # Act / Assert
    with pytest.raises(EmbeddingError, match="sem permissão"):
        baixar.baixar_arquivo(arquivo, tmp_path,
                              _abridor({"1_Pooling/config.json": CONFIG}, []))
    assert list(tmp_path.rglob("*")) == []


def test_baixar_arquivo_para_de_ler_quando_passa_do_tamanho_esperado(
    tmp_path: Path,
) -> None:
    """RIA-01 O download não lê além do tamanho fixo do arquivo."""
    # Arrange
    arquivo = _arquivo("config.json", CONFIG)
    resposta = _RespostaSemFim()

    # Act / Assert
    with pytest.raises(EmbeddingError, match="apagado"):
        baixar.baixar_arquivo(arquivo, tmp_path, lambda url, timeout: resposta)
    assert resposta.entregues <= len(CONFIG) + modelo_embeddings.PEDACO_DE_LEITURA
    assert list(tmp_path.iterdir()) == []


def test_main_com_conexao_cortada_sai_com_codigo_2(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, rodar: Callable[..., int],
    capsys: pytest.CaptureFixture[str], lista_pequena: tuple[ArquivoDoModelo, ...],
) -> None:
    """RNF-08 Conexão cortada termina com ERRO e código 2, sem traceback."""
    # Arrange
    class _Truststore:
        @staticmethod
        def inject_into_ssl() -> None:
            return None

    monkeypatch.setitem(sys.modules, "truststore", _Truststore)
    monkeypatch.setattr(baixar, "ABRIR_URL",
                        lambda url, timeout: _RespostaQueCai())

    # Act
    codigo = rodar(baixar, "--destino", str(tmp_path / "m"))

    # Assert
    erro = capsys.readouterr().err
    assert codigo == 2
    assert erro.startswith("ERRO: ")
    assert "Traceback" not in erro


def test_baixar_modelo_baixa_todos_da_lista(
    tmp_path: Path, lista_pequena: tuple[ArquivoDoModelo, ...],
) -> None:
    # Arrange
    chamadas: list[str] = []
    abrir = _abridor(
        {"model.safetensors": PESOS, "1_Pooling/config.json": CONFIG}, chamadas)

    # Act
    estados = baixar.baixar_modelo(tmp_path, abrir)

    # Assert
    assert estados == [("model.safetensors", True), ("1_Pooling/config.json", True)]
    obtido = modelo_embeddings.conferir_pasta_do_modelo(tmp_path)
    assert obtido == lista_pequena[0].sha256


def test_main_sem_truststore_para_com_codigo_2(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, rodar: Callable[..., int],
    capsys: pytest.CaptureFixture[str],
) -> None:
    # Arrange
    monkeypatch.setitem(sys.modules, "truststore", None)

    # Act
    codigo = rodar(baixar, "--destino", str(tmp_path / "m"))

    # Assert
    assert codigo == 2
    erro = capsys.readouterr().err
    assert erro.startswith("ERRO: ")
    assert "requirements_embeddings.txt" in erro
    assert "Traceback" not in erro
    assert not (tmp_path / "m").exists()


def test_main_baixa_com_truststore_e_diz_a_pasta(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, rodar: Callable[..., int],
    capsys: pytest.CaptureFixture[str], lista_pequena: tuple[ArquivoDoModelo, ...],
) -> None:
    # Arrange
    injetado: list[bool] = []

    class _Truststore:
        @staticmethod
        def inject_into_ssl() -> None:
            injetado.append(True)

    monkeypatch.setitem(sys.modules, "truststore", _Truststore)
    monkeypatch.setattr(baixar, "ABRIR_URL", _abridor(
        {"model.safetensors": PESOS, "1_Pooling/config.json": CONFIG}, []))
    destino = tmp_path / "m"

    # Act
    codigo = rodar(baixar, "--destino", str(destino))

    # Assert
    assert codigo == 0
    assert injetado == [True]
    saida = capsys.readouterr().out
    assert "model.safetensors: baixado e conferido" in saida
    assert str(destino) in saida


def test_main_com_erro_de_download_sai_com_codigo_2(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, rodar: Callable[..., int],
    capsys: pytest.CaptureFixture[str], lista_pequena: tuple[ArquivoDoModelo, ...],
) -> None:
    # Arrange
    class _Truststore:
        @staticmethod
        def inject_into_ssl() -> None:
            return None

    monkeypatch.setitem(sys.modules, "truststore", _Truststore)
    monkeypatch.setattr(baixar, "ABRIR_URL", _abridor(
        {"model.safetensors": b"errado", "1_Pooling/config.json": CONFIG}, []))

    # Act
    codigo = rodar(baixar, "--destino", str(tmp_path / "m"))

    # Assert
    assert codigo == 2
    assert capsys.readouterr().err.startswith("ERRO: ")


def test_script_nao_usa_huggingface_hub() -> None:
    # Arrange
    texto = Path(baixar.__file__).read_text(encoding="utf-8")

    # Assert
    assert "huggingface_hub" not in texto
    assert "snapshot_download" not in texto
