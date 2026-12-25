# Requisitos: RN-19, RN-20, RNF-06
"""Testes do manifesto gravado por cada etapa (run_*.py).

A preparação (fixture ``base`` do ``conftest.py``) roda uma vez sobre o
``corpus_synth`` com o dicionário sintético de ``tests/fixtures/lema``. Cada
teste copia essa pasta e roda uma etapa, sem o R (o Rscript some do caminho), e
confere o ``manifesto_<etapa>.json``.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import unicodedata
from collections.abc import Sequence
from pathlib import Path
from types import ModuleType

import pytest

import run_afc_spec
import run_chd
import run_emotions
import run_extras
import run_kwic
import run_labbe
import run_lda
import run_saturation
import run_sentiment
import run_simi
from labiialex_pipeline import manifesto, rscript
from labiialex_pipeline.errors import ManifestoError

RAIZ = Path(__file__).resolve().parents[1]
#: Léxico NRC sintético que o R falso das emoções grava.
LEXICO_NRC_FALSO = "palavra;sentimento\nnáusea;disgust\n"
CAMINHOS = {"corpus", "out", "prepared", "dictionaries", "stopwords", "synonyms",
            "expressions", "rscripts", "lexicon"}


#: Aviso da saturação quando a preparação não tem a variável do padrão.
AVISO_SEM_GRUPO = "a variável 'grupo' não está no uce_meta.csv"
#: Avisos da AFC sobre a pasta pronta, de uma variável, no computador sem o R.
AVISOS_DA_AFC = ("da AFC das classes com o R",
                 "das especificidades de tema com o R",
                 "da AFC por variável de tema com o R")
#: A fixture ``preparada`` tira o Rscript do caminho, e a etapa avisa.
AVISO_SEM_R = "comparação com o R fica de fora"
#: Trecho do aviso que o KWIC com ocorrência deixa no próprio manifesto.
AVISO_DO_KWIC = "com texto do corpus"


def _rodar(modulo: ModuleType, monkeypatch: pytest.MonkeyPatch, *args: str) -> int:
    monkeypatch.setattr(sys, "argv", [modulo.__name__ + ".py", *args])
    return modulo.main()


def _ler(caminho: Path) -> dict:
    return json.loads(caminho.read_text(encoding="utf-8"))


def _conferir(
    caminho: Path, etapa: str, esperados: dict[str, object],
    avisos: Sequence[str] = (),
) -> dict:
    """Confere o que todo manifesto de etapa traz e devolve o conteúdo.

    Os ``avisos`` são trechos, um por aviso esperado, na ordem.
    """
    assert caminho.is_file()
    texto = caminho.read_text(encoding="utf-8")
    dados = json.loads(texto)
    assert dados["etapa"] == etapa
    assert len(dados["avisos"]) == len(avisos)
    assert all(trecho in a for trecho, a in zip(avisos, dados["avisos"]))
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
        avisos=["de uma rodada anterior", "a concordância não foi medida"],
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
              {"n_classes": 0, "variables": ""}, avisos=AVISOS_DA_AFC)


def test_simi_grava_o_manifesto(
    preparada: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    codigo = _rodar(run_simi, monkeypatch, "--prepared", str(preparada),
                    "--top", "20", "--layout", "spring")

    assert codigo == 0
    dados = _conferir(preparada / "simi" / "manifesto_simi.json", "simi",
                      {"top": 20, "layout": "spring", "index": "cooccurrence"},
                      avisos=(AVISO_SEM_R,))
    # RN-19 e RN-20: com os padrões, as opções não entram (hash igual)
    assert not {"grafo", "comunidades", "seuil", "palavra"} & set(
        dados["parametros"])


def test_simi_grava_no_manifesto_as_opcoes_fora_do_padrao(
    preparada: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """RN-19 Grafo, comunidades e limiar fora do padrão entram no manifesto."""
    # Act
    codigo = _rodar(run_simi, monkeypatch, "--prepared", str(preparada),
                    "--top", "20", "--layout", "spring", "--grafo", "completo",
                    "--comunidades", "edge_betweenness", "--seuil", "0")

    # Assert
    assert codigo == 0
    _conferir(preparada / "simi" / "manifesto_simi.json", "simi",
              {"grafo": "completo", "comunidades": "edge_betweenness",
               "seuil": 0.0}, avisos=(AVISO_SEM_R,))


def test_simi_grava_no_manifesto_a_palavra_pedida(
    preparada: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """RN-20 A forma do --palavra entra no manifesto da etapa."""
    # Arrange: a forma mais frequente do corpus_synth está no --top
    _rodar(run_simi, monkeypatch, "--prepared", str(preparada), "--top", "20",
           "--layout", "spring")
    nos = (preparada / "simi" / "simi_nodes.csv").read_text(encoding="utf-8")
    forma = nos.splitlines()[1].split(";")[0]

    # Act
    codigo = _rodar(run_simi, monkeypatch, "--prepared", str(preparada),
                    "--top", "20", "--layout", "spring", "--palavra", forma)

    # Assert
    assert codigo == 0
    _conferir(preparada / "simi" / "manifesto_simi.json", "simi",
              {"palavra": forma}, avisos=(AVISO_SEM_R,))


def test_lda_grava_o_manifesto(
    preparada: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    codigo = _rodar(run_lda, monkeypatch, "--prepared", str(preparada),
                    "--k", "2", "--level", "uce")

    assert codigo == 0
    _conferir(preparada / "lda" / "manifesto_lda.json", "lda",
              {"k": 2, "level": "uce", "seed": 0}, avisos=(AVISO_SEM_R,))


def test_labbe_grava_o_manifesto(
    preparada: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    codigo = _rodar(run_labbe, monkeypatch, "--prepared", str(preparada))

    assert codigo == 0
    _conferir(preparada / "labbe" / "manifesto_labbe.json", "labbe", {"by": None},
              avisos=("menor grupo passe de 1000 palavras",))


def test_emotions_grava_o_manifesto(
    preparada: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Arrange: o R é trocado por um que grava um léxico sintético
    _emocoes_falso(monkeypatch)

    # Act
    codigo = _rodar(run_emotions, monkeypatch, "--prepared", str(preparada))

    # Assert
    assert codigo == 0
    _conferir(preparada / "emotions" / "manifesto_emotions.json", "emotions",
              {"variables": ""})


@pytest.mark.parametrize(
    ("argumentos", "variante", "avisos"),
    [
        (["--what", "wordcloud"], "wordcloud", ()),
        (["--what", "ngrams", "--n", "2"], "ngrams_n2",
         ("bigramas distintos",)),
        (["--what", "ngrams", "--n", "3"], "ngrams_n3",
         ("trigramas distintos",)),
        (["--what", "heatmap"], "heatmap", ()),
        (["--what", "yake", "--n", "3"], "yake_n3", ()),
        (["--what", "wordtree", "--query", "fome", "--direction", "left"],
         "wordtree_fome_left", ("trechos do corpus",)),
    ],
)
def test_extras_grava_um_manifesto_por_subcomando_sem_sobrescrever(
    preparada: Path, monkeypatch: pytest.MonkeyPatch,
    argumentos: list[str], variante: str, avisos: tuple[str, ...],
) -> None:
    # Act
    codigo = _rodar(run_extras, monkeypatch, "--prepared", str(preparada), *argumentos)

    # Assert
    assert codigo == 0
    _conferir(preparada / "extras" / f"manifesto_extras_{variante}.json", "extras",
              {"what": argumentos[1]}, avisos)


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
        preparada / "kwic" / "manifesto_kwic_comida_lemma.json", "kwic",
        {"query": "comida", "mode": "lemma", "window": 6}, (AVISO_DO_KWIC,),
    )
    assert dados["parametros"]["max"] == 40
    assert (preparada / "kwic" / "manifesto_kwic_dor_de_cabeça_lemma.json").is_file()


def test_kwic_nos_dois_modos_grava_um_manifesto_por_modo(
    preparada: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """RNF-06 O modo exato não sobrescreve o manifesto do modo lema."""
    # Act
    for modo in ("lemma", "exact"):
        assert _rodar(run_kwic, monkeypatch, "--prepared", str(preparada),
                      "--query", "comida", "--mode", modo) == 0

    # Assert
    nomes = sorted(p.name for p in (preparada / "kwic").glob("manifesto_*.json"))
    assert nomes == [
        "manifesto_kwic_comida_exact.json", "manifesto_kwic_comida_lemma.json",
    ]
    exato = _ler(preparada / "kwic" / "manifesto_kwic_comida_exact.json")
    assert exato["parametros"]["mode"] == "exact"


def test_kwic_com_a_consulta_em_nfd_e_nfc_grava_um_manifesto_so(
    preparada: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """RNF-06 A consulta em NFD cai no mesmo manifesto da consulta em NFC."""
    # Act
    for forma in ("NFC", "NFD"):
        consulta = unicodedata.normalize(forma, "alimentação")
        assert _rodar(run_kwic, monkeypatch, "--prepared", str(preparada),
                      "--query", consulta) == 0

    # Assert
    nomes = [p.name for p in (preparada / "kwic").glob("manifesto_*.json")]
    assert [unicodedata.normalize("NFC", n) for n in nomes] == [
        "manifesto_kwic_alimentação_lemma.json",
    ]
    assert nomes == [unicodedata.normalize("NFC", nomes[0])]


def test_wordtree_com_a_consulta_em_nfd_e_nfc_grava_um_manifesto_so(
    preparada: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """RNF-06 A árvore de palavras em NFD cai no mesmo manifesto da em NFC."""
    # Act
    for forma in ("NFC", "NFD"):
        consulta = unicodedata.normalize(forma, "alimentação")
        assert _rodar(run_extras, monkeypatch, "--prepared", str(preparada),
                      "--what", "wordtree", "--query", consulta) == 0

    # Assert
    nomes = [p.name for p in (preparada / "extras").glob("manifesto_*.json")]
    assert nomes == ["manifesto_extras_wordtree_alimentação_right.json"]


def test_saturation_grava_o_manifesto(
    preparada: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    codigo = _rodar(run_saturation, monkeypatch, "--prepared", str(preparada),
                    "--runs", "2")

    assert codigo == 0
    _conferir(preparada / "saturation" / "manifesto_saturation.json", "saturation",
              {"runs": 2, "seed": 0}, avisos=[AVISO_SEM_GRUPO])


def test_saturation_grava_o_manifesto_com_o_arquivo_de_categorias(
    preparada: Path, monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    """RNF-06 O arquivo de categorias entra por nome e hash, sem caminho."""
    # Arrange
    categorias = tmp_path / "minhas_categorias.csv"
    categorias.write_text("categoria;semente\ntema;comida\n", encoding="utf-8")

    # Act
    codigo = _rodar(run_saturation, monkeypatch, "--prepared", str(preparada),
                    "--runs", "2", "--categorias", str(categorias))

    # Assert
    assert codigo == 0
    dados = _conferir(
        preparada / "saturation" / "manifesto_saturation.json", "saturation",
        {"runs": 2, "variavel": "grupo"}, avisos=[AVISO_SEM_GRUPO],
    )
    assert "categorias" not in dados["parametros"]
    assert dados["configuracao"]["categorias"] == {
        "nome": "minhas_categorias.csv", "tamanho": categorias.stat().st_size,
        "sha256": manifesto.sha256_arquivo(categorias),
    }


def test_saturation_grava_a_ordem_so_como_quantidade_e_hash(
    preparada: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """RNF-06 Do --ordem o manifesto grava só a quantidade e o hash."""
    # Arrange
    ordem = "sintomas,familia,alimentacao"

    # Act
    codigo = _rodar(run_saturation, monkeypatch, "--prepared", str(preparada),
                    "--runs", "2", "--variavel", "tema", "--ordem", ordem)

    # Assert
    assert codigo == 0
    caminho = preparada / "saturation" / "manifesto_saturation.json"
    dados = _conferir(caminho, "saturation", {"variavel": "tema"})
    assert dados["parametros"]["ordem"] == manifesto.resumir_lista(ordem.split(","))
    assert "sintomas" not in caminho.read_text(encoding="utf-8")


def test_sentiment_grava_o_manifesto_com_o_lexico_extra(
    preparada: Path, monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    # Arrange
    lexico = tmp_path / "meu_lexico.csv"
    lexico.write_text("forma,polaridade\nbom,pos\nruim,neg\n", encoding="utf-8")

    # Act
    codigo = _rodar(run_sentiment, monkeypatch, "--prepared", str(preparada),
                    "--lexicon", str(lexico))

    # Assert
    assert codigo == 0
    dados = _conferir(
        preparada / "sentiment" / "manifesto_sentiment.json", "sentiment",
        {"level": "uci"}, ("2 de 2 entradas do --lexicon",),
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
    dados = _ler(preparada / "kwic" / "manifesto_kwic_comida_lemma.json")
    assert codigo == 0
    assert (preparada / "kwic" / "kwic_comida_lemma.csv").is_file()
    assert len(dados["avisos"]) == 2
    assert AVISO_DO_KWIC in dados["avisos"][1]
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
    assert dados["dicionario"]["fonte"] == "preparação"
    assert dados["dicionario"]["lexique"]["sha256_normalizado"] == esperado
    linhas = [linha for linha in capsys.readouterr().out.splitlines()
              if linha.startswith(">>> AVISO")]
    avisos_do_dicionario = [
        linha for linha in linhas + dados["avisos"]
        if any(chave in linha for chave in ("dicion", "lexique", "manifesto"))
    ]
    assert avisos_do_dicionario == []


def test_etapa_em_pasta_preparada_antiga_avisa_do_manifesto_ausente(
    preparada: Path, monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    # Arrange: pasta preparada antes do manifesto existir
    (preparada / manifesto.NOME_MANIFESTO_PREPARACAO).unlink()
    info = _ler(preparada / manifesto.NOME_PREPARED)
    del info[manifesto.CHAVE_HASHES_CORPUS]
    (preparada / manifesto.NOME_PREPARED).write_text(
        json.dumps(info), encoding="utf-8")

    # Act
    codigo = _rodar(run_kwic, monkeypatch, "--prepared", str(preparada),
                    "--query", "comida")

    # Assert
    avisos = _ler(preparada / "kwic" / "manifesto_kwic_comida_lemma.json")["avisos"]
    assert codigo == 0
    assert len(avisos) == 2
    assert AVISO_DO_KWIC in avisos[1]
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
    """Troca o R das emoções por um que grava um léxico sintético e a versão."""

    def falso(_script: Path, lexico: Path, versao: Path) -> object:
        Path(lexico).write_text(LEXICO_NRC_FALSO, encoding="utf-8")
        Path(versao).write_text("1.0.7\n", encoding="utf-8")
        return subprocess.CompletedProcess(["Rscript"], 0, "ok", "")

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
        (run_kwic, ["--query", "comida"], "kwic/kwic_comida_lemma.csv"),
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
