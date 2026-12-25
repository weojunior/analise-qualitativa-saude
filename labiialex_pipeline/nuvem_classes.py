"""Nuvem de palavras por classe da CHD, a partir do perfil que a CHD grava.

O IRaMuTeQ 0.8a7 desenha a nuvem do perfil da classe (``ClusterCloud`` do
``textwordcloud.py``), com o tamanho pelo qui-quadrado ou pela frequência. O
``wordcloud.py`` do labiia_lex 1.20.1 (``run_per_class``) usa o valor
absoluto do qui-quadrado, sem separar o sinal, e por isso põe na nuvem da
classe formas que ela evita. A ideia é reescrita aqui sem copiar código, com
definição própria do projeto:

- Por classe maior que 0, entram só as formas de sinal ``+`` do
  ``chd/characteristic_terms.csv`` que passam no filtro do rótulo
  (``rotulos.forma_entra_no_rotulo``: saem a forma que começa ou termina com
  sublinhado e a forma só de dígitos), com a forma em NFC.
- O tamanho é o qui-quadrado (``qui2``, o padrão) ou a frequência da forma
  na classe (``frequencia``, a coluna ``n_classe``).
- A ordem é de tamanho decrescente pelo valor exato, com o empate pela forma
  em ordem de ponto de código, e ficam as ``top`` primeiras.

As classes vêm da CHD, e a classe sem linha no perfil (nenhuma forma
passou no limiar da CHD) ou sem forma que passe fica sem nuvem. Sem nenhuma
nuvem, ou com a mesma forma duas vezes numa classe depois da NFC, a entrada
para com ``ChdError``. As funções daqui não leem arquivo nem desenham:
quem lê o perfil e grava as figuras é o ``run_extras.py --what
nuvem_classes``. As mensagens de erro trazem a classe e contagens, nunca
uma forma.
"""

from __future__ import annotations

import csv
import io
import math
import unicodedata
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass

from labiialex_pipeline.errors import ChdError, ConfigError
from labiialex_pipeline.reinert import CharacteristicTerm
from labiialex_pipeline.rotulos import SINAL_POSITIVO, forma_entra_no_rotulo

#: Formas de cada nuvem por padrão, o ``max_words`` de classe do 1.20.1.
TOP_PADRAO = 100
#: Tamanho pelo qui-quadrado do perfil (índice 0 do ``ClusterCloud``).
TAMANHO_PELO_QUI2 = "qui2"
#: Tamanho pela frequência da forma na classe (a coluna ``n_classe``).
TAMANHO_PELA_FREQUENCIA = "frequencia"
#: Valores aceitos no ``--tamanho``.
TAMANHOS = (TAMANHO_PELO_QUI2, TAMANHO_PELA_FREQUENCIA)
#: Tamanho padrão.
TAMANHO_PADRAO = TAMANHO_PELO_QUI2
#: Menor valor aceito para o ``--top``.
LIMITE_MINIMO = 1
#: Forma normal das formas na comparação, no desempate e no CSV.
FORMA_NORMAL = "NFC"
#: Cabeçalho, separador e casas decimais do ``extras/nuvem_classes.csv``.
COLUNAS_DO_CSV = ("classe", "forma", "tamanho")
SEPARADOR_DO_CSV = ";"
CASAS_DO_CSV = 6


@dataclass(frozen=True)
class PalavraDaNuvem:
    """Forma que entra na nuvem de uma classe.

    Attributes:
        forma: forma em NFC.
        tamanho: qui-quadrado ou frequência na classe, maior que 0.
    """

    forma: str
    tamanho: float


def validar_opcoes(top: int, tamanho: str) -> None:
    """Confere as opções da entrada antes de ler o perfil.

    Args:
        top: formas de cada nuvem.
        tamanho: ``qui2`` ou ``frequencia``.

    Raises:
        ConfigError: ``top`` menor que 1 ou ``tamanho`` fora de ``TAMANHOS``.
    """
    if top < LIMITE_MINIMO:
        raise ConfigError(f"o --top deve ser pelo menos {LIMITE_MINIMO}, "
                          f"e veio {top}")
    if tamanho not in TAMANHOS:
        raise ConfigError(f"o --tamanho deve ser {' ou '.join(TAMANHOS)}")


def _tamanho(termo: CharacteristicTerm, tamanho: str) -> float:
    """Tamanho da forma na nuvem.

    Args:
        termo: forma do perfil da classe.
        tamanho: ``qui2`` ou ``frequencia``.

    Returns:
        O qui-quadrado ou a frequência na classe.

    Raises:
        ChdError: o valor não é finito ou não é maior que 0. A mensagem não
            traz a forma.
    """
    valor = (float(termo.chi2) if tamanho == TAMANHO_PELO_QUI2
             else float(termo.n_in_class))
    if not math.isfinite(valor) or valor <= 0:
        coluna = "qui2" if tamanho == TAMANHO_PELO_QUI2 else "n_classe"
        raise ChdError(f"forma de sinal + com {coluna} não finito ou não "
                       "maior que 0 no perfil da CHD")
    return valor


def selecionar_palavras(
    termos: Sequence[CharacteristicTerm], top: int, tamanho: str,
) -> list[PalavraDaNuvem]:
    """Escolhe as formas da nuvem de uma classe.

    Args:
        termos: perfil da classe, dos dois sinais.
        top: formas que ficam.
        tamanho: ``qui2`` ou ``frequencia``.

    Returns:
        As formas de sinal ``+`` aceitas por ``forma_entra_no_rotulo``, em
        NFC, em ordem de tamanho decrescente pelo valor exato e, no empate,
        da forma em ordem de ponto de código, cortadas em ``top``. Lista
        vazia quando nenhuma passa.

    Raises:
        ChdError: tamanho não finito ou não maior que 0.
    """
    palavras = []
    for termo in termos:
        forma = unicodedata.normalize(FORMA_NORMAL, termo.form)
        if termo.sign == SINAL_POSITIVO and forma_entra_no_rotulo(forma):
            palavras.append(PalavraDaNuvem(forma, _tamanho(termo, tamanho)))
    palavras.sort(key=lambda p: (-p.tamanho, p.forma))
    return palavras[:top]


def _conferir_formas_unicas(
    classe: int, termos: Sequence[CharacteristicTerm],
) -> None:
    """Para quando o perfil da classe tem a mesma forma duas vezes em NFC.

    Raises:
        ChdError: forma repetida. A mensagem dá a classe, não a forma.
    """
    formas = [unicodedata.normalize(FORMA_NORMAL, t.form) for t in termos]
    if len(set(formas)) != len(formas):
        raise ChdError(f"o perfil da classe {classe} tem a mesma forma em mais "
                       "de uma linha (igual ou depois da NFC)")


def montar_nuvens(
    termos_por_classe: Mapping[int, Sequence[CharacteristicTerm]],
    top: int, tamanho: str, classes: Iterable[int] | None = None,
) -> dict[int, list[PalavraDaNuvem]]:
    """Monta as formas da nuvem de cada classe.

    Args:
        termos_por_classe: perfil de cada classe, como no
            ``characteristic_terms.csv``.
        top: formas de cada nuvem.
        tamanho: ``qui2`` ou ``frequencia``.
        classes: classes da CHD (a coluna ``classe_py`` do
            ``chd_classes.csv``). A classe sem linha no perfil, porque
            nenhuma forma passou no limiar da CHD, entra com a nuvem vazia.
            Sem a lista, valem as classes do perfil.

    Returns:
        As formas de cada classe maior que 0, em ordem crescente de classe. A
        classe sem forma que passe fica com a lista vazia, e a classe 0 fica
        fora.

    Raises:
        ConfigError: opção inválida.
        ChdError: CHD sem classe maior que 0, classe do perfil fora das
            classes da CHD, nenhuma classe com forma que passe, forma
            repetida numa classe ou tamanho inválido.
    """
    validar_opcoes(top, tamanho)
    do_perfil = {c for c in termos_por_classe if c > 0}
    da_chd = do_perfil if classes is None else {c for c in classes if c > 0}
    if not da_chd:
        raise ChdError("a CHD não tem classe maior que 0; ela não dividiu o "
                       "corpus")
    fora = sorted(do_perfil - da_chd)
    if fora:
        raise ChdError(f"o perfil da CHD tem a classe {fora[0]}, que não está "
                       "nas classes da CHD. O perfil pode ser de outra rodada.")
    nuvens: dict[int, list[PalavraDaNuvem]] = {}
    for classe in sorted(da_chd):
        termos = termos_por_classe.get(classe, [])
        _conferir_formas_unicas(classe, termos)
        nuvens[classe] = selecionar_palavras(termos, top, tamanho)
    if not any(nuvens.values()):
        raise ChdError(f"nenhuma das {len(nuvens)} classes tem forma de sinal "
                       "+ que entre na nuvem")
    return nuvens


def achar_classe_tipica(
    termos: Iterable[tuple[int, str, float, str]],
) -> dict[str, int]:
    """Classe em que cada forma é mais típica, para pintar a nuvem do corpus.

    Args:
        termos: classe, forma, qui-quadrado e sinal de cada linha do perfil.

    Returns:
        Por forma, a classe de maior qui-quadrado entre as de sinal ``+``. No
        empate, a de menor número. A forma sem sinal ``+`` e a classe 0 ficam fora.
    """
    melhores: dict[str, tuple[float, int]] = {}
    for classe, forma, qui2, sinal in termos:
        if classe > 0 and sinal == SINAL_POSITIVO:
            melhores[forma] = max(melhores.get(forma, (0.0, -classe)),
                                  (qui2, -classe))
    return {forma: -negativa for forma, (_, negativa) in melhores.items()}


def frequencias_da_nuvem(palavras: Sequence[PalavraDaNuvem]) -> dict[str, float]:
    """Pesos que o ``WordCloud.generate_from_frequencies`` recebe.

    Args:
        palavras: formas da nuvem, já em ordem.

    Returns:
        Forma e tamanho, na ordem da seleção. O ``wordcloud`` ordena por peso
        com ordenação estável, e o empate fica nessa ordem.
    """
    return {p.forma: p.tamanho for p in palavras}


def _formatar(valor: float, tamanho: str) -> str:
    """Tamanho no CSV: inteiro na frequência, seis casas no qui-quadrado."""
    if tamanho == TAMANHO_PELA_FREQUENCIA:
        return str(int(valor))
    return f"{valor:.{CASAS_DO_CSV}f}"


def texto_do_csv(nuvens: Mapping[int, Sequence[PalavraDaNuvem]],
                 tamanho: str) -> str:
    """Texto do ``extras/nuvem_classes.csv``, com cabeçalho e LF.

    Args:
        nuvens: formas de cada classe, na ordem de gravação.
        tamanho: ``qui2`` ou ``frequencia``, para o formato do número.

    Returns:
        Uma linha por forma que alimenta cada nuvem, com ``;`` e aspas só
        quando preciso (``csv.writer``).
    """
    saida = io.StringIO()
    escritor = csv.writer(saida, delimiter=SEPARADOR_DO_CSV, lineterminator="\n")
    escritor.writerow(COLUNAS_DO_CSV)
    for classe, palavras in nuvens.items():
        escritor.writerows((classe, p.forma, _formatar(p.tamanho, tamanho))
                           for p in palavras)
    return saida.getvalue()
