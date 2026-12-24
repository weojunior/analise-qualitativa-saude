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
