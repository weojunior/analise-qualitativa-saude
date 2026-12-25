#!/usr/bin/env python3
"""Tópicos por embeddings das UCEs (B6-1, RN-41). Fora do run_all.py.

Uso:
    python run_embeddings.py --prepared OUT_DIR --k 6 [--modelo PASTA]
        [--threads 1] [--sem-vetores]

Lê ``uce_texts.csv`` e ``dtm.csv`` da preparação (e ``chd/chd_classes.csv``,
quando existe e é da preparação atual), codifica cada UCE com o modelo local
``paraphrase-multilingual-MiniLM-L12-v2`` (baixado antes pelo
``baixar_modelo_embeddings.py``; sem rede aqui), agrupa os vetores em K tópicos
pelo k-means e tira os termos de cada tópico pelo qui-quadrado sobre a matriz.

Saídas em ``OUT_DIR/embeddings/``:
    topicos_embeddings.csv                 uce_id, topico, similaridade
    topicos_embeddings_termos.csv          topico, rank, forma, qui2, sinal,
                                           n_topico, n_total
    topicos_embeddings_rotulos.csv         topico, n_uce, rotulo, termos
    topicos_embeddings_similaridade.csv    topico_a, topico_b, cosseno
    topicos_embeddings_similaridade.png    mapa de calor do CSV de mesmo nome
    topicos_embeddings_representativas.csv topico, rank, uce_id, similaridade
    topicos_embeddings.json                modelo, parâmetros e contagens
    vetores.npy, vetores_ids.csv           os vetores (dado sensível; não
                                           gravados com --sem-vetores)
    manifesto_embeddings.json

Nenhum texto de UCE vai para as saídas nem para o console.

Requer as dependências de ``requirements_embeddings.txt`` (sentence-transformers
e torch), fora do ``requirements.txt``. Esse ambiente não tem o matplotlib, e a
figura sai então pelo Python do programa: o de ``LABIIALEX_PYTHON``, que a
interface preenche, ou o do ``.venv`` da pasta. Sem nenhum dos dois, a etapa
termina com um aviso e sem a figura.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import os
import subprocess
import sys
import time
import unicodedata
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
from labiialex_pipeline.modelo_embeddings import (  # noqa: E402
    DISTRIBUICOES_DO_MODELO,
    carregar_codificador,
    fixar_modo_offline,
    pasta_padrao_do_modelo,
)

# Antes de qualquer importação do huggingface_hub e do transformers.
fixar_modo_offline()

import numpy as np  # noqa: E402

from labiialex_pipeline import cores, manifesto  # noqa: E402
from labiialex_pipeline.argtypes import positive_int  # noqa: E402
from labiialex_pipeline.embeddings import (  # noqa: E402
    ALGORITMO,
    MAX_ITERACOES,
    N_INICIOS,
    SEMENTE,
    TOLERANCIA,
    Codificador,
    agrupar,
    centroides_dos_topicos,
    codificar_uces,
    conferir_k,
    numerar_topicos,
    rand_ajustado_contra_chd,
    representativas,
    separar_textos,
    similaridade_ao_centroide,
    similaridade_entre_topicos,
    termos_dos_topicos,
)
from labiialex_pipeline.errors import (  # noqa: E402
    EXIT_PIPELINE_ERROR,
    EmbeddingError,
    PipelineError,
)
from labiialex_pipeline.pasta_preparada import ler_pasta_preparada  # noqa: E402
from labiialex_pipeline.saida_etapa import abrir_etapa, avisar  # noqa: E402
from labiialex_pipeline.rotulos import rotular_classes  # noqa: E402
from labiialex_pipeline.situacao_etapas import (  # noqa: E402
    FORA_DO_RELATORIO,
    descrever,
    procurar,
    situar_etapas,
)

#: Nome da etapa no manifesto e pasta das saídas.
ETAPA = "embeddings"
PASTA_DA_SAIDA = "embeddings"
#: Arquivos lidos da pasta preparada.
ARQUIVO_DOS_TEXTOS = "uce_texts.csv"
ARQUIVO_DA_MATRIZ = "dtm.csv"
ARQUIVO_DA_CHD = Path("chd") / "chd_classes.csv"
COLUNA_ID = "uce_id"
COLUNA_TEXTO = "texto"
COLUNA_CLASSE = "classe_py"
#: Arquivos gravados.
ARQUIVO_TOPICOS = "topicos_embeddings.csv"
ARQUIVO_TERMOS = "topicos_embeddings_termos.csv"
ARQUIVO_ROTULOS = "topicos_embeddings_rotulos.csv"
ARQUIVO_SIMILARIDADE = "topicos_embeddings_similaridade.csv"
ARQUIVO_REPRESENTATIVAS = "topicos_embeddings_representativas.csv"
ARQUIVO_JSON = "topicos_embeddings.json"
ARQUIVO_DA_FIGURA = "topicos_embeddings_similaridade.png"
ARQUIVO_VETORES = "vetores.npy"
ARQUIVO_IDS_DOS_VETORES = "vetores_ids.csv"
SAIDAS: tuple[str, ...] = (
    ARQUIVO_TOPICOS, ARQUIVO_TERMOS, ARQUIVO_ROTULOS, ARQUIVO_SIMILARIDADE,
    ARQUIVO_DA_FIGURA, ARQUIVO_REPRESENTATIVAS, ARQUIVO_JSON, ARQUIVO_VETORES,
    ARQUIVO_IDS_DOS_VETORES,
)
#: Colunas dos CSV.
COLUNAS_TOPICOS = ("uce_id", "topico", "similaridade")
COLUNAS_TERMOS = ("topico", "rank", "forma", "qui2", "sinal", "n_topico", "n_total")
COLUNAS_ROTULOS = ("topico", "n_uce", "rotulo", "termos")
COLUNAS_SIMILARIDADE = ("topico_a", "topico_b", "cosseno")
COLUNAS_REPRESENTATIVAS = ("topico", "rank", "uce_id", "similaridade")
COLUNAS_IDS_DOS_VETORES = ("uce_id",)
#: Separador e fim de linha dos CSV.
SEPARADOR = ";"
FIM_DE_LINHA = "\n"
#: Casas dos cossenos e da inércia nos CSV e no JSON, e do qui-quadrado.
CASAS = 6
CASAS_QUI2 = 3
#: Forma normal dos ids lidos da matriz e da CHD.
FORMA_NORMAL = "NFC"
RAIZ = Path(__file__).resolve().parent
#: Python com o matplotlib, para desenhar a figura fora deste ambiente.
VARIAVEL_DO_PYTHON = "LABIIALEX_PYTHON"
PYTHON_DO_PROGRAMA = RAIZ / ".venv" / "bin" / "python"
TEMPO_DA_FIGURA = 120
AVISO_SEM_FIGURA = (
    "a figura da semelhança entre os tópicos não foi gravada, porque este ambiente "
    f"não tem o matplotlib. Ponha em {VARIAVEL_DO_PYTHON} o Python do programa e "
    f"rode de novo. Os números estão em {ARQUIVO_SIMILARIDADE}."
)
#: Aviso sobre os vetores gravados.
AVISO_VETORES = (
    "embeddings/vetores.npy guarda um vetor por UCE, derivado do texto: é dado "
    "sensível (o texto pode ser em parte reconstruído). Não o versione nem o "
    "compartilhe, e apague a pasta da rodada ao terminar; use --sem-vetores "
    "para não gravá-lo."
)
#: Aviso da comparação que fica de fora, com a frase de ``descrever``.
AVISO_SEM_A_CHD = (
    "os tópicos não foram comparados com a CHD: {motivo} Depois, rode "
    "de novo o run_embeddings.py para ter a comparação."
)


def main() -> int:
    """Ponto de entrada: tópicos por embeddings da pasta preparada."""
    parser = argparse.ArgumentParser(
        description="Tópicos por embeddings das UCEs (fora do run_all)")
    parser.add_argument("--prepared", required=True,
                        help="pasta gravada pelo run_prepare.py")
    parser.add_argument("--k", type=int, required=True,
                        help="número de tópicos, de 2 a min(50, UCEs com texto - 1)")
    parser.add_argument("--modelo", default=None,
                        help="pasta do modelo baixado (padrão: ~/.cache/aqs/"
                             "modelos/<id>/<revisão>)")
    parser.add_argument("--threads", type=positive_int, default=1,
                        help="threads do torch (padrão 1, que repete o "
                             "resultado na mesma máquina)")
    parser.add_argument("--sem-vetores", action="store_true",
                        help="não grava vetores.npy nem vetores_ids.csv")
    args = parser.parse_args()

    avisos: list[str] = []
    try:
        codigo = _executar(args, avisos)
    except PipelineError as erro:
        print(f"ERRO: {erro}", file=sys.stderr)
        return EXIT_PIPELINE_ERROR
    if codigo == 0:
        codigo, linhas = manifesto.registrar_etapa_cli(
            ETAPA, args, Path(args.prepared), le_dicionario=False,
            pacotes_extras=DISTRIBUICOES_DO_MODELO, avisos_da_etapa=avisos,
        )
        for linha in linhas:
            print(linha)
    return codigo


def _executar(args: argparse.Namespace, avisos: list[str]) -> int:
    """Confere as entradas, codifica, agrupa e grava as saídas.

    Tudo o que pode parar a etapa é conferido antes de criar a pasta
    ``embeddings``: pasta preparada, textos, K, matriz, CHD, caminhos de
    saída e modelo.

    Args:
        args: argumentos da linha de comando, já com os padrões.
        avisos: recebe os avisos da etapa, para o manifesto.

    Returns:
        0. O manifesto é gravado pelo ``main``.

    Raises:
        PipelineError: entrada ausente ou inválida, K fora da faixa, modelo
            ausente ou com hash errado, ou dependência ausente.
    """
    prepared = Path(args.prepared)
    ler_pasta_preparada(prepared, exigidos=(ARQUIVO_DOS_TEXTOS, ARQUIVO_DA_MATRIZ))
    ids, textos, sem_texto = separar_textos(_ler_textos(prepared / ARQUIVO_DOS_TEXTOS))
    conferir_k(args.k, len(ids))
    matriz, formas, ids_da_matriz = _ler_matriz(prepared / ARQUIVO_DA_MATRIZ)
    classes = _classes_da_chd_atual(prepared, avisos)
    out_dir = prepared / PASTA_DA_SAIDA
    _conferir_saidas(out_dir)
    pasta_modelo = (Path(args.modelo).expanduser() if args.modelo
                    else pasta_padrao_do_modelo())
    codificador: Codificador = carregar_codificador(pasta_modelo, args.threads)

    inicio = time.perf_counter()
    vetores, n_blocos = codificar_uces(textos, codificador)
    segundos = time.perf_counter() - inicio
    agrupamento = agrupar(vetores, args.k)
    topicos = numerar_topicos(agrupamento.rotulos)
    centroides = centroides_dos_topicos(vetores, topicos, args.k)
    similaridades = similaridade_ao_centroide(vetores, centroides, topicos)
    termos, _ = termos_dos_topicos(matriz, formas, ids_da_matriz, ids, topicos,
                                   args.k)
    tamanhos = {t: int((topicos == t).sum()) for t in range(1, args.k + 1)}
    rotulos = rotular_classes(termos, tamanhos)
    rand, n_rand = (rand_ajustado_contra_chd(ids, topicos, classes)
                    if classes is not None else (None, 0))
    bytes_dos_vetores = _bytes_npy(vetores)

    abrir_etapa(ETAPA, prepared)
    _gravar_csv(out_dir / ARQUIVO_TOPICOS, COLUNAS_TOPICOS, [
        (uce, int(t), _fmt(s)) for uce, t, s in zip(ids, topicos, similaridades)])
    _gravar_csv(out_dir / ARQUIVO_TERMOS, COLUNAS_TERMOS, [
        (t, rank, termo.form, round(termo.chi2, CASAS_QUI2), termo.sign,
         termo.n_in_class, termo.n_total)
        for t in range(1, args.k + 1)
        for rank, termo in enumerate(termos[t], start=1)])
    _gravar_csv(out_dir / ARQUIVO_ROTULOS, COLUNAS_ROTULOS, [
        (r.classe, r.n_uce, r.rotulo, r.termos) for r in rotulos])
    _gravar_csv(out_dir / ARQUIVO_SIMILARIDADE, COLUNAS_SIMILARIDADE, [
        (a, b, _fmt(c)) for a, b, c in similaridade_entre_topicos(centroides)])
    if sem_figura := _desenhar(out_dir):
        avisar(avisos, sem_figura)
    _gravar_csv(out_dir / ARQUIVO_REPRESENTATIVAS, COLUNAS_REPRESENTATIVAS, [
        (t, rank, uce, _fmt(s)) for t, rank, uce, s
        in representativas(ids, topicos, similaridades)])
    removidos = _gravar_vetores(out_dir, ids, bytes_dos_vetores, args.sem_vetores)
    resumo = _resumo(args, codificador, vetores, n_blocos, sem_texto, tamanhos,
                     agrupamento.inercia, agrupamento.iteracoes, rand, n_rand,
                     bytes_dos_vetores)
    (out_dir / ARQUIVO_JSON).write_text(
        json.dumps(resumo, ensure_ascii=False, indent=2) + FIM_DE_LINHA,
        encoding="utf-8")

    _imprimir(resumo, segundos, out_dir, removidos)
    return 0


def _desenhar(out_dir: Path) -> str | None:
    """Grava a figura da semelhança a partir dos CSV já gravados.

    Args:
        out_dir: pasta ``embeddings``.

    Returns:
        O aviso de que a figura não saiu, ou None.
    """
    (out_dir / ARQUIVO_DA_FIGURA).unlink(missing_ok=True)
    try:
        from labiialex_pipeline.figuras_classes import desenhar_pasta_dos_embeddings
    except ModuleNotFoundError:
        return _desenhar_com_outro_python(out_dir)
    return desenhar_pasta_dos_embeddings(out_dir)


def _desenhar_com_outro_python(out_dir: Path) -> str | None:
    """Desenha com o Python do programa, que tem o matplotlib."""
    python = os.environ.get(VARIAVEL_DO_PYTHON) or str(PYTHON_DO_PROGRAMA)
    # lida aqui também, para o manifesto. A inválida já avisou e não vai adiante
    ambiente = {k: v for k, v in os.environ.items()
                if k != cores.ENV or cores.escolha() != cores.ORIGINAL}
    try:
        feito = subprocess.run(
            [python, "-m", "labiialex_pipeline.figuras_classes",
             str(out_dir.resolve())],
            cwd=RAIZ, env=ambiente, capture_output=True, text=True, encoding="utf-8",
            errors="replace", timeout=TEMPO_DA_FIGURA, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return AVISO_SEM_FIGURA
    if feito.returncode != 0:
        return AVISO_SEM_FIGURA
    return feito.stdout.strip() or None


def _ler_textos(caminho: Path) -> list[tuple[str, str]]:
    """Lê o ``uce_texts.csv`` (``uce_id;texto``).

    Args:
        caminho: o arquivo.

    Returns:
        Os pares (``uce_id``, texto), na ordem do arquivo.

    Raises:
        EmbeddingError: falta uma das duas colunas, o arquivo não é UTF-8, ou
            um ``uce_id`` aparece duas vezes. A mensagem não traz texto.
    """
    try:
        with caminho.open(encoding="utf-8", newline="") as arquivo:
            leitor = csv.DictReader(arquivo, delimiter=SEPARADOR)
            faltam = [c for c in (COLUNA_ID, COLUNA_TEXTO)
                      if c not in (leitor.fieldnames or [])]
            if faltam:
                raise EmbeddingError(f"falta a coluna {', '.join(faltam)} em {caminho}")
            linhas = [(linha[COLUNA_ID] or "", linha[COLUNA_TEXTO] or "")
                      for linha in leitor]
    except (UnicodeDecodeError, csv.Error) as erro:
        raise EmbeddingError(f"{caminho} não é um CSV UTF-8 legível") from erro
    vistos: set[str] = set()
    for posicao, (uce_id, _) in enumerate(linhas, start=2):
        chave = unicodedata.normalize(FORMA_NORMAL, uce_id)
        if chave in vistos:
            raise EmbeddingError(f"{caminho} tem uce_id repetido na linha {posicao}")
        vistos.add(chave)
    return linhas


def _ler_matriz(caminho: Path) -> tuple[np.ndarray, list[str], list[str]]:
    """Lê o ``dtm.csv`` da preparação (``uce_id`` e uma coluna por forma).

    Args:
        caminho: o arquivo.

    Returns:
        A matriz, as formas (em NFC) e os ``uce_id`` (em NFC) das linhas.

    Raises:
        EmbeddingError: arquivo vazio ou ilegível, forma repetida, ou célula
            que não é inteiro. A mensagem não diz a forma.
    """
    try:
        with caminho.open(encoding="utf-8", newline="") as arquivo:
            linhas = list(csv.reader(arquivo, delimiter=SEPARADOR))
    except (UnicodeDecodeError, csv.Error) as erro:
        raise EmbeddingError(f"{caminho} não é um CSV UTF-8 legível") from erro
    if not linhas or len(linhas[0]) < 2:
        raise EmbeddingError(f"{caminho} está vazio ou sem formas")
    formas = [unicodedata.normalize(FORMA_NORMAL, f) for f in linhas[0][1:]]
    if len(set(formas)) != len(formas):
        raise EmbeddingError(f"{caminho} tem a mesma forma em mais de uma coluna")
    try:
        matriz = np.array([[int(c) for c in linha[1:]] for linha in linhas[1:]],
                          dtype=np.int64).reshape(len(linhas) - 1, len(formas))
    except ValueError as erro:
        raise EmbeddingError(
            f"{caminho} tem célula que não é número inteiro ou linha com "
            "número de colunas diferente do cabeçalho") from erro
    ids = [unicodedata.normalize(FORMA_NORMAL, linha[0]) for linha in linhas[1:]]
    return matriz, formas, ids


def _classes_da_chd_atual(prepared: Path, avisos: list[str]) -> dict[str, int] | None:
    """Lê as classes da CHD, ou avisa quando ela não é da preparação atual.

    A conferência é a dos manifestos, sem a das tabelas, porque o ambiente desta
    etapa não tem o pandas.

    Args:
        prepared: pasta preparada.
        avisos: recebe o aviso da comparação que fica de fora.

    Returns:
        O resultado de ``_ler_classes_da_chd``, ou None quando a CHD é de outra
        preparação ou não chegou ao fim.

    Raises:
        EmbeddingError: ver ``_ler_classes_da_chd``.
    """
    caminho = prepared / ARQUIVO_DA_CHD
    chd = procurar(situar_etapas(prepared), "chd")
    if caminho.is_file() and chd is not None and chd.situacao in FORA_DO_RELATORIO:
        avisar(avisos, AVISO_SEM_A_CHD.format(motivo=descrever(chd)))
        return None
    return _ler_classes_da_chd(caminho)


def _ler_classes_da_chd(caminho: Path) -> dict[str, int] | None:
    """Lê a classe da CHD de cada UCE, quando a CHD foi feita.

    Args:
        caminho: o ``chd/chd_classes.csv``.

    Returns:
        A ``classe_py`` de cada ``uce_id`` (em NFC), ou None sem o arquivo.

    Raises:
        EmbeddingError: o arquivo existe e não é UTF-8 legível, falta
            coluna, ou a classe não é inteiro.
    """
    if not caminho.is_file():
        return None
    try:
        with caminho.open(encoding="utf-8", newline="") as arquivo:
            leitor = csv.DictReader(arquivo, delimiter=SEPARADOR)
            faltam = [c for c in (COLUNA_ID, COLUNA_CLASSE)
                      if c not in (leitor.fieldnames or [])]
            if faltam:
                raise EmbeddingError(
                    f"falta a coluna {', '.join(faltam)} em {caminho}")
            linhas = [(linha[COLUNA_ID], linha[COLUNA_CLASSE]) for linha in leitor]
    except (UnicodeDecodeError, csv.Error) as erro:
        raise EmbeddingError(f"{caminho} não é um CSV UTF-8 legível") from erro
    try:
        return {unicodedata.normalize(FORMA_NORMAL, uce): int(classe)
                for uce, classe in linhas}
    except (TypeError, ValueError) as erro:
        raise EmbeddingError(
            f"{caminho} tem classe que não é número inteiro") from erro


def _conferir_saidas(out_dir: Path) -> None:
    """Para quando a pasta ``embeddings`` ou uma saída não pode ser gravada.

    Args:
        out_dir: pasta ``embeddings``.

    Raises:
        EmbeddingError: ``embeddings`` existe e não é pasta, ou uma saída
            existe e não é arquivo.
    """
    if out_dir.exists() and not out_dir.is_dir():
        raise EmbeddingError(f"{out_dir} existe e não é uma pasta; remova ou "
                             "renomeie antes de rodar os embeddings")
    for nome in SAIDAS:
        caminho = out_dir / nome
        if caminho.exists() and not caminho.is_file():
            raise EmbeddingError(f"{caminho} existe e não é um arquivo; remova ou "
                                 "renomeie antes de rodar os embeddings")


def _fmt(valor: float) -> str:
    """Formata um cosseno com ``CASAS`` casas, sem ``-0``.

    Args:
        valor: o número.

    Returns:
        O texto com ponto decimal.
    """
    texto = f"{valor:.{CASAS}f}"
    return texto[1:] if texto.startswith("-") and float(texto) == 0 else texto


def _gravar_csv(caminho: Path, colunas: tuple[str, ...], linhas: list[Any]) -> None:
    """Grava um CSV com ``;``, UTF-8 e LF, pelo ``csv.writer``.

    Args:
        caminho: arquivo de saída.
        colunas: cabeçalho.
        linhas: as linhas, já formatadas.
    """
    with caminho.open("w", encoding="utf-8", newline="") as arquivo:
        escritor = csv.writer(arquivo, delimiter=SEPARADOR, lineterminator=FIM_DE_LINHA)
        escritor.writerow(colunas)
        escritor.writerows(linhas)


def _bytes_npy(vetores: np.ndarray) -> bytes:
    """Os bytes do ``vetores.npy`` (float32, sem pickle).

    Args:
        vetores: os vetores das UCEs.

    Returns:
        O conteúdo do arquivo ``.npy``.
    """
    buffer = io.BytesIO()
    np.save(buffer, np.ascontiguousarray(vetores, dtype=np.float32),
            allow_pickle=False)
    return buffer.getvalue()


def _gravar_vetores(
    out_dir: Path, ids: list[str], conteudo: bytes, sem_vetores: bool,
) -> list[str]:
    """Grava os vetores e os ids, ou apaga os de uma rodada anterior.

    Args:
        out_dir: pasta ``embeddings``.
        ids: ``uce_id`` de cada linha dos vetores.
        conteudo: bytes do ``vetores.npy``.
        sem_vetores: se não deve gravar.

    Returns:
        Os nomes dos arquivos de vetores de uma rodada anterior apagados (só
        com ``sem_vetores``).
    """
    vetores, nomes = out_dir / ARQUIVO_VETORES, out_dir / ARQUIVO_IDS_DOS_VETORES
    if sem_vetores:
        removidos = [c.name for c in (vetores, nomes) if c.is_file()]
        for nome in removidos:
            (out_dir / nome).unlink()
        return removidos
    vetores.write_bytes(conteudo)
    _gravar_csv(nomes, COLUNAS_IDS_DOS_VETORES, [(uce,) for uce in ids])
    return []


def _resumo(
    args: argparse.Namespace, codificador: Codificador, vetores: np.ndarray,
    n_blocos: list[int], sem_texto: list[str], tamanhos: dict[int, int],
    inercia: float, iteracoes: int, rand: float | None, n_rand: int,
    bytes_dos_vetores: bytes,
) -> dict[str, Any]:
    """Monta o JSON da etapa, só com números, hashes e identidade do modelo.

    Args:
        args: argumentos da linha de comando.
        codificador: o codificador usado (de onde sai a ``descricao``).
        vetores: os vetores das UCEs com texto.
        n_blocos: blocos de cada UCE.
        sem_texto: ids das UCEs sem texto (só a contagem entra).
        tamanhos: UCEs de cada tópico.
        inercia: inércia do k-means.
        iteracoes: iterações do k-means.
        rand: Rand ajustado contra a CHD, ou None.
        n_rand: UCEs comparadas com a CHD.
        bytes_dos_vetores: conteúdo do ``vetores.npy``.

    Returns:
        O dicionário, com as chaves na ordem de gravação.
    """
    return {
        "modelo": codificador.descricao,
        "k": args.k,
        "algoritmo": ALGORITMO,
        "n_init": N_INICIOS,
        "semente": SEMENTE,
        "max_iter": MAX_ITERACOES,
        "tol": TOLERANCIA,
        "iteracoes": iteracoes,
        "inercia": round(inercia, CASAS),
        "threads": args.threads,
        "dimensao": int(vetores.shape[1]),
        "capacidade_do_bloco": int(codificador.capacidade),
        "n_uce_com_texto": len(n_blocos),
        "n_uce_sem_texto": len(sem_texto),
        "n_uce_mais_de_um_bloco": sum(n > 1 for n in n_blocos),
        "n_blocos": sum(n_blocos),
        "tamanhos": {str(t): n for t, n in tamanhos.items()},
        "rand_ajustado_chd": rand,
        "n_uce_comparadas_chd": n_rand,
        "vetores_gravados": not args.sem_vetores,
        "sha256_vetores_npy": hashlib.sha256(bytes_dos_vetores).hexdigest(),
    }


def _imprimir(
    resumo: dict[str, Any], segundos: float, out_dir: Path, removidos: list[str],
) -> None:
    """Mostra no console só contagens, tempo e caminhos.

    Args:
        resumo: o JSON da etapa.
        segundos: tempo da codificação.
        out_dir: pasta ``embeddings``.
        removidos: arquivos de vetores de rodada anterior apagados.
    """
    print(f"UCEs com texto: {resumo['n_uce_com_texto']}; sem texto: "
          f"{resumo['n_uce_sem_texto']}; com mais de um bloco: "
          f"{resumo['n_uce_mais_de_um_bloco']}")
    print(f"Codificação: {resumo['n_uce_com_texto']} UCEs em {segundos:.1f} s "
          f"({resumo['threads']} thread(s))")
    print(f"K = {resumo['k']}; UCEs por tópico: "
          + ", ".join(f"{t}: {n}" for t, n in resumo["tamanhos"].items()))
    if resumo["rand_ajustado_chd"] is not None:
        print(f"Rand ajustado contra a CHD: {resumo['rand_ajustado_chd']} "
              f"({resumo['n_uce_comparadas_chd']} UCEs)")
    for nome in removidos:
        print(f"Apagado {out_dir / nome} de rodada anterior (--sem-vetores).")
    print(f"Saídas em {out_dir}")
    if resumo["vetores_gravados"]:
        for linha in manifesto.formatar_avisos([AVISO_VETORES]):
            print(linha)


if __name__ == "__main__":
    raise SystemExit(main())
