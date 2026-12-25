"""Documentos e variáveis do corpus: leitura, problemas e o ``metadata.csv``.

A lista segue as regras do importador (``labiialex_pipeline.corpus``): só o
primeiro nível da pasta, sem arquivo oculto nem trava do Word. O conteúdo dos
documentos nunca é lido aqui.
"""

from __future__ import annotations

import csv
import io
import unicodedata
from collections import defaultdict
from collections.abc import Iterable
from pathlib import Path
from typing import TYPE_CHECKING, Any

from labiialex_pipeline.corpus import RESERVED_VARIABLES, _achar_documento
from labiialex_pipeline.errors import PipelineError
from labiialex_pipeline.readers import (
    ARCHIVE_SUFFIXES,
    SINGLE_DOC_SUFFIXES,
    SPREADSHEET_SUFFIXES,
    decode_text,
    is_metadata_file,
    is_system_file,
    recusar_excel_antigo,
)

from . import nuvem
from .arquivos import copiar_para_seguranca, gravar_atomico
from .erros import CorpusAusente, DadosInvalidos

if TYPE_CHECKING:
    from .estudos import Estudo

FORMATOS = SINGLE_DOC_SUFFIXES + SPREADSHEET_SUFFIXES + ARCHIVE_SUFFIXES
NOME_METADATA = "metadata.csv"
COLUNA_DO_ARQUIVO = "file"
SEPARADORES = (",", ";")
#: Colunas que a preparação e a CHD gravam ao lado das variáveis.
COLUNAS_RESERVADAS = frozenset(RESERVED_VARIABLES)
PROIBIDOS_NA_CELULA = ("\n", "\r", "\0")
#: A linha 1 do arquivo é o cabeçalho.
PRIMEIRA_LINHA = 2

MSG_CORPUS_SUMIU = (
    "A pasta do corpus não existe mais em {pasta}. Devolva a pasta ao lugar ou abra "
    "o estudo de novo."
)
MSG_METADATA_ILEGIVEL = (
    "O metadata.csv está danificado e não pode ser lido. Abra na planilha e salve "
    "de novo como CSV em UTF-8."
)

MSG_LIDO_COMO_VAZIO = (
    "Na variável {coluna!r}, as análises leem {textos} como sem valor, e os trechos "
    "desses documentos ficam fora das comparações. Se for um grupo, escreva por "
    "extenso, como 'não se aplica'."
)

NIVEL_ERRO = "erro"
NIVEL_AVISO = "aviso"
MSG_TABELA = "A tabela de variáveis tem problemas e não foi gravada. Corrija e salve."


def montar_problema(
    mensagem: str, nivel: str = NIVEL_ERRO, linha: int | None = None,
) -> dict[str, Any]:
    """Monta um problema no formato da API.

    Args:
        mensagem: o que houve e o que fazer.
        nivel: ``erro`` ou ``aviso``.
        linha: linha do arquivo, quando o problema é de uma linha.

    Returns:
        ``linha``, ``nivel`` e ``mensagem``.
    """
    return {"linha": linha, "nivel": nivel, "mensagem": mensagem}


def listar_documentos(pasta: Path) -> list[Path]:
    """Lista os documentos que o importador vai ler.

    Args:
        pasta: pasta do corpus.

    Returns:
        Os arquivos do primeiro nível em formato aceito, por nome.
    """
    return [p for p in _visiveis(pasta)
            if not is_metadata_file(p.name) and p.suffix.lower() in FORMATOS]


def conferir_pasta(pasta: Path) -> None:
    """Confere se a pasta do corpus está no lugar.

    Args:
        pasta: pasta do corpus.

    Raises:
        CorpusAusente: se ela não existe mais.
    """
    if not pasta.is_dir():
        raise CorpusAusente(MSG_CORPUS_SUMIU.format(pasta=pasta))


def descrever(pasta: Path) -> dict[str, Any]:
    """Descreve o corpus para a tela: documentos, variáveis e problemas.

    Args:
        pasta: pasta do corpus.

    Returns:
        ``pasta``, ``documentos``, ``metadata`` e ``problemas``.

    Raises:
        CorpusAusente: se a pasta não existe.
    """
    conferir_pasta(pasta)
    documentos = listar_documentos(pasta)
    metadata, do_metadata = _descrever_metadata(pasta, documentos)
    return {
        "pasta": str(pasta),
        "documentos": [
            {"nome": p.name, "formato": p.suffix.lower().lstrip("."),
             "tamanho": p.stat().st_size}
            for p in documentos
        ],
        "metadata": metadata,
        "problemas": _problemas_dos_arquivos(pasta, documentos) + do_metadata,
    }


def ler_metadata(pasta: Path) -> tuple[list[str], list[list[str]]]:
    """Lê o ``metadata.csv`` com as regras do importador.

    Args:
        pasta: pasta do corpus.

    Returns:
        As colunas e as linhas, todas com o mesmo número de células. Sem o
        arquivo, duas listas vazias.

    Raises:
        DadosInvalidos: se o arquivo não tem a coluna ``file``.
        CorpusImportError: se a codificação não pode ser lida.
    """
    caminho = pasta / NOME_METADATA
    if not caminho.is_file():
        return [], []
    texto = decode_text(caminho.read_bytes(), caminho.name)
    linhas = list(csv.reader(texto.splitlines(), delimiter=_separador(texto)))
    inicio = next((i for i, linha in enumerate(linhas)
                   if any(_e_coluna_do_arquivo(c) for c in linha)), None)
    if inicio is None:
        raise DadosInvalidos(
            "O metadata.csv não tem a coluna 'file' com o nome dos arquivos. "
            "Inclua a coluna e salve de novo."
        )
    colunas = [c.strip() for c in linhas[inicio]]
    largura = len(colunas)
    corpo = [
        [c.strip() for c in (*linha, *[""] * largura)[:largura]]
        for linha in linhas[inicio + 1:] if any(c.strip() for c in linha)
    ]
    return colunas, corpo


def gravar_metadata(
    estudo: Estudo, colunas: list[str], linhas: list[list[str]],
) -> list[dict[str, Any]]:
    """Grava o ``metadata.csv``, com cópia da versão anterior.

    Args:
        estudo: estudo aberto.
        colunas: nomes das colunas, com ``file``.
        linhas: uma linha por documento, com uma célula por coluna.

    Returns:
        Os avisos da tabela gravada (arquivo fora do corpus, documento sem
        linha).

    Raises:
        DadosInvalidos: se a tabela não pode ser gravada, com os problemas.
    """
    colunas = [str(c).strip() for c in colunas]
    linhas = [["" if c is None else str(c).strip() for c in linha] for linha in linhas]
    documentos = listar_documentos(estudo.corpus)
    problemas = _conferir_tabela(colunas, linhas, documentos)
    if any(p["nivel"] == NIVEL_ERRO for p in problemas):
        raise DadosInvalidos(MSG_TABELA, problemas)
    linhas = _usar_nomes_do_disco(colunas, linhas, documentos)
    texto = _escrever_csv([colunas, *linhas])
    destino = estudo.corpus / NOME_METADATA
    copiar_para_seguranca(destino, estudo.copias)
    gravar_atomico(destino, texto)
    return problemas + _comparar_com_o_corpus(colunas, linhas, documentos)


def _visiveis(pasta: Path) -> list[Path]:
    """Arquivos do primeiro nível, fora os do sistema, por nome."""
    return sorted(p for p in pasta.iterdir()
                  if p.is_file() and not is_system_file(p.name))


def _nfc(texto: str) -> str:
    """Forma única para comparar nomes digitados com os do disco."""
    return unicodedata.normalize("NFC", texto)


def _e_coluna_do_arquivo(nome: str) -> bool:
    """Diz se a coluna é a do nome do arquivo."""
    return nome.strip().lower() == COLUNA_DO_ARQUIVO


def _separador(texto: str) -> str:
    """Separador que o importador usaria para este texto."""
    return ";" if texto.count(";") >= texto.count(",") else ","


def _problemas_dos_arquivos(
    pasta: Path, documentos: list[Path],
) -> list[dict[str, Any]]:
    """Aponta corpus vazio, formato não lido, arquivo vazio e nome repetido."""
    problemas = []
    if not documentos:
        problemas.append(montar_problema(
            "Nenhum documento no corpus. Copie os arquivos (.txt, .docx, .pdf, "
            ".odt, .md, .csv ou .xlsx) para a pasta."))
    if aviso := nuvem.descrever(pasta):
        problemas.append(montar_problema(aviso, NIVEL_AVISO))
    nomes = {p.name for p in documentos}
    for p in _visiveis(pasta):
        try:
            recusar_excel_antigo(p.name)
        except PipelineError as erro:
            problemas.append(montar_problema(str(erro)))
            continue
        if p.name not in nomes and not is_metadata_file(p.name):
            problemas.append(montar_problema(
                f"{p.name} está num formato que o AQS não lê e fica de fora. "
                "Converta para .docx ou .txt.", NIVEL_AVISO))
    bases = defaultdict(list)
    for p in documentos:
        bases[p.stem].append(p.name)
        if p.stat().st_size == 0:
            problemas.append(montar_problema(f"{p.name} está vazio.", NIVEL_AVISO))
        if ";" in p.name:
            problemas.append(montar_problema(
                f"{p.name} tem ponto e vírgula no nome. Renomeie o arquivo."))
    problemas += [
        montar_problema(
            f"Arquivos com o mesmo nome base: {', '.join(repetidos)}. O nome "
            "identifica o documento, então renomeie um deles.")
        for repetidos in bases.values() if len(repetidos) > 1
    ]
    return problemas


def _descrever_metadata(
    pasta: Path, documentos: list[Path],
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Lê o ``metadata.csv`` para a tela, com os problemas dele."""
    existe = (pasta / NOME_METADATA).is_file()
    vazio = {"existe": existe, "colunas": [], "linhas": []}
    if not existe:
        return vazio, []
    try:
        colunas, linhas = ler_metadata(pasta)
    except PipelineError as erro:
        return vazio, [montar_problema(str(erro))]
    except csv.Error:
        return vazio, [montar_problema(MSG_METADATA_ILEGIVEL)]
    problemas = _conferir_tabela(colunas, linhas, documentos)
    problemas += _comparar_com_o_corpus(colunas, linhas, documentos)
    return {"existe": True, "colunas": colunas, "linhas": linhas}, problemas


def _achar_no_corpus(nome: str, documentos: list[Path]) -> str | None:
    """Documento que a preparação liga a uma linha da tabela, ou None.

    A regra é a do importador: sem diferença de caixa e com a extensão
    opcional. Planilha não entra, porque traz as próprias variáveis.
    """
    return _achar_documento(nome, [
        p.name for p in documentos if p.suffix.lower() in SINGLE_DOC_SUFFIXES])


def _posicao_do_arquivo(colunas: list[str]) -> int | None:
    """Posição da coluna ``file``, ou None."""
    return next((i for i, c in enumerate(colunas) if _e_coluna_do_arquivo(c)), None)


def _conferir_colunas(colunas: list[str]) -> list[dict[str, Any]]:
    """Confere o cabeçalho da tabela de variáveis."""
    mensagens, avisos = [], []
    if _posicao_do_arquivo(colunas) is None:
        mensagens.append("Falta a coluna 'file', com o nome de cada arquivo.")
    vistas: dict[str, str] = {}
    for i, nome in enumerate(colunas):
        if not nome:
            mensagens.append("Há uma coluna sem nome.")
        elif nome in colunas[:i]:
            mensagens.append(f"A coluna {nome!r} se repete.")
        elif nome in COLUNAS_RESERVADAS:
            mensagens.append(
                f"O nome {nome!r} é usado pelo AQS. Troque o nome da variável.")
        elif (outra := vistas.setdefault(nome.casefold(), nome)) != nome:
            avisos.append(
                f"As variáveis {outra!r} e {nome!r} só diferem na letra maiúscula, "
                "e o AQS trata as duas como diferentes. Se for a mesma, deixe uma.")
    return [montar_problema(m, linha=1) for m in mensagens] + [
        montar_problema(m, NIVEL_AVISO, 1) for m in avisos]


def _conferir_tabela(
    colunas: list[str], linhas: list[list[str]], documentos: list[Path],
) -> list[dict[str, Any]]:
    """Confere o cabeçalho e cada linha da tabela de variáveis."""
    problemas = _conferir_colunas(colunas)
    posicao = _posicao_do_arquivo(colunas)
    vistos: dict[str, tuple[int, list[str]]] = {}
    for numero, linha in enumerate(linhas, start=PRIMEIRA_LINHA):
        if len(linha) != len(colunas):
            problemas.append(montar_problema(
                f"A linha tem {len(linha)} células e a tabela tem {len(colunas)} "
                "colunas.", linha=numero))
            continue
        if any(p in c for c in (*linha, *colunas) for p in PROIBIDOS_NA_CELULA):
            problemas.append(montar_problema(
                "Há quebra de linha ou caractere invisível dentro de uma célula. "
                "Escreva de novo, numa linha só.",
                linha=numero))
        if posicao is None:
            continue
        nome = linha[posicao]
        if not nome:
            problemas.append(montar_problema(
                "Falta o nome do arquivo na coluna 'file'.", linha=numero))
            continue
        chave = _achar_no_corpus(nome, documentos) or _nfc(nome).casefold()
        valores = [c for i, c in enumerate(linha) if i != posicao]
        primeira, iguais = vistos.setdefault(chave, (numero, valores))
        if primeira != numero:
            repetida = f"O arquivo {nome} já está na linha {primeira}"
            problemas.append(montar_problema(
                f"{repetida}, com os mesmos valores. A segunda linha não muda nada."
                if iguais == valores else
                f"{repetida}, com valores diferentes. Deixe uma linha por arquivo.",
                NIVEL_AVISO if iguais == valores else NIVEL_ERRO, numero))
    return problemas


def _comparar_com_o_corpus(
    colunas: list[str], linhas: list[list[str]], documentos: list[Path],
) -> list[dict[str, Any]]:
    """Aponta linha sem documento e documento sem linha."""
    posicao = _posicao_do_arquivo(colunas)
    if posicao is None:
        return []
    # a linha pode ser de um documento de dentro do .zip, que não é aberto aqui
    ha_zip = any(p.suffix.lower() in ARCHIVE_SUFFIXES for p in documentos)
    achados = [
        _achar_no_corpus(linha[posicao], documentos) if len(linha) > posicao else None
        for linha in linhas]
    problemas = [
        montar_problema(
            f"O arquivo {linha[posicao]} está na tabela e não está no corpus. "
            "Corrija o nome ou apague a linha.", NIVEL_AVISO, numero)
        for numero, (linha, achado) in enumerate(
            zip(linhas, achados), start=PRIMEIRA_LINHA)
        if achado is None and len(linha) > posicao and linha[posicao]
        and not ha_zip
    ]
    # planilha traz as próprias variáveis e não usa o metadata.csv
    problemas += [
        montar_problema(
            f"{p.name} está sem linha na tabela de variáveis.", NIVEL_AVISO)
        for p in documentos
        if p.suffix.lower() in SINGLE_DOC_SUFFIXES and p.name not in achados
    ]
    return problemas + _avisar_dos_vazios(colunas, linhas)


def achar_lidos_como_vazios(valores: Iterable[str]) -> list[str]:
    """Acha os textos que as análises leem como falta de valor.

    Args:
        valores: valores de uma variável.

    Returns:
        Os textos, sem repetir, em ordem alfabética. Célula vazia não entra.
    """
    textos = sorted({v.strip() for v in valores} - {""})
    if not textos:
        return []
    # importado aqui porque atrasaria a abertura da interface
    import pandas as pd

    # lido como o pipeline lê o uce_meta.csv, para valer a mesma regra
    entrada = io.StringIO()
    csv.writer(entrada, delimiter=";").writerows([["v"], *([t] for t in textos)])
    entrada.seek(0)
    lidos = pd.read_csv(entrada, sep=";", dtype=str)["v"]
    return [texto for texto, vazio in zip(textos, lidos.isna()) if vazio]


def _avisar_dos_vazios(
    colunas: list[str], linhas: list[list[str]],
) -> list[dict[str, Any]]:
    """Avisa, por variável, do texto que vai contar como sem valor."""
    problemas = []
    for i, coluna in enumerate(colunas):
        if _e_coluna_do_arquivo(coluna):
            continue
        if textos := achar_lidos_como_vazios(
                linha[i] for linha in linhas if len(linha) > i):
            problemas.append(montar_problema(
                MSG_LIDO_COMO_VAZIO.format(coluna=coluna, textos=", ".join(textos)),
                NIVEL_AVISO))
    return problemas


def _usar_nomes_do_disco(
    colunas: list[str], linhas: list[list[str]], documentos: list[Path],
) -> list[list[str]]:
    """Troca o nome digitado pelo do disco, para a tabela dizer o arquivo certo."""
    posicao = _posicao_do_arquivo(colunas)
    return [
        [_achar_no_corpus(c, documentos) or c if i == posicao else c
         for i, c in enumerate(linha)]
        for linha in linhas
    ]


def _escrever_csv(linhas: list[list[str]]) -> str:
    """Escreve a tabela com um separador que o importador reconhece."""
    for separador in SEPARADORES:
        saida = io.StringIO()
        csv.writer(saida, delimiter=separador, lineterminator="\n").writerows(linhas)
        texto = saida.getvalue()
        if _separador(texto) == separador:
            return texto
    raise DadosInvalidos(
        "As células têm vírgulas e pontos e vírgulas demais para o arquivo CSV. "
        "Tire a pontuação dos valores.",
        [montar_problema("Vírgulas e pontos e vírgulas nas células.")],
    )
