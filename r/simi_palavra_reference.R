#!/usr/bin/env Rscript
# Referencia da rede de uma palavra da similitude (B3-3), so para regenerar
# fixture. Nenhuma etapa do pipeline roda este script.
#
# Reproduz o caminho do IRaMuTeQ 0.8a7 para a rede de uma palavra:
#   1. PrintRScript.py:845-860: a matriz do indice passa por
#      as.matrix(stats::as.dist(mat, diag = TRUE, upper = TRUE)) (fica so o
#      triangulo inferior, diagonal 0) e os NA viram 0.
#   2. Rscripts/simi.R:407-412 (graph.word, abaixo): so a linha e a coluna da
#      forma escolhida ficam na matriz.
#   3. PrintRScript.py:867-878: tira as colunas e as linhas zeradas.
#   4. do.simi (simi.R:136-170): graph.adjacency(mode = "lower", weighted =
#      TRUE), arvore maxima opcional pela arvore minima sobre 1/w (cooc) ou
#      1 - w (demais), com o peso desfeito depois, e o limiar opcional.
# O passo 1 nao aplica o tratamento de Inf e -Inf do IRaMuTeQ, porque as
# matrizes de entrada nao tem valor infinito (o script para se tiver).
#
# Uso, a partir da raiz do repositorio:
#   LC_ALL=en_US.UTF-8 /usr/local/bin/Rscript r/simi_palavra_reference.R
# Uso alternativo: Rscript r/simi_palavra_reference.R <pasta>, para gerar
# numa pasta de rascunho.
#
# Entrada (congelada), em tests/fixtures/similitude/:
#   palavra_casos.csv (caso;arquivo;metodo;forma;seuil): arquivo e o nome, sem
#     .csv, de uma matriz forma x forma (separador ;), metodo e "cooc" ou
#     "outro" (qualquer indice que nao seja a coocorrencia), seuil e NA
#     quando desligado.
# Saida, para cada caso e para cada grafo (completo e arvore):
#   pal_<caso>_<grafo>_arestas.csv (forma_i;forma_j;peso): arestas do
#     g.toplot na ordem do R, peso com 17 algarismos.
#   pal_<caso>_<grafo>_vizinhos.csv (vizinho;peso): vizinhos da forma, na
#     ordem dos vertices do grafo.
# e, para todos os casos juntos:
#   pal_medidas.csv (caso;grafo;forma;n_vertices;n_arestas;vizinhos;grau;
#     forca): grau e forca (soma dos pesos) da forma no g.toplot.
#   pal_erros.csv (caso;grafo;mensagem): casos em que a forma nao chega ao
#     g.toplot (sem nenhuma associacao, ou tirada pelo limiar). A mensagem e
#     deste script: o codigo oficial literal, sem a verificacao, devolve um
#     grafo de 0 vertices na forma sem associacao (conferido), e o erro vem
#     depois, em outra etapa.
#
# IRaMuTeQ 0.8a7, Pierre Ratinaud, GPL: graph.word abaixo. Em tirar_zeradas, o
# drop = FALSE nao existe no oficial (a matriz da rede de uma palavra nunca
# fica com uma coluna so, entao o resultado e o mesmo).

suppressMessages(library(igraph))

argumentos <- commandArgs(trailingOnly = TRUE)
pasta <- if (length(argumentos) >= 1) argumentos[[1]] else
  file.path("tests", "fixtures", "similitude")

formatar <- function(x) sprintf("%.17g", x)

# ---- graph.word de Rscripts/simi.R:407-412, IRaMuTeQ 0.8a7, Pierre ----
# ---- Ratinaud, GPL (copiada sem alteracao de logica) ----
graph.word <- function(mat.simi, index) {
    nm <- matrix(0, ncol = ncol(mat.simi), nrow=nrow(mat.simi), dimnames=list(row.names(mat.simi), colnames(mat.simi)))
    nm[,index] <- mat.simi[,index]
    nm[index,] <- mat.simi[index,]
    nm
}
# ---- fim da funcao do simi.R oficial ----

# PrintRScript.py:845-848: triangulo inferior, diagonal 0, NA vira 0.
preparar_matriz <- function(d) {
  mat <- as.matrix(d)
  mat <- as.matrix(stats::as.dist(mat, diag = TRUE, upper = TRUE))
  mat[is.na(mat)] <- 0
  stopifnot(all(is.finite(mat)))
  mat
}

# PrintRScript.py:867-878, sem as linhas que mexem em dm.
tirar_zeradas <- function(mat, index) {
  mat <- graph.word(mat, index)
  cs <- colSums(mat)
  if (length(which(cs == 0))) mat <- mat[, -which(cs == 0), drop = FALSE]
  rs <- rowSums(mat)
  if (length(which(rs == 0))) mat <- mat[-which(rs == 0), , drop = FALSE]
  mat
}

# do.simi (Rscripts/simi.R:136-170) ate o g.toplot, como no script do
# edge betweenness do B3-2.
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

casos <- read.csv(file.path(pasta, "palavra_casos.csv"), sep = ";",
                  stringsAsFactors = FALSE)
medidas <- list()
erros <- list()

for (k in seq_len(nrow(casos))) {
  caso <- casos$caso[k]
  forma <- casos$forma[k]
  d <- read.csv(file.path(pasta, sprintf("%s.csv", casos$arquivo[k])),
                sep = ";", row.names = 1, check.names = FALSE,
                encoding = "UTF-8")
  mat0 <- preparar_matriz(d)
  index <- which(colnames(mat0) == forma)
  stopifnot(length(index) == 1)
  for (grafo in c("completo", "arvore")) {
    resultado <- tryCatch({
      mat <- tirar_zeradas(mat0, index)
      if (!(forma %in% colnames(mat))) {
        stop("a forma nao tem associacao com nenhuma outra")
      }
      g <- do_simi_toplot(mat, casos$metodo[k], grafo == "arvore",
                          casos$seuil[k])
      if (!(forma %in% V(g)$name)) {
        stop("o limiar tira a forma da rede")
      }
      g
    }, error = function(e) e)
    if (inherits(resultado, "error")) {
      msg <- gsub("[;\r\n]+", " ", conditionMessage(resultado))
      erros[[length(erros) + 1]] <- data.frame(
        caso = caso, grafo = grafo, mensagem = msg, stringsAsFactors = FALSE)
      cat(sprintf("%s %s: erro (%s)\n", caso, grafo, msg))
      next
    }
    g <- resultado
    pesos <- E(g)$weight
    el <- as_edgelist(g, names = TRUE)
    write.table(data.frame(forma_i = el[, 1], forma_j = el[, 2],
                           peso = formatar(pesos)),
                file.path(pasta, sprintf("pal_%s_%s_arestas.csv", caso, grafo)),
                sep = ";", row.names = FALSE, quote = FALSE)
    viz <- names(neighbors(g, forma))
    pviz <- vapply(viz, function(v) {
      pesos[get_edge_ids(g, c(forma, v))]
    }, numeric(1))
    write.table(data.frame(vizinho = viz, peso = formatar(unname(pviz)),
                           stringsAsFactors = FALSE),
                file.path(pasta, sprintf("pal_%s_%s_vizinhos.csv", caso, grafo)),
                sep = ";", row.names = FALSE, quote = FALSE)
    grau <- as.integer(degree(g)[forma])
    forca <- unname(strength(g, weights = E(g)$weight)[forma])
    medidas[[length(medidas) + 1]] <- data.frame(
      caso = caso, grafo = grafo, forma = forma, n_vertices = vcount(g),
      n_arestas = ecount(g), vizinhos = length(viz), grau = grau,
      forca = formatar(forca), stringsAsFactors = FALSE)
    cat(sprintf("%s %s: %d vertices, %d arestas, grau %d, forca %.6f\n", caso,
                grafo, vcount(g), ecount(g), grau, forca))
  }
}
write.table(do.call(rbind, medidas), file.path(pasta, "pal_medidas.csv"),
            sep = ";", row.names = FALSE, quote = FALSE)
erros_df <- if (length(erros)) do.call(rbind, erros) else
  data.frame(caso = character(0), grafo = character(0),
             mensagem = character(0))
write.table(erros_df, file.path(pasta, "pal_erros.csv"), sep = ";",
            row.names = FALSE, quote = FALSE)
cat(sprintf("igraph %s, %s\n", as.character(packageVersion("igraph")),
            R.version.string))
