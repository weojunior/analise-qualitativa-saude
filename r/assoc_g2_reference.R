#!/usr/bin/env Rscript
# Referencia das associacoes de palavra-chave por G2 (B4-3).
#
# Le tests/fixtures/associacoes/dtm.csv (separador ";", primeira coluna
# uce_id, uma coluna por forma ativa com 0 ou 1, o mesmo formato do dtm.csv do
# pipeline) e grava tests/fixtures/associacoes/assoc_r.csv com TODOS os pares
# foco x outra forma da matriz, sem corte de frequencia minima e sem corte dos
# K maiores.
#
# Uso: Rscript r/assoc_g2_reference.R [<pasta_do_fixture>]
#   Sem argumento, usa tests/fixtures/associacoes ao lado deste script.
#
# Tudo e calculado por laco explicito sobre as UCEs, sem pacote algum alem do R
# base. A unidade e a UCE (linha da matriz) e o evento e a presenca da forma
# ativa. Para o foco f e cada outra forma c:
#   a  = UCEs com f e com c
#   b  = UCEs com f e sem c
#   c' = UCEs sem f e com c      (coluna "c" do CSV)
#   d  = UCEs sem f e sem c
#   N  = a + b + c' + d = numero de UCEs da matriz (coluna "n_uce")
#   E  = (a + b)(a + c') / N     (coluna "esperado": esperado da celula a)
#   g2 = 2 soma O ln(O / E_ij) sobre a tabela 2x2 (a b / c' d), com
#        E_ij = (soma da linha i)(soma da coluna j) / N, ln natural e termo
#        com O = 0 valendo 0 (0 ln 0 = 0)
#   sinal   = "+" quando a >= E (atracao ou independencia), "-" quando a < E
#   p_valor = pchisq(g2, df = 1, lower.tail = FALSE)
# O g2 nao e cortado em zero: em tabela quase independente o ponto flutuante
# pode dar um valor da ordem de -1e-15 (p_valor 1).
#
# Formato de saida: separador ";", ponto decimal, cabecalho na primeira linha,
# 17 algarismos significativos (sprintf("%.17g")) em todo valor numerico (as
# contagens saem como inteiros, ex.: "7"), -0 gravado como 0. Linhas na ordem
# dos focos de FOCOS e, dentro de cada foco, na ordem de byte (method =
# "radix", ordem de C, igual a de ponto de codigo do Python) da forma colocada.

# ---- Constantes ----
FOCOS <- c("brisa", "cálice")   # formas focais, na ordem da saida
ARQ_ENTRADA <- "dtm.csv"
ARQ_SAIDA <- "assoc_r.csv"
COLUNA_ID <- "uce_id"
CABECALHO <- c("foco", "colocado", "a", "b", "c", "d", "n_uce", "esperado",
               "g2", "sinal", "p_valor")

formatar <- function(x) {
    x <- as.numeric(x) + 0  # + 0 troca -0 por 0
    ifelse(is.nan(x), "NaN",
           ifelse(is.na(x), "NA", sprintf("%.17g", x)))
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

# Matriz de presenca (UCE x forma) lida como texto e validada.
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
    formas <- names(d)[-1]
    if (anyDuplicated(formas) > 0) stop("Forma repetida em ", caminho)
    valores <- as.matrix(d[, -1, drop = FALSE])
    if (!all(valores %in% c("0", "1"))) {
        stop("A matriz de ", caminho, " tem valor diferente de 0 e 1")
    }
    presenca <- matrix(as.integer(valores), nrow = nrow(d),
                       dimnames = list(d[[COLUNA_ID]], formas))
    presenca
}

# Contagens a, b, c', d de um par por laco sobre as UCEs.
contar_par <- function(presenca, foco, colocado) {
    a <- 0L
    b <- 0L
    c_ <- 0L
    d <- 0L
    for (i in seq_len(nrow(presenca))) {
        tem_foco <- presenca[i, foco] == 1L
        tem_colocado <- presenca[i, colocado] == 1L
        if (tem_foco && tem_colocado) {
            a <- a + 1L
        } else if (tem_foco) {
            b <- b + 1L
        } else if (tem_colocado) {
            c_ <- c_ + 1L
        } else {
            d <- d + 1L
        }
    }
    c(a = a, b = b, c = c_, d = d)
}

# Uma linha do CSV para o par foco x colocado.
linha_do_par <- function(presenca, foco, colocado) {
    n <- contar_par(presenca, foco, colocado)
    a <- n[["a"]]
    b <- n[["b"]]
    c_ <- n[["c"]]
    d <- n[["d"]]
    total <- a + b + c_ + d
    lin1 <- a + b
    lin2 <- c_ + d
    col1 <- a + c_
    col2 <- b + d
    esperado <- lin1 * col1 / total
    g2 <- 2 * (termo_g2(a, lin1 * col1 / total) +
               termo_g2(b, lin1 * col2 / total) +
               termo_g2(c_, lin2 * col1 / total) +
               termo_g2(d, lin2 * col2 / total))
    sinal <- if (a >= esperado) "+" else "-"
    p_valor <- pchisq(g2, df = 1, lower.tail = FALSE)
    paste(c(foco, colocado,
            formatar(c(a, b, c_, d, total, esperado, g2)),
            sinal, formatar(p_valor)),
          collapse = ";")
}

calcular_pares <- function(presenca, focos) {
    faltam <- setdiff(focos, colnames(presenca))
    if (length(faltam) > 0) {
        stop("Foco fora da matriz: ", paste(faltam, collapse = ", "))
    }
    linhas <- character(0)
    for (foco in focos) {
        outras <- setdiff(colnames(presenca), foco)
        outras <- outras[order(outras, method = "radix")]
        for (colocado in outras) {
            linhas <- c(linhas, linha_do_par(presenca, foco, colocado))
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
                       "fixtures", "associacoes")
}
pasta <- normalizePath(pasta, mustWork = TRUE)

cat(sprintf("R %s\n", as.character(getRversion())))
presenca <- ler_matriz(file.path(pasta, ARQ_ENTRADA))
cat(sprintf("%d UCEs, %d formas\n", nrow(presenca), ncol(presenca)))

linhas <- calcular_pares(presenca, FOCOS)
gravar_csv(CABECALHO, linhas, file.path(pasta, ARQ_SAIDA))
cat(sprintf("%d focos, %d pares gravados\n", length(FOCOS), length(linhas)))
cat("\nASSOC_G2_REFERENCE_OK\n")
