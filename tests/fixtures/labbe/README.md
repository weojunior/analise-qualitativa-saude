# Fixture da distância de Labbé

Tabela sintética forma x texto e a matriz de distâncias que o script oficial do IRaMuTeQ 0.8 alpha 7 (`Rscripts/distance-labbe.R`) devolve para ela. Serve de referência para `tests/test_labbe.py`, que compara o port em Python com estes valores (tolerância 1e-12). Não há texto de corpus: as formas são rótulos `f01` a `f14` e os textos são `t1` a `t4`.

Os Rscripts do IRaMuTeQ não estão no repositório. Só o resultado deles, congelado aqui, e o gerador `gerar_esperado.R` são versionados.

## Arquivos

| Arquivo | Conteúdo |
|---|---|
| `tabela.csv` | Contagens inteiras, separador `;`, primeira coluna com a forma. Totais por texto: t1 = 20, t2 = 40, t3 = 10, t4 = 40. |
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

`U` é a razão entre o total menor e o maior. "Só do maior" é a forma ausente no menor, cujo valor reescalado entra no numerador e no denominador somente se for `>= 1`. Nos pares com U = 1/2 e 1/4, as contagens foram escolhidas para que `contagem * U` dê 1,0 exato em ponto flutuante (potências de 2).

| Par (linha, coluna) | Caso de total | U | Formas e casos cobertos |
|---|---|---|---|
| t2 x t1 | N1 < N2 (20 < 40) | 1/2 | f03 comum com reescalado 0,5 (entre 0 e 1); f04 só do maior com 1,0 exato; f05 só do maior com 0,5; f08 e f09 só do menor |
| t3 x t1 | N1 > N2 (20 > 10) | 1/2 | f08 só do maior com 1,0 exato; f09 só do maior com 0,5; f03 comum; f11 só do menor |
| t4 x t1 | N1 < N2 (20 < 40) | 1/2 | f07 só do maior com 1,0 exato; f14 só do maior com 0,5; f08 e f09 só do menor |
| t3 x t2 | N1 > N2 (40 > 10) | 1/4 | f10 só do maior com 1,0 exato (4 x 1/4); f04 só do maior com 0,5; f11 só do menor |
| t4 x t2 | N1 == N2 (40 = 40) | 1 | f14 só do maior com 1,0 exato (contagem 1, U = 1); f06 e f07 só do maior acima de 1; f04, f05 e f10 só do menor (no empate o texto 2 é o maior) |
| t4 x t3 | N1 < N2 (10 < 40) | 1/4 | f06 só do maior com 1,0 exato (4 x 1/4); f07 só do maior com 0,5; f14 só do maior com 0,25; f11 só do menor |

Leitura do par: `t2 x t1` é a célula da linha t2, coluna t1, calculada por `compute.labbe(1, 2, tab)` (`mat[j, i] <- compute.labbe(i, j, tab)` com i < j). Logo N1 é o total da coluna (t1) e N2 o total da linha (t2).

## Pares em que `>1` e `>=1` divergem

Divergem os pares em que o texto 2 de `compute.labbe` é o maior e existe forma só do maior com reescalado exatamente 1,0. A diferença está no denominador: a 1.0.9 deixa de somar esse 1,0, e o numerador continua somando (a condição `deB` usa `>= 1` nas duas versões).

| Par | 0.8a7 (`>=1`) | 1.0.9 (`>1`) |
|---|---|---|
| t2 x t1 | 0,26923076923076922 | 0,27631578947368424 |
| t4 x t1 | 0,29113924050632911 | 0,30666666666666664 |
| t4 x t2 | 0,22500000000000001 | 0,22784810126582278 |
| t4 x t3 | 0,38666666666666666 | 0,40845070422535212 |

Os pares t3 x t1 (0,38461538461538464) e t3 x t2 (0,40789473684210525) são iguais nas duas versões.

## Conferência à mão

Par t2 x t1, definição do script 0.8a7. Totais N1 = 20 e N2 = 40, U = 1/2, t2 reescalado. Numerador: comuns f01 (|6 - 6| = 0), f02 (0), f03 (|3 - 0,5| = 2,5), f12 (|2 - 3| = 1) e f13 (1), total 4,5; só do menor f08 (2) e f09 (1), total 3; só do maior com reescalado `>= 1` f04 (1,0) e f10 (2), total 3. Numerador 10,5. Denominador: 20 mais os reescalados `>= 1` de t2 (6 + 4 + 1 + 2 + 3 + 3 = 19), total 39. Valor 10,5 / 39 = 0,26923076923076922, igual ao do R. Na 1.0.9 o f04 (1,0) sai do denominador (38), e 10,5 / 38 = 0,27631578947368424.

Os seis pares das duas versões também foram recalculados em Python com frações exatas (script fora do repositório) e coincidem com o R até o último algarismo.
