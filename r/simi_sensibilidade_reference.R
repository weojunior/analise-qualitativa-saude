#!/usr/bin/env Rscript
# Referencia da sensibilidade das comunidades da similitude (B3-3), so para
# regenerar fixture. Nenhuma etapa do pipeline roda este script.
#
# Para cada grafo ponderado sintetico e cada particao fixa, grava a
# modularidade ponderada (modularity(g, membership, weights = E(g)$weight)) e,
# para cada par de particoes, o NMI e o indice de Rand ajustado do igraph
# (compare(m1, m2, method = "nmi") e method = "adjusted.rand"). A particao de
# referencia de cada grafo e a de nome "referencia"; o teste usa as linhas em
# que a = referencia e confere a simetria com o resto.
#
# Uso, a partir da raiz do repositorio:
#   LC_ALL=en_US.UTF-8 /usr/local/bin/Rscript r/simi_sensibilidade_reference.R
# Uso alternativo: Rscript r/simi_sensibilidade_reference.R <pasta>, para
# gerar numa pasta de rascunho.
#
# Entrada (congelada), em tests/fixtures/similitude/:
#   sens_grafos.csv (nome;n_vertices)
#   sens_<nome>_arestas.csv (i;j;peso, vertices a partir de 0, na ordem em que
#     as arestas entram no grafo)
#   sens_<nome>_particoes.csv (particao;vertice;comunidade, rotulos inteiros
#     consecutivos a partir de 1, vertices a partir de 0)
# Saida, para cada grafo:
#   sens_<nome>_modularidade.csv (particao;modularidade)
#   sens_<nome>_comparacao.csv (a;b;nmi;ari), todos os pares ordenados,
#     inclusive a particao contra ela mesma.
# Numeros com sprintf("%.17g"); NaN sai como "NaN", NA como "NA".

suppressMessages(library(igraph))

argumentos <- commandArgs(trailingOnly = TRUE)
pasta <- if (length(argumentos) >= 1) argumentos[[1]] else
  file.path("tests", "fixtures", "similitude")

formatar <- function(x) sprintf("%.17g", x)

grafos <- read.csv(file.path(pasta, "sens_grafos.csv"), sep = ";",
                   stringsAsFactors = FALSE)

for (k in seq_len(nrow(grafos))) {
  nome <- grafos$nome[k]
  n <- grafos$n_vertices[k]
  e <- read.csv(file.path(pasta, sprintf("sens_%s_arestas.csv", nome)),
                sep = ";")
  g <- make_empty_graph(n = n, directed = FALSE)
  g <- add_edges(g, as.vector(t(cbind(e$i + 1, e$j + 1))), weight = e$peso)

  p <- read.csv(file.path(pasta, sprintf("sens_%s_particoes.csv", nome)),
                sep = ";", stringsAsFactors = FALSE)
  nomes <- unique(p$particao)
  membros <- lapply(nomes, function(nm) {
    q <- p[p$particao == nm, ]
    q <- q[order(q$vertice), ]
    stopifnot(identical(as.integer(q$vertice), 0:(n - 1L)))
    as.integer(q$comunidade)
  })
  names(membros) <- nomes
  stopifnot("referencia" %in% nomes)

  mod <- vapply(membros, function(m) {
    modularity(g, m, weights = E(g)$weight)
  }, numeric(1))
  write.table(data.frame(particao = nomes, modularidade = formatar(mod),
                         stringsAsFactors = FALSE),
              file.path(pasta, sprintf("sens_%s_modularidade.csv", nome)),
              sep = ";", row.names = FALSE, quote = FALSE)

  pares <- expand.grid(a = nomes, b = nomes, stringsAsFactors = FALSE)
  pares$nmi <- mapply(function(a, b) {
    compare(membros[[a]], membros[[b]], method = "nmi")
  }, pares$a, pares$b)
  pares$ari <- mapply(function(a, b) {
    compare(membros[[a]], membros[[b]], method = "adjusted.rand")
  }, pares$a, pares$b)
  pares$nmi <- formatar(pares$nmi)
  pares$ari <- formatar(pares$ari)
  write.table(pares,
              file.path(pasta, sprintf("sens_%s_comparacao.csv", nome)),
              sep = ";", row.names = FALSE, quote = FALSE)
  cat(sprintf("%s: %d vertices, %d arestas, %d particoes\n", nome, n,
              ecount(g), length(nomes)))
}
cat(sprintf("igraph %s, %s\n", as.character(packageVersion("igraph")),
            R.version.string))
