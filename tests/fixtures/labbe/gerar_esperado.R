#!/usr/bin/env Rscript
# Gera a matriz esperada da distância de Labbé a partir de um distance-labbe.R.
# Uso: LC_ALL=en_US.UTF-8 Rscript gerar_esperado.R <pasta_rscripts> <tabela.csv> <saida.csv>
# <pasta_rscripts> contém o distance-labbe.R do IRaMuTeQ (0.8a7 ou 1.0.9).
# Saída: separador ";", ponto decimal, 17 algarismos significativos, NA como NA.
# Triângulo inferior com o valor do script, diagonal e triângulo superior NA.

args <- commandArgs(trailingOnly = TRUE)
if (length(args) < 3)
  stop("Uso: gerar_esperado.R <pasta_rscripts> <tabela.csv> <saida.csv>")
pasta_rscripts <- args[[1]]
caminho_tabela <- args[[2]]
caminho_saida <- args[[3]]

source(file.path(pasta_rscripts, "distance-labbe.R"))
dados <- read.csv2(caminho_tabela, header = TRUE, row.names = 1,
                   check.names = FALSE, encoding = "UTF-8")
tab <- as.matrix(dados)
mat <- dist.labbe(tab)

formatar <- function(x) ifelse(is.na(x), "NA", sprintf("%.17g", x))
linhas <- c(paste(c("texto", colnames(mat)), collapse = ";"))
for (i in seq_len(nrow(mat))) {
  linhas <- c(linhas, paste(c(rownames(mat)[i], formatar(mat[i, ])),
                            collapse = ";"))
}
writeLines(linhas, caminho_saida, useBytes = TRUE)
cat(sprintf("LABBE_ESPERADO_OK: %d textos -> %s\n", ncol(tab), caminho_saida))
