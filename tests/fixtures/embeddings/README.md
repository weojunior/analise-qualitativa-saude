# Fixture do k-means dos tópicos por embeddings

Estes arquivos congelam o que `stats::kmeans(..., algorithm = "Lloyd")` do R calcula, a partir de centros iniciais fixados, sobre vetores sintéticos de dimensão 8 (B6-1, decisão D2). Servem de referência para o teste Python que roda sem R: `sklearn.cluster.KMeans` com os mesmos centros iniciais deve dar a mesma partição e os mesmos centroides a 1e-10. A entrada é inventada para este fixture. Nenhum texto, modelo ou dado de corpus entra nesta pasta, e nenhum modelo foi baixado para gerá-la.

## Versões

Gerado em 17/12/2026 com R 4.4.3 (x86_64-apple-darwin20) e locale `en_US.UTF-8`. O script usa só o R base. Duas execuções seguidas dão arquivos idênticos (conferido com `shasum`). A conferência em Python usou scikit-learn 1.9.0, numpy 2.4.6 e Python 3.12 do `~/Documents/labiia_lex/.venv`.

SHA-256 dos arquivos desta geração:

| Arquivo | SHA-256 |
| --- | --- |
| `r/embeddings_kmeans_reference.R` | `45ac7bc8973da4549655ab6be0139dafb85fd0df86d80b3d5335d90e2315f72c` |
| `vetores.csv` | `875d3584b6f9962c7f55b74469410e1bcf3f16efdb537f485782b26dee6787b9` |
| `centros_iniciais.csv` | `cf33fc37b88ca184ec3592583120a0c49b51d3d450312f70d41521df962ac893` |
| `kmeans_r_particao.csv` | `51a5980ff41d255a246c8b08336a7cd52afeac93af7295b6cbdb48166187db0c` |
| `kmeans_r_centroides.csv` | `7269053c1cf33b32f9da8d2cd1a010b92756a16aa5ce12b32d2b1f131c0b78b5` |
| `kmeans_r_resumo.csv` | `29f98ec15e06e287f24b60c801480c77f632b94960a2bff438db22465a6c97ad` |

## Como regenerar

A partir da raiz do repositório:

```
LC_ALL=en_US.UTF-8 /usr/local/bin/Rscript r/embeddings_kmeans_reference.R
```

O argumento final opcional é a pasta do fixture. O script lê `vetores.csv` e `centros_iniciais.csv`, que ficam congelados como entrada, e reescreve os três `kmeans_r_*.csv`. Termina com a linha `EMBEDDINGS_KMEANS_REFERENCE_OK`. Interrompe com erro se um vetor não tiver norma 1 (tolerância 1e-8), se o k-means não convergir em 100 iterações ou se algum grupo ficar vazio.

## Regra de numeração

O grupo `g` do R é o grupo que partiu do centro inicial da linha `g` de `centros_iniciais.csv`. Nada é renumerado depois. No Python, o rótulo `g - 1` de `KMeans(n_clusters=4, init=centros, n_init=1, algorithm="lloyd", max_iter=100, tol=0)` corresponde ao grupo `g` do R. O teste compara a partição com os rótulos exatos, sem permutação, e os centroides linha a linha na mesma ordem.

Chamada em Python, com `centros` lida de `centros_iniciais.csv` (colunas `d1` a `d8`, sem a coluna `grupo`):

```
KMeans(n_clusters=4, init=centros, n_init=1, algorithm="lloyd", max_iter=100, tol=0).fit(vetores)
```

## Arquivos

| Arquivo | Conteúdo |
| --- | --- |
| `vetores.csv` | `id;d1;...;d8`, 32 vetores (`v01` a `v32`), 10 casas decimais, separador `;`, ponto decimal, LF. Já normalizados em L2 (desvio máximo da norma 5,7e-11, efeito do arredondamento). |
| `centros_iniciais.csv` | `grupo;d1;...;d8`, K = 4 centros iniciais, `grupo` de 1 a 4, mesmo formato numérico. |
| `kmeans_r_particao.csv` | `id;grupo`, uma linha por vetor, na ordem de `vetores.csv`. |
| `kmeans_r_centroides.csv` | `grupo;d1;...;d8`, 4 linhas, 17 algarismos significativos. |
| `kmeans_r_resumo.csv` | `iteracoes;tot_withinss;totss;betweenss`, uma linha, 17 algarismos significativos para os reais. |

Formato dos `kmeans_r_*.csv`: separador `;`, ponto decimal, cabeçalho na primeira linha, LF, `sprintf("%.17g")` em todo valor real, valor negativo zero gravado como `0`.

## Como a entrada foi construída

- Quatro grupos nominais, em direções distintas de um espaço de dimensão 8: 8, 8, 8 e 7 vetores, cada um a partir de uma direção base mais ruído gaussiano de desvio 0,09 por coordenada, depois normalizado. Os grupos A e B têm direções próximas (as duas usam as coordenadas d1 e d2), para haver fronteira, e os grupos C e D ficam longe de todos. Os nomes A a D estão definidos mais abaixo.
- Um 32º vetor ambíguo, `v26`, é 0,56 da direção base do grupo nominal A mais 0,44 da do grupo nominal B, com ruído de desvio 0,01, normalizado. Está perto da fronteira entre os dois grupos: no ajuste final, o quadrado da distância ao centroide do seu grupo é 0,140 e ao do grupo vizinho é 0,213 (razão 0,66). Com mistura 0,52 e 0,48 o ponto ficava tão perto da fronteira que o ótimo global (`n_init=10`) o punha no outro grupo, diferente da partição obtida dos centros fixados (Rand ajustado 0,908). Por isso a mistura é 0,56.
- As linhas foram embaralhadas com `numpy.random.default_rng(7)`, para o arquivo não vir ordenado por grupo. A numeração dos grupos do R não segue a ordem de aparição nem a numeração nominal.
- Os vetores vêm de `numpy.random.default_rng(20261217)` e foram arredondados a 10 casas.

## Centros iniciais, escolhidos de propósito

Cada centro é `L2(v_i + 0,7 * v_j)`, isto é, o vetor `v_i` de um grupo nominal puxado para um vetor `v_j` de outro grupo e renormalizado, e depois arredondado a 10 casas. A ordem dos centros não segue a numeração dos grupos nominais. O objetivo é fazer o Lloyd andar mais de duas iterações (a partir de pontos do próprio grupo ele converge em 2).

| Centro (grupo do R) | `v_i` | `v_j` | Grupo nominal de `v_i` |
| --- | --- | --- | --- |
| 1 | `v27` | `v15` | D |
| 2 | `v32` | `v05` | B |
| 3 | `v26` (o ambíguo) | `v16` | A |
| 4 | `v11` | `v29` | C |

Grupos nominais: A = `v04 v10 v15 v19 v20 v22 v25 v26 v28`, B = `v01 v02 v08 v12 v18 v21 v31 v32`, C = `v03 v09 v11 v13 v14 v23 v24 v30`, D = `v05 v06 v07 v16 v17 v27 v29`.

## Resultado

3 iterações, `tot.withinss` 1,4746515620380145, `totss` 21,130814539362866, tamanhos 7, 8, 9, 8 (grupos 1 a 4 do R). A correspondência é: grupo 1 do R = D, 2 = B, 3 = A (inclui `v26`), 4 = C. Nenhum grupo vazio.

## Conferência Python x R

Script descartável fora do repositório. `KMeans(n_clusters=4, init=centros, n_init=1, algorithm="lloyd", max_iter=100, tol=0)`: partição com rótulos idênticos (Rand ajustado 1), centroides com diferença máxima 1,2e-16, `inertia_` igual a `tot_withinss` (diferença 0), 3 iterações nos dois. Um Lloyd escrito à mão em numpy dá o mesmo (centroides 1,1e-16). Com `tol` padrão (1e-4) também dá o mesmo resultado neste fixture, porque o critério de parada é a partição estabilizar.

Com `KMeans(n_clusters=4, n_init=10, random_state=42, algorithm="lloyd")`, sem centros dados (o que o pacote usa em produção), a partição é a mesma a menos da numeração (Rand ajustado 1; sementes 0 a 299, todas Rand ajustado 1) e os centroides casados por distância diferem por 1,2e-16. Com `n_init=1` e semente variável, 88 de 200 sementes caem em ótimo local pior (Rand ajustado menor que 1), o que justifica `n_init=10`.

Os testes de produção devem comparar com o Rand ajustado (invariante à numeração), não com os rótulos.
