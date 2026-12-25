"""Apoio dos testes da interface: um estudo pequeno e saídas de mentira.

As saídas imitam as do pipeline no que a interface lê. O conteúdo é sintético.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from aqs_interface import estudos, listas_da_rodada, rodadas
from aqs_interface.estudos import Estudo
from aqs_interface.rodadas import Rodada
from labiialex_pipeline.manifesto import descrever_arquivo, hashes_do_corpus

DATA_DO_PREPARO = "2026-12-24T10:00:00-03:00"
DATA_DA_CHD = "2026-12-24T10:01:00-03:00"


def montar_estudo(base: Path, nome: str = "Dor crônica 1") -> Estudo:
    """Cria um estudo com dois documentos."""
    estudo = estudos.criar(nome, base)
    (estudo.corpus / "A1.txt").write_text("dor na perna", encoding="utf-8")
    (estudo.corpus / "A2.txt").write_text("medo da dor", encoding="utf-8")
    return estudo


def gravar(caminho: Path, dados: Any) -> None:
    """Grava texto ou JSON, criando a pasta."""
    caminho.parent.mkdir(parents=True, exist_ok=True)
    texto = dados if isinstance(dados, str) else json.dumps(dados)
    caminho.write_text(texto, encoding="utf-8")


def gravar_preparo(
    saida: Path, corpus: Path, data: str = DATA_DO_PREPARO,
    formas: tuple[tuple[str, int, int], ...] = (("dor", 9, 4), ("medo", 5, 3)),
    com_hashes: bool = False, **preprocess: Any,
) -> None:
    """Grava uma preparação de mentira na pasta de saída."""
    gravar(saida / "prepared.json", {
        "n_uci": 2, "n_uce_total": 4, "n_uce_retained": 4,
        "n_active_forms": len(formas), "uce_size_target": 40, "min_freq": 3,
        "lang": "pt", "corpus_dir": str(corpus), "text_column": None,
        "turn_filter": ["moderador"],
        "preprocess": {"stopwords": None, "synonyms": None, "expressions": None,
                       "adverbs_active": True, "unknown_active": True,
                       "min_token_len": 1, "anon_prefix": "anon", **preprocess},
        **({"corpus_sha256": hashes_do_corpus(corpus)} if com_hashes else {}),
    })
    gravar(saida / "manifesto_prepare.json", {
        "etapa": "prepare", "data": data, "avisos": [], "parametros": {},
        "configuracao": {
            chave: descrever_arquivo(preprocess[chave])
            if preprocess.get(chave) and Path(preprocess[chave]).is_file() else None
            for chave in ("stopwords", "synonyms", "expressions")}})
    gravar(saida / "forms.csv", "forme;frequencia;n_uce\n" + "".join(
        f"{f};{v};{t}\n" for f, v, t in formas))


def preparar(rodada: Rodada, estudo: Estudo, **resto: Any) -> None:
    """Grava uma preparação de mentira com as listas da rodada aplicadas."""
    copias = listas_da_rodada.montar_copias(rodada)
    listas_da_rodada.guardar_copias(copias)
    gravar_preparo(rodada.saida, estudo.corpus, **resto,
                   **{chave: str(c.caminho) for chave, c in copias.items()})


def dar_nomes(rodada: Rodada, nomes: Any) -> None:
    """Dá nomes às classes da divisão atual."""
    rodadas.atualizar(rodada, {
        "nomes_classes": nomes, "divisao": rodadas.identificar_divisao(rodada)})


def gravar_chd(saida: Path, data: str = DATA_DA_CHD, classes: int = 2) -> None:
    """Grava uma CHD de mentira na pasta de saída."""
    gravar(saida / "chd" / "manifesto_chd.json", {
        "etapa": "chd", "data": data, "avisos": [],
        "parametros": {"n_classes": classes, "selecao": "k", "stability": True}})
    gravar(saida / "chd" / "comparison.json", {
        "n_uce": 4,
        "python": {"n_classes": classes, "class_sizes": {"1": 3, "2": 1}},
        "selecao": {"n_uce_total": 4, "classificadas": 4, "percentual": 100.0},
        "warnings": ["Classe 2 pequena."],
        "r_reference": {"adjusted_rand_index_vs_python": 1.0},
        "stability": {"stability": 0.5, "n_runs": 8}})
    gravar(saida / "chd" / "chd_classes.csv",
           "uce_id;uci_id;classe_py\n" + "".join(
               f"t{i};A1;{min(i + 1, classes)}\n" for i in range(4)))
    gravar(saida / "chd" / "dendrogram.png", "png")
    gravar(saida / "chd" / "rotulos_classes.csv",
           "classe;rotulo_sugerido;n_uce\n1;dor / perna;3\n2;medo;1\n")
