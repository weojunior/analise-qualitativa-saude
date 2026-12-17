# Requisitos: RN-43, RNF-08
"""Testes do ``run_explorador.py`` sobre as saídas do ``corpus_synth``.

A pasta é a preparada do ``conftest.py`` com a CHD feita, mais a similitude
e a LDA rodadas sem o R. A conferência dos dados (D6 do brief B6-2) lê de
volta o JSON embutido no HTML e o compara, número a número, com os CSV e o
GEXF de origem, lidos aqui pela biblioteca padrão, fora do núcleo.
"""

from __future__ import annotations

import csv
import json
import re
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET
from collections.abc import Callable
from pathlib import Path

import pytest

import run_explorador
from labiialex_pipeline import explorador

REPO_ROOT = Path(__file__).resolve().parents[1]
#: Arquivos de onde saem as mensagens do console.
FONTES_DAS_MENSAGENS = ("run_explorador.py", "labiialex_pipeline/explorador.py",
                        "labiialex_pipeline/manifesto.py")
#: Menor sequência de palavras de uma UCE que não pode aparecer no HTML.
JANELA_DE_PALAVRAS = 6
NUMERICAS = {
    "simi/simi_nodes.csv": {"frequencia": int, "comunidade": int},
    "simi/simi_edges.csv": {"peso": float, "coocorrencia": int},
    "simi/simi_centralidades.csv": {
        "grau": int, "forca": float, "intermediacao": float,
        "proximidade": float, "autovetor": float},
    "chd/rotulos_classes.csv": {"classe": int, "n_uce": int},
    "chd/characteristic_terms.csv": {
        "classe": int, "qui2": float, "n_classe": int, "n_total": int},
    "lda/lda_topics_py.csv": {"topico": int, "rank": int, "peso": float},
}

#: Colunas de texto de cada arquivo que o explorador embute.
TEXTUAIS = {
    "simi/simi_nodes.csv": ("forma",),
    "simi/simi_edges.csv": ("forma_i", "forma_j"),
    "simi/simi_centralidades.csv": ("forma",),
    "chd/rotulos_classes.csv": ("rotulo",),
    "chd/characteristic_terms.csv": ("forma", "sinal"),
    "lda/lda_topics_py.csv": ("forma",),
}



@pytest.fixture(scope="module")
def rodada(base: Path, tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Pasta preparada com CHD, similitude e LDA, sem o R."""
    pytest.importorskip("sklearn")
    import run_lda
    import run_simi
    from labiialex_pipeline import rscript

    destino = tmp_path_factory.mktemp("explorador") / "saida"
    shutil.copytree(base, destino)
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(rscript, "RSCRIPT", "rscript_que_nao_existe")
        mp.setattr(sys, "argv", ["run_simi.py", "--prepared", str(destino)])
        assert run_simi.main() == 0
        mp.setattr(sys, "argv", ["run_lda.py", "--prepared", str(destino),
                                 "--k", "3", "--level", "uce"])
        assert run_lda.main() == 0
    return destino


@pytest.fixture()
def pasta(rodada: Path, tmp_path: Path) -> Path:
    """Cópia da rodada, sem o explorador de outro teste."""
    destino = tmp_path / "saida"
    shutil.copytree(rodada, destino)
    return destino


def _html(pasta: Path) -> str:
    return (pasta / "explorador" / "explorador.html").read_text(encoding="utf-8")


def _ler_csv(caminho: Path) -> list[dict[str, str]]:
    with caminho.open(encoding="utf-8", newline="") as arquivo:
        return list(csv.DictReader(arquivo, delimiter=";"))


def _conferir_linhas(
    origem: list[dict[str, str]], embutidas: list[dict], arquivo: str,
) -> None:
    numericas = NUMERICAS[arquivo]
    assert len(embutidas) == len(origem)
    for linha, dado in zip(origem, embutidas, strict=True):
        # toda coluna lida do arquivo tem de estar no dado embutido
        assert set(numericas) | set(TEXTUAIS[arquivo]) <= set(dado)
        for coluna, valor in dado.items():
            if coluna not in linha:
                continue
            if linha[coluna] == "":
                assert valor is None
            elif coluna in numericas:
                assert type(valor) is numericas[coluna]
                assert valor == numericas[coluna](linha[coluna])
            else:
                assert valor == linha[coluna]


def test_main_grava_html_e_manifesto(
    pasta: Path, rodar: Callable[..., int], capsys: pytest.CaptureFixture[str],
) -> None:
    """RN-43 O explorador grava o HTML e o manifesto na pasta explorador."""
    # Act
    codigo = rodar(run_explorador, "--prepared", str(pasta))

    # Assert
    saida = capsys.readouterr().out
    assert codigo == 0
    assert _html(pasta).startswith("<!DOCTYPE html>")
    assert (pasta / "explorador" / "manifesto_explorador.json").is_file()
    assert ">>> AVISO: o explorador.html traz formas do corpus" in saida


def test_main_dados_iguais_numero_a_numero_aos_csv_e_ao_gexf(
    pasta: Path, rodar: Callable[..., int],
) -> None:
    """RN-43 O JSON embutido é igual, número a número, aos CSV e ao GEXF."""
    # Act
    rodar(run_explorador, "--prepared", str(pasta))
    dados = explorador.ler_dados_do_html(_html(pasta))

    # Assert
    simi = dados["similitude"]
    nos = _ler_csv(pasta / "simi/simi_nodes.csv")
    _conferir_linhas(nos, simi["nos"], "simi/simi_nodes.csv")
    _conferir_linhas(_ler_csv(pasta / "simi/simi_edges.csv"), simi["arestas"],
                     "simi/simi_edges.csv")
    centralidades = {linha["forma"]: linha
                     for linha in _ler_csv(pasta / "simi/simi_centralidades.csv")}
    _conferir_linhas([centralidades[n["forma"]] for n in nos], simi["nos"],
                     "simi/simi_centralidades.csv")
    raiz = ET.parse(pasta / "simi/simi_graph.gexf").getroot()
    posicoes = {}
    for no in raiz.iter("{http://www.gexf.net/1.2draft}node"):
        pos = no.find("{http://www.gexf.net/1.2draft/viz}position")
        posicoes[no.get("label")] = (float(pos.get("x")), float(pos.get("y")))
    assert {n["forma"]: (n["x"], n["y"]) for n in simi["nos"]} == posicoes
    _conferir_linhas(_ler_csv(pasta / "chd/rotulos_classes.csv"),
                     dados["chd"]["classes"], "chd/rotulos_classes.csv")
    _conferir_linhas(_ler_csv(pasta / "chd/characteristic_terms.csv"),
                     dados["chd"]["termos"],
                     "chd/characteristic_terms.csv")
    _conferir_linhas(_ler_csv(pasta / "lda/lda_topics_py.csv"),
                     dados["lda"]["termos"], "lda/lda_topics_py.csv")
    assert dados["avisos"] == []


def test_main_html_sem_rede_nem_busca_externa(
    pasta: Path, rodar: Callable[..., int],
) -> None:
    """RN-43 O HTML não traz URL externa, fetch, XMLHttpRequest nem import(."""
    # Act
    rodar(run_explorador, "--prepared", str(pasta))

    # Assert
    html = _html(pasta)
    for proibido in ("http://", "https://", "fetch", "XMLHttpRequest", "import(",
                     "<link", " src=", "\u2014"):
        assert proibido not in html


def test_main_html_sem_texto_de_uce(pasta: Path, rodar: Callable[..., int]) -> None:
    """RN-43 Nenhuma sequência de 6 palavras de uma UCE aparece no HTML."""
    # Arrange
    textos = [linha["texto"] for linha in _ler_csv(pasta / "uce_texts.csv")]

    # Act
    rodar(run_explorador, "--prepared", str(pasta))

    # Assert
    html = _html(pasta)
    for texto in textos:
        for palavras in (texto.split(), re.findall(r"\w+", texto)):
            for i in range(len(palavras) - JANELA_DE_PALAVRAS + 1):
                trecho = " ".join(palavras[i:i + JANELA_DE_PALAVRAS])
                assert trecho not in html


def test_main_duas_rodadas_dao_os_mesmos_bytes(
    pasta: Path, rodar: Callable[..., int],
) -> None:
    """RN-43 Duas rodadas gravam o mesmo HTML, byte a byte."""
    # Act
    rodar(run_explorador, "--prepared", str(pasta))
    primeira = (pasta / "explorador" / "explorador.html").read_bytes()
    rodar(run_explorador, "--prepared", str(pasta))

    # Assert
    assert (pasta / "explorador" / "explorador.html").read_bytes() == primeira


def test_main_etapa_ausente_omite_o_painel_com_aviso(
    pasta: Path, rodar: Callable[..., int], capsys: pytest.CaptureFixture[str],
) -> None:
    """RN-43 Etapa sem os arquivos vira painel omitido, com aviso."""
    # Arrange
    shutil.rmtree(pasta / "lda")

    # Act
    codigo = rodar(run_explorador, "--prepared", str(pasta))

    # Assert
    saida = capsys.readouterr().out
    dados = explorador.ler_dados_do_html(_html(pasta))
    assert codigo == 0
    assert dados["lda"] is None
    assert dados["similitude"] is not None
    assert ">>> AVISO: painel de tópicos da LDA omitido" in saida


def test_main_sem_nenhuma_etapa_para_com_erro_sem_criar_a_pasta(
    pasta: Path, rodar: Callable[..., int], capsys: pytest.CaptureFixture[str],
) -> None:
    """RNF-08 Sem nenhuma etapa gravada, ERRO e código 2, sem criar a pasta."""
    # Arrange
    for nome in ("simi", "chd", "lda"):
        shutil.rmtree(pasta / nome)

    # Act
    codigo = rodar(run_explorador, "--prepared", str(pasta))

    # Assert
    erro = capsys.readouterr().err
    assert codigo == 2
    assert erro.startswith("ERRO: ")
    assert "nenhuma etapa" in erro
    assert "Traceback" not in erro
    assert not (pasta / "explorador").exists()


@pytest.mark.parametrize(
    ("arquivo", "conteudo", "trecho"),
    [
        ("chd/rotulos_classes.csv",
         "classe;n_uce;rotulo;termos\n1;10;alimentação;x\n".encode("latin-1"),
         "UTF-8"),
        ("simi/simi_graph.gexf", b"<gexf><nodes><node", "GEXF"),
        ("lda/lda_topics_py.csv", b"topico;rank;forma;peso\n1;1;a;mil\n",
         "linha 2"),
    ],
)
def test_main_arquivo_invalido_para_com_erro_sem_criar_a_pasta(
    pasta: Path, rodar: Callable[..., int], capsys: pytest.CaptureFixture[str],
    arquivo: str, conteudo: bytes, trecho: str,
) -> None:
    """RNF-08 CSV fora do UTF-8 ou GEXF malformado dão ERRO e código 2."""
    # Arrange
    (pasta / arquivo).write_bytes(conteudo)

    # Act
    codigo = rodar(run_explorador, "--prepared", str(pasta))

    # Assert
    erro = capsys.readouterr().err
    assert codigo == 2
    assert erro.startswith("ERRO: ")
    assert trecho in erro
    assert "Traceback" not in erro
    assert not (pasta / "explorador").exists()


def test_main_pasta_preparada_ausente_para_com_erro(
    tmp_path: Path, rodar: Callable[..., int], capsys: pytest.CaptureFixture[str],
) -> None:
    """RNF-08 O --prepared inexistente dá ERRO e código 2."""
    # Act
    codigo = rodar(run_explorador, "--prepared", str(tmp_path / "nao_existe"))

    # Assert
    assert codigo == 2
    assert capsys.readouterr().err.startswith("ERRO: ")
    assert not (tmp_path / "nao_existe").exists()


def test_main_pasta_explorador_ocupada_por_arquivo_para_com_erro(
    pasta: Path, rodar: Callable[..., int], capsys: pytest.CaptureFixture[str],
) -> None:
    """RNF-08 A pasta explorador ocupada por um arquivo dá ERRO e código 2."""
    # Arrange
    (pasta / "explorador").write_text("x", encoding="utf-8")

    # Act
    codigo = rodar(run_explorador, "--prepared", str(pasta))

    # Assert
    assert codigo == 2
    assert "não é uma pasta" in capsys.readouterr().err


def test_main_saida_ocupada_por_pasta_para_com_erro(
    pasta: Path, rodar: Callable[..., int], capsys: pytest.CaptureFixture[str],
) -> None:
    """RNF-08 O caminho do HTML ocupado por uma pasta dá ERRO e código 2."""
    # Arrange
    (pasta / "explorador" / "explorador.html").mkdir(parents=True)

    # Act
    codigo = rodar(run_explorador, "--prepared", str(pasta))

    # Assert
    assert codigo == 2
    assert "não é um arquivo" in capsys.readouterr().err


def test_main_html_acima_do_teto_avisa(
    pasta: Path, rodar: Callable[..., int], capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """RN-43 O HTML acima do teto de tamanho é gravado com aviso."""
    # Arrange
    monkeypatch.setattr(run_explorador, "TETO_DO_HTML", 1000)

    # Act
    codigo = rodar(run_explorador, "--prepared", str(pasta))

    # Assert
    assert codigo == 0
    assert "acima do teto" in capsys.readouterr().out


def test_main_abaixo_do_teto_nao_avisa(
    pasta: Path, rodar: Callable[..., int], capsys: pytest.CaptureFixture[str],
) -> None:
    # Act
    rodar(run_explorador, "--prepared", str(pasta))

    # Assert
    assert "acima do teto" not in capsys.readouterr().out


def test_main_console_sem_texto_do_corpus(
    pasta: Path, rodar: Callable[..., int], capsys: pytest.CaptureFixture[str],
) -> None:
    """RN-43 O console não mostra forma do corpus."""
    # Arrange
    formas = {linha["forma"].lower()
              for linha in _ler_csv(pasta / "simi/simi_nodes.csv")}
    formas |= {linha["forma"].lower()
               for linha in _ler_csv(pasta / "chd/characteristic_terms.csv")}

    # Act
    rodar(run_explorador, "--prepared", str(pasta))

    # Assert: palavra do console que é forma só vale se vem das mensagens fixas
    palavras = set(re.findall(r"\w+", capsys.readouterr().out.lower()))
    fonte = "".join((REPO_ROOT / nome).read_text(encoding="utf-8").lower()
                    for nome in FONTES_DAS_MENSAGENS)
    assert not {p for p in palavras & formas
                if p not in set(re.findall(r"\w+", fonte))}


def test_main_manifesto_so_com_as_opcoes_do_script(
    pasta: Path, rodar: Callable[..., int],
) -> None:
    """RN-43 O manifesto traz a etapa e nenhum parâmetro além do caminho."""
    # Act
    rodar(run_explorador, "--prepared", str(pasta))

    # Assert
    dados = json.loads((pasta / "explorador" / "manifesto_explorador.json")
                       .read_text(encoding="utf-8"))
    assert dados["etapa"] == "explorador"
    assert dados["parametros"] == {}


def test_run_all_nao_chama_o_explorador() -> None:
    """RN-43 O run_all.py não chama o explorador."""
    texto = (REPO_ROOT / "run_all.py").read_text(encoding="utf-8")
    assert "explorador" not in texto


def test_script_roda_como_programa_e_mostra_a_ajuda() -> None:
    # Act
    resultado = subprocess.run(
        [sys.executable, str(REPO_ROOT / "run_explorador.py"), "--help"],
        capture_output=True, text=True, check=False)

    # Assert
    assert resultado.returncode == 0
    assert "--prepared" in resultado.stdout
