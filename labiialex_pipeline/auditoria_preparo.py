"""Auditoria da preparação: quantos tokens ficaram fora da matriz e por quê.

Definição própria do projeto. O IRaMuTeQ 0.8a7 não registra o que a limpeza
tirou, e o ``corpus_preparation_audit.py`` do labiia_lex 1.20.1 registra só os
candidatos e as decisões de expressão e de entidade. Aqui a auditoria conta,
sobre as UCEs já segmentadas, cada token pelo motivo do
``Preprocessor.motivo_inativo`` (a mesma cascata do ``is_active``), as formas
ativas abaixo do ``min_freq``, as UCEs sem forma retida, os sinônimos
aplicados e as expressões fundidas, do usuário e do léxico.

O resultado só traz contagens e formas isoladas, nunca contexto, texto corrido
ou caminho. Para os motivos ``anon`` e ``desconhecida`` vão só as contagens,
porque as formas podem trazer nome de pessoa que escapou da anonimização. Pelo
mesmo motivo, a lista do ``tamanho_minimo`` traz só formas do dicionário.
"""

from __future__ import annotations

import json
import unicodedata
from collections import Counter
from collections.abc import Callable, Mapping, Sequence

from .corpus import Uce, Uci, text_tokens_by_clause
from .errors import PipelineError
from .lexique import merge_expressions
from .preprocess import (
    MOTIVO_ANON,
    MOTIVO_DESCONHECIDA,
    MOTIVO_TAMANHO_MINIMO,
    MOTIVOS_INATIVOS,
    Preprocessor,
)

#: Nome do arquivo gravado na raiz da pasta da preparação.
NOME_ARQUIVO_AUDITORIA: str = "auditoria_preparo.json"
#: Itens de cada lista de mais frequentes.
N_ITENS_AUDITORIA: int = 20
#: Motivos que levam só contagens, sem as formas (podem trazer nome de pessoa).
MOTIVOS_SO_CONTAGEM: frozenset[str] = frozenset({MOTIVO_ANON, MOTIVO_DESCONHECIDA})
#: Motivos cuja lista traz só formas do dicionário. A forma curta fora dele pode
#: ser nome de pessoa ("zé", "ana") e vai só na contagem ``fora_do_dicionario``.
MOTIVOS_SO_DICIONARIO_NA_LISTA: frozenset[str] = frozenset({MOTIVO_TAMANHO_MINIMO})
#: Normalização Unicode da chave de desempate das listas.
FORMA_DO_DESEMPATE: str = "NFC"
#: Origem de cada expressão fundida.
ORIGEM_USUARIO: str = "usuario"
ORIGEM_LEXICO: str = "lexico"
#: Chaves do JSON da auditoria, também lidas pelo ``report.py``.
CHAVE_ITENS_POR_LISTA: str = "itens_por_lista"
CHAVE_TOKENS: str = "tokens"
CHAVE_TOTAL: str = "total"
CHAVE_ATIVOS: str = "ativos"
CHAVE_MOTIVOS: str = "motivos"
CHAVE_OCORRENCIAS: str = "ocorrencias"
CHAVE_FORMAS: str = "formas"
CHAVE_MAIS_FREQUENTES: str = "mais_frequentes"
CHAVE_FORMA: str = "forma"
CHAVE_FORA_DO_DICIONARIO: str = "fora_do_dicionario"
CHAVE_ABAIXO_DO_MIN_FREQ: str = "abaixo_do_min_freq"
CHAVE_MIN_FREQ: str = "min_freq"
CHAVE_UCES: str = "uces"
CHAVE_SEM_FORMA_RETIDA: str = "sem_forma_retida"
CHAVE_SINONIMOS: str = "sinonimos"
CHAVE_PARES: str = "pares"
CHAVE_VARIANTE: str = "variante"
CHAVE_CANONICO: str = "canonico"
CHAVE_EXPRESSOES: str = "expressoes"
#: Indentação do JSON gravado.
INDENTACAO_JSON: int = 2


def ordenar_contagens(contagens: Mapping[str, int]) -> list[tuple[str, int]]:
    """Ordena as formas por contagem decrescente e, no empate, pela forma.

    O desempate compara as formas depois da NFC, por ponto de código. Assim a
    mesma forma em NFC ou em NFD fica no mesmo lugar, qualquer que seja a
    ordem em que as contagens foram montadas.

    Args:
        contagens: Forma e número de ocorrências.

    Returns:
        Os pares (forma, ocorrências), na ordem da auditoria.
    """
    return sorted(
        contagens.items(),
        key=lambda par: (-par[1], unicodedata.normalize(FORMA_DO_DESEMPATE, par[0])),
    )


def _mais_frequentes(contagens: Mapping[str, int]) -> list[dict[str, object]]:
    """Os ``N_ITENS_AUDITORIA`` primeiros pares, como lista de objetos JSON."""
    return [
        {CHAVE_FORMA: forma, CHAVE_OCORRENCIAS: n}
        for forma, n in ordenar_contagens(contagens)[:N_ITENS_AUDITORIA]
    ]


def contar_motivos(
    uces: Sequence[Uce], processor: Preprocessor,
) -> tuple[Counter[str], dict[str, Counter[str]]]:
    """Conta os tokens ativos e os de cada motivo de ficar fora.

    Args:
        uces: UCEs segmentadas com o mesmo ``processor``.
        processor: Pré-processador da preparação, com o mapa de estado do lema.

    Returns:
        As ocorrências de cada forma ativa e, por motivo (todos os
        ``MOTIVOS_INATIVOS``, na ordem da cascata), as ocorrências de cada
        forma de superfície.

    Raises:
        PipelineError: se os tokens ativos de uma UCE não batem com os lemas
            ativos dela (o pré-processador não é o da segmentação). A mensagem
            dá a posição da UCE na ordem do corpus, sem o id.
    """
    ativos: Counter[str] = Counter()
    por_motivo: dict[str, Counter[str]] = {m: Counter() for m in MOTIVOS_INATIVOS}
    for posicao, uce in enumerate(uces, start=1):
        n_ativos = 0
        for token in uce.tokens:
            motivo = processor.motivo_inativo(token)
            if motivo is None:
                ativos[token] += 1
                n_ativos += 1
            else:
                por_motivo[motivo][token] += 1
        if n_ativos != len(uce.active_lemmas):
            raise PipelineError(
                f"Auditoria da preparação: na UCE {posicao} na ordem do corpus, "
                f"{n_ativos} tokens ativos e {len(uce.active_lemmas)} lemas "
                "ativos. O pré-processador não é o da segmentação."
            )
    return ativos, por_motivo


def par_do_sinonimo(token: str, processor: Preprocessor) -> tuple[str, str] | None:
    """Variante e canônico do sinônimo que o ``Preprocessor.lemma`` aplica.

    Segue a ordem do ``lemma``: primeiro o lema do dicionário, depois o próprio
    token. Há substituição quando o resultado do ``lemma`` difere do lema do
    dicionário.

    Args:
        token: Forma do texto, já com as expressões fundidas.
        processor: Pré-processador com os sinônimos do estudo.

    Returns:
        A variante (a chave do arquivo de sinônimos que casou) e o canônico, ou
        ``None`` quando nenhum sinônimo muda o lema.
    """
    lema = processor.lex.lookup(token).lemme
    canonico = processor.lemma(token)
    if canonico == lema:
        return None
    variante = lema if lema in processor.cfg.synonyms else token
    return variante, canonico


def contar_sinonimos(
    uces: Sequence[Uce], processor: Preprocessor,
) -> Counter[tuple[str, str]]:
    """Conta as substituições por sinônimo entre os tokens ativos.

    Args:
        uces: UCEs segmentadas com o mesmo ``processor``.
        processor: Pré-processador da preparação.

    Returns:
        Ocorrências de cada par (variante, canônico).
    """
    pares: Counter[tuple[str, str]] = Counter()
    for uce in uces:
        for token in uce.tokens:
            if processor.motivo_inativo(token) is not None:
                continue
            par = par_do_sinonimo(token, processor)
            if par is not None:
                pares[par] += 1
    return pares


class _ContadorDeFusoes:
    """Pré-processador de fachada que conta as fusões de cada origem.

    O ``corpus.text_tokens_by_clause`` só chama ``apply_expressions_grouped``.
    A fachada funde primeiro as expressões do usuário e depois as do léxico,
    como o ``Preprocessor``, conta cada token fundido que chega ao fim numa
    origem só e devolve o resultado do próprio ``Preprocessor``.
    """

    def __init__(self, processor: Preprocessor) -> None:
        self._processor = processor
        self._maior_do_usuario = max(
            (len(k) for k in processor.cfg.user_expressions), default=0)
        self.usuario: Counter[str] = Counter()
        self.lexico: Counter[str] = Counter()

    def __getattr__(self, nome: str) -> object:
        """Para a auditoria se o corte chamar um método que a fachada não tem.

        Raises:
            PipelineError: para todo atributo público ausente, sem nome de
                documento na mensagem.
            AttributeError: para os atributos especiais (``__nome__``), que
                ``copy`` e ``hasattr`` consultam.
        """
        if nome.startswith("__"):
            raise AttributeError(nome)
        raise PipelineError(
            "Auditoria da preparação: o corte em UCEs chamou o método "
            f"{nome} do pré-processador, que a contagem de expressões não tem."
        )

    def apply_expressions_grouped(
        self, tokens: list[str],
    ) -> tuple[list[str], list[int]]:
        """Funde como o ``Preprocessor`` e conta as fusões de cada origem.

        Cada token final conta uma vez: no léxico, se o passo do léxico juntou
        mais de um token, senão no usuário, se o passo do usuário o juntou. A
        fusão do usuário que o léxico engole conta só no léxico.
        """
        do_usuario, grupos_do_usuario = merge_expressions(
            tokens, [1] * len(tokens), self._processor.cfg.user_expressions,
            self._maior_do_usuario)
        finais, grupos_do_lexico = self._processor.lex.apply_expressions_grouped(
            do_usuario, [1] * len(do_usuario))
        inicio = 0
        for token, n in zip(finais, grupos_do_lexico):
            if n > 1:
                self.lexico[token] += 1
            elif grupos_do_usuario[inicio] > 1:
                self.usuario[token] += 1
            inicio += n
        resultado = self._processor.apply_expressions_grouped(tokens)
        if resultado[0] != finais:
            raise PipelineError(
                "Auditoria da preparação: a recontagem das expressões não deu "
                "os tokens do pré-processador."
            )
        return resultado


def contar_expressoes(
    ucis: Sequence[Uci], processor: Preprocessor,
) -> dict[str, Counter[str]]:
    """Conta as expressões fundidas, do usuário e do léxico.

    Refaz a fusão sobre o texto de cada UCI pelas mesmas unidades da
    segmentação (``text_tokens_by_clause``) e confere que os tokens são os das
    UCEs dela, em ordem.

    Args:
        ucis: UCIs da preparação, com as UCEs em ``uci.uces``.
        processor: Pré-processador da preparação.

    Returns:
        Para ``usuario`` e ``lexico``, as ocorrências de cada expressão.

    Raises:
        PipelineError: se os tokens refeitos de um documento não são os das
            UCEs dele. A mensagem dá a posição do documento, sem o nome.
    """
    contador = _ContadorDeFusoes(processor)
    for posicao, uci in enumerate(ucis, start=1):
        tokens, _ = text_tokens_by_clause(uci.text, contador)  # type: ignore[arg-type]
        das_uces = [t for uce in uci.uces for t in uce.tokens]
        if tokens != das_uces:
            raise PipelineError(
                f"Auditoria da preparação: no documento {posicao} na ordem do "
                "corpus, os tokens refeitos não são os das UCEs."
            )
    return {ORIGEM_USUARIO: contador.usuario, ORIGEM_LEXICO: contador.lexico}


def _bloco_do_motivo(
    motivo: str, contagens: Counter[str], conhecida: Callable[[str], bool],
) -> dict[str, object]:
    """Ocorrências, formas distintas e, fora de anon e desconhecida, a lista.

    No ``tamanho_minimo``, a lista traz só as formas que o dicionário conhece, e
    as demais entram só na contagem ``fora_do_dicionario``.
    """
    bloco: dict[str, object] = {
        CHAVE_OCORRENCIAS: sum(contagens.values()), CHAVE_FORMAS: len(contagens),
    }
    if motivo in MOTIVOS_SO_CONTAGEM:
        return bloco
    listadas: Mapping[str, int] = contagens
    if motivo in MOTIVOS_SO_DICIONARIO_NA_LISTA:
        fora = {f: n for f, n in contagens.items() if not conhecida(f)}
        bloco[CHAVE_FORA_DO_DICIONARIO] = {
            CHAVE_FORMAS: len(fora), CHAVE_OCORRENCIAS: sum(fora.values()),
        }
        listadas = {f: n for f, n in contagens.items() if conhecida(f)}
    bloco[CHAVE_MAIS_FREQUENTES] = _mais_frequentes(listadas)
    return bloco


def _bloco_dos_sinonimos(pares: Counter[tuple[str, str]]) -> dict[str, object]:
    """Ocorrências substituídas, pares distintos e os pares mais frequentes."""
    por_variante: Counter[str] = Counter()
    canonico: dict[str, str] = {}
    for (variante, destino), n in pares.items():
        por_variante[variante] += n
        canonico[variante] = destino
    return {
        CHAVE_OCORRENCIAS: sum(pares.values()),
        CHAVE_PARES: len(pares),
        CHAVE_MAIS_FREQUENTES: [
            {CHAVE_VARIANTE: v, CHAVE_CANONICO: canonico[v], CHAVE_OCORRENCIAS: n}
            for v, n in ordenar_contagens(por_variante)[:N_ITENS_AUDITORIA]
        ],
    }


def _bloco_das_expressoes(
    por_origem: Mapping[str, Counter[str]],
) -> dict[str, object]:
    """Ocorrências no total e, por origem, ocorrências, formas e a lista."""
    bloco: dict[str, object] = {
        CHAVE_OCORRENCIAS: sum(sum(c.values()) for c in por_origem.values()),
    }
    for origem in (ORIGEM_USUARIO, ORIGEM_LEXICO):
        contagens = por_origem[origem]
        bloco[origem] = {
            CHAVE_OCORRENCIAS: sum(contagens.values()),
            CHAVE_FORMAS: len(contagens),
            CHAVE_MAIS_FREQUENTES: _mais_frequentes(contagens),
        }
    return bloco


def _bloco_da_matriz(uces: Sequence[Uce], min_freq: int) -> dict[str, object]:
    """Formas ativas abaixo do ``min_freq`` e UCEs sem forma retida."""
    frequencia: Counter[str] = Counter()
    for uce in uces:
        frequencia.update(uce.active_lemmas)
    abaixo = {f: n for f, n in frequencia.items() if n < min_freq}
    retidas = {f for f, n in frequencia.items() if n >= min_freq}
    sem_forma = sum(1 for uce in uces if not retidas.intersection(uce.active_lemmas))
    return {
        CHAVE_ABAIXO_DO_MIN_FREQ: {
            CHAVE_MIN_FREQ: min_freq, CHAVE_FORMAS: len(abaixo),
            CHAVE_OCORRENCIAS: sum(abaixo.values()),
        },
        CHAVE_UCES: {CHAVE_TOTAL: len(uces), CHAVE_SEM_FORMA_RETIDA: sem_forma},
    }


def auditar_preparo(
    ucis: Sequence[Uci], processor: Preprocessor, min_freq: int,
) -> dict[str, object]:
    """Monta a auditoria da preparação.

    Args:
        ucis: UCIs da preparação, já segmentadas pelo ``processor`` (as UCEs
            em ``uci.uces``).
        processor: Pré-processador da preparação, com o mapa de estado do lema.
        min_freq: Frequência mínima da matriz.

    Returns:
        O conteúdo do ``auditoria_preparo.json``: tokens no total e ativos,
        ocorrências e formas por motivo (a soma das ocorrências por motivo
        mais as ativas é o total), formas abaixo do ``min_freq``, UCEs sem
        forma retida, sinônimos aplicados e expressões fundidas.

    Raises:
        PipelineError: se a recontagem não bate com as UCEs.
    """
    uces = [uce for uci in ucis for uce in uci.uces]
    ativos, por_motivo = contar_motivos(uces, processor)
    expressoes = contar_expressoes(ucis, processor)
    n_ativos = sum(ativos.values())
    total = n_ativos + sum(sum(c.values()) for c in por_motivo.values())
    return {
        CHAVE_ITENS_POR_LISTA: N_ITENS_AUDITORIA,
        CHAVE_TOKENS: {CHAVE_TOTAL: total, CHAVE_ATIVOS: n_ativos},
        CHAVE_MOTIVOS: {
            m: _bloco_do_motivo(m, por_motivo[m], processor.lex.is_known)
            for m in MOTIVOS_INATIVOS
        },
        **_bloco_da_matriz(uces, min_freq),
        CHAVE_SINONIMOS: _bloco_dos_sinonimos(contar_sinonimos(uces, processor)),
        CHAVE_EXPRESSOES: _bloco_das_expressoes(expressoes),
    }


def auditoria_em_json(auditoria: Mapping[str, object]) -> str:
    """Texto do ``auditoria_preparo.json`` (UTF-8 sem escape, fim de linha).

    Args:
        auditoria: Resultado de ``auditar_preparo``.

    Returns:
        O JSON indentado, com as chaves na ordem da auditoria.
    """
    return json.dumps(auditoria, ensure_ascii=False, indent=INDENTACAO_JSON) + "\n"
