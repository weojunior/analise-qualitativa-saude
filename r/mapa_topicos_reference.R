#!/usr/bin/env Rscript
# Referencia do mapa entre topicos da LDA (B5-5).
#
# Le tests/fixtures/mapa_topicos/{phi,theta,tamanhos}.csv (separador ";") e
# grava mapa_topicos_r.csv (topico;x;y;proporcao;rotulo) e distancias_r.csv
# (topico_a;topico_b;js) na mesma pasta.
#
# Uso: Rscript r/mapa_topicos_reference.R [<pasta_do_fixture>]
#   Sem argumento, usa tests/fixtures/mapa_topicos ao lado deste script.
#
# Regra (definicao propria do projeto; ideia do LDAvis, Sievert e Shirley 2014,
# vista no lda_intertopic.py do labiia_lex 1.20.1 e reescrita aqui):
#  1. phi (topico x forma, linhas somando 1) entra como esta, sem renormalizar.
#     Antes do calculo, todo peso menor que EPS vira EPS (pmax), sem
#     renormalizar depois. EPS = 1e-12.
#  2. JS(p, q) = 0.5 sum p ln(p/m) + 0.5 sum q ln(q/m), m = (p + q)/2, ln
#     natural, SEM raiz. O resultado e cortado em zero por baixo (max(0, .)).
#     D e a matriz simetrica dos JS, diagonal 0.
#  3. PCoA em 2 dimensoes: B = -1/2 J (D*D) J, J = I - 1/K (dupla centralizacao
#     da matriz de D ao quadrado, elemento a elemento). Autovalores de B em
#     ordem decrescente, os dois maiores. Autovetor de norma 1. Coordenada =
#     autovetor vezes raiz do autovalor (autovalor negativo vira 0).
#  4. Sinal: em cada eixo, a coordenada de maior valor absoluto fica positiva
#     (empate: o topico de menor indice). O sinal bruto de qualquer
#     biblioteca e arbitrario e e descartado.
#  5. proporcao = (soma sobre documentos de theta * n_tokens), pmax com EPS,
#     dividida pela soma, de modo que as proporcoes somam 1.
#  6. rotulo = os 3 termos de maior peso em phi, empate de peso pela forma em
#     ordem de ponto de codigo; unidos por ", ".
# stats::cmdscale(D, k = 2, eig = TRUE) recebe D (nao D ao quadrado) e eleva
# ao quadrado por dentro; o script confere que ele da o mesmo que o passo 3
# feito a mao, apos o passo 4.
#
# Saida: separador ";", ponto decimal, cabecalho, sprintf("%.17g") nos numeros,
# -0 gravado como 0, LF, UTF-8, ultima linha com \n. Sem data nem hora.

# ---- Constantes ----
EPS <- 1e-12
TOP_TERMOS <- 3L
SEP_ROTULO <- ", "
TOLERANCIA_CONFERENCIA <- 1e-9
ARQ_PHI <- "phi.csv"
ARQ_THETA <- "theta.csv"
ARQ_TAMANHOS <- "tamanhos.csv"
ARQ_MAPA <- "mapa_topicos_r.csv"
ARQ_DIST <- "distancias_r.csv"
CAB_MAPA <- c("topico", "x", "y", "proporcao", "rotulo")
CAB_DIST <- c("topico_a", "topico_b", "js")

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

ler_csv <- function(caminho, colunas) {
    d <- read.csv2(caminho, header = TRUE, colClasses = "character",
                   encoding = "UTF-8", quote = "", comment.char = "",
                   check.names = FALSE)
    if (!identical(names(d), colunas)) {
        stop("Cabecalho de ", caminho, " diferente de ",
             paste(colunas, collapse = ";"))
    }
    d
}

# phi (topico x forma) a partir do formato longo; formas em ordem de ponto de
# codigo, topicos em ordem numerica.
ler_phi <- function(caminho) {
    d <- ler_csv(caminho, c("topico", "forma", "peso"))
    topicos <- sort(unique(as.integer(d$topico)))
    formas <- unique(d$forma)
    formas <- formas[order(formas, method = "radix")]
    if (nrow(d) != length(topicos) * length(formas)) {
        stop("phi nao e retangular: ", nrow(d), " linhas")
    }
    phi <- matrix(NA_real_, nrow = length(topicos), ncol = length(formas),
                  dimnames = list(as.character(topicos), formas))
    for (i in seq_len(nrow(d))) {
        phi[as.character(as.integer(d$topico[i])), d$forma[i]] <-
            as.numeric(d$peso[i])
    }
    if (anyNA(phi)) stop("phi tem celula faltando")
    if (any(abs(rowSums(phi) - 1) > 1e-12)) stop("linha de phi nao soma 1")
    phi
}

# Divergencia de Jensen-Shannon (sem raiz) por laco explicito.
js_par <- function(p, q) {
    p <- pmax(p, EPS)
    q <- pmax(q, EPS)
    soma_p <- 0
    soma_q <- 0
    for (v in seq_along(p)) {
        m <- 0.5 * (p[v] + q[v])
        soma_p <- soma_p + p[v] * log(p[v] / m)
        soma_q <- soma_q + q[v] * log(q[v] / m)
    }
    max(0, 0.5 * soma_p + 0.5 * soma_q)
}

matriz_js <- function(phi) {
    k <- nrow(phi)
    d <- matrix(0, nrow = k, ncol = k, dimnames = list(rownames(phi),
                                                       rownames(phi)))
    for (i in seq_len(k - 1L)) {
        for (j in (i + 1L):k) {
            d[i, j] <- d[j, i] <- js_par(phi[i, ], phi[j, ])
        }
    }
    d
}

# Regra do sinal: a coordenada de maior |valor| de cada eixo fica positiva
# (which.max devolve o primeiro em caso de empate).
fixar_sinal <- function(coords) {
    for (eixo in seq_len(ncol(coords))) {
        pivo <- which.max(abs(coords[, eixo]))
        if (coords[pivo, eixo] < 0) coords[, eixo] <- -coords[, eixo]
    }
    coords
}

# PCoA a mao: dupla centralizacao de D*D, eigen, dois maiores autovalores.
pcoa_a_mao <- function(d) {
    k <- nrow(d)
    j <- diag(k) - matrix(1 / k, nrow = k, ncol = k)
    b <- -0.5 * j %*% (d * d) %*% j
    e <- eigen(b, symmetric = TRUE)
    ev <- e$values[1:2]
    coords <- e$vectors[, 1:2, drop = FALSE] %*% diag(sqrt(pmax(ev, 0)))
    list(valores = e$values, coords = fixar_sinal(coords))
}

# PCoA por stats::cmdscale (recebe D, nao D ao quadrado).
pcoa_cmdscale <- function(d) {
    r <- cmdscale(d, k = 2, eig = TRUE)
    if (ncol(r$points) != 2) stop("cmdscale devolveu menos de 2 eixos")
    list(valores = r$eig, coords = fixar_sinal(unname(r$points)))
}

proporcoes <- function(theta_arq, tam_arq, topicos) {
    th <- ler_csv(theta_arq, c("doc_id", "topico", "peso"))
    tm <- ler_csv(tam_arq, c("doc_id", "n_tokens"))
    if (anyDuplicated(tm$doc_id) > 0) stop("doc_id repetido em tamanhos")
    freq <- setNames(numeric(length(topicos)), as.character(topicos))
    for (i in seq_len(nrow(th))) {
        pos <- match(th$doc_id[i], tm$doc_id)
        if (is.na(pos)) stop("doc_id sem tamanho: ", th$doc_id[i])
        t <- as.character(as.integer(th$topico[i]))
        freq[t] <- freq[t] + as.numeric(th$peso[i]) * as.numeric(tm$n_tokens[pos])
    }
    freq <- pmax(freq, EPS)
    freq / sum(freq)
}

rotulo_do_topico <- function(phi_linha) {
    ordem <- order(-phi_linha, names(phi_linha), method = "radix")
    paste(names(phi_linha)[ordem[seq_len(TOP_TERMOS)]], collapse = SEP_ROTULO)
}

# ---- Programa principal ----
args <- commandArgs(trailingOnly = FALSE)
arq <- sub("^--file=", "", args[grep("^--file=", args)])
pasta <- commandArgs(trailingOnly = TRUE)
if (length(pasta) >= 1) {
    pasta <- pasta[[1]]
} else {
    pasta <- file.path(dirname(normalizePath(arq)), "..", "tests",
                       "fixtures", "mapa_topicos")
}
pasta <- normalizePath(pasta, mustWork = TRUE)

cat(sprintf("R %s\n", as.character(getRversion())))
phi <- ler_phi(file.path(pasta, ARQ_PHI))
k <- nrow(phi)
topicos <- as.integer(rownames(phi))
cat(sprintf("%d topicos, %d formas\n", k, ncol(phi)))

d <- matriz_js(phi)
a_mao <- pcoa_a_mao(d)
r_cmd <- pcoa_cmdscale(d)
dif_coords <- max(abs(a_mao$coords - r_cmd$coords))
dif_valores <- max(abs(a_mao$valores - r_cmd$valores))
cat(sprintf("autovalores de B: %s\n",
            paste(sprintf("%.17g", a_mao$valores), collapse = " ")))
cat(sprintf("cmdscale x dupla centralizacao: coordenadas %.3g, autovalores %.3g\n",
            dif_coords, dif_valores))
if (dif_coords > TOLERANCIA_CONFERENCIA ||
    dif_valores > TOLERANCIA_CONFERENCIA) {
    stop("cmdscale diverge da dupla centralizacao feita a mao")
}
if (any(a_mao$valores[1:2] <= 0)) stop("autovalor dos dois eixos nao positivo")

prop <- proporcoes(file.path(pasta, ARQ_THETA), file.path(pasta, ARQ_TAMANHOS),
                   topicos)
if (abs(sum(prop) - 1) > 1e-15) stop("proporcoes nao somam 1")

linhas_mapa <- character(k)
for (i in seq_len(k)) {
    linhas_mapa[i] <- paste(
        c(as.character(topicos[i]),
          formatar(c(r_cmd$coords[i, 1], r_cmd$coords[i, 2], prop[i])),
          rotulo_do_topico(phi[i, ])),
        collapse = ";")
}
gravar_csv(CAB_MAPA, linhas_mapa, file.path(pasta, ARQ_MAPA))

linhas_dist <- character(0)
for (i in seq_len(k - 1L)) {
    for (j in (i + 1L):k) {
        linhas_dist <- c(linhas_dist,
                         paste(c(as.character(topicos[i]),
                                 as.character(topicos[j]),
                                 formatar(d[i, j])), collapse = ";"))
    }
}
gravar_csv(CAB_DIST, linhas_dist, file.path(pasta, ARQ_DIST))
cat(sprintf("%d topicos, %d pares gravados\n", k, length(linhas_dist)))
cat("\nMAPA_TOPICOS_REFERENCE_OK\n")
