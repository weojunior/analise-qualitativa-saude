#!/usr/bin/env Rscript
# Referencia do keyness (B5-3) pelo quanteda.textstats::textstat_keyness.
#
# Le tests/fixtures/keyness/contagens.csv (separador ";", colunas uce_id,
# grupo, forma, n; uma linha por UCE e forma com n > 0; grupo vale "alvo" ou
# "referencia") e monta o dfm por UCE direto das contagens, sem tokenizar texto.
# Agrupa com dfm_group, corta com dfm_trim(min_termfreq = 3) e roda
# textstat_keyness(target = "alvo") para as oito combinacoes de
# measure ("lr", "chi2") e correction ("default", "none", "yates", "williams").
#
# Uso (a partir da raiz do repositorio):
#   LC_ALL=en_US.UTF-8 Rscript r/keyness_reference.R [<pasta_do_fixture>]
#   Sem argumento, usa tests/fixtures/keyness ao lado deste script.
#
# Saidas, na pasta do fixture:
#   keyness_<medida>_<correcao>.csv   as oito combinacoes. Colunas:
#       forma;estatistica;p_valor;p_valor_sf;n_alvo;n_referencia
#     Linhas na ordem que o textstat_keyness devolve com sort = TRUE: estatistica
#     decrescente (com sinal), empate pela forma em ordem de byte (method =
#     "radix", ordem de C, igual a de ponto de codigo do Python). p_valor e o
#     que o pacote grava, 1 - pchisq(abs(estatistica), 1). p_valor_sf e a cauda
#     superior pchisq(abs(estatistica), 1, lower.tail = FALSE), so de
#     comparacao (a primeira perde precisao abaixo de cerca de 1e-16).
#   keyness_margens.csv               tokens de cada grupo antes e depois do corte.
#   keyness_equivalencia_default.csv  comparacao do default com cada correcao
#                                     explicita, medida aqui mesmo.
#
# Formato: separador ";", ponto decimal, cabecalho na primeira linha, LF,
# sprintf("%.17g") em todo valor numerico (contagens saem como inteiros), -0
# gravado como 0, sem data nem hora. Termina com KEYNESS_REFERENCE_OK.

suppressPackageStartupMessages({
    library(quanteda)
    library(quanteda.textstats)
})
quanteda_options(threads = 1)  # sem efeito no numero, so por determinismo

# ---- Constantes ----
MIN_TERMFREQ <- 3
ALVO <- "alvo"
REFERENCIA <- "referencia"
MEDIDAS <- c("lr", "chi2")
CORRECOES <- c("default", "none", "yates", "williams")
ARQ_ENTRADA <- "contagens.csv"
ARQ_MARGENS <- "keyness_margens.csv"
ARQ_EQUIVALENCIA <- "keyness_equivalencia_default.csv"
CABECALHO <- c("forma", "estatistica", "p_valor", "p_valor_sf", "n_alvo",
               "n_referencia")

formatar <- function(x) {
    x <- as.numeric(x) + 0  # + 0 troca -0 por 0
    ifelse(is.nan(x), "NaN",
           ifelse(is.na(x), "NA", sprintf("%.17g", x)))
}

gravar_csv <- function(cabecalho, linhas, caminho) {
    con <- file(caminho, open = "wb", encoding = "UTF-8")
    writeLines(c(paste(cabecalho, collapse = ";"), linhas), con, sep = "\n")
    close(con)
}

# Contagens (uce_id, grupo, forma, n) lidas como texto e validadas.
ler_contagens <- function(caminho) {
    d <- read.csv2(caminho, header = TRUE, colClasses = "character",
                   encoding = "UTF-8", quote = "", comment.char = "",
                   check.names = FALSE)
    if (!identical(names(d), c("uce_id", "grupo", "forma", "n"))) {
        stop("Cabecalho inesperado em ", caminho)
    }
    if (!all(d$grupo %in% c(ALVO, REFERENCIA))) {
        stop("grupo diferente de alvo e referencia em ", caminho)
    }
    if (!all(grepl("^[1-9][0-9]*$", d$n))) {
        stop("n deve ser inteiro positivo em ", caminho)
    }
    if (anyDuplicated(paste(d$uce_id, d$forma, sep = "\t")) > 0) {
        stop("Par uce_id e forma repetido em ", caminho)
    }
    if (any(tapply(d$grupo, d$uce_id, function(g) length(unique(g))) != 1)) {
        stop("UCE com mais de um grupo em ", caminho)
    }
    d
}

# dfm por UCE (linhas) e forma (colunas), em ordem de byte, com o grupo como
# docvar. Nao tokeniza nada: cada linha do CSV vira uma celula.
montar_dfm <- function(d) {
    uces <- sort(unique(d$uce_id), method = "radix")
    formas <- sort(unique(d$forma), method = "radix")
    m <- matrix(0, nrow = length(uces), ncol = length(formas),
                dimnames = list(uces, formas))
    for (i in seq_len(nrow(d))) {
        m[d$uce_id[i], d$forma[i]] <- m[d$uce_id[i], d$forma[i]] +
            as.numeric(d$n[i])
    }
    x <- as.dfm(m)
    grupo <- d$grupo[match(uces, d$uce_id)]
    docvars(x, "grupo") <- factor(grupo, levels = c(ALVO, REFERENCIA))
    x
}

grupo_tokens <- function(g) {
    c(alvo = sum(g[ALVO, ]), referencia = sum(g[REFERENCIA, ]))
}

# ---- Programa principal ----
args <- commandArgs(trailingOnly = FALSE)
arq <- sub("^--file=", "", args[grep("^--file=", args)])
pasta <- commandArgs(trailingOnly = TRUE)
if (length(pasta) >= 1) {
    pasta <- pasta[[1]]
} else {
    pasta <- file.path(dirname(normalizePath(arq)), "..", "tests",
                       "fixtures", "keyness")
}
pasta <- normalizePath(pasta, mustWork = TRUE)

cat(sprintf("R %s\n", as.character(getRversion())))
cat(sprintf("quanteda %s\n", as.character(packageVersion("quanteda"))))
cat(sprintf("quanteda.textstats %s\n",
            as.character(packageVersion("quanteda.textstats"))))

contagens <- ler_contagens(file.path(pasta, ARQ_ENTRADA))
x <- montar_dfm(contagens)
g_cheio <- dfm_group(x, groups = docvars(x, "grupo"))
g_cheio <- g_cheio[c(ALVO, REFERENCIA), ]
g <- dfm_trim(g_cheio, min_termfreq = MIN_TERMFREQ, verbose = FALSE)
cat(sprintf("%d UCEs, %d formas, %d formas apos o corte\n",
            ndoc(x), nfeat(x), nfeat(g)))

antes <- grupo_tokens(g_cheio)
depois <- grupo_tokens(g)
gravar_csv(c("grupo", "tokens_antes_do_corte", "tokens_apos_o_corte"),
           sapply(c(ALVO, REFERENCIA), function(n) {
               paste(c(n, formatar(antes[[n]]), formatar(depois[[n]])),
                     collapse = ";")
           }, USE.NAMES = FALSE),
           file.path(pasta, ARQ_MARGENS))

resultados <- list()
for (medida in MEDIDAS) {
    for (correcao in CORRECOES) {
        r <- textstat_keyness(g, target = ALVO, measure = medida,
                              correction = correcao)
        chave <- paste(medida, correcao, sep = "_")
        resultados[[chave]] <- r
        linhas <- vapply(seq_len(nrow(r)), function(i) {
            stat <- r[[2]][i]
            p_sf <- pchisq(abs(stat), df = 1, lower.tail = FALSE)
            paste(c(r$feature[i], formatar(stat), formatar(r$p[i]),
                    formatar(p_sf), formatar(r$n_target[i]),
                    formatar(r$n_reference[i])), collapse = ";")
        }, character(1))
        gravar_csv(CABECALHO, linhas,
                   file.path(pasta, sprintf("keyness_%s.csv", chave)))
        cat(sprintf("keyness_%s.csv: %d formas\n", chave, nrow(r)))
    }
}

# Equivalencia do default, medida: compara estatistica forma a forma, na ordem
# de feature, com cada correcao explicita da mesma medida.
por_forma <- function(r) {
    s <- r[[2]]
    names(s) <- r$feature
    s[order(names(s), method = "radix")]
}
linhas_eq <- character(0)
for (medida in MEDIDAS) {
    padrao <- por_forma(resultados[[paste(medida, "default", sep = "_")]])
    for (correcao in c("none", "yates", "williams")) {
        outra <- por_forma(resultados[[paste(medida, correcao, sep = "_")]])
        identicos <- identical(names(padrao), names(outra)) &&
            identical(unname(padrao), unname(outra))
        dif <- max(abs(padrao - outra))
        n_dif <- sum(padrao != outra)
        linhas_eq <- c(linhas_eq, paste(
            c(medida, correcao, if (identicos) "sim" else "nao",
              formatar(n_dif), formatar(dif)), collapse = ";"))
        cat(sprintf("%s: default identico a %s: %s (%d formas diferentes, diferenca maxima %s)\n",
                    medida, correcao, if (identicos) "SIM" else "nao",
                    n_dif, formatar(dif)))
    }
}
gravar_csv(c("medida", "correcao_explicita", "default_identico_bit_a_bit",
             "formas_diferentes", "diferenca_maxima"),
           linhas_eq, file.path(pasta, ARQ_EQUIVALENCIA))

cat("\nKEYNESS_REFERENCE_OK\n")
