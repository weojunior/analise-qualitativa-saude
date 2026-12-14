#!/usr/bin/env Rscript
# Referencia independente da contagem de emocoes NRC (nao usa o Python).
#
# O que e: conta, por documento, as ocorrencias de cada token que casa com o
# lexico NRC em portugues do syuzhet, para servir de gabarito ao teste de
# igualdade da contagem em Python (labiialex_pipeline.emotions).
# Regras: lexico de get_sentiment_dictionary("nrc", language = "portuguese"),
# em minusculas, sem linhas repetidas de (palavra, sentimento) e sem entradas
# com espaco ou hifen; cada documento e dividido por espaco (o texto ja vem
# tokenizado pelo pipeline); cada token conta por ocorrencia; casamento exato,
# sem tirar acento. Nao usa get_nrc_values nem get_nrc_sentiment.
# Os arquivos de entrada devem estar em NFC (o fixture esta).
#
# Uso: LC_ALL=en_US.UTF-8 Rscript r/emotions_count_reference.R <tokens.csv> <out.csv>
# tokens.csv: ; separado, colunas 'doc_id' e 'texto' (tokens separados por espaco).
# Saida (;): doc_id, anger, anticipation, disgust, fear, joy, sadness, surprise,
# trust, negative, positive, n_tokens, n_casados (tokens com pelo menos um
# sentimento). Regenerar: ver tests/fixtures/emocoes/README.md.

args <- commandArgs(trailingOnly = TRUE)
if (length(args) < 2) stop("Uso: emotions_count_reference.R <tokens.csv> <out.csv>")
tokens_path <- args[[1]]; out_path <- args[[2]]

# Forcar locale UTF-8 (o Rscript herda o do shell e pode cair em "C").
for (loc in c("en_US.UTF-8", "C.UTF-8", "pt_BR.UTF-8")) {
  ok <- suppressWarnings(Sys.setlocale("LC_CTYPE", loc))
  if (nzchar(ok)) break
}
if (!grepl("UTF-8", Sys.getlocale("LC_CTYPE"))) stop("nao foi possivel ativar um locale UTF-8")

suppressWarnings(suppressMessages(library(syuzhet)))

SENTS <- c("anger", "anticipation", "disgust", "fear", "joy", "sadness",
           "surprise", "trust", "negative", "positive")

lex <- get_sentiment_dictionary("nrc", language = "portuguese")
lex <- data.frame(palavra = enc2utf8(tolower(lex$word)),
                  sentimento = lex$sentiment, stringsAsFactors = FALSE)
lex <- unique(lex)
lex <- lex[!grepl("[ -]", lex$palavra), ]
stopifnot(all(lex$sentimento %in% SENTS))

d <- read.csv2(tokens_path, header = TRUE, check.names = FALSE,
               encoding = "UTF-8", stringsAsFactors = FALSE)
rows <- lapply(seq_len(nrow(d)), function(i) {
  toks <- strsplit(enc2utf8(d$texto[[i]]), " ", fixed = TRUE)[[1]]
  toks <- toks[nzchar(toks)]
  counts <- setNames(numeric(length(SENTS)), SENTS)
  casados <- 0
  for (tk in toks) {
    s <- lex$sentimento[lex$palavra == tk]
    if (length(s) > 0) {
      casados <- casados + 1
      counts[s] <- counts[s] + 1
    }
  }
  data.frame(doc_id = d$doc_id[[i]], t(counts), n_tokens = length(toks),
             n_casados = casados, stringsAsFactors = FALSE)
})
out <- do.call(rbind, rows)
write.table(out, out_path, sep = ";", row.names = FALSE,
            quote = FALSE, fileEncoding = "UTF-8")
cat(sprintf("EMOTIONS_COUNT_REFERENCE_OK: %d documentos -> %s\n", nrow(out), out_path))
