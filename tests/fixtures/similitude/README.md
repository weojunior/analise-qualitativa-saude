# Fixture dos índices de associação e do edge betweenness da similitude

Estes arquivos congelam o que o R calcula para os índices de associação entre formas que o IRaMuTeQ 0.8a7 oferece na análise de similitude. Servem de referência para os testes de igualdade dos índices em Python (B3-1), que rodam sem R. As três matrizes de entrada são sintéticas e inventadas para este fixture, com formas fictícias. Nenhum texto de corpus real entra nesta pasta.

## Versões

Gerado em 15/12/2026 sobre a base 37f494c da branch `bloco/3-similitude`, com R 4.4.3 (x86_64-apple-darwin20), `proxy` 0.4.27 (conferidos com `packageVersion`) e locale `en_US.UTF-8`. O `binom.sim` vem do `Rscripts/simi.R` do IRaMuTeQ 0.8a7 (SHA-256 do arquivo `83b700b4f4a8f8c3fd8381910d5f3bb59d2f357e5d20e2e4a16cb5987ccb5ace`), de Pierre Ratinaud, GPL. O script de referência reproduz só `make.a`, `make.bin` e `binom.sim`, com o crédito no comentário. A `grande_dtm.csv` e os arquivos `*_binomial_z.csv` entraram no mesmo dia, depois da revisão 1 do B3-1, sem mudar nenhum arquivo anterior (conferido com `shasum`).

## Como regenerar

A partir da raiz do repositório:

```
LC_ALL=en_US.UTF-8 /usr/local/bin/Rscript r/simi_indices_reference.R
```

O script lê os três `*_dtm.csv` desta pasta e reescreve todos os outros `*.csv`. Duas execuções seguidas dão arquivos idênticos (conferido com `shasum`). Os `*_dtm.csv` não são regenerados: ficam congelados como entrada. Nenhum pacote além de `proxy` é necessário.

## Arquivos

| Arquivo | Conteúdo |
| --- | --- |
| `pequena_dtm.csv` | Matriz binária 30 UCEs x 10 formas. Separador `;`, primeira coluna `uce_id`. |
| `saturacao_dtm.csv` | Matriz binária 200 UCEs x 6 formas, feita para saturar o binomial em 1,0. |
| `grande_dtm.csv` | Matriz binária 5000 UCEs x 6 formas, feita para levar a cauda do binomial abaixo do menor número representável. Regra de construção abaixo. |
| `<matriz>_<indice>.csv` | Matriz forma x forma de um índice, para cada uma das três matrizes. 29 arquivos por matriz (25 índices do proxy, `binomial`, `binomial_log`, `binomial_z` e `cooccurrence`), listados abaixo. |

Formato de cada matriz de saída: separador `;`, ponto decimal, cabeçalho `forma;<formas>`, 17 algarismos significativos (`sprintf("%.17g")`), `NA` escrito como `NA`, `NaN` como `NaN`, `Inf` como `Inf` e `-Inf` como `-Inf`. O valor negativo zero sai como `0`. Os valores são crus: o tratamento do IRaMuTeQ (NA e NaN viram 0, Inf vira máximo mais 1, -Inf vira 0) não está aplicado, e é o teste Python que deve aplicá-lo e conferir.

### Casos cobertos pela `pequena_dtm.csv`

- **Coocorrência zero:** `balu` e `cora` (UCEs disjuntas), e também `balu` e `kupa`, `cora` e `jeno`, `filo` e `jeno`, entre outros.
- **Forma em todas as UCEs:** `moto` (30 de 30), o que dá d = 0 e c = 0 com qualquer outra forma. Gera `NaN` em Phi, Yule, Yule2, Tschuprow e Cramer, e `NaN` e `-Inf` em Stiles.
- **Forma em uma UCE só:** `jeno` (uce07).
- **Nenhum par satura o binomial** nesta matriz (n = 30 é pequeno demais). Por isso existe a segunda matriz.

### Caso da `saturacao_dtm.csv`

`pico` e `pica` são idênticas e estão em 60 das 200 UCEs (a = 60, b = c = 0). O `binom.sim` do par dá exatamente 1 em ponto flutuante, porque a cauda superior vale cerca de e elevado a -38 (3e-17), menor que a metade do epsilon de máquina. O `binomial_log` do mesmo par vale 38,04119769652273 e não satura. É o único par saturado (1 de 15). Gera também `Inf` em Kulczynski1 e Mountford (denominador b + c = 0) e `-Inf` em Stiles.

### Caso da `grande_dtm.csv`

Construída por regra fixa, sem sorteio, para as UCEs i de 1 a 5000: `alfa` e `alfe` em i de 1 a 1000, `beta` e `bete` em i de 1001 a 1500, `gama` em i múltiplo de 7 (714 UCEs) e `dido` em i múltiplo de 3 e maior que 2500 (833 UCEs). O par `alfa` x `alfe` (a = 1000) tem cauda superior de cerca de e elevado a -884, abaixo do menor subnormal (cerca de e elevado a -745), e o par `beta` x `bete` (a = 500) cerca de e elevado a -726, na faixa subnormal. O `binom.sim` dá 1 nos dois. O `binomial_log` do R vale 884,23094511864576 e 726,27537964310307, e o Python precisa calcular a cauda em escala log para chegar a esses valores.

## Índices: nomes e arquivos

O `proxy` 0.4.27 aceitou todos os nomes da lista oficial do IRaMuTeQ (`functions.py:47`) com a grafia exata do IRaMuTeQ. Nenhum precisou de renomeação. O índice 1 do IRaMuTeQ, "pourcentage de cooccurrence", é calculado como `method = 'Russel'`, então o arquivo `russel` serve para os dois nomes Python (`prcooc` e `russel`).

| Nome no proxy | Sufixo do arquivo | Observação |
| --- | --- | --- |
| `Russel` | `russel` | também é o `prcooc` |
| `Jaccard` | `jaccard` | pelo `proxy`, não o `sparse.jaccard` do IRaMuTeQ |
| `Kulczynski1` | `kulczynski1` | |
| `Kulczynski2` | `kulczynski2` | |
| `Mountford` | `mountford` | |
| `Fager` | `fager` | |
| `simple matching` | `simple_matching` | |
| `Hamman` | `hamman` | |
| `Faith` | `faith` | |
| `Tanimoto` | `tanimoto` | |
| `Dice` | `dice` | |
| `Phi` | `phi` | |
| `Stiles` | `stiles` | o proxy avisa "NaNs produced" na `pequena` |
| `Michael` | `michael` | |
| `Mozley` | `mozley` | |
| `Yule` | `yule` | |
| `Yule2` | `yule2` | |
| `Ochiai` | `ochiai` | igual ao `cosine` atual do pipeline |
| `Simpson` | `simpson` | |
| `Braun-Blanquet` | `braun_blanquet` | |
| `Chi-squared` | `chi_squared` | |
| `Phi-squared` | `phi_squared` | |
| `Tschuprow` | `tschuprow` | |
| `Cramer` | `cramer` | |
| `Pearson` | `pearson` | |
| (`binom.sim` do `simi.R`) | `binomial` | só o triângulo inferior, ver abaixo |
| (`-pbinom(..., log.p = TRUE)`) | `binomial_log` | só o triângulo inferior, ver abaixo |
| (`(a - E) / sqrt(Var)`) | `binomial_z` | matriz cheia, fórmula independente, ver abaixo |
| (`make.a`) | `cooccurrence` | `t(x) %*% x`, só como insumo de conferência |

Fica de fora o `sparse.jaccard` do IRaMuTeQ. O `binomial_z` não existe no IRaMuTeQ (vem do labiia_lex 1.20.1). A referência dele é a fórmula escrita de novo em R no script, independente do código Python.

## Convenções que o teste Python precisa respeitar

1. **Chamada do proxy.** Como no IRaMuTeQ: `simil(dm, method = M, diag = TRUE, upper = TRUE, by_rows = FALSE)`, convertido com `as.matrix()`. A matriz sai simétrica.
2. **Diagonal.** O `as.matrix.simil` do proxy 0.4.27 grava `NA` na diagonal (argumento `diag = NA`). O proxy não calcula a auto-similaridade. Todos os arquivos dos 25 índices do proxy trazem `NA` na diagonal. O IRaMuTeQ troca esse `NA` por 0 depois.
3. **Tabela 2x2.** O `proxy` usa n = `nrow(dm)` (número de UCEs) para o d da tabela, que é o correto. O `make.d` do `simi.R` usa `ncol` (o próprio autor marca a dúvida com `???`) e não é usado em nenhum índice deste fixture. A implementação Python deve usar n = número de UCEs.
4. **Binomial e binomial_log.** Só o triângulo inferior (linha j maior que a coluna i) é preenchido, como no `binom.sim` oficial. A diagonal e o triângulo superior valem 0. O `binomial` é `binom.test(a - 1, n, p, "less")$p.value` com p = (cs_i / n) (cs_j / n), e vale 0 quando a = 0. O `binomial_log` é `-pbinom(a - 1, n, p, lower.tail = FALSE, log.p = TRUE)`, também 0 quando a = 0.
5. **Valores especiais.** `NaN` aparece onde há 0/0, `Inf` e `-Inf` onde só o denominador é zero ou o argumento do logaritmo é negativo. Nos arquivos de índice, o teste deve distinguir o `NA` da diagonal dos `NaN` e infinitos fora da diagonal. O trecho do IRaMuTeQ (`PrintRScript.py`) troca `NA` e `NaN` por 0. Troca `Inf` pelo máximo da matriz mais 1 (ou por 0 se esse máximo não for positivo). Troca `-Inf` por 0, ou pelo mínimo menos 1 se a variável `maxmat` for negativa. Particularidade observada no código: o ramo de `-Inf` lê `maxmat`, que só é criada no ramo de `Inf`. Numa réplica desse trecho dentro de uma função, o `Stiles` da `pequena_dtm.csv` (tem `-Inf` e não tem `Inf`) para com "object 'maxmat' not found". Não foi verificado se o IRaMuTeQ real escapa do erro por haver `maxmat` no ambiente global. O comportamento a reproduzir nesse caso é decisão do implementador e do Wilson. Decisão tomada no B3-1 (commit 90c74d3): o -Inf vai sempre a 0, que é o resultado do oficial quando ele roda (com `Inf`, `maxmat` nunca é negativo), e também quando não há `Inf`.
6. **binomial_z.** `(a - E) / sqrt(Var)`, com E = n p, Var = E (1 - p) e p = (cs_i / n) (cs_j / n). Vale 0 quando Var = 0. Matriz cheia e simétrica, com diagonal 0.

## Edge betweenness (B3-2)

Os arquivos `eb_*` congelam a partição que o `cluster_edge_betweenness` do igraph do R dá sobre quatro grafos sintéticos, com vértices numerados e pesos inventados para este fixture. Servem de referência para os testes do `--comunidades edge_betweenness` (`tests/test_similitude.py`), que rodam sem R e pulam quando o python-igraph não está instalado.

### Versões

Gerado em 15/12/2026 sobre a base 2ed9cd8 da branch `bloco/3-similitude`, com R 4.4.3 (x86_64-apple-darwin20), `igraph` 2.3.1 (conferidos com `packageVersion` e `R.version.string`, que o script imprime no fim) e locale `en_US.UTF-8`. Duas execuções seguidas dão arquivos idênticos (conferido com `shasum`).

### Como regenerar

A partir da raiz do repositório:

```
LC_ALL=en_US.UTF-8 /usr/local/bin/Rscript r/simi_edge_betweenness_reference.R
```

O script lê `eb_grafos.csv` e os `eb_<nome>_arestas.csv`, que ficam congelados como entrada, e reescreve os `eb_<nome>_particao.csv`, `eb_<nome>_remocao.csv` e `eb_<nome>_modularidade.csv`. Nenhum pacote além do `igraph` é necessário.

### Chamada

O `do.simi` do IRaMuTeQ 0.8a7 (`Rscripts/simi.R`, linha 254) chama `edge.betweenness.community(g.toplot)` sem o argumento `weights`. O `cluster_edge_betweenness` do igraph 2.3.1 lê então o atributo `weight` do grafo (conferido no corpo da função com `body(cluster_edge_betweenness)`) e o usa como comprimento da aresta nos caminhos mínimos. A modularidade que escolhe o corte do dendrograma também é ponderada. O script faz a mesma chamada, com o grafo montado na ordem das arestas do arquivo, porque o desempate da intermediação vai para a aresta de menor índice. O igraph avisa que a partição sai da maior modularidade, e o script silencia esse aviso.

O python-igraph 1.0.0 lê o peso de outro jeito no `community_edge_betweenness` (razão entre a intermediação e o peso, segundo a documentação da função). No grafo `aneis` ele dá outra ordem de fusões e quatro comunidades, contra três do R. Por isso o laço de remoção fica no `labiialex_pipeline/similitude.py`, e o python-igraph só calcula a intermediação de cada passo e a modularidade.

### Arquivos

| Arquivo | Conteúdo |
| --- | --- |
| `eb_grafos.csv` | Nome e número de vértices de cada grafo (`nome;n_vertices`). |
| `eb_<nome>_arestas.csv` | Arestas na ordem em que entram no grafo (`i;j;peso`), vértices a partir de 0. |
| `eb_<nome>_particao.csv` | Comunidade de cada vértice (`vertice;comunidade`), rótulos do R a partir de 1. O teste renumera os dois lados pela ordem da primeira forma. |
| `eb_<nome>_remocao.csv` | Ordem de remoção das arestas (`passo;aresta`), índice da aresta a partir de 0 (o `removed.edges` do R menos 1). |
| `eb_<nome>_modularidade.csv` | Maior modularidade ponderada (`max(com$modularity)`), com 17 algarismos significativos. |

### Grafos

- **`aneis`:** 9 vértices e 10 arestas, com dois ciclos e uma cauda. Pesos inteiros de 1 a 6. Sem os pesos, o R tira as arestas em outra ordem (conferido com `weights = NA`).
- **`arvore`:** árvore de 12 vértices. Numa árvore a intermediação não depende do peso, e várias arestas empatam. O caso fixa o desempate pela aresta de menor índice: com o desempate pela de maior índice, a ordem muda.
- **`desconexo`:** 10 vértices em dois componentes de 4 e dois vértices sem aresta, que ficam cada um na sua comunidade.
- **`completo`:** grafo completo de 8 vértices (28 arestas), com peso `0,6 + ((i + 7j) mod 11) / 50` dentro dos grupos {0..3} e {4..7} e `0,15 + ((i + 7j) mod 11) / 50` entre eles, arredondado a duas casas. O R separa {0..4} de {5..7}.

### Casos a partir de uma matriz de índice (revisão 1 do B3-2)

Os arquivos `mat_*` e `ds_*` conferem o grafo inteiro como o `do.simi` monta, e não só o laço do edge betweenness. O script lê `ds_casos.csv` (`caso;matriz;metodo;grafo;seuil`, com `seuil` `NA` quando desligado) e, para cada caso, a matriz `mat_<matriz>.csv` (forma x forma, separador `;`, valores com 17 algarismos). Monta o grafo com `graph_from_adjacency_matrix(mat, mode = "lower", weighted = TRUE)`, tira a árvore máxima pela árvore mínima sobre `1 / w` (método `cooc`) ou `1 - w` (método `outro`) e desfaz o peso, aplica o limiar como o `simi.R` (linhas 159 a 170) e chama o `cluster_edge_betweenness`. Grava `ds_<caso>_arestas.csv` (`forma_i;forma_j;peso`, as arestas do `g.toplot` na ordem do R, peso com 17 algarismos) e `ds_<caso>_particao.csv` (`forma;comunidade`, só as formas que ficam).

As matrizes `cooc*` (coocorrência) e `jacc*` (Jaccard) saíram do `labiialex_pipeline` sobre DTMs sintéticas de 40 UCEs e 10 formas fictícias (`f00` a `f09`), sorteadas com `numpy.random.default_rng(7)`. Entre 60 candidatas, ficaram as sete em que a árvore máxima do Python e a do R têm as mesmas arestas, porque a árvore difere da do R nos empates de peso (pendência de antes do B3-2, fora deste fixture). A pendência foi resolvida depois, na seção Árvore máxima no empate de peso, e as sete matrizes continuam como estão. Em `cooc00_completo`, `jacc04_completo`, `jacc20_arvore`, `jacc26_arvore` e `jacc28_completo`, dar as arestas ao edge betweenness em outra ordem que a do R muda a partição.

As matrizes `limcooc` e `limjacc` têm 4 formas (`a` a `d`) e servem ao limiar. Na árvore, o R compara o limiar com o peso transformado e desfeito: `1 / (1 / 49)` vale 49,000000000000007 e fica acima do limiar 49, `1 - (1 - 0,3)` vale 0,30000000000000004 e fica acima de 0,3, e `1 - (1 - 0,1)` vale 0,09999999999999998 e sai com 0,1. No grafo completo o peso não passa por essa volta, e a aresta de 49 sai com o limiar 49.

Os grafos `eb_empate_zero` (caminho de 4 vértices) e `eb_empate_positivo` (7 vértices, pesos 1, 2 e 4) têm dois cortes do dendrograma com a mesma modularidade, exata em ponto flutuante (0 e 0,05517578125). O R fica com o primeiro corte, o de mais comunidades.

## Sensibilidade das comunidades e rede de uma palavra (B3-3)

Os arquivos `sens_*`, `palavra_casos.csv`, `mat_palavra_jacc.csv` e `pal_*` congelam o que o `igraph` do R calcula para a conferência do B3-3. Servem de referência aos testes do B3-3, que rodam sem R. Os que dependem do python-igraph devem pular quando ele não está instalado, e os de NMI, ARI e modularidade sobre as partições fixas, calculados pelo pipeline, devem rodar no CI.

### Versões

Gerado em 15/12/2026 sobre a base a7ab171 da branch `bloco/3-similitude`, com R 4.4.3 (x86_64-apple-darwin20), `igraph` 2.3.1 (conferidos com `packageVersion` e `R.version.string`, que os dois scripts imprimem no fim) e locale `en_US.UTF-8`. Duas execuções seguidas de cada script dão arquivos idênticos (conferido com `shasum`, ver o fim da seção). Nenhum arquivo de seções anteriores mudou.

### Como regenerar

A partir da raiz do repositório:

```
LC_ALL=en_US.UTF-8 /usr/local/bin/Rscript r/simi_sensibilidade_reference.R
LC_ALL=en_US.UTF-8 /usr/local/bin/Rscript r/simi_palavra_reference.R
```

Cada script aceita uma pasta como argumento, para gerar em rascunho. Nenhum pacote além do `igraph` é necessário. Os dois scripts leem os arquivos de entrada listados abaixo, que ficam congelados, e reescrevem os de saída. O `simi_palavra_reference.R` lê também `pequena_cooccurrence.csv` e `pequena_jaccard.csv` do B3-1. O teste `test_r_packages_match_driver_libraries` continua verde sem mexer em `FIXTURE_ONLY_R_SCRIPTS`, porque o `simi_reference.R` já carrega o `igraph`.

### Sensibilidade: arquivos

| Arquivo | Conteúdo |
| --- | --- |
| `sens_grafos.csv` | Entrada. Nome e número de vértices de cada grafo (`nome;n_vertices`). |
| `sens_<grafo>_arestas.csv` | Entrada. Arestas na ordem em que entram no grafo (`i;j;peso`), vértices a partir de 0. |
| `sens_<grafo>_particoes.csv` | Entrada. Oito partições fixas por grafo (`particao;vertice;comunidade`), rótulos de 1 a k. |
| `sens_<grafo>_modularidade.csv` | Saída. `modularity(g, membership, weights = E(g)$weight)` de cada partição (`particao;modularidade`). |
| `sens_<grafo>_comparacao.csv` | Saída. `compare(a, b, method = "nmi")` e `"adjusted.rand"` de todos os pares ordenados, inclusive cada partição contra ela mesma (`a;b;nmi;ari`). O teste usa as linhas com `a = referencia`. |

Números com 17 algarismos significativos. `NaN` sai como `NaN`.

Grafos (inventados para este fixture, pesos decimais):

- **`tres_grupos`:** 12 vértices e 23 arestas. Três grupos de 4 vértices ({0..3}, {4..7}, {8..11}) com pesos de 0,5 a 1,0 dentro e cinco arestas fracas (0,05 a 0,25) entre eles.
- **`desconexo`:** 10 vértices e 10 arestas. Dois componentes ({0..4} e {5..8}), pesos de 0,05 a 3,5, e o vértice 9 sem aresta. A referência tem 5 comunidades, uma delas só com o vértice isolado.

Partições, as mesmas oito nos dois grafos: `referencia`, `permutada` (a referência com os rótulos permutados), `uma_comunidade`, `cada_no_sozinho`, `fusao` (duas comunidades juntas), `divisao` (uma comunidade em duas), `no_trocado` (um vértice na comunidade vizinha) e `cruzada` (vértice i na comunidade i mod 3, sem relação com a estrutura).

Valores que o teste precisa aceitar:

1. **ARI contra si mesma no grafo `desconexo`.** `referencia` contra `referencia` dá `0.99999999999999956`, e `referencia` contra `uma_comunidade` dá `-1.3147377923192642e-16`. O resultado do igraph tem erro de arredondamento da ordem de 1e-16, e a tolerância de 1e-10 cobre os dois.
2. **Partição trivial contra ela mesma.** `uma_comunidade` contra `uma_comunidade` e `cada_no_sozinho` contra `cada_no_sozinho` dão NMI 1 e ARI `NaN`. `uma_comunidade` contra `cada_no_sozinho` dá NMI 0 e ARI 0.
3. **Rótulos permutados.** `permutada` tem NMI e ARI iguais a 1 contra a referência, e modularidade que difere da referência só no último algarismo (`0.61407037018925115` e `0.61407037018925126` no `tres_grupos`), pela ordem das somas.
4. **Modularidade negativa.** `cada_no_sozinho` e `cruzada` dão modularidade negativa nos dois grafos. `uma_comunidade` dá 0.

### Rede de uma palavra: arquivos

O `simi_palavra_reference.R` reproduz, sobre uma matriz de índice, o caminho do IRaMuTeQ 0.8a7: `as.dist` e NA para 0 (`PrintRScript.py:845-848`), `graph.word` (`Rscripts/simi.R:407-412`, copiada sem alteração de lógica, crédito a Pierre Ratinaud, GPL), remoção das colunas e linhas zeradas (`PrintRScript.py:867-878`) e o `do.simi` (`simi.R:136-170`) com `graph_from_adjacency_matrix(mode = "lower", weighted = TRUE)`, árvore máxima pela árvore mínima e limiar, como no script do edge betweenness. O tratamento de `Inf` e `-Inf` não está aplicado, porque nenhuma das matrizes tem valor infinito (o script para se tiver). O `drop = FALSE` em `tirar_zeradas` não existe no oficial e não muda o resultado.

| Arquivo | Conteúdo |
| --- | --- |
| `palavra_casos.csv` | Entrada. `caso;arquivo;metodo;forma;seuil`. `arquivo` é a matriz forma x forma, sem `.csv`. `metodo` é `cooc` ou `outro`. `seuil` é `NA` quando desligado. |
| `mat_palavra_jacc.csv` | Entrada. Matriz inventada de 8 formas fictícias (`aqua` a `hera`), pesos decimais de 0,1 a 0,7, diagonal 0. `gato` tem um único vizinho (`aqua`, 0,1) e `hera` nenhum. |
| `pal_<caso>_<grafo>_arestas.csv` | Saída. Arestas do `g.toplot` na ordem do R (`forma_i;forma_j;peso`). `<grafo>` é `completo` ou `arvore`. |
| `pal_<caso>_<grafo>_vizinhos.csv` | Saída. Vizinhos da forma na ordem dos vértices (`vizinho;peso`). |
| `pal_medidas.csv` | Saída. `caso;grafo;forma;n_vertices;n_arestas;vizinhos;grau;forca`, com `degree` e `strength(weights = E(g)$weight)` da forma. |
| `pal_erros.csv` | Saída. Casos em que a forma não chega ao grafo (`caso;grafo;mensagem`). |

Casos:

| Caso | Matriz | Forma | Observação |
| --- | --- | --- | --- |
| `cooc_hira` | `pequena_cooccurrence` | `hira` | 9 vizinhos, todas as formas. |
| `cooc_jeno` | `pequena_cooccurrence` | `jeno` | 5 vizinhos, todos com peso 1. As formas `cora`, `filo`, `gume` e `kupa` saem da rede. |
| `jacc_hira` | `pequena_jaccard` | `hira` | 9 vizinhos. |
| `jacc_jeno` | `pequena_jaccard` | `jeno` | 5 vizinhos. |
| `jacc_hira_limiar` | `pequena_jaccard` | `hira` | Limiar 0,2: ficam 5 vizinhos. |
| `cooc_hira_limiar` | `pequena_cooccurrence` | `hira` | Limiar 5: ficam 4 vizinhos (pesos 6, 8, 8 e 15). |
| `solo_gato` | `mat_palavra_jacc` | `gato` | Um único vizinho. A aresta de peso 0,1 vira 0,099999999999999978 na árvore (`1 - (1 - w)`). |
| `solo_aqua` | `mat_palavra_jacc` | `aqua` | 4 vizinhos (peso 0,1 repetido). |
| `solo_bolo_limiar` | `mat_palavra_jacc` | `bolo` | Limiar 0,3. O completo tira a aresta de 0,3 e fica com 2 vizinhos. A árvore a mantém (`1 - (1 - 0,3)` vale 0,30000000000000004) e fica com 3. |
| `sem_vizinho_hera` | `mat_palavra_jacc` | `hera` | Forma sem nenhuma associação. Sem arquivos de arestas e vizinhos, só a linha em `pal_erros.csv`. |

Convenções que o teste Python precisa respeitar:

1. **A rede de uma palavra é uma estrela.** Todas as arestas contêm a forma, então a árvore máxima tem as mesmas arestas do grafo completo (conferido nos casos sem limiar e nos dois com limiar sobre `pequena_*`). Só o peso muda, pela volta `1 - (1 - w)`, nos três casos `solo_*` (o `cooc`, com pesos inteiros, volta igual). O limiar é que separa os dois grafos, em `solo_bolo_limiar`.
2. **Diagonal e triângulo superior.** A matriz de coocorrência traz a contagem de cada forma na diagonal. O `as.dist` do oficial descarta a diagonal, e a rede não tem laço.
3. **Formas sem associação com a escolhida saem da rede** antes do grafo. O vértice só existe se a forma tem peso diferente de zero com ele.
4. **Forma sem nenhuma associação.** O código oficial literal (sem a verificação do script) devolve um grafo de 0 vértices, sem erro nessa etapa (conferido com `graph.adjacency` na matriz 0 x 0). A implementação Python também não para: devolve a rede da palavra vazia, com aviso e 0 vizinhos (decisão do projeto no B3-3). O `SimilitudeError` fica para a forma fora das formas selecionadas.
5. **Limiar.** `seuil >= max(mat)` usa o máximo da matriz da palavra (já filtrada), como no oficial, onde `mat.simi` é a matriz que entra no `do.simi`.

## Centralidades, janela e exportação (B3-4)

Os arquivos `cent_*`, `janela_*` e `exemplo_exportacao.*` congelam o que o R calcula para as três entregas do B3-4. Os grafos e o corpus são sintéticos, com formas fictícias inventadas para este fixture. Nenhum texto de corpus real entra nesta pasta. Os testes de centralidades e de janela rodam sem R. Os exemplos de exportação servem só ao script de conferência.

### Versões

Gerado em 15/12/2026 com R 4.4.3 (x86_64-apple-darwin20), `igraph` 2.3.1 (conferidos com `packageVersion` e `R.version.string`, que os scripts imprimem) e locale `en_US.UTF-8`. Os scripts param com erro em locale que não seja UTF-8, porque a ordenação e a impressão das formas com acento mudam. Duas execuções seguidas dão arquivos idênticos (conferido com `shasum`, partindo da pasta sem os arquivos de saída).

### Como regenerar

A partir da raiz do repositório:

```
LC_ALL=en_US.UTF-8 /usr/local/bin/Rscript r/simi_centralidades_reference.R
LC_ALL=en_US.UTF-8 /usr/local/bin/Rscript r/simi_janela_reference.R
```

O terceiro script não grava arquivo. Ele reabre `.net` e `.graphml` e imprime o que leu:

```
LC_ALL=en_US.UTF-8 /usr/local/bin/Rscript r/simi_exportacao_reference.R
LC_ALL=en_US.UTF-8 /usr/local/bin/Rscript r/simi_exportacao_reference.R <pasta>/simi_graph.net <pasta>/simi_graph.graphml
```

Sem argumento, ele lê `exemplo_exportacao.net` e `exemplo_exportacao.graphml`. Esses dois arquivos foram feitos à mão, só para exercitar o script. O teste do pipeline gera os seus próprios `simi_graph.net` e `simi_graph.graphml`. Nenhum pacote além de `igraph` é necessário.

### Arquivos

| Arquivo | Conteúdo |
| --- | --- |
| `cent_grafos.csv` | Nomes dos dois grafos (`conexo`, `desconexo`). Entrada congelada. |
| `cent_<grafo>_vertices.csv` | Formas do grafo, na ordem fixa que a saída repete (`forma`). Entrada congelada. |
| `cent_<grafo>_arestas.csv` | Arestas (`forma_i;forma_j;peso`). Os pesos são múltiplos de 0,25, exatos em binário. Entrada congelada. |
| `cent_<grafo>_centralidades.csv` | Saída: `forma;grau;forca;intermediacao;proximidade;autovetor`, uma linha por forma. |
| `cent_empate_grafos.csv` | Nomes dos dois grafos com empate do maior autovalor (`empate_triangulos`, `empate_componentes`), com vértices, arestas e centralidades nos mesmos formatos. Entrada congelada. |
| `cent_empate_<grafo>_autovetor_sementes.csv` | Diagnóstico: autovetor do igraph para as sementes 1, 2, 7, 99 e 20261215 (colunas `forma` e `semente_<s>`). Mostra que o igraph não tem resposta única no empate. |
| `janela_corpus.csv` | Corpus sintético (`uce;posicao;forma`), 6 UCEs de 5 a 12 formas. Entrada congelada. |
| `janela_n1.csv`, `janela_n3.csv` | Matriz de contagem por janela, forma x forma, para N = 1 e N = 3. |
| `janela_n3_concatenada_diferenca.csv` | Diagnóstico: pares cuja contagem muda se as UCEs forem concatenadas. Prova que o corpus exercita a regra de não atravessar UCE. Não é referência de teste. |
| `exemplo_exportacao.net`, `exemplo_exportacao.graphml` | Exemplos feitos à mão, 6 formas e 5 arestas, para o script de exportação. |

Formato das saídas: separador `;`, ponto decimal, cabeçalho com os nomes, `sprintf("%.17g")` nos números, `NaN` escrito como `NaN`. Ordem das linhas fixa: a de `cent_<grafo>_vertices.csv` nas centralidades, e a ordem de bytes (`sort` radix) nas formas da janela.

### Centralidades

Chamadas (igraph 2.3.1, grafo não dirigido, montado com `graph_from_data_frame` na ordem de `cent_<grafo>_vertices.csv`):

| Coluna | Chamada |
| --- | --- |
| `grau` | `degree(g)` |
| `forca` | `strength(g, weights = E(g)$weight)` |
| `intermediacao` | `betweenness(g, weights = NA, normalized = TRUE)` |
| `proximidade` | `closeness(g, weights = NA, normalized = TRUE)` |
| `autovetor` | `eigen_centrality(g, weights = E(g)$weight, scale = TRUE)$vector` |

Intermediação e proximidade ignoram o peso (`weights = NA`), porque no igraph o peso é comprimento e na similitude é similaridade. Os valores com peso são outros: no grafo `conexo`, a intermediação de `quen` vai de 0,375 sem peso para 0,6944 com peso.

Pontos que o teste Python precisa respeitar:

1. **Intermediação normalizada.** Divide pelo número de pares de outros vértices, (n - 1)(n - 2) / 2 num grafo não dirigido. Num grafo desconexo o denominador continua sendo esse, com n de todo o grafo.
2. **Proximidade normalizada.** O igraph 2.3.1 calcula a proximidade de cada vértice só sobre os vértices que ele alcança: `r / soma das distâncias`, com r igual ao número de alcançáveis (sem contar o próprio vértice). Não emite aviso. No grafo `desconexo`, `ondu` (centro de um caminho de 3 vértices) vale 1 e `sirt` vale 2/3, como se o componente fosse o grafo inteiro. Vértice isolado (`tavo`) dá `NaN`, e o teste deve comparar `NaN` com `NaN`.
3. **Autovetor.** `scale = TRUE` está obsoleto desde o igraph 2.1.1 (aviso de depreciação), e o 2.3.1 sempre escala o maior valor para 1. O autovetor é o do componente de maior autovalor. Os vértices fora dele não valem zero exato: valem ruído do ARPACK, de ordem 1e-17 (`tavo`: 2,3e-18, outros: 0). O teste compara com tolerância absoluta de 1e-10, nunca relativa, e o implementador deve zerar ou ignorar esses vértices ao conferir contra o seu cálculo.
4. **Empate do maior autovalor.** Acrescentado na revisão 1 do B3-4. O grafo `empate_triangulos` tem dois triângulos de peso 1 com as formas intercaladas (arestas `aro`-`dun`-`fiz` e `bel`-`cim`-`eto`). O `empate_componentes` tem três componentes de maior autovalor 2 (duas arestas de peso 2 e um triângulo de peso 1), uma aresta de peso 1 (autovalor 1) e uma forma isolada. No empate, o autovetor do igraph 2.3.1 depende do vetor inicial do ARPACK. Com a semente 20261215 ele dá quase 1 em todos os componentes empatados (até a quinta casa, por exemplo 0,99997 no triângulo), e com as sementes 1, 2, 7 e 99 ele escolhe às vezes um componente só e zera os outros (arquivo de sementes). Grau, força, intermediação e proximidade não dependem disso e são comparados a 1e-10. O autovetor do pipeline segue regra própria (cada componente empatado com máximo 1, os demais 0), conferida no teste contra valores fixos, e não contra o igraph.
5. **Semente.** O ARPACK parte de um vetor inicial sorteado pelo gerador do R. Sem `set.seed`, duas execuções diferem na 15ª casa decimal dos vértices conectados e no ruído dos demais. O script fixa `set.seed(20261215)` antes de cada chamada, e por isso os arquivos são reprodutíveis. Uma conferência por cálculo independente (potência com Brandes e BFS, em Python puro) bate com os dois arquivos até 6e-16.
6. **Pesos exatos.** Os pesos são múltiplos de 0,25, exatos em binário, para que a leitura do R e a do Python deem o mesmo `double` sem depender do arredondamento do leitor de decimais de cada linguagem.

### Janela

O script reproduz a definição do B3-4 com laço explícito: para cada UCE, cada par de posições `i < j` com `j - i <= N` e formas diferentes soma 1 em `(a, b)` e em `(b, a)`. Forma consigo mesma fica fora, e a janela não atravessa UCE. O corpus cobre quatro casos:

- forma repetida na mesma UCE, que gera um par por par de ocorrências (em `tilo mura tilo`, o par `mura`, `tilo` vale 2 com N = 1);
- forma repetida em sequência (`vemo vemo vemo` na `u5`), que não conta consigo mesma;
- distância exatamente igual a N, que entra, e igual a N + 1, que sai;
- par que só se encontra atravessando UCE: `çuma` e `rosu` valem 0 com N = 3 (último da `u2`, primeiro da `u3`) e valeriam 3 se as UCEs fossem concatenadas.

Soma do triângulo superior: 34 com N = 1 e 83 com N = 3. A matriz de saída é simétrica, com diagonal 0, e lista todas as 11 formas do corpus, mesmo as de contagem zero.

### Exportação Pajek e GraphML

O que o `igraph::read_graph` do R 4.4.3 faz com os arquivos, observado em arquivos de teste, e que o gerador do pipeline precisa respeitar para o R reabrir o arquivo:

1. **Pajek, rótulo.** O rótulo entre aspas de cada linha de vértice vira os atributos `name` e `id` (os dois iguais). O rótulo deve ser a forma, não o índice do nó. Aspas dentro do rótulo não têm escape e quebram a leitura (`Parse error in Pajek file`).
2. **Pajek, peso.** O terceiro número da linha de aresta vira o atributo `weight`, lido como `double` com 17 algarismos. Aresta sem peso não dá erro, mas o peso sai como 0 ou `NaN`, conforme a posição. O arquivo deve sempre trazer o peso.
3. **Pajek, estrutura.** `*Vertices n` seguido de `n` linhas `<número> "<forma>"`, e `*Edges` com `<i> <j> <peso>` (números de 1 a n). `*Arcs` cria grafo dirigido. Vértice sem linha fica com nome vazio. Índice de vértice maior que n é erro. Maiúsculas e minúsculas nas palavras-chave, CRLF, BOM UTF-8 e linhas de comentário com `%` são aceitos.
4. **Pajek, codificação.** O arquivo deve ser UTF-8. As formas com acento voltam com os mesmos bytes (marca de codificação `unknown`, conteúdo UTF-8). Em Latin-1 os bytes passam sem conversão e saem inválidos.
5. **Pajek, atributos extras.** Pares `chave valor` depois da forma geométrica (estilo do `networkx.write_pajek`), com ou sem aspas, são lidos como atributos de vértice, mas só para os vértices que os têm. Os demais ficam com texto vazio. O `write_pajek` do networkx 3.6.1 grava o nó como rótulo (lido no código do venv do labiia_lex), e por isso o pipeline não o usa: grava o Pajek à mão, com a forma como rótulo e os pares `frequencia` e `comunidade` sem aspas, e o igraph do R lê os dois como atributos (observado no B3-4 sobre os arquivos do pipeline).
6. **GraphML.** O `id` do nó vira o atributo `id` (texto). Cada `<key attr.name="X">` vira o atributo `X`, numérico para `double`, `long`, `int` e `float`, texto para `string`. Dado ausente fica `NaN` (número) ou vazio (texto). A aresta com `attr.name="weight"` vira o atributo `weight`. Com outro nome (`peso`), o atributo mantém esse nome e o R precisa lê-lo por ele. A ordem dos vértices é a dos elementos `<node>`. Grafo sem arestas lê com zero arestas e sem o atributo de aresta. Caracteres especiais escapados pelo XML (`&amp;`) voltam como o caractere.

O script `r/simi_exportacao_reference.R` usa como nome da forma o primeiro atributo existente entre `forma`, `label`, `name` e `id`, e como peso `weight` ou, na falta, `peso`.

## Árvore máxima no empate de peso (extra do Bloco 3)

Os arquivos `arv_*` congelam a árvore máxima que o `do.simi` do IRaMuTeQ 0.8a7 tira de uma matriz de índice, refeita no igraph 2.3.1 do R. Servem de referência ao `tests/test_similitude_arvore.py`, que confere as arestas uma a uma, na ordem do R, e o peso desfeito bit a bit, sem R e sem o python-igraph. Antes, o teste do RN-06 conferia só o peso total.

### Versões

Gerado em 15/12/2026 sobre a base c0c863c da `main`, com R 4.4.3 (x86_64-apple-darwin20), `igraph` 2.3.1 (o script imprime `R.version.string` e `packageVersion` no fim) e locale `en_US.UTF-8`. O trecho reproduzido é o `Rscripts/simi.R` do IRaMuTeQ 0.8a7, linhas 136 a 157 (SHA-256 `83b700b4f4a8f8c3fd8381910d5f3bb59d2f357e5d20e2e4a16cb5987ccb5ace`), de Pierre Ratinaud, GPL. Duas execuções seguidas dão os 66 arquivos de saída idênticos (conferido com `cmp`). Nenhum arquivo de seções anteriores mudou.

### Como regenerar

A partir da raiz do repositório:

```
LC_ALL=en_US.UTF-8 /usr/local/bin/Rscript r/simi_arvore_reference.R
```

As entradas saem do gerador versionado, que precisa do `labiialex_pipeline` e refaz os 67 arquivos de entrada byte a byte (conferido com `cmp`):

```
python3 tests/fixtures/similitude/gerar_arv_entradas.py
```

O script R lê `arv_casos.csv` e os `arv_<caso>_matriz.csv`, que ficam congelados como entrada, e reescreve os `arv_<caso>_arestas.csv`. Nenhum pacote além do `igraph` é necessário. Antes de montar o grafo, ele confere que cada valor lido, escrito de novo com 17 algarismos, dá o mesmo texto do arquivo, e para com erro se não der. Assim o R e o Python partem do mesmo `double`.

### Chamada

Como o `do.simi`: `graph_from_adjacency_matrix(m, mode = "lower", weighted = TRUE)`, peso trocado por `1 / w` (método `cooc`) ou `1 - w` (método `outro`), `mst(g1)` e troca desfeita. O `graph.adjacency` e o `minimum.spanning.tree` do oficial são os nomes antigos dessas duas funções no igraph 2.3.1. Com o atributo `weight`, o `mst` escolhe o algoritmo de Prim (conferido no corpo da função com `body(mst)`, que chama `minimum_spanning_tree_prim_impl`).

### Arquivos

| Arquivo | Conteúdo |
| --- | --- |
| `gerar_arv_entradas.py` | Gerador das entradas (`arv_casos.csv` e `arv_<caso>_matriz.csv`), semente 20261215. |
| `arv_casos.csv` | `caso;metodo`, com `metodo` `cooc` ou `outro`. 66 casos. Entrada congelada. |
| `arv_<caso>_matriz.csv` | Matriz forma x forma (`forma;f00;f01;...`), simétrica, diagonal 0, 17 algarismos (`%.17g`). Formas fictícias `f00` em diante. Entrada congelada. |
| `arv_<caso>_arestas.csv` | Saída: `aresta;forma_i;forma_j;peso`, uma linha por aresta da árvore, na ordem em que o R as guarda. `aresta` é o índice da aresta no grafo montado, a partir de 0. `forma_i` é a de menor índice. `peso` é o peso desfeito do `g.max` (`1 / (1 / w)` ou `1 - (1 - w)`), com 17 algarismos. |

### Casos

- **`cooc_empates`:** 12 formas, todo par com coocorrência 1, 2 ou 3, sem zero. Quase toda aresta da árvore empata com outras.
- **`jacc_empates`:** Jaccard de uma DTM sorteada de 12 UCEs e 12 formas (presença com probabilidade 0,35). Frações pequenas e repetidas.
- **`jacc_arredondamento`:** 6 formas, cada par sorteado entre 0,3, 0,1 + 0,2, 0,15, o `double` seguinte a 0,15 e 0,5. A matriz que saiu tem 0,14999999999999999 (o 0,15), 0,15000000000000002, 0,30000000000000004 e 0,5, sem nenhum 0,3. O empate que ela exercita é o dos dois valores perto de 0,15, que são diferentes mas dão o mesmo `1 - w`. Foi sorteada até que a árvore com a chave `1 - w` diferisse da árvore com a chave `w`. Prova que o empate se decide sobre o peso trocado.
- **`cooc_arredondamento`:** o mesmo para `1 / w`, com 3,0000000000000004, o `double` seguinte a ele (mesmo `1 / w`) e 2.
- **`cooc_floresta` e `jacc_floresta`:** 10 formas em dois blocos sem ligação ({0, 2, 5, 7} e {1, 3, 6, 8, 9}) e a forma `f04` isolada. A árvore é uma floresta de 7 arestas. O Jaccard é a coocorrência dividida por 4.
- **`cooc_aleat00` a `cooc_aleat29` e `jacc_aleat00` a `jacc_aleat29`:** para cada k, uma DTM binária sorteada (de 15 a 40 UCEs, de 8 a 16 formas, presença com probabilidade entre 0,10 e 0,35), e dela a coocorrência e o Jaccard calculados pelo `labiialex_pipeline` (`association_matrix`). Forma sem nenhuma UCE fica isolada, e algumas árvores são florestas.

Todas as matrizes saíram de `numpy.random.default_rng(20261215)`, sorteadas nessa ordem dos casos, por `gerar_arv_entradas.py`. Ele usa o Prim do pipeline (`_prim_like_igraph`) só para escolher os dois casos de arredondamento. O script R não depende dele.

### Regra do igraph que o pipeline reproduz

O `mst` com peso do igraph 2.3.1 roda o Prim (`igraph_i_minimum_spanning_tree_prim` do código C). A regra abaixo foi reconstruída pelo comportamento no R e depois conferida, na revisão 1, no código C do igraph 0.10.16 (tag do GitHub): `src/misc/spanning_trees.c`, linhas 293 a 341, e `src/core/indheap.c`, linhas 679 a 713. O igraph 2.3.1 do R traz o núcleo C 0.10.17 ou posterior (`NEWS.md` do pacote), e a versão exata embutida não foi lida.

1. As arestas são numeradas na ordem do `mode = "lower"`: pela forma de maior índice e, dentro dela, pela de menor índice.
2. Para cada forma ainda fora da árvore, na ordem dos índices, o Prim a marca e põe num heap binário de máximo as arestas dela para formas de fora, na ordem do vizinho, com chave igual a menos o peso trocado.
3. Tira o topo do heap. Se a aresta leva a uma forma nova, ela entra na árvore, a forma é marcada e as arestas dela para formas de fora vão ao heap. Repete até o heap esvaziar, e passa à próxima forma de fora (floresta).
4. O empate se decide pelo heap: ao subir, o elemento novo passa o pai de mesmo valor (só para quando é estritamente menor), e ao descer, no empate entre os dois filhos, vai para o da esquerda.

A árvore guarda as arestas na ordem da numeração do passo 1. Com essa regra, as 66 árvores do fixture dão as mesmas arestas do R. As conferências em matrizes de rascunho, fora do repositório, estão nos relatórios do item e não entram aqui porque não podem ser refeitas a partir do repositório. No fixture, a árvore de antes tinha as mesmas arestas do R em 0 de 30 matrizes de coocorrência, 16 de 30 de Jaccard e 0 dos 6 casos feitos à mão.
