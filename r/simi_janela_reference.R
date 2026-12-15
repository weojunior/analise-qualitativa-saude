#!/usr/bin/env Rscript
# Referencia da matriz de contagem por janela da similitude (B3-4), so para
# regenerar fixture. Nenhuma etapa do pipeline roda este script.
#
# O IRaMuTeQ 0.8a7 nao tem rede por janela na similitude. A definicao do B3-4 e
# propria: com janela N, duas formas coocorrem quando aparecem a ate N posicoes
# uma da outra dentro da mesma UCE, na sequencia de formas que entra na matriz.
# Cada par de ocorrencias conta 1, a matriz e simetrica, e a forma consigo mesma
# fica fora (diagonal 0). A janela nao atravessa UCE.
#
# O calculo e um laco explicito, sem atalho vetorizado: para cada UCE, para cada
# par de posicoes i < j com j - i <= N e formas diferentes, soma 1 em (a, b) e
# em (b, a). Uma forma repetida na mesma UCE gera um par por par de ocorrencias
# (em "a b a" com N = 2, o par (a, b) vale 2 e o par de a com a e ignorado).
#
# Uso, a partir da raiz do repositorio:
#   LC_ALL=en_US.UTF-8 /usr/local/bin/Rscript r/simi_janela_reference.R
#
# Entrada (congelada): tests/fixtures/similitude/janela_corpus.csv, colunas
# uce;posicao;forma (uma linha por ocorrencia, posicao a partir de 1, ordenada
# por UCE e posicao no laco, qualquer que seja a ordem das linhas).
# Saida: janela_n<N>.csv para N em 1 e 3, matriz forma x forma, separador ";",
# cabecalho forma;<formas>, formas em ordem de bytes (sort radix), contagens
# inteiras escritas com sprintf("%.17g").
# A saida tambem traz janela_n3_concatenada_diferenca.csv: pares com contagem
# diferente caso as UCEs fossem concatenadas numa sequencia unica, so para
# provar que o corpus exercita a regra "nao atravessa UCE".
#
# Uso alternativo: Rscript r/simi_janela_reference.R <pasta>, para gerar numa
# pasta de rascunho.


# em locale nao UTF-8 a leitura e a ordenacao dos nomes com acento mudam
if (!l10n_info()[["UTF-8"]]) {
  stop("Rode com LC_ALL=en_US.UTF-8 (locale UTF-8 necessario).")
}

JANELAS <- c(1L, 3L)

argumentos <- commandArgs(trailingOnly = TRUE)
pasta <- if (length(argumentos) >= 1) argumentos[[1]] else
  file.path("tests", "fixtures", "similitude")

corpus <- read.csv(file.path(pasta, "janela_corpus.csv"), sep = ";",
                   stringsAsFactors = FALSE, encoding = "UTF-8",
                   colClasses = c("character", "integer", "character"))
formas <- sort(unique(corpus$forma), method = "radix")

# cada sequencia e o vetor de formas de uma UCE, na ordem das posicoes
sequencias <- lapply(split(corpus, corpus$uce), function(d) d$forma[order(d$posicao)])
sequencias <- sequencias[order(names(sequencias), method = "radix")]

contar_janela <- function(sequencias, formas, n) {
  m <- matrix(0, nrow = length(formas), ncol = length(formas),
              dimnames = list(formas, formas))
  for (s in sequencias) {
    tam <- length(s)
    for (i in seq_len(tam - 1)) {
      for (j in (i + 1):tam) {
        if (j - i > n) break
        if (s[i] != s[j]) {
          m[s[i], s[j]] <- m[s[i], s[j]] + 1
          m[s[j], s[i]] <- m[s[j], s[i]] + 1
        }
      }
    }
  }
  m
}

gravar_matriz <- function(m, caminho) {
  linhas <- c(
    paste(c("forma", colnames(m)), collapse = ";"),
    vapply(seq_len(nrow(m)), function(i) {
      paste(c(rownames(m)[i], sprintf("%.17g", m[i, ])), collapse = ";")
    }, character(1)))
  con <- file(caminho, open = "wb", encoding = "UTF-8")
  writeLines(linhas, con, sep = "\n")
  close(con)
}

cat(sprintf("%s\n", R.version.string))
cat(sprintf("%d UCEs, %d ocorrencias, %d formas\n", length(sequencias),
            nrow(corpus), length(formas)))
for (n in JANELAS) {
  m <- contar_janela(sequencias, formas, n)
  stopifnot(isSymmetric(m), all(diag(m) == 0))
  gravar_matriz(m, file.path(pasta, sprintf("janela_n%d.csv", n)))
  cat(sprintf("N = %d: soma do triangulo superior = %d, pares com contagem > 0 = %d\n",
              n, sum(m[upper.tri(m)]), sum(m[upper.tri(m)] > 0)))
}

# diagnostico: mesma contagem sobre a sequencia unica (atravessando UCE)
unica <- list(unlist(sequencias, use.names = FALSE))
m_uce <- contar_janela(sequencias, formas, 3L)
m_cat <- contar_janela(unica, formas, 3L)
dif <- which(upper.tri(m_uce) & m_uce != m_cat, arr.ind = TRUE)
saida <- data.frame(forma_a = formas[dif[, 1]], forma_b = formas[dif[, 2]],
                    por_uce = m_uce[dif], concatenada = m_cat[dif],
                    stringsAsFactors = FALSE)
saida <- saida[order(saida$forma_a, saida$forma_b, method = "radix"), ]
con <- file(file.path(pasta, "janela_n3_concatenada_diferenca.csv"),
            open = "wb", encoding = "UTF-8")
writeLines(c("forma_a;forma_b;por_uce;concatenada",
             sprintf("%s;%s;%d;%d", saida$forma_a, saida$forma_b,
                     as.integer(saida$por_uce), as.integer(saida$concatenada))),
           con, sep = "\n")
close(con)
cat(sprintf("N = 3 concatenada: %d pares diferem; pares com zero por UCE e > 0 concatenada: %d\n",
            nrow(saida), sum(saida$por_uce == 0 & saida$concatenada > 0)))
