# Fixture do perfil das classes da CHD

Estes arquivos congelam o que a conta do `new.build.prof` do IRaMuTeQ 0.8a7 dá para o qui-quadrado, o sinal e o p-valor de cada forma em cada classe. Servem de referência para os testes em Python do `_signed_chi2_terms` e do rótulo de classe (B4-1), que rodam sem R. A entrada é sintética, com formas e partição inventadas para este fixture. Nenhum texto nem dado de corpus real entra nesta pasta.

## Versões

Gerado em 15/12/2026 com R 4.4.3 (2025-02-28, x86_64-apple-darwin20) e locale `en_US.UTF-8`, com o `Rscripts/chdfunct.R` do tarball `iramuteq-0.8alpha7-sources` (SHA-256 `75bc088cc84cbd9accad4fd4c859d776701afab828c594f8dce5fee7fdbcf723`). O pacote `cluster`, que o `chdfunct.R` carrega no `library(cluster)` da primeira linha, vem com o R. Duas execuções seguidas dão arquivos idênticos (conferido com `shasum`).

| Arquivo | SHA-256 |
| --- | --- |
| `matriz.csv` | `1f445a38c5ec9ca82702c165a20a14547def44b674f5d75e63c1a9ea86d05f82` |
| `particao.csv` | `eda1ff970894d25dddce0b47e7560ee14e32afdd8556dcc6a9d1a318af9fce70` |
| `perfil_r.csv` | `5ca4cd07ff88b042f6b86251f86c353269a720428f27cc933867272360c4ca59` |

## Como regenerar

A partir da raiz do repositório, com o caminho do `chdfunct.R` extraído do tarball oficial (o arquivo é GPL e não fica no repositório):

```
LC_ALL=en_US.UTF-8 /usr/local/bin/Rscript r/chd_perfil_reference.R <pasta_do_tarball>/Rscripts/chdfunct.R
```

O script lê `matriz.csv` e `particao.csv`, que ficam congelados como entrada, e reescreve `perfil_r.csv`. Antes de gravar, ele chama a `new.build.prof` de verdade e para se algum qui-quadrado ou p-valor dela diferir do calculado no script por mais que o arredondamento em 3 casas. Termina com a linha `CHD_PERFIL_REFERENCE_OK`.

## Arquivos

| Arquivo | Conteúdo |
| --- | --- |
| `matriz.csv` | Matriz binária UCE x forma, `uce_id;<formas>`, 30 UCEs e 15 formas, colunas em ordem de ponto de código. |
| `particao.csv` | `uce_id;classe`. Classes 1 (9 UCEs, `u01` a `u09`), 2 (9, `u10` a `u18`), 3 (8, `u19` a `u26`) e 0 (4, `u27` a `u30`, fora da classificação). |
| `perfil_r.csv` | Uma linha por classe (1 a 3) e por forma, 45 linhas, em ordem de classe e depois de byte da forma. Colunas na tabela abaixo. |

Formato de `perfil_r.csv`: separador `;`, ponto decimal, UTF-8, 17 algarismos significativos (`sprintf("%.17g")`) nos valores reais, zero negativo gravado como `0`.

| Coluna | Significado |
| --- | --- |
| `classe`, `forma` | Chave da linha. |
| `n_classe` | UCEs da classe que contêm a forma (`obs1` da `new.build.prof`). |
| `n_total` | UCEs classificadas que contêm a forma (`rowSums(x)`). |
| `n_uce_classe`, `n_uce_classificadas` | Tamanho da classe e total de UCEs com classe diferente de 0 (`nst`). |
| `qui2` | Qui-quadrado 2x2 de presença, sem Yates, sempre não negativo. O oficial guarda o sinal no próprio número, aqui ele fica em `sinal`. |
| `sinal` | `+` se `obs1 > exp1` (estritamente), senão `-`. |
| `p_valor` | `pchisq(qui2, 1, lower.tail = FALSE)`, o p-valor do perfil (`prof` e `aprof`). |
| `p_tabela` | `pchisq(qui2 assinado, 1, lower.tail = FALSE)`, como a tabela de p do oficial (`out[[1]]`). Vale 1 para toda forma de sinal `-`. |

## Casos cobertos

| Caso | Forma e classe | O que o R dá |
| --- | --- | --- |
| Classe 0 presente | `u27` a `u30` | Fora de `nst` e de todas as contagens. |
| Empate exato de qui-quadrado na mesma classe | `enfermeira` e `médico`, classe 2 (também nas classes 1 e 3) | Os dois com `5.7356135436630789` e sinal `+` na classe 2. As formas aparecem em UCEs diferentes e com as mesmas contagens. Também empatam `plano_saúde` e `preço` na classe 3 (`10.117129629629629`). |
| Forma em todas as UCEs de uma classe | `acolhimento` na classe 1 (9 de 9, e só nela), `atendimento` na classe 1 (9 de 9 e mais 2 UCEs classificadas fora) | `acolhimento` dá `26` exato, o máximo possível com 26 UCEs. |
| Forma ausente de uma classe | `espera` na classe 3, e `acolhimento`, `anon_`, `2024` e outras nas classes onde não ocorrem | `n_classe` 0 e qui-quadrado calculado normalmente, com sinal `-`. Por exemplo `espera` na classe 3: `7.2222222222222214`. |
| Forma em todas as UCEs classificadas | `saúde` (26 de 26, ausente de `u28` e `u29` da classe 0) | Qui-quadrado `0` e sinal `-` nas três classes. A conta dá 0/0 em duas células, o `NA` vira 0 (`chdfunct.R`, linha 409) e `obs1 > exp1` é falso por igualdade. |
| Forma só na classe 0 | `avulsa` (`u27` e `u28`) | `n_total` 0, qui-quadrado `0`, sinal `-`, p-valor 1. |
| Acento | `saúde`, `médico`, `remédio`, `preço`, `plano_saúde` | Ordem de byte da forma em UTF-8 (NFC). |
| Sublinhado no início ou no fim | `_ctx` (classe 1, `+`, 14,28) e `anon_` (classe 2, `+`, 21,83) | Para o filtro do rótulo: devem sair do rótulo. |
| Só dígitos | `2024` (classe 3, `+`, 17,46) | Para o filtro do rótulo: deve sair. |
| Sublinhado no meio | `plano_saúde` (classe 3, `+`, 10,12) | Deve ficar no rótulo. |

## População e diferenças em relação ao `reinert.py`

O oficial usa só as UCEs classificadas (`nst` conta as de classe diferente de 0, e `rs` soma só as colunas das classes 1 a K). O `_class_profiles` do pipeline faz o mesmo (`matrix[classified]`), então a população coincide. A forma é contada por presença na UCE nos dois.

Diferenças que este fixture torna visíveis:

1. **Sinal com qui-quadrado 0.** O oficial dá `-` quando `obs1 == exp1` (comparação estrita). O `_signed_chi2_terms` dá `+` quando `a >= esperado`. Só afeta formas com qui-quadrado 0, que o corte de 3,84 já descarta.
2. **Forma ausente da classe.** O pipeline exige `a > 0`, então não lista formas de sinal `-` com `n_classe` 0, mesmo com qui-quadrado alto (`espera` na classe 3, por exemplo). O oficial as lista no antiperfil (`aprof`). O rótulo usa só sinal `+`, então não é afetado.
3. **Corte de formas.** O oficial só leva ao perfil as formas com soma maior ou igual a 3 UCEs (`corpus.py`, linha 810) e depois `lim = 2`. Este fixture não aplica nenhum dos dois.
4. **p-valor.** O pipeline não grava p-valor. O do perfil do oficial é o de `qui2` não assinado.
