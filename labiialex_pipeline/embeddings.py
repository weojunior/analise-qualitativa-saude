"""Tópicos por embeddings das UCEs (B6-1, RN-41).

Cada UCE com texto vira um vetor: o texto (``uce_texts.csv``, em NFC) é
tokenizado pelo tokenizador do modelo, sem truncar, e dividido em blocos
consecutivos de até ``capacidade`` tokens de conteúdo. Cada bloco é
codificado, e o vetor da UCE é a média dos vetores dos blocos ponderada pelo
número de tokens de conteúdo de cada um, normalizada em L2.

Os vetores são agrupados pelo k-means completo (``sklearn.cluster.KMeans``,
algoritmo de Lloyd, 10 inícios k-means++, semente 42, parada quando a partição
não muda). Os grupos viram tópicos numerados de 1 a K pelo tamanho
decrescente e, no empate, pela primeira UCE no corpus. Os termos de cada
tópico saem do qui-quadrado assinado sobre a matriz da preparação
(``reinert._signed_chi2_terms``, a rotina do RN-26), e não do texto bruto.

O codificador é recebido pronto (protocolo ``Codificador``): o real fica em
``modelo_embeddings`` e a suíte usa um falso, sem torch. Este módulo não
importa o sentence-transformers.
"""

from __future__ import annotations

import unicodedata
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Protocol

import numpy as np
from sklearn.cluster import KMeans
from sklearn.metrics import adjusted_rand_score
from threadpoolctl import threadpool_limits

from .errors import EmbeddingError
from .reinert import CHI2_THRESHOLD, CharacteristicTerm, _signed_chi2_terms

#: K-means: algoritmo, inícios, semente, teto de iterações e tolerância. Com
#: tolerância 0, a parada é a partição não mudar, como no ``stats::kmeans``.
ALGORITMO = "lloyd"
N_INICIOS = 10
SEMENTE = 42
MAX_ITERACOES = 300
TOLERANCIA = 0.0
#: Threads do k-means (o resultado não depende disso; fixo para repetir).
THREADS_DO_KMEANS = 1
#: Faixa do K: de ``K_MINIMO`` a min(``K_MAXIMO``, UCEs com texto menos 1).
K_MINIMO = 2
K_MAXIMO = 50
#: UCEs mais próximas do centroide listadas por tópico.
N_REPRESENTATIVAS = 5
#: Forma normal dos textos e dos ids.
FORMA_NORMAL = "NFC"
#: Casas do Rand ajustado contra a CHD, como no ``run_chd.py``.
CASAS_DO_RAND = 4


class Codificador(Protocol):
    """O que o núcleo precisa do modelo de embeddings.

    Attributes:
        capacidade: tokens de conteúdo por bloco.
        descricao: identidade do modelo, para o JSON da etapa.
    """

    capacidade: int
    descricao: dict[str, Any]

    def tokenizar(self, texto: str) -> list[int]:
        """Ids dos tokens de conteúdo do texto, sem especiais e sem truncar."""
        ...

    def codificar_blocos(self, blocos: Sequence[Sequence[int]]) -> np.ndarray:
        """Um vetor por bloco de ids, matriz ``len(blocos) x dimensão``."""
        ...


@dataclass(frozen=True)
class Agrupamento:
    """Resultado do k-means.

    Attributes:
        rotulos: grupo de cada vetor, de 0 a K-1, como o scikit-learn devolve.
        centroides: centroide de cada grupo, na ordem dos rótulos.
        inercia: soma dos quadrados das distâncias aos centroides.
        iteracoes: iterações do melhor início.
    """

    rotulos: np.ndarray
    centroides: np.ndarray
    inercia: float
    iteracoes: int


def separar_textos(
    linhas: Sequence[tuple[str, str]],
) -> tuple[list[str], list[str], list[str]]:
    """Separa as UCEs com texto das sem texto, com id e texto em NFC.

    Args:
        linhas: pares (``uce_id``, texto), na ordem do ``uce_texts.csv``.

    Returns:
        Os ids e os textos das UCEs com texto, e os ids das UCEs cujo texto é
        vazio ou só espaço, todos na ordem de entrada.
    """
    ids: list[str] = []
    textos: list[str] = []
    sem_texto: list[str] = []
    for uce_id, texto in linhas:
        uce_id = unicodedata.normalize(FORMA_NORMAL, uce_id)
        texto = unicodedata.normalize(FORMA_NORMAL, texto).strip()
        if texto:
            ids.append(uce_id)
            textos.append(texto)
        else:
            sem_texto.append(uce_id)
    return ids, textos, sem_texto


def faixa_de_k(n_com_texto: int) -> tuple[int, int]:
    """Dá a faixa do K: de 2 a min(50, UCEs com texto menos 1).

    Args:
        n_com_texto: UCEs com texto.

    Returns:
        O menor e o maior K aceitos. Com menos de 3 UCEs o maior fica abaixo
        do menor.
    """
    return K_MINIMO, min(K_MAXIMO, n_com_texto - 1)


def conferir_k(k: int, n_com_texto: int) -> None:
    """Confere o ``--k`` contra o número de UCEs com texto.

    Args:
        k: número de tópicos pedido.
        n_com_texto: UCEs com texto.

    Raises:
        EmbeddingError: há menos de 3 UCEs com texto, ou o K está fora da
            faixa de ``faixa_de_k``. A mensagem dá a faixa.
    """
    minimo, maximo = faixa_de_k(n_com_texto)
    if maximo < minimo:
        raise EmbeddingError(
            f"os tópicos por embeddings pedem pelo menos {K_MINIMO + 1} UCEs com "
            f"texto, e a preparação tem {n_com_texto}")
    if not minimo <= k <= maximo:
        raise EmbeddingError(
            f"--k deve ir de {minimo} a {maximo} com {n_com_texto} UCEs com "
            f"texto (recebido {k})")


def dividir_em_blocos(ids: Sequence[int], capacidade: int) -> list[list[int]]:
    """Divide os ids em blocos consecutivos, sem sobreposição e sem truncar.

    Args:
        ids: ids dos tokens de conteúdo.
        capacidade: tamanho máximo do bloco.

    Returns:
        Os blocos, todos com ``capacidade`` ids menos o último.

    Raises:
        EmbeddingError: capacidade menor que 1.
    """
    if capacidade < 1:
        raise EmbeddingError(
            f"a capacidade do bloco deve ser 1 ou mais ({capacidade})")
    return [list(ids[i:i + capacidade]) for i in range(0, len(ids), capacidade)]


def codificar_uces(
    textos: Sequence[str], codificador: Codificador,
) -> tuple[np.ndarray, list[int]]:
    """Codifica cada texto pela média ponderada dos blocos, normalizada em L2.

    Args:
        textos: textos das UCEs com texto.
        codificador: o modelo (ver ``Codificador``).

    Returns:
        A matriz ``len(textos) x dimensão`` em float32, uma linha por UCE com
        norma 1, e o número de blocos de cada UCE.

    Raises:
        EmbeddingError: um texto não dá nenhum token (a mensagem dá a posição
            da UCE, sem o texto), ou o codificador devolve número de linhas
            errado, valor não finito ou vetor nulo.
    """
    blocos: list[list[int]] = []
    n_blocos: list[int] = []
    for posicao, texto in enumerate(textos, start=1):
        da_uce = dividir_em_blocos(codificador.tokenizar(texto),
                                   codificador.capacidade)
        if not da_uce:
            raise EmbeddingError(
                f"a UCE com texto na posição {posicao} não deu nenhum token")
        blocos.extend(da_uce)
        n_blocos.append(len(da_uce))
    vetores_dos_blocos = np.asarray(codificador.codificar_blocos(blocos),
                                    dtype=np.float64)
    if vetores_dos_blocos.ndim != 2 or vetores_dos_blocos.shape[0] != len(blocos):
        raise EmbeddingError(
            f"o codificador devolveu {vetores_dos_blocos.shape} para "
            f"{len(blocos)} blocos")
    if not np.isfinite(vetores_dos_blocos).all():
        raise EmbeddingError("o codificador devolveu valor não finito")
    pesos = np.array([len(b) for b in blocos], dtype=np.float64)
    vetores = np.empty((len(textos), vetores_dos_blocos.shape[1]), dtype=np.float64)
    inicio = 0
    for linha, quantos in enumerate(n_blocos):
        fim = inicio + quantos
        vetores[linha] = (pesos[inicio:fim] @ vetores_dos_blocos[inicio:fim]
                          / pesos[inicio:fim].sum())
        inicio = fim
    return _normalizar_l2(vetores).astype(np.float32), n_blocos


def _normalizar_l2(vetores: np.ndarray) -> np.ndarray:
    """Divide cada linha pela norma L2 dela.

    Args:
        vetores: matriz em float64.

    Returns:
        A matriz com linhas de norma 1.

    Raises:
        EmbeddingError: uma linha tem norma 0 (a mensagem dá a posição).
    """
    normas = np.linalg.norm(vetores, axis=1)
    nulas = np.flatnonzero(normas == 0)
    if nulas.size:
        raise EmbeddingError(
            f"o vetor da UCE com texto na posição {int(nulas[0]) + 1} é nulo")
    return vetores / normas[:, None]


def agrupar(
    vetores: np.ndarray, k: int, centros_iniciais: np.ndarray | None = None,
) -> Agrupamento:
    """Agrupa os vetores pelo k-means de Lloyd.

    Sem ``centros_iniciais``, é o caminho de produção: k-means++ com
    ``N_INICIOS`` inícios e semente ``SEMENTE``, e vale o início de menor
    inércia. Com eles, um início só, a partir desses centros (o que o teste
    contra o ``stats::kmeans`` do R usa).

    Args:
        vetores: um vetor por linha.
        k: número de grupos.
        centros_iniciais: matriz ``k x dimensão`` ou None.

    Returns:
        Rótulos, centroides, inércia e iterações.

    Raises:
        EmbeddingError: há menos vetores distintos que ``k``, ou a partição
            final deixa algum dos ``k`` grupos vazio.
    """
    dados = np.asarray(vetores, dtype=np.float64)
    distintos = np.unique(dados, axis=0).shape[0]
    if distintos < k:
        raise EmbeddingError(
            f"há {distintos} vetores distintos, menos que os {k} tópicos pedidos")
    if centros_iniciais is None:
        modelo = KMeans(n_clusters=k, init="k-means++", n_init=N_INICIOS,
                        random_state=SEMENTE, algorithm=ALGORITMO,
                        max_iter=MAX_ITERACOES, tol=TOLERANCIA)
    else:
        modelo = KMeans(n_clusters=k,
                        init=np.asarray(centros_iniciais, dtype=np.float64),
                        n_init=1, algorithm=ALGORITMO, max_iter=MAX_ITERACOES,
                        tol=TOLERANCIA)
    with threadpool_limits(limits=THREADS_DO_KMEANS):
        modelo.fit(dados)
    ocupados = np.unique(modelo.labels_).size
    if ocupados != k:
        raise EmbeddingError(
            f"o k-means deixou só {ocupados} dos {k} tópicos com UCE; "
            "tente outro --k")
    return Agrupamento(
        rotulos=np.asarray(modelo.labels_, dtype=np.int64),
        centroides=np.asarray(modelo.cluster_centers_, dtype=np.float64),
        inercia=float(modelo.inertia_),
        iteracoes=int(modelo.n_iter_),
    )


def numerar_topicos(rotulos: np.ndarray) -> np.ndarray:
    """Numera os grupos de 1 a K pelo tamanho decrescente.

    No empate do tamanho, vem antes o grupo cuja primeira UCE aparece antes.
    A numeração não depende da ordem dos rótulos do scikit-learn.

    Args:
        rotulos: grupo de cada UCE, de 0 a K-1, na ordem do corpus.

    Returns:
        O tópico de cada UCE, de 1 a K.
    """
    grupos = np.unique(rotulos)
    primeira = {int(g): int(np.flatnonzero(rotulos == g)[0]) for g in grupos}
    tamanho = {int(g): int((rotulos == g).sum()) for g in grupos}
    ordem = sorted(primeira, key=lambda g: (-tamanho[g], primeira[g]))
    novo = {g: posicao for posicao, g in enumerate(ordem, start=1)}
    return np.array([novo[int(r)] for r in rotulos], dtype=np.int64)


def centroides_dos_topicos(
    vetores: np.ndarray, topicos: np.ndarray, k: int,
) -> np.ndarray:
    """Centroide de cada tópico, a média dos vetores das UCEs dele.

    Args:
        vetores: um vetor por UCE.
        topicos: tópico de cada UCE, de 1 a K.
        k: número de tópicos.

    Returns:
        Matriz ``k x dimensão``, a linha ``t - 1`` com o centroide do tópico
        ``t``.
    """
    dados = np.asarray(vetores, dtype=np.float64)
    return np.vstack([dados[topicos == t].mean(axis=0) for t in range(1, k + 1)])


def similaridade_ao_centroide(
    vetores: np.ndarray, centroides: np.ndarray, topicos: np.ndarray,
) -> np.ndarray:
    """Cosseno de cada UCE com o centroide do tópico dela.

    Args:
        vetores: um vetor por UCE.
        centroides: centroide de cada tópico (linha ``t - 1``).
        topicos: tópico de cada UCE, de 1 a K.

    Returns:
        O cosseno de cada UCE, na ordem das linhas.
    """
    dados = np.asarray(vetores, dtype=np.float64)
    proprios = np.asarray(centroides, dtype=np.float64)[topicos - 1]
    produto = np.einsum("ij,ij->i", dados, proprios)
    return produto / (np.linalg.norm(dados, axis=1) * np.linalg.norm(proprios, axis=1))


def similaridade_entre_topicos(
    centroides: np.ndarray,
) -> list[tuple[int, int, float]]:
    """Cosseno entre os centroides de cada par de tópicos.

    Args:
        centroides: centroide de cada tópico (linha ``t - 1``).

    Returns:
        Triplas (tópico a, tópico b, cosseno) com a < b, em ordem de a e b.
    """
    dados = np.asarray(centroides, dtype=np.float64)
    unitarios = dados / np.linalg.norm(dados, axis=1)[:, None]
    cosseno = unitarios @ unitarios.T
    k = dados.shape[0]
    return [(a + 1, b + 1, float(cosseno[a, b]))
            for a in range(k) for b in range(a + 1, k)]


def representativas(
    ids: Sequence[str], topicos: np.ndarray, similaridades: np.ndarray,
    n: int = N_REPRESENTATIVAS,
) -> list[tuple[int, int, str, float]]:
    """As UCEs mais próximas do centroide de cada tópico.

    A ordem é pela similaridade exata decrescente (não pela arredondada do
    CSV) e, no empate exato, pelo ``uce_id`` em NFC.

    Args:
        ids: ``uce_id`` de cada UCE.
        topicos: tópico de cada UCE, de 1 a K.
        similaridades: cosseno de cada UCE com o centroide do tópico dela.
        n: quantas por tópico.

    Returns:
        Quádruplas (tópico, posição a partir de 1, ``uce_id``, similaridade),
        em ordem de tópico e de posição.
    """
    linhas: list[tuple[int, int, str, float]] = []
    for topico in sorted({int(t) for t in topicos}):
        membros = [i for i in range(len(ids)) if int(topicos[i]) == topico]
        membros.sort(key=lambda i: (-float(similaridades[i]),
                                    unicodedata.normalize(FORMA_NORMAL, ids[i])))
        linhas.extend((topico, posicao, ids[i], float(similaridades[i]))
                      for posicao, i in enumerate(membros[:n], start=1))
    return linhas


def termos_dos_topicos(
    matriz: np.ndarray,
    formas: Sequence[str],
    ids_da_matriz: Sequence[str],
    ids: Sequence[str],
    topicos: np.ndarray,
    k: int,
) -> tuple[dict[int, list[CharacteristicTerm]], dict[int, int]]:
    """Formas características de cada tópico pelo qui-quadrado assinado.

    A população são as UCEs da matriz (``dtm.csv``) que têm tópico. A rotina
    é a do perfil da CHD (RN-26): tabela 2x2 sem Yates, limiar 3,84, sinal
    ``+`` para a forma sobre-representada e ``-`` para a sub-representada.

    Args:
        matriz: matriz UCE x forma da preparação (presença).
        formas: forma de cada coluna.
        ids_da_matriz: ``uce_id`` de cada linha da matriz.
        ids: ``uce_id`` de cada UCE com tópico.
        topicos: tópico de cada UCE de ``ids``, de 1 a K.
        k: número de tópicos.

    Returns:
        As formas características de cada tópico (de 1 a K) e quantas UCEs de
        cada tópico entraram na população.
    """
    topico_de = {uce: int(t) for uce, t in zip(ids, topicos)}
    linhas = [i for i, uce in enumerate(ids_da_matriz) if uce in topico_de]
    populacao = np.asarray(matriz)[linhas]
    topico_da_linha = np.array([topico_de[ids_da_matriz[i]] for i in linhas],
                               dtype=np.int64)
    termos: dict[int, list[CharacteristicTerm]] = {}
    n_por_topico: dict[int, int] = {}
    for topico in range(1, k + 1):
        no_topico = topico_da_linha == topico
        n_por_topico[topico] = int(no_topico.sum())
        termos[topico] = _signed_chi2_terms(populacao, no_topico, list(formas),
                                            CHI2_THRESHOLD)
    return termos, n_por_topico


def rand_ajustado_contra_chd(
    ids: Sequence[str], topicos: np.ndarray, classes: Mapping[str, int],
) -> tuple[float | None, int]:
    """Rand ajustado entre os tópicos e as classes da CHD.

    Entram as UCEs com tópico e com classe maior que 0 na CHD.

    Args:
        ids: ``uce_id`` de cada UCE com tópico.
        topicos: tópico de cada UCE.
        classes: classe da CHD de cada UCE (``classe_py`` do
            ``chd/chd_classes.csv``).

    Returns:
        O Rand ajustado com ``CASAS_DO_RAND`` casas (None com menos de 2 UCEs
        em comum) e o número de UCEs comparadas.
    """
    pares = [(int(t), int(classes[uce])) for uce, t in zip(ids, topicos)
             if int(classes.get(uce, 0)) > 0]
    if len(pares) < 2:
        return None, len(pares)
    valor = adjusted_rand_score([c for _, c in pares], [t for t, _ in pares])
    return round(float(valor), CASAS_DO_RAND), len(pares)
