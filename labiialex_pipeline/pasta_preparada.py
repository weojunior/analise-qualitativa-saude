"""Conferência da pasta preparada antes de uma etapa (``--prepared``).

Os scripts de etapa leem a pasta gravada pelo ``run_prepare.py``. A conferência
roda antes de qualquer escrita, para que uma pasta errada pare com uma
``PastaPreparadaError`` (e "ERRO: ..." com código 2 no ``main()``) em vez de
um traceback e de uma pasta de saída criada à toa.

A etapa que usa a CHD (``chd/``) confere também se ela é da preparação que está
na pasta e se terminou, com ``exigir_chd_atual``. Quem prepara de novo na mesma pasta sem
refazer a CHD teria as classes de outra matriz juntadas às UCEs de agora, porque
o ``uce_id`` é o documento mais um número e se repete entre preparações.
"""

from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import TYPE_CHECKING, Any

from .errors import PastaPreparadaError
from .manifesto import (
    CODIFICACAO,
    NOME_MANIFESTO_PREPARACAO,
    NOME_PREPARED,
    preparacao_interrompida,
)
from .situacao_etapas import DIFERENCA_INTERROMPIDA, explicar_diferenca

if TYPE_CHECKING:
    import pandas as pd

#: Arquivos da preparação e da CHD que a conferência da CHD lê.
NOME_DTM = "dtm.csv"
NOME_UCE_META = "uce_meta.csv"
CAMINHO_CHD_CLASSES = "chd/chd_classes.csv"
CAMINHO_CHD_COMPARISON = "chd/comparison.json"
SEPARADOR_CSV = ";"
COLUNA_UCE = "uce_id"
#: Chave do ``comparison.json`` com o número de formas da matriz da CHD.
CHAVE_N_FORMS = "n_forms"
#: Colunas que a CHD acrescenta às do ``uce_meta.csv``.
COLUNAS_DA_CHD = frozenset({"classe_py", "classe_r"})

#: Mensagem do --prepared que existe e não é uma pasta (um arquivo, por exemplo).
MSG_NAO_E_PASTA = (
    "{pasta} não é uma pasta; o --prepared deve ser a pasta gravada pelo "
    "run_prepare.py com --out"
)
#: Mensagem de arquivo ausente na pasta preparada.
MSG_ARQUIVO_AUSENTE = (
    "a pasta preparada não tem {caminho}; rode antes o run_prepare.py com "
    "--out {pasta}"
)
#: Mensagem de prepared.json que não é um objeto JSON legível.
MSG_PREPARED_INVALIDO = (
    "{caminho} não é um objeto JSON legível; rode de novo o run_prepare.py com "
    "--out {pasta}"
)
#: Mensagem da pasta em que a preparação parou antes do fim.
MSG_PREPARACAO_INTERROMPIDA = (
    "a preparação de {pasta} não chegou ao fim (falta o "
    f"{NOME_MANIFESTO_PREPARACAO}); rode de novo o run_prepare.py com --out "
    "{pasta}"
)
#: Mensagem da CHD que ainda não foi feita na pasta.
MSG_CHD_AUSENTE = (
    "a pasta não tem {caminho}; rode antes o run_chd.py com --prepared {pasta}"
)
#: Mensagem da CHD que não é da preparação da pasta.
MSG_CHD_DE_OUTRA_PREPARACAO = (
    "a CHD de {pasta} não é da preparação atual: {motivo}. Rode de novo o "
    "run_chd.py com --prepared {pasta}"
)
#: Mensagem da CHD interrompida, com arquivos de duas rodadas.
MSG_CHD_INTERROMPIDA = (
    "a CHD de {pasta} não serve: {motivo}. Rode de novo o run_chd.py com "
    "--prepared {pasta}"
)
#: Mensagem de tabela da pasta que não pode ser lida.
MSG_TABELA_ILEGIVEL = "{caminho} ilegível ({erro}); refaça a etapa que o grava"


def ler_pasta_preparada(
    pasta: str | Path, exigidos: tuple[str, ...] = (),
) -> dict[str, Any]:
    """Confere a pasta preparada e devolve o conteúdo do ``prepared.json``.

    Não escreve nada: a pasta inexistente continua inexistente.

    Args:
        pasta: pasta gravada pelo ``run_prepare.py`` (o ``--prepared``).
        exigidos: outros arquivos da pasta de que a etapa precisa, conferidos
            depois do ``prepared.json``.

    Returns:
        O objeto lido do ``prepared.json``.

    Raises:
        PastaPreparadaError: o caminho existe e não é uma pasta, falta o
            ``prepared.json`` ou um dos exigidos, o ``prepared.json`` não é um
            objeto JSON legível, ou a preparação foi interrompida. A mensagem
            diz o caminho e sugere rodar o ``run_prepare.py``.
    """
    pasta = Path(pasta)
    if pasta.exists() and not pasta.is_dir():
        raise PastaPreparadaError(MSG_NAO_E_PASTA.format(pasta=pasta))
    caminho = pasta / NOME_PREPARED
    _exigir_arquivo(caminho, pasta)
    try:
        info = json.loads(caminho.read_text(encoding=CODIFICACAO))
    except (OSError, ValueError) as erro:
        raise PastaPreparadaError(
            MSG_PREPARED_INVALIDO.format(caminho=caminho, pasta=pasta)) from erro
    if not isinstance(info, dict):
        raise PastaPreparadaError(
            MSG_PREPARED_INVALIDO.format(caminho=caminho, pasta=pasta))
    if preparacao_interrompida(pasta):
        raise PastaPreparadaError(MSG_PREPARACAO_INTERROMPIDA.format(pasta=pasta))
    for nome in exigidos:
        _exigir_arquivo(pasta / nome, pasta)
    return info


def _exigir_arquivo(caminho: Path, pasta: Path) -> None:
    """Confere se um arquivo da pasta preparada existe.

    Args:
        caminho: arquivo exigido.
        pasta: pasta preparada, citada na sugestão da mensagem.

    Raises:
        PastaPreparadaError: o arquivo não existe ou não é um arquivo.
    """
    if not caminho.is_file():
        raise PastaPreparadaError(
            MSG_ARQUIVO_AUSENTE.format(caminho=caminho, pasta=pasta))


def exigir_chd_atual(pasta: str | Path) -> None:
    """Para a etapa quando a CHD da pasta não é da preparação atual.

    É a porta de entrada de toda etapa que lê a pasta ``chd/``. Chame depois do
    ``ler_pasta_preparada`` e antes de gravar. Não escreve nada.

    Args:
        pasta: pasta gravada pelo ``run_prepare.py`` (o ``--prepared``).

    Raises:
        PastaPreparadaError: falta o ``chd/chd_classes.csv``, o ``dtm.csv`` ou
            o ``uce_meta.csv``, um deles é ilegível, ou a CHD é de outra
            preparação. A mensagem diz o motivo e o script a rodar.
    """
    pasta = Path(pasta)
    motivo = motivo_chd_de_outra_preparacao(pasta)
    if motivo:
        modelo = (MSG_CHD_INTERROMPIDA if motivo == DIFERENCA_INTERROMPIDA
                  else MSG_CHD_DE_OUTRA_PREPARACAO)
        raise PastaPreparadaError(modelo.format(pasta=pasta, motivo=motivo))


def motivo_chd_de_outra_preparacao(pasta: str | Path) -> str | None:
    """Diz em que a CHD da pasta difere da preparação que está nela.

    Vale a impressão da preparação que a CHD registrou no manifesto (ver
    ``situacao_etapas.explicar_diferenca``). A comparação abaixo dá o motivo. Na
    pasta de versão anterior, sem a impressão, a CHD também não pode ter data
    anterior à da preparação.

    O ``chd_classes.csv`` é o ``uce_meta.csv`` da preparação, só com as UCEs da
    matriz, mais as colunas da classe. A conferência refaz essa relação: as
    UCEs são as do ``dtm.csv``, as colunas e os valores são os do
    ``uce_meta.csv`` (``n_tokens`` e ``n_active`` acusam a segmentação e as
    listas de palavras, e as variáveis acusam o ``metadata.csv`` corrigido), e
    o ``n_forms`` do ``comparison.json`` é o número de formas da matriz. A
    troca só do ``--min-freq`` aparece no ``n_forms``, porque o vocabulário de
    um corte contém o do corte maior.

    Não acusa a edição à mão do ``dtm.csv`` que mantém essas contagens, porque a
    impressão é lida do manifesto, e não refeita.

    Args:
        pasta: pasta gravada pelo ``run_prepare.py`` (o ``--prepared``).

    Returns:
        A primeira diferença achada, sem valor de variável e sem ``uce_id``, ou
        None quando a CHD é da preparação atual.

    Raises:
        PastaPreparadaError: falta o ``chd/chd_classes.csv``, o ``dtm.csv`` ou
            o ``uce_meta.csv``, ou um deles é ilegível.
    """
    pasta = Path(pasta)
    if not (pasta / CAMINHO_CHD_CLASSES).is_file():
        raise PastaPreparadaError(
            MSG_CHD_AUSENTE.format(caminho=CAMINHO_CHD_CLASSES, pasta=pasta))
    for nome in (NOME_DTM, NOME_UCE_META):
        _exigir_arquivo(pasta / nome, pasta)
    return explicar_diferenca(pasta, "chd", lambda: _comparar_tabelas(pasta))


def _comparar_tabelas(pasta: Path) -> str | None:
    """Compara as tabelas da CHD com as da preparação, pelas contagens."""
    uces, n_formas = _ler_uces_e_formas(pasta / NOME_DTM)
    meta = _ler_tabela(pasta / NOME_UCE_META)
    chd = _ler_tabela(pasta / CAMINHO_CHD_CLASSES)
    return (_diferenca_de_uces(uces, chd)
            or _diferenca_de_colunas(meta, chd)
            or _diferenca_de_formas(pasta / CAMINHO_CHD_COMPARISON, n_formas))


def _ler_uces_e_formas(caminho: Path) -> tuple[list[str], int]:
    """Lê do ``dtm.csv`` os IDs das UCEs e o número de formas."""
    try:
        with caminho.open(encoding=CODIFICACAO, newline="") as arquivo:
            leitor = csv.reader(arquivo, delimiter=SEPARADOR_CSV)
            n_formas = len(next(leitor, [COLUNA_UCE])) - 1
            return [linha[0] for linha in leitor if linha], n_formas
    except (OSError, UnicodeDecodeError, csv.Error) as erro:
        raise PastaPreparadaError(
            MSG_TABELA_ILEGIVEL.format(caminho=caminho, erro=erro)) from erro


def _ler_tabela(caminho: Path) -> pd.DataFrame:
    """Lê uma tabela por UCE como a CHD lê o ``uce_meta.csv``.

    A leitura padrão do pandas troca "NA" e os outros textos ausentes por NaN,
    e o ``chd_classes.csv`` os grava vazios. Aqui os dois viram texto vazio.
    O pandas é importado aqui porque o ``run_embeddings.py`` usa este módulo num
    ambiente sem ele.
    """
    import pandas as pd

    try:
        tabela = pd.read_csv(caminho, sep=SEPARADOR_CSV, dtype=str,
                             encoding=CODIFICACAO).fillna("")
    except (OSError, ValueError) as erro:
        raise PastaPreparadaError(
            MSG_TABELA_ILEGIVEL.format(caminho=caminho, erro=erro)) from erro
    if COLUNA_UCE not in tabela.columns:
        raise PastaPreparadaError(MSG_TABELA_ILEGIVEL.format(
            caminho=caminho, erro=f"sem a coluna {COLUNA_UCE}"))
    return tabela.drop_duplicates(COLUNA_UCE).set_index(COLUNA_UCE)


def _diferenca_de_uces(uces: list[str], chd: pd.DataFrame) -> str | None:
    """Compara as UCEs da matriz com as do ``chd_classes.csv``."""
    da_matriz, da_chd = set(uces), set(chd.index)
    if sem_classe := len(da_matriz - da_chd):
        return f"{_contar(sem_classe, 'UCE')} da matriz sem classe na CHD"
    if fora := len(da_chd - da_matriz):
        participio = "classificada" if fora == 1 else "classificadas"
        return f"{_contar(fora, 'UCE')} {participio} fora da matriz"
    return None


def _diferenca_de_colunas(meta: pd.DataFrame, chd: pd.DataFrame) -> str | None:
    """Compara as colunas e os valores do ``uce_meta.csv`` com os da CHD."""
    colunas = [c for c in meta.columns if c not in COLUNAS_DA_CHD]
    if set(colunas) != set(chd.columns) - COLUNAS_DA_CHD:
        return f"as variáveis do {NOME_UCE_META} não são as da CHD"
    if fora := len(set(chd.index) - set(meta.index)):
        return f"{_contar(fora, 'UCE')} da CHD fora do {NOME_UCE_META}"
    atual = meta.loc[chd.index]
    for coluna in colunas:
        if diferentes := int((atual[coluna] != chd[coluna]).sum()):
            return f"{_contar(diferentes, 'UCE')} com {coluna} diferente"
    return None


def _diferenca_de_formas(caminho: Path, n_formas: int) -> str | None:
    """Compara o número de formas da matriz com o que a CHD registrou."""
    try:
        dados = json.loads(caminho.read_text(encoding=CODIFICACAO))
        da_chd = dados[CHAVE_N_FORMS]
    except (OSError, ValueError, KeyError, TypeError):
        return (f"o {CAMINHO_CHD_COMPARISON} não diz quantas formas a CHD usou "
                "(CHD interrompida)")
    if da_chd == n_formas:
        return None
    return f"a matriz tem {_contar(n_formas, 'forma')} e a CHD usou {da_chd}"


def _contar(n: int, nome: str) -> str:
    """Texto "1 UCE" ou "3 UCEs"."""
    return f"{n} {nome}" if n == 1 else f"{n} {nome}s"
