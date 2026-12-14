# Especificação do analise-qualitativa-saude, versão 1.0.0

Aprovada pelo Dr. Wilson em 14/12/2026. Depois de aprovado, entra no repositório em `docs/SPEC_v1.0.0.md` pelo primeiro PR.

## 1. Objetivo

Publicar a versão 1.0.0 citável do `analise-qualitativa-saude`, um pipeline de linha de comando para análise lexical de entrevistas e grupos focais em saúde, em português, que roda em macOS e Linux. A versão sai completa: fiel ao IRaMuTeQ 0.8 alpha 7 nos métodos que ele define, reprodutível, com cada método conferido contra uma referência externa, e com a mesma amplitude de ferramentas do labiia_lex 1.20.1 naquilo que serve à pesquisa qualitativa em saúde.

## 2. Ponto de partida

- Repositório `weojunior/analise-qualitativa-saude`, privado, branch `main` em `26c72d3`, sem tag e sem release.
- 765 testes verdes em Python 3.12 e três jobs de integração contínua (pytest, R fixada, R atual).
- CHD e segmentação em UCEs já são portas fiéis do IRaMuTeQ 0.8 alpha 7.
- Parte 5 dos testes do núcleo desenhada e aprovada em 18/10/2026, com 22 defeitos e 15 decisões, sem código.
- Leitura do labiia_lex 1.20.1 e do fonte oficial do IRaMuTeQ feita em 14/12/2026, com os relatórios em `~/.claude/passagens/anexos-2026-12-14-labiia-1201-balanco/`.

## 3. Princípios

1. Fidelidade. Onde o IRaMuTeQ 0.8 alpha 7 define o método, o pipeline reproduz o comportamento dele, e a igualdade é medida, não presumida.
2. Reprodutibilidade. Duas rodadas com a mesma entrada dão saídas idênticas byte a byte. Todo sorteio tem semente fixa.
3. Conferência externa. Todo método novo tem um teste que compara o resultado com uma referência independente (pacote R ou fórmula publicada) em fixture versionado.
4. LGPD. Nenhum texto de corpus real entra em teste, fixture, log, relatório de PR ou commit. Do corpus real saem só números, hashes e lemas de dicionário.
5. Reescrita com crédito. Ideia aproveitada do labiia_lex é reescrita sobre o nosso motor e creditada no `NOTICE`. Código de terceiros não é copiado.
6. Decisão de método é do Dr. Wilson. O que muda resultado publicado, ponto de corte, índice ou padrão não é resolvido no código sem a decisão dele.
7. Dependência nova só com versão fixada, motivo escrito e aprovação.

## 4. Escopo

Oito blocos, 35 PRs. A ordem dos blocos é a de execução. Os PRs de um bloco entram na branch do bloco, e o Dr. Wilson faz um merge por bloco.

### Bloco 0, correções e base (4 PRs)

| PR | Entrega | Critério de aceite |
|---|---|---|
| B0-1 | Esta especificação em `docs/`. | Texto igual ao aprovado. |
| B0-2 | Similitude sem a demonstração do defeito do `simi.R` (código morto no IRaMuTeQ). Documentação diz que o layout usa gravidade forte. | Campo `bug_demo` sai do `simi_comparison.json`. Demais saídas do `run_all` no `corpus_synth` iguais à `main`. |

| B0-3 | Distância de Labbé portada para Python, igual ao `distance-labbe.R` oficial do IRaMuTeQ 0.8 alpha 7 (o script em uso, da versão 1.0.9, tem `>1` na linha 32, que o oficial corrigiu para `>=1`). | Igualdade com o script oficial em fixture, com teste na integração contínua. Documentação registra o aviso de não testado do autor e os limiares diferentes no numerador e no denominador. |
| B0-4 | Linha de base do catálogo de requisitos pela skill `requisitos-vivos`, em versão reduzida: regras de método e de reprodutibilidade, registro de mudança só quando o resultado muda, e o diagrama de arquitetura. | `conferir_requisitos.py` sem erros. Todo PR seguinte cita os identificadores que toca. |

### Bloco 1, dicionário e lema (3 PRs e 1 análise)

| PR | Entrega | Critério de aceite |
|---|---|---|
| B1-1 | Estado do lema pela regra do IRaMuTeQ: o lema recebe a classe da primeira forma encontrada no corpus, e todas as formas contam. Lema que começa e termina com sublinhado é suplementar. | Fixture sintético com lema misto. Com o dicionário da versão 0.8 alpha 7, saídas idênticas à `main` no `corpus_synth` e, por hash, no corpus real. |
| B1-2 | Manifesto da rodada (`manifesto.json`): parâmetros por etapa, versões de Python, R e pacotes, commit, SHA-256 do corpus, do `lexique`, do `key.cfg`, das expressões e da configuração. O diagnóstico avisa quando o dicionário difere do registrado. | Manifesto gravado pelo `run_all` e por cada `run_*`. Teste do aviso. |
| B1-3 | Análise, sem código no repositório: o corpus do estudo da CSP rodado com os dois dicionários, com os parâmetros padrão do ROTEIRO da versão em curso. O estudo da CSP não foi publicado e será refeito com a v1.0.0, então a análise não reproduz a configuração antiga. | Relatório só com números: UCEs, formas ativas, classes, percentual classificado, Rand ajustado, estabilidade. |
| B1-4 | Padrão do dicionário conforme a decisão tomada com o relatório B1-3, e documentação dos dois dicionários. | Decisão registrada no README e no changelog. |

### Bloco 2, parte 5 dos testes (5 PRs)

Segue o desenho aprovado em 18/10/2026 (`testes-do-nucleo-parte5-desenho.md`), nesta ordem.

| PR | Entrega | Critério de aceite |
|---|---|---|
| B2-A | Testes das saídas e dos scripts, com xfail estrito para cada defeito D1 a D22. | Suíte verde, sem R e sem dicionário externo. |
| B2-D | Emoções NRC por contagem própria com tokenização Unicode, syuzhet 1.0.7 no job do R, e CSV de auditoria token a token. | Palavra acentuada contada. Conferência contra o léxico em fixture. |
| B2-B | Robustez: saída antiga apagada antes de chamar o R, código de saída do R conferido, recusa de RTF, `prepared.json` com a coluna de texto. | xfail correspondentes retirados. |
| B2-C | Saturação: ordem natural, `--ordem`, `--thematic-k` sem padrão, `--categorias`, `--variavel`. | xfail correspondentes retirados. |
| B2-E | Sentimento, KWIC e LDA: pareamento húngaro dos tópicos, léxico do usuário, negação até a vírgula, expressões na consulta. | Nenhum xfail na suíte. |

### Bloco 3, similitude (5 PRs)

| PR | Entrega | Critério de aceite |
|---|---|---|
| B3-1 | Os índices de associação da lista do IRaMuTeQ que faltam. O binomial entra em três índices de nomes distintos: `binomial`, igual ao do IRaMuTeQ (1 menos o p-valor), com aviso do número de pares empatados em 1,0. `binomial_log`, o logaritmo do mesmo p-valor, que dá a mesma ordenação sem saturar. `binomial_z`, o escore z do labiia_lex 1.20.1, com as arestas de z menor ou igual a zero fora do grafo e aviso quando a coocorrência esperada é baixa. | Cada índice igual ao `proxy::simil` do R ou, no binomial, à função do `simi.R` oficial, com tolerância de 1e-10, em fixture. |
| B3-2 | Opções de seleção: limiar de aresta, número máximo de termos, grafo completo além da árvore, segunda detecção de comunidades determinística. | Padrões atuais inalterados. Teste por opção. |
| B3-3 | Rede de uma palavra e relatório de sensibilidade das comunidades. | Medidas conferidas contra `igraph` do R. |
| B3-4 | Rede por janela deslizante, medidas de centralidade, exportação em Pajek e GraphML. | Centralidades conferidas contra `igraph` do R. Arquivos reabertos em teste. |
| B3-5 | Redes de bigramas e trigramas com índice de associação. | Índice conferido contra fórmula em fixture. |

### Bloco 4, extras da camada 1 (5 PRs)

Rótulo de classe pelos termos de maior qui-quadrado, corpus colorido por classe em HTML, associações de palavra-chave por G², candidatos a expressão multipalavra, auditoria da preparação. O HTML do corpus colorido contém texto do corpus: fica fora do Git e a documentação avisa.

### Bloco 5, extras da camada 2 (9 PRs)

Resumo extrativo por tema, análise de conceitos com dicionário manual, keyness, PPMI, mapa entre tópicos da LDA com frases representativas, mapa temático, KWIC com expressão regular, nuvem por classe, árvore de palavras dos dois lados. Keyness e PPMI são conferidos contra o `quanteda` do R.

### Bloco 6, extras da camada 3 (3 PRs)

Tópicos por embeddings, explorador interativo em HTML local, janela deslizante. Os tópicos por embeddings entram como dependência opcional, em arquivo de requisitos separado, com modelo local e sem rede em tempo de execução. Os vetores ficam na pasta de saída e são dado sensível.

### Bloco 7, publicação (1 PR e tarefas)

`CITATION.cff` com versão e data, `CHANGELOG.md` com todas as mudanças de resultado, `docs/RUNBOOK.md`, arquivo travado do ambiente, skill `analise-qualitativa-saude` atualizada (fora do repositório, com o texto mostrado antes de gravar). Tag, release, mudança de visibilidade e depósito no Zenodo só com confirmação na hora.

## 5. Fora do escopo

- Análise prototípica, Wordfish e suíte Voyant (decisão de 14/12/2026).
- Corpus grande, projeto com histórico e gerador de relatório do labiia_lex, que são infraestrutura do aplicativo.
- Interface gráfica e porte do labiia_lex para macOS.
- Pauta com o autor do labiia_lex, adiada.
- Idiomas além do português, salvo o que já funciona.

## 6. Critérios de aceite comuns a todo PR

1. Teste escrito antes do código, um arquivo de teste por módulo.
2. Suíte completa verde em Python 3.12 e os três jobs de integração contínua verdes.
3. `run_all` no `corpus_synth` duas vezes, com saídas idênticas.
4. Método novo com conferência externa em fixture.
5. Docstring Google, type hints, constantes nomeadas, exceção da classe-base do projeto.
6. README, ROTEIRO e `report.html` atualizados no mesmo PR, em texto sem travessão.
7. Mudança de resultado descrita no corpo do PR e anotada para o changelog.
8. Conventional Commits em português, um commit por unidade lógica, arquivos adicionados um a um.
9. Dependência nova, se houver, aprovada antes.

## 7. Fluxo de trabalho e autorizações

Regra de 14/12/2026, que vale só para este projeto.

- O Claude trabalha num clone dedicado, nunca no checkout do Dr. Wilson. Tudo fica numa pasta central, `~/Documents/aqs-trabalho/`, com `repo/` (clone), `_estado/` (estado, briefs e relatórios), `referencia/` (pacote 1.20.1 e fonte oficial do IRaMuTeQ) e `LEIA-ME.md` (mapa). A cadeia só escreve nessa pasta e no scratchpad.
- Cada bloco tem uma branch de integração, `bloco/<número>-<nome>`, criada a partir da `main`.
- Cada PR do bloco é aberto contra a branch do bloco. O Claude cria a branch do PR, faz os commits, roda os testes, faz o push, abre o PR, acompanha a integração contínua e, com tudo verde, integra o PR na branch do bloco por merge commit.
- Ao fim do bloco, o Claude abre um único PR da branch do bloco para a `main`, com o relatório do bloco: até seis linhas por PR (o que mudou, se muda resultado e quanto, testes e integração contínua, conferência externa, pendência ou decisão, link).
- O Dr. Wilson lê o relatório e faz o merge final do bloco na `main`, por merge commit. São oito merges dele, um por bloco.
- O Claude não faz merge na `main`, não escreve nela, não faz push forçado, não apaga branch, não cria release, não muda a visibilidade do repositório e não deposita no Zenodo.

## 8. Decisões reservadas ao Dr. Wilson

Quando uma delas aparece no meio de um PR, o Claude monta a versão conservadora, marca a decisão no relatório do bloco e segue. Não decide sozinho. O Dr. Wilson decide ao ler o relatório, antes do merge do bloco.

- Qualquer escolha que mude resultado já submetido ou publicado.
- Padrão do dicionário (B1-4).
- Distância de Labbé: corrigir ou não os limiares do script oficial, depois de lida a definição publicada do método.
- Dependência nova e download de modelo (Bloco 6).
- Uso do corpus real em qualquer análise além de contagem.
- Tudo do Bloco 7 que publica para fora.

## 9. Riscos

| Risco | Tratamento |
|---|---|
| Escopo de 35 PRs antes da primeira versão citável. | Blocos independentes depois do Bloco 2. A versão pode sair ao fim de qualquer bloco se a prioridade mudar. |
| Deriva de resultado entre PRs. | Critério 3 e 7 da seção 6, e changelog acumulado. |
| Conflito em arquivos compartilhados (README, ROTEIRO, `report.py`, `run_all.py`, catálogo de requisitos). | Blocos em série. |
| Consumo de cota. | Regras da cadeia de agentes. |
| Texto de corpus real em saída nova (corpus colorido, resumo extrativo, explorador). | Saídas com texto fora do Git, aviso na documentação, fixture só sintético. |

## 10. Decisões de 14/12/2026 e questão em aberto

1. Pasta central em `~/Documents/aqs-trabalho/`. Aprovada.
2. Labbé portado para Python contra o script oficial (B0-3). Aprovado.
3. Binomial em três índices de nomes distintos (B3-1). Aprovado.
4. Catálogo de requisitos em versão reduzida (B0-4). Aprovado.
5. Blocos em série, e nunca dois agentes Opus ao mesmo tempo. Aprovado.
6. Em aberto: de qual versão do IRaMuTeQ vem o dicionário novo, a perguntar ao autor do labiia_lex. Não bloqueia o Bloco 1.
7. O estudo da CSP não foi publicado e será refeito com a v1.0.0 (Dr. Wilson, 14/12/2026). Nenhum resultado dele conta como resultado já submetido ou publicado na seção 8. Seguem publicados, e sob a seção 8, os depósitos do nutriqual-peds no Zenodo.
