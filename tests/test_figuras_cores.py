# Requisitos: RF-07, RN-20, RN-27
"""A escolha de cores nas figuras: regras de contorno, tinta e processo novo."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from labiialex_pipeline import cores, figuras

RAIZ = Path(__file__).resolve().parents[1]
BRANCAS = {"classes": ["#ffffff"] * 10, "principal": "#ffffff",
           "acima": "#7b1e3a", "abaixo": "#ffffff"}
#: Grava uma figura de barras e diz as cores em uso, num processo à parte.
PROGRAMA = """
import sys
from pathlib import Path
from labiialex_pipeline import figuras
figuras.figura_de_dois_sentidos(
    Path(sys.argv[1]), [figuras.Barra("dor", 3.0, "3")],
    [figuras.Barra("sono", -2.0, "2")], "escore", ("mais", "menos"))
print(figuras.COR_ACIMA, figuras.COR_DA_LINHA, figuras.CORES[0])
"""


def _desenhar(destino: Path, arquivo: Path | None) -> str:
    ambiente = {k: v for k, v in os.environ.items() if k != cores.ENV}
    if arquivo:
        ambiente[cores.ENV] = str(arquivo)
    feito = subprocess.run(
        [sys.executable, "-c", PROGRAMA, str(destino)], cwd=RAIZ, env=ambiente,
        capture_output=True, text=True, check=True)
    return feito.stdout


def test_a_figura_sai_na_cor_escolhida(tmp_path: Path) -> None:
    """RF-07 A variável troca a cor do desenho, sem outra opção."""
    arquivo = tmp_path / "cores.json"
    arquivo.write_text(json.dumps(BRANCAS), encoding="utf-8")
    dito = _desenhar(tmp_path / "a.png", arquivo)
    assert dito.split() == ["#7b1e3a", cores.TINTA, "#ffffff"]
    imagem = figuras.plt.imread(tmp_path / "a.png")[..., :3]
    pedida = figuras.to_rgb("#7b1e3a")
    assert (abs(imagem - pedida).max(axis=2) < 0.01).any()


def test_arquivo_invalido_desenha_igual_ao_original(tmp_path: Path) -> None:
    """RF-07 RN-27 Escolha inválida avisa e a figura sai igual, byte a byte."""
    ruim = tmp_path / "cores.json"
    ruim.write_text('{"classes": ["red"]}', encoding="utf-8")
    assert ">>> AVISO" not in _desenhar(tmp_path / "a.png", None)
    assert ">>> AVISO" in _desenhar(tmp_path / "b.png", ruim)
    assert (tmp_path / "a.png").read_bytes() == (tmp_path / "b.png").read_bytes()


def test_contorno_so_para_cor_quase_branca() -> None:
    """RF-07 A regra não passa argumento novo ao desenho das cores originais."""
    assert figuras.contorno(figuras.COR_PRINCIPAL) == {}
    assert figuras.contorno([*figuras.CORES, figuras.LINHA]) == {}
    assert figuras.contorno(["#000000", "#ffffff"]) == {
        "edgecolor": figuras.TINTA, "linewidth": [0.0, figuras.CONTORNO_DA_AREA]}
    assert figuras.borda(figuras.CORES) == "white"
    assert figuras.borda(["#000000", "#ffffff"]) == ["white", figuras.TINTA]


@pytest.mark.parametrize(("fundo", "letra"), [
    ("#2a78c8", "white"), ("#e07b16", figuras.TINTA), ("#c9ced3", figuras.TINTA),
    ("#000000", "white"), ("#ffffff", figuras.TINTA),
])
def test_letra_sobre_a_area(fundo: str, letra: str) -> None:
    """RF-07 O número sobre a barra é branco ou escuro, o que se lê melhor."""
    assert figuras.letra_sobre(fundo) == letra


def test_marca_da_legenda_quase_branca_tem_contorno() -> None:
    marca = figuras.marca_da_legenda("#ffffff")
    assert marca.get_edgecolor()[:3] == figuras.to_rgb(figuras.TINTA)
    assert marca.get_facecolor()[:3] == (1, 1, 1)
