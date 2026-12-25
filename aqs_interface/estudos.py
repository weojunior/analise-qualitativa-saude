"""Abre e cria estudos: a pasta, o ``aqs_estudo.json`` e a pasta do corpus."""

from __future__ import annotations

import hashlib
import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .arquivos import gravar_json, ler_json
from .corpus import listar_documentos
from .erros import Conflito, NaoEncontrado, RequisicaoInvalida
from .preparo import PREPARADO

RAIZ = Path(__file__).resolve().parents[1]
CORPUS_DO_EXEMPLO = RAIZ / "corpus_synth"
PASTA_DO_EXEMPLO = RAIZ / "output" / "exemplo_interface"
NOME_DO_EXEMPLO = "Exemplo com corpus sintético"

ARQUIVO_DO_ESTUDO = "aqs_estudo.json"
PASTA_DO_CORPUS = "corpus"
PASTA_DAS_RODADAS = "rodadas"
PASTA_DE_COPIAS = "copias"
MARCA_DO_GIT = ".git"
TAMANHO_DO_ID = 12
MAX_NOME = 120
PROIBIDOS_NO_NOME = ("/", ":", "\\", "\0", "\n", "\r")

MSG_GIT = (
    "A pasta {pasta} fica dentro de um repositório Git ({repositorio}). Corpus de "
    "pesquisa é dado sensível e não pode ir para o Git (regra da LGPD do "
    "projeto). Escolha uma pasta fora do repositório."
)
MSG_SUMIU = (
    "A pasta do estudo não existe mais em {pasta}. Se ela foi movida, abra o "
    "estudo de novo pelo lugar novo."
)
MSG_CORPUS_INVALIDO = (
    "A pasta do corpus precisa ser uma subpasta do estudo. Não achei {corpus!r} "
    "dentro de {pasta}."
)
MSG_PROPRIA_PASTA = (
    "Esta é a própria pasta do corpus. Abra a pasta de cima, {pai}, e escolha "
    "{nome!r} como corpus."
)
MSG_NOME = (
    "O nome do estudo precisa ter de 1 a {maximo} caracteres, não pode começar "
    "com ponto nem ter barra ou dois pontos."
)


@dataclass(frozen=True)
class Estudo:
    """Um estudo aberto.

    Attributes:
        pasta: caminho real da pasta do estudo.
        nome: nome mostrado na interface.
        corpus: caminho real da pasta do corpus.
    """

    pasta: Path
    nome: str
    corpus: Path

    @property
    def id(self) -> str:
        """Hash curto do caminho, usado nas rotas."""
        return identificar(self.pasta)

    @property
    def pasta_das_rodadas(self) -> Path:
        """Pasta onde ficam as rodadas feitas na interface."""
        return self.pasta / PASTA_DAS_RODADAS

    @property
    def copias(self) -> Path:
        """Pasta das cópias de segurança do ``metadata.csv``."""
        return self.pasta / PASTA_DE_COPIAS

    def conferir(self) -> None:
        """Confere se a pasta do estudo ainda existe.

        Raises:
            NaoEncontrado: se a pasta foi apagada ou movida.
        """
        if not self.pasta.is_dir():
            raise NaoEncontrado(MSG_SUMIU.format(pasta=self.pasta))


def identificar(pasta: Path) -> str:
    """Calcula o identificador de um estudo pelo caminho.

    Args:
        pasta: pasta do estudo, já resolvida.

    Returns:
        Os primeiros hexadecimais do SHA-256 do caminho.
    """
    return hashlib.sha256(str(pasta).encode("utf-8")).hexdigest()[:TAMANHO_DO_ID]


def contar_documentos(pasta: Path) -> int:
    """Conta os documentos do primeiro nível de uma pasta.

    Args:
        pasta: pasta a olhar.

    Returns:
        O número de documentos, ou 0 se a pasta não abre ou é a saída de uma
        análise do terminal, cheia de CSV.
    """
    if (pasta / PREPARADO).is_file():
        return 0
    try:
        return len(listar_documentos(pasta))
    except OSError:
        return 0


def listar_candidatas(pasta: Path) -> list[dict[str, Any]]:
    """Lista as subpastas que têm documentos no primeiro nível.

    Args:
        pasta: pasta que o usuário quer abrir como estudo.

    Returns:
        ``corpus`` (nome da subpasta) e ``documentos`` de cada uma, da que tem
        mais documentos à que tem menos.
    """
    candidatas = []
    for sub in sorted(pasta.iterdir()):
        if sub.name.startswith(".") or sub.name == PASTA_DAS_RODADAS:
            continue
        if sub.is_symlink() or not sub.is_dir():
            continue
        quantos = contar_documentos(sub)
        if quantos:
            candidatas.append({"corpus": sub.name, "documentos": quantos})
    return sorted(candidatas, key=lambda c: (-c["documentos"], c["corpus"]))


def tem_arquivo_do_estudo(pasta: Path) -> bool:
    """Diz se a pasta já foi aberta como estudo antes.

    Args:
        pasta: pasta do estudo.

    Returns:
        True se há um ``aqs_estudo.json`` legível.
    """
    return isinstance(ler_json(pasta / ARQUIVO_DO_ESTUDO), dict)


def conferir_pasta(pasta: Path, exemplo: Path = PASTA_DO_EXEMPLO) -> Path:
    """Confere se a pasta existe e se fica fora de repositório Git.

    Args:
        pasta: pasta do estudo ou onde ele será criado.
        exemplo: única pasta aceita dentro de um repositório.

    Returns:
        O caminho real da pasta.

    Raises:
        NaoEncontrado: se a pasta não existe.
        Conflito: se a pasta fica dentro de um repositório Git.
    """
    real = pasta.expanduser().resolve()
    if not real.is_dir():
        raise NaoEncontrado(
            f"A pasta {real} não existe ou não abre. Confira o caminho e tente "
            "de novo."
        )
    if real != exemplo.resolve():
        _recusar_git(real)
    return real


def abrir(
    pasta: Path, corpus: str | None = None, exemplo: Path = PASTA_DO_EXEMPLO,
) -> Estudo:
    """Abre um estudo e grava o ``aqs_estudo.json`` quando ele falta.

    Args:
        pasta: pasta do estudo.
        corpus: subpasta do corpus. Sem ela, vale a do ``aqs_estudo.json``.
        exemplo: única pasta aceita dentro de um repositório.

    Returns:
        O estudo aberto.

    Raises:
        NaoEncontrado: se a pasta não existe.
        Conflito: se ela fica dentro de um repositório Git.
        RequisicaoInvalida: se a pasta do corpus falta ou fica fora do estudo.
    """
    real = conferir_pasta(pasta, exemplo)
    ficha = ler_json(real / ARQUIVO_DO_ESTUDO)
    ficha = ficha if isinstance(ficha, dict) else {}
    escolhido = corpus if corpus is not None else ficha.get("corpus")
    if not isinstance(escolhido, str) or not escolhido:
        raise RequisicaoInvalida("Escolha qual subpasta tem os documentos do corpus.")
    pasta_do_corpus = _resolver_corpus(real, escolhido)
    if real != exemplo.resolve():
        _recusar_git(pasta_do_corpus)
    nome = str(ficha.get("nome") or real.name)
    nova = {**ficha, "nome": nome,
            "corpus": pasta_do_corpus.relative_to(real).as_posix()}
    if nova != ficha:
        gravar_json(real / ARQUIVO_DO_ESTUDO, nova)
    return Estudo(real, nome, pasta_do_corpus)


def criar(nome: str, pasta: Path, exemplo: Path = PASTA_DO_EXEMPLO) -> Estudo:
    """Cria a pasta de um estudo novo, com a pasta ``corpus/`` vazia.

    Args:
        nome: nome do estudo, que vira o nome da pasta.
        pasta: pasta onde a do estudo será criada.
        exemplo: única pasta aceita dentro de um repositório.

    Returns:
        O estudo criado.

    Raises:
        RequisicaoInvalida: se o nome não serve para pasta.
        Conflito: se já existe uma pasta com conteúdo e esse nome, ou se o
            lugar fica dentro de um repositório Git.
    """
    limpo = nome.strip()
    if (not limpo or len(limpo) > MAX_NOME or limpo.startswith(".")
            or any(c in limpo for c in PROIBIDOS_NO_NOME)):
        raise RequisicaoInvalida(MSG_NOME.format(maximo=MAX_NOME))
    destino = conferir_pasta(pasta, exemplo) / limpo
    if destino.exists() and (not destino.is_dir() or any(destino.iterdir())):
        raise Conflito(
            f"Já existe {destino} com conteúdo. Escolha outro nome ou abra essa "
            "pasta como estudo."
        )
    (destino / PASTA_DO_CORPUS).mkdir(parents=True)
    gravar_json(destino / ARQUIVO_DO_ESTUDO,
                {"nome": limpo, "corpus": PASTA_DO_CORPUS})
    return abrir(destino, exemplo=exemplo)


def abrir_exemplo(pasta: Path = PASTA_DO_EXEMPLO) -> Estudo:
    """Abre o estudo de exemplo e o cria na primeira vez.

    Args:
        pasta: pasta do exemplo.

    Returns:
        O estudo com a cópia do ``corpus_synth``.
    """
    corpus = pasta / PASTA_DO_CORPUS
    if not corpus.is_dir():
        corpus.mkdir(parents=True)
        for arquivo in sorted(CORPUS_DO_EXEMPLO.iterdir()):
            if arquivo.is_file() and not arquivo.name.startswith("."):
                shutil.copyfile(arquivo, corpus / arquivo.name)
    if not tem_arquivo_do_estudo(pasta):
        gravar_json(pasta / ARQUIVO_DO_ESTUDO,
                    {"nome": NOME_DO_EXEMPLO, "corpus": PASTA_DO_CORPUS})
    return abrir(pasta, exemplo=pasta)


def _recusar_git(pasta: Path) -> None:
    """Levanta Conflito se a pasta ou uma acima dela é repositório Git."""
    for acima in (pasta, *pasta.parents):
        if (acima / MARCA_DO_GIT).exists():
            raise Conflito(MSG_GIT.format(pasta=pasta, repositorio=acima))


def _resolver_corpus(pasta: Path, corpus: str) -> Path:
    """Acha a pasta do corpus dentro do estudo.

    Args:
        pasta: caminho real do estudo.
        corpus: subpasta pedida.

    Returns:
        O caminho real da pasta do corpus.

    Raises:
        RequisicaoInvalida: se ela não existe ou não é uma subpasta.
    """
    invalido = RequisicaoInvalida(
        MSG_CORPUS_INVALIDO.format(corpus=corpus, pasta=pasta))
    if "\0" in corpus:
        raise invalido
    real = (pasta / corpus).resolve()
    if real == pasta:
        raise RequisicaoInvalida(
            MSG_PROPRIA_PASTA.format(pai=pasta.parent, nome=pasta.name))
    if not real.is_relative_to(pasta) or not real.is_dir():
        raise invalido
    return real
