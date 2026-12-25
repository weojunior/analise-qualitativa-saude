# Requisitos: RF-06
"""Testes das figuras das classes, dos grupos, dos tópicos e da busca."""

from __future__ import annotations

import csv
import math
import re
from collections.abc import Callable
from pathlib import Path
from typing import Any

import matplotlib.pyplot as plt
import numpy as np
import pytest
from PIL import Image

from labiialex_pipeline import figuras, figuras_classes as fc

CIFROES = "$dor$ e $medo$"
LONGO = "Enfermeira da unidade de internação pediátrica do turno da noite"


def _termo(classe: int, forma: str, qui2: float, sinal: str = "+") -> dict[str, Any]:
    return {"classe": classe, "forma": forma, "qui2": qui2, "sinal": sinal,
            "n_classe": 7, "n_total": 9}


def _escore(
    grupo: str, forma: str, score: float, sinal: str = "+",
) -> dict[str, Any]:
    return {"form": forma, "part": grupo, "score": score, "sign": sinal,
            "observed": 4, "expected": 1.5}


def _peso(topico: int, rank: int, forma: str, peso: float) -> dict[str, Any]:
    return {"topico": topico, "rank": rank, "forma": forma, "peso": peso}


def _pares(n: int) -> list[dict[str, Any]]:
    return [{"topico_a": a, "topico_b": b, "cosseno": 1 / (a + b)}
            for a in range(1, n + 1) for b in range(a + 1, n + 1)]


def _rotulos(n: int) -> list[dict[str, Any]]:
    return [{"topico": t, "rotulo": CIFROES if t == 2 else LONGO}
            for t in range(1, n + 1)]


def _teste(k: int, **outros: Any) -> dict[str, Any]:
    return {"k": k, "n_classes": k, "estabilidade": 0.8, "rand": 1.0,
            "menor_classe": 9, "percentual_classificado": 97.4,
            "desatualizado": False, **outros}


def _textos(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Guarda todo texto da figura no momento em que ela é gravada."""
    vistos: list[str] = []
    original = figuras.salvar

    def _salvar(fig: Any, caminho: Path) -> None:
        fig.canvas.draw()
        vistos.extend(t.get_text() for t in fig.findobj(plt.Text) if t.get_text())
        original(fig, caminho)

    monkeypatch.setattr(figuras, "salvar", _salvar)
    monkeypatch.setattr(fc, "salvar", _salvar)
    return vistos


def _nota(vistos: list[str]) -> str:
    return " ".join(max(vistos, key=len).split())


#: Cada figura com o dado de costume, o de um elemento só e o que passa do corte.
DESENHOS: dict[str, Callable[[Path], Any]] = {
    "palavras": lambda c: fc.desenhar_palavras_das_classes(
        c, [_termo(1, CIFROES, 9.5), _termo(2, LONGO, 4)], 2),
    "palavras_de_uma": lambda c: fc.desenhar_palavras_das_classes(
        c, [_termo(1, "fome", 9.5)], 1),
    "palavras_de_muitas": lambda c: fc.desenhar_palavras_das_classes(
        c, [_termo(k, f"p{i}", i + 1) for k in range(1, 21) for i in range(30)], 20),
    "pares": lambda c: fc.desenhar_pares(
        c, {(1, 1): 0.9, (1, 2): None, (2, 2): 1.0}, 8),
    "pares_de_12": lambda c: fc.desenhar_pares(
        c, {(a, b): 0.1 for a in range(1, 13) for b in range(a, 13)}, 8),
    "especificidades": lambda c: fc.desenhar_especificidades(
        c, "papel", [_escore(LONGO, CIFROES, 5), _escore(LONGO, "fome", 3, "-")]),
    "especificidades_de_muitos": lambda c: fc.desenhar_especificidades(
        c, "papel", [_escore(f"{LONGO} {g}", f"p{i}", i + 2, "+-"[i % 2])
                     for g in range(30) for i in range(30)]),
    "topicos": lambda c: fc.desenhar_palavras_dos_topicos(
        c, [_peso(1, 1, CIFROES, 0.2), _peso(2, 1, LONGO, 40.0)]),
    "topicos_com_vazio": lambda c: fc.desenhar_palavras_dos_topicos(
        c, [_peso(1, 1, "fome", 40.0), _peso(2, 1, "casa", 0.25)]),
    "topicos_por_grupo": lambda c: fc.desenhar_topicos_por_grupo(
        c, [(CIFROES, 1, np.array([0.3, 0.7])), (LONGO, 2, np.array([1.0, 0.0]))],
        "documentos", 1),
    "topicos_por_muitos": lambda c: fc.desenhar_topicos_por_grupo(
        c, [(f"g{i:02d}", i + 1, np.full(40, 0.025)) for i in range(60)], "trechos"),
    "ocorrencias": lambda c: fc.desenhar_ocorrencias(
        c, {CIFROES: [0, 3], LONGO: [9]}, {CIFROES: 10, "B": 5, LONGO: 10}),
    "ocorrencias_de_muitos": lambda c: fc.desenhar_ocorrencias(
        c, {f"{LONGO} {i}": [1] * (i + 1) for i in range(80)},
        {f"{LONGO} {i}": 50 for i in range(80)}),
    "semelhanca": lambda c: fc.desenhar_semelhanca(c, _pares(4), _rotulos(4)),
    "semelhanca_de_dois": lambda c: fc.desenhar_semelhanca(c, _pares(2), _rotulos(2)),
    "semelhanca_de_50": lambda c: fc.desenhar_semelhanca(c, _pares(50), _rotulos(50)),
    "teste": lambda c: fc.desenhar_teste_de_classes(
        c, [_teste(3), _teste(4, rand=None), _teste(5, n_classes=4)]),
    "teste_de_um": lambda c: fc.desenhar_teste_de_classes(c, [_teste(3)]),
}


@pytest.mark.parametrize("nome", DESENHOS)
def test_figura_cabe_na_pagina_e_repete_os_bytes(tmp_path: Path, nome: str) -> None:
    """RF-06 Cada figura tem 600 dpi, cabe na página e é a mesma em duas rodadas."""
    abertas = plt.get_fignums()
    for arquivo in ("a.png", "b.png"):
        DESENHOS[nome](tmp_path / arquivo)
    assert (tmp_path / "a.png").read_bytes() == (tmp_path / "b.png").read_bytes()
    with Image.open(tmp_path / "a.png") as imagem:
        assert round(imagem.info["dpi"][0]) == figuras.DPI
        assert imagem.width <= round(figuras.LARGURA_DA_PAGINA * figuras.DPI)
        assert imagem.height <= round(figuras.ALTURA_MAXIMA * figuras.DPI)
    assert plt.get_fignums() == abertas


@pytest.mark.parametrize("nome", DESENHOS)
def test_texto_nenhum_sai_da_figura(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, nome: str,
) -> None:
    """RF-06 Nome comprido é cortado, e não a borda da figura."""
    sobras: list[float] = []
    original = figuras.salvar

    def _salvar(fig: Any, caminho: Path) -> None:
        fig.canvas.draw()
        caixa, (largura, altura) = fig.get_tightbbox(), fig.get_size_inches()
        sobras.append(min(caixa.x0, caixa.y0, largura - caixa.x1, altura - caixa.y1))
        original(fig, caminho)

    monkeypatch.setattr(figuras, "salvar", _salvar)
    monkeypatch.setattr(fc, "salvar", _salvar)
    DESENHOS[nome](tmp_path / "a.png")
    assert sobras[0] > -0.01


@pytest.mark.parametrize("desenhar", [
    lambda c: fc.desenhar_palavras_das_classes(c, [_termo(1, "a", 3, "-")], 1),
    lambda c: fc.desenhar_pares(c, {(1, 2): None}, 8),
    lambda c: fc.desenhar_especificidades(c, "papel", []),
    lambda c: fc.desenhar_palavras_dos_topicos(c, []),
    lambda c: fc.desenhar_palavras_dos_topicos(c, [_peso(1, 1, "casa", 0.25)]),
    lambda c: fc.desenhar_semelhanca(c, [], _rotulos(1)),
])
def test_sem_dado_a_figura_antiga_sai_e_vem_o_aviso(
    tmp_path: Path, desenhar: Callable[[Path], str | None],
) -> None:
    """RF-06 Sem o que desenhar, não fica figura de rodada anterior."""
    caminho = tmp_path / "a.png"
    caminho.write_bytes(b"antiga")
    assert "não foi gravada" in (desenhar(caminho) or "")
    assert not caminho.exists()


def test_sem_ocorrencia_e_sem_teste_a_figura_antiga_sai(tmp_path: Path) -> None:
    """RF-06 A busca vazia e o teste vencido não deixam figura."""
    for nome, desenhou in (
            ("k.png", lambda c: fc.desenhar_ocorrencias(c, {}, {"A": 9})),
            ("t.png", lambda c: fc.desenhar_teste_de_classes(
                c, [_teste(3, desatualizado=True)]))):
        (tmp_path / nome).write_bytes(b"antiga")
        assert desenhou(tmp_path / nome) is False
        assert not (tmp_path / nome).exists()


def test_palavras_das_classes_so_acima_do_esperado_e_em_ordem() -> None:
    """RF-06 Entram as formas de sinal +, da maior para a menor."""
    escolhidas = fc.escolher_palavras_das_classes([
        _termo(2, "b", 3), _termo(2, "a", 12.04), _termo(2, "c", 90, "-")])
    assert [(b.rotulo, b.texto) for b in escolhidas[2]] == [
        ("a", "12,0 (7)"), ("b", "3,0 (7)")]


def test_nota_das_palavras_diz_a_classe_sem_forma(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """RF-06 A classe que falta na figura é citada na nota."""
    vistos = _textos(monkeypatch)
    fc.desenhar_palavras_das_classes(tmp_path / "a.png", [_termo(1, "a", 5)], 2)
    assert "Classe 1" in vistos
    assert "Sem palavra acima do esperado: classe 2." in _nota(vistos)


def test_quantas_formas_cabem_diminui_com_os_paineis() -> None:
    """RF-06 Mais painéis, menos barras em cada um, sem passar do mínimo."""
    quantas = [fc.contar_formas_por_painel(n) for n in (1, 6, 12, 15, 60)]
    assert quantas[0] == fc.MAX_FORMAS
    assert quantas == sorted(quantas, reverse=True)
    assert quantas[-1] == fc.MIN_FORMAS


def test_pares_ficam_na_metade_de_baixo() -> None:
    """RF-06 Cada par aparece uma vez, com a classe maior na linha."""
    classes, matriz = fc.montar_pares({(1, 1): 0.9, (1, 3): 0.2, (3, 3): None})
    assert classes == [1, 3]
    assert matriz[1, 0] == 0.2
    assert np.isnan(matriz[0, 1]) and np.isnan(matriz[1, 1])


def test_especificidades_dao_o_lugar_vago_ao_outro_sentido() -> None:
    """RF-06 As evitadas ficam embaixo, e o corte usa as vagas dos dois lados."""
    muitas = [_escore("mae", f"a{i}", 30 - i) for i in range(20)]
    so_acima = fc.escolher_especificidades(muitas)["mae"]
    assert len(so_acima) == fc.MAX_FORMAS_COM_SENTIDO
    dos_dois = fc.escolher_especificidades(
        [*muitas, *(_escore("mae", f"b{i}", 9 - i, "-") for i in range(6))])["mae"]
    assert len(dos_dois) == fc.MAX_FORMAS_COM_SENTIDO
    assert [b.valor for b in dos_dois[-5:]] == [-5, -6, -7, -8, -9]


@pytest.mark.parametrize("enorme", [math.inf, 300.0, 1e9])
def test_escore_infinito_vai_ao_fim_da_escala_com_o_texto_proprio(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, enorme: float,
) -> None:
    """RF-06 O escore que a conta não distingue não achata as outras barras."""
    linhas = [_escore("mae", "a", enorme), _escore("mae", "b", 10)]
    barras = fc.escolher_especificidades(linhas)["mae"]
    assert barras[0].texto == "\u2265 300 (4)"
    assert barras[0].valor == pytest.approx(11.5)
    vistos = _textos(monkeypatch)
    fc.desenhar_especificidades(tmp_path / "a.png", "papel", linhas)
    assert "não distingue escore acima de 300" in _nota(vistos)


def test_corte_de_grupos_vai_para_a_nota(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """RF-06 Grupo que não coube é contado na nota."""
    vistos = _textos(monkeypatch)
    DESENHOS["especificidades_de_muitos"](tmp_path / "a.png")
    assert "A figura mostra 10 de 30 grupos" in _nota(vistos)


def test_abreviar_nomes_nao_deixa_dois_iguais() -> None:
    """RF-06 Nomes que só diferem no fim continuam diferentes."""
    curtos = fc.abreviar_nomes([f"{LONGO} 1", f"{LONGO} 2", "mae"], 30)
    assert len(set(curtos)) == 3
    assert curtos[0].endswith("1") and curtos[1].endswith("2")
    assert max(map(len, curtos)) <= 30
    meio = [f"{'a' * 40}{n}{'b' * 40}" for n in (1, 2)]
    assert len(set(fc.abreviar_nomes(meio, 20))) == 2


def test_media_por_grupo_deixa_fora_quem_nao_tem_valor() -> None:
    """RF-06 O documento sem valor não entra em grupo nenhum."""
    pesos = np.array([[1.0, 0.0], [0.0, 1.0], [0.5, 0.5]])
    medias = fc.calcular_media_por_grupo(pesos, ["pai", "pai", None])
    assert [(nome, n, m.tolist()) for nome, n, m in medias] == [
        ("pai", 2, [0.5, 0.5])]


def test_ocorrencia_vira_posicao_no_documento_dela() -> None:
    """RF-06 A posição é a do meio da palavra, em % do próprio documento."""
    lugares = fc.situar_ocorrencias({"B": [0], "A": [0, 9]}, {"A": 10, "B": 4, "C": 3})
    assert lugares == {"A": [5.0, 95.0], "B": [12.5]}


def test_corte_de_documentos_fica_com_os_de_mais_ocorrencias() -> None:
    """RF-06 Com documentos demais, saem os de menos ocorrências."""
    posicoes = {f"d{i}": [0] * (i + 1) for i in range(50)}
    lugares = fc.situar_ocorrencias(posicoes, dict.fromkeys(posicoes, 60))
    assert list(lugares) == [f"d{i}" for i in range(50 - fc.MAX_DOCUMENTOS, 50)]


def test_figura_dos_embeddings_sai_dos_csv(tmp_path: Path) -> None:
    """RF-06 A figura é a mesma feita dos arquivos da pasta."""
    for nome, linhas in ((fc.TABELA_DA_SEMELHANCA, _pares(3)),
                         (fc.TABELA_DOS_ROTULOS, _rotulos(3))):
        with (tmp_path / nome).open("w", encoding="utf-8", newline="") as arquivo:
            escritor = csv.DictWriter(arquivo, linhas[0], delimiter=";")
            escritor.writeheader()
            escritor.writerows(linhas)
    assert fc.desenhar_pasta_dos_embeddings(tmp_path) is None
    assert (tmp_path / fc.FIGURA_DA_SEMELHANCA).is_file()


def test_teste_de_classes_so_compara_a_preparacao_atual() -> None:
    """RF-06 A medida que nenhum teste tem não vira painel vazio."""
    atuais, medidas = fc.escolher_medidas_do_teste(
        [_teste(3, rand=None), _teste(4, rand=None, estabilidade=None),
         _teste(5, desatualizado=True)])
    assert [v["k"] for v in atuais] == [3, 4]
    assert "rand" not in medidas
    assert medidas["estabilidade"] == [(3, 0.8)]


def test_nota_do_teste_diz_o_que_ficou_fora(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """RF-06 O número não formado e o teste vencido vão para a nota."""
    vistos = _textos(monkeypatch)
    fc.desenhar_teste_de_classes(tmp_path / "a.png", [
        _teste(3), _teste(6, n_classes=5), _teste(7, desatualizado=True)])
    nota = _nota(vistos)
    assert "6 (formou 5)" in nota
    assert "antes da última preparação: 7." in nota


@pytest.mark.parametrize(("valores", "vales"), [
    ([0.5, 1.0, 0.7, 0.6, 0.7], [0, 3]), ([1.0, 1.0, 1.0], []), ([0.4], []),
    ([3.0, 3.0, 1.0, 1.0], [2])])
def test_numero_do_teste_fica_fora_da_linha(
    valores: list[float], vales: list[int],
) -> None:
    """RF-06 No ponto mais baixo que os vizinhos, o número vai para baixo dele."""
    achados = [i for i in range(len(valores))
               if fc._e_vale(valores, i)]
    assert achados == vales


def test_topico_sem_uso_sai_marcado_e_sem_palavra(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """RF-06 As palavras do tópico vazio são só o desempate, e não entram."""
    vistos = _textos(monkeypatch)
    DESENHOS["topicos_com_vazio"](tmp_path / "a.png")
    assert "Tópico 2 (sem uso)" in vistos
    assert "fome" in vistos and "casa" not in vistos
    assert "Sem uso: nenhuma palavra chega a uma ocorrência no tópico." in _nota(vistos)


def test_topico_no_peso_1_conta_como_usado(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """RF-06 O corte do tópico sem uso é o da interpretação: abaixo de 1."""
    vistos = _textos(monkeypatch)
    fc.desenhar_palavras_dos_topicos(tmp_path / "a.png", [_peso(1, 1, "casa", 1.0)])
    assert "casa" in vistos and not any("sem uso" in t.lower() for t in vistos)


def test_nota_das_especificidades_diz_a_chance_de_que_e_o_corte(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """RN-05 A nota explica o escore e o corte sem jargão."""
    vistos = _textos(monkeypatch)
    DESENHOS["especificidades"](tmp_path / "a.png")
    nota = _nota(vistos)
    assert "chance de uma diferença assim ou maior" in nota
    assert "ao acaso entre os grupos" in nota
    assert "Só entram escores a partir de 2." in nota


@pytest.mark.parametrize("nome", ["especificidades", "topicos_por_grupo"])
def test_nome_de_grupo_usa_duas_linhas(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, nome: str,
) -> None:
    """RF-06 O nome que cabe em duas linhas sai inteiro."""
    grupo = "Assistentes sociais do ambulatório central"
    vistos = _textos(monkeypatch)
    if nome == "especificidades":
        fc.desenhar_especificidades(tmp_path / "a.png", "papel",
                                    [_escore(grupo, "fome", 5)])
    else:
        fc.desenhar_topicos_por_grupo(
            tmp_path / "a.png", [(grupo, 2, np.array([0.5, 0.5]))], "documentos")
    assert any(grupo in t.replace("\n", " ") for t in vistos)


def test_nomes_em_duas_linhas_continuam_diferentes() -> None:
    """RF-06 O corte do nome enorme não junta dois grupos."""
    nomes = fc.escrever_em_duas_linhas([f"{'grupo ' * 20}{i}" for i in range(3)], 30)
    assert len(set(nomes)) == 3
    assert all(nome.count("\n") <= 1 for nome in nomes)


def test_medida_que_falta_interrompe_a_linha_do_teste(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """RF-04 A linha não passa por cima do número sem a medida."""
    linhas: list[list[float]] = []
    vistos = _textos(monkeypatch)
    ver_textos = fc.salvar

    def _salvar(fig: Any, caminho: Path) -> None:
        linhas.extend(list(ax.lines[0].get_ydata()) for ax in fig.axes if ax.lines)
        ver_textos(fig, caminho)

    monkeypatch.setattr(fc, "salvar", _salvar)
    fc.desenhar_teste_de_classes(tmp_path / "a.png", [
        _teste(3), _teste(4, estabilidade=None), _teste(6)])
    assert np.isnan(linhas[0][1]) and len(linhas[0]) == 3
    assert not np.isnan(linhas[1]).any()
    assert "Linha interrompida: medida que falta" in _nota(vistos)


@pytest.mark.parametrize("nome", ["palavras", "especificidades", "topicos"])
def test_figura_diz_palavra_e_nao_forma(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, nome: str,
) -> None:
    """RF-06 A figura fala como quem lê o artigo."""
    vistos = _textos(monkeypatch)
    DESENHOS[nome](tmp_path / "a.png")
    assert not any(re.search(r"\bformas?\b|\bUCE\b", t) for t in vistos)


def test_topicos_por_grupo_corta_os_grupos_menores(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """RF-06 Acima do limite, ficam os grupos com mais documentos."""
    linhas: list[list[str]] = []
    original = fc.desenhar_calor

    def guardar(ax: Any, matriz: Any, nomes: Any, *resto: Any, **opcoes: Any) -> Any:
        linhas.append(list(nomes))
        return original(ax, matriz, nomes, *resto, **opcoes)

    monkeypatch.setattr(fc, "desenhar_calor", guardar)
    n = fc.MAX_GRUPOS + 2
    fc.desenhar_topicos_por_grupo(
        tmp_path / "a.png", [(f"g{i:02d}", i + 1, np.array([0.4, 0.6]))
                             for i in range(n)], "documentos")
    texto = " ".join(linhas[0])
    assert "g00" not in texto and "g01" not in texto and f"g{n - 1}" in texto
