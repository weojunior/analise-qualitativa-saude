# Fixture sintético das emoções NRC

Textos inventados para testar a contagem de emoções com palavras acentuadas. Nenhum dado de pesquisa.

## Arquivos

- `docs.csv`: quatro documentos (`doc_id;texto`). Cobrem palavras acentuadas do léxico (esperança, confiança, alívio, babá), palavra repetida no mesmo documento (esperança), palavras fora do léxico (sala, hoje, tratamento), três pares com e sem acento de emoção diferente (força/forca, babá/baba, ladrão/ladrao) e entradas multipalavra do NRC (café da manhã, bem-aventurado, sem culpa, espinha dorsal).
- `tokens.csv`: cada texto de `docs.csv` passado por `labiialex_pipeline.tokenize.tokenize` e unido por espaço (a entrada da contagem). O tokenizador quebra no hífen, então `bem-aventurado` vira dois tokens.
- `contagens_referencia.csv`: contagem por ocorrência calculada em R por `r/emotions_count_reference.R`, com casamento exato (sem tirar acento). Colunas `doc_id`, as 10 emoções, `n_tokens` e `n_casados`.
- `lexico_minimo.csv`: `palavra;sentimento`, as linhas do NRC português do syuzhet 1.0.7 só para as palavras do fixture, sem deduplicar (traz linhas repetidas e as 4 entradas multipalavra). Permite o teste em Python rodar sem R.

## Origem

Léxico NRC em português via `syuzhet::get_sentiment_dictionary("nrc", language = "portuguese")`, syuzhet 1.0.7, R 4.4.3.

## Regenerar

Na raiz do repositório:

```
LC_ALL=en_US.UTF-8 Rscript r/emotions_count_reference.R tests/fixtures/emocoes/tokens.csv tests/fixtures/emocoes/contagens_referencia.csv
```

`tokens.csv` sai de `docs.csv` pelo `tokenize` do pipeline (um por linha, unido por espaço). `lexico_minimo.csv` é o recorte do léxico completo: linhas cuja palavra (em minúsculas) é um token do fixture, mais as entradas multipalavra escritas nos textos.
