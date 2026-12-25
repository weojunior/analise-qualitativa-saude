#!/usr/bin/env python3
"""Análise de saturação lexical incremental (grupo a grupo).

Mede, ao acrescentar cada grupo (na ordem dos grupos e em ordens aleatórias),
quando a estrutura lexical estabiliza, e compara com a saturação temática declarada.

A ordem dos grupos é a natural pelos números do rótulo (1, 2, ..., 10), ou a
ordem explícita de ``--ordem`` (rótulos separados por vírgula).

Indicadores por passo k (primeiros k grupos):
  - proporção de formas ativas NOVAS (estabilização do vocabulário relevante);
  - estabilidade da CHD: índice de Rand ajustado entre o passo k-1 e o k, nas UCEs
    classificadas nos dois passos (a classe 0 fica fora);
  - sobreposição (Jaccard) das principais formas características entre k-1 e k;
  - cobertura das categorias temáticas, só com ``--categorias`` (arquivo com
    as colunas categoria e semente).

Ponto de saturação: primeiro k em que as três condições se sustentam.

Uso:
    python run_saturation.py --prepared OUT_DIR [--n-classes 4] [--min-freq 3]
        [--runs 10] [--topn 20] [--thematic-k K] [--ordem 3,1,2]
        [--categorias categorias.csv] [--variavel grupo]

Sem ``--thematic-k`` não há saturação temática declarada: a figura não traz a
linha, o JSON grava ``null`` e o console não cita a temática.

A UCE sem valor na variável (NaN, vazio, só espaço ou texto que o pandas lê
como NA), pela regra da AFC (RN-05, ``labiialex_pipeline.variaveis``), fica
fora da curva. A contagem sai numa linha ``>>> AVISO`` quando passa de zero e
no JSON em ``uces_sem_valor``, zero incluído. A UCE fora do ``uce_meta.csv``
(rótulo ``?``) também fica fora, sem o aviso.
"""

from __future__ import annotations

import argparse
import csv
import random
import re
import sys
from collections import Counter
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import sparse
from sklearn.metrics import adjusted_rand_score

sys.path.insert(0, str(Path(__file__).resolve().parent))
from labiialex_pipeline import figuras, manifesto  # noqa: E402
from labiialex_pipeline.argtypes import (  # noqa: E402
    non_negative_int,
    positive_int,
)
from labiialex_pipeline.errors import (  # noqa: E402
    EXIT_PIPELINE_ERROR,
    ChdError,
    ConfigError,
    PipelineError,
)
from labiialex_pipeline.pasta_preparada import (  # noqa: E402
    NOME_DTM,
    NOME_UCE_META,
    ler_pasta_preparada,
)
from labiialex_pipeline.preprocess import ler_pares_de_config  # noqa: E402
from labiialex_pipeline.reinert import run_chd  # noqa: E402
from labiialex_pipeline.saida_etapa import (  # noqa: E402
    abrir_etapa, avisar, texto_json,
)
from labiialex_pipeline.variaveis import uces_com_valor  # noqa: E402

#: Variável do ``uce_meta.csv`` que define o grupo, quando ``--variavel`` não vem.
VARIAVEL_PADRAO = "grupo"
#: Coluna do ``uce_meta.csv`` usada como grupo quando falta a variável.
COLUNA_UCI = "uci_id"
#: Nomes do cabeçalho opcional do arquivo de categorias (``--categorias``).
CABECALHO_CATEGORIAS = frozenset({"categoria", "semente"})
#: Cobertura a partir da qual a categoria conta como totalmente coberta.
COBERTURA_TOTAL = 0.999

# Limiares do critério de saturação
THR_NEW_RATIO = 0.05
THR_ARI = 0.80
THR_JACCARD = 0.80
# Menor número de UCEs comuns para o Rand da CHD entre dois passos
MIN_COMMON_UCES = 5
#: Altura da figura, em polegadas.
ALTURA_DA_FIGURA = 5.2
#: Painéis da figura: coluna da tabela, título e limiar, com o lado que satura.
PAINEIS = (
    ("new_ratio", "Palavras novas (proporção)", THR_NEW_RATIO, "abaixo de"),
    ("chd_ari", "Estabilidade das classes (Rand ajustado)", THR_ARI, "a partir de"),
    ("char_jaccard", "Palavras características em comum (Jaccard)", THR_JACCARD,
     "a partir de"),
)
#: O que as medidas dizem, na nota da figura.
NOTA_DA_FIGURA = (
    "Cada ponto compara o corpus com o de um grupo a menos. Rand ajustado: quanto os "
    "trechos ficam juntos nas mesmas classes, perto de 0 ao acaso e 1 quando a divisão "
    "se repete. Jaccard: parte das palavras características que se repete. Linha "
    "tracejada: limiar de cada medida. A primeira medida tem escala própria.")
NOTA_DO_ULTIMO_GRUPO = (
    " A saturação {qual} só aparece no último grupo, sem passo seguinte que a "
    "confirme.")
#: Aviso no lugar da figura, quando nenhum passo tem medida.
SEM_FIGURA = (
    "nenhum passo tem com o que se comparar, como num corpus de um grupo só. A figura "
    "{arquivo} não foi gravada.")
FIGURA_DA_CURVA = "saturation_curve.png"
#: Com menos classes que isto não há partição a comparar entre dois passos.
MIN_CLASSES_DO_PASSO = 2
#: Motivo gravado em ``chd_erro`` quando a CHD do passo não divide o corpus.
MOTIVO_SEM_DIVISAO = "a CHD não dividiu o corpus (menos de 2 classes)"
#: Grupo da UCE que não está no ``uce_meta.csv``.
ROTULO_FORA_DO_META = "?"
#: Grupo da UCE sem valor na variável, pela regra da AFC (RN-05): NaN, texto
#: vazio ou só com espaço, inclusive o texto que o pandas lê como NA.
ROTULO_SEM_VALOR = ""
#: Rótulos que não são grupo e ficam fora da curva.
ROTULOS_INVALIDOS = frozenset({ROTULO_SEM_VALOR, ROTULO_FORA_DO_META})
#: Separador dos rótulos em ``--ordem``.
SEPARADOR_ORDEM = ","
#: Falhas esperadas da CHD num passo: nenhuma classe possível (``ChdError``) e
#: SVD que não converge. O passo grava o motivo em ``chd_erro``.
ERROS_DA_CHD: tuple[type[Exception], ...] = (ChdError, np.linalg.LinAlgError)
#: Métricas que dependem da CHD do passo e que a falha dela invalida.
METRICAS_DA_CHD = frozenset({"chd_ari", "char_jaccard"})
#: Trechos de algarismos do rótulo, comparados como número na ordem natural.
_NUMEROS_DO_ROTULO = re.compile(r"([0-9]+)")


def load(
    prepared: Path, variavel: str = VARIAVEL_PADRAO,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, str]:
    """Lê a matriz e o grupo de cada UCE da pasta preparada.

    A UCE sem valor na variável, pela regra da AFC (``uces_com_valor`` de
    ``labiialex_pipeline.variaveis``), fica com ``ROTULO_SEM_VALOR``, e a UCE
    que não está no ``uce_meta.csv`` fica com ``ROTULO_FORA_DO_META``. O valor
    que fica não é aparado.

    Args:
        prepared: pasta preparada, com ``dtm.csv`` e ``uce_meta.csv``.
        variavel: coluna do ``uce_meta.csv`` que define o grupo.

    Returns:
        A matriz, as formas, os IDs das UCEs, o grupo de cada UCE e a coluna
        usada como grupo (``uci_id`` quando falta ``variavel``).
    """
    frame = pd.read_csv(prepared / "dtm.csv", sep=";", dtype=str, encoding="utf-8")
    uce_ids = frame.iloc[:, 0].astype(str).tolist()
    forms = list(frame.columns[1:])
    matrix = frame.iloc[:, 1:].to_numpy(dtype=np.int8)
    meta = pd.read_csv(prepared / "uce_meta.csv", sep=";", dtype=str, encoding="utf-8")
    gcol = variavel if variavel in meta.columns else COLUNA_UCI
    com_valor, _ = uces_com_valor(meta[gcol])
    valores = [str(v) if ok else ROTULO_SEM_VALOR
               for v, ok in zip(meta[gcol].tolist(), com_valor)]
    gmap = dict(zip(meta["uce_id"].astype(str), valores))
    groups = np.array([gmap.get(u, ROTULO_FORA_DO_META) for u in uce_ids])
    return matrix, np.array(forms), np.array(uce_ids), groups, gcol


def load_categorias(path: str | Path) -> dict[str, list[str]]:
    """Lê as categorias temáticas e as sementes de cada uma.

    O arquivo é lido pelo mesmo ``ler_pares_de_config`` dos sinônimos: NFKC,
    separador (tab, ponto e vírgula ou vírgula) tirado da primeira linha,
    cabeçalho ``categoria`` e ``semente`` opcional, minúsculas, e linha com
    menos de duas colunas preenchidas fica de fora. A semente repetida na
    mesma categoria entra uma vez.

    Args:
        path: caminho do arquivo de categorias.

    Returns:
        As sementes de cada categoria, na ordem do arquivo.

    Raises:
        ConfigError: se o arquivo não pode ser lido (ausente, RTF, fora do
            UTF-8) ou não traz nenhuma categoria com semente.
    """
    categorias: dict[str, list[str]] = {}
    for categoria, semente in ler_pares_de_config(path, CABECALHO_CATEGORIAS):
        sementes = categorias.setdefault(categoria, [])
        if semente not in sementes:
            sementes.append(semente)
    if not categorias:
        raise ConfigError(
            f"Categorias {path}: nenhuma linha com categoria e semente "
            "(esperado categoria;semente)."
        )
    return categorias


def sementes_ausentes(
    categorias: dict[str, list[str]], forms: np.ndarray, retidas: set[str],
) -> tuple[dict[str, list[str]], dict[str, list[str]]]:
    """Sementes que a cobertura do corpus inteiro não alcança.

    Args:
        categorias: sementes de cada categoria.
        forms: formas da matriz, que já são lemas.
        retidas: vocabulário do último passo (formas com frequência igual ou
            acima do ``--min-freq`` nas UCEs com grupo), o mesmo da cobertura.

    Returns:
        Duas listas por categoria, só das categorias que têm alguma: as
        sementes que não são forma da matriz e as que são forma da matriz mas
        ficam abaixo do ``--min-freq``.
    """
    matriz = set(forms.tolist())
    fora: dict[str, list[str]] = {}
    abaixo: dict[str, list[str]] = {}
    for cat, sementes in categorias.items():
        sem_forma = [s for s in sementes if s not in matriz]
        raras = [s for s in sementes if s in matriz and s not in retidas]
        if sem_forma:
            fora[cat] = sem_forma
        if raras:
            abaixo[cat] = raras
    return fora, abaixo


def _listar_por_categoria(sementes: dict[str, list[str]]) -> str:
    """Texto "cat: a, b; cat2: c" das sementes de cada categoria."""
    return "; ".join(f"{cat}: {', '.join(lista)}" for cat, lista in sementes.items())


def _cobertura_completa_em(rows: list[dict], cat: str) -> int | None:
    """Primeiro k em que a categoria fica totalmente coberta e assim permanece."""
    chave = f"cat_{cat}"
    return next((r["k"] for i, r in enumerate(rows)
                 if all(r2[chave] >= COBERTURA_TOTAL for r2 in rows[i:])), None)


def _natural_key(label: str) -> tuple[tuple[str | int, ...], str]:
    """Chave da ordem natural de um rótulo de grupo.

    Os trechos de algarismos valem como número e o resto como texto, então
    "2" vem antes de "10" e "G2" antes de "G10". Rótulo sem algarismo fica na
    ordem de texto. O próprio rótulo desempata ("01" e "1").

    Args:
        label: rótulo do grupo.

    Returns:
        A chave de ordenação.
    """
    parts = _NUMEROS_DO_ROTULO.split(label)
    key = tuple(int(part) if i % 2 else part for i, part in enumerate(parts))
    return key, label


def ordenar_grupos(grupos: list[str], ordem: str = "") -> list[str]:
    """Põe os grupos na ordem natural ou na ordem explícita de ``--ordem``.

    Args:
        grupos: rótulos válidos dos grupos, sem repetição.
        ordem: rótulos separados por vírgula, ou vazio para a ordem natural.
            O rótulo com vírgula no nome vai entre aspas duplas.

    Returns:
        Os rótulos na ordem dos passos.

    Raises:
        ConfigError: se ``ordem`` traz rótulo vazio, repetido ou que não é
            grupo do corpus, ou deixa de fora algum grupo.
    """
    if not ordem.strip():
        return sorted(grupos, key=_natural_key)
    try:
        campos = next(csv.reader([ordem], delimiter=SEPARADOR_ORDEM,
                                 skipinitialspace=True))
    except csv.Error as erro:
        raise ConfigError(f"--ordem ilegível: {erro}") from erro
    rotulos = [r.strip() for r in campos]
    if any(not r for r in rotulos):
        raise ConfigError(f"--ordem tem rótulo vazio: {ordem!r}")
    repetidos = sorted({r for r in rotulos if rotulos.count(r) > 1}, key=_natural_key)
    if repetidos:
        raise ConfigError(f"--ordem repete o rótulo: {', '.join(repetidos)}")
    desconhecidos = [r for r in rotulos if r not in grupos]
    if desconhecidos:
        dica = ("" if not any(SEPARADOR_ORDEM in g for g in grupos) else
                ". O grupo com vírgula no nome vai entre aspas duplas")
        raise ConfigError(
            f"--ordem traz rótulo que não é grupo do corpus: "
            f"{', '.join(desconhecidos)} (grupos: "
            f"{', '.join(sorted(grupos, key=_natural_key))}){dica}"
        )
    faltam = sorted(set(grupos) - set(rotulos), key=_natural_key)
    if faltam:
        raise ConfigError(f"--ordem deixa de fora o grupo: {', '.join(faltam)}")
    return rotulos


def step_state(
    matrix: np.ndarray, forms: np.ndarray, uce_ids: np.ndarray,
    groups: np.ndarray, chosen: list[str], min_freq: int, n_classes: int,
    topn: int,
) -> tuple[set[str], dict[str, int], set[str], str]:
    """Estado lexical com os grupos ``chosen``.

    Args:
        matrix: matriz UCE x forma do corpus inteiro.
        forms: formas, na ordem das colunas.
        uce_ids: IDs das UCEs, na ordem das linhas.
        groups: grupo de cada UCE.
        chosen: grupos acumulados até o passo.
        min_freq: frequência mínima para a forma entrar no vocabulário.
        n_classes: classes pedidas à CHD.
        topn: quantas formas características entram no conjunto.

    Returns:
        O vocabulário retido, a classe de cada UCE na CHD, o conjunto das
        formas características e o motivo da falha da CHD (vazio quando ela
        rodou ou quando o passo é pequeno demais para rodá-la). A CHD que não
        divide o corpus conta como falha, porque duas partições de uma classe
        só teriam Rand 1 sem haver estrutura. Com falha, a partição e as formas
        características ficam vazias.
    """
    mask = np.isin(groups, chosen)
    sub = matrix[mask]
    col = sub.sum(axis=0)
    keep = col >= min_freq
    vocab = set(forms[keep])
    ids = uce_ids[mask]
    assign, charset, erro = {}, set(), ""
    if keep.sum() >= 2 and mask.sum() >= 10:
        try:
            res = run_chd(sparse.csr_matrix(sub[:, keep]), list(forms[keep]),
                          list(ids), n_classes=n_classes)
        except ERROS_DA_CHD as exc:
            return vocab, {}, set(), f"{type(exc).__name__}: {exc}"
        if res.n_classes < MIN_CLASSES_DO_PASSO:
            return vocab, {}, set(), MOTIVO_SEM_DIVISAO
        assign = {u: int(c) for u, c in zip(res.uce_ids, res.assignments)}
        terms = [(t.chi2, t.form) for cid in res.characteristic_terms
                 for t in res.characteristic_terms[cid] if t.sign == "+"]
        terms.sort(reverse=True)
        charset = {f for _, f in terms[:topn]}
    return vocab, assign, charset, erro


def _chd_ari(prev_assign: dict[str, int], assign: dict[str, int]) -> float:
    """Rand ajustado da CHD entre dois passos, nas UCEs classificadas nos dois.

    A classe 0 (UCE sem forma, fora da classificação) não é classe, e a UCE que
    está nela em um dos passos fica fora da comparação.

    Args:
        prev_assign: classe de cada UCE no passo anterior.
        assign: classe de cada UCE no passo atual.

    Returns:
        O Rand ajustado em 4 casas, ou NaN com menos de ``MIN_COMMON_UCES``
        UCEs classificadas nos dois passos.
    """
    common = [u for u, c in prev_assign.items() if c > 0 and assign.get(u, 0) > 0]
    if len(common) < MIN_COMMON_UCES:
        return np.nan
    a = [prev_assign[u] for u in common]
    b = [assign[u] for u in common]
    return round(float(adjusted_rand_score(a, b)), 4)


def metrics_for_ordering(
    matrix: np.ndarray, forms: np.ndarray, uce_ids: np.ndarray,
    groups: np.ndarray, order: list[str], min_freq: int, n_classes: int,
    topn: int, categorias: dict[str, list[str]] | None = None,
) -> list[dict]:
    """Métricas de cada passo de uma ordem dos grupos.

    Args:
        matrix: matriz UCE x forma do corpus inteiro.
        forms: formas, na ordem das colunas.
        uce_ids: IDs das UCEs, na ordem das linhas.
        groups: grupo de cada UCE.
        order: rótulos dos grupos, na ordem dos passos.
        min_freq: frequência mínima para a forma entrar no vocabulário.
        n_classes: classes pedidas à CHD.
        topn: quantas formas características entram no conjunto.
        categorias: sementes de cada categoria temática, ou None para não
            calcular a cobertura.

    Returns:
        Uma linha por passo, com uma coluna ``cat_<categoria>`` por categoria.
    """
    rows = []
    prev = None
    for k in range(1, len(order) + 1):
        chosen = order[:k]
        vocab, assign, charset, erro = step_state(
            matrix, forms, uce_ids, groups, chosen, min_freq, n_classes, topn)
        rec = {"k": k, "grupos": "+".join(chosen), "vocab": len(vocab),
               "novas": np.nan, "new_ratio": np.nan, "chd_ari": np.nan,
               "char_jaccard": np.nan, "chd_erro": erro}
        # cobertura das categorias
        for cat, seeds in (categorias or {}).items():
            present = sum(1 for s in seeds if s in vocab)
            rec[f"cat_{cat}"] = round(present / len(seeds), 2)
        if prev is not None:
            new = vocab - prev["vocab_set"]
            rec["novas"] = len(new)
            if vocab:   # sem vocabulário não há proporção de formas novas
                rec["new_ratio"] = round(len(new) / len(vocab), 4)
            rec["chd_ari"] = _chd_ari(prev["assign"], assign)
            if prev["charset"] and charset:
                inter = len(prev["charset"] & charset)
                union = len(prev["charset"] | charset)
                rec["char_jaccard"] = round(inter / union, 4) if union else np.nan
        rows.append(rec)
        prev = {"vocab_set": vocab, "assign": assign, "charset": charset}
    return rows


def _is_nan(v: object) -> bool:
    """Diz se o valor falta (None ou NaN)."""
    return v is None or (isinstance(v, float) and np.isnan(v))


def _chd_falhou(row: dict) -> bool:
    """Diz se a CHD falhou no passo (coluna ``chd_erro`` preenchida)."""
    return bool(row.get("chd_erro"))


def _first_sustained(
    rows: list[dict], key: str, thr: float, direction: str,
) -> int | None:
    """Primeiro k (>=2) em que rows[i][key] cruza o limiar e assim se mantém até o fim.

    direction '<' para new_ratio (cai e fica abaixo); '>=' para ARI/Jaccard (atinge
    e fica no/acima). Passos sem valor (NaN) não invalidam a sustentação, mas o
    próprio passo de início precisa ter valor que satisfaça o critério. O passo
    em que a CHD falhou quebra a sustentação do Rand e do Jaccard.
    """
    def ok(r2: dict) -> bool:
        if key in METRICAS_DA_CHD and _chd_falhou(r2):
            return False
        v = r2[key]
        if _is_nan(v):
            return True
        return v < thr if direction == "<" else v >= thr

    for i, r in enumerate(rows):
        if r["k"] < 2 or _is_nan(r[key]) or not ok(r):
            continue
        if all(ok(r2) for r2 in rows[i:]):
            return r["k"]
    return None


def saturation_breakdown(rows: list[dict]) -> dict[str, int | None]:
    """Saturação por critério, estrutural e combinada.

    Args:
        rows: métricas por passo.

    Returns:
        O k de cada critério, ou None quando ele não foi atingido. A estrutural
        é o mais tardio entre o Rand e o Jaccard, e a combinada, o mais tardio
        entre os três. As duas só existem quando todos os seus critérios foram
        atingidos.
    """
    sat_vocab = _first_sustained(rows, "new_ratio", THR_NEW_RATIO, "<")
    sat_ari = _first_sustained(rows, "chd_ari", THR_ARI, ">=")
    sat_jac = _first_sustained(rows, "char_jaccard", THR_JACCARD, ">=")
    sat_estrut = max(sat_ari, sat_jac) if (sat_ari and sat_jac) else None
    combinada = max(sat_vocab, sat_estrut) if (sat_vocab and sat_estrut) else None
    return {"vocabulario": sat_vocab, "chd_estabilidade": sat_ari,
            "formas_caracteristicas": sat_jac, "estrutural": sat_estrut,
            "combinada": combinada}


def saturation_point(rows: list[dict]) -> int | None:
    """Compatibilidade: ponto de saturação combinado (3 critérios juntos)."""
    return saturation_breakdown(rows)["combinada"]


def _avisar_sementes_ausentes(
    categorias: dict[str, list[str]], matrix: np.ndarray, forms: np.ndarray,
    groups: np.ndarray, grupos: list[str], min_freq: int, avisos: list[str],
) -> None:
    """Imprime uma linha ``>>> AVISO`` com as sementes que a cobertura não vê.

    O manifesto recebe só a contagem, porque a semente pode ser palavra do corpus.

    Args:
        categorias: sementes de cada categoria.
        matrix: matriz UCE x forma do corpus inteiro.
        forms: formas, na ordem das colunas.
        groups: grupo de cada UCE.
        grupos: grupos válidos (os do último passo).
        min_freq: frequência mínima do vocabulário de cada passo.
        avisos: avisos da etapa, que recebem a contagem.
    """
    contagem = matrix[np.isin(groups, grupos)].sum(axis=0)
    retidas = set(forms[contagem >= min_freq].tolist())
    fora, abaixo = sementes_ausentes(categorias, forms, retidas)
    partes = []
    if fora:
        partes.append(f"fora da matriz: {_listar_por_categoria(fora)}")
    if abaixo:
        partes.append(f"abaixo de --min-freq {min_freq}: "
                      f"{_listar_por_categoria(abaixo)}")
    if partes:
        print(">>> AVISO: sementes fora do vocabulário do corpus inteiro "
              "(comparadas como escritas com as formas da matriz). "
              f"{' | '.join(partes)}")
        n = sum(len(s) for por_categoria in (fora, abaixo)
                for s in por_categoria.values())
        avisos.append(f"{n} {'semente' if n == 1 else 'sementes'} de --categorias "
                      "fora do vocabulário do corpus inteiro. A lista saiu no console.")


def _avisos_da_chd(rows: list[dict]) -> list[str]:
    """Avisos, um por passo em que a CHD falhou, sem o rótulo dos grupos.

    Args:
        rows: métricas por passo, com a coluna ``chd_erro``.

    Returns:
        As frases, sem o marcador, na ordem dos passos.
    """
    return [
        f"a CHD falhou no passo {r['k']}: "
        f"{r['chd_erro']}. O passo quebra a sustentação do critério."
        for r in rows if _chd_falhou(r)
    ]


def _grupos_acumulados(k: int) -> str:
    """Texto "k grupos acumulados", no singular quando k é 1."""
    return f"{k} grupo acumulado" if k == 1 else f"{k} grupos acumulados"


def descrever_passo(k: int | None, ordem: list[str]) -> str:
    """Descreve o passo k pelos grupos acumulados e pelo último rótulo.

    Args:
        k: número de grupos acumulados, ou None quando o critério não foi
            atingido.
        ordem: rótulos dos grupos, na ordem dos passos.

    Returns:
        "após k grupos acumulados (último: <rótulo>)" ou "não atingida".
    """
    if not k:
        return "não atingida"
    return f"após {_grupos_acumulados(k)} (último: {ordem[k - 1]})"


def tem_medida(rows: list[dict]) -> bool:
    """Diz se algum passo tem alguma das medidas da figura."""
    return any(r[coluna] is not None and np.isfinite(r[coluna])
               for r in rows for coluna, *_ in PAINEIS)


def plot(
    rows: list[dict], bd: dict[str, int | None], thematic_k: int | None,
    path: Path,
) -> None:
    """Desenha a saturação na ordem dos grupos, um painel por medida.

    Cada painel tem o seu limiar, com o nome. A linha vertical marca a saturação
    estrutural e, sem ela, a combinada, com o nome dela no alto do primeiro painel.

    Args:
        rows: métricas por passo.
        bd: saturação por critério, de ``saturation_breakdown``.
        thematic_k: saturação temática declarada, ou None para não desenhar.
        path: arquivo da figura.
    """
    ks = [r["k"] for r in rows]
    nome, k_sat = ("estrutural", bd["estrutural"]) if bd["estrutural"] else (
        "combinada", bd["combinada"])
    marcos = [(k, f"saturação {qual} ({_grupos_acumulados(k)})", tinta)
              for k, qual, tinta in ((k_sat, nome, figuras.TINTA),
                                     (thematic_k, "temática",
                                      figuras.cor_do_traco(figuras.COR_ABAIXO))) if k]
    with figuras.estilo():
        fig, eixos = figuras.nova(altura=ALTURA_DA_FIGURA, nrows=len(PAINEIS),
                                  sharex=True)
        for ax, (coluna, titulo, limiar, sentido) in zip(eixos, PAINEIS):
            ax.axhline(limiar, color=figuras.NEUTRO, lw=0.9, ls=(0, (4, 2)))
            ax.annotate(f"satura {sentido} {figuras.escrever_numero(limiar, 2)}",
                        (1, limiar), xycoords=("axes fraction", "data"),
                        xytext=(4, 0), textcoords="offset points", va="center",
                        fontsize=figuras.CORPO_MENOR,
                        color=figuras.TINTA_SECUNDARIA)
            for k, _, tinta in marcos:
                ax.axvline(k, color=tinta, lw=1.2, zorder=1)
            ax.plot(ks, [r[coluna] for r in rows], "o-", color=figuras.COR_DA_LINHA,
                    clip_on=False, zorder=3)
            ax.set_title(titulo, fontsize=figuras.CORPO)
            ax.set_ylim(0, 1)
            figuras.usar_virgula(ax.yaxis)
            ax.tick_params(axis="x", bottom=ax is eixos[-1])
        novas = [r["new_ratio"] for r in rows if r["new_ratio"] is not None]
        maior = np.nanmax([*novas, THR_NEW_RATIO])
        eixos[0].set_ylim(0, maior * 1.15)
        eixos[-1].set_xlim(min(ks) - 0.3, max(ks) + 0.3)
        eixos[-1].set_xlabel("grupos acumulados")
        eixos[-1].xaxis.set_major_locator(
            figuras.MaxNLocator(integer=True, min_n_ticks=1))
        if marcos:
            fig.legend([figuras.plt.Line2D([], [], color=tinta, lw=1.2)
                        for *_, tinta in marcos], [texto for _, texto, _ in marcos],
                       loc="outside upper left", ncols=2)
        nota = NOTA_DA_FIGURA
        if k_sat and k_sat == max(ks):
            nota += NOTA_DO_ULTIMO_GRUPO.format(qual=nome)
        figuras.anotar(fig, nota)
        figuras.salvar(fig, path)


def _numero_de_classes(texto: str) -> int:
    """Tipo do ``--n-classes``: inteiro a partir de ``MIN_CLASSES_DO_PASSO``.

    Args:
        texto: valor da opção, como veio da linha de comando.

    Returns:
        O inteiro.

    Raises:
        argparse.ArgumentTypeError: se o texto não é inteiro ou é menor que
            ``MIN_CLASSES_DO_PASSO``.
    """
    valor = positive_int(texto)
    if valor < MIN_CLASSES_DO_PASSO:
        raise argparse.ArgumentTypeError(
            f"deve ser pelo menos {MIN_CLASSES_DO_PASSO}, para haver classes a "
            f"comparar entre os passos: {texto!r}")
    return valor


def main() -> int:
    """Lê a linha de comando, mede a saturação e grava o manifesto.

    Returns:
        0 com sucesso, ``EXIT_PIPELINE_ERROR`` quando a etapa para numa
        ``PipelineError`` (mensagem "ERRO: ..." no stderr) ou o código de
        falha do manifesto.
    """
    p = argparse.ArgumentParser(description="Saturação lexical incremental")
    p.add_argument("--prepared", required=True)
    p.add_argument("--n-classes", type=_numero_de_classes, default=4)
    p.add_argument("--min-freq", type=positive_int, default=3)
    p.add_argument("--runs", type=non_negative_int, default=10,
                   help="ordens aleatórias")
    p.add_argument("--topn", type=positive_int, default=20)
    p.add_argument("--thematic-k", type=positive_int, default=None,
                   help="nº de grupos acumulados em que a saturação temática foi "
                        "declarada (sem padrão; sem ele, a temática não entra)")
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--ordem", default="",
                   help="ordem explícita dos grupos, rótulos separados por vírgula, "
                        "entre aspas duplas o que tem vírgula no nome "
                        "(padrão: ordem natural pelos números do rótulo)")
    p.add_argument("--categorias", default="",
                   help="arquivo de categorias temáticas (colunas categoria e "
                        "semente); sem ele, a cobertura não é calculada")
    p.add_argument("--variavel", default=VARIAVEL_PADRAO,
                   help="coluna do uce_meta.csv que define o grupo (padrão: grupo)")
    args = p.parse_args()

    try:
        codigo, avisos = _executar(args)
    except PipelineError as erro:
        print(f"ERRO: {erro}", file=sys.stderr)
        return EXIT_PIPELINE_ERROR
    if codigo == 0:
        codigo, linhas = manifesto.registrar_etapa_cli(
            "saturation", args, Path(args.prepared),
            le_dicionario=False, avisos_da_etapa=avisos,
            arquivos={"categorias": args.categorias or None},
        )
        for linha in linhas:
            print(linha)
    return codigo


def _executar(args: argparse.Namespace) -> tuple[int, list[str]]:
    """Mede a saturação lexical incremental.

    Args:
        args: argumentos da linha de comando, já com os padrões.

    Returns:
        O código de saída da etapa e os avisos dela, sem o marcador. O manifesto
        só é gravado com código 0.

    Raises:
        ConfigError: se a variável do grupo não tem nenhum rótulo válido, se
            ``--ordem`` é inválida, se ``--thematic-k`` passa do número de
            grupos ou se o arquivo de ``--categorias`` é inválido.
        PastaPreparadaError: se o ``--prepared`` não é uma pasta preparada.
    """
    avisos: list[str] = []
    prepared = Path(args.prepared)
    ler_pasta_preparada(prepared, exigidos=(NOME_DTM, NOME_UCE_META))
    categorias = load_categorias(args.categorias) if args.categorias else None
    matrix, forms, uce_ids, groups, gcol = load(prepared, args.variavel)
    if gcol != args.variavel:
        avisar(avisos,
               f"a variável '{args.variavel}' não está no uce_meta.csv; o grupo passa "
               f"a ser o {COLUNA_UCI}, e cada documento vira um grupo.")
    # ignora as UCEs sem valor na variável e as de fora do uce_meta.csv
    por_rotulo = Counter(groups.tolist())
    validos = {g for g in por_rotulo if g not in ROTULOS_INVALIDOS}
    if not validos:
        raise ConfigError(
            f"nenhum grupo válido na variável '{gcol}' do uce_meta.csv (todas as "
            "UCEs estão sem valor ou com o rótulo ?)"
        )
    uniq = ordenar_grupos(sorted(validos), args.ordem)
    n_sem_grupo = sum(por_rotulo[g] for g in ROTULOS_INVALIDOS)
    n_sem_valor = por_rotulo[ROTULO_SEM_VALOR]
    origem = "--ordem" if args.ordem.strip() else "natural pelos números do rótulo"
    print(f"{len(uniq)} grupos ({origem}): {uniq} | {matrix.shape[0]} UCEs"
          f"{f' ({n_sem_grupo} sem grupo, ignoradas)' if n_sem_grupo else ''}"
          f", {matrix.shape[1]} formas")
    if n_sem_valor:
        avisar(avisos, f"{n_sem_valor} de {matrix.shape[0]} UCEs sem valor em {gcol} "
                       "ficam fora da curva de saturação.")

    if categorias:
        _avisar_sementes_ausentes(categorias, matrix, forms, groups, uniq,
                                  args.min_freq, avisos)

    if args.thematic_k is not None and args.thematic_k > len(uniq):
        raise ConfigError(
            f"--thematic-k {args.thematic_k} passa do número de grupos ({len(uniq)})"
        )

    # ordem dos grupos
    chrono = metrics_for_ordering(matrix, forms, uce_ids, groups, uniq,
                                  args.min_freq, args.n_classes, args.topn,
                                  categorias)
    bd = saturation_breakdown(chrono)
    # só aqui a pasta muda, para a rodada recusada não deixar rastro
    out = abrir_etapa("saturation", prepared)
    pd.DataFrame(chrono).to_csv(out / "saturation_chronological.csv", sep=";", index=False, encoding="utf-8")
    curva = out / FIGURA_DA_CURVA
    curva.unlink(missing_ok=True)
    if tem_medida(chrono):
        plot(chrono, bd, args.thematic_k, curva)
    else:
        avisar(avisos, SEM_FIGURA.format(arquivo=curva.name))
    for aviso in _avisos_da_chd(chrono):
        avisar(avisos, aviso)

    print("\nOrdem dos grupos "
          "(k | grupos | vocab | new_ratio | CHD_ARI | char_Jaccard):")
    for r in chrono:
        cats = " ".join(f"{c[:4]}={r[f'cat_{c}']:.2f}" for c in categorias or {})
        print(f"  {r['k']} | {r['grupos']:26s} | voc {r['vocab']:4d} | "
              f"new {r['new_ratio']!s:7} | ari {r['chd_ari']!s:7} | "
              f"jac {r['char_jaccard']!s:7}{f' | {cats}' if cats else ''}".rstrip())

    def _fmt(k):
        return descrever_passo(k, uniq)
    print("\n>>> Saturação por critério (ordem dos grupos):")
    print(f"    vocabulário (formas novas < {THR_NEW_RATIO:.0%}):   {_fmt(bd['vocabulario'])}")
    print(f"    estrutura CHD (Rand >= {THR_ARI:.2f}):           {_fmt(bd['chd_estabilidade'])}")
    print(f"    formas características (Jaccard >= {THR_JACCARD:.2f}): {_fmt(bd['formas_caracteristicas'])}")
    print(f"    ESTRUTURAL (CHD + formas juntas):       {_fmt(bd['estrutural'])}")
    print(f"    COMBINADA (3 critérios juntos):         {_fmt(bd['combinada'])}")
    if args.thematic_k is not None:
        print(f"    Saturação TEMÁTICA declarada (manual):  {_fmt(args.thematic_k)}")

    # ordens aleatórias: robustez da saturação ESTRUTURAL ao efeito de ordem
    rng = random.Random(args.seed)
    sat_points = []
    falhas_aleatorias = 0
    for _ in range(args.runs):
        order = uniq[:]
        rng.shuffle(order)
        recs = metrics_for_ordering(matrix, forms, uce_ids, groups, order,
                                    args.min_freq, args.n_classes, args.topn)
        falhas_aleatorias += sum(1 for r in recs if _chd_falhou(r))
        sp = saturation_breakdown(recs)["estrutural"]
        if sp is not None:
            sat_points.append(sp)
    if falhas_aleatorias:
        avisar(avisos,
               f"a CHD falhou em {falhas_aleatorias} passo(s) das {args.runs} ordens "
               "aleatórias; cada passo com falha quebra a sustentação do critério "
               "estrutural naquela ordem.")
    rand_summary = {}
    if sat_points:
        arr = np.array(sat_points)
        rand_summary = {"criterio": "estrutural", "n_orderings": args.runs,
                        "n_saturadas": len(sat_points), "mediana": float(np.median(arr)),
                        "min": int(arr.min()), "max": int(arr.max())}
        print(f"\n>>> Saturação ESTRUTURAL em {args.runs} ordens aleatórias "
              f"({len(sat_points)} saturaram): mediana de {np.median(arr):.1f} "
              f"grupos acumulados (intervalo {arr.min()}-{arr.max()})")
    else:
        print(f"\n>>> Saturação estrutural em ordens aleatórias: nenhuma das {args.runs} saturou")

    # sem --categorias, os dois campos ficam vazios
    cobertura = {cat: chrono[-1][f"cat_{cat}"] for cat in categorias or {}}
    cobertura_em = {cat: _cobertura_completa_em(chrono, cat)
                    for cat in categorias or {}}
    summary = {
        "ordem_dos_grupos": uniq,
        "saturacao_estrutural": bd["estrutural"],
        "saturacao_combinada": bd["combinada"],
        "saturacao_por_criterio": bd,
        "saturacao_tematica_declarada": args.thematic_k,
        "saturacao_lexical_aleatoria": rand_summary,
        "limiares": {"new_ratio": THR_NEW_RATIO, "chd_ari": THR_ARI, "char_jaccard": THR_JACCARD},
        "cobertura_categorias_no_corpus_completo": cobertura,
        "categoria_totalmente_coberta_no_grupo": cobertura_em,
        "uces_sem_valor": n_sem_valor,
    }
    (out / "saturation_summary.json").write_text(
        texto_json(summary), encoding="utf-8")
    print(f"\nResultados em {out}/")
    return 0, avisos


if __name__ == "__main__":
    raise SystemExit(main())
