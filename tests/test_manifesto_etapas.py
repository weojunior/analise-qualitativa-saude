# Requisitos: RNF-06
"""Testes do manifesto gravado por cada etapa (run_*.py).

A preparação roda uma vez sobre o ``corpus_synth`` com o dicionário sintético
de ``tests/fixtures/lema``. Cada teste copia essa pasta e roda uma etapa, sem o
R (o Rscript some do caminho), e confere o ``manifesto_<etapa>.json``.
"""

from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path
from types import ModuleType

import pandas as pd
import pytest

import run_afc_spec
import run_chd
import run_emotions
import run_extras
import run_kwic
import run_labbe
import run_lda
import run_prepare
import run_saturation
import run_sentiment
import run_simi
from labiialex_pipeline import manifesto, rscript
from labiialex_pipeline.errors import ManifestoError

RAIZ = Path(__file__).resolve().parents[1]
FIXTURE_LEMA = RAIZ / "tests" / "fixtures" / "lema"
CORPUS_SYNTH = RAIZ / "corpus_synth"
EMOCOES = ["anger", "anticipation", "disgust", "fear", "joy", "sadness",
           "surprise", "trust"]
CAMINHOS = {"corpus", "out", "prepared", "dictionaries", "stopwords", "synonyms",
            "expressions", "rscripts", "lexicon"}


def _rodar(modulo: ModuleType, monkeypatch: pytest.MonkeyPatch, *args: str) -> int:
    monkeypatch.setattr(sys, "argv", [modulo.__name__ + ".py", *args])
    return modulo.main()


@pytest.fixture(scope="module")
def base(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Pasta preparada e com a CHD feita, sem o R, para as etapas seguintes."""
    raiz = tmp_path_factory.mktemp("manifesto_etapas")
    dicionario = raiz / "dicionario"
    dicionario.mkdir()
    for nome in ("lexique_pt.txt", "key.cfg"):
        shutil.copy(FIXTURE_LEMA / nome, dicionario / nome)
    saida = raiz / "saida"
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(rscript, "RSCRIPT", "rscript_que_nao_existe")
        mp.setattr(sys, "argv", [
            "run_prepare.py", "--corpus", str(CORPUS_SYNTH), "--out", str(saida),
            "--dictionaries", str(dicionario),
        ])
        assert run_prepare.main() == 0
        mp.setattr(sys, "argv", [
            "run_chd.py", "--prepared", str(saida), "--n-classes", "3",
        ])
        assert run_chd.main() == 0
    return saida


@pytest.fixture()
def preparada(base: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Cópia da pasta preparada, com o Rscript fora do caminho."""
    destino = tmp_path / "saida"
    shutil.copytree(base, destino)
    monkeypatch.setattr(rscript, "RSCRIPT", "rscript_que_nao_existe")
    return destino


def _ler(caminho: Path) -> dict:
    return json.loads(caminho.read_text(encoding="utf-8"))


def _conferir(caminho: Path, etapa: str, esperados: dict[str, object]) -> dict:
    """Confere o que todo manifesto de etapa traz e devolve o conteúdo."""
    assert caminho.is_file()
    texto = caminho.read_text(encoding="utf-8")
    dados = json.loads(texto)
    assert dados["etapa"] == etapa
    assert dados["avisos"] == []
    assert dados["dicionario"]["lexique"]["sha256_normalizado"]
    assert dados["corpus"]["n_arquivos"] > 0
    assert not CAMINHOS & set(dados["parametros"])
    assert esperados.items() <= dados["parametros"].items()
    assert str(caminho.parents[1]) not in texto and str(RAIZ) not in texto
    assert texto.endswith("}\n")
    return dados


def test_chd_grava_o_manifesto_com_os_parametros_depois_dos_padroes(
    preparada: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Act
    codigo = _rodar(run_chd, monkeypatch, "--prepared", str(preparada),
                    "--n-classes", "3", "--no-relocate")

    # Assert
    assert codigo == 0
    dados = _conferir(
        preparada / "chd" / "manifesto_chd.json", "chd",
        {"n_classes": 3, "no_relocate": True, "selecao": "k", "stability": False},
    )
    assert "min_class_size" in dados["parametros"]


def test_chd_que_falha_nao_grava_manifesto(
    preparada: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Arrange: tira o manifesto da CHD que a base já gravou
    (preparada / "chd" / "manifesto_chd.json").unlink()

    # Act: modo iramuteq com mínimo impossível para o corpus pequeno
    codigo = _rodar(run_chd, monkeypatch, "--prepared", str(preparada),
                    "--selecao", "iramuteq", "--mincl", "9999")

    # Assert
    assert codigo == 1
    assert not (preparada / "chd" / "manifesto_chd.json").exists()


def test_afc_spec_grava_o_manifesto(
    preparada: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    codigo = _rodar(run_afc_spec, monkeypatch, "--prepared", str(preparada))

    assert codigo == 0
    _conferir(preparada / "afc_spec" / "manifesto_afc_spec.json", "afc_spec",
              {"n_classes": 0, "variables": ""})


def test_simi_grava_o_manifesto(
    preparada: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    codigo = _rodar(run_simi, monkeypatch, "--prepared", str(preparada),
                    "--top", "20", "--layout", "spring")

    assert codigo == 0
    _conferir(preparada / "simi" / "manifesto_simi.json", "simi",
              {"top": 20, "layout": "spring", "index": "cooccurrence"})


def test_lda_grava_o_manifesto(
    preparada: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    codigo = _rodar(run_lda, monkeypatch, "--prepared", str(preparada),
                    "--k", "2", "--level", "uce")

    assert codigo == 0
    _conferir(preparada / "lda" / "manifesto_lda.json", "lda",
              {"k": 2, "level": "uce", "seed": 0})


def test_labbe_grava_o_manifesto(
    preparada: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    codigo = _rodar(run_labbe, monkeypatch, "--prepared", str(preparada))

    assert codigo == 0
    _conferir(preparada / "labbe" / "manifesto_labbe.json", "labbe", {"by": None})


def test_emotions_grava_o_manifesto(
    preparada: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Arrange: o R é trocado por uma saída fixa, uma linha por documento
    def falso(_script: Path, docs: Path, saida: Path) -> object:
        ids = pd.read_csv(docs, sep=";", dtype=str)["doc_id"]
        quadro = pd.DataFrame({"doc_id": ids, **{e: 1.0 for e in EMOCOES}})
        quadro.to_csv(saida, sep=";", index=False, encoding="utf-8")
        return type("P", (), {"stdout": "ok", "stderr": ""})()

    monkeypatch.setattr(run_emotions, "run_rscript", falso)

    # Act
    codigo = _rodar(run_emotions, monkeypatch, "--prepared", str(preparada))

    # Assert
    assert codigo == 0
    _conferir(preparada / "emotions" / "manifesto_emotions.json", "emotions",
              {"variables": ""})


@pytest.mark.parametrize(
    ("argumentos", "variante"),
    [
        (["--what", "wordcloud"], "wordcloud"),
        (["--what", "ngrams", "--n", "2"], "ngrams_n2"),
        (["--what", "ngrams", "--n", "3"], "ngrams_n3"),
        (["--what", "heatmap"], "heatmap"),
        (["--what", "yake", "--n", "3"], "yake_n3"),
        (["--what", "wordtree", "--query", "fome", "--direction", "left"],
         "wordtree_fome_left"),
    ],
)
def test_extras_grava_um_manifesto_por_subcomando_sem_sobrescrever(
    preparada: Path, monkeypatch: pytest.MonkeyPatch,
    argumentos: list[str], variante: str,
) -> None:
    # Act
    codigo = _rodar(run_extras, monkeypatch, "--prepared", str(preparada), *argumentos)

    # Assert
    assert codigo == 0
    _conferir(preparada / "extras" / f"manifesto_extras_{variante}.json", "extras",
              {"what": argumentos[1]})


def test_extras_com_duas_chamadas_deixa_os_dois_manifestos(
    preparada: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    for n in ("2", "3"):
        _rodar(run_extras, monkeypatch, "--prepared", str(preparada),
               "--what", "ngrams", "--n", n)

    nomes = sorted(p.name for p in (preparada / "extras").glob("manifesto_*.json"))
    assert nomes == [
        "manifesto_extras_ngrams_n2.json", "manifesto_extras_ngrams_n3.json",
    ]
    assert _ler(preparada / "extras" / nomes[0])["parametros"]["n"] == 2
    assert _ler(preparada / "extras" / nomes[1])["parametros"]["n"] == 3


def test_extras_wordtree_sem_consulta_nao_grava_manifesto(
    preparada: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    codigo = _rodar(run_extras, monkeypatch, "--prepared", str(preparada),
                    "--what", "wordtree")

    assert codigo == 2
    assert list((preparada / "extras").glob("manifesto_*.json")) == []


def test_kwic_grava_um_manifesto_por_termo(
    preparada: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Act
    for termo in ("comida", "dor de cabeça"):
        assert _rodar(run_kwic, monkeypatch, "--prepared", str(preparada),
                      "--query", termo) == 0

    # Assert
    dados = _conferir(
        preparada / "kwic" / "manifesto_kwic_comida.json", "kwic",
        {"query": "comida", "mode": "lemma", "window": 6},
    )
    assert dados["parametros"]["max"] == 40
    assert (preparada / "kwic" / "manifesto_kwic_dor_de_cabeça.json").is_file()


def test_saturation_grava_o_manifesto(
    preparada: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    codigo = _rodar(run_saturation, monkeypatch, "--prepared", str(preparada),
                    "--runs", "2")

    assert codigo == 0
    _conferir(preparada / "saturation" / "manifesto_saturation.json", "saturation",
              {"runs": 2, "seed": 0})


def test_sentiment_grava_o_manifesto_com_o_lexico_extra(
    preparada: Path, monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    # Arrange
    lexico = tmp_path / "meu_lexico.csv"
    lexico.write_text("forma,polaridade\nbom,p\nruim,n\n", encoding="utf-8")

    # Act
    codigo = _rodar(run_sentiment, monkeypatch, "--prepared", str(preparada),
                    "--lexicon", str(lexico))

    # Assert
    assert codigo == 0
    dados = _conferir(
        preparada / "sentiment" / "manifesto_sentiment.json", "sentiment",
        {"level": "uci"},
    )
    assert dados["configuracao"]["lexicon"] == {
        "nome": "meu_lexico.csv", "tamanho": lexico.stat().st_size,
        "sha256": manifesto.sha256_arquivo(lexico),
    }


def _trocar_lexique(preparada: Path) -> str:
    """Aponta o ``prepared.json`` para uma cópia alterada do dicionário.

    Returns:
        O SHA-256 normalizado do ``lexique`` alterado.
    """
    dados = _ler(preparada / "prepared.json")
    lexique = Path(dados["dictionaries"]) / "lexique_pt.txt"
    copia = preparada.parent / "dicionario_alterado"
    shutil.copytree(lexique.parent, copia)
    (copia / "lexique_pt.txt").write_bytes(
        lexique.read_bytes() + b"novaforma\tnovalema\tnom\n"
    )
    dados["dictionaries"] = str(copia)
    (preparada / "prepared.json").write_text(json.dumps(dados), encoding="utf-8")
    return manifesto.sha256_lexique_normalizado(copia / "lexique_pt.txt")


def test_etapa_com_lexique_trocado_avisa_no_console_e_no_manifesto(
    preparada: Path, monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """RNF-06: o dicionário muda depois da preparação, a rodada segue com aviso."""
    # Arrange
    novo = _trocar_lexique(preparada)

    # Act
    codigo = _rodar(run_kwic, monkeypatch, "--prepared", str(preparada),
                    "--query", "comida")

    # Assert
    saida = capsys.readouterr().out
    dados = _ler(preparada / "kwic" / "manifesto_kwic_comida.json")
    assert codigo == 0
    assert (preparada / "kwic" / "kwic_comida.csv").is_file()
    assert len(dados["avisos"]) == 1
    assert f">>> AVISO: {dados['avisos'][0]}" in saida
    assert "difere" in dados["avisos"][0]
    assert dados["dicionario"]["lexique"]["sha256_normalizado"] == novo
    assert dados["dicionario"]["fonte"] == "em uso"


@pytest.mark.parametrize(
    ("modulo", "argumentos", "pasta"),
    [
        (run_chd, ["--n-classes", "3"], "chd"),
        (run_afc_spec, [], "afc_spec"),
        (run_simi, ["--top", "20", "--layout", "spring"], "simi"),
        (run_labbe, [], "labbe"),
        (run_saturation, ["--runs", "2"], "saturation"),
        (run_extras, ["--what", "wordcloud"], "extras"),
    ],
    ids=["chd", "afc_spec", "simi", "labbe", "saturation", "extras_wordcloud"],
)
def test_etapa_que_nao_le_o_lexique_registra_o_da_preparacao_sem_aviso(
    preparada: Path, monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str], modulo: ModuleType,
    argumentos: list[str], pasta: str,
) -> None:
    """RNF-06: CHD, AFC, similitude e as demais usam a matriz da preparação."""
    # Arrange
    original = _ler(preparada / "prepared.json")
    esperado = manifesto.sha256_lexique_normalizado(
        Path(original["dictionaries"]) / "lexique_pt.txt"
    )
    _trocar_lexique(preparada)

    # Act
    codigo = _rodar(modulo, monkeypatch, "--prepared", str(preparada), *argumentos)

    # Assert
    assert codigo == 0
    arquivo = next((preparada / pasta).glob("manifesto_*.json"))
    dados = _ler(arquivo)
    assert dados["avisos"] == []
    assert dados["dicionario"]["fonte"] == "preparação"
    assert dados["dicionario"]["lexique"]["sha256_normalizado"] == esperado
    avisos_do_dicionario = [
        linha for linha in capsys.readouterr().out.splitlines()
        if linha.startswith(">>> AVISO")
        and any(chave in linha for chave in ("dicion", "lexique", "manifesto"))
    ]
    assert avisos_do_dicionario == []


def test_etapa_em_pasta_preparada_antiga_avisa_do_manifesto_ausente(
    preparada: Path, monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    # Arrange: pasta preparada antes do manifesto existir
    (preparada / manifesto.NOME_MANIFESTO_PREPARACAO).unlink()

    # Act
    codigo = _rodar(run_kwic, monkeypatch, "--prepared", str(preparada),
                    "--query", "comida")

    # Assert
    avisos = _ler(preparada / "kwic" / "manifesto_kwic_comida.json")["avisos"]
    assert codigo == 0
    assert len(avisos) == 1
    assert manifesto.NOME_MANIFESTO_PREPARACAO in avisos[0]
    assert ">>> AVISO:" in capsys.readouterr().out


def test_manifesto_de_duas_rodadas_em_pastas_diferentes_e_igual(
    base: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """RNF-02: pasta de saída diferente não muda o manifesto, salvo a data."""
    monkeypatch.setattr(rscript, "RSCRIPT", "rscript_que_nao_existe")
    textos = []
    for nome in ("rodada_1", "rodada_2"):
        destino = tmp_path / nome
        shutil.copytree(base, destino)
        assert _rodar(run_labbe, monkeypatch, "--prepared", str(destino)) == 0
        dados = _ler(destino / "labbe" / "manifesto_labbe.json")
        dados.pop("data")
        textos.append(json.dumps(dados, sort_keys=True))

    assert textos[0] == textos[1]



# ------------------------------------------------------- falha ao gravar o manifesto
def _emocoes_falso(monkeypatch: pytest.MonkeyPatch) -> None:
    def falso(_script: Path, docs: Path, saida: Path) -> object:
        ids = pd.read_csv(docs, sep=";", dtype=str)["doc_id"]
        quadro = pd.DataFrame({"doc_id": ids, **{e: 1.0 for e in EMOCOES}})
        quadro.to_csv(saida, sep=";", index=False, encoding="utf-8")
        return type("P", (), {"stdout": "ok", "stderr": ""})()

    monkeypatch.setattr(run_emotions, "run_rscript", falso)


@pytest.mark.parametrize(
    ("modulo", "argumentos", "saida_esperada"),
    [
        (run_chd, ["--n-classes", "3"], "chd/comparison.json"),
        (run_afc_spec, [], "afc_spec/afc_spec_comparison.json"),
        (run_simi, ["--top", "20", "--layout", "spring"], "simi/simi_comparison.json"),
        (run_lda, ["--k", "2", "--level", "uce"], "lda/lda_comparison.json"),
        (run_labbe, [], "labbe/labbe_distance.csv"),
        (run_emotions, [], "emotions/emotions_overall.csv"),
        (run_extras, ["--what", "wordcloud"], "extras/wordcloud.png"),
        (run_kwic, ["--query", "comida"], "kwic/kwic_comida.csv"),
        (run_saturation, ["--runs", "2"], "saturation/saturation_summary.json"),
        (run_sentiment, [], "sentiment/sentiment_uci.csv"),
    ],
    ids=lambda v: getattr(v, "__name__", None) if not isinstance(v, (list, str)) else None,
)
def test_etapa_com_falha_no_manifesto_sai_com_codigo_4_e_mensagem_clara(
    preparada: Path, monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str], modulo: ModuleType,
    argumentos: list[str], saida_esperada: str,
) -> None:
    """RNF-06: o erro do manifesto não vira traceback e não esconde as saídas."""
    # Arrange
    _emocoes_falso(monkeypatch)

    def falha(*args: object, **kwargs: object) -> None:
        raise ManifestoError("sem permissão de leitura")

    monkeypatch.setattr(manifesto, "registrar_etapa", falha)

    # Act
    codigo = _rodar(modulo, monkeypatch, "--prepared", str(preparada), *argumentos)

    # Assert
    saida = capsys.readouterr().out
    assert codigo == manifesto.CODIGO_FALHA_MANIFESTO == 4
    assert (preparada / saida_esperada).exists()
    assert ">>> [FALHOU] manifesto" in saida
    assert "sem permissão de leitura" in saida
    assert "saídas da etapa estão gravadas" in saida
    assert "Traceback" not in saida
