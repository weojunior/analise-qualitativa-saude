"""Arquivos gravados por variável do corpus: de que variável é cada um.

A AFC, as especificidades, as emoções e a LDA gravam arquivos com o nome da
variável.
Este módulo diz que nome cada variável leva nos arquivos e se um arquivo da
pasta é de uma variável que está no ``uce_meta.csv`` atual. O critério é o
conteúdo da pasta, e não a data dos arquivos, que a cópia da pasta muda.

O módulo só lê a pasta.
"""

from __future__ import annotations

import csv
import re
import unicodedata
from collections.abc import Iterable
from pathlib import Path

from .manifesto import PASTA_DA_ETAPA, ler_json
from .nome_de_arquivo import cortar_nome

NOME_UCE_META = "uce_meta.csv"
#: Colunas que a preparação grava no ``uce_meta.csv`` e não são variável.
COLUNAS_DA_PREPARACAO = frozenset({"uce_id", "uci_id", "n_tokens", "n_active"})
#: Chave do ``afc_spec_comparison.json`` com o nome de arquivo das variáveis
#: que não puderam usar o próprio nome (barra, dois-pontos, colisão).
NOME_COMPARACAO_DA_AFC = "afc_spec_comparison.json"
CHAVE_NOMES_DE_ARQUIVO = "nomes_de_arquivo"

PREFIXO_ESPECIFICIDADES = "specificities_"
SUFIXO_ESPECIFICIDADES_DO_R = "_r.csv"
PREFIXO_AFC_DA_VARIAVEL = "afc_var_"
PREFIXO_EMOCOES = "emotions_by_"
PREFIXO_LDA = "lda_topicos_por_"
#: Começo e fim do nome dos arquivos por variável de cada etapa.
ARQUIVOS_DA_AFC: tuple[tuple[str, str], ...] = (
    (PREFIXO_ESPECIFICIDADES, ".csv"),
    (PREFIXO_ESPECIFICIDADES, ".png"),
    (PREFIXO_ESPECIFICIDADES, SUFIXO_ESPECIFICIDADES_DO_R),
    ("_spec_table_", ".csv"),
    (f"_{PREFIXO_AFC_DA_VARIAVEL}", "_table.csv"),
    *((PREFIXO_AFC_DA_VARIAVEL, fim) for fim in (
        "_coords_forms.csv", "_coords_modalidades.csv", "_inertia.csv",
        "_inertia_r.csv", "_plane.png")),
)
ARQUIVOS_DAS_EMOCOES: tuple[tuple[str, str], ...] = (
    (PREFIXO_EMOCOES, ".csv"), (PREFIXO_EMOCOES, ".png"))
#: A LDA dá às variáveis os mesmos nomes de arquivo das emoções.
ARQUIVOS_DA_LDA: tuple[tuple[str, str], ...] = (
    (PREFIXO_LDA, ".csv"), (PREFIXO_LDA, ".png"))
#: O que não cabe em nome de arquivo e vira ``_``.
_FORA_DO_NOME = re.compile(r"[/:\\]")


def ler_colunas(pasta: str | Path) -> list[str] | None:
    """Lê o cabeçalho do ``uce_meta.csv``, com as colunas da preparação.

    A AFC aceita qualquer coluna, como ``--variables uci_id``, que compara os
    documentos entre si.

    Args:
        pasta: pasta de saída do estudo.

    Returns:
        As colunas, na ordem do arquivo, ou None sem ``uce_meta.csv`` legível.
    """
    try:
        with (Path(pasta) / NOME_UCE_META).open(
                encoding="utf-8-sig", newline="") as arquivo:
            return next(csv.reader(arquivo, delimiter=";"), None)
    except (OSError, ValueError, csv.Error):
        return None


def ler_variaveis(pasta: str | Path) -> list[str] | None:
    """Lê as variáveis do corpus no cabeçalho do ``uce_meta.csv``.

    Args:
        pasta: pasta de saída do estudo.

    Returns:
        As variáveis, na ordem do arquivo, ou None sem ``uce_meta.csv`` legível.
    """
    colunas = ler_colunas(pasta)
    if colunas is None:
        return None
    return [coluna for coluna in colunas if coluna not in COLUNAS_DA_PREPARACAO]


def ler_nomes_da_afc(pasta: str | Path) -> dict[str, str]:
    """Lê o nome de arquivo das variáveis que a AFC gravou com outro nome.

    Args:
        pasta: pasta de saída do estudo.

    Returns:
        Por variável, o nome nos arquivos. Vazio quando todas usam o próprio
        nome ou quando a etapa é de versão anterior à chave.
    """
    comparacao = ler_json(
        Path(pasta) / PASTA_DA_ETAPA["afc_spec"] / NOME_COMPARACAO_DA_AFC)
    nomes = (comparacao or {}).get(CHAVE_NOMES_DE_ARQUIVO)
    if not isinstance(nomes, dict):
        return {}
    return {variavel: nome for variavel, nome in nomes.items()
            if isinstance(nome, str)}


def nomear_nas_emocoes(
    variaveis: Iterable[str], cortar: bool = True,
) -> dict[str, str]:
    """Dá a cada variável o nome que ela leva nos arquivos das emoções.

    É o nome da variável em NFC, com ``/``, ``:`` e barra invertida trocados
    por ``_`` e cortado se for longo (``cortar_nome``). O acento e o espaço
    ficam. O nome que já é de outra variável, sem diferenciar caixa, ganha
    ``_2``, ``_3`` e assim por diante. Os nomes que não mudam são dados antes
    dos trocados. O ``run_emotions.py`` e o ``run_lda.py`` gravam com esta função,
    e não registram a troca.

    Args:
        variaveis: variáveis do corpus, na ordem do ``uce_meta.csv``.
        cortar: False dá o nome inteiro, como o das versões sem o corte.

    Returns:
        O nome de cada variável nos arquivos, sem repetição.
    """
    proprios = {v: unicodedata.normalize("NFC", v) for v in variaveis}
    limpos = {v: _FORA_DO_NOME.sub("_", nome) for v, nome in proprios.items()}
    if cortar:
        limpos = {v: cortar_nome(nome) for v, nome in limpos.items()}
    nomes: dict[str, str] = {}
    usados: set[str] = set()
    for variavel in sorted(proprios, key=lambda v: limpos[v] != proprios[v]):
        nome, n = limpos[variavel], 1
        while nome.casefold() in usados:
            n += 1
            nome = f"{limpos[variavel]}_{n}"
        nomes[variavel] = nome
        usados.add(nome.casefold())
    return nomes


def achar_variavel(
    nome: str, variaveis: Iterable[str], nomes: dict[str, str],
) -> str | None:
    """Acha a variável que leva um nome nos arquivos da AFC.

    Args:
        nome: nome como está no arquivo.
        variaveis: variáveis do corpus.
        nomes: ``ler_nomes_da_afc``.

    Returns:
        A variável, ou None quando nenhuma leva esse nome.
    """
    donos = {nomes.get(variavel, variavel): variavel for variavel in variaveis}
    if nome in donos:
        return donos[nome]
    # o disco do macOS guarda a caixa e o acento do primeiro arquivo gravado
    iguais = {_chave(outro): variavel for outro, variavel in donos.items()}
    return iguais.get(_chave(nome))


def e_de_variavel_ausente(caminho: str | Path, pasta: str | Path) -> bool:
    """Diz se o arquivo é de uma variável que não está no corpus atual.

    Só o nome do arquivo, o cabeçalho do ``uce_meta.csv`` e a troca de nomes
    da AFC são lidos.

    Args:
        caminho: arquivo a conferir.
        pasta: pasta de saída do estudo.

    Returns:
        True se o arquivo é de variável que não está no ``uce_meta.csv``. False
        para o arquivo que não é de variável e quando não dá para saber.
    """
    caminho = Path(caminho)
    da_afc = _tem_forma(caminho.name, ARQUIVOS_DA_AFC)
    das_outras = ARQUIVOS_DAS_EMOCOES + ARQUIVOS_DA_LDA
    if not da_afc and not _tem_forma(caminho.name, das_outras):
        return False
    colunas = ler_colunas(pasta)
    if colunas is None:
        return False
    if da_afc:
        formas, nomes = ARQUIVOS_DA_AFC, ler_nomes_da_afc(pasta)
        levados = [nomes.get(coluna, coluna) for coluna in colunas]
    else:
        formas, variaveis = das_outras, ler_variaveis(pasta) or []
        levados = [*nomear_nas_emocoes(variaveis).values(),
                   *nomear_nas_emocoes(variaveis, cortar=False).values()]
    # o próprio nome também vale: é o das pastas de versão anterior
    return not _esta_entre(caminho, {
        f"{comeco}{nome}{fim}" for nome in {*colunas, *levados}
        for comeco, fim in formas})


def _tem_forma(nome: str, formas: tuple[tuple[str, str], ...]) -> bool:
    """Diz se o nome tem o começo e o fim de um arquivo por variável."""
    return any(nome.startswith(comeco) and nome.endswith(fim)
               and len(nome) > len(comeco) + len(fim) for comeco, fim in formas)


def _esta_entre(caminho: Path, nomes: set[str]) -> bool:
    """Diz se o arquivo é um dos nomes, como o disco compara os dois."""
    if caminho.name in nomes:
        return True
    chave = _chave(caminho.name)
    for nome in nomes:
        if _chave(nome) != chave:
            continue
        try:
            if caminho.samefile(caminho.parent / nome):
                return True
        except OSError:
            continue
    return False


def _chave(nome: str) -> str:
    """Forma do nome em que o disco do macOS compara dois arquivos."""
    return unicodedata.normalize("NFC", nome).casefold()
