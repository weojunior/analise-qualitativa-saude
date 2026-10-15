#!/usr/bin/env python3
"""Passo zero: confere o ambiente antes da análise, sem alterar nada.

Uso:
    python run_doctor.py [--corpus PASTA] [--out PASTA] [--dictionaries DIR] \
        [--rscripts DIR]

Imprime cada verificação com o nível (FALHA, AVISO, NÃO VERIFICADO ou OK), a
evidência e as etapas do run_all.py que ela alcança, e um resumo por etapa no
fim. Termina com código 1 quando há FALHA e 0 caso contrário.

O módulo labiialex_pipeline/doctor.py é carregado pelo caminho do arquivo, sem
passar pelo __init__ do pacote, que importa numpy e scipy. Assim o diagnóstico
roda mesmo quando essas dependências faltam, que é quando ele mais serve.
"""

from __future__ import annotations

import argparse
import importlib.util
import sys
from pathlib import Path
from types import ModuleType

PACKAGE_DIR = Path(__file__).resolve().parent / "labiialex_pipeline"
DOCTOR_PATH = PACKAGE_DIR / "doctor.py"
DOCTOR_MODULE_NAME = "labiialex_doctor"
EXIT_ERROR = 2


def load_module(path: Path, module_name: str) -> ModuleType:
    """Carrega um módulo do pacote pelo caminho, sem o __init__ do pacote.

    Args:
        path: arquivo do módulo. Ele só pode importar a biblioteca padrão.
        module_name: nome registrado em sys.modules.

    Returns:
        O módulo carregado.

    Raises:
        ImportError: se o arquivo não puder ser carregado.
    """
    spec = importlib.util.spec_from_file_location(module_name, path)
    if spec is None or spec.loader is None:
        raise ImportError(f"Não foi possível carregar {path}")
    module = importlib.util.module_from_spec(spec)
    # O dataclass procura o módulo em sys.modules durante a definição da classe.
    sys.modules[module_name] = module
    spec.loader.exec_module(module)
    return module


def load_doctor() -> ModuleType:
    """Carrega o doctor.py sem executar o __init__ do pacote.

    Returns:
        O módulo doctor.

    Raises:
        ImportError: se o arquivo não puder ser carregado.
    """
    return load_module(DOCTOR_PATH, DOCTOR_MODULE_NAME)


def build_parser() -> argparse.ArgumentParser:
    """Monta o parser da linha de comando.

    Returns:
        O parser com as quatro opções do diagnóstico.
    """
    parser = argparse.ArgumentParser(
        description="Diagnóstico somente leitura do ambiente do pipeline",
    )
    parser.add_argument(
        "--corpus", default=None,
        help="pasta do corpus. Conta arquivos por formato sem ler o conteúdo",
    )
    parser.add_argument(
        "--out", default=None, help="pasta de saída que será usada no run_all.py",
    )
    parser.add_argument(
        "--dictionaries", default=None,
        help="dicionários do IRaMuTeQ. Padrão: LABIIALEX_DICT ou "
             "../extracted/internal/dictionaries",
    )
    parser.add_argument(
        "--rscripts", default=None,
        help="Rscripts do IRaMuTeQ. Padrão: LABIIALEX_RSCRIPTS ou "
             "../extracted/internal/Rscripts",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    """Roda o diagnóstico e imprime o relatório.

    Args:
        argv: argumentos da linha de comando. Padrão: sys.argv.

    Returns:
        1 se houver FALHA, 2 se o diagnóstico não terminar, 0 nos demais.
    """
    args = build_parser().parse_args(argv)
    doctor = load_doctor()
    try:
        checks = doctor.run_checks(
            corpus=args.corpus, out=args.out,
            dictionaries=args.dictionaries, rscripts=args.rscripts,
        )
    except OSError as exc:
        print(f"[FALHA] O diagnóstico não terminou: {exc}", file=sys.stderr)
        return EXIT_ERROR
    print(doctor.format_report(checks))
    return doctor.exit_code(checks)


if __name__ == "__main__":
    raise SystemExit(main())
