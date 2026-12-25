# Requisitos: RF-06, RF-07, RNF-06
"""Testes da escolha de cores das figuras (``labiialex_pipeline/cores.py``)."""

from __future__ import annotations

import json
from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path

import pytest

from labiialex_pipeline import cores
from labiialex_pipeline.errors import CoresError


@pytest.fixture(autouse=True)
def sem_escolha_guardada(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Cada teste lê a variável de novo, e o seguinte não herda a escolha."""
    monkeypatch.delenv(cores.ENV, raising=False)
    cores.escolha.cache_clear()
    yield
    cores.escolha.cache_clear()


def _dados(**mudancas: object) -> dict[str, object]:
    return {**cores.ORIGINAL.para_json(), **mudancas}


def _gravar(pasta: Path, dados: object) -> Path:
    caminho = pasta / "cores.json"
    caminho.write_text(
        dados if isinstance(dados, str) else json.dumps(dados), encoding="utf-8")
    return caminho


# ---------------------------------------------------------------------- formato


def test_conferir_aceita_o_que_para_json_escreve() -> None:
    """RF-07 O que se grava é o que se lê de volta."""
    assert cores.conferir(cores.ORIGINAL.para_json()) == cores.ORIGINAL


def test_conferir_passa_para_minusculas() -> None:
    assert cores.conferir(_dados(principal="#AABBCC")).principal == "#aabbcc"


@pytest.mark.parametrize("ruim", [
    "2a78c8", "#2a78c", "#2a78c8ff", "azul", "#2a78cg", "#2a78c8\n", 7, None,
    "#abc", "url(x)", "#２a78c8",
])
def test_conferir_recusa_cor_que_nao_tem_seis_digitos(ruim: object) -> None:
    """RF-07 Só entra o hexadecimal de 6 dígitos, e nada além."""
    with pytest.raises(CoresError):
        cores.conferir(_dados(principal=ruim))


@pytest.mark.parametrize("dados", [
    None, [], "x", {}, {"classes": []}, _dados(extra="#000000"),
    _dados(classes=["#000000"] * 9), _dados(classes=["#000000"] * 11),
    _dados(classes="#000000"), _dados(classes=["#000000"] * 9 + ["x"]),
])
def test_conferir_recusa_outro_formato(dados: object) -> None:
    with pytest.raises(CoresError):
        cores.conferir(dados)


# ------------------------------------------------------------- variável e arquivo


def test_sem_a_variavel_valem_as_originais(capsys: pytest.CaptureFixture) -> None:
    """RF-06 Quem não escolhe tem as figuras de sempre, sem aviso."""
    assert cores.escolha() == cores.ORIGINAL
    assert capsys.readouterr().out == ""


def test_a_variavel_aponta_o_arquivo(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv(cores.ENV, str(_gravar(tmp_path, _dados(acima="#7B1E3A"))))
    assert cores.escolha() == replace(cores.ORIGINAL, acima="#7b1e3a")


@pytest.mark.parametrize("conteudo", [
    None, "{", "[]", json.dumps({"classes": ["azul"]}), "\u0000",
    json.dumps(_dados(abaixo="laranja")),
])
def test_arquivo_ruim_avisa_uma_vez_e_segue(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture, conteudo: str | None,
) -> None:
    """RF-07 Arquivo ausente ou inválido não para a análise."""
    caminho = (tmp_path / "nada.json" if conteudo is None
               else _gravar(tmp_path, conteudo))
    monkeypatch.setenv(cores.ENV, str(caminho))
    assert cores.escolha() == cores.ORIGINAL
    assert cores.escolha() == cores.ORIGINAL
    escrito = capsys.readouterr().out
    assert escrito.count(">>> AVISO") == 1
    assert str(caminho) in escrito


def test_arquivo_fora_do_utf8_avisa(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture,
) -> None:
    (tmp_path / "cores.json").write_bytes(b"\xff\xfe\x00")
    monkeypatch.setenv(cores.ENV, str(tmp_path / "cores.json"))
    assert cores.escolha() == cores.ORIGINAL
    assert ">>> AVISO" in capsys.readouterr().out


def test_o_manifesto_so_registra_cor_trocada(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """RNF-06 A paleta entra no manifesto de quem desenha, e só se não é a original."""
    monkeypatch.setenv(cores.ENV, str(_gravar(tmp_path, _dados(acima="#7b1e3a"))))
    assert cores.para_o_manifesto() == {}, "a etapa que não desenha não lê a cor"
    cores.escolha()
    assert cores.para_o_manifesto() == {"cores": _dados(acima="#7b1e3a")}
    monkeypatch.setenv(cores.ENV, str(_gravar(tmp_path, _dados())))
    cores.escolha.cache_clear()
    cores.escolha()
    assert cores.para_o_manifesto() == {}


# ------------------------------------------------------------------ contas de cor


def test_contraste_dos_extremos() -> None:
    assert cores.medir_contraste("#000000", "#ffffff") == pytest.approx(21)
    assert cores.medir_contraste("#777777", "#777777") == pytest.approx(1)


@pytest.mark.parametrize("tinta", ["#2a78c8", "#000000", "#ffffff", "#f0e442"])
@pytest.mark.parametrize("claridade", [20, 50, 75, 95])
def test_tom_chega_a_claridade_pedida(tinta: str, claridade: float) -> None:
    feito = cores.fazer_tom(tinta, claridade)
    assert cores.medir_claridade(feito) == pytest.approx(claridade, abs=0.6)


def test_intensidade_vai_do_claro_ao_escuro() -> None:
    """RF-07 O mapa de calor sai da cor principal, do quase branco ao escuro."""
    for principal in ("#7b1e3a", "#000000", "#ffffff", "#f0e442"):
        paradas = cores.fazer_intensidade(principal)
        claridades = [cores.medir_claridade(p) for p in paradas]
        assert claridades == sorted(claridades, reverse=True)
        assert claridades[0] > 95 and claridades[-1] < 30


def test_intensidade_original_e_a_de_sempre() -> None:
    """RF-06 A cor original usa as cinco paradas de antes, sem nova conta."""
    assert cores.fazer_intensidade(cores.ORIGINAL.principal) == (
        "#f4f8fc", "#bcd6ef", "#6ea8dc", "#2a78c8", "#123f73")


@pytest.mark.parametrize("pronta", cores.PALETAS, ids=lambda p: p.id)
def test_tons_da_tela_deixam_ler_o_texto(pronta: cores.Paleta) -> None:
    """RF-07 Texto sobre a marca com contraste de 4,5 para 1, em toda paleta."""
    tons = cores.fazer_tons(pronta.escolha)
    for tema in ("claro", "escuro"):
        assert len(tons[tema]) == cores.QUANTAS_CLASSES
        for tom in tons[tema]:
            assert cores.medir_contraste(tom, cores.TEXTO_DA_MARCA) >= 4.5


@pytest.mark.parametrize("extrema", ["#000000", "#ffffff", "#0000ff", "#ffff00"])
def test_tons_de_cor_extrema_deixam_ler_o_texto(extrema: str) -> None:
    toda = replace(cores.ORIGINAL, classes=(extrema,) * cores.QUANTAS_CLASSES)
    for tons in cores.fazer_tons(toda).values():
        assert cores.medir_contraste(tons[0], cores.TEXTO_DA_MARCA) >= 4.5


def test_cor_clara_pede_contorno_e_nao_vira_texto() -> None:
    """RF-07 Preenchimento claro ganha contorno, e texto ou linha cai na tinta."""
    assert cores.pedir_contorno("#ffffff") and cores.pedir_contorno("#f0e442")
    assert cores.escolher_tinta("#ffffff") == cores.TINTA
    for original in {*cores.ORIGINAL.classes, "#c9ced3"}:
        assert not cores.pedir_contorno(original)
    for original in cores.ORIGINAL.classes:
        assert cores.escolher_tinta(original) == original


# ------------------------------------------------------------------------ avisos


def test_originais_e_daltonismo_nao_dao_aviso_de_parecidas() -> None:
    for pronta in cores.PALETAS:
        if pronta.id in ("originais", "daltonismo"):
            assert not [a for a in cores.listar_avisos(pronta.escolha)
                        if "parecid" in a], pronta.id


def test_cores_iguais_dao_aviso_com_o_numero_das_classes() -> None:
    """RF-07 A tela avisa, com o número das classes, e não impede."""
    classes = ("#2a78c8", "#2b79c9", *cores.ORIGINAL.classes[2:])
    avisos = cores.listar_avisos(replace(cores.ORIGINAL, classes=classes))
    assert any("1 e 2" in aviso for aviso in avisos)


def test_verde_e_vermelho_vizinhos_avisam_sobre_daltonismo() -> None:
    classes = ("#b5553a", "#7d7a2a", *cores.ORIGINAL.classes[2:])
    avisos = cores.listar_avisos(replace(cores.ORIGINAL, classes=classes))
    assert any("daltonismo" in aviso and "1 e 2" in aviso for aviso in avisos)


def test_os_dois_sentidos_parecidos_dao_aviso() -> None:
    avisos = cores.listar_avisos(
        replace(cores.ORIGINAL, acima="#444444", abaixo="#4a4a4a"))
    assert any("esperado" in aviso for aviso in avisos)


def test_cor_clara_demais_da_aviso() -> None:
    avisos = cores.listar_avisos(replace(cores.ORIGINAL, principal="#fffbe0"))
    assert any("clara" in aviso for aviso in avisos)


# --------------------------------------------------------------- paletas prontas


def test_paletas_prontas() -> None:
    """RF-07 A primeira é a original, e há uma de preto, branco e cinza."""
    assert 5 <= len(cores.PALETAS) <= 6
    assert len({p.id for p in cores.PALETAS}) == len(cores.PALETAS)
    assert cores.PALETAS[0].escolha == cores.ORIGINAL
    for pronta in cores.PALETAS:
        assert cores.conferir(pronta.escolha.para_json()) == pronta.escolha
        assert len(set(pronta.escolha.classes)) == cores.QUANTAS_CLASSES
        assert "\u2014" not in pronta.nome + pronta.descricao
    cinza = next(p for p in cores.PALETAS if p.id == "preto_branco_cinza")
    assert {"#000000", "#ffffff"} <= set(cinza.escolha.classes)
    for tinta in (*cinza.escolha.classes, cinza.escolha.principal,
                  cinza.escolha.acima, cinza.escolha.abaixo):
        assert len({tinta[1:3], tinta[3:5], tinta[5:7]}) == 1


def test_cinzas_das_cinco_primeiras_classes_se_distinguem() -> None:
    """RF-07 Em preto, branco e cinza, nem a palavra sem classe se confunde."""
    cinza = next(p for p in cores.PALETAS if p.id == "preto_branco_cinza")
    tons = [*cinza.escolha.classes[:5], cores.NEUTRO]
    assert min(cores.medir_diferenca(a, b) for i, a in enumerate(tons)
               for b in tons[:i]) >= 10
