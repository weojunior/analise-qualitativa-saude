#!/usr/bin/env Rscript
# Referencia do perfil oficial das classes da CHD: o que o new.build.prof do
# IRaMuTeQ 0.8a7 devolve com lim = 2, depois do filtro de 3 UCEs (brief extra 2).
#
# Para cada subpasta de tests/fixtures/chd_perfil_oficial (pequeno, aleatorio e
# quase_empate),
# le matriz.csv (UCE x forma, binaria, separador ";") e particao.csv
# (uce_id;classe, com 0 para a UCE fora da classificacao) e grava
# perfil_oficial_r.csv.
#
# Uso: Rscript r/chd_perfil_oficial_reference.R <chdfunct.R> [<pasta_raiz>]
#   <chdfunct.R>: Rscripts/chdfunct.R do IRaMuTeQ 0.8a7 (GPL, nao fica no
#   repositorio). Sem segundo argumento, usa tests/fixtures/chd_perfil_oficial
#   ao lado deste script.
#
# Como o oficial monta a entrada (observado em PrintRScript.py:333-350,
# corpus.py:804-812 e chdfunct.R:383-445):
#   - x e' a tabela forma x classe com o numero de UCEs da classe que contem a
#     forma (presenca, nao frequencia), so das classes 1..K;
#   - o oficial grava no Contout apenas as formas com soma >= 3 (corpus.py:810),
#     e essa soma ja exclui a classe 0. O filtro vem antes da conta;
#   - n1 e' o data frame cuja ULTIMA coluna e' a classe de cada UCE, com 0 para
#     as nao classificadas. nst = UCEs com classe != 0, contado sobre n1 inteiro
#     (e nao so sobre as UCEs que contem as formas que passaram no filtro);
#   - new.build.prof(x, n1, K, lim = 2) devolve out[[4]] (prof) e out[[5]]
#     (aprof): uma lista com um data frame por classe, colunas V1 a V6 =
#     obs1, rs, percentual, qui2 assinado, forma, p-valor.
#
# A funcao oficial arredonda o percentual (2 casas) e o qui2 (3 casas) antes de
# ordenar e de devolver (chdfunct.R:416-417, 426-427, 441-442). Para gravar os
# valores sem arredondar, o script nao repete a conta: ele roda a MESMA
# new.build.prof com `round` trocado por identidade no ambiente da copia da
# funcao (o corpo nao muda). Antes de gravar, confere que arredondar o valor
# exato da no valor da funcao original e para se algum diferir por mais que a
# meia unidade da casa arredondada.

# ---- Constantes ----
SUBPASTAS <- c("pequeno", "aleatorio", "quase_empate")
ARQ_MATRIZ <- "matriz.csv"
ARQ_PARTICAO <- "particao.csv"
ARQ_SAIDA <- "perfil_oficial_r.csv"
LIM <- 2
MIN_UCES_FORMA <- 3L
CASAS_PERCENTUAL <- 2L
CASAS_QUI2 <- 3L
TOLERANCIA_PERCENTUAL <- 0.5 * 10^(-CASAS_PERCENTUAL) + 1e-12
TOLERANCIA_QUI2 <- 0.5 * 10^(-CASAS_QUI2) + 1e-12
LIMIAR_TABELA_CHI2 <- 3.84   # CHI2_THRESHOLD do pipeline, so para a estatistica
CABECALHO <- c("classe", "tipo", "n_classe", "n_total", "percentual", "qui2",
               "forma", "p_valor", "qui2_exato", "percentual_exato")

# Valor de 17 algarismos significativos (round-trip exato), -0 gravado como 0.
formatar_exato <- function(x) {
    x <- as.numeric(x) + 0
    stopifnot(!is.na(x))
    sprintf("%.17g", x)
}

# Valor ja arredondado, no menor texto que volta ao mesmo double.
formatar_arredondado <- function(x) {
    x <- as.numeric(x) + 0
    stopifnot(!is.na(x))
    texto <- sprintf("%.15g", x)
    stopifnot(as.numeric(texto) == x)
    texto
}

pasta_do_script <- function() {
    args <- commandArgs(trailingOnly = FALSE)
    arq <- sub("^--file=", "", args[grepl("^--file=", args)])
    if (length(arq) == 0) return(getwd())
    dirname(normalizePath(arq[[1]]))
}

# Copia da new.build.prof com o round trocado por identidade. O corpo e' o do
# oficial, so o ambiente muda.
copia_sem_arredondar <- function(funcao_oficial) {
    copia <- funcao_oficial
    ambiente <- list2env(list(round = function(x, digits = 0) x),
                         parent = environment(funcao_oficial))
    environment(copia) <- ambiente
    copia
}

# Une prof (tipo "perfil") e aprof (tipo "antiperfil") de todas as classes, na
# ordem do oficial, e junta os valores sem arredondar pela forma.
montar_linhas <- function(oficial, exata, n_classes) {
    linhas <- list()
    for (k in seq_len(n_classes)) {
        for (par in list(list("perfil", 4L), list("antiperfil", 5L))) {
            tipo <- par[[1]]
            quadro <- oficial[[par[[2]]]][[k]]
            sem_arred <- exata[[par[[2]]]][[k]]
            if (length(quadro) == 0) next
            casa <- match(quadro$V5, sem_arred$V5)
            stopifnot(!anyNA(casa), !anyDuplicated(quadro$V5))
            linhas[[length(linhas) + 1L]] <- data.frame(
                classe = k, tipo = tipo,
                n_classe = quadro$V1, n_total = quadro$V2,
                percentual = quadro$V3, qui2 = quadro$V4,
                forma = quadro$V5, p_valor = quadro$V6,
                qui2_exato = sem_arred$V4[casa],
                percentual_exato = sem_arred$V3[casa],
                stringsAsFactors = FALSE
            )
        }
    }
    if (length(linhas) == 0) return(NULL)
    do.call(rbind, linhas)
}

# Para se o valor arredondado da funcao oficial nao for o arredondamento do
# valor exato, com a tolerancia de meia unidade da casa.
conferir_arredondamento <- function(saida) {
    dif_qui2 <- max(abs(saida$qui2 - saida$qui2_exato))
    dif_pct <- max(abs(saida$percentual - saida$percentual_exato))
    if (dif_qui2 > TOLERANCIA_QUI2 || dif_pct > TOLERANCIA_PERCENTUAL) {
        stop(sprintf("Valor exato difere do oficial alem da meia unidade: qui2 %g, percentual %g",
                     dif_qui2, dif_pct))
    }
    desiguais <- sum(round(saida$qui2_exato, CASAS_QUI2) != saida$qui2) +
        sum(round(saida$percentual_exato, CASAS_PERCENTUAL) != saida$percentual)
    list(dif_qui2 = dif_qui2, dif_pct = dif_pct, desiguais = desiguais)
}

gravar_saida <- function(saida, caminho) {
    con <- file(caminho, open = "wb")
    writeLines(paste(CABECALHO, collapse = ";"), con, useBytes = TRUE)
    for (i in seq_len(nrow(saida))) {
        s <- saida[i, ]
        campos <- c(
            as.character(s$classe), s$tipo,
            as.character(s$n_classe), as.character(s$n_total),
            formatar_arredondado(s$percentual), formatar_arredondado(s$qui2),
            enc2utf8(s$forma), formatar_exato(s$p_valor),
            formatar_exato(s$qui2_exato), formatar_exato(s$percentual_exato)
        )
        writeLines(paste(campos, collapse = ";"), con, useBytes = TRUE)
    }
    close(con)
}

# Resumo do que o fixture exercita (so saida de tela, nao e' gravado).
resumir <- function(nome, saida, x_completo, x_filtrado, n_classes, nst,
                    n_uces) {
    rs <- rowSums(x_completo)
    cat(sprintf("[%s] UCEs %d, classificadas %d, classes %d, formas %d\n",
                nome, n_uces, nst, n_classes, nrow(x_completo)))
    cat(sprintf("[%s] cortadas pelo filtro rs < %d: %d (rs 0: %d, rs 1: %d, rs 2: %d)\n",
                nome, MIN_UCES_FORMA, sum(rs < MIN_UCES_FORMA),
                sum(rs == 0), sum(rs == 1), sum(rs == 2)))
    cat(sprintf("[%s] formas em todas as UCEs classificadas (0/0 no oficial): %d\n",
                nome, sum(rs == nst)))
    cat(sprintf("[%s] linhas de perfil: %d, de antiperfil: %d\n", nome,
                sum(saida$tipo == "perfil"), sum(saida$tipo == "antiperfil")))
    entre <- abs(saida$qui2) <= LIMIAR_TABELA_CHI2
    cat(sprintf("[%s] linhas com |qui2| entre %g e %g: perfil %d, antiperfil %d\n",
                nome, LIM, LIMIAR_TABELA_CHI2,
                sum(entre & saida$tipo == "perfil"),
                sum(entre & saida$tipo == "antiperfil")))
    cat(sprintf("[%s] antiperfil com a forma ausente da classe (n_classe 0): %d\n",
                nome, sum(saida$tipo == "antiperfil" & saida$n_classe == 0)))
    chave <- paste(saida$classe, saida$tipo, saida$qui2)
    tam <- table(chave)
    em_empate <- chave %in% names(tam)[tam > 1]
    chave_exata <- paste(saida$classe, saida$tipo, saida$qui2_exato)
    exato_igual <- ave(seq_along(chave), chave_exata, FUN = length) > 1
    cat(sprintf("[%s] empates no qui2 arredondado: %d grupos, %d linhas (%d grupos so por arredondamento)\n",
                nome, sum(tam > 1), sum(em_empate),
                length(unique(chave[em_empate & !exato_igual]))))
    cat(sprintf("[%s] 'p_valor' < 1e-10: %d; qui2 absoluto maximo: %.6g\n",
                nome, sum(saida$p_valor < 1e-10), max(abs(saida$qui2))))
}

processar <- function(pasta, nome) {
    cabecalho_matriz <- strsplit(readLines(file.path(pasta, ARQ_MATRIZ), n = 1,
                                            encoding = "UTF-8"), ";")[[1]]
    matriz <- read.csv2(file.path(pasta, ARQ_MATRIZ), header = TRUE,
                        row.names = 1, check.names = FALSE, encoding = "UTF-8",
                        colClasses = c("character",
                                       rep("integer", length(cabecalho_matriz) - 1)))
    particao <- read.csv2(file.path(pasta, ARQ_PARTICAO), header = TRUE,
                          encoding = "UTF-8", stringsAsFactors = FALSE)
    stopifnot(identical(rownames(matriz), particao$uce_id))
    formas <- colnames(matriz)
    classe_uce <- particao$classe
    n_classes <- max(classe_uce)

    # x: forma x classe 1..K, presenca por UCE, na ordem das formas da matriz.
    tabela <- sapply(seq_len(n_classes), function(k) {
        colSums(matriz[classe_uce == k, , drop = FALSE] > 0)
    })
    rownames(tabela) <- formas
    storage.mode(tabela) <- "integer"
    colnames(tabela) <- paste0("V", seq_len(n_classes) + 1L)
    x <- tabela[rowSums(tabela) >= MIN_UCES_FORMA, , drop = FALSE]
    n1 <- data.frame(uce = particao$uce_id, classe = classe_uce)

    oficial <- new.build.prof(x, n1, n_classes, lim = LIM)
    exata <- copia_sem_arredondar(new.build.prof)(x, n1, n_classes, lim = LIM)
    saida <- montar_linhas(oficial, exata, n_classes)
    if (is.null(saida)) stop("O fixture nao gerou nenhuma linha de perfil")
    conf <- conferir_arredondamento(saida)
    cat(sprintf("[%s] conferido com a new.build.prof: dif max qui2 %.3g, percentual %.3g, arredondamentos desiguais %d\n",
                nome, conf$dif_qui2, conf$dif_pct, conf$desiguais))
    stopifnot(conf$desiguais == 0)

    gravar_saida(saida, file.path(pasta, ARQ_SAIDA))
    resumir(nome, saida, tabela, x, n_classes, sum(classe_uce != 0),
            nrow(matriz))
    cat(sprintf("[%s] gravado %s (%d linhas)\n", nome,
                file.path(pasta, ARQ_SAIDA), nrow(saida)))
}

args <- commandArgs(trailingOnly = TRUE)
if (length(args) < 1) {
    stop("Uso: chd_perfil_oficial_reference.R <chdfunct.R> [<pasta_raiz>]")
}
caminho_chdfunct <- args[[1]]
raiz <- if (length(args) >= 2) {
    args[[2]]
} else {
    file.path(pasta_do_script(), "..", "tests", "fixtures", "chd_perfil_oficial")
}

suppressMessages(source(caminho_chdfunct))
stopifnot(is.function(new.build.prof))
for (nome in SUBPASTAS) processar(file.path(raiz, nome), nome)
cat("CHD_PERFIL_OFICIAL_REFERENCE_OK\n")
