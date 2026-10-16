#!/usr/bin/env Rscript
# Referencia canonica: roda o CHD.R original do IRaMuTeQ sobre dtm.csv.
# Uso: Rscript chd_reference.R <rscripts_dir> <dtm.csv> <n_classes> <out_csv> [log] [mincl]
#
# Saida: CSV uce_id;classe (particao final do CHD canonico).
#
# Com mincl > 0, faz a selecao do modo padrao do IRaMuTeQ (PrintRScript.py:206-222):
# n_classes e' o nbcl_p1 (n_classes - 1 divisoes), o find.terminales do chdtxt.R
# escolhe as classes com pelo menos mincl UCEs, as classes sao montadas como no
# make.classes e a UCE que sai fica na classe 0. O mincl vem calculado do Python,
# porque a base dele inclui as UCEs sem forma, que o dtm.csv nao tem.

args <- commandArgs(trailingOnly = TRUE)
if (length(args) < 4) {
  stop("Uso: chd_reference.R <rscripts_dir> <dtm.csv> <n_classes> <out_csv> [log]")
}
rscripts_dir <- args[[1]]
dtm_path     <- args[[2]]
n_classes    <- as.integer(args[[3]])
out_csv      <- args[[4]]
log_path     <- if (length(args) >= 5) args[[5]] else tempfile(fileext = ".log")
mincl        <- if (length(args) >= 6) as.integer(args[[6]]) else 0L

# O CHD.R original e' verboso (muitos print); redireciona o ruido para um log.
log_con <- file(log_path, open = "wt")
sink(log_con, type = "output")
sink(log_con, type = "message")

ok <- TRUE
err_msg <- ""
result_classes <- NULL
uce_ids <- NULL

# Selecao do modo padrao do IRaMuTeQ sobre o resultado do CHD: classes do
# find.terminales numeradas na ordem dele, como o make.classes (sem a arvore do
# ape), e 0 para a UCE que sai da classificacao.
select_terminals <- function(res, mincl) {
  src <- function(f) source(file.path(rscripts_dir, f))
  src("chdtxt.R")
  term <- find.terminales(res$n1, res$list_mere, res$list_fille, mincl)
  if (identical(term, "no clusters")) {
    stop(sprintf("nenhuma classe com pelo menos %d UCEs (no clusters)", mincl))
  }
  final_col <- res$n1[, ncol(res$n1)]
  present <- unique(final_col)
  classes <- rep(0L, length(final_col))
  for (i in seq_along(term)) {
    if (term[i] %in% present) {
      classes[which(final_col == term[i])] <- i
    } else {
      for (cl in intersect(getfille(res$list_fille, as.numeric(term[i]), NULL), present)) {
        classes[which(final_col == cl)] <- i
      }
    }
  }
  matrix(classes, ncol = 1, dimnames = list(rownames(res$n1), NULL))
}

try_run <- function() {
  src <- function(f) source(file.path(rscripts_dir, f))
  # Dependencias do CHD canonico (boostana = AFC; svd.method 'svdR' = base R).
  if (file.exists(file.path(rscripts_dir, "Rfunct.R"))) src("Rfunct.R")
  src("anacor.R")
  src("CHD.R")

  d <- read.csv2(dtm_path, header = TRUE, row.names = 1,
                 check.names = FALSE, encoding = "UTF-8")
  m <- as.matrix(d)
  storage.mode(m) <- "integer"
  # O CHD.R original exige IDs de UCE INTEIROS (faz as.integer(rownames)).
  # Usamos 1..n como rownames e guardamos os IDs originais para mapear de volta.
  orig_ids <- rownames(m)
  rownames(m) <- as.character(seq_along(orig_ids))

  # x iteracoes de bipartição da maior classe => x+1 classes.
  x <- max(1L, n_classes - 1L)
  res <- CHD(m, x = x, svd.method = "svdR")
  dout <- res$n1
  if (mincl > 0) dout <- select_terminals(res, mincl)
  if (is.null(dim(dout))) {
    part <- as.integer(dout)
    surv <- if (!is.null(names(dout))) as.integer(names(dout)) else seq_along(part)
  } else {
    part <- as.integer(dout[, ncol(dout)])
    surv <- if (!is.null(rownames(dout))) as.integer(rownames(dout)) else seq_along(part)
  }
  keep <- !is.na(surv) & !is.na(part)
  result_classes <<- part[keep]
  uce_ids <<- orig_ids[surv[keep]]
}

res_try <- tryCatch(try_run(), error = function(e) {
  ok <<- FALSE
  err_msg <<- conditionMessage(e)
})

sink(type = "message")
sink(type = "output")
close(log_con)

if (!ok || is.null(result_classes)) {
  cat(sprintf("CHD_REFERENCE_FAILED: %s\n", err_msg))
  cat(sprintf("(ver log: %s)\n", log_path))
  quit(status = 3)
}

# Renumera a particao para 1..K por tamanho decrescente (rotulo arbitrario).
# A classe 0 (UCE que o CHD.R tirou da classificacao) continua 0.
classified <- result_classes != 0
tab <- sort(table(result_classes[classified]), decreasing = TRUE)
relabel <- setNames(seq_along(tab), names(tab))
final <- integer(length(result_classes))
final[classified] <- relabel[as.character(result_classes[classified])]

out <- data.frame(uce_id = uce_ids, classe = as.integer(final),
                  stringsAsFactors = FALSE)
write.table(out, out_csv, sep = ";", row.names = FALSE,
            quote = FALSE, fileEncoding = "UTF-8")
cat(sprintf("CHD_REFERENCE_OK: %d UCEs, %d classes -> %s\n",
            nrow(out), length(tab), out_csv))
