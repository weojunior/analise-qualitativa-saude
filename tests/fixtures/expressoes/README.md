# Fixture dos candidatos a expressão multipalavra

Estes arquivos congelam o que um script R com laço explícito calcula para os candidatos a expressão multipalavra do B4-4: todos os n-gramas de 2 e de 3 tokens das sequências quebradas, com frequência, número de UCEs, `pmi`, `g2` (só em bigrama) e a marca de borda ativa. Servem de referência para os testes de igualdade a 1e-10 em Python, que rodam sem R. A entrada é sintética, com palavras comuns do português escolhidas para este fixture. Nenhum texto de corpus real entra nesta pasta.

A definição dos índices é própria do projeto (RN-25 para as margens por posição, `pmi` e `g2`) e está escrita por fórmula abaixo. Nem o IRaMuTeQ 0.8a7 nem o labiia_lex 1.20.1 trazem índice de associação para candidatos a expressão. Não há referência bibliográfica nova.

## Versões

Gerado em 15/12/2026 com R 4.4.3 (x86_64-apple-darwin20) e locale `en_US.UTF-8`. O script usa só o R base, sem pacote de colocação nem outro pacote. Duas execuções seguidas dão arquivos idênticos (conferido com `shasum`).

SHA-256 dos arquivos desta geração:

| Arquivo | SHA-256 |
| --- | --- |
| `tokens.csv` | `63de1c7241361f78e53b3b50690239127ef8544a0762cf51df57ace46ed43f32` |
| `candidatos_r.csv` | `4e03aeb7f11690a6e82a3bef21136257f9a73346843c9d3a7266ca0de6317c7e` |

## Como regenerar

A partir da raiz do repositório:

```
LC_ALL=en_US.UTF-8 /usr/local/bin/Rscript r/expressoes_reference.R
```

O script lê `tokens.csv`, que fica congelada como entrada, e reescreve `candidatos_r.csv`. Termina com a linha `EXPRESSOES_REFERENCE_OK`. O console mostra `14 UCEs, 81 tokens no total`, `n = 2: N = 58, 35 candidatos distintos` e `n = 3: N = 43, 37 candidatos distintos`.

## Arquivos

| Arquivo | Conteúdo |
| --- | --- |
| `tokens.csv` | Formas de superfície de cada UCE na ordem do texto: `uce_id;posicao;token;ativo`, posição a partir de 1, `ativo` 1 ou 0. 14 UCEs de 1 a 9 tokens, 81 tokens no total. Um mesmo token tem sempre o mesmo valor de `ativo`. |
| `candidatos_r.csv` | Um candidato por linha: `expressao;n;frequencia;n_uce;pmi;g2;borda_ativa`. 35 bigramas e 37 trigramas distintos (72 linhas, 42 com `borda_ativa` igual a 1), sem corte de frequência mínima e sem corte dos K maiores. |

Formato das saídas: separador `;`, ponto decimal, cabeçalho na primeira linha, 17 algarismos significativos (`sprintf("%.17g")`) em todo valor numérico (as contagens saem como inteiros, por exemplo `7`), o valor negativo zero gravado como `0` e `g2` vazio nos trigramas. A coluna `expressao` traz as palavras separadas por um espaço, o formato de uma linha do `--expressions`. As linhas seguem a ordem do B4-4: primeiro todos os bigramas e depois todos os trigramas, e dentro de cada tamanho frequência decrescente, `n_uce` decrescente e expressão em ordem de byte (`order(method = "radix")`, ordem de C), que coincide com a ordem de ponto de código do Python para texto em NFC. Os tokens do fixture estão em NFC. `água limpa` fica depois de `vento forte` porque o `á` (U+00E1) vem depois de todo caractere ASCII.

## Regras

**Quebra das sequências.** Dentro de cada UCE, na ordem das posições, um token sem nenhuma letra Unicode (`\p{L}`, como `123`, `2024` e `...`) ou com sublinhado (`mal_estar`, `plano_ficticio`) encerra a sequência corrente e não entra em n-grama. O `ativo` desses tokens não conta: `plano_ficticio` tem `ativo` 1 e quebra do mesmo jeito. `b12` tem letra e não quebra. A sequência não atravessa a fronteira entre UCEs. Uma sequência com menos de n tokens não gera n-grama de tamanho n.

**Contagens.** São feitas sobre todas as posições de n-grama das sequências quebradas, antes do filtro de borda. `N` é o número dessas posições (58 em bigramas, 43 em trigramas). `frequencia` é o número de ocorrências do n-grama, `n_uce` é o número de UCEs com ao menos uma ocorrência, e a margem de cada posição conta quantas vezes o token ocupa aquela posição nas posições de n-grama.

**Bigramas** (x seguido de y, a ordem importa):

- `pmi` = log2( f(xy) N / ( f(x.) f(.y) ) ).
- `g2` = 2 soma O ln(O / E) sobre a tabela 2x2, com logaritmo natural, 0 ln 0 = 0 e sem corte em zero. O11 = f(xy), O12 = f(x.) - f(xy), O21 = f(.y) - f(xy), O22 = N - O11 - O12 - O21. E de cada célula é a soma da linha vezes a soma da coluna dividida por N.

**Trigramas** (x, y, z): `pmi` = log2( f(xyz) N² / ( f(x..) f(.y.) f(..z) ) ). Não há `g2`.

**Filtro de borda.** `borda_ativa` vale 1 quando o primeiro e o último token do n-grama têm `ativo` 1, e 0 caso contrário. O token do meio de um trigrama pode ser inativo. O arquivo traz também os candidatos com `borda_ativa` 0, porque eles contam nas margens e no `N`. O filtro de frequência mínima e o corte dos K maiores (`--min-freq`, `--top`) se aplicam depois, sobre os candidatos de `borda_ativa` 1, e são testados à parte sobre estes mesmos valores.

## Casos cobertos pela entrada

Os números de linha são os de `candidatos_r.csv`, contando o cabeçalho como linha 1.

- **Token sem letra quebra a sequência:** `123` em `u03`, `2024` em `u05` e `u11`, `...` em `u11`. Os pares `ferro 123`, `123 pão`, `ferro 2024`, `2024 mesa` e `ferro mesa` (que só existiria se a quebra fosse ignorada) não aparecem no arquivo. O teste deve exigir que estejam ausentes. `u11` fica sem n-grama nenhum.
- **Token com sublinhado quebra a sequência:** `mal_estar` (`ativo` 0) em `u06` e `u11`, `plano_ficticio` (`ativo` 1) no começo de `u07`. Ausentes: `amargo mal_estar`, `mal_estar café`, `forte mal_estar`, `forte café` (o par que se formaria sem o `mal_estar`), `plano_ficticio luz`.
- **Token com letra e algarismo não quebra:** `b12` em `u08` gera `vitamina b12` (linha 36), `b12 forte` (22), `vitamina b12 forte` (72) e `b12 forte jardim` (45).
- **Trigrama com o meio inativo e as bordas ativas:** `caminho de ferro` (linha 37, f = 3, `n_uce` = 3, `borda_ativa` 1), `casa de água` (46) e `claro de água` (47). Os bigramas `caminho de` (2) e `de ferro` (3) têm f = 3 e `borda_ativa` 0, mas contam no `N` e nas margens.
- **Borda inativa:** `e o` (linha 9, f = 2, as duas pontas são palavras vazias), `a casa` (20), `em a` (25), `o rio azul` (39, f = 2, `n_uce` = 2, ponta inicial inativa).
- **N-grama repetido na mesma UCE:** `café amargo forte` aparece duas vezes em `u06`, separado por `mal_estar`. O bigrama `amargo forte` (linha 18, f = 2, `n_uce` = 1) e o trigrama `café amargo forte` (41, f = 2, `n_uce` = 1) mostram `frequencia` maior que `n_uce`. `café amargo` (5) tem f = 3 e `n_uce` = 2 (duas vezes em `u06` e uma em `u13`). `rio azul` (6) tem f = 3 e `n_uce` = 2 (uma vez em `u01` e duas em `u02`).
- **Mesmo token repetido em janelas sobrepostas:** `vento vento vento` em `u14` dá o bigrama `vento vento` duas vezes (linha 19, f = 2, `n_uce` = 1) e o trigrama `vento vento vento` uma vez (71).
- **Empate de frequência e de `n_uce`, desempate pela expressão:** oito candidatos de `borda_ativa` 1 têm f = 2 e `n_uce` = 2 (linhas 7, 10, 11, 12, 13, 15, 16 e 17), na ordem `azul claro`, `forte jardim`, `luz solar`, `mesa forte`, `noite fria`, `pão quente`, `vento forte` e `água limpa`. Entre os trigramas, `forte jardim florido` (38) vem antes de `rio azul claro` (40), ambos com f = 2 e `n_uce` = 2.
- **Empate de frequência com `n_uce` diferente:** `jardim florido` (linha 4, f = 3, `n_uce` = 3) vem antes de `café amargo` (5) e `rio azul` (6), com f = 3 e `n_uce` = 2. `café amargo` vem antes de `rio azul` pela expressão. Dos candidatos com f = 2, `amargo forte` (18) e `vento vento` (19), com `n_uce` = 1, vêm depois dos oito com `n_uce` = 2.
- **Palavra com acento:** `café`, `pão`, `água`, `silêncio` (NFC). `água limpa` (17) confere a ordem por ponto de código, depois de `vento forte`.
- **UCE curta e UCE sem n-grama:** `u09` tem 1 token (`silêncio`) e não gera n-grama, `u10` tem 2 tokens e gera só o bigrama `noite fria`, `u11` só tem tokens que quebram. O par `silêncio noite` (fim de `u09` e começo de `u10`) e o par `água noite` (fim de `u12` e começo de `u13`) só se formariam atravessando UCE e não aparecem.
- **Margem diferente para a mesma forma:** `vento` abre 4 bigramas (`vento forte` duas vezes e `vento vento` duas vezes) e `forte` fecha 7. O trigrama `forte jardim florido` tem as três margens iguais a 3.

## Seleção esperada para `--min-freq` e `--top`

Sobre os candidatos de `borda_ativa` 1, na ordem do arquivo:

- `--min-freq 2`: 13 bigramas (`jardim florido`, `café amargo`, `rio azul`, `azul claro`, `forte jardim`, `luz solar`, `mesa forte`, `noite fria`, `pão quente`, `vento forte`, `água limpa`, `amargo forte`, `vento vento`) e 4 trigramas (`caminho de ferro`, `forte jardim florido`, `rio azul claro`, `café amargo forte`). Com `--top 5`, ficam os cinco primeiros bigramas (até `forte jardim`) e os 4 trigramas.
- `--min-freq 3`: 3 bigramas (`jardim florido`, `café amargo`, `rio azul`) e 1 trigrama (`caminho de ferro`).

## Casos calculados à mão

**PMI de bigrama: `água limpa` (linha 17).** N = 58. f(xy) = 2 (`u01` e `u12`). `água` abre 2 bigramas (`água limpa` duas vezes), então f(x.) = 2. `limpa` fecha 2 bigramas (os mesmos), então f(.y) = 2. `pmi` = log2(2 x 58 / (2 x 2)) = log2 29 = 4,857981. O CSV traz `4.8579809951275719`.

**PMI de trigrama: `forte jardim florido` (linha 38).** N = 43. f(xyz) = 2 (`u07` e `u08`). `forte` abre 3 trigramas (`forte jardim florido` duas vezes e `forte vento forte`), então f(x..) = 3. `jardim` está no meio de 3 trigramas (`forte jardim florido` duas vezes e `quente jardim florido`), então f(.y.) = 3. `florido` fecha os mesmos 3, então f(..z) = 3. `pmi` = log2(2 x 43² / (3 x 3 x 3)) = log2(3698 / 27) = log2 136,963 = 7,097642. O CSV traz `7.0976420072407276`.

**G² de bigrama: `vento forte` (linha 16).** N = 58, f(xy) = 2 (`u05` e `u07`), f(x.) = 4 (`vento` abre `vento forte` duas vezes e `vento vento` duas vezes), f(.y) = 7 (`forte` fecha `mesa forte` duas vezes, `vento forte` duas vezes, `b12 forte` uma vez e `amargo forte` duas vezes).

1. Tabela observada: O11 = 2. O12 = 4 - 2 = 2. O21 = 7 - 2 = 5. O22 = 58 - 2 - 2 - 5 = 49. Somas das linhas: 4 e 54. Somas das colunas: 7 e 51.
2. Esperados: E11 = 4 x 7 / 58 = 0,482759. E12 = 4 x 51 / 58 = 3,517241. E21 = 54 x 7 / 58 = 6,517241. E22 = 54 x 51 / 58 = 47,482759.
3. Termos O ln(O / E):
   - célula 11: 2 ln(2 / 0,482759) = 2 ln 4,142857 = 2 x 1,421386 = 2,842771;
   - célula 12: 2 ln(2 / 3,517241) = 2 x (-0,564530) = -1,129060;
   - célula 21: 5 ln(5 / 6,517241) = 5 x (-0,265013) = -1,325066;
   - célula 22: 49 ln(49 / 47,482759) = 49 x 0,031454 = 1,541228.
4. Soma dos termos: 2,842771 - 1,129060 - 1,325066 + 1,541228 = 1,929873.
5. `g2` = 2 x 1,929873 = 3,859746.

O script grava `3.8597464644902408` na coluna `g2` dessa linha, que bate com o cálculo à mão até a sexta casa. O mesmo bigrama dá `pmi` = log2(2 x 58 / (4 x 7)) = log2 4,142857 = 2,050626, e o CSV traz `2.0506260730699681`.

## Convenções que o teste Python precisa respeitar

1. **Entrada.** O teste monta, para cada UCE, as sequências quebradas de pares `(token, ativo)` a partir de `tokens.csv` (ordenando por `posicao`) e passa à função pura do módulo. Quebra: token sem nenhuma letra (`any(c.isalpha() ...)` é equivalente a `\p{L}` neste fixture) ou com `_`.
2. **Ordem das operações.** `pmi` de bigramas é `log2(f_xy * N / (f_x * f_y))` e de trigramas é `log2(f_xyz * N * N / (f_x * f_y * f_z))`, com produtos antes da divisão. Com tolerância de 1e-10 a ordem não pesa nos valores deste fixture (a maior diferença entre o R e o `associar_ngramas` é da ordem de 1e-15).
3. **`n_uce` e `borda_ativa` não saem do `associar_ngramas`.** A função existente recebe só os tokens e devolve frequência, margens, `pmi` e `g2`. O `n_uce` e a borda são calculados à parte pela função nova.
4. **`g2` pode dar levemente negativo?** Em teoria `g2` é maior ou igual a 0. Neste fixture todos os valores saem positivos. Numa tabela quase independente o ponto flutuante pode dar um valor negativo da ordem de 1e-15, e a implementação não deve cortá-lo sem avisar.
5. **Sem `NaN` nem infinito.** Todo f(x.) e f(.y) vale pelo menos a frequência do n-grama, então nenhum denominador do `pmi` é zero. As margens da tabela do `g2` também são positivas.
6. **Ausências.** O teste deve exigir que os pares listados nos casos de quebra e de fronteira entre UCEs não estejam no resultado.
