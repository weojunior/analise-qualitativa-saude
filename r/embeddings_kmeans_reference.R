#!/usr/bin/env Rscript
# Referencia do k-means dos topicos por embeddings (B6-1, decisao D2).
#
# Le tests/fixtures/embeddings/vetores.csv (separador ";", colunas id e d1..d8,
# vetores sinteticos ja normalizados em L2) e centros_iniciais.csv (grupo e
# d1..d8, os K centros iniciais gravados no fixture, que o Python tambem usa) e
# roda stats::kmeans com algoritmo de Lloyd a partir desses centros. Grava, na
# pasta do fixture, kmeans_r_particao.csv, kmeans_r_centroides.csv e
# kmeans_r_resumo.csv.
#
# Uso: Rscript r/embeddings_kmeans_reference.R [<pasta_do_fixture>]
#   Sem argumento, usa tests/fixtures/embeddings ao lado deste script.
#
# Regra de numeracao: o grupo g do R e o grupo que partiu do centro inicial de
# linha g em centros_iniciais.csv. Nada e renumerado depois. O Python deve usar
# KMeans(n_clusters=K, init=centros, n_init=1, algorithm="lloyd",
# max_iter=100, tol=0), cujo rotulo g-1 corresponde ao grupo g do R.
#
# So R base. O k-means nao tem aleatoriedade quando os centros sao dados.
#
# Formato de saida: separador ";", ponto decimal, cabecalho na primeira linha,
# LF, 17 algarismos significativos (sprintf("%.17g")) em todo valor real, -0
# gravado como 0, contagens como inteiros.

# ---- Constantes ----
ARQ_VETORES <- "vetores.csv"
ARQ_CENTROS <- "centros_iniciais.csv"
ARQ_PARTICAO <- "kmeans_r_particao.csv"
ARQ_CENTROIDES <- "kmeans_r_centroides.csv"
ARQ_RESUMO <- "kmeans_r_resumo.csv"
COLUNA_ID <- "id"
COLUNA_GRUPO <- "grupo"
DIMENSAO <- 8L
ITER_MAX <- 100L
TOLERANCIA_NORMA <- 1e-8   # os vetores gravados com 10 casas tem erro ~1e-10
CABECALHO_PARTICAO <- c("id", "grupo")
CABECALHO_RESUMO <- c("iteracoes", "tot_withinss", "totss", "betweenss")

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

nomes_dimensao <- function() paste0("d", seq_len(DIMENSAO))

# Le um CSV de texto e devolve a matriz numerica das colunas d1..d8 e a coluna
# de chave (id ou grupo), conferindo o cabecalho. O texto vai direto a
# as.numeric, que nao depende do locale (ponto decimal).
ler_vetores <- function(caminho, coluna_chave) {
    d <- read.csv2(caminho, header = TRUE, colClasses = "character",
                   encoding = "UTF-8", quote = "", comment.char = "",
                   check.names = FALSE)
    esperado <- c(coluna_chave, nomes_dimensao())
    if (!identical(names(d), esperado)) {
        stop("Cabecalho inesperado em ", caminho, ": ",
             paste(names(d), collapse = ";"))
    }
    if (anyDuplicated(d[[coluna_chave]]) > 0) {
        stop("Chave repetida em ", caminho)
    }
    x <- matrix(NA_real_, nrow = nrow(d), ncol = DIMENSAO,
                dimnames = list(d[[coluna_chave]], nomes_dimensao()))
    for (j in seq_len(DIMENSAO)) {
        x[, j] <- as.numeric(d[[nomes_dimensao()[j]]])
    }
    if (anyNA(x)) stop("Valor ausente ou nao numerico em ", caminho)
    list(chaves = d[[coluna_chave]], x = x)
}

conferir_norma <- function(x, rotulo) {
    normas <- sqrt(rowSums(x * x))
    desvio <- max(abs(normas - 1))
    if (desvio > TOLERANCIA_NORMA) {
        stop(rotulo, " nao esta normalizado em L2 (desvio ", desvio, ")")
    }
    invisible(desvio)
}

linha_do_vetor <- function(chave, vetor) {
    paste(c(chave, formatar(vetor)), collapse = ";")
}

# ---- Programa principal ----
args <- commandArgs(trailingOnly = FALSE)
arq <- sub("^--file=", "", args[grep("^--file=", args)])
pasta <- commandArgs(trailingOnly = TRUE)
if (length(pasta) >= 1) {
    pasta <- pasta[[1]]
} else {
    pasta <- file.path(dirname(normalizePath(arq)), "..", "tests",
                       "fixtures", "embeddings")
}
pasta <- normalizePath(pasta, mustWork = TRUE)

cat(sprintf("R %s\n", as.character(getRversion())))
vet <- ler_vetores(file.path(pasta, ARQ_VETORES), COLUNA_ID)
cen <- ler_vetores(file.path(pasta, ARQ_CENTROS), COLUNA_GRUPO)
k <- nrow(cen$x)
if (!identical(cen$chaves, as.character(seq_len(k)))) {
    stop("A coluna grupo de ", ARQ_CENTROS, " deve ser 1..K na ordem")
}
conferir_norma(vet$x, "vetores.csv")
conferir_norma(cen$x, "centros_iniciais.csv")
cat(sprintf("%d vetores, %d dimensoes, K = %d\n",
            nrow(vet$x), ncol(vet$x), k))

ajuste <- kmeans(vet$x, centers = cen$x, iter.max = ITER_MAX,
                 algorithm = "Lloyd")
# No algoritmo de Lloyd o R nao preenche ifault (vem NULL). Sem convergencia,
# iter chega a iter.max + 1 e o R apenas emite aviso, entao conferimos aqui.
if (ajuste$iter >= ITER_MAX) {
    stop("O k-means nao convergiu em ", ITER_MAX, " iteracoes")
}
if (any(ajuste$size == 0L)) stop("Grupo vazio")

linhas_particao <- character(nrow(vet$x))
for (i in seq_len(nrow(vet$x))) {
    linhas_particao[i] <- paste(vet$chaves[i], ajuste$cluster[[i]], sep = ";")
}
gravar_csv(CABECALHO_PARTICAO, linhas_particao,
           file.path(pasta, ARQ_PARTICAO))

linhas_centroides <- character(k)
for (g in seq_len(k)) {
    linhas_centroides[g] <- linha_do_vetor(g, ajuste$centers[g, ])
}
gravar_csv(c(COLUNA_GRUPO, nomes_dimensao()), linhas_centroides,
           file.path(pasta, ARQ_CENTROIDES))

linha_resumo <- paste(c(sprintf("%d", ajuste$iter),
                        formatar(ajuste$tot.withinss),
                        formatar(ajuste$totss),
                        formatar(ajuste$betweenss)), collapse = ";")
gravar_csv(CABECALHO_RESUMO, linha_resumo, file.path(pasta, ARQ_RESUMO))

cat(sprintf("%d iteracoes, tot.withinss %s, tamanhos %s\n",
            ajuste$iter, formatar(ajuste$tot.withinss),
            paste(ajuste$size, collapse = "/")))
cat("\nEMBEDDINGS_KMEANS_REFERENCE_OK\n")
