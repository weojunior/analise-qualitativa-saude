#!/usr/bin/env python3
"""CLI da Parte 1: prepara um corpus (um arquivo por entrevista/grupo) para análise.

Uso:
    python run_prepare.py --corpus CORPUS_DIR --out OUT_DIR \
        [--lang pt] [--uce-size 40] [--min-freq 3] [--dictionaries DIR]

Saídas em OUT_DIR:
    dtm.csv                 matriz binária UCE x forma ativa (para os scripts R)
    dtm_contagens.csv       ocorrências UCE x forma ativa, com as linhas e as
                            colunas do dtm.csv (para a distância de Labbé)
    forms.csv               formas ativas retidas (frequência, n_uce)
    uce_meta.csv            metadados por UCE (UCI de origem, variáveis,
                            contagens)
    turnos_retirados.csv    texto dos turnos que o filtro de falantes tirou
                            (documento, rótulo, texto), só quando algum saiu
    prepared.json           resumo da preparação
                            Com --pseudonimizar, o nome de cada arquivo do
                            corpus vira um código (E01, E02...) nas saídas,
                            e a tabela de reidentificação vai para --chave,
                            fora da saída (RN-45). O texto do corpus não muda.
    auditoria_preparo.json  tokens por motivo de ficar fora da matriz,
                            sinônimos e expressões (só contagens e formas
                            isoladas)
    manifesto_prepare.json  o que a preparação usou (parâmetros, versões,
                            commit, hashes do corpus, do dicionário e da
                            configuração) e a impressão do conteúdo dela
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

from labiialex_pipeline import (
    Lexique,
    build_dtm,
    build_lemma_states,
    build_preprocessor,
    export_for_r,
    export_iramuteq_corpus,
    import_directory,
    manifesto,
    pseudonimos,
    segment_uces,
    situacao_etapas,
)
from labiialex_pipeline.corpus import (
    DEFAULT_UCE_SIZE,
    PREPARED_DETECTED_COLUMNS,
    PREPARED_TEXT_COLUMN,
    UCE_SIZE_SLACK,
    conferir_variaveis,
    import_directory_pseudonimizado,
)
from labiialex_pipeline.argtypes import non_negative_int, positive_int
from labiialex_pipeline.auditoria_preparo import (
    NOME_ARQUIVO_AUDITORIA,
    auditar_preparo,
    auditoria_em_json,
)
from labiialex_pipeline.errors import (
    EXIT_PIPELINE_ERROR,
    ConfigError,
    PseudonimizacaoError,
    PipelineError,
)
from labiialex_pipeline.matrix import DEFAULT_MIN_FREQ
from labiialex_pipeline.preprocess import resumir_lista
from labiialex_pipeline.readers import DEFAULT_DROP_SPEAKERS
from labiialex_pipeline.relato_importacao import (
    ARQUIVO_DOS_TURNOS,
    MSG_SEM_TEXTO,
    RelatoDaImportacao,
)

#: Diretório dos dicionários do IRaMuTeQ (lexique, key, expression). Não são
#: redistribuídos com este repositório. Defina o caminho pela variável de
#: ambiente LABIIALEX_DICT ou passe --dictionaries. O fallback relativo só serve
#: quando os dicionários estão em ../extracted/internal/dictionaries.
_FALLBACK_DICT_DIR = (
    Path(__file__).resolve().parents[1]
    / "extracted"
    / "internal"
    / "dictionaries"
)
DEFAULT_DICT_DIR = Path(os.environ.get("LABIIALEX_DICT", str(_FALLBACK_DICT_DIR)))


#: Bloco do ``auditoria_preparo.json`` com o que saiu antes da segmentação.
CHAVE_LIMPEZA = "limpeza"
#: Opções que apontam uma lista de configuração.
OPCOES_DE_LISTA = ("stopwords", "synonyms", "expressions")
#: Relatório que o report.py grava na raiz da saída.
NOME_RELATORIO = situacao_etapas.NOME_RELATORIO
MSG_ETAPAS_ANTIGAS = (
    "a pasta de saída tem análises de outra preparação, ou que não dá para "
    "conferir: {etapas}. Elas não valem para a matriz de agora. Rode essas etapas "
    "de novo ou use uma pasta de saída nova."
)
MSG_PREPARACAO_IGUAL = (
    "a preparação saiu igual à anterior. O relatório deixa de fora as etapas de "
    "antes até rodarem de novo: {etapas}."
)
MSG_ETAPAS_QUE_VALEM = (
    "a preparação saiu igual à anterior, e as análises de antes continuam "
    "valendo: {etapas}."
)
MSG_NOME_REAL_NA_SAIDA = (
    "A pasta de saída tem análises de uma preparação sem --pseudonimizar "
    "({etapas}), com o nome real dos documentos. Use uma pasta de saída nova."
)


def _conferir_pasta_do_corpus(args: argparse.Namespace) -> None:
    """Recusa a saída e as listas que virariam documento do corpus.

    Args:
        args: argumentos da linha de comando.

    Raises:
        ConfigError: se ``--out`` é a pasta do corpus ou se uma lista passada em
            opção está direto nela.
    """
    corpus = Path(args.corpus).expanduser().resolve()
    if not corpus.is_dir():
        return  # a importação dá o erro da pasta ausente

    def e_o_corpus(pasta: Path) -> bool:
        # samefile, porque no Mac Corpus e corpus são a mesma pasta
        return pasta.exists() and os.path.samefile(pasta, corpus)

    if e_o_corpus(Path(args.out).expanduser().resolve()):
        raise ConfigError(
            "--out é a própria pasta do corpus. Os arquivos da análise virariam "
            "documentos na rodada seguinte. Dê outra pasta de saída."
        )
    for opcao in OPCOES_DE_LISTA:
        lista = getattr(args, opcao)
        # a subpasta não é lida, então só a lista direto na pasta é problema
        if lista and e_o_corpus(Path(lista).expanduser().resolve().parent):
            raise ConfigError(
                f"--{opcao} aponta para um arquivo na pasta do corpus, que "
                "viraria documento da análise. Mova a lista para outra pasta."
            )


def _etapas_gravadas(out_dir: Path) -> dict[str, bool]:
    """Diz quais etapas já têm arquivo na saída e se são da preparação dela.

    Precisa rodar antes de gravar a preparação nova, porque o critério é o
    manifesto da preparação que está na pasta.

    Args:
        out_dir: pasta de saída, que pode não existir.

    Returns:
        Cada etapa, na ordem do pipeline, com ``report`` no fim quando há
        relatório. O valor é True só quando todos os resultados da etapa são da
        preparação que está na pasta. Na dúvida (sem manifesto), é False.
    """
    etapas = _por_etapa(situacao_etapas.situar_etapas(out_dir))
    relatorio = out_dir / NOME_RELATORIO
    if relatorio.is_file():
        etapas["report"] = (
            situacao_etapas.data_da_preparacao(out_dir) is not None
            and not situacao_etapas.e_de_preparacao_anterior(relatorio, out_dir)
        )
    return etapas


def _por_etapa(situacoes: list[situacao_etapas.SituacaoEtapa]) -> dict[str, bool]:
    """Diz, para cada etapa, se todas as variantes dela são atuais."""
    etapas: dict[str, bool] = {}
    for situacao in situacoes:
        atual = situacao.situacao == situacao_etapas.ATUAL
        etapas[situacao.etapa] = etapas.get(situacao.etapa, True) and atual
    return etapas


def _saida_era_pseudonimizada(out_dir: Path) -> bool:
    """Diz se as análises da saída já trazem o código no lugar do nome.

    Sem o ``prepared.json``, que a preparação interrompida apaga, vale o que o
    manifesto de cada etapa registrou. Sem nenhum manifesto, a resposta é não.
    """
    anterior = manifesto.ler_json(out_dir / manifesto.NOME_PREPARED)
    if anterior is not None:
        return bool(anterior.get(pseudonimos.CHAVE_PSEUDONIMIZAR))
    registros = [manifesto.ler_json(caminho) or {}
                 for caminho in out_dir.glob("*/manifesto_*.json")]
    return bool(registros) and all(
        (registro.get("corpus") or {}).get(pseudonimos.CHAVE_PSEUDONIMIZAR)
        for registro in registros)


def _apagar_da_preparacao_anterior(out_dir: Path) -> None:
    """Apaga o que diz que a pasta está preparada, antes da primeira gravação.

    Se a rodada for interrompida ou o manifesto novo não gravar, a pasta fica
    sem o ``prepared.json`` ou sem o manifesto, nenhuma etapa roda nela e
    nenhuma etapa antiga passa por atual. O arquivo dos turnos só é gravado
    quando algum turno saiu, e o de antes não vale para esta rodada.

    Args:
        out_dir: pasta de saída.

    Raises:
        ConfigError: se um dos arquivos não pode ser apagado.
    """
    for nome in (manifesto.NOME_MANIFESTO_PREPARACAO, manifesto.NOME_PREPARED,
                 ARQUIVO_DOS_TURNOS):
        caminho = out_dir / nome
        try:
            caminho.unlink(missing_ok=True)
        except OSError as erro:
            raise ConfigError(
                f"Não foi possível apagar {caminho} ({erro.strerror}). Confira a "
                "permissão da pasta ou use outra pasta de saída."
            ) from erro


def _gravar_turnos_retirados(
    turnos: list[tuple[str, str, str]], out_dir: Path,
) -> None:
    """Grava o texto dos turnos retirados, quando algum saiu.

    Args:
        turnos: documento, rótulo e texto de cada turno, na ordem do corpus.
        out_dir: pasta de saída.
    """
    if not turnos:
        return
    caminho = out_dir / ARQUIVO_DOS_TURNOS
    with caminho.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, delimiter=";")
        writer.writerow(["documento", "rotulo", "texto"])
        writer.writerows(turnos)


def _hashes_da_matriz(out_dir: Path) -> dict[str, str]:
    """SHA-256 dos arquivos da preparação que as etapas leem, os que existem."""
    return {
        nome: manifesto.sha256_arquivo(out_dir / nome)
        for nome in manifesto.ARQUIVOS_DA_PREPARACAO if (out_dir / nome).is_file()
    }


def _identificar_preparacao(
    out_dir: Path, etapas_antigas: dict[str, bool], anterior: dict[str, Any],
    matriz_igual: bool, avisos: list[str],
) -> dict[str, str | None]:
    """Calcula a impressão da preparação e avisa o que ela faz das análises.

    Args:
        out_dir: pasta de saída, já com o ``prepared.json`` novo.
        etapas_antigas: o que ``_etapas_gravadas`` disse antes da preparação.
        anterior: ``manifesto_prepare.json`` da preparação anterior, ou vazio.
        matriz_igual: se os arquivos da preparação saíram iguais aos de antes.
        avisos: recebe os avisos mostrados, para o manifesto.

    Returns:
        As chaves da impressão para o ``manifesto_prepare.json``. Na preparação
        igual à anterior, entra também a data da primeira com esse conteúdo.
    """
    impressao = manifesto.impressao_da_preparacao(out_dir)
    da_anterior = anterior.get(manifesto.CHAVE_IMPRESSAO)
    igual = impressao == da_anterior
    valem = _por_etapa(situacao_etapas.situar_na_preparacao(
        out_dir, impressao, datetime.now().astimezone()))
    if igual and etapas_antigas.get("report"):
        valem["report"] = True
    que_valem = [etapa for etapa in etapas_antigas if valem.get(etapa)]
    # etapa ou preparação de versão sem a impressão: o relatório vai pela data
    sem_mudanca = igual or (da_anterior is None and matriz_igual)
    fora = [etapa for etapa, atual in etapas_antigas.items()
            if atual and sem_mudanca and etapa not in que_valem]
    velhas = [e for e in etapas_antigas if e not in que_valem and e not in fora]
    if velhas:
        _avisar(avisos, [MSG_ETAPAS_ANTIGAS.format(etapas=", ".join(velhas))])
    if fora:
        print(MSG_PREPARACAO_IGUAL.format(etapas=", ".join(fora)))
    if que_valem:
        print(MSG_ETAPAS_QUE_VALEM.format(etapas=", ".join(que_valem)))
    desde = anterior.get(manifesto.CHAVE_IMPRESSAO_DESDE) or anterior.get("data")
    return {manifesto.CHAVE_IMPRESSAO: impressao,
            **({manifesto.CHAVE_IMPRESSAO_DESDE: desde} if igual and desde else {})}


def _write_uce_meta(ucis, out_dir: Path) -> Path:
    path = out_dir / "uce_meta.csv"
    var_names: list[str] = []
    for uci in ucis:
        for key in uci.variables:
            if key not in var_names:
                var_names.append(key)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, delimiter=";")
        writer.writerow(["uce_id", "uci_id", *var_names, "n_tokens", "n_active"])
        for uci in ucis:
            for uce in uci.uces:
                writer.writerow(
                    [
                        uce.uce_id,
                        uci.uci_id,
                        *[uci.variables.get(v, "") for v in var_names],
                        len(uce.tokens),
                        len(uce.active_lemmas),
                    ]
                )
    return path


def _criar_saida(out_dir: Path) -> Path:
    """Cria a pasta de saída.

    Args:
        out_dir: caminho dado em ``--out``.

    Returns:
        O mesmo caminho.

    Raises:
        ConfigError: se o caminho é um arquivo ou não pode ser criado.
    """
    try:
        out_dir.mkdir(parents=True, exist_ok=True)
    except OSError as erro:
        raise ConfigError(
            f"--out não pode ser usado como pasta de saída: {out_dir} "
            f"({erro.strerror}). Dê o caminho de uma pasta."
        ) from erro
    return out_dir


def _avisar(avisos: list[str], novos: list[str]) -> None:
    """Mostra os avisos no console e os guarda para o manifesto.

    Args:
        avisos: avisos da preparação até aqui, que recebe os novos.
        novos: avisos sem o marcador ``>>>``.
    """
    avisos.extend(novos)
    for linha in manifesto.formatar_avisos(novos):
        print(linha)


def main() -> int:
    parser = argparse.ArgumentParser(description="Preparação de corpus (método Reinert/IRaMuTeQ)")
    parser.add_argument("--corpus", required=True, help="diretório com um arquivo por entrevista")
    parser.add_argument("--out", required=True, help="diretório de saída")
    parser.add_argument("--lang", default="pt")
    parser.add_argument("--uce-size", type=positive_int, default=DEFAULT_UCE_SIZE)
    parser.add_argument("--min-freq", type=positive_int, default=DEFAULT_MIN_FREQ)
    parser.add_argument("--dictionaries", default=str(DEFAULT_DICT_DIR))
    parser.add_argument("--text-column", default=None,
                        help="coluna de texto em planilhas (.csv/.xlsx); auto se omitido")
    parser.add_argument("--stopwords", default=None, help="arquivo de stopwords (uma por linha)")
    parser.add_argument("--synonyms", default=None, help="CSV variante,canonico")
    parser.add_argument("--expressions", default=None, help="expressões multipalavra (uma por linha)")
    parser.add_argument("--no-adverbs", action="store_true", help="trata advérbios como suplementares")
    parser.add_argument("--unknown-supplementary", action="store_true",
                        help="trata formas fora do léxico como suplementares")
    parser.add_argument("--min-token-len", type=non_negative_int, default=1,
                        help="tamanho mínimo de token ativo")
    parser.add_argument("--anon-prefix", default="anon",
                        help="prefixo dos marcadores de anonimização a ignorar (ex.: anonmae)")
    parser.add_argument("--drop-speakers", default=None,
                        help="falantes a remover, separados por vírgula; cada um "
                             "casa com o começo do rótulo, sem diferenciar caixa "
                             "(padrão: moderador,palestrante, etc.)")
    parser.add_argument("--keep-all-speakers", action="store_true",
                        help="não filtra turnos por falante")
    parser.add_argument("--pseudonimizar", action="store_true",
                        help="troca o nome de cada arquivo do corpus por um código "
                             "(E01, E02...) nas saídas. O texto não muda. Exige "
                             "--chave")
    parser.add_argument("--chave", default=None,
                        help="arquivo da tabela código e nome real, fora da saída, "
                             "do corpus e de repositório Git (dado sensível)")
    args = parser.parse_args()

    try:
        return _executar(args)
    except PipelineError as erro:
        print(f"ERRO: {erro}", file=sys.stderr)
        return EXIT_PIPELINE_ERROR


def _executar(args: argparse.Namespace) -> int:
    """Prepara o corpus e grava as saídas da preparação e o manifesto.

    Args:
        args: argumentos da linha de comando, já com os padrões.

    Returns:
        O código de saída do manifesto.

    Raises:
        PipelineError: corpus, dicionário ou arquivo de configuração inválido.
    """
    if args.keep_all_speakers:
        drop_speakers = None
    elif args.drop_speakers:
        # o rótulo copiado da transcrição pode vir com os dois-pontos
        falantes = (s.strip(" \t:") for s in args.drop_speakers.split(","))
        drop_speakers = [falante for falante in falantes if falante]
    else:
        drop_speakers = list(DEFAULT_DROP_SPEAKERS)

    avisos: list[str] = []
    args.anon_prefix = args.anon_prefix.lower()  # os tokens são minúsculos
    _conferir_pasta_do_corpus(args)
    # a chave é conferida antes de criar a saída (RN-45)
    chave = pseudonimos.conferir_caminho_da_chave(
        args.chave, pseudonimizar=args.pseudonimizar,
        saida=args.out, corpus=args.corpus,
    )
    out_dir = Path(args.out)
    etapas_antigas = _etapas_gravadas(out_dir)
    if args.pseudonimizar and etapas_antigas and not _saida_era_pseudonimizada(out_dir):
        raise PseudonimizacaoError(
            MSG_NOME_REAL_NA_SAIDA.format(etapas=", ".join(etapas_antigas))
        )
    anterior = manifesto.ler_json(out_dir / manifesto.NOME_MANIFESTO_PREPARACAO) or {}
    _criar_saida(out_dir)
    matriz_anterior = _hashes_da_matriz(out_dir)

    print(f"[1/4] Carregando léxico {args.lang} ...")
    lexique = Lexique.load(Path(args.dictionaries), lang=args.lang)
    print(f"      {lexique.size} formas no léxico.")
    for opcao in OPCOES_DE_LISTA:
        if getattr(args, opcao):
            resumo_da_lista = resumir_lista(opcao, getattr(args, opcao))
            print(f"      {resumo_da_lista.linha}")
            _avisar(avisos, resumo_da_lista.avisos)
    processor = build_preprocessor(
        lexique,
        stopwords_path=args.stopwords,
        synonyms_path=args.synonyms,
        expressions_path=args.expressions,
        adverbs_active=not args.no_adverbs,
        unknown_active=not args.unknown_supplementary,
        min_token_len=args.min_token_len,
        anon_prefix=args.anon_prefix or None,
    )

    print(f"[2/4] Importando corpus de {args.corpus} ...")
    if drop_speakers:
        print(f"      filtro de turnos ativo (removendo: {', '.join(drop_speakers)})")
    relato = RelatoDaImportacao()
    if chave is None:
        ucis = import_directory(args.corpus, text_column=args.text_column,
                                drop_speakers=drop_speakers, relato=relato)
    else:
        ucis, linhas_da_chave = import_directory_pseudonimizado(
            args.corpus, text_column=args.text_column, drop_speakers=drop_speakers,
            relato=relato,
        )
    for linha in relato.linhas():
        print(f"      {linha}")
    _avisar(avisos, [*relato.avisos(), *conferir_variaveis(
        ucis, relato.colunas_de_variavel)])
    print(f"      {len(ucis)} UCIs (documentos).")
    if chave is not None:
        # gravada antes das saídas: chave de outro estudo para a rodada aqui
        pseudonimos.gravar_chave(chave, linhas_da_chave)
        print(pseudonimos.MSG_CHAVE_GRAVADA)

    print(f"[3/4] Segmentando em UCEs (alvo {args.uce_size} unidades, teto "
          f"{args.uce_size + UCE_SIZE_SLACK}) ...")
    # estado de cada lema pela primeira forma no corpus (RN-11)
    processor.set_lemma_states(build_lemma_states(ucis, processor))
    all_uces = []
    for uci in ucis:
        all_uces.extend(segment_uces(uci, processor, uce_size=args.uce_size))
    print(f"      {len(all_uces)} UCEs.")
    sem_texto = sum(not uci.uces for uci in ucis)
    if sem_texto:
        _avisar(avisos, [MSG_SEM_TEXTO.format(docs=sem_texto, total=len(ucis))])

    print(f"[4/4] Construindo matriz UCE x formas (min_freq {args.min_freq}) ...")
    dtm = build_dtm(all_uces, min_freq=args.min_freq)
    # a auditoria confere a recontagem antes de gravar a matriz
    auditoria = auditar_preparo(ucis, processor, args.min_freq)
    auditoria[CHAVE_LIMPEZA] = relato.bloco_da_auditoria()
    # daqui em diante a pasta muda: nada acima grava na saída
    _apagar_da_preparacao_anterior(out_dir)
    _gravar_turnos_retirados(relato.textos_retirados, out_dir)
    corpus_export = export_iramuteq_corpus(ucis, out_dir / "corpus_iramuteq.txt")
    print(f"      corpus limpo exportado p/ IRaMuTeQ: {corpus_export}")
    paths = export_for_r(dtm, out_dir)
    meta_path = _write_uce_meta(ucis, out_dir)
    # textos das UCEs (para os "segmentos típicos" por classe na Parte 2)
    with (out_dir / "uce_texts.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, delimiter=";")
        writer.writerow(["uce_id", "texto"])
        for uce in all_uces:
            writer.writerow([uce.uce_id, " ".join(uce.text.split())])

    # diagnóstico da preparação
    from labiialex_pipeline.diagnostics import (
        corpus_diagnostics, plot_uce_sizes, suggest_parameters,
    )
    diag = corpus_diagnostics(ucis, all_uces, args.min_freq)
    notes = suggest_parameters(diag)
    (out_dir / "prepared_diagnostics.json").write_text(
        json.dumps(diag, ensure_ascii=False, indent=2), encoding="utf-8")
    plot_uce_sizes(all_uces, out_dir / "uce_sizes.png")
    print("\n--- Diagnóstico da preparação ---")
    print(f"  UCEs: {diag['n_uce']} | tokens/UCE (mediana): {diag['uce_tokens']['mediana']} "
          f"| ativos: {diag['proporcao_ativos']*100:.0f}%")
    print(f"  Vocabulário ativo: {diag['vocabulario_ativo']} | hapax: {diag['hapax_pct']}% "
          f"| formas retidas (min_freq {args.min_freq}): {diag['formas_retidas_min_freq']}")
    print(f"  UCEs retidas: {diag['uces_retidas_pct']}% | formas retidas por UCE "
          f"(mediana): {diag['mediana_formas_retidas_por_uce']}")
    for note in notes:
        print(f"  • {note}")
    # só o caminho: o arquivo traz formas do corpus (RN-10)
    caminho_auditoria = out_dir / NOME_ARQUIVO_AUDITORIA
    caminho_auditoria.write_text(auditoria_em_json(auditoria), encoding="utf-8")
    print(f"  Auditoria da preparação: {caminho_auditoria}")

    summary = {
        "n_uci": len(ucis),
        "n_uce_total": len(all_uces),
        "n_uce_retained": dtm.shape[0],
        "n_active_forms": dtm.shape[1],
        "uce_size_target": args.uce_size,
        "min_freq": args.min_freq,
        "lang": args.lang,
        "corpus_dir": str(Path(args.corpus).resolve()),
        PREPARED_TEXT_COLUMN: args.text_column,
        # só com planilha, para o corpus de textos gravar o mesmo arquivo
        **({PREPARED_DETECTED_COLUMNS: relato.colunas_detectadas}
           if relato.colunas_detectadas else {}),
        "dictionaries": str(Path(args.dictionaries).resolve()),
        "turn_filter": drop_speakers,
        # só com a opção, para a rodada sem ela gravar o mesmo arquivo de antes
        **({pseudonimos.CHAVE_PSEUDONIMIZAR: True} if args.pseudonimizar else {}),
        "preprocess": {
            "stopwords": str(Path(args.stopwords).resolve()) if args.stopwords else None,
            "synonyms": str(Path(args.synonyms).resolve()) if args.synonyms else None,
            "expressions": str(Path(args.expressions).resolve()) if args.expressions else None,
            "adverbs_active": not args.no_adverbs,
            "unknown_active": not args.unknown_supplementary,
            "min_token_len": args.min_token_len,
            "anon_prefix": args.anon_prefix or None,
        },
        "outputs": {k: str(v) for k, v in {**paths, "uce_meta": meta_path}.items()},
        # o hash de cada arquivo deixa as etapas avisarem se o corpus mudar
        manifesto.CHAVE_HASHES_CORPUS: manifesto.hashes_do_corpus(
            args.corpus, args.pseudonimizar,
        ),
    }
    # por último, para a preparação interrompida não parecer pronta
    (out_dir / manifesto.NOME_PREPARED).write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    identidade = _identificar_preparacao(
        out_dir, etapas_antigas, anterior,
        _hashes_da_matriz(out_dir) == matriz_anterior, avisos)
    # a preparação é quem registra o dicionário, então não compara (RNF-06)
    codigo, linhas = manifesto.registrar_etapa_cli(
        manifesto.ETAPA_PREPARACAO, {**vars(args), "drop_speakers": drop_speakers},
        out_dir, comparar=False, avisos_da_etapa=avisos, identidade=identidade,
    )
    print("\nResumo:")
    # sem cabeçalho na planilha, o nome da coluna é a primeira resposta
    fora_do_resumo = (manifesto.CHAVE_HASHES_CORPUS, PREPARED_DETECTED_COLUMNS)
    resumo = {k: v for k, v in summary.items() if k not in fora_do_resumo}
    print(json.dumps(resumo, ensure_ascii=False, indent=2))
    for linha in linhas:
        print(linha)
    return codigo


if __name__ == "__main__":
    raise SystemExit(main())
