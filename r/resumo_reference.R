#!/usr/bin/env Rscript
# Referencia do resumo extrativo por tema (B5-1).
#
# Le tests/fixtures/resumo/frases.csv (separador ";", colunas
# tema;uce_id;posicao;lemas, lemas separados por espaco, frases ja
# tokenizadas e na ordem em que o pipeline as entrega) e
# tests/fixtures/resumo/termos.csv (colunas tema;termo, na ordem do tema) e
# grava tests/fixtures/resumo/resumo_r.csv com TODAS as frases pontuadas, sem
# o corte das N primeiras por tema.
#
# Uso: Rscript r/resumo_reference.R [<pasta_do_fixture>]
#   Sem argumento, usa tests/fixtures/resumo ao lado deste script.
#
# Tudo e calculado por laco explicito, sem pacote algum alem do R base. Para
# cada tema, com n frases candidatas (linhas do tema, na ordem do arquivo):
#   A_i      = conjunto dos lemas distintos da frase i (lema repetido conta uma vez)
#   S[i, j]  = Dice = 2 |A_i inter A_j| / (|A_i| + |A_j|), para i diferente de
#              j, e S[i, i] = 0 (diagonal zero)
#   P[i, j]  = S[i, j] / soma_k S[i, k]; se a soma da linha i e 0, P[i, j] =
#              1 / n para todo j, inclusive j = i (linha uniforme sobre as n
#              frases, a mesma convencao do 1.20.1)
#   r_0      = 1 / n em todas as frases
#   r_t[j]   = (1 - 0,85) / n + 0,85 soma_i P[i, j] r_(t-1)[i], t = 1 a 30
#              (soma em ordem crescente de i, sem criterio de parada)
#   pagerank = r_30
#   sobreposicao = (numero de termos do tema em A_i) / (numero de termos do tema)
#   escore   = pagerank + sobreposicao
#   ordem    = posicao da frase no tema por escore decrescente; empate exato
#              pela ordem da linha no arquivo (que e a ordem da UCE no
#              uce_texts.csv e depois a posicao da frase)
#   termos_casados = termos do tema presentes em A_i, na ordem do termos.csv,
#              unidos por ", "
#
# Antes de ler o fixture, o script confere o PageRank de 2 iteracoes de uma
# matriz de 3 frases com o valor calculado a mao (documentado no README do
# fixture) e para com erro se divergir mais de 1e-12.
#
# Formato de saida: separador ";", ponto decimal, cabecalho na primeira linha,
# 17 algarismos significativos (sprintf("%.17g")) nos valores reais, inteiros
# sem casas, -0 gravado como 0, LF, sem data nem hora. Linhas na ordem do
# frases.csv.

# ---- Constantes ----
ARQ_FRASES <- "frases.csv"
ARQ_TERMOS <- "termos.csv"
ARQ_SAIDA <- "resumo_r.csv"
AMORTECIMENTO <- 0.85
N_ITERACOES <- 30L
SEPARADOR_TERMOS <- ", "
CABECALHO <- c("tema", "uce_id", "posicao", "n_lemas", "pagerank",
               "sobreposicao", "escore", "ordem", "termos_casados")
TOLERANCIA_AUTOTESTE <- 1e-12

formatar <- function(x) {
    x <- as.numeric(x) + 0  # + 0 troca -0 por 0
    sprintf("%.17g", x)
}

# Dice de dois conjuntos de lemas (vetores de texto sem repeticao).
dice <- function(a, b) {
    den <- length(a) + length(b)
    if (den == 0L) return(0)
    2 * length(intersect(a, b)) / den
}

# Matriz de similaridade n x n, diagonal zero.
matriz_similaridade <- function(conjuntos) {
    n <- length(conjuntos)
    s <- matrix(0, nrow = n, ncol = n)
    for (i in seq_len(n)) {
        for (j in seq_len(n)) {
            if (i != j) s[i, j] <- dice(conjuntos[[i]], conjuntos[[j]])
        }
    }
    s
}

# Matriz de transicao: linha normalizada, linha de soma zero vira uniforme.
matriz_transicao <- function(s) {
    n <- nrow(s)
    p <- matrix(0, nrow = n, ncol = n)
    for (i in seq_len(n)) {
        soma <- 0
        for (j in seq_len(n)) soma <- soma + s[i, j]
        for (j in seq_len(n)) {
            p[i, j] <- if (soma > 0) s[i, j] / soma else 1 / n
        }
    }
    p
}

# PageRank por iteracao explicita a partir do vetor uniforme.
pagerank <- function(p, iteracoes = N_ITERACOES, amortecimento = AMORTECIMENTO) {
    n <- nrow(p)
    r <- rep(1 / n, n)
    teleporte <- (1 - amortecimento) / n
    for (t in seq_len(iteracoes)) {
        novo <- numeric(n)
        for (j in seq_len(n)) {
            soma <- 0
            for (i in seq_len(n)) soma <- soma + p[i, j] * r[i]
            novo[j] <- teleporte + amortecimento * soma
        }
        r <- novo
    }
    r
}

# Autoteste: 3 frases A = {x, y}, B = {x, y, z}, C = {w}. Dice(A, B) = 0,8, C
# isolada (linha uniforme 1/3). Valores a mao: r1 = (3,85/9, 3,85/9, 1,3/9),
# r2 = (12,2725/27, 12,2725/27, 2,455/27).
autoteste <- function() {
    conjuntos <- list(c("x", "y"), c("x", "y", "z"), c("w"))
    s <- matriz_similaridade(conjuntos)
    p <- matriz_transicao(s)
    esperado <- c(12.2725 / 27, 12.2725 / 27, 2.455 / 27)
    obtido <- pagerank(p, iteracoes = 2L)
    if (max(abs(obtido - esperado)) > TOLERANCIA_AUTOTESTE) {
        stop("Autoteste do PageRank de 2 iteracoes divergiu da conta a mao")
    }
    if (abs(s[1, 2] - 0.8) > TOLERANCIA_AUTOTESTE) {
        stop("Autoteste do Dice divergiu de 0,8")
    }
    invisible(TRUE)
}

gravar_csv <- function(cabecalho, linhas, caminho) {
    con <- file(caminho, open = "wb", encoding = "UTF-8")
    writeLines(c(paste(cabecalho, collapse = ";"), linhas), con, sep = "\n")
    close(con)
}

ler_tabela <- function(caminho, colunas) {
    d <- read.csv2(caminho, header = TRUE, colClasses = "character",
                   encoding = "UTF-8", quote = "", comment.char = "",
                   check.names = FALSE)
    if (!identical(names(d), colunas)) {
        stop("Cabecalho inesperado em ", caminho)
    }
    d
}

# Pontua as frases de um tema. Devolve data.frame com as colunas de saida.
pontuar_tema <- function(frases, termos) {
    n <- nrow(frases)
    conjuntos <- vector("list", n)
    for (i in seq_len(n)) {
        lemas <- strsplit(frases$lemas[i], " ", fixed = TRUE)[[1]]
        conjuntos[[i]] <- unique(lemas[nchar(lemas) > 0])
    }
    r <- pagerank(matriz_transicao(matriz_similaridade(conjuntos)))
    sobreposicao <- numeric(n)
    n_lemas <- integer(n)
    casados <- character(n)
    for (i in seq_len(n)) {
        achados <- character(0)
        for (termo in termos) {
            if (termo %in% conjuntos[[i]]) achados <- c(achados, termo)
        }
        sobreposicao[i] <- length(achados) / length(termos)
        n_lemas[i] <- length(conjuntos[[i]])
        casados[i] <- paste(achados, collapse = SEPARADOR_TERMOS)
    }
    escore <- r + sobreposicao
    ordem <- integer(n)
    ordem[order(-escore, seq_len(n), method = "radix")] <- seq_len(n)
    data.frame(tema = frases$tema, uce_id = frases$uce_id,
               posicao = frases$posicao, n_lemas = n_lemas, pagerank = r,
               sobreposicao = sobreposicao, escore = escore, ordem = ordem,
               termos_casados = casados, stringsAsFactors = FALSE)
}

linhas_do_tema <- function(res) {
    vapply(seq_len(nrow(res)), function(i) {
        paste(c(res$tema[i], res$uce_id[i], res$posicao[i],
                formatar(res$n_lemas[i]), formatar(res$pagerank[i]),
                formatar(res$sobreposicao[i]), formatar(res$escore[i]),
                formatar(res$ordem[i]), res$termos_casados[i]),
              collapse = ";")
    }, character(1))
}

# ---- Programa principal ----
args <- commandArgs(trailingOnly = FALSE)
arq <- sub("^--file=", "", args[grep("^--file=", args)])
pasta <- commandArgs(trailingOnly = TRUE)
if (length(pasta) >= 1) {
    pasta <- pasta[[1]]
} else {
    pasta <- file.path(dirname(normalizePath(arq)), "..", "tests",
                       "fixtures", "resumo")
}
pasta <- normalizePath(pasta, mustWork = TRUE)

cat(sprintf("R %s\n", as.character(getRversion())))
autoteste()
cat("Autoteste do PageRank de 2 iteracoes: OK\n")

frases <- ler_tabela(file.path(pasta, ARQ_FRASES),
                     c("tema", "uce_id", "posicao", "lemas"))
termos <- ler_tabela(file.path(pasta, ARQ_TERMOS), c("tema", "termo"))
temas <- unique(frases$tema)
cat(sprintf("%d frases, %d temas\n", nrow(frases), length(temas)))

linhas <- character(0)
for (tema in temas) {
    f <- frases[frases$tema == tema, , drop = FALSE]
    t <- termos$termo[termos$tema == tema]
    if (length(t) == 0L || anyDuplicated(t) > 0L) {
        stop("Termos ausentes ou repetidos no tema ", tema)
    }
    res <- pontuar_tema(f, t)
    cat(sprintf("tema %s: %d frases, %d termos, soma do PageRank %.12f\n",
                tema, nrow(res), length(t), sum(res$pagerank)))
    linhas <- c(linhas, linhas_do_tema(res))
}
gravar_csv(CABECALHO, linhas, file.path(pasta, ARQ_SAIDA))
cat(sprintf("%d linhas gravadas\n", length(linhas)))
cat("\nRESUMO_REFERENCE_OK\n")
