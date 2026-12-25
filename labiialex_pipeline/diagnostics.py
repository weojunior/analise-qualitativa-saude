"""Diagnóstico da preparação do corpus, para escolher parâmetros com segurança."""

from __future__ import annotations

from collections import Counter

import numpy as np

from .corpus import Uce, Uci

#: Barras do histograma do tamanho das UCEs, no máximo.
MAX_BINS = 40


def corpus_diagnostics(
    ucis: list[Uci], uces: list[Uce], min_freq: int
) -> dict:
    """Métricas que indicam se uce_size/min_freq/n_classes são razoáveis."""
    uce_tokens = np.array([len(u.tokens) for u in uces]) if uces else np.array([0])
    uce_active = np.array([len(u.active_lemmas) for u in uces]) if uces else np.array([0])
    total_tokens = int(uce_tokens.sum())
    total_active = int(uce_active.sum())

    global_freq: Counter[str] = Counter()
    for u in uces:
        global_freq.update(u.active_lemmas)
    vocab = len(global_freq)
    hapax = sum(1 for c in global_freq.values() if c == 1)
    retained_forms = sum(1 for c in global_freq.values() if c >= min_freq)
    # UCEs que sobrevivem ao filtro (têm ao menos uma forma retida) e quantas
    # formas retidas distintas cada uma leva (a soma da linha na matriz)
    retained = {f for f, c in global_freq.items() if c >= min_freq}
    forms_per_uce = [len(retained.intersection(u.active_lemmas)) for u in uces]
    forms_per_retained_uce = [n for n in forms_per_uce if n > 0]
    nonempty = len(forms_per_retained_uce)

    # documento sem UCE (texto vazio) conta com zero, e não some da conta
    uci_uce_counts: Counter[str] = Counter({uci.uci_id: 0 for uci in ucis})
    uci_uce_counts.update(u.uci_id for u in uces)

    diag = {
        "n_uci": len(ucis),
        "n_uce": len(uces),
        "uce_tokens": {
            "min": int(uce_tokens.min()), "mediana": float(np.median(uce_tokens)),
            "media": round(float(uce_tokens.mean()), 1), "max": int(uce_tokens.max()),
        },
        "tokens_totais": total_tokens,
        "tokens_ativos": total_active,
        "proporcao_ativos": round(total_active / total_tokens, 3) if total_tokens else 0.0,
        "vocabulario_ativo": vocab,
        "hapax": hapax,
        "hapax_pct": round(100 * hapax / vocab, 1) if vocab else 0.0,
        "formas_retidas_min_freq": retained_forms,
        "uces_nao_vazias": nonempty,
        "uces_retidas_pct": round(100 * nonempty / len(uces), 1) if uces else 0.0,
        "mediana_formas_retidas_por_uce": (
            float(np.median(forms_per_retained_uce)) if forms_per_retained_uce else 0.0
        ),
        "uci_com_uma_uce": sum(1 for c in uci_uce_counts.values() if c <= 1),
        "top_formas": global_freq.most_common(15),
    }
    return diag


def suggest_parameters(diag: dict) -> list[str]:
    """Alertas e sugestões textuais com base no diagnóstico."""
    notes: list[str] = []
    if diag["n_uce"] < 30:
        notes.append("Poucas UCEs (<30): a CHD/AFC fica instável; junte mais textos "
                     "ou reduza --uce-size.")
    if diag["uce_tokens"]["mediana"] < 8:
        notes.append("UCEs muito curtas (mediana <8 tokens): aumente --uce-size.")
    if diag["uces_retidas_pct"] < 80:
        notes.append(f"Só {diag['uces_retidas_pct']}% das UCEs sobram após o filtro: "
                     "reduza --min-freq.")
    if diag["hapax_pct"] > 60:
        notes.append(f"{diag['hapax_pct']}% do vocabulário é hapax (freq 1): considere "
                     "--min-token-len ou revisar OCR/ruído.")
    if diag["formas_retidas_min_freq"] < 20:
        notes.append("Menos de 20 formas ativas retidas: vocabulário pequeno para "
                     "muitas classes; use poucos --n-classes.")
    if diag["uci_com_uma_uce"] > diag["n_uci"] * 0.5:
        notes.append("Mais da metade dos documentos gera só 1 UCE: textos curtos; "
                     "considere análise no nível de documento.")
    if not notes:
        notes.append("Parâmetros parecem adequados para este corpus.")
    return notes


def plot_uce_sizes(uces: list[Uce], path) -> None:
    """Histograma do tamanho das UCEs (em tokens), com a mediana marcada.

    Cada barra cobre um número inteiro de tokens, e a mediana é a mesma do
    ``corpus_diagnostics``.
    """
    from . import figuras

    sizes = np.array([len(u.tokens) for u in uces]) if uces else np.array([0])
    first, last = int(sizes.min()), int(sizes.max())
    step = max(1, -(-(last - first + 1) // MAX_BINS))
    edges = np.arange(first, last + step + 1, step) - 0.5
    median = float(np.median(sizes))
    with figuras.estilo():
        fig, ax = figuras.nova(figuras.LARGURA_MEDIA, 2.9)
        ax.hist(sizes, bins=edges, color=figuras.COR_PRINCIPAL,
                edgecolor=figuras.borda(figuras.COR_PRINCIPAL), linewidth=0.6)
        ax.axvline(median, color=figuras.TINTA, lw=1.1, ls=(0, (4, 2)))
        # em cima do gráfico, para não cobrir nenhuma barra
        ax.annotate(
            f"mediana = {median:.1f}".replace(".0", "").replace(".", ","),
            (median, 1), xycoords=("data", "axes fraction"), xytext=(0, 3),
            textcoords="offset points", ha="center", va="bottom")
        ax.set_xlabel("palavras por trecho (UCE)")
        ax.set_ylabel("trechos (UCE)")
        for axis in (ax.xaxis, ax.yaxis):
            axis.set_major_locator(figuras.MaxNLocator(integer=True, nbins=7))
        ax.grid(axis="y")
        if step > 1:
            figuras.anotar(fig, f"Cada barra cobre {step} tamanhos seguidos.")
        figuras.salvar(fig, path)
