# Fixture dos índices de associação da similitude

Estes arquivos congelam o que o R calcula para os índices de associação entre formas que o IRaMuTeQ 0.8a7 oferece na análise de similitude. Servem de referência para os testes de igualdade dos índices em Python (B3-1), que rodam sem R. As duas matrizes de entrada são sintéticas e inventadas para este fixture, com formas fictícias. Nenhum texto de corpus real entra nesta pasta.

## Versões

Gerado em 15/12/2026 sobre a base 37f494c da branch `bloco/3-similitude`, com R 4.4.3 (x86_64-apple-darwin20), `proxy` 0.4.27 (conferidos com `packageVersion`) e locale `en_US.UTF-8`. O `binom.sim` vem do `Rscripts/simi.R` do IRaMuTeQ 0.8a7 (SHA-256 do arquivo `83b700b4f4a8f8c3fd8381910d5f3bb59d2f357e5d20e2e4a16cb5987ccb5ace`), de Pierre Ratinaud, GPL. O script de referência reproduz só `make.a`, `make.bin` e `binom.sim`, com o crédito no comentário.

## Como regenerar

A partir da raiz do repositório:

```
LC_ALL=en_US.UTF-8 /usr/local/bin/Rscript r/simi_indices_reference.R
```

O script lê os dois `*_dtm.csv` desta pasta e reescreve todos os outros `*.csv`. Duas execuções seguidas dão arquivos idênticos (conferido com `shasum`). Os `*_dtm.csv` não são regenerados: ficam congelados como entrada. Nenhum pacote além de `proxy` é necessário.

## Arquivos

| Arquivo | Conteúdo |
| --- | --- |
| `pequena_dtm.csv` | Matriz binária 30 UCEs x 10 formas. Separador `;`, primeira coluna `uce_id`. |
| `saturacao_dtm.csv` | Matriz binária 200 UCEs x 6 formas, feita para saturar o binomial em 1,0. |
| `<matriz>_<indice>.csv` | Matriz forma x forma de um índice, para cada uma das duas matrizes. 28 arquivos por matriz (25 índices do proxy, `binomial`, `binomial_log` e `cooccurrence`), listados abaixo. |

Formato de cada matriz de saída: separador `;`, ponto decimal, cabeçalho `forma;<formas>`, 17 algarismos significativos (`sprintf("%.17g")`), `NA` escrito como `NA`, `NaN` como `NaN`, `Inf` como `Inf` e `-Inf` como `-Inf`. O valor negativo zero sai como `0`. Os valores são crus: o tratamento do IRaMuTeQ (NA e NaN viram 0, Inf vira máximo mais 1, -Inf vira mínimo menos 1) não está aplicado, e é o teste Python que deve aplicá-lo e conferir.

### Casos cobertos pela `pequena_dtm.csv`

- **Coocorrência zero:** `balu` e `cora` (UCEs disjuntas), e também `balu` e `kupa`, `cora` e `jeno`, `filo` e `jeno`, entre outros.
- **Forma em todas as UCEs:** `moto` (30 de 30), o que dá d = 0 e c = 0 com qualquer outra forma. Gera `NaN` em Phi, Yule, Yule2, Tschuprow e Cramer, e `NaN` e `-Inf` em Stiles.
- **Forma em uma UCE só:** `jeno` (uce07).
- **Nenhum par satura o binomial** nesta matriz (n = 30 é pequeno demais). Por isso existe a segunda matriz.

### Caso da `saturacao_dtm.csv`

`pico` e `pica` são idênticas e estão em 60 das 200 UCEs (a = 60, b = c = 0). O `binom.sim` do par dá exatamente 1 em ponto flutuante, porque a cauda superior vale cerca de e elevado a -38 (3e-17), menor que a metade do epsilon de máquina. O `binomial_log` do mesmo par vale 38,04119769652273 e não satura. É o único par saturado (1 de 15). Gera também `Inf` em Kulczynski1 e Mountford (denominador b + c = 0) e `-Inf` em Stiles.

## Índices: nomes e arquivos

O `proxy` 0.4.27 aceitou todos os nomes da lista oficial do IRaMuTeQ (`functions.py:47`) com a grafia exata do IRaMuTeQ. Nenhum precisou de renomeação. O índice 1 do IRaMuTeQ, "pourcentage de cooccurrence", é calculado como `method = 'Russel'`, então o arquivo `russel` serve para os dois nomes Python (`prcooc` e `russel`).

| Nome no proxy | Sufixo do arquivo | Observação |
| --- | --- | --- |
| `Russel` | `russel` | também é o `prcooc` |
| `Jaccard` | `jaccard` | pelo `proxy`, não o `sparse.jaccard` do IRaMuTeQ |
| `Kulczynski1` | `kulczynski1` | |
| `Kulczynski2` | `kulczynski2` | |
| `Mountford` | `mountford` | |
| `Fager` | `fager` | |
| `simple matching` | `simple_matching` | |
| `Hamman` | `hamman` | |
| `Faith` | `faith` | |
| `Tanimoto` | `tanimoto` | |
| `Dice` | `dice` | |
| `Phi` | `phi` | |
| `Stiles` | `stiles` | o proxy avisa "NaNs produced" na `pequena` |
| `Michael` | `michael` | |
| `Mozley` | `mozley` | |
| `Yule` | `yule` | |
| `Yule2` | `yule2` | |
| `Ochiai` | `ochiai` | igual ao `cosine` atual do pipeline |
| `Simpson` | `simpson` | |
| `Braun-Blanquet` | `braun_blanquet` | |
| `Chi-squared` | `chi_squared` | |
| `Phi-squared` | `phi_squared` | |
| `Tschuprow` | `tschuprow` | |
| `Cramer` | `cramer` | |
| `Pearson` | `pearson` | |
| (`binom.sim` do `simi.R`) | `binomial` | só o triângulo inferior, ver abaixo |
| (`-pbinom(..., log.p = TRUE)`) | `binomial_log` | só o triângulo inferior, ver abaixo |
| (`make.a`) | `cooccurrence` | `t(x) %*% x`, só como insumo de conferência |

Ficam de fora o `sparse.jaccard` do IRaMuTeQ e o `binomial_z`, que não tem referência em R (vem do labiia_lex 1.20.1 e é conferido por fórmula no teste).

## Convenções que o teste Python precisa respeitar

1. **Chamada do proxy.** Como no IRaMuTeQ: `simil(dm, method = M, diag = TRUE, upper = TRUE, by_rows = FALSE)`, convertido com `as.matrix()`. A matriz sai simétrica.
2. **Diagonal.** O `as.matrix.simil` do proxy 0.4.27 grava `NA` na diagonal (argumento `diag = NA`). O proxy não calcula a auto-similaridade. Todos os arquivos dos 25 índices do proxy trazem `NA` na diagonal. O IRaMuTeQ troca esse `NA` por 0 depois.
3. **Tabela 2x2.** O `proxy` usa n = `nrow(dm)` (número de UCEs) para o d da tabela, que é o correto. O `make.d` do `simi.R` usa `ncol` (o próprio autor marca a dúvida com `???`) e não é usado em nenhum índice deste fixture. A implementação Python deve usar n = número de UCEs.
4. **Binomial e binomial_log.** Só o triângulo inferior (linha j maior que a coluna i) é preenchido, como no `binom.sim` oficial. A diagonal e o triângulo superior valem 0. O `binomial` é `binom.test(a - 1, n, p, "less")$p.value` com p = (cs_i / n) (cs_j / n), e vale 0 quando a = 0. O `binomial_log` é `-pbinom(a - 1, n, p, lower.tail = FALSE, log.p = TRUE)`, também 0 quando a = 0.
5. **Valores especiais.** `NaN` aparece onde há 0/0, `Inf` e `-Inf` onde só o denominador é zero ou o argumento do logaritmo é negativo. Nos arquivos de índice, o teste deve distinguir o `NA` da diagonal dos `NaN` e infinitos fora da diagonal. O trecho do IRaMuTeQ (`PrintRScript.py`) troca `NA` e `NaN` por 0. Troca `Inf` pelo máximo da matriz mais 1 (ou por 0 se esse máximo não for positivo). Troca `-Inf` por 0, ou pelo mínimo menos 1 se a variável `maxmat` for negativa. Particularidade observada no código: o ramo de `-Inf` lê `maxmat`, que só é criada no ramo de `Inf`. Numa réplica desse trecho dentro de uma função, o `Stiles` da `pequena_dtm.csv` (tem `-Inf` e não tem `Inf`) para com "object 'maxmat' not found". Não foi verificado se o IRaMuTeQ real escapa do erro por haver `maxmat` no ambiente global. O comportamento a reproduzir nesse caso é decisão do implementador e do Wilson.
