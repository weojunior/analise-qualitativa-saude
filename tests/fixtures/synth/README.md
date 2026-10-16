# Insumos sintéticos congelados

Estes arquivos alimentam os testes de caracterização da CHD (`tests/test_reinert.py`), da AFC (`tests/test_afc.py`) e das especificidades (`tests/test_specificities.py`). Quase todos derivam do `corpus_synth/`, que é sintético. As exceções são as duas matrizes sorteadas da CHD: a aleatória, gerada por `gerar_aleat.py`, e a pequena p35. Nenhum dado de pesquisa entra nesta pasta.

A matriz fica congelada de propósito. Os testes do núcleo recebem sempre a mesma entrada, e uma mudança na tokenização ou no pré-processamento não altera o que eles conferem. A preparação do corpus tem testes próprios.

## Origem

Gerados em 15/10/2026 a partir da main 06c5739, com Python 3.12.13, R 4.4.3, ca 0.71.1, textometry 0.1.7 e o CHD.R do IRaMuTeQ extraído do labiia_lex 1.0.9 (SHA-256 `31454693d7ab7bb33c7051c7dea77da3a5d799cda54f638782f5726993bd4bfd`). Até a main c575313 nenhum módulo que os produz mudou. A matriz aleatória e a partição dela foram gravadas no mesmo dia, sobre a main bef6c68, com o mesmo R e o mesmo CHD.R. A matriz p35 e a partição dela também, sobre a main d3363b9. As seleções de classes do IRaMuTeQ foram gravadas em 16/10/2026, sobre a main d2074e2, com o mesmo R e o mesmo CHD.R.

Os arquivos que derivam do `corpus_synth` saíram da segmentação da época, que juntava sentenças até passar de 40 tokens e dava 60 UCEs. Desde 16/10/2026 a preparação corta como o IRaMuTeQ e dá 71 UCEs para o mesmo corpus. Os arquivos continuam como foram gerados, porque os testes do núcleo precisam de uma entrada fixa. A segmentação tem testes próprios em `tests/test_corpus.py`, com os cortes congelados em `tests/fixtures/decouperlist`.

| Arquivo | Conteúdo | Como foi gerado |
| --- | --- | --- |
| `dtm.csv` | matriz binária UCE x forma ativa (60 UCEs, 50 formas) | `run_prepare.py --corpus corpus_synth` com os parâmetros padrão |
| `uce_meta.csv` | UCE, entrevista (UCI) e tema | a mesma execução |
| `chd_r_partitions.csv` | partição do CHD.R para 2 a 6 classes | `run_chd.py --n-classes K`, coluna `classe` do `chd_classes_r.csv` |
| `aleat_dtm.csv` | matriz binária aleatória UCE x forma com temas plantados (59 UCEs, 47 formas) | `python3 tests/fixtures/synth/gerar_aleat.py tests/fixtures/synth/aleat_dtm.csv` (semente 2037) |
| `aleat_chd_r_partitions.csv` | partição do CHD.R da matriz aleatória para 2 a 6 classes, com 0 para a UCE que saiu da classificação | `run_chd.py --n-classes K` numa pasta com o `aleat_dtm.csv` como `dtm.csv`, coluna `classe_r` do `chd_classes.csv` |
| `p35_dtm.csv` | matriz binária pequena com temas plantados (22 UCEs, 43 formas), com dois cortes empatados no `find.max` da divisão 5 | sorteada com `numpy.random.default_rng(2035)` pelo gerador de matrizes pequenas da investigação da porta fiel, que não está no repositório. A matriz fica congelada |
| `p35_chd_r_partitions.csv` | partição do CHD.R da p35 para 2 a 6 classes | `Rscript r/chd_reference.R <Rscripts> tests/fixtures/synth/p35_dtm.csv K <saída>`, coluna `classe` |
| `chd_r_selecao.csv` | seleção de classes do modo padrão do IRaMuTeQ sobre o `dtm.csv` (9 divisões, `mincl` 6), com as classes numeradas por tamanho e 0 para a UCE que saiu da classificação | `Rscript r/chd_reference.R <Rscripts> tests/fixtures/synth/dtm.csv 10 <saída> <log> 6`, coluna `classe` |
| `aleat_chd_r_selecao.csv` | a mesma seleção sobre o `aleat_dtm.csv` | o mesmo comando com o `aleat_dtm.csv` |
| `table_classes_k3.csv` | formas x classes da CHD em 3 classes | `_afc_table.csv` do `run_afc_spec.py` |
| `afc_classes_k3_r.csv` | autovalores e % de inércia do pacote ca | `r/afc_reference.R` sobre `table_classes_k3.csv` |
| `table_tema.csv` | formas x tema | `_spec_table_tema.csv` do `run_afc_spec.py` |
| `spec_tema_r.csv` | escore assinado do textometry | `r/specif_reference.R` sobre `table_tema.csv` |
| `table_uci.csv` | formas x entrevista (12 colunas) | `build_form_part_table` sobre `dtm.csv` e a coluna `uci_id` |
| `afc_uci_r.csv` | autovalores e % de inércia do ca (11 eixos) | `r/afc_reference.R` sobre `table_uci.csv` |
| `spec_uci_r.csv` | escore assinado do textometry (600 células) | `r/specif_reference.R` sobre `table_uci.csv` |

## Como regerar as saídas do R

O R precisa de locale UTF-8. Sem ele, grava `alimentação` como `alimenta<U+00E7><U+00E3>o`. Pelo pipeline o problema não aparece, porque o Python ajusta o `LC_CTYPE` dos processos filhos. Na linha de comando, rodar a partir da raiz do repositório:

```bash
LC_ALL=en_US.UTF-8 Rscript r/afc_reference.R tests/fixtures/synth/table_uci.csv tests/fixtures/synth/afc_uci_r.csv
```

```bash
LC_ALL=en_US.UTF-8 Rscript r/specif_reference.R tests/fixtures/synth/table_uci.csv tests/fixtures/synth/spec_uci_r.csv
```

As partições do CHD.R exigem os Rscripts do IRaMuTeQ, que não são redistribuídos (variável `LABIIALEX_RSCRIPTS`).

## Conferência automática

O `labiialex_pipeline/preflight.py` refaz as quatro saídas do ca e do textometry numa pasta temporária e compara com os arquivos desta pasta. Eixo, forma e parte precisam ser iguais, e os números podem diferir em um dígito do arredondamento.

A conferência que vale para o estudo é a do Mac. O `run_all.py` roda essa comparação antes de abrir o corpus, com o R que produz os resultados, e para quando os números divergem. O `run_doctor.py --paridade` faz o mesmo sem começar um estudo.

O `tests/test_r_reference.py` usa a mesma comparação e é pulado sem o R. O workflow `.github/workflows/referencia-r.yml` roda esse teste em PR que mexe nos scripts de `r/`, nesta pasta ou na comparação, e sob demanda, com as versões acima e com as versões do dia. Ele serve para mudanças no código.

Se a comparação falhar só com um R ou um pacote mais novo, não regerar estes arquivos de imediato. Os testes da AFC e das especificidades comparam o Python com eles, então primeiro é preciso conferir se o Python ainda bate com o R novo.

## O que a comparação mostrou

- CHD: partição e numeração das classes iguais às do CHD.R de 2 a 6 classes, nas duas matrizes. Até a porta de 15/10/2026 o Python coincidia só em 2 e 3 classes no corpus sintético (Rand ajustado 0,9727, 0,7316 e 0,9281 em 4, 5 e 6). No corpus sintético mudam a partição o limiar de colunas, o corte livre (em 5 classes o CHD.R aceita uma classe de 4 UCEs), o desempate e o sinal do eixo (em 5 classes há empate entre duas classes de 20 UCEs). A matriz aleatória entrou porque nela a raiz, a eliminação pela linhagem, a realocação e a UCE vazia também mudam a partição. Em 6 classes o CHD.R tira dela uma UCE da classificação (u057), e o Python também.
- CHD na p35: partição e numeração iguais às do CHD.R de 2 a 6 classes. Em 6 classes, a divisão 5 (6 UCEs, 5 formas) tem dois cortes com qui-quadrado 3,225. O `sum()` do R x86_64 acumula em long double e dá o mesmo double aos dois, e o `find.max` fica com o primeiro. Com a soma em double do numpy, o segundo saía um ulp acima e a partição mudava. O `_chi2_2xV` passou a somar com `math.fsum`.
- Seleção de classes do IRaMuTeQ: com 9 divisões e `mincl` 6, a partição e a classe 0 do Python são iguais às do `find.terminales` do CHD.R nas duas matrizes, com 6 classes e 47 de 60 UCEs classificadas no corpus sintético e 42 de 59 na matriz aleatória. A numeração também é igual na matriz aleatória. No corpus sintético, duas classes empatam em 10 UCEs e duas em 6, e o R desempata a numeração de outro jeito. As duas seleções coincidem com as do `terminais2.R` da investigação de 16/10/2026. A p35 fica de fora, porque o CHD.R quebra nela com 9 divisões.
- AFC: autovalores iguais aos do ca, com diferença até 5e-9 nas duas tabelas.
- Especificidades: 750 células, diferença máxima de 0,0005 (o R arredonda em 4 casas e o Python em 3) e o mesmo sinal em todas.
