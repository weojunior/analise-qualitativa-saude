# Fixture do perfil oficial das classes da CHD

Estes arquivos congelam o que a `new.build.prof` do IRaMuTeQ 0.8a7 devolve com `lim = 2`, depois do filtro das formas com soma maior ou igual a 3 UCEs (`corpus.py:810`). Servem de referência para os testes em Python do `chd/perfil_oficial.csv`, que rodam sem R. As entradas são sintéticas, com formas genéricas de saúde ou nomes numerados, inventados para este fixture. Nenhum texto nem dado de corpus real entra nesta pasta.

## Versões

Gerado em 15/12/2026 com R 4.4.3 (2025-02-28, x86_64-apple-darwin20) e locale `en_US.UTF-8`, com o `Rscripts/chdfunct.R` do tarball `iramuteq-0.8alpha7-sources` (SHA-256 `75bc088cc84cbd9accad4fd4c859d776701afab828c594f8dce5fee7fdbcf723`). O pacote `cluster`, que a primeira linha do `chdfunct.R` carrega, vem com o R. Duas execuções seguidas dos dois scripts dão arquivos idênticos (conferido com `shasum`). A pasta `quase_empate` entrou em 16/12/2026, na revisão 1 do PR, com os mesmos scripts e a mesma versão do R, e os seis arquivos das outras duas pastas ficaram com os mesmos SHA-256.

| Arquivo | SHA-256 |
| --- | --- |
| `pequeno/matriz.csv` | `82ccea6b7e1a3dc3629c4f15a1bbb3208d656f45a23718ad2a1ee321bccc1a79` |
| `pequeno/particao.csv` | `df03ae191b91cc750e537f18075601d3a57ea975acd8207d2d021856aa04742d` |
| `pequeno/perfil_oficial_r.csv` | `7b4a08ba88242c42fc5fe3c9f136c53e313290a9124723528efa1ac334142d6c` |
| `aleatorio/matriz.csv` | `5f7fa77543d04bb888f3fc03a5445c851857f237835cc0ecb19409809a05f9ce` |
| `aleatorio/particao.csv` | `0c2a0c52c3f91c61015e22359fb5db85fc355adacd2710c12176ab4bac17d124` |
| `aleatorio/perfil_oficial_r.csv` | `6b837cbdb6ff8c02081ac674327d72ba42b06123a6889e04ab7e0b4cab1ca92f` |
| `quase_empate/matriz.csv` | `768e5896109d575fa59f95fc5e4e5c1d29991b85ab63dd5a291ebd24413f538e` |
| `quase_empate/particao.csv` | `28f78e5569a66eb397c0071ca37baa7fffa1c1677a4a1a8baf5ee86359d98ce4` |
| `quase_empate/perfil_oficial_r.csv` | `873dd4c5a0e7e85ae7607e5b52467b62e00f8083bba1a1ad4b351e2f0145ec9b` |

## Como regenerar

A partir da raiz do repositório. O `chdfunct.R` é GPL e não fica no repositório: o caminho vai por argumento.

```
LC_ALL=en_US.UTF-8 /usr/local/bin/Rscript r/chd_perfil_oficial_gerar_entradas.R
LC_ALL=en_US.UTF-8 /usr/local/bin/Rscript r/chd_perfil_oficial_reference.R <pasta_do_tarball>/Rscripts/chdfunct.R
```

O primeiro script grava `matriz.csv` e `particao.csv` das três pastas (o `aleatorio` usa `set.seed(20261215)`). O segundo lê essas entradas e reescreve `perfil_oficial_r.csv`. Ele faz `source` do `chdfunct.R`, monta `x` e `n1` como o oficial e chama a `new.build.prof` de verdade. Para gravar os valores sem arredondar, roda a mesma função numa cópia com `round` trocado por identidade, sem repetir a conta. Antes de gravar, confere que arredondar o valor exato dá o valor da função original (3 casas no qui2, 2 no percentual) e para se algum diferir por mais que a meia unidade da casa. Termina com a linha `CHD_PERFIL_OFICIAL_REFERENCE_OK`.

## Arquivos

| Arquivo | Conteúdo |
| --- | --- |
| `matriz.csv` | Matriz binária UCE x forma, `uce_id;<formas>`. A ordem das colunas é a ordem das linhas de `x`, de propósito fora da ordem alfabética. |
| `particao.csv` | `uce_id;classe`, com 0 para a UCE fora da classificação. |
| `perfil_oficial_r.csv` | Perfil e antiperfil de todas as classes, na ordem do oficial. |

`pequeno`: 100 UCEs, classes 1 (40 UCEs, `u001` a `u040`), 2 (30), 3 (24) e 0 (6, `u095` a `u100`), 24 formas. `aleatorio`: 270 UCEs, classes 1 a 5 (70, 55, 45, 40 e 30) e classe 0 (30), 220 formas `termo001` a `termo220`, colunas embaralhadas pela mesma semente. `quase_empate`: 99 UCEs, classes 1 (24 UCEs) e 2 (75), sem classe 0, 2 formas: `pressão` (7 UCEs na classe 1 e 59 na 2) e `glicemia` (10 e 65).

Formato de `perfil_oficial_r.csv`: separador `;`, ponto decimal, UTF-8, LF, sem linha vazia no fim. Classes em ordem crescente e, em cada classe, as linhas de `perfil` e depois as de `antiperfil`.

| Coluna | Significado |
| --- | --- |
| `classe`, `tipo` | `perfil` (qui2 assinado maior que 2) ou `antiperfil` (menor que -2). |
| `n_classe` | UCEs da classe que contêm a forma (`obs1`, coluna V1 do oficial). |
| `n_total` | UCEs classificadas que contêm a forma (`rs`, V2). |
| `percentual` | `round(obs1 / rs * 100, 2)`, como o R devolve (V3). |
| `qui2` | Qui-quadrado assinado, `round(., 3)` (V4). Negativo no antiperfil. |
| `forma` | Nome da forma (V5). |
| `p_valor` | `pchisq(abs(qui2), 1, lower.tail = FALSE)`, sem arredondar, 17 algarismos (V6). |
| `qui2_exato` | O mesmo qui2 assinado, sem arredondar, 17 algarismos (`sprintf("%.17g")`). |
| `percentual_exato` | O mesmo percentual, sem arredondar, 17 algarismos. |

As oito primeiras colunas são as do `chd/perfil_oficial.csv`. Os valores arredondados estão no menor texto que volta ao mesmo número (`sprintf("%.15g")`), por exemplo `74.07`, `100` e `-28.06`. Zero negativo sai como `0`.

## Casos cobertos

Contagens do `pequeno` (28 linhas, 13 de perfil e 15 de antiperfil), todas lidas da saída do script de referência.

| Caso | Forma e classe | O que o R dá |
| --- | --- | --- |
| Corte pelo filtro `rs >= 3` | `tosse` (rs 1), `febre`, `vacina` e `curativo` (rs 2), `gripe` (rs 0) | Cinco formas fora da saída. `febre` daria +2,759 na classe 1 e `curativo` +5,960 na classe 3 se o filtro não viesse antes. |
| `rs` não conta a classe 0 | `vacina` (1 UCE na classe 1, 1 na 2 e 3 na 0) | Está em 5 UCEs, mas `rs` é 2: cortada. |
| Limite do filtro | `retorno` (rs 3, 3 UCEs da classe 1) e `exame` (rs 3) | Ficam. `retorno` dá +4,184 na classe 1. |
| qui2 entre 2 e 3,84 | 5 linhas de perfil (`consulta` +3,411, `enfermeira` +2,102, `acolhimento` +2,095, `exame` +2,758, `fila` +2,670) e 6 de antiperfil (`exame` -2,295, `espera` -2,295, `medicação` -2,158, `atendimento` -2,948, `dor` e `dieta` -3,129) | Entram no oficial, que corta em `lim = 2` e não em 3,84. |
| Forma ausente da classe no antiperfil | `internação` e `urgência` na classe 1, `urgência` na classe 2, `exame` na classe 1 | 4 linhas com `n_classe` 0 e `percentual` 0. |
| UCE de classe 0 | `u095` a `u100` | Fora de `nst` e de `rs`. |
| Forma em todas as UCEs classificadas | `saúde` (94 de 94) | A conta dá 0/0 em duas células, `NaN` vira 0 (`chdfunct.R:409`) e a forma não entra em nenhuma lista. |
| Empate exato no qui2 | `dor` e `dieta` (mesmo vetor 20, 5, 2), nas três classes | Classe 1 perfil, classe 2 e classe 3 antiperfil. `dor` vem antes de `dieta` porque a coluna dela vem antes na matriz, ao contrário da ordem alfabética. |
| Empate só no qui2 arredondado | `medicação` e `tratamento`, classe 1 perfil (9,99160 e 9,99197, ambos 9,992). `cirurgia` e `enfermeira`, classe 3 antiperfil (-4,67268 e -4,67281, ambos -4,673) | O oficial ordena pelo valor arredondado, então fica a ordem das colunas: `medicação` antes de `tratamento` e `cirurgia` antes de `enfermeira`. Pelo valor exato, a ordem seria a inversa nos dois pares. |
| Percentual com 17 algarismos | `percentual_exato` de `n_classe 5, rs 27` | `18.518518518518519`, e `percentual` `18.52`. |

Contagens do `aleatorio` (537 linhas, 237 de perfil e 300 de antiperfil): 14 das 220 formas cortadas pelo filtro (1 com rs 0, 9 com rs 1, 4 com rs 2), 50 linhas de perfil e 104 de antiperfil com qui2 entre 2 e 3,84, 96 linhas de antiperfil com `n_classe` 0, 39 grupos de empate no qui2 arredondado (89 linhas), nenhum só por arredondamento, 24 linhas com p-valor menor que 1e-10 e qui2 máximo 104,732.

Caso do `quase_empate` (4 linhas): o qui2 de `pressão` é 20,0475 em valor racional e `20.047499999999999` em double, e o de `glicemia` é `20.047500000000003`. O `round` do R dá 20,048 nos dois, e as duas formas empatam no perfil da classe 2 e no antiperfil da classe 1 (-20,048), com `pressão` antes de `glicemia` pela ordem das colunas. O `round` do Python daria 20,047 em `pressão` e inverteria a ordem nas duas classes. O resumo do script conta 0 grupos "só por arredondamento" porque compara os valores exatos impressos com 15 algarismos, em que os dois são `20.0475`.

## Detalhes do oficial que o implementador precisa saber

1. **Ordem dos empates.** `order(..., decreasing = TRUE)` do perfil e `order(...)` do antiperfil (`chdfunct.R:433` e `:436`) são estáveis: o empate fica na ordem das linhas de `x`. Nos dois fixtures, a ordem das linhas de `x` é a das colunas de `matriz.csv`.
2. **Ordem de `x` no IRaMuTeQ real.** `make_actives_nb` ordena `[freq, forma]` em ordem decrescente (`corpus.py:777` e `:781`), isto é, frequência decrescente e, no empate, forma em ordem decrescente de ponto de código. Essa ordem não sai da matriz de presença. Quem reproduzir o oficial além deste fixture precisa decidir de onde vem a ordem das formas.
3. **Arredondamento antes da ordem.** A ordem usa o qui2 já arredondado em 3 casas (`chdfunct.R:416-417, 426-427, 433, 436`), e o percentual é `round(., 2)` do valor bruto. O `round` do Python não serve: ele arredonda o valor binário exato, e o `round` do R 4.x (`fround.c`) escolhe o decimal vizinho mais perto em ponto flutuante e, na distância igual, o de dígito par. Os dois divergem quando o valor vezes 10 elevado às casas fica a menos de um ulp da meia unidade: `4.7774999999999999` dá 4,778 no R e 4,777 no Python, e 13 de 4000 dá percentual 0,32 no R e 0,33 no Python. A amostra da primeira versão deste README (45 450 percentuais com `rs` até 300 e 46 325 qui-quadrados com `nst` 240) não tinha esse caso. O `arredondar_como_r` de `labiialex_pipeline/perfil_oficial.py` porta o algoritmo do R e deu o mesmo resultado do `round` do R 4.4.3 em 5,37 milhões de valores da revisão 1 do PR, entre eles 42 000 percentuais e 7082 qui-quadrados de quase empate, e nas 569 linhas dos três fixtures.
4. **`NaN`.** Vira 0 na soma inteira (`chdfunct.R:409`), não só na célula. Ocorre com a forma presente em todas as UCEs classificadas. Com qui2 0, a forma não entra no perfil nem no antiperfil.
5. **Sinal.** `obs1 > exp1` estrito (`chdfunct.R:410`). Com qui2 0, o sinal é `-`, sem efeito na saída.
6. **p-valor.** `prof` usa `pchisq(lchi, 1, lower.tail = F)` com lchi positivo e `aprof` usa `pchisq(-lchi, ...)` (`:419` e `:429`), então os dois são `pchisq(abs(qui2))`. A tabela `out[[1]]` do oficial (`:440`) usa o valor assinado e dá 1 para todo sinal `-`, mas não entra no perfil.
7. **Percentual de forma ausente.** `obs1 / rs * 100` com `obs1 = 0` dá 0, gravado `0`.
