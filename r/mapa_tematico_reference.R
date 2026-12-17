#!/usr/bin/env Rscript
# Referencia do mapa tematico (diagrama estrategico) por indice de equivalencia
# e medidas de Callon (B5-6).
#
# Le tests/fixtures/mapa_tematico/dtm.csv (separador ";", primeira coluna
# uce_id, uma coluna por forma ativa com 0 ou 1, o mesmo formato do dtm.csv do
# pipeline) e tests/fixtures/mapa_tematico/particao.csv (forma;comunidade, a
# particao ESPERADA, fixada a mao). O script NAO roda Louvain: dada a particao,
# calcula arestas, centralidade, densidade, medianas e quadrantes, e grava
# arestas_r.csv, comunidades_r.csv, nos_r.csv e medianas_r.csv na pasta do
# fixture.
#
# Uso: Rscript r/mapa_tematico_reference.R [<pasta_do_fixture>]
#   Sem argumento, usa tests/fixtures/mapa_tematico ao lado deste script.
#
# Tudo e calculado por laco explicito sobre as UCEs e sobre as arestas, sem
# pacote algum alem do R base. Definicoes (definicao propria do projeto):
#   c_i    = numero de UCEs com a forma i (coluna "n_uce" de nos_r.csv)
#   c_ij   = numero de UCEs com as formas i e j juntas (coluna "coocorrencia")
#   E_ij   = (c_ij * c_ij) / (c_i * c_j), indice de equivalencia (Callon)
#   formas = as TOP_FORMAS de maior n_uce (empate pela forma em ordem de ponto
#            de codigo), os nos do grafo; nenhuma forma sai por falta de aresta
#   arestas = pares com c_ij >= MIN_COOC, as MAX_ARESTAS de maior E (empate por
#            c_ij decrescente e depois por forma_a e forma_b em ordem de ponto
#            de codigo, com forma_a antes de forma_b), peso = E
#   centralidade da comunidade = 10 * soma de E das arestas com uma ponta dentro
#            e outra fora da comunidade
#   densidade da comunidade    = 100 * soma de E das arestas com as duas pontas
#            dentro da comunidade / numero de formas da comunidade
#   comunidade com 1 forma: fica fora do diagrama (quadrante vazio) e fora do
#            calculo das medianas (criterio "exclui_singleton", o primario)
#   mediana  = median() do R sobre as comunidades do criterio, das duas medidas
#   quadrante: "acima" quer dizer >= mediana e "abaixo" quer dizer < mediana
#            motor: centralidade acima e densidade acima
#            basico: centralidade acima e densidade abaixo
#            especializado: centralidade abaixo e densidade acima
#            periferico: as duas abaixo
#   rotulo = as 2 formas de maior n_uce da comunidade (empate pela forma em
#            ordem de ponto de codigo)
# O criterio alternativo "inclui_singleton" (comunidades de 1 forma entram na
# mediana, com centralidade e densidade 0 se nao tiverem aresta) sai em
# medianas_r.csv e na coluna quadrante_com_singleton, so como informacao.
#
# Formato de saida: separador ";", ponto decimal, cabecalho na primeira linha,
# 17 algarismos significativos (sprintf("%.17g")) em todo valor numerico (as
# contagens saem como inteiros, ex.: "7"), -0 gravado como 0.

# ---- Constantes ----
ARQ_DTM <- "dtm.csv"
ARQ_PARTICAO <- "particao.csv"
ARQ_ARESTAS <- "arestas_r.csv"
ARQ_COMUNIDADES <- "comunidades_r.csv"
ARQ_NOS <- "nos_r.csv"
ARQ_MEDIANAS <- "medianas_r.csv"
COLUNA_ID <- "uce_id"
MIN_COOC <- 2L          # padrao do --min-cooc
TOP_FORMAS <- 120L      # padrao do --top (maior que as 16 formas do fixture)
MAX_ARESTAS <- 400L     # padrao do --max-arestas (maior que as arestas do fixture)
FATOR_CENTRALIDADE <- 10
FATOR_DENSIDADE <- 100
N_ROTULO <- 2L
CABECALHO_ARESTAS <- c("forma_a", "forma_b", "coocorrencia", "equivalencia")
CABECALHO_COMUNIDADES <- c("comunidade", "n_formas", "centralidade",
                           "densidade", "quadrante", "rotulo_1", "rotulo_2",
                           "quadrante_com_singleton")
CABECALHO_NOS <- c("forma", "comunidade", "n_uce")
CABECALHO_MEDIANAS <- c("criterio", "mediana_centralidade",
                        "mediana_densidade")

formatar <- function(x) {
    x <- as.numeric(x) + 0  # + 0 troca -0 por 0
    ifelse(is.nan(x), "NaN",
           ifelse(is.na(x), "NA", sprintf("%.17g", x)))
}

# Ordem de byte (ordem de C), igual a de ponto de codigo do Python em UTF-8 NFC.
ordem_codigo <- function(...) order(..., method = "radix")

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
    if (anyDuplicated(d[[COLUNA_ID]]) > 0) stop("uce_id repetido")
    formas <- names(d)[-1]
    if (anyDuplicated(formas) > 0) stop("Forma repetida")
    valores <- as.matrix(d[, -1, drop = FALSE])
    if (!all(valores %in% c("0", "1"))) {
        stop("A matriz tem valor diferente de 0 e 1")
    }
    matrix(as.integer(valores), nrow = nrow(d),
           dimnames = list(d[[COLUNA_ID]], formas))
}

# Particao forma;comunidade como vetor inteiro nomeado pela forma.
ler_particao <- function(caminho) {
    d <- read.csv2(caminho, header = TRUE, colClasses = "character",
                   encoding = "UTF-8", quote = "", comment.char = "",
                   check.names = FALSE)
    if (!identical(names(d), c("forma", "comunidade"))) {
        stop("Cabecalho inesperado em ", caminho)
    }
    if (anyDuplicated(d$forma) > 0) stop("Forma repetida na particao")
    setNames(as.integer(d$comunidade), d$forma)
}

# Formas escolhidas: as TOP_FORMAS de maior n_uce, empate pela forma.
escolher_formas <- function(n_uce) {
    nomes <- names(n_uce)
    ord <- ordem_codigo(-n_uce, nomes)
    nomes[ord][seq_len(min(TOP_FORMAS, length(nomes)))]
}

# n_uce e coocorrencia por laco explicito sobre as UCEs.
contar_cooc <- function(presenca, formas) {
    p <- length(formas)
    n_uce <- setNames(integer(p), formas)
    cooc <- matrix(0L, nrow = p, ncol = p, dimnames = list(formas, formas))
    for (i in seq_len(nrow(presenca))) {
        presentes <- formas[presenca[i, formas] == 1L]
        for (k in seq_along(presentes)) {
            n_uce[[presentes[k]]] <- n_uce[[presentes[k]]] + 1L
        }
        if (length(presentes) >= 2L) {
            for (a in seq_len(length(presentes) - 1L)) {
                for (b in (a + 1L):length(presentes)) {
                    cooc[presentes[a], presentes[b]] <-
                        cooc[presentes[a], presentes[b]] + 1L
                    cooc[presentes[b], presentes[a]] <-
                        cooc[presentes[b], presentes[a]] + 1L
                }
            }
        }
    }
    list(n_uce = n_uce, cooc = cooc)
}

# Arestas com c_ij >= MIN_COOC, ordenadas e cortadas em MAX_ARESTAS.
montar_arestas <- function(n_uce, cooc, formas) {
    fa <- character(0)
    fb <- character(0)
    cij <- integer(0)
    eq <- numeric(0)
    ordenadas <- formas[ordem_codigo(formas)]
    for (a in seq_len(length(ordenadas) - 1L)) {
        for (b in (a + 1L):length(ordenadas)) {
            n <- cooc[ordenadas[a], ordenadas[b]]
            if (n >= MIN_COOC) {
                fa <- c(fa, ordenadas[a])
                fb <- c(fb, ordenadas[b])
                cij <- c(cij, n)
                eq <- c(eq, (n * n) / (n_uce[[ordenadas[a]]] *
                                       n_uce[[ordenadas[b]]]))
            }
        }
    }
    ord <- ordem_codigo(-eq, -cij, fa, fb)
    ord <- ord[seq_len(min(MAX_ARESTAS, length(ord)))]
    data.frame(forma_a = fa[ord], forma_b = fb[ord], coocorrencia = cij[ord],
               equivalencia = eq[ord], stringsAsFactors = FALSE)
}

quadrante <- function(cent, dens, med_cent, med_dens) {
    if (cent >= med_cent) {
        if (dens >= med_dens) "motor" else "basico"
    } else {
        if (dens >= med_dens) "especializado" else "periferico"
    }
}

# Centralidade, densidade e numero de formas por comunidade, por laco sobre as
# arestas na ordem do arquivo.
medir_comunidades <- function(arestas, particao, formas) {
    ids <- sort(unique(particao[formas]))
    n_formas <- setNames(integer(length(ids)), ids)
    soma_fora <- setNames(numeric(length(ids)), ids)
    soma_dentro <- setNames(numeric(length(ids)), ids)
    for (f in formas) {
        id <- as.character(particao[[f]])
        n_formas[[id]] <- n_formas[[id]] + 1L
    }
    for (i in seq_len(nrow(arestas))) {
        ca <- as.character(particao[[arestas$forma_a[i]]])
        cb <- as.character(particao[[arestas$forma_b[i]]])
        w <- arestas$equivalencia[i]
        if (ca == cb) {
            soma_dentro[[ca]] <- soma_dentro[[ca]] + w
        } else {
            soma_fora[[ca]] <- soma_fora[[ca]] + w
            soma_fora[[cb]] <- soma_fora[[cb]] + w
        }
    }
    data.frame(comunidade = as.integer(ids), n_formas = as.integer(n_formas),
               centralidade = FATOR_CENTRALIDADE * as.numeric(soma_fora),
               densidade = FATOR_DENSIDADE * as.numeric(soma_dentro) /
                   as.numeric(n_formas),
               stringsAsFactors = FALSE)
}

# ---- Programa principal ----
args <- commandArgs(trailingOnly = FALSE)
arq <- sub("^--file=", "", args[grep("^--file=", args)])
pasta <- commandArgs(trailingOnly = TRUE)
if (length(pasta) >= 1) {
    pasta <- pasta[[1]]
} else {
    pasta <- file.path(dirname(normalizePath(arq)), "..", "tests",
                       "fixtures", "mapa_tematico")
}
pasta <- normalizePath(pasta, mustWork = TRUE)

cat(sprintf("R %s\n", as.character(getRversion())))
presenca <- ler_matriz(file.path(pasta, ARQ_DTM))
particao <- ler_particao(file.path(pasta, ARQ_PARTICAO))
cat(sprintf("%d UCEs, %d formas na matriz, %d formas na particao\n",
            nrow(presenca), ncol(presenca), length(particao)))

todas <- colnames(presenca)
bruto <- contar_cooc(presenca, todas)
formas <- escolher_formas(bruto$n_uce)
if (!setequal(formas, names(particao))) {
    stop("A particao nao cobre exatamente as formas escolhidas")
}
arestas <- montar_arestas(bruto$n_uce, bruto$cooc, formas)
comunidades <- medir_comunidades(arestas, particao, formas)

# Medianas pelos dois criterios.
grande <- comunidades$n_formas >= 2L
med_exclui <- c(median(comunidades$centralidade[grande]),
                median(comunidades$densidade[grande]))
med_inclui <- c(median(comunidades$centralidade),
                median(comunidades$densidade))

# Rotulo: as N_ROTULO formas de maior n_uce da comunidade.
rotulo <- function(id) {
    fs <- formas[particao[formas] == id]
    fs <- fs[ordem_codigo(-bruto$n_uce[fs], fs)]
    c(fs, rep("", N_ROTULO))[seq_len(N_ROTULO)]
}

linhas_com <- character(0)
for (i in seq_len(nrow(comunidades))) {
    cm <- comunidades[i, ]
    q_prim <- if (cm$n_formas >= 2L) {
        quadrante(cm$centralidade, cm$densidade, med_exclui[1], med_exclui[2])
    } else {
        ""
    }
    q_alt <- quadrante(cm$centralidade, cm$densidade, med_inclui[1],
                       med_inclui[2])
    r <- rotulo(cm$comunidade)
    linhas_com <- c(linhas_com, paste(
        c(formatar(c(cm$comunidade, cm$n_formas, cm$centralidade,
                     cm$densidade)), q_prim, r, q_alt), collapse = ";"))
}

linhas_ar <- character(nrow(arestas))
for (i in seq_len(nrow(arestas))) {
    linhas_ar[i] <- paste(c(arestas$forma_a[i], arestas$forma_b[i],
                            formatar(c(arestas$coocorrencia[i],
                                       arestas$equivalencia[i]))),
                          collapse = ";")
}

linhas_nos <- character(length(formas))
for (i in seq_along(formas)) {
    linhas_nos[i] <- paste(c(formas[i],
                             formatar(c(particao[[formas[i]]],
                                        bruto$n_uce[[formas[i]]]))),
                           collapse = ";")
}

linhas_med <- c(
    paste(c("exclui_singleton", formatar(med_exclui)), collapse = ";"),
    paste(c("inclui_singleton", formatar(med_inclui)), collapse = ";"))

gravar_csv(CABECALHO_ARESTAS, linhas_ar, file.path(pasta, ARQ_ARESTAS))
gravar_csv(CABECALHO_COMUNIDADES, linhas_com,
           file.path(pasta, ARQ_COMUNIDADES))
gravar_csv(CABECALHO_NOS, linhas_nos, file.path(pasta, ARQ_NOS))
gravar_csv(CABECALHO_MEDIANAS, linhas_med, file.path(pasta, ARQ_MEDIANAS))
cat(sprintf("%d formas, %d arestas, %d comunidades\n", length(formas),
            nrow(arestas), nrow(comunidades)))
cat("\nMAPA_TEMATICO_REFERENCE_OK\n")
