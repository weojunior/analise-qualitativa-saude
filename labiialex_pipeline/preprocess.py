"""Pré-processamento configurável (ajuste ao domínio antes da matriz).

Permite controlar, sem editar código:

* stopwords adicionais (formas/lemmas forçados a suplementar);
* expressões multipalavra a preservar como uma forma (ex.: "dor abdominal");
* sinônimos/variantes a unificar (ex.: "medicamento" -> "remédio");
* advérbios como ativos ou suplementares;
* formas desconhecidas (fora do léxico) como ativas ou suplementares;
* tamanho mínimo de token.

O ``Preprocessor`` encapsula o léxico do IRaMuTeQ mais essa configuração e é
usado para extrair as formas ativas de cada UCE.

O estado ativo ou suplementar é do lema, como no IRaMuTeQ 0.8a7 (RN-11): o lema
recebe a classe da primeira forma dele no corpus, e todo token do lema fica com
esse estado. O mapa de lema para estado sai de ``corpus.build_lemma_states`` e
entra pelo ``Preprocessor.set_lemma_states``. Sem mapa, vale a classe da forma.
"""

from __future__ import annotations

import csv
from dataclasses import dataclass, field
from pathlib import Path

from .errors import ConfigError
from .lexique import LexEntry, Lexique, merge_expressions
from .tokenize import normalize_text, tokenize

#: Codificação dos arquivos de configuração. O "-sig" descarta o BOM que o
#: Bloco de Notas e o Excel gravam no começo do arquivo.
CONFIG_ENCODING: str = "utf-8-sig"

#: Começo de todo arquivo RTF, o formato que o TextEdit grava por padrão. A
#: cópia em doctor.py é conferida por test_rtf_magic_matches_doctor.
RTF_MAGIC: bytes = b"{\\rtf"

#: Separadores aceitos no arquivo de sinônimos, em ordem de preferência. O
#: ponto e vírgula é o separador do CSV que o Excel grava em português.
SYNONYM_DELIMITERS: tuple[str, ...] = ("\t", ";", ",")
#: Nomes de coluna que marcam a primeira linha do arquivo de sinônimos como
#: cabeçalho.
SYNONYM_HEADER: frozenset[str] = frozenset(
    {"variante", "canonico", "canônico", "from", "to"}
)

#: Começo da linha de comentário nas três listas do estudo.
COMMENT_MARK: str = "#"
#: Caracteres que uma forma da matriz não pode ter (separam o dtm.csv).
FORBIDDEN_FORM_CHARS: tuple[str, ...] = (";", "\n", "\r")

#: Nome de cada lista no console, pela opção da linha de comando.
NOMES_DAS_LISTAS: dict[str, str] = {
    "stopwords": "stopwords", "synonyms": "sinônimos", "expressions": "expressões",
}
#: O que conferir na lista que não trouxe nenhum item.
DICAS: dict[str, str] = {
    "stopwords": "Escreva uma palavra por linha.",
    "synonyms": (
        "Escreva variante e canônico na mesma linha, com o mesmo separador em "
        "todas, inclusive no cabeçalho."
    ),
    "expressions": "Escreva uma expressão de duas ou mais palavras por linha.",
}
MSG_LISTA_SEM_ITEM = (
    "o arquivo de --{opcao} não trouxe nenhum item e não tem efeito. {dica}"
)
MSG_VARIANTE_COMPOSTA = (
    "sinônimos com mais de uma palavra ou com número na variante, que nunca casam "
    "com o texto: {n}. Ponha a frase em --expressions e, nos sinônimos, use a forma com "
    "sublinhado (dor_de_barriga)."
)
MSG_STOPWORD_SEM_EFEITO = (
    "linhas de --stopwords com mais de uma palavra, vírgula, hífen ou número, que "
    "não têm efeito: {n}. Escreva uma palavra por linha e a expressão com "
    "sublinhado (dor_de_barriga)."
)

#: Motivos de o token ficar fora das formas ativas, um por filtro da cascata do
#: ``Preprocessor.is_active``. ``suplementar`` é o estado do lema que não é
#: ativo, inclusive a chave 0 da classe fora do ``key.cfg`` (RN-11).
MOTIVO_ANON: str = "anon"
MOTIVO_TAMANHO_MINIMO: str = "tamanho_minimo"
MOTIVO_STOPWORD: str = "stopword"
MOTIVO_ADVERBIO: str = "adverbio"
MOTIVO_DESCONHECIDA: str = "desconhecida"
MOTIVO_SUPLEMENTAR: str = "suplementar"
#: Os motivos na ordem da cascata.
MOTIVOS_INATIVOS: tuple[str, ...] = (
    MOTIVO_ANON, MOTIVO_TAMANHO_MINIMO, MOTIVO_STOPWORD, MOTIVO_ADVERBIO,
    MOTIVO_DESCONHECIDA, MOTIVO_SUPLEMENTAR,
)

#: Lema que começa e termina com esta marca é suplementar no IRaMuTeQ
#: (``parse_active``, corpus.py:757-758 da 0.8a7), qualquer que seja a classe.
SUPPLEMENTARY_LEMMA_MARK: str = "_"


def lemma_state_from_form(entry: LexEntry) -> bool:
    """Estado que o lema recebe quando esta forma é a primeira dele no corpus.

    Segue o ``parse_active`` do IRaMuTeQ 0.8a7 (corpus.py:755-768): lema entre
    sublinhados é suplementar, e os demais seguem a chave da classe da forma.
    Classe fora do ``key.cfg`` tem a chave 0 (``Lexique._resolve_key``), como o
    act 0 do IRaMuTeQ, e o lema não fica ativo.

    Args:
        entry: Consulta da forma no léxico, com lema e chave da classe.

    Returns:
        Verdadeiro se o lema fica ativo, falso se fica suplementar.
    """
    lemme = entry.lemme
    if lemme.startswith(SUPPLEMENTARY_LEMMA_MARK) and lemme.endswith(
        SUPPLEMENTARY_LEMMA_MARK
    ):
        return False
    return entry.is_active


def read_config_text(path: str | Path) -> str:
    """Lê um arquivo de configuração e o normaliza como o texto do corpus.

    Args:
        path: Caminho do arquivo de stopwords, sinônimos ou expressões.

    Returns:
        O texto do arquivo em NFKC.

    Raises:
        ConfigError: se o arquivo não existe, não pode ser lido, está em RTF ou
            traz bytes fora do UTF-8.
    """
    try:
        data = Path(path).read_bytes()
    except OSError as exc:
        raise ConfigError(
            f"Arquivo de configuração ilegível ou inexistente: {path} ({exc})"
        ) from exc
    if data.startswith(RTF_MAGIC):
        raise ConfigError(
            f"{path} está em RTF, o formato do TextEdit. Salve como texto puro "
            "(UTF-8) no VS Code ou no nano."
        )
    try:
        raw = data.decode(CONFIG_ENCODING)
    except UnicodeDecodeError as exc:
        raise ConfigError(
            f"{path} não está em UTF-8 (byte inválido na posição {exc.start}). "
            "Salve o arquivo em UTF-8."
        ) from exc
    return normalize_text(raw)


def ler_pares_de_config(
    path: str | Path, cabecalhos: frozenset[str] | set[str],
) -> list[tuple[str, str]]:
    """Lê um arquivo de configuração de duas colunas, como o dos sinônimos.

    O texto passa por ``read_config_text`` (NFKC). O separador (tab, ponto e
    vírgula ou vírgula) sai da primeira linha, e a primeira linha é cabeçalho
    quando traz um dos ``cabecalhos``. Linha com menos de duas colunas
    preenchidas fica de fora. As duas colunas passam a minúsculas, sem espaço
    nas pontas, e as demais colunas são ignoradas.

    Args:
        path: caminho do arquivo.
        cabecalhos: nomes de coluna, em minúsculas, que marcam o cabeçalho.

    Returns:
        Os pares (primeira coluna, segunda coluna), na ordem do arquivo. Arquivo
        vazio devolve lista vazia.

    Raises:
        ConfigError: se o arquivo não existe, não pode ser lido, está em RTF ou
            traz bytes fora do UTF-8.
    """
    lines = list(enumerate(read_config_text(path).splitlines(), start=1))
    return [(first, second) for _, first, second in _ler_pares(lines, cabecalhos)[0]]


def _ler_pares(
    lines: list[tuple[int, str]], cabecalhos: frozenset[str] | set[str],
) -> tuple[list[tuple[int, str, str]], int]:
    """Lê os pares e conta as linhas com conteúdo que não formam par.

    Args:
        lines: número e texto de cada linha do arquivo.
        cabecalhos: ver ``ler_pares_de_config``.

    Returns:
        ``(número da linha, primeira coluna, segunda coluna)`` de cada par e o
        número de linhas que ficaram de fora.
    """
    if not lines:
        return [], 0
    first_line = lines[0][1]
    delimiter = next((d for d in SYNONYM_DELIMITERS if d in first_line), ",")
    reader = csv.reader((line for _, line in lines), delimiter=delimiter)
    rows = [(lines[reader.line_num - 1][0], row) for row in reader]
    header = {h.strip().lower() for h in rows[0][1]}
    start = 1 if header & set(cabecalhos) else 0
    pares: list[tuple[int, str, str]] = []
    fora = 0
    for number, row in rows[start:]:
        if len(row) >= 2 and row[0].strip() and row[1].strip():
            pares.append((number, row[0].strip().lower(), row[1].strip().lower()))
        else:
            fora += any(cell.strip() for cell in row)
    return pares, fora


def _linhas_com_conteudo(path: str | Path) -> list[tuple[int, str]]:
    """Número e texto das linhas de uma lista, sem as vazias e as de ``#``."""
    return [
        (number, line)
        for number, line in enumerate(read_config_text(path).splitlines(), start=1)
        if line.strip() and not line.lstrip().startswith(COMMENT_MARK)
    ]


def _recusar_separador(path: str | Path, number: int, form: str) -> None:
    """Para quando a forma que iria à matriz tem o separador do dtm.csv."""
    if any(char in form for char in FORBIDDEN_FORM_CHARS):
        raise ConfigError(
            f"{Path(path).name}, linha {number}: a forma final tem ponto e "
            "vírgula ou quebra de linha, que separam as colunas e as linhas do "
            "dtm.csv. Escolha uma forma só."
        )


def _ler_sinonimos(path: str | Path) -> tuple[dict[str, str], int]:
    """Sinônimos do arquivo e número de linhas sem par."""
    pares, fora = _ler_pares(_linhas_com_conteudo(path), SYNONYM_HEADER)
    for number, _, canonical in pares:
        _recusar_separador(path, number, canonical)
    return {variant: canonical for _, variant, canonical in pares}, fora


def _ler_expressoes(path: str | Path) -> tuple[dict[tuple[str, ...], str], int]:
    """Expressões do arquivo e número de linhas com menos de duas palavras."""
    out: dict[tuple[str, ...], str] = {}
    fora = 0
    for number, line in _linhas_com_conteudo(path):
        line = line.strip().lower()
        if "\t" in line:
            phrase, repl = line.split("\t", 1)
            parts = tuple(tokenize(phrase))
            replacement = repl.strip()
        else:
            parts = tuple(tokenize(line))
            replacement = "_".join(parts)
        if len(parts) >= 2:
            _recusar_separador(path, number, replacement)
            out[parts] = replacement
        else:
            fora += 1
    return out, fora


@dataclass
class PreprocessConfig:
    stopwords: frozenset[str] = frozenset()
    synonyms: dict[str, str] = field(default_factory=dict)
    user_expressions: dict[tuple[str, ...], str] = field(default_factory=dict)
    adverbs_active: bool = True
    unknown_active: bool = True
    min_token_len: int = 1
    #: Tokens fora do léxico com este prefixo (marcadores) viram suplementares.
    anon_prefix: str | None = None

    # ---------------------------------------------------------- carregadores
    @staticmethod
    def load_stopwords(path: Path) -> frozenset[str]:
        words = set()
        for line in read_config_text(path).splitlines():
            w = line.strip().lower()
            if w and not w.startswith("#"):
                words.add(w)
        return frozenset(words)

    @staticmethod
    def load_synonyms(path: Path) -> dict[str, str]:
        """CSV/TSV com colunas 'variante' e 'canonico' (ou duas colunas).

        O separador (tab, ponto e vírgula ou vírgula) sai da primeira linha que
        não é vazia nem comentário (``#``). Canônico com ponto e vírgula levanta
        ``ConfigError``, porque quebraria o dtm.csv. Arquivo vazio devolve
        dicionário vazio.
        """
        return _ler_sinonimos(path)[0]

    @staticmethod
    def load_expressions(path: Path) -> dict[tuple[str, ...], str]:
        """Uma expressão por linha ('dor abdominal'); vira token 'dor_abdominal'.

        A frase passa pelo mesmo ``tokenize`` do texto. Assim 'pós-operatório
        imediato' casa com os tokens pós, operatório e imediato.
        """
        return _ler_expressoes(path)[0]


@dataclass(frozen=True)
class ResumoDaLista:
    """O que a preparação leu de uma lista do estudo.

    Attributes:
        linha: Linha do console, com os itens lidos e as linhas de fora.
        avisos: Avisos sem o marcador e sem nenhuma forma da lista.
    """

    linha: str
    avisos: list[str]


def _e_um_token(form: str) -> bool:
    """Diz se o tokenizador pode formar a palavra, só com letras e sublinhado."""
    return tokenize(form) == [form]


def resumir_lista(option: str, path: str | Path) -> ResumoDaLista:
    """Conta o que uma lista do estudo traz e avisa o que não tem efeito.

    Args:
        option: ``stopwords``, ``synonyms`` ou ``expressions``.
        path: Arquivo da lista.

    Returns:
        A linha do console e os avisos: lista sem nenhum item e variante ou
        stopword que o tokenizador nunca forma, como "por exemplo" e "b12".

    Raises:
        ConfigError: se o arquivo não pode ser lido ou traz forma com ponto e
            vírgula.
    """
    avisos: list[str] = []
    if option == "stopwords":
        words = PreprocessConfig.load_stopwords(Path(path))
        fora = sum(not _e_um_token(word) for word in words)
        n_items = len(words) - fora
        if fora:
            avisos.append(MSG_STOPWORD_SEM_EFEITO.format(n=fora))
    elif option == "synonyms":
        synonyms, fora = _ler_sinonimos(path)
        compostas = sum(not _e_um_token(variant) for variant in synonyms)
        n_items = len(synonyms) - compostas
        fora += compostas
        if compostas:
            avisos.append(MSG_VARIANTE_COMPOSTA.format(n=compostas))
    else:
        expressions, fora = _ler_expressoes(path)
        n_items = len(expressions)
    if not n_items:
        avisos.append(MSG_LISTA_SEM_ITEM.format(opcao=option, dica=DICAS[option]))
    linhas = "linha" if fora == 1 else "linhas"
    return ResumoDaLista(
        f"{NOMES_DAS_LISTAS[option]}: {n_items} lidos, {fora} {linhas} de fora.",
        avisos,
    )


class Preprocessor:
    """Aplica léxico + configuração para obter as formas ativas de um texto."""

    def __init__(self, lexique: Lexique, config: PreprocessConfig | None = None) -> None:
        self.lex = lexique
        self.cfg = config or PreprocessConfig()
        self._expr_values = set(self.cfg.user_expressions.values())
        self._max_user_expr = max((len(k) for k in self.cfg.user_expressions), default=0)
        self._syn = self._resolve_synonym_chains(self.cfg.synonyms)
        self.lemma_states: dict[str, bool] | None = None

    def set_lemma_states(self, states: dict[str, bool] | None) -> None:
        """Fixa o estado de cada lema do dicionário para este corpus.

        Args:
            states: Lema do dicionário (antes dos sinônimos) e estado, como
                devolve ``corpus.build_lemma_states``. ``None`` volta à classe
                da própria forma.
        """
        self.lemma_states = states

    def _lemma_state(self, entry: LexEntry) -> bool:
        """Estado do lema da forma, ou o que a forma daria se fosse a primeira."""
        if self.lemma_states is not None and entry.lemme in self.lemma_states:
            return self.lemma_states[entry.lemme]
        return lemma_state_from_form(entry)

    @staticmethod
    def _resolve_synonym_chains(syn: dict[str, str]) -> dict[str, str]:
        """Resolve cadeias de sinônimos (a->b->c vira a->c), com guarda de ciclo."""
        resolved: dict[str, str] = {}
        for key in syn:
            seen, cur = set(), key
            while cur in syn and cur not in seen:
                seen.add(cur)
                cur = syn[cur]
            resolved[key] = cur
        return resolved

    # ------------------------------------------------------------ operações
    def apply_expressions(self, tokens: list[str]) -> list[str]:
        """Funde expressões do usuário (primeiro) e depois as do léxico."""
        return self.apply_expressions_grouped(tokens)[0]

    def apply_expressions_grouped(
        self, tokens: list[str]
    ) -> tuple[list[str], list[int]]:
        """Funde as expressões e conta quantos tokens cada grupo reúne.

        Os tokens saem iguais aos de ``apply_expressions``. A segmentação em
        UCEs usa a contagem para tratar a expressão como uma unidade só, como o
        IRaMuTeQ, sem perder a posição no texto.

        Args:
            tokens: Tokens de um trecho do texto, na ordem.

        Returns:
            Os tokens fundidos e, para cada um, quantos tokens da entrada ele
            reúne. A soma das contagens é ``len(tokens)``.
        """
        merged, sizes = merge_expressions(
            tokens, [1] * len(tokens), self.cfg.user_expressions, self._max_user_expr
        )
        return self.lex.apply_expressions_grouped(merged, sizes)

    def query_form(self, query: str) -> str:
        """Forma de busca de uma consulta do KWIC ou da árvore de palavras.

        A consulta passa pela NFKC e fica em minúsculas, como o texto. Quando
        tem duas ou mais palavras e elas formam uma expressão do usuário ou do
        léxico, a forma de busca é a expressão fundida ("plano de saúde" vira
        ``plano_de_saúde``). Nos demais casos é a consulta normalizada, e uma
        consulta multipalavra que não forma expressão não casa com nenhum
        token, como antes.

        Args:
            query: Consulta como veio da linha de comando.

        Returns:
            A forma a comparar com os tokens do texto.
        """
        normalized = normalize_text(query).lower().strip()
        parts = tokenize(normalized)
        merged = self.apply_expressions(parts)
        if len(parts) > 1 and len(merged) == 1:
            return merged[0]
        return normalized

    def lemma(self, token: str) -> str:
        lem = self.lex.lookup(token).lemme
        if lem in self._syn:
            return self._syn[lem]
        if token in self._syn:
            return self._syn[token]
        return lem

    def motivo_inativo(self, token: str) -> str | None:
        """Diz por que o token fica fora das formas ativas.

        Os filtros do usuário valem por forma e vêm antes, nesta ordem: marcador
        de anonimização, expressão do usuário, tamanho mínimo, stopword,
        advérbio e forma desconhecida. Depois vale o estado do lema do
        dicionário (RN-11), e não a classe da forma. O motivo é o do primeiro
        filtro que tira o token.

        Args:
            token: Forma do texto, já com as expressões fundidas.

        Returns:
            Um dos ``MOTIVOS_INATIVOS``, ou ``None`` se a forma entra como ativa.
        """
        prefix = self.cfg.anon_prefix
        if prefix and token.startswith(prefix) and not self.lex.is_known(token):
            return MOTIVO_ANON                 # marcador de anonimização
        if token in self._expr_values:        # expressão preservada = conteúdo
            return None
        if len(token) < self.cfg.min_token_len:
            return MOTIVO_TAMANHO_MINIMO
        entry = self.lex.lookup(token)
        lem = self.lemma(token)
        if token in self.cfg.stopwords or lem in self.cfg.stopwords:
            return MOTIVO_STOPWORD
        if not self.cfg.adverbs_active and entry.typ.startswith("adv"):
            return MOTIVO_ADVERBIO
        if not self.cfg.unknown_active and not self.lex.is_known(token):
            return MOTIVO_DESCONHECIDA
        return None if self._lemma_state(entry) else MOTIVO_SUPLEMENTAR

    def is_active(self, token: str) -> bool:
        """Indica se o token é forma ativa (sem motivo em ``motivo_inativo``).

        Args:
            token: Forma do texto, já com as expressões fundidas.

        Returns:
            Verdadeiro se a forma entra como ativa.
        """
        return self.motivo_inativo(token) is None

    def active_lemmas(self, text: str) -> list[str]:
        tokens = self.apply_expressions(tokenize(text))
        return [self.lemma(t) for t in tokens if self.is_active(t)]


def build_preprocessor(
    lexique: Lexique,
    stopwords_path: str | Path | None = None,
    synonyms_path: str | Path | None = None,
    expressions_path: str | Path | None = None,
    adverbs_active: bool = True,
    unknown_active: bool = True,
    min_token_len: int = 1,
    anon_prefix: str | None = None,
) -> Preprocessor:
    """Conveniência: monta um Preprocessor a partir de arquivos de configuração."""
    cfg = PreprocessConfig(
        stopwords=PreprocessConfig.load_stopwords(stopwords_path) if stopwords_path else frozenset(),
        synonyms=PreprocessConfig.load_synonyms(synonyms_path) if synonyms_path else {},
        user_expressions=PreprocessConfig.load_expressions(expressions_path) if expressions_path else {},
        adverbs_active=adverbs_active,
        unknown_active=unknown_active,
        min_token_len=min_token_len,
        # os tokens são minúsculos
        anon_prefix=anon_prefix.lower() if anon_prefix else anon_prefix,
    )
    return Preprocessor(lexique, cfg)


def load_preprocessor(info: dict, lexique: Lexique) -> Preprocessor:
    """Reconstrói o Preprocessor a partir do bloco 'preprocess' do prepared.json.

    Garante que KWIC, sentimento e LDA usem o MESMO pré-processamento da matriz.
    """
    cfg = info.get("preprocess", {}) or {}
    return build_preprocessor(
        lexique,
        stopwords_path=cfg.get("stopwords"),
        synonyms_path=cfg.get("synonyms"),
        expressions_path=cfg.get("expressions"),
        adverbs_active=cfg.get("adverbs_active", True),
        unknown_active=cfg.get("unknown_active", True),
        min_token_len=cfg.get("min_token_len", 1),
        anon_prefix=cfg.get("anon_prefix"),
    )
