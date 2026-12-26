# Requisitos: RNF-06, RNF-07, RN-41, RN-42, RN-45
"""Testes do manifesto da rodada (labiialex_pipeline/manifesto.py).

O manifesto registra, sem caminho absoluto e sem texto do corpus, o que a
rodada usou: parâmetros, versões, commit, corpus, dicionário e configuração.
Os hashes esperados do fixture de lema vêm de comandos independentes do
código (``shasum -a 256`` e ``tr -d '\\r' | grep -v '^$' | LC_ALL=C sort -u |
shasum -a 256``).
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.metadata
import json
import re
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

import pytest

from labiialex_pipeline import manifesto
from labiialex_pipeline.errors import (
    ManifestoError,
    PipelineError,
    PseudonimizacaoError,
)

RAIZ_DO_REPO = Path(__file__).resolve().parents[1]
FIXTURE_LEMA = Path(__file__).resolve().parent / "fixtures" / "lema"
#: shasum -a 256 de tests/fixtures/lema/lexique_pt.txt e do key.cfg.
LEXIQUE_BRUTO = "00c78c3b316d86aeeccde6b8f2ab6f6ecfa1544bded420f21dfb699a2fd4489b"
KEY_CFG_BRUTO = "d208e3b34fe1fb539c4d839a46196b3c1f98beab87827cd31a2b0db9e1c2e729"
#: tr -d '\r' < arquivo | grep -v '^$' | LC_ALL=C sort -u | shasum -a 256.
LEXIQUE_NORMALIZADO = (
    "b51c1f6a28b1d6121c72dbf53af9ddae923e1f4da977fccee90e52746e135184"
)
#: Hashes normalizados do lexique_pt.txt, conferidos em 14/12/2026 com o
#: comando acima sobre os arquivos do IRaMuTeQ 0.8a7 e do labiia_lex 1.20.1.
HASH_IRAMUTEQ = "0ac982b1b66fbbf678a91dccf06f877bcee21c5d77fd1108dae2d9bb51baa596"
HASH_LABIIA_1_20_1 = (
    "080af351c6d18d1f50023347090b88b034080fe8ec4f1f9f0b11b4d3d3a51596"
)


def _sha256(dados: bytes) -> str:
    return hashlib.sha256(dados).hexdigest()


# ------------------------------------------------------------ hash de arquivo
def test_sha256_arquivo_coincide_com_hashlib_em_arquivo_maior_que_o_bloco(
    tmp_path: Path,
) -> None:
    """RNF-06: o hash lê em blocos e dá o mesmo valor que a leitura inteira."""
    # Arrange
    dados = b"abc" * manifesto.BLOCO_BYTES
    arquivo = tmp_path / "grande.bin"
    arquivo.write_bytes(dados)

    # Act
    resultado = manifesto.sha256_arquivo(arquivo)

    # Assert
    assert resultado == _sha256(dados)


def test_sha256_arquivo_conhecido_do_fixture() -> None:
    assert manifesto.sha256_arquivo(FIXTURE_LEMA / "lexique_pt.txt") == LEXIQUE_BRUTO
    assert manifesto.sha256_arquivo(FIXTURE_LEMA / "key.cfg") == KEY_CFG_BRUTO


def test_sha256_arquivo_inexistente_levanta_erro_do_pipeline(tmp_path: Path) -> None:
    with pytest.raises(ManifestoError) as erro:
        manifesto.sha256_arquivo(tmp_path / "nao_existe.txt")

    assert isinstance(erro.value, PipelineError)


# ------------------------------------------------------------ lexique normalizado
def test_normalizar_lexique_tira_cr_vazias_e_repetidas_e_ordena_por_bytes() -> None:
    # Arrange: CRLF, linhas vazias, repetição e ordem fora do alfabeto
    bruto = b"b\tlb\tnom\r\n\r\na\tla\tver\r\nb\tlb\tnom\r\n\r\n\xc3\xa9\tle\tadj\r\n"

    # Act
    normalizado = manifesto.normalizar_lexique(bruto)

    # Assert: a ordem é a dos bytes (é, 0xC3, depois de b), como no LC_ALL=C sort
    assert normalizado == b"a\tla\tver\nb\tlb\tnom\n\xc3\xa9\tle\tadj\n"


def test_normalizar_lexique_do_arquivo_sem_quebra_final_termina_em_quebra() -> None:
    assert manifesto.normalizar_lexique(b"b\na") == b"a\nb\n"


def test_normalizar_lexique_vazio_da_bytes_vazios() -> None:
    assert manifesto.normalizar_lexique(b"\r\n\r\n") == b""


def test_sha256_lexique_normalizado_reproduz_o_comando_de_shell() -> None:
    resultado = manifesto.sha256_lexique_normalizado(FIXTURE_LEMA / "lexique_pt.txt")

    assert resultado == LEXIQUE_NORMALIZADO


def test_sha256_lexique_normalizado_ignora_crlf_e_linhas_vazias(tmp_path: Path) -> None:
    # Arrange: o mesmo conteúdo do fixture, em CRLF, com linhas vazias e invertido
    linhas = (FIXTURE_LEMA / "lexique_pt.txt").read_bytes().splitlines()
    alterado = tmp_path / "lexique_pt.txt"
    alterado.write_bytes(b"\r\n\r\n".join(reversed(linhas)) + b"\r\n\r\n")

    # Act
    resultado = manifesto.sha256_lexique_normalizado(alterado)

    # Assert
    assert manifesto.sha256_arquivo(alterado) != LEXIQUE_BRUTO
    assert resultado == LEXIQUE_NORMALIZADO


def test_sha256_lexique_normalizado_muda_com_uma_linha_a_mais(tmp_path: Path) -> None:
    alterado = tmp_path / "lexique_pt.txt"
    alterado.write_bytes(
        (FIXTURE_LEMA / "lexique_pt.txt").read_bytes() + b"novaforma\tnovalema\tnom\n"
    )

    assert manifesto.sha256_lexique_normalizado(alterado) != LEXIQUE_NORMALIZADO


@pytest.mark.parametrize(
    ("hash_normalizado", "origem"),
    [
        (HASH_IRAMUTEQ, "IRaMuTeQ 0.8 alpha 7"),
        (HASH_LABIIA_1_20_1, "labiia_lex 1.20.1"),
        (LEXIQUE_NORMALIZADO, None),
    ],
    ids=["iramuteq", "labiia_1_20_1", "desconhecido"],
)
def test_origem_lexique_reconhece_so_os_hashes_conhecidos(
    hash_normalizado: str, origem: str | None,
) -> None:
    assert manifesto.origem_lexique(hash_normalizado) == origem


# ------------------------------------------------------------ descrição de arquivos
def test_descrever_arquivo_traz_nome_tamanho_e_hash_sem_a_pasta() -> None:
    resultado = manifesto.descrever_arquivo(FIXTURE_LEMA / "key.cfg")

    assert resultado == {
        "nome": "key.cfg",
        "tamanho": (FIXTURE_LEMA / "key.cfg").stat().st_size,
        "sha256": KEY_CFG_BRUTO,
    }


def test_descrever_arquivo_sem_caminho_da_none() -> None:
    assert manifesto.descrever_arquivo(None) is None


def test_descrever_arquivo_inexistente_marca_ausente(tmp_path: Path) -> None:
    assert manifesto.descrever_arquivo(tmp_path / "sumiu.txt") == {
        "nome": "sumiu.txt", "ausente": True,
    }


def test_descrever_lexique_acrescenta_hash_normalizado_e_origem(tmp_path: Path) -> None:
    # Act
    resultado = manifesto.descrever_lexique(FIXTURE_LEMA / "lexique_pt.txt")

    # Assert: o fixture sintético não é de nenhuma origem conhecida
    assert resultado["sha256"] == LEXIQUE_BRUTO
    assert resultado["sha256_normalizado"] == LEXIQUE_NORMALIZADO
    assert resultado["origem"] is None


def test_descrever_lexique_com_origem_conhecida(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        manifesto, "ORIGENS_LEXIQUE", {LEXIQUE_NORMALIZADO: "origem de teste"},
    )

    resultado = manifesto.descrever_lexique(FIXTURE_LEMA / "lexique_pt.txt")

    assert resultado["origem"] == "origem de teste"


def test_descrever_dicionario_cobre_lexique_key_e_expressoes(tmp_path: Path) -> None:
    # Arrange
    for nome in ("lexique_pt.txt", "key.cfg"):
        shutil.copy(FIXTURE_LEMA / nome, tmp_path / nome)
    (tmp_path / "expression_pt.txt").write_text("a b\tab\n", encoding="utf-8")

    # Act
    resultado = manifesto.descrever_dicionario(tmp_path, "pt")

    # Assert
    assert resultado["lexique"]["nome"] == "lexique_pt.txt"
    assert resultado["lexique"]["sha256_normalizado"] == LEXIQUE_NORMALIZADO
    assert resultado["key_cfg"]["sha256"] == KEY_CFG_BRUTO
    assert resultado["expression"]["nome"] == "expression_pt.txt"
    assert str(tmp_path) not in json.dumps(resultado)


def test_descrever_dicionario_sem_expressoes_e_sem_lexique(tmp_path: Path) -> None:
    resultado = manifesto.descrever_dicionario(tmp_path, "pt")

    assert resultado["lexique"] == {"nome": "lexique_pt.txt", "ausente": True}
    assert resultado["key_cfg"] == {"nome": "key.cfg", "ausente": True}
    assert resultado["expression"] == {"nome": "expression_pt.txt", "ausente": True}


# ------------------------------------------------------------ corpus
def _montar_corpus(pasta: Path) -> Path:
    pasta.mkdir()
    (pasta / "b.txt").write_text("texto b", encoding="utf-8")
    (pasta / "a.txt").write_text("texto a", encoding="utf-8")
    (pasta / "metadata.csv").write_text("id;grupo\na;g1\n", encoding="utf-8")
    return pasta


def test_descrever_pasta_lista_por_nome_com_tamanho_e_hash(tmp_path: Path) -> None:
    # Arrange
    corpus = _montar_corpus(tmp_path / "corpus")

    # Act
    resultado = manifesto.descrever_pasta(corpus)

    # Assert
    assert [a["nome"] for a in resultado["arquivos"]] == [
        "a.txt", "b.txt", "metadata.csv",
    ]
    assert resultado["arquivos"][0] == {
        "nome": "a.txt", "tamanho": 7, "sha256": _sha256(b"texto a"),
    }
    assert resultado["n_arquivos"] == 3
    assert "texto a" not in json.dumps(resultado)


def test_descrever_pasta_agregado_vem_dos_hashes_ordenados_por_nome(
    tmp_path: Path,
) -> None:
    # Arrange
    corpus = _montar_corpus(tmp_path / "corpus")
    esperado = "".join(
        f"{_sha256(dados)}  {nome}\n"
        for nome, dados in (
            ("a.txt", b"texto a"),
            ("b.txt", b"texto b"),
            ("metadata.csv", b"id;grupo\na;g1\n"),
        )
    )

    # Act
    resultado = manifesto.descrever_pasta(corpus)

    # Assert
    assert resultado["sha256_agregado"] == _sha256(esperado.encode("utf-8"))
    assert manifesto.sha256_pasta(corpus) == resultado["sha256_agregado"]


def test_descrever_pasta_ignora_ocultos_travas_do_word_e_subpastas(
    tmp_path: Path,
) -> None:
    # Arrange
    corpus = _montar_corpus(tmp_path / "corpus")
    (corpus / ".DS_Store").write_bytes(b"x")
    (corpus / "._a.txt").write_bytes(b"x")
    (corpus / "~$doc.docx").write_bytes(b"x")
    (corpus / "sub").mkdir()
    (corpus / "sub" / "c.txt").write_text("c", encoding="utf-8")
    limpo = manifesto.descrever_pasta(_montar_corpus(tmp_path / "limpo"))

    # Act
    resultado = manifesto.descrever_pasta(corpus)

    # Assert
    assert resultado == limpo


def test_descrever_pasta_muda_o_agregado_quando_um_arquivo_muda(tmp_path: Path) -> None:
    corpus = _montar_corpus(tmp_path / "corpus")
    antes = manifesto.descrever_pasta(corpus)["sha256_agregado"]

    (corpus / "a.txt").write_text("texto A", encoding="utf-8")

    assert manifesto.descrever_pasta(corpus)["sha256_agregado"] != antes


def test_descrever_pasta_muda_o_agregado_quando_um_arquivo_e_renomeado(
    tmp_path: Path,
) -> None:
    corpus = _montar_corpus(tmp_path / "corpus")
    antes = manifesto.descrever_pasta(corpus)["sha256_agregado"]

    (corpus / "a.txt").rename(corpus / "z.txt")

    assert manifesto.descrever_pasta(corpus)["sha256_agregado"] != antes


def test_descrever_pasta_inexistente_marca_ausente(tmp_path: Path) -> None:
    assert manifesto.descrever_pasta(tmp_path / "nao_existe") == {
        "ausente": True, "n_arquivos": 0, "arquivos": [], "sha256_agregado": None,
    }


def test_sha256_pasta_inexistente_levanta_erro_do_pipeline(tmp_path: Path) -> None:
    with pytest.raises(ManifestoError):
        manifesto.sha256_pasta(tmp_path / "nao_existe")


# ------------------------------------------------------------ versões
def test_versoes_pacotes_le_o_metadado_sem_importar_o_pacote(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Arrange
    instaladas = {"numpy": "2.0.0", "python-igraph": "0.11.8", "pandas": "2.2.0"}

    def falso(nome: str) -> str:
        if nome in instaladas:
            return instaladas[nome]
        raise importlib.metadata.PackageNotFoundError(nome)

    monkeypatch.setattr(importlib.metadata, "version", falso)

    # Act
    resultado = manifesto.versoes_pacotes()

    # Assert: igraph cai para python-igraph e o que falta fica null
    assert resultado["numpy"] == "2.0.0"
    assert resultado["pandas"] == "2.2.0"
    assert resultado["igraph"] == "0.11.8"
    assert resultado["scipy"] is None
    assert list(resultado) == sorted(resultado)
    assert set(resultado) == {
        "igraph", "networkx", "numpy", "pandas", "scikit-learn", "scipy",
    }


def test_versoes_r_do_registro_tira_o_python_e_o_resto_fica() -> None:
    registro = {"versoes": {"Python": "3.12.1", "R": "4.4.3", "ca": None}}

    assert manifesto.versoes_r_do_registro(registro) == {"R": "4.4.3", "ca": None}


@pytest.mark.parametrize(
    "registro",
    [None, {}, {"versoes": {"Python": "3.12.1"}}, {"versoes": "x"}],
    ids=["sem_registro", "vazio", "so_python", "formato_inesperado"],
)
def test_versoes_r_do_registro_sem_dado_do_r_da_none(registro: object) -> None:
    assert manifesto.versoes_r_do_registro(registro) is None  # type: ignore[arg-type]


# ------------------------------------------------------------ commit do Git
@pytest.mark.skipif(shutil.which("git") is None, reason="git ausente")
def test_commit_git_fora_de_um_clone_da_none_sem_erro(tmp_path: Path) -> None:
    assert manifesto.commit_git(tmp_path) == (None, None)


def test_commit_git_sem_o_programa_da_none_sem_erro(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(shutil, "which", lambda _nome: None)

    assert manifesto.commit_git(tmp_path) == (None, None)


@pytest.mark.skipif(shutil.which("git") is None, reason="git ausente")
def test_commit_git_traz_o_commit_e_se_a_arvore_esta_suja(tmp_path: Path) -> None:
    # Arrange
    def git(*args: str) -> str:
        return subprocess.run(
            ["git", "-c", "user.name=t", "-c", "user.email=t@t", *args],
            cwd=tmp_path, check=True, capture_output=True, text=True,
        ).stdout.strip()

    git("init", "-q")
    (tmp_path / "x.txt").write_text("um", encoding="utf-8")
    git("add", "x.txt")
    git("commit", "-q", "-m", "teste")
    esperado = git("rev-parse", "HEAD")

    # Act
    limpo = manifesto.commit_git(tmp_path)
    (tmp_path / "x.txt").write_text("dois", encoding="utf-8")
    sujo = manifesto.commit_git(tmp_path)

    # Assert
    assert limpo == (esperado, False)
    assert sujo == (esperado, True)


# ------------------------------------------------------------ parâmetros
def test_parametros_efetivos_tira_caminhos_e_ordena_as_chaves() -> None:
    # Arrange
    args = argparse.Namespace(
        corpus="/x/corpus", out="/x/out", prepared="/x/out", dictionaries="/d",
        stopwords="s.txt", synonyms=None, expressions=None, rscripts="/r",
        lexicon="/l.csv", uce_size=40, min_freq=3, lang="pt", no_relocate=False,
    )

    # Act
    resultado = manifesto.parametros_efetivos(args)

    # Assert
    assert resultado == {
        "lang": "pt", "min_freq": 3, "no_relocate": False, "uce_size": 40,
    }
    assert list(resultado) == sorted(resultado)


def test_resumir_lista_traz_a_quantidade_e_o_hash_sem_os_itens() -> None:
    resultado = manifesto.resumir_lista(["moderador", "Ana Souza"])

    assert resultado == {
        "quantidade": 2,
        "sha256": _sha256("moderador\nAna Souza".encode("utf-8")),
    }
    assert "Ana" not in json.dumps(resultado)


def test_resumir_lista_sem_lista_da_none() -> None:
    assert manifesto.resumir_lista(None) is None


@pytest.mark.parametrize(
    "valor",
    [["Ana Souza", "moderador"], "Ana Souza, moderador", " Ana Souza,moderador,"],
    ids=["lista", "texto_da_linha_de_comando", "texto_com_espacos_e_virgula_final"],
)
def test_parametros_efetivos_resume_os_falantes_sem_gravar_os_rotulos(
    valor: object,
) -> None:
    """RN-10: rótulo de falante pode ser nome de pessoa."""
    resultado = manifesto.parametros_efetivos({"drop_speakers": valor, "k": 2})

    assert resultado["drop_speakers"] == manifesto.resumir_lista(
        ["Ana Souza", "moderador"]
    )
    assert "Ana" not in json.dumps(resultado)
    assert resultado["k"] == 2


def test_parametros_efetivos_sem_falantes_deixa_null() -> None:
    assert manifesto.parametros_efetivos({"drop_speakers": None}) == {
        "drop_speakers": None,
    }


def test_parametros_efetivos_aceita_um_mapa() -> None:
    assert manifesto.parametros_efetivos({"k": 4, "out": "/x"}) == {"k": 4}


# ------------------------------------------------------------ nome do manifesto
@pytest.mark.parametrize(
    ("etapa", "variante", "nome"),
    [
        ("prepare", None, "manifesto_prepare.json"),
        ("chd", None, "manifesto_chd.json"),
        ("extras", "wordcloud", "manifesto_extras_wordcloud.json"),
        ("kwic", "alimentação", "manifesto_kwic_alimentação.json"),
        ("kwic", "../dor de cabeça!", "manifesto_kwic__dor_de_cabeça_.json"),
    ],
)
def test_nome_manifesto_normaliza_a_variante_para_nome_de_arquivo(
    etapa: str, variante: str | None, nome: str,
) -> None:
    assert manifesto.nome_manifesto(etapa, variante) == nome


def test_nome_manifesto_da_rodada_e_o_da_raiz() -> None:
    assert manifesto.NOME_MANIFESTO_RODADA == "manifesto.json"


# ------------------------------------------------------------ montagem e gravação
def _manifesto_de_teste(**mudancas: object) -> dict[str, object]:
    base: dict[str, object] = {
        "etapa": "chd",
        "parametros": {"n_classes": 4},
        "data": "2026-12-14T10:00:00-03:00",
        "python": "3.12.1",
        "pacotes": {"numpy": "2.0.0"},
        "r": None,
        "commit": None,
        "commit_sujo": None,
        "versao_pipeline": None,
    }
    base.update(mudancas)
    return manifesto.montar_manifesto(**base)  # type: ignore[arg-type]


def test_montar_manifesto_tem_as_chaves_fixas_com_null_no_que_falta() -> None:
    resultado = _manifesto_de_teste()

    assert resultado["etapa"] == "chd"
    assert resultado["versao_pipeline"] is None
    assert resultado["commit"] is None
    assert resultado["corpus"] is None
    assert resultado["dicionario"] is None
    assert resultado["configuracao"] is None
    assert resultado["avisos"] == []
    assert "etapas" not in resultado
    assert resultado["parametros"] == {"n_classes": 4}


def test_montar_manifesto_da_rodada_traz_a_lista_de_etapas() -> None:
    etapas = [{"etapa": "chd", "ok": True, "manifesto": "chd/manifesto_chd.json"}]

    resultado = _manifesto_de_teste(etapa="run_all", etapas=etapas)

    assert resultado["etapas"] == etapas


def test_gravar_manifesto_usa_json_ordenado_utf8_e_quebra_final(tmp_path: Path) -> None:
    # Arrange
    dados = _manifesto_de_teste(avisos=["não confere"])

    # Act
    caminho = manifesto.gravar_manifesto(tmp_path / "nova" / "pasta", "m.json", dados)

    # Assert
    texto = caminho.read_text(encoding="utf-8")
    assert caminho == tmp_path / "nova" / "pasta" / "m.json"
    assert texto.endswith("}\n")
    assert "não confere" in texto
    assert texto == json.dumps(
        dados, sort_keys=True, ensure_ascii=False, indent=2,
    ) + "\n"
    assert json.loads(texto) == dados


def test_gravar_manifesto_em_pasta_impossivel_levanta_erro_do_pipeline(
    tmp_path: Path,
) -> None:
    arquivo = tmp_path / "arquivo"
    arquivo.write_text("x", encoding="utf-8")

    with pytest.raises(ManifestoError):
        manifesto.gravar_manifesto(arquivo / "pasta", "m.json", {})


def test_data_so_aparece_na_chave_data() -> None:
    resultado = _manifesto_de_teste()

    texto = json.dumps(resultado, sort_keys=True)
    assert texto.count("2026-12-14") == 1
    assert resultado["data"] == "2026-12-14T10:00:00-03:00"


# ------------------------------------------------------------ pasta preparada
AGORA = datetime(2026, 12, 14, 10, 0, 0, tzinfo=timezone.utc)


def _preparar(tmp_path: Path, nome: str = "saida") -> Path:
    """Monta uma pasta preparada mínima, com dicionário e corpus no disco.

    O dicionário é o fixture sintético de lema, copiado para ``tmp_path`` e
    apontado por caminho absoluto em ``prepared.json``, como a preparação faz.
    """
    dicionario = tmp_path / "dicionario"
    dicionario.mkdir(exist_ok=True)
    for arquivo in ("lexique_pt.txt", "key.cfg"):
        shutil.copy(FIXTURE_LEMA / arquivo, dicionario / arquivo)
    corpus = tmp_path / "corpus"
    corpus.mkdir(exist_ok=True)
    shutil.copy(FIXTURE_LEMA / "corpus_ordem_a.txt", corpus / "corpus_ordem_a.txt")
    stopwords = tmp_path / "stopwords.txt"
    stopwords.write_text("uma\n", encoding="utf-8")
    preparada = tmp_path / nome
    preparada.mkdir()
    (preparada / "prepared.json").write_text(
        json.dumps({
            "lang": "pt",
            "corpus_dir": str(corpus),
            "dictionaries": str(dicionario),
            "preprocess": {
                "stopwords": str(stopwords), "synonyms": None, "expressions": None,
            },
        }),
        encoding="utf-8",
    )
    return preparada


@pytest.mark.parametrize(("texto", "esperada"), [
    ("cff-version: 1.2.0\nversion: 1.1.0\n", "1.1.0"),
    ('cff-version: 1.2.0\nversion: "1.1.0"  # próxima\n', "1.1.0"),
    ("cff-version: 1.2.0\nreferences:\n  - version: 0.8\n", None),
    ("version:\n", None),
])
def test_versao_do_pipeline_le_so_o_campo_da_raiz_do_citation(
    tmp_path: Path, texto: str, esperada: str | None,
) -> None:
    """RNF-06: o cff-version e a versão de uma referência não contam."""
    (tmp_path / "CITATION.cff").write_text(texto, encoding="utf-8")

    assert manifesto.versao_do_pipeline(tmp_path) == esperada


def test_versao_do_pipeline_sem_o_citation_ou_ilegivel_e_none(tmp_path: Path) -> None:
    assert manifesto.versao_do_pipeline(tmp_path) is None
    (tmp_path / "CITATION.cff").write_bytes(b"version: \xff\n")
    assert manifesto.versao_do_pipeline(tmp_path) is None


def _registrar(preparada: Path, etapa: str, **opcoes: object) -> tuple[Path, list[str]]:
    return manifesto.registrar_etapa(
        etapa, {"n_classes": 4, "out": "/x", "prepared": "/x"}, preparada,
        agora=AGORA, **opcoes,  # type: ignore[arg-type]
    )


def test_registrar_etapa_grava_na_pasta_da_etapa_com_o_conteudo_do_brief(
    tmp_path: Path,
) -> None:
    # Arrange
    preparada = _preparar(tmp_path)

    # Act
    caminho, avisos = _registrar(preparada, "chd", comparar=False)

    # Assert
    dados = json.loads(caminho.read_text(encoding="utf-8"))
    assert caminho == preparada / "chd" / "manifesto_chd.json"
    assert avisos == []
    assert dados["etapa"] == "chd"
    assert dados["data"] == "2026-12-14T10:00:00+00:00"
    assert dados["parametros"] == {"n_classes": 4}
    assert dados["dicionario"]["lexique"]["sha256_normalizado"] == LEXIQUE_NORMALIZADO
    assert dados["dicionario"]["key_cfg"]["sha256"] == KEY_CFG_BRUTO
    assert dados["corpus"]["n_arquivos"] == 1
    assert dados["configuracao"]["stopwords"]["nome"] == "stopwords.txt"
    assert dados["configuracao"]["synonyms"] is None
    assert dados["versao_pipeline"] == manifesto.versao_do_pipeline(RAIZ_DO_REPO)
    assert re.fullmatch(r"\d+\.\d+\.\d+", dados["versao_pipeline"])
    assert set(dados["pacotes"]) >= {"numpy", "pandas", "scipy"}


def test_registrar_etapa_nao_grava_caminho_da_maquina_nem_texto_do_corpus(
    tmp_path: Path,
) -> None:
    # Arrange
    preparada = _preparar(tmp_path)

    # Act
    caminho, _ = _registrar(preparada, "chd", comparar=False)

    # Assert
    texto = caminho.read_text(encoding="utf-8")
    assert str(tmp_path) not in texto
    assert "faum" not in texto  # texto do corpus
    assert sys.executable not in texto


def test_registrar_etapa_repetida_grava_o_mesmo_arquivo(tmp_path: Path) -> None:
    # Arrange
    preparada = _preparar(tmp_path)
    primeiro, _ = _registrar(preparada, "chd", comparar=False)
    texto = primeiro.read_text(encoding="utf-8")

    # Act
    segundo, _ = _registrar(preparada, "chd", comparar=False)

    # Assert
    assert segundo.read_text(encoding="utf-8") == texto


@pytest.mark.parametrize(
    ("etapa", "variante", "relativo"),
    [
        ("prepare", None, "manifesto_prepare.json"),
        ("extras", "wordcloud", "extras/manifesto_extras_wordcloud.json"),
        ("kwic", "comida", "kwic/manifesto_kwic_comida.json"),
        ("embeddings", None, "embeddings/manifesto_embeddings.json"),
        ("janela", None, "janela/manifesto_janela.json"),
        ("explorador", None, "explorador/manifesto_explorador.json"),
    ],
)
def test_registrar_etapa_usa_o_nome_e_a_pasta_de_cada_etapa(
    tmp_path: Path, etapa: str, variante: str | None, relativo: str,
) -> None:
    preparada = _preparar(tmp_path)

    caminho, _ = _registrar(preparada, etapa, variante=variante, comparar=False)

    assert caminho == preparada / relativo
    assert manifesto.caminho_relativo_manifesto(etapa, variante) == relativo


def test_registrar_etapa_com_pacotes_extras_junta_as_versoes_em_ordem(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """RN-41 As versões do modelo entram só no manifesto da etapa."""
    # Arrange
    preparada = _preparar(tmp_path)
    instaladas = {"numpy": "2.0.0", "torch": "2.15.0"}

    def falso(nome: str) -> str:
        if nome in instaladas:
            return instaladas[nome]
        raise importlib.metadata.PackageNotFoundError(nome)

    monkeypatch.setattr(importlib.metadata, "version", falso)

    # Act
    caminho, _ = _registrar(preparada, "embeddings", comparar=False,
                            pacotes_extras=("torch", "transformers"))

    # Assert
    pacotes = json.loads(caminho.read_text(encoding="utf-8"))["pacotes"]
    assert pacotes["torch"] == "2.15.0"
    assert pacotes["transformers"] is None
    assert pacotes["numpy"] == "2.0.0"
    assert list(pacotes) == sorted(pacotes)


def test_registrar_etapa_sem_pacotes_extras_nao_muda_a_lista(
    tmp_path: Path,
) -> None:
    # Arrange
    preparada = _preparar(tmp_path)

    # Act
    caminho, _ = _registrar(preparada, "chd", comparar=False)

    # Assert
    pacotes = json.loads(caminho.read_text(encoding="utf-8"))["pacotes"]
    assert list(pacotes) == sorted(manifesto.PACOTES_PYTHON)
    assert "torch" not in manifesto.PACOTES_PYTHON


def test_parametros_efetivos_tira_a_pasta_do_modelo() -> None:
    # Act
    efetivos = manifesto.parametros_efetivos(
        {"modelo": "/Users/fulano/.cache/modelo", "k": 3})

    # Assert
    assert efetivos == {"k": 3}


def test_caminho_relativo_manifesto_de_etapa_desconhecida_levanta_erro() -> None:
    with pytest.raises(ManifestoError):
        manifesto.caminho_relativo_manifesto("inexistente")


def test_registrar_etapa_reaproveita_as_versoes_do_r_do_registro_da_checagem(
    tmp_path: Path,
) -> None:
    # Arrange
    preparada = _preparar(tmp_path)
    (preparada / "checagem_ambiente.json").write_text(
        json.dumps({"versoes": {"Python": "3.12.1", "R": "4.4.3", "ca": "0.71.1"}}),
        encoding="utf-8",
    )

    # Act
    caminho, _ = _registrar(preparada, "chd", comparar=False)

    # Assert
    dados = json.loads(caminho.read_text(encoding="utf-8"))
    assert dados["r"] == {"R": "4.4.3", "ca": "0.71.1"}


def test_registrar_etapa_sem_registro_da_checagem_deixa_o_r_nulo(
    tmp_path: Path,
) -> None:
    preparada = _preparar(tmp_path)

    caminho, _ = _registrar(preparada, "chd", comparar=False)

    assert json.loads(caminho.read_text(encoding="utf-8"))["r"] is None


def test_registrar_etapa_inclui_o_arquivo_extra_de_configuracao(
    tmp_path: Path,
) -> None:
    # Arrange
    preparada = _preparar(tmp_path)
    lexico = tmp_path / "lexico_extra.csv"
    lexico.write_text("forma;polaridade\nbom;p\n", encoding="utf-8")

    # Act
    caminho, _ = _registrar(
        preparada, "sentiment", comparar=False, arquivos={"lexicon": lexico},
    )

    # Assert
    dados = json.loads(caminho.read_text(encoding="utf-8"))
    assert dados["configuracao"]["lexicon"]["nome"] == "lexico_extra.csv"
    assert dados["configuracao"]["stopwords"]["nome"] == "stopwords.txt"


def test_registrar_etapa_sem_prepared_json_grava_sem_dicionario_nem_corpus(
    tmp_path: Path,
) -> None:
    # Arrange
    preparada = tmp_path / "saida"
    preparada.mkdir()

    # Act
    caminho, avisos = _registrar(preparada, "chd")

    # Assert
    dados = json.loads(caminho.read_text(encoding="utf-8"))
    assert avisos == []
    assert dados["avisos"] == []
    assert dados["dicionario"] is None
    assert dados["corpus"] is None


# ------------------------------------------------------------ aviso do dicionário
def test_registrar_etapa_grava_os_avisos_da_etapa_sem_devolver(
    tmp_path: Path,
) -> None:
    """RNF-06 As frases da etapa vão ao arquivo, e o console não as repete."""
    # Arrange
    preparada = _preparar(tmp_path)

    # Act
    caminho, avisos = _registrar(
        preparada, "chd", comparar=False,
        avisos_da_etapa=("menor grupo com 786 palavras",))

    # Assert
    dados = json.loads(caminho.read_text(encoding="utf-8"))
    assert dados["avisos"] == ["menor grupo com 786 palavras"]
    assert avisos == []


def test_avisos_dicionario_sem_manifesto_da_preparacao_avisa_que_nao_ha(
    tmp_path: Path,
) -> None:
    # Arrange: pasta preparada antiga, sem manifesto_prepare.json
    preparada = _preparar(tmp_path)
    dicionario = manifesto.descrever_dicionario(tmp_path / "dicionario", "pt")

    # Act
    avisos = manifesto.avisos_dicionario(preparada, dicionario)

    # Assert
    assert len(avisos) == 1
    assert manifesto.NOME_MANIFESTO_PREPARACAO in avisos[0]


def test_avisos_dicionario_com_o_mesmo_lexique_nao_avisa(tmp_path: Path) -> None:
    preparada = _preparar(tmp_path)
    _registrar(preparada, "prepare", comparar=False)

    caminho, avisos = _registrar(preparada, "chd")

    assert avisos == []
    assert json.loads(caminho.read_text(encoding="utf-8"))["avisos"] == []


def test_avisos_dicionario_com_lexique_trocado_avisa_e_nao_para_a_rodada(
    tmp_path: Path,
) -> None:
    # Arrange: a preparação usou o fixture, depois o dicionário em uso mudou
    preparada = _preparar(tmp_path)
    _registrar(preparada, "prepare", comparar=False)
    lexique = tmp_path / "dicionario" / "lexique_pt.txt"
    lexique.write_bytes(lexique.read_bytes() + b"novaforma\tnovalema\tnom\n")
    novo = manifesto.sha256_lexique_normalizado(lexique)

    # Act
    caminho, avisos = _registrar(preparada, "chd")

    # Assert
    assert len(avisos) == 1
    assert LEXIQUE_NORMALIZADO in avisos[0]
    assert novo in avisos[0]
    assert "lexique_pt.txt" in avisos[0]
    assert str(tmp_path) not in avisos[0]
    assert json.loads(caminho.read_text(encoding="utf-8"))["avisos"] == avisos


def test_registrar_etapa_que_nao_le_o_lexique_registra_o_da_preparacao(
    tmp_path: Path,
) -> None:
    """RNF-06: a CHD usa a matriz da preparação, não o dicionário em uso."""
    # Arrange: o dicionário muda depois da preparação
    preparada = _preparar(tmp_path)
    _registrar(preparada, "prepare", comparar=False)
    lexique = tmp_path / "dicionario" / "lexique_pt.txt"
    lexique.write_bytes(lexique.read_bytes() + b"novaforma\tnovalema\tnom\n")

    # Act
    caminho, avisos = _registrar(preparada, "chd", le_dicionario=False)

    # Assert
    dados = json.loads(caminho.read_text(encoding="utf-8"))
    assert avisos == []
    assert dados["avisos"] == []
    assert dados["dicionario"]["fonte"] == manifesto.FONTE_PREPARACAO == "preparação"
    assert dados["dicionario"]["lexique"]["sha256_normalizado"] == LEXIQUE_NORMALIZADO


def test_registrar_etapa_que_le_o_lexique_registra_o_em_uso(tmp_path: Path) -> None:
    # Arrange
    preparada = _preparar(tmp_path)
    _registrar(preparada, "prepare", comparar=False)
    lexique = tmp_path / "dicionario" / "lexique_pt.txt"
    lexique.write_bytes(lexique.read_bytes() + b"novaforma\tnovalema\tnom\n")
    novo = manifesto.sha256_lexique_normalizado(lexique)

    # Act
    caminho, _ = _registrar(preparada, "kwic")

    # Assert
    dados = json.loads(caminho.read_text(encoding="utf-8"))
    assert dados["dicionario"]["fonte"] == manifesto.FONTE_EM_USO == "em uso"
    assert dados["dicionario"]["lexique"]["sha256_normalizado"] == novo


def test_registrar_etapa_que_nao_le_o_lexique_sem_manifesto_da_preparacao(
    tmp_path: Path,
) -> None:
    preparada = _preparar(tmp_path)

    caminho, avisos = _registrar(preparada, "chd", le_dicionario=False)

    dados = json.loads(caminho.read_text(encoding="utf-8"))
    assert avisos == []
    assert dados["dicionario"] is None


def test_avisos_dicionario_com_mudanca_so_de_formato_nao_avisa(
    tmp_path: Path,
) -> None:
    """RNF-06: CRLF, linha vazia e ordem diferente não mudam o dicionário."""
    # Arrange
    preparada = _preparar(tmp_path)
    _registrar(preparada, "prepare", comparar=False)
    lexique = tmp_path / "dicionario" / "lexique_pt.txt"
    linhas = lexique.read_bytes().splitlines()
    lexique.write_bytes(b"\r\n\r\n".join(reversed(linhas)) + b"\r\n")

    # Act
    _, avisos = _registrar(preparada, "chd")

    # Assert
    assert avisos == []


def test_avisos_dicionario_com_lexique_sumido_avisa(tmp_path: Path) -> None:
    # Arrange
    preparada = _preparar(tmp_path)
    _registrar(preparada, "prepare", comparar=False)
    (tmp_path / "dicionario" / "lexique_pt.txt").unlink()

    # Act
    _, avisos = _registrar(preparada, "chd")

    # Assert
    assert len(avisos) == 1
    assert "não existe" in avisos[0]
    assert LEXIQUE_NORMALIZADO in avisos[0]


def test_avisos_dicionario_com_manifesto_da_preparacao_sem_hash_avisa(
    tmp_path: Path,
) -> None:
    # Arrange
    preparada = _preparar(tmp_path)
    (preparada / manifesto.NOME_MANIFESTO_PREPARACAO).write_text(
        json.dumps({"dicionario": None}), encoding="utf-8",
    )
    dicionario = manifesto.descrever_dicionario(tmp_path / "dicionario", "pt")

    # Act
    avisos = manifesto.avisos_dicionario(preparada, dicionario)

    # Assert
    assert len(avisos) == 1
    assert "não registra" in avisos[0]


def test_avisos_dicionario_com_manifesto_ilegivel_conta_como_ausente(
    tmp_path: Path,
) -> None:
    preparada = _preparar(tmp_path)
    (preparada / manifesto.NOME_MANIFESTO_PREPARACAO).write_text("{", encoding="utf-8")
    dicionario = manifesto.descrever_dicionario(tmp_path / "dicionario", "pt")

    avisos = manifesto.avisos_dicionario(preparada, dicionario)

    assert len(avisos) == 1
    assert manifesto.NOME_MANIFESTO_PREPARACAO in avisos[0]


def test_avisos_dicionario_cita_a_origem_conhecida(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Arrange: a preparação usou um dicionário de origem conhecida
    preparada = _preparar(tmp_path)
    monkeypatch.setattr(
        manifesto, "ORIGENS_LEXIQUE", {LEXIQUE_NORMALIZADO: "labiia_lex 1.20.1"},
    )
    _registrar(preparada, "prepare", comparar=False)
    lexique = tmp_path / "dicionario" / "lexique_pt.txt"
    lexique.write_bytes(lexique.read_bytes() + b"outra\toutra\tnom\n")

    # Act
    _, avisos = _registrar(preparada, "chd")

    # Assert
    assert "labiia_lex 1.20.1" in avisos[0]
    assert manifesto.ORIGEM_DESCONHECIDA in avisos[0]


def test_formatar_avisos_poe_o_marcador_que_o_run_all_repassa() -> None:
    linhas = manifesto.formatar_avisos(["um", "dois"])

    assert linhas == [">>> AVISO: um", ">>> AVISO: dois"]
    assert all(">>>" in linha for linha in linhas)


def test_o_aviso_nao_tem_travessao() -> None:
    mensagens = [
        manifesto.MSG_MANIFESTO_AUSENTE, manifesto.MSG_MANIFESTO_SEM_LEXIQUE,
        manifesto.MSG_LEXIQUE_SUMIU, manifesto.MSG_LEXIQUE_DIFERE,
    ]

    assert not any("—" in m for m in mensagens)


# ------------------------------------------- avisos do corpus mudado (D2)


def _info_preparada(corpus: Path) -> dict[str, object]:
    return {
        "corpus_dir": str(corpus),
        manifesto.CHAVE_HASHES_CORPUS: manifesto.hashes_do_corpus(corpus),
    }


def test_avisos_corpus_sem_mudanca_nao_avisa(tmp_path: Path) -> None:
    """RNF-07 corpus igual ao da preparação não gera aviso."""
    # Arrange
    (tmp_path / "a.txt").write_text("um", encoding="utf-8")
    info = _info_preparada(tmp_path)

    # Act / Assert
    assert manifesto.avisos_corpus(info) == []


def test_avisos_corpus_lista_alterados_novos_e_removidos_num_aviso(
    tmp_path: Path,
) -> None:
    """RNF-07 um aviso só, com os arquivos alterados, novos e removidos."""
    # Arrange
    for nome in ("a.txt", "b.txt"):
        (tmp_path / nome).write_text(nome, encoding="utf-8")
    info = _info_preparada(tmp_path)
    (tmp_path / "a.txt").write_text("mudou", encoding="utf-8")
    (tmp_path / "b.txt").unlink()
    (tmp_path / "c.txt").write_text("novo", encoding="utf-8")

    # Act
    avisos = manifesto.avisos_corpus(info)

    # Assert
    assert len(avisos) == 1
    assert "alterados: a.txt; novos: c.txt; removidos: b.txt" in avisos[0]


def test_avisos_corpus_da_preparacao_antiga_sem_hashes_nao_avisa(
    tmp_path: Path,
) -> None:
    """RNF-07 pasta preparada sem os hashes não gera aviso."""
    # Act / Assert
    assert manifesto.avisos_corpus({"corpus_dir": str(tmp_path)}) == []


# ---------------------------------------------- pseudonimização (RN-45)


def _corpus_com_nomes(pasta: Path) -> Path:
    """Corpus com nomes de pessoa, um .zip, metadata e um sufixo não lido."""
    pasta.mkdir(parents=True, exist_ok=True)
    for nome, conteudo in (
        ("Maria10.txt", "dez"), ("Maria2.txt", "dois"), ("lote.zip", "zip"),
        ("metadata.csv", "file;g\n"), ("notas.rtf", "rtf"),
    ):
        (pasta / nome).write_text(conteudo, encoding="utf-8")
    return pasta


def test_descrever_pasta_pseudonimizada_troca_o_nome_pelo_codigo(
    tmp_path: Path,
) -> None:
    """RN-45 O manifesto lista o corpus por código, com tamanho e hash."""
    # Arrange
    corpus = _corpus_com_nomes(tmp_path / "corpus")

    # Act
    descricao = manifesto.descrever_pasta(corpus, pseudonimizar=True)

    # Assert
    nomes = [arquivo["nome"] for arquivo in descricao["arquivos"]]
    assert nomes == ["E01", "E02", "E03", "O01", "O02"]
    # "lote" vem antes de "Maria", e Maria2 antes de Maria10
    assert descricao["arquivos"][1]["sha256"] == _sha256(b"dois")
    linhas = "".join(
        f"{a['sha256']}  {a['nome']}\n" for a in descricao["arquivos"]
    )
    assert descricao["sha256_agregado"] == _sha256(linhas.encode("utf-8"))
    assert descricao["pseudonimizar"] is True
    assert "Maria" not in json.dumps(descricao)


def test_descrever_pasta_sem_a_opcao_nao_ganha_a_chave(tmp_path: Path) -> None:
    """RN-45 Sem a opção, a descrição fica como antes."""
    # Arrange
    corpus = _corpus_com_nomes(tmp_path / "corpus")

    # Act
    descricao = manifesto.descrever_pasta(corpus)

    # Assert
    assert "pseudonimizar" not in descricao
    assert descricao["arquivos"][0]["nome"] == "Maria10.txt"


def test_hashes_do_corpus_pseudonimizado_usa_o_codigo(tmp_path: Path) -> None:
    """RN-45 O prepared.json guarda o hash de cada arquivo pelo código."""
    # Arrange
    corpus = _corpus_com_nomes(tmp_path / "corpus")

    # Act
    hashes = manifesto.hashes_do_corpus(corpus, pseudonimizar=True)

    # Assert
    assert set(hashes) == {"E01", "E02", "E03", "O01", "O02"}
    assert hashes["E03"] == _sha256(b"dez")


def test_avisos_corpus_pseudonimizado_cita_codigos(tmp_path: Path) -> None:
    """RN-45 O aviso de corpus mudado compara e cita pelo código."""
    # Arrange
    corpus = _corpus_com_nomes(tmp_path / "corpus")
    info = {
        "corpus_dir": str(corpus),
        "pseudonimizar": True,
        manifesto.CHAVE_HASHES_CORPUS: manifesto.hashes_do_corpus(
            corpus, pseudonimizar=True,
        ),
    }
    (corpus / "Maria2.txt").write_text("mudou", encoding="utf-8")

    # Act
    avisos = manifesto.avisos_corpus(info)

    # Assert
    assert len(avisos) == 1
    assert "alterados: E02" in avisos[0]
    assert "Maria" not in avisos[0]


def test_avisos_corpus_pseudonimizado_com_arquivo_novo_no_meio_avisa(
    tmp_path: Path,
) -> None:
    """RN-45 Arquivo novo desloca os códigos e o aviso diz que mudou."""
    # Arrange
    corpus = _corpus_com_nomes(tmp_path / "corpus")
    info = {
        "corpus_dir": str(corpus),
        "pseudonimizar": True,
        manifesto.CHAVE_HASHES_CORPUS: manifesto.hashes_do_corpus(
            corpus, pseudonimizar=True,
        ),
    }
    (corpus / "Maria5.txt").write_text("cinco", encoding="utf-8")

    # Act
    avisos = manifesto.avisos_corpus(info)

    # Assert
    assert len(avisos) == 1
    # Maria5 entra entre Maria2 (E02) e Maria10, que passa de E03 a E04
    assert "alterados: E03; novos: E04" in avisos[0]


def test_parametros_efetivos_tira_a_chave_e_a_opcao_desligada() -> None:
    """RN-45 A opção desligada não muda os parâmetros, e a chave nunca entra."""
    # Act
    desligada = manifesto.parametros_efetivos(
        {"k": 4, "pseudonimizar": False, "chave": None},
    )
    ligada = manifesto.parametros_efetivos(
        {"k": 4, "pseudonimizar": True, "chave": "/guarda/chave.csv"},
    )

    # Assert
    assert desligada == {"k": 4}
    assert ligada == {"k": 4, "pseudonimizar": True}


def test_registrar_etapa_pseudonimizada_lista_o_corpus_por_codigo(
    tmp_path: Path,
) -> None:
    """RN-45 O manifesto da etapa segue o prepared.json da preparação."""
    # Arrange
    preparada = _preparar(tmp_path)
    info = json.loads((preparada / "prepared.json").read_text(encoding="utf-8"))
    info["pseudonimizar"] = True
    (preparada / "prepared.json").write_text(json.dumps(info), encoding="utf-8")

    # Act
    caminho, _ = _registrar(preparada, "chd", comparar=False)

    # Assert
    texto = caminho.read_text(encoding="utf-8")
    assert json.loads(texto)["corpus"]["arquivos"][0]["nome"] == "E01"
    assert "corpus_ordem_a" not in texto


def test_registrar_rodada_pseudonimizada_lista_o_corpus_por_codigo(
    tmp_path: Path,
) -> None:
    """RN-45 O manifesto da raiz segue a opção do run_all, sem o caminho da chave."""
    # Arrange
    corpus = _corpus_com_nomes(tmp_path / "corpus")
    saida = tmp_path / "saida"
    saida.mkdir()
    argumentos = {
        "corpus": str(corpus), "out": str(saida), "pseudonimizar": True,
        "chave": str(tmp_path / "guarda" / "chave_secreta.csv"),
    }

    # Act
    caminho = manifesto.registrar_rodada(argumentos, saida, [], agora=AGORA)

    # Assert
    texto = caminho.read_text(encoding="utf-8")
    dados = json.loads(texto)
    assert dados["parametros"] == {"pseudonimizar": True}
    assert dados["corpus"]["arquivos"][0]["nome"] == "E01"
    assert "Maria" not in texto
    assert "chave_secreta" not in texto


def _info_pseudonimizada(corpus: Path) -> dict[str, object]:
    return {
        "corpus_dir": str(corpus),
        "pseudonimizar": True,
        manifesto.CHAVE_HASHES_CORPUS: manifesto.hashes_do_corpus(
            corpus, pseudonimizar=True,
        ),
    }


@pytest.mark.parametrize(
    "mudanca", ["novo", "removido", "trocado"],
)
def test_conferir_codigos_para_quando_os_codigos_se_deslocam(
    tmp_path: Path, mudanca: str,
) -> None:
    """RN-45 RNF-08 Arquivo novo, removido ou trocado desloca os códigos e para."""
    # Arrange
    corpus = _corpus_com_nomes(tmp_path / "corpus")
    info = _info_pseudonimizada(corpus)
    # trocado: Maria1 entra antes de Maria2, que passa de E02 a E03, e Maria10
    # sai, então o número de códigos não muda
    if mudanca in ("novo", "trocado"):
        (corpus / "Maria1.txt").write_text("um", encoding="utf-8")
    if mudanca in ("removido", "trocado"):
        (corpus / "Maria10.txt").unlink()

    # Act / Assert
    with pytest.raises(PseudonimizacaoError, match="Refaça a preparação") as erro:
        manifesto.conferir_codigos_do_corpus(info)
    assert "Maria" not in str(erro.value)


def test_conferir_codigos_aceita_arquivo_so_alterado(tmp_path: Path) -> None:
    """RN-45 Mesmo conjunto de arquivos mantém os códigos e só avisa."""
    # Arrange
    corpus = _corpus_com_nomes(tmp_path / "corpus")
    info = _info_pseudonimizada(corpus)
    (corpus / "Maria2.txt").write_text("mudou", encoding="utf-8")

    # Act
    manifesto.conferir_codigos_do_corpus(info)

    # Assert
    assert len(manifesto.avisos_corpus(info)) == 1


@pytest.mark.parametrize(
    "registro",
    [{"pseudonimizar": False}, {}],
    ids=["desligada", "sem-a-chave"],
)
def test_conferir_codigos_sem_a_opcao_nao_para(
    tmp_path: Path, registro: dict[str, bool],
) -> None:
    """RN-45 Sem a opção, arquivo novo continua só com o aviso."""
    # Arrange
    corpus = _corpus_com_nomes(tmp_path / "corpus")
    info = {
        "corpus_dir": str(corpus), **registro,
        manifesto.CHAVE_HASHES_CORPUS: manifesto.hashes_do_corpus(corpus),
    }
    (corpus / "Maria5.txt").write_text("cinco", encoding="utf-8")

    # Act / Assert
    manifesto.conferir_codigos_do_corpus(info)
