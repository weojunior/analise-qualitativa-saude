#!/usr/bin/env Rscript
# Referencia das centralidades da similitude (B3-4), so para regenerar fixture.
# Nenhuma etapa do pipeline roda este script.
#
# O IRaMuTeQ 0.8a7 nao grava centralidades. A definicao do B3-4 e propria:
# grau, forca (soma dos pesos), intermediacao e proximidade sem peso, e
# autovetor com peso, todas pelo igraph. No igraph o peso de uma aresta e
# comprimento nos caminhos minimos, e na similitude o peso e similaridade
# (maior = mais perto). Por isso a intermediacao e a proximidade usam so a
# topologia (weights = NA), e o autovetor usa o peso como forca da ligacao.
#
# Chamadas (igraph 2.3.1, grafo nao dirigido):
#   degree(g)
#   strength(g, weights = E(g)$weight)
#   betweenness(g, weights = NA, normalized = TRUE)
#   closeness(g, weights = NA, normalized = TRUE)
#   eigen_centrality(g, weights = E(g)$weight, scale = TRUE)$vector
#
# Semente: o ARPACK do eigen_centrality parte de um vetor inicial sorteado pelo
# gerador do R. Sem semente, duas execucoes diferem na 15a casa nos nos
# conectados e no ruido (da ordem de 1e-17) dos nos fora do componente
# principal, e o shasum do arquivo muda. O script fixa set.seed(SEMENTE) antes
# de cada chamada. Os valores dos nos fora do componente principal nao sao
# zero exato, e o teste Python deve comparar o autovetor com tolerancia
# absoluta de 1e-10, nao relativa.
#
# Uso, a partir da raiz do repositorio:
#   LC_ALL=en_US.UTF-8 /usr/local/bin/Rscript r/simi_centralidades_reference.R
#
# Entrada (congelada), na pasta do fixture:
#   cent_grafos.csv (nome), cent_<nome>_vertices.csv (forma, na ordem fixa que
#   a saida repete) e cent_<nome>_arestas.csv (forma_i;forma_j;peso).
#   Os pesos sao multiplos de 0,25, exatos em ponto flutuante binario, para que
#   a leitura do R e a do Python deem o mesmo numero.
# Saida, para cada grafo: cent_<nome>_centralidades.csv, uma linha por forma na
#   ordem de cent_<nome>_vertices.csv, colunas
#   forma;grau;forca;intermediacao;proximidade;autovetor.
#   Separador ";", ponto decimal, sprintf("%.17g"), NaN como "NaN".
#
# Empate do maior autovalor (revisao 1 do B3-4): os grafos de
#   cent_empate_grafos.csv tem dois ou mais componentes com o mesmo maior
#   autovalor. Neles o autovetor do igraph depende do vetor inicial sorteado
#   pelo ARPACK, e o script grava, alem do cent_<nome>_centralidades.csv (com
#   a SEMENTE de sempre), o cent_<nome>_autovetor_sementes.csv, com o
#   autovetor para cada semente de SEMENTES_EMPATE (colunas forma e
#   semente_<s>). O arquivo documenta que o igraph nao tem resposta unica
#   nesse caso. Grau, forca, intermediacao e proximidade nao dependem dela.
#
# Uso alternativo: Rscript r/simi_centralidades_reference.R <pasta>, para gerar
# numa pasta de rascunho.

suppressMessages(library(igraph))

# em locale nao UTF-8 a leitura e a ordenacao dos nomes com acento mudam
if (!l10n_info()[["UTF-8"]]) {
  stop("Rode com LC_ALL=en_US.UTF-8 (locale UTF-8 necessario).")
}

SEMENTE <- 20261215L
SEMENTES_EMPATE <- c(1L, 2L, 7L, 99L, SEMENTE)

formatar <- function(x) {
  x <- as.numeric(x) + 0  # + 0 troca -0 por 0
  ifelse(is.nan(x), "NaN",
         ifelse(is.na(x), "NA", sprintf("%.17g", x)))
}

ler_csv <- function(caminho) {
  read.csv(caminho, sep = ";", stringsAsFactors = FALSE, encoding = "UTF-8",
           colClasses = "character", check.names = FALSE)
}

# captura os avisos do igraph e os devolve junto do valor
com_avisos <- function(expressao) {
  avisos <- character(0)
  valor <- withCallingHandlers(expressao, warning = function(w) {
    avisos <<- c(avisos, conditionMessage(w))
    invokeRestart("muffleWarning")
  })
  list(valor = valor, avisos = avisos)
}

argumentos <- commandArgs(trailingOnly = TRUE)
pasta <- if (length(argumentos) >= 1) argumentos[[1]] else
  file.path("tests", "fixtures", "similitude")

cat(sprintf("%s, igraph %s\n", R.version.string,
            as.character(packageVersion("igraph"))))
grafos <- ler_csv(file.path(pasta, "cent_grafos.csv"))
empates <- ler_csv(file.path(pasta, "cent_empate_grafos.csv"))

gravar <- function(saida, arquivo) {
  con <- file(file.path(pasta, arquivo), open = "wb", encoding = "UTF-8")
  writeLines(c(paste(names(saida), collapse = ";"),
               apply(saida, 1, paste, collapse = ";")), con, sep = "\n")
  close(con)
}

for (nome in c(grafos$nome, empates$nome)) {
  vertices <- ler_csv(file.path(pasta, sprintf("cent_%s_vertices.csv", nome)))
  arestas <- ler_csv(file.path(pasta, sprintf("cent_%s_arestas.csv", nome)))
  arestas$peso <- as.numeric(arestas$peso)
  g <- graph_from_data_frame(
    d = data.frame(from = arestas$forma_i, to = arestas$forma_j,
                   weight = arestas$peso, stringsAsFactors = FALSE),
    directed = FALSE,
    vertices = data.frame(name = vertices$forma, stringsAsFactors = FALSE))
  stopifnot(identical(V(g)$name, vertices$forma))

  grau <- degree(g)
  forca <- strength(g, weights = E(g)$weight)
  inter <- com_avisos(betweenness(g, weights = NA, normalized = TRUE))
  prox <- com_avisos(closeness(g, weights = NA, normalized = TRUE))
  set.seed(SEMENTE)
  auto <- com_avisos(eigen_centrality(g, weights = E(g)$weight,
                                      scale = TRUE)$vector)

  saida <- data.frame(forma = V(g)$name,
                      grau = formatar(grau),
                      forca = formatar(forca),
                      intermediacao = formatar(inter$valor),
                      proximidade = formatar(prox$valor),
                      autovetor = formatar(auto$valor),
                      stringsAsFactors = FALSE)
  gravar(saida, sprintf("cent_%s_centralidades.csv", nome))

  if (nome %in% empates$nome) {
    sementes <- data.frame(forma = V(g)$name, stringsAsFactors = FALSE)
    for (s in SEMENTES_EMPATE) {
      set.seed(s)
      sementes[[sprintf("semente_%d", s)]] <- formatar(suppressWarnings(
        eigen_centrality(g, weights = E(g)$weight, scale = TRUE)$vector))
    }
    gravar(sementes, sprintf("cent_%s_autovetor_sementes.csv", nome))
  }

  cat(sprintf("%s: %d vertices, %d arestas, conexo = %s\n", nome, vcount(g),
              ecount(g), is_connected(g)))
  for (qual in c("intermediacao", "proximidade", "autovetor")) {
    avisos <- get(c(intermediacao = "inter", proximidade = "prox",
                    autovetor = "auto")[[qual]])$avisos
    for (aviso in avisos) cat(sprintf("  aviso do igraph em %s: %s\n", qual, aviso))
  }
}
