#!/usr/bin/env python3
"""Explorador interativo em HTML local estático. Fora do run_all.py.

Uso:
    python run_explorador.py --prepared OUT_DIR

Lê o que as etapas já gravaram em ``OUT_DIR`` (similitude, CHD e LDA), sem
reler o corpus, o dicionário nem o R, e grava um HTML de um arquivo, com CSS,
JS e dados embutidos, que abre por duplo clique, sem servidor e sem rede.
Etapa que não gravou os arquivos vira painel omitido, com aviso.

Saídas em ``OUT_DIR/explorador/``:
    explorador.html            rede de similitude, classes da CHD e tópicos
                               da LDA, com as formas do corpus
    manifesto_explorador.json

O HTML traz formas do corpus (lemas), nunca texto de UCE. Fica na pasta de
saída, fora do Git. O console mostra só contagens, caminhos e avisos.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
from labiialex_pipeline import explorador, manifesto  # noqa: E402
from labiialex_pipeline.errors import (  # noqa: E402
    EXIT_PIPELINE_ERROR, ExploradorError, PipelineError,
)
from labiialex_pipeline.pasta_preparada import ler_pasta_preparada  # noqa: E402
from labiialex_pipeline.saida_etapa import abrir_etapa  # noqa: E402

#: Nome da etapa no manifesto e pasta da saída.
ETAPA = "explorador"
PASTA_DA_SAIDA = "explorador"
ARQUIVO_HTML = "explorador.html"
#: Teto do HTML, em bytes. Acima dele o arquivo é gravado com aviso.
TETO_DO_HTML = 20 * 1024 * 1024
BYTES_POR_KB = 1024
AVISO_LGPD = (
    ">>> AVISO: o explorador.html traz formas do corpus (lemas da rede, das "
    "classes e dos tópicos), inclusive nome próprio que tenha escapado da "
    "anonimização. Mantenha a pasta de saída fora do Git e não compartilhe "
    "o arquivo."
)


def main() -> int:
    """Ponto de entrada: explorador em HTML da pasta preparada."""
    parser = argparse.ArgumentParser(
        description="Explorador interativo em HTML local estático (fora do "
                    "run_all)")
    parser.add_argument("--prepared", required=True,
                        help="pasta gravada pelo run_prepare.py, com as "
                             "saídas das etapas")
    args = parser.parse_args()

    try:
        codigo = _executar(args)
    except PipelineError as erro:
        print(f"ERRO: {erro}", file=sys.stderr)
        return EXIT_PIPELINE_ERROR
    if codigo == 0:
        codigo, linhas = manifesto.registrar_etapa_cli(
            ETAPA, args, Path(args.prepared), le_dicionario=False)
        for linha in linhas:
            print(linha)
    return codigo


def _executar(args: argparse.Namespace) -> int:
    """Confere as entradas, monta o HTML e grava.

    Tudo o que pode parar a etapa é conferido antes de criar a pasta
    ``explorador``: pasta preparada, caminhos de saída e os arquivos lidos.

    Args:
        args: argumentos da linha de comando.

    Returns:
        0. O manifesto é gravado pelo ``main``.

    Raises:
        PipelineError: entrada ausente ou inválida.
    """
    prepared = Path(args.prepared)
    ler_pasta_preparada(prepared)
    out_dir = prepared / PASTA_DA_SAIDA
    _conferir_saidas(out_dir)
    dados = explorador.montar_dados(prepared)
    conteudo = explorador.montar_html(dados).encode(explorador.CODIFICACAO)

    abrir_etapa(ETAPA, prepared)
    (out_dir / ARQUIVO_HTML).write_bytes(conteudo)
    _imprimir(dados, len(conteudo), out_dir)
    return 0


def _conferir_saidas(out_dir: Path) -> None:
    """Para quando a pasta ``explorador`` ou o HTML não podem ser gravados.

    Args:
        out_dir: pasta ``explorador``.

    Raises:
        ExploradorError: ``explorador`` existe e não é pasta, ou o HTML existe
            e não é arquivo.
    """
    if out_dir.exists() and not out_dir.is_dir():
        raise ExploradorError(f"{out_dir} existe e não é uma pasta; remova ou "
                              "renomeie antes de rodar o explorador")
    caminho = out_dir / ARQUIVO_HTML
    if caminho.exists() and not caminho.is_file():
        raise ExploradorError(f"{caminho} existe e não é um arquivo; remova ou "
                              "renomeie antes de rodar o explorador")


def _imprimir(dados: dict[str, Any], tamanho: int, out_dir: Path) -> None:
    """Mostra no console só contagens, o tamanho, o caminho e os avisos.

    Args:
        dados: o que ``explorador.montar_dados`` devolve.
        tamanho: bytes do HTML.
        out_dir: pasta ``explorador``.
    """
    partes = []
    if dados["similitude"] is not None:
        partes.append(f"similitude com {len(dados['similitude']['nos'])} formas "
                      f"e {len(dados['similitude']['arestas'])} ligações")
    if dados["chd"] is not None:
        partes.append(f"CHD com {len(dados['chd']['classes'])} classes e "
                      f"{len(dados['chd']['termos'])} formas características")
    if dados["lda"] is not None:
        topicos = {t["topico"] for t in dados["lda"]["termos"]}
        partes.append(f"LDA com {len(topicos)} tópicos")
    print(f"Explorador: {'; '.join(partes)}")
    print(f"HTML de {tamanho / BYTES_POR_KB:.0f} KB em {out_dir / ARQUIVO_HTML}")
    for aviso in dados["avisos"]:
        print(f">>> AVISO: {aviso}")
    if tamanho > TETO_DO_HTML:
        print(f">>> AVISO: o HTML tem {tamanho / BYTES_POR_KB:.0f} KB, acima do "
              f"teto de {TETO_DO_HTML / BYTES_POR_KB:.0f} KB; o navegador pode "
              "ficar lento.")
    print(AVISO_LGPD)


if __name__ == "__main__":
    raise SystemExit(main())
