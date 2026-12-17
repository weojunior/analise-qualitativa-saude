"""Exportação do grafo da similitude em Pajek e GraphML (RN-24), e em GEXF.

Os dois arquivos levam o mesmo grafo e os mesmos atributos do GEXF: a forma, a
frequência, a comunidade (só quando há comunidades) e o peso da aresta. Diferem
do GEXF em duas coisas. Não trazem posição de layout, porque são dados e não
figura, e por isso não mudam entre máquinas. São escritos à mão, sem o
networkx, para que o texto não dependa da versão dele nem do lxml.

O formato segue o que o ``igraph::read_graph`` do R 2.3.1 e o networkx leem,
conferido pelo ``r/simi_exportacao_reference.R``:

* Pajek: ``*Vertices n``, uma linha por forma com o número (de 1 a n) e a
  forma entre aspas, que vira o nome do vértice, e ``*Edges`` (``*Arcs``
  criaria grafo dirigido) com o peso sempre gravado. As coordenadas ficam em
  0 com a forma geométrica ``ellipse``, como o ``write_pajek`` do networkx,
  porque os pares ``chave valor`` dos atributos só são lidos depois delas.
* GraphML: uma ``<key>`` por atributo, e o peso da aresta com o nome
  ``weight``, o único que o igraph reconhece como peso sem configuração.

Os pesos vão com o ``repr`` do Python, que volta ao mesmo ``double`` na leitura.

O ``texto_gexf`` escreve o mesmo grafo em GEXF 1.2, também à mão e sem
posição de layout, para quem não desenha a rede (a rede de conceitos do
``run_extras.py --what conceitos``). O ``simi_graph.gexf`` da similitude
continua saindo do networkx, com as posições do PNG.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from xml.sax.saxutils import escape

from labiialex_pipeline.errors import SimilitudeError

#: Arquivos gravados na pasta simi/.
ARQUIVO_PAJEK = "simi_graph.net"
ARQUIVO_GRAPHML = "simi_graph.graphml"
#: Coordenadas e forma geométrica de cada vértice no Pajek (sem layout).
PAJEK_COORDENADAS = "0.0 0.0"
PAJEK_FORMA_GEOMETRICA = "ellipse"
#: Caracteres que o rótulo entre aspas do Pajek não aceita (não há escape).
PAJEK_CARACTERES_PROIBIDOS = ('"', "\n", "\r")
#: Cabeçalho do GraphML, o mesmo que o networkx grava.
GRAPHML_CABECALHO = (
    "<?xml version='1.0' encoding='utf-8'?>\n"
    '<graphml xmlns="http://graphml.graphdrawing.org/xmlns" '
    'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" '
    'xsi:schemaLocation="http://graphml.graphdrawing.org/xmlns '
    'http://graphml.graphdrawing.org/xmlns/1.0/graphml.xsd">'
)
#: Atributos de vértice do GraphML: nome e tipo, na ordem das <key>.
GRAPHML_ATRIBUTOS_NO = (("label", "string"), ("forma", "string"),
                        ("frequencia", "long"))
GRAPHML_ATRIBUTO_COMUNIDADE = ("comunidade", "long")
#: Nome do peso da aresta: o igraph e o networkx o leem como peso.
ATRIBUTO_PESO = "weight"
#: Cabeçalho do GEXF 1.2, o mesmo que o networkx grava, e o criador no <meta>.
GEXF_CABECALHO = (
    "<?xml version='1.0' encoding='utf-8'?>\n"
    '<gexf xmlns="http://www.gexf.net/1.2draft" '
    'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" '
    'xsi:schemaLocation="http://www.gexf.net/1.2draft '
    'http://www.gexf.net/1.2draft/gexf.xsd" version="1.2">'
)
GEXF_CRIADOR = "labiialex_pipeline"
#: Atributos de vértice do GEXF além do rótulo, que é nativo do formato.
GEXF_ATRIBUTOS_NO = (("forma", "string"), ("frequencia", "long"))
#: Aspas escapadas nos valores de atributo do XML.
ENTIDADES_DE_ATRIBUTO = {'"': "&quot;"}


@dataclass(frozen=True)
class GrafoExportado:
    """Grafo da similitude pronto para exportar.

    As arestas usam a posição da forma nas listas, de 0 em diante.
    """

    formas: list[str]
    frequencias: list[int]
    comunidades: list[int] | None      # None sem o python-igraph
    arestas: list[tuple[int, int, float]]


def texto_pajek(grafo: GrafoExportado) -> str:
    """Texto do arquivo Pajek, com quebra de linha ``\\n``.

    Args:
        grafo: grafo a exportar.

    Returns:
        O conteúdo do ``simi_graph.net``.

    Raises:
        SimilitudeError: forma com aspas ou quebra de linha, que o rótulo
            entre aspas do Pajek não aceita.
    """
    linhas = [f"*Vertices {len(grafo.formas)}"]
    for k, forma in enumerate(grafo.formas):
        _validar_rotulo_pajek(forma)
        linha = (f'{k + 1} "{forma}" {PAJEK_COORDENADAS} '
                 f"{PAJEK_FORMA_GEOMETRICA} frequencia {int(grafo.frequencias[k])}")
        if grafo.comunidades is not None:
            linha += f" comunidade {int(grafo.comunidades[k])}"
        linhas.append(linha)
    linhas.append("*Edges")
    linhas.extend(f"{i + 1} {j + 1} {_peso(w)}" for i, j, w in grafo.arestas)
    return "\n".join(linhas) + "\n"


def texto_graphml(grafo: GrafoExportado) -> str:
    """Texto do arquivo GraphML, com quebra de linha ``\\n``.

    Args:
        grafo: grafo a exportar.

    Returns:
        O conteúdo do ``simi_graph.graphml``, com os nós identificados pela
        posição (0 em diante).
    """
    atributos = list(GRAPHML_ATRIBUTOS_NO)
    if grafo.comunidades is not None:
        atributos.append(GRAPHML_ATRIBUTO_COMUNIDADE)
    linhas = [GRAPHML_CABECALHO]
    linhas.extend(f'  <key id="{nome}" for="node" attr.name="{nome}" '
                  f'attr.type="{tipo}" />' for nome, tipo in atributos)
    linhas.append(f'  <key id="{ATRIBUTO_PESO}" for="edge" '
                  f'attr.name="{ATRIBUTO_PESO}" attr.type="double" />')
    linhas.append('  <graph edgedefault="undirected">')
    for k, forma in enumerate(grafo.formas):
        valores = [forma, forma, str(int(grafo.frequencias[k]))]
        if grafo.comunidades is not None:
            valores.append(str(int(grafo.comunidades[k])))
        dados = "".join(f'<data key="{nome}">{escape(valor)}</data>'
                        for (nome, _), valor in zip(atributos, valores))
        linhas.append(f'    <node id="{k}">{dados}</node>')
    linhas.extend(
        f'    <edge source="{i}" target="{j}"><data key="{ATRIBUTO_PESO}">'
        f"{_peso(w)}</data></edge>" for i, j, w in grafo.arestas)
    linhas.append("  </graph>")
    linhas.append("</graphml>")
    return "\n".join(linhas) + "\n"


def texto_gexf(grafo: GrafoExportado) -> str:
    """Texto do arquivo GEXF 1.2, com quebra de linha ``\\n``.

    O rótulo do nó é a forma. Os atributos são a forma, a frequência e, quando
    há comunidades, a comunidade, e o peso fica no atributo ``weight`` da
    aresta, que o Gephi e o networkx leem. Sem data e sem posição de layout:
    o texto só muda com o grafo.

    Args:
        grafo: grafo a exportar.

    Returns:
        O conteúdo do GEXF, com os nós identificados pela posição (0 em
        diante) e as arestas na ordem do grafo.
    """
    atributos = list(GEXF_ATRIBUTOS_NO)
    if grafo.comunidades is not None:
        atributos.append(GRAPHML_ATRIBUTO_COMUNIDADE)
    linhas = [GEXF_CABECALHO,
              f"  <meta>\n    <creator>{GEXF_CRIADOR}</creator>\n  </meta>",
              '  <graph defaultedgetype="undirected" mode="static">',
              '    <attributes class="node" mode="static">']
    linhas.extend(f'      <attribute id="{k}" title="{nome}" type="{tipo}" />'
                  for k, (nome, tipo) in enumerate(atributos))
    linhas.append("    </attributes>")
    linhas.append("    <nodes>")
    for k, forma in enumerate(grafo.formas):
        valores = [forma, str(int(grafo.frequencias[k]))]
        if grafo.comunidades is not None:
            valores.append(str(int(grafo.comunidades[k])))
        linhas.append(f'      <node id="{k}" label="{_atributo(forma)}">')
        linhas.append("        <attvalues>")
        linhas.extend(f'          <attvalue for="{j}" value="{_atributo(v)}" />'
                      for j, v in enumerate(valores))
        linhas.append("        </attvalues>")
        linhas.append("      </node>")
    linhas.append("    </nodes>")
    linhas.append("    <edges>")
    linhas.extend(f'      <edge id="{k}" source="{i}" target="{j}" '
                  f'weight="{_peso(w)}" />'
                  for k, (i, j, w) in enumerate(grafo.arestas))
    linhas.append("    </edges>")
    linhas.append("  </graph>")
    linhas.append("</gexf>")
    return "\n".join(linhas) + "\n"


def gravar_exportacoes(grafo: GrafoExportado, pasta: Path) -> None:
    """Grava o ``simi_graph.net`` e o ``simi_graph.graphml`` em UTF-8.

    Args:
        grafo: grafo a exportar.
        pasta: pasta simi/.

    Raises:
        SimilitudeError: forma que o Pajek não aceita (``texto_pajek``).
    """
    pajek = texto_pajek(grafo)
    (pasta / ARQUIVO_PAJEK).write_text(pajek, encoding="utf-8", newline="\n")
    (pasta / ARQUIVO_GRAPHML).write_text(texto_graphml(grafo), encoding="utf-8",
                                         newline="\n")


def _validar_rotulo_pajek(forma: str) -> None:
    """Confere que a forma cabe no rótulo entre aspas do Pajek.

    Raises:
        SimilitudeError: forma com um caractere de
            ``PAJEK_CARACTERES_PROIBIDOS``.
    """
    if any(caractere in forma for caractere in PAJEK_CARACTERES_PROIBIDOS):
        raise SimilitudeError(
            f"a forma {forma!r} tem aspas ou quebra de linha, que o rótulo do "
            "Pajek não aceita")


def _atributo(valor: str) -> str:
    """Valor escapado para ficar entre aspas num atributo do XML."""
    return escape(valor, ENTIDADES_DE_ATRIBUTO)


def _peso(valor: float) -> str:
    """Peso com o ``repr`` do float, que volta ao mesmo número na leitura."""
    return repr(float(valor))
