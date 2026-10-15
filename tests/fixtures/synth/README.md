# Insumos sintéticos congelados

Estes arquivos alimentam os testes de caracterização da CHD (`tests/test_reinert.py`), da AFC (`tests/test_afc.py`) e das especificidades (`tests/test_specificities.py`). Todos derivam do `corpus_synth/`, que é sintético. Nenhum dado de pesquisa entra nesta pasta.

A matriz fica congelada de propósito. Os testes do núcleo recebem sempre a mesma entrada, e uma mudança na tokenização ou no pré-processamento não altera o que eles conferem. A preparação do corpus tem testes próprios.

## Origem

Gerados em 15/10/2026 a partir da main 06c5739, com Python 3.12.13, R 4.4.3, ca 0.71.1, textometry 0.1.7 e o CHD.R do IRaMuTeQ extraído do labiia_lex 1.0.9. Até a main c575313 nenhum módulo que os produz mudou.

| Arquivo | Conteúdo | Como foi gerado |
| --- | --- | --- |
| `dtm.csv` | matriz binária UCE x forma ativa (60 UCEs, 50 formas) | `run_prepare.py --corpus corpus_synth` com os parâmetros padrão |
| `uce_meta.csv` | UCE, entrevista (UCI) e tema | a mesma execução |
| `chd_r_partitions.csv` | partição do CHD.R para 2 a 6 classes | `run_chd.py --n-classes K`, coluna `classe` do `chd_classes_r.csv` |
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

O `tests/test_r_reference.py` refaz as quatro saídas do ca e do textometry numa pasta temporária e compara com os arquivos desta pasta. Eixo, forma e parte precisam ser iguais, e os números podem diferir em um dígito do arredondamento. Sem o R, o teste é pulado.

O workflow `.github/workflows/referencia-r.yml` roda esse teste toda segunda, com as versões acima e com as versões do dia. Se ele falhar só com as versões do dia, não regerar estes arquivos de imediato. Os testes da AFC e das especificidades comparam o Python com eles, então primeiro é preciso conferir se o Python ainda bate com o R novo.

## O que a comparação mostrou

- CHD: Rand ajustado 1,0 contra o CHD.R em 2 e 3 classes. Em 4, 5 e 6 classes o Rand ajustado cai para 0,9727, 0,7316 e 0,9281, e os testes marcam esses casos como falha esperada. Duas causas foram observadas. O CHD.R descarta do subconjunto as formas com soma até 3, e o Python só as com soma abaixo de 2 (`MIN_COLSUM_IN_SUBSET`). Com o limiar do R, a CHD em 4 classes passa a coincidir. Em 5 classes há empate de tamanho entre duas classes de 20 UCEs, e cada motor divide uma delas.
- AFC: autovalores iguais aos do ca, com diferença até 5e-9 nas duas tabelas.
- Especificidades: 750 células, diferença máxima de 0,0005 (o R arredonda em 4 casas e o Python em 3) e o mesmo sinal em todas.
