"""Explorador interativo em HTML local estático, a partir das saídas gravadas.

Definição própria do projeto, a partir da ideia do explorador interativo do
labiia_lex 1.20.1 (``src/interactive_explorer.py``), sem o ``vis-network``,
sem a janela do ``pywebview`` e sem os textos das unidades. O HTML é um
arquivo só, com CSS, JS e dados embutidos, e abre por duplo clique, sem
servidor e sem rede.

Lê só o que as etapas gravaram, sem reler o corpus, o dicionário nem o R:

- similitude: ``simi/simi_nodes.csv``, ``simi/simi_edges.csv`` e
  ``simi/simi_graph.gexf`` (posições do layout do PNG), mais o
  ``simi/simi_centralidades.csv`` quando existe (RN-23);
- CHD: ``chd/rotulos_classes.csv`` (RN-26) e ``chd/characteristic_terms.csv``;
- LDA: ``lda/lda_topics_py.csv``.

Cada número embutido é o valor da célula de origem convertido por ``int`` ou
``float``, sem arredondar, para que o JSON lido de volta do HTML seja igual,
número a número, aos CSV e ao GEXF. Painel cuja etapa não gravou os arquivos
fica fora, com aviso. Nenhum texto de UCE entra no HTML.
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
import math
import xml.etree.ElementTree as ET
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from . import cores, situacao_etapas
from .errors import ExploradorError

#: Codificação de todos os arquivos lidos e gravados.
CODIFICACAO = "utf-8"
#: Separador dos CSV do pipeline.
SEPARADOR = ";"
#: Modelo do HTML, com CSS e JS próprios, e o marcador trocado pelo JSON.
CAMINHO_DO_MODELO = Path(__file__).resolve().parent / "explorador_modelo.html"
MARCADOR_DOS_DADOS = "@@DADOS_DO_EXPLORADOR@@"
#: Abertura da tag que guarda o JSON no HTML.
ABERTURA_DOS_DADOS = '<script type="application/json" id="dados-do-explorador">'
FECHAMENTO_DOS_DADOS = "</script>"
#: Caracteres trocados por ``\\uXXXX`` no JSON embutido. Só aparecem dentro de
#: cadeias do JSON, onde o escape vale o mesmo caractere.
ESCAPES_DO_JSON: dict[str, str] = {
    "<": "\\u003c", ">": "\\u003e", "&": "\\u0026",
    " ": "\\u2028", " ": "\\u2029",
}
#: Sinais do ``characteristic_terms.csv``.
SINAIS = frozenset({"+", "-"})
#: Claridade L* que se vê tanto no fundo claro quanto no escuro.
CLARIDADE_DO_SINAL = 60.0

#: Arquivos de cada painel, relativos à pasta preparada.
SIMI_NOS = "simi/simi_nodes.csv"
SIMI_ARESTAS = "simi/simi_edges.csv"
SIMI_GEXF = "simi/simi_graph.gexf"
SIMI_CENTRALIDADES = "simi/simi_centralidades.csv"
CHD_ROTULOS = "chd/rotulos_classes.csv"
CHD_TERMOS = "chd/characteristic_terms.csv"
LDA_TOPICOS = "lda/lda_topics_py.csv"
EXIGIDOS: dict[str, tuple[str, ...]] = {
    "similitude": (SIMI_NOS, SIMI_ARESTAS, SIMI_GEXF),
    "chd": (CHD_ROTULOS, CHD_TERMOS),
    "lda": (LDA_TOPICOS,),
}
#: Nome de cada painel nos avisos.
NOME_DO_PAINEL: dict[str, str] = {
    "similitude": "similitude",
    "chd": "classes da CHD",
    "lda": "tópicos da LDA",
}
#: Etapa que grava os arquivos de cada painel.
ETAPA_DO_PAINEL: dict[str, str] = {"similitude": "simi", "chd": "chd", "lda": "lda"}
#: Métricas do ``simi_centralidades.csv``.
CENTRALIDADES = ("grau", "forca", "intermediacao", "proximidade", "autovetor")
#: Elementos do GEXF, sem o espaço de nomes.
TAG_DO_NO = "node"
TAG_DA_POSICAO = "position"

MSG_PAINEL_OMITIDO = (
    "painel de {painel} omitido: falta o {arquivo} (etapa não rodada nesta "
    "pasta)"
)
MSG_PAINEL_DESATUALIZADO = "painel de {painel} omitido: {descricao}"
MSG_SEM_CENTRALIDADES = (
    "similitude sem centralidades: falta o {arquivo}; o tamanho dos nós só "
    "pode seguir a frequência"
)
MSG_NENHUMA_ETAPA = (
    "nenhuma etapa gravou o que o explorador lê em {pasta} (similitude, CHD ou "
    "LDA); rode antes o run_all.py ou um dos run_simi.py, run_chd.py e "
    "run_lda.py"
)
MSG_NENHUMA_ATUAL = (
    "nenhuma etapa que o explorador lê em {pasta} é da preparação atual. {avisos}"
)


@dataclass(frozen=True)
class _Coluna:
    """Coluna lida de um CSV: nome, conversor e se aceita célula vazia."""

    nome: str
    converter: Callable[[str], Any]
    anulavel: bool = False


def _texto(valor: str) -> str:
    """Devolve a célula como está (forma, rótulo ou sinal)."""
    return valor


def _inteiro(valor: str) -> int:
    """Converte a célula em inteiro, sem aceitar casa decimal."""
    return int(valor)


def _real(valor: str) -> float:
    """Converte a célula em float finito."""
    numero = float(valor)
    if not math.isfinite(numero):
        raise ValueError("não finito")
    return numero


def _sinal(valor: str) -> str:
    """Confere o sinal ``+`` ou ``-`` do qui-quadrado."""
    if valor not in SINAIS:
        raise ValueError("sinal")
    return valor


COLUNAS_NOS = (_Coluna("forma", _texto), _Coluna("frequencia", _inteiro),
               _Coluna("comunidade", _inteiro, anulavel=True))
COLUNAS_ARESTAS = (_Coluna("forma_i", _texto), _Coluna("forma_j", _texto),
                   _Coluna("peso", _real), _Coluna("coocorrencia", _inteiro))
COLUNAS_CENTRALIDADES = (
    _Coluna("forma", _texto), _Coluna("grau", _inteiro, anulavel=True),
    *(_Coluna(nome, _real, anulavel=True) for nome in CENTRALIDADES[1:]))
COLUNAS_ROTULOS = (_Coluna("classe", _inteiro), _Coluna("n_uce", _inteiro),
                   _Coluna("rotulo", _texto, anulavel=True))
COLUNAS_TERMOS_CHD = (
    _Coluna("classe", _inteiro), _Coluna("forma", _texto), _Coluna("qui2", _real),
    _Coluna("sinal", _sinal), _Coluna("n_classe", _inteiro),
    _Coluna("n_total", _inteiro))
COLUNAS_TOPICOS = (_Coluna("topico", _inteiro), _Coluna("rank", _inteiro),
                   _Coluna("forma", _texto), _Coluna("peso", _real))


def montar_dados(pasta: str | Path) -> dict[str, Any]:
    """Lê as saídas das etapas e monta os dados do explorador.

    Args:
        pasta: pasta preparada, com as pastas das etapas.

    Returns:
        Dicionário com ``similitude``, ``chd`` e ``lda`` (None quando o painel
        fica fora), ``avisos`` (painéis omitidos, por falta de arquivo ou por
        serem de outra preparação, e centralidades ausentes) e
        ``fontes`` (SHA-256 de cada arquivo lido, pelo caminho relativo).

    Raises:
        ExploradorError: nenhuma etapa da preparação atual, ou arquivo de um painel fora
            do UTF-8, com cabeçalho, célula ou GEXF inválido, ou com formas que
            não batem entre os arquivos.
    """
    pasta = Path(pasta)
    avisos: list[str] = []
    fontes: dict[str, str] = {}
    situacoes = situacao_etapas.situar_etapas(pasta)
    presentes = {painel: _arquivos_presentes(pasta, painel, avisos)
                 for painel in EXIGIDOS}
    havia_arquivos = any(presentes.values())
    presentes = {painel: presente and _e_atual(situacoes, painel, avisos)
                 for painel, presente in presentes.items()}
    if havia_arquivos and not any(presentes.values()):
        raise ExploradorError(MSG_NENHUMA_ATUAL.format(
            pasta=pasta, avisos=" ".join(avisos)))
    if not any(presentes.values()):
        raise ExploradorError(MSG_NENHUMA_ETAPA.format(pasta=pasta))
    leitores = {"similitude": _montar_similitude, "chd": _montar_chd,
                "lda": _montar_lda}
    dados: dict[str, Any] = {}
    for painel, leitor in leitores.items():
        dados[painel] = (leitor(pasta, fontes, avisos) if presentes[painel]
                         else None)
    dados["avisos"] = avisos
    dados["fontes"] = fontes
    if (escolha := cores.escolha()) != cores.ORIGINAL:
        dados["cores"] = _montar_cores(escolha)
    return dados


def _montar_cores(escolha: cores.Escolha) -> dict[str, list[str]]:
    """Cores das comunidades e, por tema, as das barras de sinal + e -.

    A barra não tem contorno, então a cor clara escurece no tema claro, e a
    escura clareia no escuro.
    """
    sinais = [(cor, cores.medir_claridade(cor))
              for cor in (escolha.acima, escolha.abaixo)]
    return {
        "classes": list(escolha.classes),
        "claro": [cor if claridade <= CLARIDADE_DO_SINAL
                  else cores.fazer_tom(cor, CLARIDADE_DO_SINAL)
                  for cor, claridade in sinais],
        "escuro": [cor if claridade >= CLARIDADE_DO_SINAL
                   else cores.fazer_tom(cor, CLARIDADE_DO_SINAL)
                   for cor, claridade in sinais],
    }


def _arquivos_presentes(pasta: Path, painel: str, avisos: list[str]) -> bool:
    """Diz se todos os arquivos exigidos de um painel existem.

    Args:
        pasta: pasta preparada.
        painel: chave de ``EXIGIDOS``.
        avisos: lista que recebe o aviso do primeiro arquivo ausente.

    Returns:
        True quando o painel pode ser montado.
    """
    for relativo in EXIGIDOS[painel]:
        if not (pasta / relativo).is_file():
            avisos.append(MSG_PAINEL_OMITIDO.format(
                painel=NOME_DO_PAINEL[painel], arquivo=relativo))
            return False
    return True


def _e_atual(
    situacoes: list[situacao_etapas.SituacaoEtapa], painel: str, avisos: list[str],
) -> bool:
    """Diz se a etapa do painel é da preparação atual, ou se não deu para conferir.

    Args:
        situacoes: lista de ``situacao_etapas.situar_etapas``.
        painel: chave de ``EXIGIDOS``.
        avisos: lista que recebe o motivo quando a etapa fica de fora.

    Returns:
        False quando a etapa é de outra preparação ou não terminou.
    """
    situacao = situacao_etapas.procurar(situacoes, ETAPA_DO_PAINEL[painel])
    if situacao is None or situacao.situacao not in situacao_etapas.FORA_DO_RELATORIO:
        return True
    avisos.append(MSG_PAINEL_DESATUALIZADO.format(
        painel=NOME_DO_PAINEL[painel],
        descricao=situacao_etapas.descrever(situacao)))
    return False


def _montar_similitude(
    pasta: Path, fontes: dict[str, str], avisos: list[str],
) -> dict[str, Any]:
    """Nós com posição e centralidades, e ligações da similitude.

    Args:
        pasta: pasta preparada.
        fontes: recebe o SHA-256 dos arquivos lidos.
        avisos: recebe o aviso das centralidades ausentes.

    Returns:
        ``{"nos": [...], "arestas": [...]}`` na ordem dos CSV.

    Raises:
        ExploradorError: arquivo inválido ou formas que não batem.
    """
    nos = _ler_csv(pasta, SIMI_NOS, COLUNAS_NOS, fontes)
    formas = _formas_unicas(nos, "forma", SIMI_NOS)
    # grafo sem arestas: o run_simi.py grava o CSV sem cabeçalho
    arestas = _ler_csv(pasta, SIMI_ARESTAS, COLUNAS_ARESTAS, fontes,
                       vazio_sem_linhas=True)
    conhecidas = set(formas)
    for numero, aresta in enumerate(arestas, start=2):
        if aresta["forma_i"] not in conhecidas or aresta["forma_j"] not in conhecidas:
            raise ExploradorError(
                f"{pasta / SIMI_ARESTAS}, linha {numero}: forma fora do "
                f"{SIMI_NOS}")
    posicoes = _ler_posicoes_gexf(pasta, fontes)
    if set(posicoes) != conhecidas:
        raise ExploradorError(
            f"as formas do {pasta / SIMI_GEXF} não são as do {SIMI_NOS} "
            f"({len(posicoes)} contra {len(formas)}); rode de novo o run_simi.py")
    centralidades = _ler_centralidades(pasta, conhecidas, fontes, avisos)
    for no in nos:
        no["x"], no["y"] = posicoes[no["forma"]]
        no.update(centralidades.get(no["forma"], dict.fromkeys(CENTRALIDADES)))
    return {"nos": nos, "arestas": arestas}


def _ler_centralidades(
    pasta: Path, formas: set[str], fontes: dict[str, str], avisos: list[str],
) -> dict[str, dict[str, Any]]:
    """Centralidades de cada forma, ou vazio com aviso quando falta o CSV.

    Args:
        pasta: pasta preparada.
        formas: formas do ``simi_nodes.csv``.
        fontes: recebe o SHA-256 do arquivo lido.
        avisos: recebe o aviso do arquivo ausente.

    Returns:
        Métricas de cada forma, sem a coluna ``forma``.

    Raises:
        ExploradorError: CSV inválido ou com formas diferentes das dos nós.
    """
    if not (pasta / SIMI_CENTRALIDADES).is_file():
        avisos.append(MSG_SEM_CENTRALIDADES.format(arquivo=SIMI_CENTRALIDADES))
        return {}
    linhas = _ler_csv(pasta, SIMI_CENTRALIDADES, COLUNAS_CENTRALIDADES, fontes)
    lidas = _formas_unicas(linhas, "forma", SIMI_CENTRALIDADES)
    if set(lidas) != formas:
        raise ExploradorError(
            f"as formas do {pasta / SIMI_CENTRALIDADES} não são as do "
            f"{SIMI_NOS}; rode de novo o run_simi.py")
    return {linha.pop("forma"): linha for linha in linhas}


def _montar_chd(
    pasta: Path, fontes: dict[str, str], _avisos: list[str],
) -> dict[str, Any]:
    """Classes da CHD com o rótulo sugerido e as formas características.

    Args:
        pasta: pasta preparada.
        fontes: recebe o SHA-256 dos arquivos lidos.
        _avisos: não usado, para a mesma assinatura dos outros painéis.

    Returns:
        ``{"classes": [...], "termos": [...]}`` na ordem dos CSV.

    Raises:
        ExploradorError: arquivo inválido.
    """
    return {
        "classes": _ler_csv(pasta, CHD_ROTULOS, COLUNAS_ROTULOS, fontes),
        "termos": _ler_csv(pasta, CHD_TERMOS, COLUNAS_TERMOS_CHD, fontes),
    }


def _montar_lda(
    pasta: Path, fontes: dict[str, str], _avisos: list[str],
) -> dict[str, Any]:
    """Termos de cada tópico da LDA do scikit-learn.

    Args:
        pasta: pasta preparada.
        fontes: recebe o SHA-256 do arquivo lido.
        _avisos: não usado, para a mesma assinatura dos outros painéis.

    Returns:
        ``{"termos": [...]}`` na ordem do CSV.

    Raises:
        ExploradorError: arquivo inválido.
    """
    return {"termos": _ler_csv(pasta, LDA_TOPICOS, COLUNAS_TOPICOS, fontes)}


def _formas_unicas(
    linhas: list[dict[str, Any]], coluna: str, relativo: str,
) -> list[str]:
    """Formas de um CSV, conferindo que nenhuma se repete.

    Args:
        linhas: linhas já convertidas.
        coluna: coluna da forma.
        relativo: arquivo, para a mensagem.

    Returns:
        As formas, na ordem do arquivo.

    Raises:
        ExploradorError: forma repetida, com o número da linha e sem a forma.
    """
    vistas: set[str] = set()
    for numero, linha in enumerate(linhas, start=2):
        if linha[coluna] in vistas:
            raise ExploradorError(f"{relativo}, linha {numero}: forma repetida")
        vistas.add(linha[coluna])
    return [linha[coluna] for linha in linhas]


def _ler_csv(
    pasta: Path, relativo: str, colunas: Sequence[_Coluna],
    fontes: dict[str, str], *, vazio_sem_linhas: bool = False,
) -> list[dict[str, Any]]:
    """Lê um CSV do pipeline e converte as colunas pedidas.

    Colunas a mais são ignoradas. As mensagens citam o arquivo e a linha, sem
    o conteúdo da célula, para não levar forma do corpus ao console.

    Args:
        pasta: pasta preparada.
        relativo: arquivo, relativo à pasta.
        colunas: colunas lidas, na ordem da saída.
        fontes: recebe o SHA-256 do arquivo.
        vazio_sem_linhas: se o arquivo sem cabeçalho e sem linhas (o que o
            pandas grava de uma tabela vazia, só a quebra de linha) vale como
            zero linhas, em vez de erro.

    Returns:
        Uma linha por registro, com as colunas convertidas.

    Raises:
        ExploradorError: arquivo ilegível, fora do UTF-8, sem cabeçalho, com
            coluna faltando, linha de outro número de células ou célula
            inválida.
    """
    caminho = pasta / relativo
    try:
        bruto = caminho.read_bytes()
        texto = bruto.decode(CODIFICACAO)
    except OSError as erro:
        raise ExploradorError(f"não deu para ler {caminho}: {erro}") from erro
    except UnicodeDecodeError as erro:
        raise ExploradorError(f"{caminho} não está em UTF-8") from erro
    fontes[relativo] = hashlib.sha256(bruto).hexdigest()
    try:
        registros = list(csv.reader(io.StringIO(texto, newline=""),
                                    delimiter=SEPARADOR))
    except csv.Error as erro:
        raise ExploradorError(f"{caminho} não é um CSV legível") from erro
    if not any(registros):
        if vazio_sem_linhas:
            return []
        raise ExploradorError(f"{caminho} está vazio, sem cabeçalho")
    cabecalho = registros[0]
    faltando = [c.nome for c in colunas if c.nome not in cabecalho]
    if faltando:
        raise ExploradorError(
            f"o cabeçalho de {caminho} não tem a coluna {', '.join(faltando)}")
    indices = [(c, cabecalho.index(c.nome)) for c in colunas]
    linhas = []
    for numero, registro in enumerate(registros[1:], start=2):
        if len(registro) != len(cabecalho):
            raise ExploradorError(
                f"{caminho}, linha {numero}: {len(registro)} células, o "
                f"cabeçalho tem {len(cabecalho)}")
        linhas.append({coluna.nome: _converter(registro[i], coluna, caminho, numero)
                       for coluna, i in indices})
    return linhas


def _converter(valor: str, coluna: _Coluna, caminho: Path, numero: int) -> Any:
    """Converte uma célula, com a mensagem de erro sem o conteúdo dela.

    Args:
        valor: a célula.
        coluna: a coluna.
        caminho: arquivo, para a mensagem.
        numero: linha, para a mensagem.

    Returns:
        O valor convertido, ou None na célula vazia de coluna anulável.

    Raises:
        ExploradorError: célula vazia que não pode ser, ou que o conversor
                recusa (número inválido ou não finito, sinal fora de ``+`` e
            ``-``).
    """
    if valor == "":
        if coluna.anulavel:
            return None
        raise ExploradorError(
            f"{caminho}, linha {numero}: coluna {coluna.nome} vazia")
    try:
        return coluna.converter(valor)
    except ValueError as erro:
        motivo = ("número não finito" if str(erro) == "não finito"
                  else "sinal fora de + e -" if str(erro) == "sinal"
                  else "valor inválido")
        raise ExploradorError(
            f"{caminho}, linha {numero}: coluna {coluna.nome} com {motivo}"
        ) from erro


def _ler_posicoes_gexf(
    pasta: Path, fontes: dict[str, str],
) -> dict[str, tuple[float, float]]:
    """Posições x e y de cada nó do GEXF, pelo rótulo (a forma).

    Args:
        pasta: pasta preparada.
        fontes: recebe o SHA-256 do arquivo.

    Returns:
        ``forma -> (x, y)``, com os números do atributo convertidos por
        ``float``.

    Raises:
        ExploradorError: GEXF ilegível, nó sem posição ou com posição que não
            é número finito, ou rótulo repetido.
    """
    caminho = pasta / SIMI_GEXF
    try:
        bruto = caminho.read_bytes()
        raiz = ET.fromstring(bruto)
    except OSError as erro:
        raise ExploradorError(f"não deu para ler {caminho}: {erro}") from erro
    except ET.ParseError as erro:
        raise ExploradorError(f"{caminho} não é um GEXF legível ({erro})") from erro
    fontes[SIMI_GEXF] = hashlib.sha256(bruto).hexdigest()
    posicoes: dict[str, tuple[float, float]] = {}
    for ordem, no in enumerate(
            (e for e in raiz.iter() if _sem_espaco(e.tag) == TAG_DO_NO), start=1):
        forma = no.get("label")
        if forma is None or forma in posicoes:
            raise ExploradorError(
                f"{caminho}, nó {ordem}: rótulo ausente ou repetido")
        posicao = next((e for e in no.iter()
                        if _sem_espaco(e.tag) == TAG_DA_POSICAO), None)
        try:
            if posicao is None:
                raise ValueError("ausente")
            posicoes[forma] = (_real(posicao.get("x", "")),
                               _real(posicao.get("y", "")))
        except ValueError as erro:
            raise ExploradorError(
                f"{caminho}, nó {ordem}: posição ausente ou inválida; rode de "
                "novo o run_simi.py") from erro
    return posicoes


def _sem_espaco(tag: str) -> str:
    """Tira o espaço de nomes ``{...}`` do nome de um elemento XML."""
    return tag.rsplit("}", 1)[-1]


def serializar_dados(dados: dict[str, Any]) -> str:
    """JSON ordenado, compacto e sem data, pronto para entrar no HTML.

    Args:
        dados: o que ``montar_dados`` devolve.

    Returns:
        O JSON com as chaves ordenadas e ``<``, ``>``, ``&``, U+2028 e U+2029
        trocados por ``\\uXXXX``.

    Raises:
        ExploradorError: número não finito, que o JSON não representa.
    """
    try:
        texto = json.dumps(dados, ensure_ascii=False, sort_keys=True,
                           separators=(",", ":"), allow_nan=False)
    except ValueError as erro:
        raise ExploradorError(
            "dado com número não finito; o JSON não o representa") from erro
    for caractere, escape in ESCAPES_DO_JSON.items():
        texto = texto.replace(caractere, escape)
    return texto


def montar_html(dados: dict[str, Any]) -> str:
    """Põe os dados no modelo do explorador.

    Args:
        dados: o que ``montar_dados`` devolve.

    Returns:
        O HTML completo, igual byte a byte para os mesmos dados.

    Raises:
        ExploradorError: modelo ausente ou sem exatamente um marcador, ou
            número não finito nos dados.
    """
    try:
        modelo = CAMINHO_DO_MODELO.read_text(encoding=CODIFICACAO)
    except OSError as erro:
        raise ExploradorError(
            f"não deu para ler o modelo {CAMINHO_DO_MODELO}: {erro}") from erro
    partes = modelo.split(MARCADOR_DOS_DADOS)
    if len(partes) != 2:
        raise ExploradorError(
            f"o modelo {CAMINHO_DO_MODELO} deve ter um marcador dos dados")
    return partes[0] + serializar_dados(dados) + partes[1]


def ler_dados_do_html(html: str) -> dict[str, Any]:
    """Lê de volta o JSON embutido no HTML, para a conferência.

    Args:
        html: o HTML gravado.

    Returns:
        Os dados, como o navegador os lê.

    Raises:
        ExploradorError: HTML sem a tag dos dados.
    """
    inicio = html.find(ABERTURA_DOS_DADOS)
    if inicio < 0:
        raise ExploradorError("o HTML não tem a tag dos dados do explorador")
    inicio += len(ABERTURA_DOS_DADOS)
    fim = html.index(FECHAMENTO_DOS_DADOS, inicio)
    return json.loads(html[inicio:fim])
