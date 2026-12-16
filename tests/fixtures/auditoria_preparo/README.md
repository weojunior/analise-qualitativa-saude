# Fixture da auditoria da preparação: o código da base congelado

Estes arquivos guardam o que o código da base `c6b3504` (B4-1 a B4-4 integrados) dava antes da auditoria da preparação. Os testes conferem que a ponta dá o mesmo. Tudo é sintético: o `corpus_synth` do repositório, o dicionário do fixture do lema e os léxicos em memória do `tests/test_preprocess.py`. Nenhum texto de corpus real.

## Arquivos

| Arquivo | Conteúdo |
|---|---|
| `casos_is_active.json` | Entrada escrita à mão. Léxicos em memória (as formas e chaves do `tests/test_preprocess.py`, inclusive o do estado do lema), listas de tokens e 20 casos. Cada caso tem um léxico, os tokens (lista fixa ou os `Uce.tokens` de um corpus), a configuração do `PreprocessConfig` e, se houver, o mapa de estado do lema. `sha256_lexique_real` é o SHA-256 do `lexique_pt.txt` do dicionário real que gerou os 3 casos `synth_real_*`. |
| `is_active_base.csv` | Saída do gerador. Colunas `caso;token;ativo` (1 ativo, 0 não), separador `;`, UTF-8, LF. 684 linhas. Nos casos de corpus, os tokens distintos na ordem do texto, com o mapa de estado do lema montado pelo `build_lemma_states` sobre o próprio corpus. |
| `saidas_base.json` | Saída do gerador. Duas preparações do `corpus_synth` com o dicionário do fixture do lema, `padrao` (`--min-freq 1`) e `config_med` (`--min-freq 3` com as stopwords e os sinônimos do `config_med`): SHA-256 do `dtm.csv`, `forms.csv`, `uce_meta.csv`, `uce_texts.csv`, `corpus_iramuteq.txt` e `prepared_diagnostics.json`, o `prepared.json` com a pasta da rodada trocada por `<raiz>`, os campos do manifesto que não dependem da máquina, da data nem do commit, a lista de arquivos da pasta de saída e o stdout e o stderr da preparação, com a pasta trocada por `<raiz>`. |

## Testes

- `tests/test_preprocess.py`, `test_is_active_matches_the_frozen_base_on_every_token`: um teste por caso, o `is_active` da ponta igual ao da lista. Os casos `synth_real_*` precisam da variável `LABIIALEX_DICT` e do dicionário com o mesmo SHA-256, e ficam pulados no CI.
- `tests/test_run_prepare.py`, `test_run_prepare_keeps_the_base_outputs_byte_for_byte`: a preparação da ponta grava os mesmos bytes e o mesmo `prepared.json`. A única diferença aceita é a da matriz de ocorrências (catálogo v1.20): o arquivo `dtm_contagens.csv` na pasta e a chave `dtm_contagens` no `outputs`.
- `tests/test_run_prepare.py`, `test_run_prepare_console_is_the_base_plus_the_audit_line` e `test_run_all_preparation_log_is_the_base_plus_the_audit_line`: o console da preparação e o stdout do `logs/preparacao.log` do `run_all` são os da base mais a linha com o caminho do `auditoria_preparo.json` e a linha do `dtm_contagens` no `outputs` do Resumo.

O `saidas_base.json` não foi regerado com a matriz de ocorrências: ele guarda a base `c6b3504`, e os testes acrescentam a diferença conhecida.

## Como foi gerado

O gerador fica fora do repositório, com cópia durável em `~/Documents/aqs-trabalho/_estado/relatorios/B4-5_gerar_base.py`. Ele importa o pipeline da árvore da base extraída por `git archive`, lê o `casos_is_active.json` e grava os dois outros arquivos. Gerado em 15/12/2026 (o stdout e o stderr entraram na revisão 1, com os demais campos iguais) com o Python 3.12.13 da venv do labiia_lex:

```
S=/private/tmp/claude-501/s/987061185645/scratchpad/b45
git archive c6b3504 | tar -x -C $S/arv_base
TMPDIR=$S/tmp_gerar ~/Documents/labiia_lex/.venv/bin/python -I $S/gerar_base.py \
  $S/arv_base tests/fixtures/auditoria_preparo \
  ~/Documents/labiia_lex/extracted/internal/dictionaries
```

SHA-256 dos arquivos gerados:

- `is_active_base.csv`: `c86b6872ba072a7f8459ef176e3bab16a7f82d237cc616773a9bcbe7f4100083`
- `saidas_base.json`: `0168bd3416d2415e79606df67dfd995b1b33147a4501020c9b879f06ca08e7d0`

## Limites

A lista guarda só o estado (ativo ou não), porque a base não tinha o motivo. O motivo é conferido nos testes do `motivo_inativo`. O dicionário real não entra no repositório: dos casos `synth_real_*` ficam só os tokens do `corpus_synth` e o estado de cada um.
