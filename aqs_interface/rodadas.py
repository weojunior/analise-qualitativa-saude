"""Rodadas de um estudo: criar, achar, ler e mudar.

Uma rodada da interface é uma pasta em ``rodadas/`` com ``rodada.json``,
``listas/``, ``saida/`` e ``registros/``. Pasta do estudo com ``prepared.json``
fora de ``rodadas/`` é rodada feita no terminal, só para leitura.
"""

from __future__ import annotations

import re
import shutil
import threading
import unicodedata
from collections.abc import Collection
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from labiialex_pipeline.errors import PipelineError
from labiialex_pipeline.manifesto import agora_iso, sha256_arquivo

from . import catalogo, listas, preparo
from .arquivos import copiar_para_seguranca, gravar_json, ler_json
from .corpus import NIVEL_AVISO, montar_problema
from .erros import (
    Conflito,
    DadosInvalidos,
    NaoEncontrado,
    RequisicaoInvalida,
)
from .estudos import PASTA_DAS_RODADAS, PASTA_DE_COPIAS, RAIZ, Estudo
from .tabelas import ler_csv

ARQUIVO_DA_RODADA = "rodada.json"
PASTA_DAS_LISTAS = "listas"
PASTA_DAS_APLICADAS = ".aplicadas"
PASTA_DA_SAIDA = "saida"
PASTA_DOS_REGISTROS = "registros"
PASTA_DO_TESTE = "teste_classes"
ARQUIVO_ANTERIOR = "preparacao_anterior.json"
CLASSES_DA_CHD = "chd/chd_classes.csv"
LETRAS_DA_DIVISAO = 12
#: Quantos dos ``nomes_guardados`` a pessoa já mandou tirar da tela.
CHAVE_DOS_DISPENSADOS = "nomes_dispensados"
CAMPOS_QUE_MUDAM = frozenset({
    "nome", "notas", "opcoes", "nomes_classes", "divisao",
    "dispensar_nomes_antigos",
})
MSG_DIVISAO_MUDOU = (
    "As classes mudaram depois que esta tela abriu. Recarregue para ver as novas."
)
MANIFESTO_DA_CHD = "chd/manifesto_chd.json"

PREFIXO_DO_TERMINAL = "ext:"
NIVEIS_DO_TERMINAL = 2
NOME_DA_PRIMEIRA = "Calibração"
STOPWORDS_INICIAIS = RAIZ / "config_med" / "stopwords.txt"
MAX_NOME = 120
MAX_SLUG = 40
MAX_NOTAS = 20_000
#: Controle, direção do texto, separador de linha e metade de par UTF-16.
CATEGORIAS_INVISIVEIS = frozenset({"Cc", "Cf", "Cs", "Zl", "Zp"})
#: ``classe_py`` do trecho que ficou sem classe.
FORA_DAS_CLASSES = "0"
CABECALHO_VAZIO = {listas.SINONIMOS: "variante,canonico\n", listas.EXPRESSOES: ""}
#: Chave de cada lista no ``prepared.json`` e no manifesto, e a opção do script.
CHAVE_DA_LISTA = {listas.STOPWORDS: "stopwords", listas.SINONIMOS: "synonyms",
                  listas.EXPRESSOES: "expressions"}

MSG_TERMINAL = (
    "Esta rodada foi feita no terminal e a interface só lê. Crie uma rodada nova "
    "a partir dela."
)
MSG_CONGELADA = (
    "Esta rodada já tem análise. Crie uma rodada nova para mudar as listas ou a "
    "preparação."
)

#: Nome da cópia do ``rodada.json`` que estava danificado.
CHAVE_DA_COPIA = "copia_do_danificado"
MSG_FICHA_DANIFICADA = (
    "O arquivo rodada.json está danificado. O nome, as notas, as opções e os nomes "
    "das classes desta rodada não puderam ser lidos. Quando você mudar algo, uma "
    "cópia dele fica em {pasta}."
)
MSG_FICHA_REFEITA = (
    "O arquivo rodada.json estava danificado e foi refeito. O que havia nele está "
    "em {copia}."
)
MSG_LISTA_PERDIDA = "A lista usada nesta rodada não está mais no lugar."
MSG_LISTA_SEM_REGISTRO = (
    "Esta rodada não guarda o registro da lista. Não dá para conferir se ela mudou "
    "depois."
)
MSG_AO_DERIVAR = (
    "Esta rodada usou arquivos que não estão mais no lugar: {listas}. A rodada nova "
    "começa sem esses itens."
)
#: Nome de cada lista nas frases.
NOME_DA_LISTA = {listas.STOPWORDS: "a lista de palavras tiradas",
                 listas.SINONIMOS: "a lista de sinônimos",
                 listas.EXPRESSOES: "a lista de expressões"}

#: Protege ler, mudar e gravar o ``rodada.json`` entre os pedidos.
TRAVA = threading.RLock()


@dataclass(frozen=True)
class Rodada:
    """Uma rodada de um estudo.

    Attributes:
        id: nome da pasta, ou ``ext:`` e o caminho relativo.
        pasta: pasta da rodada.
        saida: pasta com as saídas do pipeline.
        do_terminal: se foi feita fora da interface.
        corpus: pasta do corpus do estudo aberto.
    """

    id: str
    pasta: Path
    saida: Path
    do_terminal: bool
    corpus: Path

    @property
    def registros(self) -> Path:
        """Pasta dos registros de tarefa."""
        return self.pasta / PASTA_DOS_REGISTROS

    @property
    def aplicadas(self) -> Path:
        """Pasta com as cópias das listas usadas nas preparações."""
        return self.pasta / PASTA_DAS_LISTAS / PASTA_DAS_APLICADAS

    @property
    def preparada(self) -> bool:
        """Se a pasta tem uma preparação."""
        return (self.saida / preparo.PREPARADO).is_file()

    def ficha(self) -> dict[str, Any]:
        """Conteúdo do ``rodada.json``, vazio quando ele falta."""
        dados = None if self.do_terminal else ler_json(self.pasta / ARQUIVO_DA_RODADA)
        return dados if isinstance(dados, dict) else {}

    def exigir_editavel(self) -> None:
        """Recusa mudança em rodada do terminal.

        Raises:
            Conflito: se a rodada foi feita no terminal.
        """
        if self.do_terminal:
            raise Conflito(MSG_TERMINAL)


def listar(estudo: Estudo) -> list[Rodada]:
    """Lista as rodadas da interface e depois as do terminal.

    Args:
        estudo: estudo aberto.

    Returns:
        As rodadas, cada grupo em ordem de nome.
    """
    estudo.conferir()
    base = estudo.pasta_das_rodadas
    internas = [
        Rodada(p.name, p, p / PASTA_DA_SAIDA, False, estudo.corpus)
        for p in (_subpastas(base) if base.is_dir() else [])
        if (p / ARQUIVO_DA_RODADA).is_file()
    ]
    return internas + _listar_do_terminal(estudo)


def obter(estudo: Estudo, identificador: str) -> Rodada:
    """Acha uma rodada pelo identificador, só entre as listadas.

    Args:
        estudo: estudo aberto.
        identificador: id da rodada.

    Returns:
        A rodada.

    Raises:
        NaoEncontrado: se o estudo não tem essa rodada.
    """
    for rodada in listar(estudo):
        if rodada.id == identificador:
            return rodada
    raise NaoEncontrado("Esta rodada não existe mais no estudo. Atualize a lista.")


def garantir_primeira(estudo: Estudo) -> None:
    """Cria a primeira rodada em estudo que ainda não tem nenhuma.

    Args:
        estudo: estudo aberto.
    """
    with TRAVA:
        if not listar(estudo):
            criar(estudo, NOME_DA_PRIMEIRA)


def criar(estudo: Estudo, nome: str, de: str | None = None) -> Rodada:
    """Cria uma rodada, do zero ou a partir de outra.

    Args:
        estudo: estudo aberto.
        nome: nome da rodada.
        de: id da rodada de origem. Sem ela, valem as stopwords de
            ``config_med`` e as outras listas vazias.

    Returns:
        A rodada criada.

    Raises:
        RequisicaoInvalida: se o nome está vazio ou é longo demais.
        NaoEncontrado: se a origem não existe.
    """
    limpo = _conferir_nome(nome)
    with TRAVA:
        origem = obter(estudo, de) if de else None
        pasta = _proxima_pasta(estudo.pasta_das_rodadas, limpo)
        rodada = Rodada(pasta.name, pasta, pasta / PASTA_DA_SAIDA, False,
                        estudo.corpus)
        for lista, arquivo in listas.ARQUIVOS.items():
            destino = pasta / PASTA_DAS_LISTAS / arquivo
            destino.parent.mkdir(parents=True, exist_ok=True)
            _copiar_lista(origem, lista, destino)
        rodada.registros.mkdir(exist_ok=True)
        resumo = preparo.resumir(origem.saida) if origem else None
        if resumo and not resumo["danificado"]:
            gravar_json(pasta / ARQUIVO_ANTERIOR, resumo)
        # o rodada.json entra por último: sem ele a pasta não conta como rodada
        gravar_json(pasta / ARQUIVO_DA_RODADA, {
            "nome": limpo, "criada_em": agora_iso(), "origem": de,
            "opcoes": _herdar_opcoes(origem), "nomes_classes": {}, "notas": "",
        })
    return rodada


def atualizar(rodada: Rodada, mudancas: dict[str, Any]) -> None:
    """Grava nome, notas, opções ou nomes das classes.

    Args:
        rodada: rodada da interface.
        mudancas: só os campos que mudam. Em ``opcoes``, as da preparação vêm
            inteiras, e nas outras análises só muda a opção citada, com nulo
            para voltar ao padrão. ``nomes_classes`` vem com a
            ``divisao`` que a tela mostrava, e ``dispensar_nomes_antigos``
            tira da tela os nomes da divisão anterior, sem apagar.

    Raises:
        Conflito: se a rodada é do terminal, ou se há nome de classe sem CHD ou
            de outra divisão.
        RequisicaoInvalida: se um campo é desconhecido ou tem o tipo errado.
        DadosInvalidos: se uma opção tem valor inválido.
    """
    rodada.exigir_editavel()
    estranhos = set(mudancas) - CAMPOS_QUE_MUDAM
    if estranhos:
        raise RequisicaoInvalida(f"A rodada não tem o campo {min(estranhos)!r}.")
    with TRAVA:
        ficha = rodada.ficha()
        if "nome" in mudancas:
            ficha["nome"] = _conferir_nome(mudancas["nome"])
        if "notas" in mudancas:
            ficha["notas"] = _conferir_texto(mudancas["notas"], "As notas")
        if "opcoes" in mudancas:
            ficha["opcoes"] = _juntar_opcoes(rodada, ficha, mudancas["opcoes"])
        if "nomes_classes" in mudancas:
            _trocar_nomes(rodada, ficha, mudancas["nomes_classes"],
                          mudancas.get("divisao"))
        if mudancas.get("dispensar_nomes_antigos") is True:
            _guardar_antigos(rodada, ficha)
            ficha[CHAVE_DOS_DISPENSADOS] = len(_ler_guardados(ficha))
        gravar_ficha(rodada, ficha)


def trocar_opcoes(
    rodada: Rodada, novas: dict[str, dict[str, Any]], fora: Collection[str] = (),
) -> None:
    """Guarda inteiras as opções de uma tarefa que vai rodar.

    Args:
        rodada: rodada da interface.
        novas: opções já validadas, por comando.
        fora: comandos que vão rodar com opções de outro, e cujas opções
            guardadas deixam de valer.
    """
    with TRAVA:
        ficha = rodada.ficha()
        guardadas = _ler_dicionario(ficha.get("opcoes"))
        ficha["opcoes"] = {
            **{c: o for c, o in guardadas.items() if c not in fora}, **novas}
        gravar_ficha(rodada, ficha)


def gravar_ficha(rodada: Rodada, ficha: dict[str, Any]) -> None:
    """Grava o ``rodada.json``, com cópia quando o atual está ilegível.

    Args:
        rodada: rodada da interface.
        ficha: conteúdo inteiro.
    """
    caminho = rodada.pasta / ARQUIVO_DA_RODADA
    if not isinstance(ler_json(caminho), dict):
        copia = copiar_para_seguranca(caminho, rodada.pasta / PASTA_DE_COPIAS)
        if copia is not None:
            ficha = {**ficha, CHAVE_DA_COPIA: copia.name}
    gravar_json(caminho, ficha)


def descrever_ficha(rodada: Rodada) -> str | None:
    """Diz que o ``rodada.json`` está ou esteve danificado.

    Args:
        rodada: rodada.

    Returns:
        A frase, com o lugar da cópia, ou None se nada se perdeu.
    """
    if rodada.do_terminal:
        return None
    copias = rodada.pasta / PASTA_DE_COPIAS
    if not isinstance(ler_json(rodada.pasta / ARQUIVO_DA_RODADA), dict):
        return MSG_FICHA_DANIFICADA.format(pasta=copias)
    copia = rodada.ficha().get(CHAVE_DA_COPIA)
    return (MSG_FICHA_REFEITA.format(copia=copias / copia)
            if isinstance(copia, str) else None)


def ler_nomes(rodada: Rodada) -> dict[str, Any]:
    """Lê os nomes das classes e diz se eles são da divisão atual.

    Args:
        rodada: rodada.

    Returns:
        ``divisao``, ``nomes_classes``, ``nomes_de_outra_analise`` e
        ``nomes_antigos``, os da última divisão que mudou, até a pessoa
        dispensar.
    """
    divisao = identificar_divisao(rodada)
    ficha = rodada.ficha()
    nomes = _ler_dicionario(preparo.ler_caminho(ficha.get("nomes_classes"), "nomes"))
    outra = bool(nomes) and not _conferir_divisao(rodada, ficha, divisao)
    guardados = _ler_guardados(ficha)
    if outra:
        antigos = nomes
    elif len(guardados) > _contar_dispensados(ficha):
        antigos = _ler_dicionario(preparo.ler_caminho(guardados[-1], "nomes"))
    else:
        antigos = {}
    return {
        "divisao": divisao,
        "nomes_classes": {} if outra else nomes,
        "nomes_de_outra_analise": outra,
        "nomes_antigos": antigos,
    }


def identificar_divisao(rodada: Rodada) -> str | None:
    """Identifica a divisão em classes pelo conteúdo, e não pela data.

    Args:
        rodada: rodada.

    Returns:
        As primeiras letras do SHA-256 do ``chd_classes.csv``, ou None sem CHD.
    """
    if ler_data_da_chd(rodada) is None:
        return None
    try:
        return sha256_arquivo(rodada.saida / CLASSES_DA_CHD)[:LETRAS_DA_DIVISAO]
    except (PipelineError, OSError):
        return None


def ler_data_da_chd(rodada: Rodada) -> str | None:
    """Data gravada no manifesto da CHD da rodada, ou None sem CHD."""
    return preparo.ler_caminho(ler_json(rodada.saida / MANIFESTO_DA_CHD), "data")


def ler_motivo_congelada(rodada: Rodada) -> str | None:
    """Diz por que as listas e a preparação da rodada não mudam mais.

    Args:
        rodada: rodada.

    Returns:
        A frase para o usuário, ou None se a rodada ainda aceita mudança.
    """
    if rodada.do_terminal:
        return MSG_TERMINAL
    for comando in catalogo.listar_comandos():
        if comando["congela"] and any(
                next(rodada.saida.glob(padrao), None)
                for padrao in comando["manifestos"]):
            return MSG_CONGELADA
    return None


def achar_lista(rodada: Rodada, lista: str) -> Path | None:
    """Arquivo de uma lista da rodada.

    Args:
        rodada: rodada.
        lista: ``stopwords``, ``sinonimos`` ou ``expressoes``.

    Returns:
        O caminho. Em rodada do terminal, o que o ``prepared.json`` cita, ou
        None se ela não usou a lista.

    Raises:
        NaoEncontrado: se a lista não existe.
    """
    if lista not in listas.ARQUIVOS:
        raise NaoEncontrado(f"A lista {lista!r} não existe.")
    if not rodada.do_terminal:
        return rodada.pasta / PASTA_DAS_LISTAS / listas.ARQUIVOS[lista]
    return achar_citada(rodada, lista)


def achar_citada(rodada: Rodada, lista: str) -> Path | None:
    """Arquivo que a última preparação usou para uma lista.

    Args:
        rodada: rodada.
        lista: ``stopwords``, ``sinonimos`` ou ``expressoes``.

    Returns:
        O caminho escrito no ``prepared.json``, que pode não existir mais, ou
        None se ela não usou a lista.
    """
    citado = preparo.ler_caminho(
        preparo.ler_preparado(rodada.saida),
        f"preprocess.{CHAVE_DA_LISTA[lista]}")
    return Path(citado) if citado else None


def conferir_perdida(rodada: Rodada, lista: str) -> bool:
    """Diz se o arquivo que a rodada do terminal usou sumiu ou mudou.

    Args:
        rodada: rodada.
        lista: nome da lista.

    Returns:
        True se o arquivo de hoje não é o da preparação. A rodada da interface
        guarda as próprias listas e nunca perde.
    """
    citada = achar_lista(rodada, lista) if rodada.do_terminal else None
    if citada is None:
        return False
    usado = _ler_hash_usado(rodada, lista)
    try:
        return not citada.is_file() or (
            usado is not None and sha256_arquivo(citada) != usado)
    except PipelineError:
        return True


def descrever_perdidas(rodada: Rodada) -> dict[str, Any]:
    """Diz que listas da rodada não dá mais para copiar.

    Args:
        rodada: rodada.

    Returns:
        ``listas_perdidas`` e ``aviso_ao_derivar``, a frase para mostrar antes
        de criar uma rodada a partir desta, ou None.
    """
    perdidas = [lista for lista in listas.ARQUIVOS if conferir_perdida(rodada, lista)]
    aviso = MSG_AO_DERIVAR.format(
        listas=", ".join(NOME_DA_LISTA[lista] for lista in perdidas))
    return {"listas_perdidas": perdidas,
            "aviso_ao_derivar": aviso if perdidas else None}


def ler_lista(rodada: Rodada, lista: str) -> listas.Lista:
    """Lê uma lista da rodada.

    Args:
        rodada: rodada.
        lista: nome da lista.

    Returns:
        O conteúdo, vazio quando a rodada não usa a lista ou quando o arquivo
        que ela usou se perdeu.
    """
    caminho = achar_lista(rodada, lista)
    if caminho is None:
        return listas.Lista()
    if conferir_perdida(rodada, lista):
        return listas.Lista(
            problemas=[montar_problema(MSG_LISTA_PERDIDA, NIVEL_AVISO)])
    lida = listas.ler_lista(caminho, lista)
    if rodada.do_terminal and _ler_hash_usado(rodada, lista) is None:
        lida.problemas.insert(
            0, montar_problema(MSG_LISTA_SEM_REGISTRO, NIVEL_AVISO))
    return lida


def ler_preparacao(rodada: Rodada) -> dict[str, Any]:
    """Compara a preparação atual com a anterior guardada.

    Args:
        rodada: rodada.

    Returns:
        ``atual``, ``anterior``, ``entraram`` e ``sairam``.
    """
    anterior = None
    if not rodada.do_terminal:
        anterior = preparo.ler_resumo(rodada.pasta / ARQUIVO_ANTERIOR)
    return preparo.comparar(preparo.resumir(rodada.saida), anterior)


def descrever(rodada: Rodada) -> dict[str, Any]:
    """Descreve a rodada para o cartão da lista.

    Args:
        rodada: rodada.

    Returns:
        ``id``, ``nome``, ``do_terminal``, datas, ``origem`` e ``numeros``.
    """
    ficha = rodada.ficha()
    preparada_em = preparo.ler_data(rodada.saida)
    return {
        "id": rodada.id,
        "nome": ficha.get("nome") or rodada.id.removeprefix(PREFIXO_DO_TERMINAL),
        "do_terminal": rodada.do_terminal,
        "criada_em": ficha.get("criada_em") or preparada_em,
        "preparada_em": preparada_em,
        "origem": ficha.get("origem"),
        "numeros": preparo.resumir_numeros(rodada.saida),
    }


def _ler_hash_usado(rodada: Rodada, lista: str) -> str | None:
    """SHA-256 da lista no manifesto da preparação, ou None sem registro."""
    return preparo.ler_caminho(
        ler_json(rodada.saida / preparo.MANIFESTO_DO_PREPARO),
        f"configuracao.{CHAVE_DA_LISTA[lista]}.sha256")


def _subpastas(pasta: Path) -> list[Path]:
    """Subpastas reais e visíveis, por nome."""
    return sorted(p for p in pasta.iterdir()
                  if p.is_dir() and not p.is_symlink() and not p.name.startswith("."))


def _listar_do_terminal(estudo: Estudo) -> list[Rodada]:
    """Acha as pastas com ``prepared.json`` até dois níveis abaixo do estudo."""
    fora = {estudo.pasta_das_rodadas, estudo.corpus, estudo.copias}
    achadas = []
    nivel = [estudo.pasta]
    for _ in range(NIVEIS_DO_TERMINAL):
        nivel = [sub for pasta in nivel for sub in _subpastas(pasta)
                 if sub not in fora]
        achadas += [p for p in nivel if (p / preparo.PREPARADO).is_file()]
    return [
        Rodada(f"{PREFIXO_DO_TERMINAL}{p.relative_to(estudo.pasta).as_posix()}",
               p, p, True, estudo.corpus)
        for p in sorted(achadas)
    ]


def _conferir_nome(nome: Any) -> str:
    """Tira os espaços do nome e recusa nome vazio ou longo."""
    limpo = " ".join(nome.split()) if isinstance(nome, str) else ""
    if not limpo or len(limpo) > MAX_NOME:
        raise RequisicaoInvalida(
            f"Dê um nome à rodada, com até {MAX_NOME} caracteres.")
    return limpo


def _conferir_linha(texto: str, campo: str) -> str:
    """Junta o texto numa linha e recusa o que não se vê ou não cabe.

    Caractere de controle ou de direção muda a ordem das letras no relatório.
    """
    limpo = " ".join(texto.split())
    if len(limpo) > MAX_NOME:
        raise RequisicaoInvalida(f"{campo} têm até {MAX_NOME} caracteres.")
    if any(unicodedata.category(letra) in CATEGORIAS_INVISIVEIS for letra in limpo):
        raise RequisicaoInvalida(
            f"{campo} não aceitam caractere invisível. Digite de novo, sem colar.")
    return limpo


def _conferir_texto(texto: Any, campo: str) -> str:
    """Recusa o que não é texto ou passa do limite."""
    if not isinstance(texto, str) or len(texto) > MAX_NOTAS:
        raise RequisicaoInvalida(
            f"{campo} precisam ser texto, com até {MAX_NOTAS} caracteres.")
    return texto


def _proxima_pasta(base: Path, nome: str) -> Path:
    """Cria a pasta ``rNN-nome``, com o número seguinte ao maior."""
    base.mkdir(parents=True, exist_ok=True)
    usados = [int(achado.group(1)) for p in base.iterdir()
              if (achado := re.match(r"r(\d+)", p.name))]
    sem_acento = (unicodedata.normalize("NFKD", nome)
                  .encode("ascii", "ignore").decode("ascii").lower())
    slug = re.sub(r"[^a-z0-9]+", "-", sem_acento).strip("-")[:MAX_SLUG].strip("-")
    numero = max(usados, default=0) + 1
    pasta = base / (f"r{numero:02d}-{slug}" if slug else f"r{numero:02d}")
    pasta.mkdir()
    return pasta


def _copiar_lista(origem: Rodada | None, lista: str, destino: Path) -> None:
    """Copia a lista da origem, ou a inicial quando não há origem."""
    fonte = None
    if origem and not conferir_perdida(origem, lista):
        fonte = achar_lista(origem, lista)
    if origem is None and lista == listas.STOPWORDS:
        fonte = STOPWORDS_INICIAIS
    if fonte is not None and fonte.is_file():
        shutil.copyfile(fonte, destino)
    else:
        destino.write_text(CABECALHO_VAZIO.get(lista, ""), encoding="utf-8")


def _herdar_opcoes(origem: Rodada | None) -> dict[str, dict[str, Any]]:
    """Opções da rodada de origem: as guardadas ou as dos manifestos."""
    if origem is None:
        return {}
    if not origem.do_terminal:
        return origem.ficha().get("opcoes") or {}
    opcoes = {comando["id"]: _ler_ultimas(origem, comando)
              for comando in catalogo.listar_comandos()}
    do_preparo = preparo.ler_opcoes(origem.saida)
    opcoes[catalogo.PREPARACAO] = do_preparo
    opcoes[catalogo.ANALISE_COMPLETA] = {
        **opcoes.get(catalogo.ANALISE_COMPLETA, {}),
        **separar_comuns(do_preparo),
    }
    return {c: o for c, o in opcoes.items() if o}


def separar_comuns(opcoes: dict[str, Any]) -> dict[str, Any]:
    """Separa as opções da preparação que a análise completa também aceita.

    Args:
        opcoes: opções da preparação.

    Returns:
        Só as que existem nos dois comandos.
    """
    aceitas = {o["nome"] for o in
               catalogo.obter_comando(catalogo.ANALISE_COMPLETA)["opcoes"]}
    return {n: v for n, v in opcoes.items() if n in aceitas}


def _ler_ultimas(rodada: Rodada, comando: catalogo.Comando) -> dict[str, Any]:
    """Opções com que a análise rodou, pelo manifesto. Vazio se não rodou."""
    if comando["varias"] or not comando["manifestos"]:
        return {}
    parametros = preparo.ler_caminho(
        ler_json(rodada.saida / comando["manifestos"][0]), "parametros")
    return (_filtrar_opcoes(comando, parametros)
            if isinstance(parametros, dict) else {})


def _filtrar_opcoes(
    comando: catalogo.Comando, parametros: dict[str, Any],
) -> dict[str, Any]:
    """Aproveita os parâmetros do manifesto que o catálogo aceita."""
    validas = {}
    nomes = {o["nome"] for o in comando["opcoes"]}
    for nome in nomes & set(parametros):
        try:
            validas.update(catalogo.validar_opcoes(
                comando, {nome: parametros[nome]}, exigir=False))
        except DadosInvalidos:
            # parâmetro resumido no manifesto (só a quantidade e o hash)
            continue
    return preparo.tirar_padroes(comando["id"], validas)


def _juntar_opcoes(
    rodada: Rodada, ficha: dict[str, Any], novas: Any,
) -> dict[str, dict[str, Any]]:
    """Valida as opções novas e muda só as citadas.

    Sem opção guardada, a base são as da última vez em que a análise rodou. O
    formulário da preparação manda só o que difere do padrão, e por isso as
    dela trocam as anteriores por inteiro.
    """
    if not isinstance(novas, dict):
        raise RequisicaoInvalida("As opções precisam vir por comando.")
    juntas = dict(_ler_dicionario(ficha.get("opcoes")))
    for identificador, opcoes in novas.items():
        comando = catalogo.obter_comando(identificador)
        validas = catalogo.validar_opcoes(comando, opcoes, exigir=False)
        base = {}
        if identificador != catalogo.PREPARACAO:
            base = juntas.get(identificador)
            if not isinstance(base, dict):
                base = _ler_ultimas(rodada, comando)
        juntas[identificador] = {
            **{n: v for n, v in base.items() if n not in opcoes}, **validas}
    return juntas


def _ler_dicionario(valor: Any) -> dict[str, Any]:
    """O valor, ou um dicionário vazio se ele é de outro tipo."""
    return valor if isinstance(valor, dict) else {}


def _ler_guardados(ficha: dict[str, Any]) -> list[Any]:
    """Nomes dados às divisões anteriores, do mais antigo ao mais novo."""
    guardados = ficha.get("nomes_guardados")
    return guardados if isinstance(guardados, list) else []


def _contar_dispensados(ficha: dict[str, Any]) -> int:
    """Quantos dos nomes guardados a pessoa já dispensou."""
    dispensados = ficha.get(CHAVE_DOS_DISPENSADOS)
    return dispensados if isinstance(dispensados, int) else 0


def _conferir_divisao(
    rodada: Rodada, ficha: dict[str, Any], divisao: str | None,
) -> bool:
    """Se os nomes gravados são da divisão atual.

    Ficha gravada antes de existir a ``divisao`` só tem a data da CHD.
    """
    gravado = _ler_dicionario(ficha.get("nomes_classes"))
    if "divisao" in gravado:
        return gravado["divisao"] == divisao
    return gravado.get("em") == ler_data_da_chd(rodada)


def _guardar_antigos(rodada: Rodada, ficha: dict[str, Any]) -> None:
    """Passa os nomes de outra divisão para os guardados. Nada se apaga."""
    gravado = _ler_dicionario(ficha.get("nomes_classes"))
    if gravado.get("nomes") and not _conferir_divisao(
            rodada, ficha, identificar_divisao(rodada)):
        ficha["nomes_guardados"] = [*_ler_guardados(ficha), gravado]
        ficha["nomes_classes"] = {}


def _trocar_nomes(
    rodada: Rodada, ficha: dict[str, Any], nomes: Any, divisao: Any,
) -> None:
    """Grava os nomes das classes, presos à divisão que a pessoa via."""
    atual = identificar_divisao(rodada)
    if atual is None:
        raise Conflito("Rode as classes (CHD) antes de dar nome a elas.")
    if divisao != atual:
        raise Conflito(MSG_DIVISAO_MUDOU)
    if not isinstance(nomes, dict):
        raise RequisicaoInvalida("Os nomes precisam vir por número de classe.")
    existentes = {linha["classe_py"] for linha in ler_csv(
        rodada.saida, CLASSES_DA_CHD, ("classe_py",), "Rode de novo.")}
    existentes.discard(FORA_DAS_CLASSES)
    limpos = {}
    for classe, dado in nomes.items():
        if classe not in existentes or not isinstance(dado, dict):
            raise RequisicaoInvalida(
                "Cada nome precisa do número de uma classe que existe e de um "
                "objeto com nome e nota.")
        nome = _conferir_linha(
            _conferir_texto(dado.get("nome") or "", "Os nomes"), "Os nomes")
        nota = _conferir_texto(dado.get("nota") or "", "As notas").strip()
        if nome or nota:
            limpos[classe] = {"nome": nome, "nota": nota}
    _guardar_antigos(rodada, ficha)
    ficha["nomes_classes"] = {
        "em": ler_data_da_chd(rodada), "divisao": atual, "nomes": limpos}
