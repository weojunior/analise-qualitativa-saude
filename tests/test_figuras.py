# Requisitos: RF-06
"""Testes do padrão das figuras."""

from __future__ import annotations

from pathlib import Path

import matplotlib
import matplotlib.pyplot as plt
import numpy as np
import pytest
from PIL import Image

from labiialex_pipeline import figuras
from labiialex_pipeline.figuras import Barra, No

BARRAS = [Barra("fome", 12.5, "12,5"), Barra("$dor$ e $medo$", 3.0, "3,0")]


def _medir(caminho: Path) -> tuple[tuple[int, int], int]:
    """Tamanho em pixels e resolução gravada no PNG."""
    with Image.open(caminho) as imagem:
        return imagem.size, round(imagem.info["dpi"][0])


def test_figura_de_barras_sai_na_resolucao_e_na_largura_de_revista(
    tmp_path: Path,
) -> None:
    """RF-06 A figura tem 600 dpi e a largura pedida."""
    figuras.figura_de_barras(tmp_path / "a.png", BARRAS, "ocorrências", "Nota.")
    (largura, _), dpi = _medir(tmp_path / "a.png")
    assert (largura, dpi) == (round(figuras.LARGURA_MEDIA * 600), 600)


def test_figura_repete_os_mesmos_bytes_e_nao_deixa_figura_aberta(
    tmp_path: Path,
) -> None:
    """RF-06 Duas gravações dão o mesmo arquivo."""
    for nome in ("a.png", "b.png"):
        figuras.figura_de_barras(tmp_path / nome, BARRAS, "ocorrências")
    assert (tmp_path / "a.png").read_bytes() == (tmp_path / "b.png").read_bytes()
    assert plt.get_fignums() == []


def test_estilo_nao_muda_o_resto_do_processo() -> None:
    """RF-06 O padrão vale só dentro do bloco."""
    antes = matplotlib.rcParams["font.size"]
    with figuras.estilo():
        assert matplotlib.rcParams["font.size"] == figuras.CORPO
        assert matplotlib.rcParams["text.parse_math"] is False
        assert "DejaVu Sans" in matplotlib.rcParams["font.family"]
    assert matplotlib.rcParams["font.size"] == antes


def test_altura_nao_passa_da_pagina(tmp_path: Path) -> None:
    """RF-06 Muita barra não faz figura maior que a página."""
    muitas = [Barra(f"p{i}", i + 1, str(i)) for i in range(120)]
    figuras.figura_de_barras(tmp_path / "a.png", muitas, "n")
    (_, altura), _ = _medir(tmp_path / "a.png")
    assert altura <= figuras.ALTURA_MAXIMA * 600


@pytest.mark.parametrize(
    ("valor", "casas", "texto"),
    [(1.25, 2, "1,25"), (-3, 1, "\u22123,0"), (-0.001, 1, "0,0"), (7, 0, "7")],
)
def test_escrever_numero_usa_virgula_e_menos(
    valor: float, casas: int, texto: str,
) -> None:
    """RF-06 O número sai em português."""
    assert figuras.escrever_numero(valor, casas) == texto


def test_encurtar_corta_no_espaco() -> None:
    """RF-06 O rótulo longo termina em reticências, sem partir a palavra."""
    assert figuras.encurtar("curto") == "curto"
    longo = "plano de cuidado da criança"
    assert figuras.encurtar(longo, 20) == "plano de cuidado da\u2026"
    assert figuras.encurtar(longo, 19) == "plano de cuidado\u2026"
    assert len(figuras.encurtar("x" * 80, 20)) == 20


def test_cor_do_grupo_nao_muda_com_o_total() -> None:
    """RF-06 A cor segue o grupo, e acima da paleta não se repete."""
    assert figuras.cor(2, 3) == figuras.cor(2, 10) == figuras.CORES[2]
    assert {figuras.cor(i, 11) for i in range(11)} == {figuras.COR_PRINCIPAL}


def test_cores_dos_grupos_deixa_os_menores_em_cinza() -> None:
    """RF-06 Com mais grupos que cores, os maiores ficam com cor."""
    grupos = [*range(12), 11, 11]
    cores = figuras.cores_dos_grupos(grupos)
    assert cores[11] == figuras.CORES[0]
    assert cores.count(figuras.NEUTRO) == 2
    assert figuras.cores_dos_grupos([1, 0]) == [figuras.CORES[1], figuras.CORES[0]]
    assert figuras.cores_dos_grupos([]) == []


def test_barra_negativa_vai_para_a_esquerda() -> None:
    """RF-06 O eixo abre os dois lados e o rótulo com cifrão é literal."""
    with figuras.estilo():
        fig, ax = figuras.nova()
        figuras.desenhar_barras(ax, [*BARRAS, Barra("fé", -4, "\u22124,0")])
        fig.canvas.draw()
        inicio, fim = ax.get_xlim()
        rotulos = [r.get_text() for r in ax.get_yticklabels()]
        plt.close(fig)
    assert inicio < -4 and fim > 12.5
    assert rotulos == ["fome", "$dor$ e $medo$", "fé"]


@pytest.mark.parametrize("vazio", ["acima", "abaixo"])
def test_dois_sentidos_aceita_um_lado_vazio(tmp_path: Path, vazio: str) -> None:
    """RF-06 Sem palavra num sentido, a figura sai com o outro."""
    lados = {"acima": BARRAS, "abaixo": [Barra("fé", -4, "\u22124")], vazio: []}
    figuras.figura_de_dois_sentidos(
        tmp_path / "a.png", lados["acima"], lados["abaixo"], "G\u00b2", ("+", "-"))
    assert (tmp_path / "a.png").exists()


@pytest.mark.parametrize("quantos", [1, 2, 5, 11])
def test_paineis_saem_com_qualquer_numero_de_grupos(
    tmp_path: Path, quantos: int,
) -> None:
    """RF-06 Um painel por grupo, inclusive acima da paleta."""
    figuras.figura_de_paineis(
        tmp_path / "a.png", {f"Classe {i}": BARRAS for i in range(quantos)}, "valor")
    assert (tmp_path / "a.png").exists()


def test_calor_escreve_o_numero_e_pula_a_celula_sem_valor() -> None:
    """RF-06 A célula escura tem número branco, e a sem valor fica vazia."""
    with figuras.estilo():
        fig, ax = figuras.nova()
        figuras.desenhar_calor(ax, np.array([[0.0, 1.0], [np.nan, 0.5]]),
                               ["a", "b"], ["x", "y"])
        textos = {t.get_text(): t.get_color() for t in ax.texts}
        plt.close(fig)
    assert textos["0,00"] == figuras.TINTA
    assert textos["1,00"] == "white"
    assert len(textos) == 3


@pytest.mark.parametrize("matriz", [np.zeros((2, 2)), np.full((2, 2), np.nan)])
def test_calor_aceita_matriz_sem_variacao(matriz: np.ndarray) -> None:
    """RF-06 Tudo zero ou tudo vazio não derruba o desenho."""
    with figuras.estilo():
        fig, ax = figuras.nova()
        figuras.desenhar_calor(ax, matriz, ["a", "b"], ["x", "y"])
        plt.close(fig)


@pytest.mark.parametrize("dirigida", [True, False])
def test_rede_escreve_todos_os_nomes_que_cabem(
    tmp_path: Path, dirigida: bool,
) -> None:
    """RF-06 A rede sai com laço, com ligação de ida e volta e com destaque."""
    nos = [No("a", 0, 0, 5), No("b", 1, 1, 2, figuras.CORES[1]), No("c", 0, 1, 1)]
    fora = figuras.figura_de_rede(
        tmp_path / "a.png", nos, [("a", "b", 3), ("b", "a", 1), ("c", "c", 2)],
        dirigida=dirigida, destaque="a")
    assert fora == []
    assert _medir(tmp_path / "a.png")[1] == 600


def test_rede_diz_o_nome_que_nao_coube(tmp_path: Path) -> None:
    """RF-06 Cem nós no mesmo lugar não cabem, e a função devolve os nomes."""
    nos = [No(f"palavra{i}", 0, 0, 1) for i in range(100)] + [No("z", 1, 1, 1)]
    fora = figuras.figura_de_rede(tmp_path / "a.png", nos, [])
    assert fora and "z" not in fora


def test_rotulos_da_rede_nao_se_cobrem() -> None:
    """RF-06 Dois nomes em pontos vizinhos ficam em lugares diferentes."""
    with figuras.estilo():
        fig, ax = figuras.nova()
        pontos = np.array([[0.5, 0.5], [0.52, 0.5], [0.5, 0.52]])
        figuras.parar_arranjo(fig)
        assert all(figuras.por_rotulos(ax, ["um", "dois", "três"], pontos,
                                       [3, 3, 3], [8, 8, 8]))
        caixas = [t.get_window_extent() for t in ax.texts]
        plt.close(fig)
    assert not any(a.overlaps(b) for i, a in enumerate(caixas) for b in caixas[:i])
