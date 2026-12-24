"""Frases do pipeline reescritas para quem não programa.

O texto original continua no registro da tarefa e nos arquivos da saída. Aviso
sem frase aqui sai como está.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from typing import Any

Frase = Callable[[re.Match[str]], str]


def traduzir(texto: str) -> str:
    """Reescreve um aviso ou erro conhecido.

    Args:
        texto: frase do pipeline, sem o marcador de aviso.

    Returns:
        A frase da tela, ou o próprio texto se ele não é conhecido.
    """
    for padrao, frase in FRASES:
        if achado := padrao.fullmatch(texto.strip()):
            return frase(achado)
    return texto


def traduzir_registro(registro: dict[str, Any]) -> dict[str, Any]:
    """Reescreve as frases de um registro de tarefa para a tela.

    Args:
        registro: registro completo ou resumido.

    Returns:
        Uma cópia com ``mensagem``, ``avisos`` e a mensagem dos passos
        reescritos.
    """
    copia = {**registro}
    if isinstance(copia.get("mensagem"), str):
        copia["mensagem"] = traduzir(copia["mensagem"])
    if isinstance(copia.get("avisos"), list):
        copia["avisos"] = [traduzir(str(a)) for a in copia["avisos"]]
    if isinstance(copia.get("passos"), list):
        copia["passos"] = [
            {**p, "mensagem": traduzir(p["mensagem"])}
            if isinstance(p.get("mensagem"), str) else p for p in copia["passos"]]
    return copia


def _enumerar(itens: list[str]) -> str:
    """Junta com vírgulas e com "e" antes do último."""
    if len(itens) < 2:
        return "".join(itens)
    return f"{', '.join(itens[:-1])} e {itens[-1]}"


def _descrever_pequenas(achado: re.Match[str]) -> str:
    """Classes com poucos trechos."""
    classes = achado["classes"].split(", ")
    if len(classes) == 1:
        return f"A classe {classes[0]} tem menos de {achado['minimo']} trechos."
    return f"As classes {_enumerar(classes)} têm menos de {achado['minimo']} trechos."


def _descrever_frageis(achado: re.Match[str]) -> str:
    """Formas de qui-quadrado frágil. Mantém o termo que a página procura."""
    partes = _enumerar([f"{n} na classe {c}" for c, n in re.findall(
        r"C(\d+):(\d+)", achado["classes"])])
    if achado["n"] == "1":
        return (f"1 forma tem célula esperada menor que 5 ({partes}). "
                "Interprete o qui-quadrado dela com cautela.")
    return (f"{achado['n']} formas têm célula esperada menor que 5 ({partes}). "
            "Interprete o qui-quadrado delas com cautela.")


def _descrever_sem_valor(achado: re.Match[str]) -> str:
    """Trechos fora da comparação por variável."""
    esta, fica = ("está", "fica") if achado["n"] == "1" else ("estão", "ficam")
    return (f"{achado['n']} de {achado['total']} trechos {esta} sem valor em "
            f"{achado['variavel']} e {fica} fora das comparações dessa variável.")


def _descrever_fora(achado: re.Match[str]) -> str:
    """Trechos que ficaram sem classe por falta de forma."""
    if achado["n"] == "1":
        return ("1 trecho ficou sem nenhuma das palavras analisadas e não entrou em "
                "nenhuma classe.")
    return (f"{achado['n']} trechos ficaram sem nenhuma das palavras analisadas e não "
            "entraram em nenhuma classe.")


#: Cada frase do pipeline e a frase da tela. A referência é a origem no código.
FRASES: tuple[tuple[re.Pattern[str], Frase], ...] = tuple(
    (re.compile(padrao), frase) for padrao, frase in (
        # run_chd.py
        (r"Classes pequenas \(<(?P<minimo>\d+) UCEs\): \[(?P<classes>[\d, ]+)\]\.",
         _descrever_pequenas),
        (r"(?P<n>\d+) formas características têm célula esperada <5 .*"
         r"Por classe: (?P<classes>.+)", _descrever_frageis),
        (r"Atingiu (\d+) de (\d+) classes pedidas .*",
         lambda a: f"Você pediu {a[2]} classes e o corpus só se dividiu em {a[1]}."),
        (r"Estabilidade pulada: .*",
         lambda _: "A estabilidade não foi medida, porque ela compara trechos de "
                   "classes diferentes e só há uma classe."),
        (r"Referência R pulada: .*",
         lambda _: "A conferência com o R não foi feita, porque o método original "
                   "divide o corpus em pelo menos 2 classes."),
        # labiialex_pipeline/reinert.py
        (r"(?P<n>\d+) UCE\(s\) ficaram sem forma no subconjunto .*", _descrever_fora),
        # labiialex_pipeline/matrix.py
        (r"Apenas (\d+) UCEs; mínimo (\d+)\..*",
         lambda a: f"O corpus tem trechos de menos: {a[1]}, e a análise precisa de "
                   f"pelo menos {a[2]}. Junte mais documentos."),
        (r"Apenas (\d+) UCEs com forma retida \(de (\d+)\); mínimo (\d+)\..*",
         lambda a: f"Só {a[1]} de {a[2]} trechos têm palavras para analisar, e a "
                   f"análise precisa de pelo menos {a[3]}. Diminua a frequência "
                   "mínima ou junte mais documentos."),
        # run_afc_spec.py
        (r"(?P<n>\d+) de (?P<total>\d+) UCEs sem valor em (?P<variavel>.+) ficam "
         r"fora das especificidades e da AFC dessa variável\.", _descrever_sem_valor),
        # run_simi.py e labiialex_pipeline/similitude.py
        (r"ForceAtlas2 não convergiu em (\d+) iterações; .*",
         lambda _: "O desenho da rede pode sair um pouco diferente em outro "
                   "computador. As ligações e os grupos são os mesmos."),
        (r"python-igraph não instalado; .*",
         lambda _: "Os grupos de palavras da rede não foram calculados, porque falta "
                   "um programa (python-igraph). Abra a tela Ambiente."),
    ))
