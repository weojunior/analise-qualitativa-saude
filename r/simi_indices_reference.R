#!/usr/bin/env Rscript
# Referencia dos indices de associacao da similitude (B3-1).
#
# Le matrizes binarias sinteticas UCE x forma de tests/fixtures/similitude/
# (<nome>_dtm.csv) e grava, para cada matriz e cada indice, uma matriz forma x
# forma em tests/fixtures/similitude/<nome>_<indice>.csv.
#
# Uso: Rscript r/simi_indices_reference.R [<pasta_do_fixture>]
#   Sem argumento, usa tests/fixtures/similitude ao lado deste script.
#
# Formato de saida: separador ";", ponto decimal, cabecalho "forma;<formas>",
# 17 algarismos significativos (sprintf("%.17g")), NA como "NA", NaN como
# "NaN", Inf como "Inf" e -Inf como "-Inf". Valores CRUS: o tratamento do
# IRaMuTeQ (NA -> 0, Inf -> maximo + 1, -Inf -> 0) nao e aplicado.
#
# Indices do proxy (chamada igual a do IRaMuTeQ 0.8a7, PrintRScript.py:801-870,
# simil(dm, method = M, diag = TRUE, upper = TRUE, by_rows = FALSE)),
# convertidos com as.matrix(). Diagonal: o proxy deixa NA na diagonal de
# as.matrix.simil (argumento diag = NA), nao calcula a auto-similaridade. O
# IRaMuTeQ troca esse NA por 0 depois. O proxy usa n = nrow(dm) (numero de
# UCEs) para o d da tabela 2x2. O make.d do simi.R usa ncol e nao e usado.
#
# binomial: binom.sim do Rscripts/simi.R oficial, reproduzido abaixo.
# binomial_log: -pbinom(a - 1, n, p, lower.tail = FALSE, log.p = TRUE), com
#   p = (cs_i / n) * (cs_j / n); 0 quando a = 0. Mesmo molde do binom.sim.
# Os dois so preenchem o triangulo inferior (linha j > coluna i). A diagonal e
# o triangulo superior ficam em 0, como no binom.sim oficial.
# binomial_z: (a - E) / sqrt(Var), com E = n p e Var = E (1 - p), p como
#   acima; 0 quando Var = 0. Formula escrita aqui de forma independente da
#   implementacao Python (ideia do labiia_lex 1.20.1). Matriz cheia, simetrica,
#   com diagonal 0.
# cooccurrence: make.a(dm), incluida so como insumo de conferencia.

suppressWarnings(suppressMessages(library(proxy)))

# Nomes aceitos pelo proxy 0.4.27 (pr_DB), na ordem de functions.py:47 do
# IRaMuTeQ 0.8a7. "pourcentage de cooccurrence" e calculado como Russel.
INDICES_PROXY <- c(
  "Russel", "Jaccard", "Kulczynski1", "Kulczynski2", "Mountford", "Fager",
  "simple matching", "Hamman", "Faith", "Tanimoto", "Dice", "Phi", "Stiles",
  "Michael", "Mozley", "Yule", "Yule2", "Ochiai", "Simpson", "Braun-Blanquet",
  "Chi-squared", "Phi-squared", "Tschuprow", "Cramer", "Pearson"
)
MATRIZES <- c("pequena", "saturacao", "grande")

# ---- Funcoes de Rscripts/simi.R, IRaMuTeQ 0.8a7, Pierre Ratinaud, GPL ----
# (make.a, make.bin e binom.sim reproduzidas sem alteracao de logica)
make.a <- function(x) {
    a  <- t(x) %*% (x)
    a
}

make.bin <- function(cs, a, i, j, nb) {
    if (a[i, j] >= 1) {
        ab <- a[i, j] - 1
        res <- binom.test(ab, nb, (cs[i]/nb) * (cs[j]/nb), "less")
    } else {
        res <- NULL
        res$p.value <- 0
    }
    res$p.value
}

binom.sim <- function(x) {
    a <- make.a(x)
    n <- nrow(x)
    cs <- colSums(x)
    mat <- matrix(0,ncol(x),ncol(x))
    colnames(mat)<-colnames(a)
    rownames(mat)<-rownames(a)
    for (i in 1:(ncol(x)-1)) {
        for (j in (i+1):ncol(x)) {
            mat[j,i] <- make.bin(cs, a, i, j , n)
        }
    }
    mat
}
# ---- fim das funcoes do simi.R oficial ----

# Versao em log, mesmo molde (triangulo inferior, 0 quando a = 0).
binomial.log <- function(x) {
    a <- make.a(x)
    n <- nrow(x)
    cs <- colSums(x)
    mat <- matrix(0, ncol(x), ncol(x))
    colnames(mat) <- colnames(a)
    rownames(mat) <- rownames(a)
    for (i in 1:(ncol(x) - 1)) {
        for (j in (i + 1):ncol(x)) {
            if (a[i, j] >= 1) {
                p <- (cs[i] / n) * (cs[j] / n)
                mat[j, i] <- -pbinom(a[i, j] - 1, n, p,
                                     lower.tail = FALSE, log.p = TRUE)
            }
        }
    }
    mat
}

# Escore z da coocorrencia contra a esperada sob independencia.
binomial.z <- function(x) {
    a <- make.a(x)
    n <- nrow(x)
    cs <- colSums(x)
    mat <- matrix(0, ncol(x), ncol(x))
    colnames(mat) <- colnames(a)
    rownames(mat) <- rownames(a)
    for (i in seq_len(ncol(x))) {
        for (j in seq_len(ncol(x))) {
            if (i == j) next
            p <- (cs[i] / n) * (cs[j] / n)
            esperada <- n * p
            variancia <- esperada * (1 - p)
            if (variancia > 0) {
                mat[i, j] <- (a[i, j] - esperada) / sqrt(variancia)
            }
        }
    }
    mat
}

formatar <- function(x) {
    x <- as.numeric(x) + 0  # + 0 troca -0 por 0
    ifelse(is.nan(x), "NaN",
           ifelse(is.na(x), "NA", sprintf("%.17g", x)))
}

gravar_matriz <- function(m, caminho) {
    linhas <- c(
        paste(c("forma", colnames(m)), collapse = ";"),
        vapply(seq_len(nrow(m)), function(i) {
            paste(c(rownames(m)[i], formatar(m[i, ])), collapse = ";")
        }, character(1))
    )
    con <- file(caminho, open = "wb", encoding = "UTF-8")
    writeLines(linhas, con, sep = "\n")
    close(con)
}

slug <- function(nome) gsub("[ -]", "_", tolower(nome))

resumir <- function(m) {
    fora <- m[row(m) != col(m)]
    sprintf("NA=%d NaN=%d Inf=%d -Inf=%d",
            sum(is.na(fora) & !is.nan(fora)), sum(is.nan(fora)),
            sum(fora == Inf, na.rm = TRUE), sum(fora == -Inf, na.rm = TRUE))
}

# ---- Programa principal ----
args <- commandArgs(trailingOnly = FALSE)
arq <- sub("^--file=", "", args[grep("^--file=", args)])
pasta <- commandArgs(trailingOnly = TRUE)
if (length(pasta) >= 1) {
    pasta <- pasta[[1]]
} else {
    pasta <- file.path(dirname(normalizePath(arq)), "..", "tests",
                       "fixtures", "similitude")
}
pasta <- normalizePath(pasta, mustWork = TRUE)

cat(sprintf("R %s, proxy %s\n", as.character(getRversion()),
            as.character(packageVersion("proxy"))))
ausentes <- setdiff(INDICES_PROXY, proxy::pr_DB$get_entry_names())
if (length(ausentes)) stop("Indices ausentes no proxy: ",
                           paste(ausentes, collapse = ", "))

for (nome in MATRIZES) {
    entrada <- file.path(pasta, paste0(nome, "_dtm.csv"))
    d <- read.csv2(entrada, header = TRUE, row.names = 1, check.names = FALSE,
                   encoding = "UTF-8")
    dm <- as.matrix(d)
    storage.mode(dm) <- "integer"
    if (!all(dm %in% c(0L, 1L))) stop("Matriz nao binaria: ", entrada)
    if (any(colSums(dm) == 0)) stop("Forma sem nenhuma UCE: ", entrada)
    n <- nrow(dm)
    cat(sprintf("\n== %s: %d UCEs x %d formas ==\n", nome, n, ncol(dm)))

    saidas <- list(cooccurrence = make.a(dm))
    for (ind in INDICES_PROXY) {
        avisos <- character(0)
        s <- withCallingHandlers(
            simil(dm, method = ind, diag = TRUE, upper = TRUE, by_rows = FALSE),
            warning = function(w) {
                avisos <<- c(avisos, conditionMessage(w))
                invokeRestart("muffleWarning")
            })
        saidas[[slug(ind)]] <- as.matrix(s)
        if (length(avisos)) {
            cat(sprintf("  aviso do proxy em %s: %s\n", ind,
                        paste(unique(avisos), collapse = " | ")))
        }
    }
    bin <- binom.sim(dm)
    saidas[["binomial"]] <- bin
    saidas[["binomial_log"]] <- binomial.log(dm)
    saidas[["binomial_z"]] <- binomial.z(dm)

    for (k in names(saidas)) {
        gravar_matriz(saidas[[k]], file.path(pasta, paste0(nome, "_", k, ".csv")))
        cat(sprintf("  %-18s %s\n", k, resumir(saidas[[k]])))
    }

    a <- make.a(dm)
    inf <- lower.tri(a)
    pos <- inf & a > 0
    sat <- pos & bin == 1
    cat(sprintf("  pares com coocorrencia positiva: %d de %d\n",
                sum(pos), sum(inf)))
    cat(sprintf("  pares com coocorrencia positiva e binom.sim == 1: %d\n",
                sum(sat)))
    if (any(sat)) {
        idx <- which(sat, arr.ind = TRUE)
        for (r in seq_len(nrow(idx))) {
            cat(sprintf("    %s x %s (a = %d)\n", rownames(a)[idx[r, 1]],
                        colnames(a)[idx[r, 2]], a[idx[r, 1], idx[r, 2]]))
        }
    }
    prox <- pos & bin > 0.999999999 & bin < 1
    cat(sprintf("  pares positivos com binom.sim em (0.999999999, 1): %d\n",
                sum(prox)))
}
cat("\nSIMI_INDICES_REFERENCE_OK\n")
