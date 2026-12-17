#!/usr/bin/env Rscript
# Referencia da janela deslizante de termos (B6-3).
#
# Le tests/fixtures/janela/sequencia.csv (separador ";", cabecalho
# uci_id;posicao;lema, uma linha por lema ativo, UCIs na ordem do corpus,
# posicao 1, 2, ... dentro de cada UCI) e grava, na mesma pasta:
#   janela_r_por_uci.csv  modo padrao: a janela NAO atravessa a fronteira de UCI
#   janela_r_global.csv   modo global: sequencia concatenada, como o 1.20.1
#   cobertura_r.csv       lemas cobertos e nao cobertos por unidade e modo
#
# Uso: Rscript r/janela_reference.R [<pasta_do_fixture>]
#   Sem argumento, usa tests/fixtures/janela ao lado deste script.
#
# Regras (definicao propria do projeto):
#   - Posicoes e janelas numeradas a partir de 1. "inicio" e "fim" sao posicoes
#     inclusivas: a janela k cobre inicio = 1 + (k - 1) * PASSO ate
#     fim = inicio + TAMANHO - 1. No modo por UCI as posicoes contam dentro da
#     UCI. No modo global contam na sequencia concatenada (ordem do arquivo).
#   - So janelas inteiras: a janela k existe quando fim <= n. Os lemas depois
#     do fim da ultima janela (a cauda) ficam de fora e entram em
#     "lemas_nao_cobertos" de cobertura_r.csv.
#   - Unidade menor que TAMANHO (n < TAMANHO) vira UMA janela, de 1 a n, com
#     tamanho efetivo n (precedente do RN-32). Vale por UCI e, se a sequencia
#     inteira for menor que a janela, no global.
#   - contagem  = numero de lemas da janela iguais ao termo (casamento exato
#                 pelo lema, sem dobrar acento nem caixa).
#   - proporcao = contagem / tamanho efetivo da janela (fim - inicio + 1).
#   - presenca  = 1 quando contagem > 0, senao 0.
#   - uci_id no modo global: as UCIs que a janela toca, na ordem do corpus,
#     separadas por "|" (uma so UCI = o proprio id; fronteira cruzada = "A|B").
#   - Ordem das linhas: unidade na ordem do arquivo, janela crescente, termo na
#     ordem de TERMOS.
# A contagem usa stats::filter(x, rep(1, TAMANHO), sides = 1), soma movel dos
# ultimos TAMANHO valores da sequencia 0/1 de presenca do termo (os primeiros
# TAMANHO - 1 valores sao NA), conferida contra rowSums(embed(x, TAMANHO)).
#
# Formato de saida: separador ";", ponto decimal, cabecalho na primeira linha,
# LF, 17 algarismos significativos (sprintf("%.17g")) na proporcao, contagem e
# presenca como inteiros. Apenas o R base.

# ---- Constantes ----
TERMOS <- c("bórnia", "cálvio", "dêmula")   # termos de interesse, na ordem
TAMANHO <- 10L                              # tamanho da janela, em lemas
PASSO <- 3L                                 # passo, em lemas
SEP_UCI_GLOBAL <- "|"
ARQ_ENTRADA <- "sequencia.csv"
ARQ_POR_UCI <- "janela_r_por_uci.csv"
ARQ_GLOBAL <- "janela_r_global.csv"
ARQ_COBERTURA <- "cobertura_r.csv"
CABECALHO <- c("uci_id", "janela", "inicio", "fim", "termo", "contagem",
               "proporcao", "presenca")
CABECALHO_COBERTURA <- c("modo", "uci_id", "n_lemas", "n_janelas",
                         "janela_unica", "lemas_cobertos",
                         "lemas_nao_cobertos")

formatar <- function(x) sprintf("%.17g", as.numeric(x) + 0)

gravar_csv <- function(cabecalho, linhas, caminho) {
    con <- file(caminho, open = "wb", encoding = "UTF-8")
    writeLines(c(paste(cabecalho, collapse = ";"), linhas), con, sep = "\n")
    close(con)
}

ler_sequencia <- function(caminho) {
    d <- read.table(caminho, sep = ";", header = TRUE, quote = "",
                    comment.char = "", colClasses = "character",
                    encoding = "UTF-8", stringsAsFactors = FALSE)
    stopifnot(identical(names(d), c("uci_id", "posicao", "lema")))
    d$posicao <- as.integer(d$posicao)
    # UCIs contiguas, posicoes 1..n dentro de cada UCI.
    for (id in unique(d$uci_id)) {
        p <- d$posicao[d$uci_id == id]
        stopifnot(identical(p, seq_along(p)))
        stopifnot(all(which(d$uci_id == id) == min(which(d$uci_id == id)) +
                          seq_along(p) - 1L))
    }
    d
}

# Inicios e fins (inclusivos, base 1) das janelas de uma sequencia de n lemas.
janelas_de <- function(n, tamanho, passo) {
    if (n < tamanho) {
        return(list(inicio = 1L, fim = n, unica = TRUE))
    }
    inicio <- seq.int(1L, n - tamanho + 1L, by = passo)
    list(inicio = inicio, fim = inicio + tamanho - 1L, unica = FALSE)
}

# Contagem do termo em cada janela, por stats::filter, conferida por embed.
contar_janelas <- function(lemas, termo, jan, tamanho) {
    v <- as.numeric(lemas == termo)
    if (jan$unica) {
        return(as.integer(sum(v)))
    }
    f <- stats::filter(v, rep(1, tamanho), sides = 1)
    stopifnot(all(is.na(f[seq_len(tamanho - 1L)])))
    stopifnot(!anyNA(f[tamanho:length(f)]))
    contagem <- as.integer(round(f[jan$fim]))
    # embed: a linha r termina no indice tamanho + r - 1.
    soma_embed <- rowSums(embed(v, tamanho))
    stopifnot(identical(contagem,
                        as.integer(round(soma_embed[jan$fim - tamanho + 1L]))))
    contagem
}

# Linhas do CSV longo de uma sequencia (uma UCI, ou a sequencia concatenada).
# ids_por_lema: id da UCI de cada lema, usado so para o modo global.
linhas_da_unidade <- function(lemas, ids_por_lema, id_fixo, termos, tamanho,
                              passo) {
    jan <- janelas_de(length(lemas), tamanho, passo)
    n_jan <- length(jan$inicio)
    contagens <- lapply(termos, function(t) {
        contar_janelas(lemas, t, jan, tamanho)
    })
    linhas <- character(0)
    for (k in seq_len(n_jan)) {
        ini <- jan$inicio[k]
        fim <- jan$fim[k]
        id <- if (is.null(id_fixo)) {
            paste(unique(ids_por_lema[ini:fim]), collapse = SEP_UCI_GLOBAL)
        } else {
            id_fixo
        }
        efetivo <- fim - ini + 1L
        for (j in seq_along(termos)) {
            cont <- contagens[[j]][k]
            linhas <- c(linhas, paste(
                id, k, ini, fim, termos[j], cont, formatar(cont / efetivo),
                as.integer(cont > 0L), sep = ";"))
        }
    }
    cobertos <- if (n_jan > 0L) max(jan$fim) else 0L
    cob <- c(length(lemas), n_jan, as.integer(jan$unica), cobertos,
             length(lemas) - cobertos)
    list(linhas = linhas, cobertura = cob)
}

linha_cobertura <- function(modo, id, cob) {
    paste(c(modo, id, cob), collapse = ";")
}

# ---- Programa principal ----
args <- commandArgs(trailingOnly = FALSE)
arq <- sub("^--file=", "", args[grep("^--file=", args)])
pasta <- commandArgs(trailingOnly = TRUE)
if (length(pasta) >= 1) {
    pasta <- pasta[[1]]
} else {
    pasta <- file.path(dirname(normalizePath(arq)), "..", "tests",
                       "fixtures", "janela")
}
pasta <- normalizePath(pasta, mustWork = TRUE)

cat(sprintf("R %s\n", as.character(getRversion())))
seq_dados <- ler_sequencia(file.path(pasta, ARQ_ENTRADA))
ucis <- unique(seq_dados$uci_id)
cat(sprintf("%d lemas, %d UCIs, tamanho %d, passo %d\n",
            nrow(seq_dados), length(ucis), TAMANHO, PASSO))
stopifnot(PASSO >= 1L, PASSO <= TAMANHO)

# Modo por UCI.
linhas_uci <- character(0)
cobertura <- character(0)
for (id in ucis) {
    lemas <- seq_dados$lema[seq_dados$uci_id == id]
    r <- linhas_da_unidade(lemas, NULL, id, TERMOS, TAMANHO, PASSO)
    linhas_uci <- c(linhas_uci, r$linhas)
    cobertura <- c(cobertura, linha_cobertura("por_uci", id, r$cobertura))
}
gravar_csv(CABECALHO, linhas_uci, file.path(pasta, ARQ_POR_UCI))

# Modo global.
r <- linhas_da_unidade(seq_dados$lema, seq_dados$uci_id, NULL, TERMOS, TAMANHO,
                       PASSO)
cobertura <- c(cobertura, linha_cobertura("global", "", r$cobertura))
gravar_csv(CABECALHO, r$linhas, file.path(pasta, ARQ_GLOBAL))
gravar_csv(CABECALHO_COBERTURA, cobertura, file.path(pasta, ARQ_COBERTURA))

cat(sprintf("por_uci: %d linhas; global: %d linhas\n",
            length(linhas_uci), length(r$linhas)))
cat("\nJANELA_REFERENCE_OK\n")
