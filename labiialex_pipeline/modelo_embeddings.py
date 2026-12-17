"""Identidade, conferência e carga do modelo de embeddings (B6-1, RN-41).

O modelo é o ``paraphrase-multilingual-MiniLM-L12-v2`` do sentence-transformers
(Apache-2.0), na revisão fixada em ``MODELO_REVISAO``. Os arquivos ficam numa
pasta local, baixada pelo ``baixar_modelo_embeddings.py``, e cada um é
conferido pelo tamanho e pelo SHA-256 antes da carga. A lista traz só os
arquivos de que o ``SentenceTransformer`` precisa, com os pesos em safetensors
(nunca ``pytorch_model.bin``, ``tf_model.h5`` nem ONNX).

A carga não usa a rede: ``HF_HUB_OFFLINE`` e ``TRANSFORMERS_OFFLINE`` valem 1
antes da importação do sentence-transformers, e o modelo abre com
``local_files_only``, ``trust_remote_code=False`` e ``use_safetensors``.

O sentence-transformers e o torch ficam fora do ``requirements.txt`` (estão no
``requirements_embeddings.txt``). A importação fica dentro de
``carregar_codificador``, e a falta deles dá ``EmbeddingError``. A suíte de
testes do CI roda sem eles, com um codificador falso.
"""

from __future__ import annotations

import hashlib
import importlib.metadata
import os
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np

from .errors import EmbeddingError

#: Modelo do Hugging Face e a revisão (commit) fixada, conferida em 16/12/2026.
MODELO_ID = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
MODELO_REVISAO = "e8f8c211226b894fcb81acc59f3b34ba3efd5f42"
#: Licença declarada no cartão do modelo.
MODELO_LICENCA = "Apache-2.0"
#: Arquivo dos pesos, cujo SHA-256 vai para o JSON da etapa.
ARQUIVO_DOS_PESOS = "model.safetensors"
#: Pasta padrão do modelo, abaixo da pasta pessoal: ``<id>/<revisão>``.
PASTA_DOS_MODELOS = Path(".cache") / "aqs" / "modelos"
#: Variáveis que proíbem o huggingface_hub e o transformers de usar a rede.
VARIAVEIS_OFFLINE: tuple[str, ...] = ("HF_HUB_OFFLINE", "TRANSFORMERS_OFFLINE")
VALOR_OFFLINE = "1"
#: Distribuições cuja versão entra no JSON e no manifesto da etapa, em ordem
#: alfabética. Ficam fora de ``manifesto.PACOTES_PYTHON``, para não mudar o
#: manifesto das outras etapas.
DISTRIBUICOES_DO_MODELO: tuple[str, ...] = (
    "sentence-transformers", "tokenizers", "torch", "transformers",
)
#: Tamanho do pedaço lido de cada vez no cálculo do SHA-256.
PEDACO_DE_LEITURA = 1 << 20
#: Blocos codificados por vez pelo modelo.
BLOCOS_POR_LOTE = 16
#: Palavra usada para descobrir os tokens especiais do tokenizador.
PALAVRA_DE_SONDA = "casa"
#: Mensagens.
MSG_BAIXE = "rode o baixar_modelo_embeddings.py (ver o README)"
MSG_INSTALE = (
    "o sentence-transformers não está instalado; instale "
    "requirements_embeddings.txt num ambiente separado (ver o README)"
)


@dataclass(frozen=True)
class ArquivoDoModelo:
    """Um arquivo do modelo e o que se espera dele.

    Attributes:
        caminho: caminho relativo à pasta do modelo, com ``/``.
        tamanho: tamanho em bytes.
        sha256: SHA-256 em hexadecimal minúsculo.
    """

    caminho: str
    tamanho: int
    sha256: str


#: Arquivos necessários, na revisão fixada. Os dois grandes têm o SHA-256 do
#: ``lfs.oid`` da API do Hugging Face; os sete pequenos, o SHA-256 calculado
#: sobre o arquivo lido, conferido contra o SHA-1 do blob git (relatório de
#: segurança do B6-1, 17/12/2026).
ARQUIVOS_DO_MODELO: tuple[ArquivoDoModelo, ...] = (
    ArquivoDoModelo(
        "modules.json", 229,
        "8f4b264b80206c830bebbdcae377e137925650a433b689343a63bdc9b3145460"),
    ArquivoDoModelo(
        "config_sentence_transformers.json", 122,
        "b8c64b5cece00d8424b4896ea75b512b6008576088497609dfeb6bd63e6d36b8"),
    ArquivoDoModelo(
        "sentence_bert_config.json", 53,
        "70f4448f31320443fe3557cacea5abf2dcc4915dda8c80646bec9f3bb0aa5a1f"),
    ArquivoDoModelo(
        "1_Pooling/config.json", 190,
        "4be450dde3b0273bb9787637cfbd28fe04a7ba6ab9d36ac48e92b11e350ffc23"),
    ArquivoDoModelo(
        "config.json", 645,
        "6300193cb75e01cf80c96decef7187dfb33094d97cc1490b7ead6ff134476e4e"),
    ArquivoDoModelo(
        "tokenizer_config.json", 526,
        "5036ea374ffedd706e3bef33e2e0d6953cb868ef8a490e76e32ba0faa37a6b9b"),
    ArquivoDoModelo(
        "special_tokens_map.json", 239,
        "378eb3bf733eb16e65792d7e3fda5b8a4631387ca04d2015199c4d4f22ae554d"),
    ArquivoDoModelo(
        "tokenizer.json", 9_081_518,
        "2c3387be76557bd40970cec13153b3bbf80407865484b209e655e5e4729076b8"),
    ArquivoDoModelo(
        "model.safetensors", 470_641_600,
        "eaa086f0ffee582aeb45b36e34cdd1fe2d6de2bef61f8a559a1bbc9bd955917b"),
)


def pasta_padrao_do_modelo() -> Path:
    """Dá a pasta padrão do modelo: ``~/.cache/aqs/modelos/<id>/<revisão>``.

    Returns:
        O caminho absoluto, abaixo da pasta pessoal do usuário.
    """
    return Path.home() / PASTA_DOS_MODELOS / MODELO_ID / MODELO_REVISAO


def fixar_modo_offline() -> None:
    """Liga ``HF_HUB_OFFLINE`` e ``TRANSFORMERS_OFFLINE`` no processo.

    Vale para as importações seguintes do huggingface_hub e do transformers,
    que leem as variáveis ao serem importados. O valor que o usuário tenha
    posto é sobrescrito.
    """
    for nome in VARIAVEIS_OFFLINE:
        os.environ[nome] = VALOR_OFFLINE


def sha256_do_arquivo(caminho: Path) -> str:
    """Calcula o SHA-256 de um arquivo, lido em pedaços.

    Args:
        caminho: arquivo a ler.

    Returns:
        O SHA-256 em hexadecimal minúsculo.
    """
    resumo = hashlib.sha256()
    with caminho.open("rb") as arquivo:
        for pedaco in iter(lambda: arquivo.read(PEDACO_DE_LEITURA), b""):
            resumo.update(pedaco)
    return resumo.hexdigest()


def conferir_pasta_do_modelo(pasta: Path) -> str:
    """Confere se a pasta tem cada arquivo do modelo, com tamanho e SHA-256.

    O tamanho é conferido em todos os arquivos antes do primeiro hash, para o
    erro mais comum (download interrompido) aparecer sem ler 470 MB.

    Args:
        pasta: pasta do modelo.

    Returns:
        O SHA-256 dos pesos (``model.safetensors``).

    Raises:
        EmbeddingError: a pasta não existe ou não é pasta, falta um arquivo,
            ou um arquivo tem tamanho ou SHA-256 diferente do esperado. A
            mensagem diz o arquivo do modelo e sugere o download.
    """
    if not pasta.exists():
        raise EmbeddingError(
            f"o modelo de embeddings não está em {pasta}; {MSG_BAIXE}")
    if not pasta.is_dir():
        raise EmbeddingError(f"{pasta} não é uma pasta; o --modelo deve ser a "
                             f"pasta do modelo baixado ({MSG_BAIXE})")
    arquivos = ARQUIVOS_DO_MODELO
    for arquivo in arquivos:
        caminho = pasta / arquivo.caminho
        if not caminho.is_file():
            raise EmbeddingError(f"falta o arquivo {arquivo.caminho} do modelo em "
                                 f"{pasta}; {MSG_BAIXE}")
        if caminho.stat().st_size != arquivo.tamanho:
            raise EmbeddingError(
                f"o arquivo {arquivo.caminho} do modelo tem tamanho diferente do "
                f"esperado ({arquivo.tamanho} bytes); {MSG_BAIXE}")
    sha_dos_pesos = ""
    for arquivo in arquivos:
        obtido = sha256_do_arquivo(pasta / arquivo.caminho)
        if obtido != arquivo.sha256:
            raise EmbeddingError(
                f"o arquivo {arquivo.caminho} do modelo tem SHA-256 diferente do "
                f"esperado; apague a pasta {pasta} e {MSG_BAIXE}")
        if arquivo.caminho == ARQUIVO_DOS_PESOS:
            sha_dos_pesos = obtido
    return sha_dos_pesos


def versoes_das_dependencias() -> dict[str, str | None]:
    """Lê a versão das dependências do modelo pelo metadado, sem importá-las.

    Returns:
        A versão de cada distribuição de ``DISTRIBUICOES_DO_MODELO``, na ordem
        da tupla, ou None quando não está instalada.
    """
    versoes: dict[str, str | None] = {}
    for nome in DISTRIBUICOES_DO_MODELO:
        try:
            versoes[nome] = importlib.metadata.version(nome)
        except importlib.metadata.PackageNotFoundError:
            versoes[nome] = None
    return versoes


class CodificadorSentenceTransformers:
    """Codificador sobre o ``SentenceTransformer`` carregado da pasta local.

    Codifica blocos de ids de token já divididos (sem truncar): cada bloco
    ganha os tokens especiais do tokenizador e passa pelo modelo inteiro
    (transformer e pooling por média), como o ``SentenceTransformer.encode``
    faria com o texto do bloco.

    Attributes:
        capacidade: tokens de conteúdo por bloco, o ``max_seq_length`` do
            modelo menos os tokens especiais.
        descricao: modelo, revisão, SHA-256 dos pesos e versões, para o JSON.
    """

    def __init__(self, modelo: Any, torch: Any, sha_dos_pesos: str) -> None:
        """Guarda o modelo e calcula a capacidade do bloco.

        Args:
            modelo: o ``SentenceTransformer`` carregado.
            torch: o módulo torch já importado.
            sha_dos_pesos: SHA-256 do ``model.safetensors`` conferido.
        """
        self._modelo = modelo
        self._torch = torch
        self._tokenizador = modelo.tokenizer
        self._prefixo, self._sufixo = _tokens_especiais(self._tokenizador)
        self._preenchimento = int(self._tokenizador.pad_token_id)
        self.capacidade = (int(modelo.max_seq_length) - len(self._prefixo)
                           - len(self._sufixo))
        self.descricao: dict[str, Any] = {
            "id": MODELO_ID,
            "revisao": MODELO_REVISAO,
            "licenca": MODELO_LICENCA,
            "sha256_model_safetensors": sha_dos_pesos,
            "max_seq_length": int(modelo.max_seq_length),
            "versoes": versoes_das_dependencias(),
        }

    def tokenizar(self, texto: str) -> list[int]:
        """Ids dos tokens de conteúdo do texto, sem especiais e sem truncar.

        Args:
            texto: texto da UCE.

        Returns:
            Os ids, na ordem do texto.
        """
        return list(self._tokenizador(
            texto, add_special_tokens=False, truncation=False, verbose=False,
        )["input_ids"])

    def codificar_blocos(self, blocos: Sequence[Sequence[int]]) -> np.ndarray:
        """Vetor de cada bloco de ids, pelo transformer e pelo pooling do modelo.

        Args:
            blocos: blocos de ids de conteúdo, cada um com no máximo
                ``capacidade`` ids.

        Returns:
            Matriz ``len(blocos) x dimensão`` em float32, sem normalizar.
        """
        saidas: list[np.ndarray] = []
        for inicio in range(0, len(blocos), BLOCOS_POR_LOTE):
            entrada = self._montar_lote(blocos[inicio:inicio + BLOCOS_POR_LOTE])
            with self._torch.inference_mode():
                saida = self._modelo(entrada)["sentence_embedding"]
            saidas.append(saida.detach().cpu().numpy().astype(np.float32))
        return np.vstack(saidas)

    def _montar_lote(self, blocos: Sequence[Sequence[int]]) -> dict[str, Any]:
        """Monta os tensores de um lote: especiais, preenchimento e máscara.

        Args:
            blocos: blocos de ids de conteúdo do lote.

        Returns:
            ``input_ids`` e ``attention_mask``, as chaves que o
            ``SentenceTransformer`` monta, com o preenchimento à direita até o
            maior bloco do lote.
        """
        sequencias = [self._prefixo + list(b) + self._sufixo for b in blocos]
        maior = max(len(s) for s in sequencias)
        ids = [s + [self._preenchimento] * (maior - len(s)) for s in sequencias]
        mascara = [[1] * len(s) + [0] * (maior - len(s)) for s in sequencias]
        torch = self._torch
        return {
            "input_ids": torch.tensor(ids, dtype=torch.long),
            "attention_mask": torch.tensor(mascara, dtype=torch.long),
        }


def _tokens_especiais(tokenizador: Any) -> tuple[list[int], list[int]]:
    """Descobre os tokens especiais que o tokenizador põe antes e depois.

    Compara a tokenização de uma palavra com e sem os especiais. Não depende
    de ``build_inputs_with_special_tokens``, que o transformers 5 tirou do
    tokenizador rápido.

    Args:
        tokenizador: tokenizador do modelo.

    Returns:
        Os ids do prefixo e do sufixo (no XLM-R, ``<s>`` e ``</s>``).

    Raises:
        EmbeddingError: a tokenização sem especiais não aparece dentro da
            tokenização com especiais.
    """
    com = list(tokenizador(PALAVRA_DE_SONDA, add_special_tokens=True)["input_ids"])
    sem = list(tokenizador(PALAVRA_DE_SONDA, add_special_tokens=False)["input_ids"])
    for inicio in range(len(com) - len(sem) + 1):
        if com[inicio:inicio + len(sem)] == sem:
            return com[:inicio], com[inicio + len(sem):]
    raise EmbeddingError("não deu para achar os tokens especiais do tokenizador "
                         "do modelo")


def carregar_codificador(pasta: Path, threads: int) -> CodificadorSentenceTransformers:
    """Confere a pasta do modelo e carrega o codificador sem usar a rede.

    Args:
        pasta: pasta do modelo baixado.
        threads: threads do torch (1 dá o mesmo resultado em toda rodada na
            mesma máquina).

    Returns:
        O codificador pronto.

    Raises:
        EmbeddingError: ``threads`` menor que 1, a pasta do modelo falha na
            conferência (ver ``conferir_pasta_do_modelo``), o
            sentence-transformers não está instalado, ou o modelo não abre.
    """
    if threads < 1:
        raise EmbeddingError(f"--threads deve ser 1 ou mais (recebido {threads})")
    sha_dos_pesos = conferir_pasta_do_modelo(pasta)
    fixar_modo_offline()
    try:
        import torch
        from sentence_transformers import SentenceTransformer
    except ImportError as erro:
        raise EmbeddingError(MSG_INSTALE) from erro
    torch.set_num_threads(threads)
    try:
        modelo = SentenceTransformer(
            str(pasta), device="cpu", local_files_only=True,
            trust_remote_code=False, model_kwargs={"use_safetensors": True},
        )
    except (OSError, ValueError) as erro:
        raise EmbeddingError(f"o modelo de embeddings em {pasta} não abriu: "
                             f"{type(erro).__name__}") from erro
    modelo.eval()
    return CodificadorSentenceTransformers(modelo, torch, sha_dos_pesos)
