#!/usr/bin/env Rscript
# Referencia da arvore maxima da similitude, so para regenerar fixture.
# Nenhuma etapa do pipeline roda este script.
#
# Reproduz o trecho do do.simi do IRaMuTeQ 0.8a7 (Rscripts/simi.R, linhas 136
# a 157, de Pierre Ratinaud, GPL) que monta a arvore maxima:
#   g1 <- graph.adjacency(mat.simi, mode = "lower", weighted = TRUE)
#   peso trocado por 1 / w (method = "cooc") ou 1 - w (demais indices)
#   g.max <- minimum.spanning.tree(g1)
#   troca desfeita: 1 / w ou 1 - w
# No igraph 2.3.1 o graph.adjacency e o minimum.spanning.tree sao nomes
# antigos do graph_from_adjacency_matrix e do mst, chamados aqui pelo nome
# novo. Com o atributo weight, o mst usa o algoritmo de Prim (conferido no
# corpo da funcao com body(mst)).
#
# Uso, a partir da raiz do repositorio:
#   LC_ALL=en_US.UTF-8 /usr/local/bin/Rscript r/simi_arvore_reference.R
#
# Entrada (congelada), na pasta do fixture:
#   arv_casos.csv (caso;metodo, metodo "cooc" ou "outro") e, para cada caso,
#   arv_<caso>_matriz.csv (forma x forma, separador ";", cabecalho
#   forma;<formas>, valores com 17 algarismos significativos).
# Saida, para cada caso: arv_<caso>_arestas.csv, com as arestas da arvore na
#   ordem em que o R as guarda (aresta;forma_i;forma_j;peso). aresta e o
#   indice da aresta no grafo g1, a partir de 0. forma_i e a forma de menor
#   indice. peso e o peso desfeito do g.max, com sprintf("%.17g").
#
# Leitura exata: o script confere que cada valor lido, escrito de novo com
# 17 algarismos, da o mesmo texto do arquivo. Assim o R e o Python partem do
# mesmo numero em ponto flutuante.
#
# Uso alternativo: Rscript r/simi_arvore_reference.R <pasta>, para gerar numa
# pasta de rascunho.

suppressMessages(library(igraph))

# em locale nao UTF-8 a leitura e a ordenacao dos nomes mudam
if (!l10n_info()[["UTF-8"]]) {
  stop("Rode com LC_ALL=en_US.UTF-8 (locale UTF-8 necessario).")
}

formatar <- function(x) {
  sprintf("%.17g", as.numeric(x) + 0)  # + 0 troca -0 por 0
}

ler_csv <- function(caminho) {
  read.csv(caminho, sep = ";", stringsAsFactors = FALSE, encoding = "UTF-8",
           colClasses = "character", check.names = FALSE)
}

ler_matriz <- function(caminho) {
  bruto <- ler_csv(caminho)
  formas <- bruto[[1]]
  texto <- as.matrix(bruto[, -1, drop = FALSE])
  m <- matrix(as.numeric(texto), nrow = nrow(texto),
              dimnames = list(formas, colnames(texto)))
  if (!identical(unname(formatar(m)), unname(as.vector(texto)))) {
    stop("Leitura inexata em ", caminho)
  }
  if (!identical(formas, colnames(m))) stop("Formas fora de ordem em ", caminho)
  m
}

arvore_do_simi <- function(m, metodo) {
  g1 <- graph_from_adjacency_matrix(m, mode = "lower", weighted = TRUE)
  ids <- seq_len(ecount(g1))
  E(g1)$id <- ids - 1
  w <- E(g1)$weight
  E(g1)$weight <- if (metodo == "cooc") 1 / w else 1 - w
  g_max <- mst(g1)
  wt <- E(g_max)$weight
  E(g_max)$weight <- if (metodo == "cooc") 1 / wt else 1 - wt
  el <- as_edgelist(g_max, names = TRUE)
  data.frame(aresta = E(g_max)$id, forma_i = el[, 1], forma_j = el[, 2],
             peso = formatar(E(g_max)$weight), stringsAsFactors = FALSE)
}

args <- commandArgs(trailingOnly = TRUE)
saida <- if (length(args) >= 1) args[[1]] else "tests/fixtures/similitude"
pasta <- "tests/fixtures/similitude"

casos <- ler_csv(file.path(pasta, "arv_casos.csv"))
for (k in seq_len(nrow(casos))) {
  caso <- casos$caso[[k]]
  metodo <- casos$metodo[[k]]
  if (!metodo %in% c("cooc", "outro")) stop("Metodo desconhecido: ", metodo)
  m <- ler_matriz(file.path(pasta, sprintf("arv_%s_matriz.csv", caso)))
  arestas <- arvore_do_simi(m, metodo)
  write.table(arestas, file.path(saida, sprintf("arv_%s_arestas.csv", caso)),
              sep = ";", row.names = FALSE, quote = FALSE,
              fileEncoding = "UTF-8")
}

cat(sprintf("%d casos gravados em %s\n", nrow(casos), saida))
cat(R.version.string, "\n")
cat("igraph", as.character(packageVersion("igraph")), "\n")
