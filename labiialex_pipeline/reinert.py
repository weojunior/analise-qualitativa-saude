"""Classificação Hierárquica Descendente de Reinert (núcleo canônico, em Python).

Porta do ``CHD.R`` do IRaMuTeQ (Pierre Ratinaud), conferida contra o arquivo do
labiia_lex 1.0.9 (SHA-256 31454693d7ab...93bd4bfd). Opera sobre a matriz binária
UCE x forma ativa. A cada passo:

1. Escolhe a maior classe. No empate, fica a primeira na ordem de texto dos
   rótulos ``2i`` e ``2i+1`` do CHD.R (``which.max`` sobre ``summary``).
2. Monta a sub-matriz da classe sem as formas eliminadas na linhagem e sem as
   formas com soma até 3. Na raiz só saem as colunas vazias. A UCE que fica sem
   forma sai da classificação e recebe a classe 0.
3. Ordena as UCEs pelo 1.º fator da AFC, calculado como o ``boostana``.
4. Busca o corte livre que maximiza o qui-quadrado de inércia (``find.max``).
   Os termos são somados com ``math.fsum``, para que dois cortes empatados
   recebam o mesmo valor, como no ``sum()`` do R x86_64.
5. Realoca UCEs entre as duas filhas (``reclassement des individus``).
6. Registra em cada filha as formas sub-representadas, que saem das divisões
   seguintes da linhagem (``listcol``), com o limiar adaptativo
   ``1,9 x maior/menor + 1,9`` e a correção de Yates quando alguma célula
   observada é menor que 10.

O limiar adaptativo e o Yates valem só no passo 6, como no CHD.R. As formas
características de cada classe saem de um qui-quadrado 2x2 assinado (df=1,
limiar 3.84, sem Yates), calculado só entre as UCEs classificadas.

Onde o CHD.R quebra ou não tem resultado (corte que isola uma UCE, classe sem
corte de qui-quadrado positivo, classe com menos de duas formas), a classe não
é dividida, vira classe final e o resultado traz um aviso.

``select_classes`` faz a seleção de classes do modo padrão do IRaMuTeQ 0.8a7
(``reinert.cfg``: ``nbcl_p1`` 10 e ``mincl`` 0). Roda a CHD com ``nbcl_p1``
classes, calcula ``mincl = round(n / nbcl_p1)`` sobre todas as UCEs do corpus e
transcreve o ``find.terminales`` e o ``make.classes`` do ``chdtxt.R``: fica a
classe final com pelo menos ``mincl`` UCEs, a menor sobe para a mãe quando a
mãe cabe, e as demais UCEs vão para a classe 0. O ``run_chd`` com K classes é a
mesma seleção com ``nbcl_p1 = K`` e ``mincl = 1``.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import NamedTuple

import numpy as np
from scipy import sparse

from .errors import ChdError

#: Limiar de qui-quadrado (df=1, p~0.05) para forma característica.
CHI2_THRESHOLD: float = 3.84

#: Soma mínima de uma forma no subconjunto, fora da raiz (o CHD.R tira soma <= 3).
MIN_COLSUM_IN_SUBSET: int = 4
#: Na raiz o CHD.R só tira as formas que não aparecem.
MIN_COLSUM_AT_ROOT: int = 1
#: Rótulo do CHD.R para a classe inicial, com todas as UCEs.
ROOT_LABEL: int = 1

#: A realocação só roda com as duas filhas com pelo menos este número de UCEs.
MIN_SIDE_FOR_RELOCATION: int = 5

#: Limiar adaptativo da eliminação: inclinação x (maior/menor) + intercepto.
ELIMINATION_SLOPE: float = 1.9
ELIMINATION_INTERCEPT: float = 1.9
#: Casas do arredondamento do limiar (``round(..., digit=6)`` no CHD.R).
ELIMINATION_DIGITS: int = 6
#: Abaixo desta contagem observada, a eliminação usa a correção de Yates.
YATES_MIN_COUNT: int = 10
YATES_CORRECTION: float = 0.5

#: Menor filha aceita. Com uma UCE o CHD.R quebra (``colSums`` de um vetor).
MIN_CHILD_SIZE: int = 2
#: O 1.º fator da AFC pede ao menos duas formas na sub-matriz.
MIN_FORMS_TO_SPLIT: int = 2

#: Menor subamostra da estabilidade (2 x 5 + 1 UCEs, como no motor anterior).
MIN_SUBSAMPLE_UCES: int = 11

#: Classes terminais da fase 1 no padrão do IRaMuTeQ (``nbcl_p1`` do
#: ``reinert.cfg``): a CHD faz ``nbcl_p1 - 1`` divisões.
NBCL_P1: int = 10
#: ``mincl = 0`` no ``reinert.cfg``: o mínimo de UCEs por classe é automático.
MINCL_AUTO: int = 0


@dataclass
class CharacteristicTerm:
    form: str
    chi2: float
    sign: str  # "+" (sobre-representada) ou "-" (sub-representada)
    n_in_class: int
    n_total: int
    min_expected: float = 0.0  # menor célula esperada da 2x2 (<5 => χ² frágil)


@dataclass
class ChdResult:
    n_classes: int
    #: classe (1..K) por UCE, na ordem de uce_ids; 0 para a UCE que ficou sem
    #: forma e saiu da classificação, como no CHD.R
    assignments: np.ndarray
    uce_ids: list[str]
    class_sizes: dict[int, int]
    characteristic_terms: dict[int, list[CharacteristicTerm]]
    split_chi2: list[float] = field(default_factory=list)
    #: topologia da árvore descendente (dendrograma). Cada nó é um dict com
    #: ``children`` ([i, j] de índices em ``tree`` ou None p/ folha), ``chi2`` do
    #: corte, ``size`` (nº de UCEs), ``order`` (ordem da divisão) e, em folhas,
    #: ``label`` (classe final 1..K). A raiz é o nó 0.
    tree: list[dict] = field(default_factory=list)
    #: avisos para o console: classe que não foi dividida e UCEs sem classe
    warnings: list[str] = field(default_factory=list)
    #: classes que a CHD não conseguiu dividir (onde o CHD.R para com erro)
    n_undivided: int = 0


@dataclass
class ClassSelection:
    """Classes escolhidas pela seleção do modo padrão do IRaMuTeQ."""

    #: classes selecionadas (1..K por tamanho), 0 para a UCE que saiu, e a
    #: árvore só com as classes selecionadas
    result: ChdResult
    #: CHD com ``nbcl_p1`` classes, antes da seleção
    phase1: ChdResult
    nbcl_p1: int
    mincl: int
    #: rótulos do CHD.R das classes terminais, na ordem do ``find.terminales``
    terminals: list[int]


@dataclass
class _Leaf:
    """Classe final durante a CHD."""

    rows: np.ndarray  # índices das UCEs na matriz
    label: int  # rótulo do CHD.R: 1 na raiz, 2i e 2i+1 nas filhas da divisão i
    eliminated: frozenset[int]  # formas eliminadas na linhagem
    node: int  # nó correspondente na árvore


@dataclass
class _Split:
    """Bipartição aceita de uma classe."""

    rows: np.ndarray  # UCEs que entraram na divisão
    empty: np.ndarray  # UCEs sem forma, que saem da classificação
    low: np.ndarray  # máscara do lado de coordenada menor (rótulo 2i)
    chi2: float
    eliminated_low: list[int]
    eliminated_high: list[int]


def _split_columns(
    sums: np.ndarray, eliminated: frozenset[int], is_root: bool
) -> np.ndarray:
    """Formas que entram na divisão de uma classe.

    Args:
        sums: soma de cada forma da matriz nas UCEs da classe.
        eliminated: formas eliminadas na linhagem da classe.
        is_root: True na primeira divisão, que só tira as formas ausentes.

    Returns:
        Índices das formas mantidas, em ordem crescente.
    """
    minimum = MIN_COLSUM_AT_ROOT if is_root else MIN_COLSUM_IN_SUBSET
    keep = np.asarray(sums) >= minimum
    if eliminated:
        keep[sorted(eliminated)] = False
    return np.flatnonzero(keep)


def _boostana_first_axis(sub: np.ndarray) -> np.ndarray:
    """Coordenada das UCEs no 1.º fator da AFC, calculada como o boostana.

    O ``boostana`` do anacor.R faz o SVD de ``z = n_ij / sqrt(n_i. n_.j)`` sem
    centrar e usa o 2.º vetor singular, porque o 1.º é o trivial. O resultado é
    o 1.º fator da AFC clássica, e o sinal vem do SVD como no R.

    Args:
        sub: sub-matriz UCE x forma, sem linha nem coluna vazia e com ao menos
            duas UCEs e duas formas.

    Returns:
        A coordenada principal de cada UCE.
    """
    n_total = sub.sum()
    row_sums = sub.sum(axis=1)
    col_sums = sub.sum(axis=0)
    z = sub / np.sqrt(np.outer(row_sums, col_sums))
    u, s, _ = np.linalg.svd(z, full_matrices=False)
    return u[:, 1] / np.sqrt(row_sums) * np.sqrt(n_total) * s[1]


def _chi2_2xV(left: np.ndarray, right: np.ndarray, col_tot: np.ndarray, n: float) -> float:
    """Qui-quadrado de inércia de uma bipartição 2xV (mesmo critério do MyChiSq).

    Os termos ``(x - E)^2 / E`` saem iguais aos do R e são somados com
    ``math.fsum``, que arredonda a soma exata uma vez. O ``sum()`` do R x86_64
    acumula em long double e dá o mesmo double a dois cortes empatados. A soma
    em double do numpy pode deixar um deles um ulp acima e mudar o corte do
    ``find.max`` ou a realocação.

    Args:
        left: contagem de cada forma no lado baixo.
        right: contagem de cada forma no lado alto.
        col_tot: total de cada forma.
        n: total da tabela.

    Returns:
        O qui-quadrado, ou 0.0 quando um dos lados ou a tabela está vazio.
    """
    sr = np.array([left.sum(), right.sum()])
    if sr[0] <= 0 or sr[1] <= 0 or n <= 0:
        return 0.0
    expected = np.outer(sr, col_tot) / n
    obs = np.vstack([left, right])
    mask = expected > 0
    terms = (obs[mask] - expected[mask]) ** 2 / expected[mask]
    return math.fsum(terms.tolist())


def _best_inertia_cut(ordered: np.ndarray) -> tuple[int, float]:
    """Corte livre que maximiza o qui-quadrado de inércia (``find.max`` do CHD.R).

    Testa os cortes de 1 a n-1 UCEs, sem tamanho mínimo, e fica com o primeiro
    máximo estrito.

    Args:
        ordered: sub-matriz com as UCEs ordenadas pelo 1.º fator.

    Returns:
        O número de UCEs antes do corte e o qui-quadrado. ``(0, 0.0)`` quando
        nenhum corte tem qui-quadrado positivo.
    """
    col_tot = ordered.sum(axis=0).astype(float)
    n = col_tot.sum()
    cum = np.cumsum(ordered, axis=0).astype(float)
    best_cut, best_chi2 = 0, 0.0
    for t in range(1, ordered.shape[0]):  # corte entre a UCE t-1 e a t
        left = cum[t - 1]
        chi2 = _chi2_2xV(left, col_tot - left, col_tot, n)
        if chi2 > best_chi2:
            best_cut, best_chi2 = t, chi2
    return best_cut, best_chi2


def _same_switches(current: list[int], previous: list[int]) -> bool:
    """``all(a == b)`` do R, que recicla o vetor menor."""
    size = max(len(current), len(previous))
    return bool(np.all(np.resize(current, size) == np.resize(previous, size)))


def _relocate(sub: np.ndarray, low: np.ndarray) -> np.ndarray:
    """Realocação das UCEs entre as filhas (``reclassement`` do CHD.R).

    Percorre as UCEs e troca de lado a que aumenta o qui-quadrado de inércia.
    Só roda com as duas filhas com ``MIN_SIDE_FOR_RELOCATION`` UCEs ou mais,
    medidas no início da passada anterior, e não protege o tamanho das filhas.
    Para quando uma passada não troca nada ou troca o mesmo conjunto da anterior.

    Args:
        sub: sub-matriz UCE x forma da classe.
        low: máscara do lado baixo depois do corte.

    Returns:
        A nova máscara do lado baixo.
    """
    low = low.copy()
    n_low, n_high = int(low.sum()), int((~low).sum())
    total = float(sub.sum())
    col_tot = sub.sum(axis=0).astype(float)
    n_switched, history = -1, []
    while (n_switched != 0 and n_low >= MIN_SIDE_FOR_RELOCATION
           and n_high >= MIN_SIDE_FOR_RELOCATION):
        counts = np.vstack([sub[low].sum(axis=0), sub[~low].sum(axis=0)]).astype(float)
        inertia = _chi2_2xV(counts[0], counts[1], col_tot, total) / total
        n_low, n_high = int(low.sum()), int((~low).sum())
        switched = []
        for i in range(sub.shape[0]):
            row = sub[i].astype(float)
            moved = counts.copy()
            if low[i]:
                moved[0] -= row
                moved[1] += row
            else:
                moved[0] += row
                moved[1] -= row
            candidate = _chi2_2xV(moved[0], moved[1], col_tot, total) / total
            if inertia - candidate < 0:
                inertia = candidate
                low[i] = not low[i]
                counts = moved
                switched.append(i)
        n_switched = len(switched)
        if switched and history and history[-1] and _same_switches(
            switched, history[-1]
        ):
            n_switched = 0
        history.append(switched)
    return low


def _elimination_threshold(n_low: int, n_high: int) -> float:
    """Limiar adaptativo da eliminação de formas (CHD.R).

    Args:
        n_low: UCEs da filha de rótulo ``2i``.
        n_high: UCEs da filha de rótulo ``2i+1``.

    Returns:
        ``1,9 x (maior/menor) + 1,9``, arredondado em 6 casas.
    """
    ratio = max(n_low, n_high) / min(n_low, n_high)
    return round(ELIMINATION_SLOPE * ratio + ELIMINATION_INTERCEPT, ELIMINATION_DIGITS)


def _eliminated_forms(
    sub: np.ndarray, cols: np.ndarray, low: np.ndarray
) -> tuple[list[int], list[int]]:
    """Formas sub-representadas em cada filha (``listcol`` do CHD.R).

    Para cada forma, compara presença e ausência nas duas filhas. A forma
    ausente de uma filha e presente na outra passa do limiar. A forma presente
    em todas as UCEs de uma filha fica abaixo dele. Nas demais, o qui-quadrado
    leva correção de Yates quando alguma contagem observada é menor que 10.

    Args:
        sub: sub-matriz UCE x forma da classe dividida.
        cols: índice de cada coluna de ``sub`` na matriz completa.
        low: máscara da filha de rótulo ``2i``.

    Returns:
        As formas eliminadas da filha ``2i`` e as da filha ``2i+1``, como
        índices da matriz completa.
    """
    sizes = np.array([low.sum(), (~low).sum()], dtype=float)
    threshold = _elimination_threshold(int(sizes[0]), int(sizes[1]))
    present = np.vstack([sub[low].sum(axis=0), sub[~low].sum(axis=0)]).T
    eliminated_low: list[int] = []
    eliminated_high: list[int] = []
    for j, one in enumerate(present.astype(float)):
        obs = np.vstack([sizes - one, one])  # linhas: ausente, presente
        expected = np.outer(obs.sum(axis=1), sizes) / sizes.sum()
        with np.errstate(divide="ignore", invalid="ignore"):
            if obs[1].min() == 0 and obs[0].min() != 0:
                chi2 = threshold + 1
            elif obs[0].min() == 0 and obs[1].min() != 0:
                chi2 = threshold - 1
            elif np.any(obs < YATES_MIN_COUNT):
                chi2 = float(np.sum(
                    (np.abs(obs - expected) - YATES_CORRECTION) ** 2 / expected))
            else:
                chi2 = float(np.sum((obs - expected) ** 2 / expected))
        if np.isnan(chi2) or chi2 <= threshold:
            continue
        if obs[1, 0] < expected[1, 0]:
            eliminated_low.append(int(cols[j]))
        elif obs[1, 1] < expected[1, 1]:
            eliminated_high.append(int(cols[j]))
    return eliminated_low, eliminated_high


def _pick_class_to_split(sizes: dict[int, int]) -> int:
    """Rótulo da maior classe; no empate, o primeiro em ordem de texto.

    Args:
        sizes: número de UCEs de cada classe divisível, pelo rótulo do CHD.R.

    Returns:
        O rótulo da classe a dividir.
    """
    by_text = sorted(sizes, key=str)
    return max(by_text, key=lambda label: sizes[label])


def _split_leaf(matrix: np.ndarray, leaf: _Leaf, relocate: bool) -> _Split | str:
    """Divide uma classe como o CHD.R.

    Args:
        matrix: matriz UCE x forma completa.
        leaf: classe a dividir.
        relocate: liga a realocação depois do corte.

    Returns:
        A bipartição, ou o motivo pelo qual a classe não pode ser dividida.
    """
    rows = leaf.rows
    cols = _split_columns(
        matrix[rows].sum(axis=0), leaf.eliminated, leaf.label == ROOT_LABEL
    )
    if cols.size < MIN_FORMS_TO_SPLIT:
        return f"sobraram {cols.size} formas depois dos filtros"
    sub = matrix[np.ix_(rows, cols)]
    filled = sub.sum(axis=1) > 0
    empty, rows, sub = rows[~filled], rows[filled], sub[filled]
    if rows.size < MIN_CHILD_SIZE:
        return f"sobraram {rows.size} UCEs com forma"
    axis = _boostana_first_axis(sub)
    order = np.argsort(axis, kind="stable")
    cut, _ = _best_inertia_cut(sub[order])
    if cut == 0:
        return "nenhum corte tem qui-quadrado positivo"
    low = axis <= axis[order[cut - 1]]
    if relocate:
        low = _relocate(sub, low)
    smaller = min(int(low.sum()), int((~low).sum()))
    if smaller < MIN_CHILD_SIZE:
        return f"o melhor corte deixa uma filha com {smaller} UCE"
    col_tot = sub.sum(axis=0).astype(float)
    left = sub[low].sum(axis=0).astype(float)
    chi2 = _chi2_2xV(left, col_tot - left, col_tot, col_tot.sum())
    eliminated_low, eliminated_high = _eliminated_forms(sub, cols, low)
    return _Split(rows, empty, low, chi2, eliminated_low, eliminated_high)


def _signed_chi2_terms(
    matrix: np.ndarray,
    in_class: np.ndarray,
    forms: list[str],
    threshold: float,
) -> list[CharacteristicTerm]:
    """Formas características de uma classe por qui-quadrado 2x2 assinado (df=1).

    Como no ``new.build.prof`` do IRaMuTeQ 0.8a7, entra toda forma com
    qui-quadrado a partir do limiar, inclusive a ausente da classe, que vai ao
    antiperfil com sinal ``-``. A forma que não aparece em nenhuma UCE da
    população fica fora. A ordem é de qui-quadrado decrescente, e o
    empate mantém a ordem das colunas.

    Args:
        matrix: matriz UCE x forma da população (só as UCEs classificadas).
        in_class: máscara das UCEs da classe.
        forms: formas, na ordem das colunas.
        threshold: limiar do qui-quadrado.

    Returns:
        As formas características da classe, de sinal ``+`` e ``-``.
    """
    n_total = matrix.shape[0]
    n_in = int(in_class.sum())
    n_out = n_total - n_in
    if n_in == 0 or n_out == 0:
        return []
    present = matrix > 0
    a = present[in_class].sum(axis=0).astype(float)          # presente & na classe
    b = present[~in_class].sum(axis=0).astype(float)         # presente & fora
    c = n_in - a                                             # ausente & na classe
    d = n_out - b                                            # ausente & fora
    n = float(n_total)
    # qui-quadrado 2x2 sem Yates: n(ad-bc)^2 / ((a+b)(c+d)(a+c)(b+d))
    num = n * (a * d - b * c) ** 2
    den = (a + b) * (c + d) * (a + c) * (b + d)
    with np.errstate(divide="ignore", invalid="ignore"):
        chi2 = np.where(den > 0, num / den, 0.0)
    expected_present = (a + b) * n_in / n
    # menor célula esperada da tabela 2x2 (membership x presença da forma)
    min_exp = np.minimum.reduce([
        (a + b) * n_in / n, (a + b) * n_out / n,
        (c + d) * n_in / n, (c + d) * n_out / n,
    ])
    out: list[CharacteristicTerm] = []
    for j, form in enumerate(forms):
        # a + b > 0: a forma sem UCE na população fica fora com qualquer limiar
        if chi2[j] >= threshold and a[j] + b[j] > 0:
            sign = "+" if a[j] >= expected_present[j] else "-"
            out.append(
                CharacteristicTerm(
                    form=form, chi2=float(chi2[j]), sign=sign,
                    n_in_class=int(a[j]), n_total=int(a[j] + b[j]),
                    min_expected=round(float(min_exp[j]), 2),
                )
            )
    out.sort(key=lambda t: t.chi2, reverse=True)
    return out


def run_chd(
    dtm: sparse.csr_matrix,
    forms: list[str],
    uce_ids: list[str],
    n_classes: int = 5,
    chi2_threshold: float = CHI2_THRESHOLD,
    relocate: bool = True,
) -> ChdResult:
    """Executa a CHD de Reinert e retorna classes + formas características.

    Args:
        dtm: matriz binária UCE x forma ativa.
        forms: formas, na ordem das colunas.
        uce_ids: IDs das UCEs, na ordem das linhas.
        n_classes: número de classes pedido (``x + 1`` iterações do CHD.R).
        chi2_threshold: limiar das formas características.
        relocate: liga a realocação depois de cada corte.

    Returns:
        O resultado, com as classes numeradas de 1 a K por tamanho decrescente
        e, no empate, pela ordem dos rótulos do CHD.R.
    """
    matrix = np.asarray(dtm.todense(), dtype=float)
    n_uce = matrix.shape[0]
    leaves: dict[int, _Leaf] = {
        ROOT_LABEL: _Leaf(np.arange(n_uce), ROOT_LABEL, frozenset(), 0)
    }
    # árvore do dendrograma: nó 0 = raiz (todas as UCEs)
    tree: list[dict] = [{"children": None, "chi2": None, "size": n_uce, "order": 0}]
    unclassified = np.zeros(n_uce, dtype=bool)
    undivisible: set[int] = set()
    split_chi2: list[float] = []
    warnings: list[str] = []

    while len(leaves) < n_classes:
        sizes = {lab: leaf.rows.size for lab, leaf in leaves.items()
                 if lab not in undivisible}
        if not sizes:
            break
        label = _pick_class_to_split(sizes)
        parent = leaves[label]
        split = _split_leaf(matrix, parent, relocate)
        if isinstance(split, str):
            undivisible.add(label)
            warnings.append(
                f"Uma classe de {parent.rows.size} UCEs não foi dividida: {split}. "
                "O CHD.R não tem resultado para esse caso, e a CHD seguiu com as "
                "demais classes.")
            continue
        unclassified[split.empty] = True
        split_chi2.append(split.chi2)
        iteration = len(split_chi2)
        left_node, right_node = len(tree), len(tree) + 1
        for rows in (split.rows[split.low], split.rows[~split.low]):
            tree.append({"children": None, "chi2": None, "size": int(rows.size),
                         "order": iteration})
        tree[parent.node].update(children=[left_node, right_node],
                                 chi2=float(split.chi2), order=iteration)
        del leaves[label]
        leaves[2 * iteration] = _Leaf(
            split.rows[split.low], 2 * iteration,
            parent.eliminated | frozenset(split.eliminated_low), left_node)
        leaves[2 * iteration + 1] = _Leaf(
            split.rows[~split.low], 2 * iteration + 1,
            parent.eliminated | frozenset(split.eliminated_high), right_node)

    # renomeia classes para 1..K por tamanho decrescente; no empate, pelo rótulo
    ordered_labels = sorted(leaves, key=lambda lab: (-leaves[lab].rows.size, lab))
    assignments = np.zeros(n_uce, dtype=int)
    for new_id, lab in enumerate(ordered_labels, start=1):
        assignments[leaves[lab].rows] = new_id
        tree[leaves[lab].node]["label"] = new_id

    n_unclassified = int(unclassified.sum())
    if n_unclassified:
        warnings.append(
            f"{n_unclassified} UCE(s) ficaram sem forma no subconjunto e saíram da "
            "classificação (classe 0), como no CHD.R.")

    class_sizes, characteristic = _class_profiles(
        matrix, assignments, len(ordered_labels), forms, chi2_threshold)
    return ChdResult(
        n_classes=len(ordered_labels),
        assignments=assignments,
        uce_ids=uce_ids,
        class_sizes=class_sizes,
        characteristic_terms=characteristic,
        split_chi2=split_chi2,
        tree=tree,
        warnings=warnings,
        n_undivided=len(undivisible),
    )


def _class_profiles(
    matrix: np.ndarray,
    assignments: np.ndarray,
    n_classes: int,
    forms: list[str],
    chi2_threshold: float,
) -> tuple[dict[int, int], dict[int, list[CharacteristicTerm]]]:
    """Tamanho e formas características de cada classe, só entre as classificadas.

    Args:
        matrix: matriz UCE x forma completa.
        assignments: classe de cada UCE, 0 para a que saiu da classificação.
        n_classes: número de classes, numeradas de 1 a ``n_classes``.
        forms: formas, na ordem das colunas.
        chi2_threshold: limiar das formas características.

    Returns:
        O número de UCEs de cada classe e as formas características dela.
    """
    classified = assignments > 0
    class_sizes: dict[int, int] = {}
    characteristic: dict[int, list[CharacteristicTerm]] = {}
    for class_id in range(1, n_classes + 1):
        in_class = assignments[classified] == class_id
        class_sizes[class_id] = int(in_class.sum())
        characteristic[class_id] = _signed_chi2_terms(
            matrix[classified], in_class, forms, chi2_threshold
        )
    return class_sizes, characteristic


def mincl_auto(n_uce_total: int, nbcl_p1: int = NBCL_P1) -> int:
    """Mínimo de UCEs por classe do IRaMuTeQ com ``mincl = 0``.

    É o ``round(nrow(n1) / (nbt + 1))`` do ``PrintRScript.py``, com
    ``nbt = nbcl_p1 - 1``. O ``round`` do Python leva o meio para o par, como o
    do R (555 UCEs dão 55,5 e 56).

    Args:
        n_uce_total: UCEs do corpus, inclusive as que ficaram sem forma ativa.
        nbcl_p1: classes terminais da fase 1.

    Returns:
        O mínimo de UCEs por classe.
    """
    return round(n_uce_total / nbcl_p1)


def _chd_r_tree(
    result: ChdResult,
) -> tuple[np.ndarray, dict[int, int], dict[int, int], dict[int, list[int]]]:
    """Rótulos do CHD.R na árvore da CHD: 1 na raiz, ``2i`` e ``2i+1`` nas filhas
    da divisão ``i``.

    Args:
        result: CHD com a árvore em ``tree``.

    Returns:
        O rótulo da classe final de cada UCE (0 para a classe 0), o tamanho de
        cada rótulo ao nascer, a mãe de cada rótulo e as filhas de cada rótulo
        dividido.
    """
    tree = result.tree
    label_of_node = {0: ROOT_LABEL}
    sizes = {ROOT_LABEL: tree[0]["size"]}
    mothers: dict[int, int] = {}
    daughters: dict[int, list[int]] = {}
    pending = [0]
    while pending:
        node = pending.pop()
        children = tree[node]["children"]
        if not children:
            continue
        division = tree[node]["order"]
        pair = [2 * division, 2 * division + 1]
        daughters[label_of_node[node]] = pair
        for child, label in zip(children, pair):
            label_of_node[child] = label
            mothers[label] = label_of_node[node]
            sizes[label] = tree[child]["size"]
            pending.append(child)
    leaf_of_uce = np.zeros(len(result.assignments), dtype=int)
    for node, data in enumerate(tree):
        if not data["children"]:
            leaf_of_uce[result.assignments == data["label"]] = label_of_node[node]
    return leaf_of_uce, sizes, mothers, daughters


def _descendants(daughters: dict[int, list[int]], label: int) -> list[int]:
    """Filhas, netas e demais descendentes de um rótulo (``getfille`` do chdtxt.R).

    Args:
        daughters: filhas de cada rótulo dividido.
        label: rótulo do CHD.R.

    Returns:
        Os descendentes, cada filha seguida dos descendentes dela.
    """
    out: list[int] = []
    for child in daughters.get(label, []):
        out.append(child)
        out.extend(_descendants(daughters, child))
    return out


def _find_terminals(
    leaf_of_uce: np.ndarray,
    sizes: dict[int, int],
    mothers: dict[int, int],
    daughters: dict[int, list[int]],
    mincl: int,
) -> list[int]:
    """Classes terminais da seleção (``find.terminales`` do chdtxt.R).

    A classe final com pelo menos ``mincl`` UCEs é terminal. A menor sobe para
    a mãe quando a mãe nasceu com ``mincl`` UCEs ou mais e nenhuma outra
    descendente dela é terminal ou está na fila. Com descendente na fila, a mãe
    entra na fila. Nos outros casos, e quando a mãe é a raiz, a classe sai. A
    transcrição mantém a semântica do R: cada volta percorre a fila como estava
    no início dela, e a fila e as terminais aceitam rótulos repetidos.

    Args:
        leaf_of_uce: rótulo do CHD.R da classe final de cada UCE, 0 para a
            classe 0.
        sizes: tamanho de cada rótulo ao nascer.
        mothers: mãe de cada rótulo.
        daughters: filhas de cada rótulo dividido.
        mincl: mínimo de UCEs por classe.

    Returns:
        Os rótulos das classes terminais, na ordem em que entraram. Lista vazia
        quando nenhuma classe final tem ``mincl`` UCEs.
    """
    labels, counts = np.unique(leaf_of_uce, return_counts=True)
    names = [int(label) for label in labels]
    terminals = [label for label, n in zip(names, counts) if n >= mincl]
    pending = [label for label in names if label not in terminals]
    terminals = [label for label in terminals if label != 0]
    if not terminals:
        return []
    pending = [label for label in pending if label != 0]
    while pending:
        for label in list(pending):
            mother = mothers[label]
            if mother == ROOT_LABEL:
                pending = [p for p in pending if p != label]
                continue
            others = [d for d in _descendants(daughters, mother) if d != label]
            other_pending = any(d in pending for d in others)
            other_terminal = any(d in terminals for d in others)
            mother_fits = sizes[mother] >= mincl
            if mother_fits and not other_pending and not other_terminal:
                terminals.append(mother)
                for done in [*others, label, mother]:
                    pending = [p for p in pending if p != done]
            elif mother_fits and not other_terminal:
                pending = [mother] + [p for p in pending if p != label]
            else:
                pending = [p for p in pending if p != label]
    return terminals


def _make_classes(
    terminals: list[int], leaf_of_uce: np.ndarray, daughters: dict[int, list[int]]
) -> np.ndarray:
    """Classe de cada UCE pelas terminais (``make.classes`` do chdtxt.R).

    A terminal ``i`` (a partir de 1) recebe as UCEs da classe final de mesmo
    rótulo ou, quando é uma mãe, as das classes finais descendentes dela. Uma
    terminal posterior sobrescreve uma anterior, como no R.

    Args:
        terminals: rótulos do CHD.R, na ordem do ``find.terminales``.
        leaf_of_uce: rótulo do CHD.R da classe final de cada UCE.
        daughters: filhas de cada rótulo dividido.

    Returns:
        O número da terminal de cada UCE, 0 para a UCE que saiu.
    """
    present = set(leaf_of_uce.tolist())
    classes = np.zeros(len(leaf_of_uce), dtype=int)
    for number, label in enumerate(terminals, start=1):
        if label in present:
            leaves = [label]
        else:
            leaves = [d for d in _descendants(daughters, label) if d in present]
        for leaf in leaves:
            classes[leaf_of_uce == leaf] = number
    return classes


def _renumber_by_size(classes: np.ndarray, terminals: list[int]) -> np.ndarray:
    """Numera as classes de 1 a K por tamanho, como o ``run_chd``.

    Args:
        classes: número da terminal de cada UCE, 0 para a que saiu.
        terminals: rótulo do CHD.R de cada terminal, na ordem dos números.

    Returns:
        A classe de cada UCE. No empate de tamanho, vem antes o menor rótulo
        do CHD.R. Terminal sem UCE não vira classe.
    """
    counts = np.bincount(classes, minlength=len(terminals) + 1)
    numbers = [n for n in range(1, len(terminals) + 1) if counts[n] > 0]
    numbers.sort(key=lambda n: (-counts[n], terminals[n - 1]))
    renumbered = np.zeros_like(classes)
    for new_id, number in enumerate(numbers, start=1):
        renumbered[classes == number] = new_id
    return renumbered


def _leaf_classes(phase1: ChdResult, assignments: np.ndarray) -> dict[int, int]:
    """Classe selecionada de cada classe final da fase 1.

    Args:
        phase1: CHD da fase 1.
        assignments: classe selecionada de cada UCE, 0 para a que saiu.

    Returns:
        A classe selecionada pelo índice do nó da folha em ``phase1.tree``. As
        UCEs de uma folha vão todas para a mesma classe.
    """
    out: dict[int, int] = {}
    for node, data in enumerate(phase1.tree):
        if data["children"] is None:
            rows = np.flatnonzero(phase1.assignments == data["label"])
            out[node] = int(assignments[rows[0]])
    return out


def _selected_tree(
    tree: list[dict], leaf_class: dict[int, int], class_sizes: dict[int, int]
) -> list[dict]:
    """Árvore só com as classes selecionadas, como o ``tree.cut1`` do IRaMuTeQ.

    A classe final que saiu some, o ramo com uma única classe vira folha e o nó
    com uma só filha dá lugar a ela. As divisões que sobram são renumeradas de 1
    em diante, na ordem original.

    Args:
        tree: árvore da fase 1.
        leaf_class: classe selecionada de cada folha da fase 1, 0 para a que
            saiu.
        class_sizes: UCEs de cada classe selecionada.

    Returns:
        A árvore no formato de ``ChdResult.tree``, com a raiz no nó 0.
    """
    def classes_under(node: int) -> set[int]:
        data = tree[node]
        if data["children"] is None:
            return {leaf_class[node]} - {0}
        return set().union(*(classes_under(c) for c in data["children"]))

    def build(node: int) -> dict | None:
        data = tree[node]
        under = classes_under(node)
        if not under:
            return None
        if len(under) == 1:
            label = under.pop()
            return {"children": None, "chi2": None, "size": class_sizes[label],
                    "order": data["order"], "label": label}
        kept = [b for b in (build(c) for c in data["children"]) if b is not None]
        if len(kept) == 1:
            return kept[0]
        return {"children": kept, "chi2": data["chi2"], "size": data["size"],
                "order": data["order"]}

    root = build(0)
    divisions = sorted(_internal_orders(root))
    rank = {order: i for i, order in enumerate(divisions, start=1)}
    flat: list[dict] = []

    def flatten(node: dict, parent_rank: int) -> int:
        index = len(flat)
        flat.append(dict(node))
        if node["children"] is None:
            flat[index]["order"] = parent_rank
            return index
        own = rank[node["order"]]
        flat[index]["order"] = own
        flat[index]["children"] = [flatten(c, own) for c in node["children"]]
        return index

    flatten(root, 0)
    return flat


def _internal_orders(node: dict) -> list[int]:
    """Ordem de divisão de cada nó interno de uma árvore aninhada."""
    if node["children"] is None:
        return []
    out = [node["order"]]
    for child in node["children"]:
        out.extend(_internal_orders(child))
    return out


def select_classes(
    dtm: sparse.csr_matrix,
    forms: list[str],
    uce_ids: list[str],
    n_uce_total: int,
    nbcl_p1: int = NBCL_P1,
    mincl: int = MINCL_AUTO,
    chi2_threshold: float = CHI2_THRESHOLD,
    relocate: bool = True,
) -> ClassSelection:
    """Seleção de classes do modo padrão do IRaMuTeQ sobre a CHD.

    Args:
        dtm: matriz binária UCE x forma ativa.
        forms: formas, na ordem das colunas.
        uce_ids: IDs das UCEs, na ordem das linhas.
        n_uce_total: UCEs do corpus, base do ``mincl`` automático. Inclui as
            UCEs sem forma ativa, que a matriz não tem, como no IRaMuTeQ.
        nbcl_p1: classes terminais da fase 1 (``nbcl_p1 - 1`` divisões).
        mincl: mínimo de UCEs por classe. ``MINCL_AUTO`` calcula pelo
            ``mincl_auto``.
        chi2_threshold: limiar das formas características.
        relocate: liga a realocação depois de cada corte.

    Returns:
        A seleção, com as classes numeradas por tamanho e 0 para a UCE que
        saiu, as formas características calculadas só entre as classificadas e
        a árvore só com as classes selecionadas.

    Raises:
        ChdError: quando nenhuma classe da fase 1 tem ``mincl`` UCEs.
    """
    phase1 = run_chd(dtm, forms, uce_ids, n_classes=nbcl_p1,
                     chi2_threshold=chi2_threshold, relocate=relocate)
    minimum = mincl if mincl > MINCL_AUTO else mincl_auto(n_uce_total, nbcl_p1)
    leaf_of_uce, sizes, mothers, daughters = _chd_r_tree(phase1)
    terminals = _find_terminals(leaf_of_uce, sizes, mothers, daughters, minimum)
    if not terminals:
        raise ChdError(
            f"Nenhuma classe da fase 1 tem {minimum} UCEs ou mais (mincl). O "
            "IRaMuTeQ termina sem classes neste caso. Reduza o --mincl ou o "
            "--nbcl-p1, ou use --selecao k.")
    assignments = _renumber_by_size(
        _make_classes(terminals, leaf_of_uce, daughters), terminals)
    n_classes = int(assignments.max())
    matrix = np.asarray(dtm.todense(), dtype=float)
    class_sizes, characteristic = _class_profiles(
        matrix, assignments, n_classes, forms, chi2_threshold)
    warnings = list(phase1.warnings)
    if phase1.n_undivided:
        warnings.append(
            f"Na fase 1 da seleção, {phase1.n_undivided} classe(s) não puderam ser "
            f"divididas, e a CHD fez {len(phase1.split_chi2)} de {nbcl_p1 - 1} "
            "divisões com as demais. O IRaMuTeQ não teria resultado neste "
            "corpus, porque o CHD.R para com erro na classe que não divide.")
    result = ChdResult(
        n_classes=n_classes,
        assignments=assignments,
        uce_ids=uce_ids,
        class_sizes=class_sizes,
        characteristic_terms=characteristic,
        split_chi2=list(phase1.split_chi2),
        tree=_selected_tree(
            phase1.tree, _leaf_classes(phase1, assignments), class_sizes),
        warnings=warnings,
        n_undivided=phase1.n_undivided,
    )
    return ClassSelection(result, phase1, nbcl_p1, minimum, terminals)


def chd_stability(
    dtm: sparse.csr_matrix,
    forms: list[str],
    uce_ids: list[str],
    assignments: np.ndarray,
    n_classes: int,
    n_runs: int = 8,
    subsample: float = 0.85,
    seed: int = 0,
    selection: bool = False,
    nbcl_p1: int = NBCL_P1,
    mincl: int = MINCL_AUTO,
    relocate: bool = True,
) -> dict:
    """Resumo da estabilidade da CHD. Ver ``measure_stability``."""
    return measure_stability(
        dtm, forms, uce_ids, assignments, n_classes, n_runs=n_runs,
        subsample=subsample, seed=seed, selection=selection, nbcl_p1=nbcl_p1,
        mincl=mincl, relocate=relocate).summary


class Stability(NamedTuple):
    """Estabilidade da CHD por subamostragem.

    Attributes:
        summary: médias dentro da classe e entre classes, para o
            ``comparison.json``.
        by_pair: média por par de classes de referência, com a diagonal e a menor
            classe primeiro. None no par sem UCEs juntas em nenhuma subamostra.
    """

    summary: dict
    by_pair: dict[tuple[int, int], float | None]


def measure_stability(
    dtm: sparse.csr_matrix,
    forms: list[str],
    uce_ids: list[str],
    assignments: np.ndarray,
    n_classes: int,
    n_runs: int = 8,
    subsample: float = 0.85,
    seed: int = 0,
    selection: bool = False,
    nbcl_p1: int = NBCL_P1,
    mincl: int = MINCL_AUTO,
    relocate: bool = True,
) -> Stability:
    """Estabilidade da CHD por subamostragem: co-classificação de pares de UCEs.

    Roda a CHD em ``n_runs`` subamostras e mede com que frequência pares de UCEs
    da MESMA classe de referência continuam juntos (within) versus pares de
    classes diferentes (between). within alto e between baixo => classes estáveis.
    A classe 0 (UCE sem forma, fora da classificação) não é classe: a UCE nela
    fica fora dos pares na referência e na rodada em que saiu.

    Com ``selection``, cada rodada refaz a seleção do IRaMuTeQ
    (``select_classes`` com ``nbcl_p1`` e ``mincl``) em vez da CHD com
    ``n_classes``. O ``mincl`` automático usa as UCEs da subamostra, e o
    resultado ganha ``n_classes_by_run``. A rodada sem classe acima do ``mincl``
    conta com 0 classes e deixa todas as UCEs fora dos pares. ``relocate`` é o
    da CHD de referência, para não medir as classes de um método contra as
    rodadas de outro.
    """
    rng = np.random.RandomState(seed)
    n = dtm.shape[0]
    coassoc = np.zeros((n, n), dtype=np.float32)
    copresent = np.zeros((n, n), dtype=np.float32)
    size = max(int(subsample * n), MIN_SUBSAMPLE_UCES)
    classes_by_run: list[int] = []
    for r in range(n_runs):
        idx = np.sort(rng.choice(n, size=min(size, n), replace=False))
        sub_ids = [uce_ids[i] for i in idx]
        if selection:
            run_labels, run_classes = _selection_labels(
                dtm[idx], forms, sub_ids, nbcl_p1, mincl, relocate)
            classes_by_run.append(run_classes)
        else:
            run_labels = run_chd(dtm[idx], forms, sub_ids,
                                 n_classes=n_classes, relocate=relocate).assignments
        labels = np.full(n, -1)
        labels[idx] = run_labels
        classified = labels > 0  # na subamostra e fora da classe 0
        po = np.outer(classified, classified)
        copresent += po
        coassoc += ((labels[:, None] == labels[None, :]) & po).astype(np.float32)

    triu = np.triu_indices(n, 1)
    with np.errstate(divide="ignore", invalid="ignore"):
        rates = np.where(copresent > 0, coassoc / np.maximum(copresent, 1), np.nan)
    same = (assignments[:, None] == assignments[None, :])[triu]
    in_reference = assignments > 0
    compared = np.outer(in_reference, in_reference)[triu]
    within = float(np.nanmean(rates[triu][same & compared]))
    between = float(np.nanmean(rates[triu][~same & compared]))
    out = {
        "n_runs": n_runs,
        "subsample": subsample,
        "within_class_coassoc": round(within, 4),
        "between_class_coassoc": round(between, 4),
        "stability": round(within - between, 4),
    }
    if selection:
        out["n_classes_by_run"] = classes_by_run
    return Stability(out, _mean_by_class_pair(rates, assignments))


def _mean_by_class_pair(
    rates: np.ndarray, assignments: np.ndarray,
) -> dict[tuple[int, int], float | None]:
    """Média da co-classificação por par de classes de referência.

    Args:
        rates: co-classificação de cada par de UCEs, NaN no par que nunca
            entrou junto numa subamostra.
        assignments: classe de referência de cada UCE. A classe 0 fica fora.
    """
    classes = [int(c) for c in np.unique(assignments) if c > 0]
    means: dict[tuple[int, int], float | None] = {}
    for position, first in enumerate(classes):
        for second in classes[position:]:
            block = rates[np.ix_(assignments == first, assignments == second)]
            if first == second:
                block = block[np.triu_indices(block.shape[0], 1)]
            valid = block[~np.isnan(block)]
            means[first, second] = float(valid.mean()) if valid.size else None
    return means


def _selection_labels(
    dtm: sparse.csr_matrix, forms: list[str], uce_ids: list[str],
    nbcl_p1: int, mincl: int, relocate: bool,
) -> tuple[np.ndarray, int]:
    """Classes da seleção do IRaMuTeQ numa subamostra da estabilidade.

    Args:
        dtm: matriz da subamostra.
        forms: formas, na ordem das colunas.
        uce_ids: IDs das UCEs da subamostra.
        nbcl_p1: classes terminais da fase 1.
        mincl: mínimo de UCEs por classe, ``MINCL_AUTO`` para o automático.
        relocate: se cada divisão realoca as UCEs.

    Returns:
        A classe de cada UCE e o número de classes. Sem classe acima do
        ``mincl``, todas as UCEs na classe 0 e 0 classes.
    """
    try:
        selection = select_classes(dtm, forms, uce_ids, n_uce_total=dtm.shape[0],
                                   nbcl_p1=nbcl_p1, mincl=mincl,
                                   relocate=relocate)
    except ChdError:
        return np.zeros(dtm.shape[0], dtype=int), 0
    return selection.result.assignments, selection.result.n_classes
