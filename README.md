# Pipeline de análise qualitativa em saúde (método Reinert/IRaMuTeQ) no macOS

Reimplementação limpa e auditável do método de análise textual do software
labiia_lex (Prof. Rafael Cardoso Sampaio, UFPR), derivado do IRaMuTeQ
(Pierre Ratinaud, GPL). Roda no macOS com R e Python, cruzando cada análise
entre um motor Python próprio e o código ou pacote R canônico.

## Instalação

- Python 3.12 ou superior, com as dependências de `requirements.txt`:
  ```
  python3 -m venv .venv
  ./.venv/bin/pip install -r requirements.txt
  ```
  Entram o `igraph`, sem o qual a similitude roda sem as comunidades, e os
  leitores de `.pdf` e `.xlsx`. O leitor de `.odt` fica à parte, porque o PyPI só
  tem o código-fonte dele, e uma falha ao montá-lo pararia a instalação inteira.
  Só se o corpus tiver `.odt`:
  ```
  ./.venv/bin/pip install odfpy==1.4.1
  ```
- Alternativa para reproduzir a v1.0.0: o `requirements.lock.txt`, com hashes,
  só rodas, para Linux x86_64 e macOS arm64 em Python 3.12. Ele reproduz o
  ambiente em que os números da v1.0.0 foram medidos (por exemplo scikit-learn
  1.9.0, networkx 3.6.1 e numpy 2.4.6), com o `igraph` 1.0.0, o `pytest` e os
  leitores de `.xlsx` e `.pdf`. `cryptography` e `pillow` entram em versões mais
  novas que as do ambiente de origem, porque as de lá têm aviso no OSV. O
  `odfpy` fica fora, porque só existe como código-fonte no PyPI, e sem ele os
  testes de leitura de `.odt` são pulados. O job `pytest` do CI usa as faixas do
  `requirements.txt`, com versões mais novas, e o job `lock` instala pelo lock e
  roda a suíte. Num ambiente novo, use o `python3.12` (com outro Python, como um
  `python3` mais novo que o 3.12, o pip escolhe outras rodas e o
  hash falha):
  ```
  python3.12 -m venv .venv
  ./.venv/bin/pip install --require-hashes --only-binary=:all: --no-deps \
      -r requirements.lock.txt
  ./.venv/bin/pip check
  ```
  O lock substitui o `requirements.txt` e não se instala em cima dele.
- R 4.4 ou superior, com os 7 pacotes CRAN que os scripts de `r/` carregam:
  ca, textometry, igraph, topicmodels, slam, ldatuning e syuzhet. A referência
  R da CHD usa só o R base. A distância de Labbé roda em Python e não usa o R.
  Seis pacotes vêm da lista do CRAN:
  ```
  Rscript -e 'install.packages(c("ca", "textometry", "igraph", "topicmodels",
      "slam", "syuzhet"), repos = "https://cloud.r-project.org")'
  ```
  O `ldatuning` saiu da lista em 27/04/2025, porque o e-mail do mantenedor não
  recebe mensagens. A última versão, a 1.0.2, continua no arquivo do CRAN e entra
  depois dos pacotes de que depende. Ele só serve para sugerir o número de tópicos
  (`run_lda.py --ktuning`), e sem ele o resto roda:
  ```
  Rscript -e 'install.packages(c("Rmpfr", "ggplot2", "reshape2", "scales"),
      repos = "https://cloud.r-project.org")'
  Rscript -e 'install.packages(paste0("https://cran.r-project.org/src/",
      "contrib/Archive/ldatuning/ldatuning_1.0.2.tar.gz"),
      repos = NULL, type = "source")'
  ```
- Dicionários do IRaMuTeQ apontados pela variável `LABIIALEX_DICT`, e Rscripts
  do IRaMuTeQ apontados por `LABIIALEX_RSCRIPTS` (referência R da CHD). Esses
  recursos não são redistribuídos aqui. Ver `SETUP_DICIONARIOS.md`. Há dois
  dicionários de português em uso conhecido, e eles dão resultados diferentes.
  Ver a seção "Dicionários do lexique" abaixo.
- Opcional, só para os tópicos por embeddings: um segundo ambiente virtual com
  o `requirements_embeddings.lock.txt` e o modelo baixado uma vez. Ver
  "Tópicos por embeddings (Parte 9)".
- Opcional, só para o caderno Jupyter: o `requirements_notebook.lock.txt`,
  depois do núcleo. Ver "Caderno passo a passo".

Os comandos abaixo assumem que você está na raiz do repositório e usa o Python do
ambiente. Defina uma vez por sessão:

```
PY=./.venv/bin/python
export LABIIALEX_DICT=/caminho/para/dictionaries
export LABIIALEX_RSCRIPTS=/caminho/para/Rscripts
```

## Interface local

A interface é uma página no navegador que roda os mesmos scripts deste README.
É o caminho para quem não quer usar o Terminal no dia a dia. Ela atende só este
computador (endereço 127.0.0.1) e não envia nada para fora.

### Primeira abertura

1. Dê dois cliques no `AQS.command`, na pasta do repositório. Ele usa o Python do
   `.venv` criado na instalação. Se o seu Python fica em outro lugar, abra a
   primeira vez pelo Terminal, e ele fica gravado para as próximas:

   ```
   $PY run_interface.py
   ```

2. Abre uma janela do Terminal com o endereço e a frase "Mantenha esta janela
   aberta. Para encerrar, feche a janela ou aperte Control+C.". Em seguida o
   navegador abre a página.
3. A página mostra "Abrir um estudo", "Criar um estudo" e, em "Como começar", o
   botão "Abrir o exemplo". No rodapé fica o link "Ver o ambiente". Se faltar
   algo no computador, a frase "Falta algo no computador para rodar todas as
   análises" aparece ao lado dele.
4. Em Ambiente, aponte o "Dicionário do IRaMuTeQ" e os "Rscripts do IRaMuTeQ" com
   "Escolher pasta" ou "Procurar neste computador". Sem o dicionário, a preparação
   não roda. Quando está tudo certo, a tela diz "Tudo certo para rodar as
   análises.".
5. Use "Ver os estudos" para voltar e clique em "Abrir o exemplo". Ele tem 12
   textos inventados e abre na tela Calibrar.
6. Clique em "Preparar o corpus". Aparecem o número de trechos (71) e a tabela
   com as formas na análise (39).
7. Em Analisar, clique em "Rodar a análise completa". A tela mostra os passos, do
   primeiro ao relatório, e a página avisa que leva cerca de 1 minuto. No fim, use
   "Ver as classes" ou "Ver o relatório".

### O caminho de um estudo

1. "Criar um estudo" pede um nome, sem nome de pessoa, e uma pasta fora de
   repositório Git.
2. Em Corpus, "Abrir a pasta no Finder" mostra onde pôr as transcrições, já
   anonimizadas. Depois de copiar, clique em "Já copiei", preencha as variáveis e
   use "Salvar variáveis".
3. Em Calibrar, prepare o corpus e ajuste as palavras tiradas, os sinônimos e as
   expressões. Cada mudança vale na preparação seguinte, em "Preparar de novo".
4. Em Analisar, use "Testar números de classes" para comparar e "Usar este número"
   para escolher. Depois, rode a análise completa.
5. Em Resultados, leia as classes, dê um nome a cada uma e veja as outras telas.
   O KWIC fica em "Buscar no texto".
6. Em Relatório, gere o `report.html`, com os nomes que você deu às classes.

Cada rodada guarda as listas, as saídas e os registros na pasta dela, dentro do
estudo, em `rodadas/`. Uma rodada nova não apaga a anterior, e "Comparar rodadas"
mostra o que mudou. A rodada que já tem análise não aceita mudança nas listas:
crie uma rodada nova a partir dela.

A análise cancelada devolve o resultado que havia antes. Fechar a página não para
a análise. Fechar a janela do Terminal, ou apertar Control+C nela, encerra o
programa. Se a página diz "O AQS foi fechado. Abra de novo pelo atalho.", dê dois
cliques no `AQS.command`.

O bloco "Comando no terminal" de cada tela mostra o comando equivalente, para
quem quer repetir a rodada fora da página ou citá-la no método.

A porta é a 8765, ou outra livre. O `--porta N` escolhe outra, e o
`--sem-navegador` só mostra o endereço. As pastas, a configuração e o que fazer
quando algo falha estão no `docs/RUNBOOK.md`. O resto deste README descreve o uso
pelo Terminal e o método de cada análise.

## Dicionários do lexique

O pipeline lê o `lexique_pt.txt`, o `key.cfg` e o `expression_pt.txt` da pasta
`dictionaries` apontada por `LABIIALEX_DICT` ou por `--dictionaries`. O
`lexique` decide a classe gramatical, o lema e o estado ativo ou suplementar de
cada forma. Dois `lexique_pt.txt` são conhecidos, e o manifesto da rodada
reconhece os dois pelo hash normalizado (ver "Hash normalizado do dicionário"):

| | Dicionário atual | Dicionário do labiia_lex 1.20.1 |
|---|---|---|
| Origem | `lexique_pt` do labiia_lex 1.0.9 | `lexique_pt` do labiia_lex 1.20.1 |
| Relação com o IRaMuTeQ | Mesmo hash normalizado do `lexique_pt` do IRaMuTeQ 0.8 alpha 7 oficial | O labiia_lex 1.20.1 afirma que o dicionário vem do IRaMuTeQ, sem informar a versão. Não coincide com o da 0.8a7 oficial |
| Hash normalizado | `0ac982b1b66fbbf678a91dccf06f877bcee21c5d77fd1108dae2d9bb51baa596` | `080af351c6d18d1f50023347090b88b034080fe8ec4f1f9f0b11b4d3d3a51596` |
| Origem gravada no manifesto | IRaMuTeQ 0.8 alpha 7 | labiia_lex 1.20.1 |
| Lemas com formas de estados diferentes | 0 | 107 |

Os dois hashes foram calculados com `LC_ALL=C sort -u`, como descreve a seção
"Hash normalizado do dicionário". São os mesmos que o `manifesto.py` grava.

### O que muda entre os dois

Entre o dicionário atual e o do labiia_lex 1.20.1, 4.153 formas trocam de
classe gramatical. Dessas, 478 passam de suplementar para ativa e 30 passam de
ativa para suplementar, no sentido do atual para o novo. O dicionário novo tem
107 lemas mistos (formas do mesmo lema com estados diferentes), e o atual tem
nenhum. A regra do lema (ver "Estado ativo ou suplementar pelo lema (Parte 1)",
RN-11) resolve o lema misto pela primeira forma dele no corpus, como o
IRaMuTeQ 0.8a7. Por isso a ordem dos documentos pode decidir o estado de um
lema misto com o dicionário novo, e com o atual isso não acontece. Os arquivos
`key.cfg` e `expression_pt.txt` dos pacotes 1.0.9 e 1.20.1 diferem só nos
terminadores de linha. Com o comando do hash normalizado, os dois pacotes dão o
mesmo hash: `ccdd6d344058b5b6385bc477c02286be6c9ca787fc526bc6ac4c72caa588d6ea` para o `key.cfg` e
`927e3f861a95235bdd193a0f372f50a2a0795a474af9e7750bb7f01af14705a8` para o `expression_pt.txt`.

O efeito na CHD de um corpus real está em números agregados no `ROTEIRO.md`,
seção "Stopwords e a CHD".

### Qual é o padrão

O padrão continua o dicionário atual, o `lexique_pt` do labiia_lex 1.0.9 com o
hash do IRaMuTeQ 0.8a7. O pipeline não muda de dicionário sozinho: usa o que a
`LABIIALEX_DICT` ou a `--dictionaries` apontam. A escolha do dicionário padrão
é uma decisão pendente do Dr. Wilson. Até ela sair, quem precisar do dicionário
do labiia_lex 1.20.1 o usa pela troca descrita abaixo.

### Como trocar

Aponte `LABIIALEX_DICT` para a pasta `dictionaries` do pacote labiia_lex 1.20.1
(a que tem o `key.cfg` e o `lexique_pt.txt`) e refaça a preparação:

```
export LABIIALEX_DICT=/caminho/para/labiia_lex-1.20.1/dictionaries
$PY run_prepare.py --corpus meu_corpus --out output/MEU_NOVO
```

Alternativa por comando: `--dictionaries /caminho/para/labiia_lex-1.20.1/dictionaries`.
As etapas que recarregam o dicionário avisam quando o hash do `lexique`
difere do registrado na preparação (ver "Aviso quando o dicionário muda"). Confira em
`manifesto_prepare.json`, campo `dicionario.lexique`, qual dicionário a rodada
usou. Esse campo traz o hash normalizado e a origem, e é o que se cita no
método de um artigo.

## Conferir o ambiente antes de analisar

Rode o diagnóstico antes da primeira análise e sempre que trocar de máquina ou
de ambiente. Ele só lê: não grava arquivo, não sai para a rede e não importa os
pacotes que confere.

```
$PY run_doctor.py --corpus meu_corpus --out output/MEU
```

Cada linha traz o nível (FALHA, AVISO, NÃO VERIFICADO ou OK), a evidência e as
etapas do `run_all.py` que ela alcança. O resumo por etapa fica no fim, e o
comando termina com código 1 quando há FALHA. O corpus é conferido só pela
contagem de arquivos por formato, sem abrir o conteúdo. Sem `--corpus`, os
leitores opcionais (.pdf, .odt, .xlsx) ficam como NÃO VERIFICADO. Sem `--out`, a
pasta de saída não é conferida. A saída não pode ser a pasta do corpus
(FALHA). Só o `metadata.csv` é lido como metadado. Um `metadata.xlsx` dá AVISO.

Os arquivos de configuração do estudo entram com `--stopwords`, `--synonyms` e
`--expressions`, como na preparação. O diagnóstico confere neles o que confere
no `config_med`: arquivo ausente, RTF e bytes fora do UTF-8 dão FALHA, e o
arquivo de sinônimos ganha um AVISO por ciclo. O `run_all.py` repassa esses
arquivos à checagem.

```
$PY run_doctor.py --corpus meu_corpus --stopwords minhas_stopwords.txt
```

Com `--paridade`, o diagnóstico também refaz as saídas do `ca` e do
`textometry` com o R deste computador e compara com as gravadas em
`tests/fixtures/synth`. É a única opção que grava arquivo, numa pasta
temporária apagada no fim. Paridade divergente ou erro do R terminam com
código 1.

```
$PY run_doctor.py --paridade
```

O `run_all.py` faz as duas conferências sozinho antes de cada estudo (ver
"Atalho: pipeline completo num comando").

## Preparação do corpus

> Aviso de anonimização: antes de qualquer análise, o texto do corpus e os
> nomes dos arquivos precisam estar anonimizados. O nome de cada arquivo entra
> no `manifesto.json` e nos manifestos das etapas, e o texto aparece no KWIC,
> na árvore de palavras, no corpus colorido e nas auditorias. Renomeie os
> arquivos para códigos que não identifiquem ninguém (`E01`, `E02`, ...), ou
> use a opção `--pseudonimizar` (ver "Pseudonimização dos nomes de arquivo",
> abaixo), e substitua os nomes próprios do texto pelos marcadores `anon...`
> (ver o passo 0 do `ROTEIRO.md`). Guarde a chave entre código e nome real fora
> da pasta do corpus e fora do Git. A opção `--pseudonimizar` troca só os nomes
> de arquivo nas saídas. Ela não muda o texto, então os nomes próprios dentro
> das entrevistas continuam aparecendo se não forem trocados antes.

Coloque seus documentos numa pasta. Formatos aceitos:
**.txt, .md, .pdf, .docx, .odt** (um arquivo = um documento), **.csv, .xlsx, .tsv**
(uma linha = um documento; a coluna de texto é detectada ou indicada por
`--text-column`, e as demais colunas viram variáveis) e **.zip** (extraído).

O `.xls`, formato antigo do Excel, não é lido. Abra e salve como `.xlsx`. No
`.csv`, o separador é ponto e vírgula, tabulação ou vírgula, achado no
cabeçalho. Texto com o mesmo caractere do separador precisa estar entre aspas.
No `.xlsx`, só a primeira aba é lida, e a preparação avisa quando outra aba tem
conteúdo. Subpastas não são lidas.

A coluna de texto escolhida sozinha é a que tem nome de texto (como `texto` ou
`resposta`) ou, sem nenhuma, a de maior comprimento médio. Quando há mais de uma
candidata, a preparação avisa a posição da coluna, e o nome fica no
`prepared.json`, em `text_columns_detected`. Se for outra, use `--text-column`.

Para arquivos de documento único, um `metadata.csv` opcional na mesma pasta
atribui variáveis pelo nome do arquivo:

```
file,grupo,papel
G1_mae01.txt,G1,mae
```

O nome na coluna `file` casa sem diferenciar maiúscula de minúscula e pode vir
sem a extensão, quando só um documento serve. A extensão trocada (`.docx` por
`.txt`) não casa. A preparação avisa quantas linhas ficaram sem arquivo e
quantos documentos ficaram sem linha, e para quando duas linhas do mesmo arquivo
têm valores diferentes. As colunas `n_tokens`, `n_active`, `uce_id`, `uci_id`,
`classe_py` e `classe_r` são nomes do pipeline e não podem ser variável do
estudo.

O nome do arquivo sem a extensão identifica o documento e começa o id de cada
UCE. Dois arquivos com o mesmo nome base (`g1.txt` e `g1.md`, ou um no topo e
outro dentro do .zip) e nome com `;` ou quebra de linha param a preparação com
a lista dos arquivos a renomear. Na planilha, vale o mesmo para a coluna de id.

Ficam fora da leitura, no topo da pasta e dentro do .zip, os arquivos
`metadata*` e os que o sistema cria. São os ocultos, como os `._nome` que o
macOS grava em pendrive e a pasta `__MACOSX` do .zip, e a trava `~$nome.docx`
que o Word mantém enquanto o documento está aberto. Um arquivo que o leitor
não abre, como um .docx corrompido, para a preparação com o nome dele.

Os .txt e .md, o `metadata.csv` e as planilhas .csv e .tsv podem estar em
UTF-8, em cp1252 (Excel no Windows) ou em UTF-16 e UTF-32 com BOM ("Texto
Unicode" do Excel). Arquivo com bytes nulos e sem BOM para a preparação, e
basta salvá-lo de novo em UTF-8. O Mac Roman é lido como cp1252 e troca os
acentos, então salve esses arquivos em UTF-8. No .docx, o texto das tabelas
entra na ordem do documento (ver "Limitações conhecidas").

O repositório traz o corpus sintético `corpus_synth` (três classes plantadas) para
teste. A preparação também exporta o corpus limpo em `corpus_iramuteq.txt`, no
formato de texto do IRaMuTeQ (linhas `**** *variavel_modalidade`).

### Pseudonimização dos nomes de arquivo

A opção `--pseudonimizar`, no `run_prepare.py` e no `run_all.py`, troca o nome
de cada arquivo do corpus por um código em todas as saídas (RN-45). Ela vem
desligada. Sem ela, nada muda.

```
$PY run_all.py --corpus ~/estudo/corpus --out ~/estudo/saida \
    --pseudonimizar --chave ~/estudo/chave/chave_codigos.csv
```

Os códigos seguem estas regras:

- Cada documento lido (texto, PDF, Word, planilha e .zip) recebe `E01`, `E02`...
  pela ordem natural do nome, em que os números contam como número
  (`entrevista2` vem antes de `entrevista10`). Os demais arquivos da pasta
  (`metadata.csv` e formatos que o pipeline não lê) recebem `O01`, `O02`...
  Com 100 documentos ou mais, o número ganha um dígito (`E001`).
- Documento de dentro de um .zip vira `<código do zip>_01`, `_02`..., pela
  ordem natural do caminho dentro do .zip.
- Cada linha de planilha vira `<código>_lin0001`, `_lin0002`..., pelo número da
  linha. O valor da coluna `id`, `file`, `doc_id` ou `documento`, quando existe,
  vai só para a chave. Se a planilha tem mais de uma dessas colunas, só a
  primeira, da esquerda para a direita, sai das saídas. As outras continuam
  como variável, com o valor escrito (o nome do áudio na coluna `file`, por
  exemplo, aparece nas saídas).
- A ordem de leitura do corpus não muda, só a numeração.

O `metadata.csv` continua casando pelo nome real do arquivo, e as variáveis
dele e as colunas da planilha ficam como você as escreveu. A variável `source`,
criada quando não há variável, passa a trazer o código. Nas opções que recebem
um documento ou um grupo (`--ordem` da saturação, `--variavel` e `--valor` do
keyness, por exemplo), use o código.

`--chave CAMINHO` é obrigatória com a opção. É o arquivo da tabela que liga
cada código ao nome real, e ele é dado sensível. O pipeline para com "ERRO" e
código 2, antes de criar a pasta de saída, quando o caminho é uma pasta ou fica
dentro da pasta de saída, da pasta do corpus ou de um repositório Git. A
comparação das pastas é feita pelo sistema de arquivos, então `Corpus` e
`corpus` contam como a mesma pasta no macOS. Se já
existe uma chave com outro conteúdo no mesmo caminho, de outro estudo, por
exemplo, a preparação para sem sobrescrevê-la. A chave é um CSV em UTF-8, com
`;`, que começa por uma linha de aviso e tem as colunas `codigo`, `arquivo` e
`id_original`. O console mostra um `>>> AVISO` de dado sensível sem o caminho
da chave, porque o `run_all.py` grava o console da preparação em `logs/`,
dentro da saída. Quando a chave de outro estudo para a preparação, nenhum
resultado da análise é gravado.

O `prepared.json` registra `"pseudonimizar": true`, e as etapas que releem o
corpus (KWIC, sentimento, emoções, complementares, LDA, similitude e janela
deslizante) refazem a mesma troca sem ler a chave. Os manifestos listam o
corpus pelo código, com tamanho e SHA-256, e nunca o caminho da chave.

Os códigos seguem a ordem dos nomes. Por isso, se o corpus ganha ou perde um
arquivo depois da preparação, os códigos dos seguintes mudam, e a chave e a
matriz da preparação deixam de valer para o corpus relido. Nesse caso a etapa
que relê o corpus para com "ERRO" e código 2, antes de gravar resultado, e pede
para refazer a preparação com uma chave nova. Arquivo só editado mantém o
código do arquivo e gera apenas o aviso de corpus mudado, que cita o código.
Mas, dentro de um .zip, membro novo ou removido desloca os códigos dos membros
(`_01`, `_02`...), e numa planilha linha inserida ou removida desloca os
códigos das linhas (`_lin0001`...). Nesses casos a etapa não para, porque o
arquivo de topo só aparece como alterado, e a chave deixa de valer para esses
códigos internos. Refaça a preparação. A troca de um
arquivo por outro na mesma posição da ordem não muda nenhum código e não é
distinguível de uma edição, então só gera o aviso. Refaça a preparação sempre
que esse aviso aparecer numa rodada pseudonimizada.

Três cuidados continuam com você:

- O texto não muda. Nomes próprios dentro das entrevistas precisam dos
  marcadores `anon...` antes da análise.
- Os erros de leitura de arquivo e de id repetido citam o nome real no
  terminal, para você achar o arquivo. No `run_all.py`, o terminal da etapa vai
  para `logs/`, então a pasta `logs/` de uma rodada que falhou pode trazer esse
  nome. Apague-a antes de compartilhar a saída.
- O caminho da pasta do corpus entra no `prepared.json` e nos logs. Não dê à
  pasta um nome que identifique alguém.

No caderno passo a passo, `AQS_NB_PSEUDONIMIZAR=1` e `AQS_NB_CHAVE` fazem o
mesmo.

## Fluxo (5 etapas)

A partir da raiz do repositório:

```bash
# Parte 1. Preparação (tokenização IRaMuTeQ, UCI/UCE, matriz UCE x formas)
$PY run_prepare.py --corpus corpus_synth --out output/MEU --uce-size 40 --min-freq 3

# Parte 2. CHD de Reinert (classes lexicais), cruzamento Python x CHD.R canônico
$PY run_chd.py --prepared output/MEU --n-classes 4

# Parte 2 com a seleção de classes do modo padrão do IRaMuTeQ (ver abaixo)
$PY run_chd.py --prepared output/MEU --selecao iramuteq

# Parte 3. AFC + especificidades (Python x ca / textometry)
$PY run_afc_spec.py --prepared output/MEU --variables tema

# Parte 4. Similitude (rede de coocorrência), cruzamento Python x igraph
$PY run_simi.py --prepared output/MEU --index cooccurrence --top 80

# Parte 5. LDA, concordâncias e sentimento
$PY run_lda.py --prepared output/MEU --k 4 --level uce
$PY run_kwic.py --prepared output/MEU --query alimentação
$PY run_kwic.py --prepared output/MEU --query "alimenta.*" --mode regex
$PY run_sentiment.py --prepared output/MEU --level uci

# Parte 8. Emoções NRC (8 categorias e valência, léxico NRC do syuzhet)
$PY run_emotions.py --prepared output/MEU --variables tema

# Parte 4 com layout Gephi + GEXF (abre no Gephi com a disposição do PNG)
$PY run_simi.py --prepared output/MEU --layout fa2   # gera simi_graph.gexf

# Parte 4 com grafo completo, limiar e edge betweenness (ver "Opções de
# seleção da similitude (Parte 4)")
$PY run_simi.py --prepared output/MEU --grafo completo --seuil 2 \
    --comunidades edge_betweenness

# Parte 4 com a rede de uma palavra (ver "Rede de uma palavra (Parte 4)")
$PY run_simi.py --prepared output/MEU --top 80 --palavra comida

# Parte 4 com coocorrência por janela de 3 posições (ver "Janela,
# centralidades e exportação da similitude (Parte 4)")
$PY run_simi.py --prepared output/MEU --top 80 --janela 3

# Parte 9. Complementares
$PY run_extras.py --prepared output/MEU --what wordcloud
$PY run_extras.py --prepared output/MEU --what wordcloud --cores classes   # depois da CHD
$PY run_extras.py --prepared output/MEU --what ngrams --n 2   # e --n 3
$PY run_extras.py --prepared output/MEU --what wordtree --query criança
$PY run_extras.py --prepared output/MEU --what heatmap
$PY run_extras.py --prepared output/MEU --what yake --n 3

# Parte 9 fora do run_all: rede de bigramas com G2 (ver "Rede de n-gramas
# (Parte 9)")
$PY run_extras.py --prepared output/MEU --what ngram_net --n 2 --indice g2 \
    --top 30 --min-freq 2

# Parte 9 fora do run_all: corpus colorido por classe, com o texto do corpus
# (ver "Corpus colorido por classe (Parte 9)")
$PY run_extras.py --prepared output/MEU --what corpus_colorido

# Parte 9 fora do run_all: associações de palavra-chave por G2 (ver
# "Associações de palavra-chave por G2 (Parte 9)")
$PY run_extras.py --prepared output/MEU --what associacoes \
    --query criança,alimentação --top 30 --min-freq 2

# Parte 9 fora do run_all: candidatos a expressão multipalavra, para revisar
# antes do --expressions (ver "Candidatos a expressão multipalavra (Parte 9)")
$PY run_extras.py --prepared output/MEU --what expressoes --top 30 --min-freq 2

# Parte 9 fora do run_all: resumo extrativo por classe, com frases do corpus
# (ver "Resumo extrativo por classe (Parte 9)")
$PY run_extras.py --prepared output/MEU --what resumo --frases 3

# Parte 9 fora do run_all: conceitos com dicionário manual (ver "Conceitos
# com dicionário manual (Parte 9)")
$PY run_extras.py --prepared output/MEU --what conceitos \
    --conceitos conceitos.csv --janela 10

# Parte 9 fora do run_all: keyness de um alvo (classe da CHD ou valor de uma
# variável) contra o resto (ver "Keyness de dois grupos (Parte 9)")
$PY run_extras.py --prepared output/MEU --what keyness --classe 2

# Parte 9 fora do run_all: PPMI dos pares de formas sobre a presença na UCE
# (ver "PPMI dos pares de formas (Parte 9)")
$PY run_extras.py --prepared output/MEU --what ppmi

# Parte 9 fora do run_all: mapa entre os tópicos da LDA, com frases
# representativas quando a LDA é por UCE (ver "Mapa entre tópicos da LDA
# (Parte 9)")
$PY run_extras.py --prepared output/MEU --what mapa_topicos --frases 3

# Parte 9 fora do run_all: mapa temático (diagrama estratégico) das formas
# pela coocorrência na UCE (ver "Mapa temático (Parte 9)")
$PY run_extras.py --prepared output/MEU --what mapa_tematico

# Parte 9 fora do run_all: uma nuvem de palavras por classe da CHD, só com
# as formas de sinal + do perfil (ver "Nuvem por classe (Parte 9)")
$PY run_extras.py --prepared output/MEU --what nuvem_classes

# Parte 9 fora do run_all: árvore de palavras da esquerda e da direita da
# mesma consulta, com o CSV das arestas e trechos do corpus (ver "Árvore de
# palavras dos dois lados (Parte 9)")
$PY run_extras.py --prepared output/MEU --what wordtree --query criança \
    --direction both --depth 2

# Parte 9 fora do run_all e em ambiente separado: tópicos por embeddings das
# UCEs, com o modelo baixado antes (ver "Tópicos por embeddings (Parte 9)")
./.venv-embeddings/bin/python run_embeddings.py --prepared output/MEU --k 4

# Parte 9 fora do run_all: frequência de termos numa janela que anda pelos
# lemas ativos, por UCI (ver "Janela deslizante de termos (Parte 9)")
$PY run_janela.py --prepared output/MEU --termos comida,enjoo \
    --tamanho 50 --passo 10

# Parte 9 fora do run_all: explorador da rede, das classes e dos tópicos num
# HTML que abre sem internet (ver "Explorador interativo em HTML (Parte 9)")
$PY run_explorador.py --prepared output/MEU
```

O `simi_graph.gexf` traz em cada nó a posição do layout do `simi_graph.png`
(`--layout fa2` ou `spring`), na área que o Gephi usa (de -500 a 500, com duas
casas), e o Gephi abre a rede com a disposição do PNG. Como o PNG, o GEXF é
figura: sai igual entre rodadas na mesma máquina, mas não há garantia de igualdade
byte a byte em outra máquina ou com outra versão do numpy. Para comparar estudos
entre máquinas, use os CSV e o `simi_comparison.json`.

O layout `fa2` usa a velocidade adaptativa do ForceAtlas2 do Gephi e roda até o
desenho parar, com teto de 50.000 iterações. Nas versões anteriores o passo era
fixo, o desenho nunca parava e uma diferença de 1e-15 na posição inicial
rearranjava a figura inteira. Por isso o `simi_graph.png` sai diferente do gerado
por essas versões, com os mesmos dados. No corpus sintético, a mesma diferença
agora só gira o desenho todo em 0,0015 grau, sem efeito visível no PNG, mas o giro
ainda muda a segunda casa de parte das coordenadas do GEXF. O
`simi_comparison.json` registra as iterações (`layout_iterations`) e se o layout
convergiu (`layout_converged`). Nos testes, com até 100 formas, o layout convergiu
em até 4 s. Com 150 formas, levou até 20 s e, numa de cinco árvores, parou no teto
sem convergir. Quando isso acontece, o console e o `simi_comparison.json`
(`layout_warning`) avisam.

A gravidade do layout `fa2` tem a forma da gravidade forte do ForceAtlas2: a
força sobre cada nó é proporcional à distância dele ao centro (`gravity * massa *
posição`, com massa = grau + 1 e `gravity = 1,0`), e não constante como na
gravidade comum do Gephi. O código
não muda esse comportamento, só o descreve.

## Opções de qualidade (melhorias de pré-processamento e robustez)

Na preparação (`run_prepare.py`):
- `--stopwords arq.txt` lista própria de palavras a ignorar (uma por linha)
- `--synonyms arq.csv` unificar variantes (`variante,canonico`; ex.: medicamento→remédio).
  As formas de um ciclo (medicamento→remédio→medicamento) ficam separadas, e o
  `run_doctor.py` avisa quando o `config_med/synonyms.csv` ou o arquivo de
  `--synonyms` tem um.
- `--expressions arq.txt` preservar expressões multipalavra (ex.: `dor abdominal`)
- A preparação diz quantos itens leu de cada lista e quantas linhas ficaram de
  fora. Nos sinônimos, use o mesmo separador em todas as linhas, inclusive no
  cabeçalho. Linha que começa com `#` é comentário. A variante tem uma palavra
  só. Para uma frase, ponha a frase em `--expressions` e, nos sinônimos, a forma
  com sublinhado (`dor_de_barriga`). Stopword ou variante com espaço, vírgula,
  hífen ou número não tem efeito, e a preparação avisa quantas são. Não ponha as
  listas direto na pasta do corpus.
- `--no-adverbs` tratar advérbios como suplementares
- `--unknown-supplementary` ignorar formas fora do léxico
- `--min-token-len N` tamanho mínimo de token
- Arquivo de stopwords, sinônimos ou expressões ausente, em RTF (o formato que
  o TextEdit grava) ou com bytes fora do UTF-8 para a preparação com "ERRO: ..."
  no stderr e código 2. Crie esses arquivos no VS Code ou no `nano`.
- `--text-column` escolhe a coluna de texto das planilhas. A coluna fica no
  `prepared.json`, e KWIC, sentimento, LDA, emoções e complementares releem a
  planilha por ela.
- O filtro de turnos vem ligado e tira as falas de moderador, mediador,
  palestrante, entrevistador, facilitador, pesquisador, coordenador e
  apresentador. `--drop-speakers` troca a lista (nomes separados por vírgula,
  que casam com o começo do rótulo sem diferenciar caixa) e
  `--keep-all-speakers` desliga o filtro. O rótulo pode estar na linha da fala
  ("Moderador: ...") ou sozinho, com a fala na linha seguinte. O programa só
  tira a fala quando o rótulo é claro. Na dúvida, a fala fica e a preparação
  avisa quantas linhas conferir. A tabela dos formatos aceitos, com um exemplo
  de cada, está no `ROTEIRO.md`, passo 1. O filtro não se aplica a planilha.
- Rótulo que não está na lista não sai sozinho. Numa entrevista com `E:` e
  `P1:`, ou com `Enfermeira:` e `P1:`, as perguntas ficam na análise. Quando um
  documento tem rótulo repetido e nenhum turno saiu, a preparação avisa, com os
  quatro rótulos mais frequentes e quantas vezes cada um aparece. O rótulo que
  pode ser nome de pessoa entra só na contagem. Para tirar as perguntas, use
  `--drop-speakers E` (na interface, "Falantes a retirar"). A opção troca a lista
  padrão. Uma letra só tira essa letra, com ou sem número (`E:`, `E1:`), e não
  toca em `Esposa:` nem em "E eu respondi:". Com mais letras, sai todo rótulo que
  começa com o texto dado: `Enf` tira `Enfermeira:` e `Enfermeiro:`.
- O texto de tudo o que o filtro tirou fica no `turnos_retirados.csv`, na pasta
  de saída, com o documento, o rótulo e a fala. Leia esse arquivo antes de
  seguir. Ele tem texto do corpus, e o cuidado é o mesmo das transcrições. A
  preparação diz quantos turnos saíram, a parte das palavras que saiu com eles
  e quantos têm mais de um parágrafo. Ela avisa quando um documento perde mais
  da metade das palavras.
- Limpeza da transcrição: depois do filtro de turnos, a preparação tira dos
  documentos de texto três coisas, sem opção para desligar. São os trechos entre
  parênteses ou colchetes de até 60 caracteres na mesma linha, as marcas
  "inaudível", "incompreensível" e "ininteligível", e as palavras participante,
  moderador, palestrante, entrevistador e mediador, com ou sem número, em
  qualquer ponto do texto. Isso inclui fala: em "o remédio (ficou na casa da
  avó) acabou", o trecho entre parênteses sai. O bloco `limpeza` do
  `auditoria_preparo.json` traz quantos trechos, palavras, marcas e rótulos
  saíram. Se o número de palavras entre parênteses for alto, troque os
  parênteses por vírgulas no texto de origem.
- Segmenta cada documento em UCEs como o IRaMuTeQ (ver "Segmentação em UCEs
  (Parte 1)").
- Imprime um **diagnóstico** (nº de UCEs, % de formas ativas, hapax, % retido,
  mediana de formas retidas por UCE) com sugestões de parâmetros, e salva
  `prepared_diagnostics.json` e `uce_sizes.png`.
- Grava a auditoria da preparação em `auditoria_preparo.json`: quantos tokens
  ficaram fora da matriz e por quê, sinônimos aplicados e expressões fundidas
  (ver "Auditoria da preparação (Parte 1)").
- Grava a matriz binária UCE x formas ativas (`dtm.csv`), que a CHD, o R e as
  demais etapas leem, e as ocorrências de cada forma em cada UCE
  (`dtm_contagens.csv`), com as mesmas linhas e colunas, que a distância de
  Labbé soma. O `prepared.json` lista os dois no `outputs`.
- Exporta os textos das UCEs (`uce_texts.csv`) para os segmentos típicos.

Na CHD (`run_chd.py`):
- `--selecao iramuteq` troca as K classes de `--n-classes` pela seleção de
  classes do modo padrão do IRaMuTeQ, com `--nbcl-p1` e `--mincl` (ver
  "Seleção de classes da CHD (Parte 2)").
- Fase de **realocação** ligada por padrão (mais fiel ao IRaMuTeQ); `--no-relocate` desliga.
- `--stability` estima a estabilidade das classes por subamostragem. A UCE na
  classe 0 fica fora dos pares comparados, na referência e na subamostra em que
  saiu da classificação.
- Grava `rotulos_classes.csv`, com um rótulo sugerido para cada classe pelas
  formas de maior qui-quadrado (ver "Rótulo sugerido das classes (Parte 2)").
- Grava `perfil_oficial.csv`, com o perfil e o antiperfil de cada classe como o
  IRaMuTeQ 0.8a7 os calcula, com corte 2 (ver "Perfil oficial das classes
  (Parte 2)").
- Grava `divisoes.csv`, com as divisões da árvore na ordem em que aconteceram
  (`ordem;qui2;lado_a;lado_b;n_a;n_b`). Com `--stability`, grava também o
  `estabilidade_pares.csv` (`classe_a;classe_b;proporcao`), com a
  proporção de vezes em que trechos de cada par de classes caíram juntos. Na
  seleção do IRaMuTeQ, `n_a` e `n_b` contam também os trechos que depois saíram
  das classes.
- Gera `typical_segments.csv` (trechos reais mais representativos de cada classe) e
  **avisos** (classes pequenas, qui-quadrado com célula esperada <5, classe que não
  pôde ser dividida, UCEs que saíram da classificação).
- A CHD segue o `CHD.R` do IRaMuTeQ: corte livre, sem tamanho mínimo de classe.
  `--min-class-size N` só define o aviso de classe pequena (menos de 2N UCEs).
  A UCE que fica sem forma no subconjunto sai da classificação e recebe a classe 0
  em `chd_classes.csv`. Quando o melhor corte isolaria uma única UCE, caso em que o
  `CHD.R` quebra, a classe não é dividida e o console avisa.
- O qui-quadrado de inércia de cada corte soma os termos com `math.fsum`. Dois
  cortes empatados recebem o mesmo valor, como no `sum()` do R, e fica o
  primeiro, como no `find.max` do `CHD.R`.
- A mesma configuração de pré-processamento da preparação é reusada em KWIC,
  sentimento, LDA e extras (consistência garantida).

No KWIC (`run_kwic.py`), o CSV se chama `kwic_<consulta>_<modo>.csv`, com a
consulta em NFC e o modo `lemma` ou `exact`, e os dois modos da mesma consulta
gravam arquivos separados. A árvore de palavras grava
`wordtree_<consulta>_<direção>.txt`, também com a consulta em NFC, a figura de
mesmo nome e, com os dois lados (o padrão), o `wordtree_<consulta>_both.csv`. A variável do
corpus com o nome de uma coluna do KWIC (`uci_id`, `esquerda`, `palavra` ou
`direita`) entra no CSV como `var_<nome>`.

KWIC e árvore de palavras aplicam as expressões do estudo (as do `--expressions`
e as do dicionário) ao texto e à consulta, como a matriz (RN-15). A consulta
"plano de saúde" ou "plano_de_saúde" acha a expressão `plano_de_saúde`, e
"plano" deixa de contar as ocorrências de dentro dela. A expressão é um token só
no contexto, na posição e nos ramos da árvore. Vírgula, ponto, interrogação,
exclamação, dois-pontos, ponto e vírgula e número interrompem a expressão, como
na segmentação. A consulta de várias palavras, como "sala de aula", acha a frase
no texto mesmo sem estar no `--expressions`, e no modo `lemma` acha também as
flexões. A frase não atravessa pontuação nem número. O modo `regex` e a árvore
de palavras não acham frase.

Consulta vazia para com `ERRO:` e código 2. O nome de arquivo que passaria de
120 bytes é cortado, com `_` e seis letras do hash do nome inteiro. O mesmo
corte vale para os arquivos das outras etapas. Sem ocorrência, o CSV sai só com
o cabeçalho e um `>>> AVISO`, que diz para conferir o acento quando o corpus tem
palavra que só difere nele.

Com `--sem-trechos`, o terminal mostra só as contagens e o caminho do CSV. O
`run_all.py` usa essa opção, e o log do KWIC não traz fala. Os
`logs/kwic_*.log` de rodada feita por versão anterior trazem os trechos, com o
identificador do documento. Apague esses logs antes de compartilhar uma pasta de
saída antiga. O `kwic/kwic_*.csv` e o `report.html` continuam com os trechos.

O `--mode regex` do KWIC trata o `--query` como uma expressão regular do
módulo `re` do Python (RN-37). A expressão passa pela mesma normalização do
texto (NFKC, que já sai em NFC) e perde os espaços das pontas, mas não passa
para minúsculas: a caixa fica com o `re.IGNORECASE`, e `SAÚDE` acha `saúde`.
A expressão casa com a forma inteira do token, por `fullmatch`, e não com um
pedaço dela. `saud` não acha `saúde`, `saúd.*` acha, e `^` e `$` são
redundantes. A forma é a mesma que o modo `exact` compara, com as expressões
do estudo já fundidas: `plano.*` acha `plano_de_saúde`, e casar um trecho que
atravessa tokens não é possível. O ponto casa letra acentuada, e a classe
`sa[uú]de` acha as duas grafias. Como o texto, a expressão passa pela NFKC:
sinais de largura total e ligaduras viram o caractere comum (`sa．de` vira
`sa.de`, e o ponto passa a ser curinga, e `ﬁlho` vira `filho`). Expressão
inválida para o `re` (inclusive repetição grande demais, como
`a{99999999999}`, e parênteses aninhados demais), com caractere fora do
UTF-8 ou que casa com a cadeia vazia (a vazia, `.*`, `a*`, `saúde|`) para
com "ERRO: ..." e código 2, antes de ler a pasta preparada. Para casar
qualquer forma, use `.+`.

O CSV do modo regex se chama `kwic_<stem>_regex_<hash>.csv`. O `<stem>` é a
expressão com cada sequência fora de letra, dígito e sublinhado trocada por
`_`, cortada em 40 caracteres, e o `<hash>` são os 8 primeiros hexadecimais
do SHA-256 da expressão normalizada. Assim, `sa.de` e `sa-de` gravam arquivos
separados, e a expressão digitada em NFD dá o mesmo nome que em NFC. As
colunas são as dos outros modos. O terminal mostra só a expressão, as
contagens, as formas casadas com a contagem de cada uma (até `--max`) e o
caminho, sem nenhuma linha de contexto, com `>>> AVISO` de que o CSV traz
texto do corpus e de que as formas podem trazer nome próprio. O CSV é dado
de pesquisa sob a LGPD: fica fora do Git e só sai do computador com o corpus
anonimizado. O `report.html` lista o CSV com a expressão do manifesto no
título. O `run_all.py` segue no modo `lemma` e não roda o modo regex.

Uma expressão com quantificador dentro de quantificador, como `(a+)+b` ou
`(.*)*x`, pode levar muito tempo numa forma longa, porque o módulo `re` não
tem limite de tempo. O KWIC casa cada forma distinta uma vez, e o custo fica
preso ao vocabulário do corpus e não ao número de ocorrências. Se o comando
demorar, interrompa com Ctrl+C e simplifique a expressão.

No sentimento (`run_sentiment.py`), o `--lexicon` é um CSV com as colunas
`forma` e `polaridade`. O separador (tab, ponto e vírgula ou vírgula) sai da
primeira linha. A polaridade é `pos`, `neg` ou `neu`. A entrada do usuário
substitui a da semente: `pos` e `neg` põem o termo só no conjunto indicado, e
`neu` o tira dos dois. Com o mesmo termo (ou o mesmo lema) em mais de uma linha,
vale a última. A expressão do estudo pode ser escrita com espaço ou com
sublinhado ("mal estar" ou `mal_estar`). Um `>>> AVISO` diz quantas entradas do
arquivo não ocorrem no corpus. Outra polaridade para com "ERRO: ..." e o número
da linha. A negação inverte os 3 tokens seguintes e para no fim da frase e na
vírgula, no ponto e vírgula e nos dois-pontos: "Não, foi bom." conta como
positivo. Cada frase passa pelas expressões do estudo, e a expressão conta como
uma forma só, também na janela da negação (RN-14). A frase do sentimento também
termina na quebra de linha, então uma expressão partida por quebra de linha casa
na matriz e no KWIC e não no sentimento. Uma expressão do usuário que começa
pela negação ("sem dor") é uma forma só e deixa de negar.

O sentimento grava em `sentiment/`, para o nível rodado (`uci` ou `uce`):

| Arquivo | Conteúdo |
|---|---|
| `sentiment_<nivel>.csv` | Uma linha por documento (ou UCE): `doc_id`, `uci_id` no nível `uce`, as variáveis, `score`, `n_pos`, `n_neg` e `rotulo` (positivo, neutro ou negativo). |
| `sentiment_<nivel>_geral.csv` e `.png` | Proporção de positivo, neutro e negativo no corpus: `rotulo`, `n` e `proporcao` (n sobre o total), nessa ordem de classes, com zero na classe ausente. |
| `sentiment_<nivel>_por_<trecho>.csv` e `.png` | A mesma proporção por valor da variável, em barras empilhadas, com o n de cada valor no rótulo. Colunas fixas `variavel` (o nome original), `valor`, `rotulo`, `n` e `proporcao`, que soma 1 em cada valor. |

O `<trecho>` é o nome da variável em NFC com cada caractere fora de
`[A-Za-z0-9_-]` trocado por `_` ("faixa/etária" vira `faixa_et_ria`). Quando
duas variáveis dão o mesmo trecho, sem diferenciar maiúscula e minúscula (o
sistema de arquivos do macOS não diferencia, então `Sexo` e `sexo` colidem), a
seguinte na ordem do corpus recebe `_2`, `_3` e assim por diante, e o CSV guarda o nome original na coluna `variavel`.
Os CSV de apoio trazem só o que alimenta o gráfico (rótulo da classe, nome e
valor da variável, contagem e proporção), com `;`, UTF-8 e LF, e nenhum texto
do corpus. Os valores passam a NFC e saem em ordem de ponto de código: "10"
vem antes de "2", e maiúscula e letra acentuada vêm depois da minúscula sem
acento ("ação" antes de "Água"). O documento sem a variável conta como "(sem
valor)", no fim. A nota de cada figura traz a ressalva "contagem por léxico,
não validada clinicamente". Ficam sem gráfico e sem CSV, com `>>> AVISO` no
terminal que não cita valor: a variável `source` que o import cria com o nome
de cada documento quando ele não está no `metadata.csv`, a variável `uci_id`
no nível `uci` (onde o quadro não tem essa coluna), a variável de um valor só
e a variável em que cada valor tem um documento só, como um código de
participante (o documento sem valor não entra nessa conta). Sem nenhuma
variável que sobre, sai só o gráfico geral. O score médio por variável no
terminal segue a mesma escolha: só a variável que ganha gráfico ganha o bloco
de médias, e o identificador fica sem médias, com um `>>> AVISO` que não cita
valor.

Uma variável com o nome de uma coluna do quadro do nível (`doc_id`, `score`,
`n_pos`, `n_neg` e `rotulo` nos dois níveis, e `uci_id` no nível `uce`) seria
sobrescrita pelo valor calculado. Nesse caso a etapa para antes de gravar
qualquer arquivo, com `ERRO:` e código 2, e cita só o nome da coluna. O nome
conferido é o que o import grava: no `metadata.csv`, o cabeçalho sem os
espaços das pontas; na planilha do corpus, o nome da coluna como está, sem
contar a coluna de texto e a de identificador (a primeira entre `id`, `file`,
`doc_id` e `documento`, sem diferenciar caixa). A caixa conta: `Score` não colide.
Renomeie a coluna no `metadata.csv` ou na planilha e rode de novo.

Na LDA (`run_lda.py`): `--stability` mede a reprodutibilidade dos tópicos entre sementes.
Os tópicos do Python e do R, e os de cada semente nova e os da referência, são
pareados um a um pelo algoritmo húngaro (`scipy.optimize.linear_sum_assignment`,
maximizando a soma dos Jaccard das N palavras de cada tópico), e o valor gravado
é a média dos pares. Dois tópicos não casam com o mesmo parceiro. Com número de
tópicos diferente entre os lados, o tópico sem par conta 0. As chaves do
`lda_comparison.json` seguem as mesmas (`mean_topic_top_terms_jaccard` e
`topic_stability_jaccard`), e os valores ficam iguais ou menores que os da
versão anterior, que tomava o maior Jaccard de cada tópico (RN-16).

O `run_lda.py` grava também o phi e o theta completos do sklearn, que o mapa
entre tópicos lê: `lda/lda_phi.csv` (`topico;forma;peso`, o `components_` com
cada linha dividida pela soma, tópicos de 1 a K e formas na ordem do
`forms.csv`) e `lda/lda_theta.csv` (`doc_id;topico;peso`, documentos na ordem
do `lda_doc_topics.csv`). O peso sai com o `repr` do float, porque seis casas
não bastam para o mapa, e a releitura dá a mesma matriz bit a bit. Os dois
trazem só números, formas da matriz e identificadores, e os arquivos que já
existiam não mudam (RN-35).

A saída do R da rodada anterior (`lda_topics_r.csv`, `lda_ktuning.csv` e
`lda_ktuning.png`) é apagada antes de chamar o R. Se o R falha ou não grava a
saída, o console avisa com `>>>` e a comparação com o R e o `--ktuning` ficam
de fora da rodada.

O console também avisa em três casos: o `--n-terms` cobre o vocabulário inteiro
(a sobreposição vale 1 por construção), o `--k` é maior ou igual ao número de
documentos, ou o K sugerido pelo `--ktuning` está na borda da faixa testada. No
`corpus_synth` por documento (`--level uci`), o K sugerido é 10, o teto da faixa
padrão. O aviso traz o comando do `run_lda.py` que alarga a faixa, porque o
`run_all.py` não tem o `--k-max`. O `--k` e o `--n-terms` começam em 2.

No YAKE do `run_extras.py`, o CSV tem um nome só. Rodar com outro `--n` troca o
arquivo, com `>>> AVISO`, e apaga o manifesto da rodada trocada. São sempre até
30 expressões, e o `--top` não tem efeito.

No heatmap do `run_extras.py`, entram as `--top` formas presentes em mais UCEs.
No empate da frequência, decide a forma em ordem alfabética (comparação em
NFC), e não a posição da coluna na matriz. As linhas do CSV saem em ordem
alfabética, e as da figura, agrupadas pela classe em que a proporção é maior
(RN-17). O `extras/heatmap_forms_classes.csv` traz os números da figura
(`forma;classe;proporcao`, de 0 a 1).

O heatmap, o resumo por classe, o keyness por classe, a nuvem por classe e o
corpus colorido leem a CHD, e o mapa entre tópicos lê a LDA. Se a preparação
mudou depois delas, a entrada para com `ERRO:` e código 2. Rode de novo o
`run_chd.py` (ou o `run_lda.py`, no mapa).

Número inválido na linha de comando (`--uce-size 0`, `--min-freq 0`,
`--window -1`, `--n 0`) para no `argparse`, com o nome da opção e código 2.
Erro esperado do pipeline (corpus que sumiu, dicionário sem léxico, arquivo de
configuração inválido) termina cada script com "ERRO: ..." no stderr e
código 2, sem traceback. As emoções seguem com código 3 para a falha do R.
Na LDA, `--prepared` com pasta inexistente, sem `prepared.json`, com
`prepared.json` ilegível ou sem `forms.csv` para do mesmo modo, antes de
gravar: a mensagem diz o arquivo e sugere rodar o `run_prepare.py`, e nem a
pasta nem o `lda/` são criados. `--prepared` que aponta para um arquivo para
com a mensagem de que o caminho não é uma pasta. Dicionário ou corpus de origem
que sumiram também param antes de criar o `lda/`.

## Figuras para publicação

Toda figura sai pronta para o artigo (RF-06), pelo padrão de
`labiialex_pipeline/figuras.py`:

- PNG de 600 dpi, fundo branco, com até 7,2 polegadas de largura (18,3 cm, a
  página de revista em duas colunas);
- letra sem serifa (Arial, Helvetica, Liberation Sans ou DejaVu Sans, a primeira
  que o computador tiver) e vírgula decimal;
- sem título dentro. O título vai na legenda do artigo, e a tela e o relatório já
  mostram o nome;
- uma nota no pé com o que muda a leitura: medida, corte, contagem, ressalva;
- a classe k com a mesma cor em todas as figuras, até 10 classes, e sempre com o
  nome ou o número ao lado.

A nota faz parte da imagem. Se a revista pedir a figura sem ela, corte o rodapé e
leve o texto para a legenda. A figura lê os mesmos números da tabela da etapa, que
traz também o que o corte deixou de fora.

| Figura | O que mostra |
|---|---|
| `chd/palavras_das_classes.png` | Qui-quadrado das palavras mais presentes em cada classe, um painel por classe, até 10 por painel. |
| `chd/estabilidade_pares.png` | Proporção de vezes em que trechos de cada par de classes caíram juntos. Só com `--stability`. |
| `afc_spec/specificities_<variavel>.png` | Palavras que cada grupo usa mais e menos que o esperado. |
| `lda/lda_palavras.png` | Palavras de maior peso em cada tópico. |
| `lda/lda_topicos_por_<variavel>.png` | Peso médio de cada tópico por grupo do `metadata.csv`. Os números vão no CSV de mesmo nome (`grupo;n;topico;peso_medio`). |
| `kwic/kwic_<consulta>_<modo>.png` | Onde a palavra aparece em cada documento, do começo ao fim, com a contagem. |
| `embeddings/topicos_embeddings_similaridade.png` | Semelhança (cosseno) entre os tópicos por sentido. |
| `extras/wordtree_<consulta>_<direção>.png` | Árvore de palavras: o que vem antes e depois da consulta. Traz trechos do corpus. |
| `extras/keyness_<alvo>.png` | Palavras típicas do alvo e do resto. |
| `extras/associacoes_<palavra>.png` | Palavras que aparecem mais e menos perto da palavra que o esperado. |
| `extras/conceitos_frequencia.png` e `conceitos_rede.png` | Frequência dos conceitos e os que aparecem juntos. |
| `extras/ppmi_pares.png` | Rede dos pares de palavras que mais se atraem. |
| `extras/wordcloud.png` | Nuvem das palavras do corpus, com uma cor só. O tamanho segue a frequência. |
| `extras/wordcloud_classes.png` | A mesma nuvem, com cada palavra na cor da classe em que é mais típica (maior qui-quadrado de sinal `+`). A que não é típica de nenhuma tem cor própria na legenda. Sai com `--cores classes`, depois da CHD. |
| `extras/bigramas.png` e `trigramas.png` | Sequências de duas e de três palavras mais frequentes. |
| `extras/yake_keyphrases.png` | Expressões-chave. No YAKE, o menor escore é o mais relevante. Por isso a barra é menos o logaritmo na base 10 do escore: a maior é a mais relevante, e o escore acima de 1 dá barra negativa. O escore original fica na ponta. |

Na interface, o teste do número de classes desenha também a comparação das
soluções testadas.

### Cores das figuras

O padrão é azul e laranja. Para trocar, abra "Cores das figuras" na interface, ou
"Trocar as cores" ao lado de qualquer análise, e escolha a cor que quiser no
seletor (RF-07). As paletas prontas, com a de preto, branco e cinza, são só um
ponto de partida. A figura já pronta não muda sozinha: a tela oferece "Refazer a
figura com estas cores", com os mesmos números.

No terminal, grave um `cores.json` e aponte para ele antes do comando:

```json
{"classes": ["#2a78c8", "#e07b16", "#0e9f86", "#c9313f", "#7a55d6",
             "#a8612a", "#d45aa6", "#8b9612", "#1793b0", "#c99a12"],
 "principal": "#2a78c8", "acima": "#2a78c8", "abaixo": "#e07b16"}
```

```bash
export LABIIALEX_CORES="$HOME/meu_estudo/cores.json"
```

São sempre 10 cores em `classes`. Crie o arquivo no VS Code ou no nano, nunca no
TextEdit, que grava em outro formato.

## Segmentação em UCEs (Parte 1)

O `run_prepare.py` corta cada documento em UCEs como o `make_uces` do IRaMuTeQ
0.8a7 no modo padrão (`ucemethod = 1`, `douce = 1`). O algoritmo foi conferido
no fonte oficial (`corpus.py`, `decouperlist`) e é igual ao do labiia_lex 1.0.9.

- Palavra, número, expressão e cada sinal `. ? ! : ; ,` contam uma unidade.
- A UCE tem no máximo `--uce-size` + 15 unidades. Dentro desse teto, o corte
  fica no separador de maior peso dividido pela distância ao alvo. O peso é 6
  para `. ? !`, 5 para `:`, 4 para `;`, 1 para a vírgula e 0,01 entre duas
  palavras. No empate fica o separador mais adiante.
- Documento que cabe no teto vira uma UCE só.
- A quebra de linha não separa, porque o IRaMuTeQ junta as linhas do texto com
  espaço. As reticências não contam.
- As expressões do léxico e do `--expressions` são fundidas antes do corte e
  nunca ficam partidas entre duas UCEs. Separador e número interrompem a
  expressão, como no IRaMuTeQ, então "dor, abdominal" não vira
  `dor_abdominal`.
- O texto da UCE, em `uce_texts.csv` e nos segmentos típicos, é o trecho do
  documento normalizado em NFKC. Trecho só de pontuação não vira UCE e fica no
  texto da UCE anterior (da seguinte, no começo do documento). Trecho só de
  números vira UCE sem forma, que a matriz descarta.

No `corpus_synth`, com os parâmetros do fluxo acima, saem 71 UCEs de 13 a 43
tokens (mediana 35). A segmentação anterior juntava sentenças até passar de
40 tokens, sem teto, e dava 60 UCEs de 13 a 47 tokens.

O diagnóstico registra a mediana de formas ativas retidas por UCE
(`mediana_formas_retidas_por_uce`), contada nas UCEs que entram na matriz. Com
UCEs desse tamanho, uma lista de stopwords agressiva deixa poucas formas em
cada UCE, e a CHD tende a formar classes de 2 ou 3 UCEs ou a não dividir a
raiz. O pipeline não fixa um limiar. No `corpus_synth` a mediana é 17 sem
lista de stopwords e 12 com `config_med/stopwords.txt`. A leitura está no
passo 2 do `ROTEIRO.md`.

## Auditoria da preparação (Parte 1)

O `run_prepare.py` grava o `auditoria_preparo.json` na raiz da saída, ao lado
do `prepared_diagnostics.json`. O arquivo diz o que a preparação tirou da
análise e por quê, para conferir as stopwords, os sinônimos e as expressões
antes da CHD. É definição própria do projeto: o IRaMuTeQ 0.8a7 não registra o
que a limpeza tirou, e o labiia_lex 1.20.1 registra só as decisões de expressão
e de entidade (crédito no `NOTICE`). O console mostra só o caminho do arquivo,
e o `report.html` mostra uma tabela curta na seção 1, sem as listas de formas.

### O que o arquivo traz

- `tokens`: o total de tokens das UCEs (os `Uce.tokens`, com as expressões já
  fundidas) e os ativos.
- `motivos`: para cada motivo de ficar fora da matriz, as ocorrências e as
  formas distintas. O motivo é o primeiro filtro do `Preprocessor` que tira o
  token, na ordem do `is_active`: `anon` (marcador de anonimização),
  `tamanho_minimo` (`--min-token-len`), `stopword` (pela forma, pelo lema ou
  pelo canônico do sinônimo), `adverbio` (`--no-adverbs`), `desconhecida`
  (`--unknown-supplementary`) e `suplementar` (estado do lema não ativo, que
  inclui a classe fora do `key.cfg`, ver "Estado ativo ou suplementar pelo
  lema (Parte 1)"). A expressão do usuário é sempre ativa e não tem motivo. A
  soma das ocorrências dos motivos mais as ativas é o total.
- `abaixo_do_min_freq`: formas ativas (lemas, depois dos sinônimos) com
  frequência abaixo do `--min-freq`, em formas e ocorrências.
- `uces`: o total de UCEs e as que ficaram sem forma retida, que a matriz
  descarta.
- `sinonimos`: as ocorrências substituídas entre os tokens ativos e os pares
  variante e canônico distintos. A variante é a chave do arquivo de sinônimos
  que casou: o lema do dicionário, se ele está no arquivo, senão o próprio
  token, como no `Preprocessor.lemma`. O token que o sinônimo leva a uma
  stopword conta em `stopword`, não aqui.
- `expressoes`: as ocorrências fundidas no total e, separadas por origem, as do
  usuário (`--expressions`) e as do léxico (`expression_pt.txt`), com as
  formas distintas. A conta refaz a fusão sobre o texto de cada documento,
  pelas mesmas unidades da segmentação, e para com erro se os tokens não forem
  os das UCEs. Cada token fundido que chega às UCEs conta numa origem só: no
  léxico, se o passo do léxico juntou mais de um token, senão no usuário. A
  fusão do usuário que uma expressão do léxico engole depois (o usuário junta
  "dor abdominal" e o léxico junta "dor_abdominal aguda") conta só no léxico,
  e o total é a soma das duas origens.
- `mais_frequentes`: as 20 formas de maior contagem (`itens_por_lista`) dos
  motivos `tamanho_minimo`, `stopword`, `adverbio` e `suplementar`, das
  expressões de cada origem e dos pares de sinônimo. Empate pela forma (ou
  pela variante) em ordem de ponto de código depois da NFC. A lista do
  `tamanho_minimo` traz só formas que o dicionário conhece, e o campo
  `fora_do_dicionario` dá as formas e as ocorrências que ficaram fora dela.

### O que o arquivo não traz (LGPD)

- Para `anon` e `desconhecida`, só as contagens. As formas ficam de fora porque
  podem trazer nome de pessoa que escapou da anonimização.
- No `tamanho_minimo`, a forma curta fora do dicionário entra só na contagem
  `fora_do_dicionario`. O filtro de tamanho vem antes do de forma desconhecida,
  e um nome curto ("zé", "ana") com `--min-token-len 4` cairia na lista.
- Nenhum contexto, nenhum trecho de UCE e nenhum caminho de pasta. As listas
  trazem formas isoladas, que já são vocabulário do corpus. O arquivo fica na
  pasta de saída, fora do Git, como as demais saídas (RN-10).
- O arquivo não entra no `prepared.json` (o `outputs` não muda) nem no
  `manifesto_prepare.json`. A matriz, o `forms.csv`, o `prepared.json` e os
  manifestos ficam com os mesmos bytes de antes, fora a data.

### Conferência

`tests/test_auditoria_preparo.py` confere um corpus inventado com o resultado
escrito à mão (um token de cada motivo, sinônimos e expressões das duas
origens), a soma por motivo no `corpus_synth` com quatro configurações, a
ordem com a entrada embaralhada e com a forma em NFD e a regra do sinônimo
contra o `Preprocessor.lemma`. O `is_active` da ponta é igual ao do código da
base em todos os tokens do `corpus_synth` e dos léxicos de teste
(`tests/fixtures/auditoria_preparo`), e a preparação grava os mesmos bytes da
base. Um teste injeta uma marca única num marcador e numa forma fora do
dicionário, e outro um nome curto fora do dicionário com `--min-token-len 4`,
e conferem que eles não aparecem no JSON, no `report.html` nem no console. O
stdout da preparação e o do `logs/preparacao.log` do `run_all` são comparados
inteiros com os da base mais a linha do caminho. O stderr dos dois é procurado,
e não comparado, porque aviso de biblioteca muda de uma máquina para outra: o
teste busca uma marca única que a stopword leva à lista, a chave
`mais_frequentes` e as formas das listas com 4 letras ou mais. Imprimir a lista
ou o JSON no stdout ou no stderr derruba o teste.

## Estado ativo ou suplementar pelo lema (Parte 1)

Como no IRaMuTeQ 0.8a7, o estado ativo ou suplementar é do lema, e não de
cada forma. O lema recebe a classe gramatical da primeira forma dele encontrada
no corpus, e todas as formas do lema ficam com esse estado e contam na
frequência dele. A ordem é a das UCIs da importação (arquivos por nome,
planilha linha a linha) e, dentro de cada uma, a do texto depois da
tokenização e da fusão das expressões. Lema que começa e termina com
sublinhado (`_x_`) é suplementar, qualquer que seja a classe. O lema é o do
dicionário, antes dos sinônimos do `--synonyms`.

Fonte oficial, `corpus.py` do IRaMuTeQ 0.8 alpha 7:

- `Corpus.add_word`, linhas 88 a 110: cada forma entra no dicionário de formas
  na primeira ocorrência, e o Python 3 guarda essa ordem.
- `Corpus.make_lems_from_dict`, linhas 372 a 394: percorre as formas nessa
  ordem e cria cada lema com a primeira forma dele. Forma fora do dicionário
  tem lema igual a ela mesma.
- Classe `Lem`, linhas 1190 a 1199: o lema guarda a classe da forma que o cria,
  e `add_forme` só soma a frequência.
- `Corpus.parse_active`, linhas 755 a 768: lema entre sublinhados é
  suplementar, e os demais seguem a chave da classe no `key.cfg`.

No pipeline, `build_lemma_states` (`labiialex_pipeline/corpus.py`) monta o
mapa de lema para estado numa passada sobre o corpus inteiro, antes da
segmentação. A preparação, a LDA, os n-gramas, o YAKE e o sentimento por UCE
refazem o mapa pela mesma função, então usam o mesmo estado da matriz. O mapa
não é gravado na pasta preparada. Os filtros do usuário continuam por forma e
vêm antes do estado do lema: prefixo de anonimização, expressão do usuário,
`--min-token-len`, stopword, `--no-adverbs` e `--unknown-supplementary`. No
YAKE, que lê o texto sem fundir as expressões, a forma que só aparece dentro de
uma expressão fica fora do mapa e usa a classe dela mesma.

Com o dicionário padrão (o `lexique_pt` do labiia_lex 1.0.9, igual ao oficial
da 0.8a7) o resultado não muda, salvo um caso raro. Nenhum lema tem formas de
classes com estados diferentes, e nenhum lema fica entre sublinhados. As 79
saídas do `run_all` no `corpus_synth` são iguais às de antes da regra. A regra
muda o resultado com um dicionário que tenha lema misto, como o do labiia_lex
1.20.1.

O caso raro é a forma fora do dicionário com a grafia de um lema que não é
forma dele. Como no IRaMuTeQ, ela entra nesse lema. No dicionário padrão são 5
lemas (`embalador`, `nônuplo`, `sestro`, `seteiro` e `sétuplo`), todos com
formas suplementares. Vale a primeira que aparece no corpus. Se uma forma
suplementar do lema vem antes da grafia do lema, a grafia passa a suplementar
(antes era ativa). Se a grafia do lema vem antes, o lema fica ativo e as formas
suplementares dele passam a ativas (antes eram suplementares). Isso vale também
com `--unknown-supplementary`: a grafia desconhecida sai da análise, mas ainda
decide o estado do lema (o IRaMuTeQ não tem essa opção).

A classe ausente do `key.cfg` tem a chave 0, como o act 0 do IRaMuTeQ 0.8a7
(`parse_active`, corpus.py:755-768): a forma não é ativa nem suplementar, fica
fora da matriz e segue contando nas ocorrências. O nome da classe vale como
está no léxico, sem alias nem família. No dicionário padrão são três classes:
`conj` (17 formas) e `pro_int` (1 forma), que já eram suplementares, e `adj `
com espaço no fim (35 formas, 10 lemas), que eram ativas e saem da análise. O
`key.cfg` sem a seção `[KEYS]` para a preparação com erro.

Uma diferença com o IRaMuTeQ fica como estava: a forma fora do dicionário
recebe a classe `nr` no IRaMuTeQ e `nom` no pipeline. Com o `key.cfg` padrão as
duas são ativas.

## Seleção de classes da CHD (Parte 2)

O `run_chd.py` escolhe as classes de dois modos. O modo `k`, padrão, faz K
menos 1 divisões e entrega as K classes de `--n-classes`. No IRaMuTeQ 0.8a7,
ele corresponde a pôr K em "Number of terminal clusters on phase 1" e 1 em
"Minimum frequency of text segments by clusters". Com esses dois valores, a
seleção do IRaMuTeQ deu a partição do modo `k` em 180 de 180 combinações na
investigação de 16/10/2026 (36 matrizes, K de 2 a 6), e os testes conferem a
mesma equivalência nas matrizes congeladas.

O padrão do `reinert.cfg` do IRaMuTeQ é outro: `classif_mode = 1`,
`nbcl_p1 = 10`, `mincl = 0` e `svdmethod = irlba`. O modo `iramuteq`
(`--selecao iramuteq`) reproduz esse padrão, com o `svdR` no lugar do `irlba`.

- A CHD faz `--nbcl-p1` menos 1 divisões, 9 no padrão.
- O mínimo de UCEs por classe é o `--mincl`. Com 0, o padrão, vale
  `round(n / nbcl_p1)`, e n conta todas as UCEs do `uce_meta.csv`, inclusive
  as sem forma ativa que a matriz descarta, como no IRaMuTeQ. O arredondamento
  leva o meio para o par, como o `round` do R (555 UCEs dão 56).
- As classes saem do `find.terminales` do `chdtxt.R`. Fica a classe final com
  pelo menos `mincl` UCEs. A classe menor sobe para a mãe quando a mãe nasceu
  com pelo menos `mincl` UCEs e nenhuma outra classe abaixo dela ficou
  terminal. As UCEs das demais vão para a classe 0 do `chd_classes.csv`.
- As formas características e os segmentos típicos saem só das UCEs
  classificadas. As classes são numeradas por tamanho, e o dendrograma mostra
  só as selecionadas. O eixo vertical do dendrograma numera as divisões pela
  ordem, com 1 na raiz, no topo.
- Onde a CHD não completa as divisões, vale a regra da CHD (a classe não é
  dividida e o console avisa), e um segundo aviso diz que o IRaMuTeQ não teria
  resultado, porque o `CHD.R` para com erro nesse ponto. Com 9 divisões, isso
  aparece em corpus pequeno.
- Sem nenhuma classe com `mincl` UCEs, o `run_chd.py` termina com código 1 e
  diz o que mudar.
- Com `--stability`, a seleção é refeita em cada subamostra, com o `mincl`
  calculado sobre as UCEs dela, e o `comparison.json` grava o número de
  classes de cada rodada em `n_classes_by_run`.
- A referência R roda o `find.terminales` sobre o `CHD.R`, com o mesmo `mincl`.

No `corpus_synth`, com os parâmetros do fluxo acima, a seleção dá 7 classes
com `mincl` 7 e classifica 62 de 71 UCEs (87,3%). Cada um dos três temas
plantados vira duas ou três classes, e nenhuma classe mistura dois temas. O
modo `k` com 4 classes classifica as 71.

O `irlba` parte de um vetor aleatório. O pipeline e o `chd_reference.R` usam o
`svdR`, que não depende de semente. Na investigação de 16/10/2026, com 3
sementes do `irlba` nas 8 matrizes principais, 20 de 21 rodadas com resultado
deram a mesma partição do `svdR`. A exceção foi um empate que o sinal do eixo
decide.

Nos dois modos, o console, o bloco `selecao` do `comparison.json` e a seção 2
do `report.html` dizem quantas UCEs do corpus ficaram classificadas, como a
linha "N segments classified on M" do IRaMuTeQ, com M igual a todas as UCEs.
No `corpus_synth`, o console mostra, no modo `k` e no modo `iramuteq`:

```
[Python] 71 de 71 UCEs classificadas (100,0%).
[Python] 62 de 71 UCEs classificadas (87,3%). 9 saíram pelo mincl e 0 por falta de forma.
```

O bloco `selecao` tem `modo`, `n_uce_total`, `classificadas`, `percentual`,
`fora_mincl` e `fora_falta_de_forma`. No modo `k` traz também
`n_classes_pedido`. No modo `iramuteq` traz `nbcl_p1`, `mincl`,
`mincl_automatico` e os tamanhos das classes da fase 1 (`classes_fase1`). A
UCE fora por falta de forma é a que a matriz descarta ou a que fica sem forma
num subconjunto da CHD.

## Rótulo sugerido das classes (Parte 2)

O IRaMuTeQ 0.8a7 não dá nome às classes. O `run_chd.py` grava
`chd/rotulos_classes.csv` com uma sugestão de rótulo por classe, definição
própria do projeto a partir da ideia do `chd_labels.py` do labiia_lex 1.20.1.
O rótulo é ponto de partida para o pesquisador, que lê as palavras
características e os segmentos típicos antes de dar nome à classe.

A regra usa o perfil que a CHD já calcula, sem conta nova:

1. Entram as formas de sinal `+` do `characteristic_terms.csv` (qui-quadrado
   a partir de 3,84).
2. Saem a forma que começa ou termina com sublinhado, que é marcador do corpus
   (`_ctx`, `anon_`), e a forma só de dígitos (`2024`). Forma com sublinhado no
   meio, como `plano_saúde`, fica. Não há filtro de stopwords, porque as
   formas da matriz já são as ativas.
3. As formas seguem a ordem de qui-quadrado decrescente. No empate, vale a
   ordem alfabética da forma em NFC.
4. O `rotulo` junta as 3 primeiras com " / ", e `termos` junta as 10
   primeiras com ", ".

O arquivo usa `;` como separador, UTF-8 e as colunas `classe;n_uce;rotulo;termos`,
com uma linha por classe a partir da 1, em ordem crescente. O `n_uce` é a
contagem da classe no `chd_classes.csv`, e a classe 0 fica fora. A classe sem
forma positiva que passe no filtro recebe rótulo vazio, e o console avisa com
`>>> AVISO`. Sem divisão da CHD, o arquivo sai só com o cabeçalho, como o
`characteristic_terms.csv`. O `report.html` mostra a tabela na seção da CHD,
antes das palavras características. A gravação do rótulo não muda o
`characteristic_terms.csv`, o `chd_classes.csv`, o dendrograma nem o
`comparison.json`.

O `characteristic_terms.csv` traz, por classe, o perfil (sinal `+`) e o
antiperfil (sinal `-`), como o `new.build.prof` do `chdfunct.R` do IRaMuTeQ
0.8a7. Entra toda forma com qui-quadrado a partir de 3,84, inclusive a ausente
da classe, que sai com sinal `-` e `n_classe` 0. As linhas seguem a classe e,
dentro dela, o qui-quadrado decrescente, com o empate na ordem das colunas da
matriz. O qui-quadrado e o sinal são iguais aos do oficial, com tolerância de
1e-10, em toda forma acima de 3,84 (`tests/fixtures/chd_perfil`, R 4.4.3). O
oficial usa corte 2 (`lim = 2`), e o pipeline segue com 3,84. A tabela
"Palavras características" do `report.html` mostra primeiro as linhas `+` e
depois as `-`, cada grupo na ordem do CSV, até 15 linhas por classe. Embaixo
da tabela, uma nota diz quantas linhas o CSV tem. O rótulo, o
dendrograma, os segmentos típicos e o Jaccard da saturação usam só as de sinal
`+`. O aviso de χ² frágil, que sai no console, no `comparison.json` e no
`report.html`, conta as formas de sinal `+` e `-` presentes na classe, e
deixa fora as de `n_classe` 0.

## Perfil oficial das classes (Parte 2)

O `run_chd.py` grava `chd/perfil_oficial.csv`, igual ao `new.build.prof` do
`Rscripts/chdfunct.R` do IRaMuTeQ 0.8a7 com `lim = 2`, depois do filtro do
`make_and_write_profile` do `corpus.py`. O cálculo fica em
`labiialex_pipeline/perfil_oficial.py`:

1. A população são as UCEs classificadas (classe diferente de 0). Para cada
   forma e classe, conta as UCEs da classe com a forma (`n_classe`) e, somando
   as classes, as UCEs classificadas com a forma (`n_total`).
2. Só entra a forma com `n_total` de pelo menos 3. O filtro vem antes da conta.
3. O qui-quadrado soma os quatro termos de Pearson da tabela 2x2, sem Yates. A
   conta 0/0 (forma em todas as UCEs classificadas) dá qui-quadrado 0. O sinal
   é `+` só quando `n_classe` passa da contagem esperada.
4. Perfil: qui-quadrado assinado acima de 2. Antiperfil: abaixo de -2, inclusive
   a forma ausente da classe, com `n_classe` 0.
5. O perfil vai por qui-quadrado decrescente e o antiperfil por qui-quadrado
   crescente, os dois sobre o valor já arredondado em 3 casas. No empate, vale
   a ordem das formas ativas do IRaMuTeQ: frequência de ocorrência decrescente
   (coluna `frequencia` do `forms.csv` da Parte 1) e, no empate dela, a forma
   em ordem decrescente de ponto de código.

O arquivo usa `;`, ponto decimal e UTF-8, com as colunas
`classe;tipo;n_classe;n_total;percentual;qui2;forma;p_valor`. O `tipo` é
`perfil` ou `antiperfil`. As classes vêm em ordem crescente e, em cada uma, as
linhas de perfil antes das de antiperfil. O `percentual` é `n_classe / n_total
x 100` arredondado em 2 casas, o `qui2` é assinado e arredondado em 3 casas, os
dois pelo algoritmo do `round` do R 4.x e gravados como o R os escreve
(`74.07`, `100`, `-28.06`). O `round` do Python daria outro valor quando o
número fica a menos de um ulp da meia unidade (o qui2 `4.7774999999999999`
sai 4,778 no R e sairia 4,777 no Python). O `p_valor` é o
do qui-quadrado com 1 grau de liberdade, sem arredondar, e acompanha o
`pchisq` do R até o menor subnormal (qui2 perto de 1482), onde o `chi2.sf`
do scipy sozinho zeraria a partir de cerca de 1425. Sem divisão da CHD, o
arquivo sai só com o cabeçalho. Sem o `forms.csv` na pasta da Parte 1, o
empate usa o número de UCEs com a forma, e o console avisa. Forma da matriz
sem frequência no `forms.csv`, `forms.csv` ilegível, sem as colunas `forme` e
`frequencia` ou com frequência que não é inteira param a etapa com
"ERRO: ...", sem traceback.

Os valores são iguais aos do R, com tolerância de 1e-10 no qui-quadrado e no
percentual sem arredondar e no p-valor (relativa), e iguais sem tolerância nas
colunas arredondadas, na ordem das linhas e no conjunto de formas, em três
fixtures (`tests/fixtures/chd_perfil_oficial`, R 4.4.3), um deles com um
empate que só o `round` do R produz. O
`characteristic_terms.csv`, com corte 3,84, o rótulo e o `report.html` não
mudam.

## Variável sem valor em parte das UCEs (Parte 3)

Uma variável pode faltar em parte do corpus: o documento fora do
`metadata.csv`, a planilha sem a coluna ou o campo deixado em branco. A UCE
desse documento chega à Parte 3 sem valor na variável. Conta como sem valor o
campo vazio e o campo só com espaço.

Conta também como sem valor o texto que o `read_csv` do pandas lê como NA por
padrão: "NA", "N/A", "n/a", "null", "NULL", "None", "nan", "NaN", "#N/A",
"<NA>" e os demais da lista do pandas. A CHD (`run_chd.py`) já lê o
`uce_meta.csv` assim e grava esses textos vazios no `chd_classes.csv`. Por
isso, uma modalidade escrita desse jeito no `metadata.csv`, como "NA" de "não
se aplica", fica fora das especificidades e da AFC da variável, e o console a
conta entre as UCEs sem valor. Para manter a modalidade, escreva-a de outro
jeito no `metadata.csv` (por exemplo `nao_se_aplica`). Manter essa leitura foi
decidido pelo Dr. Wilson em 17/12/2026.

A UCE sem valor fica fora das especificidades e da AFC por variável daquela
variável, e só delas. Não se cria uma modalidade "sem valor". A tabela forma x
modalidade soma só as UCEs com valor, e o R recebe essa mesma tabela, de modo
que a comparação com o `textometry` e com o `ca` continua valendo. A CHD, a
AFC das classes e as análises das outras variáveis usam todas as UCEs.

O `afc_spec_comparison.json` registra em `uces_sem_valor` quantas UCEs
ficaram fora em cada variável, zero incluído. Quando o número passa de zero, o
console (e o `logs/afc_especificidades.log` do `run_all`) traz uma linha
`>>> AVISO` com a contagem, sem valor de variável, e a seção 3 do
`report.html` traz um aviso por variável com o número de UCEs e o nome da
variável, antes das especificidades. Com zero em todas as variáveis, o
relatório não muda. A variável em que nenhuma UCE tem valor é pulada nas
duas análises, com o motivo no json e uma linha `>>> ... pulada` por análise
no console, sem chamar o R. A variável que fica
com uma modalidade só é pulada nas especificidades (que pedem 2) e na AFC por
variável (que pede 3), também com o motivo no json. A frase "A variável fica
só nas especificidades" sai só quando as especificidades rodaram.

Quando uma variável é pulada, os arquivos dela de uma rodada anterior na mesma
pasta saem: `specificities_<var>.csv`, `specificities_<var>_r.csv` e a tabela
enviada ao R, nas especificidades, e os `afc_var_<var>_*` e a tabela enviada ao
R, na AFC por variável. Assim, a pasta não mostra resultado que não é desta
rodada (ver "Saída de rodada anterior (Parte 2 e Parte 3)"). O arquivo antigo
que não pode ser apagado (sem permissão, por exemplo) para a etapa com `ERRO:` e
código 2.

Cada variável tem um nome de arquivo só dela. As barras e os dois-pontos do nome
viram `_`, e o nome com mais de 120 bytes é cortado. Quando o arquivo de uma
variável teria o nome do arquivo de outra, uma delas ganha `_2`, `_3` e assim
por diante. Isso acontece com `tema` e `tema_r` (a saída do R de `tema` termina
em `_r`) e com nomes que só diferem na caixa ou na forma de acentuar. O console
avisa, e o `afc_spec_comparison.json` grava a troca em `nomes_de_arquivo`.

A regra (RN-04 e RN-05) foi decidida pelo Dr. Wilson em 17/12/2026. Antes
dela, no pandas 3, a etapa parava com `TypeError`. No pandas 2, a UCE sem valor
formava a modalidade "nan", com especificidades e AFC de um grupo que não
existe no estudo.

## Saída de rodada anterior (Parte 2 e Parte 3)

O `run_chd.py` e o `run_afc_spec.py` apagam, antes de calcular, os arquivos que
eles mesmos gravaram na rodada anterior, e uma linha `>>> AVISO` diz quantos.
Arquivo que você criou na pasta com outro nome fica. Para guardar uma rodada,
copie a pasta antes de rodar de novo.

Preparar de novo com o mesmo corpus, o mesmo dicionário e as mesmas listas não
invalida as análises da pasta. Se algo mudou, mesmo uma palavra, rode de novo as
etapas que o console cita. A AFC para com `ERRO:` quando a CHD da pasta é de
outra preparação. Rode o `run_chd.py` e depois o `run_afc_spec.py`. Rodar só a
CHD não apaga a `afc_spec/` antiga, então rode as duas. Com `--variables`, os
resultados das outras variáveis saem da pasta. Para tê-los, rode de novo sem a
opção. Variável que o estudo não tem para com `ERRO:` e a lista das que existem.

A concordância com o R só aparece quando o R rodou na mesma rodada. Sem isso,
sai um `>>> AVISO`, e o resultado em Python vale sem a conferência.

## Índices de associação da similitude (Parte 4)

O `--index` do `run_simi.py` escolhe o índice de associação entre as formas. O
padrão é `cooccurrence`, e o `run_all.py` usa sempre ele. Os nomes são os da
lista `indices_simi` do IRaMuTeQ 0.8a7 (`functions.py:47`), em minúsculas e
com sublinhado, mais dois índices que o IRaMuTeQ não tem. A lista fica em
`labiialex_pipeline/similitude_indices.py` (`INDICES_IRAMUTEQ`), e um nome
desconhecido sai com `ERRO:` e código 2.

Cada índice parte da tabela 2x2 de um par de formas sobre as UCEs: `a` conta
as UCEs com as duas formas, `b` e `c` as UCEs com só uma delas e `d` as UCEs
sem nenhuma, com `n` igual ao número de UCEs.

| `--index` | Nome no IRaMuTeQ | Fonte da fórmula |
| --- | --- | --- |
| `cooccurrence` | cooccurrence | `make.a` do `simi.R` (contagem `a`) |
| `prcooc` | pourcentage de cooccurrence | `proxy`, método `Russel` (`a / n`) |
| `russel` | Russel | `proxy` |
| `jaccard` | Jaccard | `proxy` (o IRaMuTeQ usa o `sparse.jaccard`) |
| `kulczynski1`, `kulczynski2` | Kulczynski1, Kulczynski2 | `proxy` |
| `mountford` | Mountford | `proxy` |
| `fager` | Fager | `proxy` |
| `simple_matching` | simple matching | `proxy` |
| `hamman` | Hamman | `proxy` |
| `faith` | Faith | `proxy` |
| `tanimoto` | Tanimoto | `proxy` |
| `dice` | Dice | `proxy` |
| `phi` | Phi | `proxy` |
| `stiles` | Stiles | `proxy` |
| `michael` | Michael | `proxy` |
| `mozley` | Mozley | `proxy` |
| `yule`, `yule2` | Yule, Yule2 | `proxy` |
| `ochiai`, `cosine` | Ochiai | `proxy` (o `cosine` é o nome anterior) |
| `simpson` | Simpson | `proxy` |
| `braun_blanquet` | Braun-Blanquet | `proxy` |
| `chi_squared`, `phi_squared` | Chi-squared, Phi-squared | `proxy` |
| `tschuprow`, `cramer`, `pearson` | Tschuprow, Cramer, Pearson | `proxy` |
| `binomial` | binomial | `binom.sim` do `simi.R` |
| `binomial_log` | (não existe) | menos o log da cauda superior do binomial |
| `binomial_z` | (não existe) | escore z do labiia_lex 1.20.1, reescrito |

Os índices do `proxy` seguem as funções `pr_*` do pacote `proxy` 0.4.27, que
o IRaMuTeQ chama com `simil(dm, method = ..., by_rows = FALSE)`. Cada um bate
com o R, com tolerância absoluta de 1e-10, em três matrizes sintéticas
gravadas em `tests/fixtures/similitude` (o README da pasta traz as versões e o
comando). O teste roda sem R. O `proxy` calcula só o triângulo inferior, e o
IRaMuTeQ o espelha. O Fager é o único índice assimétrico da lista: o termo da
raiz usa a frequência da forma que vem antes nas colunas da matriz, e o valor
depende da ordem das colunas, como no R.

O binomial vem em três índices de nomes distintos:

- `binomial` é o `binom.sim` do IRaMuTeQ: a probabilidade de ver menos que `a`
  UCEs com as duas formas se elas fossem independentes, com `p` igual ao
  produto das frequências relativas, e 0 quando `a` é 0. Em corpus grande, o
  par muito associado chega a 1,0 na precisão da máquina, e os pares saturados
  empatam no valor máximo do índice. O `simi_comparison.json` grava o número desses
  pares em `binomial_saturated_pairs`, e o console avisa quando há algum.
- `binomial_log` é menos o log da cauda superior. Ordena os pares como o
  `binomial` e não satura. Quando a cauda fica abaixo de e elevado a -600, ela
  é somada termo a termo em escala log, porque em ponto flutuante comum some
  abaixo de e elevado a -745. A matriz `grande` do fixture (5000 UCEs) tem um
  par com cauda de e elevado a -884, e o valor bate com o R.
- `binomial_z` é a coocorrência menos a esperada, dividida pelo desvio padrão
  da binomial, e vale 0 quando a variância é zero. Pares com z menor ou igual
  a zero ficam fora da árvore e das comunidades. Com coocorrência esperada
  menor que 5, a aproximação é fraca, e o `simi_comparison.json` grava o
  número desses pares em `binomial_z_low_expected_pairs`, com aviso no
  console. A contagem inclui os pares com coocorrência positiva e z menor ou
  igual a zero, que não entram na árvore, como pede a especificação. O
  `binomial_z` não existe no R do IRaMuTeQ. A referência é a mesma fórmula
  escrita de novo no script R do fixture, mais dois casos à mão.

Com o `binomial` e o `binomial_z`, o json traz também `index_warning` (o
texto do aviso, ou `null` sem par no aviso), e o `report.html` mostra o aviso
abaixo do nome do índice. Com os demais índices, esses campos não aparecem.

Depois do índice vem o tratamento do IRaMuTeQ (`PrintRScript.py`, linhas 839
a 865): NA e NaN viram 0, e Inf vira o maior valor finito mais 1, ou 0 se esse
valor não for positivo. O -Inf vira sempre 0. O ramo do -Inf do script
oficial testa se `maxmat` é negativo, mas essa variável só existe quando há
Inf. Com Inf ela vale o maior valor mais 1 ou 0, nunca um negativo, e o
oficial leva o -Inf a 0. Sem Inf, o R pararia com erro por `maxmat`
indefinido. Aqui o -Inf vai a 0 nos dois casos, que é o resultado do oficial
quando ele roda.

A árvore máxima usa só os valores positivos. Valor zero ou negativo não vira
aresta, e uma forma sem nenhum valor positivo fica isolada. Isso alcança os
índices que podem dar valor negativo: `phi`, `hamman`, `stiles`, `michael`,
`yule`, `yule2`, `fager` e `binomial_z`. No Fager das matrizes do fixture
todos os valores são negativos e a árvore sai sem arestas. Valores maiores que
1 (`cooccurrence`, `mozley`, `kulczynski1`, `chi_squared`, `stiles`,
`binomial_log`, `binomial_z`) entram como estão. Os índices do qui-quadrado
(`chi_squared`, `phi_squared`, `tschuprow`, `cramer` e `pearson`) não têm
sinal: um par que se evita recebe valor positivo e pode virar aresta. O
`simple_matching`, o `faith` e o `tanimoto` contam as UCEs sem nenhuma das
duas formas e dão valor positivo a pares que nunca coocorrem.

Essa árvore diverge da do IRaMuTeQ nos índices com sinal. No oficial
(`simi.R`, linhas 140 a 156), o `graph.adjacency` cria aresta para todo valor
diferente de zero, inclusive negativo, e a árvore máxima sai da árvore mínima
sobre `1 - peso` (sobre `1 / peso` na coocorrência). Aqui valor negativo não
vira aresta, como já valia para o `phi` antes dos índices novos. Por isso a
árvore daqui pode ter menos arestas que a do oficial, e no Fager sai vazia
aqui e completa lá. A divergência é deliberada, para não mudar as saídas
anteriores do `phi`.

Entre os pares positivos, a árvore daqui sai como a do oficial: árvore mínima
sobre `1 / peso` na coocorrência e `1 - peso` nos demais índices, pelo
algoritmo de Prim do igraph, com as arestas numeradas como o
`graph.adjacency(mode = "lower")`. Por isso, quando dois pares empatam, a
aresta escolhida é a do R, inclusive no empate que só aparece depois da troca
(0,3 e 0,30000000000000004 dão o mesmo `1 - peso`). A regra do desempate está
no README de `tests/fixtures/similitude`, seção Árvore máxima no empate de
peso. Antes, a árvore tinha o mesmo peso total da do R, mas outras arestas
no empate.

## Comunidades da similitude (Parte 4)

As comunidades da similitude saem do algoritmo de Louvain (python-igraph)
aplicado à árvore máxima. O Louvain sorteia a ordem dos nós, e a mesma árvore
dava partições diferentes a cada execução. O `run_simi.py` roda 20 reinícios
com sementes fixas (0 a 19) e fica com a partição de maior modularidade. No
empate vale o primeiro reinício. Com a mesma preparação e a mesma versão do
python-igraph, duas rodadas dão as mesmas comunidades.

O `simi/simi_comparison.json` registra a partição e como ela foi escolhida:

- `n_communities`: número de comunidades da partição escolhida.
- `community_algorithm`: `louvain` ou `edge_betweenness` quando houve detecção,
  `nenhum` quando o grafo não tem arestas e `ausente` quando o python-igraph
  não está instalado.
- `community_restarts`: reinícios executados (20 com o Louvain, 0 sem
  detecção e com o edge betweenness, que não sorteia).
- `community_restarts_best`: reinícios que chegaram à partição escolhida.
- `community_modularity`: modularidade ponderada da partição escolhida, com
  quatro casas decimais.
- `community_stability`: fração dos reinícios que chegaram à partição escolhida
  (`community_restarts_best` dividido por `community_restarts`). Vale 1 quando
  todos chegam à mesma partição.
- `community_warning`: aviso de python-igraph ausente, que cita o algoritmo
  pedido, ou `null` nos outros casos.

Sem detecção, `community_modularity` e `community_stability` ficam `null`. Com o
edge betweenness, só a `community_stability` fica `null`. Sem o
python-igraph, `n_communities` também fica `null`, a coluna `comunidade` do
`simi_nodes.csv` sai vazia e o aviso aparece no console e no `report.html`.

Na figura, cada comunidade tem uma cor até 10 comunidades. Acima disso, só as 10
maiores têm cor, as demais ficam em cinza, e o console avisa. A coluna
`comunidade` do `simi_nodes.csv` traz sempre todas. A espessura da ligação segue
o peso: na coocorrência, em relação à maior frequência, e nos demais índices, em
relação à ligação mais forte.

A árvore do R de uma rodada anterior (`simi_edges_r.csv`) é apagada antes de
chamar o R. Se o R falha ou não grava a saída com dados, o console avisa com
`>>>` e a comparação fica de fora. Quando nenhum par tem índice positivo (o
Fager pode dar essa rede), a etapa avisa, não chama o R, grava o
`simi_edges.csv` só com o cabeçalho e deixa a coluna `comunidade` vazia.

No `corpus_synth`, com o comando do `run_all.py` da seção "Atalho: pipeline
completo num comando" (que passa o `config_med/stopwords.txt`, 71 UCEs e 39
formas), a partição escolhida tem 7 comunidades e modularidade 0,6923. Nove dos
20 reinícios chegam a ela (estabilidade 0,45), e os outros 11 dão partições de 5
ou 6 comunidades, com modularidade entre 0,6810 e 0,6916. Com a preparação do
"Fluxo (5 etapas)", sem a lista de stopwords, saem 6 comunidades, com
modularidade 0,7327 e estabilidade 1. A leitura da estabilidade está no passo 5
do `ROTEIRO.md`.

### Sensibilidade das comunidades

Sempre que há comunidades, o `run_simi.py` grava também o
`simi/simi_sensibilidade.json`, que mede quanto os reinícios do Louvain se
afastam da partição escolhida. A escolha não muda, e o console e o
`simi_comparison.json` ficam como antes. Para cada reinício, o json traz a
semente, a modularidade, o número de comunidades, o NMI e o ARI contra a
partição escolhida e se o reinício chegou a ela (`igual_a_escolhida`). O
resumo traz a semente escolhida (a do primeiro reinício que chegou à
partição), os reinícios iguais a ela, o NMI e o ARI médios e mínimos e o
número de formas instáveis. O `simi/simi_sensibilidade_formas.csv` traz, para
cada forma do grafo desenhado, a comunidade escolhida e a fração dos
reinícios em que a forma cai na comunidade pareada com a sua
(`fracao_mesma_comunidade`).

O pareamento das comunidades de um reinício com as da partição escolhida é um
a um e maximiza o número de formas em comum, pelo mesmo algoritmo húngaro do
Jaccard da LDA (`linear_sum_assignment`). Quando um reinício tem mais
comunidades que a partição escolhida, a comunidade sem par não conta como a
mesma para nenhuma forma. Quando o reinício junta duas comunidades da partição
escolhida, a comunidade fundida pareia com uma delas, a outra fica sem par, e
todas as formas dela contam como mudança, mesmo que continuem juntas. No
empate do pareamento (duas comunidades com o mesmo número de formas em
comum), as comunidades entram na tabela pela menor forma de cada uma, com as
formas em NFC na ordem do `sorted` do Python (letras acentuadas depois do
z), e o resultado não depende dos números das comunidades. Na fusão de duas
comunidades do mesmo tamanho, fica com o par a que tem a menor forma.

NMI, ARI e modularidade seguem as fórmulas do igraph. O NMI é o de Danon e
colegas, com logaritmo natural, e vale 1 quando as duas partições têm uma
comunidade só. O ARI é o de Hubert e Arabie. Entre duas partições triviais
iguais (uma comunidade só, ou cada forma sozinha, nas duas) ele é
indefinido: o igraph do R devolve `NaN`, o json grava `null`, e as médias
deixam o reinício de fora. O cálculo fica em
`labiialex_pipeline/similitude_sensibilidade.py`, com numpy, e é igual ao
`compare` e ao `modularity` do igraph 2.3.1 do R, com tolerância de 1e-10, em
dois grafos sintéticos com oito partições cada (`tests/fixtures/similitude`,
arquivos `sens_*`). Esse teste roda sem o R e sem o python-igraph, também no
CI.

Com `--comunidades edge_betweenness`, que não sorteia, o json registra
`"deterministico": true`, não repete reinícios, e o CSV por forma não sai.
Sem comunidades (grafo sem arestas ou sem o python-igraph) não há
sensibilidade, e os dois arquivos de uma rodada anterior saem da pasta.

No `corpus_synth`, com o mesmo comando do `run_all.py`, os 20 reinícios dão NMI
médio 0,9644 (mínimo 0,8985) e ARI médio 0,9122 (mínimo 0,7551). Quinze formas
mudam de comunidade em algum reinício: pensar, perceber, sentar e vida em 9 de
20 (fração 0,55), apetite, comida, fome, nutrição e refeição em 3 de 20 (0,85),
dor, dose, enjoo e sintoma em 2 de 20 (0,9), e febre e remédio em 1 de 20
(0,95). As quatro com 0,55 formam uma comunidade que, nesses 9 reinícios, se
junta inteira à de casa, hospital, momento, período e possível. Elas continuam
juntas, e a fração baixa vem da fusão. O `report.html` mostra uma
tabela curta e as dez formas menos estáveis, e diz quantas ficaram fora da
lista.

## Opções de seleção da similitude (Parte 4)

Quatro opções do `run_simi.py` escolhem o que entra na rede. Com os padrões a
rede é a mesma de antes das opções. O `run_all.py` não passa nenhuma delas além
do `--top`.

| Opção | Padrão | O que faz |
| --- | --- | --- |
| `--top N` | 60 | Número máximo de formas. Entram as N formas presentes em mais UCEs. No empate de frequência no corte, entra a forma menor em NFC por ponto de código (ver abaixo). |
| `--grafo {arvore,completo}` | `arvore` | `arvore` liga as formas pela árvore máxima. `completo` liga todo par de índice positivo, como o `max.tree = FALSE` do IRaMuTeQ. |
| `--comunidades {louvain,edge_betweenness}` | `louvain` | Algoritmo das comunidades. O `edge_betweenness` é o padrão da interface do IRaMuTeQ (`guifunct.py`, linha 398). O Louvain segue como padrão daqui (RN-07). |
| `--seuil X` | desligado | Limiar de aresta, na escala do índice. Tira as arestas de peso menor ou igual a X e as formas que ficam sem aresta. |

O valor de cada opção entra no `simi/simi_comparison.json` e no
`simi/manifesto_simi.json` só quando difere do padrão. Assim o `run_all.py`
grava os mesmos arquivos de antes, e a ausência da chave quer dizer padrão. No
json, as chaves são `grafo`, `comunidades`, `seuil`, `seuil_warning` e
`seuil_removed_forms`. No manifesto, `grafo`, `comunidades` e `seuil`. O
`report.html` ganha uma linha "Opções da similitude" quando alguma difere.

### Desempate do `--top`

O corte ordena as formas pelo número de UCEs, do maior para o menor. No empate
de frequência, decide a forma em NFC comparada por ponto de código, a mesma
regra do mapa de calor do `run_extras.py`. A comparação não usa locale: `ácido`
vem depois de `zinco`, e `acido` vem antes de `ácido`. Uma forma gravada em NFD
passa à NFC antes da comparação. A normalização é NFC e não NFKC, então a
ligadura `ﬁ` continua uma letra só. Se duas colunas tiverem a mesma forma
depois da NFC, fica a coluna anterior. Entram as N primeiras, e a rede segue a
ordem das colunas da DTM, como antes.

Antes da v1.38 do catálogo de requisitos, o corte usava o `argsort` padrão do
numpy, invertido, que não é estável. Fora do empate o resultado era o mesmo de
agora. No empate na fronteira do corte, a forma que entrava não seguia regra fixa e podia mudar com
o tamanho do vetor, com a versão do numpy e com o processador. A regra nova foi
decidida pelo Dr. Wilson em 17/12/2026 e muda as formas do `--top` quando há
empate no corte. O efeito no corpus do estudo está em
`docs/requisitos/MUDANCAS.md`, entrada v1.38.

### Grafo completo

Vale a mesma regra de positividade da árvore: par de valor
zero ou negativo não vira aresta, e no `binomial_z` o par de z menor ou igual a
0 fica fora. O oficial cria aresta para todo valor diferente de zero (ver
"Índices de associação da similitude (Parte 4)"). Comunidades, layout,
`simi_edges.csv`, PNG e GEXF seguem o grafo escolhido. O cruzamento com o R
(`simi_edges_r.csv` e `mst_edge_jaccard_py_vs_r`) continua a conferir a árvore
máxima inteira, também com o grafo completo e com o limiar. No `corpus_synth`
com `--top 80`, o grafo completo tem 444 arestas entre 39 formas, e o
ForceAtlas2 para no teto de 50.000 iterações sem convergir (com o aviso de
sempre). A rodada leva cerca de 4 segundos, contra 1 segundo com a árvore.

### Limiar de aresta

O `--seuil` está na escala do índice. A interface do IRaMuTeQ pede o limiar em
milésimos fora da coocorrência e divide o valor por 1000 (`PrintRScript.py`,
linhas 981 a 986): 200 na tela com Jaccard equivale a `--seuil 0.2`. Na
coocorrência o valor é o mesmo nos dois.

Segue o `do.simi` do oficial (`simi.R`, linhas 159 a 170). O limiar
atua sobre o grafo escolhido: com a árvore, só sobre as arestas da árvore. Na
árvore, o oficial troca o peso por `1 / w` (coocorrência) ou `1 - w` (demais
índices), tira a árvore e desfaz a troca, e o limiar compara o peso desfeito.
Esse peso pode diferir do original na última casa: `1 / (1 / 49)` vale
49,000000000000007, e a aresta de coocorrência 49 fica com o limiar 49. O
pipeline compara o mesmo peso desfeito (`tree_weight_as_r`), e no grafo
completo, onde o oficial não faz a troca, compara o próprio peso. Sai
toda aresta de peso menor ou igual a X e, depois, toda forma sem aresta,
inclusive a que já estava solta antes do limiar. Se X for igual ou maior que o
maior valor do índice, o oficial troca X por -Inf. Nenhuma aresta sai, as
formas sem aresta saem do mesmo jeito, e o aviso aparece no console (`>>>
AVISO`), no json (`seuil_warning`) e no `report.html`. As formas tiradas somem
do `simi_nodes.csv`, do `simi_edges.csv`, do PNG e do GEXF e ficam listadas em
`seuil_removed_forms`. O `n_forms` continua o número de formas do `--top`. As
comunidades saem do grafo depois do limiar, como no oficial, que as calcula
sobre o grafo já sem as formas tiradas. Com a árvore, cada aresta tirada parte
a rede, e as comunidades seguem os pedaços. Se nenhuma forma ficar no grafo, o
que só acontece quando nenhum par tem índice positivo, a etapa sai com "ERRO:
..." e código 2. No `corpus_synth` com `--top 80`, `--seuil 14` tira 7
arestas da árvore e 5 formas (casa, comer, dor, família e medicamento).

### Edge betweenness

O oficial chama `edge.betweenness.community(g.toplot)` sem o argumento
`weights`, e o `cluster_edge_betweenness` do igraph do R usa então o atributo
`weight` do grafo, que é o valor do índice. Esse peso entra como comprimento da
aresta nos caminhos mínimos: o par mais associado fica mais longe. É o que o R
faz com a chamada do oficial, e o pipeline segue o R. A modularidade que escolhe
o corte do dendrograma é ponderada, com o peso como força. Vale o primeiro corte
de maior modularidade, o de mais comunidades, como no R. Na intermediação
empatada sai a aresta de menor índice. O edge betweenness recebe as arestas na
ordem do `g.toplot` do oficial, a do `graph.adjacency(mode = "lower")`: pela
forma de maior índice e, dentro dela, pela de menor (`edge_order_like_r`). O
`simi_edges.csv` e o Louvain seguem com a ordem de antes. O python-igraph 1.0.0
lê o peso de outro jeito no `community_edge_betweenness`, e por isso o laço de
remoção fica no `labiialex_pipeline/similitude.py`, com o python-igraph só para
a intermediação e a modularidade. O algoritmo não sorteia, e o json traz
`community_restarts` 0 e `community_stability` `null`. A partição, a ordem de
remoção e a modularidade são iguais às do igraph 2.3.1 do R em seis grafos
sintéticos, dois deles com empate de modularidade no corte
(`tests/fixtures/similitude`, arquivos `eb_*`, modularidade com tolerância de
1e-10). A partição também é igual à do `do.simi` refeito no R a partir de sete
matrizes de índice (coocorrência e Jaccard, árvore e grafo completo, arquivos
`mat_*` e `ds_*`), escolhidas entre as que dão a mesma árvore máxima no Python e
no R. No `corpus_synth` com a mesma preparação do `run_all.py` e `--top 80`, o
edge betweenness dá 6 comunidades na árvore (modularidade 0,6916) e 4 no grafo
completo (modularidade 0,2834).

## Rede de uma palavra (Parte 4)

O `--palavra FORMA` do `run_simi.py`, desligado por padrão, monta também a
rede de uma forma, como a opção do IRaMuTeQ 0.8a7. Depois do índice de
associação, ficam só as associações da forma com as demais (`graph.word`,
`Rscripts/simi.R`, linhas 407 a 412) e saem as formas sem associação
(`PrintRScript.py`, linhas 867 a 878). O grafo segue o mesmo `--grafo`,
`--seuil` e `--comunidades` da rede padrão, inclusive o limiar sobre o peso
desfeito na árvore, e o limiar compara com o maior valor da matriz da
palavra, como o oficial. A rede é uma estrela: toda aresta tem a forma
escolhida numa ponta, e a árvore máxima tem as mesmas arestas do grafo
completo. Só o limiar separa os dois.

A forma precisa estar entre as formas do `--top`, escrita como no
`simi_nodes.csv` (minúsculas, com acento). A forma pedida passa a NFC antes da
busca, e a colada de um nome de arquivo do macOS, em NFD, também é achada.
Forma que não aparece na matriz, ou que ficou fora do `--top`, sai com "ERRO:
..." e código 2, antes de gravar qualquer arquivo. O oficial acrescenta a
forma de fora do corte às colunas selecionadas e segue (`PrintRScript.py`,
linhas 753 a 760 e 786 a 794). Aqui a etapa para, porque a rede da palavra
viria de outra seleção de formas que a rede padrão. Forma sem nenhuma associação positiva não para a etapa: o
console avisa com `>>> AVISO`, o json da palavra sai com 0 vizinhos, nenhum
arquivo de grafo da palavra é gravado e o código é 0. O oficial devolve um
grafo sem vértices, também sem erro. Como na rede padrão, só associação
positiva entra (ver "Índices de associação da similitude (Parte 4)").

Os arquivos ficam na pasta `simi/`, ao lado da rede padrão, que não muda:

| Arquivo | Conteúdo |
| --- | --- |
| `simi_palavra_<nome>.json` | Forma, opções, número de vizinhos, grau e força da forma, vizinhos e peso de cada aresta, formas tiradas pelo limiar, comunidades, layout e aviso. |
| `simi_palavra_<nome>_arestas.csv` | Arestas na ordem do `g.toplot` do R (`forma_i`, `forma_j`, `peso`, `coocorrencia`). |
| `simi_palavra_<nome>_nos.csv` | Forma, frequência e comunidade. |
| `simi_palavra_<nome>.png` e `simi_palavra_<nome>.gexf` | Figura e grafo para o Gephi, como os da rede padrão. |

O `<nome>` é a forma sem acento (decomposição NFKD), em minúsculas, com cada
sequência de caracteres fora de a-z e 0-9 trocada por um sublinhado, sem
sublinhado nas pontas e com até 60 caracteres. Uma forma sem letra nem
algarismo vira `forma`. Formas diferentes podem dar o mesmo nome (`ação` e
`acao`), e o json guarda a forma original. A palavra entra no
`simi/manifesto_simi.json` só quando é pedida, e o `report.html` ganha uma
subseção para cada rede de uma palavra da pasta, com as opções dela por
extenso (índice, grafo, comunidades, limiar e número de formas selecionadas
pelo `--top`, o `n_forms` do json). Os arquivos da palavra ficam na pasta
entre rodadas. Quando as opções diferem das da rede padrão, a subseção avisa
que a rede é de outra rodada, e quando a forma não está no `simi_nodes.csv`
atual nem entre as formas tiradas pelo limiar, avisa também.

Vizinhos, grau, força e o peso de cada aresta são iguais aos do igraph 2.3.1
do R, com tolerância de 1e-10, em dez casos (`tests/fixtures/similitude`,
arquivos `pal_*`): coocorrência e Jaccard, árvore e grafo completo, com e sem
limiar, uma forma com um só vizinho e uma sem nenhum. Com o limiar 0,3, a
aresta de Jaccard 0,3 fica na árvore e sai do grafo completo, como no R,
porque o peso desfeito da árvore vale 0,30000000000000004. No `corpus_synth`
com `--top 80`, `--palavra comida` dá 19 vizinhos e força 230 (a soma das
coocorrências).

## Janela, centralidades e exportação da similitude (Parte 4)

### Coocorrência por janela

O `--janela N` do `run_simi.py`, desligado por padrão, troca a co-presença na
UCE pela coocorrência por janela. O IRaMuTeQ 0.8a7 não tem rede por janela na
similitude, e o labiia_lex 1.20.1 trocou a janela pela co-presença por UCE. A
definição daqui é própria do projeto. Duas formas selecionadas coocorrem
quando aparecem a até N posições uma da outra dentro da mesma UCE. A sequência
é a das formas ativas da UCE, na ordem do texto, a mesma de onde a preparação
tira a matriz (`build_dtm`). A preparação não grava essa sequência, e por isso
o `run_simi.py` relê o corpus com o dicionário e as opções do `prepared.json`,
como o `run_lda.py`. Forma ativa fora da seleção (abaixo do `min_freq` ou fora
do `--top`) ocupa a sua posição e não forma par. Assim a distância entre duas
formas não muda com o `--top`. Cada par de ocorrências conta 1, nos dois
sentidos (em `tilo mura tilo`, o par `mura`, `tilo` vale 2 com N = 1), a forma
consigo mesma fica fora e a janela não atravessa UCE.

A contagem vira o peso da aresta. Árvore, grafo completo, limiar, comunidades
e rede da palavra seguem iguais sobre essa matriz, e o cruzamento com o R
confere a árvore máxima dela. A coluna `coocorrencia` do `simi_edges.csv`
continua a co-presença por UCE, e o `peso` passa a ser a contagem por janela.
A janela só aceita `--index cooccurrence`. Os demais índices pedem a tabela
2x2 por UCE, que a janela não tem, e outro índice com `--janela` sai com
"ERRO: ..." e código 2, antes de gravar qualquer arquivo. A pasta sem
`prepared.json` também. O valor entra no `simi_comparison.json` (`janela`), no
`simi/manifesto_simi.json`, com o dicionário em uso, e no json da rede da
palavra só quando é pedido, e o `report.html` o mostra na linha "Opções da
similitude". O `run_all.py` não passa o `--janela`.

A matriz é igual à do laço explícito do R (`r/simi_janela_reference.R`) para
N = 1 e N = 3 num corpus sintético de 6 UCEs (`tests/fixtures/similitude`,
arquivos `janela_*`), que cobre a forma repetida, a distância igual a N e o
par que só se encontraria atravessando UCE. No `corpus_synth` preparado com
`config_med/stopwords.txt`, `--top 80 --janela 3` dá a árvore de peso total
686 entre 39 formas (629 com a co-presença por UCE), com o mesmo peso no R.

### Centralidades

Sempre que a similitude roda, a pasta `simi/` ganha o `simi_centralidades.csv`,
com uma linha por forma do grafo desenhado (árvore ou completo, depois do
limiar), na ordem do `simi_nodes.csv`, que não muda:

| Coluna | Medida | Chamada equivalente no igraph 2.3.1 do R |
| --- | --- | --- |
| `grau` | número de arestas da forma | `degree(g)` |
| `forca` | soma dos pesos das arestas da forma | `strength(g, weights = E(g)$weight)` |
| `intermediacao` | intermediação sem peso, normalizada | `betweenness(g, weights = NA, normalized = TRUE)` |
| `proximidade` | proximidade sem peso, normalizada | `closeness(g, weights = NA, normalized = TRUE)` |
| `autovetor` | autovetor com peso, máximo 1 | `eigen_centrality(g, weights = E(g)$weight)$vector` |

Intermediação e proximidade ignoram o peso. No igraph o peso é comprimento, e
na similitude é similaridade, então a escolha é a topologia. A intermediação
divide pelo número de pares de outras formas, (n - 1)(n - 2) / 2, com n do
grafo inteiro, e fica vazia com menos de 3 formas, onde o igraph dá NaN. A
proximidade segue o igraph 2.3.1 no grafo desconexo: cada forma é medida só
sobre as r formas que alcança, r / soma das distâncias, como se o componente
fosse o grafo inteiro, e a forma isolada fica vazia. O autovetor é o do maior
autovalor da matriz de adjacência ponderada, com o maior valor igual a 1. Fora
desse componente vale 0, onde o igraph dá ruído de 1e-17. Sem arestas vale 1
em todas as formas, como no igraph. Quando dois ou mais componentes empatam
no maior autovalor (diferença relativa até 1e-9), o igraph devolve uma
combinação que muda com a semente do R, às vezes com um componente zerado, e
o cálculo direto daria valores negativos. Aqui cada componente empatado recebe
o seu próprio vetor, com máximo 1, e os demais componentes ficam com 0. O
fixture traz dois casos, dois triângulos intercalados e três componentes
empatados com um quarto de autovalor menor, com o igraph em cinco sementes. O
`scale = TRUE` está obsoleto desde o igraph 2.1.1, que sempre escala.

O cálculo fica em `labiialex_pipeline/similitude_centralidades.py`, com numpy,
sem o python-igraph, e as medidas vão com seis casas. As cinco medidas são
iguais às do igraph 2.3.1 do R, com tolerância absoluta de 1e-10, em dois
grafos sintéticos ponderados, um conexo e um desconexo com forma isolada
(`tests/fixtures/similitude`, arquivos `cent_*`), e em grafos de 1, 2 e 3
formas. O `report.html` mostra as cinco formas de maior intermediação
positiva, com o empate na ordem do arquivo. No `corpus_synth` preparado com
`config_med/stopwords.txt`, com `--top 80`, são hospital (0,6984), pensar
(0,5605), nutricionista (0,4324), remédio (0,4111) e cansaço (0,3784), e o
igraph do R, sobre o `simi_graph.net` da mesma rodada, dá as mesmas medidas
até a sexta casa.

### Pajek e GraphML

Sempre que a similitude roda, a pasta `simi/` ganha também o `simi_graph.net`
(Pajek) e o `simi_graph.graphml` (GraphML), com o grafo desenhado e os mesmos
atributos do GEXF: forma, frequência, comunidade (só quando há comunidades) e
peso da aresta. Diferem do GEXF em duas coisas. Não trazem a posição do layout,
porque são dados e não figura, e por isso não mudam entre máquinas. E são
escritos à mão (`labiialex_pipeline/similitude_exportacao.py`), sem o
networkx, para que o texto não dependa da versão dele nem do lxml. Os dois
saem sem data, com os vértices na ordem do `simi_nodes.csv` e as arestas na
do `simi_edges.csv`.

No Pajek, `*Vertices n` traz uma linha por forma, com o número (de 1 a n), a
forma entre aspas, as coordenadas 0 0 e a forma geométrica `ellipse`, como o
`write_pajek` do networkx, seguidas dos pares `frequencia` e `comunidade`. A
seção de arestas é `*Edges` (`*Arcs` daria grafo dirigido), com o peso sempre
gravado, porque o igraph lê a aresta sem peso como 0 ou NaN. O rótulo do Pajek
não aceita aspas nem quebra de linha, e a forma que as tiver para a etapa com
"ERRO: ..." e código 2 (o tokenizador não produz essas formas). No GraphML, o
peso da aresta se chama `weight`, o único nome que o igraph lê como peso sem
configuração. Os pesos vão com o `repr` do Python, que volta ao mesmo número
na leitura.

Os testes reabrem os dois arquivos com o networkx e conferem formas,
frequência, comunidade e pesos. O `r/simi_exportacao_reference.R` reabre os
mesmos arquivos com o `igraph::read_graph` do R:

```
LC_ALL=en_US.UTF-8 Rscript r/simi_exportacao_reference.R \
    output/MEU/simi/simi_graph.net output/MEU/simi/simi_graph.graphml
```

No `corpus_synth` preparado com `config_med/stopwords.txt`, com `--top 80`, o
igraph 2.3.1 lê nos dois arquivos 39 vértices, 38 arestas e os mesmos pesos do
`simi_edges.csv`, com a forma no nome do vértice (Pajek) e no atributo `forma`
(GraphML).

## Rede de n-gramas (Parte 9)

O `run_extras.py --what ngram_net` monta a rede de bigramas (`--n 2`) ou de
trigramas (`--n 3`) com um índice de associação. Nem o IRaMuTeQ 0.8a7 nem o
`bigram_network.R` do labiia_lex 1.20.1 trazem índice para n-gramas (o 1.20.1
só conta), e a definição abaixo é própria do projeto. O `run_all.py` não chama
esta entrada, e o `report.html` não a mostra.

```bash
$PY run_extras.py --prepared output/MEU --what ngram_net --n 2 --indice g2 \
    --top 30 --min-freq 2
```

A sequência é a mesma do `--what ngrams`: as formas ativas de cada UCE, na
ordem do texto, com janela deslizante que não atravessa UCE. Os arquivos
`extras/bigramas.csv` e `extras/trigramas.csv` não mudam.

### Fórmulas

Bigramas (x seguido de y, a ordem importa). N é o número de posições de
bigrama no corpus (soma, sobre as UCEs, do comprimento menos 1). f(xy) é a
contagem do bigrama, f(x.) quantas vezes x abre um bigrama e f(.y) quantas
vezes y fecha um.

- `pmi` = log2( f(xy) N / ( f(x.) f(.y) ) ).
- `g2` = 2 soma O ln(O / E) sobre a tabela 2x2 abaixo, com logaritmo natural e
  0 ln 0 = 0. E de cada célula é a soma da linha vezes a soma da coluna,
  dividida por N. O valor não é cortado em zero.

| | y na 2ª posição | outra forma na 2ª posição |
| --- | --- | --- |
| x na 1ª posição | O11 = f(xy) | O12 = f(x.) - f(xy) |
| outra forma na 1ª posição | O21 = f(.y) - f(xy) | O22 = N - O11 - O12 - O21 |

Trigramas (x, y, z). N é o número de posições de trigrama (comprimento menos 2,
somado sobre as UCEs). f(x..), f(.y.) e f(..z) contam cada forma na sua
posição (1ª, 2ª e 3ª) dentro das posições de trigrama.

- `pmi` = log2( f(xyz) N² / ( f(x..) f(.y.) f(..z) ) ).
- Não há `g2`, que pediria a tabela 2x2x2. `--n 3 --indice g2` sai com
  "ERRO: ..." e código 2.

### Seleção e rede

O `--indice` aceita `frequencia` (padrão), `pmi` e `g2`. Entram os n-gramas com
frequência a partir do `--min-freq` (padrão 2), para o PMI não dar o maior
valor ao n-grama visto uma vez só. Deles ficam os `--top` (padrão 30) de maior
índice, e o empate se decide pelo n-grama em ordem alfabética (NFC). O rótulo
do CSV e os nós saem em NFC. Os nós são formas. Cada bigrama x y vira a aresta dirigida x para y. Cada trigrama
x y z vira as arestas x para y e y para z, e o valor do índice do trigrama soma
em cada uma, como somam as arestas repetidas por n-gramas diferentes.

### Saídas

| Arquivo | Conteúdo |
| --- | --- |
| `extras/ngram_net_n<n>_<índice>.csv` | `ngrama;frequencia;indice;valor`, do maior índice para o menor, com o valor em seis casas. |
| `extras/ngram_net_n<n>_<índice>.png` | Rede dirigida. ForceAtlas2 com semente 42 sobre os pares ligados, com peso 1, porque o PMI pode ser negativo. A largura da aresta cresce com o peso. |
| `extras/manifesto_extras_ngram_net_n<n>_<índice>.json` | Manifesto da chamada, com `indice` e `min_freq`. |

Sem n-grama na frequência mínima, o CSV sai só com o cabeçalho, o PNG de uma
rodada anterior é apagado e o console mostra um `>>> AVISO`. `--n` fora de 2 e
3 para com "ERRO: ..." e código 2 antes de ler o dicionário, e `--min-freq 0`
ou um `--indice` desconhecido param no `argparse`. Duas rodadas na mesma
máquina gravam os mesmos bytes no CSV e no PNG. As opções novas entram só no
manifesto do `ngram_net`, e o manifesto dos outros subcomandos fica como antes.

### Conferência

Contagens, margens, tabela 2x2, `pmi` e `g2` são iguais aos do laço explícito
do R (`r/ngram_assoc_reference.R`), com tolerância absoluta de 1e-10, num
fixture sintético de 8 UCEs (`tests/fixtures/ngramas`, 24 bigramas e 29
trigramas). O fixture cobre o bigrama raro, o bigrama que só aparece no fim de
UCE, o trigrama repetido e seis pares que só se formariam atravessando UCE. O
`g2` do bigrama `sigm piro` também bate com o cálculo à mão do README do
fixture (13,289257). As mesmas sequências, passadas como UCEs, dão as
contagens do `extras.ngram_counts`, e o CSV da rede traz as mesmas
frequências do `--what ngrams`.

## Corpus colorido por classe (Parte 9)

> Aviso de LGPD: o `extras/corpus_colorido.html` contém o texto de todas
> as UCEs do corpus e as variáveis de cada documento. Ele fica na pasta de
> saída, que deve estar fora do Git (`output/` está no `.gitignore`). Não
> versione, não anexe a relatório e não compartilhe o arquivo. O `run_doctor.py`
> falha quando a pasta de saída está dentro do repositório e fora do
> `.gitignore`, e a mensagem cita este arquivo.

O `run_extras.py --what corpus_colorido` grava o corpus com cada UCE marcada
pela classe da CHD, para ler os trechos de cada classe no contexto do
documento. O IRaMuTeQ 0.8a7 tem a função (`make_colored_corpus`), e o
labiia_lex 1.20.1 tem a versão em HTML com selo de classe. A versão daqui é
reescrita, com regras próprias. O `run_all.py` não chama esta entrada, porque o
arquivo traz o corpus inteiro e só sai a pedido, e o `report.html` não a
mostra.

```bash
$PY run_extras.py --prepared output/MEU --what corpus_colorido
```

A entrada lê só arquivos da pasta preparada: `uce_meta.csv` (ordem das UCEs,
UCI e variáveis), `uce_texts.csv` (texto), `chd/chd_classes.csv` (classe da
coluna `classe_py`) e `chd/rotulos_classes.csv` (rótulo sugerido). Não relê o
corpus nem o dicionário.

O arquivo:

- Abre com o aviso de que contém o texto do corpus e com a legenda: cada
  classe, o rótulo sugerido (ver "Rótulo sugerido das classes (Parte 2)") e o
  número de UCEs, mais as duas categorias à parte.
- Traz uma seção por documento (UCI), na ordem do `uce_meta.csv`, com o
  identificador e as variáveis. Dentro dela, cada UCE na ordem, com o selo em
  texto e o fundo da classe.
- O selo é "Classe N" para a UCE classificada, "Sem classe" para a classe 0
  (UCE que saiu da classificação da CHD) e "Fora da matriz" para a UCE ausente
  do `chd_classes.csv` (sem forma retida). O labiia_lex 1.20.1 junta as duas
  últimas.
- A cor nunca é o único sinal: o selo diz a classe. As classes 1 a 10 usam 10
  cores claras próprias, todas com contraste de pelo menos 4,5:1 contra o
  texto preto (luminância relativa da WCAG 2.x, conferida em teste). A partir
  da classe 11 as cores se repetem, e o selo distingue. "Sem classe" tem fundo
  cinza, e "Fora da matriz" fundo branco com borda tracejada.
- Todo texto do corpus, das variáveis e dos rótulos passa por `html.escape`,
  e um `<` no corpus aparece como texto, nunca como marcação. O IRaMuTeQ
  0.8a7 não escapa o texto.
- É autocontido: CSS embutido, sem JavaScript, sem recurso externo e sem data.
  Duas rodadas gravam os mesmos bytes.

| Arquivo | Conteúdo |
| --- | --- |
| `extras/corpus_colorido.html` | Corpus colorido por classe, com o texto do corpus. Fora do Git. |
| `extras/manifesto_extras_corpus_colorido.json` | Manifesto da chamada, sem texto do corpus. |

O console mostra só o caminho, o total de UCEs e a contagem por selo (Sem classe
e Fora da matriz aparecem mesmo com zero), nunca o texto de uma UCE, e repete o
aviso de que o arquivo não deve ser versionado. Sem o `chd/chd_classes.csv` (CHD
não rodada), ou com coluna faltando num dos CSV lidos, a entrada para com "ERRO:
..." e código 2 antes de gravar. Sem o `chd/rotulos_classes.csv`, segue com um
`>>> AVISO`, e a legenda mostra "sem rótulo sugerido". Quando a CHD é de outra
preparação, a entrada para com "ERRO: ..." e código 2, e o arquivo que já estava
na pasta fica como estava.

A conferência relê o HTML com o `html.parser` da biblioteca padrão do Python e
compara, UCE por UCE, o texto com o `uce_texts.csv` e o selo com o
`chd_classes.csv`, num corpus sintético com `<`, `&` e aspas no texto.

## Associações de palavra-chave por G2 (Parte 9)

O `run_extras.py --what associacoes` lista, para cada termo focal, as formas
da matriz que mais aparecem junto dele, ou mais longe dele, na mesma UCE,
ordenadas pela razão de verossimilhança G2 de Dunning. O IRaMuTeQ 0.8a7 não
tem colocação por G2. A ideia vem do `keyword_associations_analysis.py` do
labiia_lex 1.20.1, reescrita sem copiar código, e a definição abaixo é própria
do projeto. O `run_all.py` não chama esta entrada, e o `report.html` não a
mostra.

```bash
$PY run_extras.py --prepared output/MEU --what associacoes \
    --query criança,alimentação --top 30 --min-freq 2
```

O `--query` recebe de 1 a 6 termos separados por vírgula. Cada termo é
resolvido como no KWIC: a expressão do estudo ("plano de saúde" vira
`plano_de_saúde`), a normalização NFKC, as minúsculas, o lema do dicionário e o
sinônimo do estudo, até chegar à forma que a matriz guarda. A entrada lê o
dicionário da preparação para essa resolução e a matriz do `dtm.csv`, sem
reler o corpus.

### Fórmulas

Unidade: as UCEs da matriz (`dtm.csv`), e N é o número de linhas. Evento:
presença da forma ativa na UCE. Para o foco f e cada outra forma c da matriz:

| | c presente | c ausente | Soma |
| --- | --- | --- | --- |
| f presente | a | b | a + b |
| f ausente | c' | d | c' + d |
| Soma | a + c' | b + d | N |

- `esperado` = (a + b)(a + c') / N, o esperado da célula a.
- `g2` = 2 soma O ln(O / E) sobre as quatro células, com logaritmo natural e
  0 ln 0 = 0. E de cada célula é a soma da linha vezes a soma da coluna,
  dividida por N. O valor não é cortado em zero. A conta é a do `g2_tabela`
  da rede de n-gramas, aplicada a outra tabela.
- `sinal` = `+` quando a >= E (atração, ou independência quando a = E) e `-`
  quando a < E (repulsão), a mesma regra do perfil da CHD.
- `p_valor` = cauda superior da qui-quadrado com 1 grau de liberdade no `g2`,
  igual ao `pchisq(g2, 1, lower.tail = FALSE)` do R. Com esperado menor que 5
  em alguma célula, a aproximação pela qui-quadrado é fraca, e o `p_valor`
  serve para ordenar, não para teste formal.

Diferenças em relação ao labiia_lex 1.20.1: aqui entram os dois sinais, com a
coluna `sinal`, e a repulsão não some. Não há mínimo de UCEs em comum, e o
filtro é pela frequência do colocado. O desempate não usa a contagem conjunta.
Nenhum trecho de UCE é gravado.

### Seleção

Entram os colocados presentes em pelo menos `--min-freq` UCEs (padrão 2), com
os dois sinais. A ordem é de `g2` decrescente, e o empate se decide pela forma
em ordem de ponto de código depois da NFC (a ordem do `sorted` do Python, em
que `zelo` vem antes de `ânimo`). Ficam os `--top` primeiros (padrão 30) de
cada foco.

### Saídas

| Arquivo | Conteúdo |
| --- | --- |
| `extras/associacoes_<foco>.csv` | `foco;colocado;g2;sinal;conjunto;n_foco;n_colocado;n_uce;esperado;p_valor`, com `conjunto` = a, `n_foco` = a + b, `n_colocado` = a + c' e `n_uce` = N. `g2` e `esperado` com seis casas (um zero negativo sai `0.000000`), `p_valor` com seis algarismos significativos. O nome do arquivo usa a forma do foco sem acento, em minúsculas, com o que não é letra nem dígito trocado por sublinhado. |
| `extras/manifesto_extras_associacoes_<foco>.json` | Manifesto do foco, com o mesmo nome do CSV, com `query`, `top` e `min_freq`. Uma chamada que regrava o CSV de um foco regrava também o manifesto dele. |

A figura `extras/associacoes_<foco>.png` mostra até 15 palavras atraídas e 15
afastadas, com p até 0,01. O CSV traz só formas e números, sem texto do corpus, e o
console mostra o caminho, o número de colocados e os 10 de maior `g2` de cada
foco. Termo fora da matriz (stopword, forma suplementar ou palavra ausente do
corpus) dá um `>>> AVISO` e a entrada segue com os outros, e um termo que
repete um foco já resolvido entra uma vez só, com aviso. Foco sem colocado na
frequência mínima grava o CSV só com o cabeçalho, com aviso. Sem `--query`,
com mais de 6 termos, sem nenhum termo na matriz ou com dois focos que dão o
mesmo nome de arquivo (`ação` e `acao`), a entrada para com "ERRO: ..." e
código 2 antes de gravar. Duas rodadas gravam os mesmos bytes no CSV. O
`--min-freq` entra só no manifesto desta entrada e no da rede de n-gramas, e
o manifesto dos outros subcomandos fica como antes.

### Conferência

Contagens, `esperado`, `g2`, `sinal` e `p_valor` de todos os pares são iguais
aos do laço explícito do R (`r/assoc_g2_reference.R`), com tolerância
absoluta de 1e-10, num fixture sintético de 24 UCEs e 10 formas inventadas
(`tests/fixtures/associacoes`). O fixture cobre par com a = 0, colocado em
todas as UCEs do foco, colocado em todas as UCEs (b = 0 e d = 0), a igual a E,
esperado menor que 5 e empate exato de `g2`, inclusive com sinais opostos. O
`g2` também bate com o `scipy.stats.power_divergence` com
`lambda_="log-likelihood"` e com os dois cálculos à mão do README do fixture.

## Candidatos a expressão multipalavra (Parte 9)

O `run_extras.py --what expressoes` sugere expressões multipalavra para o
arquivo do `--expressions` de um estudo novo: bigramas e trigramas de palavras
contíguas do texto que se repetem e começam e terminam em forma ativa, como
"plano de saúde" ou "dor abdominal". O IRaMuTeQ 0.8a7 não detecta candidatos:
aplica o dicionário fixo `expression_pt.txt` e conta segmentos repetidos sem
índice de associação. A ideia de exigir a borda sem palavra vazia vem do
`multiword_candidates.py` do labiia_lex 1.20.1, reescrita sem copiar código,
e a definição abaixo é própria do projeto. O `run_all.py` não chama esta
entrada, e o `report.html` não a mostra.

```bash
$PY run_extras.py --prepared output/MEU --what expressoes --top 30 --min-freq 2
```

A entrada relê o corpus e o dicionário com as opções do `prepared.json`, como
o `--what ngrams`. A lista é sugestão a revisar. Ela só muda resultado quando o
pesquisador passa as expressões que aceitou ao `--expressions` de uma
preparação nova.

### Sequência

Os tokens de superfície de cada UCE (as formas do texto, com as palavras
vazias e com as expressões do estudo e do léxico já fundidas), na ordem do
texto, sem atravessar UCE. A sequência também termina em cada sinal de
pontuação (`.`, `!`, `?`, `;`, `:`, `,`), nas reticências e em cada número:
"tive febre. Dor forte" dá `tive febre` e `dor forte`, nunca `febre dor`. Para
isso o texto da UCE é retokenizado com as expressões do estudo, e os tokens
saem os mesmos da matriz. Quando uma expressão do estudo atravessa
reticências, como o corte em UCEs a funde, a UCE quebra só em pontuação e
número. O marcador de anonimização (forma que começa pelo `--anon-prefix` e
não está no dicionário, como `anonmae`) também encerra a sequência e nunca
entra em candidato. Um token com sublinhado (expressão já fundida, como
`plano_de_saúde`) encerra a sequência e não entra em n-grama. Por isso uma
expressão que o estudo ou o léxico já fundem não reaparece como candidata.
Uma expressão do estudo no formato com tabulação e substituto sem sublinhado
(`load_expressions`) chega como uma forma comum e pode entrar num candidato
maior.

### Diferença para `ngrams` e `ngram_net`

O `--what ngrams` e o `--what ngram_net` contam n-gramas de formas ativas
(lemas): as palavras vazias saem antes, e "plano de saúde" aparece como
`plano saúde`. Aqui a sequência traz as formas de superfície com as palavras
vazias, e "plano de saúde" aparece como está. As fórmulas do `pmi` e do `g2`
são as da rede de n-gramas, aplicadas a esta outra sequência.

### Fórmulas

As contagens são feitas sobre todas as posições de n-grama das sequências,
antes do filtro de borda. N é o número dessas posições, `frequencia` o número
de ocorrências do n-grama e `n_uce` o número de UCEs com ao menos uma
ocorrência. As margens contam cada forma na sua posição, como na rede de
n-gramas.

- Bigramas (x seguido de y): `pmi` = log2( f(xy) N / ( f(x.) f(.y) ) ) e
  `g2` = 2 soma O ln(O / E) sobre a tabela 2x2 da seção "Rede de n-gramas
  (Parte 9)", com 0 ln 0 = 0 e sem corte em zero.
- Trigramas (x, y, z): `pmi` = log2( f(xyz) N² / ( f(x..) f(.y.) f(..z) ) ),
  sem `g2`.

### Seleção

Entram os n-gramas cuja primeira e última forma são ativas (o meio pode ser
palavra vazia, como em "plano de saúde") e com frequência a partir do
`--min-freq` (padrão 2). A ordem é de frequência decrescente, depois `n_uce`
decrescente, depois a expressão em ordem de ponto de código depois da NFC,
como os segmentos repetidos do IRaMuTeQ, que ordenam por frequência. O `pmi` e
o `g2` são colunas para o pesquisador e não decidem a ordem. Ficam os `--top`
primeiros (padrão 30) de cada tamanho.

### Saídas

| Arquivo | Conteúdo |
| --- | --- |
| `extras/expressoes_candidatas.csv` | `expressao;n;frequencia;n_uce;pmi;g2`, bigramas e depois trigramas, na ordem da seleção. `pmi` e `g2` com seis casas (um zero negativo sai `0.000000`), `g2` vazio nos trigramas. |
| `extras/expressoes_candidatas.txt` | Uma expressão por linha, palavras separadas por espaço, na ordem do CSV, no formato do `--expressions`. |
| `extras/manifesto_extras_expressoes_candidatas.json` | Manifesto da chamada, com o mesmo nome dos dois arquivos, com `top` e `min_freq`. |

Para usar a lista, copie o `.txt` para fora da pasta de saída, apague as
linhas que não são expressão do estudo e passe o arquivo ao `--expressions`
de uma preparação nova. O console mostra só os caminhos e o número de
candidatos de cada tamanho, nunca um candidato. Sem candidato na frequência
mínima, o CSV sai só com o cabeçalho, o `.txt` sai vazio e o console mostra um
`>>> AVISO`. Duas rodadas gravam os mesmos bytes. O `--min-freq` entra no
manifesto desta entrada, e o manifesto dos outros subcomandos fica como antes.

Atenção: os candidatos são vocabulário do corpus. Um nome próprio que escapou
da anonimização pode aparecer como bigrama frequente ("joão silva"). Rode a
anonimização antes, revise a lista antes de compartilhar o CSV ou o `.txt` e
deixe os dois na pasta de saída, fora do Git.

### Conferência

Contagens, `n_uce`, `pmi`, `g2` e a marca de borda de todos os bigramas e
trigramas são iguais aos do laço explícito do R (`r/expressoes_reference.R`),
com tolerância absoluta de 1e-10, num fixture sintético de 14 UCEs e 81 tokens
inventados (`tests/fixtures/expressoes`, 35 bigramas e 37 trigramas). O
fixture cobre a marca de quebra (token sem letra), token com sublinhado, token
com letra e algarismo (caso só da função pura, porque o tokenizador do
pipeline não deixa algarismo na forma), trigrama com o meio inativo, borda
inativa, n-grama repetido na mesma UCE, empate de frequência e de `n_uce` e
pares que só se formariam atravessando UCE. O `pmi` de `água limpa` e de
`forte jardim florido` e o `g2` de `vento forte` também batem com os cálculos
à mão do README do fixture. O `.txt` relido pelo `load_expressions` dá as
mesmas expressões do CSV. Em todas as UCEs do `corpus_synth` (com e sem
expressões do estudo) e nos textos do fixture do lema, os tokens das
sequências quebradas são os do `Uce.tokens`. Um corpus inventado de 4
documentos, com o CSV escrito à mão, confere a borda em palavra vazia, a
quebra em pontuação e número e o marcador `anonmae`.

## Resumo extrativo por classe (Parte 9)

> Aviso de LGPD: o `extras/resumo_classes.csv` traz frases literais do
> corpus. Ele fica na pasta de saída, que deve estar fora do Git (`output/`
> está no `.gitignore`). Não versione, não anexe a relatório sem revisar e não
> compartilhe o arquivo. O `run_doctor.py` falha quando a pasta de saída está
> dentro do repositório e fora do `.gitignore`, e a mensagem cita este arquivo.

O `run_extras.py --what resumo` escolhe, em cada classe da CHD, as frases que
melhor representam a classe: frases parecidas com muitas outras frases da
classe e que trazem as formas características dela. O IRaMuTeQ 0.8a7 não tem
resumo, e os segmentos típicos da CHD (`chd/typical_segments.csv`) são o
análogo mais próximo e ficam como estão. A ideia (PageRank sobre a
similaridade entre frases, somado à sobreposição com os termos do alvo) vem do
`extractive_summary.py` do labiia_lex 1.20.1, reescrita sem copiar código, e a
definição abaixo é própria do projeto. O `run_all.py` não chama esta entrada,
e o `report.html` não a mostra.

```bash
$PY run_extras.py --prepared output/MEU --what resumo --frases 3
```

A entrada lê primeiro o `chd/chd_classes.csv` (coluna `classe_py`), o
`chd/characteristic_terms.csv` e o `uce_texts.csv`. Depois relê o dicionário e
o corpus com as opções do `prepared.json`, como o `--what ngrams`, só para
dar a cada frase os lemas ativos com o estado do lema da preparação.

### Tema, frases candidatas e termos

- Tema: cada classe da CHD maior que 0. A classe 0 (UCEs fora da
  classificação) fica fora.
- Termos do tema: as formas de sinal `+` do `characteristic_terms.csv` que
  passam no filtro do rótulo sugerido (sai a forma que começa ou termina com
  sublinhado e a forma só de dígitos), em qui-quadrado decrescente, com o
  empate pela forma em ordem de ponto de código depois da NFC. Ficam as 12
  primeiras depois do filtro: um marcador entre as formas de maior
  qui-quadrado não reduz o tema a 11 termos. O qui-quadrado do arquivo tem
  três casas, e por isso duas formas que o rótulo ordena pelo valor completo
  podem empatar aqui e seguir a ordem da NFC.
- Frases candidatas: as UCEs da classe, na ordem do `uce_texts.csv`, cortadas
  em frases no `.`, `!`, `?`, `;` e na quebra de linha (o `split_sentences`
  do tokenizador). Cada frase recebe os lemas ativos da própria frase, com as
  expressões fundidas, como na matriz. Frase sem lema ativo fica fora, e
  frase de texto idêntico a outra da mesma classe entra uma vez, na primeira
  ocorrência.

### Fórmulas

Para uma classe com n frases candidatas, `A_i` é o conjunto dos lemas ativos
distintos da frase i:

- Similaridade: Dice, `S[i, j] = 2 |A_i ∩ A_j| / (|A_i| + |A_j|)` para i
  diferente de j, com a diagonal zero.
- Transição: `P[i, j] = S[i, j] / soma_k S[i, k]`. A linha de soma zero
  (frase sem lema em comum com as outras) vale `1/n` em todas as colunas,
  inclusive a da própria frase, como no 1.20.1.
- PageRank: `r_0 = 1/n` e `r_t[j] = 0,15/n + 0,85 soma_i P[i, j] r_(t-1)[i]`,
  com 30 iterações, sem critério de parada. A soma do PageRank da classe vale
  1.
- `sobreposicao` = termos do tema presentes em `A_i` / número de termos do
  tema.
- `escore` = `pagerank` + `sobreposicao`.

A ordem é de escore decrescente. O empate exato fica com a frase que vem
antes na ordem do `uce_texts.csv` e, na mesma UCE, com a de menor posição. A
soma do PageRank corre frase a frase, na ordem, para que duas frases de mesmos
lemas empatem bit a bit. Ficam as `--frases` primeiras de cada classe (padrão
3).

Diferenças em relação ao 1.20.1: lá o PageRank corre sobre as frases do
corpus inteiro e cada frase recebe os lemas do segmento inteiro, e assim as
frases do mesmo segmento empatam na similaridade. Aqui o PageRank corre sobre
as frases da classe e cada frase tem os próprios lemas. Lá a frase sem
nenhum termo do alvo é descartada. Aqui ela continua candidata, com
sobreposição 0, e pode entrar no resumo de uma classe pequena, em que o
PageRank de cada frase é alto. Lá os termos casados saem em ordem
alfabética, e aqui na ordem do tema. Lá a frase repetida é tirada depois do
corte, e o alvo pode ficar com menos frases que o pedido. Aqui a repetida sai
antes do corte. O alvo daqui é a classe da CHD, não o tópico da LDA nem a
comunidade do mapa temático. A sobreposição não é dividida pelo tamanho da frase, então frase longa tende a
casar mais termos. O resumo é ponto de partida para a leitura das classes,
não uma interpretação.

### Saídas

| Arquivo | Conteúdo |
| --- | --- |
| `extras/resumo_classes.csv` | `classe;posicao;uce_id;frase;escore;pagerank;sobreposicao;termos_casados`, classes em ordem crescente e frases em ordem de escore, `posicao` de 1 a `--frases` dentro da classe, números com seis casas, `termos_casados` na ordem do tema unidos por ", ". A frase vai entre aspas quando traz `;` ou aspas. Traz texto do corpus. Fora do Git. |
| `extras/manifesto_extras_resumo.json` | Manifesto da chamada, com `frases`, sem texto do corpus. |

O console mostra só o caminho e, por classe, as UCEs, as frases candidatas,
as gravadas e os termos do tema, nunca uma frase, e repete o aviso de que o
arquivo traz texto do corpus. Sem o `chd/chd_classes.csv` ou o
`chd/characteristic_terms.csv` (CHD não rodada), sem o `uce_texts.csv`, com
coluna faltando num dos CSV lidos, com célula não numérica onde se espera
número (a mensagem traz a coluna e o arquivo, sem o valor) ou com UCE de
classe sem texto no
`uce_texts.csv` (CHD de outra preparação, a mensagem traz só a contagem), a
entrada para com "ERRO: ..." e código 2 antes de reler o dicionário e de
gravar. Classe sem termo do tema ou sem frase candidata fica fora do arquivo,
com um `>>> AVISO`. Duas rodadas gravam os mesmos bytes. O `--frases` entra
só no manifesto desta entrada e no do mapa entre tópicos.

### Conferência

`pagerank`, `sobreposicao` e `escore` de todas as frases são iguais aos do
laço explícito do R (`r/resumo_reference.R`), com tolerância absoluta de
1e-10, num fixture sintético de 30 frases já lematizadas em 3 temas, com
palavras inventadas (`tests/fixtures/resumo`). O número de lemas, os termos
casados e a ordem são iguais sem tolerância, inclusive nos dois empates
exatos do fixture e no desempate pela ordem do arquivo, que não é a do
`uce_id`. O fixture cobre a frase isolada (linha de soma zero), a frase com
todos os termos, a frase sem termo e o lema repetido na frase. O PageRank de
duas iterações e um Dice do README do fixture batem com as contas à mão, e o
PageRank de um tema de 40 frases sorteadas é igual, bit a bit, ao de um laço
em Python puro.

## Conceitos com dicionário manual (Parte 9)

O `run_extras.py --what conceitos` agrupa formas em conceitos escolhidos pelo
pesquisador e conta quantas vezes cada conceito aparece e quantas vezes dois
conceitos aparecem perto um do outro na mesma UCE. O IRaMuTeQ 0.8a7 não tem
equivalente. A ideia (dicionário manual de palavra para conceito, janela
deslizante dentro do segmento, par de conceitos com +1 por janela) vem do
modo manual do `cca_analysis.py` do labiia_lex 1.20.1, reescrita sem copiar
código, e a definição abaixo é própria do projeto. O modo automático do 1.20.1,
que sugere conceitos, fica fora. O `run_all.py` não chama esta entrada, e o
`report.html` não a mostra.

```bash
$PY run_extras.py --prepared output/MEU --what conceitos \
    --conceitos conceitos.csv --janela 10
```

### Dicionário de conceitos

O `--conceitos` é um CSV em UTF-8 com o cabeçalho `conceito;termo` e um par
por linha:

```
conceito;termo
Alimentação;comida
Alimentação;merenda
Família;mãe
Família;avó
Cuidado;plano de saúde
```

- Separador `;`. A vírgula vale quando o cabeçalho não tem ponto e vírgula.
  O BOM, se houver, é descartado, e arquivo em RTF ou fora do UTF-8 para com
  erro. Linhas vazias são ignoradas, e células vazias no fim da linha também
  (o Excel as grava).
- O arquivo inteiro passa pela NFKC, como os outros arquivos de
  configuração. O nome do conceito sai em NFKC (que já é NFC), sem espaço nas
  pontas e com as maiúsculas do arquivo, então `m²` vira `m2` e `Dor` e `dor`
  são dois conceitos. O nome não pode ter ponto e vírgula, aspas nem
  caractere de controle (a tabulação inclusive).
- Cada termo vira a forma da matriz como no `--query` das associações:
  forma de busca (NFKC, minúsculas e expressão fundida, então "plano de
  saúde" vira `plano_de_saúde`), depois lema e sinônimo do estudo. Assim
  `Comidas` cai em `comida`, e um sinônimo do `--synonyms` cai no canônico.
- Cada forma entra num conceito só. Dois termos de conceitos diferentes que
  caem na mesma forma param a entrada com "ERRO: ..." e código 2, com os
  números das duas linhas. Dois termos do mesmo conceito que caem na mesma
  forma contam uma vez.
- Termo cuja forma está fora da matriz (forma inativa, abaixo do
  `--min-freq` da preparação ou ausente do corpus) dá um `>>> AVISO` com a
  contagem e os números das linhas, e a análise segue sem ele. Conceito sem
  nenhum termo na matriz dá outro `>>> AVISO` e fica fora das saídas. Sem
  nenhum termo na matriz, a entrada para com erro antes de gravar.

### Regra da janela

A sequência de cada UCE é a dos lemas ativos, na ordem do texto, a mesma que
alimenta a matriz, com o estado do lema da preparação. Todo lema ativo ocupa
uma posição, tenha ou não conceito. Forma inativa (palavra vazia, forma
suplementar, marcador) não ocupa posição. Para uma janela de w lemas
(`--janela`, padrão 10, inteiro de 2 em diante):

- Uma UCE de n lemas tem `n - w + 1` janelas, que começam nas posições 1, 2,
  ... e deslizam de 1 em 1. Com n menor que w, a UCE vale como uma janela só.
  A janela não atravessa UCE.
- Em cada janela vale o conjunto dos conceitos presentes. Cada par de
  conceitos distintos do conjunto ganha 1. Conceito repetido na janela, com o
  mesmo lema ou com lemas diferentes, conta uma vez, e nunca forma par
  consigo mesmo.
- Dois lemas a d posições de distância cabem juntos em alguma janela quando
  d é no máximo w - 1.
- `ocorrencias` de um conceito conta as posições com lema dele, somadas
  sobre as UCEs, e `n_uce` conta as UCEs com pelo menos uma dessas posições.
  Como os termos estão todos na matriz, só as UCEs da matriz contam.
- `n_termos` conta as formas da matriz do conceito, depois da resolução. O
  termo fora da matriz não entra, e dois termos na mesma forma contam uma
  vez.

Diferenças em relação ao 1.20.1: lá o termo é comparado com a palavra do
texto em minúsculas e sem acento, por uma tokenização própria, sem lema, que
descarta palavra de menos de 3 letras, e a janela corre sobre os tokens do
segmento. Aqui o termo passa pelo lema e pelos sinônimos do estudo, o acento
conta, e a janela corre sobre os lemas ativos de cada UCE. Lá o segmento
menor que a janela não tem janela nenhuma, e os pares dele não contam. Aqui a
UCE menor que a janela vale uma janela, e com a janela padrão de 10 lemas
isso alcança boa parte das UCEs, então a rede daqui tende a ter mais pares.
Lá o total de janelas conta só as que têm 2 conceitos ou mais. Aqui o total
do console conta todas. Lá o CSV das
arestas usa vírgula e ordem de peso. Aqui o separador é `;` e o empate segue
a ordem de ponto de código. A rede é descritiva: a contagem de janelas
depende do tamanho da janela e do tamanho das UCEs, e não é teste de
associação.

### Saídas

| Arquivo | Conteúdo |
| --- | --- |
| `extras/conceitos_frequencia.csv` | `conceito;n_termos;ocorrencias;n_uce`, um conceito por linha, em ordem de ponto de código depois da NFC (`âncora` vem depois de `dínamo`, não antes). |
| `extras/conceitos_arestas.csv` | `conceito_a;conceito_b;janelas`, com `conceito_a` antes de `conceito_b` em ordem de ponto de código, só pares com `janelas` > 0, em ordem de `janelas` decrescente e depois dos dois nomes. Sem par, sai só o cabeçalho, com `>>> AVISO`. |
| `extras/conceitos.gexf` | A mesma rede para o Gephi, em GEXF 1.2: um nó por conceito, com o nome como rótulo e nos atributos `forma` e `frequencia` (as ocorrências), e o peso da aresta em `weight` (as janelas). Escrito à mão, sem posição de layout e sem data. |
| `extras/manifesto_extras_conceitos.json` | Manifesto da chamada, com `janela` nos parâmetros e o dicionário em `configuracao.conceitos` (nome, tamanho e SHA-256). |

As saídas trazem só os nomes dos conceitos e números, nunca texto do corpus
nem os termos do dicionário. As figuras são `extras/conceitos_frequencia.png` e
`extras/conceitos_rede.png`. O nome do conceito é escrito
pelo pesquisador: não use nome de pessoa. O console mostra os caminhos, o
número de conceitos, de formas, de pares, de janelas e de UCEs e os avisos
com números de linha do dicionário, nunca um termo, um conceito ou trecho de
UCE. Sem `--conceitos`, com arquivo ausente, com `--janela 1`, sem o
cabeçalho, com linha sem o par, com conceito que tem ponto e vírgula, aspas ou
caractere de controle, com forma em dois conceitos ou sem termo na matriz, a
entrada para com "ERRO: ..." e código 2 antes de gravar.
`--janela` 0, negativo ou não inteiro para no `argparse`. Duas rodadas
gravam os mesmos bytes, e a ordem das linhas do dicionário e a forma Unicode
(NFC ou NFD) dele não mudam as saídas. O `--janela` entra só no manifesto
desta entrada.

### Conferência

Frequências, `n_uce`, arestas e número de janelas, por UCE e no total, são
iguais, sem tolerância, aos do laço explícito do R (`r/conceitos_reference.R`)
nas janelas de 10 e de 3 lemas, num fixture sintético de 16 UCEs de 3 a 15
lemas inventados e 5 conceitos (`tests/fixtures/conceitos`, R 4.4.3). O
fixture cobre a UCE menor que a janela, o conceito repetido na janela, o par
em todas as janelas de uma UCE, a UCE sem conceito, o lema do dicionário que
não aparece, a distância que cabe ou não na janela e a ordem de ponto de
código contra a de idioma. O README do fixture traz contagens à mão. Sobre o
`corpus_synth`, as ocorrências e as UCEs de cada conceito batem com o
`forms.csv` da preparação, as arestas batem com um laço por predicado sobre
os lemas ativos, e um corpus inventado com o fixture do lema confere que a
forma inativa não ocupa posição e que o termo vira o lema.

## Keyness de dois grupos (Parte 9)

O `run_extras.py --what keyness` compara um alvo com o resto das UCEs da
matriz e ordena as formas pelo quanto aparecem mais no alvo (no topo) ou mais
na referência (no fim). O IRaMuTeQ 0.8a7 não tem keyness. A ideia vem do
`keyness_extra.py` e do `keyness_quanteda.R` do labiia_lex 1.20.1, que chamam
o `textstat_keyness` do pacote R `quanteda.textstats`. Aqui a conta é
reescrita em Python, sem copiar código, e dá o mesmo que o `textstat_keyness`
do `quanteda.textstats` 0.97.2 a 1e-10, sem o R na hora de rodar. O
`run_all.py` não chama esta entrada, e o `report.html` não a mostra.

```bash
# alvo: as UCEs da classe 2 da CHD (requer a Parte 2)
$PY run_extras.py --prepared output/MEU --what keyness --classe 2

# alvo: as UCEs com tema = familia no uce_meta.csv
$PY run_extras.py --prepared output/MEU --what keyness \
    --variavel tema --valor familia --medida lr --correcao padrao \
    --min-freq 3 --top 20
```

### Alvo e referência

As duas partes saem das UCEs da matriz (as linhas do `dtm.csv`). Cada chamada
tem um alvo só, dado de um destes dois jeitos:

- `--classe K`: o alvo são as UCEs da classe K na coluna `classe_py` do
  `chd/chd_classes.csv`, e a referência são as outras UCEs da matriz, com as
  da classe 0 (fora da classificação). K vale de 1 em diante, e `--classe 0`
  para no `argparse`. Sem o `chd/chd_classes.csv`, a entrada para com erro.
- `--variavel NOME --valor V`: o alvo são as UCEs com a variável do
  `uce_meta.csv` igual a V, e a referência são as UCEs com outro valor da
  mesma variável. UCE de valor vazio fica fora das duas partes, e o console
  avisa quantas ficaram. Nome, valor e células são comparados depois da NFC,
  e o valor copiado de um arquivo do macOS (NFD) acha as mesmas UCEs.

### Unidade e contagem

A unidade é a ocorrência, como no `textstat_keyness`, e não a presença por UCE
do `dtm.csv`. A entrada relê o corpus e o dicionário com as opções do
`prepared.json` e o estado do lema da preparação (RN-11) e conta, UCE por UCE,
os lemas ativos que são formas da matriz, com o `build_count_matrix` da LDA.
A forma inativa (palavra vazia, suplementar) não conta, e duas grafias com o
mesmo lema somam na mesma forma. Somadas todas as UCEs, a contagem de cada
forma é a `frequencia` do `forms.csv`.

### Fórmulas

Para cada forma, com as ocorrências depois do corte:

| | Forma | Outras formas | Soma |
| --- | --- | --- | --- |
| Alvo | a | c | tN |
| Referência | b | d | rN |
| Soma | a + b | c + d | N |

- Corte: entra a forma com a + b de pelo menos `--min-freq` (padrão 3). tN e
  rN somam as ocorrências das formas que ficaram, como o `dfm_trim` antes do
  `textstat_keyness`, e por isso c = tN - a e d = rN - b.
- `E` = (a + b)(a + c) / N, o esperado de a. O sinal é `+` quando a > E e `-`
  nos outros casos, inclusive quando a = E.
- `lr` (padrão): G2 = 2 soma O ln(O / E + 1e-9) nas quatro células, com o
  esperado de cada célula igual à soma da linha vezes a da coluna, dividida
  por N. O `1e-9` dentro do logaritmo é o do pacote e deixa o G2 cerca de
  4,5e-7 acima do G2 exato (o `g2_tabela` da rede de n-gramas). Quando a = E,
  o resíduo dá -4,5e-7, que o CSV grava como `0.000000`.
- `chi2`: X² = N (|ad - bc| - N delta)² / ((a + b)(c + d)(a + c)(b + d)), com
  delta da correção abaixo.

Correções (`--correcao`):

| Correção | O que faz |
| --- | --- |
| `padrao` | O `correction = "default"` do pacote. Medido no R (`tests/fixtures/keyness`), dá bit a bit o mesmo que `yates` nas duas medidas. |
| `yates` | Yates condicional do pacote: delta = 0,5 só quando \|ad - bc\| >= N / 2 e algum dos quatro esperados é menor que 5, e 0 nos outros casos. No `chi2` entra no numerador. No `lr` cada célula anda 0,5 na direção do esperado. Não é o Yates de sempre, e por isso o `chi2_contingency` do scipy com correção só coincide onde o critério do pacote liga. |
| `nenhuma` | Sem correção. O `chi2` é o de Pearson do `chi2_contingency` do scipy sem correção. |
| `williams` | Só com `--medida lr`: o G2 sem Yates dividido por q = 1 + (N/(a+b) + N/(c+d) - 1)(N/(a+c) + N/(b+d) - 1) / (6N), e q = 1 quando alguma célula é zero. Com `--medida chi2` a entrada para com erro, porque o pacote multiplica a estatística por q em vez de dividir. |

`p_valor` = 1 - F(\|estatística\|), F a distribuição qui-quadrado com 1 grau de
liberdade, a mesma conta do pacote. Até a estatística 40 coincide com a cauda
superior em seis algarismos. Acima de cerca de 50 a subtração perde dígitos,
e a partir de 70,14 o `p_valor` dá exatamente 0. Com esperado menor que 5 a
aproximação pela qui-quadrado é fraca, e o `p_valor` serve para ordenar, não
para teste formal.

A ordem é a do `textstat_keyness` com `sort = TRUE`: estatística decrescente,
com o sinal, e o empate pela forma em ordem de ponto de código depois da NFC
(`zelo` vem antes de `ânimo`).

### Diferença para as especificidades

As especificidades (Parte 3, RN-05) são o método do IRaMuTeQ para o que
distingue uma parte. Usam a lei hipergeométrica de Lafon sobre a tabela forma
por parte, com todas as partes da variável ao mesmo tempo, contam presenças
por UCE e dão o escore em log10 de uma probabilidade exata. O keyness compara
uma parte com o resto numa tabela 2x2 por forma, conta ocorrências e usa uma
estatística assintótica (G2 ou qui-quadrado). Os números de um não se
comparam com os do outro.

### Diferenças para o labiia_lex 1.20.1

- Unidade: lá o `quanteda` tokeniza o texto bruto de cada documento, em
  minúsculas, sem pontuação, número e as palavras vazias do
  `quanteda::stopwords`, e conta formas de superfície. Aqui contam os lemas ativos da
  preparação, com o dicionário, as palavras vazias e os sinônimos do estudo.
- Partes: lá as partes são documentos (UCIs) separados por uma variável, e
  os documentos sem valor ficam fora, como aqui. Aqui são UCEs, e o alvo
  também pode ser uma classe da CHD.
- Medidas: lá há também `exact` (Fisher), e a correção não é escolhida (vale
  o `default`). Aqui há `lr` e `chi2`, com a correção explícita e o mesmo
  padrão.
- Ordem e lado: lá a ordem é pelo valor absoluto do escore, e a direção é do
  alvo quando o escore é maior ou igual a 0. Aqui a ordem é a do pacote, com o
  sinal, e o lado é `alvo` só quando a > E.
- Saídas: lá saem também a figura do `textplot_keyness` e um JSON de resumo,
  e o `top_n` decide as formas da figura e do resumo. Aqui sai o CSV, com
  todas as formas que passam o corte, e a figura, com até 15 de cada lado. O `--top` decide só quantas o
  console mostra.

### Saídas

| Arquivo | Conteúdo |
| --- | --- |
| `extras/keyness_<alvo>.csv` | `forma;estatistica;p_valor;n_alvo;n_referencia;por_milhao_alvo;por_milhao_referencia;lado`, uma linha por forma que passa o corte, na ordem acima. `n_alvo` = a, `n_referencia` = b, `por_milhao_alvo` = a / tN vezes 1 milhão e `por_milhao_referencia` = b / rN vezes 1 milhão. `lado` é `alvo` quando a > E e `referencia` nos outros casos. `estatistica` e as taxas com seis casas, zero sempre sem sinal, `p_valor` com seis algarismos significativos. `<alvo>` é `classe_K` ou `<variavel>_<valor>`, sem acento, em minúsculas, com o que não é letra nem dígito trocado por sublinhado. |
| `extras/manifesto_extras_keyness_<alvo>.json` | Manifesto da chamada, com o mesmo nome do CSV, com `classe`, `variavel`, `valor`, `medida`, `correcao`, `min_freq` e `top`. |

O nome dos dois arquivos depende só do alvo. Rodar o mesmo alvo com outra
medida ou correção regrava os dois, e o manifesto diz qual valeu. Alvos
diferentes podem dar o mesmo nome (`--valor F` e `--valor f`, ou `família` e
`familia`): a segunda chamada regrava os dois arquivos e mostra um
`>>> AVISO`. O manifesto grava a variável e o valor em NFC. O CSV traz só formas e números, sem texto do corpus. O console mostra
o caminho, as UCEs e as ocorrências de cada parte, o número de formas no CSV e
abaixo do corte e até `--top` formas de cada lado (padrão 20), e avisa que as
formas são vocabulário do corpus e podem trazer nome próprio que escapou da
anonimização. Sem alvo, com os dois alvos, com variável sem valor ou valor sem
variável, com variável fora do `uce_meta.csv`, com alvo ou referência sem UCE
da matriz, com o corte que deixa uma das partes sem ocorrência ou uma forma
só, com UCE da matriz que o corpus relido não produz ou com
`--medida chi2 --correcao williams`, a entrada para com "ERRO: ..." e código 2
antes de gravar. Duas rodadas gravam os mesmos bytes, e a ordem das linhas do
`chd_classes.csv` e do `uce_meta.csv` não muda o CSV. Os padrões do keyness
(`--top 20` e `--min-freq 3`) valem só nele: os outros subcomandos seguem com
30 e 2, e as opções `classe`, `variavel`, `valor`, `medida` e `correcao` só
entram no manifesto do keyness.

### Conferência

Estatística, `p_valor`, contagens e ordem são iguais às do `textstat_keyness`
do `quanteda.textstats` 0.97.2 (com `quanteda` 4.4, R 4.4.3), com tolerância
absoluta de 1e-10, nas oito combinações de medida e correção do fixture
`tests/fixtures/keyness` (`r/keyness_reference.R`, 24 UCEs sintéticas em dois
grupos, 14 formas inventadas). O fixture monta o `dfm` direto das contagens,
sem tokenizar texto, e cobre forma só no alvo, forma só na referência, formas
abaixo do corte e uma no limite, empate exato de estatística, a = E e formas
com o Yates ligado e desligado. O README do fixture traz a leitura do
`keyness.cpp` do pacote e a medida de que o `default` equivale ao `yates`.
O `chi2` sem correção também bate com o `chi2_contingency` do scipy, o `chi2`
com Yates bate com ele nas formas em que o critério do pacote liga, e o G2 sem
correção fica a menos de 1e-6 do `g2_tabela` exato. Sobre o `corpus_synth`,
as contagens por classe e por tema batem com um laço sobre os lemas ativos de
cada UCE, a soma de todas as UCEs bate com o `forms.csv`, e um corpus
inventado com o fixture do lema confere que a forma inativa não conta e que
duas grafias do mesmo lema somam juntas. O `chi2` sem correção por classe
também bate com o scipy. Testes em `tests/test_keyness.py` e
`tests/test_run_extras.py`.

## PPMI dos pares de formas (Parte 9)

O `run_extras.py --what ppmi` mede, para cada par de formas da matriz, o
quanto as duas aparecem juntas na mesma UCE além do que o acaso daria, pelo
PPMI (PMI positivo). O IRaMuTeQ 0.8a7 não tem PMI de par de formas. A ideia
(coocorrência por UCE e PPMI com suavização do contexto) vem do
`association_metrics.py` do labiia_lex 1.20.1, reescrita sem copiar código. A
coocorrência é a mesma da `fcm` do pacote R `quanteda` 4.4, conferida no
fixture, e o pipeline não chama o R. A entrada lê só o `dtm.csv` da
preparação, sem o dicionário e sem o corpus. O `run_all.py` não chama esta
entrada, e o `report.html` não a mostra.

```bash
$PY run_extras.py --prepared output/MEU --what ppmi
$PY run_extras.py --prepared output/MEU --what ppmi \
    --alpha 0.75 --min-cooc 2 --top 200
```

### Fórmula

B é a matriz de presença UCE x forma do `dtm.csv` (0 ou 1). A coocorrência é
C = BᵀB com a diagonal zerada: C_ij conta as UCEs com as formas i e j.
`total` soma todas as entradas de C, as duas metades. Para o par (i, j):

- p_ij = C_ij / total (o `total` se cancela no PMI, porque p_ij / p_i =
  C_ij / soma da linha i);
- p_i = (soma da linha i de C) / total;
- p_j = (soma da coluna j de C)^alpha / soma sobre k de (soma da coluna k de
  C)^alpha;
- PMI = log2(p_ij / (p_i p_j)) e PPMI = max(0, PMI).

O par sem coocorrência (C_ij = 0) tem PMI -Inf e não entra. A forma que não
divide UCE com nenhuma outra (linha de soma zero) fica fora da conta, sem
divisão por zero, e o console avisa quantas são.

### Suavização do contexto

O `--alpha` eleva a soma de cada coluna antes de normalizar p_j. Com alpha
menor que 1, a potência comprime as somas, a forma rara ganha fatia maior de
p_j e o PPMI dos pares em que ela é a `forma_b` cai. O padrão é 0,75, o do
1.20.1. O valor aceito é um real maior que 0 e no
máximo 1. Com 1 não há suavização. Como p_i usa a linha e p_j a coluna
suavizada, com alpha menor que 1 o PPMI de (i, j) difere do de (j, i). Por
isso o par tem orientação fixa: `forma_a` vem antes de `forma_b` em ordem de
ponto de código depois da NFC, e só esse lado (o triângulo superior) entra.

### Seleção e ordem

Entram os pares com PPMI > 0 (estrito: PMI exatamente 0 fica fora) e com
C_ij de pelo menos `--min-cooc` (padrão 2). A ordem é PPMI decrescente,
coocorrência decrescente, `forma_a` e `forma_b` em ordem de ponto de código
(`zarpa` vem antes de `ânfora`). Ficam os `--top` primeiros (padrão 200 nesta
entrada). Ordem e cortes usam o valor exato, não o arredondado do CSV.

### Diferença para o PMI da rede de n-gramas

O `pmi` da rede de n-gramas (RN-25) conta posições de bigrama ou trigrama na
sequência de lemas ativos, com cada forma na sua posição, não corta em zero e
não suaviza. O PPMI daqui conta UCEs com as duas formas em qualquer posição,
sem ordem entre elas, corta em zero e suaviza o contexto. Os números de um
não se comparam com os do outro.

### Diferenças para o labiia_lex 1.20.1

- Saída: lá o PPMI não grava arquivo próprio. Serve de alternativa no mapa
  temático e num resumo de 20 pares da interface. Aqui sai o CSV com o
  manifesto.
- Orientação do par: lá o triângulo superior segue a ordem das colunas da
  matriz, e com alpha menor que 1 o valor de um par muda com essa ordem. Aqui
  a orientação é a do ponto de código depois da NFC, e a ordem das linhas e
  das colunas do `dtm.csv` não muda o resultado.
- Desempate: lá a ordem é PPMI e coocorrência decrescentes, sem a forma. Aqui
  `forma_a` e `forma_b` decidem o empate, e a ordem se repete.
- Entrada: lá qualquer contagem maior que 0 vira 1. Aqui o `dtm.csv` já é de
  presença, e valor fora de 0 e 1 para com erro.
- Opções: lá o alpha não é conferido. Aqui fora de (0, 1] para com erro.
- Colunas: lá o par guarda só o PPMI. Aqui o CSV traz também o PMI, que nos
  pares gravados é igual ao PPMI.

Os padrões `alpha` 0,75, `min_cooc` 2 e `top_n` 200 são os mesmos.

### Saídas

| Arquivo | Conteúdo |
| --- | --- |
| `extras/ppmi_pares.csv` | `forma_a;forma_b;coocorrencia;ppmi;pmi`, com `;`, UTF-8 e LF, um par por linha na ordem acima. `coocorrencia` = C_ij, `ppmi` e `pmi` com seis casas. Sem par que passe, só o cabeçalho. |
| `extras/manifesto_extras_ppmi_pares.json` | Manifesto da chamada, com o mesmo nome do CSV, com `alpha`, `min_cooc` e `top`. |

A figura `extras/ppmi_pares.png` mostra até 60 pares. O CSV traz só formas e
números, sem texto do corpus. O console mostra o caminho, o número de UCEs, de formas, de pares com coocorrência, de
pares que passam os cortes e de pares gravados, e os 10 primeiros pares, e
avisa que as formas são vocabulário do corpus e podem trazer nome próprio que
escapou da anonimização. Sem par que passe (matriz com uma forma, sem UCE,
sem coocorrência ou com `--min-cooc` acima de toda coocorrência), o CSV sai só
com o cabeçalho e `>>> AVISO`, com código 0. Com `--alpha` fora de (0, 1],
sem o `dtm.csv`, com ele vazio ou ilegível, com célula que não é inteiro ou
fora de 0 e 1, ou com a mesma forma em duas colunas (igual no cabeçalho ou
depois da NFC), a entrada para com "ERRO: ..." e
código 2, antes de gravar e sem criar a pasta `extras/`. `--min-cooc 0`,
`--top 0` e `--alpha` que não é número param no `argparse`. Duas rodadas
gravam os mesmos bytes, e a ordem das linhas e das colunas do `dtm.csv` e a
forma Unicode dos nomes (NFC ou NFD) não mudam o CSV. O padrão `--top 200`
vale só nesta entrada (os outros subcomandos seguem com 30), e `alpha` e
`min_cooc` só entram no manifesto do PPMI.

### Conferência

Coocorrência, PMI e PPMI são iguais aos do `r/ppmi_reference.R`, com
tolerância absoluta de 1e-10 e a coocorrência exata, nos 66 pares do
triângulo superior do fixture `tests/fixtures/ppmi` (24 UCEs sintéticas, 12
formas inventadas com acento, R 4.4.3, `quanteda` 4.4), com alpha 0,75 e 1.
O script obtém a coocorrência pela `quanteda::fcm(x, context = "document",
count = "boolean", tri = FALSE)` e confere que ela é igual a BᵀB fora da
diagonal. Na versão 4.4 a `fcm` já põe 0 na diagonal (soma das entradas 400,
contra 506 de BᵀB, cuja diagonal soma 106). O PMI -Inf dos 20 pares sem
coocorrência também é igual. O fixture cobre par sem coocorrência, par com
coocorrência 1 e PPMI positivo que só o `--min-cooc` tira, par na borda do
corte, forma em todas as UCEs, empate exato de PPMI com a mesma coocorrência
(com desempate por `forma_a` em ponto de código, contra a ordem de
localidade) e com coocorrência diferente. Com os padrões, passam 30 pares nos
dois alphas. Os testes também cobrem um par com PMI exatamente 0, que fica
fora, a forma sem coocorrência e a matriz sem par. Testes em
`tests/test_ppmi.py` e `tests/test_run_extras.py`.

## Mapa entre tópicos da LDA (Parte 9)

> Aviso de LGPD: com a LDA por UCE, o `extras/mapa_topicos_frases.csv` traz
> frases literais do corpus. Ele fica na pasta de saída, que deve estar fora
> do Git (`output/` está no `.gitignore`). Não versione, não anexe a
> relatório sem revisar e não compartilhe o arquivo. O `run_doctor.py` falha
> quando a pasta de saída está dentro do repositório e fora do `.gitignore`,
> e a mensagem cita este arquivo.

O `run_extras.py --what mapa_topicos` põe os tópicos da LDA num plano: dois
tópicos com vocabulário parecido ficam perto, e o círculo de cada tópico tem
área proporcional à fatia do corpus que ele cobre. Com a LDA por UCE, grava
também as frases que melhor representam cada tópico. O IRaMuTeQ 0.8a7 não tem
LDA. A ideia (o mapa do LDAvis, de Sievert e Shirley, 2014) vem do
`lda_intertopic.py` do labiia_lex 1.20.1, reescrita sem copiar código, e a
página HTML interativa de lá fica fora. A definição abaixo é própria do
projeto. O `run_all.py` não chama esta entrada, e o `report.html` não a
mostra.

```bash
$PY run_lda.py    --prepared output/MEU --k 4 --level uce
$PY run_extras.py --prepared output/MEU --what mapa_topicos --frases 3
```

A entrada lê a pasta `lda/` da última LDA: o `lda_phi.csv`, o
`lda_theta.csv`, o `_counts.csv` (a matriz documento x forma que a LDA
recebeu) e o `lda_comparison.json` (nível, K e número de documentos). Confere
que os quatro são da mesma rodada antes de calcular. Uma LDA de antes desta
versão não grava o phi e o theta, e o `run_lda.py` precisa rodar de novo.

### Fórmulas

Para phi (tópico x forma, linhas somando 1), theta (documento x tópico) e os
tokens ativos de cada documento (a soma da linha no `_counts.csv`):

- Corte: todo peso de phi menor que `EPS` = 1e-12 vira `EPS`, sem
  renormalizar. Sem o corte, a forma de peso zero daria ln(0).
- Distância: a divergência de Jensen-Shannon, sem tirar a raiz, com
  logaritmo natural. Para os tópicos p e q, com m = (p + q)/2,
  `js` = 0,5 soma p ln(p/m) + 0,5 soma q ln(q/m), cortada em zero por baixo.
  Dois tópicos iguais têm `js` 0, e o maior valor possível é ln 2.
- Coordenadas (PCoA): com D a matriz dos `js` e J = I - 1/K, B = -1/2 J
  (D * D) J, a dupla centralização de D ao quadrado, elemento a elemento.
  Dos autovalores de B (decomposição simétrica, `numpy.linalg.eigh`) ficam os
  dois maiores, e a coordenada de cada eixo é o autovetor de norma 1 vezes a
  raiz do autovalor. Autovalor abaixo de 1e-12 vira 0, e o eixo fica em 0. A
  divergência sem raiz não é uma distância euclidiana, então B pode ter
  autovalor negativo, que não entra nos dois eixos.
- Sinal: o sinal de um autovetor é arbitrário e muda entre bibliotecas. Em
  cada eixo, a coordenada de maior valor absoluto exato fica positiva, com o
  empate no tópico de menor número.
- K = 1 (só em pasta de versão anterior, porque o `--k` começa em 2): o tópico
  fica em (0, 0), sem distância. K = 2: os tópicos ficam em (d/2, 0) e (-d/2,
  0), com d o `js` do par, a mesma regra em conta exata (o empate do pivô vai ao
  tópico 1).
- Proporção: `freq_k` = soma sobre os documentos de theta[d, k] vezes os
  tokens do documento, cortada em `EPS` por baixo, e `proporcao` =
  `freq_k` / soma das `freq`. As proporções somam 1.
- Rótulo: os 3 termos de maior peso exato em phi, com o empate pela forma em
  ordem de ponto de código depois da NFC (`zênite` antes de `ânzio`), unidos
  por ", ". São as 3 primeiras formas do `lda_topics_py.csv` do tópico, salvo
  empate.

### Frases representativas

Só com a LDA por UCE (`--level uce`, o do `run_all.py`). Cada UCE pertence ao
tópico dominante, o de maior theta exato, com o empate no menor tópico (o
mesmo do `lda_doc_topics.csv`). As frases candidatas de um tópico são as das
UCEs dele, na ordem do `uce_texts.csv`, e os termos do tema são os 12 termos
de maior peso do tópico em phi. Daí em diante vale o resumo extrativo (RN-31,
ver "Resumo extrativo por classe (Parte 9)"): o corte em frases, os lemas
ativos de cada frase com o estado do lema da preparação, o Dice, o PageRank
entre as candidatas do tópico, a sobreposição, o escore e a ordem. Ficam as
`--frases` primeiras de cada tópico (padrão 3). Para dar os lemas às frases, a
entrada relê o dicionário e o corpus com as opções do `prepared.json`. Tópico
sem frase candidata fica fora do arquivo, com `>>> AVISO`.

Com a LDA por UCI (`--level uci`, o padrão do `run_lda.py`), o documento é a
entrevista inteira e não há frase representativa: o mapa sai, o dicionário e
o corpus não são relidos, o console avisa com `>>> AVISO` e o arquivo das
frases de uma rodada anterior sai da pasta, com outro `>>> AVISO`. Uma pasta
no lugar desse arquivo para a entrada com `ERRO:` antes de gravar.

### Diferenças para o labiia_lex 1.20.1

- Entrada: lá o phi é renormalizado e, sem a matriz do modelo, estimado pelos
  termos ou por theta e a matriz. Aqui o phi do `lda_phi.csv` precisa somar 1
  em cada linha (tolerância de 1e-9), e o que não soma para com erro. Lá, sem
  o tamanho dos documentos, a proporção usa a média de theta. Aqui o tamanho
  vem do `_counts.csv`, e a falta dele para com erro.
- K = 2: lá o tópico 1 fica em (-d/2, 0). Aqui fica em (d/2, 0), pela regra do
  sinal, para haver uma regra só.
- Autovalor: lá só o autovalor negativo vira 0. Aqui o abaixo de 1e-12 também,
  para que o ruído numérico (cerca de 1e-17) não vire coordenada de 3e-9.
- Rótulo: lá a página interativa ordena os termos pela relevância do LDAvis,
  com lambda. Aqui o rótulo usa só o peso em phi, e a página não existe.
- Frases: lá o PageRank corre sobre as frases do corpus inteiro, e as
  candidatas de um tópico são todas as frases. Aqui as candidatas são as
  frases das UCEs do tópico dominante, e o PageRank corre entre elas, como no
  resumo por classe.

### Saídas

| Arquivo | Conteúdo |
| --- | --- |
| `extras/mapa_topicos.csv` | `topico;x;y;proporcao;rotulo`, um tópico por linha em ordem crescente, números com seis casas. |
| `extras/mapa_topicos_distancias.csv` | `topico_a;topico_b;js`, cada par uma vez, com `topico_a` < `topico_b`, `js` com seis casas. Com K = 1, só o cabeçalho. |
| `extras/mapa_topicos.png` | Os tópicos no plano dos dois eixos, círculo de área proporcional à `proporcao`, com o número e o rótulo do tópico. |
| `extras/mapa_topicos_frases.csv` | Só com a LDA por UCE. `topico;posicao;uce_id;frase;escore;pagerank;sobreposicao;termos_casados`, as colunas do resumo por classe com o tópico no lugar da classe. Traz texto do corpus. Fora do Git. |
| `extras/manifesto_extras_mapa_topicos.json` | Manifesto da chamada, com `frases`, sem texto do corpus. O dicionário aparece com `fonte` `em uso` só com a LDA por UCE. |

O console mostra os caminhos, o número de tópicos, de documentos e de pares
e, por tópico, a proporção e as duas coordenadas, mais as UCEs, as frases
candidatas e as gravadas de cada tópico, nunca uma frase nem um rótulo.
Avisa que os rótulos são formas do corpus e podem trazer nome próprio que
escapou da anonimização e que o arquivo das frases traz texto do corpus. Sem
a pasta `lda/` ou sem um dos quatro arquivos, com um deles vazio, fora do
UTF-8, com cabeçalho diferente (inclusive coluna repetida) ou com célula não
numérica, com phi ou theta degenerados (par repetido depois da NFC, par
faltando, peso negativo ou não finito, linha que não soma 1), com arquivos de
rodadas diferentes ou, com a LDA por UCE, sem o `uce_texts.csv` ou com UCE da
LDA sem texto, a entrada para com "ERRO: ..." e código 2, antes de reler o
dicionário e de gravar e sem criar a pasta `extras/`. A mensagem não traz
forma, frase nem identificador de documento. Duas rodadas gravam os mesmos
bytes, figura inclusive, e a ordem das linhas e a forma Unicode das formas
(NFC ou NFD) não mudam o mapa. O `--frases` entra só nos manifestos desta
entrada e do resumo.

O mapa é exploratório, como a LDA (ver "Limitações conhecidas"): a posição
depende da semente e do K, e dois eixos resumem só parte das distâncias.
Leia as distâncias no CSV antes de interpretar a figura.

### Conferência

`js`, coordenadas, proporção e rótulo são iguais aos do
`r/mapa_topicos_reference.R`, com tolerância absoluta de 1e-13 no `js` e de
1e-10 nas coordenadas e na proporção, e o rótulo sem tolerância, num fixture
sintético de 5 tópicos, 12 formas inventadas com acento e 14 documentos
(`tests/fixtures/mapa_topicos`, R 4.4.3, só o R base). O script calcula o
`js` por laço explícito e as coordenadas pelo `stats::cmdscale(D, k = 2)`,
que recebe D e o eleva ao quadrado por dentro, e confere o `cmdscale` contra
a dupla centralização feita à mão. A tolerância de 1e-13 separa o corte em
`EPS` da convenção 0 ln 0 = 0, que muda cada `js` em 6e-11 a 1,2e-10. O
fixture cobre dois tópicos idênticos (`js` zero exato), peso zero de um lado e
dos dois, empate de peso no rótulo, autovalor negativo e um par conferido à
mão termo a termo. Os testes também cobrem a regra do sinal com o eixo negado,
K = 1, K = 2 e o autovalor dos dois lados do limiar. Testes em
`tests/test_lda_mapa.py`, `tests/test_run_lda.py` e
`tests/test_run_extras.py`.

## Mapa temático (Parte 9)

O `run_extras.py --what mapa_tematico` agrupa as formas mais frequentes em
temas pela coocorrência na UCE e põe cada tema num diagrama estratégico: o
eixo x mede o quanto o tema se liga aos outros (centralidade) e o eixo y o
quanto as formas do tema se ligam entre si (densidade). O IRaMuTeQ 0.8a7 não
tem mapa temático. A rede de coocorrência pelo índice de equivalência, as
comunidades e as fórmulas das duas medidas vêm do `thematic_map_analysis.py`
do labiia_lex 1.20.1, reescrito sem copiar código. O diagrama estratégico, com
os quatro quadrantes, e a ideia de centralidade e densidade vêm de Callon,
Courtial e Laville (1991,
[doi:10.1007/BF02019280](https://doi.org/10.1007/BF02019280)). A definição
abaixo é própria do projeto. A entrada lê só o `dtm.csv` da preparação, sem o
dicionário e sem o corpus. O `run_all.py` não chama esta entrada, e o
`report.html` não a mostra.

```bash
$PY run_extras.py --prepared output/MEU --what mapa_tematico
$PY run_extras.py --prepared output/MEU --what mapa_tematico \
    --top 120 --min-cooc 2 --max-arestas 400 --resolucao 0.5
```

### Fórmulas

B é a matriz de presença UCE x forma do `dtm.csv` (0 ou 1), com as formas em
NFC. Para a forma i, c_i é o número de UCEs com a forma, e para o par (i, j),
c_ij é o número de UCEs com as duas.

- Nós: as `--top` formas de maior c_i (padrão 120 nesta entrada), com o
  empate pela forma em ordem de ponto de código (`zulfo` antes de `zárdio`).
  A forma sem aresta continua no grafo.
- Arestas: os pares de nós com c_ij de pelo menos `--min-cooc` (padrão 2),
  com peso E = c_ij² / (c_i c_j), o índice de equivalência, que vai de 0 a 1
  e vale 1 quando as duas formas aparecem sempre juntas. A conta usa produto
  inteiro e uma divisão, e dois pares com a mesma razão empatam bit a bit. A
  ordem é E decrescente, c_ij decrescente, `forma_a` e `forma_b` em ordem de
  ponto de código, e ficam as `--max-arestas` primeiras (padrão 400). Ordem e
  cortes usam o valor exato, não o arredondado do CSV.
- Comunidades: o `louvain_communities` do `networkx`, com o peso E, a
  `--resolucao` (padrão 0,5) e a semente 42. O grafo recebe primeiro todos os
  nós, em ordem de ponto de código, porque o Louvain do `networkx` sorteia
  sobre a ordem dos nós: numa matriz sorteada de 150 formas, 30 ordens dos
  nós deram 26 partições, e com os nós em ordem deram uma. As arestas entram
  depois, também em ordem de ponto de código, o que fixa a ordem dos
  vizinhos de cada nó. Com os nós em ordem, 30 ordens das arestas deram a
  mesma partição, e a ordem das arestas fica por defesa. As comunidades são
  numeradas por tamanho decrescente e, no empate, pela menor forma em ordem
  de ponto de código.
- Centralidade = 10 x a soma de E das arestas com uma ponta na comunidade e
  a outra fora.
- Densidade = 100 x a soma de E das arestas com as duas pontas na
  comunidade / o número de formas da comunidade.
- Rótulo: as 2 formas de maior c_i da comunidade, com o empate pela forma.

Os nomes das duas medidas e o diagrama vêm de Callon, Courtial e Laville
(1991, páginas 163 e 164). Lá a centralidade é a média dos seis primeiros elos
externos do tema (ou a soma dos quadrados de todos), a densidade é a média dos
elos internos, e o diagrama usa a ordem das duas medidas, sem fatores. As
fórmulas usadas aqui, com os fatores 10 e 100 e a divisão pelo número de
formas, vêm do `thematic_map_analysis.py` do labiia_lex 1.20.1, que as chama
de medidas de Callon, embora o artigo de 1991 não traga esses fatores. O
1.20.1 atribui ao `thematicMap` do bibliometrix (Aria e Cuccurullo, 2017,
[doi:10.1016/j.joi.2017.08.007](https://doi.org/10.1016/j.joi.2017.08.007))
outras escolhas: o rótulo por frequência e PageRank, a frequência mínima do
termo (`min_theme_freq`) e os quadrantes pelos ranks. Aqui o rótulo e o
quadrante são outros (ver "Diferenças para o labiia_lex 1.20.1"). Os fatores
10 e 100 são constantes e não mudam o quadrante. A soma dos elos externos no
lugar da média dos seis primeiros, e a divisão pelo número de formas no lugar
do número de elos internos, mudam os valores e podem mudar o quadrante em
relação ao artigo de 1991. O Dr. Wilson decidiu em 18/12/2026 manter as
fórmulas do 1.20.1.

### Quadrantes pela mediana

Só as comunidades de 2 formas ou mais entram no diagrama. A comunidade de 1
forma, com ou sem aresta, fica fora do diagrama e das medianas e aparece só
no `mapa_tematico_nos.csv`. Para cada medida, a mediana é o valor do meio
entre as comunidades do diagrama, ou a média dos dois do meio quando o número
é par. A comunidade com a medida maior que a mediana fica acima, e com a
medida menor fica abaixo:

| Quadrante | Centralidade | Densidade | Leitura |
| --- | --- | --- | --- |
| motor | acima | acima | tema desenvolvido e ligado aos outros |
| básico | acima | abaixo | tema transversal, pouco desenvolvido |
| especializado | abaixo | acima | tema desenvolvido e isolado |
| periférico | abaixo | abaixo | tema emergente ou em declínio |

A comunidade em cima de uma das medianas, na comparação com seis casas, sai
como `sem quadrante` no CSV, na figura e no texto. Com número ímpar de
comunidades, ao menos uma fica assim em cada eixo: com 3, no máximo duas têm
quadrante. Com a mesma centralidade ou a mesma densidade em todas, nenhuma tem
quadrante. Até a versão 1.64 do catálogo de requisitos, o CSV contava a
igualdade como acima. O quadrante é posição relativa às medianas do próprio
corpus e não se compara entre corpora.

### Diferença para as comunidades da similitude

A similitude (Parte 4) usa o Louvain do `igraph`, com 20 reinícios, sobre a
árvore máxima ou o grafo completo e com o índice escolhido em `--index`. O
mapa temático usa o Louvain do `networkx`, com uma semente, sobre as arestas
pelo índice de equivalência. Os dois grafos e os dois algoritmos são
diferentes, e a partição de um pode não ser a do outro, mesmo com as mesmas
formas. A similitude não muda.

### Diferenças para o labiia_lex 1.20.1

- Quadrante: lá a posição usa a média dos ranks de centralidade e densidade.
  Aqui usa a mediana de cada medida, e a igualdade fica sem quadrante.
- Ilhas: lá arestas extras religam as partes do grafo sem ligação entre si,
  e a forma sem aresta sai do grafo. Aqui não há religação, e a forma sem
  aresta vira comunidade de 1 forma, fora do diagrama.
- Formas: lá entram as formas das arestas escolhidas, com teto de nós, e,
  sem par na coocorrência mínima, o mapa recorre à coocorrência 1 e depois a
  uma janela de palavras. Aqui as formas são as `--top` de maior c_i, e sem
  par a entrada para com erro.
- Rótulo: lá as palavras do rótulo combinam a frequência no tema e o
  PageRank, como no bibliometrix. Aqui são as 2 formas de maior c_i.
- Saídas: lá o mapa grava também frases representativas, documentos por tema
  e temas por categoria. Aqui ficam de fora, e nenhuma saída traz texto do
  corpus.
- Ordem: lá as arestas entram no grafo na ordem do ranking. Aqui nós e
  arestas entram em ordem de ponto de código depois da NFC, e a ordem das
  linhas e das colunas do `dtm.csv` não muda o resultado.

O índice de equivalência, `min_cooc` 2, `top_edges` 400, a resolução 0,5, a
semente 42 e os fatores 10 e 100 são os mesmos.

### Saídas

| Arquivo | Conteúdo |
| --- | --- |
| `extras/mapa_tematico_comunidades.csv` | `comunidade;n_formas;centralidade;densidade;quadrante;rotulo;formas`, uma comunidade do diagrama por linha, em ordem numérica. `rotulo` e `formas` vêm unidos por ", ", em ordem de c_i decrescente e de ponto de código. |
| `extras/mapa_tematico_nos.csv` | `forma;comunidade;n_uce`, todos os nós, inclusive os das comunidades de 1 forma, em ordem de c_i decrescente e de ponto de código. |
| `extras/mapa_tematico_arestas.csv` | `forma_a;forma_b;coocorrencia;equivalencia`, na ordem de E. |
| `extras/mapa_tematico.png` | O diagrama estratégico: centralidade no eixo x, densidade no y, círculo de área proporcional ao número de formas com o número e o rótulo da comunidade, as medianas tracejadas e o nome de cada quadrante no canto. |
| `extras/manifesto_extras_mapa_tematico.json` | Manifesto da chamada, com `top`, `min_cooc`, `max_arestas` e `resolucao`. |

Os CSV têm `;`, UTF-8, LF e números com seis casas, e trazem só formas e
números, sem texto do corpus. O console mostra os caminhos, as contagens de
UCEs, formas, pares e arestas, as medianas e, por comunidade do diagrama, o
número de formas, as duas medidas e o quadrante, nunca uma forma. Avisa que
os rótulos e os CSV trazem formas do corpus, que podem trazer nome próprio
que escapou da anonimização. Com `--resolucao` que não é maior que 0, com a
pasta `extras` ou o caminho de uma saída ocupado por outro tipo de arquivo,
sem o `dtm.csv`, com ele vazio ou ilegível, com célula que não é inteiro ou
fora de 0 e 1, com a mesma forma em duas colunas (igual no cabeçalho ou
depois da NFC), sem par na coocorrência mínima ou com menos de 2 comunidades
de 2 formas ou mais, a entrada para com "ERRO: ..." e código 2, antes de
gravar e sem criar a pasta `extras/`. A mensagem não traz forma. `--top 0`,
`--min-cooc 0`, `--max-arestas 0` e `--resolucao` que não é número finito
param no `argparse`. Duas rodadas gravam os mesmos bytes, figura inclusive, e
a ordem das linhas e das colunas do `dtm.csv` e a forma Unicode dos nomes
(NFC ou NFD) não mudam as saídas. O padrão `--top 120` vale só nesta entrada,
`max_arestas` e `resolucao` só entram no manifesto do mapa temático, e
`min_cooc` entra nele e no do PPMI.

O mapa é exploratório. A partição depende da resolução e da versão do
`networkx`. A versão conferida é a 3.6.1 (`# testada: 3.6.1` no
`requirements.txt`). A 3.7, que muda o cálculo do ganho do Louvain, deu a
mesma partição no fixture e em 40 grafos sorteados (400 UCEs, 150 formas,
sementes 0 a 39). As versões 3.0 a 3.5, que o `requirements.txt` aceita, não
foram verificadas. O `run_doctor.py` não confere essa versão, porque a
entrada fica fora do `run_all`. No fixture, duas comunidades se fundem com
resolução 0,4, e um teste confere essa fusão. Leia as arestas no CSV antes de
interpretar a figura.

### Conferência

Dada a partição fixada à mão no fixture `tests/fixtures/mapa_tematico` (36
UCEs sintéticas, 16 formas inventadas com acento, comunidades de 5, 4, 4, 2 e
1 formas), a coocorrência, a ordem das arestas, os nós, os rótulos e os
quadrantes são iguais aos do laço explícito do `r/mapa_tematico_reference.R`
(R 4.4.3, só o R base) sem tolerância, e E, centralidade, densidade e
medianas com tolerância absoluta de 1e-10. O script não roda Louvain. O
Louvain do `networkx` 3.6.1 dá a partição do fixture, e o
`igraph::cluster_louvain` do R (igraph 2.3.1) dá a mesma, só como informação.
O fixture cobre os quatro quadrantes, a comunidade de 1 forma sem aresta, E
igual a 1, empate exato de E com coocorrência diferente e com a mesma, um
empate de quatro arestas que separa o ponto de código da ordem de localidade,
os cortes do `--min-cooc`, do `--max-arestas` e do `--top` dentro de empate e
um caso feito à mão. Os testes também cobrem a ordem pelo valor exato de E
contra o arredondado, o empate na mediana, a comunidade de 1 forma com aresta
e a partição sem depender da ordem de chegada num grafo em que o `networkx`
sem a ordem dos nós dá outra. Testes em `tests/test_mapa_tematico.py` e
`tests/test_run_extras.py`.

## Nuvem por classe (Parte 9)

O `run_extras.py --what nuvem_classes` desenha uma nuvem de palavras por
classe da CHD, a partir do perfil que a CHD já grava
(`chd/characteristic_terms.csv`). O IRaMuTeQ 0.8a7 tem a nuvem do perfil da
classe (`ClusterCloud`, no `textwordcloud.py`), com o tamanho pelo
qui-quadrado ou pela frequência, e o labiia_lex 1.20.1 tem a nuvem por
classe no `wordcloud.py` (`run_per_class`). A ideia é reescrita sem copiar
código, e a definição abaixo é própria do projeto. A entrada lê só as classes
(`chd/chd_classes.csv`) e o perfil da CHD, sem o dicionário e sem o corpus. O `run_all.py` não chama esta
entrada, o `report.html` não a mostra, e a nuvem global (`--what
wordcloud`) é outra figura.

```bash
$PY run_extras.py --prepared output/MEU --what nuvem_classes
$PY run_extras.py --prepared output/MEU --what nuvem_classes \
    --top 100 --tamanho frequencia
```

### Regra

- Por classe maior que 0 da CHD, entram só as formas de sinal `+` do perfil, as
  que a classe usa mais do que o esperado. Saem, como no rótulo das classes
  (RN-26), a forma que começa ou termina com sublinhado (marcador do corpus)
  e a forma só de dígitos. A forma passa a NFC.
- O tamanho é o qui-quadrado do perfil (`--tamanho qui2`, o padrão) ou a
  frequência da forma na classe (`--tamanho frequencia`, a coluna
  `n_classe`).
- A ordem é de tamanho decrescente pelo valor exato, com o empate pela forma
  em ordem de ponto de código, e ficam as `--top` primeiras (padrão 100
  nesta entrada).
- A figura usa o `WordCloud` do pacote `wordcloud` com o tamanho, a letra das
  figuras e a semente (0) da nuvem global. O fundo é branco, e as formas saem
  na cor da classe. O `max_words` é o número de
  formas, para o pacote não cortar em 200.
- A classe sem forma de sinal `+` que passe fica sem PNG, com aviso no
  console. Vale também para a classe sem linha no perfil, porque nenhuma
  forma dela passou no limiar da CHD. A `nuvem_classe_<k>.png` de uma rodada
  anterior (k de 1 em diante, sem zero à esquerda, só arquivo) cuja classe
  ficou sem nuvem é apagada, com aviso da contagem.

O labiia_lex 1.20.1 usa o valor absoluto do qui-quadrado e põe na nuvem da
classe também as formas de sinal `-`, que a classe evita. Aqui elas ficam
fora. O 1.20.1 desenha pelo R (`ggwordcloud` ou `wordcloud2`), com forma e
paleta escolhidas na interface. Aqui o desenho é o do pacote Python
`wordcloud`, o mesmo da nuvem global.

### Saídas

| Arquivo | Conteúdo |
| --- | --- |
| `extras/nuvem_classe_<k>.png` | A nuvem da classe k, uma por classe com forma. |
| `extras/nuvem_classes.csv` | `classe;forma;tamanho`, as formas que alimentam cada nuvem, por classe em ordem crescente e na ordem da seleção. O `qui2` vai com seis casas e a frequência como inteiro. |
| `extras/manifesto_extras_nuvem_classes.json` | Manifesto da chamada, com `top` e `tamanho`. |

O CSV tem `;`, UTF-8, LF e aspas só quando preciso, e traz só formas e
números, sem texto do corpus. Ele lista o que a nuvem recebe: uma forma que
não cabe na figura pode faltar no desenho, e a nota diz quantas entraram. O
console mostra os caminhos e o
número de formas de cada classe, nunca uma forma, e avisa que as nuvens e o
CSV trazem formas do corpus, que podem trazer nome próprio que escapou da
anonimização. Sem o `chd/chd_classes.csv` ou o
`chd/characteristic_terms.csv`, com coluna faltando ou célula não numérica
num deles, sem classe maior que 0 (a CHD não dividiu o corpus), com classe
do perfil fora das classes da CHD, sem nenhuma classe com forma que passe,
com a mesma forma duas vezes numa classe (igual ou depois da NFC), com
tamanho não finito ou não maior que 0, quando o `wordcloud` não acha espaço
para desenhar uma nuvem (formas longas demais), ou com a pasta `extras` ou o
caminho de uma saída ocupado por outro tipo de arquivo, a entrada para com
"ERRO: ..." e código 2, antes de gravar e sem criar a pasta `extras/`. As
nuvens são montadas em memória antes de gravar o CSV e as PNG. A mensagem não traz forma. `--top 0` e
`--tamanho` fora de `qui2` e `frequencia` param no `argparse`. O padrão
`--top 100` vale só nesta entrada, e `tamanho` só entra no manifesto dela.

Na mesma instalação, duas rodadas gravam os mesmos bytes, PNG inclusive, e
a ordem das linhas e a forma Unicode do perfil não mudam as saídas. Os bytes
da PNG dependem da versão do `wordcloud` (1.9.6 testada), do Pillow e da
fonte, e por isso os testes conferem o CSV, a existência e a dimensão de
cada PNG e os parâmetros entregues ao `WordCloud`, sem comparar a imagem
entre versões. A nuvem é figura de apoio: o tamanho da forma não é medida
para comparar classes, e a leitura da classe parte do perfil completo no
`characteristic_terms.csv`. Testes em `tests/test_nuvem_classes.py` e
`tests/test_run_extras.py`.

## Árvore de palavras dos dois lados (Parte 9)

> Aviso de LGPD: o `extras/wordtree_<consulta>_both.txt`, o `.csv` e o `.png`
> de mesmo nome trazem trechos do corpus (até
> `--depth` palavras antes e depois de cada ocorrência da consulta), como o
> TXT de um lado. Eles ficam na pasta de saída, que deve estar fora do Git
> (`output/` está no `.gitignore`). Não versione e não compartilhe os
> arquivos. O `run_doctor.py` falha quando a pasta de saída está dentro do
> repositório e fora do `.gitignore`, e a mensagem cita o
> `extras/wordtree_*`.

O `run_extras.py --what wordtree` grava, por padrão, a árvore da
esquerda (o que precede a consulta) e a da direita (o que segue) da mesma
consulta. O labiia_lex 1.20.1 monta os caminhos para os dois lados da mesma
raiz no `word_tree_extra.py`. A ideia é reescrita sem copiar código, e a
definição abaixo é própria do projeto. O `run_all.py` não chama a árvore de
palavras, e as direções `right` e `left` não mudam.

```bash
$PY run_extras.py --prepared output/MEU --what wordtree --query criança \
    --direction both --depth 2
```

### Regra

- Cada lado é a árvore de `--direction left` e de `--direction right` com a
  mesma consulta e o mesmo `--depth`, sem mudança no cálculo. O contexto é o
  da UCI, com as expressões do estudo fundidas (RN-15), e não passa para a
  UCI vizinha.
- A consulta passa a NFC antes de entrar na raiz e no nome dos arquivos.
- Os filhos de cada nó saem em contagem decrescente. No empate, vale a ordem
  da primeira ocorrência do ramo no corpus, a mesma do TXT de um lado.
- O TXT e o CSV trazem todos os ramos. A figura traz os de `--min-ramo`
  ocorrências ou mais (padrão 2) e conta os outros em "+ N caminhos vistos 1
  vez". Cada lado tem até 46 linhas, e a nota diz o que ficou fora. Se nenhum
  ramo chega ao corte, não há figura, e sai um aviso.

### Saídas

| Arquivo | Conteúdo |
| --- | --- |
| `extras/wordtree_<consulta>_both.txt` | A árvore da esquerda e depois a da direita, cada uma com uma linha de cabeçalho e com as linhas iguais às do TXT do lado, separadas por uma linha vazia. Traz trechos do corpus. Fora do Git. |
| `extras/wordtree_<consulta>_both.csv` | `lado;profundidade;pai;filho;contagem`, uma linha por ramo, na ordem das linhas do TXT (primeiro a esquerda). O `lado` é `esquerda` ou `direita`. O `pai` é o caminho da consulta até o nó de cima, unido por espaço, e na profundidade 1 é só a consulta, na forma de busca. Traz trechos do corpus. Fora do Git. |
| `extras/wordtree_<consulta>_both.png` | A consulta no centro, o que vem antes à esquerda e o que vem depois à direita, com a espessura do ramo pela contagem. Traz trechos do corpus. Fora do Git. |
| `extras/manifesto_extras_wordtree_<consulta>_both.json` | Manifesto da chamada, com `query`, `direction` igual a `both`, `depth` e `min_ramo`. |

Na árvore da esquerda, o caminho vai da consulta para trás: no `pai`
`criança come`, `come` é a palavra logo antes de `criança`. No `pai`, a
consulta entra na forma de busca, a que a árvore compara com os tokens: em
NFKC, em minúsculas e com a expressão fundida (`--query "Plano de Saúde"`
dá `plano_de_saúde`). O TXT segue com a consulta digitada na raiz, como o
de um lado. Nenhum elemento do caminho tem espaço, porque a expressão
fundida usa sublinhado. O CSV tem `;`, UTF-8, LF e aspas só quando preciso.

O console mostra a consulta, as ocorrências, o número de ramos (linhas do
CSV) de cada lado e os caminhos, com aviso de que os dois arquivos trazem
trechos do corpus, e nunca um ramo.

A consulta ausente do corpus e o lado sem ramo (a consulta no começo ou no
fim da UCI em todas as ocorrências) não param a entrada, como nas direções
de um lado. O TXT traz a raiz com a contagem (0 quando a consulta não
ocorre), e o lado vazio fica só com a raiz. O CSV traz só o cabeçalho, ou só
as arestas do lado que tem ramo. O código é 0, o console mostra 0 ramos no
lado vazio e um aviso próprio, sem a consulta nem palavra do corpus. Nesse
caso, a árvore de um lado (`--direction right` ou `left`) dá o mesmo
resultado do lado que tem ramo.

Sem `--query` ou com a pasta `extras` ou o caminho de uma saída ocupado por
outro tipo de arquivo, a entrada para com "ERRO: ..." e código 2, antes de ler o
corpus e sem criar a pasta `extras/`. A mensagem do caminho ocupado traz o
caminho. As direções `right` e `left` gravam só o TXT e mostram as 25 primeiras
linhas da árvore no console, com o aviso de texto do corpus. Com a consulta
ausente, gravam a raiz com contagem 0, com `>>> AVISO`. Duas rodadas gravam os
mesmos bytes. Testes em `tests/test_extras.py` e `tests/test_run_extras.py`.

## Tópicos por embeddings (Parte 9)

> Aviso de LGPD: o `embeddings/vetores.npy` traz um vetor por UCE calculado
> a partir do texto do corpus, e o `embeddings/vetores_ids.csv` traz o
> `uce_id` de cada linha. Os vetores são dado sensível: ficam só na pasta da
> rodada, que deve estar fora do Git (`embeddings/` e `*.npy` estão no
> `.gitignore`). Não versione e não compartilhe os dois arquivos. Para não
> gravá-los, use `--sem-vetores`. O `run_doctor.py` falha quando a pasta de
> saída está dentro do repositório e fora do `.gitignore`, e a mensagem cita
> o `embeddings/vetores.npy`.

O `run_embeddings.py` agrupa as UCEs em K tópicos pela proximidade de
sentido, medida por um modelo de linguagem, e descreve cada tópico pelas
formas da matriz. É uma leitura complementar à CHD, que agrupa pelas formas
em comum. O labiia_lex 1.20.1 tem a mesma ideia em
`src/analysis/embedding_topics.py`. A ideia é reescrita sem copiar código, e
a definição abaixo é própria do projeto (RN-41). O `run_all.py` não chama os
tópicos por embeddings, e a etapa usa um ambiente virtual separado.

### Instalação em ambiente separado

O modelo é o `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2`
(Apache-2.0, revisão `e8f8c211226b894fcb81acc59f3b34ba3efd5f42`, 384
dimensões, pesos de cerca de 470 MB), de Reimers e Gurevych (ver `NOTICE`). As
dependências (sentence-transformers, torch, transformers e tokenizers, com o
numpy, o scipy e o scikit-learn) ficam fora do `requirements.txt` e do CI.
Instale num ambiente virtual próprio, a partir da raiz do repositório (a
pasta `.venv-embeddings/` está no `.gitignore`). No macOS arm64 com Python
3.12, use o lock com hashes:

```bash
python3.12 -m venv .venv-embeddings
./.venv-embeddings/bin/pip install --require-hashes --only-binary=:all: \
    --no-deps -r requirements_embeddings.lock.txt
```

Em outra plataforma, o `requirements_embeddings.txt` fixa os 7 pacotes
diretos nas versões do lock, e o pip escolhe as dependências indiretas:

```bash
./.venv-embeddings/bin/pip install -r requirements_embeddings.txt
```

Depois, baixe o modelo uma vez. É o único passo com rede:

```bash
./.venv-embeddings/bin/python baixar_modelo_embeddings.py
```

O script baixa só os 9 arquivos necessários, com os pesos em safetensors
(sem `pytorch_model.bin`, `tf_model.h5` ou ONNX), para
`~/.cache/aqs/modelos/sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2/e8f8c211226b894fcb81acc59f3b34ba3efd5f42/`,
ou para a pasta do `--destino`. Cada arquivo tem tamanho e SHA-256 fixos no
código. A leitura para quando passa do tamanho esperado. O arquivo baixado
com outro tamanho ou hash é apagado e o script para com "ERRO: ..." e código
2, como na queda da conexão. Arquivo já presente e correto não é baixado de
novo.
Usa os certificados do sistema pelo `truststore`, para funcionar na rede do
hospital.

### Comando

```bash
./.venv-embeddings/bin/python run_embeddings.py --prepared output/MEU --k 4
```

| Opção | Efeito |
| --- | --- |
| `--prepared` | Pasta gravada pelo `run_prepare.py`, com o `uce_texts.csv` e o `dtm.csv`. |
| `--k` | Número de tópicos, obrigatório, de 2 a min(50, UCEs com texto menos 1). |
| `--modelo` | Pasta do modelo baixado. Padrão: a pasta do download acima. |
| `--threads` | Threads do torch, padrão 1, que repete os mesmos bytes na mesma máquina. |
| `--sem-vetores` | Não grava o `vetores.npy` nem o `vetores_ids.csv` e apaga os de rodada anterior na mesma pasta. |

A etapa roda sem rede: liga o modo offline do Hugging Face antes de importar
o modelo, confere o tamanho e o SHA-256 de cada arquivo da pasta antes de
carregar, abre só arquivos locais e não executa código do repositório do
modelo. Sem as dependências, com o modelo ausente ou com um arquivo dele
diferente do esperado, a etapa para com "ERRO: ..." e código 2, antes de
criar a pasta `embeddings/`, e a mensagem diz o que instalar ou baixar.

### Regra

- Entra cada UCE do `uce_texts.csv` cujo texto, em NFC e sem os espaços das
  pontas, não é vazio. As demais ficam fora e são contadas no JSON.
- O texto é tokenizado pelo tokenizador do modelo, sem truncar, e dividido
  em blocos consecutivos de até 126 tokens (o limite de 128 do modelo menos
  os dois tokens especiais). Cada bloco passa pelo modelo, e o vetor da UCE é
  a média dos vetores dos blocos ponderada pelo número de tokens de cada um,
  normalizada para comprimento 1. O 1.20.1 corta o texto no limite do modelo.
- O agrupamento é o `KMeans` do scikit-learn com o algoritmo de Lloyd, 10
  inícios, semente 42, até 300 iterações e tolerância 0, em 1 thread. O
  1.20.1 usa o `MiniBatchKMeans`, que dá partição diferente.
- Os tópicos são numerados de 1 a K pelo tamanho decrescente e, no empate,
  pela primeira UCE no corpus.
- A similaridade de cada UCE é o cosseno com o centro do tópico. As 5
  representativas de cada tópico são as de maior similaridade, pelo valor
  exato e, no empate, pelo `uce_id`.
- Os termos de cada tópico saem do mesmo qui-quadrado das palavras
  características da CHD (corte 3,84, sinais `+` e `-`) sobre o `dtm.csv`, e
  o rótulo segue a regra do "Rótulo sugerido das classes (Parte 2)". O
  1.20.1 usa TF-IDF do texto bruto.
- Quando há `chd/chd_classes.csv`, o JSON traz o Rand ajustado entre os
  tópicos e as classes da CHD (UCEs com classe maior que 0), com 4 casas. Se a
  CHD é de outra preparação, a comparação fica de fora, com `>>> AVISO`, e os
  tópicos saem do mesmo jeito.

### Saídas

| Arquivo | Conteúdo |
| --- | --- |
| `embeddings/topicos_embeddings.csv` | `uce_id;topico;similaridade`, na ordem do `uce_texts.csv`. |
| `embeddings/topicos_embeddings_termos.csv` | `topico;rank;forma;qui2;sinal;n_topico;n_total`. |
| `embeddings/topicos_embeddings_rotulos.csv` | `topico;n_uce;rotulo;termos`, com o rótulo sugerido. Revise antes de publicar. |
| `embeddings/topicos_embeddings_similaridade.csv` e `.png` | `topico_a;topico_b;cosseno` entre os centros, um par por linha, e o mapa de calor. O ambiente dos embeddings não tem matplotlib: a figura é desenhada pelo Python de `LABIIALEX_PYTHON` (a interface preenche) ou do `.venv` da raiz. Sem ele, sai um aviso e os números ficam. |
| `embeddings/topicos_embeddings_representativas.csv` | `topico;rank;uce_id;similaridade`, sem o texto da UCE. |
| `embeddings/topicos_embeddings.json` | Modelo, revisão, licença, SHA-256 dos pesos, versões das dependências, parâmetros e resultado do k-means, contagens de UCEs e de blocos, tamanhos, Rand ajustado contra a CHD e SHA-256 do `vetores.npy`. |
| `embeddings/vetores.npy` | Vetores em float32, uma linha por UCE com texto. Dado sensível, fora do Git. |
| `embeddings/vetores_ids.csv` | `uce_id` de cada linha do `vetores.npy`. Fora do Git. |
| `embeddings/manifesto_embeddings.json` | Manifesto da etapa, com `k`, `threads` e `sem_vetores` e com as versões de sentence-transformers, tokenizers, torch e transformers. |

Os CSV usam `;`, UTF-8 e LF, com 6 casas nos cossenos e 3 no qui-quadrado.
O console mostra só contagens, o tempo da codificação e os caminhos, com o
aviso sobre os vetores, e nunca o texto de uma UCE.

### Reprodução e conferência

Na mesma máquina, com as mesmas versões e `--threads 1`, duas rodadas gravam
os mesmos bytes em todas as saídas, inclusive o `vetores.npy`, fora a `data`
do manifesto. Entre máquinas ou versões do torch, os últimos dígitos dos
vetores mudam, e uma UCE na fronteira entre dois tópicos pode trocar de
tópico. Registre o JSON e o manifesto da rodada no método do artigo.

A referência independente (RNF-03) cobre o agrupamento e a média dos
blocos. Com os centros iniciais gravados em `tests/fixtures/embeddings`, o
agrupamento dá os mesmos rótulos e os mesmos centros que o `stats::kmeans`
do R 4.4.3, e no caminho de produção a partição tem Rand ajustado 1 com a
do R. O vetor do modelo não tem referência em R: o teste local
`tests/test_embeddings_modelo_real.py` compara o vetor do pipeline com o
`encode` do sentence-transformers e com o `AutoModel` do transformers, a
1e-4, em 5 frases inventadas de um bloco, e compara a média dos blocos de
dois textos inventados de 3 e de 5 blocos com a média ponderada feita bloco a
bloco pelo `AutoModel`, a 1e-6. Esse teste usa o modelo baixado e roda só no
Mac, com `AQS_MODELO_EMBEDDINGS` apontando a pasta do modelo, e no CI fica
pulado. No `corpus_synth`, com `--k 3`, os três tópicos repetem os três
assuntos do corpus (Rand ajustado 1), com 24, 24 e 23 UCEs.

## Janela deslizante de termos (Parte 9)

O `run_janela.py` mostra como a frequência de até 6 termos muda ao longo do
corpus: uma janela de tamanho fixo anda com passo fixo pela sequência de
lemas ativos e, em cada posição, conta quantas vezes cada termo aparece. O
IRaMuTeQ 0.8a7 não tem esta análise. A ideia (Rolling Window) vem do
`src/analysis/rolling_window.py` do labiia_lex 1.20.1, que a declara
inspirada no Rolling Window Analysis do Lexos. A ideia é reescrita sem copiar
código, e a definição abaixo é própria do projeto (RN-42). O `run_all.py` não
chama a janela, e o `report.html` não a mostra.

```bash
$PY run_janela.py --prepared output/MEU --termos comida,enjoo \
    --tamanho 50 --passo 10
$PY run_janela.py --prepared output/MEU --termos comida,enjoo \
    --tamanho 50 --passo 10 --modo global
```

| Opção | Efeito |
| --- | --- |
| `--prepared` | Pasta gravada pelo `run_prepare.py`. A etapa relê o dicionário e o corpus de origem, como o KWIC e os conceitos. |
| `--termos` | De 1 a 6 termos separados por vírgula, obrigatório. |
| `--tamanho` | Tamanho da janela, em lemas ativos, obrigatório e sem padrão. |
| `--passo` | Quantos lemas a janela anda de uma posição para a próxima, obrigatório, de 1 até o tamanho. |
| `--modo` | `por_uci` (padrão): cada UCI tem as suas janelas, e nenhuma atravessa a fronteira entre UCIs. `global`: o corpus concatenado na ordem dos documentos, como no 1.20.1. |

O tamanho e o passo não têm padrão porque são escolha de método do
pesquisador. Em lemas ativos a janela cobre mais texto que a mesma janela em
palavras de superfície, porque as palavras vazias e as formas suplementares
não ocupam posição. Para escolher, olhe o número de lemas de cada UCI no
`janela_termos.json` de uma primeira rodada.

### Regra

- A sequência de cada UCI é a dos lemas ativos de todas as suas UCEs, na
  ordem do texto, com o estado do lema da preparação, a mesma que alimenta a
  matriz. Todo lema ativo ocupa uma posição.
- Cada termo vira a forma pelo caminho do KWIC: forma de busca (NFKC,
  minúsculas e expressão fundida), depois lema do dicionário e sinônimo do
  estudo. Assim `Comidas` cai em `comida`. O casamento com a sequência é pelo
  lema exato, com acento: `saude` não casa com `saúde`. Termo cuja forma não
  está entre os lemas ativos do corpus dá `>>> AVISO` e fica fora. Termo que
  repete a forma de outro entra uma vez, com `>>> AVISO`. Sem nenhum termo
  entre os lemas ativos, a etapa para com "ERRO: ..." e código 2.
- Posições e janelas contam a partir de 1. A janela k cobre de
  `inicio = 1 + (k - 1) x passo` até `fim = inicio + tamanho - 1`, inclusive.
  Só entram janelas inteiras: a última termina no máximo no último lema. Os
  lemas depois dela (a cauda) não entram em nenhuma janela, são contados no
  JSON e dão `>>> AVISO`.
- Unidade com menos lemas que o tamanho vira uma janela única, de 1 até o
  número de lemas dela, com `>>> AVISO` e contagem no JSON (como nos
  conceitos). UCI sem lema ativo não tem janela.
- `contagem` é o número de posições da janela com o lema do termo,
  `proporcao` é a contagem dividida pelo número de lemas da janela
  (`fim - inicio + 1`), e `presenca` é 1 quando a contagem passa de 0. Não há
  suavização.
- No modo `global`, o `uci_id` da janela lista as UCIs que ela toca, na
  ordem do corpus, separadas por `|`, e o console diz quantas janelas
  atravessam a fronteira. A ordem dos documentos é a da pasta do corpus, não
  uma ordem no tempo, e a janela que atravessa mistura falas de documentos
  diferentes. Por isso o padrão é `por_uci` (decisão do Dr. Wilson de
  16/12/2026), e os resultados de um modo não valem para o outro.

### Diferenças para o labiia_lex 1.20.1

- Fronteira: o 1.20.1 só tem o corpus concatenado. Aqui o padrão é por UCI,
  e o `--modo global` reproduz o 1.20.1.
- Unidade: o 1.20.1 conta palavras de superfície, com as palavras vazias.
  Aqui a unidade é o lema ativo.
- Acento: o 1.20.1 tira o acento do texto e do termo, e `saúde` e `saude`
  coincidem. Aqui o casamento é pelo lema do dicionário, com acento, e o
  termo digitado sem o acento do lema fica fora, com aviso.
- Tamanho e passo: o 1.20.1 usa 100 e 10 por padrão. Aqui os dois são
  obrigatórios.
- Cauda: o 1.20.1 descarta os lemas que não completam uma janela sem
  avisar. Aqui a cauda é contada e avisada.
- Janela maior que a unidade: o 1.20.1 reduz a janela ao tamanho do corpus
  inteiro. Aqui a regra vale por unidade (janela única).
- Posição: o 1.20.1 guarda o centro da janela. Aqui o par `inicio` e `fim`.
- Suavização: o diálogo do 1.20.1 suaviza a curva com bordas preenchidas por
  zero, o que abaixa as pontas. Aqui não há suavização.

### Saídas

| Arquivo | Conteúdo |
| --- | --- |
| `janela/janela_termos.csv` | `uci_id;janela;inicio;fim;termo;contagem;proporcao;presenca`, uma linha por janela e termo, na ordem das UCIs, das janelas e dos termos. O `termo` é a forma (lema) do termo. |
| `janela/janela_termos.json` | Modo, unidade, tamanho, passo, termos e formas, avisos dos termos, UCIs, UCIs sem lema, lemas, janelas, janelas únicas, janelas que atravessam, lemas cobertos e na cauda, cobertura de cada unidade e posição de cada UCI na sequência concatenada. |
| `janela/janela_termos.png` | Proporção de cada termo pelo centro da janela, na posição do corpus concatenado, com uma linha vertical no início de cada UCI. No modo por UCI, cada UCI é um trecho separado da curva. |
| `janela/manifesto_janela.json` | Manifesto da etapa, com `termos`, `tamanho`, `passo` e `modo`. |

O CSV usa `;`, UTF-8 e LF, com a proporção no menor texto que volta ao
mesmo número. Nenhuma saída traz texto do corpus. O console mostra só
contagens, caminhos, os termos digitados e os avisos. O termo digitado pode
ser um nome próprio que escapou da anonimização: confira os termos antes de
compartilhar o CSV, o JSON e a figura.

### Conferência

A referência independente (RNF-03) é o `r/janela_reference.R`, só com o R
base: a contagem sai do `stats::filter` (soma móvel) e é conferida dentro do
script pelo `embed` com `rowSums`. No fixture `tests/fixtures/janela` (87
lemas inventados em 3 UCIs de 41, 7 e 39 lemas, tamanho 10, passo 3, com
lemas isca sem acento), as linhas dos dois modos e a cobertura de cada
unidade são iguais às do R 4.4.3, com a proporção a 1e-12. O README do
fixture traz 8 janelas contadas à mão. No `corpus_synth`, os testes
comparam o CSV com um laço por fatia sobre os lemas ativos que o próprio
pipeline monta, nos dois modos. A conta é com inteiros e não tem sorteio, e
duas rodadas gravam os mesmos bytes no CSV, no JSON e na figura.

## Explorador interativo em HTML (Parte 9)

> Aviso de LGPD: o `explorador/explorador.html` traz as formas do corpus
> (lemas da rede de similitude, das classes da CHD e dos tópicos da LDA),
> inclusive nome próprio que tenha escapado da anonimização. Não traz texto
> de UCE. Fica na pasta de saída, que deve estar fora do Git (`output/` está
> no `.gitignore`). Não versione e não compartilhe o arquivo. O
> `run_doctor.py` falha quando a pasta de saída está dentro do repositório e
> fora do `.gitignore`, e a mensagem cita este arquivo.

O `run_explorador.py` junta, num arquivo HTML só, a rede de similitude, as
classes da CHD e os tópicos da LDA de uma rodada, para explorar os resultados
no navegador. O arquivo abre por duplo clique, sem servidor e sem internet. A
ideia vem do explorador interativo do labiia_lex 1.20.1
(`src/interactive_explorer.py`), reescrita sem copiar código e sem a
biblioteca `vis-network` (RN-43). O `run_all.py` não chama o explorador, e o
`report.html` não o mostra.

```bash
$PY run_explorador.py --prepared output/MEU
```

| Opção | Efeito |
| --- | --- |
| `--prepared` | Pasta gravada pelo `run_prepare.py`, com as saídas das etapas já rodadas. |

O explorador lê só o que as etapas gravaram, sem reler o corpus, o dicionário
nem o R:

| Painel | Arquivos lidos | O que mostra |
| --- | --- | --- |
| Similitude | `simi/simi_nodes.csv`, `simi/simi_edges.csv`, `simi/simi_graph.gexf` e, quando existe, `simi/simi_centralidades.csv` | A rede com as posições do `simi_graph.png` (as do GEXF), a cor da comunidade, o tamanho do nó por frequência, grau, força, intermediação, proximidade ou autovetor, a busca de forma, o filtro de comunidade, só a forma escolhida e os vizinhos, zoom, movimento e nós arrastáveis, a ficha da forma e a tabela ordenável das formas. |
| Classes da CHD | `chd/rotulos_classes.csv` e `chd/characteristic_terms.csv` | Cada classe com o número de UCEs e o rótulo sugerido (RN-26), e as formas características com qui-quadrado, sinal e contagens, com filtro por sinal e por forma. |
| Tópicos da LDA | `lda/lda_topics_py.csv` | Os termos de cada tópico com posição e peso, e a marcação de uma forma em todos os tópicos. |

Painel cujo arquivo falta (etapa não rodada nesta pasta) fica fora, com
`>>> AVISO` no console e no topo do HTML. Sem as centralidades, o tamanho do
nó só segue a frequência, também com aviso. A similitude sem ligações (o
`simi_edges.csv` sem cabeçalho que o `run_simi.py` grava quando o grafo não
tem aresta) abre só com os nós. Sem nenhum dos três painéis, a
etapa para com "ERRO: ..." e código 2. Os embeddings e a janela deslizante
ainda não entram no explorador.

Botões de exportação: PNG da rede como está na tela, CSV das formas (com a
posição atual de cada nó), CSV das ligações, CSV da classe escolhida (todas
as formas características dela, sem os filtros de sinal e de forma) e CSV dos
tópicos. A posição de um nó arrastado não é salva: ao reabrir o arquivo, a
rede volta às posições do GEXF.

### Garantias

- Um arquivo, com CSS, JS e dados dentro. Não há endereço `http://` nem
  `https://`, `fetch`, `XMLHttpRequest` nem `import(`, e a política de
  conteúdo do HTML bloqueia qualquer acesso à rede.
- Os números embutidos são os das células dos CSV e do GEXF, sem
  arredondar. Célula vazia (comunidade sem o igraph, centralidade sem valor,
  rótulo vazio) vira nulo e aparece como "sem valor".
- O JSON dos dados vai ordenado e sem data, e duas rodadas sobre as mesmas
  saídas gravam o mesmo HTML, byte a byte. Ele traz o SHA-256 de cada arquivo
  lido, que o HTML mostra em "Arquivos de origem e SHA-256".
- Forma com `<`, `>` ou `&` vai escapada e não quebra o HTML. O JS monta a
  página só com `textContent`, nunca com HTML vindo dos dados.
- Acima de 20 MB o HTML é gravado com `>>> AVISO`, porque o navegador pode
  ficar lento.

### Saídas

| Arquivo | Conteúdo |
| --- | --- |
| `explorador/explorador.html` | O explorador, com as formas do corpus. Fora do Git. |
| `explorador/manifesto_explorador.json` | Manifesto da etapa, sem texto do corpus. |

### Conferência

Não há método novo, e então não há referência do R. A conferência (RNF-03,
pela decisão D6 do brief B6-2) tem duas partes. Os testes leem de volta o
JSON do HTML e o comparam, número a número, com os CSV e o GEXF de origem,
lidos pela biblioteca padrão fora do núcleo, e conferem a ausência de rede, o
escape, a repetição byte a byte e que nenhuma sequência de 6 palavras de uma
UCE do `corpus_synth` aparece no HTML. O comportamento do JS (busca, filtros,
zoom, exportação) não tem teste automatizado e é conferido à mão no
navegador.

## Distância de Labbé entre grupos

```bash
$PY run_labbe.py --prepared output/MEU --by tema
```

O `run_labbe.py` soma, por grupo, as ocorrências de cada forma ativa
(`dtm_contagens.csv` da preparação), com a variável do metadata que sem `--by`
é `grupo` ou a primeira disponível, e calcula a distância intertextual de Labbé
entre cada par de grupos. Grava em `labbe/` a tabela forma x grupo
(`_labbe_table.csv`), a matriz simétrica com diagonal zero
(`labbe_distance.csv`, separador `;`), o heatmap e, com três grupos ou mais, o
dendrograma. Roda em Python, sem o R e sem os Rscripts. Sem variável de grupo,
ou com um grupo só, não há par e a etapa é pulada com aviso (código 0). Com um
grupo sem nenhuma ocorrência, termina com falha (código 3).

Os quatro arquivos de uma rodada anterior são apagados antes do cálculo, também
quando a rodada é pulada. O `--by` com nome que não é variável do corpus para
com `ERRO:` e código 2 antes de apagar qualquer arquivo. O console
avisa com `>>>` o que saiu. A nota das figuras traz a variável. O `--by` aceita
qualquer variável do metadata, inclusive as que começam com `n_`. Sem o `--by` e
sem a variável `grupo`, a etapa usa a primeira variável do metadata, e as que
começam com `n_` ficam por último. As UCEs sem valor na variável (campo vazio,
só espaço, "NA" ou "null") ficam fora, como na AFC, e o console diz quantas são.
Acima de 12 grupos o heatmap cresce, e os números saem quando não cabem na
célula. A cautela sobre o tamanho dos grupos fica também no campo `avisos` do
`labbe/manifesto_labbe.json`, só com contagens.

A tabela forma x grupo conta ocorrências, como o `make_lexitable` do IRaMuTeQ
0.8a7 (`corpus.py`, que soma as ocorrências do lema em cada UCE do grupo) e o
método publicado (Labbé e Labbé 2003, https://doi.org/10.4000/corpus.31). Até a
versão 1.38 do catálogo de requisitos, a etapa somava o `dtm.csv` binário, e a
tabela contava as UCEs com a forma. No `corpus_synth`, com o fluxo acima
(`--uce-size 40 --min-freq 3`, variável `tema`), os totais por grupo passaram
de 396, 395 e 374 para 628, 632 e 619 (alimentacao, familia, sintomas), e as
distâncias ficaram assim:

| Par | UCEs com a forma (até a v1.38) | Ocorrências |
|---|---|---|
| alimentacao x familia | 0,6056 | 0,7046 |
| alimentacao x sintomas | 0,5894 | 0,6920 |
| familia x sintomas | 0,5905 | 0,6785 |

A unidade de contagem passou a ser a do IRaMuTeQ, mas a seleção de formas
ainda difere. No diálogo do Labbé, o IRaMuTeQ usa por padrão formas ativas e
suplementares e frequência mínima (`mineff`) 10 (`dialog.py`, linhas 1752 a
1754 e 1769), e descarta a forma cuja linha soma menos que `mineff`
(`corpus.py`, linhas 408 a 424). O pipeline usa só formas ativas e o
`--min-freq` da preparação.

Uma pasta preparada antes do `dtm_contagens.csv` ainda roda: a etapa soma o
`dtm.csv`, imprime `>>> AVISO` dizendo que a tabela conta UCEs e não
ocorrências e pede para rodar o `run_prepare.py` de novo. O resultado é o de
antes da mudança. O mesmo acontece quando o `dtm_contagens.csv` não tem as
formas (cabeçalho) ou as UCEs (coluna `uce_id`) do `dtm.csv`, por exemplo
depois de trocar só um dos dois arquivos: o aviso diz que as contagens não
correspondem à matriz. O `labbe/manifesto_labbe.json` registra nos parâmetros
a matriz somada (`matriz`, `dtm_contagens.csv` ou `dtm.csv`) e o motivo da
volta ao `dtm.csv` (`matriz_motivo`: `sem_dtm_contagens`,
`dtm_contagens_fora_de_sincronia` ou nulo).

Labbé e Labbé (2003, parágrafo 24) pedem que o texto mais curto passe de 1.000
palavras e que o maior não passe de 10 vezes o menor. A etapa mede o tamanho de
cada grupo em palavras do texto, pela soma da coluna `n_tokens` do
`uce_meta.csv` em todas as UCEs do grupo. Quando o menor grupo tem 1.000
palavras ou menos, ou a razão entre o maior e o menor passa de 10, imprime
`>>> AVISO` com a grandeza usada e o tamanho de cada grupo, e calcula mesmo
assim. Numa pasta preparada sem a coluna `n_tokens`, o aviso usa os totais da
tabela forma x grupo e diz que é uma aproximação. No `corpus_synth`, com o
fluxo acima, os grupos têm 810, 799 e 786 palavras, e o aviso aparece.

O cálculo (`labiialex_pipeline/labbe.py`) é um port, reescrito em Python, do
`distance-labbe.R` do IRaMuTeQ 0.8 alpha 7. Em cada par, o texto de total
maior é reescalado pela razão entre os totais. No empate de totais, o segundo
texto do par faz o papel de maior, como no script. O numerador soma a diferença
absoluta nas formas comuns, nas formas só do texto menor e nas formas só do
maior com valor reescalado de pelo menos 1. O denominador é o total do menor
mais os valores reescalados do maior que chegam a 1.

O cabeçalho do `distance-labbe.R` traz o aviso `NEED TEST` do autor: o próprio
autor marcou o script como não testado. Os limiares do numerador e do
denominador são diferentes. Uma forma comum com valor reescalado entre 0 e 1
entra no numerador e fica fora do denominador. O port mantém esses limiares
como no script oficial, sem ajuste, por decisão do Dr. Wilson de 14/12/2026.

A versão 1.0.9 do IRaMuTeQ, de onde vinham os Rscripts usados até aqui, difere
da 0.8a7 na linha 32 do script: usa `>1` no lugar de `>=1` na soma do
denominador quando o segundo texto do par é o maior. O port segue a 0.8a7, com
`>=1` nos dois casos. A diferença aparece quando o segundo texto do par é o
maior e alguma forma dele tem valor reescalado exatamente 1, comum ou só do
maior. A 1.0.9 tira essa forma do denominador e o numerador não muda.

O `tests/test_labbe.py` compara o port com a saída do script oficial gravada em
`tests/fixtures/labbe` (tolerância 1e-12, sem R na integração contínua). O
`README.md` da pasta traz o comando de geração e a proveniência. No
`corpus_synth`, a matriz do port é igual, bit a bit, à do script 0.8a7 e à da
1.0.9, conferido de novo sobre a tabela de ocorrências. Sobre a tabela de
UCEs com a forma, em relação ao `labbe_distance.csv` das versões que ainda
usavam o R, gravado com 15 algarismos significativos, a maior diferença era
4,4e-16.

### Conferência com o método publicado

A conferência foi feita em 15/12/2026, no PR #67, que foi fechado sem merge, e
o resultado que continua válido fica registrado aqui. A definição seguida é a
fórmula (3) de Labbé e Labbé (2003, parágrafos 11 a 18 e 24,
https://doi.org/10.4000/corpus.31). O texto menor A tem N_a ocorrências, o
maior B tem N_b, U = N_a / N_b e a frequência esperada em A de um vocábulo de
B é E = F_b x U. O cálculo cobre o vocabulário de A e os vocábulos de B com
E >= 1. A distância é a soma de |F_a - E| nesse conjunto, dividida pela soma
de N_a com os E >= 1.

O `distance-labbe.R` 0.8a7 e o port implementam essa fórmula sem desvio: os
três grupos de formas do numerador, o piso E >= 1 só nas formas ausentes do
texto menor e o denominador. Os limiares diferentes no numerador e no
denominador estão no texto publicado. O `>=1` da 0.8a7 é o do texto publicado,
e a 1.0.9, com `>1`, diverge dele.

Continuam duas divergências com o método publicado:

1. Corte de 0,5. Os autores eliminam os resultados abaixo de 0,5 (2003,
   parágrafo 24), e o IRaMuTeQ e o pipeline não aplicam esse corte. O PR #67
   mediu no `corpus_synth` um efeito de no máximo 0,002, sobre a tabela de
   UCEs com a forma usada até a versão 1.38 do catálogo. O efeito sobre a
   tabela de ocorrências não foi medido de novo.
2. Tamanho do texto. Na fórmula, N_a e N_b são as ocorrências de todo o
   texto. No pipeline, são os totais das colunas da tabela forma x grupo,
   que soma só as formas ativas que passam o `--min-freq` da preparação. Por
   isso N_a e N_b ficam menores que a extensão de cada texto.

As condições de tamanho do mesmo parágrafo 24 (texto menor com mais de 1.000
palavras e razão de tamanhos de até 10) não tinham aviso na data da
conferência. A v1.0.1 (catálogo v1.39) trouxe o `>>> AVISO` descrito acima,
que mede o tamanho em palavras do texto, e corrigiu a contagem de UCEs no
lugar de ocorrências, outra divergência registrada no PR #67.

## Emoções (léxico NRC)

```bash
$PY run_emotions.py --prepared output/MEU --variables tema
```

O `run_emotions.py` conta, por documento, as ocorrências de cada uma das 8
emoções do NRC (raiva, antecipação, nojo, medo, alegria, tristeza, surpresa e
confiança) e da valência (negativo e positivo). O léxico é o NRC em português
do syuzhet 1.0.7 (`get_sentiment_dictionary("nrc", language = "portuguese")`),
traduzido automaticamente. O `r/emotions_reference.R` só exporta esse léxico e
a versão do syuzhet. A contagem é do Python (`labiialex_pipeline/emotions.py`),
com estas regras:

- Léxico: cada palavra passa a NFC e a minúsculas. Saem as linhas repetidas de
  palavra e sentimento (1.536 das 13.901 no syuzhet 1.0.7) e as entradas com
  espaço ou hífen (258, como "café da manhã" e "bem-aventurado"). Ficam 5.228
  palavras.
- Variantes do Acordo Ortográfico de 1990 (Decreto 6.583/2008): a tabela
  `labiialex_pipeline/variantes_acordo1990.csv` traz 24 entradas do léxico
  escritas antes do Acordo ou em português lusitano, a grafia brasileira
  vigente de cada uma, a base do Acordo que a fundamenta e a consulta ao VOLP
  da ABL. Nas 19 grafias anteriores ao Acordo (trema, éi e ói, voo, feiura), a
  variante recebe os sentimentos da entrada original, e a original continua:
  "diarreia" e "diarréia" casam. Nas 5 lusitanas (distracção, desafectada,
  projécteis, incómodo, vómitos), a original sai do casamento, e a forma
  brasileira recebe os sentimentos dela. "distração" já estava no léxico e fica
  como estava, sem os sentimentos de "distracção". Forma brasileira que já está
  no léxico nunca é fundida. Com o syuzhet 1.0.7, entram 23 formas e saem 5, e
  ficam 5.246 palavras no casamento. O hash do léxico no `emotions.json`
  continua o do léxico exportado, sem as variantes.
- Texto: o mesmo tokenizador das outras etapas, seguido de NFC.
- Casamento exato, com acento: "esperança" casa com "esperança", e "forca"
  não casa com "força". Não há modo sem acento, porque ele junta palavras de
  emoções diferentes do próprio léxico (força e forca, babá e baba, ladrão e
  ladrao) e faz o artigo "as" casar com "ás".
- Contagem por ocorrência: cada token que casa soma 1 em cada sentimento da
  entrada. A palavra repetida no documento conta de novo. As partes de uma
  entrada multipalavra casam sozinhas quando estão no léxico ("café" e "manhã"
  em "café da manhã").

Grava em `emotions/`:

| Arquivo | Conteúdo |
|---|---|
| `emotions_per_doc.csv` | Uma linha por documento: as 10 contagens em português, `n_tokens`, `n_casados` (tokens com pelo menos um sentimento) e as variáveis do metadata. |
| `emotions_auditoria_tokens.csv` | Uma linha por token: `doc_id`, `posicao`, `token`, os sentimentos casados, separados por barra vertical, e `variante_de`, a entrada original quando o token casou por uma variante do Acordo de 1990 (vazia nos demais casos). Traz o texto do corpus, então fica só na pasta de saída. |
| `emotions.json` | Versão do syuzhet, hash normalizado do léxico exportado (pares únicos em ordem de bytes), linhas lidas, repetidas, multipalavra e palavras do léxico. No bloco `variantes`, a tabela, o SHA-256 do arquivo dela, as variantes acrescentadas, substituídas, já presentes e com a original fora do léxico, as grafias lusitanas tiradas e as palavras no casamento. Por fim, os totais de tokens e de tokens casados. |
| `emotions_overall.csv` e `.png` | Média de ocorrências por documento de cada emoção no corpus. |
| `emotions_by_<variável>.csv` e `.png` | A mesma média por valor da variável. |
| `_lexico_nrc.csv` e `_syuzhet_versao.txt` | O léxico e a versão exportados pelo R. São apagados antes de cada chamada ao R. |

Se o R sai com código diferente de zero, ou não grava o léxico, a etapa termina
com "ERRO: ..." no stderr e código 3, sem ler saída de rodada anterior.

O `--variables` com nome que o corpus não tem para com `ERRO:` e lista as que
existem. Uma variável com o nome de uma coluna da etapa (`doc_id`, `n_tokens`,
`n_casados` ou um dos 10 sentimentos) também para. No nome de
`emotions_by_<variável>`, `/`, `:` e barra invertida viram `_`. A etapa apaga os
gráficos `emotions_by_*` que a rodada não gravou. Para guardar o gráfico de
outra rodada, copie-o antes.

Até a versão anterior, a etapa usava o `get_nrc_sentiment` do syuzhet, que
divide o texto por `[^A-Za-z']+` e perde toda palavra com acento ou cedilha:
"esperança" virava "esperan" e "a". Todos os números das emoções mudam. No
`corpus_synth`, a confiança média passa de 2,00 para 28,00 ocorrências por
documento, e 841 dos 2.395 tokens casam com o léxico.

## Saturação lexical incremental

```bash
$PY run_saturation.py --prepared output/MEU --variavel tema
```

O `run_saturation.py` acrescenta um grupo por passo e mede, a cada passo k
(primeiros k grupos acumulados), a proporção de formas novas, o Rand ajustado da
CHD entre o passo anterior e o atual e o Jaccard das formas características. Um
critério está cumprido no primeiro k em que o valor cruza o limiar e se mantém
até o último passo. A saturação estrutural junta o Rand e o Jaccard, e a
combinada é o mais tardio dos três critérios, só quando os três foram atingidos.
O `run_all.py` não roda esta etapa.

- Grupo: a coluna `--variavel` do `uce_meta.csv` (padrão `grupo`). Sem ela, o
  script avisa com `>>> AVISO` e usa o `uci_id`, e cada documento vira um grupo.
- UCE sem valor na variável: conta como sem valor o campo vazio, o só com
  espaço e o texto que o `read_csv` do pandas lê como NA ("NA", "null", "None",
  "nan" e os demais), pela mesma regra da AFC (RN-05, seção Variável sem valor
  em parte das UCEs), com a mesma função (`labiialex_pipeline/variaveis.py`).
  A UCE sem valor fica fora da curva, sem grupo "sem valor", e uma linha
  `>>> AVISO` traz a contagem e o nome da variável, sem valor. O
  `saturation_summary.json` grava a contagem em `uces_sem_valor`, zero
  incluído. Fora da lista de NA do pandas, o texto é valor: "none", "NAN" e
  qualquer outra grafia de "none" ou "nan" que não esteja na lista são
  grupos, e o valor não é aparado. A UCE que não está no `uce_meta.csv` (e o
  rótulo `?`) segue fora da curva, sem o aviso. Variável sem nenhum rótulo
  válido para com "ERRO: ..." e código 2. Antes, o rótulo só com espaço
  virava grupo, as grafias de "none" e "nan" fora da lista do pandas saíam da
  curva, e a variável vazia em todas as UCEs parava com `AttributeError` no
  pandas 3.
- Ordem: natural pelos números do rótulo (1, 2, ..., 10; G2 antes de G10). O
  texto fora dos números compara com caixa, como na ordem de texto: "Grupo 10"
  vem antes de "grupo 3". O `--ordem 3,1,2` dá a ordem explícita. O grupo com
  vírgula no nome vai entre aspas duplas:
  `--ordem '"Unidade A, manhã","Unidade B"'`. Rótulo vazio, repetido, que não é grupo do corpus ou grupo deixado de
  fora param com "ERRO: ..." e código 2.
- Saturação temática: só com `--thematic-k`, o número de grupos acumulados em
  que a equipe declarou a saturação temática. Sem a opção, a figura não traz a
  linha dela, o JSON grava `null` e o console não cita a temática.
- Categorias temáticas: só com `--categorias`, um arquivo com as colunas
  `categoria` e `semente`, lido como os sinônimos (separador tirado da primeira
  linha, NFKC, minúsculas, cabeçalho opcional). As sementes são comparadas como
  escritas com as formas da matriz, que já são lemas. Uma linha `>>> AVISO`
  lista as sementes que não são forma da matriz e as que são, mas ficam abaixo
  do `--min-freq` no corpus inteiro e por isso não contam na cobertura. Sem o
  arquivo, a cobertura não é calculada (`{}` no JSON). O ROTEIRO traz um
  exemplo.
- Falha da CHD num passo, ou CHD que não divide o corpus (menos de 2 classes): o
  motivo fica na coluna `chd_erro`, o console avisa com `>>> AVISO`, e o passo
  quebra a sustentação do Rand, do Jaccard e da combinada. O critério do
  vocabulário não depende da CHD.

Grava em `saturation/`:

| Arquivo | Conteúdo |
|---|---|
| `saturation_chronological.csv` | Uma linha por passo, na ordem dos grupos: `k`, `grupos`, `vocab`, `novas`, `new_ratio`, `chd_ari`, `char_jaccard`, `chd_erro` e, com `--categorias`, uma coluna `cat_<categoria>` por categoria. |
| `saturation_summary.json` | `ordem_dos_grupos`, `saturacao_estrutural`, `saturacao_combinada`, `saturacao_por_criterio`, `saturacao_tematica_declarada`, a saturação estrutural em `--runs` ordens aleatórias, os limiares, a cobertura das categorias (vazia sem `--categorias`) e `uces_sem_valor`, o número de UCEs sem valor na variável, zero incluído. |
| `saturation_curve.png` | As três métricas por passo, uma em cada painel, com o limiar escrito e a linha da saturação estrutural (ou da combinada, quando só ela foi atingida) e, com `--thematic-k`, a da temática. |

O console descreve cada critério como "após k grupos acumulados (último:
<rótulo>)". Até a versão anterior, a ordem era a de texto dos rótulos (1, 10,
11, 2...), o `--thematic-k` tinha padrão 3, as categorias de um estudo de
alimentação em oncologia pediátrica vinham fixas no código, a falha da CHD
sumia sem aviso e contava como critério cumprido, e o JSON chamava a combinada
de `saturacao_lexical_cronologica`.

## Atalho: pipeline completo num comando

```
$PY run_all.py --corpus corpus_synth --out output/ESTUDO \
    --stopwords config_med/stopwords.txt --n-classes 4 --k 4 --top 80 \
    --kwic comida,enjoo
```

Antes de abrir o corpus, o comando confere o ambiente. Roda o diagnóstico do
`run_doctor.py` e a paridade com o R deste computador, que refaz as saídas do
`ca` e do `textometry` sobre os fixtures sintéticos e compara com as gravadas.
O estudo para, com código 1 e sem rodar nenhuma etapa, em três casos:

- FALHA fora do grupo R, como pacote Python ausente, `lexique_pt.txt` ausente,
  arquivo de configuração em RTF, corpus vazio ou pasta de saída dentro do
  repositório e fora do `.gitignore`.
- O R deu números diferentes dos gravados em `tests/fixtures/synth`.
- O R está no `PATH` e não rodou os scripts de referência.

A mensagem diz o que fazer em cada caso. Sem o R, ou sem o `ca` e o
`textometry`, a checagem avisa e o estudo segue só em Python, como descrito
abaixo. As FALHAs do grupo R (`Rscript` ou `syuzhet` ausentes) também só
avisam.

A data, as versões do Python, do R, do `ca` e do `textometry` e o resultado
ficam em `ESTUDO/checagem_ambiente.json`, citado no topo do `report.html`. A
opção `--sem-checagem` pula a conferência, e o registro e o relatório dizem que
ela foi pulada.

Depois da checagem, o comando roda todas as etapas e gera
`output/ESTUDO/report.html` (relatório único com as figuras embutidas). A
opção `--selecao iramuteq` passa ao `run_chd.py` e troca as classes de
`--n-classes` pela seleção do IRaMuTeQ. A opção `--text-column` passa ao
`run_prepare.py` a coluna de texto das planilhas, e `--stopwords`, `--synonyms`
e `--expressions` passam à preparação e à checagem. Cada
etapa que falhar é registrada em `ESTUDO/logs/` e o
fluxo continua. Se alguma etapa falhou, o comando termina com código 1. A
distância de Labbé exige uma variável de grupo no metadata com pelo menos dois
grupos. Sem ela, ou com um grupo só, essa etapa é pulada com aviso. Sem `LABIIALEX_RSCRIPTS`, a CHD roda só em Python, sem o
cruzamento com o `CHD.R`.

Se a pasta de saída já tem uma rodada, a rodada nova grava por cima. O relatório
só mostra etapa da preparação atual. A que é de outra preparação, ou que não
terminou, aparece com uma frase que diz o que rodar, e as etapas que falharam
ficam listadas no alto. O `report.html` antigo sai da pasta quando a preparação
nova termina. Se a preparação falha, os resultados anteriores ficam.

Para interromper, use Ctrl+C. O `run_all.py` encerra a etapa em curso, grava o
`manifesto.json` e termina com código 130. O relatório gerado depois disso diz
quais etapas não rodaram.

Sem o `Rscript` no `PATH`, a CHD, a AFC com especificidades, a similitude e a
LDA rodam só em Python. Os arquivos de comparação dessas etapas
(`comparison.json` na CHD e `*_comparison.json` nas demais) saem sem o lado R,
e o campo `r_reference` da CHD fica `null`. As emoções dependem do R para
exportar o léxico NRC e terminam com "ERRO: ..." no stderr e código 3. A
distância de Labbé roda em Python e não depende do R. O `report.html` é gerado mesmo assim, e o comando termina com código 1. No
`corpus_synth`, com `LABIIALEX_RSCRIPTS` definida e sem `--kwic`, o resumo
final mostra 12 de 13 etapas com sucesso (falha `emocoes`). O `run_doctor.py`
acusa esse caso antes da análise. Para ter o lado R, instale o R (ver Instalação) e
confira se `Rscript --version` responde no terminal.

Cada etapa e o `run_all.py` gravam um manifesto com o que a rodada usou (ver
"Manifesto da rodada").

Para o passo a passo e a interpretação, ver `ROTEIRO.md`.

### Interpretação breve

O `report.html` traz, abaixo do título de cada seção, um bloco curto com o que os
números da rodada mostram, e embaixo de cada figura uma frase sobre ela. A
interface e o caderno mostram o mesmo texto. Ele é feito por regras fixas a partir
dos arquivos da pasta, sem inteligência artificial. A mesma rodada dá sempre o
mesmo texto, e nenhum dado sai da máquina.

O bloco ajuda a começar a leitura e não substitui a volta às falas. Ele não dá
nome às classes, não escolhe o número de classes e não diz o porquê de um
resultado. Confira cada frase nos segmentos antes de levar ao artigo.

Na interface, os nomes que você dá às classes entram no relatório. Pelo Terminal,
grave um arquivo como este e rode o `report.py` de novo:

```json
{"divisao": "0a1b2c3d4e5f", "nomes": {"1": "Rotina do hospital", "2": "Família"}}
```

```
$PY report.py --prepared output/ESTUDO --nomes-classes nomes.json
```

O campo `divisao` são as 12 primeiras letras do SHA-256 do `chd/chd_classes.csv`
(`shasum -a 256 output/ESTUDO/chd/chd_classes.csv` no macOS). Se a CHD for refeita
e a divisão mudar, os nomes não entram, e o console avisa.

## Caderno passo a passo

> Aviso de LGPD: o Jupyter grava as saídas das células dentro do `.ipynb`
> quando o caderno é salvo. Com corpus real, essas saídas trazem formas do
> corpus (termos dos tópicos, comunidades da similitude). Antes de usar
> corpus real, copie o caderno para fora do repositório (para a pasta do
> estudo, fora do Git) e trabalhe na cópia. Rodando de dentro do
> repositório, a célula de parâmetros para com `PipelineError` se o corpus
> não for o `corpus_synth`. O `.gitignore` ignora todo `.ipynb` do clone que
> não seja o oficial, em qualquer pasta, e o `.ipynb_checkpoints/`, e um
> teste falha se o oficial tiver saída.

O `notebooks/analise_passo_a_passo.ipynb` roda o mesmo estudo do comando
único, uma etapa por célula, para acompanhar e interpretar cada resultado
antes de seguir (RN-44). Não há lógica própria no caderno: a lista de passos,
com os scripts e os argumentos, sai de `run_all.passos_do_estudo`, e cada
célula chama o `run_step`, a checagem do ambiente e o manifesto da rodada do
próprio `run_all.py`. Com os mesmos parâmetros, as saídas, os logs e os
manifestos são os mesmos do `run_all.py`.

| Célula | O que roda |
| --- | --- |
| `parametros` | Lê os parâmetros e monta os argumentos pelo parser do `run_all.py`. |
| `etapa-00-checagem` | Checagem do ambiente (ou o registro de que foi pulada) e a pasta de saída. |
| `etapa-01-preparacao` a `etapa-10-relatorio` | Preparação, CHD, AFC e especificidades, similitude, LDA, Labbé, emoções, complementares, KWIC e relatório, na ordem do `run_all.py`. |
| `etapa-11-manifesto` | O `manifesto.json` da rodada e o resumo das etapas. |
| `opcional-*` | Sentimento, saturação, janela deslizante, explorador, tópicos por embeddings e outras análises do `run_extras.py`, desligadas por padrão. |

A preparação que falha para o caderno, como no `run_all.py`. Etapa que falha
depois dela fica registrada e as demais seguem. Se o `manifesto.json` da
rodada não puder ser gravado, a célula do manifesto para com
`PipelineError` (o `run_all.py` termina com código 1). Os erros do caderno
são `PipelineError`, fora a pasta do repositório não encontrada
(`FileNotFoundError`), que acontece antes de o pacote poder ser importado.
Termo repetido no KWIC roda duas vezes, como no `run_all.py`. As células
opcionais rodam só com `RODAR_... = True`, gravam o log em `logs/` e o
manifesto na pasta delas, e não entram no `manifesto.json` da rodada.

As células opcionais rodam o script com o Python do kernel do caderno. Os
tópicos por embeddings pedem o torch e as demais dependências de
`requirements_embeddings.txt`: se elas estão no `.venv-embeddings`, abra o
caderno com o kernel desse ambiente ou rode o `run_embeddings.py` nele pela
linha de comando. Sem elas no kernel, a etapa para com `ERRO:`.

### Parâmetros

Sem nada definido, o caderno roda o exemplo no `corpus_synth`, com as mesmas
opções do comando do "Atalho", e grava em `output/notebook_exemplo`. Cada
parâmetro vem de uma variável de ambiente, lida quando o kernel abre:

| Variável | Padrão | Opção do `run_all.py` |
| --- | --- | --- |
| `AQS_NB_REPO` | a primeira pasta acima do caderno com o `run_all.py` | (pasta do repositório) |
| `AQS_NB_CORPUS` | `corpus_synth` | `--corpus` |
| `AQS_NB_OUT` | `output/notebook_exemplo` | `--out` |
| `AQS_NB_STOPWORDS` | `config_med/stopwords.txt` (vazia: sem lista) | `--stopwords` |
| `AQS_NB_N_CLASSES` | `4` | `--n-classes` |
| `AQS_NB_K` | `4` | `--k` |
| `AQS_NB_TOP` | `80` | `--top` |
| `AQS_NB_KWIC` | `comida,enjoo` | `--kwic` |
| `AQS_NB_SEM_CHECAGEM` | desligada (`1` liga) | `--sem-checagem` |
| `AQS_NB_PSEUDONIMIZAR` | desligada (`1` liga) | `--pseudonimizar` |
| `AQS_NB_CHAVE` | nenhuma | `--chave` |
| `AQS_NB_OPCOES` | nenhuma | outras opções, como na linha de comando |

O dicionário vem de `LABIIALEX_DICT`, como no `run_all.py`. Na cópia fora do
repositório, defina `AQS_NB_REPO` ou edite os padrões da célula
`parametros`. Caminhos relativos valem a partir da pasta do caderno.

### Instalação e uso

Depois do núcleo, no mesmo ambiente virtual:

```
./.venv/bin/pip install --require-hashes --only-binary :all: --no-deps \
    -r requirements_notebook.lock.txt
```

O lock fixa 34 pacotes com o SHA-256 das rodas para Linux x86_64 e macOS
arm64 em Python 3.12. A roda do `debugpy` no macOS pede o macOS 15 ou
superior. Em outra plataforma, use o `requirements_notebook.txt`, que fixa
só os 3 pacotes diretos (nbclient 0.11.0, nbformat 5.11.1 e ipykernel
7.4.0). O VS Code abre o caderno só com o `ipykernel`. Para abrir no
navegador, instale também o JupyterLab, que fica fora do lock.

Ressalva de segurança: o `ipykernel` 7.4.0 depende do `nest-asyncio2`
1.7.4, continuação do `nest-asyncio` mantida numa conta pessoal
(`Chaoses-Ib/nest-asyncio2`), projeto de novembro de 2025, sem atestado de
publicação no PyPI. O hash do lock fixa o arquivo conferido em 17/12/2026.
Nenhuma das dependências tinha aviso conhecido no OSV nessa data.

Para rodar o caderno inteiro sem abrir o Jupyter, como o teste faz:

```
AQS_NB_SEM_CHECAGEM=1 $PY -c "import nbformat; from nbclient import NotebookClient; \
nb = nbformat.read('notebooks/analise_passo_a_passo.ipynb', as_version=4); \
NotebookClient(nb, resources={'metadata': {'path': 'notebooks'}}).execute()"
```

### Conferência

Não há método novo. A conferência (RNF-03) é a igualdade com o `run_all.py`:
o `tests/test_notebook.py` roda o caderno inteiro com o `nbclient` no
`corpus_synth` e um `run_all.py` com as mesmas opções em outra pasta, e
compara o SHA-256 de cada arquivo de saída, com o caminho da pasta, a `data`,
o `commit` e a hora da checagem normalizados, e exige as etapas na ordem do
`run_all.py`, todas com sucesso (só as emoções podem falhar, quando não há
`Rscript` no `PATH`), e o código de saída do `run_all.py` coerente com
isso. O mesmo arquivo confere, sem
Jupyter, a estrutura do caderno: sem saídas, `execution_count` nulo, ids de
célula fixos, metadado só com `kernelspec` e `language_info`, sem travessão,
sem caminho absoluto e as células cobrindo os passos do `run_all.py` na
ordem.

## Manifesto da rodada

Cada etapa grava um manifesto em JSON na pasta da sua saída, e o `run_all.py`
grava outro na raiz. O manifesto registra o que a rodada usou, para citar no
método do artigo e para conferir a rodada depois. Não traz texto do corpus nem
caminho de pasta. Os nomes dos arquivos do corpus entram no manifesto. Se um
nome identifica o participante, renomeie o arquivo antes da rodada ou não
compartilhe o manifesto.

| Arquivo | Onde fica |
|---|---|
| `manifesto.json` | Raiz da saída, só no `run_all.py`. Lista as etapas, com o resultado e o manifesto de cada uma. |
| `manifesto_prepare.json` | Raiz da saída. É o registro da preparação, que as demais etapas usam como referência. |
| `manifesto_<etapa>.json` | Pasta de cada etapa: `chd`, `afc_spec`, `simi`, `lda`, `labbe`, `emotions`, `saturation` e `sentiment`. |
| `extras/manifesto_extras_<chamada>.json` | Um por chamada do `run_extras.py`: `wordcloud`, `wordcloud_classes`, `ngrams_n2`, `ngrams_n3`, `heatmap`, `yake_n3`, `wordtree_<termo>_<direção>`, com o termo em NFC e a direção `right`, `left` ou `both`, `ngram_net_n<n>_<índice>` quando a rede de n-gramas é pedida, `corpus_colorido`, `associacoes_<foco>`, um por foco da consulta, `expressoes_candidatas`, com o nome do CSV e do TXT, `resumo`, `conceitos`, `keyness_<alvo>`, com o nome do CSV, `ppmi_pares`, com o nome do CSV, `mapa_topicos`, `mapa_tematico` e `nuvem_classes`. |
| `janela/manifesto_janela.json` | Pasta `janela`, só no `run_janela.py`. |
| `explorador/manifesto_explorador.json` | Pasta `explorador`, só no `run_explorador.py`. Não traz parâmetro, porque a única opção é a pasta. |
| `embeddings/manifesto_embeddings.json` | Pasta `embeddings`, só no `run_embeddings.py`. Traz também as versões de sentence-transformers, tokenizers, torch e transformers. |
| `kwic/manifesto_kwic_<termo>_<modo>.json` | Um por termo e modo do `run_kwic.py`, com o termo em NFC, como no nome do CSV. No modo regex, `kwic/manifesto_kwic_<stem>_regex_<hash>.json`, com a expressão no campo `parametros`. |

O manifesto de uma etapa só é gravado quando a etapa termina com código 0. Se o
manifesto não puder ser gravado ou um arquivo não puder ser lido para o hash, a
etapa termina com código 4 e escreve uma linha `>>> [FALHOU] manifesto`, que diz
que as saídas da etapa estão gravadas e só o manifesto falhou. O JSON sai com as chaves em ordem, UTF-8 e recuo de 2 espaços. Os campos são:

- `etapa` e `parametros`: os parâmetros efetivos, ou seja, os da linha de
  comando depois dos padrões. Caminhos de entrada e de saída não entram. Os
  rótulos de `--drop-speakers` e os de grupo do `--ordem` da saturação também
  não, porque podem ser nomes de pessoas: o manifesto guarda só a quantidade e
  o SHA-256 da lista.
- `commit` e `commit_sujo`: o `git rev-parse HEAD` da pasta do pipeline e se há
  arquivo versionado alterado. Fora de um clone, os dois ficam `null`.
- `versao_pipeline`: o `version` do `CITATION.cff`, que é o da última versão
  publicada. Entre duas publicações, quem separa um código do outro é o `commit`.
  Sem o arquivo, fica `null`. Manifesto de rodada antiga também traz `null`.
- `python` e `pacotes`: as versões do Python, de numpy, pandas, scipy,
  scikit-learn, networkx e igraph, lidas do metadado de instalação.
- `r`: as versões do R, do `ca` e do `textometry`, copiadas do
  `checagem_ambiente.json` quando ele existe. O manifesto não chama o R. Sem
  esse registro, ou com `--sem-checagem`, o campo fica `null`.
- `corpus`: nome, tamanho e SHA-256 de cada arquivo, mais um hash agregado.
  Entram os arquivos do primeiro nível da pasta, inclusive o `metadata.csv`,
  que define as variáveis e por isso conta. Como no importador, arquivos
  ocultos, travas `~$` do Word e subpastas ficam de fora. O agregado é o
  SHA-256 das linhas `<sha256>  <nome>` em ordem de nome, então renomear um
  arquivo também o muda.
- `dicionario`: nome, tamanho e SHA-256 do `lexique_<lang>.txt`, do `key.cfg` e
  do `expression_<lang>.txt`. O `lexique` leva também o hash normalizado e a
  origem, quando o hash é de um dicionário conhecido. O campo `fonte` diz de
  onde vem a descrição. Na preparação e nas etapas que recarregam o dicionário
  (LDA, n-gramas, árvore de palavras, YAKE, candidatos a expressão, conceitos,
  keyness, KWIC, sentimento e mapa entre tópicos com a LDA por UCE), `fonte`
  é `em uso`. Nas etapas que só leem a matriz da preparação (CHD, AFC,
  similitude, Labbé, emoções, saturação, nuvem, nuvem por classe, mapa de
  calor, PPMI, mapa temático e mapa entre tópicos com a LDA por UCI), o
  campo copia
  o que o `manifesto_prepare.json` registrou e `fonte` é `preparação`, porque
  essas etapas não usam o dicionário que está no disco agora.
- `configuracao`: nome, tamanho e SHA-256 dos arquivos de stopwords, sinônimos
  e expressões, do léxico extra do `run_sentiment.py` e do dicionário de
  conceitos do `run_extras.py --what conceitos`.
- `impressao`, só no `manifesto_prepare.json`: o SHA-256 do conteúdo da
  preparação (os cinco CSV que as etapas leem, o corpus, o dicionário e as
  listas). Não depende da pasta nem da data. O manifesto de cada etapa a repete em
  `preparacao`, e é assim que o relatório sabe se a etapa é da preparação atual.
- `data`: data e hora da rodada. Quando a preparação é refeita sem mudança, o
  `manifesto_prepare.json` traz também `impressao_desde`, a data da primeira. As
  demais chaves não mudam entre duas rodadas com a mesma entrada, salvo `commit` e
  `commit_sujo`.
- `avisos`: os avisos da etapa, descritos abaixo.

### Hash normalizado do dicionário

O `lexique` do IRaMuTeQ circula com fim de linha CRLF, linhas vazias e ordem
diferente, e o conteúdo é o mesmo. Para comparar dicionários, o manifesto
tira o CR, descarta as linhas vazias e as repetidas e ordena as linhas pelos
bytes. O comando equivalente no terminal é:

```
tr -d '\r' < lexique_pt.txt | grep -v '^$' | LC_ALL=C sort -u | shasum -a 256
```

O `LC_ALL=C` importa. Sem ele o `sort` ordena pela regra do idioma e dá outro
hash. Os dois hashes conhecidos do `lexique_pt.txt`, conferidos em 14/12/2026:

| Hash normalizado | Origem gravada |
|---|---|
| `0ac982b1b66fbbf678a91dccf06f877bcee21c5d77fd1108dae2d9bb51baa596` | IRaMuTeQ 0.8 alpha 7 (o labiia_lex 1.0.9 tem o mesmo) |
| `080af351c6d18d1f50023347090b88b034080fe8ec4f1f9f0b11b4d3d3a51596` | labiia_lex 1.20.1 |

### Aviso quando o dicionário muda

Cada etapa que recarrega o dicionário compara o hash normalizado do `lexique`
que ela usa (o do caminho gravado em `prepared.json`) com o registrado em
`manifesto_prepare.json`. As etapas que só leem a matriz da preparação não
comparam, porque seguem com o dicionário da preparação. Se os hashes diferem, ou se o arquivo sumiu, a etapa
escreve uma linha `>>> AVISO` no console, que o `run_all.py` repassa, e grava o
texto no campo `avisos` do manifesto dela. A rodada segue. Pasta preparada sem
`manifesto_prepare.json`, feita por versão anterior do pipeline, também gera
aviso, porque não há como conferir. Mudar só o formato do arquivo (CRLF, linha
vazia, ordem) não gera aviso. Para tirar o aviso, refaça a preparação com o
dicionário em uso. O `checagem_ambiente.json` não muda com o aviso.

O `report.html` ganha uma linha, logo depois da linha da checagem, que aponta
os manifestos e traz o hash normalizado do `lexique` da preparação.

### Aviso quando o corpus muda

A preparação grava no `prepared.json` o SHA-256 de cada arquivo do corpus
(`corpus_sha256`) e a coluna de texto das planilhas (`text_column`, `null` na
escolha automática). KWIC, sentimento, LDA, emoções e complementares releem o
corpus e comparam os hashes. Se um arquivo foi alterado, acrescentado ou
removido depois da preparação, a etapa escreve uma linha `>>> AVISO` com os
nomes dos arquivos e segue com o corpus de agora. As etapas que só leem a
matriz (CHD, AFC, similitude) seguem com o corpus da preparação. Para tirar o
aviso, refaça a preparação. Pasta preparada por versão anterior, sem os
hashes, não gera aviso.

## Anonimização

Marcadores de anonimização devem começar com `anon` e conter só letras (ex.:
`anonmae`, `anoncrianca`, `anonhospital`). O pipeline ignora o token com esse
prefixo que não está no léxico (parâmetro `--anon-prefix`, padrão `anon`).
Palavras do léxico como "anonimato" continuam na análise, então nenhuma delas
serve de marcador.

O `auditoria_preparo.json` conta os marcadores que a preparação tirou (motivo
`anon`) sem listar nenhum deles (ver "Auditoria da preparação (Parte 1)").

## Cobertura das funcionalidades

Reinert (CHD+AFC), especificidades, similitude/coocorrência, rede tipo Gephi
(ForceAtlas2 + GEXF), KWIC, LDA, sentimento, emoções (NRC), nuvem de palavras,
bigramas/trigramas, árvore de palavras, heatmap, YAKE e exportação de corpus
para o IRaMuTeQ estão todos implementados. Entrada multiformato
(.txt/.md/.pdf/.docx/.odt/.csv/.xlsx/.zip) coberta.

As saídas ficam em `output/MEU/` (subpastas `chd/`, `afc_spec/`, `simi/`, `lda/`,
`kwic/`, `sentiment/`), em CSV e PNG. A CHD, a AFC, a similitude e a LDA gravam
também um `*comparison.json`, que registra a concordância Python x R quando o
`Rscript` está no `PATH`.

## Estado de validação (corpus sintético com 3 classes plantadas)

- CHD: Rand ajustado Python x CHD.R = 1,0 (partições idênticas) de 2 a 6 classes no
  corpus sintético, numa matriz aleatória com temas plantados e numa matriz
  pequena com dois cortes empatados no qui-quadrado (`tests/fixtures/synth`).
- Seleção de classes do IRaMuTeQ: partição e classe 0 iguais às do
  `find.terminales` do `CHD.R`, com 9 divisões, no corpus sintético e na
  matriz aleatória. Com `nbcl_p1 = K` e `mincl = 1`, a seleção dá a CHD do
  modo `k` de 2 a 6 classes.
- Perfil das classes da CHD: qui-quadrado e sinal iguais aos do
  `new.build.prof` do IRaMuTeQ 0.8a7, com tolerância de 1e-10, em todas as
  formas acima de 3,84, inclusive as do antiperfil ausentes da classe
  (`tests/fixtures/chd_perfil`).
- Perfil oficial das classes (`chd/perfil_oficial.csv`, corte 2): linhas, ordem,
  colunas arredondadas e conjunto de formas iguais aos do `new.build.prof` do
  IRaMuTeQ 0.8a7, e qui-quadrado, percentual e p-valor sem arredondar a 1e-10,
  em 569 linhas de três fixtures (`tests/fixtures/chd_perfil_oficial`).
- AFC: % de inércia idêntico ao pacote `ca` (0,0 pp de diferença).
- Especificidades: correlação Python x `textometry` = 1,0; sinal = 1,0.
- Similitude: árvore máxima com as mesmas arestas, também no empate de peso,
  e o mesmo peso desfeito, bit a bit, que o `do.simi` do IRaMuTeQ 0.8a7
  refeito no igraph 2.3.1 do R, em 66 matrizes de coocorrência e de Jaccard
  (`tests/fixtures/similitude`, arquivos `arv_*`).
- Comunidades por edge betweenness: partição, ordem de remoção das arestas e
  modularidade iguais ao `cluster_edge_betweenness` do igraph 2.3.1 do R em
  seis grafos sintéticos (`tests/fixtures/similitude`, arquivos `eb_*`), e
  partição e limiar iguais aos do `do.simi` refeito no R a partir de matrizes
  de índice (arquivos `mat_*` e `ds_*`).
- Sensibilidade das comunidades: NMI, ARI e modularidade iguais ao `compare`
  e ao `modularity` do igraph 2.3.1 do R, com tolerância de 1e-10, em dois
  grafos sintéticos com oito partições cada (arquivos `sens_*`), sem R e sem
  python-igraph no teste.
- Rede de uma palavra: vizinhos, grau, força e pesos iguais aos do igraph
  2.3.1 do R, com tolerância de 1e-10, em dez casos (arquivos `pal_*`).
- Coocorrência por janela: matriz igual à do laço explícito do R para N = 1 e
  N = 3, com tolerância de 1e-10 (arquivos `janela_*`).
- Centralidades: grau, força, intermediação, proximidade e autovetor iguais
  aos do igraph 2.3.1 do R, com tolerância de 1e-10, num grafo conexo e num
  desconexo (arquivos `cent_*`), sem R e sem python-igraph no teste.
- Pajek e GraphML: reabertos pelo networkx no teste e pelo `igraph::read_graph`
  do R 2.3.1, com os mesmos vértices, arestas e pesos.
- Índices de associação da similitude: os 25 do `proxy` 0.4.27, o `binom.sim`
  do `simi.R`, o `binomial_log` e o `binomial_z` (fórmula refeita em R) iguais
  ao R, com tolerância absoluta de 1e-10, em três matrizes sintéticas
  (`tests/fixtures/similitude`, R 4.4.3), uma delas com 5000 UCEs e cauda do
  binomial abaixo do menor número representável.
- Distância de Labbé: igual, bit a bit, ao `distance-labbe.R` do IRaMuTeQ
  0.8a7 no fixture `tests/fixtures/labbe` e no corpus sintético (R 4.4.3).
- Emoções: contagem igual à de um script R independente
  (`r/emotions_count_reference.R`, léxico do syuzhet 1.0.7) no fixture
  acentuado `tests/fixtures/emocoes`, com e sem o R instalado.
- Sentimento: negação corrigida ("não bom" → negativo), parando na vírgula e
  nos dois-pontos.

## Testes

A suíte roda com `python3 -m pytest` a partir da raiz do repositório e não
precisa do R. Os valores do R ficam gravados em `tests/fixtures/synth`, e o
README da pasta registra a origem e as versões de cada arquivo.

A conferência que vale para cada estudo é a do Mac. O `run_all.py` refaz as
saídas do `ca` e do `textometry` com o R que produz os resultados, antes de
abrir o corpus, e grava o resultado em `checagem_ambiente.json` (ver "Atalho:
pipeline completo num comando"). Os casos, a comparação e as tolerâncias ficam
em `labiialex_pipeline/preflight.py`.

Dois workflows do GitHub Actions servem para mudanças no código:

- `.github/workflows/testes.yml` roda a suíte em Python 3.12 a cada push na
  `main` e em cada PR. Num segundo job, instala o
  `requirements_notebook.lock.txt` e executa o caderno passo a passo pelo
  `tests/test_notebook.py`, com o mini dicionário de `tests/fixtures/lema`
  e `--sem-checagem`.
- `.github/workflows/referencia-r.yml` refaz as mesmas saídas do R pelo
  `tests/test_r_reference.py` e roda os scripts de `r/` que regeneram um
  fixture a partir de entradas congeladas, pelo `tests/test_r_fixtures.py`
  (associações, expressões, n-gramas, similitude, resumo, conceitos,
  keyness, PPMI, mapa entre tópicos, mapa temático, k-means dos tópicos por
  embeddings e janela deslizante). Roda sob demanda e em
  PR
  que mexe em qualquer arquivo de `r/`, nos fixtures ou na comparação, com o
  CRAN congelado em 10/09/2026 e com as versões do dia. Se só a versão do dia
  falhar, o R ou um pacote mudou, e a paridade com o Python precisa ser
  revista.

Os mesmos testes rodam no Mac, com o R e os pacotes instalados:

```bash
python3 -m pytest tests/test_r_reference.py -v
LC_ALL=en_US.UTF-8 python3 -m pytest tests/test_r_fixtures.py -v
```

Sem o R, esses testes aparecem como pulados. O `tests/test_r_fixtures.py`
precisa também do `igraph`, do `proxy`, do `quanteda` e do
`quanteda.textstats` do R, e lista no cabeçalho os scripts
que ficam fora e o motivo. O CHD.R do IRaMuTeQ fica fora do CI, porque os
Rscripts não são redistribuídos.

O teste de execução do `tests/test_notebook.py` (marca `notebook`) fica
pulado sem o `nbclient`, o `nbformat` ou o `ipykernel`, e falha com
`AQS_EXIGIR_NOTEBOOK=1`, que o job do caderno define. Usa o dicionário de
`LABIIALEX_DICT` quando a variável existe e o mini dicionário sintético
quando não. Para pular só ele: `python3 -m pytest -m "not notebook"`.

O `tests/test_embeddings_modelo_real.py` usa o modelo dos tópicos por
embeddings e fica pulado sem a variável `AQS_MODELO_EMBEDDINGS`. Os demais
testes da etapa usam um codificador falso e rodam sem torch. Ver "Tópicos
por embeddings (Parte 9)".

Os testes dos leitores de .odt, .xlsx e .pdf precisam do `odfpy`, do
`openpyxl` e do `pdfminer.six`. O `testes.yml` instala os três, e no Mac eles
aparecem como pulados quando o pacote falta.

Os três casos do dicionário real na lista congelada do `is_active`
(`tests/fixtures/auditoria_preparo`) precisam da variável `LABIIALEX_DICT` e do
dicionário com o SHA-256 registrado no fixture. No CI, os seis testes desses
casos aparecem como pulados.

## Correções aplicadas em relação ao código original

- Tokenização única Unicode (sem o defeito `[À-ÿ]` que incluía × e ÷).
- Texto e arquivos de configuração normalizados em NFKC antes da tokenização.
  Acento decomposto, ligadura de PDF ("ﬁ"), ordinal ("1ª") e sobrescrito
  ("m²") deixam de gerar formas falsas. A consulta do KWIC e da árvore de
  palavras e o léxico do `--lexicon` do sentimento passam pela mesma
  normalização.
- Palavras unidas por sublinhado no corpus ("bem_estar") ficam inteiras, como
  no IRaMuTeQ.
- Arquivos de configuração: BOM ignorado, sinônimos com ponto e vírgula (CSV
  do Excel em português) e arquivo vazio aceitos, expressões com hífen casam
  com o texto.
- O prefixo de anonimização não descarta mais palavras do léxico
  ("anonimato").
- Classe fora do `key.cfg` com a chave 0 do IRaMuTeQ 0.8a7, nem ativa nem
  suplementar, no lugar do antigo fallback por família (ver "Estado ativo ou
  suplementar pelo lema (Parte 1)").
- Estado ativo ou suplementar decidido pelo lema, pela classe da primeira forma
  dele no corpus, como no IRaMuTeQ 0.8a7 (ver "Estado ativo ou suplementar
  pelo lema (Parte 1)"). Antes, cada forma tinha o estado da própria classe.
- AFC: % de inércia sobre a inércia total (não sobre eixos truncados).
- Formas características por qui-quadrado sem correção de Yates (convenção
  IRaMuTeQ), limiar 3,84, com o antiperfil (sinal `-`) junto do perfil.
  Dentro da CHD, a eliminação das formas sub-representadas da linhagem
  mantém o limiar adaptativo e o Yates do `CHD.R`, porque deles depende a
  partição.
- Similitude: célula `d = nrow` (UCEs), como no caminho que o IRaMuTeQ executa
  (o trecho do `simi.R` com `ncol` é código morto), e matriz binarizada.
- Similitude: o -Inf de um índice vira 0 também quando não há Inf, caso em
  que o trecho oficial para com erro por `maxmat` indefinido (ver "Índices de
  associação da similitude (Parte 4)").
- Sentimento: tratamento de negação; léxico embutido e editável (sem download
  remoto não verificado).
- Emoções: a contagem saiu do `get_nrc_sentiment` do syuzhet, que perdia as
  palavras acentuadas, e passou ao Python, por ocorrência e com casamento
  exato com acento (ver "Emoções (léxico NRC)").
- Emoções: o léxico NRC ganha a grafia brasileira vigente de 24 entradas
  escritas antes do Acordo Ortográfico de 1990 ou em português lusitano, e as
  5 lusitanas saem do casamento (ver "Emoções (léxico NRC)").
- Segmentação em UCEs com o corte do IRaMuTeQ (ver "Segmentação em UCEs
  (Parte 1)"). Antes, as sentenças se juntavam até passar de `--uce-size` tokens, sem
  teto, e texto sem pontuação virava uma UCE só.
- Leitura do corpus, corrigida na parte 4 dos testes do núcleo. O `key.cfg`
  passa a ser obrigatório. Os arquivos do sistema e os `metadata*` ficam fora
  também no .zip, e nome base repetido para a preparação. UTF-16 e UTF-32 são
  lidos pelo BOM, e o cp1252 vale também no `metadata.csv` e nas planilhas. O
  Markdown mantém o sublinhado no meio da palavra, e as tabelas do .docx entram
  no texto. O mínimo de 4 UCEs vale depois de tirar as vazias, a chave com
  espaço sai com hífen no `corpus_iramuteq.txt`, e os nomes de
  `--drop-speakers` são lidos como texto, não como expressão regular.
- Expressões do léxico de outros idiomas, também da parte 4. No
  `expression_<lang>.txt` com tab, a forma única é a segunda coluna, como no
  IRaMuTeQ. Antes, o leitor pegava a última, as expressões do romeno viravam
  o tipo gramatical ("ver", "adj"), e nenhuma do alemão ou do francês casava
  com o texto. As aspas dos campos saem, e a expressão passa pelo mesmo
  `tokenize` do texto, então hífen e apóstrofo ("after-shave", "aren't")
  casam com o corpus.

As correções de tokenização de outubro de 2026 (NFKC, sublinhado, arquivos de
configuração e prefixo de anonimização) mudam o resultado de corpus que tenha
esses casos. A mesma normalização na consulta do KWIC e da árvore de palavras e
no léxico do sentimento muda só consulta ou léxico com esses caracteres. A
segmentação de 16/10/2026 muda as UCEs de qualquer corpus e,
com elas, a CHD, a AFC, as especificidades, a similitude, a LDA e a nuvem. As
correções da leitura do corpus não mudam o resultado de corpus que já era lido
sem erro, salvo em três casos: o .docx com tabela ganha o texto dela, o .md com
sublinhado no meio da palavra mantém a palavra inteira, e a linha que começa
com várias palavras sem número e dois-pontos (fala relatada, ou rótulo como
"Dona Maria:") deixa de abrir turno e passa a fazer parte do turno anterior.
As correções das expressões do léxico mudam só corpus em outro idioma
(`--lang` diferente de `pt`). O estado pelo lema não muda o resultado com o
dicionário padrão, salvo a forma fora do dicionário com a grafia de um dos 5
lemas listados na seção dele. A chave 0 da classe fora do `key.cfg` tira da
análise as 35 formas da classe `adj ` do dicionário padrão, e muda o resultado
só de corpus que tenha uma delas (o `corpus_synth` não tem). Para reproduzir uma
análise anterior, rode o commit em que ela foi feita.

## Limitações conhecidas (ler antes de publicar)

- A **distância de Labbé** reproduz o `distance-labbe.R` da 0.8a7, que o autor
  marcou como `NEED TEST`, com os limiares diferentes no numerador e no
  denominador (ver "Distância de Labbé entre grupos"). O Dr. Wilson decidiu em
  14/12/2026 manter esses limiares como no script oficial. Os limiares são os
  da fórmula (3) publicada por Labbé e Labbé em 2003, e o corte de 0,5 dos
  autores não é aplicado (ver "Conferência com o método publicado").

- A CHD replica o `CHD.R`, inclusive a fase de **realocação** de UCEs. No empate
  entre duas classes do mesmo tamanho, a escolha depende do sinal do eixo que o SVD
  devolve, e o próprio `CHD.R` pode mudar de partição entre máquinas. Verifique o
  `comparison.json` da Parte 2 a cada corpus para ver a concordância com o `CHD.R`.
- O empate exato de qui-quadrado entre dois cortes foi conferido contra o R
  4.4.3 x86_64, cujo `sum()` acumula em long double: com `math.fsum`, 206 de 206
  cortes iguais aos do `find.max`. Um R que some em double pode decidir de outro
  jeito o mesmo empate.
- A seleção do modo `iramuteq` foi conferida contra o `find.terminales` sobre
  as matrizes do pipeline. A saída do próprio IRaMuTeQ, com a lematização e a
  matriz dele, não foi conferida. O número de classes da seleção pode mudar
  entre subcorpora e entre subamostras. O `run_saturation.py` usa só o modo
  `k`.
- A **LDA é estocástica** e sensível ao tamanho do documento; rode várias
  sementes e compare. A baixa concordância Python x R é um alerta de instabilidade.
  Desde o pareamento um a um, o Jaccard e a estabilidade ficam iguais ou menores
  que os das rodadas anteriores, e os dois números não se comparam entre versões.
- O **sentimento** é um baseline lexical, não validado clinicamente; amplie o
  léxico ao seu domínio com `--lexicon`.
- As **emoções** usam o NRC traduzido automaticamente para o português. Palavra
  escrita sem acento no corpus ("remedio") ou com grafia diferente da do
  léxico não casa. A exceção são as 24 entradas da tabela de variantes do
  Acordo de 1990 ("diarreia" casa como "diarréia"). Entradas multipalavra do NRC
  ficam fora. Confira os casamentos no `emotions_auditoria_tokens.csv`.
- A **tokenização** separa palavras no hífen e no apóstrofo, como o IRaMuTeQ.
  "pós-operatório" vira "pós" (lematizado como "pó") e "operatório". Para
  manter um termo composto, liste-o no arquivo de `--expressions`
  ("pós-operatório") ou una as palavras por sublinhado no corpus
  ("pós_operatório"). Diferente do IRaMuTeQ, o pipeline descarta os dígitos:
  "10h" vira "h", que o léxico trata como suplementar, e "covid19" vira
  "covid".
- A **segmentação** reproduz o corte do IRaMuTeQ, mas sobre a tokenização do
  pipeline. O IRaMuTeQ mantém letras e dígitos juntos numa forma, então
  "covid19" conta uma unidade lá e duas aqui, e troca por espaço as letras
  fora do `keep_caract` do `corpus.cfg`. O número de UCEs que o próprio
  IRaMuTeQ gera para o mesmo corpus não foi conferido.
- Com a segmentação do IRaMuTeQ, uma lista de stopwords agressiva pode
  colapsar a CHD (ver o passo 2 do `ROTEIRO.md`). Confira a
  `mediana_formas_retidas_por_uce` e os tamanhos das classes.
- O texto de tabela do .docx entra na ordem do documento, uma linha de
  texto por linha da tabela, com as células separadas por espaço. O filtro de
  turnos só vê o falante da tabela quando a célula do nome termina em
  dois-pontos ("Mãe 1:"). Com uma coluna só com o nome ("Mãe 1"), a linha da
  tabela fica no turno anterior e sai junto com ele quando esse turno é de um
  falante a descartar. Confira as transcrições em tabela ou prepare-as com
  `--keep-all-speakers`.

- O **binomial** da similitude satura em 1,0 nos pares muito associados de
  corpus grande, e esses pares empatam no valor máximo do índice. Use o
  `binomial_log` para ordená-los.
- A **árvore máxima** da similitude não cria aresta para valor negativo, e o
  IRaMuTeQ cria. Com índices de sinal (Fager, Phi, Yule e outros) a rede daqui
  pode ter menos arestas que a do IRaMuTeQ (ver "Índices de associação da
  similitude (Parte 4)"). O grafo completo segue a mesma regra.
- O desempate da **árvore máxima** segue o Prim do igraph, reconstruído
  pelo comportamento no R e conferido no código C do igraph 0.10.16
  (`src/misc/spanning_trees.c` e `src/core/indheap.c`). O igraph 2.3.1 do R
  traz o núcleo C 0.10.17 ou posterior, cuja versão exata não foi lida. As
  arestas são as do `do.simi` refeito no igraph 2.3.1 do R nas 66 matrizes do
  fixture. Outra versão do igraph pode mudar o desempate, e o IRaMuTeQ real
  (interface) não foi conferido.
- O **edge betweenness** recebe as arestas na ordem do `do.simi`, conferida
  contra o igraph do R refeito a partir da matriz. Não foi conferido contra o
  IRaMuTeQ real.
- A **janela** da similitude (`--janela`) é definição própria do projeto. O
  IRaMuTeQ 0.8a7 não tem rede por janela, e a rede por janela não tem
  equivalente para comparar fora da referência do R escrita para este projeto.

## Documentação

A especificação da versão 1.0.0 está em `docs/SPEC_v1.0.0.md`.

O `CHANGELOG.md` registra o que mudou em cada versão e o `docs/RUNBOOK.md` resume, em uma página, como rodar, publicar e o que fazer diante das falhas conhecidas.

O catálogo de requisitos (versão reduzida), o registro de mudanças e o diagrama de arquitetura estão em `docs/requisitos/`.

## Licença e créditos

GPL v3, por herança do labiia_lex e do IRaMuTeQ. Ver `LICENSE` e `NOTICE`. Ao usar
este software, cite-o (ver `CITATION.cff`) e cite também o labiia_lex e o IRaMuTeQ.

O DOI [10.5281/zenodo.25387288](https://doi.org/10.5281/zenodo.25387288) leva sempre
à versão mais nova. Para citar a versão exata que você usou, abra esse endereço e
copie o DOI dela na lista de versões do Zenodo.
