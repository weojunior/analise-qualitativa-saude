# Runbook: análise qualitativa em saúde (pipeline Reinert/IRaMuTeQ), v1.0.2

## O que é e quem usa

Pipeline em Python e R que reimplementa o método Reinert do IRaMuTeQ (CHD, AFC, similitude, Labbé, emoções, LDA e complementares) para pesquisa qualitativa em saúde. Roda no macOS do pesquisador, sem servidor. Quem usa: o Dr. Wilson e os pesquisadores que ele autorizar. Repositório público `weojunior/analise-qualitativa-saude` desde 18/12/2026, ligado ao Zenodo.

## Como rodar localmente

1. Ambiente (Python 3.12): `python3.12 -m venv .venv && ./.venv/bin/pip install --require-hashes --only-binary=:all: --no-deps -r requirements.lock.txt && ./.venv/bin/pip check`. O lock não mudou na v1.0.1 nem na v1.0.2. O CI (`pytest`) usa o `requirements.txt`.
2. R 4.4 ou superior com `ca`, `textometry`, `igraph`, `topicmodels`, `slam`, `ldatuning` e `syuzhet`.
3. Dicionário do IRaMuTeQ (`SETUP_DICIONARIOS.md`): `export LABIIALEX_DICT=/caminho/dictionaries` e `export LABIIALEX_RSCRIPTS=/caminho/Rscripts`.
4. Conferir: `PY=./.venv/bin/python; $PY run_doctor.py --corpus corpus_synth --out output/teste`. Resolver as linhas FALHA.
5. Exemplo: `$PY run_all.py --corpus corpus_synth --out output/teste --stopwords config_med/stopwords.txt --n-classes 4 --k 4 --top 80 --kwic comida,enjoo`. Esperado: código 0 e `output/teste/report.html`.
6. Suíte: `$PY -m pytest -ra` (pula o que pede o R ou o dicionário real ausente).
7. Caderno: `requirements_notebook.lock.txt` depois do núcleo e `notebooks/analise_passo_a_passo.ipynb`.
8. Embeddings (opcional): `.venv-embeddings` com `requirements_embeddings.lock.txt` e `baixar_modelo_embeddings.py`, único passo com rede.
9. Pasta preparada antes da v1.0.1: refazer a preparação para o Labbé contar ocorrências (outras mudanças no `CHANGELOG.md`).

## Onde estão os segredos

Não há segredo, e o CI não usa `secrets`. Fora do Git, por `.gitignore`: o dicionário, o corpus real (`meu_corpus/`), as saídas (`output/`, `embeddings/`, `*.npy`) e os `.ipynb` além do oficial. O modelo de embeddings fica em `~/.cache/aqs/modelos/`.

## Como publicar

Tudo que publica para fora é decisão do Dr. Wilson, com autorização para cada publicação.

1. PR na `main` com CI verde (`pytest`, `caderno`, `lock`, e `referencia-r` se muda `r/`) e merge commit.
2. Conferir `CHANGELOG.md`, `version` e `date-released` do `CITATION.cff` e o lock. Renovar o lock só com pacote de 7 dias ou mais e sem aviso no OSV.
3. Depois do merge: `git tag -a vX.Y.Z -m "..."`, push da tag e `gh release create vX.Y.Z`. Antes, o repositório precisa estar ligado em zenodo.org/account/settings/github, porque o Zenodo só deposita o release publicado depois de ligado.
4. O Zenodo lê o `.zenodo.json` (não o `CITATION.cff`) e gera um DOI por versão e um DOI conceito, que aponta sempre para a última. Conferir no registro o autor, a licença e o zip do release. Depois, levar o DOI ao `CITATION.cff` e ao `README.md` no PR seguinte.

## Quem chamar

Dono e único mantenedor: Dr. Wilson Elias de Oliveira Junior. Nenhum substituto consta no repositório.

## Modos de falha conhecidos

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
- LGPD: os nomes de arquivo do corpus entram nos manifestos, e o texto aparece em `corpus_colorido.html`, `emotions_auditoria_tokens.csv`, KWIC e árvore de palavras. Anonimizar o texto antes de rodar. Para os nomes de arquivo, usar códigos como `E01` ou rodar com `--pseudonimizar --chave CAMINHO` (RN-45). A chave é dado sensível e fica fora da saída, do corpus e do Git. Os erros de leitura citam o nome real: apagar a `logs/` de rodada que falhou antes de compartilhar. Manter `output/` fora do Git e não colar saída em PR, issue ou captura. Dado de pessoa em commit: não fazer push e avisar o Dr. Wilson.
