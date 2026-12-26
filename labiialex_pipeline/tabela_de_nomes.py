"""Reconhece a tabela que liga marcador de anonimização a nome real (RN-45).

Quem anonimiza à mão troca o nome por um marcador (``anonmae``) e guarda numa
tabela quem é quem. Se ela fica na pasta do corpus, os nomes entram na análise.
O critério para parar é estrito, porque transcrição e planilha anonimizadas
também têm o marcador ao lado do texto. No caso duvidoso, a preparação só avisa.
"""

from __future__ import annotations

import enum
import re
import unicodedata
from collections.abc import Iterable, Sequence

#: Marcador: ``anon`` e letras, com número ou outra parte colada por traço.
#: "anonimo" e "anonimizado" são palavras comuns, escritas sem acento.
_MARCADOR = (
    r"(?i:anon(?!im)[^\W_]*)(?:[-_.][a-zà-ÿ0-9][^\W_]*|\s+\d+(?!\w))*"
)
_SO_MARCADOR = re.compile(rf"\W*{_MARCADOR}\W*")
_NO_COMECO = re.compile(rf"^[\W\d_]*{_MARCADOR}(?!\w)")
_NO_FIM = re.compile(rf"(?<!\w){_MARCADOR}\W*$")
#: Dois marcadores na mesma célula ("anonmae, anonesposa").
_ENTRE_MARCADORES = re.compile(r"\s*[,/;+]\s*|\s+e\s+")
#: Título da coluna que diz que ali está o marcador.
_TITULO_MARCADOR = frozenset(
    {"marcador", "marcadores", "pseudonimo", "pseudonimos", "codinome"}
)
#: Papel ou comentário entre parênteses ao lado do marcador ("anonmae (mãe)").
_PARENTESES = re.compile(r"\([^)]*\)")
#: O que separa o marcador do nome.
_LIGACAO = " \t:=,;|/<>\u2192\u2013\u2014-\"'"
#: Ligação que a transcrição também usa entre quem fala e a fala.
_LIGACAO_DE_FALA = re.compile(r"^\s*(?:\([^)]*\))?\s*[:\t\u2013\u2014-]")
_CELULAS = re.compile(r"[;|\t]")

_PALAVRA_DE_NOME = re.compile(r"[^\W\d_]+(?:['\u2019-][^\W\d_]+)*|[^\W\d_]\.")
_NO_MEIO_DO_NOME = frozenset({"de", "da", "do", "das", "dos", "e"})
#: Mais palavras do que isto não é nome de pessoa.
_MAX_PALAVRAS_DO_NOME: int = 6
#: Mais palavras do que isto numa célula, em média, é fala.
_MAX_PALAVRAS_DA_CELULA: int = 8
#: Linhas de marcador e nome que bastam para um texto ser uma tabela.
_MIN_DE_PARES: int = 2

_TITULO_NOME = frozenset({"nome", "nomes", "name", "names"})
#: Título de quem o marcador substitui. Profissão e cidade ficam de fora.
_TITULO_DE_QUEM = frozenset({
    "participante", "participantes", "paciente", "pacientes", "pessoa", "pessoas",
    "entrevistado", "entrevistada", "entrevistados", "crianca", "criancas",
})
_COMPLEMENTO_DE_NOME = _TITULO_DE_QUEM | {
    "real", "reais", "verdadeiro", "verdadeiros", "original", "originais",
    "completo", "completos", "proprio", "proprios", "civil", "social", "full",
    "sobrenome", "do", "da", "de", "dos", "das", "e", "o", "a", "mae",
    "maes", "pai", "pais", "familiar", "responsavel", "acompanhante",
    "profissional",
}


class Indicio(enum.Enum):
    """O que o arquivo parece ser."""

    NENHUM = "nenhum"
    DUVIDA = "duvida"
    TABELA = "tabela"


def _nfc(texto: str) -> str:
    return unicodedata.normalize("NFC", texto)


def _contar_palavras(texto: str) -> int:
    return len(re.findall(r"[^\W\d_]+", texto))


def _maioria(quantos: int, total: int) -> bool:
    return 2 * quantos > total


def _e_marcador(celula: str) -> bool:
    """Célula que só tem marcador, um ou mais."""
    return bool(celula.strip()) and all(
        _SO_MARCADOR.fullmatch(parte) for parte in _ENTRE_MARCADORES.split(celula)
    )


def _parece_nome(texto: str) -> bool:
    """Só palavras com maiúscula, sem número nem pontuação de frase."""
    palavras = texto.split()
    return 0 < len(palavras) <= _MAX_PALAVRAS_DO_NOME and all(
        _PALAVRA_DE_NOME.fullmatch(palavra) is not None and (
            palavra[0].isupper()
            or (palavra in _NO_MEIO_DO_NOME and 0 < i < len(palavras) - 1))
        for i, palavra in enumerate(palavras)
    ) and texto[-1:] != "."


def _so_nomes(textos: Sequence[str]) -> bool:
    """Diz se a maioria parece nome próprio."""
    return _maioria(sum(map(_parece_nome, textos)), len(textos))


def _tem_nomes(textos: Sequence[str]) -> bool:
    """Diz se a maioria parece nome próprio, sem um valor que se repete.

    "Feminino" e "Sim" têm maiúscula, mas voltam muitas vezes numa coluna.
    """
    nomes = [texto for texto in textos if _parece_nome(texto)]
    return _so_nomes(textos) and _maioria(
        len({nome.casefold() for nome in nomes}), len(nomes))


def _tem_nome_completo(textos: Sequence[str]) -> bool:
    """Diz se a maioria é nome próprio com duas palavras ou mais.

    Frase toda em maiúsculas ("COMIDA FRIA") tem a mesma cara e não conta.
    """
    return _maioria(
        sum(" " in texto and _parece_nome(texto) and not texto.isupper()
            for texto in textos), len(textos))


def _par_da_linha(linha: str) -> tuple[str, str, bool] | None:
    """Separa a linha que tem um marcador numa ponta.

    Args:
        linha: Linha do texto, em NFC.

    Returns:
        O marcador, o que está ao lado e se a linha pode ser de transcrição, com
        quem fala antes da fala, ou None quando a linha não tem marcador e algo
        com letra ao lado.
    """
    celulas = [c.strip(" \"'") for c in _CELULAS.split(linha) if c.strip(" \"'")]
    marcadores = [c for c in celulas if _e_marcador(c)]
    outras = [c for c in celulas if not _e_marcador(c)]
    if marcadores and outras:
        ao_lado = next((c for c in outras if _parece_nome(c)), " ".join(outras))
        return marcadores[0].casefold(), ao_lado, "\t" in linha
    achado = _NO_COMECO.search(linha)
    de_fala = False
    if achado:
        resto = linha[achado.end():]
        de_fala = _LIGACAO_DE_FALA.match(resto) is not None
    else:
        achado = _NO_FIM.search(linha)
        if not achado:
            return None
        resto = linha[:achado.start()]
    ao_lado = _PARENTESES.sub(" ", resto).strip(_LIGACAO)
    if not re.search(r"[^\W\d_]", ao_lado):
        return None
    return achado.group().strip().casefold(), ao_lado, de_fala


def _juntar_marcador_sozinho(linhas: Sequence[str]) -> list[str]:
    """Junta o marcador sozinho na linha com a linha seguinte."""
    juntas: list[str] = []
    espera = ""
    for linha in linhas:
        if espera:
            juntas.append(f"{espera}\t{linha}")
            espera = ""
        elif _e_marcador(linha):
            espera = linha
        else:
            juntas.append(linha)
    return juntas + ([espera] if espera else [])


def _ler_linhas(linhas: Sequence[str]) -> Indicio:
    """Classifica o texto lido numa direção (marcador antes do que o segue)."""
    unidades = _juntar_marcador_sozinho(linhas)
    pares = [par for par in map(_par_da_linha, unidades) if par]
    if len(pares) < _MIN_DE_PARES or not _maioria(len(pares), len(unidades)):
        return Indicio.NENHUM
    ao_lado = [par[1] for par in pares]
    if _tem_nome_completo(ao_lado):
        return Indicio.TABELA
    if _so_nomes(ao_lado) and not (
        any(par[2] for par in pares) or all(map(str.isupper, ao_lado))
    ):
        return Indicio.TABELA
    curtos = all(
        _contar_palavras(texto) <= _MAX_PALAVRAS_DA_CELULA
        and texto[-1] not in ".!?\u2026" for texto in ao_lado
    )
    # quem fala volta a falar, e na tabela cada marcador tem a sua linha
    um_de_cada = len({par[0] for par in pares}) == len(pares)
    return Indicio.DUVIDA if curtos and um_de_cada else Indicio.NENHUM


def classificar_texto(texto: str) -> Indicio:
    """Diz se um documento de texto é uma tabela de marcador e nome.

    Args:
        texto: Texto do documento.

    Returns:
        ``TABELA`` quando a maioria das linhas, e ao menos 2, liga um marcador a
        um nome completo, ou a um nome próprio por um sinal que a transcrição
        não usa. ``DUVIDA`` quando liga cada marcador, uma vez só, a um texto
        curto sem ponto final.
    """
    linhas = [linha for linha in _nfc(texto).splitlines() if linha.strip()]
    achados = {_ler_linhas(linhas), _ler_linhas(linhas[::-1])}
    for indicio in (Indicio.TABELA, Indicio.DUVIDA):
        if indicio in achados:
            return indicio
    return Indicio.NENHUM


def _palavras_do_titulo(titulo: str) -> list[str]:
    """Palavras do título da coluna, sem acento e em minúsculas."""
    sem_acento = "".join(
        c for c in unicodedata.normalize("NFD", titulo.casefold())
        if not unicodedata.combining(c)
    )
    return re.findall(r"[^\W\d_]+", sem_acento)


def _titulo_de_nome(titulo: str) -> bool:
    """Título de nome de pessoa: "nome", "nome real", "nome do paciente"."""
    palavras = set(_palavras_do_titulo(titulo))
    return bool(palavras & _TITULO_NOME) and palavras <= (
        _TITULO_NOME | _COMPLEMENTO_DE_NOME)


def _e_fala(celulas: Sequence[str]) -> bool:
    """Células compridas, em média, são fala."""
    return sum(map(_contar_palavras, celulas)) > (
        _MAX_PALAVRAS_DA_CELULA * len(celulas))


def _classificar_coluna(
    titulo: str, celulas: Sequence[str], ao_lado_de_marcador: bool, tem_fala: bool,
) -> Indicio:
    """Classifica a coluna que está ao lado da coluna de marcador.

    Profissão, parentesco e lugar têm a mesma cara de um nome, então só o título
    ou a falta de fala na planilha dão certeza.
    """
    if _e_fala(celulas) or not any(map(_contar_palavras, celulas)):
        return Indicio.NENHUM
    # na planilha com um título antes do cabeçalho, ele vira a primeira célula
    if _titulo_de_nome(titulo) or _titulo_de_nome(celulas[0]):
        return Indicio.TABELA
    if ao_lado_de_marcador and _so_nomes(celulas) and not all(
            map(str.isupper, celulas)):
        de_quem = _TITULO_DE_QUEM.issuperset(_palavras_do_titulo(titulo))
        if not tem_fala or (de_quem and _tem_nome_completo(celulas)):
            return Indicio.TABELA
    if _tem_nomes(celulas) and _tem_nome_completo(celulas):
        return Indicio.DUVIDA
    return Indicio.NENHUM


def classificar_planilha(
    titulos: Sequence[str], colunas: Sequence[Iterable[str]],
) -> Indicio:
    """Diz se uma planilha é uma tabela de marcador e nome.

    Args:
        titulos: Títulos das colunas.
        colunas: Células de cada coluna, como texto.

    Returns:
        ``TABELA`` quando uma coluna é de marcador e outra, de células curtas, tem
        título de nome de pessoa. Vale também a coluna de nomes próprios ao lado
        da que se chama "marcador", ou sozinha com ela num arquivo sem cabeçalho,
        desde que nenhuma coluna seja de fala. Com fala, a coluna de nomes tem de
        se chamar "paciente", "participante" ou parecido e trazer nomes completos.
        ``DUVIDA`` quando os nomes completos, sem repetir, estão numa coluna que
        pode ser de outra coisa.
    """
    titulos = [_nfc(titulo) for titulo in titulos]
    sem_titulo = any(map(_e_marcador, titulos))
    cheias = {}
    for posicao, coluna in enumerate(colunas):
        celulas = [_nfc(c).strip() for c in coluna if c.strip()]
        if sem_titulo and titulos[posicao].strip():
            celulas.insert(0, titulos[posicao].strip())
        if celulas:
            cheias[posicao] = celulas
    if len(cheias) == 1:
        (posicao, celulas), = cheias.items()
        return classificar_texto("\n".join([titulos[posicao], *celulas]))
    de_marcador = {
        posicao for posicao, celulas in cheias.items()
        if _maioria(sum(map(_e_marcador, celulas)), len(celulas))
    }
    if not de_marcador:
        return Indicio.NENHUM
    ao_lado_de_marcador = (sem_titulo and len(cheias) == 2) or any(
        _TITULO_MARCADOR.intersection(_palavras_do_titulo(titulos[posicao]))
        for posicao in de_marcador)
    # ao lado da fala, a coluna curta pode ser a profissão ou a cidade de quem fala
    tem_fala = any(map(_e_fala, cheias.values()))
    achados = {
        _classificar_coluna(
            titulos[posicao], celulas, ao_lado_de_marcador, tem_fala)
        for posicao, celulas in cheias.items() if posicao not in de_marcador
    }
    for indicio in (Indicio.TABELA, Indicio.DUVIDA):
        if indicio in achados:
            return indicio
    return Indicio.NENHUM
