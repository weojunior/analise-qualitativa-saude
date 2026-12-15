#!/usr/bin/env Rscript
# Referencia do perfil das classes da CHD: qui-quadrado, sinal e p-valor de cada
# forma em cada classe, como o new.build.prof do IRaMuTeQ 0.8a7 (B4-1).
#
# Le tests/fixtures/chd_perfil/matriz.csv (UCE x forma, binaria, separador ";")
# e particao.csv (uce_id;classe, com 0 para a UCE fora da classificacao) e grava
# tests/fixtures/chd_perfil/perfil_r.csv.
#
# Uso: Rscript r/chd_perfil_reference.R <chdfunct.R> [<pasta_do_fixture>]
#   <chdfunct.R>: Rscripts/chdfunct.R do IRaMuTeQ 0.8a7 (GPL, nao fica no
#   repositorio). Sem segundo argumento, usa tests/fixtures/chd_perfil ao lado
#   deste script.
#
# Como o oficial monta o perfil (observado em PrintRScript.py:333-350,
# corpus.py:804-812 e chdfunct.R:383-445):
#   - x e' a tabela forma x classe com o numero de UCEs da classe que contem a
#     forma (presenca, nao frequencia), so das classes 1..K;
#   - nst = numero de UCEs com classe != 0 (a classe 0 sai da conta);
#   - rs = rowSums(x), entao "fora da classe" tambem e' so entre classificadas;
#   - o oficial grava no Contout apenas formas com soma >= 3 (corpus.py:810).
#     Aqui NENHUM corte e' aplicado: todas as formas saem, e o filtro lim = 2
#     tambem nao se aplica.
# O calculo abaixo reproduz a conta da new.build.prof (chdfunct.R:396-408, soma
# dos quatro termos de Pearson de uma tabela 2x2, sem correcao de Yates,
# NA tratado como 0 na linha 409, sinal por obs1 > exp1 na linha 410), com
# variaveis proprias. A funcao oficial so devolve os valores arredondados em 3
# casas (chdfunct.R:441-442), por isso a conta e' repetida aqui para gravar
# 17 algarismos. Para o resultado nao depender da copia, o script faz source do
# chdfunct.R, chama a new.build.prof de verdade e para se algum valor dela
# diferir do daqui por mais que o arredondamento.

# ---- Constantes ----
ARQ_MATRIZ <- "matriz.csv"
ARQ_PARTICAO <- "particao.csv"
ARQ_SAIDA <- "perfil_r.csv"
TOLERANCIA_ARREDONDAMENTO <- 0.0005 + 1e-12  # meia unidade da 3a casa

formatar <- function(x) {
    x <- as.numeric(x) + 0  # + 0 troca -0 por 0
    ifelse(is.nan(x), "NaN",
           ifelse(is.na(x), "NA", sprintf("%.17g", x)))
}

# Pasta do proprio script (para o padrao do fixture).
pasta_do_script <- function() {
    args <- commandArgs(trailingOnly = FALSE)
    arq <- sub("^--file=", "", args[grepl("^--file=", args)])
    if (length(arq) == 0) return(getwd())
    dirname(normalizePath(arq[[1]]))
}

args <- commandArgs(trailingOnly = TRUE)
if (length(args) < 1) {
    stop("Uso: chd_perfil_reference.R <chdfunct.R> [<pasta_do_fixture>]")
}
caminho_chdfunct <- args[[1]]
pasta <- if (length(args) >= 2) {
    args[[2]]
} else {
    file.path(pasta_do_script(), "..", "tests", "fixtures", "chd_perfil")
}

suppressMessages(source(caminho_chdfunct))
stopifnot(is.function(new.build.prof))

# ---- Entrada ----
cabecalho_matriz <- strsplit(readLines(file.path(pasta, ARQ_MATRIZ), n = 1,
                                        encoding = "UTF-8"), ";")[[1]]
matriz <- read.csv2(file.path(pasta, ARQ_MATRIZ), header = TRUE, row.names = 1,
                    check.names = FALSE, encoding = "UTF-8",
                    colClasses = c("character",
                                   rep("integer", length(cabecalho_matriz) - 1)))
particao <- read.csv2(file.path(pasta, ARQ_PARTICAO), header = TRUE,
                      encoding = "UTF-8", stringsAsFactors = FALSE)
stopifnot(identical(rownames(matriz), particao$uce_id))
formas <- colnames(matriz)
classe_uce <- particao$classe
n_classes <- max(classe_uce)

# ---- Tabela forma x classe, como make_and_write_profile ----
tabela <- sapply(seq_len(n_classes), function(k) {
    colSums(matriz[classe_uce == k, , drop = FALSE] > 0)
})
rownames(tabela) <- formas

# ---- Conta propria, por classe ----
n_class <- sum(classe_uce != 0)        # nst
soma_forma <- rowSums(tabela)          # rs
linhas <- list()
qui_assinado <- matrix(0, nrow = length(formas), ncol = n_classes)
for (k in seq_len(n_classes)) {
    n_k <- sum(classe_uce == k)
    o1 <- tabela[, k]                  # forma presente, na classe
    o2 <- soma_forma - o1              # forma presente, fora da classe
    o3 <- n_k - o1                     # forma ausente, na classe
    o4 <- n_class - (o1 + o2 + o3)     # forma ausente, fora da classe
    e1 <- (o1 + o3) * (o1 + o2) / n_class
    e2 <- (o2 + o1) * (o2 + o4) / n_class
    e3 <- (o3 + o4) * (o3 + o1) / n_class
    e4 <- (o4 + o3) * (o4 + o2) / n_class
    chi <- (o1 - e1)^2 / e1 + (o2 - e2)^2 / e2 +
        (o3 - e3)^2 / e3 + (o4 - e4)^2 / e4
    chi[is.na(chi)] <- 0
    mais <- o1 > e1
    assinado <- chi * ifelse(mais, 1, -1)
    qui_assinado[, k] <- assinado
    linhas[[k]] <- data.frame(
        classe = k, forma = formas,
        n_classe = o1, n_total = soma_forma,
        n_uce_classe = n_k, n_uce_classificadas = n_class,
        qui2 = chi, sinal = ifelse(mais, "+", "-"),
        p_valor = pchisq(chi, 1, lower.tail = FALSE),
        p_tabela = pchisq(assinado, 1, lower.tail = FALSE),
        stringsAsFactors = FALSE
    )
}

# ---- Confere com a funcao oficial (valores arredondados em 3 casas) ----
dataclasse <- data.frame(classe = classe_uce)
oficial <- new.build.prof(as.matrix(tabela), dataclasse, n_classes, lim = 2)
dif_chi <- max(abs(oficial[[2]] - qui_assinado))
dif_p <- max(abs(oficial[[1]] - pchisq(qui_assinado, 1, lower.tail = FALSE)))
if (dif_chi > TOLERANCIA_ARREDONDAMENTO || dif_p > TOLERANCIA_ARREDONDAMENTO) {
    stop(sprintf("A conta propria difere da new.build.prof: chi %g, p %g",
                 dif_chi, dif_p))
}
cat(sprintf("Conferido com a new.build.prof: dif max chi %.3g, p %.3g\n",
            dif_chi, dif_p))

# ---- Saida ----
saida <- do.call(rbind, linhas)
saida <- saida[order(saida$classe, saida$forma, method = "radix"), ]
cabecalho <- c("classe", "forma", "n_classe", "n_total", "n_uce_classe",
               "n_uce_classificadas", "qui2", "sinal", "p_valor", "p_tabela")
con <- file(file.path(pasta, ARQ_SAIDA), open = "wb")
writeLines(paste(cabecalho, collapse = ";"), con, useBytes = TRUE)
for (i in seq_len(nrow(saida))) {
    s <- saida[i, ]
    campos <- c(
        as.character(s$classe), enc2utf8(s$forma),
        as.character(s$n_classe), as.character(s$n_total),
        as.character(s$n_uce_classe), as.character(s$n_uce_classificadas),
        formatar(s$qui2), s$sinal, formatar(s$p_valor), formatar(s$p_tabela)
    )
    writeLines(paste(campos, collapse = ";"), con, useBytes = TRUE)
}
close(con)
cat(sprintf("Gravado %s (%d linhas)\n", file.path(pasta, ARQ_SAIDA), nrow(saida)))
cat("CHD_PERFIL_REFERENCE_OK\n")
