# Fixture da distância de Labbé

Tabela sintética forma x texto e a matriz de distâncias que o script oficial do IRaMuTeQ 0.8 alpha 7 (`Rscripts/distance-labbe.R`) devolve para ela. Serve de referência para `tests/test_labbe.py`, que compara o port em Python com estes valores (tolerância 1e-12). Não há texto de corpus: as formas são rótulos `f01` a `f18` e os textos são `t1` a `t7`.

Os Rscripts do IRaMuTeQ não estão no repositório. Só o resultado deles, congelado aqui, e o gerador `gerar_esperado.R` são versionados.

## Arquivos

| Arquivo | Conteúdo |
|---|---|
| `tabela.csv` | Contagens inteiras, separador `;`, primeira coluna com a forma. Totais por texto: t1 = 20, t2 = 40, t3 = 10, t4 = 40, t5 = 98, t6 = 2, t7 = 98. Os textos t5 a t7 e as formas f15 a f18 só têm contagem nos textos t5 a t7, para não mudar nenhum par entre t1 e t4. |
| `gerar_esperado.R` | Gerador. Recebe a pasta dos Rscripts, faz `source` do `distance-labbe.R` dela e grava a matriz. |
| `esperado_oficial.csv` | Saída do script 0.8a7 (`>=1` na linha 32). Fonte da verdade do teste. |
| `esperado_1.0.9.csv` | Saída do script da versão 1.0.9 (`>1` na linha 32), só para mostrar onde as duas divergem. |

Formato das matrizes: separador `;`, ponto decimal, 17 algarismos significativos (`%.17g`), `NA` como `NA`. Como `dist.labbe` devolve só o triângulo inferior, a diagonal e o triângulo superior são `NA`. A primeira coluna do cabeçalho chama-se `texto`.

## Como regenerar

Do diretório raiz do repositório, com `ORIGEM` apontando para a pasta `Rscripts` do IRaMuTeQ 0.8a7 extraído do tarball oficial:

```
LC_ALL=en_US.UTF-8 Rscript tests/fixtures/labbe/gerar_esperado.R "$ORIGEM" tests/fixtures/labbe/tabela.csv tests/fixtures/labbe/esperado_oficial.csv
```

Para o `esperado_1.0.9.csv`, o mesmo comando com a pasta `Rscripts` da 1.0.9 (em `~/Documents/labiia_lex/extracted/internal/Rscripts`) e o arquivo de saída correspondente.

## Proveniência

- R: `Rscript (R) version 4.4.3 (2025-02-28)`.
- Tarball oficial do IRaMuTeQ 0.8 alpha 7: SHA-1 `478b1cca6e94da5c67cd51ba19573765b0c703a0` (valor do brief B0-3, não reconferido na geração deste fixture, que usou a cópia já extraída).
- `distance-labbe.R` da 0.8a7: SHA-256 `3a324cc42ed7cbfecf208e3f32435e64b3adbf96c8f32bca0ed65d3286fc8b71` (conferido).
- `distance-labbe.R` da 1.0.9: SHA-256 `c465e68cfc62a004bbf97cc7ee2ca1603ced6c7a22d8699f2923e47a36297607` (conferido; o arquivo tem fim de linha CRLF).
- Diferenças entre os dois scripts, ignorando o fim de linha: a linha 2 (ano do copyright) e a linha 32. Na linha 32 a 1.0.9 usa `col.plusgrand>1` no lugar de `col.plusgrand>=1`. Essa linha está só no ramo `else` de `compute.labbe` (texto 2 maior, incluindo empate). O ramo `if` (texto 1 maior, linha 25) mantém `>=1` nas duas versões, então os pares em que o texto 1 é o maior não divergem.

## Mapa de pares e casos

`U` é a razão entre o total menor e o maior. "Só do maior" é a forma ausente no menor, cujo valor reescalado entra no numerador e no denominador somente se for `>= 1`. Nos pares entre t1 e t4, U vale 1/2, 1/4 ou 1, e as contagens foram escolhidas para que `contagem * U` dê 1,0 exato em ponto flutuante (potências de 2). Nos pares t6 x t5 e t7 x t6 (U = 2/98), `49 * U` não é exato: dá 0,9999999999999999 em double, abaixo de 1, enquanto `49 * 2 / 98` dá 1,0. Por isso o R não conta esse valor como `>= 1`, e uma implementação que troque a ordem das operações diverge.

| Par (linha, coluna) | Caso de total | U | Formas e casos cobertos |
|---|---|---|---|
| t2 x t1 | N1 < N2 (20 < 40) | 1/2 | f03 comum com reescalado 0,5 (entre 0 e 1); f04 só do maior com 1,0 exato; f05 só do maior com 0,5; f08 e f09 só do menor |
| t3 x t1 | N1 > N2 (20 > 10) | 1/2 | f08 só do maior com 1,0 exato; f09 só do maior com 0,5; f03 comum; f11 só do menor |
| t4 x t1 | N1 < N2 (20 < 40) | 1/2 | f07 só do maior com 1,0 exato; f14 só do maior com 0,5; f08 e f09 só do menor |
| t3 x t2 | N1 > N2 (40 > 10) | 1/4 | f10 só do maior com 1,0 exato (4 x 1/4); f04 só do maior com 0,5; f11 só do menor |
| t4 x t2 | N1 == N2 (40 = 40) | 1 | f14 só do maior com 1,0 exato (contagem 1, U = 1); f06 e f07 só do maior acima de 1; f04, f05 e f10 só do menor (no empate o texto 2 é o maior) |
| t4 x t3 | N1 < N2 (10 < 40) | 1/4 | f06 só do maior com 1,0 exato (4 x 1/4); f07 só do maior com 0,5; f14 só do maior com 0,25; f11 só do menor |
| t6 x t5 | N1 > N2 (98 > 2), ramo `if` | 2/98 | f15 só do maior com `49 * U` = 0,9999999999999999 (fica fora do numerador e do denominador); f16 comum com 0,6122...; f17 só do maior com 0,3878...; f18 só do menor |
| t7 x t6 | N1 < N2 (2 < 98), ramo `else` | 2/98 | f15 só do maior com 0,9999999999999999 (fora do numerador e do denominador nas duas versões); f16 comum com 0,8163...; f18 comum com 0,1837... |
| t7 x t5 | N1 == N2 (98 = 98) | 1 | f15 comum igual (distância 0); f16 comum; f17 só do menor; f18 só do maior acima de 1 |
| t5, t6 e t7 x t1 a t4 (12 pares) | N1 > N2 ou N1 < N2 | varia | Sem forma em comum: valor 1 nas duas versões. Entram porque a matriz é completa, não acrescentam caso novo |

Leitura do par: `t2 x t1` é a célula da linha t2, coluna t1, calculada por `compute.labbe(1, 2, tab)` (`mat[j, i] <- compute.labbe(i, j, tab)` com i < j). Logo N1 é o total da coluna (t1) e N2 o total da linha (t2).

## Pares em que `>1` e `>=1` divergem

Divergem os pares em que o texto 2 de `compute.labbe` é o maior (inclusive no empate) e alguma forma desse texto, comum ou só do maior, tem valor reescalado exatamente 1,0. A diferença está só no denominador: a 1.0.9 deixa de somar esse 1,0 a `cs.plus.grand`, que soma todas as formas do maior, comuns inclusive. O numerador não muda, porque a forma comum entra pela condição `commun` e a só do maior pela condição `deB` (`>= 1` nas duas versões).

| Par | 0.8a7 (`>=1`) | 1.0.9 (`>1`) |
|---|---|---|
| t2 x t1 | 0,26923076923076922 | 0,27631578947368424 |
| t4 x t1 | 0,29113924050632911 | 0,30666666666666664 |
| t4 x t2 | 0,22500000000000001 | 0,22784810126582278 |
| t4 x t3 | 0,38666666666666666 | 0,40845070422535212 |

Os pares t3 x t1 (0,38461538461538464) e t3 x t2 (0,40789473684210525) são iguais nas duas versões, assim como todos os pares com t5, t6 e t7, porque nenhum valor reescalado cai em 1,0 exato nesses pares (o `0,9999999999999999` fica abaixo de 1 nas duas versões).

O par t4 x t1 mostra que o efeito vale para forma comum. O t4 reescalado (U = 1/2) tem f03 = 1,0 (comum, pois o t1 tem 3) e f07 = 1,0 (só do maior). A 1.0.9 tira os dois do denominador, que passa de 39,5 para 37,5. Tirar só o f07 daria 38,5.

## Conferência à mão

Par t2 x t1, definição do script 0.8a7. Totais N1 = 20 e N2 = 40, U = 1/2, t2 reescalado. Numerador: comuns f01 (|6 - 6| = 0), f02 (0), f03 (|3 - 0,5| = 2,5), f12 (|2 - 3| = 1) e f13 (1), total 4,5; só do menor f08 (2) e f09 (1), total 3; só do maior com reescalado `>= 1` f04 (1,0) e f10 (2), total 3. Numerador 10,5. Denominador: 20 mais os reescalados `>= 1` de t2 (6 + 4 + 1 + 2 + 3 + 3 = 19), total 39. Valor 10,5 / 39 = 0,26923076923076922, igual ao do R. Na 1.0.9 o f04 (1,0) sai do denominador (38), e 10,5 / 38 = 0,27631578947368424.

Os seis pares das duas versões também foram recalculados em Python com frações exatas (script fora do repositório) e coincidem com o R até o último algarismo.

Par t4 x t1, 1.0.9 contra 0.8a7. U = 20/40 = 1/2, t4 reescalado: f01 5, f02 4, f03 1, f06 2, f07 1, f12 3,5, f13 3, f14 0,5. Numerador igual nas duas versões: comuns f01 (|6 - 5| = 1), f02 (0), f03 (|3 - 1| = 2), f12 (1,5) e f13 (1), total 5,5; só do menor f08 (2) e f09 (1), total 3; só do maior com reescalado `>= 1` f06 (2) e f07 (1), total 3 (o f14 com 0,5 fica fora). Numerador 11,5. Denominador 0.8a7: 20 mais os reescalados `>= 1` de t4 (5 + 4 + 1 + 2 + 1 + 3,5 + 3 = 19,5), total 39,5, e 11,5 / 39,5 = 0,29113924050632911. Denominador 1.0.9: f03 e f07 (1,0 cada) saem, 20 + 17,5 = 37,5, e 11,5 / 37,5 = 0,30666666666666664.

Par t6 x t5 (reescala fora de potência de 2). N1 = 98 e N2 = 2, U = 2/98, t5 reescalado: f15 = 49 * U = 0,9999999999999999, f16 = 0,6122..., f17 = 0,3877.... Nenhum valor chega a 1, então `cs.plus.grand` = 0 e o denominador é 2. Numerador: comum f16 (|1 - 0,6122...| = 0,3877...) e só do menor f18 (1), o f15 não entra como só do maior porque 0,9999999999999999 < 1. Valor 1,3877.../2 = 0,69387755102040827 (34/49). Com a conta exata (49 * 2 / 98 = 1), o f15 entraria no numerador e no denominador e o valor seria 0,7959..., que difere do R.

Todos os pares dos arquivos de esperado também foram recalculados em Python com a ordem das operações do R (ponto flutuante) e coincidem bit a bit. Com frações exatas, só os pares t6 x t5 e t7 x t6 diferem do R (o 1,0 exato do f15), como esperado.
