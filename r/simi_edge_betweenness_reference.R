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
#
# Segunda parte: casos que partem de uma matriz de indice, com o grafo montado
# como o do.simi monta (simi.R, linhas 136 a 170): graph.adjacency com
# mode = "lower", arvore maxima pela arvore minima sobre 1/w (coocorrencia) ou
# 1 - w (demais), peso desfeito depois, limiar opcional e edge betweenness sobre
# o g.toplot. Entrada (congelada): ds_casos.csv (caso;matriz;metodo;grafo;seuil,
# seuil NA quando desligado) e mat_<matriz>.csv (forma x forma, separador ;).
# Saida, para cada caso: ds_<caso>_arestas.csv (forma_i;forma_j;peso do
# g.toplot, na ordem das arestas) e ds_<caso>_particao.csv (forma;comunidade).
#
# Uso alternativo: Rscript r/simi_edge_betweenness_reference.R <pasta>, para
# gerar numa pasta de rascunho.

suppressMessages(library(igraph))

argumentos <- commandArgs(trailingOnly = TRUE)
pasta <- if (length(argumentos) >= 1) argumentos[[1]] else
  file.path("tests", "fixtures", "similitude")
grafos_path <- file.path(pasta, "eb_grafos.csv")
grafos <- if (file.exists(grafos_path)) {
  read.csv(grafos_path, sep = ";", stringsAsFactors = FALSE)
} else {
  data.frame(nome = character(0), n_vertices = integer(0))
}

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
# reproduz o do.simi do IRaMuTeQ 0.8a7 ate a escolha das comunidades
do_simi_toplot <- function(mat, metodo, arvore, seuil) {
  g1 <- graph_from_adjacency_matrix(mat, mode = "lower", weighted = TRUE)
  g_toplot <- g1
  if (arvore) {
    weori <- E(g1)$weight
    invw <- if (metodo == "cooc") 1 / weori else 1 - weori
    E(g1)$weight <- invw
    g_max <- mst(g1)
    if (metodo == "cooc") {
      E(g_max)$weight <- 1 / E(g_max)$weight
    } else {
      E(g_max)$weight <- 1 - E(g_max)$weight
    }
    g_toplot <- g_max
  }
  if (!is.na(seuil)) {
    if (seuil >= max(mat)) seuil <- -Inf
    tovire <- which(E(g_toplot)$weight <= seuil)
    g_toplot <- delete_edges(g_toplot, tovire)
    soltos <- which(degree(g_toplot) == 0)
    g_toplot <- delete_vertices(g_toplot, soltos)
  }
  g_toplot
}

casos_path <- file.path(pasta, "ds_casos.csv")
if (file.exists(casos_path)) {
  casos <- read.csv(casos_path, sep = ";", stringsAsFactors = FALSE)
  for (k in seq_len(nrow(casos))) {
    caso <- casos$caso[k]
    d <- read.csv(file.path(pasta, sprintf("mat_%s.csv", casos$matriz[k])),
                  sep = ";", row.names = 1, check.names = FALSE,
                  encoding = "UTF-8")
    mat <- as.matrix(d)
    g <- do_simi_toplot(mat, casos$metodo[k], casos$grafo[k] == "arvore",
                        casos$seuil[k])
    el <- as_edgelist(g, names = TRUE)
    write.table(data.frame(forma_i = el[, 1], forma_j = el[, 2],
                           peso = sprintf("%.17g", E(g)$weight)),
                file.path(pasta, sprintf("ds_%s_arestas.csv", caso)),
                sep = ";", row.names = FALSE, quote = FALSE)
    if (ecount(g) > 0) {
      com <- suppressWarnings(cluster_edge_betweenness(g))
      memb <- membership(com)
    } else {
      memb <- rep(1, vcount(g))
    }
    write.table(data.frame(forma = V(g)$name, comunidade = as.integer(memb)),
                file.path(pasta, sprintf("ds_%s_particao.csv", caso)),
                sep = ";", row.names = FALSE, quote = FALSE)
    cat(sprintf("%s: %d arestas, %d formas\n", caso, ecount(g), vcount(g)))
  }
}
cat(sprintf("igraph %s, %s\n", as.character(packageVersion("igraph")),
            R.version.string))
