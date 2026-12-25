# Requisitos: RNF-06, RN-43
"""Testes do situacao_etapas.py: que etapa da pasta é da preparação atual."""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from labiialex_pipeline import explorador, manifesto, situacao_etapas
from labiialex_pipeline.situacao_etapas import (
    ATUAL,
    DESATUALIZADA,
    INCOMPLETA,
    MOTIVO_ANTES_DA_DEPENDENCIA,
    MOTIVO_ANTES_DA_PREPARACAO,
    MOTIVO_DEPENDENCIA_FORA,
    MOTIVO_MANIFESTO_ILEGIVEL,
    MOTIVO_SEM_MANIFESTO,
    MOTIVO_SEM_MANIFESTO_DA_PREPARACAO,
    SEM_CONFERENCIA,
    SituacaoEtapa,
    descrever,
    procurar,
    situar_etapas,
)

PREPARACAO = "2026-12-24T10:00:00-03:00"
ANTES = "2026-12-24T09:59:59-03:00"
DEPOIS = "2026-12-24T10:05:00-03:00"
MAIS_TARDE = "2026-12-24T10:10:00-03:00"


def _gravar_manifesto(
    pasta: Path, etapa: str, data: object, variante: str | None = None,
    **parametros: object,
) -> Path:
    """Grava um manifesto só com o que a conferência lê."""
    caminho = pasta / manifesto.caminho_relativo_manifesto(etapa, variante)
    caminho.parent.mkdir(parents=True, exist_ok=True)
    caminho.write_text(
        json.dumps({"etapa": etapa, "data": data, "parametros": parametros}),
        encoding="utf-8")
    return caminho


@pytest.fixture
def pasta(tmp_path: Path) -> Path:
    """Pasta só com a preparação."""
    _gravar_manifesto(tmp_path, "prepare", PREPARACAO)
    return tmp_path


def _situacao(
    pasta: Path, etapa: str, variante: str | None = None,
) -> tuple[str, str | None]:
    achada = procurar(situar_etapas(pasta), etapa, variante)
    assert achada is not None
    return achada.situacao, achada.motivo


def test_situar_folder_with_only_the_preparation_is_empty(pasta: Path) -> None:
    assert situar_etapas(pasta) == []


def test_situar_missing_folder_is_empty(tmp_path: Path) -> None:
    assert situar_etapas(tmp_path / "nao_existe") == []


def test_situar_step_after_the_preparation_is_current(pasta: Path) -> None:
    # Arrange
    _gravar_manifesto(pasta, "simi", DEPOIS)

    # Act
    situacoes = situar_etapas(pasta)

    # Assert
    assert situacoes == [SituacaoEtapa(
        etapa="simi", variante=None, situacao=ATUAL, motivo=None,
        depende_de=None, data=DEPOIS)]


def test_situar_same_second_as_the_preparation_is_current(pasta: Path) -> None:
    _gravar_manifesto(pasta, "chd", PREPARACAO)
    assert _situacao(pasta, "chd") == (ATUAL, None)


def test_situar_step_before_the_preparation_is_outdated(pasta: Path) -> None:
    _gravar_manifesto(pasta, "chd", ANTES)
    assert _situacao(pasta, "chd") == (DESATUALIZADA, MOTIVO_ANTES_DA_PREPARACAO)


def test_situar_compares_instants_and_not_text(pasta: Path) -> None:
    """13:30 em UTC é 10:30 em Brasília, depois da preparação das 10:00."""
    _gravar_manifesto(pasta, "chd", "2026-12-24T13:30:00+00:00")
    _gravar_manifesto(pasta, "lda", "2026-12-24T12:30:00+00:00")
    assert _situacao(pasta, "chd")[0] == ATUAL
    assert _situacao(pasta, "lda")[0] == DESATUALIZADA


def test_situar_files_without_manifest_are_incomplete(pasta: Path) -> None:
    (pasta / "emotions").mkdir()
    (pasta / "emotions" / "emotions.json").write_text("{}", encoding="utf-8")
    assert _situacao(pasta, "emotions") == (INCOMPLETA, MOTIVO_SEM_MANIFESTO)


def test_situar_empty_folder_of_a_step_is_not_listed(pasta: Path) -> None:
    """A pasta lda/ vazia é o que sobra do Ctrl+C no começo da etapa."""
    (pasta / "lda").mkdir()
    (pasta / "lda" / ".DS_Store").write_bytes(b"x")
    assert situar_etapas(pasta) == []


@pytest.mark.parametrize("data", [None, "ontem", 3])
def test_situar_manifest_without_date_is_incomplete(
    pasta: Path, data: object,
) -> None:
    _gravar_manifesto(pasta, "labbe", data)
    assert _situacao(pasta, "labbe") == (INCOMPLETA, MOTIVO_MANIFESTO_ILEGIVEL)


@pytest.mark.parametrize("preparacao", ["ausente", "sem_data"])
def test_situar_without_preparation_manifest_does_not_check(
    tmp_path: Path, preparacao: str,
) -> None:
    # Arrange
    if preparacao == "sem_data":
        _gravar_manifesto(tmp_path, "prepare", None)
    else:   # versão que não gravava o manifesto nem o hash do corpus
        (tmp_path / "prepared.json").write_text("{}", encoding="utf-8")
    _gravar_manifesto(tmp_path, "chd", ANTES)
    (tmp_path / "kwic").mkdir()
    (tmp_path / "kwic" / "kwic_sonda.csv").write_text("a\n", encoding="utf-8")

    # Act and assert
    esperado = (SEM_CONFERENCIA, MOTIVO_SEM_MANIFESTO_DA_PREPARACAO)
    assert _situacao(tmp_path, "chd") == esperado
    assert _situacao(tmp_path, "kwic", "sonda") == esperado


# ------------------------------------------------------------- dependências


@pytest.mark.parametrize(("etapa", "variante", "depende_de"), [
    ("afc_spec", None, "chd"),
    ("extras", "heatmap", "chd"),
    ("extras", "nuvem_classes", "chd"),
    ("extras", "corpus_colorido", "chd"),
    ("extras", "resumo", "chd"),
    ("extras", "mapa_topicos", "lda"),
])
def test_situar_step_before_its_dependency_is_outdated(
    pasta: Path, etapa: str, variante: str | None, depende_de: str,
) -> None:
    # Arrange
    _gravar_manifesto(pasta, etapa, DEPOIS, variante)
    _gravar_manifesto(pasta, depende_de, MAIS_TARDE)

    # Act
    achada = procurar(situar_etapas(pasta), etapa, variante)

    # Assert
    assert achada is not None
    assert achada.depende_de == depende_de
    assert (achada.situacao, achada.motivo) == (
        DESATUALIZADA, MOTIVO_ANTES_DA_DEPENDENCIA)


def test_situar_step_in_the_same_second_of_its_dependency_is_current(
    pasta: Path,
) -> None:
    _gravar_manifesto(pasta, "chd", DEPOIS)
    _gravar_manifesto(pasta, "afc_spec", DEPOIS)
    assert _situacao(pasta, "afc_spec") == (ATUAL, None)


@pytest.mark.parametrize("data_da_chd", [ANTES, None])
def test_situar_step_from_a_dependency_that_is_out_is_outdated(
    pasta: Path, data_da_chd: str | None,
) -> None:
    """A CHD falhou na rodada nova, e a AFC partiu da CHD antiga."""
    if data_da_chd is not None:
        _gravar_manifesto(pasta, "chd", data_da_chd)
    _gravar_manifesto(pasta, "afc_spec", DEPOIS)
    assert _situacao(pasta, "afc_spec") == (DESATUALIZADA, MOTIVO_DEPENDENCIA_FORA)


def test_situar_keyness_depends_on_the_chd_only_for_a_class(pasta: Path) -> None:
    # Arrange
    _gravar_manifesto(pasta, "chd", MAIS_TARDE)
    _gravar_manifesto(pasta, "extras", DEPOIS, "keyness_classe_1", classe=1)
    _gravar_manifesto(pasta, "extras", DEPOIS, "keyness_tema_dor", classe=None)

    # Act and assert
    assert _situacao(pasta, "extras", "keyness_classe_1") == (
        DESATUALIZADA, MOTIVO_ANTES_DA_DEPENDENCIA)
    assert _situacao(pasta, "extras", "keyness_tema_dor") == (ATUAL, None)


def _gravar_explorador(pasta: Path, *omitidos: str, data: str = DEPOIS) -> None:
    """Grava o HTML do explorador pelo próprio módulo, com painéis omitidos."""
    dados = {painel: None if painel in omitidos else {}
             for painel in ("similitude", "chd", "lda")}
    _gravar_manifesto(pasta, "explorador", data)
    (pasta / "explorador" / "explorador.html").write_text(
        explorador.montar_html({**dados, "avisos": [], "fontes": {}}),
        encoding="utf-8")


@pytest.mark.parametrize("refeita", ["simi", "chd", "lda"])
def test_situar_explorer_before_one_of_its_steps_is_outdated(
    pasta: Path, refeita: str,
) -> None:
    """R1-07 O HTML mostra as classes da CHD de antes."""
    # Arrange
    _gravar_explorador(pasta)
    for etapa in ("simi", "chd", "lda"):
        _gravar_manifesto(pasta, etapa, MAIS_TARDE if etapa == refeita else DEPOIS)

    # Act
    achada = procurar(situar_etapas(pasta), "explorador")

    # Assert
    assert achada is not None
    assert (achada.situacao, achada.motivo, achada.depende_de) == (
        DESATUALIZADA, MOTIVO_ANTES_DA_DEPENDENCIA, refeita)


def test_situar_explorer_depends_only_on_the_steps_in_the_folder(
    pasta: Path,
) -> None:
    _gravar_explorador(pasta, "similitude", "chd")
    _gravar_manifesto(pasta, "lda", DEPOIS)
    achada = procurar(situar_etapas(pasta), "explorador")
    assert achada is not None
    assert (achada.situacao, achada.depende_de) == (ATUAL, "lda")


@pytest.mark.parametrize(("omitidos", "data_da_lda", "esperado"), [
    (("lda",), ANTES, (ATUAL, None)),    # o explorador já a deixou de fora
    ((), ANTES, (DESATUALIZADA, MOTIVO_DEPENDENCIA_FORA)),
    (("lda",), MAIS_TARDE, (DESATUALIZADA, MOTIVO_ANTES_DA_DEPENDENCIA)),
])
def test_situar_explorer_with_an_omitted_panel(
    pasta: Path, omitidos: tuple[str, ...], data_da_lda: str,
    esperado: tuple[str, str | None],
) -> None:
    _gravar_manifesto(pasta, "chd", DEPOIS)
    _gravar_manifesto(pasta, "lda", data_da_lda)
    _gravar_explorador(pasta, "similitude", *omitidos)
    assert _situacao(pasta, "explorador") == esperado


@pytest.mark.parametrize(("rand", "esperado"), [
    (0.4, (DESATUALIZADA, MOTIVO_ANTES_DA_DEPENDENCIA)), (None, (ATUAL, None)),
])
def test_situar_embeddings_depends_on_the_chd_only_when_it_was_used(
    pasta: Path, rand: float | None, esperado: tuple[str, str | None],
) -> None:
    _gravar_manifesto(pasta, "embeddings", DEPOIS)
    (pasta / "embeddings" / "topicos_embeddings.json").write_text(
        json.dumps({"rand_ajustado_chd": rand}), encoding="utf-8")
    _gravar_manifesto(pasta, "chd", MAIS_TARDE)
    assert _situacao(pasta, "embeddings") == esperado


# ---------------------------------------------------------------- variantes


def test_situar_kwic_by_query(pasta: Path) -> None:
    # Arrange: uma consulta de antes, uma de agora e uma sem manifesto
    for variante in ("dor_lemma", "escola_lemma", "horta_lemma"):
        (pasta / "kwic").mkdir(exist_ok=True)
        # o CSV e a figura da mesma busca contam como uma variante só
        for final in ("csv", "png"):
            (pasta / "kwic" / f"kwic_{variante}.{final}").write_text(
                "a\n", encoding="utf-8")
    _gravar_manifesto(pasta, "kwic", ANTES, "dor_lemma")
    _gravar_manifesto(pasta, "kwic", DEPOIS, "escola_lemma")

    # Act
    situacoes = {s.variante: s.situacao for s in situar_etapas(pasta)}

    # Assert
    assert situacoes == {"dor_lemma": DESATUALIZADA, "escola_lemma": ATUAL,
                         "horta_lemma": INCOMPLETA}


@pytest.mark.parametrize(("arquivo", "variante"), [
    ("wordcloud.png", "wordcloud"),
    ("heatmap_forms_classes.png", "heatmap"),
    ("bigramas.csv", "ngrams_n2"),
    ("trigramas.csv", "ngrams_n3"),
    ("4-gramas.csv", "ngrams_n4"),
    ("bigramas.png", "ngrams_n2"),
    ("trigramas.png", "ngrams_n3"),
    ("4-gramas.png", "ngrams_n4"),
    ("yake_keyphrases.png", "yake"),
    ("conceitos_rede.png", "conceitos"),
    ("wordtree_dor_both.png", "wordtree_dor_both"),
    ("yake_keyphrases.csv", "yake"),
    ("nuvem_classe_3.png", "nuvem_classes"),
    ("mapa_topicos_frases.csv", "mapa_topicos"),
    ("mapa_tematico_nos.csv", "mapa_tematico"),
    ("conceitos.gexf", "conceitos"),
    ("keyness_classe_1.csv", "keyness_classe_1"),
    ("wordtree_dor_right.txt", "wordtree_dor_right"),
    ("ngram_net_n2_pmi.png", "ngram_net_n2_pmi"),
])
def test_situar_extras_file_without_manifest_names_the_variant(
    pasta: Path, arquivo: str, variante: str,
) -> None:
    (pasta / "extras").mkdir()
    (pasta / "extras" / arquivo).write_bytes(b"x")
    assert [(s.variante, s.situacao) for s in situar_etapas(pasta)] == [
        (variante, INCOMPLETA)]


def test_situar_ignores_a_file_that_no_step_writes(pasta: Path) -> None:
    (pasta / "extras").mkdir()
    (pasta / "extras" / "minhas_notas.csv").write_text("a\n", encoding="utf-8")
    assert situar_etapas(pasta) == []


def test_situar_yake_file_belongs_to_the_manifest_of_any_n(pasta: Path) -> None:
    (pasta / "extras").mkdir()
    (pasta / "extras" / "yake_keyphrases.csv").write_text("a\n", encoding="utf-8")
    _gravar_manifesto(pasta, "extras", DEPOIS, "yake_n2")
    assert [(s.variante, s.situacao) for s in situar_etapas(pasta)] == [
        ("yake_n2", ATUAL)]


def test_every_step_of_the_manifest_has_a_script() -> None:
    assert set(situacao_etapas.SCRIPT_DA_ETAPA) == set(manifesto.PASTA_DA_ETAPA)
    raiz = Path(__file__).resolve().parents[1]
    assert all((raiz / nome).is_file()
               for nome in situacao_etapas.SCRIPT_DA_ETAPA.values())


# --------------------------------------------------------------- frase e disco


def test_descrever_names_the_scripts_to_run_again() -> None:
    fora = SituacaoEtapa("afc_spec", None, DESATUALIZADA, MOTIVO_DEPENDENCIA_FORA,
                         "chd", ANTES)
    frase = descrever(fora)
    assert "Rode o run_chd.py e depois o run_afc_spec.py." in frase


def test_descrever_has_a_sentence_for_every_reason_and_none_for_current() -> None:
    motivos = [valor for nome, valor in vars(situacao_etapas).items()
               if nome.startswith("MOTIVO_")]
    for motivo in motivos:
        frase = descrever(SituacaoEtapa("chd", None, INCOMPLETA, motivo, "lda", None))
        assert frase and "{" not in frase and "<" not in frase
    assert descrever(SituacaoEtapa("chd", None, ATUAL, None, None, DEPOIS)) == ""


def _datar(caminho: Path, segundos: float) -> None:
    os.utime(caminho, (segundos, segundos))


@pytest.mark.parametrize(("do_arquivo", "do_manifesto", "esperado"), [
    (-60.0, 1.0, True),       # sobrou da rodada anterior
    (60.0, 1.0, False),       # gravado depois da preparação
    (5000.0, 9000.0, False),  # pasta copiada: a hora do disco é a da cópia
    (-3000.0, -3600.0, False),  # zip aberto em outro fuso: tudo uma hora antes
])
def test_e_mais_antigo_que_a_preparacao_needs_both_dates(
    pasta: Path, do_arquivo: float, do_manifesto: float, esperado: bool,
) -> None:
    # Arrange: segundos contados da data escrita no manifesto
    preparacao = situacao_etapas.data_da_preparacao(pasta)
    assert preparacao is not None
    arquivo = pasta / "simi_palavra_dor.json"
    arquivo.write_bytes(b"x")
    _datar(arquivo, preparacao.timestamp() + do_arquivo)
    _datar(pasta / "manifesto_prepare.json", preparacao.timestamp() + do_manifesto)

    # Act and assert
    assert situacao_etapas.e_mais_antigo_que_a_preparacao(arquivo, pasta) is esperado


def test_e_mais_antigo_que_a_preparacao_without_manifest_or_file_is_false(
    tmp_path: Path, pasta: Path,
) -> None:
    assert not situacao_etapas.e_mais_antigo_que_a_preparacao(pasta / "nada.png", pasta)
    outra = tmp_path / "outra"
    outra.mkdir()
    (outra / "a.png").write_bytes(b"x")
    assert not situacao_etapas.e_mais_antigo_que_a_preparacao(outra / "a.png", outra)


def test_e_de_preparacao_anterior_finds_the_missing_variable_in_a_copied_folder(
    pasta: Path,
) -> None:
    """R1-02 Na pasta copiada, a data do arquivo é a da cópia."""
    # Arrange
    (pasta / "uce_meta.csv").write_text(
        "uce_id;uci_id;turno;n_tokens;n_active\n", encoding="utf-8")
    (pasta / "emotions").mkdir()
    sobra = pasta / "emotions" / "emotions_by_tema.png"
    atual = pasta / "emotions" / "emotions_by_turno.png"
    for caminho in (sobra, atual):
        caminho.write_bytes(b"x")

    # Act and assert
    assert situacao_etapas.e_de_preparacao_anterior(sobra, pasta)
    assert not situacao_etapas.e_de_preparacao_anterior(atual, pasta)


@pytest.mark.parametrize(("relativo", "esperado"), [
    ("emotions/emotions_by_turno.png", True),    # a variável continua no estudo
    ("chd/dendrogram.png", True),                # arquivo que não é de variável
    ("report.html", True),
    ("dtm.csv", False),    # a preparação grava os arquivos antes do manifesto
    ("uce_meta.csv", False),
])
def test_e_de_preparacao_anterior_with_a_file_older_than_the_preparation(
    pasta: Path, relativo: str, esperado: bool,
) -> None:
    """R2-01 A data só acrescenta exclusão, e não vale para a preparação."""
    # Arrange
    (pasta / "uce_meta.csv").write_text(
        "uce_id;uci_id;turno;n_tokens;n_active\n", encoding="utf-8")
    arquivo = pasta / relativo
    arquivo.parent.mkdir(exist_ok=True)
    if not arquivo.exists():
        arquivo.write_bytes(b"x")
    _datar(arquivo, 0.0)

    # Act and assert
    assert situacao_etapas.e_de_preparacao_anterior(arquivo, pasta) is esperado
