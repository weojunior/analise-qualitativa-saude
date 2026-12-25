"""Leitura dos resultados: ficha de cada análise, classes, tabelas e formas."""

from __future__ import annotations

import csv
import re
import struct
from collections import Counter
from collections.abc import Collection
from fnmatch import fnmatchcase
from pathlib import Path
from typing import Any

from labiialex_pipeline.arquivos_de_variavel import (
    achar_variavel,
    ler_colunas,
    ler_nomes_da_afc,
    ler_variaveis,
    nomear_nas_emocoes,
)
from labiialex_pipeline.cores import CHAVE_DO_MANIFESTO, ORIGINAL
from labiialex_pipeline.errors import PipelineError
from labiialex_pipeline.interpretacao import Interpretacao
from labiialex_pipeline.readers import decode_text
from labiialex_pipeline.rotulos import SEPARADOR_TERMOS
from labiialex_pipeline.situacao_etapas import e_de_preparacao_anterior

from . import catalogo, leitura, listas, palavras, preparo, registros
from .analises import (
    DESATUALIZADA,
    MSG_EM_CURSO,
    PREFIXO_DO_MANIFESTO,
    Situacao,
    calcular_situacoes,
    conferir_anterior,
)
from .arquivos import ler_json, resolver_arquivo
from .corpus import COLUNAS_RESERVADAS
from .avisos import conferir_rotina, traduzir
from .erros import ArquivoDanificado, NaoEncontrado, RequisicaoInvalida
from .rodadas import Rodada, ler_lista, ler_nomes
from .tabelas import Linha, conferir_valores, ler_csv

SEPARADORES = ";,\t"
#: Começo da linha de aviso no terminal, que o manifesto não tem.
MARCA_DE_AVISO = re.compile(r"^(>+\s*)?(AVISO|Aviso):\s*")
LIMITE_PADRAO = 500
LIMITE_MAXIMO = 5000
SEM_CLASSE = 0
CASAS_DO_PERCENTUAL = 1
GRUPO_DO_TIPO = {"figura": "figuras", "tabela": "tabelas", "pagina": "paginas",
                 "outro": "outros"}
#: Onde cada análise grava avisos fora do manifesto.
AVISOS_NOS_JSON: dict[str, tuple[tuple[str, str], ...]] = {
    "chd": (("chd/comparison.json", "warnings"),),
    "simi": (("simi/simi_comparison.json", "community_warning"),
             ("simi/simi_comparison.json", "layout_warning")),
    "janela": (("janela/janela_termos.json", "avisos_dos_termos"),),
}
#: Nome do arquivo quando ele difere da variante do manifesto.
ARQUIVO_DA_VARIANTE = {"ngrams_n2": "bigramas", "ngrams_n3": "trigramas"}

#: Coluna que o importador cria quando o documento não tem variável nenhuma.
VARIAVEL_DO_IMPORTADOR = "source"
ROTULO_DO_DOCUMENTO = "documento"
VARIAVEIS_DOS_TRECHOS = "uce_meta.csv"
#: Contagem que a tela diz por extenso. A rede sem ligação não tem comunidade.
VALOR_ESCRITO = {("n_communities", 0): "sem comunidades"}
#: Análises que gravam um arquivo por variável, com o nome dela.
AFC = "afc_spec"
POR_VARIAVEL = frozenset({AFC, "emotions", "lda"})

#: Começo de todo PNG: a assinatura, o tamanho do bloco IHDR e o nome dele.
CABECALHO_DO_PNG = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR"

REFAZER = "Rode de novo."
REFAZER_A_TABELA = "Rode de novo a análise que o grava."
CLASSES = "chd/chd_classes.csv"
ROTULOS = "chd/rotulos_classes.csv"
TERMOS = "chd/characteristic_terms.csv"
SEGMENTOS = "chd/typical_segments.csv"
#: Quantos trechos o ``run_chd.py`` grava por classe, se ela tem tantos.
TRECHOS_TIPICOS = 5
COMPARACAO = "chd/comparison.json"
COLUNAS_DAS_CLASSES = ("uce_id", "uci_id", "classe_py")
COLUNAS_DOS_ROTULOS = ("classe", "n_uce", "rotulo", "termos")
COLUNAS_DOS_TERMOS = ("classe", "forma", "qui2", "sinal", "n_classe", "n_total")
COLUNAS_DOS_SEGMENTOS = ("classe", "rank", "uce_id", "score", "texto")


def montar(
    rodada: Rodada, analise: str, vivas: Collection[str] = (),
) -> dict[str, Any]:
    """Monta a ficha de resultado de uma análise.

    Args:
        rodada: rodada.
        analise: id do comando.
        vivas: ids das tarefas em curso.

    Returns:
        A resposta da rota de resultados. A CHD traz também as classes.

    Raises:
        NaoEncontrado: se a análise não existe.
    """
    comando = catalogo.obter_comando(analise)
    if comando["interno"]:
        raise NaoEncontrado(f"A análise {analise!r} não tem resultado próprio.")
    situacao = calcular_situacoes(rodada, vivas)[analise]
    ultimo = situacao.manifestos[0] if situacao.manifestos else {}
    lidas = leitura.ler_analise(rodada, comando, situacao)
    variantes = _listar_variantes(rodada.saida, comando, situacao, lidas)
    arquivos = _listar_arquivos(
        rodada.saida, comando, situacao.situacao == DESATUALIZADA)
    for figura in arquivos["figuras"]:
        figura["medidas"] = medir_png(rodada.saida / figura["arquivo"])
        figura["interpretacao"] = [
            frase for lida in lidas.values()
            for frase in lida.figuras.get(figura["arquivo"], ())]
    ficha = {
        **situacao.para_json(),
        "parametros": ultimo.get("parametros") or {},
        # só o manifesto de figura com cor trocada traz a chave
        "cores": ultimo.get(CHAVE_DO_MANIFESTO) or ORIGINAL.para_json(),
        "avisos": _reunir_avisos(rodada, situacao, ultimo),
        "numeros": _ler_numeros(rodada.saida, comando),
        "turnos_retirados": preparo.ler_turnos(rodada.saida)
        if analise == catalogo.PREPARACAO else None,
        # com várias rodadas guardadas, vale a mais recente
        "interpretacao": variantes[0]["interpretacao"] if variantes
        else leitura.para_json(next(iter(lidas.values()), None)),
        **arquivos,
        "como_ler": comando["como_ler"],
        "cuidados": comando["cuidados"],
        "variantes": variantes, "danificado": None,
    }
    if (dano := _achar_resumo_danificado(rodada.saida, comando)) and not (
            situacao.em_curso or situacao.incompleta):
        ficha |= {"danificado": dano.arquivo, "situacao": DESATUALIZADA,
                  "motivo": str(dano)}
    if analise == catalogo.CHD:
        ficha.update(_descrever_classes(rodada, situacao))
    return ficha


def descrever_formas(rodada: Rodada) -> dict[str, Any]:
    """Lista as formas ativas e em quais listas da rodada cada uma está.

    Args:
        rodada: rodada.

    Returns:
        ``total`` e ``formas``.

    Raises:
        NaoEncontrado: se a rodada não foi preparada.
    """
    onde: dict[str, list[str]] = {}
    for lista in listas.ARQUIVOS:
        for item in ler_lista(rodada, lista).itens:
            for valor in set(listas.identificar_item(lista, item)):
                onde.setdefault(valor, []).append(lista)
    formas = preparo.ler_formas(rodada.saida)
    return {"total": len(formas),
            "formas": [{**f, "listas": onde.get(f["forma"], [])} for f in formas]}


def ler_tabela(
    rodada: Rodada, arquivo: str, inicio: int = 0, limite: int = LIMITE_PADRAO,
) -> dict[str, Any]:
    """Lê uma parte de um CSV da saída.

    Args:
        rodada: rodada.
        arquivo: caminho relativo à saída.
        inicio: primeira linha, a partir de 0.
        limite: máximo de linhas.

    Returns:
        ``colunas``, ``tipos``, ``linhas`` (células em texto) e ``total``.

    Raises:
        NaoEncontrado: se o arquivo não existe ou fica fora da saída.
        RequisicaoInvalida: se o arquivo não é CSV ou os números são inválidos.
        ArquivoDanificado: se ele não pode ser lido.
    """
    if not arquivo.lower().endswith(".csv"):
        raise RequisicaoInvalida("Só arquivo CSV abre como tabela.")
    if inicio < 0 or not 1 <= limite <= LIMITE_MAXIMO:
        raise RequisicaoInvalida(
            f"Peça de 1 a {LIMITE_MAXIMO} linhas, a partir da linha 0.")
    caminho = resolver_arquivo(rodada.saida, arquivo)
    try:
        texto = decode_text(caminho.read_bytes(), caminho.name)
        primeira = texto.split("\n", 1)[0]
        separador = max(SEPARADORES, key=primeira.count)
        linhas = list(csv.reader(
            texto.splitlines(keepends=True), delimiter=separador))
    except (PipelineError, csv.Error) as erro:
        raise ArquivoDanificado(arquivo, REFAZER_A_TABELA) from erro
    colunas = linhas[0] if linhas else []
    corpo = linhas[1:]
    return {
        "arquivo": arquivo, "colunas": colunas,
        "tipos": [_descobrir_tipo(corpo, i) for i in range(len(colunas))],
        "linhas": corpo[inicio:inicio + limite],
        "inicio": inicio, "limite": limite, "total": len(corpo),
    }


def separar_variaveis(linha: Linha) -> Linha:
    """Tira de uma linha do ``uce_meta.csv`` as colunas do pipeline.

    Args:
        linha: linha lida.

    Returns:
        Só as variáveis do estudo. No documento sem nenhuma, o importador põe
        ``source`` com o nome dele, que aqui se chama "documento".
    """
    variaveis = {c: v for c, v in linha.items() if c not in COLUNAS_RESERVADAS}
    if (VARIAVEL_DO_IMPORTADOR in variaveis
            and variaveis[VARIAVEL_DO_IMPORTADOR] in ("", linha.get("uci_id"))
            and ROTULO_DO_DOCUMENTO not in variaveis):
        return {ROTULO_DO_DOCUMENTO if c == VARIAVEL_DO_IMPORTADOR else c: v
                for c, v in variaveis.items()}
    return variaveis


def _reunir_avisos(
    rodada: Rodada, situacao: Situacao, manifesto: dict[str, Any],
) -> list[str]:
    """Junta os avisos do manifesto, dos JSON e da tarefa que fez o resultado."""
    avisos = list(manifesto.get("avisos") or [])
    for arquivo, caminho in AVISOS_NOS_JSON.get(situacao.analise, ()):
        valor = preparo.ler_caminho(ler_json(rodada.saida / arquivo), caminho)
        avisos += valor if isinstance(valor, list) else [valor] if valor else []
    avisos += _ler_avisos_da_tarefa(rodada, situacao)
    limpos = (traduzir(MARCA_DE_AVISO.sub("", str(aviso)).strip())
              for aviso in avisos if not conferir_rotina(str(aviso)))
    return list(dict.fromkeys(limpos))


def _ler_avisos_da_tarefa(rodada: Rodada, situacao: Situacao) -> list[str]:
    """Avisos da última tarefa concluída, se foi ela que fez o resultado."""
    if rodada.do_terminal:
        return []
    for registro in registros.listar(rodada.registros):
        if (registro["comando"] == situacao.analise
                and registro["situacao"] == registros.CONCLUIDA):
            de_outra = (
                conferir_anterior(situacao.rodada_em, registro.get("inicio"))
                or conferir_anterior(registro.get("fim"), situacao.rodada_em))
            return [] if de_outra else registro.get("avisos") or []
    return []


def _ler_numeros(saida: Path, comando: catalogo.Comando) -> list[dict[str, Any]]:
    """Lê os números que o catálogo declara, sem os que faltam."""
    numeros = []
    for numero in comando["numeros"]:
        valor = preparo.ler_caminho(
            ler_json(saida / numero["arquivo"]), numero["caminho"])
        if valor is None:
            continue
        # sem o formato, a tela mostra o texto como está
        escrito = VALOR_ESCRITO.get((numero["chave"], valor)) if isinstance(
            valor, int) else None
        numeros.append({"chave": numero["chave"], "rotulo": numero["rotulo"],
                        "valor": escrito or valor,
                        "formato": None if escrito else numero["formato"],
                        "ajuda": numero["ajuda"]})
    return numeros


def _achar_resumo_danificado(
    saida: Path, comando: catalogo.Comando,
) -> ArquivoDanificado | None:
    """Acha o JSON dos números ou dos avisos que existe e não pode ser lido."""
    arquivos = [n["arquivo"] for n in comando["numeros"]]
    arquivos += [a for a, _ in AVISOS_NOS_JSON.get(comando["id"], ())]
    return next((
        ArquivoDanificado(a, REFAZER) for a in dict.fromkeys(arquivos)
        if (saida / a).is_file() and not isinstance(ler_json(saida / a), dict)), None)


def _listar_arquivos(
    saida: Path, comando: catalogo.Comando, velha: bool,
) -> dict[str, list[dict[str, Any]]]:
    """Lista os arquivos da análise por tipo, os principais primeiro."""
    grupos: dict[str, list[dict[str, Any]]] = {g: [] for g in GRUPO_DO_TIPO.values()}
    declaradas = comando["saidas"]
    # o padrão mais longo decide: specificities_x_r.csv não é specificities_x.csv
    por_tamanho = sorted(declaradas, key=lambda s: -len(s["arquivo"]))
    achados = {p.relative_to(saida).as_posix(): p
               for s in declaradas for p in saida.glob(s["arquivo"]) if p.is_file()}
    donos = {nome: next(s for s in por_tamanho if fnmatchcase(nome, s["arquivo"]))
             for nome in achados}
    for declarada in sorted(declaradas, key=lambda s: not s["principal"]):
        for nome in sorted(n for n, dono in donos.items() if dono is declarada):
            grupos[GRUPO_DO_TIPO[declarada["tipo"]]].append({
                "arquivo": nome, "titulo": declarada["titulo"],
                "descricao": declarada["descricao"],
                "variavel": _ler_variavel(saida, comando, declarada, nome),
                "principal": declarada["principal"],
                "tamanho": achados[nome].stat().st_size,
                "desatualizado": velha or e_de_preparacao_anterior(
                    achados[nome], saida),
            })
    return grupos


def medir_png(arquivo: Path) -> dict[str, int] | None:
    """Lê a largura e a altura de um PNG, sem decodificar a imagem.

    Args:
        arquivo: figura gravada pelo pipeline.

    Returns:
        ``{"largura": ..., "altura": ...}`` em pixels, ou None se o arquivo
        sumiu ou não começa como um PNG.
    """
    inicio = len(CABECALHO_DO_PNG)
    try:
        with arquivo.open("rb") as aberto:
            dados = aberto.read(inicio + 8)
    except OSError:
        return None
    if len(dados) < inicio + 8 or not dados.startswith(CABECALHO_DO_PNG):
        return None
    largura, altura = struct.unpack(">II", dados[inicio:])
    return {"largura": largura, "altura": altura} if largura and altura else None


def _ler_variavel(
    saida: Path, comando: catalogo.Comando, declarada: dict[str, Any], nome: str,
) -> str | None:
    """Variável que separa os grupos do arquivo, tirada do nome dele."""
    if comando["id"] not in POR_VARIAVEL or "*" not in declarada["arquivo"]:
        return None
    antes, depois = declarada["arquivo"].split("*")
    no_nome = nome[len(antes):len(nome) - len(depois)]
    # barra, dois-pontos e nomes que colidem trocam o nome no arquivo
    colunas = ler_colunas(saida) or []
    trocados = (ler_nomes_da_afc(saida) if comando["id"] == AFC
                else nomear_nas_emocoes(ler_variaveis(saida) or []))
    variavel = achar_variavel(no_nome, colunas, trocados) or no_nome
    if variavel != VARIAVEL_DO_IMPORTADOR:
        return variavel
    try:
        linhas = ler_csv(saida, VARIAVEIS_DOS_TRECHOS, ("uci_id",), REFAZER)
    except ArquivoDanificado:
        return variavel
    # só a coluna do importador repete o nome do documento em todas as linhas
    do_importador = linhas and all(
        ROTULO_DO_DOCUMENTO in separar_variaveis(linha) for linha in linhas)
    return ROTULO_DO_DOCUMENTO if do_importador else variavel


def _listar_variantes(
    saida: Path, comando: catalogo.Comando, situacao: Situacao,
    lidas: dict[str | None, Interpretacao],
) -> list[dict[str, Any]]:
    """Lista cada rodada guardada de uma análise que aceita várias."""
    if not comando["varias"]:
        return []
    pasta = saida / Path(comando["manifestos"][0]).parent
    prefixo = "kwic_" if comando["id"] == catalogo.KWIC else ""
    parametros = {m["variante"]: m.get("parametros") for m in situacao.manifestos}
    cores = {m["variante"]: m.get(CHAVE_DO_MANIFESTO) for m in situacao.manifestos}
    variantes = []
    for variante in sorted(situacao.variantes, reverse=True,
                           key=lambda v: (v.rodada_em or "", v.nome or "")):
        base = ARQUIVO_DA_VARIANTE.get(variante.nome, f"{prefixo}{variante.nome}")
        variantes.append({
            "variante": variante.nome, "rodada_em": variante.rodada_em,
            "situacao": variante.situacao, "motivo": variante.motivo,
            "parametros": parametros.get(variante.nome) or {},
            "cores": cores.get(variante.nome) or ORIGINAL.para_json(),
            "interpretacao": leitura.para_json(lidas.get(variante.nome)),
            "arquivos": sorted(
                p.relative_to(saida).as_posix() for p in pasta.iterdir()
                if p.stem == base and not p.name.startswith(PREFIXO_DO_MANIFESTO)),
        })
    return variantes


def _ler_classes(
    rodada: Rodada, comparacao: Any, nomes: dict[str, Any],
) -> dict[str, Any]:
    """Monta as classes da CHD, com palavras, trechos típicos e nomes.

    Raises:
        ArquivoDanificado: se uma das tabelas não pode ser lida inteira.
    """
    saida = rodada.saida
    n_uce = preparo.ler_caminho(comparacao, "n_uce")
    trechos = {linha["uce_id"]: linha for linha in ler_csv(
        saida, CLASSES, COLUNAS_DAS_CLASSES, REFAZER,
        n_uce if isinstance(n_uce, int) else None)}
    with conferir_valores(CLASSES, REFAZER):
        tamanhos = Counter(int(t["classe_py"]) for t in trechos.values())
    classificados = sum(n for c, n in tamanhos.items() if c != SEM_CLASSE)
    rotulos = ler_csv(saida, ROTULOS, COLUNAS_DOS_ROTULOS, REFAZER,
                      _contar_classes(comparacao))
    termos = _ler_termos(saida, rotulos, tamanhos)
    segmentos = ler_csv(saida, SEGMENTOS, COLUNAS_DOS_SEGMENTOS, REFAZER, sum(
        min(n, TRECHOS_TIPICOS) for c, n in tamanhos.items() if c != SEM_CLASSE))
    leitor = palavras.montar_leitor(preparo.ler_preparado(saida))
    por_classe: dict[str, list[dict[str, Any]]] = {}
    with conferir_valores(SEGMENTOS, REFAZER):
        for segmento in segmentos:
            formas = {t["forma"] for t in termos.get((segmento["classe"], "+"), [])}
            trecho = _montar_trecho(segmento, trechos.get(segmento["uce_id"], {}))
            trecho["palavras"] = None if leitor is None else palavras.achar_no_texto(
                leitor, segmento["texto"], formas)
            por_classe.setdefault(segmento["classe"], []).append(trecho)
    classes = []
    with conferir_valores(ROTULOS, REFAZER):
        for rotulo in rotulos:
            classe, nome = rotulo["classe"], nomes.get(rotulo["classe"], {})
            n_da_classe = int(rotulo["n_uce"])
            classes.append({
                "classe": int(classe), "n_uce": n_da_classe,
                "percentual": round(
                    100 * n_da_classe / classificados, CASAS_DO_PERCENTUAL)
                if classificados else None,
                "rotulo_sugerido": rotulo["rotulo"],
                "nome": nome.get("nome") or None, "nota": nome.get("nota") or None,
                "termos": termos.get((classe, "+"), []),
                "antiperfil": termos.get((classe, "-"), []),
                "trechos": por_classe.get(classe, []),
            })
    return {"classes": classes, "n_total": len(trechos),
            "n_sem_classe": tamanhos[SEM_CLASSE]}


def _descrever_classes(rodada: Rodada, situacao: Situacao) -> dict[str, Any]:
    """Classes da CHD e os números delas, ou o arquivo que está danificado.

    A CHD que não terminou fica sem classes, porque as tabelas podem ser de
    tentativas diferentes.
    """
    comparacao = (None if situacao.incompleta
                  else ler_json(rodada.saida / COMPARACAO))
    nomes = ler_nomes(rodada)
    ficha = {
        "classes": [], "n_total": 0, "n_sem_classe": 0, "danificado": None,
        "rand": preparo.ler_caminho(
            comparacao, "r_reference.adjusted_rand_index_vs_python"),
        "estabilidade": preparo.ler_caminho(comparacao, "stability.stability"),
        "reamostras": preparo.ler_caminho(comparacao, "stability.n_runs"),
        "divisao": nomes["divisao"],
        "nomes_de_outra_analise": nomes["nomes_de_outra_analise"],
        "nomes_antigos": nomes["nomes_antigos"],
    }
    if situacao.incompleta:
        return ficha
    try:
        if (rodada.saida / COMPARACAO).is_file() and not isinstance(comparacao, dict):
            raise ArquivoDanificado(COMPARACAO, REFAZER)
        ficha.update(_ler_classes(rodada, comparacao, nomes["nomes_classes"]))
    except ArquivoDanificado as erro:
        ficha |= {"situacao": DESATUALIZADA, "motivo": MSG_EM_CURSO} if (
            situacao.em_curso) else {
            "danificado": erro.arquivo, "situacao": DESATUALIZADA,
            "motivo": str(erro)}
    return ficha


def _contar_classes(comparacao: Any) -> int | None:
    """Quantas classes o resumo da CHD declara, ou None se não divide."""
    tamanhos = preparo.ler_caminho(comparacao, "python.class_sizes")
    if not isinstance(tamanhos, dict):
        return None
    return len([c for c in tamanhos if c != str(SEM_CLASSE)])


def conferir_fragil(
    n_classe: int, n_total: int, trechos_da_classe: int, classificados: int,
) -> bool:
    """Diz se o qui-quadrado da forma na classe é frágil.

    O limite é o do pipeline. Ele não grava a menor célula esperada, então a
    conta é refeita pelas margens da tabela de 2 por 2.

    Args:
        n_classe: trechos da classe com a forma.
        n_total: trechos classificados com a forma.
        trechos_da_classe: trechos da classe.
        classificados: trechos com classe.

    Returns:
        True se a menor célula esperada fica abaixo do limite. A forma ausente
        da classe fica de fora, como na conta do pipeline.
    """
    # importado aqui porque traz o SciPy, que atrasaria a abertura da interface
    from run_chd import FRAGILE_MIN_EXPECTED

    if not classificados or not n_classe:
        return False
    menor = (min(n_total, classificados - n_total)
             * min(trechos_da_classe, classificados - trechos_da_classe))
    return menor / classificados < FRAGILE_MIN_EXPECTED


def _ler_termos(
    saida: Path, rotulos: list[Linha], tamanhos: Counter[int],
) -> dict[tuple[str, str], list[dict[str, Any]]]:
    """Palavras por classe e sinal, na ordem do arquivo."""
    separados: dict[tuple[str, str], list[dict[str, Any]]] = {}
    linhas = ler_csv(saida, TERMOS, COLUNAS_DOS_TERMOS, REFAZER)
    classificados = tamanhos.total() - tamanhos[SEM_CLASSE]
    with conferir_valores(TERMOS, REFAZER):
        for t in linhas:
            n_classe, n_total = int(t["n_classe"]), int(t["n_total"])
            separados.setdefault((t["classe"], t["sinal"]), []).append({
                "forma": t["forma"], "qui2": float(t["qui2"]),
                "n_classe": n_classe, "n_total": n_total,
                "fragil": conferir_fragil(
                    n_classe, n_total, tamanhos[int(t["classe"])], classificados)})
    # o rótulo sai das palavras, então as dele precisam estar aqui
    for rotulo in rotulos:
        formas = {t["forma"] for t in separados.get((rotulo["classe"], "+"), [])}
        if not set(filter(None, rotulo["termos"].split(SEPARADOR_TERMOS))) <= formas:
            raise ArquivoDanificado(TERMOS, REFAZER)
    return separados


def _montar_trecho(segmento: Linha, origem: Linha) -> dict[str, Any]:
    """Trecho típico com o documento e as variáveis dele."""
    return {
        "rank": int(segmento["rank"]), "uce_id": segmento["uce_id"],
        "uci_id": origem.get("uci_id"), "texto": segmento["texto"],
        "score": float(segmento["score"]), "variaveis": separar_variaveis(origem),
    }


def _descobrir_tipo(linhas: list[list[str]], coluna: int) -> str:
    """Diz se todas as células preenchidas da coluna são números."""
    celulas = [linha[coluna] for linha in linhas
               if len(linha) > coluna and linha[coluna].strip()]
    try:
        for celula in celulas:
            float(celula)
    except ValueError:
        return "texto"
    return "numero" if celulas else "texto"
