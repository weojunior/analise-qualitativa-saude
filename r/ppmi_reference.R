#!/usr/bin/env Rscript
# Referencia do PPMI dos pares de formas (B5-4).
#
# Le tests/fixtures/ppmi/dtm.csv (separador ";", primeira coluna uce_id, uma
# coluna por forma ativa com 0 ou 1, o mesmo formato do dtm.csv do pipeline) e
# grava, na mesma pasta, ppmi_r_a075.csv (alpha 0,75) e ppmi_r_a1.csv (alpha 1)
# com TODOS os pares do triangulo superior, sem corte de coocorrencia minima e
# sem corte dos N maiores, inclusive pares com coocorrencia 0 e PPMI 0.
#
# Uso: LC_ALL=en_US.UTF-8 Rscript r/ppmi_reference.R [<pasta_do_fixture>]
#   Rodar a partir da raiz do repositorio. Sem argumento, usa
#   tests/fixtures/ppmi ao lado deste script.
#
# Definicao (propria do projeto, escrita por formula):
#   B     = matriz binaria UCE x forma (presenca na UCE)
#   C     = coocorrencia por UCE, obtida com quanteda::fcm(context =
#           "document", count = "boolean", tri = FALSE), com a diagonal
#           zerada. O script confere que fora da diagonal C = t(B) %*% B.
#   total = soma de todas as entradas de C (as duas metades)
#   p_ij  = C_ij / total
#   p_i   = (soma da linha i de C) / total
#   p_j   = (soma da coluna j de C)^alpha / soma sobre k de
#           (soma da coluna k de C)^alpha     (suavizacao do contexto)
#   pmi   = log2(p_ij / (p_i p_j))            (-Inf quando C_ij = 0)
#   ppmi  = max(0, pmi)
# O par (forma_a, forma_b) e do triangulo superior: forma_a vem antes de
# forma_b em ordem de ponto de codigo (method = "radix", ordem de C, igual a
# do sorted() do Python) depois de NFC.
#
# Formato de saida: separador ";", ponto decimal, cabecalho na primeira linha,
# colunas forma_a;forma_b;coocorrencia;ppmi;pmi, 17 algarismos significativos
# (sprintf("%.17g")) em todo valor numerico (a coocorrencia sai como inteiro),
# -0 gravado como 0, -Inf gravado como -Inf. Linhas ordenadas por forma_a e,
# dentro dela, por forma_b (ordem de ponto de codigo). O desempate por PPMI e
# o corte --top ficam por conta do Python, nao desta referencia.

suppressPackageStartupMessages(library(quanteda))

# ---- Constantes ----
ALFAS <- c(a075 = 0.75, a1 = 1)
ARQ_ENTRADA <- "dtm.csv"
COLUNA_ID <- "uce_id"
CABECALHO <- c("forma_a", "forma_b", "coocorrencia", "ppmi", "pmi")

formatar <- function(x) {
    x <- as.numeric(x) + 0  # + 0 troca -0 por 0
    ifelse(is.nan(x), "NaN",
           ifelse(x == -Inf, "-Inf",
                  ifelse(x == Inf, "Inf",
                         ifelse(is.na(x), "NA", sprintf("%.17g", x)))))
}

gravar_csv <- function(cabecalho, linhas, caminho) {
    con <- file(caminho, open = "wb", encoding = "UTF-8")
    writeLines(c(paste(cabecalho, collapse = ";"), linhas), con, sep = "\n")
    close(con)
}

# Matriz de presenca (UCE x forma) lida como texto e validada. As formas vem
# em NFC e sao reordenadas por ponto de codigo.
ler_matriz <- function(caminho) {
    d <- read.csv2(caminho, header = TRUE, colClasses = "character",
                   encoding = "UTF-8", quote = "", comment.char = "",
                   check.names = FALSE)
    if (!identical(names(d)[1], COLUNA_ID)) {
        stop("A primeira coluna de ", caminho, " nao e ", COLUNA_ID)
    }
    if (anyDuplicated(d[[COLUNA_ID]]) > 0) {
        stop("uce_id repetido em ", caminho)
    }
    formas <- stringi::stri_trans_nfc(names(d)[-1])
    if (anyDuplicated(formas) > 0) stop("Forma repetida em ", caminho)
    valores <- as.matrix(d[, -1, drop = FALSE])
    if (!all(valores %in% c("0", "1"))) {
        stop("A matriz de ", caminho, " tem valor diferente de 0 e 1")
    }
    presenca <- matrix(as.integer(valores), nrow = nrow(d),
                       dimnames = list(d[[COLUNA_ID]], formas))
    presenca[, order(formas, method = "radix"), drop = FALSE]
}

# Coocorrencia por UCE pelo quanteda, com a diagonal observada e zerada.
coocorrencia_fcm <- function(presenca) {
    dfm_b <- as.dfm(presenca)
    f <- fcm(dfm_b, context = "document", count = "boolean", tri = FALSE)
    cooc <- as.matrix(f)
    dimnames(cooc) <- unname(dimnames(cooc))
    if (!identical(rownames(cooc), colnames(presenca)) ||
        !identical(colnames(cooc), colnames(presenca))) {
        stop("A fcm reordenou ou renomeou as formas")
    }
    # Confere contra t(B) %*% B fora da diagonal.
    bb <- crossprod(presenca)
    fora <- row(bb) != col(bb)
    if (!all(cooc[fora] == bb[fora])) {
        stop("fcm difere de t(B) %*% B fora da diagonal")
    }
    list(cooc = cooc, diagonal = diag(cooc), freq = colSums(presenca),
         soma_bb = sum(bb), diag_bb = sum(diag(bb)))
}

# PMI e PPMI de todos os pares do triangulo superior.
calcular_pares <- function(cooc, alfa) {
    diag(cooc) <- 0
    total <- sum(cooc)
    soma_linha <- rowSums(cooc)
    soma_coluna <- colSums(cooc)
    suave <- soma_coluna^alfa
    p_i <- soma_linha / total
    p_j <- suave / sum(suave)
    formas <- colnames(cooc)
    linhas <- character(0)
    for (i in seq_len(length(formas) - 1L)) {
        for (j in (i + 1L):length(formas)) {
            p_ij <- cooc[i, j] / total
            pmi <- log2(p_ij / (p_i[[i]] * p_j[[j]]))
            ppmi <- max(0, pmi)
            linhas <- c(linhas, paste(c(formas[[i]], formas[[j]],
                                        formatar(c(cooc[i, j], ppmi, pmi))),
                                      collapse = ";"))
        }
    }
    linhas
}

# ---- Programa principal ----
args <- commandArgs(trailingOnly = FALSE)
arq <- sub("^--file=", "", args[grep("^--file=", args)])
pasta <- commandArgs(trailingOnly = TRUE)
if (length(pasta) >= 1) {
    pasta <- pasta[[1]]
} else {
    pasta <- file.path(dirname(normalizePath(arq)), "..", "tests",
                       "fixtures", "ppmi")
}
pasta <- normalizePath(pasta, mustWork = TRUE)

cat(sprintf("R %s\n", as.character(getRversion())))
cat(sprintf("quanteda %s\n", as.character(packageVersion("quanteda"))))
presenca <- ler_matriz(file.path(pasta, ARQ_ENTRADA))
cat(sprintf("%d UCEs, %d formas\n", nrow(presenca), ncol(presenca)))

res <- coocorrencia_fcm(presenca)
cat(sprintf("fcm: diagonal toda zero = %s\n", all(res$diagonal == 0)))
cat(sprintf("fcm: fora da diagonal igual a t(B) %%*%% B = TRUE\n"))
cat(sprintf("fcm: soma das entradas = %d; t(B) %%*%% B: soma = %d, diagonal = %d\n",
            as.integer(sum(res$cooc)), as.integer(res$soma_bb),
            as.integer(res$diag_bb)))

for (nome in names(ALFAS)) {
    linhas <- calcular_pares(res$cooc, ALFAS[[nome]])
    gravar_csv(CABECALHO, linhas,
               file.path(pasta, sprintf("ppmi_r_%s.csv", nome)))
    cat(sprintf("alpha %s: %d pares gravados\n", format(ALFAS[[nome]]),
                length(linhas)))
}
cat("\nPPMI_REFERENCE_OK\n")
