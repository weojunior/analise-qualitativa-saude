#!/usr/bin/env Rscript
# Referencia do edge betweenness da similitude (B3-2), so para regenerar fixture.
# Nenhuma etapa do pipeline roda este script.
#
# O IRaMuTeQ 0.8a7 (Rscripts/simi.R, do.simi, de Pierre Ratinaud, GPL) chama
# edge.betweenness.community(g.toplot) sem o argumento weights. No igraph do R,
# cluster_edge_betweenness usa entao o atributo weight do grafo como comprimento
# da aresta nos caminhos minimos, e a modularidade que escolhe o corte tambem e
# ponderada. Este script faz a mesma chamada sobre grafos sinteticos.
#
# Uso, a partir da raiz do repositorio:
#   LC_ALL=en_US.UTF-8 /usr/local/bin/Rscript r/simi_edge_betweenness_reference.R
#
# Entrada (congelada): tests/fixtures/similitude/eb_grafos.csv (nome;n_vertices)
# e eb_<nome>_arestas.csv (i;j;peso, vertices a partir de 0, na ordem das arestas).
# Saida, para cada grafo: eb_<nome>_particao.csv (vertice;comunidade),
# eb_<nome>_remocao.csv (passo;aresta, arestas a partir de 0) e
# eb_<nome>_modularidade.csv (modularidade da particao, 17 algarismos).

suppressMessages(library(igraph))

pasta <- file.path("tests", "fixtures", "similitude")
grafos <- read.csv(file.path(pasta, "eb_grafos.csv"), sep = ";",
                   stringsAsFactors = FALSE)

for (k in seq_len(nrow(grafos))) {
  nome <- grafos$nome[k]
  n <- grafos$n_vertices[k]
  e <- read.csv(file.path(pasta, sprintf("eb_%s_arestas.csv", nome)), sep = ";")
  g <- make_empty_graph(n = n, directed = FALSE)
  g <- add_edges(g, as.vector(t(cbind(e$i + 1, e$j + 1))), weight = e$peso)
  # o igraph avisa que escolhe a particao pela maior modularidade; e o esperado
  com <- suppressWarnings(cluster_edge_betweenness(g))
  write.table(data.frame(vertice = 0:(n - 1), comunidade = membership(com)),
              file.path(pasta, sprintf("eb_%s_particao.csv", nome)),
              sep = ";", row.names = FALSE, quote = FALSE)
  write.table(data.frame(passo = seq_along(com$removed.edges),
                         aresta = com$removed.edges - 1),
              file.path(pasta, sprintf("eb_%s_remocao.csv", nome)),
              sep = ";", row.names = FALSE, quote = FALSE)
  writeLines(c("modularidade", sprintf("%.17g", max(com$modularity))),
             file.path(pasta, sprintf("eb_%s_modularidade.csv", nome)))
  cat(sprintf("%s: %d comunidades, modularidade %.6f\n", nome,
              length(unique(membership(com))), max(com$modularity)))
}
cat(sprintf("igraph %s, %s\n", as.character(packageVersion("igraph")),
            R.version.string))
