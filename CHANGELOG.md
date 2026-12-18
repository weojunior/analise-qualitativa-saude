# Registro de mudanças

Todas as mudanças da versão estão neste arquivo. O formato segue o Keep a Changelog, em português, e as versões seguem o versionamento semântico. O detalhe de cada requisito, com origem e impacto, está em `docs/requisitos/MUDANCAS.md`.

## [Não lançado]

### Alterado sem mudar números

- Passo 0 do `ROTEIRO.md` corrigido: o texto dizia que a anonimização automática ficava para uma versão futura, mas a opção `--pseudonimizar` com `--chave` existe desde a v1.0.1 (#94, RN-45). O passo passa a descrever o que a opção faz (código no lugar do nome de cada arquivo nas saídas, `--chave` obrigatória, chave fora da saída, do corpus e de repositório Git, parada com chave diferente no mesmo caminho, e o equivalente no caderno) e o que ela não faz (não muda o texto, e a troca dos nomes de pessoas pelos marcadores `anon...` continua manual, antes da análise, só a primeira coluna de id da planilha vira código, e o caminho da pasta do corpus entra no `prepared.json` e nos logs), com as regras dos códigos no README. O README, o `docs/RUNBOOK.md` e o caderno já descreviam a opção e não mudam.
- Fontes da distância de Labbé no README (decisão do Dr. Wilson de 18/12/2026 sobre o PR #67, fechado): a seção do Labbé ganha a conferência com a fórmula (3) de Labbé e Labbé (2003), que o script 0.8a7 e o port seguem sem desvio, com o `>=1` e os limiares do numerador e do denominador, enquanto a 1.0.9, com `>1`, diverge do publicado. Continuam sem correção duas divergências: o corte de 0,5 dos autores não é aplicado, e o tamanho de cada texto na fórmula é o total das formas ativas da tabela, menor que a extensão do texto. O aviso de tamanho e a contagem por ocorrências já existem desde a v1.0.1 (catálogo v1.39).
- Fontes do mapa temático no NOTICE, no README e no RN-36 (catálogo v1.50, decisão do Dr. Wilson de 18/12/2026): o diagrama estratégico e a ideia de centralidade e densidade vêm de Callon, Courtial e Laville (1991), em que a centralidade é a média dos seis primeiros elos externos (ou a soma dos quadrados de todos) e a densidade é a média dos elos internos, sem fatores. As fórmulas e os fatores usados (10 x a soma externa e 100 x a soma interna / formas) vêm do labiia_lex 1.20.1, que as chama de medidas de Callon. Os fatores 10 e 100 não mudam o quadrante, mas a soma e o divisor diferem do artigo e podem mudá-lo. O `thematicMap` do bibliometrix (Aria e Cuccurullo, 2017) fica citado só para o que o 1.20.1 atribui a ele (rótulo, frequência mínima do termo e quadrantes pelos ranks), que aqui não é usado. O cálculo não muda.

### Corrigido

- UCE sem valor na variável de grupo da saturação (RN-13, catálogo v1.47, decisão do Dr. Wilson de 17/12/2026 para a AFC, RN-05): o `run_saturation.py` passa a separar a UCE sem valor pela mesma regra e pela mesma função da AFC, que sai do `run_afc_spec.py` para `labiialex_pipeline/variaveis.py` sem mudar a AFC. A UCE sem valor sai da curva, sem grupo "sem valor", com uma linha `>>> AVISO` com a contagem, e o `saturation_summary.json` ganha `uces_sem_valor` em toda rodada, zero incluído, como a AFC. Mudança de comportamento da saturação, consequência da regra de 17/12/2026 (só os NA padrão do pandas contam como sem valor): toda grafia de "none" ou "nan" fora da lista de NA do pandas ("none", "NAN", "Nan" e outras) saía da curva e passa a ser grupo. Antes, o rótulo só com espaço virava grupo, e a variável vazia em todas as UCEs parava com `AttributeError` no pandas 3, que agora dá `ERRO:` e código 2. Sem UCE sem valor, o JSON muda só pela chave nova, e a tabela, a figura e o console não mudam.
- Arquivos de rodada anterior da variável pulada na AFC (RN-04 e RN-05, catálogo v1.48): quando uma variável é pulada nas especificidades ou na AFC por variável, o `run_afc_spec.py` passa a apagar os arquivos dela de uma rodada anterior na mesma pasta, com uma linha `>>> AVISO` por variável e por análise, sem valor de variável. Antes, a pasta mostrava um `specificities_<var>.csv` ou um `afc_var_<var>_*` que não era da rodada. Só saem os nomes exatos daquela variável, e fica o nome que também é saída de outra variável do estudo que não foi pulada, mesmo fora do `--variables`. O arquivo antigo que não pode ser apagado para a etapa com `ERRO:` e código 2. Numa rodada única, as saídas não mudam. O README passa a avisar que as variáveis `tema` e `tema_r` no mesmo estudo colidem no `specificities_tema_r.csv`, caso anterior a esta versão e ainda sem correção.
- UCEs sem valor fora do `report.html` (RN-05, catálogo v1.49): o `afc_spec_comparison.json` grava `uces_sem_valor` desde a v1.0.1, e o relatório não mostrava a contagem. A seção 3 do `report.html` passa a trazer um aviso por variável com UCEs sem valor, com o número e o nome da variável, sem valor de variável. Com zero em todas as variáveis, ou com o JSON de uma rodada anterior sem a chave, o relatório não muda. A contagem da saturação (`saturation_summary.json`) segue fora do relatório, que não lê esse arquivo.

## [1.0.2] - 2026-12-18

Mudanças decididas pelo Dr. Wilson em 18/12/2026, depois da v1.0.1, nos PRs #100 e #101 (catálogo de requisitos v1.45 e v1.46) e no PR de lançamento, que liga o repositório ao Zenodo. As duas rodadas do estudo da CSP, feitas no commit 6ff4b43, foram refeitas no commit 8f5cd40, base desta versão, com os CSV de resultado e as figuras iguais por SHA-256. Nenhum texto de corpus consta neste arquivo.

### Alterado sem mudar números

- `CITATION.cff` com o e-mail do autor (decisão C15 do Dr. Wilson, de 18/12/2026), `version: 1.0.2` e `date-released`.
- `docs/RUNBOOK.md` atualizado para a v1.0.2: repositório público e publicação de cada versão pelo Zenodo.

### Acrescentado

- `.zenodo.json` com os metadados do depósito no Zenodo: autor com ORCID e afiliação, licença `gpl-3.0-only`, idioma, palavras-chave, o labiia_lex como origem (`isDerivedFrom`) e as referências do `CITATION.cff`. A partir desta versão, cada release do GitHub recebe um DOI do Zenodo.

### Corrigido

- Terminal do sentimento com código de participante (RN-14, catálogo v1.45, decisão A4 do Dr. Wilson de 18/12/2026): o `run_sentiment.py` deixa de imprimir o score médio por valor da variável em que cada valor tem um documento só, como um código de participante, e da `source` do import, que traz o nome de cada documento. A variável identificadora ganha um `>>> AVISO` sem valor. A escolha vem só da classificação dos gráficos, o que muda o terminal em dois casos de borda: o mesmo valor em NFC e em NFD deixa de dar duas linhas de médias, e a variável com um valor e documentos fora do `metadata.csv` passa a ter o bloco. O `sentiment_<nivel>.csv`, as figuras e os CSV de apoio não mudam.
- Variável do corpus com o nome de uma coluna do quadro do sentimento (RN-14 e RNF-08, catálogo v1.46, versão conservadora a revisar): uma variável do `metadata.csv` chamada `score`, `n_pos`, `n_neg` ou `rotulo` era trocada em silêncio pelo valor calculado, e uma chamada `doc_id` (ou `uci_id`, no nível `uce`) tomava o lugar do identificador do documento. O `run_sentiment.py` passa a parar antes de calcular, com `ERRO:` e código 2, sem gravar arquivo, citando só o nível e o nome da coluna e pedindo para renomeá-la. A `uci_id` no nível `uci`, que não colide, segue sem gráfico e com aviso, como antes. Sem conflito, as saídas não mudam.

## [1.0.1] - 2026-12-17

Mudanças decididas pelo Dr. Wilson em 17/12/2026, depois da v1.0.0, nos PRs #68, #69, #93, #94, #95, #96, #97 e #98 (catálogo de requisitos v1.37 a v1.44). Os números citados são do `corpus_synth` e do corpus do estudo da CSP, e nenhum texto de corpus consta neste arquivo.

### Mudanças de resultado

- Árvore máxima da similitude (#68, RN-06, catálogo v1.37): a árvore sai como no `do.simi` do IRaMuTeQ 0.8a7, pelo Prim do igraph com o desempate do heap dele, e passa a ser igual à do igraph do R também no empate de peso. O peso total não muda.
- Desempate do `--top` da similitude (#68, RN-19, catálogo v1.38, proposta do B3-2): no corte do `--top`, as formas empatadas na frequência entram pela forma em NFC, em ordem de ponto de código, a mesma regra do mapa de calor. Antes o empate seguia o `argsort` do numpy, sem regra documentável.
- Efeito combinado dos dois na pasta `simi/`, contra a v1.0.0 (o resto do `run_all` fica igual por hash):
  - `corpus_synth` (`--top 80`, `config_med/stopwords.txt`): nenhuma forma troca no corte, 31 das 38 arestas ficam, as comunidades passam de 6 para 7 e o Jaccard da árvore Python contra a do R vai de 0,6889 para 1,0. O desempate sozinho não muda nada, porque as 39 formas cabem no corte.
  - Corpus do estudo sem `config_med` (`--top 60`): nenhuma forma troca no corte, 56 das 59 arestas ficam, as comunidades passam de 6 para 5 e o Jaccard vai de 0,9032 para 1,0. O desempate sozinho não muda nada.
  - Corpus do estudo com `config_med` (`--top 60`): 1 das 60 formas troca no corte, 53 das 59 arestas ficam, as comunidades passam de 7 para 9 e o Jaccard vai de 0,8154 para 1,0. Só a árvore daria 53 arestas e 8 comunidades. O desempate troca a forma e mais 4 arestas.
  - O peso total da árvore fica igual nos três casos (629, 1451 e 662).
- Distância de Labbé por ocorrências (#69, RN-09, catálogo v1.39): a tabela forma x grupo passa a somar as ocorrências de cada forma ativa (`dtm_contagens.csv`, gravado pela preparação), como o `make_lexitable` do IRaMuTeQ 0.8a7, Labbé e Labbé (2003) e o método publicado. Antes somava a `dtm.csv` binária, que conta as UCEs com a forma. Sem o `dtm_contagens.csv` (preparação anterior) ou com ele fora de sincronia com o `dtm.csv`, a etapa volta à `dtm.csv` binária com `>>> AVISO`, e o `manifesto_labbe.json` registra a matriz usada. Para refazer o Labbé por ocorrências é preciso refazer a preparação. A pasta `labbe/` muda (tabela, distâncias, heatmap e dendrograma). Fora da pasta `labbe/`, o `run_all` ganha o `dtm_contagens.csv`, a chave `dtm_contagens` no `prepared.json`, uma linha no `logs/preparacao.log` e as figuras novas do Labbé no `report.html`. A `dtm.csv` e todas as outras saídas ficam iguais por hash no `corpus_synth` e no corpus do estudo, com e sem `config_med`.
  - `corpus_synth` (3 grupos, opções dos portões): as 3 distâncias sobem de +0,0838 a +0,0900, e o par mais próximo não muda (0,6967 para 0,7805).
  - Corpus do estudo (7 grupos, 21 pares): sem `config_med`, as 21 distâncias mudam de +0,0033 a +0,0264, e o par mais próximo não muda (0,3293 para 0,3380). Com `config_med`, mudam de -0,0099 a +0,0285, e o par mais próximo também não muda (0,4231 para 0,4298).
  - O estudo7 publicado do nutriqual-peds no Zenodo foi calculado pela versão anterior, com a soma da `dtm.csv` binária. Com ocorrências, as 21 distâncias do estudo7 mudariam de -0,0085 a +0,0302, e o par mais próximo passaria de 4-7 para 2-4.

### Alterado sem mudar números

- Limiar do RIA-01 (#95, catálogo v1.40): passa de `PENDENTE: Dr. Wilson` a "não se aplica", pela decisão do Dr. Wilson: agrupamento exploratório, sem decisão sobre participante; a validação é a leitura do pesquisador e a comparação com a CHD. Nenhuma saída muda.
- `CITATION.cff` com a afiliação do autor e as referências de Camargo e Justo (2013) e Reinert (1990), com DOI (#93).
- `docs/RUNBOOK.md` e caderno `notebooks/analise_passo_a_passo.ipynb` atualizados para a v1.0.1 (#98): refazer a preparação para o Labbé por ocorrências, modos de falha do Labbé, da AFC e do sentimento, e um parágrafo de leitura na AFC, na similitude, no Labbé e no sentimento, sem célula nova. O RUNBOOK e o aviso de LGPD do caderno citam o `--pseudonimizar` (#94).

### Acrescentado

- Gráficos do sentimento (#96, RN-14, catálogo v1.41): o `run_sentiment.py` grava em `sentiment/` a proporção de positivo, neutro e negativo no corpus (`sentiment_<nivel>_geral.png`) e por variável do `metadata.csv` (`sentiment_<nivel>_por_<trecho>.png`, com o nome da variável seguro para arquivo), cada uma com o CSV que a alimenta. A variável de um valor só ou com um documento por valor fica sem gráfico, com aviso. O `sentiment_<nivel>.csv` não muda.
- Pseudonimização dos nomes de arquivo (#94, RN-45, catálogo v1.44, pedido do Dr. Wilson de 17/12/2026): `--pseudonimizar` e `--chave CAMINHO` no `run_prepare.py`, no `run_all.py` e no caderno (`AQS_NB_PSEUDONIMIZAR` e `AQS_NB_CHAVE`). Com a opção, cada documento vira `E01`, `E02`... pela ordem natural do nome, membro de .zip vira `<código>_01` e linha de planilha vira `<código>_lin0001` em todas as saídas, inclusive nos manifestos e no `prepared.json`. A tabela de reidentificação vai para a chave, recusada dentro da saída, do corpus ou de repositório Git. Se o corpus ganha, perde ou troca arquivos depois da preparação, as etapas que releem o corpus param com ERRO e pedem nova preparação, porque os códigos mudariam. A opção não muda o texto do corpus. Sem ela, as saídas ficam com os mesmos bytes, e com ela os números das análises não mudam.

### Corrigido

- Variável sem valor em parte das UCEs na AFC e nas especificidades (#97 e #98, RN-04 e RN-05, catálogo v1.42 e v1.43, decidido pelo Dr. Wilson em 17/12/2026): a UCE de documento sem a variável, com o campo vazio, só com espaço ou com um texto que o pandas lê como NA ("NA", "N/A", "null", "None", "nan" e os demais NA padrão do `read_csv`) fica fora das especificidades e da AFC por variável daquela variável, e só delas, sem modalidade "sem valor". Antes, no pandas 3, a etapa parava com `TypeError`, e no pandas 2 a UCE formava a modalidade "nan". O `afc_spec_comparison.json` ganha `uces_sem_valor`, com a contagem por variável, e o console avisa quando ela passa de zero. Uma modalidade escrita assim no `metadata.csv`, como "NA" de "não se aplica", fica fora das especificidades e da AFC da variável, porque a CHD já grava esses textos vazios. A variável sem nenhuma UCE com valor é pulada com motivo, sem chamar o R, e a que fica com uma modalidade só passa a ter o pulo das especificidades registrado no json, sem a frase "fica só nas especificidades" no console. Sem UCE sem valor, só o json muda (a chave nova, com zero), e o resto do `run_all` do `corpus_synth` fica igual por hash. No `corpus_synth` sem o `tema` em 3 dos 12 documentos, 18 das 71 UCEs ficam fora do `tema`, e a comparação com o `textometry` (correlação 1,0) e com o `ca` (0,0 pp) continua batendo.

## [1.0.0] - 2026-12-17

Primeira versão numerada. Reúne os Blocos 0 a 6 da especificação (`docs/SPEC_v1.0.0.md`) e os PRs fora de bloco #70, #71, #73, #74 e #78. A seção "Mudanças de resultado" lista o que altera números ou arquivos que já existiam. A seção "Acrescentado" lista o que é novo e não altera nenhuma saída existente. Os números citados são do `corpus_synth` e do corpus do estudo da CSP, e nenhum texto de corpus consta neste arquivo.

### Mudanças de resultado

Bloco 0 e Bloco 1

- Distância de Labbé (#40, decisão do Dr. Wilson em 14/12/2026): passa a seguir o `distance-labbe.R` do IRaMuTeQ 0.8a7, antes a 1.0.9. Muda o valor dos pares em que alguma forma do texto maior tem frequência reescalada exatamente 1,0. No `corpus_synth` nenhum par muda. O `labbe_distance.csv` grava o float completo (antes 15 algarismos, diferença de até 4,4e-16). Grupo de total zero termina com erro (antes dava distância 0). Grupo único pula a etapa com aviso e código de saída 0.
- Similitude (#39): o `simi_comparison.json` perde a chave `bug_demo`, e o console perde a linha da demonstração. Nenhum valor calculado muda.
- Estado do lema (#44, RN-11): o lema é ativo ou suplementar pela classe da primeira forma no corpus, como no IRaMuTeQ 0.8a7. Sem mudança com o dicionário padrão. Muda com dicionário que tenha lema misto.

Bloco 2

- Emoções NRC (#49, decisão de 14/12/2026): contagem própria em Python, sobre o léxico do syuzhet 1.0.7 exportado pelo R, com casamento exato após NFC (palavras com acento e cedilha passam a contar) e contagem por ocorrência. Todos os números mudam. Média por documento no `corpus_synth`, antes e depois: antecipação 0,67 e 23,25, nojo 0,67 e 7,67, medo 3,00 e 17,83, alegria 1,00 e 26,83, tristeza 4,67 e 24,92, surpresa 0 e 3,00, confiança 2,00 e 28,00, negativo 3,67 e 20,83, positivo 2,58 e 40,67, raiva 0 e 0. Pontos por categoria no corpus do estudo, antes e depois: raiva 96 e 209, antecipação 77 e 336, nojo 101 e 240, medo 147 e 429, alegria 70 e 332, tristeza 172 e 477, surpresa 53 e 160, confiança 125 e 396, negativo 318 e 677, positivo 226 e 745 (1.564 de 18.738 tokens casados). As colunas `negative` e `positive` passam a `negativo` e `positivo`, e o `_docs.csv` sai.
- Variantes do Acordo Ortográfico de 1990 no léxico NRC (#53): 24 variantes versionadas, conferidas no VOLP da ABL em 15/12/2026. As 19 grafias brasileiras anteriores ao Acordo ganham a variante vigente e mantêm a original. As 5 lusitanas saem do casamento. O léxico de casamento passa de 5.228 para 5.246 palavras. No corpus do estudo, os tokens casados passam de 1.564 para 1.574 (raiva 209 para 210, nojo 240 para 244, medo 429 para 430, negativo 677 para 683). O `corpus_synth` fica igual.
- Tratamento de entradas e erros (#50): nomes e formatos mudam, e nenhum número muda no `corpus_synth` nem no corpus do estudo. O CSV e o manifesto do KWIC passam a `kwic_<consulta NFC>_<modo>`. As marcas do eixo do dendrograma passam a ter 1 na raiz. O `prepared.json` ganha `text_column` e o SHA-256 do corpus, com aviso quando o corpus muda depois da preparação. A preparação recusa RTF e bytes fora do UTF-8. Erros esperados saem como "ERRO: ..." com código 2. O `run_doctor.py` passa a conferir as stopwords, os sinônimos e as expressões do estudo. Variável do corpus com nome de coluna do KWIC ganha o prefixo `var_`. Tipo gramatical fora do `key.cfg` recebe a chave 0 do IRaMuTeQ 0.8a7 (fora da matriz), decisão de 14/12/2026: no dicionário atual, 35 formas `adj ` deixam de ser ativas e 18 (`conj`, `pro_int`) deixam de ser suplementares, sem efeito no `corpus_synth` e no corpus do estudo.
- Saturação lexical (#51): ordem natural dos grupos pelos números do rótulo, `--ordem` explícita, `--thematic-k` sem padrão, `--variavel` (padrão `grupo`) e categorias temáticas só por `--categorias` (as sementes do estudo de oncologia saem do código e vão de exemplo ao ROTEIRO). No JSON, `saturacao_lexical_cronologica` sai e entram `saturacao_estrutural`, `saturacao_combinada` e `ordem_dos_grupos`. Os números ficam iguais: no `corpus_synth` (12 grupos) e no corpus do estudo (7 grupos) a ordem natural coincide com a alfabética.
- LDA (#52): Jaccard entre Python e R e estabilidade entre sementes pelo pareamento um a um (algoritmo húngaro), com tópico sem par contando 0. No `corpus_synth` (`--k 4 --level uce --stability`), o Jaccard passa de 0,75 para 0,6667 e a estabilidade de 0,829 para 0,796. No corpus do estudo, de 0,3638 para 0,3454 e de 0,4655 para 0,4401.
- Sentimento e KWIC (#52): o `--lexicon` do usuário substitui a polaridade da semente, a negação para em vírgula, ponto e vírgula e dois-pontos, e as expressões do estudo valem por frase, no KWIC e na árvore de palavras. O `corpus_synth` fica igual. No corpus do estudo, a soma do sentimento passa de -75 para -77 e 1 de 555 UCEs muda de rótulo.
- Mapa de calor (#52, decisão de 15/12/2026): o empate do corte vale pela forma em ordem alfabética (NFC), e as linhas saem em ordem alfabética. No `corpus_synth` com `--top 30`, `fome` entra no lugar de `tratamento`.

Bloco 5 e PRs fora de bloco

- LDA (#80, B5-5): o `run_lda.py` grava `lda/lda_phi.csv` e `lda/lda_theta.csv`. É o único PR do Bloco 5 que muda o `run_all`, e só acrescenta esses dois arquivos (172 arquivos no corpus do estudo).
- Perfil da CHD (#70, decisão de 15/12/2026): o antiperfil passa a trazer também as formas ausentes da classe, como o `new.build.prof` do IRaMuTeQ. No `corpus_synth`, o `characteristic_terms.csv` passa de 46 para 126 linhas. No corpus do estudo entram 59 linhas `-` sem `config_med` e 63 com. As linhas `+`, o rótulo, os segmentos, o dendrograma e o `comparison.json` ficam iguais.

### Acrescentado

Bloco 1

- Manifesto da rodada (#45, RNF-06): `manifesto.json` no `run_all` e `manifesto_<etapa>.json` em cada etapa, com parâmetros, versões, commit e SHA-256 dos insumos, e aviso quando o dicionário difere do da preparação. O `report.html` ganha uma linha.
- Dois dicionários de português documentados (#46): o `lexique_pt` do 0.8a7 segue como padrão e o da 1.20.1 fica como alternativa. A comparação no corpus do estudo da CSP dá Rand 0,64 entre os dois sem stopwords e com K=4, e com `config_med` o dicionário novo não divide a raiz da CHD. A escolha do padrão depende do Dr. Wilson.

Bloco 2

- Testes das saídas e dos scripts (#48): 91 testes `xfail` estritos para os defeitos D1 a D23, que passaram a testes comuns nos PRs seguintes. Nenhuma linha de produção.
- Novos arquivos das emoções (#49): `emotions_auditoria_tokens.csv` (traz texto do corpus, fica fora do Git) e `emotions.json`. A auditoria ganha a coluna `variante_de` e o `emotions.json` ganha o bloco `variantes` (#53).
- `run_all.py --text-column` (#50), `--ordem`, `--categorias` e `--variavel` na saturação (#51) e `--lexicon` no sentimento (#52).

Bloco 3, similitude

- Índices de associação (#55): os 25 do `proxy::simil` e o binomial em três versões, `binomial` (como o `binom.sim` do `simi.R`), `binomial_log` e `binomial_z` (escore z do labiia_lex 1.20.1).
- Opções de seleção (#56): `--seuil`, `--grafo {arvore,completo}` e `--comunidades {louvain,edge_betweenness}`. Os padrões são os de antes, e as opções só entram no JSON e no manifesto quando fogem deles.
- Rede de uma palavra com `--palavra FORMA` (#57), como o `graph.word` do IRaMuTeQ 0.8a7, e relatório de sensibilidade das comunidades (`simi_sensibilidade.json` e `simi_sensibilidade_formas.csv`), com modularidade, NMI e ARI dos 20 reinícios do Louvain.
- Janela de coocorrência `--janela N`, centralidades (`simi_centralidades.csv`) e exportação em Pajek e GraphML (#58). A janela é definição própria, o IRaMuTeQ 0.8a7 não tem. O `run_all` passa a gravar os arquivos novos dos PRs #57 e #58, e nenhum arquivo existente muda.
- Redes de bigramas e trigramas com índice de associação, por `run_extras.py --what ngram_net` (#59).

Bloco 4, extras da camada 1

- Rótulo sugerido de cada classe da CHD (#61, `chd/rotulos_classes.csv`).
- Corpus colorido por classe em HTML (#62, `run_extras.py --what corpus_colorido`). O arquivo traz o corpus inteiro, então fica fora do `run_all` e do Git.
- Associações de palavra-chave por G² de Dunning (#63, `--what associacoes`).
- Candidatos a expressão multipalavra (#64, `--what expressoes`).
- Auditoria da preparação (#65, `auditoria_preparo.json`, com tabela no `report.html`). O `run_all` grava o arquivo, e `dtm.csv`, `forms.csv` e `prepared.json` não mudam.

Bloco 5, extras da camada 2

- Resumo extrativo por classe, com PageRank (#72, RN-31, `--what resumo`).
- Análise de conceitos com dicionário manual e exportação em GEXF (#75, RN-32, `--what conceitos`).
- Keyness de dois grupos, conferido contra o `quanteda.textstats` (#76, RN-33).
- PPMI dos pares de formas, conferido contra o `quanteda::fcm` (#79, RN-34).
- Mapa entre os tópicos da LDA (#80, RN-35, `--what mapa_topicos`).
- Mapa temático, diagrama estratégico (#81, RN-36).
- KWIC por expressão regular (#82, RN-37, `run_kwic.py --mode regex`).
- Nuvem de palavras por classe da CHD (#83, RN-38).
- Árvore de palavras dos dois lados (#84, RN-39, `--direction both`).

Bloco 6, extras da camada 3

- Tópicos por embeddings de sentença (#86, RN-41 e RIA-01, `run_embeddings.py`). O modelo `paraphrase-multilingual-MiniLM-L12-v2` (Apache-2.0) vem na revisão `e8f8c211226b894fcb81acc59f3b34ba3efd5f42`, com SHA-256 conferido. Roda num ambiente virtual separado, com `requirements_embeddings.lock.txt`, e o download do modelo é o único passo com rede. KMeans Lloyd com `--k` obrigatório (decisão do Dr. Wilson de 16/12/2026).
- Janela deslizante de termos (#87, RN-42, `run_janela.py`), com `--tamanho` e `--passo` obrigatórios. Por padrão a janela não atravessa a UCI, e `--modo global` é opcional (decisão de 16/12/2026).
- Explorador em HTML local estático (#88, RN-43, `run_explorador.py`), com painéis de similitude, CHD e LDA, sem texto de UCE e com política de segurança de conteúdo que bloqueia a rede.
- Caderno Jupyter passo a passo (#89, RN-44, `notebooks/analise_passo_a_passo.ipynb`). Uma célula por etapa do `run_all`, parâmetros por variável de ambiente, análises opcionais desligadas e exemplo no `corpus_synth`. O caderno vai ao Git sem saídas, e o teste de execução compara o resultado com o do `run_all` por hash. Para com erro quando roda dentro do clone com um corpus que não é o `corpus_synth`, para que as saídas de um corpus real não entrem no repositório. As dependências entram por `requirements_notebook.lock.txt`, e o `run_all.py` passa a montar a lista de passos em `passos_do_estudo`, sem mudar padrão, argumento ou ordem.

PR fora de bloco

- Perfil oficial das classes (#74, RN-40): arquivo novo `chd/perfil_oficial.csv`, com `lim = 2` e filtro das 3 UCEs, sem mudança nas saídas existentes.

Ambiente e publicação (Bloco 7)

- `requirements.lock.txt`: núcleo, `igraph` 1.0.0, `pytest` e leitores de `.xlsx` e `.pdf`, com as versões do ambiente em que os números da v1.0.0 foram medidos (`cryptography` e `pillow` em versões mais novas, por aviso no OSV), hashes para Linux x86_64 e macOS arm64, Python 3.12, só rodas. O job `lock` do CI instala por ele e roda a suíte.
- `docs/RUNBOOK.md`, de uma página: como rodar, publicar e agir diante das falhas conhecidas.
- `CITATION.cff` com versão e data de lançamento.

### Alterado sem mudar números

- Integração contínua: os fixtures do R rodam também quando mudam os scripts de `r/` (#71), o job `pytest` instala o `igraph` 1.0.0 (#73) e o `referencia-r.yml` instala `quanteda` e `quanteda.textstats` do CRAN congelado de 10/09/2026 (#77).
- `run_lda.py --prepared` com pasta inválida sai com "ERRO: ..." e código 2, antes de gravar (#78, RNF-08).
- Bloco 6: o `run_all` fica igual à `main` no `corpus_synth` e no corpus do estudo, com e sem `config_med`, em todos os quatro PRs.

### Fora desta versão

Abertos para o Dr. Wilson, não integrados na `main`:

- #67, documentação do Labbé.
- #68, árvore máxima da similitude igual à do igraph do R no empate de peso. Muda a `simi/`: no `corpus_synth` 7 de 38 arestas e as comunidades passam de 6 para 7. No corpus do estudo sem `config_med`, 3 de 59 arestas e as comunidades passam de 6 para 5. Com `config_med`, 6 de 59 e de 7 para 8. O peso total é igual.
- #69, rascunho da divergência D1 do Labbé. A `dtm.csv` é binária e o método publicado soma ocorrências, então esta versão calcula a distância sobre a soma da `dtm.csv` binária. Com ocorrências, no estudo7 publicado as distâncias mudariam de -0,0085 a +0,0302 e o par mais próximo passaria de 4-7 para 2-4.

Decisões que continuam com o Dr. Wilson:

- Qual dicionário é o padrão (o `lexique_pt` do 0.8a7 segue como padrão desta versão).
- Limiar do RIA-01, o critério mínimo de qualidade do agrupamento por embeddings, marcado `PENDENTE: Dr. Wilson` no catálogo.
- Tamanho e passo da janela deslizante no estudo real.
- Desempate estável do `--top` da similitude (B3-2), que muda a similitude do corpus do estudo com `config_med`.
- Explorador em HTML (D6): o RNF-03 fica sem referência externa e é cumprido por igualdade com os CSV e o GEXF de origem.

Esta versão não está depositada no Zenodo e não traz DOI.
