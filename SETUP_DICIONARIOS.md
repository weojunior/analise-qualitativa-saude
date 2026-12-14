# Dicionários do IRaMuTeQ (dependência externa)

Este pipeline usa os dicionários de idioma do IRaMuTeQ (`lexique_<lang>.txt`,
`key.cfg`, `expression_<lang>.txt`) para tokenizar e classificar as formas. Esses
dicionários não são redistribuídos aqui: são parte do IRaMuTeQ (GPL) e somam
dezenas de megabytes. Cada usuário aponta o pipeline para a sua própria cópia.

## Como obter

Os dicionários vêm com qualquer instalação do IRaMuTeQ ou do software labiia_lex,
na pasta `dictionaries` (subpasta `internal`). Instale o IRaMuTeQ ou extraia o
labiia_lex e localize essa pasta.

## Como apontar o pipeline

Defina a variável de ambiente antes de rodar, uma vez por sessão de terminal:

```
export LABIIALEX_DICT=/caminho/para/dictionaries
```

Alternativa por comando, sem variável de ambiente:

```
python run_prepare.py --corpus corpus_synth --out output/teste --dictionaries /caminho/para/dictionaries
```

Se nem a variável nem a flag forem definidas, o pipeline procura em
`../extracted/internal/dictionaries` relativo ao script, e falha com
`LexiqueError` se não encontrar.

O `lexique_<lang>.txt` e o `key.cfg` são obrigatórios, e sem qualquer um dos
dois a preparação para com `LexiqueError`. Sem o `expression_<lang>.txt`, as
expressões multipalavra do IRaMuTeQ não são aplicadas, e o diagnóstico avisa.
Nesse arquivo, a primeira coluna é a expressão e a segunda a forma única que a
substitui, separadas por tab, e as colunas seguintes não entram. O de português
separa por espaço, com a forma única no fim da linha.

## Rscripts do IRaMuTeQ (CHD)

A CHD (`run_chd.py`) reaproveita o `CHD.R` e o `anacor.R` do IRaMuTeQ, que
ficam na pasta `Rscripts` da mesma extração, como referência canônica para
comparar com o motor Python. Aponte a pasta por variável de ambiente ou por
flag:

```
export LABIIALEX_RSCRIPTS=/caminho/para/Rscripts
```

A flag `--rscripts` vale sobre a variável. Se nem a variável nem a flag forem
definidas, o script procura em `../extracted/internal/Rscripts` relativo a ele.

Sem esses arquivos, as demais etapas funcionam normalmente, e a CHD roda só em
Python, sem o cruzamento com o `CHD.R`. Os Rscripts só rodam com o R instalado.
Com a pasta encontrada e sem o `Rscript` no `PATH`, a CHD também roda só em
Python. O efeito nas demais etapas está no `README.md`, na seção "Atalho:
pipeline completo num comando".

A distância de Labbé (`run_labbe.py`) não usa os Rscripts nem o R. Ela roda o
port em Python do `distance-labbe.R` do IRaMuTeQ 0.8 alpha 7 (ver a seção
"Distância de Labbé entre grupos" do `README.md`). O `distance-labbe.R` só é
necessário para regenerar o fixture `tests/fixtures/labbe`, como descreve o
`README.md` da pasta. Se o corpus não tiver uma variável de grupo no metadata,
ou tiver um grupo só, a etapa de Labbé é pulada com aviso, sem quebrar o fluxo.

## Verificação

Um teste de fumaça com o corpus sintético que acompanha o repositório:

```
export LABIIALEX_DICT=/caminho/para/dictionaries
python run_all.py --corpus corpus_synth --out output/teste --n-classes 3
```

Se `output/teste/report.html` for gerado, os dicionários estão corretos.
