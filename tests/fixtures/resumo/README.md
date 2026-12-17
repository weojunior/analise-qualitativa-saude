# Fixture do resumo extrativo por tema

Estes arquivos congelam o que um script R com laço explícito calcula para o resumo extrativo (B5-1): para cada tema, o PageRank das frases sobre a similaridade de Dice, a sobreposição com os termos do tema e o escore. Servem de referência para o teste de igualdade a 1e-10 em Python, que roda sem R. A entrada é sintética, com palavras inventadas para este fixture. Nenhum texto nem identificador de corpus real entra nesta pasta.

A definição é própria do projeto e está escrita por fórmula abaixo. A ideia (PageRank sobre similaridade entre frases, somado à sobreposição com os termos do alvo) vem do `extractive_summary.py` do labiia_lex 1.20.1, reescrita sem copiar código. O IRaMuTeQ 0.8a7 não tem resumo.

## Versões

Gerado em 15/12/2026 com R 4.4.3 (x86_64-apple-darwin20) e locale `en_US.UTF-8`. O script usa só o R base. Duas execuções seguidas dão arquivos idênticos (conferido com `shasum`, e a saída do console também tem o mesmo SHA-256).

SHA-256 dos arquivos desta geração:

| Arquivo | SHA-256 |
| --- | --- |
| `r/resumo_reference.R` | `40dc1d8591800c9ab12686d8512c27f12f7293f0ea23fd6a47e3e36ecd33c44f` |
| `frases.csv` | `6940e929f182e503892f204c6567e82d2209e1af4efa37a1fefc0685d21bd709` |
| `termos.csv` | `0b18eeb2257df6f65cfacb271df9801a41ef2eb7e741f570a4f329b278befcb3` |
| `resumo_r.csv` | `99022729ac18aa5ff1c9edef4dd0266dc56da64de4a224f4b92a6ac04b509aff` |

## Como regenerar

A partir da raiz do repositório:

```
LC_ALL=en_US.UTF-8 /usr/local/bin/Rscript r/resumo_reference.R
```

O script lê `frases.csv` e `termos.csv`, que ficam congelados como entrada, e reescreve `resumo_r.csv`. Antes de ler o fixture, ele confere um PageRank de duas iterações calculado à mão (ver abaixo) e para com erro se divergir mais de 1e-12. Termina com a linha `RESUMO_REFERENCE_OK`. A saída do console não tem data nem hora.

## Arquivos

| Arquivo | Conteúdo |
| --- | --- |
| `frases.csv` | `tema;uce_id;posicao;lemas`. Frases já tokenizadas, lemas separados por espaço, na ordem em que o pipeline as entrega (ordem da UCE no `uce_texts.csv`, depois a posição da frase). 30 frases em 3 temas (8, 10 e 12). |
| `termos.csv` | `tema;termo`. Termos de cada tema na ordem do tema (6, 5 e 4 termos). Os temas reais têm até 12. |
| `resumo_r.csv` | Todas as 30 frases pontuadas, sem o corte das `--frases` primeiras: `tema;uce_id;posicao;n_lemas;pagerank;sobreposicao;escore;ordem;termos_casados`. |

Formato do `resumo_r.csv`: separador `;`, ponto decimal, cabeçalho na primeira linha, 17 algarismos significativos (`sprintf("%.17g")`) nos valores reais, inteiros sem casas (`n_lemas`, `ordem`), `termos_casados` unidos por `, ` na ordem do `termos.csv`, LF, linhas na ordem do `frases.csv`. A coluna `ordem` é a posição da frase no tema por escore decrescente. O pipeline grava seis casas e os temas na ordem das classes, e isso não vale aqui.

A frase sem lema ativo não entra no fixture, porque o filtro vem antes da pontuação (`frases.csv` já traz só frases com pelo menos um lema). O teste dessa regra é do módulo, sobre a tokenização, e não do fixture.

## Fórmulas

Para cada tema, com n frases candidatas (as linhas do tema, na ordem do arquivo):

- `A_i`: conjunto dos lemas distintos da frase i. Lema repetido na frase conta uma vez (a frase 8 do tema 1 repete `nôrvel`, e `n_lemas` é 5).
- Dice: `S[i, j] = 2 |A_i ∩ A_j| / (|A_i| + |A_j|)` para i diferente de j. A diagonal é zero.
- Transição: `P[i, j] = S[i, j] / soma_k S[i, k]`. Se a soma da linha i é 0, a linha vira uniforme, `P[i, j] = 1/n` para todo j, inclusive j = i (convenção do 1.20.1, ver a ambiguidade no relatório).
- PageRank: `r_0 = 1/n`, `r_t[j] = (1 - 0,85)/n + 0,85 soma_i P[i, j] r_(t-1)[i]`, com 30 iterações, sem critério de parada. A soma corre em ordem crescente de i. `pagerank = r_30`. A soma dos PageRank do tema vale 1.
- `sobreposicao` = número de termos do tema presentes em `A_i` dividido pelo número de termos do tema.
- `escore` = `pagerank` + `sobreposicao`.
- `ordem`: escore decrescente, empate exato pela ordem da linha no arquivo.

Exemplo de Dice, tema 1: frases 1 e 3 (`bralho cérvio dôrim flíndo gárbal hémnia kélmo` e `bralho cérvio kélmo lúnvio`). A interseção tem 3 lemas (`bralho`, `cérvio`, `kélmo`), `|A_1|` = 7 e `|A_3|` = 4, então Dice = 2 x 3 / 11 = 0,545454.

## PageRank de duas iterações, à mão

Três frases: A = {x, y}, B = {x, y, z}, C = {w}. Dice(A, B) = 2 x 2 / (2 + 3) = 0,8. Dice(A, C) = Dice(B, C) = 0. C é a frase isolada.

1. Linhas de transição: A = (0, 1, 0), porque o único vizinho de A é B. B = (1, 0, 0). A linha de C tem soma zero e vira (1/3, 1/3, 1/3).
2. Início: r_0 = (1/3, 1/3, 1/3). Teleporte: 0,15 / 3 = 0,05.
3. Iteração 1:
   - r_1[A] = 0,05 + 0,85 x (P[B,A] r_0[B] + P[C,A] r_0[C]) = 0,05 + 0,85 x (1/3 + 1/9) = 0,05 + 0,85 x 4/9 = 3,85 / 9 = 0,427778;
   - r_1[B] = 0,427778, pela simetria entre A e B;
   - r_1[C] = 0,05 + 0,85 x P[C,C] r_0[C] = 0,05 + 0,85 / 9 = 1,3 / 9 = 0,144444.
   - Soma: 0,427778 + 0,427778 + 0,144444 = 1.
4. Iteração 2:
   - r_2[A] = 0,05 + 0,85 x (r_1[B] + r_1[C] / 3) = 0,05 + 0,85 x (3,85 / 9 + 1,3 / 27) = 0,05 + 0,85 x 12,85 / 27 = 12,2725 / 27 = 0,454537;
   - r_2[B] = 0,454537;
   - r_2[C] = 0,05 + 0,85 x r_1[C] / 3 = 0,05 + 0,85 x 1,3 / 27 = 2,455 / 27 = 0,090926.
   - Soma: 1.

O script confere estes valores a 1e-12 antes de rodar o fixture. A conta distingue a convenção da linha de soma zero: se a linha de C fosse uniforme só sobre A e B (1/2 e 1/2, diagonal zero), r_1[A] seria 0,05 + 0,85 x (1/3 + 1/6) = 0,475 e o resultado seria outro.

## Casos cobertos pela entrada

Linhas contadas dentro do tema, na ordem do `frases.csv`.

- **Frase isolada, linha de soma zero:** tema 1, linha 6 (`rúndia sálvio tárnil`, PageRank 0,020979, sobreposição 0), e tema 3, linha 12 (`kélmo mérdia`, PageRank 0,013453). Nenhum lema é compartilhado com outra frase do tema.
- **Empate exato de escore:** tema 1, linhas 3 e 4 (mesma UCE, posições 1 e 2, mesmo conjunto de lemas), escore `0.49265275367292599` nas duas, `ordem` 3 e 4. Tema 2, linhas 1 e 2 (`SIN02__uce0007` e `SIN02__uce0003`), escore `0.52402378833748209`, `ordem` 2 e 3. Nos dois casos as frases são adjacentes na ordem do arquivo, e por isso o R dá igualdade bit a bit também no PageRank (a soma do PageRank corre na mesma ordem, e o termo de uma frase sobre a outra entra no lugar do zero da diagonal).
- **Desempate pela ordem do arquivo, não pelo identificador:** no tema 2, `SIN02__uce0007` aparece antes de `SIN02__uce0003` no arquivo, o que não é a ordem alfabética do `uce_id`. O desempate certo põe `SIN02__uce0007` na ordem 2 e `SIN02__uce0003` (posição 1) na ordem 3. Quem ordenasse pelo `uce_id` trocaria as duas. O mesmo vale em geral para empate pela posição dentro da mesma UCE (tema 1).
- **Frase com todos os termos do tema:** tema 1, linha 1 (6 de 6 termos, sobreposição 1, escore 1,145862), tema 2, linha 3 (5 de 5, escore 1,104139) e tema 3, linha 11 (4 de 4, escore 1,103061). Nos três temas é a frase de `ordem` 1.
- **Frase sem nenhum termo do tema:** tema 1, linhas 2 e 6, tema 2, linhas 4, 5, 7 e 9, tema 3, linhas 4, 6 a 8, 10 e 12. A sobreposição é 0 e `termos_casados` fica vazio (campo vazio entre o último `;` e o fim da linha).
- **Termo do tema em uma única frase:** `hémnia` (tema 1) aparece só na linha 1. Sem frase que o tenha, o denominador da sobreposição continuaria sendo o total de termos do tema (6), e isso vale em todas as linhas.
- **Lema repetido na frase:** tema 1, linha 8 (`nôrvel` duas vezes), `n_lemas` 5. O Dice e o PageRank usam o conjunto, não o saco de palavras.
- **Tamanhos de tema:** 8, 10 e 12 frases, 6, 5 e 4 termos.
- **Palavras com acento (NFC):** todas as palavras trazem acento (`dôrim`, `hémnia`, `ôblix`, `rêndal` e outras), conferem UTF-8 e a igualdade de lemas e termos sem normalização adicional.

Não cobertos: tema de uma única frase (a linha de soma zero é a própria frase, n = 1, PageRank 1), tema sem termo (o script para com erro) e frase sem lema (filtrada antes).

## Convenções que o teste Python precisa respeitar

1. **Tolerância.** Igualdade a 1e-10 em `pagerank`, `sobreposicao` e `escore`. `n_lemas`, `ordem` e `termos_casados` são exatos. A conferência feita contra um cálculo independente em numpy deu diferença máxima de 1,1e-16 (ver o relatório do conferente).
2. **Ordem de soma.** Para reproduzir o empate exato de escore, a soma do PageRank precisa correr em ordem crescente de frase, sem reordenar. Um produto matricial do numpy pode dar diferença de 1 ulp entre frases irmãs, o que desfaz o empate. O teste da ordem deve ou somar em laço, ou arredondar o escore antes de desempatar, e essa escolha é do implementador. O desempate por escore exato é a regra do brief.
3. **Linha de soma zero.** A linha da frase isolada vira `1/n` em todas as colunas, inclusive a própria. Trocar por `1/(n-1)` sem a diagonal muda o PageRank em até 2,2e-3 neste fixture.
4. **Corte.** O fixture grava todas as frases. O corte das `--frases` primeiras e a coluna `posicao` do pipeline (1, 2, 3 dentro da classe) são testados à parte sobre a coluna `ordem`.
