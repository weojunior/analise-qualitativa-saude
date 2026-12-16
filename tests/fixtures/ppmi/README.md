# Fixture do PPMI dos pares de formas

Estes arquivos congelam o que um script R calcula para o PPMI dos pares de formas (B5-4), com a coocorrência obtida pela `fcm` do `quanteda`. Servem de referência para o teste de igualdade a 1e-10 em Python, que roda sem R. A entrada é sintética, com palavras inventadas e nenhum texto real.

A definição é própria do projeto e está escrita por fórmula no cabeçalho de `r/ppmi_reference.R`. A ideia (coocorrência por UCE com diagonal zerada, PPMI com suavização do contexto) vem de `association_metrics.py` do labiia_lex 1.20.1, reescrita sem copiar código.

## Versões

Gerado em 15/12/2026 com R 4.4.3 (x86_64-apple-darwin20), `quanteda` 4.4, `Matrix` 1.7.2 e locale `en_US.UTF-8`. O script usa `quanteda` e, dentro dele, `stringi` (NFC dos nomes). Duas execuções seguidas dão arquivos idênticos (conferido com `shasum`).

SHA-256 dos arquivos desta geração:

| Arquivo | SHA-256 |
| --- | --- |
| `r/ppmi_reference.R` | `98ad68060b2a1422c9863b8f6ccc86a8d1ad7cd91ad455cad98592e1332eeab9` |
| `dtm.csv` | `288c507d10186bbcabbcc38dfe802344864853f4da961ca6b7c810bc87a2098d` |
| `ppmi_r_a075.csv` | `79d7fd582cb706d92ff3550a95b81c6ee0b6e3672c0ca81d6e7a50f7cf40793a` |
| `ppmi_r_a1.csv` | `119d4efe0d6d9e0e7973e1dc94798322cc9c3d5028a73cbba9418644452aed59` |

## Como regenerar

A partir da raiz do repositório:

```
LC_ALL=en_US.UTF-8 /usr/local/bin/Rscript r/ppmi_reference.R
```

O script lê `dtm.csv`, que fica congelado como entrada, e reescreve `ppmi_r_a075.csv` e `ppmi_r_a1.csv`. Termina com a linha `PPMI_REFERENCE_OK`.

## Arquivos

| Arquivo | Conteúdo |
| --- | --- |
| `dtm.csv` | Matriz de presença no formato do `dtm.csv` do pipeline: separador `;`, primeira coluna `uce_id`, uma coluna por forma com 0 ou 1, LF, linha final com `\n`. 24 UCEs (`SIN01__uce0000` a `SIN02__uce0011`) e 12 formas inventadas, em ordem de ponto de código. |
| `ppmi_r_a075.csv` | Todos os pares do triângulo superior (66), alpha 0,75, sem corte: `forma_a;forma_b;coocorrencia;ppmi;pmi`. |
| `ppmi_r_a1.csv` | O mesmo com alpha 1 (sem suavização). |

Formato dos CSV de saída: separador `;`, ponto decimal, 17 algarismos significativos (`sprintf("%.17g")`), coocorrência como inteiro, `-0` gravado como `0`, `pmi` de par que nunca coocorre gravado como `-Inf` (e `ppmi` 0). Linhas por `forma_a` e, dentro dela, `forma_b`, em ordem de ponto de código. A ordem final do projeto (PPMI decrescente, coocorrência decrescente, `forma_a`, `forma_b`) e os cortes `--min-cooc` e `--top` são do Python, testados sobre estes valores.

## O que a `fcm` põe na diagonal

Com `fcm(x, context = "document", count = "boolean", tri = FALSE)` no `quanteda` 4.4, a diagonal sai toda 0, não a frequência de documento da forma. Fora da diagonal a matriz é igual a `t(B) %*% B` (comparação exata, 132 entradas, conferida pelo próprio script, que para com erro se divergir). A soma de todas as entradas da `fcm` é 400. A de `t(B) %*% B` é 506, e a diagonal dele soma 106, a soma das frequências das formas. Zerar a diagonal de novo no script é inofensivo, mas mantido para não depender desse comportamento da versão.

## Presença de cada forma

| Forma | Frequência (n UCEs) |
| --- | --- |
| `bruma` | 9 |
| `cíngulo` | 9 |
| `dúnamo` | 7 |
| `fólio` | 9 |
| `nácar` | 5 |
| `pétala` | 9 |
| `zarpa` | 10 |
| `ânfora` | 10 |
| `égide` | 11 |
| `ímpeto` | 2 |
| `ótica` | 1 |
| `úmbria` | 24 |

## Casos cobertos

1. **Par que nunca coocorre:** `bruma;nácar`, `bruma;pétala`, `cíngulo;nácar` e outros 17 (coocorrência 0, `pmi` `-Inf`, `ppmi` 0).
2. **Coocorrência 1, abaixo do corte padrão `--min-cooc 2`:** `ímpeto;ótica` (PPMI 4,57 com alpha 0,75, o maior da tabela), `fólio;ímpeto` e `ótica;úmbria`, todos com PPMI > 0, portanto só o corte por coocorrência os tira. Também há três com coocorrência 1 e PPMI 0 (`cíngulo;pétala`, `dúnamo;nácar`, `fólio;égide`). Na borda, `ímpeto;úmbria` tem coocorrência 2 e passa.
3. **Forma em todas as UCEs:** `úmbria` (24 de 24). Sua coluna de pares não é nula: `bruma;úmbria` dá PPMI 0,6757 com alpha 0,75.
4. **Empate exato de PPMI com a mesma coocorrência** (bit a bit, em R e em Python):
   - `zarpa` e `ânfora` têm colunas idênticas. Por isso `zarpa;égide` e `ânfora;égide` (coocorrência 6), `zarpa;úmbria` e `ânfora;úmbria` (10), `bruma;zarpa` e `bruma;ânfora` (4), `cíngulo;zarpa` e `cíngulo;ânfora` (5), `dúnamo;zarpa` e `dúnamo;ânfora` (3) empatam. Em `zarpa;égide` e `ânfora;égide` o desempate cai em `forma_a`: `zarpa` (U+007A) antes de `ânfora` (U+00E2). Em ordem de localidade `ânfora` viria antes, então o teste distingue as duas ordens.
   - `fólio;úmbria` e `pétala;úmbria` (coocorrência 9) empatam sem serem colunas idênticas.
5. **Empate exato de PPMI com coocorrência diferente:** `ímpeto;úmbria` (coocorrência 2) e `ótica;úmbria` (coocorrência 1) têm o mesmo PPMI, 1,5502160056709939 com alpha 0,75 e 1,2863041851566412 com alpha 1. Com `--min-cooc 1`, o segundo critério (coocorrência decrescente) põe `ímpeto;úmbria` antes.
6. **Alpha muda o resultado:** 33 pares com PPMI > 0 em cada alpha, com valores diferentes (`nácar;pétala`: 1,5684 com alpha 0,75 e 1,6439 com alpha 1).
7. **Forma com acento (NFC):** `cíngulo`, `dúnamo`, `fólio`, `nácar`, `pétala`, `ânfora`, `égide`, `ímpeto`, `ótica`, `úmbria`.

Com `--min-cooc 2` e PPMI > 0, passam 30 pares nos dois alphas.

## Convenções que o teste Python precisa respeitar

1. **Tolerância.** Igualdade a 1e-10 em `ppmi` e `pmi`. A coocorrência é exata. A conferência numpy x R deu diferença máxima 0 (as duas contas coincidem bit a bit neste fixture).
2. **`-Inf`.** O `pmi` de par com coocorrência 0 é `-Inf`. O teste compara `float('-inf')` por igualdade, não por tolerância.
3. **Desempate.** Ordem por PPMI decrescente, coocorrência decrescente, `forma_a`, `forma_b`, em ordem de ponto de código (`sorted()`), depois de NFC.
4. **Permutação.** Permutar colunas e linhas do `dtm.csv` não pode mudar os pares nem os valores (o teste do implementador).
