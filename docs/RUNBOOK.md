# Runbook: análise qualitativa em saúde (pipeline Reinert/IRaMuTeQ), v1.0.1

## O que é e quem usa

Pipeline em Python e R que reimplementa o método Reinert do IRaMuTeQ (CHD, AFC, similitude, Labbé, emoções, LDA e complementares) para pesquisa qualitativa em saúde, no macOS. Roda na máquina do pesquisador, sem servidor. Quem usa: o Dr. Wilson e os pesquisadores que ele autorizar. Repositório privado `weojunior/analise-qualitativa-saude`.

## Como rodar localmente

1. Ambiente (Python 3.12): `python3.12 -m venv .venv && ./.venv/bin/pip install --require-hashes --only-binary=:all: --no-deps -r requirements.lock.txt && ./.venv/bin/pip check`. O lock é o ambiente em que os números da v1.0.0 foram medidos. O job `pytest` do CI usa o `requirements.txt`, com versões mais novas.
2. R 4.4 ou superior com `ca`, `textometry`, `igraph`, `topicmodels`, `slam`, `ldatuning` e `syuzhet`.
3. Dicionário do IRaMuTeQ (`SETUP_DICIONARIOS.md`): `export LABIIALEX_DICT=/caminho/dictionaries` e `export LABIIALEX_RSCRIPTS=/caminho/Rscripts`.
4. Conferir: `PY=./.venv/bin/python; $PY run_doctor.py --corpus corpus_synth --out output/teste`. Resolver as linhas FALHA.
5. Exemplo: `$PY run_all.py --corpus corpus_synth --out output/teste --stopwords config_med/stopwords.txt --n-classes 4 --k 4 --top 80 --kwic comida,enjoo`. Esperado: código 0 e `output/teste/report.html`.
6. Suíte: `$PY -m pytest -ra` (o que pede o R ou o dicionário real é pulado quando falta).
7. Caderno: `requirements_notebook.lock.txt` depois do núcleo e `notebooks/analise_passo_a_passo.ipynb`. Com corpus real, copiar o caderno para fora do clone.
8. Embeddings (opcional): `.venv-embeddings` com `requirements_embeddings.lock.txt` e `baixar_modelo_embeddings.py`, único passo com rede.

O que a v1.0.1 muda para quem opera (detalhe no `CHANGELOG.md`):

- Labbé por ocorrências: a preparação grava `dtm_contagens.csv`. Pasta preparada por versão anterior precisa de nova preparação (`run_all.py` inteiro ou `run_prepare.py`), senão o Labbé soma a `dtm.csv` binária. O estudo7 do Zenodo foi calculado pela versão anterior e não bate com o Labbé novo. A similitude muda no empate (árvore e corte do `--top`) sem passo extra.
- Sentimento: `sentiment/` ganha `sentiment_<nivel>_geral.png` e `sentiment_<nivel>_por_<trecho>.png`, cada um com o CSV.
- AFC e especificidades: a UCE sem valor numa variável fica fora só das análises daquela variável. A contagem por variável sai em `uces_sem_valor` do `afc_spec_comparison.json`.

## Onde estão os segredos

Não há segredo, e o CI não usa `secrets`. Fora do Git, por `.gitignore`: o dicionário, o corpus real (`meu_corpus/`), as saídas (`output/`, `embeddings/`, `*.npy`) e os `.ipynb` além do oficial. O modelo de embeddings fica em `~/.cache/aqs/modelos/`.

## Como publicar

Tudo que publica para fora é decisão do Dr. Wilson, com autorização para cada publicação.

1. PR na `main` com CI verde (`pytest`, `caderno`, `lock`, e `referencia-r` se muda `r/`) e merge commit.
2. Conferir `CHANGELOG.md`, `version` e `date-released` do `CITATION.cff` e o lock. Renovar o lock só com pacote de 7 dias ou mais e sem aviso no OSV.
3. Depois do merge: `git tag -a vX.Y.Z -m "..."`, push da tag e `gh release create vX.Y.Z`. Antes, `gh api repos/weojunior/analise-qualitativa-saude/hooks` não pode listar webhook do Zenodo.
4. Esta versão não tem Zenodo, `.zenodo.json` nem DOI, e o repositório segue privado.

## Quem chamar

Dono e único mantenedor: Dr. Wilson Elias de Oliveira Junior. Nenhum substituto consta no repositório.

## Modos de falha conhecidos

- TLS interceptado na rede do hospital (`CERTIFICATE_VERIFY_FAILED` no Python): `import truststore; truststore.inject_into_ssl()` no topo. `curl` e `gh` funcionam.
- R ausente ou sem os pacotes: o doctor dá AVISO, a conferência com o R não roda e as emoções falham. As outras etapas seguem.
- Dicionário ausente ou errado: FALHA no doctor. Há dois dicionários de português com resultados diferentes, e o `dicionario.lexique` do `manifesto_prepare.json` diz qual rodou.
- Configuração em RTF (TextEdit) ou fora do UTF-8: FALHA. Recriar no VS Code ou no `nano`.
- `run_embeddings.py` no `.venv` principal: `ERRO:` por falta do torch. Usar o `.venv-embeddings`.
- Caderno com corpus real dentro do clone: `PipelineError`, de propósito.
- `>>> AVISO` do Labbé sobre o `dtm_contagens.csv` (ausente ou fora de sincronia com a `dtm.csv`): a tabela contou UCEs, não ocorrências, e o `manifesto_labbe.json` registra a matriz usada. Refazer a preparação.
- Variável pulada na AFC ou nas especificidades: nenhuma UCE com valor, ou uma modalidade só. O motivo fica no `afc_spec_comparison.json`. Campo vazio e texto que o pandas lê como NA ("NA", "N/A", "null") contam como sem valor. Para manter "não se aplica" como modalidade, escrever `nao_se_aplica` no `metadata.csv`.
- Sentimento sem gráfico de uma variável, com `>>> AVISO`: variável de um valor só ou com um documento por valor (identificador). Não é erro.
- Erro de hash ao instalar o lock: quase sempre o venv não é do Python 3.12. Recriar com `python3.12 -m venv .venv`, não é adulteração. O lock vale só para Python 3.12, Linux x86_64 e macOS 14 ou superior arm64. Fora disso, usar o `requirements.txt`, e as comunidades da similitude e os tópicos do LDA podem mudar.
- LGPD e anonimização: o nome de cada arquivo do corpus entra nos manifestos, e o texto aparece em `corpus_colorido.html`, `emotions_auditoria_tokens.csv`, KWIC e árvore de palavras. Anonimizar texto e nomes de arquivo (códigos como `E01`) antes de rodar, manter `output/` fora do Git e não colar saída em PR, issue ou captura. Dado de pessoa em commit: não fazer push e avisar o Dr. Wilson.
