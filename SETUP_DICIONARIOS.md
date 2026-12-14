# Dicionários do IRaMuTeQ (dependência externa)

Este pipeline usa os dicionários de idioma do IRaMuTeQ (`lexique_<lang>.txt`,
`key.cfg`, `expression_<lang>.txt`) para tokenizar e classificar as formas. Esses
dicionários não são redistribuídos aqui: são parte do IRaMuTeQ (GPL) e somam
dezenas de megabytes. Cada usuário aponta o pipeline para a sua própria cópia.

## Como obter

Os dicionários vêm com o IRaMuTeQ e com o labiia_lex, mas o conteúdo e o nome
das pastas variam com a versão. O pacote labiia_lex 1.20.1 traz a pasta
`dictionaries` na raiz. O código-fonte do IRaMuTeQ 0.8 alpha 7 usa a pasta
`dictionnaires`, com o `key.cfg` em `configuration`. O `lexique_pt.txt` também
muda de uma versão para outra (ver a seção seguinte). Localize a pasta que tem o
`lexique_pt.txt` e o `key.cfg` e confira o hash normalizado antes de usar.

## Os dois dicionários de português conhecidos

Dois `lexique_pt.txt` são reconhecidos pelo manifesto da rodada, cada um pelo
hash normalizado (calculado com `LC_ALL=C sort -u`, como descreve o
`README.md`, seção "Hash normalizado do dicionário"):

| Dicionário | Onde se obtém | Hash normalizado | Origem gravada no manifesto |
|---|---|---|---|
| Atual (padrão) | Pasta `dictionaries` do labiia_lex 1.0.9 | `0ac982b1b66fbbf678a91dccf06f877bcee21c5d77fd1108dae2d9bb51baa596` | IRaMuTeQ 0.8 alpha 7 |
| Alternativo | Pasta `dictionaries` do labiia_lex 1.20.1 | `080af351c6d18d1f50023347090b88b034080fe8ec4f1f9f0b11b4d3d3a51596` | labiia_lex 1.20.1 |

O dicionário atual tem o mesmo hash normalizado do `lexique_pt` do IRaMuTeQ 0.8
alpha 7 oficial. O do labiia_lex 1.20.1 afirma vir do IRaMuTeQ, sem informar a
versão, e não coincide com o da 0.8a7 oficial.

O que muda entre eles:

- 4.153 formas trocam de classe gramatical.
- 478 formas passam de suplementar para ativa, e 30 no sentido contrário, do
  atual para o novo.
- O novo tem 107 lemas mistos (formas do mesmo lema com estados diferentes), e
  o atual tem nenhum. A regra do lema (RN-11, `README.md`, seção "Estado ativo
  ou suplementar pelo lema (Parte 1)") dá ao lema a classe da primeira forma
  dele no corpus, então a ordem dos documentos pode decidir o estado de um
  lema misto com o dicionário novo.
- O `key.cfg` e o `expression_pt.txt` do 1.20.1 e do 1.0.9 diferem só nos
  terminadores de linha. Com o mesmo comando do hash normalizado
  (`tr -d '\r' < arquivo | grep -v '^$' | LC_ALL=C sort -u | shasum -a 256`),
  os dois pacotes dão o mesmo hash: `ccdd6d344058b5b6385bc477c02286be6c9ca787fc526bc6ac4c72caa588d6ea` para o `key.cfg` e
  `927e3f861a95235bdd193a0f372f50a2a0795a474af9e7750bb7f01af14705a8` para o `expression_pt.txt`.

O padrão continua o dicionário atual. A escolha do dicionário padrão é uma
decisão pendente do Dr. Wilson. O efeito em um corpus real está em números
agregados no `ROTEIRO.md`, seção "Stopwords e a CHD".

## Como trocar de dicionário

Aponte `LABIIALEX_DICT` (ou `--dictionaries`) para a pasta `dictionaries` do
labiia_lex 1.20.1, a que tem o `key.cfg` e o `lexique_pt.txt`, e refaça a
preparação. O `manifesto_prepare.json` grava o hash normalizado e a origem do
`lexique` usado (campo `dicionario.lexique`). Esse é o registro para citar no
método. As etapas que recarregam o dicionário avisam quando o `lexique` em uso
difere do da preparação.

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
