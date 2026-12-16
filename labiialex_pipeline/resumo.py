"""Resumo extrativo por tema: frases representativas de cada classe da CHD.

O IRaMuTeQ 0.8a7 não tem resumo. A ideia (PageRank sobre a similaridade entre
frases, somado à sobreposição com os termos do tema) vem do
``extractive_summary.py`` do labiia_lex 1.20.1, reescrita sem copiar código.
A definição é própria do projeto e está no README (seção Resumo extrativo por
classe).

Para um tema com n frases candidatas, ``A_i`` é o conjunto dos lemas ativos
da frase i:

- Dice: ``S[i, j] = 2 |A_i ∩ A_j| / (|A_i| + |A_j|)`` para i diferente de j,
  com a diagonal zero.
- Transição: ``P[i, j] = S[i, j] / soma_k S[i, k]``. A linha de soma zero
  (frase sem vizinho) vira ``1/n`` em todas as colunas, inclusive a própria.
- PageRank: ``r_0 = 1/n``, ``r_t[j] = (1 - d)/n + d soma_i P[i, j] r_(t-1)[i]``,
  com d = 0,85 e 30 iterações, sem critério de parada. A soma corre em ordem
  crescente de i, como no ``r/resumo_reference.R``, para que frases irmãs
  empatem bit a bit.
- Sobreposição: termos do tema presentes em ``A_i`` sobre o número de termos.
- Escore: PageRank mais sobreposição. Ordem: escore decrescente, empate pela
  ordem de entrada das frases.

As funções daqui não leem arquivo. Quem monta as frases e os termos a partir
da pasta preparada é o ``run_extras.py --what resumo``.
"""

from __future__ import annotations

import csv
import io
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass

import numpy as np
from scipy import sparse

from labiialex_pipeline.errors import ConfigError
from labiialex_pipeline.reinert import CharacteristicTerm
from labiialex_pipeline.rotulos import ordenar_formas_do_rotulo
from labiialex_pipeline.tokenize import split_sentences

#: Termos do tema: as primeiras formas positivas da classe que entram no rótulo.
N_TERMOS_DO_TEMA = 12
#: Amortecimento do PageRank.
AMORTECIMENTO = 0.85
#: Iterações do PageRank, sem critério de parada.
N_ITERACOES = 30
#: Frases gravadas por classe quando o ``--frases`` não é dado.
FRASES_POR_CLASSE_PADRAO = 3
#: Menor número de frases aceito por classe.
MINIMO_DE_FRASES = 1
#: Cabeçalho do CSV do resumo.
COLUNAS_DO_RESUMO: tuple[str, ...] = (
    "classe", "posicao", "uce_id", "frase", "escore", "pagerank",
    "sobreposicao", "termos_casados",
)
#: Separador do CSV.
SEPARADOR_DO_CSV = ";"
#: Separador dos termos casados dentro da coluna ``termos_casados``.
SEPARADOR_DOS_TERMOS = ", "
#: Casas decimais dos números do CSV.
CASAS_DO_RESUMO = 6


@dataclass(frozen=True)
class FraseCandidata:
    """Frase que concorre ao resumo do tema.

    Attributes:
        uce_id: UCE de onde a frase saiu.
        posicao: posição da frase na UCE, a partir de 1.
        texto: texto da frase, como o ``split_sentences`` devolve.
        lemas: lemas ativos da frase, na ordem do texto, com repetição.
    """

    uce_id: str
    posicao: int
    texto: str
    lemas: tuple[str, ...]


@dataclass(frozen=True)
class FrasePontuada:
    """Frase candidata com o PageRank, a sobreposição e o escore.

    Attributes:
        candidata: a frase.
        pagerank: PageRank da frase entre as candidatas do tema.
        sobreposicao: fração dos termos do tema presentes na frase.
        termos_casados: termos do tema presentes, na ordem do tema.
    """

    candidata: FraseCandidata
    pagerank: float
    sobreposicao: float
    termos_casados: tuple[str, ...]

    @property
    def escore(self) -> float:
        """Escore da frase no tema.

        Returns:
            ``pagerank`` + ``sobreposicao``.
        """
        return self.pagerank + self.sobreposicao

    @property
    def n_lemas(self) -> int:
        """Número de lemas da frase, sem repetição.

        Returns:
            O tamanho do conjunto dos lemas da frase.
        """
        return len(set(self.candidata.lemas))


def matriz_de_similaridade(conjuntos: Sequence[frozenset[str]]) -> np.ndarray:
    """Dice entre os conjuntos de lemas, com a diagonal zero.

    A interseção sai de um produto de matrizes de 0 e 1, que é exato em
    inteiros, e cada Dice tem uma divisão só, como no R.

    Args:
        conjuntos: lemas distintos de cada frase, nenhum vazio.

    Returns:
        Matriz n x n, simétrica, com ``2 |A_i ∩ A_j| / (|A_i| + |A_j|)`` fora
        da diagonal.
    """
    n = len(conjuntos)
    if n == 0:
        return np.zeros((0, 0))
    indice: dict[str, int] = {}
    linhas: list[int] = []
    colunas: list[int] = []
    for i, conjunto in enumerate(conjuntos):
        for lema in conjunto:
            linhas.append(i)
            colunas.append(indice.setdefault(lema, len(indice)))
    incidencia = sparse.csr_matrix(
        (np.ones(len(linhas), dtype=np.int64), (linhas, colunas)),
        shape=(n, len(indice)))
    intersecao = (incidencia @ incidencia.T).toarray()
    tamanhos = np.array([len(c) for c in conjuntos], dtype=np.int64)
    similaridade = (2 * intersecao) / (tamanhos[:, None] + tamanhos[None, :])
    np.fill_diagonal(similaridade, 0.0)
    return similaridade


def matriz_de_transicao(similaridade: np.ndarray) -> np.ndarray:
    """Normaliza cada linha pela soma, e a linha de soma zero vira uniforme.

    Args:
        similaridade: matriz n x n com a diagonal zero.

    Returns:
        Matriz n x n de transição. A linha de soma zero vale ``1/n`` em todas
        as colunas, inclusive a da própria frase (convenção do 1.20.1).
    """
    n = similaridade.shape[0]
    soma = np.zeros(n)
    for j in range(n):
        # soma em ordem crescente de coluna, como o laço do R
        soma = soma + similaridade[:, j]
    transicao = np.full((n, n), 1.0 / n) if n else np.zeros((0, 0))
    np.divide(similaridade, soma[:, None], out=transicao, where=soma[:, None] > 0)
    return transicao


def pagerank(
    transicao: np.ndarray,
    iteracoes: int = N_ITERACOES,
    amortecimento: float = AMORTECIMENTO,
) -> np.ndarray:
    """PageRank por iteração explícita a partir do vetor uniforme.

    A soma de cada iteração corre frase a frase, em ordem crescente, sem
    produto matricial: o produto do numpy pode mudar o último bit e desfazer
    o empate exato entre frases irmãs.

    Args:
        transicao: matriz n x n de ``matriz_de_transicao``.
        iteracoes: número de iterações, sem critério de parada.
        amortecimento: fator de amortecimento.

    Returns:
        O PageRank de cada frase, na ordem das linhas.
    """
    n = transicao.shape[0]
    if n == 0:
        return np.zeros(0)
    r = np.full(n, 1.0 / n)
    teleporte = (1 - amortecimento) / n
    for _ in range(iteracoes):
        soma = np.zeros(n)
        for i in range(n):
            soma = soma + transicao[i, :] * r[i]
        r = teleporte + amortecimento * soma
    return r


def _conferir_termos(termos: Sequence[str]) -> None:
    """Para com erro quando o tema não tem termo ou repete um termo."""
    if not termos:
        raise ConfigError("o tema não tem termo; a sobreposição não se define")
    if len(set(termos)) != len(termos):
        raise ConfigError("o tema repete um termo")


def pontuar_frases(
    frases: Sequence[FraseCandidata], termos: Sequence[str],
) -> list[FrasePontuada]:
    """Pontua as frases candidatas de um tema.

    Args:
        frases: candidatas do tema, na ordem de desempate (no pipeline, a da
            UCE no ``uce_texts.csv`` e depois a posição da frase).
        termos: termos do tema, sem repetição, na ordem em que entram em
            ``termos_casados``.

    Returns:
        Uma ``FrasePontuada`` por frase, na ordem de entrada.

    Raises:
        ConfigError: tema sem termo, termo repetido ou frase sem lema.
    """
    _conferir_termos(termos)
    if any(not f.lemas for f in frases):
        raise ConfigError("frase sem lema ativo entre as candidatas")
    conjuntos = [frozenset(f.lemas) for f in frases]
    r = pagerank(matriz_de_transicao(matriz_de_similaridade(conjuntos)))
    pontuadas = []
    for frase, conjunto, valor in zip(frases, conjuntos, r.tolist()):
        casados = tuple(t for t in termos if t in conjunto)
        pontuadas.append(FrasePontuada(
            candidata=frase, pagerank=valor,
            sobreposicao=len(casados) / len(termos), termos_casados=casados))
    return pontuadas


def ordenar_frases(pontuadas: Iterable[FrasePontuada]) -> list[FrasePontuada]:
    """Ordena por escore decrescente, com o empate exato pela ordem de entrada.

    Args:
        pontuadas: frases pontuadas, na ordem de entrada.

    Returns:
        As frases em ordem de escore. A ordenação do Python é estável, então o
        empate mantém a ordem de entrada.
    """
    return sorted(pontuadas, key=lambda p: -p.escore)


def selecionar_frases(
    pontuadas: Iterable[FrasePontuada], n: int,
) -> list[FrasePontuada]:
    """As n primeiras frases em ordem de escore.

    Args:
        pontuadas: frases pontuadas, na ordem de entrada.
        n: frases a manter.

    Returns:
        Até n frases, da maior para a menor.

    Raises:
        ConfigError: n menor que ``MINIMO_DE_FRASES``.
    """
    if n < MINIMO_DE_FRASES:
        raise ConfigError(
            f"--frases deve ser inteiro a partir de {MINIMO_DE_FRASES}: {n}")
    return ordenar_frases(pontuadas)[:n]


def montar_candidatas(
    uces: Iterable[tuple[str, str]], lematizar: Callable[[str], Sequence[str]],
) -> list[FraseCandidata]:
    """Corta as UCEs de um tema em frases candidatas.

    Args:
        uces: (``uce_id``, texto) de cada UCE do tema, na ordem do
            ``uce_texts.csv``.
        lematizar: devolve os lemas ativos de uma frase.

    Returns:
        As frases de ``split_sentences`` com pelo menos um lema ativo, na
        ordem das UCEs e da posição. A posição conta todas as frases da UCE,
        inclusive as que ficam fora. Frase de texto idêntico a outra já
        aceita no tema entra uma vez, na primeira ocorrência.
    """
    candidatas: list[FraseCandidata] = []
    vistos: set[str] = set()
    for uce_id, texto in uces:
        for posicao, frase in enumerate(split_sentences(texto), start=1):
            if frase in vistos:
                continue
            lemas = tuple(lematizar(frase))
            if not lemas:
                continue
            vistos.add(frase)
            candidatas.append(FraseCandidata(
                uce_id=uce_id, posicao=posicao, texto=frase, lemas=lemas))
    return candidatas


def termos_do_tema(termos: Sequence[CharacteristicTerm]) -> list[str]:
    """Termos do tema de uma classe da CHD.

    Args:
        termos: formas características da classe, dos dois sinais.

    Returns:
        As ``N_TERMOS_DO_TEMA`` primeiras formas de sinal ``+`` que entram no
        rótulo (``rotulos.forma_entra_no_rotulo``), em qui-quadrado
        decrescente, com o empate pela forma em NFC na ordem de ponto de
        código.
    """
    return ordenar_formas_do_rotulo(termos)[:N_TERMOS_DO_TEMA]


def _decimal(valor: float) -> str:
    """Valor com ``CASAS_DO_RESUMO`` casas."""
    return f"{valor:.{CASAS_DO_RESUMO}f}"


def texto_do_csv(
    resumo: Iterable[tuple[int, Sequence[FrasePontuada]]],
) -> str:
    """Texto do ``resumo_classes.csv``, com o cabeçalho e LF.

    Args:
        resumo: (classe, frases selecionadas em ordem de escore) de cada
            classe, na ordem de gravação.

    Returns:
        O CSV com separador ``;``. A ``posicao`` é a da frase no resumo da
        classe, a partir de 1. A frase vai entre aspas quando traz ``;``,
        aspas ou quebra de linha.
    """
    saida = io.StringIO()
    escritor = csv.writer(saida, delimiter=SEPARADOR_DO_CSV, lineterminator="\n")
    escritor.writerow(COLUNAS_DO_RESUMO)
    for classe, frases in resumo:
        for posicao, p in enumerate(frases, start=1):
            escritor.writerow((
                classe, posicao, p.candidata.uce_id, p.candidata.texto,
                _decimal(p.escore), _decimal(p.pagerank),
                _decimal(p.sobreposicao),
                SEPARADOR_DOS_TERMOS.join(p.termos_casados),
            ))
    return saida.getvalue()
