# Requisitos: RF-06
"""Testes do padrão das figuras."""

from __future__ import annotations

from pathlib import Path

import matplotlib
import matplotlib.pyplot as plt
import numpy as np
import pytest
from matplotlib.colors import to_hex
from matplotlib.font_manager import get_font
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
    abertas = plt.get_fignums()
    for nome in ("a.png", "b.png"):
        figuras.figura_de_barras(tmp_path / nome, BARRAS, "ocorrências")
    assert (tmp_path / "a.png").read_bytes() == (tmp_path / "b.png").read_bytes()
    assert plt.get_fignums() == abertas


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
    [(1.25, 2, "1,25"), (-3, 1, "\u22123,0"), (-0.001, 1, "0,0"), (7, 0, "7"),
     (0.625, 2, "0,63"), (-0.25, 1, "\u22120,3"), (0.995, 2, "0,995"),
     (0.9999, 2, "0,9999"), (1.0, 2, "1,00"), (1.004, 2, "1,00"),
     (0.7, 0, "1"), (float("nan"), 2, "nan")],
)
def test_escrever_numero_usa_virgula_e_menos(
    valor: float, casas: int, texto: str,
) -> None:
    """RF-06 O número sai em português, com o meio para cima, como no texto."""
    assert figuras.escrever_numero(valor, casas) == texto


def test_quebrar_nome_usa_duas_linhas_antes_de_cortar() -> None:
    """RF-06 O nome do grupo só perde letra quando não cabe em duas linhas."""
    nome = "Assistentes sociais do ambulatório central"
    assert figuras.quebrar_nome("mãe", 30) == "mãe"
    assert figuras.quebrar_nome(nome, 30) == (
        "Assistentes sociais do\nambulatório central")
    cortado = figuras.quebrar_nome(f"{nome} do hospital de ensino da rede", 30)
    assert cortado.count("\n") == 1 and cortado.endswith("\u2026")
    assert max(map(len, cortado.split("\n"))) <= 30


@pytest.mark.parametrize("linhas", [1, 2, 3, 30])
def test_escala_de_cor_nao_sobrepoe_as_marcas(linhas: int) -> None:
    """RF-06 No mapa de calor baixo, a escala tem menos marcas."""
    with figuras.estilo():
        fig, ax = figuras.nova(altura=linhas * 0.19 + 0.9)
        imagem = figuras.desenhar_calor(
            ax, np.zeros((linhas, 1)), ["a"] * linhas, ["x"], maximo=1.0)
        figuras.barra_de_cor(fig, imagem, ax, "proporção")
        fig.canvas.draw()
        caixas = [t.get_window_extent() for t in fig.axes[1].get_yticklabels()]
        plt.close(fig)
    assert len(caixas) >= 2
    assert not any(a.overlaps(b) for i, a in enumerate(caixas) for b in caixas[:i])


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


def _abrir_rede(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, nos: list[No],
    ligacoes: list[tuple[str, str, float]], **opcoes: object,
) -> tuple[list[str], dict[str, plt.Text], str, list[float], list[str]]:
    """Desenha a rede e devolve o que se lê nela.

    Returns:
        Os nomes de fora, os textos, a nota, os raios e as cores dos nós.
    """
    abertas: list = []
    monkeypatch.setattr(figuras, "salvar", lambda fig, _: abertas.append(fig))
    fora = figuras.figura_de_rede(tmp_path / "a.png", nos, ligacoes, **opcoes)
    ax = abertas[0].axes[0]
    pontos = ax.collections[0]
    lido = (fora, {t.get_text(): t for t in ax.texts},
            " ".join(abertas[0].get_supxlabel().split()),
            [s ** 0.5 / 2 for s in pontos.get_sizes()],
            [to_hex(c) for c in pontos.get_facecolors()])
    plt.close(abertas[0])
    return lido


def test_palavra_buscada_rara_aparece_com_tamanho_e_cor_proprios(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """RN-20 A palavra da busca não some por ser a menos frequente."""
    nos = [No("rara", 0, 0, 1), *(No(f"p{i}", i + 1, i % 3, 50 + i) for i in range(6))]
    _, textos, _, raios, cores = _abrir_rede(
        tmp_path, monkeypatch, nos, [("rara", f"p{i}", 1) for i in range(6)],
        nota="Rede.", destaque="rara")
    assert raios[0] >= sum(figuras.RAIOS_DO_NO) / 2
    assert cores[0] == figuras.COR_DO_DESTAQUE
    assert figuras.COR_DO_DESTAQUE not in cores[1:]
    assert textos["rara"].get_fontsize() == figuras.CORPOS_DO_NO[1]


def test_rede_grande_nomeia_as_mais_frequentes_e_conta_o_resto(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """RF-06 Acima do que cabe, o nome é só das palavras de maior peso."""
    sobra = 15
    n = figuras.NOMES_NA_REDE + sobra
    nos = [No(f"p{i:03d}", i % 12, i // 12, n - i) for i in range(n)]
    fora, textos, nota, raios, _ = _abrir_rede(
        tmp_path, monkeypatch, nos, [], nota="Rede.")
    assert {f"p{i:03d}" for i in range(n - sobra, n)} <= set(fora)
    assert "p000" in textos
    assert f"Nome só nas {figuras.NOMES_NA_REDE} palavras de maior tamanho" in nota
    assert nota.endswith(figuras.NOTA_SEM_NOME.format(n=len(fora)))
    assert max(raios) < figuras.RAIOS_DO_NO[1]


def test_nome_troca_de_lado_para_nao_cruzar_a_ligacao(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """RF-06 Com a ligação saindo para a direita, o nome vai para a esquerda."""
    nos = [No("meio", 0, 0, 1), No("longe", 5, 0, 1), No("acima", 0, 5, 1)]
    _, textos, *_ = _abrir_rede(
        tmp_path, monkeypatch, nos, [("meio", "longe", 1)], nota="Rede.")
    assert textos["meio"].get_position()[0] < 0


def test_rede_diz_o_nome_que_nao_coube(tmp_path: Path) -> None:
    """RF-06 Setenta nós no mesmo lugar não cabem, e a função devolve os nomes."""
    nos = [No(f"palavra{i}", 0, 0, 1) for i in range(70)] + [No("z", 1, 1, 1)]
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


def test_rotulo_nao_cobre_a_caixa_reservada() -> None:
    """RF-06 O nome desvia do canto que já tem texto."""
    with figuras.estilo():
        fig, ax = figuras.nova()
        figuras.parar_arranjo(fig)
        x, y = ax.transData.transform((0.5, 0.5))
        canto = figuras.Caixa(x + 1, y - 60, x + 900, y + 60)
        assert figuras.por_rotulos(ax, ["nome"], np.array([[0.5, 0.5]]), [3], [8],
                                   reservadas=[canto]) == [True]
        caixa = ax.texts[0].get_window_extent()
        plt.close(fig)
    assert caixa.x1 <= canto.x0 or caixa.y0 >= canto.y1 or caixa.y1 <= canto.y0


def test_rede_diz_na_nota_quantos_nomes_faltam(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """RF-06 A contagem da nota é a dos nomes que não couberam."""
    abertas: list = []
    fechar = plt.close
    monkeypatch.setattr(plt, "close", abertas.append)
    nos = [No(f"palavra{i}", 0, 0, 1) for i in range(400)]
    fora = figuras.figura_de_rede(tmp_path / "a.png", nos, [], nota="Rede.")
    nota = abertas[0].get_supxlabel()
    fechar(abertas[0])
    assert fora
    assert nota.endswith(figuras.NOTA_SEM_NOME.format(n=len(fora)))


@pytest.mark.parametrize("alturas", [[0.5], [1.0] * 5, [0.0, 0.01, 0.99, 1.0]])
def test_nomes_nas_pontas_nao_se_cobrem_nem_passam_do_alto(
    alturas: list[float],
) -> None:
    """RF-06 Linhas que acabam juntas têm os nomes empilhados."""
    with figuras.estilo():
        fig, ax = figuras.nova()
        figuras.parar_arranjo(fig)
        figuras.escrever_nas_pontas(
            ax, 1.0, [(y, f"linha {i}", figuras.TINTA) for i, y in enumerate(alturas)])
        fig.canvas.draw()
        caixas = [t.get_window_extent() for t in ax.texts]
        alto = ax.bbox.y1
        plt.close(fig)
    assert len(caixas) == len(alturas)
    assert not any(a.overlaps(b) for i, a in enumerate(caixas) for b in caixas[:i])
    assert max(c.y1 for c in caixas) <= alto + figuras.ENTRE_PONTAS


def test_nota_longa_quebra_dentro_da_figura() -> None:
    """RF-06 A nota usa a largura toda e não sai dela."""
    with figuras.estilo():
        fig, _ = figuras.nova()
        rodape = figuras.anotar(fig, "palavra comprida " * 40)
        fig.canvas.draw()
        caixa = rodape.get_window_extent()
        largura = fig.bbox.width
        plt.close(fig)
    assert 0.75 * largura < caixa.width
    assert caixa.x1 <= largura


def test_cortar_grupos_fica_com_os_maiores_na_mesma_ordem() -> None:
    """RF-06 Até 30 grupos nada sai, e acima a nota diz o corte."""
    cabem = {f"g{i}": 1 for i in range(30)}
    assert figuras.cortar_grupos({}) == ([], "")
    assert figuras.cortar_grupos(cabem) == (list(cabem), "")
    ficam, frase = figuras.cortar_grupos({"pequeno": 1, **dict.fromkeys(cabem, 2)})
    assert ficam == list(cabem)
    assert frase == " 30 de 31 grupos, os maiores."


@pytest.mark.parametrize(("espaco", "corpo", "visiveis"), [
    (20.0, figuras.CORPO, 6), (7.5, 6.75, 6), (2.0, figuras.CORPO_MINIMO, 2)])
def test_encolher_nomes_diminui_e_depois_pula(
    espaco: float, corpo: float, visiveis: int,
) -> None:
    """RF-06 A letra encolhe até o mínimo, e depois sai um nome a cada tantos."""
    with figuras.estilo():
        fig, ax = figuras.nova()
        nomes = [ax.text(0, i, "a") for i in range(6)]
        figuras.encolher_nomes(nomes, espaco)
        plt.close(fig)
    assert [n.get_fontsize() for n in nomes] == pytest.approx([corpo] * 6)
    assert sum(n.get_visible() for n in nomes) == visiveis


def test_escurecer_vai_da_cor_ao_preto() -> None:
    """RF-06 O tom da nuvem fica entre a cor do grupo e o preto."""
    assert figuras.escurecer("#2a78c8", 0) == "#2a78c8"
    assert figuras.escurecer("#2a78c8", 1) == "#000000"
    assert figuras.escurecer("#ff8000", 0.5) == "#804000"


def test_caminho_da_fonte_existe_e_tem_acento() -> None:
    """RF-06 A nuvem usa a letra das figuras, com os acentos do português."""
    letras = get_font(figuras.caminho_da_fonte()).get_charmap()
    assert all(ord(letra) in letras for letra in "áàâãéêíóôõúçÁÇ")


@pytest.mark.parametrize("sobra", ["3.", "fim.", "2 e 3."])
def test_nota_nao_termina_com_uma_palavra_sozinha(sobra: str) -> None:
    """RF-06 A última linha da nota tem três palavras e doze letras ou mais."""
    with figuras.estilo():
        fig, _ = figuras.nova()
        for palavras in range(18, 60):
            nota = "palavra de teste " * palavras + sobra
            linhas = figuras.quebrar_nota(fig, nota).split("\n")
            assert len(linhas) > 1 and len(linhas[-1].split()) > 2
            assert len(linhas[-1]) >= 12
            assert " ".join(linhas) == nota
        figuras.plt.close(fig)
