"""Construção da matriz UCE x formas ativas e exportação para os motores R/Python.

A CHD de Reinert opera sobre uma matriz binária (presença/ausência) de formas
ativas por UCE, mantendo apenas formas com frequência global >= ``min_freq``.
A preparação grava também as ocorrências de cada forma por UCE, com as mesmas
linhas e colunas, para a distância de Labbé (RN-09), que soma ocorrências.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from scipy import sparse

from .corpus import Uce
from .errors import MatrixError

#: Frequência mínima global de uma forma para entrar na matriz (tradição Reinert).
DEFAULT_MIN_FREQ: int = 3

#: Número mínimo de UCEs para uma análise minimamente estável.
MIN_UCES: int = 4

#: Matriz binária UCE x forma ativa (CHD, scripts R e demais etapas).
NOME_DTM: str = "dtm.csv"

#: Ocorrências UCE x forma ativa, com as linhas e colunas do ``dtm.csv`` (RN-09).
NOME_DTM_CONTAGENS: str = "dtm_contagens.csv"

#: Cabeçalho da primeira coluna das duas matrizes.
COLUNA_ID_UCE: str = "uce_id"


@dataclass
class DocTermMatrix:
    """Matriz esparsa binária UCE x forma, as ocorrências e os rótulos.

    Attributes:
        matrix: presença (0/1, int8), shape (n_uces, n_forms).
        forms: formas ativas retidas, na ordem das colunas.
        uce_ids: UCEs retidas, na ordem das linhas.
        form_freq: frequência global (ocorrências) de cada forma.
        form_nuce: número de UCEs em que a forma aparece.
        contagens: ocorrências de cada forma em cada UCE, com as linhas e as
            colunas de ``matrix`` (RN-09).
    """

    matrix: sparse.csr_matrix
    forms: list[str]
    uce_ids: list[str]
    form_freq: dict[str, int]
    form_nuce: dict[str, int]
    contagens: sparse.csr_matrix

    @property
    def shape(self) -> tuple[int, int]:
        return self.matrix.shape


def build_dtm(uces: list[Uce], min_freq: int = DEFAULT_MIN_FREQ) -> DocTermMatrix:
    """Constrói a matriz binária UCE x forma ativa filtrada por frequência.

    Monta também a matriz de ocorrências com as mesmas linhas e colunas.

    Args:
        uces: UCEs com os lemas ativos.
        min_freq: frequência global mínima de uma forma para entrar na matriz.

    Returns:
        A matriz binária, as ocorrências e os rótulos, sem as UCEs vazias.

    Raises:
        MatrixError: poucas UCEs, nenhuma forma retida ou poucas UCEs com
            forma retida.
    """
    if len(uces) < MIN_UCES:
        raise MatrixError(
            f"Apenas {len(uces)} UCEs; mínimo {MIN_UCES}. Corpus pequeno demais."
        )

    global_freq: Counter[str] = Counter()
    per_uce_sets: list[set[str]] = []
    per_uce_counts: list[Counter[str]] = []
    for uce in uces:
        global_freq.update(uce.active_lemmas)
        per_uce_sets.append(set(uce.active_lemmas))
        per_uce_counts.append(Counter(uce.active_lemmas))

    forms = sorted(f for f, c in global_freq.items() if c >= min_freq)
    if not forms:
        raise MatrixError(
            f"Nenhuma forma ativa com frequência >= {min_freq}. "
            "Reduza min_freq ou amplie o corpus."
        )
    form_index = {f: j for j, f in enumerate(forms)}

    rows: list[int] = []
    cols: list[int] = []
    form_nuce: Counter[str] = Counter()
    for i, present in enumerate(per_uce_sets):
        for form in present:
            j = form_index.get(form)
            if j is not None:
                rows.append(i)
                cols.append(j)
                form_nuce[form] += 1

    data = np.ones(len(rows), dtype=np.int8)
    matrix = sparse.csr_matrix(
        (data, (rows, cols)), shape=(len(uces), len(forms)), dtype=np.int8
    )
    contagens = _montar_contagens(per_uce_counts, form_index, matrix.shape)

    # Remove UCEs vazias (sem nenhuma forma ativa retida): degenerariam a CHD.
    # O mínimo vale para as UCEs que ficam na matriz.
    nonempty = np.asarray(matrix.sum(axis=1)).ravel() > 0
    n_kept = int(nonempty.sum())
    if n_kept < MIN_UCES:
        raise MatrixError(
            f"Apenas {n_kept} UCEs com forma retida (de {len(uces)}); mínimo "
            f"{MIN_UCES}. Reduza min_freq ou amplie o corpus."
        )
    if not nonempty.all():
        matrix = matrix[nonempty]
        contagens = contagens[nonempty]
    kept_ids = [u.uce_id for u, keep in zip(uces, nonempty) if keep]

    return DocTermMatrix(
        matrix=matrix.tocsr(),
        forms=forms,
        uce_ids=kept_ids,
        form_freq={f: global_freq[f] for f in forms},
        form_nuce=dict(form_nuce),
        contagens=contagens.tocsr(),
    )


def _montar_contagens(
    per_uce_counts: list[Counter[str]],
    form_index: dict[str, int],
    shape: tuple[int, int],
) -> sparse.csr_matrix:
    """Monta a matriz de ocorrências UCE x forma retida.

    Args:
        per_uce_counts: ocorrências de cada lema ativo, uma UCE por item.
        form_index: coluna de cada forma retida.
        shape: (n_uces, n_formas), o mesmo da matriz binária.

    Returns:
        Matriz esparsa de inteiros, com zero nas formas ausentes da UCE.
    """
    rows: list[int] = []
    cols: list[int] = []
    data: list[int] = []
    for i, counts in enumerate(per_uce_counts):
        for form, count in counts.items():
            j = form_index.get(form)
            if j is not None:
                rows.append(i)
                cols.append(j)
                data.append(count)
    return sparse.csr_matrix(
        (np.asarray(data, dtype=np.int64), (rows, cols)),
        shape=shape, dtype=np.int64,
    )


def build_count_matrix(
    uces: list[Uce], vocabulary: list[str], level: str = "uci"
) -> tuple[np.ndarray, list[str]]:
    """Matriz de CONTAGENS documento x forma (para LDA), sobre um vocabulário fixo.

    ``level='uci'`` agrega por documento (entrevista); ``level='uce'`` por segmento.
    """
    from collections import Counter

    vocab_index = {f: j for j, f in enumerate(vocabulary)}
    buckets: dict[str, Counter[str]] = {}
    order: list[str] = []
    for uce in uces:
        doc_id = uce.uci_id if level == "uci" else uce.uce_id
        if doc_id not in buckets:
            buckets[doc_id] = Counter()
            order.append(doc_id)
        buckets[doc_id].update(uce.active_lemmas)
    matrix = np.zeros((len(order), len(vocabulary)), dtype=int)
    for i, doc_id in enumerate(order):
        for form, count in buckets[doc_id].items():
            j = vocab_index.get(form)
            if j is not None:
                matrix[i, j] = count
    return matrix, order


def export_for_r(dtm: DocTermMatrix, out_dir: str | Path) -> dict[str, Path]:
    """Exporta as matrizes e os rótulos em CSV para os scripts R e as etapas.

    Args:
        dtm: matriz montada pelo ``build_dtm``.
        out_dir: pasta de saída, criada se não existir.

    Returns:
        Os caminhos gravados: ``dtm`` (binária), ``dtm_contagens``
        (ocorrências, mesmo formato) e ``forms``.
    """
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    dtm_path = out_dir / NOME_DTM
    _gravar_matriz(dtm_path, dtm.forms, dtm.uce_ids, dtm.matrix)
    contagens_path = out_dir / NOME_DTM_CONTAGENS
    _gravar_matriz(contagens_path, dtm.forms, dtm.uce_ids, dtm.contagens)

    forms_path = out_dir / "forms.csv"
    with forms_path.open("w", encoding="utf-8", newline="") as handle:
        handle.write("forme;frequencia;n_uce\n")
        for form in dtm.forms:
            handle.write(f"{form};{dtm.form_freq[form]};{dtm.form_nuce.get(form, 0)}\n")

    return {"dtm": dtm_path, "dtm_contagens": contagens_path, "forms": forms_path}


def _gravar_matriz(
    caminho: Path, forms: list[str], uce_ids: list[str], matriz: sparse.csr_matrix,
) -> None:
    """Grava uma matriz UCE x forma em CSV com ``;``, UTF-8 e fim de linha LF.

    Lê a esparsa linha a linha, sem montar a matriz densa inteira.

    Args:
        caminho: arquivo a gravar.
        forms: cabeçalho das colunas, depois de ``uce_id``.
        uce_ids: rótulo de cada linha.
        matriz: valores inteiros em csr, uma linha por UCE.
    """
    linha = np.zeros(len(forms), dtype=np.int64)
    indptr, indices, data = matriz.indptr, matriz.indices, matriz.data
    with caminho.open("w", encoding="utf-8", newline="") as handle:
        handle.write(f"{COLUNA_ID_UCE};" + ";".join(forms) + "\n")
        for i, uce_id in enumerate(uce_ids):
            inicio, fim = indptr[i], indptr[i + 1]
            linha[:] = 0
            linha[indices[inicio:fim]] = data[inicio:fim]
            handle.write(uce_id + ";" + ";".join(str(int(v)) for v in linha) + "\n")
