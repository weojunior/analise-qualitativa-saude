#!/usr/bin/env Rscript
# Referencia dos candidatos a expressao multipalavra (B4-4).
#
# Le tests/fixtures/expressoes/tokens.csv (separador ";", colunas
# uce_id;posicao;token;ativo, ativo 1 ou 0, as formas de superficie de cada UCE
# na ordem do texto, sem depender do pipeline) e grava
# tests/fixtures/expressoes/candidatos_r.csv com TODOS os n-gramas de 2 e de 3
# tokens das sequencias quebradas, sem corte de frequencia minima e sem corte
# dos K maiores.
#
# Uso: Rscript r/expressoes_reference.R [<pasta_do_fixture>]
#   Sem argumento, usa tests/fixtures/expressoes ao lado deste script.
#
# Tudo e calculado por laco explicito, sem pacote algum alem do R base.
#
# Quebra das sequencias (dentro de cada UCE, sem atravessar a fronteira entre
# UCEs): um token SEM LETRA (numero, pontuacao: nenhuma letra Unicode, \p{L}) ou
# COM SUBLINHADO (expressao ja fundida ou marcador) encerra a sequencia
# corrente e nao entra em n-grama. Os n-gramas sao janelas contiguas de 2 e de
# 3 tokens DENTRO de cada sequencia quebrada. Uma sequencia com menos de n
# tokens nao gera n-grama.
#
# Contagens (todas sobre as posicoes de n-grama das sequencias quebradas, ANTES
# do filtro de borda):
#   N          = numero de posicoes de n-grama (uma N por tamanho n)
#   frequencia = vezes que o n-grama ocorre
#   n_uce      = UCEs com ao menos uma ocorrencia do n-grama
#   margem k   = vezes que o token esta na posicao k de uma posicao de n-grama
# Bigramas (x y):
#   pmi = log2(f(xy) N / (f(x.) f(.y)))
#   g2  = 2 soma O ln(O / E) sobre a tabela 2x2 (O11 = f(xy),
#         O12 = f(x.) - f(xy), O21 = f(.y) - f(xy), O22 = N - O11 - O12 - O21),
#         E_ij = (soma da linha i) (soma da coluna j) / N, ln natural, termo
#         com O = 0 valendo 0 (0 ln 0 = 0), sem corte em zero
# Trigramas (x y z):
#   pmi = log2(f(xyz) N^2 / (f(x..) f(.y.) f(..z)))
#   sem g2 (coluna vazia)
# Filtro de borda (so marca, nao remove): borda_ativa = 1 quando o primeiro e o
# ultimo token do n-grama sao ativos (ativo = 1), 0 caso contrario. O token do
# meio de um trigrama pode ser inativo.
#
# Formato de saida: separador ";", ponto decimal, cabecalho na primeira linha,
# 17 algarismos significativos (sprintf("%.17g")) em todo valor numerico (as
# contagens saem como inteiros, ex.: "7"), -0 gravado como 0, g2 vazio em
# trigrama. Linhas por tamanho n (2 e depois 3) e, dentro do tamanho, por
# frequencia decrescente, n_uce decrescente e expressao em ordem de byte
# (method = "radix", ordem de C, igual a de ponto de codigo do Python para
# texto NFC), as palavras da expressao separadas por um espaco.

# ---- Constantes ----
SEP_INTERNO <- "\t"   # separa os tokens na chave interna de contagem
SEP_SAIDA <- " "      # separa as palavras na coluna "expressao"
ARQ_ENTRADA <- "tokens.csv"
ARQ_SAIDA <- "candidatos_r.csv"
CABECALHO_ENTRADA <- c("uce_id", "posicao", "token", "ativo")
CABECALHO_SAIDA <- c("expressao", "n", "frequencia", "n_uce", "pmi", "g2",
                     "borda_ativa")
TAMANHOS <- c(2L, 3L)
PADRAO_LETRA <- "\\p{L}"   # token sem nenhuma letra quebra a sequencia
MARCA_FUNDIDA <- "_"       # token com sublinhado quebra a sequencia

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

# TRUE quando o token quebra a sequencia (sem letra ou com sublinhado).
quebra_sequencia <- function(token) {
    !grepl(PADRAO_LETRA, token, perl = TRUE) ||
        grepl(MARCA_FUNDIDA, token, fixed = TRUE)
}

# Tokens por UCE: lista nomeada por uce_id, cada item com `token` e `ativo`.
ler_tokens <- function(caminho) {
    d <- read.csv2(caminho, header = TRUE, colClasses = "character",
                   encoding = "UTF-8", quote = "", comment.char = "")
    if (!identical(names(d), CABECALHO_ENTRADA)) {
        stop("Cabecalho inesperado em ", caminho)
    }
    if (any(grepl("[ \t;]", d$token))) {
        stop("Token com espaco, tabulacao ou ponto e virgula em ", caminho)
    }
    if (!all(d$ativo %in% c("0", "1"))) {
        stop("Coluna ativo com valor diferente de 0 e 1 em ", caminho)
    }
    d$posicao <- as.integer(d$posicao)
    d$ativo <- as.integer(d$ativo)
    # um token tem um unico valor de ativo no fixture (erro de digitacao)
    por_token <- tapply(d$ativo, d$token, function(v) length(unique(v)))
    if (any(por_token > 1)) {
        stop("Token com ativo diferente em linhas distintas em ", caminho)
    }
    d <- d[order(d$uce_id, d$posicao, method = "radix"), ]
    uces <- split(d, factor(d$uce_id, levels = unique(d$uce_id)))
    for (u in names(uces)) {
        if (!identical(uces[[u]]$posicao, seq_len(nrow(uces[[u]])))) {
            stop("Posicao nao contigua a partir de 1 na UCE ", u)
        }
    }
    lapply(uces, function(x) list(token = x$token, ativo = x$ativo))
}

# Quebra os tokens de uma UCE em sequencias (lista de list(token, ativo)).
quebrar <- function(uce) {
    sequencias <- list()
    atual_t <- character(0)
    atual_a <- integer(0)
    for (i in seq_along(uce$token)) {
        if (quebra_sequencia(uce$token[i])) {
            if (length(atual_t) > 0) {
                sequencias[[length(sequencias) + 1]] <-
                    list(token = atual_t, ativo = atual_a)
            }
            atual_t <- character(0)
            atual_a <- integer(0)
        } else {
            atual_t <- c(atual_t, uce$token[i])
            atual_a <- c(atual_a, uce$ativo[i])
        }
    }
    if (length(atual_t) > 0) {
        sequencias[[length(sequencias) + 1]] <-
            list(token = atual_t, ativo = atual_a)
    }
    sequencias
}

# Candidatos de tamanho n: devolve as linhas ja ordenadas e N.
calcular_candidatos <- function(uces, n) {
    freq <- new.env(hash = TRUE)                       # f do n-grama
    n_uce <- new.env(hash = TRUE)                      # UCEs com o n-grama
    borda <- new.env(hash = TRUE)                      # borda_ativa
    margens <- lapply(seq_len(n), function(k) new.env(hash = TRUE))
    chaves <- character(0)
    n_total <- 0L
    for (uce in uces) {
        vistos <- new.env(hash = TRUE)   # n-gramas ja contados nesta UCE
        for (seq_uce in quebrar(uce)) {
            tam <- length(seq_uce$token)
            if (tam < n) next
            for (i in 1:(tam - n + 1)) {
                partes <- seq_uce$token[i:(i + n - 1)]
                chave <- paste(partes, collapse = SEP_INTERNO)
                if (contar(freq, chave) == 0L) chaves <- c(chaves, chave)
                incrementar(freq, chave)
                if (contar(vistos, chave) == 0L) {
                    assign(chave, 1L, envir = vistos)
                    incrementar(n_uce, chave)
                }
                for (k in seq_len(n)) incrementar(margens[[k]], partes[k])
                ativos <- seq_uce$ativo[i:(i + n - 1)]
                assign(chave, as.integer(ativos[1] == 1L && ativos[n] == 1L),
                       envir = borda)
                n_total <- n_total + 1L
            }
        }
    }
    nomes <- gsub(SEP_INTERNO, SEP_SAIDA, chaves, fixed = TRUE)
    f_vec <- vapply(chaves, function(ch) contar(freq, ch), integer(1))
    u_vec <- vapply(chaves, function(ch) contar(n_uce, ch), integer(1))
    ordem <- order(-f_vec, -u_vec, nomes, method = "radix")
    linhas <- character(length(chaves))
    for (k in seq_along(ordem)) {
        chave <- chaves[ordem[k]]
        partes <- strsplit(chave, SEP_INTERNO, fixed = TRUE)[[1]]
        f <- as.numeric(contar(freq, chave))
        m <- vapply(seq_len(n), function(j) as.numeric(contar(margens[[j]],
                                                              partes[j])),
                    numeric(1))
        total <- as.numeric(n_total)
        if (n == 2L) {
            pmi <- log2(f * total / (m[1] * m[2]))
            o11 <- f
            o12 <- m[1] - f
            o21 <- m[2] - f
            o22 <- total - o11 - o12 - o21
            lin1 <- o11 + o12
            lin2 <- o21 + o22
            col1 <- o11 + o21
            col2 <- o12 + o22
            g2 <- formatar(2 * (termo_g2(o11, lin1 * col1 / total) +
                                termo_g2(o12, lin1 * col2 / total) +
                                termo_g2(o21, lin2 * col1 / total) +
                                termo_g2(o22, lin2 * col2 / total)))
        } else {
            pmi <- log2(f * total * total / (m[1] * m[2] * m[3]))
            g2 <- ""
        }
        linhas[k] <- paste(c(nomes[ordem[k]],
                             formatar(c(n, f, contar(n_uce, chave), pmi)),
                             g2,
                             formatar(contar(borda, chave))),
                           collapse = ";")
    }
    list(linhas = linhas, n_total = n_total)
}

# ---- Programa principal ----
args <- commandArgs(trailingOnly = FALSE)
arq <- sub("^--file=", "", args[grep("^--file=", args)])
pasta <- commandArgs(trailingOnly = TRUE)
if (length(pasta) >= 1) {
    pasta <- pasta[[1]]
} else {
    pasta <- file.path(dirname(normalizePath(arq)), "..", "tests",
                       "fixtures", "expressoes")
}
pasta <- normalizePath(pasta, mustWork = TRUE)

cat(sprintf("R %s\n", as.character(getRversion())))
uces <- ler_tokens(file.path(pasta, ARQ_ENTRADA))
cat(sprintf("%d UCEs, %d tokens no total\n", length(uces),
            sum(vapply(uces, function(u) length(u$token), integer(1)))))

todas <- character(0)
for (n in TAMANHOS) {
    res <- calcular_candidatos(uces, n)
    cat(sprintf("n = %d: N = %d, %d candidatos distintos\n", n, res$n_total,
                length(res$linhas)))
    todas <- c(todas, res$linhas)
}
gravar_csv(CABECALHO_SAIDA, todas, file.path(pasta, ARQ_SAIDA))
cat("\nEXPRESSOES_REFERENCE_OK\n")
