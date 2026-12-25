# Requisitos: RN-27
"""Testes do corpus colorido por classe (labiialex_pipeline/corpus_colorido.py).

O fixture é inventado: três UCIs, sete UCEs, textos com ``<``, ``&`` e aspas,
uma UCE na classe 0 e uma fora da matriz. A conferência relê o HTML com o
``html.parser`` da biblioteca padrão, independente do código que o monta.
"""

from __future__ import annotations

import re
from html.parser import HTMLParser

import pytest

from labiialex_pipeline import cores
from labiialex_pipeline import corpus_colorido as cc
from labiialex_pipeline.corpus_colorido import UceDoCorpus

#: UCEs inventadas, na ordem do ``uce_meta.csv``.
UCES = (
    UceDoCorpus("ENT01__uce0000", "ENT01", "a dieta <zero> & sal", (("grupo", "a"),)),
    UceDoCorpus("ENT01__uce0001", "ENT01", 'disse "basta" e saiu', (("grupo", "a"),)),
    UceDoCorpus("ENT02__uce0000", "ENT02", "o café d'água", (("grupo", "b&c"),)),
    UceDoCorpus("ENT02__uce0001", "ENT02", "sem forma retida", (("grupo", "b&c"),)),
    UceDoCorpus("ENT02__uce0002", "ENT02", "x < y > z", (("grupo", "b&c"),)),
    UceDoCorpus("ENT03__uce0000", "ENT03", "<script>alert(1)</script>",
                (("grupo", "<b>"), ("idade", "40"))),
    UceDoCorpus("ENT03__uce0001", "ENT03", "fim & ponto", (("grupo", "<b>"),
                                                           ("idade", "40"))),
)
#: Classe de cada UCE da matriz. ENT02__uce0001 fica fora da matriz.
CLASSES = {
    "ENT01__uce0000": 1, "ENT01__uce0001": 2, "ENT02__uce0000": 0,
    "ENT02__uce0002": 1, "ENT03__uce0000": 12, "ENT03__uce0001": 2,
}
ROTULOS = {1: "dieta / sal / zero", 2: "basta & <fim>", 12: ""}


class _Leitor(HTMLParser):
    """Relê o HTML: UCIs, UCEs (id, selo, classe CSS, texto) e a legenda."""

    def __init__(self) -> None:
        super().__init__()
        self.ucis: list[dict[str, object]] = []
        self.uces: list[dict[str, str]] = []
        self.legenda: list[list[str]] = []
        self.texto_total: list[str] = []
        self._campo: str | None = None
        self._na_legenda = False
        self._linha: list[str] | None = None
        self._celula: list[str] | None = None
        self.tags: set[str] = set()
        self.atributos: list[tuple[str, str | None]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.tags.add(tag)
        self.atributos.extend(attrs)
        classes = (dict(attrs).get("class") or "").split()
        if tag == "section" and "uci" in classes:
            self.ucis.append({"id": "", "variaveis": "", "uces": []})
        elif tag == "div" and "uce" in classes:
            uce = {"id": dict(attrs).get("data-uce") or "", "css": " ".join(classes),
                   "selo": "", "texto": ""}
            self.uces.append(uce)
            self.ucis[-1]["uces"].append(uce)  # type: ignore[union-attr]
        elif tag == "table" and "legenda" in classes:
            self._na_legenda = True
        elif self._na_legenda and tag == "tr":
            self._linha = []
        elif self._linha is not None and tag in ("td", "th"):
            self._celula = []
        for nome in ("selo", "texto", "uci-id", "variaveis"):
            if nome in classes and tag in ("span", "p", "h2") and self._campo is None:
                if nome in ("selo", "texto") and not self.uces:
                    continue
                if nome in ("selo", "texto") and self._na_legenda:
                    continue
                self._campo = nome

    def handle_endtag(self, tag: str) -> None:
        if tag in ("span", "p", "h2"):
            self._campo = None
        if tag in ("td", "th") and self._celula is not None and self._linha is not None:
            self._linha.append("".join(self._celula).strip())
            self._celula = None
        elif tag == "tr" and self._linha is not None:
            self.legenda.append(self._linha)
            self._linha = None
        elif tag == "table":
            self._na_legenda = False

    def handle_data(self, data: str) -> None:
        self.texto_total.append(data)
        if self._celula is not None:
            self._celula.append(data)
        if self._campo == "selo":
            self.uces[-1]["selo"] += data
        elif self._campo == "texto":
            self.uces[-1]["texto"] += data
        elif self._campo == "uci-id":
            self.ucis[-1]["id"] += data  # type: ignore[operator]
        elif self._campo == "variaveis":
            self.ucis[-1]["variaveis"] += data  # type: ignore[operator]


def _ler(html: str) -> _Leitor:
    """Relê o HTML com o ``_Leitor``."""
    leitor = _Leitor()
    leitor.feed(html)
    leitor.close()
    return leitor


@pytest.fixture(scope="module")
def html() -> str:
    return cc.montar_corpus_colorido(UCES, CLASSES, ROTULOS)


def test_montar_corpus_colorido_keeps_each_uce_text_after_unescape(html: str) -> None:
    """RN-27 O texto de cada UCE volta igual depois de desfazer o escape."""
    # Act
    leitor = _ler(html)

    # Assert
    assert [(u["id"], u["texto"]) for u in leitor.uces] == [
        (u.uce_id, u.texto) for u in UCES]


def test_montar_corpus_colorido_gives_each_uce_the_seal_of_its_class(
    html: str,
) -> None:
    """RN-27 Selo em texto: Classe N, Sem classe e Fora da matriz à parte."""
    # Arrange
    esperado = [
        "Classe 1", "Classe 2", "Sem classe", "Fora da matriz", "Classe 1",
        "Classe 12", "Classe 2",
    ]

    # Act
    leitor = _ler(html)

    # Assert
    assert [u["selo"] for u in leitor.uces] == esperado


def test_montar_corpus_colorido_groups_uces_by_uci_in_order(html: str) -> None:
    # Act
    leitor = _ler(html)

    # Assert
    assert [(u["id"], len(u["uces"])) for u in leitor.ucis] == [
        ("ENT01", 2), ("ENT02", 3), ("ENT03", 2)]
    assert leitor.ucis[2]["variaveis"] == "grupo: <b>; idade: 40"


def test_montar_corpus_colorido_escapes_corpus_and_variables(html: str) -> None:
    # Act
    leitor = _ler(html)

    # Assert: nenhum texto do corpus vira marcação
    assert "script" not in leitor.tags
    assert "b" not in leitor.tags
    assert "<script>" not in html
    assert "&lt;script&gt;" in html
    assert "&quot;basta&quot;" in html
    assert "d&#x27;água" in html


def test_montar_corpus_colorido_has_no_script_external_resource_or_date(
    html: str,
) -> None:
    # Act
    leitor = _ler(html)

    # Assert
    nomes = {nome for nome, _ in leitor.atributos}
    assert not nomes & {"src", "href"}
    assert not any(nome.startswith("on") for nome in nomes)
    assert "script" not in leitor.tags and "link" not in leitor.tags
    assert re.search(r"\b20\d\d-\d\d-\d\d\b", html) is None


def test_montar_corpus_colorido_repeats_same_string(html: str) -> None:
    # Act
    segunda = cc.montar_corpus_colorido(UCES, CLASSES, ROTULOS)

    # Assert
    assert segunda == html


def test_montar_corpus_colorido_warns_that_file_has_the_corpus(html: str) -> None:
    # Act
    texto = " ".join("".join(_ler(html).texto_total).split())

    # Assert
    assert cc.AVISO_DO_CORPUS in texto


def test_montar_corpus_colorido_legend_lists_classes_labels_and_counts(
    html: str,
) -> None:
    # Act
    legenda = _ler(html).legenda

    # Assert
    assert legenda[1:] == [
        ["Classe 1", "dieta / sal / zero", "2"],
        ["Classe 2", "basta & <fim>", "2"],
        ["Classe 12", cc.SEM_ROTULO, "1"],
        ["Sem classe", cc.DESCRICAO_SEM_CLASSE, "1"],
        ["Fora da matriz", cc.DESCRICAO_FORA_DA_MATRIZ, "1"],
    ]


def test_montar_corpus_colorido_without_labels_shows_no_label(html: str) -> None:
    # Act
    legenda = _ler(cc.montar_corpus_colorido(UCES, CLASSES, {})).legenda

    # Assert
    assert [linha[1] for linha in legenda[1:4]] == [cc.SEM_ROTULO] * 3


@pytest.mark.parametrize(
    ("classe", "css"),
    [(1, "classe-1"), (10, "classe-10"), (11, "classe-1"), (12, "classe-2"),
     (0, "sem-classe"), (None, "fora-da-matriz")],
)
def test_classe_css_repeats_color_above_ten(classe: int | None, css: str) -> None:
    # Act / Assert
    assert cc.classe_css(classe) == css


def test_montar_corpus_colorido_class_above_ten_reuses_color_with_own_seal(
    html: str,
) -> None:
    # Act
    uce = _ler(html).uces[5]

    # Assert
    assert uce["css"] == "uce classe-2"
    assert uce["selo"] == "Classe 12"


def _luminancia(cor: str) -> float:
    """Luminância relativa da WCAG 2.x de uma cor ``#rrggbb``.

    O limiar 0,04045 é o do sRGB (IEC 61966-2-1). A WCAG 2.x escreve 0,03928,
    e os dois dão o mesmo resultado nos 256 valores de 8 bits.
    """
    canais = []
    for i in (1, 3, 5):
        c = int(cor[i:i + 2], 16) / 255
        canais.append(c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4)
    r, g, b = canais
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def _contraste_com_preto(cor: str) -> float:
    """Razão de contraste da WCAG 2.x entre a cor e o preto (luminância 0)."""
    return (_luminancia(cor) + 0.05) / (0.0 + 0.05)


def test_paleta_has_ten_distinct_colors_with_contrast_against_black() -> None:
    """RN-27 Dez cores distintas, todas com contraste de 4,5:1 contra preto."""
    # Arrange
    todas = [*cc.PALETA_DAS_CLASSES, cc.COR_SEM_CLASSE, cc.COR_FORA_DA_MATRIZ]

    # Act
    contrastes = [_contraste_com_preto(cor) for cor in todas]

    # Assert
    assert len(cc.PALETA_DAS_CLASSES) == 10
    assert len({cor.lower() for cor in todas}) == len(todas)
    assert min(contrastes) >= 4.5


def test_contraste_formula_matches_known_wcag_values() -> None:
    # Act / Assert: branco 21:1, cinza #767676 é o menor com 4,5:1 sobre branco
    assert _contraste_com_preto("#ffffff") == pytest.approx(21.0)
    assert (1.05 / (_luminancia("#767676") + 0.05)) == pytest.approx(4.54, abs=0.01)


def test_montar_corpus_colorido_marks_out_of_matrix_with_dashed_border(
    html: str,
) -> None:
    # Assert
    assert re.search(r"\.fora-da-matriz\s*\{[^}]*dashed", html)


def test_montar_corpus_colorido_escapes_data_uce_attribute() -> None:
    """RN-27 O id da UCE no atributo data-uce passa pelo escape com aspas."""
    # Arrange
    uce_id = 'ENT"04&x<__uce0000'
    uces = [UceDoCorpus(uce_id, 'ENT"04&x<', "texto qualquer")]

    # Act
    html_uce = cc.montar_corpus_colorido(uces, {uce_id: 1}, {})

    # Assert
    assert _ler(html_uce).uces[0]["id"] == uce_id
    assert 'data-uce="ENT&quot;04&amp;x&lt;__uce0000"' in html_uce


def test_montar_corpus_colorido_keeps_given_order_not_alphabetical() -> None:
    # Arrange: ENT10 antes de ENT2, fora da ordem alfabética
    uces = [UceDoCorpus("ENT2__uce0000", "ENT2", "b"),
            UceDoCorpus("ENT10__uce0000", "ENT10", "a")]

    # Act
    leitor = _ler(cc.montar_corpus_colorido(uces, {}, {}))

    # Assert
    assert [u["id"] for u in leitor.uces] == ["ENT2__uce0000", "ENT10__uce0000"]


def test_montar_corpus_colorido_legend_seal_carries_class_color(
    html: str,
) -> None:
    # Assert: a legenda é a chave das cores
    assert '<span class="selo classe-1">Classe 1</span>' in html
    assert '<span class="selo classe-2">Classe 12</span>' in html
    assert f'<span class="selo {cc.CSS_SEM_CLASSE}">' in html
    assert f'<span class="selo {cc.CSS_FORA_DA_MATRIZ}">' in html


def test_fundos_seguem_a_cor_escolhida(monkeypatch: pytest.MonkeyPatch) -> None:
    """RF-07 Com cores escolhidas, o fundo é o tom claro delas, com contraste."""
    trocada = cores.PALETAS[3].escolha
    monkeypatch.setattr(cores, "escolha", lambda: trocada)
    css = cc._css()
    for tom in cores.fazer_tons(trocada)["claro"]:
        assert tom in css
        assert cores.medir_contraste(tom, "#000000") >= 4.5
    monkeypatch.setattr(cores, "escolha", lambda: cores.ORIGINAL)
    assert all(cor in cc._css() for cor in cc.PALETA_DAS_CLASSES)
