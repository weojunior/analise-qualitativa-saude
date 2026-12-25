# Fixture do mapa temático

Estes arquivos congelam o que um script R com laço explícito calcula para o mapa temático (B5-6): arestas pelo índice de equivalência, e, dada uma partição fixada à mão, centralidade, densidade, medianas e quadrantes por comunidade. Servem de referência para os testes de igualdade a 1e-10 em Python, que rodam sem R. A entrada é sintética, com formas fictícias inventadas para este fixture. Nenhum texto nem identificador de corpus real entra nesta pasta.

A definição é própria do projeto e está escrita por fórmula abaixo. A rede de coocorrência por índice de equivalência, as comunidades e as fórmulas da centralidade e da densidade, com os fatores 10 e 100, vêm do `thematic_map_analysis.py` do labiia_lex 1.20.1, reescrito sem copiar código. O diagrama estratégico, com os quadrantes, e a ideia das duas medidas vêm de Callon, Courtial e Laville (1991, https://doi.org/10.1007/BF02019280), cujo artigo não traz esses fatores. O IRaMuTeQ 0.8a7 não tem mapa temático.

## Versões

Gerado em 15/12/2026 com R 4.4.3 (x86_64-apple-darwin20) e locale `en_US.UTF-8`. O script usa só o R base. Duas execuções seguidas dão arquivos idênticos (conferido com `shasum`). A partição foi conferida com o `networkx` 3.6.1 (Python 3.12 do `~/Documents/labiia_lex/.venv`). O `igraph` 2.3.1 do R foi rodado só como informação e não entra em teste.

SHA-256 dos arquivos desta geração:

| Arquivo | SHA-256 |
| --- | --- |
| `r/mapa_tematico_reference.R` | `1843b2a3ca5800cf65ed9ddaac064ba47c3e50ef2db0009495c215dc032a3fe9` |
| `dtm.csv` | `60847bd85e66a606aa2c83adab21dc491ca469e11e51e15e98e84b591e46f087` |
| `particao.csv` | `78cc7227b960103522deda19a43c03e5957f14a85fe4d65ca0ab991651ccc076` |
| `arestas_r.csv` | `3597010b955d824526f33c3c3db695e294e1e02fb19906b80b51bd62209f79b4` |
| `comunidades_r.csv` | `4bdabfd138741f749d653618023184f845953be48ed6f2d64ef38d36451ccf74` |
| `nos_r.csv` | `2adb31de691044f87808ce38c95c07fd955d7f6bbef67f2592366ae59020414e` |
| `medianas_r.csv` | `1c1822648dbd069ee32b10767c9739fa9262ea990601aaf7a9c69f04902db466` |

## Como regenerar

A partir da raiz do repositório:

```
LC_ALL=en_US.UTF-8 /usr/local/bin/Rscript r/mapa_tematico_reference.R
```

O script lê `dtm.csv` e `particao.csv`, que ficam congelados como entrada, e reescreve os quatro arquivos `*_r.csv`. Termina com a linha `MAPA_TEMATICO_REFERENCE_OK`. O script não roda Louvain.

## Arquivos

| Arquivo | Conteúdo |
| --- | --- |
| `dtm.csv` | Matriz de presença no formato do `dtm.csv` do pipeline: separador `;`, primeira coluna `uce_id`, uma coluna por forma ativa com 0 ou 1, colunas em ordem de ponto de código. 36 UCEs (`SIN01__uce0000` a `SIN02__uce0017`) e 16 formas inventadas, todas em NFC. |
| `particao.csv` | `forma;comunidade`, a partição esperada, fixada à mão e igual à do `networkx` (ver abaixo). Comunidades numeradas por tamanho decrescente e, no empate, pela menor forma em ordem de ponto de código. |
| `arestas_r.csv` | `forma_a;forma_b;coocorrencia;equivalencia`, 33 arestas (pares com coocorrência de pelo menos 2), na ordem de ranking descrita abaixo. `forma_a` vem antes de `forma_b` em ordem de ponto de código. |
| `comunidades_r.csv` | `comunidade;n_formas;centralidade;densidade;quadrante;rotulo_1;rotulo_2;quadrante_com_singleton`, 5 linhas. |
| `nos_r.csv` | `forma;comunidade;n_uce`, 16 linhas, na ordem de seleção das formas (`n_uce` decrescente, empate pela forma em ordem de ponto de código). |
| `medianas_r.csv` | `criterio;mediana_centralidade;mediana_densidade`, dois critérios (ver abaixo). |

Formato dos `*_r.csv`: separador `;`, ponto decimal, cabeçalho na primeira linha, LF, 17 algarismos significativos (`sprintf("%.17g")`) em todo valor numérico (as contagens saem como inteiros, por exemplo `6`), valor negativo zero gravado como `0`. `nos_r.csv`, `comunidades_r.csv` e `medianas_r.csv` são arquivos extras deste fixture. A ordem e o formato do pipeline final são do implementador, que não precisa reproduzir as colunas `quadrante_com_singleton` e `rotulo_*` por inteiro.

Formas, comunidades e `n_uce` (a ordem dentro da comunidade é a de ponto de código):

| Comunidade | Formas | `n_uce` das formas |
| --- | --- | --- |
| 1 (5 formas) | `bárdulo`, `cêmbria`, `dúrnia`, `frômbio`, `gêlvio` | 9, 9, 7, 6, 6 |
| 2 (4 formas) | `zulfo`, `zárdio`, `zêmbula`, `zôrnia` | 6, 6, 4, 6 |
| 3 (4 formas) | `ágrio`, `ébrula`, `ímpalo`, `ônquio` | 5, 5, 8, 9 |
| 4 (2 formas) | `mélfio`, `nórdia` | 6, 6 |
| 5 (1 forma) | `xílbio` | 2 |

## Fórmulas

Unidade: a UCE (linha da matriz). Evento: presença da forma ativa.

- `n_uce` de uma forma i (c_i): número de UCEs com a forma.
- `coocorrencia` de um par (c_ij): número de UCEs com as duas formas.
- `equivalencia` (E_ij) = (c_ij x c_ij) / (c_i x c_j), calculada com produtos inteiros e uma única divisão. Os empates exatos de E dependem disso: a mesma razão escrita como (c_ij / c_i) x (c_ij / c_j) pode diferir no último bit e desfazer o empate.
- Nós: as `--top` formas de maior `n_uce` (padrão 120, todas as 16 aqui). Nenhuma forma sai do grafo por falta de aresta.
- Arestas: pares com c_ij >= `--min-cooc` (padrão 2), ordenados por E decrescente, depois c_ij decrescente, depois `forma_a` e `forma_b` em ordem de ponto de código, com `forma_a` antes de `forma_b`. Ficam as `--max-arestas` primeiras (padrão 400, as 33 aqui). O peso é E.
- Centralidade da comunidade = 10 x soma de E das arestas com uma ponta dentro e outra fora da comunidade.
- Densidade da comunidade = 100 x soma de E das arestas com as duas pontas dentro / número de formas da comunidade.
- Mediana: `median()` do R (média dos dois valores do meio quando o número de comunidades é par).
- Quadrante: "acima" quer dizer maior ou igual à mediana e "abaixo" quer dizer menor. Motor: as duas acima. Básico: centralidade acima e densidade abaixo. Especializado: densidade acima e centralidade abaixo. Periférico: as duas abaixo. O pipeline difere só na igualdade: desde 25/12/2026, a comunidade em cima de uma das medianas fica sem quadrante. No critério principal nenhuma comunidade deste fixture está em cima da mediana, então os quadrantes do R seguem valendo.
- Rótulo: as 2 formas de maior `n_uce` da comunidade, empate pela forma em ordem de ponto de código.

Valores do fixture (sem a comunidade de 1 forma na mediana, critério `exclui_singleton`):

| Comunidade | Centralidade | Densidade | Quadrante |
| --- | --- | --- | --- |
| 1 | 6,349206 | 96,560847 | motor |
| 2 | 7,089947 | 34,722222 | básico |
| 3 | 2,407407 | 43,583333 | periférico |
| 4 | 1,666667 | 50 | especializado |
| 5 | 0 | 0 | fora do diagrama |

Medianas: centralidade 4,378307, densidade 46,791667. A menor distância entre uma medida e a mediana do mesmo eixo é 1,97, bem acima da tolerância de 1e-10.

## Casos cobertos pela entrada

Os números de linha contam o cabeçalho como linha 1 de `arestas_r.csv`.

- **Quatro quadrantes, uma comunidade em cada:** ver a tabela acima.
- **Comunidade de 1 forma:** `xílbio` (comunidade 5). Aparece em 2 UCEs, uma sozinha e outra com `bárdulo`, então o par tem coocorrência 1 e a forma não tem aresta. Fica como nó isolado do grafo (centralidade 0, densidade 0), sem quadrante no critério principal. O `networkx` só devolve essa comunidade se o nó entrar no grafo com `add_nodes_from` antes das arestas: sem isso, o grafo só tem as 15 formas com aresta e as comunidades saem 5, 4, 4, 2.
- **Dois critérios de mediana para a comunidade de 1 forma:** `exclui_singleton` (padrão adotado, a mediana é das 4 comunidades que entram no diagrama) e `inclui_singleton` (as 5 comunidades). Com o segundo critério a mediana coincide exatamente com a medida da comunidade 3 nos dois eixos (2,407407 e 43,583333), e como "acima" inclui a igualdade, a comunidade 3 passa de periférico para motor e a comunidade 5 vira periférico. A escolha do critério muda um quadrante: está registrada como ambiguidade para o orquestrador decidir (coluna `quadrante_com_singleton` e `medianas_r.csv`).
- **Coocorrência exatamente 2 (limite de `--min-cooc 2`):** 13 pares, as linhas 22 a 34, todas dentro das arestas. As linhas 2 a 21 (20 arestas) têm coocorrência de 3 a 6, então `--min-cooc 3` fica só com elas.
- **Coocorrência exatamente 1 (fora das arestas):** 5 pares: `frômbio;zôrnia`, `bárdulo;zárdio`, `gêlvio;zárdio`, `zulfo;ébrula` e `bárdulo;xílbio`. Os cinco ligariam comunidades diferentes e entrariam em centralidade se o limite fosse 1.
- **Equivalência 1 exata:** `mélfio;nórdia` (linha 2), sempre juntas nas 6 UCEs em que aparecem.
- **Empate exato de E com coocorrência diferente:** `bárdulo;cêmbria` (coocorrência 6, linha 8) e `frômbio;gêlvio` (coocorrência 4, linha 9), E = 4/9, `0.44444444444444442` nos dois, bit a bit. O desempate por coocorrência decrescente põe a primeira antes.
- **Empate exato de E com a mesma coocorrência, desempate pelas formas:** `cêmbria;frômbio` e `cêmbria;gêlvio` (linhas 6 e 7), `ágrio;ônquio` e `ébrula;ônquio` (14 e 15), `bárdulo;frômbio` e `bárdulo;gêlvio` (16 e 17), `ágrio;ímpalo` e `ébrula;ímpalo` (19 e 20), `zárdio;zêmbula` e `zêmbula;zôrnia` (11 e 12), `dúrnia;zárdio` e `dúrnia;zôrnia` (27 e 28), `mélfio;ímpalo` e `nórdia;ímpalo` (29 e 30).
- **Empate de quatro arestas que distingue ponto de código de ordem de localidade:** linhas 23 a 26 (E = 1/9, coocorrência 2): `frômbio;zárdio`, `gêlvio;zôrnia`, `zulfo;zárdio`, `zárdio;zôrnia`. Em ponto de código `zulfo` vem antes de `zárdio` (`u` é U+0075 e `á` é U+00E1), então `zulfo;zárdio` precede `zárdio;zôrnia`. Em ordem de localidade seria o inverso. Também as linhas 31 a 34 (E = 2/27): `bárdulo;zôrnia`, `cêmbria;zárdio`, `cêmbria;zôrnia`, `zulfo;ônquio`.
- **Corte de `--max-arestas` dentro de um empate:** O empate de quatro arestas das linhas 23 a 26 ocupa as posições 22 a 25 do ranking. `--max-arestas 24` mantém as três primeiras e deixa `zárdio;zôrnia` (linha 26) de fora. `--max-arestas 23` mantém só `frômbio;zárdio` e `gêlvio;zôrnia`. A tabela de nós e as medidas do fixture valem só para o corte padrão.
- **Corte de `--top` dentro de um empate de `n_uce`:** sete formas têm `n_uce` 6 (posições 6 a 12 em `nos_r.csv`). Com `--top 10` entram `frômbio`, `gêlvio`, `mélfio`, `nórdia` e `zulfo`, e saem `zárdio` e `zôrnia` (ponto de código: `zulfo`, `zárdio`, `zôrnia`). Em ordem de localidade a escolha seria outra.
- **Empate de tamanho entre comunidades:** as comunidades 2 e 3 têm 4 formas cada. A numeração pela menor forma em ordem de ponto de código põe a comunidade com `zulfo` antes da comunidade com `ágrio`. Em ordem de localidade seria o inverso.
- **Empate no rótulo:** comunidade 1, `bárdulo` e `cêmbria` com `n_uce` 9 e `dúrnia` com 7 (rótulo `bárdulo`, `cêmbria`). Comunidade 2, três formas com `n_uce` 6: o rótulo é `zulfo`, `zárdio` (ponto de código), e não `zárdio`, `zôrnia` (localidade). Comunidade 4, `mélfio` e `nórdia` empatam e o rótulo vira `mélfio`, `nórdia`. Comunidade 5 tem uma forma só, e `rotulo_2` fica vazio.
- **UCE com uma única forma (nenhum par):** 5 UCEs (`bárdulo`, `cêmbria`, `ímpalo`, `ônquio`, `xílbio`).
- **Forma com acento:** 15 das 16 formas têm acento (só `zulfo` não tem), todas em NFC. Conferem a ordenação por ponto de código e o UTF-8 da leitura.
- **Arestas entre comunidades:** 10 arestas ligam comunidades diferentes (as de centralidade): 7 entre as comunidades 1 e 2, 1 entre 2 e 3 (`zulfo;ônquio`) e 2 entre 3 e 4 (`mélfio;ímpalo`, `nórdia;ímpalo`). As outras 23 são internas.

## Partição, Louvain e `networkx`

O grafo tem os 16 nós (inclusive `xílbio`, isolado) e as 33 arestas com peso E. Conferência em Python (`networkx` 3.6.1):

- `louvain_communities(G, weight="weight", resolution=0.5, seed=42)`, numeradas por tamanho decrescente e depois pela menor forma em ordem de ponto de código, dá exatamente `particao.csv`.
- A mesma partição sai nas sementes 0 a 499 e em 300 permutações aleatórias da ordem de inserção de nós e arestas (semente 42). Com 100 sementes por resolução, a partição é a do fixture de 0,45 a 2,0 (inclui 0,5 e 1,0). Em 0,4 e 0,35 as comunidades 3 e 4 se fundem, e de 0,3 para baixo as comunidades 1 e 2 também, então o fixture só vale a partir de 0,45. A margem de 0,5 até o limite (entre 0,4 e 0,45) é pequena.
- Duas chamadas seguidas com a mesma semente dão a mesma partição.

Só como informação (não entra em teste): `igraph::cluster_louvain(g, weights, resolution)` do R, `igraph` 2.3.1, com 50 sementes (42 e 1 a 49), dá uma única partição, igual à do fixture, em resolução 0,5 e em 1,0. O pipeline não usa essa função aqui.

## Caso feito à mão

Par `ágrio;ébrula` (linha 13): `ágrio` está em 5 UCEs, `ébrula` em 5, juntas em 3. E = 3 x 3 / (5 x 5) = 0,36, e o CSV traz `0.35999999999999999`.

Comunidade 4 (`mélfio`, `nórdia`):

1. As duas formas estão em 6 UCEs e sempre juntas, então E(`mélfio;nórdia`) = 6 x 6 / (6 x 6) = 1. Densidade = 100 x 1 / 2 = 50.
2. `ímpalo` está em 8 UCEs. `mélfio` e `ímpalo` aparecem juntas em 2 UCEs, e `nórdia` e `ímpalo` também. E de cada uma = 2 x 2 / (6 x 8) = 1/12 = 0,083333.
3. Centralidade = 10 x (1/12 + 1/12) = 10 / 6 = 1,666667, que bate com `1.6666666666666665`.
4. Medianas do critério `exclui_singleton`: as centralidades ordenadas são 1,666667, 2,407407, 6,349206 e 7,089947, então a mediana é (2,407407 + 6,349206) / 2 = 4,378307. As densidades ordenadas são 34,722222, 43,583333, 50 e 96,560847, e a mediana é (43,583333 + 50) / 2 = 46,791667.
5. Centralidade 1,666667 < 4,378307 (abaixo) e densidade 50 >= 46,791667 (acima), então o quadrante é especializado.

## Convenções que o teste Python precisa respeitar

1. **Tolerância.** Igualdade a 1e-10 em `equivalencia`, `centralidade`, `densidade` e nas medianas. Contagens, ordem das arestas, numeração das comunidades, rótulos e quadrantes são exatos. A conferência feita em Python (matriz de coocorrência por produto de matrizes, laço independente) deu diferença máxima 0 em todos os valores.
2. **E por produto inteiro.** Calcular `c_ij * c_ij / (c_i * c_j)` com inteiros e uma divisão, para os empates de E saírem bit a bit iguais. A ordenação precisa usar comparação exata, sem arredondar E antes de ordenar.
3. **Todas as formas como nós.** O grafo do Louvain precisa receber as formas selecionadas como nós antes das arestas, para a comunidade de 1 forma existir. A comunidade de 1 forma fica fora do diagrama e listada em `nos`.
4. **Escolha do critério de mediana.** O fixture traz os dois. O teste do quadrante da comunidade 3 só passa com o critério que o orquestrador fixar.
5. **Partição dada.** O teste das medidas usa `particao.csv` e não roda Louvain. O teste do Louvain é separado e confere `particao.csv` contra o `networkx` instalado.
6. **Sem corpus.** Nenhum texto real, nenhum dado de paciente, nenhum identificador em qualquer arquivo desta pasta.
