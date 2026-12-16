# Fixture do keyness

Estes arquivos congelam o que o `quanteda.textstats::textstat_keyness` calcula sobre uma tabela de contagens por grupo (B5-3). Servem de referência para o teste de igualdade em Python, que roda sem R. A entrada é sintética, com formas fictícias inventadas para este fixture. Nenhum texto nem identificador de corpus real entra nesta pasta.

## Versões

Gerado em 15/12/2026 com R 4.4.3 (x86_64-apple-darwin20), `quanteda` 4.4 e `quanteda.textstats` 0.97.2, locale `en_US.UTF-8`. O script só usa esses dois pacotes e o R base. Duas execuções seguidas dão arquivos idênticos (conferido com `shasum`).

| Arquivo | SHA-256 |
| --- | --- |
| `r/keyness_reference.R` | `499ff64c71a71b15435af433c7c1667b1bf130cae485d23d2d3b3caa315b30f1` |
| `contagens.csv` | `8e8050097c7426303ee054b8223c93b0f29c5e1d3cd016fd6c0063dec2e4dbff` |
| `keyness_lr_default.csv` | `bdf7c863ac9953e7243367ec895dd2e3a02404526571a9ddfd0f80004c366c5b` |
| `keyness_lr_none.csv` | `55e39ea06f387f8397c38c5cba7fa184fdcde1be3704b1e1cd0e2b57640842a5` |
| `keyness_lr_yates.csv` | `bdf7c863ac9953e7243367ec895dd2e3a02404526571a9ddfd0f80004c366c5b` |
| `keyness_lr_williams.csv` | `d0ffe8dd616166247fabb5df74c6b047617e0c3af0eac773e6364d20898a47f7` |
| `keyness_chi2_default.csv` | `6c37fc32ded477486653ab06db3eaeb6257c88f032d858890a84cc5b4fec6625` |
| `keyness_chi2_none.csv` | `ac1a384835638f6fe8f6f2450b578e2b5373ecfa7599742af7958447d0dc11c3` |
| `keyness_chi2_yates.csv` | `6c37fc32ded477486653ab06db3eaeb6257c88f032d858890a84cc5b4fec6625` |
| `keyness_chi2_williams.csv` | `d3f746f767e23d4e7b800a444b0a3c2ef77f6119d4974b88ef8616c04beec7d1` |
| `keyness_margens.csv` | `f493b86c3dc510648ee8aa75140737f0cfa3f3fb0c79b8f89be4568e78656678` |
| `keyness_equivalencia_default.csv` | `1a7f044938c4ff54fc8450c0e781482ceba6ddadc2ab077e80bbc81973e35aa5` |

Os hashes de `default` e de `yates` coincidem em cada medida, o que é o achado central abaixo.

## Como regenerar

A partir da raiz do repositório:

```
LC_ALL=en_US.UTF-8 /usr/local/bin/Rscript r/keyness_reference.R
```

O script lê `contagens.csv`, que fica congelado como entrada, e reescreve os onze arquivos de saída. Termina com a linha `KEYNESS_REFERENCE_OK`. A saída padrão não leva data nem hora.

## Arquivos

| Arquivo | Conteúdo |
| --- | --- |
| `contagens.csv` | `uce_id;grupo;forma;n`. Uma linha por UCE e forma com n > 0. 24 UCEs (10 do grupo `alvo`, `SIN01__uce0000` a `SIN01__uce0009`, e 14 do grupo `referencia`, `SIN02__uce0000` a `SIN02__uce0013`) e 14 formas inventadas. 146 linhas. Ordem por UCE e, dentro da UCE, pela forma em ordem de ponto de código. |
| `keyness_<medida>_<correcao>.csv` | As oito combinações de `measure` (`lr`, `chi2`) e `correction` (`default`, `none`, `yates`, `williams`). Colunas `forma;estatistica;p_valor;p_valor_sf;n_alvo;n_referencia`. 11 linhas cada, na ordem que o `textstat_keyness` devolve. |
| `keyness_margens.csv` | Tokens de cada grupo antes e depois do corte `min_termfreq = 3`. |
| `keyness_equivalencia_default.csv` | Comparação, medida no R, do `default` com cada correção explícita da mesma medida. |

Formato: separador `;`, ponto decimal, cabeçalho na primeira linha, LF, 17 algarismos significativos (`sprintf("%.17g")`) em todo valor numérico (as contagens saem como inteiros), valor negativo zero gravado como `0`. `p_valor` é o que o pacote grava. `p_valor_sf` é a cauda superior calculada por `pchisq(abs(estatistica), 1, lower.tail = FALSE)`, incluída só para comparação.

A ordem das linhas é a do pacote com `sort = TRUE`: estatística decrescente (com sinal) e, em empate, forma em ordem de byte (`order(..., method = "radix")`, ordem de C, igual à ordem de ponto de código do `sorted` do Python). O arquivo está em NFC.

## Construção do dfm

1. Cada linha de `contagens.csv` vira uma célula (UCE x forma) de uma matriz densa, que `as.dfm` converte em `dfm`. Nenhum texto é tokenizado.
2. `dfm_group` agrupa as UCEs pelo grupo (`alvo`, `referencia`), somando as contagens.
3. `dfm_trim(min_termfreq = 3)` descarta as formas com frequência total (alvo mais referência) menor que 3. Aqui sai `ônix` (1 + 1), `quérula` (0 + 1) e `ínclito` (2 + 0). `gávea` (2 + 1) fica, porque o corte é `>= 3`.
4. `textstat_keyness(target = "alvo")` roda sobre o `dfm` já cortado.

Consequência medida: as margens da tabela 2x2 saem depois do corte. O alvo tem 103 tokens antes do corte e 100 depois, a referência 127 e 125 (`keyness_margens.csv`). A estatística de cada forma usa 100 e 125. Em `fúlgor`, o G² sem correção vale 20.31196098698674 com as margens depois do corte e 20.09889378613665 se as margens fossem as de antes (cálculo à parte). O pipeline precisa decidir a margem em que se apoia e conferir contra esta referência.

## Casos cobertos pela entrada

Todas as contagens são a (alvo) e b (referência), com tokens depois do corte tN = 100 e rN = 125 (N = 225).

| Caso | Forma | a, b |
| --- | --- | --- |
| Só no alvo | `fúlgor` | 12, 0 |
| Só na referência | `jôrmo` | 0, 10 |
| Total abaixo de 3 (cortada) | `ônix` | 1, 1 |
| Total abaixo de 3 (cortada, só na referência) | `quérula` | 0, 1 |
| Total abaixo de 3 (cortada, só no alvo) | `ínclito` | 2, 0 |
| Total igual a 3 (mantida) | `gávea` | 2, 1 |
| Empate exato de estatística | `zelo` e `ânimo` | 5, 3 nas duas |
| a igual ao esperado E | `ébano` | 4, 5 (E = 9 x 100 / 225 = 4) |
| Esperados todos maiores ou iguais a 5 (Yates desligado) | `húmbria`, `cântaro`, `dólmen`, `lúmen`, `nácar`, `fúlgor`, `ébano` | vários |

- **Empate:** `zelo` e `ânimo` têm a mesma tabela, então a mesma estatística bit a bit, nas oito combinações. O desempate por ordem de ponto de código põe `zelo` (U+007A) antes de `ânimo` (U+00E2). Em ordem de localidade `ânimo` viria antes, então o teste distingue as duas ordens.
- **a igual a E (`ébano`):** o pacote usa `a > E` estrito para o sinal, então a igualdade dá sinal negativo. No `lr`, a estatística sai `-4.5000003700816694e-07` (resíduo do epsilon, ver abaixo), no `chi2` sai exatamente `0`. O teste do implementador precisa reproduzir o sinal negativo e a ordem: `ébano` fica entre `húmbria` e `nácar`.
- **Contagem, não presença:** `húmbria` (2 por UCE do alvo), `fúlgor` (até 3 numa UCE) e outras têm n maior que 1 na mesma UCE. A unidade é a ocorrência.
- **Uso do p_valor:** nenhuma forma do fixture passa de estatística 20,3, então `p_valor` e `p_valor_sf` coincidem a 1e-15. O caso em que divergem (`1 - pchisq` contra a cauda superior) fica fora do fixture, medido à parte (ver "O p-valor").

## A que correção o `correction = "default"` equivale

Medido no R (`keyness_equivalencia_default.csv`, comparação de `identical()` sobre a estatística de cada forma):

| Medida | `default` igual a `none` | `default` igual a `yates` | `default` igual a `williams` |
| --- | --- | --- | --- |
| `lr` | não (4 formas diferentes, diferença máxima 3,83) | **sim, bit a bit (0 formas diferentes)** | não (10 formas) |
| `chi2` | não (4 formas diferentes, diferença máxima 1,78) | **sim, bit a bit (0 formas diferentes)** | não (9 formas) |

Nas duas medidas, `default` equivale a `yates`. As quatro formas que `none` e `default` separam são `zelo`, `ânimo`, `gávea` e `jôrmo`, as únicas em que a correção de Yates do pacote fica ligada. Os arquivos `keyness_<medida>_default.csv` e `keyness_<medida>_yates.csv` têm o mesmo SHA-256.

O brief previa `padrao` como "o que o `textstat_keyness` faz com `correction = "default"` para a medida escolhida". Em `quanteda.textstats` 0.97.2 isso é Yates nas duas medidas, sem diferença entre elas.

## Fórmulas (código C++ lido e reproduzido)

O R de `textstat_keyness.dfm` calcula `cpp_keyness(temp, measure, correction, threads)`, em `src/keyness.cpp`. O fonte C++ não está no pacote instalado (só o `.so`). Li o fonte público no GitHub (`quanteda/quanteda.textstats`, `src/keyness.cpp`, tag v0.97.1, idêntico no ramo principal) e o reproduzi em Python. A reprodução bate com o R instalado (0.97.2) a 0 na estatística do `lr` e a 1,8e-15 no pior caso do `chi2`, nas oito combinações, o que confirma que o 0.97.2 se comporta como o fonte lido.

Notação, para uma forma: a = frequência no alvo, b = na referência, c = tN - a, d = rN - b, N = a + b + c + d, E = (a + b)(a + c) / N, onde tN e rN são os totais de tokens de cada grupo depois do corte.

**Sinal.** +1 se a > E (estrito), -1 caso contrário (inclui a = E).

**Correção de Yates (a que o `default` aplica).** Um `delta` que vale 0,5 quando as duas condições valem e 0 caso contrário:

- |a d - b c| >= N / 2; e
- pelo menos um destes quatro esperados é menor que 5: (a + b)(a + c) / N, (a + b)(b + d) / N, (a + c)(c + d) / N, (c + d)(b + d) / N.

Não é a correção de Yates incondicional: quando os quatro esperados são pelo menos 5, ou quando |a d - b c| < N / 2, `delta` é 0 e o resultado é o da medida sem correção. O `chi2_contingency` do scipy com `correction=True` usa outro critério (desloca por min(0,5; |a - E|)) e só coincide nas formas em que o critério do pacote liga (`zelo`, `ânimo`, `gávea`, `jôrmo` neste fixture).

**Correção de Williams.** q = 1 se a b c d = 0 (qualquer célula zero). Caso contrário q = 1 + (N / (a + b) + N / (c + d) - 1)(N / (a + c) + N / (b + d) - 1) / (6 N).

**`chi2`.**
- `none`: X² = N (a d - b c)² / ((a + b)(c + d)(a + c)(b + d)), vezes o sinal. Confere com `scipy.stats.chi2_contingency(correction=False)` a 3,6e-15, em módulo, com o sinal do pacote.
- `yates` e `default`: N (|a d - b c| - N delta)² no numerador, mesmo denominador e mesmo sinal.
- `williams`: o numerador de `none` e o denominador de `none` dividido por q, ou seja, a estatística **multiplicada** por q, não dividida. Medido: a reprodução que multiplica por q bate com o R a 1,8e-15, a que divide erra por 0,35. Pela definição de Williams a estatística deveria ser dividida. É comportamento do 0.97.2 e tem de ser reproduzido como está. Como q > 1 quando nenhuma célula é zero, o valor de `williams` no `chi2` fica acima do de `none` (ver `zelo`: 1,1649 contra 1,0952).

**`lr` (G²).** Com epsilon = 1e-9, e `aa, bb, cc, dd` as células (modificadas só no Yates):

- G² = 2 (aa ln(aa / ((aa + bb)(aa + cc) / N) + epsilon) + bb ln(bb / ((aa + bb)(bb + dd) / N) + epsilon) + cc ln(cc / ((aa + cc)(cc + dd) / N) + epsilon) + dd ln(dd / ((bb + dd)(cc + dd) / N) + epsilon)), vezes o sinal.
- `none` e `williams`: aa, bb, cc, dd = a, b, c, d.
- `yates` e `default`: se a d - b c > 0, aa = a - delta, bb = b + delta, cc = c + delta, dd = d - delta. Caso contrário, os sinais dos quatro deslocamentos se invertem. O N, os esperados e o sinal final usam o `a` e o `E` originais.
- `williams`: G² (sem Yates) dividido por q (aqui divide, ao contrário do `chi2`).

**O epsilon altera o resultado.** O `+ epsilon` dentro do logaritmo soma, em cada célula com observado positivo, um termo de ordem epsilon vezes o esperado. O G² do pacote fica 4,4e-7 a 4,5e-7 acima do G² exato em todas as formas do fixture (`keyness_lr_none.csv` contra `power_divergence(lambda_="log-likelihood")` do scipy: 4,50e-7 na maioria, 4,37e-7 em `fúlgor`). Um G² sem epsilon, como o `g2_tabela` do projeto, **não** bate a 1e-10 com estas saídas. Para a igualdade a 1e-10 é preciso reproduzir o epsilon (conta acima, que dá diferença 0 contra o R), ou então comparar a 1e-6 contra o G² exato. É decisão de desenho a registrar. O mesmo epsilon explica por que `ébano` no `lr` não dá 0.

**O p-valor.** `p = 1 - pchisq(abs(estatistica), 1)`, não a cauda superior. A diferença absoluta fica abaixo de cerca de 1,1e-16, mas depois disso a conta perde dígitos: em estatística 60 o pacote dá 9,4369e-15 e a cauda superior dá 9,48574e-15, em 70 dá 1,11022e-16 contra 5,93045e-17, e a partir de 70,14 dá exatamente 0 (o último valor não zero é o de 70,13, e a cauda superior dá 3,7441e-19 em 80). Em estatística até 40, as duas formas coincidem em 6 algarismos significativos (`%.6g`). A decisão do orquestrador diz "cauda superior"; é preciso escolher entre reproduzir o pacote (`1 - cdf`) ou usar `sf`, e registrar a escolha.

## Conferência independente em Python

Script descartável em `/private/tmp/claude-501/s/775568351873/scratchpad/b53/conferir_py_x_r.py` (Python `~/Documents/labiia_lex/.venv/bin/python`, scipy 1.17.1, numpy), que relê `contagens.csv` pela biblioteca `csv`, recorta as formas com frequência menor que 3, recalcula tN e rN e reproduz as fórmulas acima. Resultado nas oito combinações, 11 formas cada:

- Estatística: diferença máxima 0 em sete combinações e 1,8e-15 em `chi2` `williams`. Contagens `n_alvo` e `n_referencia` iguais.
- Ordem das linhas igual à do R em todas as combinações.
- `p_valor` contra `1 - scipy.stats.chi2.cdf(abs(s), 1)`: diferença máxima 3,3e-16. `p_valor_sf` contra `scipy.stats.chi2.sf`: diferença máxima 3,2e-15.
- `chi2` `none` contra `chi2_contingency(correction=False)`: 3,6e-15.
- `lr` `none` contra `power_divergence(lambda_="log-likelihood")`: o G² exato difere do R por 4,4e-7 a 4,5e-7, pelo epsilon (não é erro de conta).
- `chi2` `default` contra `chi2_contingency(correction=True)`: igual nas quatro formas com Yates ligado e diferente nas demais (critério diferente do scipy).
