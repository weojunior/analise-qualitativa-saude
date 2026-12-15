# Fixture das associações de palavra-chave por G²

Estes arquivos congelam o que um script R com laço explícito calcula para as associações de palavra-chave (B4-3): para cada forma focal, o G² de cada outra forma da matriz sobre a presença na UCE. Servem de referência para o teste de igualdade a 1e-10 em Python, que roda sem R. A entrada é sintética, com formas fictícias inventadas para este fixture. Nenhum texto nem identificador de corpus real entra nesta pasta.

A definição é própria do projeto e está escrita por fórmula abaixo. A ideia (G² de Dunning sobre presença na UCE, termos focais e colocados) vem do `keyword_associations_analysis.py` do labiia_lex 1.20.1, reescrita sem copiar código. O IRaMuTeQ 0.8a7 não tem colocação por G².

## Versões

Gerado em 15/12/2026 com R 4.4.3 (x86_64-apple-darwin20) e locale `en_US.UTF-8`. O script usa só o R base, sem pacote de colocação nem outro pacote. Duas execuções seguidas dão arquivos idênticos (conferido com `shasum`).

SHA-256 dos arquivos desta geração:

| Arquivo | SHA-256 |
| --- | --- |
| `r/assoc_g2_reference.R` | `5a6026bac69c3e603c7a75555ab41884b4d1159c22cd366dfec667e98fe992c0` |
| `dtm.csv` | `ab92d2436272e5786edca91353291a729ac998dde3e84eab105d2e4fe96f522d` |
| `assoc_r.csv` | `95ef64c2dc45cb5afc139be0b250c763f4d00d74cedc149aa183aaf26ce31659` |

## Como regenerar

A partir da raiz do repositório:

```
LC_ALL=en_US.UTF-8 /usr/local/bin/Rscript r/assoc_g2_reference.R
```

O script lê `dtm.csv`, que fica congelado como entrada, e reescreve `assoc_r.csv`. Termina com a linha `ASSOC_G2_REFERENCE_OK`. Os focos estão na constante `FOCOS` no topo do script (`brisa` e `cálice`).

## Arquivos

| Arquivo | Conteúdo |
| --- | --- |
| `dtm.csv` | Matriz de presença no formato do `dtm.csv` do pipeline: separador `;`, primeira coluna `uce_id`, uma coluna por forma ativa com 0 ou 1. 24 UCEs (`SIN01__uce0000` a `SIN02__uce0011`) e 10 formas inventadas, em ordem de ponto de código (`zelo` antes de `ânimo`, `ébano` e `íris` por último). |
| `assoc_r.csv` | Todos os pares foco x outra forma, sem corte de frequência mínima e sem corte dos K maiores: `foco;colocado;a;b;c;d;n_uce;esperado;g2;sinal;p_valor`. 2 focos x 9 outras formas = 18 linhas. |

Formato do `assoc_r.csv`: separador `;`, ponto decimal, cabeçalho na primeira linha, 17 algarismos significativos (`sprintf("%.17g")`) em todo valor numérico (as contagens saem como inteiros, por exemplo `7`), valor negativo zero gravado como `0`. `sinal` é `+` ou `-`. As linhas seguem a ordem dos focos em `FOCOS` e, dentro de cada foco, a ordem de byte (`order(method = "radix")`, ordem de C) da forma colocada, que coincide com a ordem de ponto de código do Python (`sorted` sobre a string). Esta é a ordem do fixture e não a ordem final do pipeline: o pipeline ordena por `g2` decrescente e usa como desempate a forma em ordem de ponto de código depois da NFC (a ordem do `sorted` do Python).

Presença de cada forma na matriz (UCEs numeradas de 1 a 24, na ordem das linhas):

| Forma | Frequência (n UCEs) | UCEs |
| --- | --- | --- |
| `brisa` (foco) | 8 | 1 a 8 |
| `cálice` (foco) | 6 | 6 a 11 |
| `ébano` | 24 | todas |
| `farol` | 6 | 9 a 14 |
| `gáudio` | 12 | 1 a 12 |
| `hélice` | 10 | 1 a 5 e 13 a 17 |
| `íris` | 9 | 8 e 15 a 22 |
| `jangada` | 12 | 1 a 4 e 13 a 20 |
| `ânimo` | 8 | 1 a 4 e 9 a 12 |
| `zelo` | 8 | 5 a 8 e 13 a 16 |

## Fórmulas

Unidade: a UCE (linha da matriz), N = número de linhas. Evento: presença da forma ativa. Para o foco f e cada outra forma c da matriz:

| | c presente | c ausente | Soma |
| --- | --- | --- | --- |
| f presente | a | b | a + b |
| f ausente | c' | d | c' + d |
| Soma | a + c' | b + d | N |

- `a`, `b`, `c` (coluna do CSV para c') e `d` são as contagens da tabela. `n_uce` = N = a + b + c' + d.
- `esperado` = (a + b)(a + c') / N, o esperado da célula `a`.
- `g2` = 2 soma O ln(O / E) sobre as quatro células, com E de cada célula igual à soma da linha vezes a soma da coluna dividida por N, logaritmo natural e 0 ln 0 = 0. O valor não é cortado em zero.
- `sinal` = `+` quando a >= E (atração ou independência) e `-` quando a < E (repulsão).
- `p_valor` = `pchisq(g2, df = 1, lower.tail = FALSE)`, a cauda superior da qui-quadrado com 1 grau de liberdade.

## Casos cobertos pela entrada

Os números de linha abaixo contam o cabeçalho como linha 1 de `assoc_r.csv`.

- **a = 0 (repulsão total):** `brisa;farol` (linha 3: a = 0, b = 8, c' = 6, d = 10, E = 2, `g2` 5,822063, sinal `-`). Também `cálice;hélice` (linha 14) e `cálice;jangada` (linha 15). A célula `a` zera o termo O ln(O / E), e o `g2` sai finito.
- **Par em todas as UCEs do foco (a = n_foco, b = 0):** `brisa;gáudio` (linha 4: a = 8, b = 0, c' = 4, d = 12) e `cálice;gáudio` (linha 13: a = 6, b = 0, c' = 6, d = 12). `gáudio` aparece em todas as UCEs de `brisa` e de `cálice`, e também fora delas.
- **Colocado em todas as UCEs (b = 0 e d = 0):** `brisa;ébano` (linha 9: a = 8, b = 0, c' = 16, d = 0) e `cálice;ébano` (linha 18: a = 6, b = 0, c' = 18, d = 0). A soma da coluna "c ausente" é 0, então E vale a, `g2` vale exatamente 0, `p_valor` vale 1 e o sinal é `+`. Só as células com O diferente de zero entram na conta, e nenhum denominador nulo é avaliado.
- **Esperado menor que 5:** 16 dos 18 pares (todos menos `brisa;ébano` com E = 8 e `cálice;ébano` com E = 6). A qui-quadrado de 1 grau de liberdade é aproximada nesses pares, o que não afeta a conta do G² nem o `p_valor` definido acima.
- **Empate exato de G² entre dois colocados do mesmo foco:** `brisa;zelo` (linha 7) e `brisa;ânimo` (linha 8) têm a mesma tabela (a = 4, b = 4, c' = 4, d = 12) e o mesmo `g2`, `1.4676005613900234`, bit a bit. Para o foco `cálice`, `brisa`, `zelo` e `ânimo` empatam três a três em `0.96459304551070013` (linhas 11, 16 e 17, tabela a = 3, b = 3, c' = 5, d = 13). O desempate pela forma em ordem de ponto de código põe `zelo` (U+007A) antes de `ânimo` (U+00E2). Em ordem de localidade `ânimo` viria antes, então o teste distingue as duas ordens.
- **Empate de `g2` com sinais opostos:** `cálice;gáudio` (a = 6, sinal `+`) e `cálice;jangada` (a = 0, sinal `-`) dão `10.35655460826411` nos dois, porque a tabela de um é a do outro com as colunas trocadas. O sinal não entra no desempate.
- **a igual a E exatamente:** `brisa;jangada` (linha 6: a = 4, E = 4). O `g2` vale 0 e o sinal é `+`, porque a regra é a >= E.
- **Foco que também é colocado do outro foco:** `brisa;cálice` (linha 2) e `cálice;brisa` (linha 11) têm a mesma contagem a = 3, b e c' trocados, e o mesmo `g2` e `p_valor`. A tabela de um é a transposta do outro.
- **Sinal `-` com a > 0:** `brisa;íris` (linha 10: a = 1, E = 3) e `cálice;íris` (linha 19: a = 1, E = 2,25).
- **Forma com acento:** `cálice`, `gáudio`, `hélice`, `íris`, `ânimo` e `ébano` (NFC) conferem a ordenação por ponto de código e o UTF-8 da leitura.

## Caso de `g2` calculado à mão

Par `brisa;hélice` (linha 5 de `assoc_r.csv`). Do fixture: N = 24, `brisa` em 8 UCEs, `hélice` em 10 UCEs, as duas juntas em 5.

1. Tabela observada: a = 5. b = 8 - 5 = 3. c' = 10 - 5 = 5. d = 24 - 5 - 3 - 5 = 11. Margens das linhas: 8 e 16. Margens das colunas: 10 e 14.
2. Esperados: E11 = 8 x 10 / 24 = 3,333333. E12 = 8 x 14 / 24 = 4,666667. E21 = 16 x 10 / 24 = 6,666667. E22 = 16 x 14 / 24 = 9,333333. O campo `esperado` do CSV é E11, `3.3333333333333335`.
3. Termos O ln(O / E):
   - célula 11: 5 ln(5 / 3,333333) = 5 ln 1,5 = 5 x 0,405465 = 2,027326;
   - célula 12: 3 ln(3 / 4,666667) = 3 ln(9 / 14) = 3 x (-0,441833) = -1,325498;
   - célula 21: 5 ln(5 / 6,666667) = 5 ln 0,75 = 5 x (-0,287682) = -1,438410;
   - célula 22: 11 ln(11 / 9,333333) = 11 ln(33 / 28) = 11 x 0,164303 = 1,807334.
4. Soma dos termos: 2,027326 - 1,325498 - 1,438410 + 1,807334 = 1,070752.
5. `g2` = 2 x 1,070752 = 2,141504. Com as casas completas dos logaritmos o resultado é 2,14150097, e o CSV traz `2.1415009712976789`. A diferença de 3e-6 vem do arredondamento a seis casas dos logaritmos na conta à mão.
6. Sinal: a = 5 >= E = 3,333333, então `+`. `p_valor` = `pchisq(2,14150097, 1, lower.tail = FALSE)` = 0,14336 (CSV: `0.1433615643398515`).

Caso de a = 0, `brisa;farol` (linha 3): a = 0, b = 8, c' = 6, d = 10, E11 = 8 x 6 / 24 = 2, E12 = 6, E21 = 4, E22 = 12. Termos: célula 11 vale 0 (0 ln 0 = 0), célula 12 = 8 ln(8 / 6) = 2,301457, célula 21 = 6 ln(6 / 4) = 2,432791, célula 22 = 10 ln(10 / 12) = -1,823216. Soma 2,911032, `g2` = 5,822063, que bate com `5.8220633206473744`. Sinal `-`, porque a = 0 < E = 2.

## Convenções que o teste Python precisa respeitar

1. **Tolerância.** Igualdade a 1e-10 em `esperado`, `g2` e `p_valor`. As contagens e o sinal são exatos. A conferência feita contra o `g2_tabela` do projeto, o `scipy.stats.power_divergence(..., lambda_="log-likelihood")` e o `scipy.stats.chi2.sf` deu diferença máxima abaixo de 1e-14 (ver o relatório do conferente).
2. **Tabela com margem nula.** Em `brisa;ébano` e `cálice;ébano` a margem da coluna "c ausente" é 0, então o esperado de duas células é 0 com observado 0. O `g2_tabela` do projeto pula essas células e dá 0. O `scipy.stats.power_divergence` dá o mesmo valor, mas emite `RuntimeWarning` (0 / 0 no esperado). O teste que usa scipy deve filtrar esse aviso ou montar o esperado só com as células de margem positiva. O `scipy.stats.chi2_contingency` levanta erro nessas duas tabelas e não serve para elas.
3. **`g2` pode dar levemente negativo?** Em teoria `g2` é maior ou igual a 0. Neste fixture os valores nulos saem exatamente 0 (ver `brisa;jangada` e as duas linhas de `ébano`), e a implementação não deve cortar um eventual valor negativo da ordem de 1e-15 sem avisar.
4. **Frequência mínima e K.** Este fixture grava todos os pares, sem filtro de `--min-freq` e sem corte dos `--top` maiores. O filtro e o corte são testados à parte sobre estes mesmos valores. A menor frequência de forma é 6, então `--min-freq 7` ou maior exclui `cálice` e `farol` como colocados, e `--min-freq 9` também exclui `brisa`, `zelo` e `ânimo` (n = 8).
5. **Foco fora da matriz.** O fixture não cobre termo ausente da matriz. O caso é de `run_extras.py` (`>>> AVISO`), não da função pura.
