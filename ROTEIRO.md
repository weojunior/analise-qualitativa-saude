# Roteiro de análise textual qualitativa (método Reinert/IRaMuTeQ)

Guia prático para rodar a análise no macOS, tanto para grupos focais quanto
para outros corpora qualitativos (entrevistas, respostas abertas, documentos).

Há dois jeitos de seguir este roteiro, e os dois rodam os mesmos scripts:

- **Interface local**, no navegador. É o caminho para quem não usa o Terminal.
  Cada passo começa pela linha "Na interface", que diz a tela e o botão.
- **Terminal**. Os comandos vêm depois, em cada passo, e servem também para
  repetir uma rodada ou citá-la no método.

### Abrir a interface pela primeira vez

1. Dê dois cliques no `AQS.command`, na pasta do repositório. Abre uma janela do
   Terminal, que precisa ficar aberta, e a página aparece no navegador.
2. Clique em "Ver o ambiente", no rodapé, e aponte a pasta do dicionário e a dos
   Rscripts.
3. Use "Ver os estudos" para voltar e clique em "Abrir o exemplo", com texto
   inventado, para conhecer as telas antes de usar dado seu.

O README, seção "Interface local", descreve a primeira abertura tela a tela.

### Preparar o Terminal

Todos os comandos partem da raiz do repositório. O Python do ambiente é
`./.venv/bin/python` (abreviado abaixo como `PY`). Defina antes, uma vez por
sessão:

```
PY=./.venv/bin/python
export LABIIALEX_DICT=/caminho/para/dictionaries
export LABIIALEX_RSCRIPTS=/caminho/para/Rscripts
```

Ver `SETUP_DICIONARIOS.md` para obter os dicionários e os Rscripts do IRaMuTeQ,
que a interface também usa. Os Rscripts servem à referência R da CHD. A distância
de Labbé roda em Python, sem os Rscripts.

Para reproduzir a v1.0.0 com as versões em que os números foram medidos, crie
o ambiente com `python3.12 -m venv .venv` e instale pelo
`requirements.lock.txt` (README, seção "Instalação"). O `docs/RUNBOOK.md` reúne
em uma página como rodar, publicar e o que fazer quando algo falha.

## Visão geral do fluxo

1. Montar o corpus numa pasta.
2. Preparar e curar as stopwords de forma iterativa, lendo o diagnóstico.
3. Rodar a análise (um comando único, ou passo a passo).
4. Interpretar os resultados e escolher o número de classes.

## Antes do passo 0. Conferir o ambiente

Na interface: tela Ambiente. Escolha a pasta do dicionário e a dos Rscripts e use
"Conferir de novo". Quando está tudo certo, a tela diz "Tudo certo para rodar as
análises.".

No Terminal, rode o diagnóstico uma vez antes de começar. Ele não altera nada e
diz, etapa por etapa, o que vai falhar, o que vai rodar com aviso e o que não
deu para conferir.

```
$PY run_doctor.py --corpus meu_corpus --out output/estudo
```

Se o estudo usa stopwords, sinônimos ou expressões próprios, passe os arquivos
também ao diagnóstico (`--stopwords`, `--synonyms`, `--expressions`). Arquivo
em RTF (o formato do TextEdit) ou fora do UTF-8 dá FALHA e para a preparação.
Crie esses arquivos no VS Code ou no `nano`.

Resolva as linhas FALHA antes de seguir. Um AVISO não impede a análise, mas
indica uma etapa que roda sem a referência R ou com um recurso a menos. Os
detalhes estão no README, na seção "Conferir o ambiente antes de analisar".

O `run_all.py` repete essa conferência antes de cada estudo e acrescenta a
paridade com o R deste computador. Para conferir a paridade sem começar um
estudo, use `$PY run_doctor.py --paridade`.

## Passo 0. Anonimização (antes de tudo)

Na interface e no Terminal, a troca dos nomes no texto é manual e vem antes de
copiar os arquivos para a pasta do estudo. A tela Corpus traz o lembrete, em "Como
fazer".

Anonimize os arquivos originais. Substitua nomes de pessoas, da criança,
profissionais, instituições, cidades e datas que identifiquem, por marcadores
que comecem com `anon` e contenham só letras (sem números, espaços, colchetes
ou parênteses): por exemplo `anonmae`, `anonpai`, `anoncrianca`, `anonmedico`,
`anonhospital`, `anoncidade`. O pipeline ignora automaticamente qualquer token
iniciado por `anon` que não seja palavra do dicionário. Por isso "anonimato"
continua na análise e não serve de marcador. Guarde a chave (marcador para
nome real) em arquivo separado e seguro, fora da pasta do corpus. Se ela ficar na
pasta por engano, a preparação para e diz o nome do arquivo, sem mostrar o
conteúdo. A conferência procura o marcador `anon...` ao lado de nome completo ou
de uma coluna chamada "nome". Quando só desconfia, avisa e segue. Não confie só
nela: a chave com outro tipo de código (`M1`, por exemplo) e a de uma linha só
passam sem aviso. Se a sua planilha usa nomes inventados ao lado do código
`anon01`, chame a coluna de "apelido", e não de "nome".

Os nomes dos arquivos também precisam sair das saídas. O nome de cada
arquivo entra no `manifesto.json` e nos manifestos das etapas, e o texto
aparece no KWIC, na árvore de palavras, no corpus colorido e nas auditorias.
Há dois caminhos. O primeiro é renomear cada arquivo para um código que não
identifique ninguém (`E01`, `E02`, ...). O segundo é pseudonimizar os nomes com
`--pseudonimizar --chave CAMINHO`, no `run_prepare.py` ou no `run_all.py`. No
caderno passo a passo, `AQS_NB_PSEUDONIMIZAR=1` e `AQS_NB_CHAVE` fazem o mesmo.
A opção troca o nome de cada arquivo por um código em todas as saídas, pelas
regras do README, seção "Pseudonimização dos nomes de arquivo", e grava em
`CAMINHO` a chave que liga cada código ao nome real. A `--chave` é obrigatória
com a opção. A chave é dado sensível, porque permite voltar ao nome real. O
pipeline para, antes de criar a pasta de saída, quando o caminho da chave é
uma pasta ou fica dentro da pasta de saída, da pasta do corpus ou de um
repositório Git. Se já existe no caminho uma chave com outro conteúdo, a
preparação para sem sobrescrevê-la.

A opção não resolve tudo:

- Ela não muda o texto. Os nomes de pessoas dentro das entrevistas continuam
  no corpus e aparecem nas saídas, então a troca pelos marcadores `anon...`,
  descrita acima, continua manual e vem antes da análise.
- Numa planilha, só a primeira coluna de id vira código. As outras colunas de
  id continuam nas saídas como variável, com o valor escrito.
- O caminho da pasta do corpus entra no `prepared.json` e nos logs. Não dê à
  pasta um nome que identifique alguém.
- Os erros de leitura de arquivo e de id repetido citam o nome real no
  terminal. No `run_all.py`, esse terminal vai para `logs/`, então apague a
  `logs/` de uma rodada que falhou antes de compartilhar a saída.
- Os `logs/kwic_*.log` de rodada feita por versão anterior trazem os trechos
  das ocorrências, com o identificador do documento, e o `logs/chd.log` traz o
  começo dos segmentos típicos. Apague esses logs antes de compartilhar uma pasta
  de saída antiga. Na versão atual, o log do KWIC traz só as contagens, e o da
  CHD, só o código e a pontuação de cada segmento. O código começa pelo nome do
  arquivo do documento, então use nomes sem identificação ou `--pseudonimizar`.

## Passo 1. Montar o corpus

Na interface: "Criar um estudo" na abertura e depois a tela Corpus. "Abrir a
pasta no Finder" mostra onde pôr os arquivos. Depois de copiá-los, clique em "Já
copiei", preencha a tabela e use "Salvar variáveis", que grava o `metadata.csv`.

No Terminal, crie uma pasta (por exemplo `meu_corpus/`) e coloque os documentos.
Formatos aceitos: `.txt`, `.md`, `.pdf`, `.docx`, `.odt` (um arquivo por
documento) e `.csv`/`.xlsx` (uma linha por documento). O `.xls` antigo não é
lido: salve como `.xlsx`. Opcional: um `metadata.csv` com a coluna `file` e
demais colunas como variáveis (por exemplo grupo, sexo, idade).

```
file,grupo
grupo1.docx,G1
```

Sem `metadata.csv`, cada arquivo recebe a variável `source` igual ao nome do
arquivo, útil para comparar documentos. O repositório traz o corpus sintético
`corpus_synth` para teste.

Cuidados com os arquivos:

- Não repita o nome de arquivo, nem com outra extensão, e não use `;` no nome.
  O nome sem a extensão identifica o documento, e `grupo1.txt` junto de
  `grupo1.docx` para a preparação.
- Salve os textos em UTF-8 sempre que puder. O pipeline também lê o cp1252 do
  Excel no Windows e o UTF-16 com BOM, mas lê o Mac Roman com os acentos
  trocados.
- Arquivos ocultos, a pasta `__MACOSX` do .zip e a trava `~$` do Word ficam
  fora da leitura sem que você precise apagá-los.
- Deixe na pasta do corpus só os documentos e o `metadata.csv`. As listas, a
  chave e a pasta de saída ficam fora dela. Subpastas não são lidas.
- Escreva o rótulo de quem fala no começo da linha, com dois-pontos, com a fala
  na mesma linha ou na de baixo. O melhor rótulo tem uma palavra ou uma palavra
  e um número: "Moderador:", "Participante 3:", "Mãe 2:". Horário antes do nome
  e nome entre parênteses não são reconhecidos.
- Transcrição em tabela do Word: o filtro de turnos só vê o falante quando a
  célula do nome termina em dois-pontos (ver "Limitações conhecidas" no
  README).

### Rótulos de quem fala

A preparação tira a fala de moderador, mediador, palestrante, entrevistador,
facilitador, pesquisador, coordenador e apresentador, inclusive no feminino. O
programa só tira a fala quando o rótulo é claro. Na dúvida, a fala fica e a
preparação avisa quantas linhas conferir.

| Como está no texto | O que acontece |
|---|---|
| `Moderador: Como foi?`, `MODERADORA 2: Como foi?`, `Pesquisadora Ana: Como foi?` | a fala sai |
| `Moderador:` sozinho na linha, com a fala embaixo | a fala sai |
| `moderador: Como foi?`, em minúscula com a fala ao lado | a fala sai |
| `moderador:`, em minúscula e sozinho na linha | fica no texto, com aviso |
| `Coordenadora do setor: Como foi?`, com maiúscula no começo | a fala sai, com aviso para conferir |
| `coordenadora do setor falou: não pode`, com minúscula no começo | é frase: fica no texto, com aviso |
| `PESQUISADORA ANA:`, várias palavras em maiúsculas, sozinho na linha | não é reconhecido: a fala fica no texto, com aviso |
| `Mãe: fala`, `PAI: fala`, `P1: fala`, `participante 6: fala` | a fala fica, e o rótulo sai do texto |
| `Maria da Silva: fala`, fora do caso da linha seguinte | a fala fica, e o nome também fica no texto e conta como palavra |
| Logo depois de `Moderador: Como foi?`: `Dona Maria: fala`, `Mãe do João: fala` | a fala fica, e o rótulo sai do texto |
| Logo depois de `Moderador: Como foi?`: `Mãe do paciente: fala`, `- fala`, `(Mãe) fala` | sai junto com a fala do moderador, com aviso |
| Depois de `Moderador:` sozinho na linha: `- fala`, `P1. fala`, `Mãe do paciente: fala` | termina a fala do moderador, e a linha fica inteira |
| Depois de `Moderador:` sozinho na linha: `(risos)` | continua a fala do moderador, que sai |
| `Ela vomitou 3 vezes depois: manhã` | é frase: fica inteira |

Para não depender dessas regras, use em toda a transcrição uma palavra e um
número: `Mãe 1:`, `Pai 2:`, `P3:`. O número também resolve o rótulo só de nomes
(`Dona Maria 1: fala`), que passa a sair do texto em qualquer posição. Em `Mãe
do paciente 1: fala`, a fala fica, mas o rótulo fica junto e conta como
palavras. Rótulo com mais de 39 caracteres não é reconhecido. A fala de
participante sem nenhum rótulo, depois da fala do moderador, sai junto com ela.
O filtro não se aplica a planilha.

## Passo 2. Preparar e curar as stopwords

Na interface: tela Calibrar, botão "Preparar o corpus". As abas trazem as formas e
as listas de palavras tiradas, de sinônimos e de expressões. "Tirar" e "Unir a",
ao lado de cada forma, preenchem as listas. Depois de mudar uma lista, use
"Preparar de novo". Rodada que já tem análise não aceita mudança nas listas:
escolha "Nova rodada" no seletor de rodadas.

No Terminal, rode a preparação:

```
$PY run_prepare.py --corpus meu_corpus --out output/ESTUDO \
    --stopwords config_med/stopwords.txt
```

Se a preparação for interrompida, a pasta deixa de estar pronta. Rode o
`run_prepare.py` até o fim. Se o resultado sair igual ao de antes, as análises da
pasta voltam a valer.

Leia primeiro os `>>> AVISO`, a linha "turnos retirados" e o arquivo
`turnos_retirados.csv`, que mostra a fala que saiu. Se houver fala de
participante nele, corrija o rótulo na transcrição e prepare de novo. Zero
turnos num grupo focal com moderador é sinal de rótulo em outro formato. Uma
parte das palavras maior do que o moderador costuma falar é sinal de fala de
participante que saiu junto. O arquivo tem texto do corpus: não o compartilhe.

Leia o bloco "Diagnóstico da preparação". Use as referências: UCEs em quantidade
suficiente (idealmente acima de algumas centenas), proporção de formas ativas e
percentual de UCEs retidas. Em seguida inspecione as formas mais frequentes:

```
$PY -c "import pandas as pd; d=pd.read_csv('output/ESTUDO/forms.csv',sep=';'); print(d.sort_values('frequencia',ascending=False).head(30).to_string(index=False))"
```

Acrescente à lista de stopwords (`config_med/stopwords.txt`, sempre em texto
puro, edite no VS Code) o que for ruído no seu contexto: marcações de
transcrição, muletas da fala, verbos de baixo conteúdo e termos ubíquos que não
diferenciam (por exemplo, num grupo de mães, `mãe` e `filho`). Re-rode a
preparação e repita até a lista das formas frequentes ficar temática.

A cada rodada, confira o `output/ESTUDO/auditoria_preparo.json` (resumo na seção
1 do `report.html`). Ele conta quantos tokens saíram por marcador de
anonimização, tamanho mínimo, stopword, advérbio, forma desconhecida e estado do
lema, quantos sinônimos e expressões foram aplicados e quantas UCEs ficaram sem
forma retida. A lista das 20 stopwords de maior contagem mostra se uma palavra
de conteúdo entrou na lista por engano. Um número alto de formas desconhecidas
ou de marcadores pede revisão da transcrição e da anonimização. Essas duas
categorias saem só como contagem, porque as formas podem trazer nome de pessoa.

### Stopwords e a CHD

A segmentação segue o IRaMuTeQ: cada UCE tem no máximo `--uce-size` + 15
unidades, contando palavras-ferramenta, números e pontuação. Uma lista de
stopwords agressiva deixa poucas formas em cada UCE, e a CHD colapsa. Poucas
UCEs com formas raras em comum formam classes de 2 ou 3 UCEs, ou a raiz nem se
divide. Num corpus de sete grupos focais usado no desenvolvimento, com o
`config_med`, sobraram 5 formas por UCE (mediana) e a CHD em 3 classes deu 536,
3 e 3 UCEs. Só com o léxico do IRaMuTeQ, sem o `config_med`, a mediana foi 12
e a CHD não colapsou no corpus completo nem nos sete subcorpora com um grupo
de fora.

O dicionário também pesa, e o efeito aparece na pasta preparada com o `config_med`. No
mesmo corpus de sete grupos focais, com o `config_med`, o dicionário atual dá 4
classes (314, 222, 3 e 3 UCEs) e o dicionário do labiia_lex 1.20.1 não divide a
raiz. Sem stopwords e com K=4, os dois dão 4 classes. O Rand ajustado entre as
duas partições é 0,64, e a estabilidade é 0,42 (atual) e 0,41 (novo). Em toda
rodada que dividiu, o Python coincide com o `CHD.R` (Rand ajustado 1,0). Na seleção de
classes do IRaMuTeQ sem stopwords, os dois dão 5 classes, com 88,5% das UCEs
classificadas no atual e 89,5% no novo. Nos dois dicionários, a CHD deste corpus
depende da pasta sem stopwords recomendada acima.

O diagnóstico traz essa mediana na linha "formas retidas por UCE (mediana)" e
no campo `mediana_formas_retidas_por_uce` do `prepared_diagnostics.json`. O
pipeline não fixa um limiar. Para a CHD, use uma lista mais leve que a da
similitude, da nuvem e da LDA: prepare uma pasta só para ela, sem `--stopwords`
ou com uma lista curta (marcações de transcrição e muletas da fala), e rode a
CHD e a AFC sobre essa pasta.

```
$PY run_prepare.py --corpus meu_corpus --out output/ESTUDO_CHD
$PY run_chd.py     --prepared output/ESTUDO_CHD --n-classes 4 --stability
$PY run_afc_spec.py --prepared output/ESTUDO_CHD
```

Compare a mediana das duas preparações e confira os tamanhos das classes no
passo 4.

Parâmetros úteis do `run_prepare`:
`--uce-size` (tamanho-alvo do segmento em unidades, padrão 40, com teto de
`--uce-size` + 15), `--min-freq` (frequência mínima,
padrão 3), `--no-adverbs` (advérbios como suplementares), `--synonyms arq.csv`
(unificar variantes), `--expressions arq.txt` (preservar expressões multipalavra),
`--keep-all-speakers` (não filtrar turnos, ver adaptação adiante).
As formas de um ciclo de sinônimos (medicamento→remédio→medicamento) ficam
separadas. O `run_doctor.py` e a checagem do `run_all.py` avisam quando o
`config_med/synonyms.csv` ou o arquivo de `--synonyms` tem um.

### Qual dicionário foi usado

Dois `lexique_pt.txt` são conhecidos: o atual (labiia_lex 1.0.9, com o mesmo
hash normalizado do IRaMuTeQ 0.8 alpha 7 oficial) e o do labiia_lex 1.20.1, que afirma vir do
IRaMuTeQ sem informar a versão. Entre eles, 4.153 formas mudam de classe, e o
novo tem 107 lemas mistos. O padrão continua o atual, e a escolha do padrão é uma
decisão pendente do Dr. Wilson. O `README.md` (seção "Dicionários do lexique") e
o `SETUP_DICIONARIOS.md` trazem a origem, os hashes e a troca por
`LABIIALEX_DICT`.

Para o método do artigo, o `manifesto_prepare.json` grava o dicionário da
preparação em `dicionario.lexique`: o hash normalizado e a origem ("IRaMuTeQ 0.8
alpha 7" ou "labiia_lex 1.20.1"). Escreva a origem e o hash no texto, por
exemplo "lexique_pt do IRaMuTeQ 0.8 alpha 7 (hash normalizado 0ac982b1...)". Se
o campo `origem` vier `null`, o dicionário não é um dos dois conhecidos, e vale
descrever de onde ele veio e citar o hash normalizado. Rodadas com dicionários
diferentes não se comparam sem dizer isso.

### Formas ativas e o lema

O estado ativo ou suplementar é do lema, como no IRaMuTeQ 0.8a7
(`corpus.py`, `make_lems_from_dict` nas linhas 372 a 394 e `parse_active` nas
linhas 755 a 768). O lema recebe a classe da primeira forma dele no corpus, e
todas as formas do lema seguem esse estado. Com o dicionário padrão isso não
muda o resultado, porque nenhum lema mistura classes ativas e suplementares. A
exceção rara, a forma fora do dicionário com a grafia de um lema, está no
README.
Com outro dicionário, a ordem dos documentos pode decidir o estado de um lema
misto. As stopwords, os sinônimos, as expressões e as opções `--no-adverbs` e
`--unknown-supplementary` continuam valendo por forma, antes do estado do lema.
As classes que faltam no `key.cfg` ficam fora da análise, como no IRaMuTeQ
(chave 0, nem ativa nem suplementar). No dicionário padrão isso tira 35 formas
da classe `adj ` (com espaço no fim), que antes eram ativas. Os detalhes estão no README, seção "Estado ativo
ou suplementar pelo lema (Parte 1)".

## Passo 3. Rodar a análise

Na interface: tela Analisar, botão "Rodar a análise completa". A tela mostra os
passos, e dá para trocar de tela enquanto roda. "Cancelar" para a análise. As
análises fora do comando único ficam em "Mais análises". As opções A e B abaixo
são as do Terminal.

As cores das figuras se escolhem antes, para todas saírem iguais: na interface, em
"Cores das figuras". Se trocar depois, abra cada resultado e clique em "Refazer a
figura com estas cores", ou rode a análise completa de novo. Os números não mudam.
No fim, gere o relatório outra vez.

### Opção A: um comando (recomendado depois de calibrar)

```
$PY run_all.py --corpus meu_corpus --out output/ESTUDO \
    --stopwords config_med/stopwords.txt \
    --n-classes 4 --k 4 --top 80 --kwic sonda,querer,suplemento
```

Começa pela checagem do ambiente (diagnóstico e paridade com o R) e para, sem
rodar nenhuma etapa, se ela encontrar FALHA fora do grupo R ou números do R
diferentes dos gravados. Depois roda preparação, CHD, AFC e especificidades,
similitude, LDA, emoções, complementares (nuvem, n-gramas, heatmap, YAKE), KWIC
dos termos indicados e gera `output/ESTUDO/report.html`, um relatório único com
as figuras. O resultado da checagem fica em
`output/ESTUDO/checagem_ambiente.json` e é citado no topo do relatório. O log do
KWIC traz só as contagens. Para ver os trechos, abra o
`kwic/kwic_<termo>_lemma.csv` ou rode o `run_kwic.py` à parte.

O comando único usa a mesma lista de stopwords em todas as etapas. Para rodar a
CHD com uma lista mais leve, ver "Stopwords e a CHD" no passo 2.

### Opção B: passo a passo (para interpretar com calma)

```
$PY run_chd.py       --prepared output/ESTUDO --n-classes 4 --stability
$PY run_afc_spec.py  --prepared output/ESTUDO
$PY run_simi.py      --prepared output/ESTUDO --top 80 --layout fa2
$PY run_lda.py       --prepared output/ESTUDO --k 4 --level uce --stability
$PY run_emotions.py  --prepared output/ESTUDO
$PY run_kwic.py      --prepared output/ESTUDO --query PALAVRA
$PY run_kwic.py      --prepared output/ESTUDO --query "PADRÃO.*" --mode regex
$PY run_extras.py    --prepared output/ESTUDO --what wordcloud   # --cores classes: cada palavra na cor da classe
$PY run_extras.py    --prepared output/ESTUDO --what ngrams --n 2
$PY run_extras.py    --prepared output/ESTUDO --what wordtree --query PALAVRA
$PY run_extras.py    --prepared output/ESTUDO --what heatmap
$PY run_extras.py    --prepared output/ESTUDO --what yake --n 3
$PY run_saturation.py --prepared output/ESTUDO --variavel grupo
$PY report.py        --prepared output/ESTUDO
```

O `run_saturation.py` fica fora do comando único e do `report.html`. Ver
"Saturação lexical" no passo 5.

A rede de bigramas ou trigramas com índice de associação também fica fora do
comando único e do `report.html`. Rode à parte quando quiser ver quais
sequências de formas se repetem mais do que o acaso explicaria:

```
$PY run_extras.py    --prepared output/ESTUDO --what ngram_net --n 2 --indice g2 --top 30 --min-freq 2
```

As saídas são `extras/ngram_net_n2_g2.csv` e `.png`. As fórmulas e os limites
estão no README, seção "Rede de n-gramas (Parte 9)". Mantenha o `--min-freq` em
2 ou mais com `--indice pmi`, porque o PMI dá o maior valor ao n-grama visto
uma vez só.

O corpus colorido por classe também fica fora do comando único. Rode depois da
CHD, quando quiser ler os trechos de cada classe dentro do documento:

```
$PY run_extras.py    --prepared output/ESTUDO --what corpus_colorido
```

Abra `extras/corpus_colorido.html` no navegador. Cada trecho traz o selo da
classe em texto ("Classe N", "Sem classe" ou "Fora da matriz") e a cor de
fundo. Atenção: o arquivo contém o texto do corpus inteiro. Deixe-o na pasta
de saída, fora do Git, e não o envie nem o anexe a relatório. Detalhes no
README, seção "Corpus colorido por classe (Parte 9)".

As associações de palavra-chave por G2 também ficam fora do comando único.
Rode quando quiser saber quais formas aparecem junto de um termo, ou longe
dele, na mesma UCE, com até 6 termos separados por vírgula:

```
$PY run_extras.py    --prepared output/ESTUDO --what associacoes --query PALAVRA1,PALAVRA2 --top 30 --min-freq 2
```

Cada termo é resolvido como no KWIC (expressão, lema e sinônimo do estudo).
Sai um `extras/associacoes_<termo>.csv` por termo, com o G2, o sinal (`+`
para atração, `-` para repulsão) e as contagens. O arquivo traz só formas e
números, sem texto do corpus. Termo fora da matriz dá `>>> AVISO` e a rodada
segue com os outros. Sem nenhum termo na matriz, ou com mais de 6, sai com
"ERRO: ..." e nada é gravado. As fórmulas estão no README, seção
"Associações de palavra-chave por G2 (Parte 9)".

Os candidatos a expressão multipalavra também ficam fora do comando único.
Rode quando quiser uma lista de expressões do próprio corpus para o
`--expressions` de um estudo novo:

```
$PY run_extras.py    --prepared output/ESTUDO --what expressoes --top 30 --min-freq 2
```

Saem o `extras/expressoes_candidatas.csv`, com a frequência, o número de UCEs,
o PMI e o G2 de cada bigrama e trigrama, e o `extras/expressoes_candidatas.txt`,
uma expressão por linha. Os candidatos começam e terminam em forma ativa, e o
meio pode ser palavra vazia ("plano de saúde"). A lista é sugestão: copie o
`.txt` para fora da pasta de saída, apague o que não é expressão do estudo e
passe o arquivo ao `--expressions` de uma preparação nova. Só assim os
resultados mudam. Atenção: os candidatos são vocabulário do corpus e podem
trazer um nome próprio que escapou da anonimização. Revise antes de
compartilhar. Detalhes no README, seção "Candidatos a expressão multipalavra
(Parte 9)".

O resumo extrativo por classe também fica fora do comando único. Rode depois
da CHD, quando quiser as frases que melhor representam cada classe:

```
$PY run_extras.py    --prepared output/ESTUDO --what resumo --frases 3
```

Sai o `extras/resumo_classes.csv`, com as 3 frases de maior escore de cada
classe (o `--frases` muda o número), o escore, o PageRank, a sobreposição e os
termos do tema que cada frase traz. O escore junta a semelhança da frase com
as outras frases da classe e a presença das 12 primeiras formas
características da classe. É ponto de partida para ler a classe, não uma
interpretação. Atenção: o arquivo traz frases do corpus. Deixe-o na pasta de
saída, fora do Git, e não o envie nem o anexe a relatório sem revisar.
Detalhes no README, seção "Resumo extrativo por classe (Parte 9)".

A análise de conceitos com dicionário manual também fica fora do comando
único. Escreva um CSV `conceito;termo`, um par por linha, com os conceitos
que interessam ao estudo e as palavras de cada um, num editor de texto puro
(VS Code ou nano, nunca o TextEdit):

```
conceito;termo
Alimentação;comida
Família;mãe
```

```
$PY run_extras.py    --prepared output/ESTUDO --what conceitos \
    --conceitos conceitos.csv --janela 10
```

Saem o `extras/conceitos_frequencia.csv`, com as ocorrências e as UCEs de
cada conceito, o `extras/conceitos_arestas.csv`, com o número de janelas de
10 lemas em que cada par de conceitos aparece junto, e o
`extras/conceitos.gexf`, a mesma rede para o Gephi. Cada termo passa pelo
lema e pelos sinônimos do estudo, como no `--query`. O console avisa, pelo
número da linha, os termos que ficaram fora da matriz. Se dois conceitos
pegarem a mesma palavra, a entrada para com erro e diz as duas linhas. As
saídas trazem só os nomes dos conceitos e números: não use nome de pessoa
como conceito. Detalhes no README, seção "Conceitos com dicionário manual
(Parte 9)".

O keyness também fica fora do comando único. Ele compara um grupo de UCEs
com o resto e mostra as formas que aparecem mais em cada lado. O grupo é uma
classe da CHD (depois do Passo 4) ou um valor de uma variável do estudo:

```
$PY run_extras.py    --prepared output/ESTUDO --what keyness --classe 2
$PY run_extras.py    --prepared output/ESTUDO --what keyness \
    --variavel tema --valor familia
```

Sai o `extras/keyness_classe_2.csv` (ou `extras/keyness_tema_familia.csv`),
com a estatística, o p-valor, as ocorrências e a taxa por milhão de cada
forma nos dois lados, e o lado em que a forma pesa mais. O padrão é o G2
com a correção de Yates do `quanteda` (`--medida lr --correcao padrao`), e
entra a forma com pelo menos 3 ocorrências (`--min-freq 3`). O console lista
as 20 formas mais marcadas de cada lado (`--top 20`). Use um alvo só por
chamada. As UCEs sem valor da variável ficam fora dos dois lados. Revise as
formas antes de publicar: podem trazer nome próprio que escapou da
anonimização. Detalhes no README, seção "Keyness de dois grupos (Parte 9)".

O PPMI dos pares de formas também fica fora do comando único. Ele mostra
quais pares de formas aparecem juntos na mesma UCE mais do que o acaso daria,
e lê só a matriz da preparação:

```
$PY run_extras.py    --prepared output/ESTUDO --what ppmi
```

Sai o `extras/ppmi_pares.csv`, com os 200 pares de maior PPMI (`--top 200`),
cada um com o número de UCEs em que as duas formas aparecem juntas. Entra o
par que aparece junto em pelo menos 2 UCEs (`--min-cooc 2`). O `--alpha 0.75`
(padrão) reduz o peso das formas raras. Com `--alpha 1` não há essa
suavização. Revise os pares antes de publicar: as formas podem trazer nome
próprio que escapou da anonimização. Detalhes no README, seção "PPMI dos
pares de formas (Parte 9)".

O mapa entre os tópicos da LDA também fica fora do comando único. Ele põe os
tópicos num plano, perto quando o vocabulário é parecido, com círculo maior
para o tópico que cobre mais do corpus, e lê a pasta `lda/` da última LDA:

```
$PY run_extras.py    --prepared output/ESTUDO --what mapa_topicos --frases 3
```

Saem o `extras/mapa_topicos.csv` (posição, proporção e os 3 termos de cada
tópico), o `extras/mapa_topicos_distancias.csv` e a figura
`extras/mapa_topicos.png`. Com a LDA por UCE (`--level uce`, o do comando
único), sai também o `extras/mapa_topicos_frases.csv`, com as 3 frases que
melhor representam cada tópico (`--frases 3`). Esse arquivo traz texto do
corpus: não o versione nem o compartilhe. Com a LDA por UCI não há frases, e
o console avisa. Se a LDA foi rodada antes desta versão, rode o `run_lda.py` de
novo, porque o mapa precisa do `lda/lda_phi.csv` e do `lda/lda_theta.csv`. O
mapa é exploratório como a LDA: revise os rótulos antes de publicar a
figura, porque podem trazer nome próprio. Detalhes no README, seção "Mapa
entre tópicos da LDA (Parte 9)".

O mapa temático também fica fora do comando único. Ele junta as formas mais
frequentes em temas pela coocorrência na UCE e põe cada tema num diagrama de
quatro quadrantes (motor, básico, especializado e periférico), e lê só a
matriz da preparação:

```
$PY run_extras.py    --prepared output/ESTUDO --what mapa_tematico
```

Saem o `extras/mapa_tematico_comunidades.csv` (por tema, o número de formas,
a centralidade, a densidade, o quadrante, as 2 formas do rótulo e as demais),
o `extras/mapa_tematico_nos.csv` (o tema de cada forma), o
`extras/mapa_tematico_arestas.csv` e a figura `extras/mapa_tematico.png`.
Entram as 120 formas mais frequentes (`--top 120`) e os pares que aparecem
juntos em pelo menos 2 UCEs (`--min-cooc 2`). O quadrante é relativo às
medianas dos temas do próprio corpus, e o tema em cima de uma delas sai como
`sem quadrante`. O agrupamento muda com a
`--resolucao` (padrão 0,5): compare com as comunidades da similitude antes de
interpretar. Revise os rótulos antes de publicar a figura, porque podem
trazer nome próprio. Detalhes no README, seção "Mapa temático (Parte 9)".

A nuvem por classe também fica fora do comando único. Ela desenha uma nuvem
de palavras para cada classe da CHD, só com as formas que a classe usa mais
do que o esperado (sinal `+` no perfil), e lê só as saídas da CHD:

```
$PY run_extras.py    --prepared output/ESTUDO --what nuvem_classes
```

Saem uma figura por classe, `extras/nuvem_classe_<k>.png`, na cor da
classe, e o `extras/nuvem_classes.csv`, com as formas e o tamanho de cada
uma. Entram até 100 formas por classe (`--top 100`), com o tamanho pelo
qui-quadrado. Para o tamanho pela frequência na classe, use `--tamanho
frequencia`. A nuvem é figura de apoio: interprete a classe pelo perfil
completo e revise as formas antes de publicar, porque podem trazer nome
próprio. Detalhes no README, seção "Nuvem por classe (Parte 9)".

A árvore de palavras também fica fora do comando único. Ela grava, para a
mesma consulta, o que vem antes e o que vem depois, um CSV com uma linha por
ramo e a figura:

```
$PY run_extras.py    --prepared output/ESTUDO --what wordtree --query PALAVRA
```

Saem o `extras/wordtree_<consulta>_both.txt`, o `.csv` e o `.png`. A figura
traz os ramos vistos 2 vezes ou mais (`--min-ramo` muda o corte), e o TXT e o
CSV, todos. Os três trazem trechos do corpus e
ficam fora do Git, e o console mostra só as contagens. Se a palavra ficar no
começo ou no fim de todos os documentos, um lado fica vazio, com 0 ramos e
um aviso no console, e a árvore do outro lado basta. Detalhes no README,
seção "Árvore de palavras dos dois lados (Parte 9)".

### Opção C: caderno Jupyter (uma etapa por célula)

O `notebooks/analise_passo_a_passo.ipynb` roda as mesmas etapas da opção A,
na mesma ordem e com os mesmos argumentos, uma por célula. Serve para ler o
resultado de cada etapa antes de rodar a seguinte. As análises fora do
comando único (sentimento, saturação, janela deslizante, explorador, tópicos
por embeddings e as demais do `run_extras.py`) ficam no fim, desligadas.

Com corpus real, copie antes o caderno para fora do repositório, porque o
Jupyter grava as saídas das células no arquivo. As dependências do caderno
entram pelo `requirements_notebook.lock.txt`, depois do núcleo. Instalação,
parâmetros e ressalvas no README, seção "Caderno passo a passo".

## Passo 4. Escolher o número de classes da CHD

Na interface: tela Analisar, "Testar números de classes". "Testar" roda os valores
e mostra uma tabela com o tamanho das classes, a concordância com o R e a
estabilidade. O teste não muda os resultados da rodada. "Usar este número" leva o
escolhido para a análise.

Preparar de novo com o mesmo corpus, o mesmo dicionário e as mesmas listas não
invalida as análises da pasta. Se algo mudou, mesmo uma palavra, rode de novo a
CHD, depois a AFC, e também a LDA. A AFC, o heatmap, o keyness por classe, o
resumo, a nuvem por classe, o corpus colorido e o mapa entre tópicos param com
`ERRO:` enquanto a CHD ou a LDA for de outra preparação.

No Terminal, rode a CHD para alguns valores e compare tamanhos das classes,
concordância Python versus R e estabilidade:

```
for k in 2 3 4 5; do $PY run_chd.py --prepared output/ESTUDO --n-classes $k --stability 2>&1 | grep -E "classes:|classificadas|Rand|Estabilidade"; done
```

A seleção de classes do modo padrão do IRaMuTeQ entra como mais uma candidata:

```
$PY run_chd.py --prepared output/ESTUDO --selecao iramuteq --stability 2>&1 | grep -E "classes:|classificadas|Rand|Estabilidade|subamostra"
```

Ela não pede K. Faz 9 divisões, fica com as classes de pelo menos n/10 UCEs e
tira as demais UCEs da classificação. Compare o número de classes, a linha "N
de M UCEs classificadas" e a estabilidade com as das soluções com K. Na
investigação de 16/10/2026, a seleção refeita em cada subamostra ficou menos
estável que o K fixo com o mesmo número de classes em 6 de 8 casos, porque o
número de classes muda entre subamostras. O modo K continua o padrão e
equivale, no IRaMuTeQ, a K classes terminais na fase 1 com mínimo de 1 UCE por
classe. No método, registre o modo usado e o percentual de UCEs classificadas.

Prefira a solução com classes não minúsculas, maior concordância com o R e maior
estabilidade, e cujas palavras e segmentos típicos sejam interpretáveis.

O índice de estabilidade é uma média de todas as classes. O
`chd/estabilidade_pares.csv` mostra cada par. No `corpus_synth`, com o comando
do `run_all.py` do README, trechos da mesma classe caem juntos em 82% das
repetições, em média, mas os das classes 3 e 4 também caem juntos em 75%: a
separação entre essas duas se repete pouco. Na interface, a frase sai na tela
Classes, em "Interpretação".

A CHD segue o `CHD.R` e aceita classes de qualquer tamanho. Classes de poucas UCEs,
classes que não puderam ser divididas e UCEs que saíram da classificação (classe 0)
aparecem nos avisos do console e em `chd/comparison.json`.

## Passo 5. Interpretar

Na interface: grupo Resultados do menu (Classes, Mapa das classes, Rede de
palavras, Tópicos, Distância entre grupos, Emoções, Palavras e expressões). O
KWIC fica em "Buscar no texto", e o `report.html`, em Relatório. Em Classes, dê um
nome a cada classe e anote a sua leitura: os nomes entram no relatório.

### A interpretação automática

A interface, o relatório e o caderno trazem uma interpretação breve de cada etapa.
Ela é um ponto de partida. O texto é feito por regras fixas a partir dos números
da rodada, sem inteligência artificial. Use-a para saber onde olhar primeiro. Ela
não diz:

- o nome nem o tema de cada classe ou tópico
- quantas classes ou tópicos escolher
- por que um resultado apareceu, nem se um grupo causou a diferença
- o que alguém falou: o texto traz palavras soltas e sequências curtas, nunca um
  trecho com quatro palavras ou mais, nem nome de documento
- se o resultado vale para o seu estudo

O "Cuidado" que acompanha algumas frases aponta um limite do número, como grupo
pequeno ou divisão que se repete pouco. Volte às falas antes de levar qualquer
frase ao artigo. Os critérios deste passo continuam valendo, e a decisão é da
leitura das falas.

### Onde está cada resultado

- CHD: `chd/characteristic_terms.csv` (palavras por classe: sinal `+` para a
  forma sobre-representada, sinal `-` para a sub-representada ou ausente da
  classe) e `chd/typical_segments.csv` (trechos reais para nomear cada classe).
  `chd/rotulos_classes.csv` sugere um rótulo por classe com as 3 formas de
  maior qui-quadrado, sem marcadores nem números. É sugestão automática: leia
  as palavras e os segmentos típicos e dê à classe o nome que eles sustentam.
  `chd/perfil_oficial.csv` traz o perfil e o antiperfil como o IRaMuTeQ 0.8a7
  os mostra (corte 2, com percentual e p-valor), para conferir com o oficial.
- AFC: `afc_spec/afc_plane.png` (oposições entre classes e palavras). O plano
  mostra até 30 formas, e a nota diz quantas são. A lista completa está no
  `afc_spec/afc_coords_forms.csv`.
- Especificidades: `afc_spec/specificities_<variavel>.csv` e `.png` (o que
  distingue cada grupo ou modalidade).
- Figuras: todas saem com 600 dpi, sem título dentro e com uma nota no pé. A lista
  está no README, seção "Figuras para publicação".
- AFC por variável: `afc_spec/afc_var_<variavel>_plane.png` (oposições entre as
  modalidades e as palavras). Roda para toda variável com 3 ou mais modalidades,
  qualquer que seja o número de classes da CHD. Com 3 modalidades, o plano explica
  100% da inércia por construção, e o relatório avisa.
- Similitude: `simi/simi_graph.png` e `simi/simi_graph.gexf` (rede temática; o
  GEXF abre no Gephi com a mesma disposição do PNG e, como o PNG, é figura: igual
  entre rodadas na mesma máquina, sem garantia entre máquinas). O layout é o
  ForceAtlas2 com gravidade na forma da forte (força proporcional à distância do
  nó ao centro), e não a gravidade comum do Gephi.
  A rede usa a coocorrência como índice de associação. O `run_simi.py --index`
  troca por outro índice do IRaMuTeQ (por exemplo `jaccard`, `phi` ou
  `binomial_log`). A lista, a fonte de cada um e os cuidados com valores
  negativos e com o binomial saturado estão no README, seção "Índices de
  associação da similitude (Parte 4)".
  O `--top` é o número máximo de formas (as presentes em mais UCEs). O
  `--grafo completo` troca a árvore máxima por todos os pares de índice
  positivo, o `--seuil X` tira as arestas de peso até X e as formas que ficam
  soltas, e o `--comunidades edge_betweenness` usa o algoritmo padrão da
  interface do IRaMuTeQ. Quando alguma difere do padrão, o `report.html` mostra
  a linha "Opções da similitude", e as formas tiradas pelo limiar ficam
  listadas no `simi/simi_comparison.json`. O `--seuil` está na escala do
  índice: fora da coocorrência, a interface do IRaMuTeQ pede milésimos (200 na
  tela com Jaccard equivale a `--seuil 0.2`). Para o método do artigo, cite as
  opções que usou. O README, seção "Opções de seleção da similitude (Parte 4)",
  traz o detalhe.
  Para olhar uma palavra de perto, o `--palavra FORMA` grava também a rede só
  das associações dessa forma, com o mesmo grafo, limiar e comunidades, em
  `simi/simi_palavra_<nome>.*` (vizinhos, grau, força e peso de cada aresta no
  json). A forma precisa estar entre as do `--top`, e a rede padrão não muda.
  O README, seção "Rede de uma palavra (Parte 4)", traz o detalhe.
  A pasta `simi/` traz também o `simi_centralidades.csv` (grau, força,
  intermediação, proximidade e autovetor de cada forma, como o igraph do R) e
  o mesmo grafo em `simi_graph.net` (Pajek) e `simi_graph.graphml` (GraphML),
  para abrir em outro programa de redes. O `report.html` lista as cinco formas
  de maior intermediação, as que ligam partes da rede. O `--janela N` conta
  como coocorrência só as formas a até N posições na mesma UCE, em vez da
  UCE inteira. É definição própria do projeto, sem equivalente no IRaMuTeQ, e
  só vale com o índice de coocorrência: cite-a no método se usar. O README,
  seção "Janela, centralidades e exportação da similitude (Parte 4)", traz o
  detalhe.
- LDA: tópicos no terminal e em `lda/`. O Jaccard Python x R e a estabilidade
  entre sementes pareiam os tópicos um a um e ficam iguais ou menores que os de
  rodadas feitas antes dessa correção. O `lda/lda_phi.csv` e o
  `lda/lda_theta.csv` trazem os pesos completos de cada tópico e de cada
  documento, que o mapa entre tópicos lê.
- KWIC: `kwic/kwic_<palavra>_<modo>.csv` (contextos de uso), com a palavra em
  NFC e o modo `lemma` ou `exact`. Uma variável do corpus com o nome de uma
  coluna do KWIC sai como `var_<nome>`. KWIC, árvore de palavras e sentimento
  usam as expressões do estudo como a matriz: "plano de saúde" acha a expressão,
  e "plano" não conta as ocorrências de dentro dela. A consulta de várias
  palavras acha a frase no texto mesmo sem ser expressão do estudo. Sem
  ocorrência, um `>>> AVISO` diz para conferir o acento quando for o caso. Com
  `--sem-trechos`, o terminal mostra só as contagens. No `--mode regex`, o
  `--query` é uma expressão regular que casa com a forma inteira (`saúd.*` acha
  `saúde`, mas não `saudade`), sem diferença de maiúsculas, e o CSV é
  `kwic/kwic_<stem>_regex_<hash>.csv`. O terminal mostra só as formas casadas e
  as contagens, e o contexto fica no CSV, que traz texto do corpus e não vai
  para o Git.
- Sentimento: `sentiment/`. A negação para na vírgula e nos dois-pontos. No
  `--lexicon`, a polaridade do usuário substitui a da semente (`neu` tira o
  termo do léxico), e com o termo repetido vale a última linha. Além do
  `sentiment_<nivel>.csv`, a etapa desenha a proporção de positivo, neutro e
  negativo no corpus (`sentiment_<nivel>_geral.png`) e por valor de cada
  variável do `metadata.csv` (`sentiment_<nivel>_por_<trecho>.png`, com o
  nome da variável trocado por um trecho seguro para arquivo), cada figura com
  o CSV que a alimenta. Variável de um valor só ou com um documento por valor
  (identificador) fica sem gráfico, com aviso. Sem `metadata.csv` sai só o
  geral, com aviso.
- Emoções: `emotions/`. O R só exporta o léxico NRC em português do syuzhet
  1.0.7, e a contagem é do Python, por ocorrência: cada token que casa soma 1
  em cada emoção da entrada, e a palavra repetida conta de novo. O casamento é
  exato, com acento ("esperança" casa, "forca" não vira "força"). Linhas
  repetidas do léxico e entradas com espaço ou hífen ("café da manhã") ficam
  fora, e as partes delas casam sozinhas. O léxico ganha a grafia brasileira
  vigente de 19 entradas escritas antes do Acordo Ortográfico de 1990
  ("diarreia" casa como "diarréia"), e 5 grafias lusitanas saem do casamento,
  trocadas pela brasileira ("vômitos" no lugar de "vómitos"). O
  `emotions_per_doc.csv` traz `n_tokens` e `n_casados`, o
  `emotions_auditoria_tokens.csv` traz cada token com os sentimentos casados e,
  na coluna `variante_de`, a entrada original do token que casou por variante,
  e o `emotions.json` traz a versão do syuzhet, os totais do léxico e as
  contagens das variantes. O README, seção "Emoções (léxico NRC)", detalha.
- O `emotions_auditoria_tokens.csv` traz o texto do corpus, token a token.
  Ele fica só na pasta de saída. Não o envie a repositório, a anexo público
  nem a coautor fora da equipe autorizada, e retire-o antes de compartilhar a
  pasta `emotions/`.
- Complementares: `extras/`. O `extras/corpus_colorido.html`, quando pedido,
  traz o texto do corpus inteiro e fica fora do Git. O
  `extras/resumo_classes.csv`, quando pedido, traz frases do corpus e também
  fica fora do Git.

### Saturação lexical

O `run_saturation.py` acumula um grupo por passo, na ordem natural dos rótulos
(1, 2, ..., 10) ou na ordem dada por `--ordem`, e diz após quantos grupos
acumulados o vocabulário, a CHD e as formas características se estabilizam. O
grupo é a variável `--variavel` (padrão `grupo`). Sem ela no corpus, o script
avisa e usa cada documento como grupo.

A saturação temática e as categorias são do estudo e não têm padrão. Informe a
temática com `--thematic-k` (número de grupos acumulados em que a equipe a
declarou) e as categorias com `--categorias`, num arquivo de texto puro com as
colunas `categoria` e `semente`. Grave o arquivo no VS Code ou no nano, nunca
no TextEdit. Exemplo, com as sementes do estudo de alimentação em oncologia
pediátrica que o script trazia fixas até a versão anterior:

```
categoria;semente
alimentacao;comer
alimentacao;comida
alimentacao;alimentacao
alimentacao;alimentação
alimentacao;fruta
alimentacao;verdura
alimentacao;legume
higiene;higiene
higiene;lavar
higiene;lava
higiene;hipoclorito
higiene;sanitário
higiene;cru
sintomas_gi;vomitar
sintomas_gi;náusea
sintomas_gi;enjoo
sintomas_gi;intestino
sintomas_gi;preso
sintomas_gi;diarreia
terapias_sne;sonda
terapias_sne;suplemento
terapias_sne;gastrostomia
```

```
$PY run_saturation.py --prepared output/ESTUDO --variavel grupo \
    --categorias categorias.csv --thematic-k 6
```

As sementes são comparadas como escritas com as formas da matriz, que já são
lemas. Escreva o lema ("comer", não "comeu"). O exemplo acima reproduz a lista
antiga como estava, com formas flexionadas como "lava", que não casam com o
lema. O console lista numa linha `>>> AVISO` as sementes que não aparecem no
corpus e as que aparecem abaixo do `--min-freq`. Se a CHD falhar num passo ou
não dividir o corpus, o motivo fica na coluna `chd_erro` da tabela, o console
avisa, e o passo não conta para a saturação estrutural.

### Estabilidade das comunidades da similitude

O `simi/simi_comparison.json` traz a modularidade da partição escolhida
(`community_modularity`) e a estabilidade (`community_stability`), que é a
fração dos 20 reinícios do Louvain que chegaram a essa partição. Com o
`--comunidades edge_betweenness` não há sorteio, e a estabilidade fica vazia. O README, na
seção "Comunidades da similitude (Parte 4)", descreve os reinícios e os demais
campos.

A estabilidade diz quanto a partição depende do sorteio do Louvain. Perto de 1,
quase todos os reinícios chegam à mesma partição. Estabilidade baixa indica que
a árvore admite outra partição de modularidade próxima, e os limites entre as
comunidades ficam incertos. Ela não quer dizer que a partição escolhida esteja
errada, pois o pipeline fica sempre com a de maior modularidade. No
`corpus_synth`, com o comando do `run_all.py` do README, 9 dos 20 reinícios
chegam a 7 comunidades (modularidade 0,6923, estabilidade 0,45). Outros 6 dão 6
comunidades com modularidade 0,6892, em que pensar, perceber, sentar e vida se
juntam a casa, hospital, momento, período e possível. Em 2 reinícios essa fusão
vem com outra, a de apetite, comida, fome, nutrição e refeição com alimentar,
alimentação, comer, nutricionista, prato e sabor, e sobram 5 comunidades
(modularidade 0,6810). Os 3 restantes dão outras partições, de 5 ou 6
comunidades (modularidade 0,6842, 0,6846 e 0,6916).

O pipeline não fixa um corte para estabilidade baixa. Com estabilidade baixa,
leia as comunidades com cautela e não trate o número de comunidades como
achado, pois a partição vizinha pode ter uma ou duas a menos. Dê mais peso à
triangulação com a LDA e o KWIC (ver "Boas práticas e limitações"). Um tema que
aparece também nos tópicos da LDA e nas concordâncias do KWIC sustenta a
interpretação, e uma comunidade sem esse apoio fica como achado exploratório.
Registre no método a modularidade e a estabilidade, junto do commit do
repositório.

O `simi/simi_sensibilidade.json` detalha cada reinício: modularidade, número
de comunidades, NMI e ARI contra a partição escolhida. NMI e ARI perto de 1
dizem que o reinício quase não muda a partição, mesmo quando não chega a ela.
O `simi/simi_sensibilidade_formas.csv` mostra quais formas mudam de
comunidade e com que frequência, e o `report.html` lista as menos estáveis.
No `corpus_synth`, pensar, perceber, sentar e vida ficam com fração 0,55, e
outras onze formas mudam em 1 a 3 reinícios. O NMI médio é 0,9644 e o ARI médio
é 0,9122.

A fração tem duas leituras. Fração baixa numa forma sozinha, com as vizinhas de
comunidade estáveis, indica forma de fronteira entre dois temas: não a use
sozinha para nomear uma comunidade. Fração igual em todas as formas de uma
comunidade indica fusão: em alguns reinícios essa comunidade inteira se junta a
outra, e a fusão conta como mudança das formas da comunidade que fica sem par,
mesmo que elas continuem juntas. No `corpus_synth`, pensar, perceber, sentar e
vida ficam com 0,55 por isso: nos 9 reinícios em que mudam, elas se juntam à
comunidade de casa, hospital, momento, período e possível. Leia esse caso como
dois temas que o Louvain ora separa, ora junta, e não como formas instáveis. Com
o `--comunidades edge_betweenness` o json só registra que o algoritmo é
determinístico.

### Registrar a rodada no método do artigo

Cada rodada deixa manifestos em JSON na pasta de saída. O `manifesto.json` da
raiz (rodada do `run_all.py`) lista as etapas e aponta o manifesto de cada uma.
O `manifesto_prepare.json` traz o que a preparação usou. Para o método, copie
dali:

- a versão do Python, dos pacotes e do R (campos `python`, `pacotes` e `r`) e o
  `commit`, para outra pessoa refazer a rodada.
- o SHA-256 agregado do corpus (`corpus.sha256_agregado`), que prova qual
  conjunto de arquivos foi analisado sem expor texto.
- o hash normalizado e a origem do dicionário (`dicionario.lexique`), por
  exemplo "lexique do IRaMuTeQ 0.8 alpha 7".
- os parâmetros efetivos de cada etapa (`parametros`), como o número de classes,
  o tamanho da UCE e a frequência mínima, e os hashes das stopwords e dos
  sinônimos (`configuracao`).

Confira o campo `avisos` de cada manifesto antes de escrever. Sobre o
dicionário, uma linha ali diz uma de quatro coisas: o `lexique` em uso difere do
da preparação, o arquivo do `lexique` sumiu, a pasta preparada não tem um
`manifesto_prepare.json` legível (preparada por versão anterior) ou o manifesto
da preparação não registra o hash do `lexique`. Nos quatro casos, refaça a
preparação antes de citar o dicionário. Só as etapas que recarregam o dicionário
(LDA, n-gramas, árvore de palavras, YAKE, KWIC e sentimento) geram esse aviso.
As demais copiam o dicionário da preparação (`dicionario.fonte` igual a
`preparação`). A linha logo abaixo da checagem no `report.html` também aponta o
manifesto e o hash do dicionário. Para `commit_sujo` verdadeiro, o código tinha
alteração fora do Git, e o `commit` sozinho não reproduz a rodada. O campo
`avisos` traz também os avisos que a etapa escreveu no console, como a
conferência com o R que ficou de fora.

## Adaptar para outros textos qualitativos

- Textos sem marcação de quem fala (respostas abertas, documentos): use
  `--keep-all-speakers` na preparação para não tentar filtrar turnos.
- Cada domínio tem o seu ruído: mantenha uma lista de stopwords por projeto
  (copie `config_med/stopwords.txt` e adapte).
- Planilhas: aponte a coluna de texto com `--text-column NOME` se a detecção
  automática não acertar (no `run_prepare.py` ou no `run_all.py`). A coluna fica
  no `prepared.json`, e as etapas que releem o corpus usam a mesma.
- Se um arquivo do corpus mudar depois da preparação, KWIC, sentimento, LDA,
  emoções e complementares avisam com `>>> AVISO` e o nome do arquivo. Refaça
  a preparação antes de comparar as etapas.
- Para comparar grupos, condições ou tempos, registre-os como variáveis no
  `metadata.csv` e use as especificidades.

Os tópicos por embeddings também ficam fora do comando único e usam um
ambiente virtual próprio, com o modelo de linguagem baixado uma vez (ver o
README, seção "Tópicos por embeddings (Parte 9)", para instalar e baixar).
Eles agrupam as UCEs pela proximidade de sentido medida pelo modelo, e não
pelas formas em comum, como a CHD. O número de tópicos é obrigatório:

```
./.venv-embeddings/bin/python run_embeddings.py --prepared output/ESTUDO --k 4
```

Saem, na pasta `embeddings/`, o tópico e a similaridade de cada UCE, os
termos e o rótulo sugerido de cada tópico, as 5 UCEs representativas (só o
`uce_id`) e o `topicos_embeddings.json`, com o modelo, as versões e o Rand
ajustado contra a CHD. Comece pelo mesmo K da CHD e compare as duas
partições pelo Rand ajustado e pelas representativas. O `vetores.npy` e o
`vetores_ids.csv` são dado sensível derivado do texto: ficam fora do Git e
não se compartilham, e o `--sem-vetores` evita gravá-los. A etapa roda sem
rede, e na mesma máquina duas rodadas dão o mesmo resultado. Em outra
máquina, uma UCE na fronteira entre dois tópicos pode mudar de tópico.
Detalhes no README, seção "Tópicos por embeddings (Parte 9)".

A janela deslizante de termos também fica fora do comando único. Ela mostra
onde, ao longo de cada entrevista, os termos escolhidos aparecem mais: uma
janela de tamanho fixo anda pelos lemas ativos e conta cada termo. O
tamanho e o passo, em lemas ativos, são obrigatórios, porque são escolha de
método:

```
$PY run_janela.py --prepared output/ESTUDO --termos comida,enjoo \
    --tamanho 50 --passo 10
```

Por padrão cada UCI tem as suas janelas, e nenhuma janela mistura duas
entrevistas. O `--modo global` junta o corpus na ordem dos arquivos, como o
labiia_lex 1.20.1, mas essa ordem não é uma ordem no tempo, e a janela que
atravessa a fronteira mistura falantes. Saem, na pasta `janela/`, o CSV com
a contagem, a proporção e a presença de cada termo em cada janela, o JSON
com os lemas de cada UCI e os que ficaram fora (a cauda) e a figura. O
termo casa pelo lema do dicionário, com acento: `saude` não encontra
`saúde`. Detalhes no README, seção "Janela deslizante de termos (Parte 9)".

Para explorar os resultados no navegador, o explorador junta a rede de
similitude, as classes da CHD e os tópicos da LDA num arquivo HTML que abre
por duplo clique, sem internet. Ele lê o que as etapas já gravaram, então
rode antes o comando único (ou a similitude, a CHD e a LDA):

```
$PY run_explorador.py --prepared output/ESTUDO
```

Abra `explorador/explorador.html` no navegador. Na rede dá para buscar uma
forma, filtrar uma comunidade, ver só os vizinhos, mudar o tamanho do nó pela
centralidade, arrastar nós e baixar o PNG e os CSV. Etapa que não rodou vira
aviso no topo, e o resto do explorador abre. O arquivo traz as formas do
corpus (não traz texto de UCE): fica na pasta de saída, fora do Git, e não
deve ser compartilhado. Detalhes no README, seção "Explorador interativo em
HTML (Parte 9)".

## Boas práticas e limitações

- Triangulação: confie mais nos achados que aparecem em vários métodos
  (similitude, LDA, KWIC) do que em uma única partição.
- A CHD é sensível ao pré-processamento. Com as UCEs do tamanho do IRaMuTeQ,
  uma lista de stopwords agressiva colapsa a CHD (ver "Stopwords e a CHD" no
  passo 2). Para similitude, nuvem e LDA, uma limpeza mais agressiva ajuda.
- LDA, tópicos por embeddings, emoções e sentimento são exploratórios. O léxico NRC das emoções foi
  traduzido automaticamente para o português. Palavra sem acento no corpus
  ("remedio") ou com grafia diferente da do léxico não casa, salvo as 23 grafias
  brasileiras da tabela de variantes do Acordo de 1990. Antes de
  interpretar, confira no `emotions_auditoria_tokens.csv` quais palavras
  casaram.
- Em corpora pequenos e homogêneos, espere classes da CHD menos estáveis;
  registre a estabilidade e trate como exploratório.
- A validação cruzada Python versus R fica em cada `*_comparison.json`.
- Reprodutibilidade: a configuração de cada estudo fica em `prepared.json`, e
  o que a rodada usou (versões, commit e hashes) fica nos manifestos.
