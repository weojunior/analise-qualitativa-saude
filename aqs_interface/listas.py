"""Listas de calibração de uma rodada: stopwords, sinônimos e expressões.

A leitura segue os leitores do pipeline (``PreprocessConfig``), e a gravação
produz um arquivo que eles leem com o mesmo conteúdo.
"""

from __future__ import annotations

import csv
import io
import unicodedata
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from labiialex_pipeline.doctor import find_synonym_cycles
from labiialex_pipeline.errors import PipelineError
from labiialex_pipeline.preprocess import (
    CONFIG_ENCODING,
    FORBIDDEN_FORM_CHARS,
    RTF_MAGIC,
    SYNONYM_DELIMITERS,
    SYNONYM_HEADER,
)
from labiialex_pipeline.readers import decode_text
from labiialex_pipeline.tokenize import normalize_text, tokenize

from .arquivos import copiar_para_seguranca, gravar_atomico
from .corpus import NIVEL_AVISO, montar_problema
from .erros import Conflito, DadosInvalidos

STOPWORDS = "stopwords"
SINONIMOS = "sinonimos"
EXPRESSOES = "expressoes"
#: Arquivo de cada lista na pasta ``listas/`` da rodada.
ARQUIVOS: dict[str, str] = {
    STOPWORDS: "stopwords.txt", SINONIMOS: "synonyms.csv",
    EXPRESSOES: "expressions.txt",
}
#: Campos que identificam um item de cada lista.
CAMPOS: dict[str, tuple[str, ...]] = {
    STOPWORDS: ("palavra",), SINONIMOS: ("variante", "canonico"),
    EXPRESSOES: ("expressao", "forma"),
}
#: Campos que o pedido pode deixar de fora.
OPCIONAIS = frozenset({"forma"})
CABECALHO_SINONIMOS = ("variante", "canonico")
COMENTARIO = "#"
MIN_PALAVRAS = 2
PASTA_DE_COPIAS = "copias"
#: Caractere de controle que cabe num texto. Qualquer outro é de arquivo binário.
CONTROLES_DE_TEXTO = frozenset("\t\n\r\f\v")
CONTROLE = "Cc"
MSG_RTF = (
    "O arquivo está em RTF, o formato do TextEdit, e não em texto puro."
)
MSG_BINARIO = "O arquivo está danificado ou não é de texto puro."
MSG_SEM_ACESSO = "O computador não deixou abrir o arquivo."
MSG_NAO_GRAVA = "Esta lista não pode ser lida. Recupere a lista antes de mudar."
MSG_LISTA = "A lista tem problemas e não foi gravada. Corrija e salve."

Item = dict[str, Any]


@dataclass
class Lista:
    """Conteúdo de um arquivo de lista.

    Attributes:
        itens: um dicionário por item, com ``linha`` e os campos da lista.
        comentarios: linhas de comentário, com o ``#``.
        problemas: um por linha inválida, no formato da API.
        ilegivel: se o arquivo existe e não pôde ser lido. Os itens vêm vazios,
            mas a lista não está vazia.
    """

    itens: list[Item] = field(default_factory=list)
    comentarios: list[str] = field(default_factory=list)
    problemas: list[dict[str, Any]] = field(default_factory=list)
    ilegivel: bool = False


def identificar_item(lista: str, item: Item) -> tuple[str, ...]:
    """Monta a chave de um item, para comparar listas.

    Args:
        lista: nome da lista.
        item: item com os campos dela.

    Returns:
        Os valores dos campos, na ordem de ``CAMPOS``.
    """
    return tuple(item.get(campo) or "" for campo in CAMPOS[lista])


def ler_lista(caminho: Path, lista: str) -> Lista:
    """Lê uma lista e aponta as linhas que o pipeline não aproveita.

    Args:
        caminho: arquivo da lista. Ausente, conta como vazio.
        lista: ``stopwords``, ``sinonimos`` ou ``expressoes``.

    Returns:
        Os itens, os comentários e os problemas.
    """
    if not caminho.is_file():
        return Lista()
    try:
        linhas = normalize_text(_decodificar(caminho)).splitlines()
    except _Ilegivel as erro:
        return Lista(problemas=[montar_problema(str(erro))], ilegivel=True)
    lida = _LEITORES[lista](linhas)
    for item in lida.itens:
        lida.problemas += [montar_problema(m, NIVEL_AVISO, item["linha"])
                           for m in _conferir_item(lista, item)]
    lida.problemas += _conferir_conjunto(lista, lida.itens, NIVEL_AVISO)
    return lida


class _Ilegivel(Exception):
    """O arquivo da lista não é texto. A mensagem é a da tela."""


def _decodificar(caminho: Path) -> str:
    """Lê a lista com as codificações que o pipeline aceita no corpus.

    A leitura de listas do pipeline só aceita UTF-8, e um editor antigo grava em
    Latin-1. Por isso a preparação recebe a cópia de ``ler_em_utf8``.
    """
    try:
        dados = caminho.read_bytes()
    except OSError as erro:
        raise _Ilegivel(MSG_SEM_ACESSO) from erro
    if dados.startswith(RTF_MAGIC):
        raise _Ilegivel(MSG_RTF)
    try:
        texto = decode_text(dados, caminho.name)
    except PipelineError as erro:
        raise _Ilegivel(MSG_BINARIO) from erro
    # o Latin-1 aceita qualquer byte, e o que não é texto sobra como controle
    if any(unicodedata.category(c) == CONTROLE and c not in CONTROLES_DE_TEXTO
           for c in texto):
        raise _Ilegivel(MSG_BINARIO)
    return texto


def ler_em_utf8(caminho: Path) -> bytes:
    """Lê uma lista legível nos bytes que o pipeline aceita.

    Args:
        caminho: arquivo de uma lista que ``ler_lista`` leu.

    Returns:
        Os bytes do arquivo, sem mudança, se ele já está em UTF-8. Senão, o mesmo
        texto em UTF-8.
    """
    dados = caminho.read_bytes()
    try:
        dados.decode(CONFIG_ENCODING)
    except UnicodeDecodeError:
        return _decodificar(caminho).encode(CONFIG_ENCODING)
    return dados


def gravar_lista(
    caminho: Path, lista: str, itens: list[Item],
    comentarios: list[str] | None = None,
) -> None:
    """Valida e grava a lista inteira, com cópia da versão anterior.

    Item com problema que já estava no arquivo não impede a gravação, para que
    uma linha antiga não trave a calibração. Item repetido entra uma vez só.

    Args:
        caminho: arquivo da lista.
        lista: ``stopwords``, ``sinonimos`` ou ``expressoes``.
        itens: itens com os campos da lista, na ordem.
        comentarios: linhas de comentário. Sem elas, ficam as do arquivo.

    Raises:
        Conflito: se o arquivo atual não pode ser lido, porque os itens dele se
            perderiam.
        DadosInvalidos: com a posição de cada item inválido.
    """
    anterior = ler_lista(caminho, lista)
    if anterior.ilegivel:
        raise Conflito(MSG_NAO_GRAVA)
    limpos = _normalizar(lista, itens)
    antigos = {identificar_item(lista, i) for i in anterior.itens}
    problemas = [
        montar_problema(mensagem, linha=item["linha"])
        for item in limpos if identificar_item(lista, item) not in antigos
        for mensagem in _conferir_item(lista, item)
    ]
    novos = {i["linha"] for i in limpos if identificar_item(lista, i) not in antigos}
    problemas += [p for p in _conferir_conjunto(lista, limpos)
                  if novos.intersection(p.pop("linhas"))]
    if problemas:
        raise DadosInvalidos(MSG_LISTA, problemas)
    unicos = {identificar_item(lista, i): i for i in limpos}
    manter = anterior.comentarios if comentarios is None else [
        _linha_de_comentario(c) for c in comentarios]
    texto = _escrever(lista, manter, list(unicos.values()))
    copiar_para_seguranca(caminho, caminho.parent / PASTA_DE_COPIAS)
    gravar_atomico(caminho, texto)


def comparar(
    lista: str, antes: list[Item], depois: list[Item],
) -> dict[str, list[Item]]:
    """Diz o que entrou e o que saiu entre duas versões de uma lista.

    Args:
        lista: nome da lista.
        antes: itens da versão de referência.
        depois: itens da versão nova.

    Returns:
        ``incluir`` (só na nova) e ``retirar`` (só na de referência).
    """
    chaves_antes = {identificar_item(lista, i) for i in antes}
    chaves_depois = {identificar_item(lista, i) for i in depois}
    return {
        "incluir": [_sem_linha(i) for i in depois
                    if identificar_item(lista, i) not in chaves_antes],
        "retirar": [_sem_linha(i) for i in antes
                    if identificar_item(lista, i) not in chaves_depois],
    }


def _sem_linha(item: Item) -> Item:
    """Copia o item sem o número da linha."""
    return {campo: valor for campo, valor in item.items() if campo != "linha"}


def _linha_de_comentario(texto: Any) -> str:
    """Garante uma linha só, começando por ``#``."""
    linha = " ".join(str(texto).split())
    return linha if linha.startswith(COMENTARIO) else f"{COMENTARIO} {linha}"


def _ler_stopwords(linhas: list[str]) -> Lista:
    """Lê uma palavra por linha."""
    lida = Lista()
    for numero, linha in enumerate(linhas, start=1):
        palavra = linha.strip().lower()
        if palavra.startswith(COMENTARIO):
            lida.comentarios.append(linha.strip())
        elif palavra:
            lida.itens.append({"linha": numero, "palavra": palavra})
    return lida


def _ler_sinonimos(linhas: list[str]) -> Lista:
    """Lê os pares, com o separador tirado da primeira linha."""
    lida = Lista()
    if not linhas:
        return lida
    separador = next((d for d in SYNONYM_DELIMITERS if d in linhas[0]), ",")
    for numero, celulas in enumerate(csv.reader(linhas, delimiter=separador), start=1):
        valores = [c.strip().lower() for c in celulas]
        if not any(valores) or (numero == 1 and SYNONYM_HEADER & set(valores)):
            continue
        if len(valores) < len(CABECALHO_SINONIMOS) or not all(valores[:2]):
            lida.problemas.append(montar_problema(
                "A linha não tem a variante e a forma que fica. O AQS ignora a "
                "linha.", NIVEL_AVISO, numero))
            continue
        lida.itens.append(
            {"linha": numero, "variante": valores[0], "canonico": valores[1]})
    return lida


def _ler_expressoes(linhas: list[str]) -> Lista:
    """Lê uma expressão por linha, com a forma depois do tab, se houver."""
    lida = Lista()
    for numero, linha in enumerate(linhas, start=1):
        texto = linha.strip().lower()
        if texto.startswith(COMENTARIO):
            lida.comentarios.append(linha.strip())
        elif texto:
            expressao, _, forma = texto.partition("\t")
            lida.itens.append({
                "linha": numero, "expressao": expressao.strip(),
                "forma": forma.strip() or juntar(expressao)})
    return lida


def juntar(expressao: str) -> str:
    """Monta a forma única que o pipeline dá à expressão sem forma própria.

    Args:
        expressao: expressão como foi escrita.

    Returns:
        As palavras unidas por ``_``.
    """
    return "_".join(tokenize(expressao))


_LEITORES: dict[str, Callable[[list[str]], Lista]] = {
    STOPWORDS: _ler_stopwords, SINONIMOS: _ler_sinonimos,
    EXPRESSOES: _ler_expressoes,
}


def _normalizar(lista: str, itens: Any) -> list[Item]:
    """Passa os itens do pedido à forma do arquivo, com a posição de cada um."""
    if not isinstance(itens, list) or not all(isinstance(i, dict) for i in itens):
        raise DadosInvalidos("A lista precisa vir em 'itens', um objeto por item.")
    limpos = []
    for posicao, item in enumerate(itens, start=1):
        limpo: Item = {"linha": posicao}
        for campo in CAMPOS[lista]:
            valor = item.get(campo)
            if valor is None:
                valor = ""
            if not isinstance(valor, str):
                raise DadosInvalidos(MSG_LISTA, [montar_problema(
                    f"O campo {campo!r} precisa ser texto.", linha=posicao)])
            limpo[campo] = normalize_text(valor).strip(" ").lower()
        if lista == EXPRESSOES:
            limpo["forma"] = limpo["forma"] or juntar(limpo["expressao"])
        limpos.append(limpo)
    return limpos


def _conferir_item(lista: str, item: Item) -> list[str]:
    """Diz o que há de errado num item, sem olhar os outros."""
    valores = identificar_item(lista, item)
    if any(c in v for v in valores for c in "\n\r\t\0"):
        return ["Há quebra de linha ou tabulação no texto. Escreva numa linha só."]
    # na variante, o sinal não chega à matriz
    if lista != STOPWORDS and any(c in valores[1] for c in FORBIDDEN_FORM_CHARS):
        return ["A forma que fica tem ponto e vírgula. Escolha uma forma só."]
    if any(v.startswith(COMENTARIO) for v in valores):
        return ["O sinal # no começo marca comentário. Tire o sinal."]
    if lista == STOPWORDS:
        if not valores[0]:
            return ["A palavra está vazia. Escreva a palavra ou apague a linha."]
        if " " in valores[0]:
            return ["Há mais de uma palavra na linha. Ponha uma por linha ou use a "
                    "lista de expressões."]
    elif lista == SINONIMOS:
        if not all(valores):
            return ["Preencha a variante e a forma que fica."]
        if valores[0] == valores[1]:
            return ["A palavra aponta para si mesma. Escolha outra forma."]
    elif len(tokenize(valores[0])) < MIN_PALAVRAS:
        return ["A expressão precisa ter pelo menos duas palavras."]
    return []


def _conferir_conjunto(
    lista: str, itens: list[Item], nivel: str | None = None,
) -> list[dict[str, Any]]:
    """Confere os sinônimos entre si: variante com dois destinos e ciclo.

    Args:
        lista: nome da lista. Só ``sinonimos`` tem regra de conjunto.
        itens: itens com ``linha``.
        nivel: com ele, os problemas saem prontos, nesse nível. Sem ele, saem
            como erro e com ``linhas``, os itens envolvidos.

    Returns:
        Os problemas.
    """
    if lista != SINONIMOS:
        return []
    achados: list[tuple[str, list[int]]] = []
    destino: dict[str, Item] = {}
    for item in itens:
        variante = item["variante"]
        outro = destino.setdefault(variante, item)
        if variante and outro["canonico"] != item["canonico"]:
            achados.append((
                f"A palavra {variante!r} aponta para duas formas. Deixe uma só.",
                [item["linha"], outro["linha"]]))
    pares = {v: i["canonico"] for v, i in destino.items() if v}
    for ciclo in find_synonym_cycles(pares):
        achados.append((
            f"Os sinônimos formam ciclo ({' → '.join((*ciclo, ciclo[0]))}). "
            "Escolha a forma que fica e aponte as outras para ela.",
            [destino[forma]["linha"] for forma in ciclo]))
    problemas = []
    for mensagem, linhas in achados:
        problema = montar_problema(mensagem, linha=linhas[0])
        if nivel is None:
            problema["linhas"] = linhas
        else:
            problema["nivel"] = nivel
        problemas.append(problema)
    return problemas


def _escrever(lista: str, comentarios: list[str], itens: list[Item]) -> str:
    """Escreve o arquivo da lista, com os comentários no começo."""
    if lista == SINONIMOS:
        saida = io.StringIO()
        escritor = csv.writer(saida, lineterminator="\n")
        escritor.writerow(CABECALHO_SINONIMOS)
        escritor.writerows((i["variante"], i["canonico"]) for i in itens)
        return saida.getvalue()
    linhas = list(comentarios)
    for item in itens:
        if lista == STOPWORDS:
            linhas.append(item["palavra"])
        elif item["forma"] == juntar(item["expressao"]):
            linhas.append(item["expressao"])
        else:
            linhas.append(f"{item['expressao']}\t{item['forma']}")
    return "".join(f"{linha}\n" for linha in linhas)
