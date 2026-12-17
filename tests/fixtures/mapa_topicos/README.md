# Fixture do mapa entre tópicos da LDA

Estes arquivos congelam o que um script R com laço explícito calcula para o mapa entre tópicos (B5-5): distância de Jensen-Shannon entre os tópicos, coordenadas da PCoA em 2 dimensões, proporção de cada tópico e rótulo de 3 termos. Servem de referência para o teste de igualdade em Python, que roda sem R. A entrada é sintética: formas inventadas para este fixture, nenhum texto nem identificador de corpus real.

A definição é própria do projeto, escrita abaixo por fórmula. A ideia (LDAvis, Sievert e Shirley, 2014) foi vista em `analysis/lda_intertopic.py` do labiia_lex 1.20.1 e reescrita sem copiar código.

## Versões

Gerado em 15/12/2026 com R 4.4.3 (x86_64-apple-darwin20) e locale `en_US.UTF-8`. O script usa só o R base (`stats::cmdscale`, `base::eigen`). Duas execuções seguidas dão arquivos idênticos (conferido com `shasum`).

| Arquivo | SHA-256 |
| --- | --- |
| `r/mapa_topicos_reference.R` | `eb01a0d0cb9ecdc1c81529d1af99aee4b8f83b80845d478daf277dbbd9c9372c` |
| `phi.csv` | `e33ef504cb2ca34b1a7a1bd3448508f0ea6acbbfffbd33309baf40879fa33c7a` |
| `theta.csv` | `e44aa6a50230b89222e2fe5460bf618e09693365575bdeea322512a54dfb3c40` |
| `tamanhos.csv` | `49c69e06b500bdf6fd610d5683a48d4d901eefdce181ce2ca80c70e9c8598c18` |
| `mapa_topicos_r.csv` | `7117178b82f5d7dde09db43c5b24c10eb9c68ab6525f54ac8af4fb9d8d4cc7b6` |
| `distancias_r.csv` | `df6e327d030faede27924c5d1197588c5ee6817d33544ac8bfdf1615c410232d` |

## Como regenerar

A partir da raiz do repositório:

```
LC_ALL=en_US.UTF-8 /usr/local/bin/Rscript r/mapa_topicos_reference.R
```

O script lê `phi.csv`, `theta.csv` e `tamanhos.csv` (entradas congeladas) e reescreve `mapa_topicos_r.csv` e `distancias_r.csv`. Termina com a linha `MAPA_TOPICOS_REFERENCE_OK`. Se o `cmdscale` divergir da dupla centralização feita à mão em mais de 1e-9, o script para com erro.

## Arquivos

| Arquivo | Conteúdo |
| --- | --- |
| `phi.csv` | `topico;forma;peso`. 5 tópicos (1 a 5) x 12 formas = 60 linhas. Cada linha de tópico soma exatamente 1 e cada peso é múltiplo de 1/64 (exato em binário, escrito com `repr`). 21 das 60 células valem 0. |
| `theta.csv` | `doc_id;topico;peso`. 14 documentos (`SIN01__uce0000` a `SIN01__uce0007`, `SIN02__uce0000` a `SIN02__uce0005`) x 5 tópicos = 70 linhas. Cada documento soma exatamente 1, pesos múltiplos de 1/64, com zeros. |
| `tamanhos.csv` | `doc_id;n_tokens`. Tokens ativos de cada documento, inteiros, soma 175. Fica em outra ordem que a do `theta.csv`, para exigir junção por `doc_id`. |
| `mapa_topicos_r.csv` | `topico;x;y;proporcao;rotulo`, 5 linhas em ordem de tópico. |
| `distancias_r.csv` | `topico_a;topico_b;js`, os 10 pares com `topico_a < topico_b`, sem diagonal e sem a metade simétrica. |

Formato das saídas: separador `;`, ponto decimal, cabeçalho, `sprintf("%.17g")` em todo número, valor negativo zero gravado como `0`, LF, UTF-8, última linha com `\n`. As 12 formas estão em ordem de ponto de código (`ânzio`, `ébuli` e `élfio` por último).

## Regra que o Python deve seguir

1. **Entrada.** `phi` (tópico x forma) entra como está, sem renormalizar. Todo peso menor que `EPS = 1e-12` vira `EPS` (corte por baixo). Depois do corte, as linhas não são renormalizadas, então uma linha com `n` zeros soma `1 + n * EPS`.
2. **Distância.** Para os tópicos `p` e `q`, com `m = (p + q) / 2`: `js = 0,5 soma(p ln(p/m)) + 0,5 soma(q ln(q/m))`, logaritmo natural, soma sobre todas as formas, **sem tirar a raiz**. O resultado é cortado em zero por baixo (`max(0, js)`). `D` é a matriz simétrica dos `js`, com diagonal 0.
3. **Dupla centralização de D ao quadrado.** `B = -1/2 J (D * D) J`, com `D * D` elemento a elemento (cada `js` ao quadrado) e `J = I - (1/K) 1 1ᵀ`. Não é a dupla centralização de `D` e não é a de `sqrt(D)`.
4. **Autovalores e autovetores.** Decomposição simétrica de `B` (`numpy.linalg.eigh`), autovalores em ordem decrescente, os dois maiores. Cada autovetor tem norma 1. Coordenada do eixo = autovetor vezes a raiz do autovalor, e autovalor negativo vira 0 antes da raiz.
5. **Sinal.** Em cada eixo, a coordenada de maior valor absoluto fica positiva: acha-se o tópico de maior `|coordenada|` (empate: o de menor índice) e, se a coordenada dele for negativa, o eixo inteiro troca de sinal. O sinal bruto que a biblioteca devolve é descartado.
6. **Proporção.** `freq_k = soma sobre documentos de theta[d, k] * n_tokens[d]`, corte por baixo em `EPS`, e `proporcao_k = freq_k / soma(freq)`. As cinco proporções somam 1.
7. **Rótulo.** Os 3 termos de maior peso em `phi[k]`, empate de peso pela forma em ordem de ponto de código (`sorted` do Python sobre a string NFC), unidos por `", "`.

Sobre o `cmdscale`: `stats::cmdscale(D, k = 2, eig = TRUE)` recebe **D** (a matriz de `js`, não a de `js` ao quadrado) e eleva ao quadrado por dentro, depois faz a dupla centralização de `D * D`, sinal `-1/2`, e `eigen`. É a mesma conta da regra acima. O script faz as duas (`cmdscale` e a conta à mão com `diag`, `%*%` e `eigen`) e confere: diferença máxima de 5e-16 nas coordenadas e 2,2e-16 nos autovalores, depois de aplicar a regra do sinal às duas. A regra difere do `cmdscale` em um ponto: o `cmdscale` descarta, com aviso, o eixo cujo autovalor não é positivo, enquanto a regra põe 0. Neste fixture os dois primeiros autovalores são positivos e o caso não ocorre.

## Casos cobertos pela entrada

- **Dois tópicos idênticos:** os tópicos 2 e 5 têm a mesma linha de `phi`. `js(2, 5)` vale exatamente `0` (linha 8 de `distancias_r.csv`, contando o cabeçalho). Por consequência, `js(1,2) = js(1,5)`, `js(2,3) = js(3,5)` e `js(2,4) = js(4,5)`, bit a bit. Os dois tópicos têm coordenadas iguais até 1e-16 (`x` de `-0.20446551007272185` e `-0.20446551007272193`) e o mesmo rótulo.
- **Peso zero em phi, o `EPS`:** 21 células valem 0 (4, 4, 4, 5 e 4 nos tópicos 1 a 5). Há zero só de um lado (por exemplo `brônzio`: 18/64 no tópico 1, 0 no tópico 3) e zero dos dois lados (`dúnia` e `gárzia` nos tópicos 3 e 4, `m` = `EPS`). Sem o corte, `ln(0)` dá infinito. O efeito do `EPS` sobre o `js` é de 6e-11 a 1,2e-10 por par, comparado a calcular com a convenção 0 ln 0 = 0. Então um teste com tolerância 1e-10 não separa as duas convenções de forma confiável, e um com 1e-13 separa. Recomendo 1e-13 para `js` (diferença observada entre numpy e R: 1,1e-16) e 1e-10 para coordenadas, como no brief.
- **Empate de peso no rótulo:** no tópico 3, `zênite` e `ânzio` pesam 8/64 e disputam o 3.º lugar (antes vêm `lúmina` 16/64 e `jórdel` 12/64). Em ordem de ponto de código `zênite` (U+007A) vem antes de `ânzio` (U+00E2) e entra no rótulo. Em ordem de localidade seria o inverso, então o teste distingue as duas ordens.
- **Autovalor negativo:** os autovalores de `B` são 0,20400171139179227, 0,11130162787151107, cerca de 7e-18, cerca de -5e-17 e -0,022638067368680147. A JS sem raiz não é euclidiana, daí o autovalor negativo, que não entra nas duas coordenadas. Os dois primeiros ficam bem separados do terceiro.
- **Sinal:** o pivô do eixo 1 é o tópico 4 (`0,32585`, contra `0,20447` do segundo) e o do eixo 2 é o tópico 1 (`0,25488`, contra `0,20163`). O sinal bruto do `cmdscale` no eixo 1 vem negativo (`-0,32585` no tópico 4), enquanto o `numpy.linalg.eigh` o devolve positivo. A regra os junta. A regra "primeiro tópico positivo" daria resultado diferente (diferença de 0,65 nas coordenadas), e usar `D` em vez de `D * D` na centralização também (0,13).
- **Tamanhos:** `freq` = 31,5; 33,625; 41,3125; 41,375; 27,1875 (soma 175, porque cada documento soma 1). Proporção do tópico 1 à mão: 7,5 + 4,5 + 2,125 + 0 + 1,4375 + 2 + 1,75 + 0,6875 + 3,75 + 1,5625 + 1,875 + 0 + 2,625 + 1,6875 = 31,5, e 31,5 / 175 = 0,18. A coluna `proporcao` do CSV traz `0.17999999999999999`, o `double` mais próximo de 0,18. Há zeros em `theta` (por exemplo o documento `SIN01__uce0003` tem 0 no tópico 1).
- **Acentos:** as 12 formas têm acento (`brônzio`, `cáspide`, `dúnia`, `fálcio`, `gárzia`, `hímero`, `jórdel`, `lúmina`, `zênite`, `ânzio`, `ébuli`, `élfio`), em NFC.

## Caso de JS calculado à mão

Par dos tópicos 3 e 4 (linha 10 de `distancias_r.csv`). Pesos em 64avos, `m` = média. Termo da forma = `0,5 p ln(p/m) + 0,5 q ln(q/m)`.

| Forma | p (tópico 3) | q (tópico 4) | m | Termo |
| --- | --- | --- | --- | --- |
| `brônzio` | 0 | 6 | 3 | 0,032491 |
| `cáspide` | 4 | 4 | 4 | 0 |
| `dúnia` | 0 | 0 | 0 | 0 |
| `fálcio` | 0 | 2 | 1 | 0,010830 |
| `gárzia` | 0 | 0 | 0 | 0 |
| `hímero` | 6 | 0 | 3 | 0,032491 |
| `jórdel` | 12 | 0 | 6 | 0,064983 |
| `lúmina` | 16 | 0 | 8 | 0,086643 |
| `zênite` | 8 | 10 | 9 | 0,000870 |
| `ânzio` | 8 | 14 | 11 | 0,006474 |
| `ébuli` | 6 | 20 | 13 | 0,031067 |
| `élfio` | 4 | 8 | 6 | 0,005309 |

Soma: 0,271158, e o CSV traz `0.27115841041205768`. Para a forma presente em um só tópico com peso `w`, o termo é `0,5 w ln 2` (por exemplo `brônzio`: 0,5 x 6/64 x 0,693147 = 0,032491). O efeito do `EPS` nesses termos (da ordem de 1e-11) fica abaixo da precisão da conta à mão.

## Convenções que o teste Python precisa respeitar

1. **Tolerâncias.** `js` a 1e-13, coordenadas e proporção a 1e-10. O rótulo é igualdade exata de texto.
2. **Sem R.** O teste lê os CSV congelados e compara com a função pura do Python, sem chamar o R.
3. **Teste da regra do sinal à parte.** Como o `numpy.linalg.eigh` devolveu aqui o sinal já positivo no pivô, o teste do fixture sozinho não prova que a regra foi aplicada. Um teste unitário da função de sinal com a matriz de coordenadas negada fecha a lacuna.
4. **Ordem de leitura.** `phi` pode vir em qualquer ordem de linhas. As formas e os tópicos devem ser ordenados (ponto de código e ordem numérica) antes da matriz, para que a soma tenha ordem fixa.
5. **Não coberto.** K = 1 e K = 2 (ver ambiguidades no relatório do conferente), tópico com `theta` todo zero (o corte por `EPS` na proporção) e `doc_id` de `theta` ausente de `tamanhos`.
