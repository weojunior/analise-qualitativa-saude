"""Manifesto da rodada: o que cada etapa usou, para citar no método do artigo.

Cada ``run_*.py`` grava um ``manifesto_<etapa>.json`` na pasta da sua saída, e o
``run_all.py`` grava o ``manifesto.json`` na raiz, com a lista das etapas. O
manifesto registra os parâmetros efetivos, as versões do Python, dos pacotes e
do R, o commit do Git, e o SHA-256 do corpus, do dicionário e dos arquivos de
configuração.

Duas regras valem para o conteúdo (RNF-02 e RN-10):

* Nada de caminho absoluto, nem de saída (``--out``, ``--prepared``), nem do
  interpretador. Arquivo vira nome, tamanho e SHA-256. Duas rodadas com a mesma
  entrada, em pastas diferentes, gravam manifestos iguais, salvo as chaves
  ``data``, ``commit`` e ``commit_sujo``, que o ``hash_saidas.py`` dos portões
  normaliza.
* Nada de texto do corpus. O corpus entra por nome de arquivo, tamanho e hash.

O módulo usa só a biblioteca padrão, como o ``doctor.py`` e o ``preflight.py``.
"""

from __future__ import annotations

import hashlib
import importlib.metadata
import json
import platform
import re
import shutil
import subprocess
from collections.abc import Mapping, Sequence
from datetime import datetime
from pathlib import Path
from typing import Any

from . import cores
from .errors import ManifestoError, PseudonimizacaoError
from .nome_de_arquivo import cortar_nome
from .pseudonimos import CHAVE_PSEUDONIMIZAR, mapear_arquivos

#: Bytes lidos por vez no cálculo do hash de arquivo.
BLOCO_BYTES = 1 << 20
CODIFICACAO = "utf-8"
INDENTACAO_JSON = 2
NOME_MANIFESTO_RODADA = "manifesto.json"
#: Valor do campo ``etapa`` no manifesto da raiz.
ETAPA_RODADA = "run_all"
PREFIXO_MANIFESTO = "manifesto"
SUFIXO_MANIFESTO = ".json"
ETAPA_PREPARACAO = "prepare"
#: Nome do manifesto da preparação, que fica na raiz da saída.
NOME_MANIFESTO_PREPARACAO = f"{PREFIXO_MANIFESTO}_{ETAPA_PREPARACAO}{SUFIXO_MANIFESTO}"
#: Pasta de cada etapa dentro da saída. A preparação grava na raiz.
PASTA_DA_ETAPA: dict[str, str] = {
    ETAPA_PREPARACAO: "",
    "chd": "chd",
    "afc_spec": "afc_spec",
    "simi": "simi",
    "lda": "lda",
    "labbe": "labbe",
    "emotions": "emotions",
    "extras": "extras",
    "kwic": "kwic",
    "saturation": "saturation",
    "sentiment": "sentiment",
    "embeddings": "embeddings",
    "janela": "janela",
    "explorador": "explorador",
}

#: Nomes dos arquivos da saída que alimentam o manifesto.
NOME_PREPARED = "prepared.json"
NOME_REGISTRO_AMBIENTE = "checagem_ambiente.json"
#: Arquivos da preparação que as etapas leem, em ordem alfabética. O
#: ``prepared.json`` fica de fora, porque traz caminhos do computador.
ARQUIVOS_DA_PREPARACAO = (
    "dtm.csv", "dtm_contagens.csv", "forms.csv", "uce_meta.csv", "uce_texts.csv")
#: Chaves do ``manifesto_prepare.json``: a impressão do conteúdo e, só quando a
#: preparação saiu igual à anterior, a data da primeira com esse conteúdo.
CHAVE_IMPRESSAO = "impressao"
CHAVE_IMPRESSAO_DESDE = "impressao_desde"
#: Chaves do manifesto das etapas: a impressão da preparação que estava na pasta
#: e a data da primeira com esse conteúdo. O arquivo mais velho que ela é sobra.
CHAVE_PREPARACAO = "preparacao"
CHAVE_PREPARACAO_DESDE = "preparacao_desde"
ROTULO_PYTHON = "Python"
LINGUA_PADRAO = "pt"
NOME_KEY_CFG = "key.cfg"
MODELO_LEXIQUE = "lexique_{lang}.txt"
MODELO_EXPRESSAO = "expression_{lang}.txt"

#: Argumentos de linha de comando que são caminhos. Não entram nos parâmetros:
#: os arquivos que eles apontam entram como nome e hash.
PARAMETROS_DE_CAMINHO = frozenset({
    "corpus", "out", "prepared", "dictionaries", "stopwords", "synonyms",
    "expressions", "rscripts", "lexicon", "categorias", "conceitos", "modelo",
    "chave",
})

#: Opções que entram nos parâmetros só quando ligadas, para a rodada sem elas
#: gravar o mesmo manifesto de antes (RN-45).
PARAMETROS_SO_LIGADOS = frozenset({CHAVE_PSEUDONIMIZAR})

#: Parâmetros que listam rótulos de falante ou de grupo (``--ordem`` da
#: saturação, que pode trazer nome de documento ou de participante). Podem ser
#: nome de pessoa e entram no manifesto só como quantidade e SHA-256 da lista
#: (RN-10).
PARAMETROS_DE_ROTULOS = frozenset({"drop_speakers", "ordem"})
SEPARADOR_DE_LISTA = ","

#: Pacotes Python do manifesto e os nomes de distribuição que os instalam.
PACOTES_PYTHON: dict[str, tuple[str, ...]] = {
    "igraph": ("igraph", "python-igraph"),
    "networkx": ("networkx",),
    "numpy": ("numpy",),
    "pandas": ("pandas",),
    "scikit-learn": ("scikit-learn",),
    "scipy": ("scipy",),
}

#: Hash normalizado do ``lexique_pt.txt`` e a origem conhecida dele. A
#: normalização é a de ``normalizar_lexique``, igual ao comando
#: ``tr -d '\r' < arquivo | grep -v '^$' | LC_ALL=C sort -u | shasum -a 256``.
#: O ``sort`` sem ``LC_ALL=C`` ordena pela regra do idioma e dá outro hash.
#: Os dois valores foram conferidos em 14/12/2026. O do IRaMuTeQ 0.8a7 é o
#: mesmo do labiia_lex 1.0.9.
ORIGENS_LEXIQUE: dict[str, str] = {
    "0ac982b1b66fbbf678a91dccf06f877bcee21c5d77fd1108dae2d9bb51baa596": (
        "IRaMuTeQ 0.8 alpha 7"
    ),
    "080af351c6d18d1f50023347090b88b034080fe8ec4f1f9f0b11b4d3d3a51596": (
        "labiia_lex 1.20.1"
    ),
}

#: Prefixos de arquivo que o importador do corpus não lê (ocultos e travas).
#: Copia ``SYSTEM_FILE_PREFIXES`` de ``readers.py``, que importa o pandas. Manter
#: os dois iguais.
PREFIXOS_DE_SISTEMA = (".", "~$")
GIT = "git"
#: Arquivo da raiz que traz a versão do pipeline, e a linha dela. O recuo
#: separa a versão do pipeline da versão de uma referência citada.
ARQUIVO_DA_VERSAO = "CITATION.cff"
_VERSAO_RE = re.compile(r"""^version:[ \t]*["']?([^\s"'#]+)""", re.MULTILINE)
GIT_TEMPO_LIMITE_S = 10
#: Raiz do pipeline, onde o Git é consultado.
RAIZ_PIPELINE = Path(__file__).resolve().parents[1]
CONFIGURACAO_DO_PREPARO = ("stopwords", "synonyms", "expressions")
#: Valores do campo ``fonte`` do dicionário: o que a etapa leu ou o que a
#: preparação registrou.
FONTE_EM_USO = "em uso"
FONTE_PREPARACAO = "preparação"
#: Troca qualquer sequência fora de letra, dígito e sublinhado, como o run_kwic.
_FORA_DO_NOME = re.compile(r"[^\w]+")


MSG_MANIFESTO_AUSENTE = (
    "A pasta preparada não tem um {nome} legível (preparada por versão "
    "anterior do pipeline). Não dá para conferir se o dicionário em uso é o "
    "da preparação."
)
MSG_MANIFESTO_SEM_LEXIQUE = (
    "O {nome} não registra o hash do {lexique}. Não dá para conferir se o "
    "dicionário em uso é o da preparação."
)
MSG_LEXIQUE_SUMIU = (
    "O {lexique} não existe no dicionário em uso. A preparação usou o de "
    "SHA-256 normalizado {anterior} ({origem_anterior})."
)
MSG_LEXIQUE_DIFERE = (
    "O {lexique} em uso (SHA-256 normalizado {atual}, {origem_atual}) difere do "
    "usado na preparação ({anterior}, {origem_anterior}). A etapa relê o corpus "
    "com o dicionário em uso, e as etapas que só leem a matriz da preparação "
    "seguem com o da preparação. Refaça a preparação para todas partirem do "
    "mesmo dicionário."
)
MSG_CORPUS_MUDOU = (
    "O corpus mudou depois da preparação ({arquivos}). A etapa relê o corpus "
    "de agora, e as etapas que só leem a matriz seguem com o da preparação. "
    "Refaça a preparação para todas partirem do mesmo corpus."
)
MSG_CODIGOS_DESLOCADOS = (
    "O corpus ganhou, perdeu ou trocou arquivos depois da preparação "
    "pseudonimizada ({arquivos}). Os códigos seguem a ordem dos nomes, então "
    "deixariam de apontar para os arquivos da chave e da matriz da preparação. "
    "Refaça a preparação com --pseudonimizar e uma chave nova."
)
#: Chave do ``prepared.json`` com o SHA-256 de cada arquivo do corpus.
CHAVE_HASHES_CORPUS = "corpus_sha256"
ORIGEM_DESCONHECIDA = "origem desconhecida"
PREFIXO_AVISO = ">>> AVISO: "
#: Código de saída da etapa que terminou e gravou as saídas, mas não o manifesto.
CODIGO_FALHA_MANIFESTO = 4
MSG_MANIFESTO_FALHOU = (
    ">>> [FALHOU] manifesto da etapa {etapa}: {erro}. As saídas da etapa estão "
    "gravadas, só o manifesto falhou."
)
MSG_RELATORIO = (
    "Manifesto da rodada: manifesto.json na raiz da saída (rodada do run_all) e "
    "manifesto_prepare.json, com um manifesto_<etapa>.json na pasta de cada "
    "etapa. Dicionário {lexique}: {situacao}."
)
MSG_RELATORIO_LEXIQUE = "SHA-256 normalizado {hash}, {origem}"
MSG_RELATORIO_AUSENTE = "ausente na preparação"
MSG_RELATORIO_SEM_DICIONARIO = "sem registro"
LEXIQUE_PADRAO = MODELO_LEXIQUE.format(lang=LINGUA_PADRAO)


# ----------------------------------------------------------------------- hashes
def sha256_arquivo(caminho: str | Path) -> str:
    """Calcula o SHA-256 de um arquivo, lendo em blocos.

    Args:
        caminho: arquivo a ler.

    Returns:
        O hash em hexadecimal, 64 caracteres.

    Raises:
        ManifestoError: se o arquivo não existe ou não pode ser lido.
    """
    resumo = hashlib.sha256()
    try:
        with Path(caminho).open("rb") as arquivo:
            while bloco := arquivo.read(BLOCO_BYTES):
                resumo.update(bloco)
    except OSError as erro:
        raise ManifestoError(
            f"Não foi possível ler {Path(caminho).name} para o hash: {erro}"
        ) from erro
    return resumo.hexdigest()


def normalizar_lexique(dados: bytes) -> bytes:
    """Normaliza o conteúdo de um ``lexique`` para comparar dicionários.

    Tira o CR, descarta as linhas vazias e as repetidas e ordena as linhas
    pelos bytes. O resultado é o de ``tr -d '\\r' | grep -v '^$' |
    LC_ALL=C sort -u``, e cada linha termina em ``\\n``.

    Args:
        dados: bytes do arquivo.

    Returns:
        Os bytes normalizados, vazios se não restar nenhuma linha.
    """
    linhas = {linha for linha in dados.replace(b"\r", b"").split(b"\n") if linha}
    return b"".join(linha + b"\n" for linha in sorted(linhas))


def sha256_lexique_normalizado(caminho: str | Path) -> str:
    """Calcula o SHA-256 do ``lexique`` depois de ``normalizar_lexique``.

    Args:
        caminho: arquivo ``lexique_<lang>.txt``.

    Returns:
        O hash em hexadecimal.

    Raises:
        ManifestoError: se o arquivo não existe ou não pode ser lido.
    """
    try:
        dados = Path(caminho).read_bytes()
    except OSError as erro:
        raise ManifestoError(
            f"Não foi possível ler {Path(caminho).name} para o hash: {erro}"
        ) from erro
    return hashlib.sha256(normalizar_lexique(dados)).hexdigest()


def origem_lexique(hash_normalizado: str) -> str | None:
    """Diz de onde vem um ``lexique`` com hash normalizado conhecido.

    Args:
        hash_normalizado: resultado de ``sha256_lexique_normalizado``.

    Returns:
        A origem ("IRaMuTeQ 0.8 alpha 7" ou "labiia_lex 1.20.1"), ou None
        quando o hash não é um dos conhecidos.
    """
    return ORIGENS_LEXIQUE.get(hash_normalizado)


# ------------------------------------------------------------------ descrições
def descrever_arquivo(caminho: str | Path | None) -> dict[str, Any] | None:
    """Descreve um arquivo por nome, tamanho e SHA-256, sem a pasta.

    Args:
        caminho: arquivo, ou None quando a etapa não usa o arquivo.

    Returns:
        None sem caminho. ``{"nome", "ausente": True}`` se o arquivo não existe.
        Senão ``{"nome", "tamanho", "sha256"}``.

    Raises:
        ManifestoError: se o arquivo existe e não pode ser lido.
    """
    if caminho is None:
        return None
    return _descrever(Path(caminho))


def _descrever(arquivo: Path) -> dict[str, Any]:
    """Descreve um arquivo que pode não existir (ver ``descrever_arquivo``)."""
    if not arquivo.is_file():
        return {"nome": arquivo.name, "ausente": True}
    return {
        "nome": arquivo.name,
        "tamanho": arquivo.stat().st_size,
        "sha256": sha256_arquivo(arquivo),
    }


def descrever_lexique(caminho: str | Path) -> dict[str, Any]:
    """Descreve o ``lexique`` com o hash normalizado e a origem conhecida.

    Args:
        caminho: arquivo ``lexique_<lang>.txt``.

    Returns:
        O que ``descrever_arquivo`` traz, mais ``sha256_normalizado`` e
        ``origem`` (None se o hash não é conhecido). Arquivo ausente só leva
        nome e ``ausente``.

    Raises:
        ManifestoError: se o arquivo existe e não pode ser lido.
    """
    descricao = _descrever(Path(caminho))
    if descricao.get("ausente"):
        return descricao
    normalizado = sha256_lexique_normalizado(caminho)
    return {
        **descricao,
        "sha256_normalizado": normalizado,
        "origem": origem_lexique(normalizado),
    }


def descrever_dicionario(pasta: str | Path, lang: str) -> dict[str, Any]:
    """Descreve os três arquivos do dicionário do IRaMuTeQ de uma língua.

    Args:
        pasta: pasta dos dicionários.
        lang: sigla da língua (``pt``).

    Returns:
        ``{"lexique", "key_cfg", "expression"}``, cada um com a descrição do
        arquivo. O nome do arquivo ausente fica marcado, sem parar a rodada.

    Raises:
        ManifestoError: se um arquivo existe e não pode ser lido.
    """
    base = Path(pasta)
    return {
        "lexique": descrever_lexique(base / MODELO_LEXIQUE.format(lang=lang)),
        "key_cfg": _descrever(base / NOME_KEY_CFG),
        "expression": _descrever(base / MODELO_EXPRESSAO.format(lang=lang)),
    }


def _listar_arquivos_do_corpus(pasta: Path) -> list[Path]:
    """Lista os arquivos que o importador lê, por nome, sem subpastas."""
    return sorted(
        (
            p for p in pasta.iterdir()
            if p.is_file() and not p.name.startswith(PREFIXOS_DE_SISTEMA)
        ),
        key=lambda p: p.name,
    )


def _agregar(arquivos: Sequence[Mapping[str, Any]]) -> str:
    """Resume a lista de arquivos num hash só, na ordem em que vem.

    Cada linha é ``<sha256>  <nome>``, como no ``shasum -a 256``, e o hash é o
    SHA-256 do texto das linhas, UTF-8, cada uma terminada em ``\\n``.
    """
    texto = "".join(f"{a['sha256']}  {a['nome']}\n" for a in arquivos)
    return hashlib.sha256(texto.encode(CODIFICACAO)).hexdigest()


def descrever_pasta(pasta: str | Path, pseudonimizar: bool = False) -> dict[str, Any]:
    """Descreve o corpus por arquivo e por um hash agregado.

    Entram os arquivos do primeiro nível da pasta, como no importador do
    corpus: ocultos, travas ``~$`` e subpastas ficam fora. O agregado é o
    SHA-256 das linhas ``<sha256>  <nome>`` em ordem de nome (ver ``_agregar``),
    de modo que renomear um arquivo também muda o agregado.

    Com ``pseudonimizar`` (RN-45), o nome de cada arquivo vira o código da
    importação (``E01``, ``O01``, ver ``pseudonimos.mapear_arquivos``), a
    lista e o agregado seguem a ordem do código, e a descrição ganha
    ``"pseudonimizar": True``.

    Args:
        pasta: pasta do corpus.
        pseudonimizar: se o nome dos arquivos vira código.

    Returns:
        ``{"n_arquivos", "arquivos", "sha256_agregado"}``, com cada arquivo em
        ``{"nome", "tamanho", "sha256"}``. Pasta ausente devolve a lista vazia,
        o agregado None e ``"ausente": True``, para a rodada não parar.

    Raises:
        ManifestoError: se um arquivo da pasta não pode ser lido.
    """
    base = Path(pasta)
    if not base.is_dir():
        return {
            "ausente": True, "n_arquivos": 0, "arquivos": [],
            "sha256_agregado": None,
        }
    try:
        caminhos = _listar_arquivos_do_corpus(base)
    except OSError as erro:
        raise ManifestoError(f"Não foi possível listar o corpus: {erro}") from erro
    arquivos = [_descrever(caminho) for caminho in caminhos]
    if pseudonimizar:
        codigos = mapear_arquivos(arquivo["nome"] for arquivo in arquivos)
        arquivos = sorted(
            ({**arquivo, "nome": codigos[arquivo["nome"]]} for arquivo in arquivos),
            key=lambda arquivo: arquivo["nome"],
        )
    descricao: dict[str, Any] = {
        "n_arquivos": len(arquivos),
        "arquivos": arquivos,
        "sha256_agregado": _agregar(arquivos),
    }
    if pseudonimizar:
        descricao[CHAVE_PSEUDONIMIZAR] = True
    return descricao


def sha256_pasta(pasta: str | Path) -> str:
    """Calcula o SHA-256 agregado dos arquivos de uma pasta de corpus.

    Args:
        pasta: pasta do corpus.

    Returns:
        O hash agregado de ``descrever_pasta``.

    Raises:
        ManifestoError: se a pasta não existe ou um arquivo não pode ser lido.
    """
    descricao = descrever_pasta(pasta)
    if descricao.get("ausente"):
        raise ManifestoError(f"Pasta de corpus inexistente: {Path(pasta).name}")
    return descricao["sha256_agregado"]


def hashes_do_corpus(pasta: str | Path, pseudonimizar: bool = False) -> dict[str, str]:
    """SHA-256 de cada arquivo do corpus, pelo nome, para o ``prepared.json``.

    Args:
        pasta: pasta do corpus.
        pseudonimizar: se o nome vira o código (ver ``descrever_pasta``).

    Returns:
        Nome e SHA-256 de cada arquivo que o importador lê (ver
        ``descrever_pasta``). Pasta ausente devolve dicionário vazio.

    Raises:
        ManifestoError: se um arquivo da pasta não pode ser lido.
    """
    return {
        arquivo["nome"]: arquivo["sha256"]
        for arquivo in descrever_pasta(pasta, pseudonimizar)["arquivos"]
    }


def impressao_da_preparacao(pasta: str | Path) -> str | None:
    """Resume num hash o conteúdo da preparação que está na pasta.

    Entram os ``ARQUIVOS_DA_PREPARACAO``, o corpus, o ``lexique`` normalizado e
    as listas, cada um numa linha ``<sha256>  <nome>`` (ver ``_agregar``). Duas
    preparações iguais em pastas diferentes dão a mesma impressão (RNF-02).

    Args:
        pasta: pasta preparada, já com o ``prepared.json``.

    Returns:
        O hash em hexadecimal, ou None sem ``prepared.json`` legível.

    Raises:
        ManifestoError: se um dos arquivos não pode ser lido.
    """
    pasta = Path(pasta)
    info = ler_json(pasta / NOME_PREPARED)
    if info is None:
        return None
    linhas = [{"nome": nome, "sha256": sha256_arquivo(pasta / nome)}
              for nome in ARQUIVOS_DA_PREPARACAO if (pasta / nome).is_file()]
    corpus = info.get(CHAVE_HASHES_CORPUS)
    if isinstance(corpus, Mapping):
        linhas.append({"nome": "corpus", "sha256": _agregar(
            [{"nome": nome, "sha256": corpus[nome]} for nome in sorted(corpus)])})
    if "dictionaries" in info:
        lexique = Path(info["dictionaries"]) / MODELO_LEXIQUE.format(
            lang=info.get("lang", LINGUA_PADRAO))
        if lexique.is_file():
            linhas.append({"nome": "lexique",
                           "sha256": sha256_lexique_normalizado(lexique)})
    listas = _configuracao(info, {}) or {}
    linhas += [{"nome": nome, "sha256": lista["sha256"]}
               for nome, lista in listas.items() if lista and "sha256" in lista]
    return _agregar(linhas)


def preparacao_interrompida(pasta: str | Path) -> bool:
    """Diz se a preparação da pasta parou antes de gravar o manifesto dela.

    O ``run_prepare.py`` apaga o ``manifesto_prepare.json`` e o ``prepared.json``
    antes da primeira gravação e os grava por último. Sem o manifesto, a pasta
    ou não tem ``prepared.json`` ou tem um que já traz o hash do corpus, de uma
    versão que sempre grava os dois. A pasta de versão mais antiga, sem esse
    hash, não conta como interrompida.

    Args:
        pasta: pasta de saída do estudo.

    Returns:
        True se a preparação não chegou ao fim.
    """
    pasta = Path(pasta)
    if (pasta / NOME_MANIFESTO_PREPARACAO).is_file():
        return False
    info = ler_json(pasta / NOME_PREPARED)
    return info is None or CHAVE_HASHES_CORPUS in info


def avisos_corpus(info: Mapping[str, Any]) -> list[str]:
    """Confere se o corpus mudou depois da preparação.

    Compara o SHA-256 de cada arquivo da pasta do corpus com o que a
    preparação gravou no ``prepared.json``. O aviso não para a etapa. Na
    preparação pseudonimizada, a comparação e o aviso usam os códigos, e um
    arquivo novo no meio da ordem desloca os códigos seguintes, que aparecem
    como alterados.

    Args:
        info: conteúdo do ``prepared.json``.

    Returns:
        Um aviso com os arquivos alterados, novos e removidos, ou a lista vazia
        quando nada mudou ou quando a pasta preparada é de versão anterior,
        sem os hashes.

    Raises:
        ManifestoError: se um arquivo da pasta não pode ser lido.
    """
    anteriores = info.get(CHAVE_HASHES_CORPUS)
    if not isinstance(anteriores, Mapping):
        return []
    atuais = hashes_do_corpus(
        info["corpus_dir"], bool(info.get(CHAVE_PSEUDONIMIZAR, False)),
    )
    partes = [
        f"{rotulo}: {', '.join(nomes)}"
        for rotulo, nomes in (
            ("alterados", sorted(
                n for n in atuais.keys() & anteriores.keys()
                if atuais[n] != anteriores[n]
            )),
            ("novos", sorted(atuais.keys() - anteriores.keys())),
            ("removidos", sorted(anteriores.keys() - atuais.keys())),
        )
        if nomes
    ]
    if not partes:
        return []
    return [MSG_CORPUS_MUDOU.format(arquivos="; ".join(partes))]


def conferir_codigos_do_corpus(info: Mapping[str, Any]) -> None:
    """Para a etapa quando os códigos da preparação pseudonimizada se deslocam.

    Com ``"pseudonimizar": true`` no ``prepared.json`` (RN-45), um arquivo novo
    ou removido muda a numeração dos seguintes, e a chave e a matriz da
    preparação deixam de bater com o corpus relido. Também conta como troca o
    código cujo conteúdo de agora é o de outro código na preparação, sinal de
    arquivo novo e removido no mesmo grupo. Arquivo só alterado mantém os
    códigos e fica com o aviso de ``avisos_corpus``. Sem a opção, sem os
    hashes ou sem a pasta do corpus, nada é conferido aqui.

    Args:
        info: conteúdo do ``prepared.json``.

    Raises:
        PseudonimizacaoError: com os códigos novos, removidos e trocados.
        ManifestoError: se um arquivo da pasta não pode ser lido.
    """
    anteriores = info.get(CHAVE_HASHES_CORPUS)
    if (
        not info.get(CHAVE_PSEUDONIMIZAR)
        or not isinstance(anteriores, Mapping)
        or not Path(info["corpus_dir"]).is_dir()
    ):
        return
    atuais = hashes_do_corpus(info["corpus_dir"], True)
    conteudos_anteriores = set(anteriores.values())
    trocados = sorted(
        codigo for codigo in atuais.keys() & anteriores.keys()
        if atuais[codigo] != anteriores[codigo]
        and atuais[codigo] in conteudos_anteriores
    )
    partes = [
        f"{rotulo}: {', '.join(codigos)}"
        for rotulo, codigos in (
            ("novos", sorted(atuais.keys() - anteriores.keys())),
            ("removidos", sorted(anteriores.keys() - atuais.keys())),
            ("trocados", trocados),
        )
        if codigos
    ]
    if partes:
        raise PseudonimizacaoError(
            MSG_CODIGOS_DESLOCADOS.format(arquivos="; ".join(partes))
        )


# --------------------------------------------------------------------- versões
def versoes_pacotes(extras: Sequence[str] = ()) -> dict[str, str | None]:
    """Lê as versões dos pacotes Python pelo metadado, sem importá-los.

    Args:
        extras: distribuições a mais, que só uma etapa usa (a dos embeddings
            passa sentence-transformers, torch, transformers e tokenizers).
            Ficam fora de ``PACOTES_PYTHON`` para não mudar o manifesto das
            outras etapas.

    Returns:
        Versão de cada pacote de ``PACOTES_PYTHON`` e de ``extras``, em ordem
        alfabética, ou None quando não está instalado.
    """
    distribuicoes = {nome: PACOTES_PYTHON[nome] for nome in PACOTES_PYTHON}
    for nome in extras:
        distribuicoes.setdefault(nome, (nome,))
    versoes: dict[str, str | None] = {}
    for nome in sorted(distribuicoes):
        versoes[nome] = None
        for distribuicao in distribuicoes[nome]:
            try:
                versoes[nome] = importlib.metadata.version(distribuicao)
            except importlib.metadata.PackageNotFoundError:
                continue
            break
    return versoes


def versoes_r_do_registro(
    registro: Mapping[str, Any] | None,
) -> dict[str, str | None] | None:
    """Tira do registro da checagem as versões do R e dos pacotes R.

    O manifesto não chama o R: reaproveita o que a checagem do ambiente
    gravou em ``checagem_ambiente.json``.

    Args:
        registro: conteúdo do ``checagem_ambiente.json``, ou None.

    Returns:
        As versões sem a do Python, ou None quando o registro não traz dado do
        R (sem registro, checagem pulada ou formato inesperado).
    """
    versoes = (registro or {}).get("versoes")
    if not isinstance(versoes, Mapping):
        return None
    do_r = {n: v for n, v in versoes.items() if n != ROTULO_PYTHON}
    return do_r or None


def commit_git(raiz: str | Path) -> tuple[str | None, bool | None]:
    """Lê o commit do Git da raiz do pipeline, sem falhar fora de um clone.

    Args:
        raiz: pasta do pipeline.

    Returns:
        O commit (``git rev-parse HEAD``) e se há arquivo versionado alterado
        (``git status --porcelain --untracked-files=no`` não vazio). Sem o
        programa, fora de um clone ou em erro do Git, ``(None, None)``.
    """
    programa = shutil.which(GIT)
    if programa is None:
        return None, None
    try:
        commit = _rodar_git(programa, raiz, "rev-parse", "HEAD")
        alterado = _rodar_git(
            programa, raiz, "status", "--porcelain", "--untracked-files=no",
        )
    except (OSError, subprocess.SubprocessError):
        return None, None
    if not commit:
        return None, None
    return commit, bool(alterado)


def versao_do_pipeline(raiz: str | Path) -> str | None:
    """Lê a versão do pipeline no ``CITATION.cff``.

    É a da última versão publicada. Entre duas publicações, quem separa um
    código do outro é o commit.

    Args:
        raiz: pasta do pipeline.

    Returns:
        A versão, ou None sem o arquivo, sem o campo ou com o arquivo ilegível.
    """
    try:
        texto = (Path(raiz) / ARQUIVO_DA_VERSAO).read_text(encoding=CODIFICACAO)
    except (OSError, UnicodeDecodeError):
        return None
    achado = _VERSAO_RE.search(texto)
    return achado[1] if achado else None


def _rodar_git(programa: str, raiz: str | Path, *args: str) -> str:
    """Roda o Git em ``raiz`` e devolve a saída sem as pontas.

    Raises:
        subprocess.SubprocessError: se o Git sai com erro ou passa do tempo.
    """
    resposta = subprocess.run(
        [programa, *args], cwd=raiz, capture_output=True, text=True,
        encoding=CODIFICACAO, check=True, timeout=GIT_TEMPO_LIMITE_S,
    )
    return resposta.stdout.strip()


# ------------------------------------------------------- parâmetros e montagem
def resumir_lista(itens: Sequence[str] | None) -> dict[str, Any] | None:
    """Resume uma lista de rótulos pela quantidade e pelo SHA-256.

    O hash é o do texto dos itens, na ordem, separados por ``\\n``.

    Args:
        itens: rótulos, ou None quando o parâmetro não vale.

    Returns:
        ``{"quantidade", "sha256"}``, sem os itens, ou None.
    """
    if itens is None:
        return None
    texto = "\n".join(itens)
    return {
        "quantidade": len(itens),
        "sha256": hashlib.sha256(texto.encode(CODIFICACAO)).hexdigest(),
    }


def _itens_da_lista(valor: Any) -> list[str] | None:
    """Lê a lista de rótulos, da linha de comando (texto) ou já separada."""
    if valor is None:
        return None
    if isinstance(valor, str):
        valor = valor.split(SEPARADOR_DE_LISTA)
    return [str(item).strip() for item in valor if str(item).strip()]


def parametros_efetivos(
    argumentos: Mapping[str, Any] | Any,
) -> dict[str, Any]:
    """Tira da linha de comando os parâmetros efetivos, sem caminhos.

    Args:
        argumentos: ``argparse.Namespace`` já com os padrões aplicados, ou
            mapa equivalente.

    Returns:
        Os parâmetros fora de ``PARAMETROS_DE_CAMINHO``, em ordem de chave. Os
        de ``PARAMETROS_DE_ROTULOS`` saem como quantidade e hash, sem os
        rótulos. Os de ``PARAMETROS_SO_LIGADOS`` saem quando desligados.
    """
    dados = argumentos if isinstance(argumentos, Mapping) else vars(argumentos)
    efetivos: dict[str, Any] = {}
    for chave in sorted(dados):
        if chave in PARAMETROS_DE_CAMINHO:
            continue
        valor = dados[chave]
        if chave in PARAMETROS_SO_LIGADOS and not valor:
            continue
        if chave in PARAMETROS_DE_ROTULOS:
            valor = resumir_lista(_itens_da_lista(valor))
        efetivos[chave] = valor
    return efetivos


def nome_manifesto(etapa: str, variante: str | None = None) -> str:
    """Monta o nome do arquivo do manifesto de uma etapa.

    Args:
        etapa: nome da etapa (``chd``, ``prepare``, ``extras``).
        variante: o que separa chamadas na mesma pasta (subcomando do extras,
            termo do KWIC). Vira nome de arquivo como no CSV do KWIC: o que
            não é letra, dígito ou sublinhado vira ``_``, e o nome longo é
            cortado (``cortar_nome``).

    Returns:
        ``manifesto_<etapa>.json`` ou ``manifesto_<etapa>_<variante>.json``.
    """
    meio = ("" if variante is None
            else f"_{cortar_nome(_FORA_DO_NOME.sub('_', variante))}")
    return f"{PREFIXO_MANIFESTO}_{etapa}{meio}{SUFIXO_MANIFESTO}"


def caminho_relativo_manifesto(etapa: str, variante: str | None = None) -> str:
    """Dá o caminho do manifesto de uma etapa dentro da pasta de saída.

    Args:
        etapa: nome da etapa, uma chave de ``PASTA_DA_ETAPA``.
        variante: ver ``nome_manifesto``.

    Returns:
        O caminho relativo, com ``/``.

    Raises:
        ManifestoError: se a etapa não é conhecida.
    """
    if etapa not in PASTA_DA_ETAPA:
        raise ManifestoError(f"Etapa sem pasta de manifesto: {etapa}")
    pasta = PASTA_DA_ETAPA[etapa]
    nome = nome_manifesto(etapa, variante)
    return f"{pasta}/{nome}" if pasta else nome


def montar_manifesto(
    *,
    etapa: str,
    parametros: Mapping[str, Any],
    data: str,
    python: str,
    pacotes: Mapping[str, str | None],
    r: Mapping[str, str | None] | None,
    commit: str | None,
    commit_sujo: bool | None,
    versao_pipeline: str | None,
    corpus: Mapping[str, Any] | None = None,
    dicionario: Mapping[str, Any] | None = None,
    configuracao: Mapping[str, Any] | None = None,
    avisos: Sequence[str] = (),
    etapas: Sequence[Mapping[str, Any]] | None = None,
    identidade: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Junta as peças do manifesto num dicionário.

    A função não lê arquivo nem relógio: recebe tudo pronto.

    Args:
        etapa: nome da etapa, ou ``run_all`` no manifesto da raiz.
        parametros: parâmetros efetivos (ver ``parametros_efetivos``).
        data: data e hora ISO 8601 com fuso. Só entra na chave ``data``.
        python: versão do Python.
        pacotes: versões dos pacotes Python.
        r: versões do R e dos pacotes R, ou None.
        commit: commit do Git, ou None.
        commit_sujo: se há arquivo versionado alterado, ou None.
        versao_pipeline: versão do pipeline (``versao_do_pipeline``), ou None.
        corpus: descrição do corpus (``descrever_pasta``).
        dicionario: descrição do dicionário (``descrever_dicionario``).
        configuracao: descrição de cada arquivo de configuração do usuário.
        avisos: avisos da etapa, como texto.
        etapas: lista das etapas, só no manifesto da raiz.
        identidade: chaves que dizem de que preparação é o manifesto
            (``impressao`` na preparação, ``preparacao`` nas etapas).

    Returns:
        O manifesto.
    """
    manifesto: dict[str, Any] = {
        "etapa": etapa,
        "data": data,
        "versao_pipeline": versao_pipeline,
        "commit": commit,
        "commit_sujo": commit_sujo,
        "python": python,
        "pacotes": dict(pacotes),
        "r": dict(r) if r is not None else None,
        "parametros": dict(parametros),
        "corpus": dict(corpus) if corpus is not None else None,
        "dicionario": dict(dicionario) if dicionario is not None else None,
        "configuracao": dict(configuracao) if configuracao is not None else None,
        "avisos": list(avisos),
    }
    if etapas is not None:
        manifesto["etapas"] = [dict(e) for e in etapas]
    return {**manifesto, **(identidade or {})}


def gravar_manifesto(
    pasta: str | Path, nome: str, manifesto: Mapping[str, Any],
) -> Path:
    """Grava o manifesto em JSON ordenado, UTF-8, indentação 2 e ``\\n`` final.

    Args:
        pasta: pasta de saída da etapa. É criada se não existe.
        nome: nome do arquivo (ver ``nome_manifesto``).
        manifesto: conteúdo.

    Returns:
        O caminho do arquivo gravado.

    Raises:
        ManifestoError: se a pasta ou o arquivo não podem ser gravados.
    """
    destino = Path(pasta) / nome
    texto = json.dumps(
        manifesto, sort_keys=True, ensure_ascii=False, indent=INDENTACAO_JSON,
    ) + "\n"
    try:
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_text(texto, encoding=CODIFICACAO)
    except OSError as erro:
        raise ManifestoError(
            f"Não foi possível gravar {nome}: {erro}"
        ) from erro
    return destino


def agora_iso(agora: datetime | None = None) -> str:
    """Escreve a data e a hora do manifesto em ISO 8601, com fuso.

    Args:
        agora: instante com fuso, ou None para o relógio.

    Returns:
        Texto ``2026-12-14T10:00:00-03:00``, até os segundos.
    """
    instante = agora or datetime.now().astimezone()
    return instante.isoformat(timespec="seconds")


# --------------------------------------------------------------- aviso e registro
def ler_json(caminho: str | Path) -> dict[str, Any] | None:
    """Lê um arquivo JSON de objeto, sem falhar quando ele não serve.

    Args:
        caminho: arquivo JSON.

    Returns:
        O objeto, ou None se o arquivo não existe, não é JSON ou não é um
        objeto.
    """
    try:
        dados = json.loads(Path(caminho).read_text(encoding=CODIFICACAO))
    except (OSError, ValueError):
        return None
    return dados if isinstance(dados, dict) else None


def avisos_dicionario(
    preparada: str | Path, dicionario: Mapping[str, Any] | None,
) -> list[str]:
    """Confere se o ``lexique`` em uso é o da preparação.

    Compara o SHA-256 normalizado do ``lexique`` que a etapa lê (o do caminho
    de ``prepared.json``) com o registrado no ``manifesto_prepare.json``. O
    aviso não para a rodada.

    Args:
        preparada: pasta preparada, com o ``manifesto_prepare.json``.
        dicionario: descrição do dicionário em uso (``descrever_dicionario``),
            ou None quando não há como descrevê-lo.

    Returns:
        Os avisos, vazia quando os dois ``lexique`` coincidem. Há aviso quando
        a pasta não tem manifesto da preparação (preparada por versão
        anterior), quando o manifesto não registra o hash, quando o arquivo
        sumiu e quando o hash difere. Nenhum aviso traz caminho.
    """
    if dicionario is None:
        return []
    atual = dicionario["lexique"]
    nome = atual["nome"]
    registrado = ler_json(Path(preparada) / NOME_MANIFESTO_PREPARACAO)
    if registrado is None:
        return [MSG_MANIFESTO_AUSENTE.format(nome=NOME_MANIFESTO_PREPARACAO)]
    anterior = (registrado.get("dicionario") or {}).get("lexique") or {}
    hash_anterior = anterior.get("sha256_normalizado")
    if not hash_anterior:
        return [MSG_MANIFESTO_SEM_LEXIQUE.format(
            nome=NOME_MANIFESTO_PREPARACAO, lexique=nome,
        )]
    origem_anterior = anterior.get("origem") or ORIGEM_DESCONHECIDA
    if atual.get("ausente"):
        return [MSG_LEXIQUE_SUMIU.format(
            lexique=nome, anterior=hash_anterior, origem_anterior=origem_anterior,
        )]
    if atual["sha256_normalizado"] == hash_anterior:
        return []
    return [MSG_LEXIQUE_DIFERE.format(
        lexique=nome,
        atual=atual["sha256_normalizado"],
        origem_atual=atual.get("origem") or ORIGEM_DESCONHECIDA,
        anterior=hash_anterior,
        origem_anterior=origem_anterior,
    )]


def formatar_avisos(avisos: Sequence[str]) -> list[str]:
    """Põe em cada aviso o marcador ``>>>`` que o ``run_all.py`` repassa.

    Args:
        avisos: textos dos avisos.

    Returns:
        As linhas para o console, uma por aviso.
    """
    return [f"{PREFIXO_AVISO}{aviso}" for aviso in avisos]


def _configuracao(
    info: Mapping[str, Any], arquivos: Mapping[str, str | Path | None],
) -> dict[str, Any] | None:
    """Descreve os arquivos de configuração do usuário da preparação e extras."""
    preparo = info.get("preprocess")
    if not isinstance(preparo, Mapping) and not arquivos:
        return None
    preparo = preparo if isinstance(preparo, Mapping) else {}
    descricoes: dict[str, Any] = {
        chave: descrever_arquivo(preparo.get(chave))
        for chave in CONFIGURACAO_DO_PREPARO
    }
    descricoes.update({chave: descrever_arquivo(c) for chave, c in arquivos.items()})
    return descricoes


def _dicionario_da_preparacao(preparada: Path) -> dict[str, Any] | None:
    """Copia o dicionário que o ``manifesto_prepare.json`` registrou.

    Returns:
        A descrição, com ``fonte`` igual a ``FONTE_PREPARACAO``, ou None se a
        pasta não tem manifesto da preparação legível ou ele não traz o
        dicionário.
    """
    registrado = ler_json(preparada / NOME_MANIFESTO_PREPARACAO) or {}
    dicionario = registrado.get("dicionario")
    if not isinstance(dicionario, Mapping):
        return None
    return {**dicionario, "fonte": FONTE_PREPARACAO}


def registrar_etapa(
    etapa: str,
    argumentos: Mapping[str, Any] | Any,
    preparada: str | Path,
    *,
    variante: str | None = None,
    comparar: bool = True,
    le_dicionario: bool = True,
    arquivos: Mapping[str, str | Path | None] | None = None,
    pacotes_extras: Sequence[str] = (),
    avisos_da_etapa: Sequence[str] = (),
    identidade: Mapping[str, Any] | None = None,
    raiz: str | Path = RAIZ_PIPELINE,
    agora: datetime | None = None,
) -> tuple[Path, list[str]]:
    """Grava o manifesto de uma etapa na pasta da saída dela.

    O dicionário, o corpus e a configuração saem do ``prepared.json``, ou seja,
    o que a etapa de fato lê. As versões do R vêm do ``checagem_ambiente.json``
    da pasta, quando existe.

    Args:
        etapa: nome da etapa, uma chave de ``PASTA_DA_ETAPA``.
        argumentos: parâmetros da linha de comando, já com os padrões.
        preparada: pasta preparada (a saída da preparação).
        variante: separa chamadas que gravam na mesma pasta.
        comparar: se confere o ``lexique`` com o da preparação. A própria
            preparação passa False, porque é ela que registra.
        le_dicionario: se a etapa carrega o dicionário. Com False (CHD, AFC,
            similitude e as outras que só leem a matriz da preparação), o
            campo ``dicionario`` traz o que o ``manifesto_prepare.json``
            registrou, com ``fonte`` igual a ``preparação``, e não há
            comparação nem aviso.
        arquivos: arquivos de configuração além dos da preparação (por exemplo
            ``{"lexicon": caminho}``), descritos por nome e hash.
        pacotes_extras: distribuições cuja versão entra só no manifesto desta
            etapa (ver ``versoes_pacotes``).
        avisos_da_etapa: frases que a própria etapa já escreveu no console.
            Ficam no campo ``avisos`` do arquivo, depois das conferências
            daqui, e não voltam no retorno, para não sair duas vezes.
        identidade: chaves da impressão, que só a preparação passa. As etapas
            levam em ``preparacao`` a impressão do ``manifesto_prepare.json``.
        raiz: pasta do pipeline, onde o Git é consultado.
        agora: instante do registro, ou None para o relógio.

    Returns:
        O caminho do manifesto e os avisos das conferências daqui, que também
        ficam no campo ``avisos`` do arquivo. Sem ``prepared.json`` não há
        dicionário nem corpus a descrever, e o manifesto sai sem eles e sem aviso.

    Raises:
        ManifestoError: se um arquivo não pode ser lido ou o manifesto não pode
            ser gravado.
    """
    pasta = Path(preparada)
    info = ler_json(pasta / NOME_PREPARED)
    avisos: list[str] = []
    dicionario = corpus = None
    if info is None:
        info = {}
    else:
        if le_dicionario and "dictionaries" in info:
            dicionario = {
                **descrever_dicionario(
                    info["dictionaries"], info.get("lang", LINGUA_PADRAO),
                ),
                "fonte": FONTE_EM_USO,
            }
        if "corpus_dir" in info:
            corpus = descrever_pasta(
                info["corpus_dir"], bool(info.get(CHAVE_PSEUDONIMIZAR, False)),
            )
        if comparar and le_dicionario:
            avisos.extend(avisos_dicionario(pasta, dicionario))
    if not le_dicionario:
        dicionario = _dicionario_da_preparacao(pasta)
    if etapa != ETAPA_PREPARACAO:
        da_preparacao = ler_json(pasta / NOME_MANIFESTO_PREPARACAO) or {}
        identidade = {
            CHAVE_PREPARACAO: da_preparacao.get(CHAVE_IMPRESSAO),
            CHAVE_PREPARACAO_DESDE: (da_preparacao.get(CHAVE_IMPRESSAO_DESDE)
                                     or da_preparacao.get("data")),
        }
    identidade = {**(identidade or {}), **cores.para_o_manifesto()}
    commit, sujo = commit_git(raiz)
    dados = montar_manifesto(
        etapa=etapa,
        parametros=parametros_efetivos(argumentos),
        data=agora_iso(agora),
        python=platform.python_version(),
        pacotes=versoes_pacotes(pacotes_extras),
        r=versoes_r_do_registro(ler_json(pasta / NOME_REGISTRO_AMBIENTE)),
        commit=commit,
        commit_sujo=sujo,
        versao_pipeline=versao_do_pipeline(raiz),
        corpus=corpus,
        dicionario=dicionario,
        configuracao=_configuracao(info, arquivos or {}),
        avisos=[*avisos, *avisos_da_etapa],
        identidade=identidade,
    )
    caminho = gravar_manifesto(
        pasta / PASTA_DA_ETAPA[etapa], nome_manifesto(etapa, variante), dados,
    )
    return caminho, avisos


def registrar_rodada(
    argumentos: Mapping[str, Any] | Any,
    saida: str | Path,
    etapas: Sequence[Mapping[str, Any]],
    *,
    registro: Mapping[str, Any] | None = None,
    raiz: str | Path = RAIZ_PIPELINE,
    agora: datetime | None = None,
) -> Path:
    """Grava o ``manifesto.json`` da raiz da saída, com a lista das etapas.

    O corpus e a configuração saem dos argumentos do ``run_all.py``, e o
    dicionário do ``prepared.json`` da saída, quando a preparação chegou a
    gravá-lo. Corpus ou dicionário ausentes não param a gravação.

    Args:
        argumentos: argumentos do ``run_all.py``, já com os padrões.
        saida: pasta de saída da rodada.
        etapas: uma por passo, com ``etapa`` (nome do passo), ``ok`` e
            ``manifesto`` (caminho relativo à saída, ou None).
        registro: registro da checagem do ambiente (em memória), de onde saem
            as versões do R.
        raiz: pasta do pipeline, onde o Git é consultado.
        agora: instante do registro, ou None para o relógio.

    Returns:
        O caminho do ``manifesto.json``. O campo ``avisos`` reúne, sem repetir,
        os avisos dos manifestos das etapas.

    Raises:
        ManifestoError: se um arquivo não pode ser lido ou o manifesto não pode
            ser gravado.
    """
    pasta = Path(saida)
    dados_args = argumentos if isinstance(argumentos, Mapping) else vars(argumentos)
    info = ler_json(pasta / NOME_PREPARED) or {}
    dicionario = (
        {
            **descrever_dicionario(
                info["dictionaries"], info.get("lang", LINGUA_PADRAO),
            ),
            "fonte": FONTE_EM_USO,
        }
        if "dictionaries" in info else None
    )
    configuracao = {
        chave: descrever_arquivo(dados_args.get(chave) or None)
        for chave in CONFIGURACAO_DO_PREPARO
    }
    avisos: list[str] = []
    lista: list[dict[str, Any]] = []
    for etapa in etapas:
        relativo = etapa.get("manifesto")
        if relativo is not None and not (pasta / relativo).is_file():
            relativo = None
        lista.append(
            {"etapa": etapa["etapa"], "ok": etapa["ok"], "manifesto": relativo}
        )
        if relativo is not None:
            doc = ler_json(pasta / relativo) or {}
            avisos.extend(a for a in doc.get("avisos", []) if a not in avisos)
    commit, sujo = commit_git(raiz)
    dados = montar_manifesto(
        etapa=ETAPA_RODADA,
        parametros=parametros_efetivos(dados_args),
        data=agora_iso(agora),
        python=platform.python_version(),
        pacotes=versoes_pacotes(),
        r=versoes_r_do_registro(registro),
        commit=commit,
        commit_sujo=sujo,
        versao_pipeline=versao_do_pipeline(raiz),
        corpus=descrever_pasta(
            dados_args["corpus"],
            bool(dados_args.get(CHAVE_PSEUDONIMIZAR, False)),
        ),
        dicionario=dicionario,
        configuracao=configuracao,
        avisos=avisos,
        etapas=lista,
    )
    return gravar_manifesto(pasta, NOME_MANIFESTO_RODADA, dados)


def descrever_manifesto(registrado: Mapping[str, Any]) -> str:
    """Escreve a frase do relatório sobre o manifesto e o dicionário.

    Args:
        registrado: conteúdo do ``manifesto_prepare.json``.

    Returns:
        A frase que aponta o manifesto e traz o hash normalizado do
        ``lexique`` com a origem, ou diz que o arquivo faltou na preparação.
    """
    lexique = (registrado.get("dicionario") or {}).get("lexique") or {}
    nome = lexique.get("nome", LEXIQUE_PADRAO)
    if lexique.get("sha256_normalizado"):
        situacao = MSG_RELATORIO_LEXIQUE.format(
            hash=lexique["sha256_normalizado"],
            origem=lexique.get("origem") or ORIGEM_DESCONHECIDA,
        )
    elif lexique.get("ausente"):
        situacao = MSG_RELATORIO_AUSENTE
    else:
        situacao = MSG_RELATORIO_SEM_DICIONARIO
    return MSG_RELATORIO.format(lexique=nome, situacao=situacao)


def registrar_etapa_cli(
    etapa: str,
    argumentos: Mapping[str, Any] | Any,
    preparada: str | Path,
    **opcoes: Any,
) -> tuple[int, list[str]]:
    """Registra a etapa para um ``run_*.py``, sem deixar o erro virar traceback.

    Args:
        etapa: nome da etapa (ver ``registrar_etapa``).
        argumentos: parâmetros da linha de comando, já com os padrões.
        preparada: pasta preparada.
        **opcoes: demais opções de ``registrar_etapa``.

    Returns:
        O código de saída e as linhas para o console. Com sucesso, 0 e os
        avisos já com o marcador ``>>>``. Se ``registrar_etapa`` levanta
        ``ManifestoError``, ``CODIGO_FALHA_MANIFESTO`` e uma linha que diz que
        as saídas da etapa estão gravadas e só o manifesto falhou. O
        ``run_all.py`` repassa a linha, que começa com ``>>>``.
    """
    try:
        _, avisos = registrar_etapa(etapa, argumentos, preparada, **opcoes)
    except ManifestoError as erro:
        return CODIGO_FALHA_MANIFESTO, [
            MSG_MANIFESTO_FALHOU.format(etapa=etapa, erro=erro)
        ]
    return 0, formatar_avisos(avisos)
