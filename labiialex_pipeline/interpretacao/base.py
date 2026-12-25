"""Leitura dos arquivos da rodada, escrita dos números e montagem das frases.

As regras de cada etapa ficam nos outros módulos do pacote. Cada regra é uma
função pequena que recebe o ``Contexto`` e devolve texto. A regra que não acha o
seu dado levanta um dos ``ERROS_DE_DADO``, e o ``montar`` deixa de fora só a
frase dela.
"""

from __future__ import annotations

import csv
import io
import json
import math
import re
import unicodedata
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from statistics import median
from typing import Any, TypeVar

#: Limites da interpretação de uma etapa.
MAX_FRASES = 4
MAX_CAUTELAS = 2
MAX_FRASES_DA_FIGURA = 2
#: Itens de uma lista dentro da frase.
MAX_ITENS = 3
#: Sequência de palavras a partir da qual o texto pode ser trecho de fala.
PALAVRAS_DE_UM_TRECHO = 4

SEPARADOR = ";"
CODIFICACAO = "utf-8-sig"
#: Variável que o importador põe no documento sem nenhuma, com o nome dele.
VARIAVEL_DO_IMPORTADOR = "source"
#: Textos que o pandas e o Python gravam no lugar do valor ausente.
VALORES_AUSENTES = frozenset({"", "nan", "none", "null", "inf", "-inf"})
#: Nome dado que termina em pontuação perde a dela.
PONTUACAO_DAS_PONTAS = " \t\r\n.,:;"
#: Vírgula do aposto que sobra antes de outra pontuação.
_VIRGULA_SOBRANDO = re.compile(r",(?=[.,:)]| \()")
#: Folga do arredondamento na conferência de um percentual.
FOLGA_DO_PERCENTUAL = 1e-6
#: Casas de uma distância, e até quantas ela ganha para se distinguir de outra.
CASAS_DA_DISTANCIA = 2
MAX_CASAS_DA_DISTANCIA = 6
#: Maior peso abaixo do qual o tópico da LDA não tem nem uma ocorrência.
PESO_DE_UMA_OCORRENCIA = 1.0
#: Casas da centralidade e da densidade no CSV do mapa temático.
CASAS_DA_MEDIDA = 6
#: Corte do p, o mesmo do escore 2 das especificidades (10 elevado a -2).
CORTE_DO_P = 0.01
CORTE_DO_P_POR_EXTENSO = "0,01"

Linha = dict[str, str]
Item = TypeVar("Item")


class SemDado(ValueError):
    """O arquivo, a coluna ou o valor de que a frase depende não serve."""


#: O que uma regra pode levantar diante de arquivo ausente ou ilegível.
ERROS_DE_DADO: tuple[type[Exception], ...] = (
    OSError, ValueError, KeyError, IndexError, TypeError, AttributeError,
    ArithmeticError, csv.Error, RecursionError)


@dataclass(frozen=True)
class Interpretacao:
    """Leitura breve de uma análise, feita dos números da rodada.

    Attributes:
        frases: leitura do resultado, até ``MAX_FRASES`` itens.
        cautela: o que pede cuidado nesta rodada, ou None.
        figuras: frases de cada figura, pelo caminho relativo à pasta de saída.
    """

    frases: tuple[str, ...] = ()
    cautela: str | None = None
    figuras: Mapping[str, tuple[str, ...]] = field(default_factory=dict)


@dataclass(frozen=True)
class Contexto:
    """Pasta de saída, variante e nomes das classes de uma interpretação.

    Attributes:
        pasta: pasta de saída da rodada.
        variante: variante da etapa, em ``extras`` e ``kwic``.
        nomes: nome dado pela pessoa a cada classe, pela classe como texto.
    """

    pasta: Path
    variante: str | None = None
    nomes: Mapping[str, str] = field(default_factory=dict)
    _lidos: dict[str, Any] = field(default_factory=dict, repr=False)

    def ler_tabela(self, relativo: str, *colunas: str) -> list[Linha]:
        """Lê um CSV da rodada, inteiro ou nada.

        O arquivo cortado no meio daria contagem menor, e o de cabeçalho
        estranho, contagem zero. As duas frases sairiam falsas.

        Args:
            relativo: caminho relativo à pasta de saída.
            *colunas: colunas que o cabeçalho tem de trazer.

        Returns:
            As linhas, vazias quando o arquivo só tem o cabeçalho.

        Raises:
            SemDado: se o arquivo está vazio ou cortado, se uma linha tem número
                errado de colunas ou se falta uma coluna.
            OSError: se o arquivo não existe.
        """
        if relativo not in self._lidos:
            self._lidos[relativo] = _ler_csv_inteiro(self.pasta / relativo)
        cabecalho, linhas = self._lidos[relativo]
        if not set(colunas) <= cabecalho:
            raise SemDado(f"{relativo} sem coluna pedida")
        return linhas

    def ler_objeto(self, relativo: str) -> dict[str, Any]:
        """Lê um JSON de objeto da rodada.

        Args:
            relativo: caminho relativo à pasta de saída.

        Returns:
            O objeto.

        Raises:
            SemDado: se o conteúdo não é um objeto.
            OSError: se o arquivo não existe.
        """
        if relativo not in self._lidos:
            texto = (self.pasta / relativo).read_text(encoding=CODIFICACAO)
            self._lidos[relativo] = json.loads(texto)
        dados = self._lidos[relativo]
        if not isinstance(dados, dict):
            raise SemDado(f"{relativo} não é um objeto")
        return dados

    def ler_parametro(self, manifesto: str, nome: str, padrao: Any = None) -> Any:
        """Lê um parâmetro do manifesto, ou o padrão sem ele.

        Args:
            manifesto: caminho do manifesto, relativo à pasta de saída.
            nome: nome do parâmetro.
            padrao: valor devolvido quando falta o manifesto ou o parâmetro.

        Returns:
            O valor do parâmetro.
        """
        try:
            valor = self.ler_objeto(manifesto)["parametros"][nome]
        except ERROS_DE_DADO:
            return padrao
        return padrao if valor is None else valor

    def citar_classe(self, classe: int) -> str:
        """Diz "classe 1", com o nome dado como aposto quando há."""
        nome = self.nomes.get(str(classe))
        return f"classe {classe}, {nome}," if nome else f"classe {classe}"

    def citar_classes(self, classes: Sequence[int]) -> str:
        """Diz "a classe 1" ou "as classes 1 e 3", com os nomes dados."""
        if len(classes) == 1:
            return f"a {self.citar_classe(classes[0])}"
        partes = [f"{c} ({self.nomes[str(c)]})" if str(c) in self.nomes else str(c)
                  for c in classes]
        return f"as classes {juntar(partes)}"


def _ler_csv_inteiro(caminho: Path) -> tuple[frozenset[str], list[Linha]]:
    """Lê o cabeçalho e as linhas de um CSV, e recusa o que está cortado."""
    with open(caminho, encoding=CODIFICACAO, newline="") as arquivo:
        texto = arquivo.read()
    if not texto.endswith("\n"):
        raise SemDado(f"{caminho.name} vazio ou cortado")
    leitor = csv.DictReader(io.StringIO(texto, newline=""), delimiter=SEPARADOR,
                            restval=None)
    linhas = list(leitor)
    if not leitor.fieldnames:
        raise SemDado(f"{caminho.name} sem cabeçalho")
    # sobra de célula fica na chave None, e falta de célula vira valor None
    if any(None in linha or None in linha.values() for linha in linhas):
        raise SemDado(f"{caminho.name} com linha de outro tamanho")
    return frozenset(leitor.fieldnames), linhas


Regra = Callable[[Contexto], "str | Iterable[str] | None"]
RegraDeFiguras = Callable[[Contexto], Mapping[str, Sequence[str]]]


# leitura de valores ---------------------------------------------------------

def ler_texto(valor: object) -> str:
    """Devolve o texto de uma célula, sem quebra de linha.

    Raises:
        SemDado: se a célula está ausente ou traz a marca de valor ausente.
    """
    texto = " ".join(str(valor).split()) if valor is not None else ""
    if texto.casefold() in VALORES_AUSENTES:
        raise SemDado("célula sem valor")
    return texto


def ler_real(valor: object) -> float:
    """Devolve o número de uma célula ou de um campo do JSON.

    Raises:
        SemDado: se não é um número finito.
    """
    if isinstance(valor, bool) or valor is None:
        raise SemDado("valor que não é número")
    numero = float(valor)  # type: ignore[arg-type]
    if not math.isfinite(numero):
        raise SemDado("número que não é finito")
    return numero


def ler_inteiro(valor: object) -> int:
    """Devolve o inteiro de uma célula ou de um campo do JSON.

    Tudo o que as frases leem como inteiro é contagem, ordem ou número de classe.

    Raises:
        SemDado: se não é um número inteiro ou se é negativo.
    """
    numero = ler_real(valor)
    if numero != int(numero) or numero < 0:
        raise SemDado("número que não é inteiro a partir de zero")
    return int(numero)


def e_ausente(valor: object) -> bool:
    """Diz se a célula não tem valor."""
    return valor is None or str(valor).strip().casefold() in VALORES_AUSENTES


def tirar_acentos(texto: str) -> str:
    """Deixa só as letras sem acento, para comparar rótulos gravados."""
    decomposto = unicodedata.normalize("NFKD", texto.casefold())
    return "".join(letra for letra in decomposto if letra.isalpha())


# escrita dos números --------------------------------------------------------

def escrever_inteiro(numero: int) -> str:
    """Escreve um inteiro com ponto de milhar."""
    return f"{numero:,}".replace(",", ".")


def arredondar(numero: float, casas: int) -> float:
    """Arredonda o meio para longe do zero, como na conta à mão.

    O ``round`` do Python leva o meio ao algarismo par (1,25 vira 1,2). O número
    vira texto antes, para que 28,499999999999996 conte como 28,5.
    """
    exato = Decimal(f"{numero:.10g}")
    return float(exato.quantize(Decimal(1).scaleb(-casas), rounding=ROUND_HALF_UP))


def escrever_decimal(numero: float, casas: int = 2) -> str:
    """Escreve um número com vírgula, sem zero à toa no fim.

    O valor que o arredondamento levaria a 0 ou a 1 sem ser 0 nem 1 ganha
    casas até se distinguir, para que 0,999 não vire "1".

    Args:
        numero: valor.
        casas: casas decimais.

    Returns:
        O número em português.
    """
    for precisao in range(casas, casas + 4):
        arredondado = arredondar(numero, precisao)
        if arredondado not in (0, 1) or arredondado == numero:
            break
    inteiro, _, fracao = f"{abs(arredondado):.{precisao}f}".partition(".")
    texto = escrever_inteiro(int(inteiro))
    if fracao.rstrip("0"):
        texto += f",{fracao.rstrip('0')}"
    return f"-{texto}" if arredondado < 0 else texto


def escrever_distancias(*valores: float) -> list[str]:
    """Escreve distâncias que a frase compara, todas com as mesmas casas.

    São duas casas fixas. Quando dois valores diferentes ficariam com o mesmo
    texto, ou quando um deles viraria 0 ou 1 sem ser, todos ganham casas.

    Args:
        *valores: distâncias da mesma frase.

    Returns:
        O texto de cada uma, na ordem.
    """
    padrao = None
    for casas in range(CASAS_DA_DISTANCIA, MAX_CASAS_DA_DISTANCIA + 1):
        redondos = [arredondar(valor, casas) for valor in valores]
        textos = [f"{r:.{casas}f}".replace(".", ",") for r in redondos]
        padrao = padrao or textos
        if len(set(textos)) == len(set(valores)) and not any(
                r in (0, 1) and r != v for r, v in zip(redondos, valores)):
            return textos
    return padrao or []


def escrever_porcento(percentual: float) -> str:
    """Escreve um percentual, de 0 a 100.

    Inteiro a partir de 10%, com uma casa abaixo disso. Zero, "menos de 1%" e
    "mais de 99%" não se confundem com 1% nem com 100%.

    Args:
        percentual: valor de 0 a 100.

    Returns:
        O percentual em português.

    Raises:
        SemDado: se o valor não é um percentual.
    """
    if not 0 <= percentual <= 100 + FOLGA_DO_PERCENTUAL:
        raise SemDado("percentual impossível")
    if 0 < percentual < 1:
        return "menos de 1%"
    if 99 < percentual < 100:
        return "mais de 99%"
    casas = 1 if arredondar(percentual, 1) < 10 else 0
    return f"{escrever_decimal(percentual, casas)}%"


def contar(numero: int, singular: str, plural: str | None = None) -> str:
    """Escreve a contagem com o nome no número certo ("1 trecho").

    Raises:
        SemDado: se a contagem é negativa.
    """
    if numero < 0:
        raise SemDado("contagem negativa")
    nome = singular if numero == 1 else plural or f"{singular}s"
    return f"{escrever_inteiro(numero)} {nome}"


# medidas que a figura e o texto leem do mesmo jeito ---------------------------

def achar_topicos_sem_uso(linhas: Iterable[Mapping[str, Any]]) -> set[int]:
    """Tópicos da LDA que o modelo não usou.

    O peso é a contagem esperada mais um valor fixo. Abaixo de
    ``PESO_DE_UMA_OCORRENCIA``, nenhuma palavra do tópico chega a uma ocorrência,
    e a ordem das palavras dele é só o desempate.

    Args:
        linhas: linhas do ``lda_topics_py.csv``.

    Returns:
        Os números dos tópicos.
    """
    maiores: dict[int, float] = {}
    for linha in linhas:
        topico = ler_inteiro(linha["topico"])
        maiores[topico] = max(maiores.get(topico, 0.0), ler_real(linha["peso"]))
    return {topico for topico, peso in maiores.items() if peso < PESO_DE_UMA_OCORRENCIA}


def situar_na_mediana(valores: Sequence[float]) -> list[int] | None:
    """Lado de cada valor em relação à mediana de todos.

    Args:
        valores: ao menos um valor.

    Returns:
        1 acima, -1 abaixo e 0 na mediana, na ordem, ou None quando os valores
        são todos iguais e a mediana não separa nada. Comparam-se os valores com
        ``CASAS_DA_MEDIDA`` casas, as do CSV.
    """
    vistos = [round(valor, CASAS_DA_MEDIDA) for valor in valores]
    if len(set(vistos)) < 2:
        return None
    meio = round(median(vistos), CASAS_DA_MEDIDA)
    return [(valor > meio) - (valor < meio) for valor in vistos]


# listas e citações ----------------------------------------------------------

def juntar(itens: Sequence[str]) -> str:
    """Junta os itens com vírgula e "e" no último."""
    if not itens:
        raise SemDado("lista vazia")
    if len(itens) == 1:
        return itens[0]
    return f"{', '.join(itens[:-1])} e {itens[-1]}"


def juntar_ate(itens: Sequence[str], maximo: int = MAX_ITENS) -> str:
    """Junta até ``maximo`` itens e diz quantos ficaram de fora."""
    if len(itens) <= maximo:
        return juntar(itens)
    return juntar([*itens[:maximo], f"mais {len(itens) - maximo}"])


def citar(palavra: object) -> str:
    """Põe a palavra entre aspas retas, com espaço no lugar do ``_``.

    Raises:
        SemDado: se não há palavra ou se ela é longa como um trecho de fala.
    """
    texto = " ".join(ler_texto(palavra).replace("_", " ").split())
    if not texto or len(texto.split()) >= PALAVRAS_DE_UM_TRECHO:
        raise SemDado("sequência longa demais para citar")
    return '"' + texto.replace('"', "'") + '"'


def citar_termos(texto: object, separador: str = ",") -> str:
    """Cita as primeiras palavras de uma lista gravada numa célula só."""
    termos = [t for t in ler_texto(texto).split(separador) if t.strip()]
    return juntar([citar(t) for t in termos[:MAX_ITENS]])


def dizer_alcance(parte: int, total: int) -> str:
    """Diz "4 dos 12 documentos", ou "todos os 12 documentos".

    Raises:
        SemDado: se a parte é negativa ou maior que o total.
    """
    if not 0 <= parte <= total:
        raise SemDado("parte maior que o total")
    if total == 1:
        return "1 documento"
    if parte == total:
        return f"todos os {escrever_inteiro(total)} documentos"
    return f"{escrever_inteiro(parte)} dos {escrever_inteiro(total)} documentos"


def nomear_variavel(variavel: object) -> str:
    """Nome da variável, com espaço no lugar do ``_``.

    A do importador vira "documento", porque ninguém deu nome a ela.
    """
    if variavel == VARIAVEL_DO_IMPORTADOR:
        return "documento"
    return ler_texto(variavel).replace("_", " ")


def contar_grupos(numero: int, variavel: str) -> str:
    """Diz "6 grupos de idade", ou "6 documentos" na variável do importador."""
    if variavel == VARIAVEL_DO_IMPORTADOR:
        return contar(numero, "documento")
    return f"{contar(numero, 'grupo')} de {nomear_variavel(variavel)}"


def citar_grupos(grupos: Sequence[str], variavel: str | None = None) -> str:
    """Diz "o grupo mae", "os grupos mae e pai" ou "o grupo de idade 11".

    Na variável do importador, cada grupo é um documento.

    O grupo que é só um número leva o nome da variável, porque "o grupo 11"
    parece a ordem do grupo.
    """
    qual, nome = "", "grupo"
    if variavel == VARIAVEL_DO_IMPORTADOR:
        nome = "documento"
    elif variavel and all(grupo.replace(",", "").replace(".", "").isdigit()
                        for grupo in grupos):
        qual = f" de {nomear_variavel(variavel)}"
    if len(grupos) == 1:
        return f"o {nome}{qual} {grupos[0]}"
    return f"os {nome}s{qual} {juntar_ate(grupos)}"


def achar_extremos(
    pares: Sequence[tuple[Item, float]], menor: bool = False,
) -> tuple[list[Item], float]:
    """Acha os itens de maior valor, todos os empatados.

    Args:
        pares: item e valor, na ordem do arquivo.
        menor: procura o menor valor em vez do maior.

    Returns:
        Os itens empatados no extremo e o valor deles.

    Raises:
        SemDado: se não há item.
    """
    if not pares:
        raise SemDado("sem itens")
    extremo = (min if menor else max)(valor for _, valor in pares)
    return [item for item, valor in pares if valor == extremo], extremo


def dizer_primeiros(
    singular: str, plural: str, pares: Sequence[tuple[str, float]],
) -> str:
    """Escreve a frase das palavras mais altas de uma medida.

    Com um só item no primeiro lugar, cita até três na ordem da medida. Com
    empate no primeiro lugar, cita só os empatados e diz que há empate.

    Args:
        singular: começo da frase para uma palavra.
        plural: começo da frase para várias.
        pares: palavra e valor, na ordem do arquivo.

    Returns:
        A frase, com ponto final.
    """
    empatadas, _ = achar_extremos(pares)
    if len(pares) == 1:
        return f"{singular} é {citar(pares[0][0])}."
    if len(empatadas) > 1:
        lista = juntar_ate([citar(p) for p in empatadas])
        return f"{plural}, empatadas, são {lista}."
    ordem = sorted(pares, key=lambda par: -par[1])[:MAX_ITENS]
    return f"{plural} são {juntar([citar(p) for p, _ in ordem])}."


def dizer_o_primeiro_de_cada(
    comeco: str, pares: Sequence[tuple[str, str]], nome: str,
    plural: str | None = None,
) -> str:
    """Escreve a frase com a primeira palavra de cada painel de uma figura.

    Args:
        comeco: começo da frase, antes do verbo.
        pares: palavra e o lugar dela ("na classe 1"), na ordem da figura.
        nome: o que é um painel ("classe").
        plural: o plural, quando não é só pôr o "s".

    Returns:
        A frase, com até ``MAX_ITENS`` painéis e a conta dos que faltam.
    """
    partes = [f"{citar(palavra)} {lugar}" for palavra, lugar in pares[:MAX_ITENS]]
    sobra = len(pares) - len(partes)
    mais = f" Há mais {contar(sobra, nome, plural)} na figura." if sobra else ""
    return f"{comeco} é {juntar(partes)}.{mais}"


# montagem -------------------------------------------------------------------

def _arrumar(frase: str) -> str:
    """Tira a vírgula do aposto que ficou antes de outra pontuação."""
    limpa = _VIRGULA_SOBRANDO.sub("", " ".join(frase.split()))
    return limpa[:1].upper() + limpa[1:]


def tentar(regra: Regra, contexto: Contexto) -> list[str]:
    """Aplica uma regra e devolve as frases dela, ou nenhuma sem o dado."""
    try:
        saida = regra(contexto)
        frases = [saida] if isinstance(saida, str) else list(saida or ())
        return [_arrumar(frase) for frase in frases if frase]
    except ERROS_DE_DADO:
        return []


def montar(
    contexto: Contexto, frases: Sequence[Regra] = (), cautelas: Sequence[Regra] = (),
    figuras: Sequence[RegraDeFiguras] = (),
) -> Interpretacao:
    """Junta as regras de uma etapa numa interpretação.

    Args:
        contexto: pasta, variante e nomes.
        frases: regras do bloco, na ordem.
        cautelas: regras do cuidado, da mais para a menos importante.
        figuras: regras que devolvem as frases por figura.

    Returns:
        A interpretação, com as frases que os dados da rodada permitem.
    """
    bloco = [f for regra in frases for f in tentar(regra, contexto)]
    cuidado = [f for regra in cautelas for f in tentar(regra, contexto)]
    por_figura: dict[str, tuple[str, ...]] = {}
    for regra_de_figuras in figuras:
        try:
            achadas = regra_de_figuras(contexto)
        except ERROS_DE_DADO:
            continue
        por_figura.update(
            (caminho, tuple(_arrumar(t) for t in textos[:MAX_FRASES_DA_FIGURA]))
            for caminho, textos in achadas.items() if textos)
    if not bloco and not any(por_figura.values()):
        return Interpretacao()  # cautela sem leitura não avisa de nada
    return Interpretacao(
        frases=tuple(bloco[:MAX_FRASES]),
        cautela=" ".join(cuidado[:MAX_CAUTELAS]) or None, figuras=por_figura)


def figura(caminho: str, *regras: Regra) -> RegraDeFiguras:
    """Prende as regras a uma figura de nome fixo."""
    def _regra(contexto: Contexto) -> dict[str, list[str]]:
        return {caminho: [f for regra in regras for f in tentar(regra, contexto)]}
    return _regra


def limpar_nomes(nomes: Mapping[Any, Any] | None) -> dict[str, str]:
    """Deixa os nomes das classes com a chave em texto e sem os vazios."""
    if not isinstance(nomes, Mapping):
        return {}
    limpos = {str(classe): " ".join(str(nome).split()).strip(PONTUACAO_DAS_PONTAS)
              for classe, nome in nomes.items() if nome is not None}
    return {classe: nome for classe, nome in limpos.items()
            if nome.casefold() not in VALORES_AUSENTES}
