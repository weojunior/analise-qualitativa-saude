# Requisitos: RN-43, RNF-08
"""Testes do núcleo do explorador: leitura das saídas, JSON e HTML.

As pastas são montadas à mão em ``tmp_path``, com poucas linhas, no formato
que o ``run_simi.py``, o ``run_chd.py`` e o ``run_lda.py`` gravam.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from labiialex_pipeline import cores, explorador, manifesto
from labiialex_pipeline.errors import ExploradorError, PipelineError

NOS = ("forma;frequencia;comunidade\n"
       "comida;20;0\nfome;12;0\nenjoo;9;1\n")
ARESTAS = ("forma_i;forma_j;peso;coocorrencia\n"
           "comida;fome;11.0;11\nfome;enjoo;3.5;3\n")
CENTRALIDADES = ("forma;grau;forca;intermediacao;proximidade;autovetor\n"
                 "comida;1;11.0;0.0;0.666667;0.5\n"
                 "fome;2;14.5;1.0;1.0;0.707107\n"
                 "enjoo;1;3.5;0.0;0.666667;\n")
ROTULOS = ("classe;n_uce;rotulo;termos\n"
           "1;10;comida / fome;comida, fome\n2;7;enjoo;enjoo\n")
TERMOS_CHD = ("classe;forma;qui2;sinal;n_classe;n_total\n"
              "1;comida;12.5;+;9;10\n1;enjoo;-4.1;-;0;9\n2;enjoo;20.25;+;9;9\n")
TOPICOS = ("topico;rank;forma;peso\n"
           "1;1;comida;10.25\n1;2;fome;7.5\n2;1;enjoo;6.0\n")


def _gexf(nos: list[tuple[str, float, float]]) -> str:
    corpo = "".join(
        f'<node id="{i}" label="{forma}"><viz:position x="{x}" y="{y}" z="0.0" />'
        "</node>"
        for i, (forma, x, y) in enumerate(nos))
    return ("<?xml version='1.0' encoding='utf-8'?>\n"
            '<gexf xmlns:viz="http://www.gexf.net/1.2draft/viz" '
            'xmlns="http://www.gexf.net/1.2draft" version="1.2">'
            f'<graph defaultedgetype="undirected"><nodes>{corpo}</nodes>'
            "</graph></gexf>\n")


GEXF = _gexf([("comida", 10.5, -3.25), ("fome", 0.0, 4.0), ("enjoo", -7.75, 1.0)])


def _gravar(pasta: Path, nome: str, texto: str) -> Path:
    caminho = pasta / nome
    caminho.parent.mkdir(parents=True, exist_ok=True)
    caminho.write_text(texto, encoding="utf-8")
    return caminho


def _pasta_completa(tmp_path: Path) -> Path:
    # pasta de versão sem manifesto: sem isto, a preparação conta como interrompida
    _gravar(tmp_path, "prepared.json", "{}")
    _gravar(tmp_path, "simi/simi_nodes.csv", NOS)
    _gravar(tmp_path, "simi/simi_edges.csv", ARESTAS)
    _gravar(tmp_path, "simi/simi_centralidades.csv", CENTRALIDADES)
    _gravar(tmp_path, "simi/simi_graph.gexf", GEXF)
    _gravar(tmp_path, "chd/rotulos_classes.csv", ROTULOS)
    _gravar(tmp_path, "chd/characteristic_terms.csv", TERMOS_CHD)
    _gravar(tmp_path, "lda/lda_topics_py.csv", TOPICOS)
    return tmp_path


def test_montar_dados_le_os_tres_paineis(tmp_path: Path) -> None:
    """RN-43 Lê similitude, CHD e LDA com os números das células."""
    # Arrange
    pasta = _pasta_completa(tmp_path)

    # Act
    dados = explorador.montar_dados(pasta)

    # Assert
    assert dados["avisos"] == []
    simi = dados["similitude"]
    assert [n["forma"] for n in simi["nos"]] == ["comida", "fome", "enjoo"]
    assert simi["nos"][0] == {
        "forma": "comida", "frequencia": 20, "comunidade": 0, "x": 10.5,
        "y": -3.25, "grau": 1, "forca": 11.0, "intermediacao": 0.0,
        "proximidade": 0.666667, "autovetor": 0.5}
    assert simi["nos"][2]["autovetor"] is None
    assert simi["arestas"][1] == {"forma_i": "fome", "forma_j": "enjoo",
                                  "peso": 3.5, "coocorrencia": 3}
    assert dados["chd"]["classes"] == [
        {"classe": 1, "n_uce": 10, "rotulo": "comida / fome"},
        {"classe": 2, "n_uce": 7, "rotulo": "enjoo"}]
    assert dados["chd"]["termos"][1] == {
        "classe": 1, "forma": "enjoo", "qui2": -4.1, "sinal": "-",
        "n_classe": 0, "n_total": 9}
    assert dados["lda"]["termos"][2] == {"topico": 2, "rank": 1,
                                         "forma": "enjoo", "peso": 6.0}


def test_montar_dados_leva_a_cor_escolhida(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """RF-07 A cor vai no HTML só quando não é a original."""
    pasta = _pasta_completa(tmp_path)
    assert "cores" not in explorador.montar_dados(pasta)
    cinza = next(p for p in cores.PALETAS if p.id == "preto_branco_cinza").escolha
    monkeypatch.setattr(cores, "escolha", lambda: cinza)
    levadas = explorador.montar_dados(pasta)["cores"]
    assert levadas["classes"] == list(cinza.classes)
    assert cores.medir_contraste(levadas["claro"][1], "#ffffff") >= 3
    assert cores.medir_contraste(levadas["escuro"][0], "#000000") >= 3


def test_montar_dados_registra_o_sha256_de_cada_fonte(tmp_path: Path) -> None:
    # Arrange
    import hashlib
    pasta = _pasta_completa(tmp_path)

    # Act
    dados = explorador.montar_dados(pasta)

    # Assert
    assert sorted(dados["fontes"]) == sorted([
        "simi/simi_nodes.csv", "simi/simi_edges.csv",
        "simi/simi_centralidades.csv", "simi/simi_graph.gexf",
        "chd/rotulos_classes.csv", "chd/characteristic_terms.csv",
        "lda/lda_topics_py.csv"])
    esperado = hashlib.sha256((pasta / "simi/simi_graph.gexf").read_bytes())
    assert dados["fontes"]["simi/simi_graph.gexf"] == esperado.hexdigest()


def test_montar_dados_sem_comunidade_grava_nulo(tmp_path: Path) -> None:
    # Arrange
    pasta = _pasta_completa(tmp_path)
    _gravar(pasta, "simi/simi_nodes.csv",
            "forma;frequencia;comunidade\ncomida;20;\nfome;12;\nenjoo;9;\n")

    # Act
    dados = explorador.montar_dados(pasta)

    # Assert
    assert [n["comunidade"] for n in dados["similitude"]["nos"]] == [None] * 3


def test_montar_dados_similitude_sem_ligacoes_tem_zero_arestas(
    tmp_path: Path,
) -> None:
    """RN-43 O simi_edges.csv do grafo sem arestas (só a quebra de linha que
    o pandas grava) vira zero ligações, e o painel sai."""
    # Arrange
    pasta = _pasta_completa(tmp_path)
    _gravar(pasta, "simi/simi_edges.csv", "\n")

    # Act
    dados = explorador.montar_dados(pasta)

    # Assert
    assert dados["similitude"]["arestas"] == []
    assert len(dados["similitude"]["nos"]) == 3
    assert dados["chd"] is not None


def test_montar_dados_celula_com_separador_unicode_fica_inteira(
    tmp_path: Path,
) -> None:
    """RN-43 U+2028, U+0085 e \\x1c dentro da célula não quebram a linha,
    como no pandas."""
    # Arrange
    pasta = _pasta_completa(tmp_path)
    rotulo = "a\u2028b\x85c\x1cd"
    _gravar(pasta, "chd/rotulos_classes.csv",
            f"classe;n_uce;rotulo;termos\n1;10;{rotulo};x\n")

    # Act
    dados = explorador.montar_dados(pasta)

    # Assert
    assert dados["chd"]["classes"] == [
        {"classe": 1, "n_uce": 10, "rotulo": rotulo}]


def test_montar_dados_sem_centralidades_segue_com_aviso(tmp_path: Path) -> None:
    # Arrange
    pasta = _pasta_completa(tmp_path)
    (pasta / "simi/simi_centralidades.csv").unlink()

    # Act
    dados = explorador.montar_dados(pasta)

    # Assert
    assert dados["similitude"]["nos"][0]["grau"] is None
    assert any("simi_centralidades.csv" in a for a in dados["avisos"])


@pytest.mark.parametrize(
    ("ausente", "painel"),
    [
        ("simi/simi_nodes.csv", "similitude"),
        ("simi/simi_edges.csv", "similitude"),
        ("simi/simi_graph.gexf", "similitude"),
        ("chd/rotulos_classes.csv", "chd"),
        ("chd/characteristic_terms.csv", "chd"),
        ("lda/lda_topics_py.csv", "lda"),
    ],
)
def test_montar_dados_etapa_ausente_omite_o_painel_com_aviso(
    tmp_path: Path, ausente: str, painel: str,
) -> None:
    """RN-43 Etapa sem arquivo vira painel omitido com aviso."""
    # Arrange
    pasta = _pasta_completa(tmp_path)
    (pasta / ausente).unlink()

    # Act
    dados = explorador.montar_dados(pasta)

    # Assert
    assert dados[painel] is None
    assert any(ausente in a for a in dados["avisos"])
    outros = {"similitude", "chd", "lda"} - {painel}
    assert all(dados[p] is not None for p in outros)


def test_montar_dados_sem_nenhuma_etapa_para_com_erro(tmp_path: Path) -> None:
    """RNF-08 Sem nenhuma etapa gravada, ExploradorError."""
    # Act / Assert
    with pytest.raises(ExploradorError, match="nenhuma etapa"):
        explorador.montar_dados(tmp_path)


def test_explorador_error_e_erro_do_pipeline() -> None:
    assert issubclass(ExploradorError, PipelineError)


@pytest.mark.parametrize(
    ("arquivo", "conteudo", "trecho"),
    [
        ("simi/simi_nodes.csv", "forma;frequencia\ncomida;20\n", "comunidade"),
        ("simi/simi_nodes.csv", "", "cabeçalho"),
        ("simi/simi_nodes.csv",
         "forma;frequencia;comunidade\ncomida;vinte;0\nfome;12;0\nenjoo;9;1\n",
         "linha 2"),
        ("simi/simi_nodes.csv",
         "forma;frequencia;comunidade\ncomida;20;0;9\nfome;12;0\nenjoo;9;1\n",
         "células"),
        ("simi/simi_nodes.csv",
         "forma;frequencia;comunidade\ncomida;;0\nfome;12;0\nenjoo;9;1\n",
         "vazia"),
        ("simi/simi_nodes.csv",
         "forma;frequencia;comunidade\ncomida;20;0\ncomida;12;0\nenjoo;9;1\n",
         "repetida"),
        ("simi/simi_edges.csv",
         "forma_i;forma_j;peso;coocorrencia\ncomida;sal;1.0;1\n", "fora"),
        ("simi/simi_edges.csv",
         "forma_i;forma_j;peso;coocorrencia\ncomida;fome;inf;1\n", "finito"),
        ("simi/simi_centralidades.csv",
         "forma;grau;forca;intermediacao;proximidade;autovetor\n"
         "comida;1;1.0;0.0;1.0;1.0\n", "formas"),
        ("chd/characteristic_terms.csv",
         "classe;forma;qui2;sinal;n_classe;n_total\n1;comida;nan;+;1;1\n",
         "finito"),
        ("chd/characteristic_terms.csv",
         "classe;forma;qui2;sinal;n_classe;n_total\n1;comida;1.0;x;1;1\n",
         "sinal"),
        ("lda/lda_topics_py.csv", "topico;rank;forma;peso\n1;1.5;comida;1.0\n",
         "linha 2"),
    ],
)
def test_montar_dados_csv_invalido_para_com_erro(
    tmp_path: Path, arquivo: str, conteudo: str, trecho: str,
) -> None:
    """RNF-08 CSV inválido para com ExploradorError."""
    # Arrange
    pasta = _pasta_completa(tmp_path)
    _gravar(pasta, arquivo, conteudo)

    # Act / Assert
    with pytest.raises(ExploradorError, match=trecho):
        explorador.montar_dados(pasta)


def test_montar_dados_csv_fora_do_utf8_para_com_erro(tmp_path: Path) -> None:
    # Arrange
    pasta = _pasta_completa(tmp_path)
    (pasta / "chd/rotulos_classes.csv").write_bytes(
        "classe;n_uce;rotulo;termos\n1;10;alimentação;x\n".encode("latin-1"))

    # Act / Assert
    with pytest.raises(ExploradorError, match="UTF-8"):
        explorador.montar_dados(pasta)


@pytest.mark.parametrize(
    ("conteudo", "trecho"),
    [
        ("<gexf><nodes><node", "GEXF"),
        (_gexf([("comida", 1.0, 2.0), ("fome", 0.0, 4.0)]), "formas"),
        (_gexf([("comida", 1.0, 2.0), ("fome", 0.0, 4.0), ("enjoo", 1.0, 1.0),
                ("sal", 1.0, 1.0)]), "formas"),
        (GEXF.replace('x="10.5"', 'x="dez"'), "posição"),
        (GEXF.replace('<viz:position x="10.5" y="-3.25" z="0.0" />', ""),
         "posição"),
    ],
)
def test_montar_dados_gexf_invalido_para_com_erro(
    tmp_path: Path, conteudo: str, trecho: str,
) -> None:
    """RNF-08 GEXF inválido para com ExploradorError."""
    # Arrange
    pasta = _pasta_completa(tmp_path)
    _gravar(pasta, "simi/simi_graph.gexf", conteudo)

    # Act / Assert
    with pytest.raises(ExploradorError, match=trecho):
        explorador.montar_dados(pasta)


def test_mensagem_de_erro_nao_traz_a_forma(tmp_path: Path) -> None:
    # Arrange
    pasta = _pasta_completa(tmp_path)
    _gravar(pasta, "simi/simi_nodes.csv",
            "forma;frequencia;comunidade\nsegredo;20;0\nsegredo;12;0\n")

    # Act
    with pytest.raises(ExploradorError) as erro:
        explorador.montar_dados(pasta)

    # Assert
    assert "segredo" not in str(erro.value)


def test_serializar_dados_escapa_os_caracteres_do_html() -> None:
    """RN-43 O JSON escapa <, > e & e volta igual."""
    # Arrange
    dados = {"b": "a</script><b>&c ", "a": [1, 2.5]}

    # Act
    texto = explorador.serializar_dados(dados)

    # Assert
    assert not set(texto) & {"<", ">", "&", " ", " "}
    assert json.loads(texto) == dados
    assert texto.index('"a"') < texto.index('"b"')


def test_serializar_dados_recusa_numero_nao_finito() -> None:
    with pytest.raises(ExploradorError):
        explorador.serializar_dados({"x": float("nan")})


def test_montar_html_embute_o_json_e_nao_busca_nada_fora(tmp_path: Path) -> None:
    """RN-43 O HTML embute o JSON e não busca nada fora."""
    # Arrange
    dados = explorador.montar_dados(_pasta_completa(tmp_path))

    # Act
    html = explorador.montar_html(dados)

    # Assert
    lido = explorador.ler_dados_do_html(html)
    assert lido == dados
    for proibido in ("http://", "https://", "fetch", "XMLHttpRequest", "import(",
                     "\u2014"):
        assert proibido not in html
    assert html.startswith("<!DOCTYPE html>")
    assert "Content-Security-Policy" in html


def test_montar_html_forma_com_script_nao_fecha_a_tag(tmp_path: Path) -> None:
    """RN-43 Forma com </script> não fecha a tag dos dados."""
    # Arrange
    pasta = _pasta_completa(tmp_path)
    estranha = "a</script><img src=x>&b"
    for nome in ("simi/simi_nodes.csv", "simi/simi_edges.csv",
                 "simi/simi_centralidades.csv"):
        caminho = pasta / nome
        caminho.write_text(caminho.read_text(encoding="utf-8").replace(
            "comida", estranha), encoding="utf-8")
    gexf = pasta / "simi/simi_graph.gexf"
    gexf.write_text(gexf.read_text(encoding="utf-8").replace(
        'label="comida"', 'label="a&lt;/script&gt;&lt;img src=x&gt;&amp;b"'),
        encoding="utf-8")

    # Act
    html = explorador.montar_html(explorador.montar_dados(pasta))

    # Assert
    assert estranha not in html
    assert "<img src=x>" not in html
    n_scripts = len(re.findall(r"<script\b", html))
    assert html.count("</script>") == n_scripts
    nos = explorador.ler_dados_do_html(html)["similitude"]["nos"]
    assert nos[0]["forma"] == estranha


def test_montar_html_e_deterministico(tmp_path: Path) -> None:
    """RN-43 Os mesmos dados dão o mesmo HTML."""
    # Arrange
    dados = explorador.montar_dados(_pasta_completa(tmp_path))

    # Act / Assert
    assert explorador.montar_html(dados) == explorador.montar_html(dados)


def test_modelo_tem_um_marcador_so() -> None:
    modelo = explorador.CAMINHO_DO_MODELO.read_text(encoding="utf-8")
    assert modelo.count(explorador.MARCADOR_DOS_DADOS) == 1


# ------------------------------------------- etapa de outra preparação (F5-01)


def _manifesto(pasta: Path, etapa: str, hora: int) -> None:
    _gravar(pasta, manifesto.caminho_relativo_manifesto(etapa),
            json.dumps({"etapa": etapa, "data": f"2026-12-24T{hora}:00:00-03:00"}))


def test_montar_dados_deixa_fora_a_etapa_de_outra_preparacao(
    tmp_path: Path,
) -> None:
    """RN-43 O painel da etapa anterior à preparação sai com aviso."""
    # Arrange
    pasta = _pasta_completa(tmp_path)
    for etapa, hora in (("prepare", 10), ("simi", 11), ("chd", 9), ("lda", 12)):
        _manifesto(pasta, etapa, hora)

    # Act
    dados = explorador.montar_dados(pasta)

    # Assert
    assert dados["chd"] is None
    assert dados["similitude"] is not None and dados["lda"] is not None
    assert len(dados["avisos"]) == 1
    assert "classes da CHD" in dados["avisos"][0]
    assert "Rode de novo o run_chd.py." in dados["avisos"][0]
    assert not any(nome.startswith("chd/") for nome in dados["fontes"])


def test_montar_dados_so_com_etapas_antigas_para_e_diz_o_que_rodar(
    tmp_path: Path,
) -> None:
    # Arrange
    pasta = _pasta_completa(tmp_path)
    for etapa, hora in (("prepare", 10), ("simi", 9), ("chd", 9), ("lda", 9)):
        _manifesto(pasta, etapa, hora)

    # Act and assert
    with pytest.raises(ExploradorError, match="run_simi.py") as erro:
        explorador.montar_dados(pasta)
    assert "run_lda.py" in str(erro.value)


def test_montar_dados_le_nan_e_null_como_formas(tmp_path: Path) -> None:
    """As formas "nan" e "null" continuam texto, sem virar vazio."""
    # Arrange
    pasta = _pasta_completa(tmp_path)
    for nome in ("simi/simi_nodes.csv", "simi/simi_edges.csv",
                 "simi/simi_centralidades.csv", "simi/simi_graph.gexf",
                 "chd/characteristic_terms.csv", "lda/lda_topics_py.csv"):
        caminho = pasta / nome
        texto = caminho.read_text(encoding="utf-8")
        _gravar(pasta, nome, texto.replace("fome", "nan").replace("enjoo", "null"))

    # Act
    dados = explorador.montar_dados(pasta)

    # Assert
    assert [n["forma"] for n in dados["similitude"]["nos"]] == [
        "comida", "nan", "null"]
    assert {t["forma"] for t in dados["chd"]["termos"]} == {"comida", "null"}
    assert {t["forma"] for t in dados["lda"]["termos"]} == {"comida", "nan", "null"}
