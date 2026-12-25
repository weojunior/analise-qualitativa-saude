#!/usr/bin/env python3
"""Parte 3: AFC (classes x formas), especificidades e AFC por variável, Python x R.

Pré-requisito: ter rodado a Parte 2 (run_chd.py) -- usa chd/chd_classes.csv.

Uso:
    python run_afc_spec.py --prepared OUT_DIR [--n-classes 3] [--variables tema,grupo]

Saídas em OUT_DIR/afc_spec/:
    afc_coords_forms.csv / afc_coords_classes.csv   coordenadas fatoriais
    afc_inertia.csv                                 autovalores e % de inércia (Py x R)
    afc_plane.png                                   plano fatorial (classes + formas)
    specificities_<var>.csv                         especificidades por modalidade (Py)
    afc_var_<var>_coords_forms.csv /
    afc_var_<var>_coords_modalidades.csv            AFC formas x modalidades
    afc_var_<var>_inertia.csv                       autovalores e % de inércia (Py x R)
    afc_var_<var>_plane.png                         plano (modalidades + formas)
    afc_spec_comparison.json                        cruzamento Python x R

Com menos de 2 classes na CHD, a AFC das classes é pulada (o motivo vai para o
afc_spec_comparison.json) e as outras análises seguem. A AFC por variável usa
as mesmas variáveis das especificidades, roda qualquer que seja o número de
classes e pula a variável com menos de 3 modalidades. Com exatamente 3, o
plano dos eixos 1 e 2 explica 100% da inércia por construção, e o aviso sai no
console e no json.

A UCE sem valor numa variável (documento sem a variável, campo vazio ou só com
espaço) fica fora das especificidades e da AFC dessa variável, e só delas. A
contagem dessas UCEs por variável vai para o json (``uces_sem_valor``) e, quando
passa de zero, para o console. A variável sem nenhuma UCE com valor é pulada
com motivo, sem chamar o R.

Os arquivos por variável levam o nome dela em <var>, com /, : e barra invertida
trocados por _ e cortado em 120 bytes. A variável cujo arquivo teria o nome do de
outra (tema e Tema no macOS, tema e tema_r) ganha _2 no nome. O console avisa e o
json traz a correspondência em ``nomes_de_arquivo``.

A etapa confere antes se a CHD da pasta é da preparação atual e para com erro
quando não é. As saídas de uma rodada anterior são apagadas antes do cálculo, com
um aviso no console, inclusive as de uma variável que saiu do estudo (pelo json
anterior) e as da variável do estudo que está fora desta rodada (--variables).
Depois da rodada, a pasta só tem o que ela gravou. Só saem os nomes exatos que a
etapa grava.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import textwrap
import unicodedata
from collections.abc import Callable, Sequence
from dataclasses import fields
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from scipy import sparse

sys.path.insert(0, str(Path(__file__).resolve().parent))
from labiialex_pipeline import figuras, manifesto  # noqa: E402
from labiialex_pipeline.afc import class_form_table, correspondence_analysis  # noqa: E402
from labiialex_pipeline.figuras_classes import desenhar_especificidades  # noqa: E402
from labiialex_pipeline.nome_de_arquivo import cortar_nome  # noqa: E402
from labiialex_pipeline.pasta_preparada import (  # noqa: E402
    NOME_DTM,
    NOME_UCE_META,
    exigir_chd_atual,
    ler_pasta_preparada,
)
from labiialex_pipeline.rotulos_plano import (  # noqa: E402
    Caixa,
    achar_lugar,
    tem_linha,
)
from labiialex_pipeline.rscript import run_rscript  # noqa: E402
from labiialex_pipeline.saida_etapa import (  # noqa: E402
    abrir_etapa,
    apagar_saidas_anteriores,
    avisar,
    aviso_de_apagados,
    ler_tabela_do_r,
    motivo_sem_r,
    texto_json,
)
from labiialex_pipeline.variaveis import (  # noqa: E402
    contar_uces_sem_valor,
    uces_com_valor,
)
from labiialex_pipeline.specificities import (  # noqa: E402
    Specificity,
    build_form_part_table,
    specificities,
)
from labiialex_pipeline.argtypes import non_negative_int  # noqa: E402
from labiialex_pipeline.errors import (  # noqa: E402
    EXIT_PIPELINE_ERROR,
    AfcError,
    ConfigError,
    PipelineError,
)

R_DIR = Path(__file__).resolve().parent / "r"
META_NON_VARS = {"uce_id", "uci_id", "n_tokens", "n_active", "classe_py", "classe_r"}
#: A AFC de k classes tem no máximo k - 1 eixos: com uma classe não há eixo.
MIN_CLASSES_AFC = 2
#: Com 2 modalidades a AFC por variável tem um eixo só e não forma plano.
MIN_MODALITIES_AFC_VAR = 3
#: Com 3 modalidades há 2 eixos, e o plano guarda toda a inércia.
FULL_PLANE_MODALITIES = 3
FULL_PLANE_WARNING = (f"o plano explica 100% por construção "
                      f"({FULL_PLANE_MODALITIES} modalidades)")
#: Como ler o plano, na nota dele.
AXIS_NOTE = ("Losangos próximos têm uso parecido das palavras. Percentual: parte da "
             "variação que o eixo mostra.")
#: Motivo de pular a variável em que nenhuma UCE tem valor.
ALL_MISSING_REASON = "nenhuma UCE tem valor na variável"
#: Motivo de pular a tabela sem inércia, em que a AFC não tem eixo.
NO_AXIS_REASON = ("as formas se distribuem nas mesmas proporções em todas as "
                  "colunas da tabela, e a AFC não tem eixo")
#: Colunas das tabelas gravadas pelo ``afc_reference.R`` e o ``specif_reference.R``.
R_EIG_COLUMNS = ("eixo", "autovalor", "inercia_pct")
R_SPEC_COLUMNS = ("forma", "parte", "score")
#: Menor número de pares para comparar os escores com os do R.
MIN_PAIRS_R = 3
#: Motivo de não haver correlação com pares suficientes.
CONSTANT_SCORES_REASON = ("os escores do Python ou do R são todos iguais ou não "
                          "são finitos, e a correlação não existe")
#: Eixos do plano fatorial.
PLANE_AXES = 2
#: Formas no plano, no máximo: as de maior contribuição aos dois eixos.
MAX_PLANE_FORMS = 30
#: Margem em volta dos pontos, para caberem os rótulos dos que estão na borda.
PLANE_MARGIN = 0.18
#: Largura, em caracteres, em que o nome da coluna quebra de linha no plano.
PLANE_NAME_WIDTH = 24
#: Altura do plano, em polegadas.
PLANE_HEIGHT = 6.0
#: Lado, em pontos tipográficos, do espaço da marca da coluna e do ponto da forma.
MARK_POINTS = 9.0
DOT_POINTS = 2.6
#: Espaço, em pontos, entre um rótulo e o vizinho.
LABEL_PADDING = 2.0
#: Menor distância, em pontos, entre a linha de um rótulo e o ponto de outro.
LEADER_CLEARANCE = 2.0
#: Coluna da AFC das classes, para o nome por extenso na figura.
CLASS_LABEL = re.compile(r"^classe(\d+)$")
#: As especificidades comparam pelo menos 2 modalidades.
MIN_MODALITIES_SPEC = 2
#: Aviso da limpeza dos arquivos de rodada anterior de uma variável pulada.
REMOVED_WARNING = ("{n} {noun} {analysis} de {var} de uma rodada anterior foram "
                   "apagados, porque a variável foi pulada nesta rodada.")
#: Caracteres que o nome de um arquivo não aceita no macOS, no Linux ou no Windows.
FILE_NAME_FORBIDDEN = re.compile(r"[/:\\]")
#: Prefixo e nome das colunas nos arquivos da AFC das classes.
CLASS_PREFIX = "afc"
CLASS_COL_KIND = "classes"
#: Manifesto da etapa, na pasta de saída.
MANIFEST_FILE = "manifesto_afc_spec.json"
#: Cruzamento Python x R da etapa.
COMPARISON_FILE = "afc_spec_comparison.json"
#: Chave do json com o nome nos arquivos de cada variável que não usa o próprio.
#: Só existe quando há alguma.
STEMS_KEY = "nomes_de_arquivo"
#: Aviso da variável cujos arquivos não levam o nome dela.
RENAMED_WARNING = ("os arquivos de {var} saem com o nome {stem}, "
                   "porque o nome da variável tem /, : ou barra invertida, é "
                   "longo demais ou se confunde com o arquivo de outra variável.")
#: Fim do aviso da limpeza quando saem arquivos de variáveis fora da rodada.
OTHER_VARIABLES_HINT = " Para ter as outras variáveis, rode de novo sem --variables."
#: Nome de cada análise por variável no aviso da limpeza.
SPEC_ANALYSIS = "das especificidades"
AFC_VAR_ANALYSIS = "da AFC por variável"


def spec_skip_reason(labels: list[str]) -> str | None:
    """Diz por que as especificidades de uma variável não podem rodar.

    Args:
        labels: modalidade da variável em cada UCE com valor.

    Returns:
        ``ALL_MISSING_REASON`` sem nenhuma UCE com valor, o motivo quando a
        variável tem menos de ``MIN_MODALITIES_SPEC`` modalidades, senão None.
    """
    if not labels:
        return ALL_MISSING_REASON
    n_modalities = len(set(labels))
    if n_modalities >= MIN_MODALITIES_SPEC:
        return None
    return (f"a variável tem {n_modalities} modalidade, e as especificidades "
            f"precisam de pelo menos {MIN_MODALITIES_SPEC}")


def afc_skip_reason(assignments: np.ndarray) -> str | None:
    """Diz por que a AFC das classes não pode rodar.

    Args:
        assignments: classe da CHD de cada UCE, com 0 para a UCE que saiu da
            classificação.

    Returns:
        O motivo, quando há menos de ``MIN_CLASSES_AFC`` classes com UCE;
        senão None.
    """
    n_present = np.unique(assignments[assignments > 0]).size
    if n_present >= MIN_CLASSES_AFC:
        return None
    return (f"a CHD tem {n_present} classe, e a AFC precisa de pelo menos "
            f"{MIN_CLASSES_AFC}")


def afc_var_skip_reason(labels: list[str]) -> str | None:
    """Diz por que a AFC de uma variável não pode rodar.

    Args:
        labels: modalidade da variável em cada UCE.

    Returns:
        O motivo, quando a variável tem menos de ``MIN_MODALITIES_AFC_VAR``
        modalidades; senão None.
    """
    n_modalities = len(set(labels))
    if n_modalities >= MIN_MODALITIES_AFC_VAR:
        return None
    noun = "modalidade" if n_modalities == 1 else "modalidades"
    return (f"a variável tem {n_modalities} {noun}, e a AFC por variável "
            f"precisa de pelo menos {MIN_MODALITIES_AFC_VAR}")


def afc_var_warning(n_modalities: int) -> str | None:
    """Avisa quando o plano fatorial guarda toda a inércia por construção.

    Args:
        n_modalities: número de modalidades da variável.

    Returns:
        ``FULL_PLANE_WARNING`` com exatamente ``FULL_PLANE_MODALITIES``
        modalidades; senão None.
    """
    if n_modalities == FULL_PLANE_MODALITIES:
        return FULL_PLANE_WARNING
    return None


def spec_output_names(var: str) -> list[str]:
    """Diz os nomes dos arquivos que as especificidades gravam para a variável.

    Args:
        var: nome da variável.

    Returns:
        Os nomes, na pasta ``afc_spec``, que o ``do_specificities`` grava.
    """
    return [f"specificities_{var}.csv", f"_spec_table_{var}.csv",
            f"specificities_{var}_r.csv", f"specificities_{var}.png"]


def afc_output_names(prefix: str, col_kind: str) -> list[str]:
    """Diz os nomes dos arquivos que o ``_run_afc`` grava com o prefixo dado.

    Args:
        prefix: início do nome dos arquivos (ex.: ``afc_var_tema``).
        col_kind: nome das colunas no arquivo de coordenadas.

    Returns:
        Os nomes, na pasta ``afc_spec``, das coordenadas, da tabela enviada
        ao R, da inércia do R e do Python e do plano.
    """
    return [f"{prefix}_coords_forms.csv", f"{prefix}_coords_{col_kind}.csv",
            f"_{prefix}_table.csv", f"{prefix}_inertia_r.csv",
            f"{prefix}_inertia.csv", f"{prefix}_plane.png"]


def afc_var_output_names(var: str) -> list[str]:
    """Diz os nomes dos arquivos que a AFC por variável grava para a variável.

    Args:
        var: nome da variável.

    Returns:
        Os nomes, na pasta ``afc_spec``, que o ``do_afc_by_variable`` grava.
    """
    return afc_output_names(f"afc_var_{var}", "modalidades")


def _file_stem(var: str) -> str:
    """Nome da variável sem os caracteres proibidos e cortado no limite."""
    return cortar_nome(FILE_NAME_FORBIDDEN.sub("_", var))


def output_stems(variables: list[str]) -> dict[str, str]:
    """Dá a cada variável o nome que ela leva nos arquivos.

    É o nome da variável, com ``/``, ``:`` e barra invertida trocados por
    ``_`` e cortado por ``cortar_nome``. Se um arquivo dela teria o nome
    de um arquivo de outra variável, o nome ganha ``_2``, ``_3`` e assim por
    diante. Isso vale para duas que ficam iguais depois da troca ou do corte,
    para duas que só diferem na caixa ou na forma de acentuar (o disco do macOS
    as trata como o mesmo arquivo) e para ``tema`` e ``tema_r``, porque a saída
    do R de ``tema`` termina em ``_r``. Os nomes próprios são dados antes dos
    trocados, na ordem das variáveis.

    Args:
        variables: variáveis do estudo, na ordem do ``chd_classes.csv``.

    Returns:
        O nome de cada variável nos arquivos, na ordem de ``variables``.
    """
    clean = {var: _file_stem(var) for var in variables}
    stems: dict[str, str] = {}
    used: set[str] = set()
    for var in clean:
        if clean[var] == var and not used & _file_keys(var):
            stems[var] = var
            used |= _file_keys(var)
    for var in (v for v in clean if v not in stems):
        stem, n = clean[var], 1
        while used & _file_keys(stem):
            n += 1
            stem = f"{clean[var]}_{n}"
        stems[var] = stem
        used |= _file_keys(stem)
    return {var: stems[var] for var in clean}


def _file_key(name: str) -> str:
    """Forma do nome em que o disco do macOS compara dois arquivos."""
    return unicodedata.normalize("NFC", name).casefold()


def _file_keys(stem: str) -> set[str]:
    """Nomes, em forma de comparação, de todos os arquivos de uma variável."""
    return {_file_key(n) for n in spec_output_names(stem) + afc_var_output_names(stem)}


def _previous_stems(out_dir: Path) -> dict[str, str]:
    """Lê do json da rodada anterior o nome de cada variável nos arquivos.

    Args:
        out_dir: pasta de saída da etapa.

    Returns:
        Por variável da rodada anterior, o nome nos arquivos. Vazio sem o json
        ou com ele ilegível.
    """
    try:
        previous = json.loads((out_dir / COMPARISON_FILE).read_text(encoding="utf-8"))
        variables = [*previous.get("specificities", {}),
                     *previous.get("afc_por_variavel", {})]
        renamed = previous.get(STEMS_KEY, {})
        return {var: FILE_NAME_FORBIDDEN.sub("_", renamed.get(var, var))
                for var in dict.fromkeys(variables)}
    except (OSError, ValueError, AttributeError, TypeError):
        return {}


def previous_output_names(out_dir: Path, stems: dict[str, str]) -> list[str]:
    """Diz os arquivos de rodada anterior que esta rodada tem de apagar.

    Entram o manifesto, que sai primeiro, os da AFC das classes, os de todas as
    variáveis do estudo, também as que estão fora desta rodada (``--variables``),
    os de cada variável do json anterior e, por último, o próprio json.

    Args:
        out_dir: pasta de saída da etapa.
        stems: nome nos arquivos de cada variável do estudo (``output_stems``).

    Returns:
        Os nomes exatos, sem repetição, na ordem em que devem ser apagados.
    """
    names = [name for stem in [*stems.values(), *_previous_stems(out_dir).values()]
             for name in spec_output_names(stem) + afc_var_output_names(stem)]
    names += afc_output_names(CLASS_PREFIX, CLASS_COL_KIND)
    return list(dict.fromkeys([MANIFEST_FILE, *names, COMPARISON_FILE]))


def _clean_previous_run(
    out_dir: Path, variables: list[str], stems: dict[str, str], avisos: list[str],
) -> list[str]:
    """Apaga as saídas da rodada anterior, avisa e devolve os nomes apagados.

    Args:
        out_dir: pasta de saída da etapa.
        variables: variáveis desta rodada.
        stems: nome nos arquivos de cada variável do estudo.
        avisos: avisos da etapa, que recebem o da limpeza.

    Returns:
        Os nomes apagados.
    """
    removed = apagar_saidas_anteriores(out_dir, previous_output_names(out_dir, stems))
    others = {name for var, stem in stems.items() if var not in variables
              for name in spec_output_names(stem) + afc_var_output_names(stem)}
    if warning := aviso_de_apagados(out_dir, removed):
        avisar(avisos,
               warning + (OTHER_VARIABLES_HINT if others & set(removed) else ""))
    return removed


def _removed_by_variable(
    removed: list[str], skipped: list[str], stems: dict[str, str],
    output_names: Callable[[str], list[str]],
) -> dict[str, list[str]]:
    """Separa, dos arquivos apagados, os das variáveis puladas nesta rodada.

    Args:
        removed: nomes apagados no começo da rodada.
        skipped: variáveis puladas nesta rodada, na ordem da rodada.
        stems: nome nos arquivos de cada variável do estudo.
        output_names: função que dá os nomes dos arquivos de uma variável.

    Returns:
        Por variável pulada que tinha arquivo antigo, os nomes apagados.
    """
    by_variable = {var: [name for name in output_names(stems[var]) if name in removed]
                   for var in skipped}
    return {var: names for var, names in by_variable.items() if names}


def _print_removed(
    removed: dict[str, list[str]], analysis: str, avisos: list[str],
) -> None:
    """Mostra uma linha de aviso por variável com arquivo antigo apagado.

    Args:
        removed: resultado do ``_removed_by_variable``.
        analysis: nome da análise no aviso (ex.: ``SPEC_ANALYSIS``).
        avisos: avisos da etapa, que recebem os de cada variável.
    """
    for var, names in removed.items():
        noun = "arquivo" if len(names) == 1 else "arquivos"
        avisar(avisos, REMOVED_WARNING.format(n=len(names), noun=noun,
                                              analysis=analysis, var=var))


def _skipped(cmp: dict[str, dict]) -> list[str]:
    """Diz as variáveis puladas num resultado por variável.

    Args:
        cmp: resultado do ``do_specificities`` ou do ``do_afc_by_variable``.

    Returns:
        As variáveis com ``pulada``, na ordem do resultado.
    """
    return [var for var, c in cmp.items() if c.get("pulada")]


def variaveis_da_rodada(
    pedido: str, study_vars: list[str], columns: list[str],
) -> list[str]:
    """Diz as variáveis a analisar, pela opção ``--variables``.

    Args:
        pedido: valor da opção, nomes separados por vírgula, ou vazio para
            todas as variáveis do estudo.
        study_vars: variáveis do estudo, na ordem do ``chd_classes.csv``.
        columns: todas as colunas do ``chd_classes.csv``. Uma coluna que não é
            variável do estudo, como o ``uci_id``, também pode ser pedida.

    Returns:
        As variáveis, sem repetição.

    Raises:
        ConfigError: quando um nome pedido não é coluna do estudo.
    """
    pedidas = list(dict.fromkeys(v.strip() for v in pedido.split(",") if v.strip()))
    if not pedidas:
        return study_vars
    fora = [v for v in pedidas if v not in columns]
    if fora:
        existentes = ", ".join(study_vars) or "nenhuma"
        raise ConfigError(
            f"--variables traz nome que não é variável do estudo: "
            f"{', '.join(fora)}. Variáveis do estudo: {existentes}")
    return pedidas


def load_dtm(path: Path):
    frame = pd.read_csv(path, sep=";", dtype=str, encoding="utf-8")
    uce_ids = frame.iloc[:, 0].astype(str).tolist()
    forms = list(frame.columns[1:])
    values = frame.iloc[:, 1:].to_numpy(dtype=np.int8)
    return values, forms, uce_ids


def write_table_csv(table: np.ndarray, rows: list[str], cols: list[str], path: Path):
    frame = pd.DataFrame(table.astype(int), index=rows, columns=cols)
    frame.to_csv(path, sep=";", encoding="utf-8")


def run_r(script: str, *script_args: str) -> subprocess.CompletedProcess:
    return run_rscript(R_DIR / script, *script_args)


def _rodar_referencia(
    script: str, table_path: Path, r_out: Path, analysis: str, avisos: list[str],
    columns: Sequence[str], numeric: Sequence[str] = (), **reading: Any,
) -> tuple[pd.DataFrame | None, str | None]:
    """Roda um script de referência do R sem deixar saída de outra rodada.

    A saída do R é apagada antes da chamada, e a de uma chamada que falhou
    também. O arquivo só fica na pasta quando o R terminou com código 0 nesta
    rodada e gravou a tabela esperada.

    Args:
        script: nome do script em ``r/``.
        table_path: tabela enviada ao R.
        r_out: arquivo que o script grava.
        analysis: nome da análise no aviso (ex.: ``das especificidades de tema``).
        avisos: avisos da etapa, que recebem o do R que falhou.
        columns: colunas que a tabela do R tem de trazer.
        numeric: as que só podem ter número.
        **reading: opções da leitura da tabela.

    Returns:
        A tabela do R e None, ou None e o motivo de a conferência ter ficado de
        fora, que também sai no console.
    """
    r_out.unlink(missing_ok=True)
    proc = run_r(script, table_path, r_out)
    print(proc.stdout.strip() or proc.stderr.strip()[:300])
    r_table = ler_tabela_do_r(proc, r_out, columns, numeric, **reading)
    if r_table is not None:
        return r_table, None
    r_out.unlink(missing_ok=True)
    reason = motivo_sem_r(proc)
    avisar(avisos, f"a conferência {analysis} com o R ficou de fora. {reason}")
    return None, reason


def do_afc(dtm, forms, assignments, n_classes, out_dir, avisos=None) -> dict:
    table, row_labels = class_form_table(dtm.astype(float), assignments, forms, n_classes)
    col_labels = [f"classe{c}" for c in range(1, n_classes + 1)]
    return _run_afc(table, row_labels, col_labels, out_dir, prefix=CLASS_PREFIX,
                    col_kind=CLASS_COL_KIND, note="Classes da CHD e palavras.",
                    analysis="da AFC das classes", avisos=avisos)


def do_afc_by_variable(
    dtm: np.ndarray,
    forms: list[str],
    meta: pd.DataFrame,
    variables: list[str],
    out_dir: Path,
    stems: dict[str, str] | None = None,
    avisos: list[str] | None = None,
) -> dict:
    """Roda a AFC formas x modalidades de cada variável.

    Só entram as UCEs com valor na variável (``uces_com_valor``). A variável
    sem nenhuma UCE com valor é pulada com ``ALL_MISSING_REASON``, e a com
    menos de ``MIN_MODALITIES_AFC_VAR`` modalidades é pulada e fica só nas
    especificidades.

    Args:
        dtm: matriz UCE x formas.
        forms: formas, na ordem das colunas da ``dtm``.
        meta: uma coluna por variável, com as UCEs na ordem das linhas da ``dtm``.
        variables: variáveis a analisar.
        out_dir: pasta de saída.
        stems: nome da variável nos arquivos (``output_stems``). Sem ele, o
            próprio nome.
        avisos: avisos da etapa, que recebem os do R que falhou.

    Returns:
        Por variável, a inércia conferida com o R, o número de modalidades e
        o aviso do plano, ou o motivo de a variável ter sido pulada.
    """
    cmp: dict = {}
    for var in variables:
        mask, labels = uces_com_valor(meta[var])
        skip_reason = afc_var_skip_reason(labels) if labels else ALL_MISSING_REASON
        if skip_reason:
            cmp[var] = {"pulada": True, "motivo": skip_reason}
            continue
        table, parts = build_form_part_table(dtm[mask].astype(float), labels, forms)
        prefix = f"afc_var_{(stems or {}).get(var, var)}"
        var_cmp = _run_afc(table, forms, parts, out_dir, prefix=prefix,
                           col_kind="modalidades",
                           note=f"Grupos da variável {var} e palavras.",
                           analysis=f"da AFC por variável de {var}",
                           avisos=avisos)
        cmp[var] = var_cmp
        if var_cmp.get("pulada"):
            continue
        var_cmp["n_modalidades"] = len(parts)
        warning = afc_var_warning(len(parts))
        if warning and len(var_cmp["inertia_pct_py"]) >= PLANE_AXES:
            var_cmp["aviso"] = warning
    return cmp


def _run_afc(
    table: np.ndarray,
    row_labels: list[str],
    col_labels: list[str],
    out_dir: Path,
    prefix: str,
    col_kind: str,
    note: str,
    analysis: str,
    avisos: list[str] | None = None,
) -> dict:
    """Roda a AFC de uma tabela formas x colunas e grava as saídas.

    Grava em ``out_dir`` as coordenadas das formas e das colunas, a inércia
    conferida com o pacote ``ca`` do R e o plano fatorial, todos com o nome
    começado por ``prefix``.

    Args:
        table: contagens formas x colunas (classes ou modalidades).
        row_labels: formas, na ordem das linhas.
        col_labels: rótulos das colunas.
        out_dir: pasta de saída.
        prefix: início do nome dos arquivos (ex.: ``afc``).
        col_kind: nome das colunas no arquivo de coordenadas (ex.: ``classes``).
        note: o que o plano compara, para a nota da figura.
        analysis: nome da análise no aviso de R que falhou.
        avisos: avisos da etapa, que recebem esse.

    Returns:
        A tabela sem eixo dá só ``pulada`` e ``motivo``, sem gravar nada.
        A inércia total e o % por eixo do Python e, quando o R roda, o % do R
        e a maior diferença entre os dois. Sem o R, ``sem_conferencia_r`` com o
        motivo.
    """
    keep = table.sum(axis=1) > 0
    table, row_labels = table[keep], [f for f, k in zip(row_labels, keep) if k]
    if not keep.any():
        return {"pulada": True, "motivo": NO_AXIS_REASON}
    res = correspondence_analysis(table, row_labels, col_labels)
    if res.n_axes == 0:
        return {"pulada": True, "motivo": NO_AXIS_REASON}

    _points_table(res, row_labels, res.row_coords, res.row_cor, res.row_contrib,
                  res.row_mass).to_csv(out_dir / f"{prefix}_coords_forms.csv",
                                       sep=";", encoding="utf-8")
    _points_table(res, col_labels, res.col_coords, res.col_cor, res.col_contrib,
                  res.col_mass).to_csv(out_dir / f"{prefix}_coords_{col_kind}.csv",
                                       sep=";", encoding="utf-8")

    afc_cmp = _compare_inertia_with_r(res, table, out_dir, prefix, analysis,
                                      [] if avisos is None else avisos)
    _plot_plane(res, out_dir / f"{prefix}_plane.png", note)
    return afc_cmp


def _points_table(res, labels, coords, cor, ctr, mass) -> pd.DataFrame:
    """Coordenadas + COR (qualidade, cos^2) + CTR (contribuição) + massa."""
    k = min(3, res.n_axes)
    data = {}
    for i in range(k):
        data[f"eixo{i+1}"] = np.round(coords[:, i], 4)
    for i in range(k):
        data[f"cor{i+1}"] = np.round(cor[:, i], 4)        # qualidade no eixo i
    for i in range(k):
        data[f"ctr{i+1}"] = np.round(ctr[:, i], 4)        # contribuição ao eixo i
    data["massa"] = np.round(mass, 5)
    data["qualidade_2d"] = np.round(cor[:, :2].sum(axis=1), 4)  # COR nos eixos 1+2
    return pd.DataFrame(data, index=labels)


def _compare_inertia_with_r(
    res, table: np.ndarray, out_dir: Path, prefix: str, analysis: str,
    avisos: list[str],
) -> dict:
    """Grava a inércia do Python ao lado da do pacote ``ca`` do R."""
    table_path = out_dir / f"_{prefix}_table.csv"
    write_table_csv(table, res.row_labels, res.col_labels, table_path)
    eig_r_path = out_dir / f"{prefix}_inertia_r.csv"
    r_eig, r_missing = _rodar_referencia(
        "afc_reference.R", table_path, eig_r_path, analysis, avisos,
        columns=R_EIG_COLUMNS, numeric=R_EIG_COLUMNS)

    inertia = pd.DataFrame({
        "eixo": np.arange(1, res.n_axes + 1),
        "autovalor_py": np.round(res.eigenvalues, 8),
        "inercia_pct_py": np.round(res.inertia_pct, 4),
    })
    afc_cmp = {"total_inertia_py": round(res.total_inertia, 6),
               "inertia_pct_py": [round(float(x), 3) for x in res.inertia_pct]}
    if r_eig is None:
        afc_cmp["sem_conferencia_r"] = r_missing
    else:
        inertia = inertia.merge(
            r_eig.rename(columns={"autovalor": "autovalor_r", "inercia_pct": "inercia_pct_r"}),
            on="eixo", how="left",
        )
        afc_cmp["inertia_pct_r"] = [round(float(x), 3) for x in r_eig["inercia_pct"]]
        afc_cmp["max_abs_diff_inertia_pct"] = round(
            float(np.nanmax(np.abs(inertia["inercia_pct_py"] - inertia["inercia_pct_r"]))), 4
        )
    inertia.to_csv(out_dir / f"{prefix}_inertia.csv", sep=";", index=False,
                   encoding="utf-8")
    return afc_cmp


def _plot_plane(res, path: Path, note: str) -> None:
    """Desenha o plano dos eixos 1 e 2: as formas em ponto, as colunas em losango.

    O nome de cada coluna fica ao lado do losango, na mesma cor. Entram até
    ``MAX_PLANE_FORMS`` formas, as de maior contribuição aos dois eixos, e o
    desenho para na primeira que não couber sem cobrir outro rótulo. A nota diz
    quantas entraram.

    Args:
        res: resultado da AFC.
        path: arquivo da figura.
        note: o que o plano compara, sem a contagem.
    """
    if res.n_axes < PLANE_AXES:
        return
    # formas: as de maior contribuição somada nos dois eixos
    contrib = res.row_contrib[:, 0] + res.row_contrib[:, 1]
    top = np.argsort(contrib)[::-1][:MAX_PLANE_FORMS]
    cols, rows = res.col_coords[:, :2], res.row_coords[top, :2]
    colors = _column_colors(len(cols))
    with figuras.estilo():
        fig, ax = figuras.nova(figuras.LARGURA_DA_PAGINA, PLANE_HEIGHT)
        ax.scatter(cols[:, 0], cols[:, 1], s=MARK_POINTS ** 2 * 0.6, marker="D",
                   color=colors, edgecolor=figuras.borda(colors), linewidth=0.8, zorder=5)
        ax.update_datalim(rows)
        ax.margins(PLANE_MARGIN)
        ax.autoscale_view()
        ax.autoscale(False)   # os rótulos são medidos com estes limites
        ax.axhline(0, color=figuras.LINHA, lw=0.8, zorder=0)
        ax.axvline(0, color=figuras.LINHA, lw=0.8, zorder=0)
        for number, axis in enumerate((ax.xaxis, ax.yaxis)):
            share = figuras.escrever_numero(res.inertia_pct[number])
            axis.set_label_text(f"Eixo {number + 1} ({share}%)")
            figuras.usar_virgula(axis)
        note += " " + AXIS_NOTE
        caption = figuras.anotar(fig, f"{note} {_count_note(res, len(top), 0)}")
        figuras.parar_arranjo(fig)
        n_names, n_forms = _label_plane(
            ax, res, cols, rows, top, [figuras.cor_do_traco(c) for c in colors])
        ax.scatter(rows[:n_forms, 0], rows[:n_forms, 1], s=DOT_POINTS ** 2,
                   color=figuras.NEUTRO, zorder=2)
        count = _count_note(res, n_forms, len(cols) - n_names)
        caption.set_text(figuras.quebrar_nota(fig, f"{note} {count}"))
        figuras.salvar(fig, path)


def _count_note(res, n_forms: int, missing: int) -> str:
    """Frase com quantas formas estão no plano e quantos nomes ficaram fora."""
    total = len(res.row_labels)
    count = (f"Todas as {total} palavras." if n_forms == total else
             f"{n_forms} de {total} palavras, as de maior contribuição aos dois "
             "eixos.")
    return count + (f" {missing} nomes de coluna não couberam." if missing else "")


def _label_plane(ax, res, cols, rows, top, colors) -> tuple[int, int]:
    """Escreve os nomes das colunas e depois os das formas.

    Returns:
        Quantos nomes de coluna e quantas formas couberam.
    """
    points = [tuple(p) for p in ax.transData.transform(np.vstack([cols, rows]))]
    scale = ax.figure.dpi / 72
    occupied = [_square(xy, MARK_POINTS * scale) for xy in points[:len(cols)]]
    leaders: list[tuple[tuple[float, float], tuple[float, float]]] = []
    names = [textwrap.fill(CLASS_LABEL.sub(r"Classe \1", str(label)), PLANE_NAME_WIDTH)
             for label in res.col_labels]
    n_names = sum(
        _place_label(ax, name, xy, occupied, (MARK_POINTS + DOT_POINTS) / 2, points,
                     leaders, fontsize=figuras.CORPO + 1, fontweight="bold",
                     color=color, zorder=6)
        for name, xy, color in zip(names, cols, colors))
    occupied += [_square(xy, DOT_POINTS * scale) for xy in points[len(cols):]]
    n_forms = 0
    for i, xy in zip(top, rows):
        if not _place_label(ax, res.row_labels[i], xy, occupied, DOT_POINTS, points,
                            leaders, fontsize=figuras.CORPO, color=figuras.TINTA,
                            zorder=4):
            break
        n_forms += 1
    return n_names, n_forms


def _column_colors(n: int) -> list[str]:
    """Uma cor por coluna, ou a mesma para todas quando a paleta não chega.

    A cor da coluna k é sempre a mesma, seja qual for o número de colunas. Acima
    de 10, a paleta se repetiria, e duas colunas com a mesma cor pareceriam a
    mesma. Aí quem identifica é só o nome ao lado da marca.
    """
    return [figuras.cor(i, n) for i in range(n)]


def _square(center: np.ndarray, side: float) -> Caixa:
    """Quadrado em pixels em volta de um ponto do plano."""
    x, y = center
    return Caixa(x - side / 2, y - side / 2, x + side / 2, y + side / 2)


def _place_label(
    ax, text: str, xy: np.ndarray, occupied: list[Caixa], gap: float,
    others: list[tuple[float, float]],
    leaders: list[tuple[tuple[float, float], tuple[float, float]]], **style,
) -> bool:
    """Escreve o rótulo no lugar livre mais próximo do ponto.

    Args:
        ax: eixos do plano, com os limites já fixados.
        text: rótulo.
        xy: ponto, nas coordenadas do plano.
        occupied: caixas já ocupadas. A do rótulo entra nela.
        gap: distância mínima entre o ponto e o rótulo, em pontos tipográficos.
        others: pontos do plano, em pixels, de que a linha do rótulo se afasta.
        leaders: linhas entre rótulo e ponto já desenhadas, em pixels, que o
            rótulo evita cobrir. A deste entra nela.
        **style: opções do texto.

    Returns:
        False quando não há lugar livre, e nada é escrito.
    """
    point = ax.transData.transform(xy)
    scale = ax.figure.dpi / 72
    gap, padding = gap * scale, LABEL_PADDING * scale
    artist = ax.text(0, 0, text, transform=None, ha="left", va="bottom",
                     linespacing=1.0, **style)
    extent = artist.get_window_extent()
    size = (extent.width + padding, extent.height + padding)
    place = achar_lugar(tuple(point), size, occupied, Caixa(*ax.bbox.extents), gap,
                        evitar=others, raio=LEADER_CLEARANCE * scale, linhas=leaders)
    if place is None:
        artist.remove()
        return False
    to_data = ax.transData.inverted().transform
    artist.set_transform(ax.transData)
    artist.set_position(to_data((place.x0 + padding / 2, place.y0 + padding / 2)))
    if tem_linha(tuple(point), place, gap):
        leaders.append((tuple(point), place.mais_perto_de(tuple(point))))
        start, end = to_data(point), to_data(place.mais_perto_de(tuple(point)))
        ax.plot([start[0], end[0]], [start[1], end[1]], color=figuras.LINHA, lw=0.6,
                zorder=1)
    occupied.append(place)
    return True


def do_specificities(
    dtm, forms, meta, variables, out_dir, stems=None, avisos=None,
) -> dict:
    """Calcula as especificidades de cada variável e cruza com o textometry.

    Só entram as UCEs com valor na variável (``uces_com_valor``), e o R recebe
    a tabela já filtrada. A variável sem nenhuma UCE com valor ou com uma
    modalidade só é pulada, com o motivo de ``spec_skip_reason``, sem chamar o
    R.

    Args:
        dtm: matriz UCE x formas.
        forms: formas, na ordem das colunas da ``dtm``.
        meta: uma coluna por variável, com as UCEs na ordem das linhas da ``dtm``.
        variables: variáveis a analisar.
        out_dir: pasta de saída.
        stems: nome da variável nos arquivos (``output_stems``). Sem ele, o
            próprio nome.
        avisos: avisos da etapa, que recebem os do R que falhou.

    Returns:
        Por variável, a concordância Python x R, ou o motivo de não haver
        comparação ou de a variável ter sido pulada.
    """
    cmp: dict = {}
    for var in variables:
        mask, labels = uces_com_valor(meta[var])
        skip_reason = spec_skip_reason(labels)
        if skip_reason:
            cmp[var] = {"pulada": True, "motivo": skip_reason}
            continue
        table, parts = build_form_part_table(dtm[mask].astype(float), labels, forms)
        sp = specificities(table, forms, parts, min_score=2.0)
        spec_path, table_path, r_out, figure_path = (
            out_dir / name for name in spec_output_names((stems or {}).get(var, var)))
        # Colunas do Specificity: sem forma acima do corte, o CSV mantém o cabeçalho.
        spec_columns = [f.name for f in fields(Specificity)]
        pd.DataFrame([s.__dict__ for s in sp], columns=spec_columns).to_csv(
            spec_path, sep=";", index=False, encoding="utf-8"
        )
        sem_figura = desenhar_especificidades(
            figure_path, var, [s.__dict__ for s in sp])
        if sem_figura:
            avisar([] if avisos is None else avisos, sem_figura)
        # cruzamento com textometry
        write_table_csv(table, forms, parts, table_path)
        # lida como texto, para a modalidade 01 não virar 1
        r_scores, r_missing = _rodar_referencia(
            "specif_reference.R", table_path, r_out, f"das especificidades de {var}",
            [] if avisos is None else avisos,
            columns=R_SPEC_COLUMNS, dtype=str, keep_default_na=False)
        if r_scores is None:
            cmp[var] = {"n_compared": 0, "pearson_py_vs_r": None,
                        "sign_agreement": None, "motivo": r_missing}
        else:
            cmp[var] = _compare_scores_with_r(sp, r_scores)
    return cmp


def _compare_scores_with_r(sp: list[Specificity], r_df: pd.DataFrame) -> dict:
    """Compara os escores do Python com os do ``textometry``, par a par.

    Args:
        sp: especificidades do Python acima do corte.
        r_df: tabela do R como texto, com ``forma``, ``parte`` e ``score``.

    Returns:
        O número de pares, a correlação e a concordância de sinal. Sem uma das
        medidas, ela sai None e ``motivo`` diz por quê.
    """
    py_long = {(s.form, s.part): (s.score if s.sign == "+" else -s.score) for s in sp}
    r_scores = pd.to_numeric(r_df["score"], errors="coerce")
    pairs = np.array([
        (py_long[key], score)
        for key, score in zip(zip(r_df["forma"], r_df["parte"]), r_scores)
        if key in py_long
    ]).reshape(-1, 2)
    cmp = {"n_compared": len(pairs), "pearson_py_vs_r": None, "sign_agreement": None}
    if len(pairs) < MIN_PAIRS_R:
        noun = "par" if len(pairs) == 1 else "pares"
        cmp["motivo"] = (f"{len(pairs)} {noun} de forma e modalidade acima do corte, "
                         f"e a comparação pede pelo menos {MIN_PAIRS_R}")
        return cmp
    cmp["sign_agreement"] = round(
        float(np.mean(np.sign(pairs[:, 0]) == np.sign(pairs[:, 1]))), 4)
    with np.errstate(divide="ignore", invalid="ignore"):
        corr = float(np.corrcoef(pairs[:, 0], pairs[:, 1])[0, 1])
    if np.isfinite(corr) and np.ptp(pairs, axis=0).all():
        cmp["pearson_py_vs_r"] = round(corr, 4)
    else:
        cmp["motivo"] = CONSTANT_SCORES_REASON
    return cmp


def _print_afc_by_variable(var_afc_cmp: dict, spec_cmp: dict) -> None:
    """Mostra no console a inércia, o aviso ou o motivo de cada variável.

    Args:
        var_afc_cmp: resultado do ``do_afc_by_variable``.
        spec_cmp: resultado do ``do_specificities``, para dizer se a variável
            pulada na AFC ficou nas especificidades.
    """
    for var, c in var_afc_cmp.items():
        if c.get("pulada"):
            rest = ("" if spec_cmp.get(var, {}).get("pulada")
                    else " A variável fica só nas especificidades.")
            print(f">>> AFC por variável pulada em {var}: {c['motivo']}.{rest}")
            continue
        print(f"  {var}: {c['n_modalidades']} modalidades, "
              f"inércia % Python {c['inertia_pct_py']}")
        if "inertia_pct_r" in c:
            print(f"    inércia % R(ca) {c['inertia_pct_r']} "
                  f"(maior diferença {c['max_abs_diff_inertia_pct']} pp)")
        if "aviso" in c:
            print(f"    Aviso: {c['aviso']}.")


def main() -> int:
    parser = argparse.ArgumentParser(description="AFC + especificidades (Python x R)")
    parser.add_argument("--prepared", required=True)
    parser.add_argument("--n-classes", type=non_negative_int, default=0,
                        help="0 = o número de classes da CHD, o único aceito")
    parser.add_argument("--variables", default="",
                        help="lista separada por vírgula (vazio = todas). Os "
                             "resultados das variáveis fora da lista saem da pasta")
    args = parser.parse_args()

    try:
        codigo, avisos = _executar(args)
    except PipelineError as erro:
        print(f"ERRO: {erro}", file=sys.stderr)
        return EXIT_PIPELINE_ERROR
    if codigo == 0:
        codigo, linhas = manifesto.registrar_etapa_cli(
            "afc_spec", args, Path(args.prepared),
            le_dicionario=False, avisos_da_etapa=avisos,
        )
        for linha in linhas:
            print(linha)
    return codigo


def _executar(args: argparse.Namespace) -> tuple[int, list[str]]:
    """Roda a AFC e as especificidades.

    Args:
        args: argumentos da linha de comando, já com os padrões.

    Returns:
        O código de saída da etapa e os avisos dela, sem o marcador. O manifesto
        só é gravado com código 0.
    """
    avisos: list[str] = []
    prepared = Path(args.prepared)
    ler_pasta_preparada(prepared, exigidos=(NOME_DTM, NOME_UCE_META))
    chd_path = prepared / "chd" / "chd_classes.csv"
    out_dir = prepared / "afc_spec"
    exigir_chd_atual(prepared)
    dtm_vals, forms, uce_ids = load_dtm(prepared / NOME_DTM)
    meta = pd.read_csv(chd_path, sep=";", dtype=str, encoding="utf-8")
    meta = meta.set_index("uce_id").reindex(uce_ids).reset_index()
    study_vars = [c for c in meta.columns if c not in META_NON_VARS]
    var_cols = variaveis_da_rodada(args.variables, study_vars, list(meta.columns))
    assignments = meta["classe_py"].astype(int).to_numpy()
    n_classes = int(assignments.max())
    if args.n_classes not in (0, n_classes):
        raise AfcError(
            f"--n-classes {args.n_classes} não é o número de classes da CHD da "
            f"pasta ({n_classes} {'classe' if n_classes == 1 else 'classes'}). Tire "
            "a opção ou rode de novo o run_chd.py com o número de classes que quer")
    study_vars = list(dict.fromkeys([*study_vars, *var_cols]))
    stems = output_stems(study_vars)
    removed = _clean_previous_run(out_dir, var_cols, stems, avisos)
    abrir_etapa("afc_spec", prepared)

    skip_reason = afc_skip_reason(assignments)
    if skip_reason:
        afc_cmp = {"pulada": True, "motivo": skip_reason}
    else:
        print(f"AFC sobre {dtm_vals.shape[1]} formas x {n_classes} classes ...")
        afc_cmp = do_afc(dtm_vals, forms, assignments, n_classes, out_dir, avisos)
    if afc_cmp.get("pulada"):
        print(f">>> AFC pulada: {afc_cmp['motivo']}. "
              "Seguindo para as especificidades.")
    if "inertia_pct_r" in afc_cmp:
        print(f"  Inércia % Python: {afc_cmp['inertia_pct_py']}")
        print(f"  Inércia % R(ca): {afc_cmp['inertia_pct_r']}  "
              f"(maior diferença {afc_cmp['max_abs_diff_inertia_pct']} pp)")

    renamed = {var: stem for var, stem in stems.items() if stem != var}
    print(f"Especificidades por variável: {var_cols}")
    for var in var_cols:
        if var in renamed:
            avisar(avisos, RENAMED_WARNING.format(var=var, stem=renamed[var]))
    uces_sem_valor = contar_uces_sem_valor(meta, var_cols)
    for var, n_missing in uces_sem_valor.items():
        if n_missing:
            avisar(avisos,
                   f"{n_missing} de {len(meta)} UCEs sem valor em {var} ficam fora "
                   "das especificidades e da AFC dessa variável.")
    spec_cmp = do_specificities(dtm_vals, forms, meta, var_cols, out_dir, stems,
                                avisos)
    for var, c in spec_cmp.items():
        if c.get("pulada"):
            print(f">>> Especificidades puladas em {var}: {c['motivo']}.")
            continue
        if "motivo" in c:
            print(f"  {var}: sem correlação com o R (n={c['n_compared']}): "
                  f"{c['motivo']}")
            continue
        print(f"  {var}: correlação Py x R = {c['pearson_py_vs_r']}, "
              f"concordância de sinal = {c['sign_agreement']} (n={c['n_compared']})")
    _print_removed(_removed_by_variable(
        removed, _skipped(spec_cmp), stems, spec_output_names), SPEC_ANALYSIS, avisos)

    print(f"AFC por variável (formas x modalidades): {var_cols}")
    var_afc_cmp = do_afc_by_variable(dtm_vals, forms, meta, var_cols, out_dir, stems,
                                     avisos)
    _print_afc_by_variable(var_afc_cmp, spec_cmp)
    _print_removed(_removed_by_variable(
        removed, _skipped(var_afc_cmp), stems, afc_var_output_names),
        AFC_VAR_ANALYSIS, avisos)

    comparison = {"afc": afc_cmp, "specificities": spec_cmp,
                  "afc_por_variavel": var_afc_cmp, "uces_sem_valor": uces_sem_valor}
    if renamed:
        comparison[STEMS_KEY] = renamed
    (out_dir / COMPARISON_FILE).write_text(
        texto_json(comparison), encoding="utf-8")
    print(f"\nResultados em {out_dir}/")
    return 0, avisos


if __name__ == "__main__":
    raise SystemExit(main())
