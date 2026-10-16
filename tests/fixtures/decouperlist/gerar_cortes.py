"""Gera ``cortes.json`` com os cortes do ``decouperlist`` do clone do labiia_lex.

Cada caso é uma sequência de unidades (``w`` para palavra, ``0`` para número e
os sinais . ? ! : ; ,) e o tamanho-alvo da UCE. O script corta a sequência com
o ``decouperlist`` do ``core/corpus.py`` do labiia_lex 1.0.9, no laço do
``make_uces`` do IRaMuTeQ, descarta a UCE só de pontuação e grava quantas
palavras cada UCE tem. Só a função e as constantes de separador saem do
arquivo do clone. O resto dele não é executado. A semente fixa reproduz o
arquivo byte a byte.

Uso, a partir da raiz do repositório:
    python3 tests/fixtures/decouperlist/gerar_cortes.py \\
        ~/Documents/labiia_lex/extracted/internal/src/core/corpus.py \\
        tests/fixtures/decouperlist/cortes.json
"""

from __future__ import annotations

import ast
import json
import random
import sys
from collections.abc import Callable
from pathlib import Path

#: Semente que gerou o arquivo versionado.
SEED = 2026
#: Número de casos.
N_CASES = 300
#: Folga do make_uces acima do tamanho-alvo.
UCE_SIZE_SLACK = 15
#: Marcador de fim de texto do prep_txtlist.
END_MARK = "$"
#: Sinais separadores que chegam ao decouperlist.
SEPARATORS = (".", "?", "!", ":", ";", ",")
#: Comprimentos sorteados (em torno do alvo, do teto e longos).
LENGTHS = (0, 1, 2, 5, 40, 41, 55, 56, 57)
MAX_RANDOM_LENGTH = 300
#: Proporção de separadores e de números na sequência.
SEPARATOR_DENSITIES = (0.0, 0.02, 0.1, 0.3, 0.9)
NUMBER_DENSITIES = (0.0, 0.05)
#: Tamanhos-alvo (o padrão 40 pesa mais).
UCE_SIZES = (40, 40, 40, 0, 10, 25, 60)

Cutter = Callable[[list[str], int, int], tuple[bool, list[str], list[str]]]


def load_decouperlist(path: Path) -> Cutter:
    """Extrai e compila só o ``decouperlist`` e as constantes de separador.

    Args:
        path: ``core/corpus.py`` do clone do labiia_lex.

    Returns:
        A função ``decouperlist`` do clone.
    """
    tree = ast.parse(path.read_text(encoding="utf-8"))
    wanted = {"SEPARATORS", "SEPARATOR_DICT", "decouperlist"}
    nodes = [
        node for node in tree.body
        if (isinstance(node, ast.FunctionDef) and node.name in wanted)
        or (
            isinstance(node, ast.Assign)
            and any(getattr(t, "id", "") in wanted for t in node.targets)
        )
    ]
    namespace: dict[str, object] = {"List": list, "Tuple": tuple}
    exec(compile(ast.Module(body=nodes, type_ignores=[]), str(path), "exec"), namespace)
    return namespace["decouperlist"]  # type: ignore[return-value]


def cut(decouperlist: Cutter, labels: list[str], uce_size: int) -> list[int]:
    """Palavras de cada UCE, pelo laço do ``make_uces``.

    Args:
        decouperlist: Função de corte do clone.
        labels: Unidades do texto, sem o marcador de fim.
        uce_size: Tamanho-alvo da UCE.

    Returns:
        Quantas palavras (``w``) cada UCE mantida tem.
    """
    chain = [f"{label}{i}" if label == "w" else label for i, label in enumerate(labels)]
    pieces: list[list[str]] = []
    max_len = uce_size + UCE_SIZE_SLACK
    found, piece, rest = decouperlist(chain + [END_MARK], max_len, uce_size)
    while found:
        pieces.append(piece)
        found, piece, rest = decouperlist(rest, max_len, uce_size)
    pieces.append(piece)
    kept = [
        [unit for unit in p if unit not in SEPARATORS and unit != END_MARK]
        for p in pieces
    ]
    return [sum(1 for unit in p if unit != "0") for p in kept if p]


def generate(decouperlist: Cutter, seed: int) -> list[dict[str, object]]:
    """Sorteia as sequências e corta cada uma com o clone.

    Args:
        decouperlist: Função de corte do clone.
        seed: Semente do sorteio.

    Returns:
        Os casos, com tamanho-alvo, unidades e palavras por UCE.
    """
    rng = random.Random(seed)
    cases: list[dict[str, object]] = []
    for _ in range(N_CASES):
        n = rng.choice(LENGTHS + (rng.randint(0, MAX_RANDOM_LENGTH),))
        p_sep = rng.choice(SEPARATOR_DENSITIES)
        p_num = rng.choice(NUMBER_DENSITIES)
        labels: list[str] = []
        for _ in range(n):
            draw = rng.random()
            if draw < p_sep:
                labels.append(rng.choice(SEPARATORS))
            elif draw < p_sep + p_num:
                labels.append("0")
            else:
                labels.append("w")
        uce_size = rng.choice(UCE_SIZES)
        cases.append({
            "uce_size": uce_size,
            "unidades": " ".join(labels),
            "palavras_por_uce": cut(decouperlist, labels, uce_size),
        })
    return cases


def main() -> int:
    """Gera o arquivo de cortes no caminho dado."""
    if len(sys.argv) != 3:
        print(__doc__)
        return 2
    decouperlist = load_decouperlist(Path(sys.argv[1]).expanduser())
    cases = generate(decouperlist, SEED)
    lines = ",\n".join(json.dumps(case, ensure_ascii=False) for case in cases)
    Path(sys.argv[2]).write_text(f"[\n{lines}\n]\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
