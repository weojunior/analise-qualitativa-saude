"""Contagem de emoções pelo léxico NRC em português, por ocorrência (RN-12).

O léxico vem do syuzhet (``get_sentiment_dictionary("nrc", language =
"portuguese")``), exportado pelo ``r/emotions_reference.R`` para um CSV
``palavra;sentimento``. A contagem fica aqui, em Python, porque a do syuzhet
divide o texto por ``[^A-Za-z']+`` e perde toda palavra acentuada (defeito D1),
e o ``get_nrc_values`` conta cada entrada uma vez por documento.

Regras:

- Léxico: palavra em NFC e em minúsculas, linhas repetidas de (palavra,
  sentimento) fora, entradas com espaço ou hífen fora. Os dois descartes são
  contados, para o console e o ``emotions.json``.
- Texto: o ``tokenize`` do pipeline (RN-01), seguido de NFC.
- Casamento exato: o token casa com a entrada escrita igual, com acento. Não
  há modo sem acento, porque ele funde pares de emoções diferentes do próprio
  léxico (força e forca, babá e baba, ladrão e ladrao).
- Contagem por ocorrência: cada token que casa soma 1 em cada sentimento da
  entrada. ``n_casados`` conta os tokens com pelo menos um sentimento.
- Variantes do Acordo Ortográfico de 1990 (Decreto 6.583/2008): a tabela
  ``variantes_acordo1990.csv``, ao lado deste módulo, dá a grafia brasileira
  vigente das entradas escritas antes do Acordo ou em português lusitano. Em
  ``acrescentar``, a variante recebe os sentimentos da original, e a original
  continua. Em ``substituir`` (grafia lusitana), a original sai, e a variante
  recebe os sentimentos dela, salvo se já está no léxico. Variante que já está
  no léxico não é alterada nem fundida. ``aplicar_variantes`` faz isso depois
  da limpeza e não muda o ``sha256_normalizado``, que identifica a fonte.

As funções são puras, salvo ``ler_lexico`` e ``ler_variantes``, que leem os
arquivos.
"""

from __future__ import annotations

import csv
import hashlib
import re
import unicodedata
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from pathlib import Path

from .errors import EmotionsError
from .tokenize import tokenize

#: Sentimentos do NRC na ordem das colunas de saída (a do syuzhet).
SENTIMENTOS: tuple[str, ...] = (
    "anger", "anticipation", "disgust", "fear", "joy", "sadness", "surprise",
    "trust", "negative", "positive",
)
#: As 8 emoções de Plutchik, sem a valência (negative, positive).
EMOCOES: tuple[str, ...] = SENTIMENTOS[:8]
#: Nome em português de cada sentimento, para as colunas e os gráficos.
NOMES_PT: dict[str, str] = {
    "anger": "raiva", "anticipation": "antecipação", "disgust": "nojo",
    "fear": "medo", "joy": "alegria", "sadness": "tristeza",
    "surprise": "surpresa", "trust": "confiança", "negative": "negativo",
    "positive": "positivo",
}
#: Forma Unicode do léxico e dos tokens no casamento.
FORMA_NORMAL = "NFC"
#: Cabeçalho do CSV exportado pelo R.
CABECALHO_LEXICO: tuple[str, str] = ("palavra", "sentimento")
#: Separador do CSV do léxico.
SEPARADOR = ";"
#: Codificação do CSV do léxico.
CODIFICACAO = "utf-8"
#: Entrada com espaço ou hífen: multipalavra, fora do casamento.
_MULTIPALAVRA_RE = re.compile(r"[\s-]")
#: Posição do sentimento na ordem das colunas, para ordenar os de uma palavra.
_ORDEM = {sentimento: i for i, sentimento in enumerate(SENTIMENTOS)}
#: Tabela versionada das variantes do Acordo Ortográfico de 1990.
TABELA_VARIANTES = Path(__file__).resolve().with_name("variantes_acordo1990.csv")
#: Cabeçalho da tabela de variantes.
CABECALHO_VARIANTES: tuple[str, ...] = (
    "entrada_original", "variante", "tratamento", "regra", "fonte",
)
#: A variante entra no léxico e a original continua.
ACRESCENTAR = "acrescentar"
#: A original (grafia lusitana) sai e a variante fica com os sentimentos dela.
SUBSTITUIR = "substituir"
#: Tratamentos aceitos na tabela de variantes.
TRATAMENTOS: tuple[str, ...] = (ACRESCENTAR, SUBSTITUIR)


@dataclass(frozen=True)
class LexicoNrc:
    """Léxico NRC pronto para o casamento, com os totais da limpeza.

    Attributes:
        sentimentos_por_palavra: palavra (NFC, minúsculas) e os sentimentos
            dela, na ordem de ``SENTIMENTOS``.
        n_linhas: linhas lidas, sem o cabeçalho.
        n_repetidas: linhas que repetem um par (palavra, sentimento) já lido,
            depois do NFC e das minúsculas.
        n_multipalavra: entradas distintas com espaço ou hífen, deixadas fora.
        sha256_normalizado: SHA-256 dos pares únicos ``palavra;sentimento``
            (NFC, minúsculas, multipalavra incluídas), em ordem de bytes, cada
            um terminado em ``\\n``. Não depende da ordem nem das repetidas.
            É sempre o do léxico lido, sem as variantes.
        variante_de: palavra acrescentada por ``aplicar_variantes`` e a
            entrada original de onde vieram os sentimentos dela. Vazio no
            léxico sem variantes.
    """

    sentimentos_por_palavra: Mapping[str, tuple[str, ...]]
    n_linhas: int
    n_repetidas: int
    n_multipalavra: int
    sha256_normalizado: str
    variante_de: Mapping[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class Variante:
    """Uma linha da tabela de variantes do Acordo de 1990.

    Attributes:
        original: entrada do léxico, na grafia anterior ao Acordo ou lusitana.
        variante: grafia brasileira vigente.
        tratamento: ``acrescentar`` ou ``substituir``.
        regra: base do Acordo que fundamenta a variante.
        fonte: onde a forma foi conferida.
    """

    original: str
    variante: str
    tratamento: str
    regra: str
    fonte: str


@dataclass(frozen=True)
class TabelaVariantes:
    """Tabela de variantes lida e validada.

    Attributes:
        variantes: as linhas, na ordem do arquivo.
        nome: nome do arquivo.
        sha256: SHA-256 dos bytes do arquivo.
    """

    variantes: tuple[Variante, ...]
    nome: str
    sha256: str


@dataclass(frozen=True)
class ResumoVariantes:
    """O que ``aplicar_variantes`` fez com cada linha da tabela.

    Cada linha cai em uma só das quatro primeiras contagens.

    Attributes:
        n_linhas: linhas da tabela.
        n_acrescentadas: ``acrescentar`` com a variante nova no léxico.
        n_substituidas: ``substituir`` em que a variante, nova no léxico,
            recebeu os sentimentos da original, que saiu.
        n_ja_presentes: a forma brasileira já estava no léxico e ficou como
            estava. Em ``substituir``, a original saiu mesmo assim.
        n_ausentes: a entrada original não está no léxico.
        n_lusitanas_fora: entradas originais tiradas do léxico pelo
            ``substituir``.
    """

    n_linhas: int
    n_acrescentadas: int
    n_substituidas: int
    n_ja_presentes: int
    n_ausentes: int
    n_lusitanas_fora: int


@dataclass(frozen=True)
class ContagemDocumento:
    """Contagem de um documento.

    Attributes:
        doc_id: identificador do documento.
        contagens: ocorrências por sentimento, com as chaves de
            ``SENTIMENTOS`` na ordem.
        n_tokens: tokens do documento.
        n_casados: tokens com pelo menos um sentimento.
    """

    doc_id: str
    contagens: Mapping[str, int]
    n_tokens: int
    n_casados: int


@dataclass(frozen=True)
class LinhaAuditoria:
    """Um token de um documento e os sentimentos que ele casou.

    Attributes:
        doc_id: identificador do documento.
        posicao: posição do token no documento, a partir de 1.
        token: o token depois do ``tokenize`` e do NFC.
        sentimentos: sentimentos casados, vazio se o token não está no léxico.
        variante_de: entrada original quando o token casou por uma variante
            do Acordo de 1990, vazio nos demais casos.
    """

    doc_id: str
    posicao: int
    token: str
    sentimentos: tuple[str, ...]
    variante_de: str = ""


def normalizar_palavra(palavra: str) -> str:
    """Põe a palavra em NFC e em minúsculas, como no casamento.

    Args:
        palavra: palavra do léxico ou token.

    Returns:
        A palavra normalizada.
    """
    return unicodedata.normalize(FORMA_NORMAL, palavra).lower()


def montar_lexico(linhas: Iterable[tuple[str, str]]) -> LexicoNrc:
    """Limpa as linhas do léxico e monta o mapa de palavra para sentimentos.

    Args:
        linhas: pares (palavra, sentimento) na ordem do arquivo.

    Returns:
        O léxico sem repetidas e sem multipalavra, com os totais da limpeza.

    Raises:
        EmotionsError: se não há linha, se uma palavra é vazia ou se um
            sentimento não é do NRC.
    """
    pares: set[tuple[str, str]] = set()
    n_linhas = 0
    for palavra, sentimento in linhas:
        n_linhas += 1
        par = _normalizar_par(palavra, sentimento, n_linhas)
        pares.add(par)
    if not pares:
        raise EmotionsError("O léxico NRC não tem nenhuma linha.")

    multipalavra = {p for p, _ in pares if _MULTIPALAVRA_RE.search(p)}
    por_palavra: dict[str, list[str]] = {}
    for palavra, sentimento in pares:
        if palavra not in multipalavra:
            por_palavra.setdefault(palavra, []).append(sentimento)
    return LexicoNrc(
        sentimentos_por_palavra={
            palavra: tuple(sorted(sents, key=_ORDEM.__getitem__))
            for palavra, sents in sorted(por_palavra.items())
        },
        n_linhas=n_linhas,
        n_repetidas=n_linhas - len(pares),
        n_multipalavra=len(multipalavra),
        sha256_normalizado=_sha256_pares(pares),
    )


def ler_lexico(caminho: str | Path) -> LexicoNrc:
    """Lê o CSV ``palavra;sentimento`` exportado pelo R e monta o léxico.

    Args:
        caminho: arquivo gravado por ``r/emotions_reference.R``.

    Returns:
        O léxico de ``montar_lexico``.

    Raises:
        EmotionsError: se o arquivo não existe ou não pode ser lido, se o
            cabeçalho não é ``palavra;sentimento``, se uma linha não tem dois
            campos, ou nos casos de ``montar_lexico``.
    """
    arquivo = Path(caminho)
    try:
        texto = arquivo.read_text(encoding=CODIFICACAO)
    except FileNotFoundError as erro:
        raise EmotionsError(
            f"Léxico NRC não encontrado: {arquivo.name}.") from erro
    except (OSError, UnicodeDecodeError) as erro:
        raise EmotionsError(
            f"Não foi possível ler o léxico NRC {arquivo.name}: {erro}") from erro

    leitor = csv.reader(texto.splitlines(), delimiter=SEPARADOR,
                        quoting=csv.QUOTE_NONE)
    cabecalho = next(leitor, None)
    if cabecalho is None or tuple(cabecalho) != CABECALHO_LEXICO:
        raise EmotionsError(
            f"O léxico NRC {arquivo.name} não tem o cabeçalho "
            f"{SEPARADOR.join(CABECALHO_LEXICO)}.")
    return montar_lexico(_pares_do_csv(leitor, arquivo.name))


def ler_variantes(caminho: str | Path = TABELA_VARIANTES) -> TabelaVariantes:
    """Lê e valida a tabela de variantes do Acordo de 1990.

    Args:
        caminho: tabela ``entrada_original;variante;tratamento;regra;fonte``.
            O padrão é a tabela versionada ao lado deste módulo.

    Returns:
        As linhas da tabela, o nome e o SHA-256 dos bytes do arquivo.

    Raises:
        EmotionsError: se o arquivo não existe ou não pode ser lido, ou, com o
            número da linha, se o cabeçalho não é o esperado, se uma linha não
            tem cinco campos, se uma palavra está vazia, fora de NFC ou com
            maiúscula, se a variante repete a original, se o tratamento não é
            ``acrescentar`` nem ``substituir``, se a regra ou a fonte está
            vazia, ou se uma original ou uma variante se repete.
    """
    arquivo = Path(caminho)
    try:
        conteudo = arquivo.read_bytes()
        texto = conteudo.decode(CODIFICACAO)
    except FileNotFoundError as erro:
        raise EmotionsError(
            f"Tabela de variantes não encontrada: {arquivo.name}.") from erro
    except (OSError, UnicodeDecodeError) as erro:
        raise EmotionsError(
            f"Não foi possível ler a tabela de variantes {arquivo.name}: "
            f"{erro}") from erro

    leitor = csv.reader(texto.splitlines(), delimiter=SEPARADOR,
                        quoting=csv.QUOTE_NONE)
    cabecalho = next(leitor, None)
    if cabecalho is None or tuple(cabecalho) != CABECALHO_VARIANTES:
        raise EmotionsError(
            f"A linha 1 da tabela de variantes {arquivo.name} não é o "
            f"cabeçalho {SEPARADOR.join(CABECALHO_VARIANTES)}.")
    return TabelaVariantes(
        variantes=tuple(_variantes_do_csv(leitor, arquivo.name)),
        nome=arquivo.name,
        sha256=hashlib.sha256(conteudo).hexdigest(),
    )


def aplicar_variantes(
    lexico: LexicoNrc, tabela: TabelaVariantes,
) -> tuple[LexicoNrc, ResumoVariantes]:
    """Acrescenta ao léxico as grafias do Acordo de 1990 da tabela.

    A presença da original e da variante é conferida no léxico recebido, antes
    de qualquer linha da tabela ser aplicada.

    Args:
        lexico: léxico de ``montar_lexico`` ou ``ler_lexico``.
        tabela: tabela de ``ler_variantes``.

    Returns:
        O léxico de casamento com as variantes, com os mesmos totais da
        limpeza e o mesmo ``sha256_normalizado``, e o resumo do que cada linha
        fez.
    """
    origem = lexico.sentimentos_por_palavra
    por_palavra = dict(origem)
    variante_de = dict(lexico.variante_de)
    contagem = dict.fromkeys(
        ("acrescentadas", "substituidas", "ja_presentes", "ausentes",
         "lusitanas_fora"), 0)
    for linha in tabela.variantes:
        if linha.original not in origem:
            contagem["ausentes"] += 1
            continue
        if linha.tratamento == SUBSTITUIR:
            del por_palavra[linha.original]
            contagem["lusitanas_fora"] += 1
        if linha.variante in origem:
            contagem["ja_presentes"] += 1
            continue
        por_palavra[linha.variante] = origem[linha.original]
        variante_de[linha.variante] = linha.original
        chave = ("acrescentadas" if linha.tratamento == ACRESCENTAR
                 else "substituidas")
        contagem[chave] += 1
    com_variantes = replace(
        lexico,
        sentimentos_por_palavra=dict(sorted(por_palavra.items())),
        variante_de=dict(sorted(variante_de.items())),
    )
    resumo = ResumoVariantes(
        n_linhas=len(tabela.variantes),
        **{f"n_{nome}": valor for nome, valor in contagem.items()},
    )
    return com_variantes, resumo


def contar_documento(
    doc_id: str, texto: str, lexico: LexicoNrc,
) -> tuple[ContagemDocumento, list[LinhaAuditoria]]:
    """Conta as ocorrências de cada sentimento num documento.

    Args:
        doc_id: identificador do documento.
        texto: texto bruto, que passa pelo ``tokenize`` do pipeline.
        lexico: léxico de ``montar_lexico`` ou ``ler_lexico``.

    Returns:
        A contagem do documento e uma linha de auditoria por token.
    """
    contagens = dict.fromkeys(SENTIMENTOS, 0)
    auditoria: list[LinhaAuditoria] = []
    n_casados = 0
    tokens = [unicodedata.normalize(FORMA_NORMAL, t) for t in tokenize(texto)]
    for posicao, token in enumerate(tokens, start=1):
        sentimentos = lexico.sentimentos_por_palavra.get(token, ())
        if sentimentos:
            n_casados += 1
        for sentimento in sentimentos:
            contagens[sentimento] += 1
        auditoria.append(LinhaAuditoria(
            doc_id, posicao, token, sentimentos,
            lexico.variante_de.get(token, "")))
    contagem = ContagemDocumento(doc_id, contagens, len(tokens), n_casados)
    return contagem, auditoria


def contar_documentos(
    documentos: Iterable[tuple[str, str]], lexico: LexicoNrc,
) -> tuple[list[ContagemDocumento], list[LinhaAuditoria]]:
    """Conta os sentimentos de cada documento, na ordem recebida.

    Args:
        documentos: pares (doc_id, texto).
        lexico: léxico de ``montar_lexico`` ou ``ler_lexico``.

    Returns:
        As contagens, uma por documento, e as linhas de auditoria de todos os
        documentos, em sequência.
    """
    contagens: list[ContagemDocumento] = []
    auditoria: list[LinhaAuditoria] = []
    for doc_id, texto in documentos:
        contagem, linhas = contar_documento(doc_id, texto, lexico)
        contagens.append(contagem)
        auditoria.extend(linhas)
    return contagens, auditoria


def _normalizar_par(palavra: str, sentimento: str, linha: int) -> tuple[str, str]:
    """Normaliza um par do léxico e confere palavra e sentimento.

    Raises:
        EmotionsError: se a palavra é vazia ou o sentimento não é do NRC.
    """
    palavra = normalizar_palavra(palavra.strip())
    sentimento = sentimento.strip().lower()
    if not palavra:
        raise EmotionsError(f"Palavra vazia na linha {linha} do léxico NRC.")
    if sentimento not in _ORDEM:
        raise EmotionsError(
            f"Sentimento desconhecido na linha {linha} do léxico NRC: "
            f"{sentimento!r}.")
    return palavra, sentimento


def _pares_do_csv(
    leitor: Iterable[Sequence[str]], nome: str,
) -> Iterable[tuple[str, str]]:
    """Devolve os pares das linhas do CSV, depois do cabeçalho.

    Raises:
        EmotionsError: se uma linha não tem exatamente dois campos.
    """
    for numero, campos in enumerate(leitor, start=2):
        if len(campos) != len(CABECALHO_LEXICO):
            raise EmotionsError(
                f"A linha {numero} do léxico NRC {nome} não tem dois campos.")
        yield campos[0], campos[1]


def _variantes_do_csv(
    leitor: Iterable[Sequence[str]], nome: str,
) -> Iterable[Variante]:
    """Valida e devolve as linhas da tabela de variantes, depois do cabeçalho.

    Raises:
        EmotionsError: com o número da linha, nos casos de ``ler_variantes``.
    """
    originais: set[str] = set()
    variantes: set[str] = set()
    for numero, campos in enumerate(leitor, start=2):
        onde = f"Na linha {numero} da tabela de variantes {nome}"
        if len(campos) != len(CABECALHO_VARIANTES):
            raise EmotionsError(
                f"{onde}, há {len(campos)} campos em vez de "
                f"{len(CABECALHO_VARIANTES)}.")
        linha = Variante(*campos)
        for palavra in (linha.original, linha.variante):
            if not palavra or palavra != normalizar_palavra(palavra.strip()):
                raise EmotionsError(
                    f"{onde}, a palavra {palavra!r} não está em NFC e em "
                    "minúsculas, sem espaço nas pontas.")
        if linha.variante == linha.original:
            raise EmotionsError(f"{onde}, a variante repete a original.")
        if linha.tratamento not in TRATAMENTOS:
            raise EmotionsError(
                f"{onde}, o tratamento {linha.tratamento!r} não é "
                f"{' nem '.join(TRATAMENTOS)}.")
        if not linha.regra.strip() or not linha.fonte.strip():
            raise EmotionsError(f"{onde}, a regra ou a fonte está vazia.")
        if linha.original in originais or linha.variante in variantes:
            raise EmotionsError(
                f"{onde}, a original ou a variante já apareceu antes.")
        originais.add(linha.original)
        variantes.add(linha.variante)
        yield linha


def _sha256_pares(pares: Iterable[tuple[str, str]]) -> str:
    """SHA-256 dos pares únicos em ordem de bytes, um por linha."""
    linhas = sorted(f"{p}{SEPARADOR}{s}".encode(CODIFICACAO) for p, s in pares)
    return hashlib.sha256(b"".join(linha + b"\n" for linha in linhas)).hexdigest()
