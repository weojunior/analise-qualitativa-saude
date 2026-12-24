"""Regras da página da interface que dão para conferir pelo texto dos arquivos."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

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
