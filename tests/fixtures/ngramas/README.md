# Fixture dos índices de associação de bigramas e trigramas

Estes arquivos congelam o que um script R com laço explícito calcula para os índices de associação de bigramas (`pmi` e `g2`) e de trigramas (`pmi`). Servem de referência para os testes de igualdade a 1e-10 em Python (B3-5), que rodam sem R. A entrada é sintética, com formas fictícias inventadas para este fixture. Nenhum texto de corpus real entra nesta pasta.

A definição dos índices é própria e está escrita por fórmula abaixo. Nem o IRaMuTeQ 0.8a7 nem o `bigram_network.R` do labiia_lex 1.20.1 trazem índice de associação para n-gramas (o 1.20.1 só conta). Não há referência bibliográfica nova.

## Versões

Gerado em 15/12/2026 com R 4.4.3 (x86_64-apple-darwin20) e locale `en_US.UTF-8`. O script usa só o R base, sem pacote de colocação nem outro pacote. Duas execuções seguidas dão arquivos idênticos (conferido com `shasum`).

SHA-256 dos arquivos desta geração:

| Arquivo | SHA-256 |
| --- | --- |
| `entrada_formas.csv` | `22cb1dc6e14c4b99b17c6c77616f7ba7e6b00d67c367c6a3dc9d7b548b3cbcda` |
| `bigramas.csv` | `1f8e8e5d254372358283a7f981fb82acd11446c1e7e2d39e0ba83ecac73b42c4` |
| `trigramas.csv` | `4ea57a21e4a5686aaf82b0029ee688e9084ab70fb84ed98fd5c044da21110224` |

## Como regenerar

A partir da raiz do repositório:

```
LC_ALL=en_US.UTF-8 /usr/local/bin/Rscript r/ngram_assoc_reference.R
```

O script lê `entrada_formas.csv`, que fica congelada como entrada, e reescreve `bigramas.csv` e `trigramas.csv`. Termina com a linha `NGRAM_ASSOC_REFERENCE_OK`.

## Arquivos

| Arquivo | Conteúdo |
| --- | --- |
| `entrada_formas.csv` | Sequência de formas por UCE, já tokenizada (`uce;posicao;forma`, posição a partir de 1). 8 UCEs de 4 a 15 formas, 62 formas no total. A referência não depende da tokenização do pipeline. |
| `bigramas.csv` | Um bigrama por linha: `ngrama;N;f_xy;f_x_;f__y;pmi;o11;o12;o21;o22;g2`. 24 bigramas distintos, N = 54. |
| `trigramas.csv` | Um trigrama por linha: `ngrama;N;f_xyz;f_x__;f__y_;f___z;pmi`. 29 trigramas distintos, N = 46. |

Formato das saídas: separador `;`, ponto decimal, cabeçalho na primeira linha, 17 algarismos significativos (`sprintf("%.17g")`) em todo valor numérico (as contagens saem como inteiros, por exemplo `7`), e o valor negativo zero gravado como `0`. A coluna `ngrama` traz as formas separadas por um espaço, como a coluna `ngrama` do `run_extras.py`. As linhas seguem a ordem de byte (`order(method = "radix")`, ordem de C) dessa coluna, que coincide com a ordem de ponto de código do Python (`sorted` sobre a string). `ônix` fica depois das formas só com ASCII.

## Sequência de n-gramas

A mesma do `extras.ngram_counts` (`labiialex_pipeline/extras.py:21`): janela deslizante dentro de cada UCE, sem atravessar a fronteira entre UCEs. Uma UCE com menos de n formas não gera n-grama. Os n-gramas e as contagens existentes não mudam.

## Fórmulas

**Bigramas** (x seguido de y, a ordem importa):

- N: número de posições de bigrama no corpus (soma, sobre as UCEs, de comprimento menos 1).
- f(xy): contagem do bigrama (`f_xy`).
- f(x.): quantas vezes x abre um bigrama, isto é, está na primeira posição (`f_x_`).
- f(.y): quantas vezes y fecha um bigrama, isto é, está na segunda posição (`f__y`).
- `pmi` = log2( f(xy) N / ( f(x.) f(.y) ) ).
- `g2` = 2 soma O ln(O / E) sobre a tabela 2x2 (xy, x sem y, y sem x, nenhum dos dois), com logaritmo natural e 0 ln 0 = 0.

| | y na 2ª posição | outra forma na 2ª posição | Soma |
| --- | --- | --- | --- |
| x na 1ª posição | O11 = f(xy) | O12 = f(x.) - f(xy) | f(x.) |
| outra forma na 1ª posição | O21 = f(.y) - f(xy) | O22 = N - O11 - O12 - O21 | N - f(x.) |
| Soma | f(.y) | N - f(.y) | N |

E de cada célula é (soma da linha) vezes (soma da coluna) dividido por N. As colunas `o11`, `o12`, `o21` e `o22` do CSV trazem a tabela observada.

**Trigramas** (x, y, z): N é o número de posições de trigrama (soma de comprimento menos 2 sobre as UCEs). `f_xyz` é a contagem. `f_x__` conta x na 1ª posição, `f__y_` conta y na 2ª posição e `f___z` conta z na 3ª posição, cada uma sobre as posições de trigrama. `pmi` = log2( f(xyz) N² / ( f(x..) f(.y.) f(..z) ) ). Não há `g2` para trigramas: exigiria tabela 2x2x2, fora do escopo.

## Caso de `g2` calculado à mão

Bigrama `sigm piro` (linha 19 de `bigramas.csv`). Do fixture: N = 54, f(xy) = 2, f(x.) = 3 (`sigm` abre 3 bigramas), f(.y) = 2 (`piro` fecha 2 bigramas).

1. Tabela observada: O11 = 2. O12 = 3 - 2 = 1. O21 = 2 - 2 = 0. O22 = 54 - 2 - 1 - 0 = 51. Margens das linhas: 3 e 51. Margens das colunas: 2 e 52.
2. Esperados: E11 = 3 x 2 / 54 = 0,111111. E12 = 3 x 52 / 54 = 2,888889. E21 = 51 x 2 / 54 = 1,888889. E22 = 51 x 52 / 54 = 49,111111.
3. Termos O ln(O / E):
   - célula 11: 2 ln(2 / 0,111111) = 2 ln 18 = 2 x 2,890372 = 5,780744;
   - célula 12: 1 ln(1 / 2,888889) = ln(9 / 26) = -1,060872;
   - célula 21: O = 0, o termo vale 0 (0 ln 0 = 0);
   - célula 22: 51 ln(51 / 49,111111) = 51 ln(27 / 26) = 51 x 0,037740 = 1,924757.
4. Soma dos termos: 5,780744 - 1,060872 + 0 + 1,924757 = 6,644629.
5. `g2` = 2 x 6,644629 = 13,289257 (com mais casas, 13,28925656...).

O script grava `13.289256564464516` na coluna `g2` dessa linha, que bate com o cálculo à mão até a sexta casa. O mesmo bigrama dá `pmi` = log2(2 x 54 / (3 x 2)) = log2 18 = 4,169925, e o CSV traz `4.1699250014423122`.

## Casos cobertos pela entrada

- **Bigrama raro (frequência 1):** vários, por exemplo `gama kapa`, `delta epsi` e `omic sigm`. Dão `pmi` alto e `g2` pequeno ou moderado, e são o motivo do filtro de frequência mínima na rede.
- **Bigrama que só ocorre no fim de UCE:** `kapa lamb` (f = 3), sempre nas duas últimas posições de `u03`, `u05` e `u07`. `lamb` nunca abre um bigrama dentro de UCE, e o trigrama `piro kapa lamb` (f = 2) também só aparece no fim.
- **Pares que só se formam atravessando UCE (não podem contar):** `delta beta` (fim de `u01`, começo de `u02`), `omic piro` (`u02` e `u03`), `lamb zeta` (`u03` e `u04`), `lamb ônix` (`u05` e `u06`), `zeta taum` (`u06` e `u07`) e `lamb epsi` (`u07` e `u08`). Nenhum deles aparece em `bigramas.csv`. O teste deve exigir que estejam ausentes.
- **Trigrama repetido:** `alfa beta gama` (f = 7, em `u01`, `u03`, `u04` e `u07`), com `beta gama delta` (f = 5) e outros de frequência 2.
- **Forma que abre e fecha bigramas:** `beta` abre 10 bigramas e fecha 9, `alfa` abre 7 e fecha 7, `ônix` abre 4 e fecha 3. Mostra que f(x.) e f(.y) são contagens separadas da mesma forma.
- **Célula observada igual a 0 na tabela 2x2:** `alfa beta` tem O12 = 0 (todo `alfa` abre `beta`). Exercita 0 ln 0 = 0, e o `g2` sai finito (32,118949).
- **Forma com acento:** `ônix` (NFC) confere a ordenação por byte e o UTF-8 da leitura.
- **UCE curta:** `u02` e `u08` têm 4 formas, o mínimo do fixture.

## Convenções que o teste Python precisa respeitar

1. **Ordem das operações.** `pmi` de bigramas é `log2(f_xy * N / (f_x * f_y))` e de trigramas é `log2(f_xyz * N * N / (f_x * f_y * f_z))`, com produtos feitos antes da divisão. Com tolerância de 1e-10 a ordem não pesa nos valores deste fixture.
2. **`g2` pode dar levemente negativo?** Em teoria `g2` é maior ou igual a 0. Neste fixture todos os valores saem positivos. Numa tabela quase independente o ponto flutuante pode dar um valor negativo da ordem de 1e-15, e a implementação não deve cortá-lo sem avisar.
3. **Frequência mínima e K.** Este fixture grava todos os n-gramas, sem filtro de `--min-freq` e sem corte dos K maiores. O filtro e o corte são testados à parte sobre estes mesmos valores.
4. **Sem `NaN` nem infinito.** Todo f(x.) e f(.y) vale pelo menos a frequência do n-grama, então nenhum denominador do `pmi` é zero. As margens da tabela do `g2` também são positivas.
