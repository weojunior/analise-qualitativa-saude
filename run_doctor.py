#!/usr/bin/env python3
"""Passo zero: confere o ambiente antes da análise, sem alterar nada.

Uso:
    python run_doctor.py [--corpus PASTA] [--out PASTA] [--dictionaries DIR] \
        [--rscripts DIR] [--paridade]

Imprime cada verificação com o nível (FALHA, AVISO, NÃO VERIFICADO ou OK), a
evidência e as etapas do run_all.py que ela alcança, e um resumo por etapa no
fim. Termina com código 1 quando há FALHA e 0 caso contrário.

Com --paridade, também refaz as saídas do ca e do textometry com o R local,
numa pasta temporária apagada no fim, e compara com as gravadas em
tests/fixtures/synth, como o run_all.py faz antes de cada estudo. Paridade
divergente ou erro do R também terminam com código 1.

Os módulos labiialex_pipeline/doctor.py e preflight.py são carregados pelo
caminho do arquivo, sem passar pelo __init__ do pacote, que importa numpy e
scipy. Assim o diagnóstico roda mesmo quando essas dependências faltam, que é
quando ele mais serve.
"""

from __future__ import annotations

import argparse
import importlib.util
import sys
import tempfile
from pathlib import Path
from types import ModuleType

PACKAGE_DIR = Path(__file__).resolve().parent / "labiialex_pipeline"
DOCTOR_PATH = PACKAGE_DIR / "doctor.py"
DOCTOR_MODULE_NAME = "labiialex_doctor"
PREFLIGHT_PATH = PACKAGE_DIR / "preflight.py"
PREFLIGHT_MODULE_NAME = "labiialex_preflight"
EXIT_FAIL = 1
EXIT_ERROR = 2

#: Opções dos arquivos de configuração do estudo, com o que cada um traz. O
#: nome é o do parâmetro de ``doctor.run_checks`` e o do run_prepare.py.
CONFIG_FILE_OPTIONS: tuple[tuple[str, str], ...] = (
    ("stopwords", "stopwords"),
    ("synonyms", "sinônimos"),
    ("expressions", "expressões"),
)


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


def load_preflight() -> ModuleType:
    """Carrega o preflight.py sem executar o __init__ do pacote.

    Returns:
        O módulo preflight.

    Raises:
        ImportError: se o arquivo não puder ser carregado.
    """
    return load_module(PREFLIGHT_PATH, PREFLIGHT_MODULE_NAME)


def build_parser() -> argparse.ArgumentParser:
    """Monta o parser da linha de comando.

    Returns:
        O parser com as opções do diagnóstico.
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
    for option, what in CONFIG_FILE_OPTIONS:
        parser.add_argument(
            f"--{option}", default=None,
            help=f"arquivo de {what} do estudo. Confere RTF e UTF-8, como no "
                 "config_med",
        )
    parser.add_argument(
        "--paridade", action="store_true",
        help="refaz as saídas do ca e do textometry com o R local, numa pasta "
             "temporária apagada no fim, e compara com as gravadas",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    """Roda o diagnóstico e imprime o relatório.

    Args:
        argv: argumentos da linha de comando. Padrão: sys.argv.

    Returns:
        1 se houver FALHA ou, com --paridade, paridade divergente ou erro do
        R. 2 se o diagnóstico não terminar. 0 nos demais.
    """
    args = build_parser().parse_args(argv)
    doctor = load_doctor()
    try:
        checks = doctor.run_checks(
            corpus=args.corpus, out=args.out,
            dictionaries=args.dictionaries, rscripts=args.rscripts,
            **{option: getattr(args, option) for option, _ in CONFIG_FILE_OPTIONS},
        )
    except OSError as exc:
        print(f"[FALHA] O diagnóstico não terminou: {exc}", file=sys.stderr)
        return EXIT_ERROR
    print(doctor.format_report(checks))
    code = doctor.exit_code(checks)
    if args.paridade:
        preflight = load_preflight()
        with tempfile.TemporaryDirectory() as work_dir:
            parity = preflight.run_parity(Path(work_dir))
        print()
        print(preflight.format_parity(parity))
        if parity.blocks and code != EXIT_FAIL:
            code = EXIT_FAIL
            print(f"Código de saída {code}, pela paridade.")
    return code


if __name__ == "__main__":
    raise SystemExit(main())
