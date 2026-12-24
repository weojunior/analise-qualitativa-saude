"""Aceite: a saída da interface é a do terminal, arquivo por arquivo.

Roda a análise completa do corpus sintético pela fila da interface e depois o
comando equivalente que a tela mostra, na mesma pasta, e compara tudo. Precisa
do dicionário real e do R, como os outros testes que dependem deles.
"""

from __future__ import annotations

import hashlib
import os
import re
import shutil
import subprocess
import time
from pathlib import Path

import pytest

from aqs_interface import estudos, rodadas
from aqs_interface.ambiente import Ambiente
from aqs_interface.configuracao import Configuracao
from aqs_interface.execucao import Executor
from labiialex_pipeline import preflight

DICT_ENV = "LABIIALEX_DICT"
REQUIRE_R_ENV = "AQS_EXIGIR_R"
ESPERA = 600
OPCOES = {"n_classes": 3, "k": 3, "kwic": "comida,enjoo"}
#: Só a hora muda entre as duas rodadas.
HORA = re.compile(
    rb"\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}(:\d{2})?(\.\d+)?([+-]\d{2}:?\d{2}|Z)?"
    rb"|\d{2}/\d{2}/\d{4}( \S+)? \d{2}:\d{2}(:\d{2})?")
BINARIOS = {".png", ".npy"}


@pytest.fixture
def com_dicionario_e_r() -> None:
    """Pula sem o dicionário real ou sem o R, ou falha com ``AQS_EXIGIR_R=1``."""
    pasta = Path(os.environ.get(DICT_ENV) or "/nada").expanduser()
    if not (pasta / "lexique_pt.txt").is_file():
        pytest.skip("dicionário real fora do CI")
    motivo = preflight.missing_r_reason(preflight.query_r())
    if motivo:
        if os.environ.get(REQUIRE_R_ENV) == "1":
            pytest.fail(motivo)
        pytest.skip(motivo)


def _resumir(pasta: Path) -> dict[str, str]:
    """SHA-256 de cada arquivo, com a hora mascarada nos de texto."""
    resumos = {}
    for caminho in sorted(p for p in pasta.rglob("*") if p.is_file()):
        dados = caminho.read_bytes()
        if caminho.suffix not in BINARIOS:
            dados = HORA.sub(b"HORA", dados)
        resumos[caminho.relative_to(pasta).as_posix()] = (
            hashlib.sha256(dados).hexdigest())
    return resumos


def test_interface_output_equals_the_terminal(
    com_dicionario_e_r: None, tmp_path: Path,
) -> None:
    """RNF-05 Mesmas opções, mesmos arquivos, pela tela ou pelo terminal."""
    estudo = estudos.abrir_exemplo(tmp_path / "exemplo")
    rodadas.garantir_primeira(estudo)
    rodada = rodadas.listar(estudo)[0]
    executor = Executor(Ambiente(Configuracao(tmp_path / "config.json")))
    try:
        tarefa = executor.enfileirar(estudo, rodada, "run_all", OPCOES)
        limite = time.monotonic() + ESPERA
        while tarefa["fim"] is None and time.monotonic() < limite:
            time.sleep(0.2)
            tarefa = executor.descrever_tarefa(tarefa["id"])
    finally:
        executor.encerrar()
    assert tarefa["situacao"] == "concluida", tarefa["mensagem"]
    assert {p["situacao"] for p in tarefa["passos"]} == {"concluido"}

    pela_tela = shutil.move(rodada.saida, tmp_path / "pela_tela")
    pelo_terminal = subprocess.run(
        tarefa["comando_terminal"], shell=True, capture_output=True, text=True,
        check=False, timeout=ESPERA)
    assert pelo_terminal.returncode == 0, pelo_terminal.stdout[-2000:]

    um, dois = _resumir(Path(pela_tela)), _resumir(rodada.saida)
    assert um.keys() == dois.keys()
    assert [nome for nome in um if um[nome] != dois[nome]] == []
    assert len(um) > 40
