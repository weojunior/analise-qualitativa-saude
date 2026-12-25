# Requisitos: RF-06, RN-39
"""Testes das figuras das análises de palavras: escolha, corte e desenho."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from types import SimpleNamespace as Dados
from typing import Any

import matplotlib.pyplot as plt
import pytest
from matplotlib.text import Text
from PIL import Image

from labiialex_pipeline import figuras, figuras_palavras as fp
from labiialex_pipeline.extras import WordTreeNode

PNG = b"\x89PNG"
COMPRIDA = "pneumoultramicroscopicossilicovulcanoconiótico"


def _no(palavra: str, contagem: int, *filhos: WordTreeNode) -> WordTreeNode:
    return WordTreeNode(palavra, contagem, {f.word: f for f in filhos})


def _comer() -> dict[str, WordTreeNode]:
    """Árvore dos dois lados, com um ramo que segue e ramos vistos 1 vez."""
    return {
        "esquerda": _no("comer", 9, _no("de", 1), _no(
            "que", 4, _no("sente", 3, _no("gente", 3, _no("a", 3))),
            _no("diz", 1)), _no("sabor", 3)),
        "direita": _no("comer", 9, _no("$muito$ e $bem$", 2), _no("mal", 1)),
    }


def _conceitos(n_conceitos: int = 3, arestas: int = 2) -> Dados:
    nomes = [f"conceito {i}" for i in range(n_conceitos)]
    pares = [(a, b) for i, a in enumerate(nomes) for b in nomes[i + 1:]]
    return Dados(
        frequencias=[Dados(conceito=n, ocorrencias=10 + i, n_uce=5)
                     for i, n in enumerate(nomes)],
        arestas=[Dados(conceito_a=a, conceito_b=b, janelas=5 + i)
                 for i, (a, b) in enumerate(pares[:arestas])])


def _keyness(*linhas: tuple[str, float, float]) -> Dados:
    return Dados(formas=[Dados(forma=f, estatistica=e, p_valor=p, n_alvo=7,
                               n_referencia=2) for f, e, p in linhas])


def _associacao(palavra: str, g2: float, sinal: str, p: float = 0.001) -> Dados:
    return Dados(colocado=palavra, g2=g2, sinal=sinal, p_valor=p, conjunto=4,
                 esperado=1.25)


def _par(a: str, b: str, valor: float) -> Dados:
    return Dados(forma_a=a, forma_b=b, ppmi=valor, coocorrencia=2)


def _textos(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Guarda os textos visíveis da figura no momento de gravar."""
    vistos: list[str] = []
    salvar = figuras.salvar

    def espiar(fig: Any, caminho: Path) -> None:
        vistos.extend(t.get_text() for t in fig.findobj(Text) if t.get_text())
        salvar(fig, caminho)

    monkeypatch.setattr(figuras, "salvar", espiar)
    return vistos


#: Uma chamada de cada figura com dado e uma sem o que desenhar.
CHAMADAS: dict[str, tuple[Callable[[Path], str | None],
                          Callable[[Path], str | None]]] = {
    "arvore": (lambda p: fp.figura_da_arvore(p, _comer(), 2, 6),
               lambda p: fp.figura_da_arvore(p, _comer(), 5, 6)),
    "um_lado": (
        lambda p: fp.figura_da_arvore(p, {"direita": _comer()["direita"]}, 2, 6),
        lambda p: fp.figura_da_arvore(p, {"direita": _no("comer", 0)}, 2, 6)),
    "keyness": (
        lambda p: fp.figura_do_keyness(p, _keyness(("dor", 9, 0.001)), "lr", "da x"),
        lambda p: fp.figura_do_keyness(p, _keyness(("dor", 1, 0.3)), "lr", "da x")),
    "associacoes": (
        lambda p: fp.figura_das_associacoes(p, [_associacao("dor", 9, "+")], "sal"),
        lambda p: fp.figura_das_associacoes(p, [], "sal")),
    "sequencias": (lambda p: fp.figura_das_sequencias(p, [("a b", 3), ("$c$ $d$", 2)]),
                   lambda p: fp.figura_das_sequencias(p, [("a b", 1)])),
    "yake": (lambda p: fp.figura_do_yake(p, [("dor", 0.02)]),
             lambda p: fp.figura_do_yake(p, [])),
    "conceitos_barras": (
        lambda p: fp.figura_da_frequencia_dos_conceitos(p, _conceitos()),
        lambda p: fp.figura_da_frequencia_dos_conceitos(p, _conceitos(0))),
    "conceitos_rede": (
        lambda p: fp.figura_da_rede_dos_conceitos(p, _conceitos(), 10),
        lambda p: fp.figura_da_rede_dos_conceitos(p, _conceitos(3, 0), 10)),
    "ppmi": (lambda p: fp.figura_do_ppmi(p, [_par("dor", "febre", 2.5)]),
             lambda p: fp.figura_do_ppmi(p, [])),
}


@pytest.mark.parametrize("nome", CHAMADAS)
def test_figura_sai_igual_nas_duas_vezes_e_na_largura_de_revista(
    tmp_path: Path, nome: str,
) -> None:
    """RF-06 A figura repete os bytes, tem 600 dpi e cabe na página."""
    desenhar, _ = CHAMADAS[nome]
    abertas = plt.get_fignums()
    for arquivo in ("a.png", "b.png"):
        assert desenhar(tmp_path / arquivo) is None
    assert (tmp_path / "a.png").read_bytes() == (tmp_path / "b.png").read_bytes()
    assert plt.get_fignums() == abertas
    with Image.open(tmp_path / "a.png") as imagem:
        assert round(imagem.info["dpi"][0]) == figuras.DPI
        assert imagem.width in (round(figuras.LARGURA_MEDIA * figuras.DPI),
                                round(figuras.LARGURA_DA_PAGINA * figuras.DPI))
        assert imagem.height <= figuras.ALTURA_MAXIMA * figuras.DPI


@pytest.mark.parametrize("nome", CHAMADAS)
def test_sem_o_que_desenhar_a_figura_antiga_sai_e_o_motivo_volta(
    tmp_path: Path, nome: str,
) -> None:
    """RF-06 A figura da rodada anterior não fica, e o motivo não cita palavra."""
    caminho = tmp_path / "a.png"
    caminho.write_bytes(PNG)
    motivo = CHAMADAS[nome][1](caminho)
    assert not caminho.exists()
    assert motivo and motivo.endswith(".") and "figura" in motivo
    assert not {"comer", "dor", "sal", "a b"} & set(motivo.replace(".", "").split())


# árvore de palavras -------------------------------------------------------------------

def test_podar_junta_a_sequencia_e_resume_o_que_fica_abaixo_do_corte() -> None:
    """RN-39 O ramo abaixo do corte vira resumo, e a contagem igual junta."""
    poda = fp.podar(_comer()["esquerda"], 2, 6)
    que, sabor = poda.raiz.filhos
    assert (que.palavras, que.contagem, que.resto) == (("que",), 4, 1)
    assert que.filhos == (fp.Ramo(("sente", "gente", "a"), 3),)
    assert (sabor.palavras, sabor.resto) == (("sabor",), 0)
    assert (poda.raiz.resto, poda.na_figura, poda.no_corte) == (1, 5, 5)


def test_podar_com_corte_1_nao_tem_resumo() -> None:
    """RN-39 Com o corte em 1, todo ramo entra."""
    poda = fp.podar(_comer()["esquerda"], 1, 6)
    assert poda.raiz.resto == 0
    assert poda.na_figura == 7


def test_podar_respeita_a_profundidade() -> None:
    """RN-39 A figura não passa da palavra pedida."""
    que = fp.podar(_comer()["esquerda"], 2, 2).raiz.filhos[0]
    assert que.filhos == (fp.Ramo(("sente",), 3),)


def test_podar_deixa_os_mais_frequentes_quando_falta_linha() -> None:
    """RN-39 Acima do máximo de linhas saem os menos frequentes, sem órfão."""
    raiz = _no("dor", 200, *[
        _no(f"p{i}", 2 + i, _no("x", 2), _no("y", 2)) for i in range(60)])
    poda = fp.podar(raiz, 2, 6, linhas=20)
    assert poda.raiz.linhas <= 20
    assert poda.na_figura < poda.no_corte == 180
    contagens = [ramo.contagem for ramo in poda.raiz.filhos]
    assert contagens == sorted(contagens, reverse=True) and contagens[0] == 61
    assert 61 - len(contagens) + 1 == contagens[-1]


@pytest.mark.parametrize(
    ("quantos", "corte", "texto"),
    [(6, 2, "+ 6 caminhos vistos 1 vez"), (1, 2, "+ 1 caminho visto 1 vez"),
     (3, 5, "+ 3 caminhos vistos menos de 5 vezes")],
)
def test_resumo_acompanha_o_corte(quantos: int, corte: int, texto: str) -> None:
    """RN-39 O texto do resumo diz o corte em uso."""
    assert fp.escrever_resto(quantos, corte) == texto


def test_arvore_escreve_na_ordem_da_fala(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """RN-39 À esquerda, a sequência se lê como foi dita, e o cifrão é literal."""
    textos = _textos(monkeypatch)
    fp.figura_da_arvore(tmp_path / "a.png", _comer(), 2, 6)
    assert {"comer (9)", 'antes de "comer"', 'depois de "comer"', "a gente sente (3)",
            "$muito$ e $bem$ (2)", "+ 1 caminho visto 1 vez"} <= set(textos)
    nota = next(t for t in textos if t.startswith("Ramos com")).replace("\n", " ")
    assert nota == (
        "Ramos com 2 ocorrências ou mais, até a 6ª palavra de cada lado. A espessura "
        "segue a contagem, entre parênteses. Palavras escritas juntas têm a mesma "
        "contagem.")


def _cheia(palavra: str, contagem: int, niveis: int) -> WordTreeNode:
    if not niveis or contagem < 8:
        return _no(palavra, contagem)
    return _no(palavra, contagem, *[
        _cheia(f"{COMPRIDA}{i}" if i == 1 else f"palavra{i}", contagem // (i + 2),
               niveis - 1) for i in range(5)])


@pytest.mark.parametrize("lados", [("esquerda", "direita"), ("direita",)])
def test_arvore_cheia_nao_passa_da_folha_nem_poe_texto_sobre_texto(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, lados: tuple[str, ...],
) -> None:
    """RF-06 Mais de 100 ramos, palavra comprida e profundidade 6 cabem na página."""
    caixas: list[Any] = []
    salvar = figuras.salvar

    def medir(fig: Any, caminho: Path) -> None:
        fig.canvas.draw()
        caixas.append(fig.bbox)
        caixas.extend(t.get_window_extent() for t in fig.findobj(Text)
                      if t.get_text())
        salvar(fig, caminho)

    monkeypatch.setattr(figuras, "salvar", medir)
    fp.figura_da_arvore(tmp_path / "a.png",
                        {lado: _cheia("alimentação", 900, 6) for lado in lados}, 2, 6)
    folha, *textos = caixas
    assert len(textos) > 10   # a DejaVu é mais larga e deixa menos ramos
    for i, caixa in enumerate(textos):
        assert caixa.x0 >= folha.x0 and caixa.x1 <= folha.x1
        assert caixa.y0 >= folha.y0 and caixa.y1 <= folha.y1
        for outra in textos[i + 1:]:
            lado = min(caixa.x1, outra.x1) - max(caixa.x0, outra.x0)
            alto = min(caixa.y1, outra.y1) - max(caixa.y0, outra.y0)
            # a folga da fonte acima da letra pode encostar na linha vizinha
            assert lado <= 0 or alto <= 0.2 * min(caixa.height, outra.height)


def test_arvore_de_palavras_compridas_cabe_na_largura(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """RF-06 A palavra comprida é cortada com reticências."""
    textos = _textos(monkeypatch)
    lado = _no(COMPRIDA, 9, _no(COMPRIDA, 8), _no("x", 1))
    fp.figura_da_arvore(tmp_path / "a.png", {"esquerda": lado, "direita": lado}, 2, 6)
    assert COMPRIDA not in " ".join(textos)
    assert sum(t.endswith("\u2026 (8)") for t in textos) == 2


# barras -------------------------------------------------------------------------------

def test_barras_do_keyness_seguem_o_corte_do_p_e_o_maximo() -> None:
    """RF-06 Só entra palavra com p de até 0,01, com as contagens na ponta."""
    muitas = _keyness(*[(f"a{i}", 90.0 - i, 0.001) for i in range(20)],
                      ("fraca", 1.0, 0.3), ("fraca2", -1.0, 0.3),
                      ("fé", -7.0, 0.01), ("pai", -20.0, 0.0001))
    acima, abaixo = fp.barras_do_keyness(muitas)
    assert [b.rotulo for b in acima] == [f"a{i}" for i in range(15)]
    assert acima[0].texto == "90,0 (7 / 2)"
    assert [(b.rotulo, b.valor) for b in abaixo] == [("pai", -20.0), ("fé", -7.0)]


def test_barras_das_associacoes_dao_sinal_ao_g2() -> None:
    """RF-06 A palavra afastada vai para a esquerda, com o G² negativo."""
    acima, abaixo = fp.barras_das_associacoes([
        _associacao("pai", 30.0, "-"), _associacao("dor", 9.0, "+"),
        _associacao("fé", 8.0, "-"), _associacao("sol", 0.1, "+", p=0.7)])
    assert acima == [figuras.Barra("dor", 9.0, "9,0 (4 / 1,3)")]
    assert [b.texto for b in abaixo] == ["\u221230,0 (4 / 1,3)", "\u22128,0 (4 / 1,3)"]


def test_sequencias_param_no_maximo_e_contam_as_empatadas(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """RF-06 A nota diz quantas ficaram fora com a mesma contagem."""
    linhas = [(f"s {i}", 9) for i in range(5)] + [(f"t {i}", 3) for i in range(18)]
    linhas.append(("rara", 1))
    dentro, empatadas = fp.escolher_sequencias(linhas)
    assert (dentro, empatadas) == (linhas[:20], 3)
    textos = _textos(monkeypatch)
    fp.figura_das_sequencias(tmp_path / "a.png", linhas)
    assert any("outras 3 ficaram fora, também com 3." in t.replace("\n", " ")
               for t in textos)


def test_yake_inverte_o_escore_e_o_maior_que_1_fica_negativo() -> None:
    """RF-06 A barra maior é a mais relevante, e o escore original fica na ponta."""
    barras = fp.barras_do_yake([("fraca", 10.0), ("um", 1.0), ("boa", 0.01),
                                ("nula", 0.0), ("ótima", 3.2e-6)])
    assert [b.rotulo for b in barras] == ["nula", "ótima", "boa", "um", "fraca"]
    assert [round(b.valor, 2) for b in barras[1:]] == [5.49, 2.0, 0.0, -1.0]
    assert [b.texto for b in barras] == [
        "0,0000", "3,2 \u00d7 10\u207b\u2076", "0,0100", "1,0000", "10,0000"]


def test_yake_explica_a_escala_na_nota(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """RF-06 A nota diz a transformação, e só fala da esquerda quando há."""
    textos = _textos(monkeypatch)
    fp.figura_do_yake(tmp_path / "a.png", [("dor", 0.02)])
    assert any("\u2212log10 do escore, para" in t.replace("\n", " ") for t in textos)
    assert not any("esquerda" in t for t in textos)
    fp.figura_do_yake(tmp_path / "a.png", [("dor", 2.0)])
    assert any("Escore acima de 1" in t.replace("\n", " ") for t in textos)


@pytest.mark.parametrize(("nome", "explica"), [
    ("keyness", "G\u00b2: quanto a frequência da palavra se afasta da esperada"),
    ("associacoes", "G\u00b2: quanto o número de trechos com as duas se afasta"),
    ("ppmi", "PPMI: quanto o par aparece a mais do que o acaso daria"),
])
def test_nota_explica_a_medida_de_nome_tecnico(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, nome: str, explica: str,
) -> None:
    """RF-06 Quem lê o artigo sabe o que a medida diz."""
    textos = _textos(monkeypatch)
    CHAMADAS[nome][0](tmp_path / "a.png")
    assert any(explica in " ".join(t.split()) for t in textos)


def test_yake_diz_quantas_expressoes_traz(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """RF-06 O extrator só devolve as primeiras, e a nota diz quantas são."""
    textos = _textos(monkeypatch)
    fp.figura_do_yake(tmp_path / "a.png", [("dor", 0.02), ("sal", 0.03)])
    assert any("As 2 expressões de menor escore." in " ".join(t.split())
               for t in textos)


def test_nome_longo_do_alvo_sai_inteiro_na_legenda(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """RF-06 O nome do grupo usa a largura e uma segunda linha antes do corte."""
    alvo = ("da classe 2 (alimentação durante a internação prolongada na unidade de "
            "terapia)")
    vistos: list[tuple[str, Any, Any]] = []
    salvar = figuras.salvar

    def medir(fig: Any, caminho: Path) -> None:
        fig.canvas.draw()
        vistos.extend((" ".join(t.get_text().split()), t.get_window_extent(), fig.bbox)
                      for t in fig.legends[0].get_texts())
        salvar(fig, caminho)

    monkeypatch.setattr(figuras, "salvar", medir)
    fp.figura_do_keyness(tmp_path / "a.png", _keyness(
        ("dor", 9, 0.001), ("sal", -9, 0.001)), "lr", alvo)
    assert vistos[0][0] == f"típicas {alvo}"
    assert all(caixa.x1 <= folha.x1 for _, caixa, folha in vistos)


def test_conceito_sem_palavra_na_analise_sai_na_nota(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """RN-33 O conceito que não entrou na conta não some da figura."""
    textos = _textos(monkeypatch)
    fp.figura_da_frequencia_dos_conceitos(
        tmp_path / "a.png", _conceitos(), ["sintoma", "febre"])
    assert any("Sem palavra entre as analisadas, fora da figura: sintoma e febre."
               in " ".join(t.split()) for t in textos)


# redes --------------------------------------------------------------------------------

def test_rede_pequena_dos_conceitos_escreve_as_contagens(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """RF-06 O número de janelas vai na linha, e o de ocorrências, no nome."""
    textos = _textos(monkeypatch)
    fp.figura_da_rede_dos_conceitos(tmp_path / "a.png", _conceitos(), 10)
    assert {"5", "6", "conceito 0 (10)", "conceito 2 (12)"} <= set(textos)


def test_rede_cheia_dos_conceitos_declara_o_corte(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """RF-06 Com muitos pares, entram os mais frequentes, e a nota diz quantos."""
    textos = _textos(monkeypatch)
    fp.figura_da_rede_dos_conceitos(tmp_path / "a.png", _conceitos(40, 300), 10)
    nota = [t for t in textos if t.startswith("A ligação")][-1].replace("\n", " ")
    assert "pares mais frequentes de 300." in nota


def test_nome_repetido_depois_do_corte_continua_dois_nos() -> None:
    """RF-06 Dois nomes compridos que ficam iguais não viram um só."""
    nomes = [COMPRIDA + "a", COMPRIDA + "b"]
    rotulos = fp._rotular(nomes, figuras.encurtar)
    assert len(set(rotulos.values())) == 2


def test_cortar_pares_para_no_maximo_de_nomes() -> None:
    """RF-06 A rede não passa do número de palavras que se lê numa página."""
    pares = [("a", "b", 3.0), ("b", "c", 2.0), ("d", "e", 1.0), ("a", "c", 0.5)]
    assert fp.cortar_pares(pares, 3) == pares[:2]
    assert fp.cortar_pares(pares, 5) == pares


def test_rede_do_ppmi_nomeia_toda_palavra_e_diz_o_corte(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """RF-06 Nenhum ponto fica sem nome, e a nota diz quantos pares entraram."""
    textos = _textos(monkeypatch)
    pares = [_par(f"{COMPRIDA[:20]}{i}", f"{COMPRIDA[:18]}{i % 30}x", 9 - i / 50)
             for i in range(200)]
    fp.figura_do_ppmi(tmp_path / "a.png", pares)
    inicio = max(i for i, t in enumerate(textos) if t.startswith("Os "))
    quantos = int(textos[inicio].split()[1])
    assert "dos 200 da tabela" in textos[inicio]
    nomes = {n for p in pares[:quantos] for n in (p.forma_a, p.forma_b)}
    assert nomes <= set(textos)
