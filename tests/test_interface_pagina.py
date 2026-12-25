# Requisitos: RF-04, RNF-09
"""Regras da página da interface que dão para conferir pelo texto dos arquivos."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest

from aqs_interface import listas
from aqs_interface.conferencia import MSG_COPIA_PERDIDA
from aqs_interface.erros import ArquivoDanificado
from aqs_interface.rodadas import MSG_FICHA_DANIFICADA, MSG_FICHA_REFEITA

ESTATICO = Path(__file__).resolve().parents[1] / "aqs_interface" / "estatico"
MODULOS = sorted(ESTATICO.rglob("*.js"))
ARQUIVOS = [p for p in sorted(ESTATICO.rglob("*"))
            if p.suffix in {".js", ".css", ".html", ".svg"}]
ESPACO_DE_NOMES_SVG = "http://www.w3.org/2000/svg"
ENDERECO_EXTERNO = re.compile(r"(?:https?:)?//[a-z0-9-]+\.[a-z]", re.IGNORECASE)
HTML_DE_TEXTO = re.compile(
    r"\b(innerHTML|outerHTML|insertAdjacentHTML|document\.write|DOMParser|"
    r"setHTMLUnsafe|createContextualFragment|srcdoc|eval|new Function)\b")
IMPORTACAO = re.compile(r"""(?:from|import)\s*\(?\s*["']([^"']+)["']""")
CLASSE_FIXA = re.compile(r"""\bclass:\s*["']([^"'$]+)["']""")


def _nome(caminho: Path) -> str:
    """Nome curto do arquivo, para o relatório do pytest."""
    return str(caminho.relative_to(ESTATICO))


@pytest.mark.parametrize("arquivo", ARQUIVOS, ids=_nome)
def test_arquivo_nao_cita_endereco_externo(arquivo: Path) -> None:
    texto = arquivo.read_text(encoding="utf-8").replace(ESPACO_DE_NOMES_SVG, "")
    assert not ENDERECO_EXTERNO.findall(texto)


@pytest.mark.parametrize("arquivo", ARQUIVOS, ids=_nome)
def test_arquivo_nao_tem_travessao(arquivo: Path) -> None:
    assert not set("\u2014\u2013") & set(arquivo.read_text(encoding="utf-8"))


@pytest.mark.parametrize("modulo", MODULOS, ids=_nome)
def test_modulo_nao_monta_html_a_partir_de_texto(modulo: Path) -> None:
    assert not HTML_DE_TEXTO.findall(modulo.read_text(encoding="utf-8"))


@pytest.mark.parametrize("modulo", MODULOS, ids=_nome)
def test_modulo_importa_so_arquivo_que_existe(modulo: Path) -> None:
    texto = modulo.read_text(encoding="utf-8")
    importados = IMPORTACAO.findall(texto)
    faltam = [i for i in importados if not (modulo.parent / i).resolve().is_file()]
    assert not faltam


@pytest.mark.parametrize("modulo", MODULOS, ids=_nome)
def test_classe_usada_no_modulo_existe_no_css(modulo: Path) -> None:
    css = (ESTATICO / "estilo.css").read_text(encoding="utf-8")
    usadas = {c for grupo in CLASSE_FIXA.findall(modulo.read_text(encoding="utf-8"))
              for c in grupo.split()}
    faltam = {c for c in usadas if not re.search(rf"\.{re.escape(c)}(?![\w-])", css)}
    assert not faltam


@pytest.mark.parametrize("modulo", MODULOS, ids=_nome)
def test_funcao_exportada_tem_uma_linha_de_descricao(modulo: Path) -> None:
    linhas = modulo.read_text(encoding="utf-8").splitlines()
    sem = [linha for anterior, linha in zip(linhas, linhas[1:], strict=False)
           if re.match(r"export (async )?function", linha)
           and not anterior.rstrip().endswith("*/")]
    assert not sem


def test_html_nao_tem_estilo_nem_script_em_linha() -> None:
    html = (ESTATICO / "index.html").read_text(encoding="utf-8")
    assert not re.search(r"\sstyle\s*=|\son\w+\s*=|<style", html)
    assert re.findall(r"<script[^>]*>(.*?)</script>", html, re.DOTALL) == [""]


def test_html_aponta_para_arquivos_que_existem() -> None:
    html = (ESTATICO / "index.html").read_text(encoding="utf-8")
    citados = re.findall(r'(?:src|href)="/estatico/([^"]+)"', html)
    assert citados
    assert all((ESTATICO / c).is_file() for c in citados)


# telas de resultado
IMPORTACAO_NOMEADA = re.compile(
    r"""^import\s*\{([^}]+)\}\s*from\s*["']([^"']+)["']""", re.MULTILINE)
EXPORTACAO = re.compile(
    r"^export\s+(?:async\s+)?(?:function\*?|const|let|class)\s+(\w+)", re.MULTILINE)
SAIDA_NO_CONSOLE = re.compile(r"\bconsole\.\w+\(")
VARIAVEL_DE_CLASSE = re.compile(r"--(c\d+):")
CORES_DE_CLASSE = 10


def _nomes_importados(texto: str) -> list[tuple[str, str, str]]:
    """Cada nome importado, como ``(nome no módulo de origem, nome local, origem)``."""
    achados = []
    for nomes, origem in IMPORTACAO_NOMEADA.findall(texto):
        for nome in filter(None, (n.strip() for n in nomes.split(","))):
            fonte, _, local = nome.partition(" as ")
            achados.append((fonte.strip(), (local or fonte).strip(), origem))
    return achados


@pytest.mark.parametrize("modulo", MODULOS, ids=_nome)
def test_nome_importado_e_exportado_pela_origem(modulo: Path) -> None:
    texto = modulo.read_text(encoding="utf-8")
    faltam = [
        (nome, origem) for nome, _, origem in _nomes_importados(texto)
        if nome not in EXPORTACAO.findall(
            (modulo.parent / origem).resolve().read_text(encoding="utf-8"))]
    assert not faltam


@pytest.mark.parametrize("modulo", MODULOS, ids=_nome)
def test_nome_importado_e_usado(modulo: Path) -> None:
    texto = modulo.read_text(encoding="utf-8")
    corpo = IMPORTACAO_NOMEADA.sub("", texto)
    sobram = [local for _, local, _ in _nomes_importados(texto)
              if not re.search(rf"\b{re.escape(local)}\b", corpo)]
    assert not sobram


def test_so_o_erro_de_programa_vai_para_o_console() -> None:
    achados = {_nome(m): SAIDA_NO_CONSOLE.findall(m.read_text(encoding="utf-8"))
               for m in MODULOS}
    assert {n: a for n, a in achados.items() if a} == {"js/app.js": ["console.error("]}


def test_cor_de_classe_existe_no_claro_e_no_escuro() -> None:
    css = (ESTATICO / "estilo.css").read_text(encoding="utf-8")
    vezes = [VARIAVEL_DE_CLASSE.findall(css).count(f"c{n}")
             for n in range(CORES_DE_CLASSE + 1)]
    assert vezes == [2] * (CORES_DE_CLASSE + 1)


def test_impressao_esconde_lateral_e_botoes() -> None:
    css = (ESTATICO / "estilo.css").read_text(encoding="utf-8")
    escondidos = re.search(
        r"@media print \{.*?\n\s*(\.lateral[^{]*)\{ display: none; \}", css, re.DOTALL)
    assert escondidos
    assert ".molde .botao" in escondidos.group(1)


# telas de trabalho
JS = ESTATICO / "js"
NODE = shutil.which("node")
DADOS_DE_CALIBRAR = (JS / "telas" / "calibrar_dados.js").as_uri()
precisa_do_node = pytest.mark.skipif(NODE is None, reason="sem o Node")
# imita o servidor: guarda a palavra repetida uma vez só e recusa a de duas palavras
SERVIDOR_DE_LISTAS = """
let guardada = ["achar", "acontecer", "ai", "ainda"].map((palavra) => ({ palavra }));
const montar = () => ({ lista: "stopwords", itens: guardada, total: guardada.length,
  preparada: false, pendentes: { incluir: [], retirar: [] } });
globalThis.fetch = async (endereco, { method, body }) => {
  if (method === "PUT") {
    const itens = JSON.parse(body).itens;
    if (itens.some((i) => i.palavra.includes(" "))) {
      return { ok: false, status: 422, json: async () => ({ erro: "Nada foi gravado.",
        problemas: [{ linha: 1, mensagem: "Há mais de uma palavra na linha." }] }),
      };
    }
    guardada = [...new Set(itens.map((i) => i.palavra))]
      .map((palavra) => ({ palavra }));
  }
  return { ok: true, status: 200, json: async () => montar() };
};
"""


def _rodar_no_node(codigo: str) -> Any:
    """Roda um módulo no Node e devolve o JSON que ele escreve."""
    feito = subprocess.run(
        [str(NODE), "--input-type=module", "-e", codigo],
        capture_output=True, text=True, timeout=30, check=False)
    assert feito.returncode == 0, feito.stderr
    return json.loads(feito.stdout)


@precisa_do_node
def test_editar_a_lista_acha_a_palavra_depois_que_a_repetida_sai() -> None:
    palavras = _rodar_no_node(SERVIDOR_DE_LISTAS + f"""
const {{ abrirListas, acharItem }} = await import("{DADOS_DE_CALIBRAR}");
const listas = await abrirListas("e", "r");
const trocar = (visto, palavra) => {{
  const n = acharItem("stopwords", listas.ver("stopwords").itens, {{ palavra: visto }});
  return listas.mudar("stopwords",
    (itens) => itens.map((i, m) => (m === n ? {{ palavra }} : i)));
}};
await trocar("achar", "acontecer");
await trocar("ai", "xisto");
console.log(JSON.stringify(listas.ver("stopwords").itens.map((i) => i.palavra)));
""")
    assert palavras == ["acontecer", "xisto", "ainda"]


def test_editor_da_lista_nao_guarda_a_posicao_da_linha() -> None:
    texto = (JS / "telas/calibrar_listas.js").read_text(encoding="utf-8")
    assert "acharItem(lista, itens, visto)" in texto
    assert not re.search(r"montarLinha\(item, posicao", texto)


@precisa_do_node
def test_gravacao_recusada_volta_a_lista_e_traz_a_frase_do_servidor() -> None:
    fim = _rodar_no_node(SERVIDOR_DE_LISTAS + f"""
const {{ abrirListas }} = await import("{DADOS_DE_CALIBRAR}");
const listas = await abrirListas("e", "r");
const erro = await listas.incluir("stopwords", [{{ palavra: "duas palavras" }}])
  .catch((e) => e);
console.log(JSON.stringify({{ total: listas.ver("stopwords").itens.length,
  mensagem: erro.message, problema: erro.problemas[0].mensagem }}));
""")
    assert fim == {"total": 4, "mensagem": "Nada foi gravado.",
                   "problema": "Há mais de uma palavra na linha."}


@pytest.mark.parametrize("arquivo, botoes", [
    ("calibrar_bandeja.js", ["Desfazer"]),
    ("calibrar_formas.js", ["Tirar", "Voltar"]),
    ("calibrar_listas.js", ["textos.tirar"]),
])
def test_botao_que_some_ao_ser_clicado_manda_o_erro_para_a_tela(
    arquivo: str, botoes: list[str],
) -> None:
    linhas = (JS / "telas" / arquivo).read_text(encoding="utf-8").splitlines()
    for rotulo in botoes:
        achadas = [t for t in linhas if re.search(rf'botao\("?{rotulo}"?,', t)]
        assert achadas
        assert all("aoFalhar" in t for t in achadas)


@precisa_do_node
@pytest.mark.parametrize("situacao, frase", [
    ("pronta", ""),
    ("nao_rodada", ""),
    ("falhou", "A última preparação não terminou. Prepare o corpus de novo."),
    ("desatualizada", "A pasta do estudo mudou de lugar. Prepare de novo."),
])
def test_preparacao_que_nao_vale_diz_por_que(situacao: str, frase: str) -> None:
    estado, preparo = ((JS / m).as_uri() for m in ("estado.js", "partes/preparo.js"))
    assert frase == _rodar_no_node(f"""
const {{ estado }} = await import("{estado}");
const {{ razaoDoPreparo }} = await import("{preparo}");
estado.rodada = {{ analises: [{{ analise: "prepare", situacao: "{situacao}",
  motivo: "A pasta do estudo mudou de lugar. Prepare de novo." }}] }};
console.log(JSON.stringify(razaoDoPreparo()));
""")


@pytest.mark.parametrize("arquivo", [
    "partes/moldura.js", "telas/calibrar.js", "telas/analisar.js",
    "telas/testar_classes.js"])
def test_quem_depende_da_preparacao_conhece_a_que_nao_terminou(arquivo: str) -> None:
    assert "razaoDoPreparo()" in (JS / arquivo).read_text(encoding="utf-8")


def test_calibrar_mostra_um_botao_de_preparar_por_vez() -> None:
    css = (ESTATICO / "estilo.css").read_text(encoding="utf-8")
    assert re.search(
        r"min-width: 721px\) \{\s*\.topo-tela:has\(~ \.calibrar \.bandeja > "
        r"\.acoes:not\(\[hidden\]\)\) > \.acoes \{ display: none; \}", css)
    estreita = css.split("@media (max-width: 720px) {")[1].split("\n}")[0]
    assert ".bandeja > .acoes { display: none; }" in estreita


@pytest.mark.parametrize("modulo", MODULOS, ids=_nome)
def test_botao_usa_o_vocabulario_da_casa(modulo: Path) -> None:
    texto = modulo.read_text(encoding="utf-8")
    assert not re.search(r'botao\("(?:Desistir|Ver)"', texto)


def test_seletor_volta_para_a_rodada_aberta_ate_a_outra_abrir() -> None:
    texto = (JS / "partes/moldura.js").read_text(encoding="utf-8")
    escolher = texto.split("function aoEscolher() {")[1].split("\n  }\n")[0]
    assert escolher.index("seletor.value = estado.rodada?.id") < escolher.index("ir(")


@precisa_do_node
@pytest.mark.parametrize("escolhidas, frase", [
    ("{}", "A análise completa usa 4."),
    ("{ run_all: { n_classes: 5 } }", "Nesta rodada, a análise completa usa 5."),
])
def test_ajuda_do_campo_diz_o_numero_escolhido_na_rodada(
    escolhidas: str, frase: str,
) -> None:
    opcoes, estado = ((JS / m).as_uri() for m in ("partes/opcoes.js", "estado.js"))
    ajuda = _rodar_no_node(f"""
const {{ estado }} = await import("{estado}");
const {{ escreverAjuda }} = await import("{opcoes}");
estado.catalogo = {{ comandos: [{{ id: "run_all",
  opcoes: [{{ nome: "n_classes", padrao: 4 }}] }}] }};
estado.rodada = {{ opcoes: {escolhidas} }};
console.log(JSON.stringify(escreverAjuda({{ nome: "n_classes", tipo: "inteiro",
  padrao: 3, ajuda: "Quantas classes formar. A análise completa usa 4." }})));
""")
    assert ajuda == f"Quantas classes formar. {frase} Padrão: 3."


NOME_ACESSIVEL = re.compile(
    r'botao\("([^"]+)",[^\n]*?"aria-label": `([^`]*)`')


@pytest.mark.parametrize("arquivo", [
    "ambiente.js", "calibrar_bandeja.js", "calibrar_formas.js", "corpus_grade.js",
    "estudos.js", "testar_classes.js"])
def test_nome_acessivel_comeca_pelo_texto_do_botao(arquivo: str) -> None:
    pares = NOME_ACESSIVEL.findall((JS / "telas" / arquivo).read_text(encoding="utf-8"))
    assert pares
    assert not [(texto, nome) for texto, nome in pares if not nome.startswith(texto)]


def test_ambiente_poe_na_frente_os_rscripts_ao_lado_do_dicionario() -> None:
    texto = (JS / "telas/ambiente.js").read_text(encoding="utf-8")
    assert "resposta.rscripts_ao_lado" in texto
    assert "ordenarAchadas(resposta[nome], vizinha)" in texto
    assert "ao lado do dicionário escolhido" in texto


def test_teste_de_classes_separa_o_resultado_atual_do_proximo() -> None:
    texto = (JS / "telas/testar_classes.js").read_text(encoding="utf-8")
    assert "/resultados/chd`" in texto
    assert 'v.k === emUso && h("span", { class: "quando" }, "em uso")' in texto
    assert '"na próxima análise"' in texto


def test_situacao_do_item_aberto_usa_a_cor_do_item() -> None:
    css = (ESTATICO / "estilo.css").read_text(encoding="utf-8")
    aberta = '.nav a[aria-current="page"] .situacao { color: inherit; }'
    assert css.index(aberta) > css.index(".nav .situacao.falha {")


def test_link_solto_tem_area_de_toque() -> None:
    css = (ESTATICO / "estilo.css").read_text(encoding="utf-8")
    assert ".ajuda a { padding-block: 5px; }" in css
    assert re.search(r"\.recentes li > a \{[^}]*min-height: 44px", css)


def test_unir_ocupa_o_lugar_dos_numeros_e_dos_botoes() -> None:
    texto = (JS / "telas/calibrar_formas.js").read_text(encoding="utf-8")
    assert 'class: "lugar-da-uniao", colspan: COLUNAS.length' in texto
    css = (ESTATICO / "estilo.css").read_text(encoding="utf-8")
    # o campo encolhe antes de a linha quebrar
    assert ".uniao input { flex: 1 1 96px; min-width: 0;" in css


def test_link_de_mais_analises_tem_altura_de_toque() -> None:
    css = (ESTATICO / "estilo.css").read_text(encoding="utf-8")
    regra = re.search(r"\.linhas-de-analise h3 a \{([^}]*)\}", css)
    assert regra
    assert "display: inline-block" in regra[1] and "padding-block: 5px" in regra[1]


FRASES_COM_ARQUIVO = [
    (str(ArquivoDanificado("forms.csv", "Prepare de novo.")),
     "Um arquivo da preparação está danificado. Prepare de novo."),
    (str(ArquivoDanificado("chd/chd_classes.csv", "Rode de novo.")),
     "Um arquivo do resultado está danificado. Rode de novo."),
    *((MSG_COPIA_PERDIDA.format(arquivo=listas.ARQUIVOS[lista]),
       f"A cópia {nome} que a preparação usou sumiu ou foi mexida. Prepare de novo.")
      for lista, nome in ((listas.STOPWORDS, "das palavras tiradas"),
                          (listas.SINONIMOS, "dos sinônimos"),
                          (listas.EXPRESSOES, "das expressões"))),
    ("Um documento mudou depois da preparação. Prepare de novo.",
     "Um documento mudou depois da preparação. Prepare de novo."),
]


@precisa_do_node
def test_frase_do_servidor_aparece_sem_nome_de_arquivo() -> None:
    frases = json.dumps([do_servidor for do_servidor, _ in FRASES_COM_ARQUIVO])
    assert _rodar_no_node(f"""
const {{ semNomeDeArquivo }} = await import("{(JS / 'frases.js').as_uri()}");
console.log(JSON.stringify({frases}.map(semNomeDeArquivo)));
""") == [na_tela for _, na_tela in FRASES_COM_ARQUIVO]


@precisa_do_node
def test_rodada_com_a_ficha_danificada_aparece_sem_nome() -> None:
    assert _rodar_no_node(f"""
const {{ nomeDaRodada }} = await import("{(JS / 'estado.js').as_uri()}");
console.log(JSON.stringify([{{ id: "r02-listas", nome: "r02-listas" }},
  {{ id: "r02-listas", nome: "Listas" }}].map(nomeDaRodada)));
""") == ["r02 sem nome", "r02 Listas"]


def test_editor_diz_que_a_lista_se_perdeu_em_vez_de_vazia() -> None:
    texto = (JS / "telas/calibrar_listas.js").read_text(encoding="utf-8")
    assert "A lista usada nesta rodada se perdeu." in texto
    assert '!perdida && h("li", { class: "vazio" }' in texto


def test_bandeja_abre_com_a_ultima_preparacao_ilegivel() -> None:
    texto = (JS / "telas/calibrar_bandeja.js").read_text(encoding="utf-8")
    assert "if (atual.danificado || !atual.numeros) return" in texto
    assert "const grupos = ilegivel ? [] :" in texto


DANOS = (JS / "partes" / "danos.js").as_uri()
ESTADO = (JS / "estado.js").as_uri()


@precisa_do_node
@pytest.mark.parametrize("aviso, dano", [
    (None, ""),
    (MSG_FICHA_DANIFICADA.format(pasta="/x/copias"), "danificada"),
    (MSG_FICHA_REFEITA.format(copia="/x/copias/rodada-1.json"), "refeita"),
])
def test_pagina_separa_a_ficha_danificada_da_refeita(
    aviso: str | None, dano: str,
) -> None:
    assert dano == _rodar_no_node(f"""
const {{ estado }} = await import("{ESTADO}");
const {{ lerDanoDaFicha }} = await import("{DANOS}");
estado.rodada = {{ aviso_da_ficha: {json.dumps(aviso)} }};
console.log(JSON.stringify(lerDanoDaFicha()));
""")


@precisa_do_node
@pytest.mark.parametrize("perdidas, leva", [
    ([], "as listas e as opções"),
    (["stopwords"], "as opções e as outras listas"),
    (["stopwords", "sinonimos", "expressoes"], "as opções"),
])
def test_rodada_nova_diz_so_o_que_leva(perdidas: list[str], leva: str) -> None:
    assert leva == _rodar_no_node(f"""
const {{ estado }} = await import("{ESTADO}");
const {{ oQueCopia }} = await import("{DANOS}");
estado.rodada = {{ listas_perdidas: {json.dumps(perdidas)} }};
console.log(JSON.stringify(oQueCopia()));
""")


@precisa_do_node
@pytest.mark.parametrize("status", [200, 404])
def test_encerrar_a_de_outra_sessao_avisa_a_tela_uma_vez(status: int) -> None:
    fim = _rodar_no_node(f"""
globalThis.document = {{ addEventListener() {{}} }};
globalThis.addEventListener = () => {{}};
const pedidos = [];
let viva = true;
globalThis.fetch = async (endereco, {{ method }}) => {{
  pedidos.push(`${{method}} ${{endereco}}`);
  const cancelou = endereco.endsWith("/cancelar");
  if (cancelou) viva = false;
  const status = cancelou ? {status} : 200;
  const corpo = endereco.includes("/tarefas/") ? {{ id: "t1", rodada: "r" }}
    : {{ id: "r", tarefa_orfa: viva ? {{ id: "t1" }} : null }};
  return {{ ok: status === 200, status, json: async () => corpo }};
}};
const {{ estado }} = await import("{ESTADO}");
const {{ encerrarOrfa, quandoTerminar, relerOrfa }} =
  await import("{(JS / 'tarefas.js').as_uri()}");
estado.estudo = {{ id: "e" }};
estado.rodada = {{ id: "r", tarefa_orfa: {{ id: "t1" }} }};
const avisos = [];
quandoTerminar((tarefa) => avisos.push(tarefa.id));
await relerOrfa();
await Promise.all([encerrarOrfa({{ id: "t1" }}), relerOrfa()]);
console.log(JSON.stringify({{ avisos, primeiro: pedidos[0],
  cancelou: pedidos.includes("POST /api/tarefas/t1/cancelar"),
  orfa: estado.rodada.tarefa_orfa }}));
""")
    assert fim == {"avisos": ["t1"], "primeiro": "GET /api/estudos/e/rodadas/r",
                   "cancelou": True, "orfa": None}


def test_encerrar_a_de_outra_sessao_pede_confirmacao() -> None:
    texto = (JS / "partes/recados_da_rodada.js").read_text(encoding="utf-8")
    assert "Uma análise de uma sessão anterior ainda está rodando." in texto
    assert re.search(r'botao\("Encerrar a análise", .*confirmar\(\)', texto)
    assert len(re.findall(r"encerrarOrfa\(", texto)) == 1
    assert re.search(r'botao\("Encerrar", .*encerrarOrfa\(orfa\)', texto)


@pytest.mark.parametrize("arquivo", [
    "telas/analisar.js", "telas/calibrar.js", "telas/testar_classes.js"])
def test_tela_que_roda_espera_a_de_outra_sessao(arquivo: str) -> None:
    assert "razaoDaOrfa()" in (JS / arquivo).read_text(encoding="utf-8")


def test_calibrar_abre_com_a_tabela_de_formas_danificada() -> None:
    texto = (JS / "telas/calibrar.js").read_text(encoding="utf-8")
    assert "preparacao.atual.danificado ? null : pedir(" in texto
    assert "if (resposta) formas.trocarFormas(resposta.formas);" in texto


@pytest.mark.parametrize("modulo", MODULOS, ids=_nome)
def test_tela_nao_cita_arquivo_interno(modulo: Path) -> None:
    texto = modulo.read_text(encoding="utf-8")
    frases = re.findall(r'"([^"\n]* [^"\n]*)"', texto)
    internos = re.compile(r"(rodada|prepared|manifesto\w*)\.json|forms\.csv")
    assert not [f for f in frases if internos.search(f)]
