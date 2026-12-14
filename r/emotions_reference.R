#!/usr/bin/env Rscript
# Exporta o lexico NRC em portugues do syuzhet instalado, para a contagem de
# emocoes em Python (labiialex_pipeline/emotions.py, RN-12).
#
# O R nao conta mais as emocoes. O get_nrc_sentiment do syuzhet divide o texto
# por "[^A-Za-z']+" e perde toda palavra acentuada (defeito D1), e o
# get_nrc_values conta cada entrada uma vez por documento. A limpeza do lexico
# (NFC, minusculas, linhas repetidas e multipalavra fora) e a contagem ficam no
# Python.
#
# Uso: Rscript emotions_reference.R <lexico.csv> <versao.txt>
# lexico.csv: ; separado, UTF-8, colunas 'palavra' e 'sentimento', as linhas do
#   lexico como o syuzhet as traz (com as repetidas e as multipalavra).
# versao.txt: a versao do syuzhet, numa linha.

args <- commandArgs(trailingOnly = TRUE)
if (length(args) < 2) stop("Uso: emotions_reference.R <lexico.csv> <versao.txt>")
lexico_path <- args[[1]]; versao_path <- args[[2]]

# Forcar locale UTF-8 (o Rscript herda o do shell e pode cair em "C").
for (loc in c("en_US.UTF-8", "C.UTF-8", "pt_BR.UTF-8")) {
  ok <- suppressWarnings(Sys.setlocale("LC_CTYPE", loc))
  if (nzchar(ok)) break
}
if (!grepl("UTF-8", Sys.getlocale("LC_CTYPE"))) stop("nao foi possivel ativar um locale UTF-8")

suppressWarnings(suppressMessages(library(syuzhet)))

lex <- get_sentiment_dictionary("nrc", language = "portuguese")
out <- data.frame(palavra = enc2utf8(as.character(lex$word)),
                  sentimento = as.character(lex$sentiment),
                  stringsAsFactors = FALSE)
if (nrow(out) == 0) stop("o lexico NRC em portugues veio vazio")
if (any(grepl(";", out$palavra, fixed = TRUE))) stop("palavra do lexico com ';'")

write.table(out, lexico_path, sep = ";", row.names = FALSE,
            quote = FALSE, fileEncoding = "UTF-8")
versao <- as.character(packageVersion("syuzhet"))
writeLines(versao, versao_path, useBytes = TRUE)
cat(sprintf("EMOTIONS_LEXICON_OK: syuzhet %s, %d linhas -> %s\n",
            versao, nrow(out), lexico_path))
