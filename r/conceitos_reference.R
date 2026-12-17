#!/usr/bin/env Rscript
# Referencia da analise de conceitos com dicionario manual (B5-2).
#
# Le tests/fixtures/conceitos/sequencias.csv (separador ";", colunas uce_id,
# posicao, lema: um lema ativo por linha, na ordem do texto) e
# tests/fixtures/conceitos/dicionario.csv (conceito;lema, uma linha por par).
# Grava, para cada tamanho de janela de JANELAS, o arquivo conceitos_r_j<w>.csv
# na pasta do fixture.
#
# Uso: Rscript r/conceitos_reference.R [<pasta_do_fixture>]
#   Sem argumento, usa tests/fixtures/conceitos ao lado deste script.
#
# Regra da janela, por UCE com n lemas e janela de tamanho w:
#   - se n >= w, as janelas comecam nas posicoes 1, 2, ..., n - w + 1 e a
#     janela que comeca em i cobre as posicoes i a i + w - 1 (n - w + 1
#     janelas, deslizando de 1 em 1);
#   - se n < w, ha uma janela so, que cobre as posicoes 1 a n.
#   A janela nao atravessa UCE. Em cada janela vale o CONJUNTO dos conceitos
#   presentes (conceito repetido na janela conta uma vez) e cada par de
#   conceitos distintos presentes ganha 1. Lema fora do dicionario nao conta
#   como conceito, mas ocupa posicao na janela.
#
# Frequencia do conceito (independe da janela):
#   n_termos   = lemas do dicionario para o conceito (inclui lema que nao
#                aparece nas sequencias)
#   ocorrencias = soma, sobre todas as UCEs, das posicoes cujo lema pertence
#                ao conceito (contagem com repeticao)
#   n_uce      = UCEs com pelo menos uma ocorrencia do conceito
#
# Formato de saida (separador ";", cabecalho na primeira linha, LF, inteiros,
# sem data nem hora). Colunas: tipo;item_1;item_2;v1;v2;v3. Quatro tipos, nesta
# ordem de linhas:
#   freq   item_1 = conceito, item_2 vazio, v1 = n_termos, v2 = ocorrencias,
#          v3 = n_uce. Linhas em ordem de ponto de codigo do conceito.
#   aresta item_1 e item_2 = par de conceitos com item_1 < item_2 em ordem de
#          ponto de codigo (NFC), v1 = janelas, v2 e v3 vazios. So pares com
#          janelas > 0, por janelas decrescente e depois item_1 e item_2.
#   uce    item_1 = uce_id, item_2 vazio, v1 = n_lemas, v2 = n_janelas,
#          v3 = conceitos distintos na UCE. Linhas na ordem das UCEs do
#          arquivo de sequencias.
#   total  item_1 = "corpus", item_2 vazio, v1 = n de UCEs, v2 = soma das
#          janelas, v3 = n de arestas.
# Ordem de ponto de codigo = order(method = "radix"), ordem de byte de C, que
# em UTF-8 coincide com o sorted() do Python.

# ---- Constantes ----
JANELAS <- c(10L, 3L)
ARQ_SEQUENCIAS <- "sequencias.csv"
ARQ_DICIONARIO <- "dicionario.csv"
CABECALHO <- c("tipo", "item_1", "item_2", "v1", "v2", "v3")
COLUNAS_SEQUENCIAS <- c("uce_id", "posicao", "lema")
COLUNAS_DICIONARIO <- c("conceito", "lema")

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

# Lista de vetores de lemas, um por UCE, na ordem das UCEs do arquivo e na
# ordem de posicao dentro de cada UCE.
ler_sequencias <- function(caminho) {
    d <- ler_tabela(caminho, COLUNAS_SEQUENCIAS)
    ids <- unique(d$uce_id)
    sequencias <- list()
    for (id in ids) {
        sub <- d[d$uce_id == id, , drop = FALSE]
        pos <- as.integer(sub$posicao)
        if (!identical(sort(pos), seq_along(pos))) {
            stop("Posicoes de ", id, " nao vao de 1 a n sem repeticao")
        }
        sequencias[[id]] <- sub$lema[order(pos)]
    }
    sequencias
}

# Vetor nomeado lema -> conceito, com os conceitos em ordem de ponto de codigo
# no atributo "conceitos" e a contagem de termos em "n_termos".
ler_dicionario <- function(caminho) {
    d <- ler_tabela(caminho, COLUNAS_DICIONARIO)
    if (anyDuplicated(d$lema) > 0) {
        stop("Lema em dois conceitos (ou repetido) em ", caminho)
    }
    conceitos <- sort(unique(d$conceito), method = "radix")
    mapa <- d$conceito
    names(mapa) <- d$lema
    n_termos <- integer(length(conceitos))
    names(n_termos) <- conceitos
    for (c_ in conceitos) {
        n_termos[[c_]] <- sum(d$conceito == c_)
    }
    list(mapa = mapa, conceitos = conceitos, n_termos = n_termos)
}

# Frequencias por laco explicito sobre as UCEs e as posicoes.
contar_frequencias <- function(sequencias, dic) {
    ocorrencias <- integer(length(dic$conceitos))
    n_uce <- integer(length(dic$conceitos))
    names(ocorrencias) <- dic$conceitos
    names(n_uce) <- dic$conceitos
    for (lemas in sequencias) {
        vistos <- character(0)
        for (lema in lemas) {
            if (lema %in% names(dic$mapa)) {
                conceito <- dic$mapa[[lema]]
                ocorrencias[[conceito]] <- ocorrencias[[conceito]] + 1L
                vistos <- c(vistos, conceito)
            }
        }
        for (conceito in unique(vistos)) {
            n_uce[[conceito]] <- n_uce[[conceito]] + 1L
        }
    }
    list(ocorrencias = ocorrencias, n_uce = n_uce)
}

# Pares por laco explicito sobre as UCEs e as janelas. Devolve a matriz
# (conceito x conceito, so o triangulo superior e usado) de janelas e a
# contagem de janelas por UCE.
contar_janelas <- function(sequencias, dic, w) {
    k <- length(dic$conceitos)
    pares <- matrix(0L, nrow = k, ncol = k,
                    dimnames = list(dic$conceitos, dic$conceitos))
    n_janelas <- integer(length(sequencias))
    for (u in seq_along(sequencias)) {
        lemas <- sequencias[[u]]
        n <- length(lemas)
        if (n >= w) {
            inicios <- seq_len(n - w + 1L)
            tamanho <- w
        } else {
            inicios <- 1L
            tamanho <- n
        }
        n_janelas[u] <- length(inicios)
        for (i in inicios) {
            presentes <- character(0)
            for (p in i:(i + tamanho - 1L)) {
                lema <- lemas[p]
                if (lema %in% names(dic$mapa)) {
                    presentes <- c(presentes, dic$mapa[[lema]])
                }
            }
            presentes <- sort(unique(presentes), method = "radix")
            if (length(presentes) >= 2L) {
                for (x in 1:(length(presentes) - 1L)) {
                    for (y in (x + 1L):length(presentes)) {
                        pares[presentes[x], presentes[y]] <-
                            pares[presentes[x], presentes[y]] + 1L
                    }
                }
            }
        }
    }
    list(pares = pares, n_janelas = n_janelas)
}

linhas_do_arquivo <- function(sequencias, dic, freq, janelas) {
    linhas <- character(0)
    for (c_ in dic$conceitos) {
        linhas <- c(linhas, sprintf("freq;%s;;%d;%d;%d", c_,
                                    dic$n_termos[[c_]], freq$ocorrencias[[c_]],
                                    freq$n_uce[[c_]]))
    }
    a <- character(0)
    b <- character(0)
    v <- integer(0)
    k <- length(dic$conceitos)
    for (x in seq_len(k)) {
        for (y in seq_len(k)) {
            if (x < y && janelas$pares[x, y] > 0L) {
                a <- c(a, dic$conceitos[x])
                b <- c(b, dic$conceitos[y])
                v <- c(v, janelas$pares[x, y])
            }
        }
    }
    ordem <- order(-v, a, b, method = "radix")
    for (i in ordem) {
        linhas <- c(linhas, sprintf("aresta;%s;%s;%d;;", a[i], b[i], v[i]))
    }
    for (u in seq_along(sequencias)) {
        lemas <- sequencias[[u]]
        conceitos_uce <- unique(dic$mapa[lemas[lemas %in% names(dic$mapa)]])
        linhas <- c(linhas, sprintf("uce;%s;;%d;%d;%d", names(sequencias)[u],
                                    length(lemas), janelas$n_janelas[u],
                                    length(conceitos_uce)))
    }
    linhas <- c(linhas, sprintf("total;corpus;;%d;%d;%d", length(sequencias),
                                sum(janelas$n_janelas), length(a)))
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
                       "fixtures", "conceitos")
}
pasta <- normalizePath(pasta, mustWork = TRUE)

cat(sprintf("R %s\n", as.character(getRversion())))
sequencias <- ler_sequencias(file.path(pasta, ARQ_SEQUENCIAS))
dic <- ler_dicionario(file.path(pasta, ARQ_DICIONARIO))
cat(sprintf("%d UCEs, %d lemas no dicionario, %d conceitos\n",
            length(sequencias), length(dic$mapa), length(dic$conceitos)))

freq <- contar_frequencias(sequencias, dic)
for (w in JANELAS) {
    janelas <- contar_janelas(sequencias, dic, w)
    linhas <- linhas_do_arquivo(sequencias, dic, freq, janelas)
    saida <- file.path(pasta, sprintf("conceitos_r_j%d.csv", w))
    gravar_csv(CABECALHO, linhas, saida)
    cat(sprintf("janela %d: %d linhas gravadas\n", w, length(linhas)))
}
cat("\nCONCEITOS_REFERENCE_OK\n")
