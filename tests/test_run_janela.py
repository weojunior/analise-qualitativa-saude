# Requisitos: RN-42, RNF-08
"""Testes do ``run_janela.py`` sobre a pasta preparada do ``corpus_synth``.

A pasta é a da fixture ``preparada`` do ``conftest.py``. As contagens são
conferidas contra um laço por fatia sobre os lemas ativos que o próprio
pipeline monta (``segment_uces`` com o estado do lema da preparação).
"""

from __future__ import annotations

import csv
import json
import re
import subprocess
import sys
import types
from collections.abc import Callable
from pathlib import Path

import pytest

import run_janela
from labiialex_pipeline import Lexique, figuras
from labiialex_pipeline.corpus import build_lemma_states, import_prepared, segment_uces
from labiialex_pipeline.janela import Fronteira, ResultadoDaJanela
from labiialex_pipeline.preprocess import load_preprocessor

REPO_ROOT = Path(__file__).resolve().parents[1]
#: Termos do corpus_synth usados nos testes.
TERMOS = "comida,enjoo"
#: Arquivos de onde saem as mensagens do console.
FONTES_DAS_MENSAGENS = ("run_janela.py", "labiialex_pipeline/janela.py",
                        "labiialex_pipeline/manifesto.py")
SAIDAS = ("janela_termos.csv", "janela_termos.json", "janela_termos.png",
          "manifesto_janela.json")


def _ler_csv(caminho: Path) -> list[dict[str, str]]:
    with caminho.open(encoding="utf-8", newline="") as arquivo:
        return list(csv.DictReader(arquivo, delimiter=";"))


def _json(preparada: Path) -> dict:
    return json.loads((preparada / "janela" / "janela_termos.json").read_text(
        encoding="utf-8"))


def _sequencias(preparada: Path) -> list[tuple[str, list[str]]]:
    """Lemas ativos de cada UCI, montados pelo caminho do pipeline."""
    info = json.loads((preparada / "prepared.json").read_text(encoding="utf-8"))
    lexique = Lexique.load(Path(info["dictionaries"]), lang=info.get("lang", "pt"))
    processor = load_preprocessor(info, lexique)
    ucis = import_prepared(info)
    processor.set_lemma_states(build_lemma_states(ucis, processor))
    return [(uci.uci_id, [lema for uce in segment_uces(
        uci, processor, info.get("uce_size_target", 40))
        for lema in uce.active_lemmas]) for uci in ucis]


def _rodar_janela(
    rodar: Callable[..., int], preparada: Path, *extras: str,
    termos: str = TERMOS, tamanho: str = "20", passo: str = "7",
) -> int:
    return rodar(run_janela, "--prepared", str(preparada), "--termos", termos,
                 "--tamanho", tamanho, "--passo", passo, *extras)


def test_main_grava_csv_json_png_e_manifesto(
    preparada: Path, rodar: Callable[..., int],
) -> None:
    # Act
    codigo = _rodar_janela(rodar, preparada)

    # Assert
    assert codigo == 0
    for nome in SAIDAS:
        assert (preparada / "janela" / nome).is_file()
    conteudo = (preparada / "janela" / "janela_termos.csv").read_bytes()
    assert conteudo.startswith(b"uci_id;janela;inicio;fim;termo;contagem;"
                               b"proporcao;presenca\n")
    assert b"\r" not in conteudo
    assert (preparada / "janela" / "janela_termos.png").read_bytes()[:4] == b"\x89PNG"


@pytest.mark.parametrize("modo", ["por_uci", "global"])
def test_main_contagens_iguais_ao_laco_por_fatia(
    preparada: Path, rodar: Callable[..., int], modo: str,
) -> None:
    """RN-42 Contagem igual à fatia dos lemas ativos, nos dois modos."""
    # Arrange
    sequencias = _sequencias(preparada)
    if modo == "por_uci":
        unidades = sequencias
    else:
        unidades = [("", [lema for _, lemas in sequencias for lema in lemas])]
    tamanho, passo = 20, 7
    esperado = []
    for uci_id, lemas in unidades:
        for numero, inicio in enumerate(
                range(0, len(lemas) - tamanho + 1, passo), start=1):
            fatia = lemas[inicio: inicio + tamanho]
            for termo in ("comida", "enjoo"):
                esperado.append((numero, inicio + 1, inicio + tamanho, termo,
                                 fatia.count(termo)))

    # Act
    _rodar_janela(rodar, preparada, "--modo", modo)

    # Assert
    linhas = _ler_csv(preparada / "janela" / "janela_termos.csv")
    obtido = [(int(l["janela"]), int(l["inicio"]), int(l["fim"]), l["termo"],
               int(l["contagem"])) for l in linhas]
    assert obtido == esperado
    assert sum(e[4] for e in esperado) > 0
    for linha in linhas:
        assert float(linha["proporcao"]) == int(linha["contagem"]) / tamanho
        assert linha["presenca"] == str(int(int(linha["contagem"]) > 0))


def test_main_por_uci_nao_atravessa_e_global_registra_fronteiras(
    preparada: Path, rodar: Callable[..., int],
) -> None:
    # Act
    _rodar_janela(rodar, preparada)
    por_uci = _ler_csv(preparada / "janela" / "janela_termos.csv")
    resumo_por_uci = _json(preparada)
    _rodar_janela(rodar, preparada, "--modo", "global")
    global_ = _ler_csv(preparada / "janela" / "janela_termos.csv")
    resumo_global = _json(preparada)

    # Assert
    assert not any("|" in l["uci_id"] for l in por_uci)
    assert resumo_por_uci["n_janelas_que_atravessam"] == 0
    atravessam = {l["janela"] for l in global_ if "|" in l["uci_id"]}
    assert len(atravessam) == resumo_global["n_janelas_que_atravessam"] > 0
    fronteiras = resumo_global["fronteiras"]
    assert len(fronteiras) == 12
    assert fronteiras[0]["inicio"] == 1
    assert all(b["inicio"] == a["fim"] + 1 for a, b in zip(fronteiras, fronteiras[1:]))
    assert fronteiras[-1]["fim"] == resumo_global["n_lemas"]


def test_main_json_traz_parametros_termos_e_cobertura(
    preparada: Path, rodar: Callable[..., int],
) -> None:
    # Act
    _rodar_janela(rodar, preparada, termos="comida,Comida,familia,enjoo")

    # Assert
    resumo = _json(preparada)
    assert resumo["modo"] == "por_uci"
    assert resumo["unidade"] == "lemas ativos"
    assert (resumo["tamanho"], resumo["passo"]) == (20, 7)
    assert resumo["termos"] == [{"termo": "comida", "forma": "comida"},
                                {"termo": "enjoo", "forma": "enjoo"}]
    assert len(resumo["avisos_dos_termos"]) == 2
    cobertura = resumo["cobertura"]
    assert len(cobertura) == resumo["n_uci"] == 12
    assert resumo["lemas_cobertos"] + resumo["lemas_nao_cobertos"] == resumo["n_lemas"]
    assert sum(c["n_lemas"] for c in cobertura) == resumo["n_lemas"]
    assert resumo["n_unidades_com_cauda"] == sum(
        c["lemas_nao_cobertos"] > 0 for c in cobertura)


def test_main_avisa_termo_fora_repetido_e_cauda(
    preparada: Path, rodar: Callable[..., int], capsys: pytest.CaptureFixture[str],
) -> None:
    # Act
    codigo = _rodar_janela(rodar, preparada, termos="comida,familia,Comida")

    # Assert
    saida = capsys.readouterr().out
    assert codigo == 0
    assert ">>> AVISO: o termo 'familia' (forma 'familia') está fora" in saida
    assert ">>> AVISO: o termo 'Comida' repete a forma 'comida'" in saida
    assert re.search(r">>> AVISO: \d+ lemas ativos de \d+ unidades ficaram na "
                     "cauda", saida)


def test_main_acento_diferente_nao_casa(
    preparada: Path, rodar: Callable[..., int],
) -> None:
    """RN-42 Termo sem o acento do lema fica fora, com aviso."""
    # Act: "família" é lema do synth, "familia" não
    _rodar_janela(rodar, preparada, termos="família,familia")

    # Assert
    resumo = _json(preparada)
    assert [t["forma"] for t in resumo["termos"]] == ["família"]
    assert "familia" in resumo["avisos_dos_termos"][0]


def test_main_uci_menor_que_a_janela_vira_janela_unica_com_aviso(
    preparada: Path, rodar: Callable[..., int], capsys: pytest.CaptureFixture[str],
) -> None:
    # Act: nenhuma UCI do synth tem 100000 lemas
    _rodar_janela(rodar, preparada, tamanho="100000", passo="1")

    # Assert
    resumo = _json(preparada)
    assert resumo["n_janelas"] == resumo["n_janelas_unicas"] == 12
    assert resumo["lemas_nao_cobertos"] == 0
    assert "12 unidades menores que a janela de 100000 lemas viraram janela " \
           "única" in capsys.readouterr().out
    linhas = _ler_csv(preparada / "janela" / "janela_termos.csv")
    fins = {l["uci_id"]: int(l["fim"]) for l in linhas}
    assert fins == {c["uci_id"]: c["n_lemas"] for c in resumo["cobertura"]}


def test_main_global_avisa_que_atravessa(
    preparada: Path, rodar: Callable[..., int], capsys: pytest.CaptureFixture[str],
) -> None:
    # Act
    _rodar_janela(rodar, preparada, "--modo", "global")

    # Assert
    assert re.search(r">>> AVISO: modo global: \d+ janelas atravessam",
                     capsys.readouterr().out)


def test_main_console_sem_texto_do_corpus(
    preparada: Path, rodar: Callable[..., int], capsys: pytest.CaptureFixture[str],
) -> None:
    """RN-42 O console não mostra lema do corpus além dos termos pedidos."""
    # Arrange: os lemas ativos do corpus, fora os termos pedidos
    vocabulario = {lema for _, lemas in _sequencias(preparada) for lema in lemas}
    outros = vocabulario - {"comida", "enjoo"}

    # Act
    _rodar_janela(rodar, preparada, "--modo", "global")

    # Assert: palavra do console que é lema só vale se vem das mensagens fixas
    palavras = set(re.findall(r"\w+", capsys.readouterr().out.lower()))
    fonte = "".join((REPO_ROOT / nome).read_text(encoding="utf-8").lower()
                    for nome in FONTES_DAS_MENSAGENS)
    assert not {p for p in palavras & outros if p not in set(re.findall(r"\w+", fonte))}


def test_main_manifesto_so_com_as_opcoes_do_script(
    preparada: Path, rodar: Callable[..., int],
) -> None:
    # Act
    _rodar_janela(rodar, preparada, "--modo", "global")

    # Assert
    dados = json.loads((preparada / "janela" / "manifesto_janela.json").read_text(
        encoding="utf-8"))
    assert dados["etapa"] == "janela"
    assert dados["parametros"] == {"modo": "global", "passo": 7, "tamanho": 20,
                                   "termos": TERMOS}


def test_main_duas_rodadas_dao_os_mesmos_bytes(
    preparada: Path, rodar: Callable[..., int],
) -> None:
    # Act
    _rodar_janela(rodar, preparada)
    primeira = {n: (preparada / "janela" / n).read_bytes() for n in SAIDAS[:3]}
    _rodar_janela(rodar, preparada)

    # Assert
    for nome, conteudo in primeira.items():
        assert (preparada / "janela" / nome).read_bytes() == conteudo


@pytest.mark.parametrize(
    ("termos", "tamanho", "passo", "trecho"),
    [
        ("", "20", "7", "--termos"),
        (" , ", "20", "7", "--termos"),
        ("a,b,c,d,e,f,g", "20", "7", "até 6 termos"),
        ("zzzinexistente,yyyinexistente", "20", "7", "nenhum dos termos"),
        (TERMOS, "5", "6", "maior que o --tamanho"),
    ],
)
def test_main_entrada_invalida_para_com_erro_sem_criar_a_pasta(
    preparada: Path, rodar: Callable[..., int], capsys: pytest.CaptureFixture[str],
    termos: str, tamanho: str, passo: str, trecho: str,
) -> None:
    """RNF-08 Entrada inválida dá ERRO e código 2, sem criar a pasta."""
    # Act
    codigo = _rodar_janela(rodar, preparada, termos=termos, tamanho=tamanho,
                           passo=passo)

    # Assert
    erro = capsys.readouterr().err
    assert codigo == 2
    assert erro.startswith("ERRO: ")
    assert trecho in erro
    assert "Traceback" not in erro
    assert not (preparada / "janela").exists()


def test_main_pasta_preparada_ausente_para_com_erro(
    tmp_path: Path, rodar: Callable[..., int], capsys: pytest.CaptureFixture[str],
) -> None:
    # Act
    codigo = _rodar_janela(rodar, tmp_path / "nao_existe")

    # Assert
    assert codigo == 2
    assert capsys.readouterr().err.startswith("ERRO: ")
    assert not (tmp_path / "nao_existe").exists()


def test_main_prepared_json_sem_dicionario_para_com_erro(
    preparada: Path, rodar: Callable[..., int], capsys: pytest.CaptureFixture[str],
) -> None:
    # Arrange
    caminho = preparada / "prepared.json"
    info = json.loads(caminho.read_text(encoding="utf-8"))
    del info["dictionaries"]
    caminho.write_text(json.dumps(info), encoding="utf-8")

    # Act
    codigo = _rodar_janela(rodar, preparada)

    # Assert
    assert codigo == 2
    assert "dicionário" in capsys.readouterr().err
    assert not (preparada / "janela").exists()


def test_main_corpus_ausente_para_com_erro_sem_criar_a_pasta(
    preparada: Path, rodar: Callable[..., int], capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
) -> None:
    # Arrange
    caminho = preparada / "prepared.json"
    info = json.loads(caminho.read_text(encoding="utf-8"))
    info["corpus_dir"] = str(tmp_path / "sem_corpus")
    caminho.write_text(json.dumps(info), encoding="utf-8")

    # Act
    codigo = _rodar_janela(rodar, preparada)

    # Assert
    assert codigo == 2
    assert capsys.readouterr().err.startswith("ERRO: ")
    assert not (preparada / "janela").exists()


def test_main_pasta_janela_ocupada_por_arquivo_para_com_erro(
    preparada: Path, rodar: Callable[..., int], capsys: pytest.CaptureFixture[str],
) -> None:
    # Arrange
    (preparada / "janela").write_text("x", encoding="utf-8")

    # Act
    codigo = _rodar_janela(rodar, preparada)

    # Assert
    assert codigo == 2
    assert "não é uma pasta" in capsys.readouterr().err


def test_main_saida_ocupada_por_pasta_para_com_erro(
    preparada: Path, rodar: Callable[..., int], capsys: pytest.CaptureFixture[str],
) -> None:
    # Arrange
    (preparada / "janela" / "janela_termos.png").mkdir(parents=True)

    # Act
    codigo = _rodar_janela(rodar, preparada)

    # Assert
    assert codigo == 2
    assert "não é um arquivo" in capsys.readouterr().err
    assert not (preparada / "janela" / "janela_termos.csv").exists()


@pytest.mark.parametrize("opcao", ["--tamanho", "--passo"])
def test_tamanho_e_passo_sao_obrigatorios(
    preparada: Path, rodar: Callable[..., int], opcao: str,
) -> None:
    # Arrange
    argumentos = ["--prepared", str(preparada), "--termos", TERMOS,
                  "--tamanho", "20", "--passo", "7"]
    indice = argumentos.index(opcao)
    del argumentos[indice: indice + 2]

    # Act
    with pytest.raises(SystemExit) as info:
        rodar(run_janela, *argumentos)

    # Assert
    assert info.value.code == 2


@pytest.mark.parametrize("valor", ["0", "-3", "x"])
def test_tamanho_nao_positivo_para_no_argparse(
    preparada: Path, rodar: Callable[..., int], valor: str,
) -> None:
    with pytest.raises(SystemExit) as info:
        _rodar_janela(rodar, preparada, tamanho=valor)
    assert info.value.code == 2


def test_run_all_nao_chama_a_janela() -> None:
    texto = (REPO_ROOT / "run_all.py").read_text(encoding="utf-8")
    assert "run_janela" not in texto


def test_script_roda_como_programa_e_mostra_a_ajuda() -> None:
    # Act
    resultado = subprocess.run(
        [sys.executable, str(REPO_ROOT / "run_janela.py"), "--help"],
        capture_output=True, text=True, check=False)

    # Assert
    assert resultado.returncode == 0
    assert "--tamanho" in resultado.stdout
    assert "por_uci" in resultado.stdout


# ------------------------------------------------------------ figura


@pytest.mark.parametrize(("n_docs", "n_termos", "nomes"), [
    (1, 1, 1), (4, 6, 4), (20, 2, 20), (200, 1, 0)])
def test_desenhar_has_one_panel_per_term_and_names_the_documents_that_fit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, n_docs: int, n_termos: int,
    nomes: int,
) -> None:
    """RN-42 Um painel por termo, inclusive o que nunca ocorre, na mesma escala."""
    # Arrange: documentos de 10 palavras, com o primeiro termo sempre em zero
    abertas: list = []
    fechar = figuras.plt.close
    monkeypatch.setattr(figuras.plt, "close", abertas.append)
    termos = tuple(f"$termo$ {i}" for i in range(n_termos))
    fronteiras = [Fronteira(f"entrevista_{d:03d}_com_nome_bem_comprido", d * 10 + 1,
                            d * 10 + 10) for d in range(n_docs)]
    janelas = [types.SimpleNamespace(uci_id=f.uci_id, inicio=i, fim=i + 4,
                                     contagens=[0, *[1] * (n_termos - 1)])
               for f in fronteiras for i in (1, 6)]
    resultado = ResultadoDaJanela("uci", 5, 5, termos, janelas, [], fronteiras, 0)

    # Act
    run_janela._desenhar(resultado, tmp_path / "j.png")

    # Assert
    eixos = abertas[0].axes
    titulos = [ax.get_title(loc="left") or ax.get_title() for ax in eixos[:n_termos]]
    alto = eixos[0].child_axes[0]
    escritos = [t.get_text() for t in alto.get_xticklabels() if t.get_text()]
    limites = {ax.get_ylim() for ax in eixos[:n_termos]}
    fechar(abertas[0])
    assert titulos == list(termos)
    assert len(escritos) == nomes
    assert len(limites) == 1
