"""Situação de cada etapa da pasta de saída diante da preparação atual.

Preparar de novo na mesma pasta deixa nela os arquivos das etapas antigas. Este
módulo diz, para cada etapa e variante com arquivo na pasta, se ela é da
preparação atual, pelos manifestos:

* A impressão da preparação que a etapa registrou tem de ser a do
  ``manifesto_prepare.json``. Preparar de novo sem mudar nada não tira a etapa.
* Sem a impressão em um dos dois (pasta de versão anterior), a etapa não pode
  ter data anterior à do ``manifesto_prepare.json``.
* A etapa que parte de outra (a AFC parte da CHD) não pode ser anterior a ela,
  e só vale se a outra valer. O explorador parte de até três.
* Datas iguais valem, porque o manifesto guarda até os segundos.
* Na preparação interrompida, nenhuma etapa vale.

O módulo só lê a pasta e devolve dados. O texto para o leitor sai de
``descrever``, em texto puro, sem HTML.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from .arquivos_de_variavel import e_de_variavel_ausente
from .manifesto import (
    CHAVE_IMPRESSAO,
    CHAVE_IMPRESSAO_DESDE,
    CHAVE_PREPARACAO,
    CHAVE_PREPARACAO_DESDE,
    ETAPA_PREPARACAO,
    NOME_MANIFESTO_PREPARACAO,
    PASTA_DA_ETAPA,
    PREFIXO_MANIFESTO,
    SUFIXO_MANIFESTO,
    ler_json,
    preparacao_interrompida,
)

#: Valores de ``SituacaoEtapa.situacao``.
ATUAL = "atual"
DESATUALIZADA = "desatualizada"
INCOMPLETA = "incompleta"
SEM_CONFERENCIA = "sem_conferencia"
#: Situações que ficam fora do relatório e do explorador.
FORA_DO_RELATORIO = frozenset({DESATUALIZADA, INCOMPLETA})

#: Valores de ``SituacaoEtapa.motivo``. Na etapa atual, o motivo é None.
MOTIVO_ANTES_DA_PREPARACAO = "anterior_a_preparacao"
MOTIVO_ANTES_DA_DEPENDENCIA = "anterior_a_dependencia"
MOTIVO_DEPENDENCIA_FORA = "dependencia_nao_atual"
MOTIVO_SEM_MANIFESTO = "sem_manifesto"
MOTIVO_MANIFESTO_ILEGIVEL = "manifesto_ilegivel"
MOTIVO_SEM_MANIFESTO_DA_PREPARACAO = "sem_manifesto_da_preparacao"

#: Etapas com um manifesto por chamada (termo do KWIC, subcomando do extras).
ETAPAS_COM_VARIANTE = frozenset({"extras", "kwic"})
#: Etapas de que cada etapa depende, sempre. As do explorador e a dos
#: embeddings variam com a pasta (``_dependencias``).
DEPENDENCIAS_DA_ETAPA: dict[str, tuple[str, ...]] = {"afc_spec": ("chd",)}
#: Etapas que o explorador mostra e o painel de cada uma nos dados do HTML. O
#: painel omitido sai como null.
PAINEL_DO_EXPLORADOR = {"simi": "similitude", "chd": "chd", "lda": "lda"}
NOME_HTML_DO_EXPLORADOR = "explorador.html"
#: Único arquivo da raiz da pasta que não é da preparação nem da rodada.
NOME_RELATORIO = "report.html"
PAINEL_OMITIDO = '"{painel}":null'
#: Resultado dos embeddings e a chave preenchida quando a CHD foi usada.
NOME_RESULTADO_DOS_EMBEDDINGS = "topicos_embeddings.json"
CHAVE_DO_RAND_DA_CHD = "rand_ajustado_chd"
#: Etapa de que cada variante do ``run_extras.py`` depende. O keyness depende
#: da CHD só quando o alvo é uma classe (``PARAMETRO_DA_CLASSE``).
DEPENDENCIA_DO_EXTRA: dict[str, str] = {
    "heatmap": "chd",
    "nuvem_classes": "chd",
    "wordcloud_classes": "chd",
    "corpus_colorido": "chd",
    "resumo": "chd",
    "mapa_topicos": "lda",
}
PREFIXO_DO_KEYNESS = "keyness_"
PARAMETRO_DA_CLASSE = "classe"

#: Variante do YAKE para o arquivo sem manifesto, que não diz o n.
VARIANTE_DO_YAKE = "yake"
#: Nome dos arquivos do ``run_extras.py`` cuja variante não é o próprio nome.
_VARIANTE_DO_ARQUIVO: tuple[tuple[re.Pattern[str], str], ...] = tuple(
    (re.compile(padrao), variante) for padrao, variante in (
        (r"(wordcloud(?:_classes)?)\.png", r"\1"),
        (r"heatmap_forms_classes\.(csv|png)", "heatmap"),
        (r"bigramas\.(csv|png)", "ngrams_n2"),
        (r"trigramas\.(csv|png)", "ngrams_n3"),
        (r"(\d+)-gramas\.(csv|png)", r"ngrams_n\1"),
        (r"yake_keyphrases\.(csv|png)", VARIANTE_DO_YAKE),
        (r"corpus_colorido\.html", "corpus_colorido"),
        (r"resumo_classes\.csv", "resumo"),
        (r"conceitos(_\w+)?\.(csv|gexf|png)", "conceitos"),
        (r"mapa_topicos(_\w+)?\.(csv|png)", "mapa_topicos"),
        (r"mapa_tematico(_\w+)?\.(csv|png)", "mapa_tematico"),
        (r"nuvem_classes?(_\w+)?\.(csv|png)", "nuvem_classes"),
        (r"((ngram_net|wordtree|associacoes|keyness|ppmi|expressoes)_.+)"
         r"\.(csv|png|txt|gexf)", r"\1"),
    )
)
_ARQUIVO_DO_KWIC = re.compile(r"kwic_(.+)\.(?:csv|png)")

#: Script de cada etapa, para a frase que diz o que rodar.
SCRIPT_DA_ETAPA: dict[str, str] = {
    ETAPA_PREPARACAO: "run_prepare.py",
    "chd": "run_chd.py",
    "afc_spec": "run_afc_spec.py",
    "simi": "run_simi.py",
    "lda": "run_lda.py",
    "labbe": "run_labbe.py",
    "emotions": "run_emotions.py",
    "extras": "run_extras.py",
    "kwic": "run_kwic.py",
    "saturation": "run_saturation.py",
    "sentiment": "run_sentiment.py",
    "embeddings": "run_embeddings.py",
    "janela": "run_janela.py",
    "explorador": "run_explorador.py",
}
_FRASE_DO_MOTIVO: dict[str, str] = {
    MOTIVO_ANTES_DA_PREPARACAO: (
        "o resultado que está na pasta é de antes da preparação atual. "
        "Rode de novo o {script}."
    ),
    MOTIVO_ANTES_DA_DEPENDENCIA: (
        "o resultado que está na pasta é de antes da última rodada do "
        "{script_dependencia}, de que ele parte. Rode de novo o {script}."
    ),
    MOTIVO_DEPENDENCIA_FORA: (
        "o resultado que está na pasta parte de uma rodada do "
        "{script_dependencia} que não é da preparação atual. Rode o "
        "{script_dependencia} e depois o {script}."
    ),
    MOTIVO_SEM_MANIFESTO: (
        "a pasta tem arquivos da etapa, mas não o manifesto que ela grava ao "
        "terminar. A etapa falhou ou foi interrompida. Rode de novo o {script}."
    ),
    MOTIVO_MANIFESTO_ILEGIVEL: (
        "o manifesto da etapa não tem data legível, e não dá para saber de que "
        "preparação ela é. Rode de novo o {script}."
    ),
    MOTIVO_SEM_MANIFESTO_DA_PREPARACAO: (
        "a pasta não tem um manifesto_prepare.json legível, e não dá para "
        "conferir de que preparação a etapa é."
    ),
}
#: Complemento da frase quando a preparação foi interrompida.
_FRASE_DA_INTERROMPIDA = (
    " A preparação não chegou ao fim. Rode de novo o run_prepare.py e depois o "
    "{script}."
)
#: Por que a etapa que lê o resultado de outra não pode usá-lo, quando a
#: comparação das tabelas não diz.
DIFERENCA_INTERROMPIDA = "a última rodada não chegou ao fim (falta o manifesto)"
DIFERENCA_DE_CONTEUDO = (
    "o texto, o dicionário ou as listas mudaram desde então, sem mudar as contagens"
)
DIFERENCA_DE_DATA = (
    "a última rodada é de antes desta preparação, e a pasta de versão anterior "
    "não guarda a impressão que diria se o conteúdo mudou"
)


@dataclass(frozen=True)
class SituacaoEtapa:
    """Situação de uma etapa ou variante que tem arquivo na pasta.

    Attributes:
        etapa: nome da etapa, uma chave de ``manifesto.PASTA_DA_ETAPA``.
        variante: parte variável do nome do manifesto (``comida_lemma`` no
            KWIC, ``heatmap`` no extras), ou None na etapa de manifesto único.
        situacao: ``atual``, ``desatualizada``, ``incompleta`` ou
            ``sem_conferencia``.
        motivo: código do motivo, uma das constantes ``MOTIVO_*``, ou None
            quando a etapa é atual.
        depende_de: etapa de que esta parte, ou None. Quando são várias, a que
            deixou esta fora, ou a primeira se nenhuma deixou.
        data: data do manifesto da etapa, como está nele, ou None sem ela.
    """

    etapa: str
    variante: str | None
    situacao: str
    motivo: str | None
    depende_de: str | None
    data: str | None


def situar_etapas(pasta: str | Path) -> list[SituacaoEtapa]:
    """Diz se cada etapa da pasta é da preparação atual.

    Só lê. A etapa sem arquivo nem manifesto não entra na lista.

    Args:
        pasta: pasta de saída do estudo (o ``--prepared``).

    Returns:
        Uma situação por etapa, na ordem de ``manifesto.PASTA_DA_ETAPA``, e por
        variante em ordem alfabética no KWIC e no extras. Sem um
        ``manifesto_prepare.json`` legível, todas saem ``sem_conferencia``, ou
        ``desatualizada`` quando a preparação foi interrompida.
    """
    return _situar_todas(Path(pasta), _ler_preparacao(Path(pasta)))


def situar_na_preparacao(
    pasta: str | Path, impressao: str | None, data: datetime,
) -> list[SituacaoEtapa]:
    """Diz como cada etapa fica com uma preparação ainda sem manifesto.

    O ``run_prepare.py`` usa para avisar o que deixa de valer, porque o aviso
    entra no próprio manifesto.

    Args:
        pasta: pasta de saída do estudo.
        impressao: impressão da preparação que acabou de ser gravada.
        data: data dela, com fuso.

    Returns:
        O mesmo que ``situar_etapas`` daria com o manifesto gravado.
    """
    return _situar_todas(Path(pasta), _Preparacao(data, impressao))


def explicar_diferenca(
    pasta: str | Path, etapa: str, comparar: Callable[[], str | None],
) -> str | None:
    """Diz por que o resultado de uma etapa não é da preparação da pasta.

    Serve à etapa que lê o resultado de outra (a AFC lê a CHD). A impressão
    acusa o que mudou sem mudar as contagens. A comparação das tabelas dá o
    motivo e acusa a tabela trocada à mão. Quando falta a impressão em um dos
    lados, na pasta de versão anterior, vale também a data, como em
    ``situar_etapas``.

    Args:
        pasta: pasta de saída do estudo.
        etapa: etapa de que o resultado é, de manifesto único.
        comparar: compara as tabelas e devolve a diferença, ou None.

    Returns:
        A diferença, sem valor de variável, ou None quando o resultado serve.
    """
    pasta = Path(pasta)
    preparacao = _ler_preparacao(pasta)
    if preparacao is None:
        return comparar()
    registrado = ler_json(_caminho_do_manifesto(pasta, etapa, None))
    if registrado is None:
        return comparar() if preparacao.impressao is None else DIFERENCA_INTERROMPIDA
    if diferenca := comparar():
        return diferenca
    igual = _comparar_impressao(registrado, preparacao)
    if igual is False:
        return DIFERENCA_DE_CONTEUDO
    data = data_do_manifesto(registrado)
    if igual is None and data is not None and data < preparacao.data:
        return DIFERENCA_DE_DATA
    return None


def _situar_todas(
    pasta: Path, preparacao: _Preparacao | None,
) -> list[SituacaoEtapa]:
    """Situa cada etapa e variante da pasta diante de uma preparação."""
    situacoes: list[SituacaoEtapa] = []
    for etapa in PASTA_DA_ETAPA:
        if etapa == ETAPA_PREPARACAO:
            continue
        for variante in _variantes(pasta, etapa):
            situacoes.append(_situar(pasta, etapa, variante, preparacao))
    return situacoes


def procurar(
    situacoes: Iterable[SituacaoEtapa], etapa: str, variante: str | None = None,
) -> SituacaoEtapa | None:
    """Acha a situação de uma etapa na lista de ``situar_etapas``.

    Args:
        situacoes: lista de ``situar_etapas``.
        etapa: nome da etapa.
        variante: variante, ou None na etapa de manifesto único.

    Returns:
        A situação, ou None quando a etapa não tem arquivo na pasta.
    """
    return next((s for s in situacoes
                 if s.etapa == etapa and s.variante == variante), None)


def descrever(situacao: SituacaoEtapa) -> str:
    """Escreve em texto puro o que houve com a etapa e o que fazer.

    Args:
        situacao: um item de ``situar_etapas``.

    Returns:
        A frase, sem HTML e sem o nome da variante, ou texto vazio para a
        etapa atual.
    """
    if situacao.motivo is None:
        return ""
    frase = _FRASE_DO_MOTIVO[situacao.motivo]
    if (situacao.motivo == MOTIVO_SEM_MANIFESTO_DA_PREPARACAO
            and situacao.situacao == DESATUALIZADA):
        frase += _FRASE_DA_INTERROMPIDA
    return frase.format(
        script=SCRIPT_DA_ETAPA[situacao.etapa],
        script_dependencia=SCRIPT_DA_ETAPA.get(situacao.depende_de or "", ""),
    )


def data_da_preparacao(pasta: str | Path) -> datetime | None:
    """Lê a data do ``manifesto_prepare.json``.

    Args:
        pasta: pasta de saída do estudo.

    Returns:
        A data com fuso, ou None sem manifesto da preparação legível.
    """
    return data_do_manifesto(ler_json(Path(pasta) / NOME_MANIFESTO_PREPARACAO))


def data_do_manifesto(manifesto: dict[str, Any] | None) -> datetime | None:
    """Lê a data de um manifesto.

    Args:
        manifesto: conteúdo do manifesto, ou None.

    Returns:
        A data com fuso (a hora sem fuso é lida como hora local), ou None sem
        data legível.
    """
    texto = (manifesto or {}).get("data")
    if not isinstance(texto, str):
        return None
    try:
        return datetime.fromisoformat(texto).astimezone()
    except (ValueError, OverflowError):
        return None


def e_de_preparacao_anterior(caminho: str | Path, pasta: str | Path) -> bool:
    """Diz se um arquivo que está na pasta é de outra preparação.

    Serve para o arquivo que sobra na pasta de uma etapa atual, como o gráfico
    de uma variável que saiu do estudo ou o dendrograma do corpus anterior.
    Basta um dos dois sinais: a variável do arquivo não está no cabeçalho do
    ``uce_meta.csv``, que vale também na pasta copiada, ou o arquivo é mais
    antigo que a preparação. Com a preparação interrompida, todos são de antes.

    Args:
        caminho: arquivo a conferir.
        pasta: pasta de saída do estudo.

    Returns:
        True se o arquivo é de outra preparação. False quando não dá para saber
        e para os arquivos da própria preparação, que ficam na raiz da pasta e
        são gravados antes do manifesto dela.
    """
    caminho = Path(caminho)
    if caminho.parent == Path(pasta) and caminho.name != NOME_RELATORIO:
        return False
    return (preparacao_interrompida(pasta)
            or e_de_variavel_ausente(caminho, pasta)
            or e_mais_antigo_que_a_preparacao(caminho, pasta))


def e_mais_antigo_que_a_preparacao(caminho: str | Path, pasta: str | Path) -> bool:
    """Diz se um arquivo é de antes da preparação atual, pela data dele.

    O arquivo só é dado como antigo quando é mais velho que o
    ``manifesto_prepare.json`` no disco e que a data escrita nele. As duas
    condições evitam o engano na pasta copiada, em que o disco guarda a hora da
    cópia, e na extraída de um zip em outro fuso, em que todos os arquivos mudam
    de hora juntos. Quando a preparação foi refeita sem mudar nada, vale a data
    da primeira com o mesmo conteúdo.

    Args:
        caminho: arquivo a conferir.
        pasta: pasta de saída do estudo.

    Returns:
        True se o arquivo é de antes da preparação. False também quando não dá
        para saber.
    """
    caminho, pasta = Path(caminho), Path(pasta)
    registrado = ler_json(pasta / NOME_MANIFESTO_PREPARACAO) or {}
    inicio = (data_do_manifesto({"data": registrado.get(CHAVE_IMPRESSAO_DESDE)})
              or data_do_manifesto(registrado))
    if inicio is None:
        return False
    try:
        do_arquivo = caminho.stat().st_mtime
        do_manifesto = (pasta / NOME_MANIFESTO_PREPARACAO).stat().st_mtime
    except OSError:
        return False
    return (do_arquivo < do_manifesto and do_arquivo < inicio.timestamp()
            and not _e_de_etapa_que_voltou_a_valer(caminho, pasta, inicio))


# ----------------------------------------------------------------- auxiliares


@dataclass(frozen=True)
class _Preparacao:
    """Data e impressão da preparação que está na pasta."""

    data: datetime
    impressao: str | None


def _ler_preparacao(pasta: Path) -> _Preparacao | None:
    """Lê o ``manifesto_prepare.json``, ou None sem ele ou sem data legível."""
    registrado = ler_json(pasta / NOME_MANIFESTO_PREPARACAO)
    data = data_do_manifesto(registrado)
    if registrado is None or data is None:
        return None
    impressao = registrado.get(CHAVE_IMPRESSAO)
    return _Preparacao(data, impressao if isinstance(impressao, str) else None)


def _comparar_impressao(
    registrado: dict[str, Any], preparacao: _Preparacao,
) -> bool | None:
    """Diz se a etapa é da preparação, ou None sem a impressão em um dos lados."""
    da_etapa = registrado.get(CHAVE_PREPARACAO)
    if not isinstance(da_etapa, str) or preparacao.impressao is None:
        return None
    return da_etapa == preparacao.impressao


def _e_de_etapa_que_voltou_a_valer(
    caminho: Path, pasta: Path, inicio: datetime,
) -> bool:
    """Diz se o arquivo é de uma etapa atual mais antiga que a preparação.

    Acontece quando a preparação é interrompida ou trocada e depois refeita como
    era. Vale então a data da preparação que a etapa usou: a rede de uma palavra
    gravada antes dela é de outro corpus, mesmo na pasta da etapa atual.
    """
    preparacao = _ler_preparacao(pasta)
    etapa = next((e for e, nome in PASTA_DA_ETAPA.items()
                  if nome and pasta / nome == caminho.parent), None)
    if preparacao is None or etapa is None:
        return False
    variante = None
    if etapa in ETAPAS_COM_VARIANTE:
        do_arquivo = _variante_do_arquivo(etapa, caminho.name)
        variante = next((v for v in _variantes(pasta, etapa) if v == do_arquivo or (
            do_arquivo == VARIANTE_DO_YAKE and str(v).startswith("yake_"))), None)
    registrado = ler_json(_caminho_do_manifesto(pasta, etapa, variante)) or {}
    data = data_do_manifesto(registrado)
    desde = data_do_manifesto({"data": registrado.get(CHAVE_PREPARACAO_DESDE)})
    return (data is not None and desde is not None and data < inicio
            and _comparar_impressao(registrado, preparacao) is True
            and caminho.stat().st_mtime >= desde.timestamp())


def _situar(
    pasta: Path, etapa: str, variante: str | None, preparacao: _Preparacao | None,
) -> SituacaoEtapa:
    """Situa uma etapa ou variante que tem arquivo ou manifesto na pasta."""
    registrado = ler_json(_caminho_do_manifesto(pasta, etapa, variante))
    dependencias = _dependencias(pasta, etapa, variante, registrado, preparacao)
    data = (registrado or {}).get("data")
    situacao, motivo, culpada = _avaliar(
        pasta, etapa, variante, preparacao, dependencias)
    return SituacaoEtapa(
        etapa=etapa, variante=variante, situacao=situacao, motivo=motivo,
        depende_de=culpada or next(iter(dependencias), None),
        data=data if isinstance(data, str) else None,
    )


def _avaliar(
    pasta: Path, etapa: str, variante: str | None,
    preparacao: _Preparacao | None, dependencias: tuple[str, ...],
) -> tuple[str, str | None, str | None]:
    """Aplica o critério da impressão e o das datas.

    Returns:
        A situação, o motivo e a dependência que deixou a etapa fora, se foi
        uma.
    """
    if preparacao is None:
        situacao = (DESATUALIZADA if preparacao_interrompida(pasta)
                    else SEM_CONFERENCIA)
        return situacao, MOTIVO_SEM_MANIFESTO_DA_PREPARACAO, None
    caminho = _caminho_do_manifesto(pasta, etapa, variante)
    if not caminho.is_file():
        return INCOMPLETA, MOTIVO_SEM_MANIFESTO, None
    registrado = ler_json(caminho)
    data = data_do_manifesto(registrado)
    if registrado is None or data is None:
        return INCOMPLETA, MOTIVO_MANIFESTO_ILEGIVEL, None
    igual = _comparar_impressao(registrado, preparacao)
    if igual is False or (igual is None and data < preparacao.data):
        return DESATUALIZADA, MOTIVO_ANTES_DA_PREPARACAO, None
    for outra in dependencias:
        if not _e_atual(pasta, outra, preparacao):
            return DESATUALIZADA, MOTIVO_DEPENDENCIA_FORA, outra
        da_outra = data_do_manifesto(
            ler_json(_caminho_do_manifesto(pasta, outra, None)))
        if da_outra is not None and data < da_outra:
            return DESATUALIZADA, MOTIVO_ANTES_DA_DEPENDENCIA, outra
    return ATUAL, None, None


def _e_atual(pasta: Path, etapa: str, preparacao: _Preparacao | None) -> bool:
    """Diz se uma etapa de manifesto único é da preparação atual."""
    situacao, _, _ = _avaliar(
        pasta, etapa, None, preparacao, DEPENDENCIAS_DA_ETAPA.get(etapa, ()))
    return situacao == ATUAL


def _dependencias(
    pasta: Path, etapa: str, variante: str | None,
    registrado: dict[str, Any] | None, preparacao: _Preparacao | None,
) -> tuple[str, ...]:
    """Diz de que etapas a etapa ou variante parte.

    O explorador omite o painel da etapa que não é atual. Por isso a etapa
    omitida no HTML só conta quando é atual, e aí pede um explorador novo.
    """
    if etapa == "explorador":
        try:
            html = (pasta / PASTA_DA_ETAPA[etapa] / NOME_HTML_DO_EXPLORADOR
                    ).read_text(encoding="utf-8")
        except (OSError, ValueError):
            html = ""
        return tuple(
            outra for outra, painel in PAINEL_DO_EXPLORADOR.items()
            if _variantes(pasta, outra)
            and (PAINEL_OMITIDO.format(painel=painel) not in html
                 or _e_atual(pasta, outra, preparacao)))
    if etapa == "embeddings":
        resultado = ler_json(
            pasta / PASTA_DA_ETAPA[etapa] / NOME_RESULTADO_DOS_EMBEDDINGS)
        usou = (resultado or {}).get(CHAVE_DO_RAND_DA_CHD) is not None
        return ("chd",) if usou else ()
    if etapa != "extras" or variante is None:
        return DEPENDENCIAS_DA_ETAPA.get(etapa, ())
    if variante.startswith(PREFIXO_DO_KEYNESS):
        parametros = (registrado or {}).get("parametros")
        if not isinstance(parametros, dict):
            return ()
        return ("chd",) if parametros.get(PARAMETRO_DA_CLASSE) is not None else ()
    dependencia = DEPENDENCIA_DO_EXTRA.get(variante)
    return () if dependencia is None else (dependencia,)


def _caminho_do_manifesto(pasta: Path, etapa: str, variante: str | None) -> Path:
    """Caminho do manifesto, com a variante como está no nome do arquivo."""
    meio = f"_{variante}" if variante is not None else ""
    nome = f"{PREFIXO_MANIFESTO}_{etapa}{meio}{SUFIXO_MANIFESTO}"
    return pasta / PASTA_DA_ETAPA[etapa] / nome


def _variantes(pasta: Path, etapa: str) -> list[str | None]:
    """Variantes da etapa que têm arquivo ou manifesto na pasta.

    Returns:
        ``[None]`` na etapa de manifesto único que tem algum arquivo, os nomes
        das variantes no KWIC e no extras, ou vazio quando a etapa não rodou.
    """
    pasta_da_etapa = pasta / PASTA_DA_ETAPA[etapa]
    if not pasta_da_etapa.is_dir():
        return []
    nomes = sorted(item.name for item in pasta_da_etapa.iterdir()
                   if item.is_file() and not item.name.startswith("."))
    if etapa not in ETAPAS_COM_VARIANTE:
        return [None] if nomes else []
    prefixo = f"{PREFIXO_MANIFESTO}_{etapa}_"
    com_manifesto = {
        nome.removeprefix(prefixo).removesuffix(SUFIXO_MANIFESTO)
        for nome in nomes
        if nome.startswith(prefixo) and nome.endswith(SUFIXO_MANIFESTO)
    }
    dos_arquivos = {variante for nome in nomes
                    if (variante := _variante_do_arquivo(etapa, nome)) is not None}
    if any(v.startswith(f"{VARIANTE_DO_YAKE}_") for v in com_manifesto):
        dos_arquivos.discard(VARIANTE_DO_YAKE)
    return sorted(com_manifesto | dos_arquivos)


def _variante_do_arquivo(etapa: str, nome: str) -> str | None:
    """Variante que grava um arquivo do KWIC ou do extras, ou None.

    None vale para o manifesto e para o arquivo que nenhuma etapa grava.
    """
    if etapa == "kwic":
        achado = _ARQUIVO_DO_KWIC.fullmatch(nome)
        return achado.group(1) if achado else None
    for padrao, variante in _VARIANTE_DO_ARQUIVO:
        achado = padrao.fullmatch(nome)
        if achado:
            return achado.expand(variante)
    return None
