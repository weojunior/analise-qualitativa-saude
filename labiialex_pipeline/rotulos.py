"""Rótulo sugerido de cada classe da CHD pelas formas de maior qui-quadrado.

Definição própria do projeto, porque o IRaMuTeQ 0.8a7 não dá nome às classes.
A ideia vem do ``chd_labels.py`` do labiia_lex 1.20.1, reescrita sobre o perfil
que a CHD já calcula (``reinert._signed_chi2_terms``), sem recalcular nada.

Por classe, entram as formas de sinal ``+`` em ordem de qui-quadrado
decrescente, com o empate decidido pela forma em ordem alfabética (NFC). Saem
a forma que começa ou termina com sublinhado (marcador do corpus) e a forma só
de dígitos. As formas da matriz já são ativas, então não há filtro de
stopwords aqui. O rótulo junta as ``N_TERMOS_ROTULO`` primeiras e ``termos``
junta as ``N_TERMOS_PRINCIPAIS`` primeiras. O rótulo é uma sugestão para o
pesquisador revisar, não uma interpretação da classe.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from .errors import ChdError
from .reinert import CharacteristicTerm

#: Formas que formam o rótulo da classe.
N_TERMOS_ROTULO: int = 3
#: Formas listadas na coluna ``termos``.
N_TERMOS_PRINCIPAIS: int = 10
#: Separador das formas do rótulo.
SEPARADOR_ROTULO: str = " / "
#: Separador das formas da coluna ``termos``.
SEPARADOR_TERMOS: str = ", "
#: Sinal das formas sobre-representadas na classe, as únicas que entram.
SINAL_POSITIVO: str = "+"
#: Caractere que marca forma do corpus quando está numa das pontas.
MARCADOR: str = "_"
#: Forma normal da forma no desempate alfabético.
FORMA_NORMAL: str = "NFC"
#: Colunas do ``chd/rotulos_classes.csv``, na ordem do arquivo.
COLUNAS_ROTULOS: tuple[str, ...] = ("classe", "n_uce", "rotulo", "termos")

#: Forma composta só de dígitos (ano, número).
_SO_DIGITOS = re.compile(r"[0-9]+")


@dataclass(frozen=True)
class RotuloClasse:
    """Rótulo sugerido de uma classe da CHD.

    Attributes:
        classe: número da classe, a partir de 1.
        n_uce: UCEs da classe.
        rotulo: as primeiras formas unidas por ``SEPARADOR_ROTULO``; vazio
            quando a classe não tem forma positiva que passe no filtro.
        termos: as formas principais unidas por ``SEPARADOR_TERMOS``.
    """

    classe: int
    n_uce: int
    rotulo: str
    termos: str


def forma_entra_no_rotulo(forma: str) -> bool:
    """Diz se a forma pode entrar no rótulo da classe.

    Args:
        forma: forma da matriz.

    Returns:
        False para forma vazia, forma que começa ou termina com sublinhado e
        forma só de dígitos; True nos demais casos.
    """
    if not forma or forma.startswith(MARCADOR) or forma.endswith(MARCADOR):
        return False
    return _SO_DIGITOS.fullmatch(forma) is None


def ordenar_formas_do_rotulo(termos: Sequence[CharacteristicTerm]) -> list[str]:
    """Ordena as formas positivas da classe que passam no filtro do rótulo.

    Args:
        termos: formas características da classe, como o ``_class_profiles``
            devolve.

    Returns:
        As formas de sinal ``+`` aceitas por ``forma_entra_no_rotulo``, em
        ordem de qui-quadrado decrescente e, no empate, da forma em NFC.
    """
    positivos = [
        t for t in termos if t.sign == SINAL_POSITIVO and forma_entra_no_rotulo(t.form)
    ]
    positivos.sort(key=lambda t: (-t.chi2, unicodedata.normalize(FORMA_NORMAL, t.form)))
    return [t.form for t in positivos]


def rotular_classes(
    termos_por_classe: Mapping[int, Sequence[CharacteristicTerm]],
    n_uce_por_classe: Mapping[int, int],
) -> list[RotuloClasse]:
    """Monta o rótulo sugerido de cada classe, da menor para a maior.

    Args:
        termos_por_classe: formas características de cada classe.
        n_uce_por_classe: UCEs de cada classe.

    Returns:
        Um ``RotuloClasse`` por classe maior que 0, em ordem crescente. A
        classe 0 (UCEs fora da classificação) fica fora.

    Raises:
        ChdError: uma classe maior que 0 não tem contagem de UCEs.
    """
    rotulos: list[RotuloClasse] = []
    for classe in sorted(c for c in termos_por_classe if c > 0):
        if classe not in n_uce_por_classe:
            raise ChdError(f"a classe {classe} não tem contagem de UCEs")
        formas = ordenar_formas_do_rotulo(termos_por_classe[classe])
        rotulos.append(
            RotuloClasse(
                classe=classe,
                n_uce=int(n_uce_por_classe[classe]),
                rotulo=SEPARADOR_ROTULO.join(formas[:N_TERMOS_ROTULO]),
                termos=SEPARADOR_TERMOS.join(formas[:N_TERMOS_PRINCIPAIS]),
            )
        )
    return rotulos
