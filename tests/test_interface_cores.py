# Requisitos: RF-07, RN-20, RNF-09
"""Testes da escolha de cores na interface: rotas, gravação e tarefas."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from aqs_interface.ambiente import Ambiente
from aqs_interface.configuracao import Configuracao
from aqs_interface.cores import CoresDaInterface
from labiialex_pipeline import cores
from test_interface_apoio import gravar_chd
from test_interface_servidor import (  # noqa: F401  (são fixtures)
    Cliente, cliente, estudo, servidor)

VINHO = {**cores.ORIGINAL.para_json(), "principal": "#7b1e3a", "acima": "#7b1e3a"}


@pytest.fixture(autouse=True)
def sem_variavel(monkeypatch: pytest.MonkeyPatch) -> None:
    """A escolha de quem roda os testes não entra neles."""
    monkeypatch.delenv(cores.ENV, raising=False)


# ------------------------------------------------------------------------ rotas


def test_ver_cores_traz_a_original_e_as_paletas(cliente: Cliente) -> None:
    """RF-07 A página recebe as paletas prontas do servidor, de um lugar só."""
    status, dito = cliente.api("GET", "cores")
    assert status == 200
    assert dito["escolha"] == cores.ORIGINAL.para_json()
    assert dito["original"] is True
    assert [p["id"] for p in dito["paletas"]] == [p.id for p in cores.PALETAS]
    assert dito["previa"]["intensidade"] == list(cores.INTENSIDADE_ORIGINAL)
    assert dito["previa"]["avisos"] == []


def test_gravar_cores_vale_na_hora(cliente: Cliente, tmp_path: Path) -> None:
    """RF-07 A escolha é gravada ao lado da configuração e muda o estado."""
    assert cliente.api("GET", "estado")[1]["cores"]["tons"] is None
    status, dito = cliente.api("PUT", "cores", VINHO)
    assert (status, dito["original"]) == (200, False)
    assert json.loads((tmp_path / "cores.json").read_text()) == VINHO
    estado = cliente.api("GET", "estado")[1]["cores"]
    assert estado["escolha"] == VINHO
    assert estado["tons"] is None, "as classes não mudaram, e a tela também não"
    trocada = {**VINHO, "classes": ["#7b1e3a", *VINHO["classes"][1:]]}
    cliente.api("PUT", "cores", trocada)
    tons = cliente.api("GET", "estado")[1]["cores"]["tons"]
    assert len(tons["claro"]) == len(tons["escuro"]) == 10


def test_voltar_as_originais_tira_o_arquivo(cliente: Cliente, tmp_path: Path) -> None:
    """RF-07 Sem arquivo, as tarefas rodam como antes de a escolha existir."""
    cliente.api("PUT", "cores", VINHO)
    status, dito = cliente.api("PUT", "cores", cores.ORIGINAL.para_json())
    assert (status, dito["original"]) == (200, True)
    assert not (tmp_path / "cores.json").exists()


@pytest.mark.parametrize("corpo", [
    {}, {**VINHO, "principal": "vinho"}, {**VINHO, "principal": "#7b1e3aff"},
    {**VINHO, "classes": VINHO["classes"][:9]}, {**VINHO, "extra": 1},
    {**VINHO, "abaixo": "red;}</style>"}, {**VINHO, "classes": [["#000000"]] * 10},
])
@pytest.mark.parametrize("rota", [("PUT", "cores"), ("POST", "cores/previa")])
def test_cor_invalida_nao_e_gravada(
    cliente: Cliente, tmp_path: Path, rota: tuple[str, str], corpo: Any,
) -> None:
    """RF-07 RNF-09 Só o hexadecimal de 6 dígitos passa, e nada fica gravado."""
    status, dito = cliente.api(*rota, corpo)
    assert status == 400
    assert "Traceback" not in dito["erro"]
    assert not (tmp_path / "cores.json").exists()


def test_gravar_cores_exige_a_sessao(servidor: Any, tmp_path: Path) -> None:
    """RNF-09 As guardas das outras rotas valem para esta."""
    assert Cliente(servidor).api("PUT", "cores", VINHO)[0] == 403
    assert not (tmp_path / "cores.json").exists()


def test_previa_nao_grava(cliente: Cliente, tmp_path: Path) -> None:
    status, dito = cliente.api("POST", "cores/previa", {**VINHO, "abaixo": "#ffffff"})
    assert status == 200
    assert dito["contorno"]["abaixo"] is True
    assert dito["tinta"]["abaixo"] == cores.TINTA
    assert any("clara" in aviso for aviso in dito["avisos"])
    assert not (tmp_path / "cores.json").exists()


def test_figura_do_teste_muda_de_cor_sem_reabrir(
    cliente: Cliente, estudo: dict[str, Any],
) -> None:
    """RF-07 O desenho feito no servidor usa a cor de agora, e não a da abertura."""
    pasta = Path(estudo["caminho"]) / "rodadas" / estudo["rodadas"][0]["id"]
    gravar_chd(pasta / "teste_classes" / "k3", classes=3)
    rota = (f"/api/estudos/{estudo['id']}/rodadas/{estudo['rodadas'][0]['id']}"
            "/teste-classes/figura")
    antes = cliente.pedir("GET", rota)[2]
    cliente.api("PUT", "cores", VINHO)
    depois = cliente.pedir("GET", rota)[2]
    assert depois.startswith(b"\x89PNG") and depois != antes
    cliente.api("PUT", "cores", cores.ORIGINAL.para_json())
    assert cliente.pedir("GET", rota)[2] == antes


# ---------------------------------------------------------------------- tarefas


def test_tarefas_levam_a_variavel(tmp_path: Path) -> None:
    """RF-07 A etapa e o comando do terminal recebem o mesmo arquivo."""
    configuracao = Configuracao(tmp_path / "minha pasta" / "interface.json")
    ambiente = Ambiente(configuracao)
    assert cores.ENV not in ambiente.montar_variaveis()
    CoresDaInterface(configuracao).gravar(VINHO)
    arquivo = str(tmp_path / "minha pasta" / "cores.json")
    assert ambiente.montar_variaveis()[cores.ENV] == arquivo
    assert ambiente.listar_trocadas()[cores.ENV] == arquivo


def test_variavel_de_quem_abriu_vale_ate_a_pessoa_escolher(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """RF-07 Com a variável no terminal, voltar às originais também funciona."""
    de_fora = tmp_path / "fora.json"
    de_fora.write_text(json.dumps(VINHO), encoding="utf-8")
    monkeypatch.setenv(cores.ENV, str(de_fora))
    da_vez = CoresDaInterface(Configuracao(tmp_path / "aqs" / "interface.json"))
    assert da_vez.ler()[0].para_json() == VINHO
    da_vez.gravar(cores.ORIGINAL.para_json())
    assert da_vez.ler()[0] == cores.ORIGINAL
    assert json.loads(de_fora.read_text()) == VINHO


def test_arquivo_estragado_avisa_e_mostra_as_originais(
    cliente: Cliente, tmp_path: Path,
) -> None:
    (tmp_path / "cores.json").write_text("{", encoding="utf-8")
    dito = cliente.api("GET", "cores")[1]
    assert dito["original"] is True and dito["aviso"]
    assert cliente.api("GET", "estado")[0] == 200
