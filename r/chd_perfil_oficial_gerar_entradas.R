#!/usr/bin/env Rscript
# Gera as entradas dos fixtures do perfil oficial (brief extra 2): matriz.csv
# (UCE x forma, binaria, separador ";") e particao.csv (uce_id;classe, com 0 para
# a UCE fora da classificacao), em duas pastas:
#   pequeno/   entradas desenhadas a mao, para exercitar cada caso-limite;
#   aleatorio/ entradas maiores e aleatorias, com semente fixa;
#   quase_empate/ duas formas cujo qui2 fica a menos de um ulp da meia unidade
#              da 3a casa, onde o round do R 4.x e o do Python divergem.
# Tudo e' inventado: formas genericas de saude, nenhum texto de corpus real.
#
# Uso: Rscript r/chd_perfil_oficial_gerar_entradas.R [<pasta_raiz_do_fixture>]
#   Sem argumento, usa tests/fixtures/chd_perfil_oficial ao lado deste script.
# Duas execucoes dao arquivos identicos (nenhum sorteio fora do set.seed).

# ---- Constantes ----
SEMENTE_ALEATORIO <- 20261215L
TAMANHOS_PEQUENO <- c(40L, 30L, 24L)   # UCEs das classes 1, 2 e 3
N_CLASSE0_PEQUENO <- 6L
TAMANHOS_ALEATORIO <- c(70L, 55L, 45L, 40L, 30L)
N_CLASSE0_ALEATORIO <- 30L
N_FORMAS_ALEATORIO <- 220L
# quase_empate: classes 1 e 2 com 24 e 75 UCEs (nst 99). Por forma, as UCEs
# com a forma em cada classe. pressão (7, 59) da qui2 -20,0475 na classe 1
# (double 20.047499999999999) e glicemia (10, 65) da -20.047500000000003: o
# round do R da -20,048 nas duas (empate, fica a ordem das colunas), e o do
# Python da -20,047 na primeira. Na classe 2, o mesmo com sinal +.
TAMANHOS_QUASE_EMPATE <- c(24L, 75L)
ESPECIFICACAO_QUASE_EMPATE <- list(
    list("pressão",  7, 59),
    list("glicemia", 10, 65)
)

# Cada forma do fixture pequeno: nome, UCEs em cada classe 1..3 e na classe 0.
# A ordem das linhas e' a ordem das colunas de matriz.csv, de proposito fora
# da ordem alfabetica (o desempate do oficial segue a ordem das formas).
# Colunas: forma, c1, c2, c3, c0, e o que o caso exercita.
ESPECIFICACAO_PEQUENO <- list(
    list("saúde",       40, 30, 24, 3),  # em todas as UCEs classificadas (0/0)
    list("dor",         20,  5,  2, 1),  # empate exato com dieta (3 classes)
    list("vacina",       1,  1,  0, 3),  # rs 2 com 3 UCEs no total: cortada
    list("medicação",   28, 12,  8, 0),  # quase empate na classe 1 (+9,9916)
    list("tosse",        0,  1,  0, 0),  # rs 1: cortada
    list("consulta",    24, 12, 10, 2),  # classe 1: +3,411 (entre 2 e 3,84)
    list("dieta",       20,  5,  2, 0),  # empate exato com dor
    list("gripe",        0,  0,  0, 4),  # so na classe 0: rs 0, cortada
    list("tratamento",  38, 20, 17, 0),  # quase empate na classe 1 (+9,9920)
    list("internação",   0, 15, 12, 0),  # ausente da classe 1, antiperfil forte
    list("febre",        2,  0,  0, 0),  # rs 2: cortada (qui2 +2,76 na classe 1)
    list("retorno",      3,  0,  0, 0),  # rs 3: o limite do filtro
    list("exame",        0,  1,  2, 1),  # rs 3, ausente da classe 1 (-2,295)
    list("atendimento", 40, 30, 23, 0),  # classe 3: -2,948 (entre -3,84 e -2)
    list("curativo",     0,  0,  2, 1),  # rs 2: cortada (qui2 +5,96 na classe 3)
    list("cirurgia",    10,  7,  1, 0),  # quase empate no antiperfil da classe 3
    list("urgência",     0,  0, 10, 0),  # ausente das classes 1 e 2
    list("fila",        12, 10, 12, 2),  # classe 3: +2,67 (entre 2 e 3,84)
    list("espera",      20, 10, 12, 0),  # classe 2: -2,295 (entre -3,84 e -2)
    list("acolhimento", 16, 16,  8, 1),  # classe 2: +2,095 (entre 2 e 3,84)
    list("enfermeira",  26, 18,  9, 0),  # quase empate no antiperfil da classe 3
    list("plano_saúde", 14, 14, 10, 0),  # tudo abaixo de |2|
    list("preço",       22, 14, 14, 0),  # tudo abaixo de |2|
    list("remédio",     18, 12, 10, 2)   # tudo abaixo de |2|
)

pasta_do_script <- function() {
    args <- commandArgs(trailingOnly = FALSE)
    arq <- sub("^--file=", "", args[grepl("^--file=", args)])
    if (length(arq) == 0) return(getwd())
    dirname(normalizePath(arq[[1]]))
}

# Grava matriz.csv e particao.csv. `matriz` tem UCEs nas linhas e formas nas
# colunas, `classes` e' o vetor da classe de cada UCE (0 fora da classificacao).
gravar_entradas <- function(pasta, matriz, classes) {
    dir.create(pasta, recursive = TRUE, showWarnings = FALSE)
    ids <- sprintf("u%03d", seq_along(classes))
    linhas <- c(
        paste(c("uce_id", colnames(matriz)), collapse = ";"),
        vapply(seq_along(ids), function(i) {
            paste(c(ids[[i]], matriz[i, ]), collapse = ";")
        }, character(1))
    )
    con <- file(file.path(pasta, "matriz.csv"), open = "wb")
    writeLines(enc2utf8(linhas), con, useBytes = TRUE)
    close(con)
    con <- file(file.path(pasta, "particao.csv"), open = "wb")
    writeLines(c("uce_id;classe", paste(ids, classes, sep = ";")), con,
               useBytes = TRUE)
    close(con)
}

# UCEs 1..n da classe sao marcadas em janela ciclica de tamanho `quantas`.
janela <- function(n, quantas, deslocamento) {
    if (quantas == 0) return(integer(0))
    ((deslocamento + seq_len(quantas) - 1L) %% n) + 1L
}

gerar_pequeno <- function(pasta) {
    tamanhos <- c(TAMANHOS_PEQUENO, N_CLASSE0_PEQUENO)
    classes <- rep(c(1L, 2L, 3L, 0L), times = tamanhos)
    inicio <- cumsum(c(0L, tamanhos))[1:4]
    formas <- vapply(ESPECIFICACAO_PEQUENO, `[[`, character(1), 1)
    matriz <- matrix(0L, nrow = length(classes), ncol = length(formas),
                     dimnames = list(NULL, formas))
    for (j in seq_along(ESPECIFICACAO_PEQUENO)) {
        espec <- ESPECIFICACAO_PEQUENO[[j]]
        for (b in 1:4) {   # b = 1..3 classes, 4 = classe 0
            quantas <- as.integer(espec[[b + 1]])
            stopifnot(quantas <= tamanhos[[b]])
            dentro <- janela(tamanhos[[b]], quantas, (j * 7L + b * 3L))
            matriz[inicio[[b]] + dentro, j] <- 1L
        }
    }
    gravar_entradas(pasta, matriz, classes)
}

gerar_aleatorio <- function(pasta) {
    set.seed(SEMENTE_ALEATORIO)
    tamanhos <- c(TAMANHOS_ALEATORIO, N_CLASSE0_ALEATORIO)
    n_classes <- length(TAMANHOS_ALEATORIO)
    classes <- rep(c(seq_len(n_classes), 0L), times = tamanhos)
    # Probabilidade basal por forma (muitas raras) e efeito de cada classe.
    base <- plogis(rnorm(N_FORMAS_ALEATORIO, mean = -2.6, sd = 1.3))
    efeito <- matrix(rnorm(N_FORMAS_ALEATORIO * n_classes, sd = 1.1),
                     nrow = N_FORMAS_ALEATORIO)
    nomes <- sprintf("termo%03d", seq_len(N_FORMAS_ALEATORIO))
    matriz <- matrix(0L, nrow = length(classes), ncol = N_FORMAS_ALEATORIO,
                     dimnames = list(NULL, nomes))
    for (j in seq_len(N_FORMAS_ALEATORIO)) {
        for (i in seq_along(classes)) {
            k <- classes[[i]]
            desloc <- if (k == 0L) 0 else efeito[j, k]
            p <- plogis(qlogis(base[[j]]) + desloc)
            matriz[i, j] <- as.integer(runif(1) < p)
        }
    }
    ordem <- sample(N_FORMAS_ALEATORIO)   # colunas fora da ordem alfabetica
    gravar_entradas(pasta, matriz[, ordem], classes)
}

gerar_quase_empate <- function(pasta) {
    classes <- rep(c(1L, 2L), times = TAMANHOS_QUASE_EMPATE)
    inicio <- c(0L, TAMANHOS_QUASE_EMPATE[[1]])
    formas <- vapply(ESPECIFICACAO_QUASE_EMPATE, `[[`, character(1), 1)
    matriz <- matrix(0L, nrow = length(classes), ncol = length(formas),
                     dimnames = list(NULL, formas))
    for (j in seq_along(ESPECIFICACAO_QUASE_EMPATE)) {
        for (b in 1:2) {
            quantas <- as.integer(ESPECIFICACAO_QUASE_EMPATE[[j]][[b + 1]])
            matriz[inicio[[b]] + seq_len(quantas), j] <- 1L
        }
    }
    gravar_entradas(pasta, matriz, classes)
}

args <- commandArgs(trailingOnly = TRUE)
raiz <- if (length(args) >= 1) {
    args[[1]]
} else {
    file.path(pasta_do_script(), "..", "tests", "fixtures", "chd_perfil_oficial")
}
gerar_pequeno(file.path(raiz, "pequeno"))
gerar_aleatorio(file.path(raiz, "aleatorio"))
gerar_quase_empate(file.path(raiz, "quase_empate"))
cat(sprintf("Entradas gravadas em %s\n", raiz))
cat("CHD_PERFIL_OFICIAL_ENTRADAS_OK\n")
