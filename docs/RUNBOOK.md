# Runbook: análise qualitativa em saúde (pipeline Reinert/IRaMuTeQ), v1.1.0

## O que é e quem usa

Pipeline em Python e R que reimplementa o método Reinert do IRaMuTeQ (CHD, AFC, similitude, Labbé, emoções, LDA e complementares) para pesquisa qualitativa em saúde. Roda no macOS do pesquisador, sem servidor. Pode ser usado pelo Terminal ou por uma página local no navegador, que só atende este computador. Quem usa: o Dr. Wilson e os pesquisadores que ele autorizar. Repositório público `weojunior/analise-qualitativa-saude` desde 18/12/2026, ligado ao Zenodo.

## Como rodar localmente

### Instalação, uma vez

1. Ambiente (Python 3.12): `python3.12 -m venv .venv && ./.venv/bin/pip install --require-hashes --only-binary=:all: --no-deps -r requirements.lock.txt && ./.venv/bin/pip check`. O lock é o mesmo desde a v1.0.0. Conferido em 26/12/2026, só o `pillow` 13.0.0 tem aviso no OSV (GHSA-rr9w-vmjp-9cg9, gravidade moderada, no `ImageMath`, que o programa não usa). É a versão mais nova, ainda sem correção. O CI (`pytest`) usa o `requirements.txt`. Corpus com `.odt` pede também `./.venv/bin/pip install odfpy==1.4.1`.
2. R 4.4 ou superior com `ca`, `textometry`, `igraph`, `topicmodels`, `slam`, `ldatuning` e `syuzhet`. O `ldatuning` saiu do CRAN em 27/04/2025 e se instala pelo arquivo (comandos no `README.md`, seção "Instalação").
3. Dicionário do IRaMuTeQ (`SETUP_DICIONARIOS.md`): `export LABIIALEX_DICT=/caminho/dictionaries` e `export LABIIALEX_RSCRIPTS=/caminho/Rscripts`.

### Pela interface

1. Duplo clique no `AQS.command`, na pasta do repositório. Ele usa o Python do `.venv` da pasta ou o que ficou gravado na configuração, e diz o que fazer se não achar nenhum. Pelo Terminal: `./.venv/bin/python run_interface.py`, que grava o Python usado. O duplo clique pelo Finder ainda não foi conferido.
2. Abre uma janela do Terminal, que precisa ficar aberta, e a página aparece no navegador. Enter nessa janela abre a página de novo. Outro duplo clique também. Fechar a janela ou Control+C encerra.
3. Na página, "Ver o ambiente" mostra o que falta. "Abrir o exemplo" abre um estudo com texto inventado.
4. Conferir: em Calibrar, "Preparar o corpus". Em Analisar, "Rodar a análise completa". Esperado: 14 passos concluídos e o relatório em "Ver o relatório".

| O quê | Onde fica |
|---|---|
| Configuração (Python, pastas do dicionário e dos Rscripts, estudos abertos) | `~/.config/aqs/interface.json`, ou o arquivo de `AQS_CONFIG` |
| Estudo | a pasta escolhida em "Criar um estudo", fora do Git, com `aqs_estudo.json` e `corpus/` |
| Rodada | `rodadas/<id>/` no estudo, com `listas/`, `saida/` e `registros/` |
| Registro de cada tarefa | `rodadas/<id>/registros/` |
| Exemplo | `output/exemplo_interface/`, no repositório |

### Pelo Terminal

1. Conferir: `PY=./.venv/bin/python; $PY run_doctor.py --corpus corpus_synth --out output/teste`. Resolver as linhas FALHA.
2. Exemplo: `$PY run_all.py --corpus corpus_synth --out output/teste --stopwords config_med/stopwords.txt --n-classes 4 --k 4 --top 80 --kwic comida,enjoo`. Esperado: código 0 e `output/teste/report.html`.
3. Suíte: `$PY -m pytest -ra` (pula o que pede o R ou o dicionário real ausente).
4. Caderno: `requirements_notebook.lock.txt` depois do núcleo e `notebooks/analise_passo_a_passo.ipynb`.
5. Embeddings (opcional): `.venv-embeddings` com `requirements_embeddings.lock.txt` e `baixar_modelo_embeddings.py`, único passo com rede.
6. Pasta preparada antes da v1.0.1: refazer a preparação para o Labbé contar ocorrências (outras mudanças no `CHANGELOG.md`).

## Onde estão os segredos

Não há segredo, e o CI não usa `secrets`. Fora do Git, por `.gitignore`: o dicionário, o corpus real (`meu_corpus/`), as saídas (`output/`, `embeddings/`, `*.npy`) e os `.ipynb` além do oficial. O modelo de embeddings fica em `~/.cache/aqs/modelos/`.

## Como publicar

Tudo que publica para fora é decisão do Dr. Wilson, com autorização para cada publicação.

1. PR na `main` com CI verde (`pytest`, `caderno`, `lock`, e `referencia-r` se muda `r/`) e merge commit.
2. Conferir `CHANGELOG.md`, `version` e `date-released` do `CITATION.cff` e o lock. Renovar o lock só com pacote de 7 dias ou mais e sem aviso no OSV.
3. Depois do merge: `git tag -a vX.Y.Z -m "..."`, push da tag e `gh release create vX.Y.Z`. Antes, o repositório precisa estar ligado em zenodo.org/account/settings/github, porque o Zenodo só deposita o release publicado depois de ligado.
4. O Zenodo lê o `.zenodo.json` (não o `CITATION.cff`) e gera um DOI por versão e um DOI conceito, que aponta sempre para a última. Conferir no registro o autor, a licença e o zip do release. O `CITATION.cff` e o `README.md` trazem o DOI conceito (10.5281/zenodo.25387288), que não muda de uma versão para outra.

## Quem chamar

Dono e único mantenedor: Dr. Wilson Elias de Oliveira Junior. Nenhum substituto consta no repositório.

## Modos de falha conhecidos

- Interface, porta ocupada: sem `--porta`, o programa usa outra porta livre. Com `--porta N` ocupada, para com `ERRO:`. Escolher outro número ou tirar a opção.
- Interface, "O AQS foi fechado": a janela do Terminal foi fechada. Abrir de novo pelo `AQS.command`. As rodadas gravadas ficam.
- Interface, "Abra o AQS pela janela do Terminal": o endereço foi aberto sem a chave da sessão. Apertar Enter na janela do Terminal.
- Interface, dicionário ou Rscripts faltando: tela Ambiente, "Escolher pasta" ou "Procurar neste computador", e depois "Conferir de novo".
- Interface, `.zip` do GitHub bloqueado pelo macOS no duplo clique (não verificado): Ajustes do Sistema, Privacidade e Segurança, "Abrir Mesmo Assim", uma vez. Se o Terminal disser que falta permissão, `chmod +x AQS.command` na pasta do programa. Quem usa `git clone` não passa por isso.
- Interface, lista que não abre: a preparação fica bloqueada. Em Calibrar, "Usar a última lista aplicada" (o arquivo ruim vai para `copias/`) ou "Mostrar no Finder" para consertar.
- Interface, análise cancelada ou que falha sozinha: o resultado anterior volta. O que ficou pela metade, sem texto do corpus, vai para `registros/<tarefa>-parcial/`. A análise completa parada depois da preparação não volta atrás: vale o que já terminou, e o resto precisa rodar de novo.
- Interface, janela fechada no meio de uma análise: a análise é cancelada, e vale a regra do item anterior. Se o programa foi encerrado à força (`kill -9`, por exemplo), a análise pode continuar sozinha. Na abertura seguinte a tela mostra a que sobrou, com "Encerrar a análise" e "Deixar rodando".
- Interface, arquivo de resultado danificado: a tela diz qual é e o que refazer.
- Interface, "O disco está cheio. Libere espaço e tente de novo.": o resultado anterior fica.
- Interface, estudo movido de pasta ou de computador: pede nova preparação, porque o `prepared.json` guarda o caminho do corpus.
- Interface, duas janelas com configurações diferentes no mesmo estudo: uma não vê a outra. Usar uma só por estudo.
- Interface, tarefa que falha: ler a mensagem e o "Fim do registro" na tela. O registro inteiro fica em `registros/`, com um aviso no lugar da linha que traz quatro palavras seguidas de uma fala. O "Comando no terminal" repete a tarefa fora da página.
- `ERRO:` da AFC ou dos complementares sobre CHD (ou LDA) de outra preparação: algo mudou no corpus, no dicionário ou nas listas. Rodar de novo o `run_chd.py` (ou o `run_lda.py`) e depois a etapa. Preparar de novo sem mudar nada não causa esse erro.
- `ERRO:` de pasta sem `prepared.json`: a preparação não chegou ao fim. Rodar o `run_prepare.py` até o fim. Se sair igual ao de antes, as análises da pasta voltam a valer.
- `ERRO:` do `--by` do Labbé: a variável não existe. A mensagem lista as que existem, e nada foi apagado.
- `>>> AVISO` do `--nomes-classes`: os nomes são de outra divisão da CHD. Refazer o arquivo com o código novo (README, seção "Interpretação breve").
- `>>> AVISO` de conferência com o R de fora: o R não está instalado, falhou ou não gravou a tabela. O resultado em Python vale, e a concordância não foi medida nessa rodada.
- Etapa ausente do `report.html`: ela é de outra preparação ou não terminou. O relatório diz o que rodar.
- `run_all.py` interrompido com Ctrl+C: código 130, com o `manifesto.json` do que rodou.
- Fala de participante no `turnos_retirados.csv`: corrigir o rótulo na transcrição (`ROTEIRO.md`, passo 1) e preparar de novo.
- TLS interceptado na rede do hospital (`CERTIFICATE_VERIFY_FAILED` no Python): `import truststore; truststore.inject_into_ssl()` no topo.
- R ausente ou sem os pacotes: AVISO no doctor, sem conferência com o R e sem emoções. As outras etapas seguem.
- Dicionário ausente ou errado: FALHA no doctor. O `dicionario.lexique` do `manifesto_prepare.json` diz qual dos dois dicionários de português rodou.
- Configuração em RTF (TextEdit) ou fora do UTF-8: FALHA. Recriar no VS Code ou no `nano`.
- `run_embeddings.py` no `.venv` principal: `ERRO:` por falta do torch. Usar o `.venv-embeddings`.
- Caderno com corpus real dentro do clone: `PipelineError`, de propósito. Copiar o caderno para fora do clone.
- `>>> AVISO` do Labbé sobre o `dtm_contagens.csv`: a tabela contou UCEs, não ocorrências. Refazer a preparação.
- Variável pulada na AFC ou nas especificidades: nenhuma UCE com valor, uma modalidade (as duas) ou duas (só a AFC), com o motivo no `afc_spec_comparison.json`. Documento sem a variável, campo vazio ou só com espaço, "NA" e "null" contam como sem valor.
- Sentimento (opcional, fora do `run_all.py`) sem gráfico de uma variável: ver o `>>> AVISO` do console.
- Erro de hash ao instalar o lock: quase sempre o venv não é do Python 3.12 (recriar, não é adulteração). O lock vale para Python 3.12 em Linux x86_64 e macOS 14+ arm64. Fora disso, `requirements.txt`, e as comunidades da similitude e os tópicos do LDA podem mudar.
- LGPD: os nomes de arquivo do corpus entram nos manifestos, e o texto aparece em `turnos_retirados.csv`, `uce_texts.csv`, `corpus_iramuteq.txt`, `typical_segments.csv`, `emotions_auditoria_tokens.csv`, `kwic/`, `report.html`, `corpus_colorido.html`, `resumo_classes.csv`, `mapa_topicos_frases.csv`, `teste_classes/k*/uce_texts.csv` e árvore de palavras. O `bigramas.csv` e o `trigramas.csv` trazem sequências de lemas da fala. Os `logs/kwic_*.log` e o `logs/chd.log` de versão anterior também trazem trechos: apagar antes de compartilhar. A interpretação breve cita palavras soltas do corpus e nomes de grupo, também nas saídas salvas do caderno. Na interface, `corpus/`, `copias/` e `rodadas/` (com `registros/` e `saida/kwic/`) recebem o mesmo cuidado. Anonimizar o texto antes de rodar. Para os nomes de arquivo, usar códigos como `E01` ou rodar com `--pseudonimizar --chave CAMINHO` (RN-45). A chave é dado sensível e fica fora da saída, do corpus e do Git. Os erros de leitura citam o nome real: apagar a `logs/` de rodada que falhou antes de compartilhar. Manter `output/` fora do Git e não colar saída em PR, issue ou captura. Dado de pessoa em commit: não fazer push e avisar o Dr. Wilson.
