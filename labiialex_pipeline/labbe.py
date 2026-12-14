"""Distância intertextual de Labbé, portada do script oficial do IRaMuTeQ.

Fonte: ``Rscripts/distance-labbe.R`` do IRaMuTeQ 0.8 alpha 7 (Pierre Ratinaud,
GPL), reescrito em Python sem copiar o código R. O cabeçalho do script traz o
aviso ``NEED TEST`` do autor, isto é, o próprio autor o marcou como não
testado. O port reproduz o script como está, para que os números coincidam com
os do IRaMuTeQ.

Para um par de textos (colunas da tabela forma x texto) com totais N1 e N2:

* O maior texto é reescalado por U = N_menor / N_maior. No empate (N1 == N2)
  o texto 2 é tratado como o maior, como no script.
* Numerador: soma de |menor - maior reescalado| sobre três grupos de formas,
  as comuns (contagem > 0 nos dois, sem piso), as só do menor (maior
  reescalado exatamente igual a zero) e as só do maior com reescalado >= 1.
* Denominador: total do menor mais a soma dos valores reescalados do maior
  que são >= 1.

Os limiares do numerador e do denominador são diferentes: uma forma comum com
reescalado entre 0 e 1 entra no numerador e fica fora do denominador. Isso foi
mantido como no script oficial por decisão do Dr. Wilson de 14/12/2026 (seção 8
da especificação). Nenhum ajuste de livro-texto foi aplicado.

A versão 1.0.9 do IRaMuTeQ difere da 0.8a7 na linha 32 do script: usa ``>1``
no lugar de ``>=1`` na soma do denominador do ramo em que o texto 2 é o maior.
A soma cobre todas as formas do maior, então a diferença aparece com qualquer
forma dele de reescalado exatamente 1, comum ou só do maior. Este port segue a
0.8a7 (``>=1`` nos dois ramos).

O script devolve só o triângulo inferior (célula [j, i] para i < j, calculada
com o texto i como texto 1). Aqui a matriz sai simétrica, com o mesmo valor
espelhado e a diagonal zero.
"""

from __future__ import annotations

from collections.abc import Sequence

import numpy as np
import pandas as pd

from labiialex_pipeline.errors import LabbeError

#: Número mínimo de textos (colunas) para haver um par.
MIN_TEXTOS = 2
#: Piso do valor reescalado do maior para entrar na soma do denominador.
PISO_DENOMINADOR = 1.0
#: Piso do valor reescalado de forma só do maior para entrar no numerador.
PISO_SO_DO_MAIOR = 1.0


def distancia_labbe(tabela: pd.DataFrame | np.ndarray) -> pd.DataFrame:
    """Calcula a matriz de distâncias de Labbé entre os textos de uma tabela.

    Args:
        tabela: Contagens forma x texto (linhas = formas, colunas = textos).
            Num ``DataFrame``, os nomes das colunas rotulam a matriz. Num array,
            os rótulos são as posições ``"0"``, ``"1"``, ...

    Returns:
        Matriz texto x texto simétrica, diagonal zero. A célula [j, i] com
        i < j é a distância do par (texto i como texto 1, texto j como texto
        2), igual à do script oficial, e [i, j] é o mesmo valor.

    Raises:
        LabbeError: Se a tabela tiver menos de dois textos, valor não numérico,
            não finito ou negativo, ou algum texto com total zero.
    """
    valores, rotulos = _validar_tabela(tabela)
    n_textos = valores.shape[1]
    matriz = np.zeros((n_textos, n_textos), dtype=float)
    for i in range(n_textos - 1):
        for j in range(i + 1, n_textos):
            valor = _distancia_par(valores[:, i], valores[:, j])
            matriz[j, i] = valor
            matriz[i, j] = valor
    return pd.DataFrame(matriz, index=rotulos, columns=rotulos)


def distancia_labbe_par(
    primeiro: Sequence[float] | np.ndarray,
    segundo: Sequence[float] | np.ndarray,
) -> float:
    """Calcula a distância de Labbé entre dois textos.

    A ordem importa só no empate de totais: nesse caso ``segundo`` faz o papel
    de texto maior, como o texto 2 de ``compute.labbe`` no script oficial.

    Args:
        primeiro: Contagens do texto 1, uma por forma.
        segundo: Contagens do texto 2, nas mesmas formas.

    Returns:
        A distância de Labbé do par.

    Raises:
        LabbeError: Se os vetores não forem unidimensionais com o mesmo número
            de formas, tiverem valor não numérico, não finito ou negativo, ou
            algum dos textos tiver total zero.
    """
    texto_1 = _converter_numerico(primeiro)
    texto_2 = _converter_numerico(segundo)
    if texto_1.ndim != 1 or texto_2.ndim != 1 or texto_1.size != texto_2.size:
        raise LabbeError(
            "Os dois textos precisam ser vetores com o mesmo número de formas "
            f"(recebido {texto_1.shape} e {texto_2.shape})."
        )
    for nome, texto in (("texto 1", texto_1), ("texto 2", texto_2)):
        _validar_valores(texto, nome)
    return _distancia_par(texto_1, texto_2)


def _distancia_par(texto_1: np.ndarray, texto_2: np.ndarray) -> float:
    """Aplica a fórmula do script oficial a dois vetores já validados.

    Args:
        texto_1: Contagens do texto 1, uma por forma, finitas, não negativas e
            com total maior que zero.
        texto_2: Contagens do texto 2, nas mesmas formas e com as mesmas
            condições. No empate de totais, é tratado como o maior.

    Returns:
        A distância de Labbé do par, como ``compute.labbe`` do script 0.8a7.
    """
    total_1 = float(texto_1.sum())
    total_2 = float(texto_2.sum())
    if total_1 > total_2:
        menor, total_menor = texto_2, total_2
        maior = texto_1 * (total_2 / total_1)
    else:
        menor, total_menor = texto_1, total_1
        maior = texto_2 * (total_1 / total_2)

    soma_maior = float(maior[maior >= PISO_DENOMINADOR].sum())
    comum = (menor > 0) & (maior > 0)
    so_do_menor = (menor > 0) & (maior == 0)
    so_do_maior = (menor == 0) & (maior >= PISO_SO_DO_MAIOR)

    diferenca = np.abs(menor - maior)
    numerador = (
        float(diferenca[comum].sum())
        + float(diferenca[so_do_menor].sum())
        + float(diferenca[so_do_maior].sum())
    )
    return numerador / (total_menor + soma_maior)


def _validar_tabela(
    tabela: pd.DataFrame | np.ndarray,
) -> tuple[np.ndarray, list[str]]:
    """Converte a tabela em matriz de floats e confere textos e valores.

    Args:
        tabela: Contagens forma x texto, em ``DataFrame`` ou array.

    Returns:
        A matriz de floats (formas x textos) e os rótulos dos textos, que são
        os nomes das colunas do ``DataFrame`` ou as posições num array.

    Raises:
        LabbeError: Se a tabela não tiver duas dimensões, tiver menos de dois
            textos, valor não numérico, não finito ou negativo, ou algum texto
            com total zero.
    """
    if isinstance(tabela, pd.DataFrame):
        rotulos = [str(coluna) for coluna in tabela.columns]
        valores = _converter_numerico(tabela.to_numpy())
    else:
        valores = _converter_numerico(tabela)
        if valores.ndim != 2:
            raise LabbeError(
                f"A tabela forma x texto precisa ter duas dimensões "
                f"(recebido {valores.ndim})."
            )
        rotulos = [str(posicao) for posicao in range(valores.shape[1])]
    if valores.ndim != 2 or valores.shape[1] < MIN_TEXTOS:
        raise LabbeError(
            "A distância de Labbé precisa de pelo menos dois textos (colunas); "
            f"a tabela tem {len(rotulos)}."
        )
    for posicao, rotulo in enumerate(rotulos):
        _validar_valores(valores[:, posicao], f"o texto '{rotulo}'")
    return valores, rotulos


def _converter_numerico(valores: object) -> np.ndarray:
    """Converte para array de floats ou levanta LabbeError.

    Args:
        valores: Qualquer objeto aceito por ``np.asarray``.

    Returns:
        O array de floats com a forma de ``valores``.

    Raises:
        LabbeError: Se algum valor não puder ser convertido em float.
    """
    try:
        return np.asarray(valores, dtype=float)
    except (TypeError, ValueError) as erro:
        raise LabbeError(
            "A tabela forma x texto tem valor não numérico."
        ) from erro


def _validar_valores(texto: np.ndarray, nome: str) -> None:
    """Confere que as contagens são finitas, não negativas e com total > 0.

    Args:
        texto: Contagens de um texto, uma por forma.
        nome: Como o texto aparece na mensagem de erro.

    Raises:
        LabbeError: Se houver valor não finito ou negativo, ou se o total for
            zero.
    """
    if not np.all(np.isfinite(texto)):
        raise LabbeError(f"{nome} tem valor não finito (ausente ou infinito).")
    if np.any(texto < 0):
        raise LabbeError(f"{nome} tem contagem negativa.")
    if float(texto.sum()) <= 0:
        raise LabbeError(f"{nome} tem total zero; não há como reescalar o par.")
