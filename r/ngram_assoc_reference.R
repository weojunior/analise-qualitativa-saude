#!/usr/bin/env Rscript
# Referencia dos indices de associacao de bigramas e trigramas (B3-5).
#
# Le a sequencia de formas por UCE de tests/fixtures/ngramas/entrada_formas.csv
# (colunas uce;posicao;forma, ja tokenizada, sem depender do pipeline) e grava
# tests/fixtures/ngramas/bigramas.csv e trigramas.csv.
#
# Uso: Rscript r/ngram_assoc_reference.R [<pasta_do_fixture>]
#   Sem argumento, usa tests/fixtures/ngramas ao lado deste script.
#
# Tudo e calculado por laco explicito, sem pacote de colocacao e sem pacote
# algum alem do R base. A sequencia e a de extras.ngram_counts: janela
# deslizante DENTRO de cada UCE, sem atravessar a fronteira entre UCEs. Uma UCE
# com menos de n formas nao gera n-grama.
#
# Bigramas (x seguido de y; a ordem importa):
#   N      = numero de posicoes de bigrama no corpus
#   f_xy   = contagem do bigrama
#   f_x_   = quantas vezes x ABRE um bigrama (1a posicao)
#   f__y   = quantas vezes y FECHA um bigrama (2a posicao)
#   pmi    = log2(f_xy * N / (f_x_ * f__y))
#   g2     = 2 * soma O ln(O / E) sobre a tabela 2x2
#            O11 = f_xy, O12 = f_x_ - f_xy, O21 = f__y - f_xy,
#            O22 = N - O11 - O12 - O21
#            E_ij = (soma da linha i) (soma da coluna j) / N, ln natural,
#            termo com O = 0 vale 0 (0 ln 0 = 0)
# Trigramas (x, y, z):
#   N      = numero de posicoes de trigrama no corpus
#   f_xyz  = contagem do trigrama
#   f_x__  = vezes que x abre um trigrama (1a posicao)
#   f__y_  = vezes que y esta no meio de um trigrama (2a posicao)
#   f___z  = vezes que z fecha um trigrama (3a posicao)
#   pmi    = log2(f_xyz * N^2 / (f_x__ * f__y_ * f___z))
#   Sem g2 (exigiria tabela 2x2x2, fora do escopo).
#
# Formato de saida: separador ";", ponto decimal, cabecalho na primeira linha,
# 17 algarismos significativos (sprintf("%.17g")) em todo valor numerico (as
# contagens saem como inteiros, ex.: "7"), -0 gravado como 0. Linhas em ordem
# de byte (method = "radix", ordem de C) do n-grama, escrito com as formas
# separadas por um espaco, como a coluna "ngrama" do run_extras.py.

# ---- Constantes ----
SEP_INTERNO <- "\t"   # separa as formas na chave interna de contagem
SEP_SAIDA <- " "      # separa as formas na coluna "ngrama" da saida
ARQ_ENTRADA <- "entrada_formas.csv"
ARQ_BIGRAMAS <- "bigramas.csv"
ARQ_TRIGRAMAS <- "trigramas.csv"

formatar <- function(x) {
    x <- as.numeric(x) + 0  # + 0 troca -0 por 0
    ifelse(is.nan(x), "NaN",
           ifelse(is.na(x), "NA", sprintf("%.17g", x)))
}

# Soma 1 ao contador `chave` de um ambiente (tabela hash).
incrementar <- function(env, chave) {
    atual <- get0(chave, envir = env, inherits = FALSE, ifnotfound = 0L)
    assign(chave, atual + 1L, envir = env)
}

contar <- function(env, chave) {
    get0(chave, envir = env, inherits = FALSE, ifnotfound = 0L)
}

# Termo O ln(O / E) da estatistica G2, com 0 ln 0 = 0.
termo_g2 <- function(o, e) {
    if (o == 0) return(0)
    o * log(o / e)
}

gravar_csv <- function(cabecalho, linhas, caminho) {
    con <- file(caminho, open = "wb", encoding = "UTF-8")
    writeLines(c(paste(cabecalho, collapse = ";"), linhas), con, sep = "\n")
    close(con)
}

ler_sequencias <- function(caminho) {
    d <- read.csv2(caminho, header = TRUE, colClasses = "character",
                   encoding = "UTF-8", quote = "", comment.char = "")
    if (!identical(names(d), c("uce", "posicao", "forma"))) {
        stop("Cabecalho inesperado em ", caminho)
    }
    if (any(grepl("[ \t;]", d$forma))) {
        stop("Forma com espaco, tabulacao ou ponto e virgula em ", caminho)
    }
    d$posicao <- as.integer(d$posicao)
    d <- d[order(d$uce, d$posicao, method = "radix"), ]
    split(d$forma, factor(d$uce, levels = unique(d$uce)))
}

# ---- Bigramas ----
calcular_bigramas <- function(sequencias) {
    freq <- new.env(hash = TRUE)   # f_xy
    abre <- new.env(hash = TRUE)   # f_x_
    fecha <- new.env(hash = TRUE)  # f__y
    chaves <- character(0)
    n_total <- 0L
    for (seq_uce in sequencias) {
        tam <- length(seq_uce)
        if (tam < 2) next
        for (i in 1:(tam - 1)) {
            x <- seq_uce[i]
            y <- seq_uce[i + 1]
            chave <- paste(x, y, sep = SEP_INTERNO)
            if (contar(freq, chave) == 0L) chaves <- c(chaves, chave)
            incrementar(freq, chave)
            incrementar(abre, x)
            incrementar(fecha, y)
            n_total <- n_total + 1L
        }
    }
    nomes <- gsub(SEP_INTERNO, SEP_SAIDA, chaves, fixed = TRUE)
    ordem <- order(nomes, method = "radix")
    linhas <- character(length(chaves))
    resumo <- numeric(0)
    for (k in seq_along(ordem)) {
        chave <- chaves[ordem[k]]
        partes <- strsplit(chave, SEP_INTERNO, fixed = TRUE)[[1]]
        f_xy <- contar(freq, chave)
        f_x <- contar(abre, partes[1])
        f_y <- contar(fecha, partes[2])
        pmi <- log2(f_xy * n_total / (f_x * f_y))
        # Tabela 2x2 observada e esperada pela margem
        o11 <- f_xy
        o12 <- f_x - f_xy
        o21 <- f_y - f_xy
        o22 <- n_total - o11 - o12 - o21
        lin1 <- o11 + o12
        lin2 <- o21 + o22
        col1 <- o11 + o21
        col2 <- o12 + o22
        g2 <- 2 * (termo_g2(o11, lin1 * col1 / n_total) +
                   termo_g2(o12, lin1 * col2 / n_total) +
                   termo_g2(o21, lin2 * col1 / n_total) +
                   termo_g2(o22, lin2 * col2 / n_total))
        linhas[k] <- paste(c(nomes[ordem[k]],
                             formatar(c(n_total, f_xy, f_x, f_y, pmi,
                                        o11, o12, o21, o22, g2))),
                           collapse = ";")
    }
    list(
        cabecalho = c("ngrama", "N", "f_xy", "f_x_", "f__y", "pmi",
                      "o11", "o12", "o21", "o22", "g2"),
        linhas = linhas, n_total = n_total
    )
}

# ---- Trigramas ----
calcular_trigramas <- function(sequencias) {
    freq <- new.env(hash = TRUE)   # f_xyz
    abre <- new.env(hash = TRUE)   # f_x__
    meio <- new.env(hash = TRUE)   # f__y_
    fecha <- new.env(hash = TRUE)  # f___z
    chaves <- character(0)
    n_total <- 0L
    for (seq_uce in sequencias) {
        tam <- length(seq_uce)
        if (tam < 3) next
        for (i in 1:(tam - 2)) {
            x <- seq_uce[i]
            y <- seq_uce[i + 1]
            z <- seq_uce[i + 2]
            chave <- paste(x, y, z, sep = SEP_INTERNO)
            if (contar(freq, chave) == 0L) chaves <- c(chaves, chave)
            incrementar(freq, chave)
            incrementar(abre, x)
            incrementar(meio, y)
            incrementar(fecha, z)
            n_total <- n_total + 1L
        }
    }
    nomes <- gsub(SEP_INTERNO, SEP_SAIDA, chaves, fixed = TRUE)
    ordem <- order(nomes, method = "radix")
    linhas <- character(length(chaves))
    for (k in seq_along(ordem)) {
        chave <- chaves[ordem[k]]
        partes <- strsplit(chave, SEP_INTERNO, fixed = TRUE)[[1]]
        f_xyz <- contar(freq, chave)
        f_x <- contar(abre, partes[1])
        f_y <- contar(meio, partes[2])
        f_z <- contar(fecha, partes[3])
        pmi <- log2(f_xyz * n_total * n_total / (f_x * f_y * f_z))
        linhas[k] <- paste(c(nomes[ordem[k]],
                             formatar(c(n_total, f_xyz, f_x, f_y, f_z, pmi))),
                           collapse = ";")
    }
    list(
        cabecalho = c("ngrama", "N", "f_xyz", "f_x__", "f__y_", "f___z", "pmi"),
        linhas = linhas, n_total = n_total
    )
}

# ---- Programa principal ----
args <- commandArgs(trailingOnly = FALSE)
arq <- sub("^--file=", "", args[grep("^--file=", args)])
pasta <- commandArgs(trailingOnly = TRUE)
if (length(pasta) >= 1) {
    pasta <- pasta[[1]]
} else {
    pasta <- file.path(dirname(normalizePath(arq)), "..", "tests",
                       "fixtures", "ngramas")
}
pasta <- normalizePath(pasta, mustWork = TRUE)

cat(sprintf("R %s\n", as.character(getRversion())))
sequencias <- ler_sequencias(file.path(pasta, ARQ_ENTRADA))
cat(sprintf("%d UCEs, %d formas no total\n", length(sequencias),
            sum(lengths(sequencias))))

bi <- calcular_bigramas(sequencias)
gravar_csv(bi$cabecalho, bi$linhas, file.path(pasta, ARQ_BIGRAMAS))
cat(sprintf("bigramas: N = %d, %d distintos\n", bi$n_total, length(bi$linhas)))

tri <- calcular_trigramas(sequencias)
gravar_csv(tri$cabecalho, tri$linhas, file.path(pasta, ARQ_TRIGRAMAS))
cat(sprintf("trigramas: N = %d, %d distintos\n", tri$n_total,
            length(tri$linhas)))
cat("\nNGRAM_ASSOC_REFERENCE_OK\n")
