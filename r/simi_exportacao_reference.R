#!/usr/bin/env Rscript
# Referencia da exportacao Pajek e GraphML da similitude (B3-4), so para
# conferir arquivos. Nenhuma etapa do pipeline roda este script.
#
# Reabre cada arquivo com igraph::read_graph (format = "pajek" para .net,
# format = "graphml" para .graphml) e imprime, num formato que se compara com
# diff ou com um parser simples, o numero de vertices e de arestas, os vertices
# com seus atributos e as arestas com o peso, tudo ordenado.
#
# Uso, a partir da raiz do repositorio:
#   LC_ALL=en_US.UTF-8 /usr/local/bin/Rscript r/simi_exportacao_reference.R [arquivo ...]
# Sem argumento, le tests/fixtures/similitude/exemplo_exportacao.net e
# exemplo_exportacao.graphml, feitos a mao para este script. O teste do
# pipeline gera os seus proprios arquivos (simi_graph.net e simi_graph.graphml)
# e roda este script sobre eles.
#
# Saida de cada arquivo:
#   arquivo, formato, vertices, arestas, dirigido, atributos de vertice e de
#   aresta que o igraph leu, a coluna usada como nome da forma e a usada como
#   peso, depois as secoes [vertices] e [arestas].
# Nome da forma: o primeiro atributo existente entre forma, label, name e id.
# Peso: weight, se existir, senao peso. Pesos com sprintf("%.17g"), NaN como
# "NaN". Vertices ordenados pelo nome (bytes, sort radix), arestas pelo par de
# nomes ordenado e depois pelo peso. Os demais atributos de vertice (menos o
# id tecnico) saem como chave=valor depois do nome, em ordem alfabetica da chave.

suppressMessages(library(igraph))

# em locale nao UTF-8 o cat() escapa os acentos (<U+00E7>) e a saida muda
if (!l10n_info()[["UTF-8"]]) {
  stop("Rode com LC_ALL=en_US.UTF-8 (locale UTF-8 necessario).")
}

COLUNAS_NOME <- c("forma", "label", "name", "id")
COLUNAS_PESO <- c("weight", "peso")

formatar_numero <- function(x) {
  x <- as.numeric(x) + 0  # + 0 troca -0 por 0
  ifelse(is.nan(x) | is.na(x), "NaN", sprintf("%.17g", x))
}

texto_utf8 <- function(x) {
  x <- as.character(x)
  Encoding(x) <- "UTF-8"  # o arquivo e UTF-8, o igraph devolve sem marca
  x
}

valor_atributo <- function(x) {
  if (is.numeric(x)) formatar_numero(x) else texto_utf8(x)
}

descrever <- function(caminho) {
  formato <- if (grepl("\\.net$", caminho, ignore.case = TRUE)) "pajek" else
    if (grepl("\\.graphml$", caminho, ignore.case = TRUE)) "graphml" else
      stop("Extensao nao reconhecida: ", caminho)
  g <- read_graph(caminho, format = formato)
  atributos_v <- vertex_attr_names(g)
  atributos_e <- edge_attr_names(g)
  col_nome <- COLUNAS_NOME[COLUNAS_NOME %in% atributos_v][1]
  col_peso <- COLUNAS_PESO[COLUNAS_PESO %in% atributos_e][1]
  if (is.na(col_nome)) stop("Nenhum atributo de nome em ", caminho)

  nomes <- texto_utf8(vertex_attr(g, col_nome))
  cat(sprintf("arquivo: %s\n", caminho))
  cat(sprintf("formato: %s\n", formato))
  cat(sprintf("igraph: %s\n", as.character(packageVersion("igraph"))))
  cat(sprintf("vertices: %d\n", vcount(g)))
  cat(sprintf("arestas: %d\n", ecount(g)))
  cat(sprintf("dirigido: %s\n", is_directed(g)))
  cat(sprintf("atributos_vertice: %s\n", paste(atributos_v, collapse = ",")))
  cat(sprintf("atributos_aresta: %s\n", paste(atributos_e, collapse = ",")))
  cat(sprintf("coluna_nome: %s\n", col_nome))
  cat(sprintf("coluna_peso: %s\n", ifelse(is.na(col_peso), "(nenhuma)", col_peso)))

  extras <- sort(setdiff(atributos_v, c(col_nome, "id")), method = "radix")
  ordem <- order(nomes, method = "radix")
  cat("[vertices]\n")
  for (i in ordem) {
    pares <- vapply(extras, function(a) {
      sprintf("%s=%s", a, valor_atributo(vertex_attr(g, a)[i]))
    }, character(1))
    cat(paste(c(nomes[i], pares), collapse = ";"), "\n", sep = "")
  }

  cat("[arestas]\n")
  if (ecount(g) > 0) {
    ends <- as_edgelist(g, names = FALSE)
    a <- nomes[ends[, 1]]
    b <- nomes[ends[, 2]]
    pesos <- if (is.na(col_peso)) rep(NaN, ecount(g)) else
      as.numeric(edge_attr(g, col_peso))
    # cada aresta sai com os dois nomes em ordem de bytes
    de <- para <- character(length(a))
    for (k in seq_along(a)) {
      par <- sort(c(a[k], b[k]), method = "radix")
      de[k] <- par[1]
      para[k] <- par[2]
    }
    linhas <- data.frame(de = de, para = para, peso = formatar_numero(pesos),
                         stringsAsFactors = FALSE)
    linhas <- linhas[order(linhas$de, linhas$para, linhas$peso,
                           method = "radix"), ]
    cat(sprintf("%s;%s;%s\n", linhas$de, linhas$para, linhas$peso), sep = "")
  }
  cat("\n")
}

argumentos <- commandArgs(trailingOnly = TRUE)
if (length(argumentos) == 0) {
  pasta <- file.path("tests", "fixtures", "similitude")
  argumentos <- file.path(pasta, c("exemplo_exportacao.net",
                                   "exemplo_exportacao.graphml"))
}
cat(sprintf("%s\n\n", R.version.string))
for (caminho in argumentos) descrever(caminho)
