"""Testes de caracterização dos leitores de corpus (readers.py).

Os arquivos são gerados no próprio teste: .docx pelo python-docx, .odt pelo
odfpy, .xlsx pelo pandas com openpyxl e .pdf escrito à mão, com uma página e
fonte Helvetica. Os leitores opcionais são pulados quando o pacote falta. O CI
instala os três.

Os casos marcados com ``xfail`` estrito descrevem o comportamento desejado para
os defeitos achados em 16/10/2026. A correção remove a marca.
"""

from __future__ import annotations

import codecs
import random
import zipfile
from pathlib import Path

import pytest

from labiialex_pipeline import pseudonimos, readers
from labiialex_pipeline.errors import CorpusImportError



def _write(path: Path, content: str | bytes, encoding: str = "utf-8") -> Path:
    """Grava texto ou bytes e devolve o caminho."""
    if isinstance(content, bytes):
        path.write_bytes(content)
    else:
        path.write_text(content, encoding=encoding)
    return path


def _pdf_bytes(text: str) -> bytes:
    """PDF de uma página com ``text`` em Helvetica (WinAnsiEncoding)."""
    literal = text.encode("cp1252").replace(b"\\", b"\\\\")
    literal = literal.replace(b"(", b"\\(").replace(b")", b"\\)")
    stream = b"BT /F1 12 Tf 10 50 Td (" + literal + b") Tj ET"
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 300 100] /Contents 4 0 R "
        b"/Resources << /Font << /F1 5 0 R >> >> >>",
        b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica "
        b"/Encoding /WinAnsiEncoding >>",
    ]
    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for number, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out += b"%d 0 obj\n" % number + body + b"\nendobj\n"
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1)
    for offset in offsets:
        out += b"%010d 00000 n \n" % offset
    out += b"trailer\n<< /Size %d /Root 1 0 R >>\n" % (len(objects) + 1)
    out += b"startxref\n%d\n%%%%EOF\n" % xref
    return bytes(out)


# ----------------------------------------------------- limpeza da transcrição


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Foi bom (risos) e [inaudível] ok.", "Foi bom e ok."),
        ("Entrevistadora 2 perguntou inaudível", " perguntou "),
        ("um\t\t dois", "um dois"),
        ("Dei o remédio (dipirona) hoje.", "Dei o remédio hoje."),
        ("a participante disse e as participantes riram",
         "a disse e as participantes riram"),
        ("texto (aberto e [misto) fim", "texto fim"),
    ],
    ids=["anotacoes", "rotulo-residual", "espacos", "parentese-de-conteudo",
         "palavra-participante", "parenteses-misturados"],
)
def test_clean_transcription_artifacts_removes_annotations(
    text: str, expected: str
) -> None:
    # Act / Assert: parêntese de conteúdo e "participante" somem por escolha
    assert readers.clean_transcription_artifacts(text) == expected


def test_limpar_anotacoes_counts_what_it_removes() -> None:
    """RN-30 A limpeza conta os trechos e as palavras que tira da fala."""
    # Arrange
    text = "Fui participante 2 do grupo. O remédio (ficou na casa) acabou. Inaudível."

    # Act
    limpo, contagem = readers.limpar_anotacoes(text)

    # Assert
    assert limpo == readers.clean_transcription_artifacts(text)
    assert contagem == {
        "trechos_entre_parenteses": 1, "palavras_entre_parenteses": 3,
        "marcas_de_transcricao": 1, "rotulos_no_texto": 1,
    }


# ------------------------------------------------------------------- turnos


def test_split_turns_by_speaker_label() -> None:
    # Arrange
    text = (
        "Abertura\nModerador: Como foi?\nParticipante 1: Foi bom.\n"
        "continua\nMãe: ok"
    )

    # Act
    turns = readers.split_turns(text)

    # Assert
    assert turns == [
        (None, "Abertura"),
        ("Moderador", "Como foi?"),
        ("Participante 1", "Foi bom.\ncontinua"),
        ("Mãe", "ok"),
    ]


@pytest.mark.parametrize(
    "line",
    [
        "00:01:02 Moderador: oi",
        "Mãe-2: oi",
        "Moderador:sem espaço",
        "Um rótulo comprido demais para ser falante: oi",
        "sem rótulo nenhum",
    ],
    ids=["timestamp", "hifen", "sem-espaco", "longo", "texto"],
)
def test_split_turns_ignores_non_labels(line: str) -> None:
    # Act / Assert
    assert readers.split_turns(line) == [(None, line)]


@pytest.mark.parametrize(
    ("line", "patterns", "expected"),
    [
        ("Pesquisadora Ana: oi", ("pesquisador",), [("Pesquisadora Ana", "oi")]),
        ("Pesquisadora Ana: oi", None, [(None, "Pesquisadora Ana: oi")]),
        ("Mãe de G2: oi", None, [("Mãe de G2", "oi")]),
        ("Ela me disse: come tudo.", ("moderador",),
         [(None, "Ela me disse: come tudo.")]),
        ("Dr.: oi", None, [("Dr.", "oi")]),
    ],
    ids=["varias-palavras-a-descartar", "varias-palavras-sem-padrao", "com-numero",
         "fala-relatada", "uma-palavra"],
)
def test_split_turns_label_needs_one_word_number_or_pattern(
    line: str, patterns: tuple[str, ...] | None,
    expected: list[tuple[str | None, str]],
) -> None:
    # Act / Assert
    assert readers.split_turns(line, patterns) == expected


def test_filter_speaker_turns_reads_the_label_alone_on_the_line() -> None:
    """RN-30 O rótulo sozinho na linha abre turno, como o seguido de fala."""
    # Arrange
    text = "Moderador:\nComo foi?\nMãe 1:\nFoi bom.\nPesquisadora Ana:\nE depois?"

    # Act
    result = readers.filter_speaker_turns(text, readers.DEFAULT_DROP_SPEAKERS)

    # Assert
    assert result == ("\nFoi bom.", 2)


@pytest.mark.parametrize(
    "line",
    [
        "Moderador:sem espaço", "[00:01:02] Moderador: oi", "\u2013 Moderador: oi",
        "Moderador (Ana): oi", "Moderadora 2\toi", "MODERADOR", "Moderador - oi",
    ],
    ids=["sem-espaco", "horario", "traco", "parenteses", "tabulacao", "sozinho",
         "hifen"],
)
def test_filtrar_turnos_counts_labels_in_an_unknown_format(line: str) -> None:
    """RN-30 A linha com cara de rótulo da lista que ficou no texto é contada."""
    # Act
    filtro = readers.filtrar_turnos(
        f"Mãe: Foi bom.\n{line}\nOutra linha.", readers.DEFAULT_DROP_SPEAKERS)

    # Assert
    assert filtro.retirados == 0
    assert filtro.rotulos_que_ficaram == 1


def test_filtrar_turnos_does_not_count_plain_speech_as_a_label() -> None:
    # Arrange
    text = ("Mãe: O moderador chegou.\nPesquisador veio aqui em casa.\n"
            "Moderador, eu acho que sim: foi bom.")

    # Act
    filtro = readers.filtrar_turnos(text, readers.DEFAULT_DROP_SPEAKERS)

    # Assert
    assert (filtro.retirados, filtro.rotulos_que_ficaram) == (0, 0)


@pytest.mark.parametrize(
    ("line", "expected"),
    [
        ("Mãe do paciente: Foi bom.", 1), ("Mãe (Ana): Foi bom.", 1),
        ("Participante três: Foi bom.", 1), ("[00:02] Pai: Foi bom.", 1),
        ("Mãe do paciente:", 1), ("Avó materna: Foi bom.", 1),
        ("P1 - Foi bom.", 1), ("P1 \u2013 Foi bom.", 1),
        ("Ela me disse: come tudo.", 1), ("moderadora do grupo:", 1),
        ("Moderador:sem espaço", 0), ("Chegou às 10:30 e saiu.", 0),
        ("Foi bom.", 0),
    ],
    ids=["ao-lado", "parenteses", "numero-por-extenso", "horario", "sozinho",
         "minuscula", "hifen", "meia-risca", "fala-relatada",
         "lista-em-minuscula", "outro-rotulo-da-lista", "hora", "sem-rotulo"],
)
def test_filtrar_turnos_counts_other_labels_that_left_with_a_dropped_turn(
    line: str, expected: int,
) -> None:
    """RN-30 O participante com rótulo não reconhecido sai com o moderador."""
    # Act
    filtro = readers.filtrar_turnos(
        f"Moderador: Como foi?\n{line}\nMãe: Ótimo.", readers.DEFAULT_DROP_SPEAKERS)

    # Assert
    assert filtro.texto == "Ótimo."
    assert filtro.rotulos_que_sairam == expected


def _filtrar(text: str) -> readers.FiltroDeTurnos:
    """Filtro de turnos com a lista padrão."""
    return readers.filtrar_turnos(text, readers.DEFAULT_DROP_SPEAKERS)


@pytest.mark.parametrize("label", [
    "Moderador", "MODERADORA 2", "Pesquisadora Ana",
    "Coordenadora da Silva", "Moderador 3 Ana",
])
@pytest.mark.parametrize("gap", ["\n", " "], ids=["sozinho", "com-fala"])
def test_clear_listed_label_opens_a_dropped_turn(label: str, gap: str) -> None:
    """RN-47 Tabela, linha 1: falante da lista com rótulo claro."""
    # Act
    filtro = _filtrar(f"Foi bom.\n{label}:{gap}Como foi?\nMãe: Melhorou.")

    # Assert
    assert (filtro.texto, filtro.retirados) == ("Foi bom.\nMelhorou.", 1)
    assert filtro.rotulos_em_duvida == filtro.rotulos_que_ficaram == 0


@pytest.mark.parametrize("line", [
    "coordenadora do setor me falou:", "Coordenadora do setor me falou:",
    "COORDENADORA DO SETOR FALOU:", "Moderador da:",
])
def test_listed_word_in_a_sentence_alone_stays(line: str) -> None:
    """RN-47 Tabela, linha 2: a frase que termina em dois-pontos fica (G2)."""
    # Arrange
    text = f"Mãe: Cheguei e a\n{line}\nnão pode entrar.\nEu chorei."

    # Act
    filtro = _filtrar(text)

    # Assert
    assert filtro.texto == text.removeprefix("Mãe: ")
    assert (filtro.retirados, filtro.rotulos_que_ficaram) == (0, 1)
    assert filtro.linhas_curtas_que_ficaram == 0


def test_listed_word_in_a_sentence_leaves_with_a_turn_with_speech_beside() -> None:
    """RN-47 Tabela, linha 2: no turno com a fala ao lado, a linha sai com ele."""
    # Act
    filtro = _filtrar("Moderador: E a\ncoordenadora do setor:\nfoi bem?\nMãe: Foi.")

    # Assert
    assert (filtro.texto, filtro.retirados) == ("Foi.", 1)
    assert filtro.rotulos_que_sairam == 1


#: Começos de linha que fecham o turno aberto por rótulo sozinho, por linha da
#: tabela da correção 2.
CLOSING_LINES = [
    "\u2013 O enjoo atrapalha", "- O enjoo", "-o enjoo", "\u2022 o enjoo",
    "\u2013 Moderador nenhum ajudou",
    "Ana - o enjoo", "Dona Maria \u2013 o enjoo", "Mãe 2 / o enjoo",
    "Maria da Silva\to enjoo",
    "P1", "P1. o enjoo", "P1) o enjoo", "P1\to enjoo", "P1 o enjoo",
    "participante 6 o enjoo",
    "Mãe", "Dona Maria", "Maria da Silva", "MÃE",
    "(Mãe) o enjoo", "[P1] o enjoo", "<Pai> o enjoo",
    "Mãe do paciente: o enjoo", "Participante (avó do menino): o enjoo",
    "Ela me disse: o enjoo", "coordenadora do setor me falou:",
]


@pytest.mark.parametrize("line", CLOSING_LINES)
def test_line_closes_a_turn_opened_by_a_lone_label_and_stays(line: str) -> None:
    """RN-47 O turno aberto por rótulo sozinho fecha, e a linha fica inteira."""
    # Act
    filtro = _filtrar(f"Moderador:\nComo foi?\n{line}\nEla vomita tudo.")

    # Assert
    assert filtro.texto == f"{line}\nEla vomita tudo."
    assert (filtro.retirados, filtro.rotulos_que_sairam) == (1, 0)


@pytest.mark.parametrize("line", CLOSING_LINES)
def test_line_leaves_with_a_turn_with_speech_beside_and_is_counted(
    line: str,
) -> None:
    """RN-47 No turno com a fala ao lado, a linha sai e entra no aviso."""
    # Act
    filtro = _filtrar(f"Moderador: Como foi?\n{line}\nVomita.\nMãe: Bem.")

    # Assert
    assert (filtro.texto, filtro.rotulos_que_sairam) == ("Bem.", 1)


@pytest.mark.parametrize("label", [
    "Dona Maria", "Mãe do João", "Maria Aparecida da Silva Santos", "Ma\u0303e",
])
def test_clear_label_closes_a_turn_with_speech_beside(label: str) -> None:
    """RN-47 O rótulo claro fecha o turno aberto com a fala ao lado."""
    # Act
    filtro = _filtrar(f"Moderador: Como foi?\n{label}: O enjoo.\nEla vomita.")

    # Assert
    assert filtro.texto == "O enjoo.\nEla vomita."
    assert (filtro.retirados, filtro.rotulos_que_sairam) == (1, 0)


@pytest.mark.parametrize("opening", ["Moderador: Bom dia.", "Moderador:\nBom dia."])
def test_turn_with_more_than_one_paragraph_is_marked(opening: str) -> None:
    """RN-47 A marca vale para todo turno retirado, com a fala ao lado ou não."""
    # Act
    filtro = _filtrar(f"{opening}\n\nComo foi?\nMãe: Bem.\nModerador: Obrigado.")

    # Assert
    assert [turn.em_paragrafos for turn in filtro.turnos] == [True, False]


@pytest.mark.parametrize("line", [
    "(risos)", "[pausa]", "---", "[00:02] e a comida?", "Maria-Clara chegou agora",
    "e a comida?", "(Moderadora) e a comida?", "Moderador 2 e a comida?",
    "Moderadora Ana", "Moderador - e a comida?",
])
def test_line_continues_the_turn_opened_by_a_lone_label(line: str) -> None:
    """RN-47 A anotação, a fala comum e o próprio moderador não fecham."""
    # Act
    filtro = _filtrar(f"Moderador:\nComo foi?\n{line}\nMãe:\nBem.")

    # Assert
    assert filtro.texto == "\nBem."


@pytest.mark.parametrize("label", ["coordenadora", "moderador", "moderador 2"])
def test_lowercase_listed_label_alone_stays(label: str) -> None:
    """RN-47 A palavra solta pela quebra de linha não abre turno."""
    # Arrange
    text = f"Fui perguntar para a\n{label}:\nposso entrar?\nEu chorei."

    # Act
    filtro = _filtrar(text)

    # Assert
    assert (filtro.texto, filtro.retirados) == (text, 0)
    assert filtro.rotulos_que_ficaram == 1


@pytest.mark.parametrize("opening", ["Moderador: Como foi?", "Moderador:\nComo foi?"])
def test_label_above_the_limit_leaves_and_is_counted(opening: str) -> None:
    """RN-47 O rótulo comprido não fecha o turno, e entra no aviso."""
    # Act
    filtro = _filtrar(
        f"{opening}\n"
        "Participante número um do grupo da manhã de terça: O enjoo.\nMãe:\nBem.")

    # Assert
    assert (filtro.texto, filtro.rotulos_que_sairam) == ("\nBem.", 1)


def test_no_word_of_the_answers_is_lost_after_a_lone_label() -> None:
    """RN-47 Propriedade: a resposta em formato previsto nunca sai do texto."""
    # Arrange
    draw = random.Random(20261224)
    questions = ["O que acham da comida?", "e a noite, como foi?",
                 "Vamos falar do remédio agora.", "(risos)", "pode falar mais?"]
    # cada resposta leva uma marca única, para achar a que sumiu
    for _ in range(3000):
        lines, marks = [], []
        for turn in range(draw.randint(1, 6)):
            lines += ["Moderador:", *draw.choices(questions, k=draw.randint(1, 3))]
            mark = "marca" + "abcdef"[turn]
            lines += [draw.choice(CLOSING_LINES), f"a fala {mark} continua aqui."]
            marks.append(mark)

        # Act
        filtro = _filtrar("\n".join(lines))

        # Assert
        assert all(mark in filtro.texto for mark in marks), lines
        assert not any(q in filtro.texto for q in questions), lines


def test_listed_word_with_speech_and_capital_opens_a_doubtful_turn() -> None:
    """RN-47 Tabela, linha 3: sai como antes, e entra na contagem de dúvida."""
    # Act
    filtro = _filtrar("Mãe: Oi.\nCoordenadora do setor: Como foi?\nPai: Bem.")

    # Assert
    assert (filtro.texto, filtro.retirados) == ("Oi.\nBem.", 1)
    assert filtro.rotulos_em_duvida == 1


def test_listed_word_with_speech_and_lowercase_stays() -> None:
    """RN-47 Tabela, linha 4: a frase que começa com minúscula fica."""
    # Act
    filtro = _filtrar("Mãe: Veio a\ncoordenadora do setor e falou: não pode.\nChorei.")

    # Assert
    assert filtro.texto == (
        "Veio a\ncoordenadora do setor e falou: não pode.\nChorei.")
    assert (filtro.retirados, filtro.rotulos_que_ficaram) == (0, 1)


@pytest.mark.parametrize("label", [
    "Mãe", "PAI", "participante 6", "P1", "Dona Maria", "Maria da Silva",
    "Participante 3 Ana", "Dona Maria 2",
])
def test_clear_label_of_another_speaker_closes_a_dropped_turn(label: str) -> None:
    """RN-47 Tabela, linha 5: o rótulo claro fecha o turno e sai do texto."""
    # Act
    filtro = _filtrar(f"Moderador:\nComo foi?\n{label}:\nFoi bom.")

    # Assert
    assert (filtro.texto, filtro.retirados) == ("\nFoi bom.", 1)


@pytest.mark.parametrize("gap", ["\n", " "], ids=["sozinho", "com-fala"])
def test_number_in_the_middle_closes_and_stays_in_the_text(gap: str) -> None:
    """RN-47 Tabela, linha 6: a frase com número fecha o turno e fica inteira."""
    # Arrange
    line = "Ela vomitou 3 vezes depois: manhã."

    # Act
    filtro = _filtrar(f"Moderador:{gap}Como foi?\n{line}\nMelhorou.")

    # Assert
    assert (filtro.texto, filtro.retirados) == (f"{line}\nMelhorou.", 1)


@pytest.mark.parametrize("line", [
    "Mãe do paciente:", "Avó materna:", "Participante (avó do menino):",
    "[00:02] Pai:", "Ela vomitou 3 vezes depois:", "mãe:", "DONA MARIA:",
])
def test_short_line_with_colon_closes_a_turn_opened_by_a_lone_label(
    line: str,
) -> None:
    """RN-47 Tabela, linha 7: fecha, fica no texto e é contada (G1)."""
    # Act
    filtro = _filtrar(f"Moderador:\nComo foi?\n{line}\nO enjoo atrapalha.")

    # Assert
    assert filtro.texto == f"{line}\nO enjoo atrapalha."
    assert (filtro.retirados, filtro.linhas_curtas_que_ficaram) == (1, 1)


def test_short_line_with_colon_does_not_close_a_turn_with_speech_beside() -> None:
    """RN-47 Tabela, linha 7: com a fala ao lado, o turno fecha como antes."""
    # Act
    filtro = _filtrar("Moderador: Como foi?\nQueria saber disto:\nO sono.\nMãe: Bem.")

    # Assert
    assert filtro.texto == "Bem."
    assert (filtro.rotulos_que_sairam, filtro.linhas_curtas_que_ficaram) == (1, 0)


@pytest.mark.parametrize("line", [
    "Ela vomitou 3 vezes depois do remédio:", "comida:", "Comi assim:",
])
def test_short_line_with_colon_stays_without_any_dropped_turn(line: str) -> None:
    """RN-47 Tabela, linha 7: sem moderador, nada sai do texto (G3)."""
    # Arrange
    text = f"Foi assim.\n{line}\nmanhã, tarde e noite."

    # Act
    filtro = _filtrar(text)

    # Assert
    assert (filtro.texto, filtro.retirados) == (text, 0)
    assert filtro.linhas_curtas_que_ficaram == 1


@pytest.mark.parametrize("line", [
    "Dona Maria: Foi bom.", "Ma\u0303e: Foi bom.", "Mãe (Ana): Foi bom.",
    "[00:02] Pai: Foi bom.", "P1 - Foi bom.",
])
def test_any_other_label_closes_a_turn_opened_by_a_lone_label(line: str) -> None:
    """RN-47 O turno aberto por rótulo sozinho fecha pelo critério largo."""
    # Act
    filtro = _filtrar(f"Moderador:\nComo foi?\n{line}\nO enjoo atrapalha.")

    # Assert
    assert filtro.texto.endswith("Foi bom.\nO enjoo atrapalha.")
    assert filtro.retirados == 1


def test_filtrar_turnos_counts_the_words_that_left() -> None:
    # Act
    filtro = _filtrar("Moderador 2: Como foi?\nMãe: Foi bom sim.")

    # Assert: os rótulos não contam
    assert (filtro.palavras, filtro.palavras_retiradas) == (5, 2)


def test_filtrar_turnos_does_not_read_the_time_as_a_label() -> None:
    # Act
    filtro = _filtrar("Mãe: Oi.\nCoordenadora chega às 10:30 todo dia.")

    # Assert
    assert filtro.rotulos_que_ficaram == 0


def test_lowercase_label_with_trailing_space_still_closes_the_turn() -> None:
    """O espaço depois dos dois-pontos já fechava o turno na versão anterior."""
    # Act
    filtro = _filtrar("Moderador: Como foi?\nmãe: \nFoi bom.")

    # Assert
    assert filtro.texto == "mãe: \nFoi bom."


def test_filter_speaker_turns_drops_multiword_speaker_to_drop() -> None:
    # Arrange
    text = "Pesquisadora Ana: Como foi?\nMãe: Ela me disse: come tudo."

    # Act
    result = readers.filter_speaker_turns(text, readers.DEFAULT_DROP_SPEAKERS)

    # Assert
    assert result == ("Ela me disse: come tudo.", 1)


def test_filter_speaker_turns_doubtful_label_joins_previous_turn() -> None:
    # Arrange: a frase do moderador pode ter a mesma cara
    text = "Moderador: Como foi?\nMãe do paciente: Bem.\nMãe: Ótimo."

    # Act
    result = readers.filter_speaker_turns(text, readers.DEFAULT_DROP_SPEAKERS)

    # Assert: a linha não abre turno e sai junto com o turno do moderador
    assert result == ("Ótimo.", 1)


def test_filter_speaker_turns_drops_default_speakers() -> None:
    # Arrange
    text = (
        "Moderadora: Como foi?\nParticipante 1: Foi bom.\n"
        "Pesquisadora 2: E depois?\nMãe: Melhorou."
    )

    # Act
    kept, dropped = readers.filter_speaker_turns(text, readers.DEFAULT_DROP_SPEAKERS)

    # Assert: o padrão casa pelo começo e sem caixa
    assert (kept, dropped) == ("Foi bom.\nMelhorou.", 2)


def test_filter_speaker_turns_without_patterns_returns_text() -> None:
    # Arrange
    text = "Moderador: oi\nMãe: tudo"

    # Act / Assert
    assert readers.filter_speaker_turns(text, None) == (text, 0)
    assert readers.filter_speaker_turns(text, []) == (text, 0)


def test_filter_speaker_turns_without_labels_returns_text() -> None:
    # Arrange
    text = "Ninguém fala com rótulo aqui.\nNem aqui."

    # Act / Assert
    assert readers.filter_speaker_turns(text, ["moderador"]) == (text, 0)


def test_default_drop_speakers() -> None:
    # Assert
    assert readers.DEFAULT_DROP_SPEAKERS == (
        "moderador", "mediador", "palestrante", "entrevistador",
        "facilitador", "pesquisador", "coordenador", "apresentador",
    )


def test_filter_speaker_turns_escapes_pattern() -> None:
    # Act
    result = readers.filter_speaker_turns("Mãe: oi", ["Dr.(a"])

    # Assert
    assert result == ("oi", 0)


def test_filter_speaker_turns_pattern_dot_is_literal() -> None:
    # Arrange
    text = "Dr.: Bom dia.\nDra: Tudo bem.\nMãe: oi"

    # Act
    result = readers.filter_speaker_turns(text, ["dr."])

    # Assert: o ponto casa só com ponto, e "Dra" fica
    assert result == ("Tudo bem.\noi", 1)


def test_filter_speaker_turns_keeps_reported_speech() -> None:
    # Arrange
    text = "Participante 1: Foi bom.\nEla me disse: come tudo."

    # Act
    result = readers.filter_speaker_turns(text, readers.DEFAULT_DROP_SPEAKERS)

    # Assert
    assert result == ("Foi bom.\nEla me disse: come tudo.", 0)


# ------------------------------------------------------ read_single_document


@pytest.mark.parametrize(
    ("encoding", "text"),
    [
        ("utf-8", "a mãe comeu feijão"),
        ("utf-8-sig", "a mãe comeu feijão"),
        ("cp1252", "a mãe comeu feijão"),
    ],
)
def test_read_single_document_decodes_text(
    tmp_path: Path, encoding: str, text: str
) -> None:
    # Arrange
    path = _write(tmp_path / "a.txt", text, encoding=encoding)

    # Act / Assert: o BOM do utf-8-sig sai
    assert readers.read_single_document(path) == text


def test_read_single_document_reads_mac_roman_as_cp1252(tmp_path: Path) -> None:
    # Arrange
    path = _write(tmp_path / "a.txt", "a mãe".encode("mac_roman"))

    # Act / Assert: não há detecção segura do Mac Roman
    assert readers.read_single_document(path) == "a m‹e"


@pytest.mark.parametrize("encoding", ["utf-16", "utf-32"])
def test_read_single_document_decodes_utf16_and_utf32_by_bom(
    tmp_path: Path, encoding: str
) -> None:
    # Arrange: o codec grava o BOM
    path = _write(tmp_path / "a.txt", "a mãe comeu".encode(encoding))

    # Act / Assert
    assert readers.read_single_document(path) == "a mãe comeu"


@pytest.mark.parametrize(
    ("bom", "encoding"),
    [
        (codecs.BOM_UTF16_LE, "utf-16-le"),
        (codecs.BOM_UTF16_BE, "utf-16-be"),
        (codecs.BOM_UTF32_LE, "utf-32-le"),
        (codecs.BOM_UTF32_BE, "utf-32-be"),
    ],
    ids=["utf-16-le", "utf-16-be", "utf-32-le", "utf-32-be"],
)
def test_read_single_document_decodes_both_byte_orders(
    tmp_path: Path, bom: bytes, encoding: str
) -> None:
    # Arrange: o BOM do UTF-32 LE começa com o do UTF-16 LE
    path = _write(tmp_path / "a.txt", bom + "a mãe\r\ncomeu".encode(encoding))

    # Act / Assert: a quebra de linha \r\n vira \n, como no UTF-8
    assert readers.read_single_document(path) == "a mãe\ncomeu"


def test_read_single_document_rejects_null_bytes_without_bom(tmp_path: Path) -> None:
    # Arrange
    path = _write(tmp_path / "a.txt", "a mãe".encode("utf-16-le"))

    # Act / Assert
    with pytest.raises(CorpusImportError, match="a.txt"):
        readers.read_single_document(path)


def test_read_single_document_truncated_utf16_raises(tmp_path: Path) -> None:
    # Arrange: BOM do UTF-16 com número ímpar de bytes depois dele
    path = _write(tmp_path / "a.txt", codecs.BOM_UTF16_LE + b"a\x00m")

    # Act / Assert
    with pytest.raises(CorpusImportError, match="a.txt"):
        readers.read_single_document(path)


def test_read_single_document_translates_line_endings(tmp_path: Path) -> None:
    # Arrange
    path = _write(tmp_path / "a.txt", b"um\r\ndois\rtres\n")

    # Act / Assert
    assert readers.read_single_document(path) == "um\ndois\ntres\n"


def test_read_single_document_strips_markdown(tmp_path: Path) -> None:
    # Arrange
    text = (
        "# Título\n\n> citação\n- item um\n* item dois\n```\ncodigo\n```\n"
        "Ver `x` e ![img](a.png) e [site](http://a.b).\n"
        "**negrito** e _itálico_ e ~~riscado~~.\n"
    )
    path = _write(tmp_path / "a.md", text)

    # Act / Assert
    assert readers.read_single_document(path) == (
        "Título\ncitação\nitem um\nitem dois\nVer   e   e site.\n"
        "negrito e itálico e riscado.\n"
    )


def test_read_single_document_keeps_underscore_inside_word(tmp_path: Path) -> None:
    # Arrange
    path = _write(tmp_path / "a.markdown", "O bem_estar da _criança_.")

    # Act / Assert
    assert readers.read_single_document(path) == "O bem_estar da criança."


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("__forte__ e _leve_", "forte e leve"),
        ("bem_ estar e bem _estar", "bem estar e bem estar"),
        ("dose_2 e dupla__junção", "dose_2 e dupla__junção"),
        ("_a_b_", "a_b"),
    ],
    ids=["enfase", "borda-de-palavra", "meio-da-palavra", "enfase-com-meio"],
)
def test_read_single_document_drops_only_emphasis_underscores(
    tmp_path: Path, text: str, expected: str
) -> None:
    # Arrange
    path = _write(tmp_path / "a.md", text)

    # Act / Assert: a sequência de sublinhados sai inteira ou fica inteira
    assert readers.read_single_document(path) == expected


def test_read_single_document_reads_docx_paragraphs(tmp_path: Path) -> None:
    # Arrange
    import docx

    document = docx.Document()
    document.add_paragraph("Primeiro parágrafo.")
    paragraph = document.add_paragraph("linha um")
    paragraph.add_run().add_break()
    paragraph.add_run("linha dois")
    document.save(tmp_path / "a.docx")

    # Act / Assert: a quebra de linha manual vira \n
    assert readers.read_single_document(tmp_path / "a.docx") == (
        "Primeiro parágrafo.\nlinha um\nlinha dois"
    )


def test_read_single_document_reads_docx_tables_in_order(tmp_path: Path) -> None:
    # Arrange
    import docx

    document = docx.Document()
    document.add_paragraph("Antes.")
    table = document.add_table(rows=1, cols=2)
    table.cell(0, 0).text = "Mãe 1"
    table.cell(0, 1).text = "Ela comeu bem."
    document.add_paragraph("Depois.")
    document.save(tmp_path / "a.docx")

    # Act / Assert
    assert readers.read_single_document(tmp_path / "a.docx") == (
        "Antes.\nMãe 1 Ela comeu bem.\nDepois."
    )


def test_read_single_document_reads_docx_merged_cells_once(tmp_path: Path) -> None:
    # Arrange: célula mesclada na horizontal e na vertical, célula com dois
    # parágrafos e célula vazia
    import docx

    document = docx.Document()
    table = document.add_table(rows=2, cols=3)
    table.cell(0, 0).merge(table.cell(0, 1)).text = "Mãe 1"
    table.cell(0, 2).merge(table.cell(1, 2)).text = "lateral"
    table.cell(1, 0).text = ""
    table.cell(1, 1).text = "comeu"
    table.cell(1, 1).add_paragraph("bem.")
    document.save(tmp_path / "a.docx")

    # Act / Assert: cada célula uma vez, na primeira linha que ocupa
    assert readers.read_single_document(tmp_path / "a.docx") == (
        "Mãe 1 lateral\ncomeu bem."
    )


def test_read_single_document_reads_odt_paragraphs_and_tables(
    tmp_path: Path,
) -> None:
    # Arrange
    pytest.importorskip("odf")
    from odf.opendocument import OpenDocumentText
    from odf.table import Table, TableCell, TableColumn, TableRow
    from odf.text import H, P

    document = OpenDocumentText()
    document.text.addElement(H(outlinelevel=1, text="Título"))
    document.text.addElement(P(text="Primeiro parágrafo."))
    table = Table()
    table.addElement(TableColumn())
    row = TableRow()
    cell = TableCell()
    cell.addElement(P(text="Célula da tabela."))
    row.addElement(cell)
    table.addElement(row)
    document.text.addElement(table)
    document.save(str(tmp_path / "a.odt"))

    # Act / Assert: o título (text:h) fica fora, a célula entra
    assert readers.read_single_document(tmp_path / "a.odt") == (
        "Primeiro parágrafo.\nCélula da tabela."
    )


def test_read_single_document_reads_pdf_text(tmp_path: Path) -> None:
    # Arrange
    pytest.importorskip("pdfminer")
    path = _write(tmp_path / "a.pdf", _pdf_bytes("A mãe comeu (bem)."))

    # Act
    text = readers.read_single_document(path)

    # Assert
    assert text.strip() == "A mãe comeu (bem)."


@pytest.mark.parametrize(
    ("suffix", "module"),
    [(".docx", "docx"), (".odt", "odf"), (".pdf", "pdfminer")],
)
@pytest.mark.parametrize(
    "content",
    [b"isto nao e um documento", b"", b"PK\x03\x04 truncado"],
    ids=["texto", "vazio", "zip-truncado"],
)
def test_read_single_document_corrupt_file_raises_corpus_error(
    tmp_path: Path, suffix: str, module: str, content: bytes
) -> None:
    # Arrange
    pytest.importorskip(module)
    path = _write(tmp_path / f"g1{suffix}", content)

    # Act / Assert: a exceção do leitor vira a do projeto, com o nome do arquivo
    with pytest.raises(CorpusImportError, match=f"g1\\{suffix}"):
        readers.read_single_document(path)


def test_read_single_document_docx_without_document_part_raises(
    tmp_path: Path,
) -> None:
    # Arrange: .zip válido sem as partes de um .docx
    path = tmp_path / "g1.docx"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("x.txt", "oi")

    # Act / Assert
    with pytest.raises(CorpusImportError, match="g1.docx"):
        readers.read_single_document(path)


@pytest.mark.parametrize(
    "content", [b"isto nao e uma planilha", b""], ids=["texto", "vazio"]
)
def test_read_spreadsheet_corrupt_xlsx_raises_corpus_error(
    tmp_path: Path, content: bytes
) -> None:
    # Arrange
    pytest.importorskip("openpyxl")
    path = _write(tmp_path / "r.xlsx", content)

    # Act / Assert
    with pytest.raises(CorpusImportError, match="r.xlsx"):
        readers.read_spreadsheet(path)


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("g1.txt", False),
        (".oculto.txt", True),
        ("._g1.txt", True),
        ("~$g1.docx", True),
        ("g1~$.docx", False),
    ],
)
def test_is_system_file(name: str, expected: bool) -> None:
    # Act / Assert
    assert readers.is_system_file(name) is expected


@pytest.mark.parametrize(
    ("name", "expected"),
    [("metadata.csv", True), ("METADATA.csv", True), ("metadata_v2.xlsx", True),
     ("metadados.csv", False), ("g1_metadata.csv", False)],
)
def test_is_metadata_file(name: str, expected: bool) -> None:
    # Act / Assert
    assert readers.is_metadata_file(name) is expected


def test_read_single_document_unsupported_suffix_raises(tmp_path: Path) -> None:
    # Arrange
    path = _write(tmp_path / "a.rtf", "{\\rtf1 oi}")

    # Act / Assert
    with pytest.raises(CorpusImportError, match="não suportado"):
        readers.read_single_document(path)


# ----------------------------------------------------------- read_spreadsheet


@pytest.mark.parametrize(
    ("name", "content"),
    [
        ("r.csv", "ID;Grupo;Texto\nr1;A;ela comeu\nr2;B;ele não comeu\n"),
        ("r.csv", "File,Grupo,Texto\nr1,A,ela comeu\nr2,B,ele não comeu\n"),
        ("r.tsv", "doc_id\tGrupo\tTexto\nr1\tA\tela comeu\nr2\tB\tele não comeu\n"),
    ],
    ids=["ponto-e-virgula", "virgula", "tsv"],
)
def test_read_spreadsheet_reads_rows(tmp_path: Path, name: str, content: str) -> None:
    # Arrange
    path = _write(tmp_path / name, content)

    # Act
    rows = readers.read_spreadsheet(path)

    # Assert
    assert rows == [
        ("r1", {"Grupo": "A"}, "ela comeu"),
        ("r2", {"Grupo": "B"}, "ele não comeu"),
    ]


def test_read_spreadsheet_reads_xlsx(tmp_path: Path) -> None:
    # Arrange
    pytest.importorskip("openpyxl")
    import pandas as pd

    frame = pd.DataFrame({"Documento": ["r1", "r2"], "idade": [30, None],
                          "resposta": ["comeu bem", "não comeu"]})
    frame.to_excel(tmp_path / "r.xlsx", index=False)

    # Act
    rows = readers.read_spreadsheet(tmp_path / "r.xlsx")

    # Assert: célula vazia vira texto vazio
    assert rows == [
        ("r1", {"idade": "30"}, "comeu bem"),
        ("r2", {"idade": ""}, "não comeu"),
    ]


def test_read_spreadsheet_without_id_numbers_rows(tmp_path: Path) -> None:
    # Arrange
    path = _write(tmp_path / "resp.csv", "grupo;fala\nA;oi\nB;tchau\n")

    # Act
    rows = readers.read_spreadsheet(path)

    # Assert
    assert [row[0] for row in rows] == ["resp_lin0001", "resp_lin0002"]


@pytest.mark.parametrize(
    ("content", "has_id"),
    [("id;fala\nr1;oi\n", True), ("grupo;fala\nA;oi\n", False)],
    ids=["com-id", "sem-id"],
)
def test_read_spreadsheet_with_ids_tells_if_the_id_came_from_a_column(
    tmp_path: Path, content: str, has_id: bool,
) -> None:
    """RN-45 A pseudonimização sabe se o id da linha veio da planilha."""
    # Arrange
    path = _write(tmp_path / "resp.csv", content)

    # Act
    rows, from_column = readers.read_spreadsheet_with_ids(path)

    # Assert
    assert from_column is has_id
    assert rows == readers.read_spreadsheet(path)


def test_read_spreadsheet_guesses_longest_column(tmp_path: Path) -> None:
    # Arrange: nenhuma coluna tem nome de texto
    content = "cod;relato\nA;comeu bem hoje\nB;não comeu nada\n"
    path = _write(tmp_path / "r.csv", content)

    # Act
    rows = readers.read_spreadsheet(path)

    # Assert
    assert [(row[1], row[2]) for row in rows] == [
        ({"cod": "A"}, "comeu bem hoje"),
        ({"cod": "B"}, "não comeu nada"),
    ]


def test_read_spreadsheet_text_column_is_case_sensitive(tmp_path: Path) -> None:
    # Arrange
    path = _write(tmp_path / "r.csv", "ID;Texto\nr1;oi\n")

    # Act / Assert
    assert readers.read_spreadsheet(path, "Texto") == [("r1", {}, "oi")]
    with pytest.raises(CorpusImportError, match="Coluna de texto 'texto'"):
        readers.read_spreadsheet(path, "texto")


def test_read_spreadsheet_header_only_raises(tmp_path: Path) -> None:
    # Arrange
    path = _write(tmp_path / "r.csv", "id;texto\n")

    # Act / Assert
    with pytest.raises(CorpusImportError, match="Planilha vazia"):
        readers.read_spreadsheet(path)


def test_read_spreadsheet_reads_cp1252_csv(tmp_path: Path) -> None:
    # Arrange
    path = _write(tmp_path / "r.csv", "id;texto\nr1;mãe comeu\n", encoding="cp1252")

    # Act / Assert
    assert readers.read_spreadsheet(path) == [("r1", {}, "mãe comeu")]


@pytest.mark.parametrize("encoding", ["utf-16", "utf-8-sig"])
def test_read_spreadsheet_reads_csv_with_bom(tmp_path: Path, encoding: str) -> None:
    # Arrange: "Texto Unicode" do Excel grava UTF-16 com BOM e tab
    content = "id\ttexto\r\nr1\t\"mãe\r\ncomeu\"\r\n"
    path = _write(tmp_path / "r.tsv", content, encoding=encoding)

    # Act / Assert: a quebra de linha dentro das aspas fica como está
    assert readers.read_spreadsheet(path) == [("r1", {}, "mãe\r\ncomeu")]


def test_read_spreadsheet_reads_csv_with_cr_line_endings(tmp_path: Path) -> None:
    # Arrange: o "CSV (Macintosh)" do Excel termina as linhas só com \r
    path = _write(tmp_path / "r.csv", b"id,texto\rr1,\"ela\rcomeu\"\rr2,oi\r")

    # Act / Assert
    assert readers.read_spreadsheet(path) == [
        ("r1", {}, "ela\rcomeu"), ("r2", {}, "oi"),
    ]


def test_read_spreadsheet_csv_with_null_bytes_raises(tmp_path: Path) -> None:
    # Arrange
    path = _write(tmp_path / "r.csv", "id;texto\nr1;oi\n".encode("utf-16-le"))

    # Act / Assert
    with pytest.raises(CorpusImportError, match="r.csv"):
        readers.read_spreadsheet(path)


@pytest.mark.parametrize(
    ("content", "expected"),
    [
        ("texto\nmuito boa\ngosto do arroz\n", ["muito boa", "gosto do arroz"]),
        ("Qual a sua opinião sobre a comida?\nmuito boa\nfalta sal\n",
         ["muito boa", "falta sal"]),
        ("id;Qual a sua opinião, em geral\n1;muito boa\n2;falta sal\n",
         ["muito boa", "falta sal"]),
        ("id;Qual a sua opinião, em geral, sobre a comida?\n1;muito boa\n2;falta sal\n",
         ["muito boa", "falta sal"]),
        ('id,"Opinião; geral; do ""grupo"""\n1,muito boa\n2,falta sal\n',
         ["muito boa", "falta sal"]),
        ("id\tresposta, livre\n1\tmuito boa\n2\tfalta, sal\n",
         ["muito boa", "falta, sal"]),
        ("\nid;texto;\n1;muito boa;\n2;falta sal;\n", ["muito boa", "falta sal"]),
    ],
    ids=["uma-coluna", "uma-coluna-com-pergunta", "empate", "mais-virgulas",
         "separador-entre-aspas", "tabulacao", "separador-no-fim"],
)
def test_read_spreadsheet_keeps_the_whole_answer(
    tmp_path: Path, content: str, expected: list[str],
) -> None:
    """O separador do CSV nunca é uma letra ou o espaço."""
    # Arrange
    path = _write(tmp_path / "r.csv", content)

    # Act
    rows = readers.read_spreadsheet(path)

    # Assert
    assert [text for _, _, text in rows] == expected


@pytest.mark.parametrize(
    ("name", "content", "message"),
    [
        ("r.csv", "", "Planilha vazia"),
        ("r.csv", "\n\n", "Planilha vazia"),
        ("r.csv", '""\n', "Planilha vazia"),
        ("r.csv", 'id;texto\n1;"boa comida\n2;falta sal\n', "aspas"),
        ("r.csv", 'id;texto\n1;"boa" comida\n2;falta sal\n', "aspas"),
        ("r.csv", "id,texto\n1,a b c\n2,a,b,c,d\n3,x\n", "linha 3"),
        ("r.xls", b"\xd0\xcf\x11\xe0", "xlsx"),
    ],
    ids=["vazio", "so-linhas-vazias", "so-aspas", "aspas-sem-fechar",
         "aspas-no-meio", "separador-solto-no-texto", "xls"],
)
def test_read_spreadsheet_bad_file_raises_corpus_error(
    tmp_path: Path, name: str, content: str | bytes, message: str,
) -> None:
    """RNF-08 A planilha que não dá para ler para com o nome e o que fazer."""
    # Arrange
    path = _write(tmp_path / name, content)

    # Act / Assert
    with pytest.raises(CorpusImportError, match=message) as caught:
        readers.read_spreadsheet(path)
    assert name in str(caught.value)


def test_read_spreadsheet_reads_a_numeric_header(tmp_path: Path) -> None:
    # Arrange
    pytest.importorskip("openpyxl")
    import pandas as pd

    pd.DataFrame({"id": ["a"], 2024: ["texto longo"]}).to_excel(
        tmp_path / "r.xlsx", index=False)

    # Act / Assert
    assert readers.read_spreadsheet(tmp_path / "r.xlsx") == [("a", {}, "texto longo")]


def test_read_single_document_docx_with_broken_xml_raises(tmp_path: Path) -> None:
    """RNF-08 O XML quebrado do .docx vira erro com o nome do arquivo."""
    # Arrange
    import docx

    good = tmp_path / "bom.docx"
    docx.Document().save(good)
    path = tmp_path / "g1.docx"
    with zipfile.ZipFile(good) as origin, zipfile.ZipFile(path, "w") as target:
        for name in origin.namelist():
            broken = name == "word/document.xml"
            target.writestr(name, b"<w:document><w:p>" if broken else origin.read(name))

    # Act / Assert
    with pytest.raises(CorpusImportError, match="g1.docx"):
        readers.read_single_document(path)


def test_key_headers_match_the_pseudonym_key() -> None:
    # Assert
    assert readers.KEY_HEADERS[0] == pseudonimos.CABECALHO_DA_CHAVE


# ------------------------------------------------------------ expand_archive


def test_expand_archive_with_password_raises_corpus_error(tmp_path: Path) -> None:
    """RNF-08 O .zip com senha para com o nome e o que fazer."""
    # Arrange: o bit 0 da flag, no cabeçalho local e no central, marca a senha
    archive = tmp_path / "lote.zip"
    with zipfile.ZipFile(archive, "w") as handle:
        handle.writestr("a.txt", "oi")
    data = bytearray(archive.read_bytes())
    data[6] |= 1
    data[data.index(b"PK\x01\x02") + 8] |= 1
    archive.write_bytes(data)
    dest = tmp_path / "dest"
    dest.mkdir()

    # Act / Assert
    with pytest.raises(CorpusImportError, match="lote.zip.*senha"):
        readers.expand_archive(archive, dest)


def test_expand_archive_with_an_old_excel_file_raises(tmp_path: Path) -> None:
    # Arrange
    archive = tmp_path / "lote.zip"
    with zipfile.ZipFile(archive, "w") as handle:
        handle.writestr("sub/r.xls", "x")
    dest = tmp_path / "dest"
    dest.mkdir()

    # Act / Assert
    with pytest.raises(CorpusImportError, match="r.xls.*xlsx"):
        readers.expand_archive(archive, dest)


def test_expand_archive_returns_supported_files_sorted(tmp_path: Path) -> None:
    # Arrange
    archive = tmp_path / "lote.zip"
    with zipfile.ZipFile(archive, "w") as handle:
        for name in ("b.txt", "a/c.docx", "d.doc", "metadata.csv", "e/metadata.csv",
                     "f.xlsx", "e/Metadata_v2.csv", "__MACOSX/a/._c.docx",
                     "~$b.docx", ".x/g.txt", "a/.h.txt"):
            handle.writestr(name, "x")
    dest = tmp_path / "dest"
    dest.mkdir()

    # Act
    files = readers.expand_archive(archive, dest)

    # Assert: metadata* e arquivos do sistema ficam fora em qualquer subpasta
    assert [path.relative_to(dest).as_posix() for path in files] == [
        "a/c.docx", "b.txt", "f.xlsx",
    ]


def test_expand_archive_corrupt_zip_raises_corpus_error(tmp_path: Path) -> None:
    # Arrange
    archive = _write(tmp_path / "lote.zip", b"PK\x03\x04 truncado")
    dest = tmp_path / "dest"
    dest.mkdir()

    # Act / Assert
    with pytest.raises(CorpusImportError, match="lote.zip"):
        readers.expand_archive(archive, dest)
