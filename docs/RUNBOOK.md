# Runbook: análise qualitativa em saúde (pipeline Reinert/IRaMuTeQ), v1.0.0

## O que é e quem usa

Pipeline em Python e R que reimplementa o método Reinert do IRaMuTeQ (CHD, AFC, similitude, Labbé, emoções, LDA e complementares) para pesquisa qualitativa em saúde, no macOS. Roda na máquina do pesquisador, sem servidor. Quem usa: o Dr. Wilson e os pesquisadores que ele autorizar. Repositório privado `weojunior/analise-qualitativa-saude`.

## Como rodar localmente

1. Ambiente (Python 3.12): `python3.12 -m venv .venv && ./.venv/bin/pip install --require-hashes --only-binary=:all: --no-deps -r requirements.lock.txt && ./.venv/bin/pip check`. O lock é o ambiente em que os números da v1.0.0 foram medidos. Sem travar versões: `./.venv/bin/pip install -r requirements.txt`, que é o que o job `pytest` do CI usa, com versões mais novas.
2. R 4.4 ou superior com `ca`, `textometry`, `igraph`, `topicmodels`, `slam`, `ldatuning` e `syuzhet` (emoções e conferência com o R).
3. Dicionário do IRaMuTeQ, que não vem no repositório (`SETUP_DICIONARIOS.md`): `export LABIIALEX_DICT=/caminho/dictionaries` e `export LABIIALEX_RSCRIPTS=/caminho/Rscripts`.
4. Conferir: `PY=./.venv/bin/python; $PY run_doctor.py --corpus corpus_synth --out output/teste`. Resolver as linhas FALHA.
5. Rodar o exemplo: `$PY run_all.py --corpus corpus_synth --out output/teste --stopwords config_med/stopwords.txt --n-classes 4 --k 4 --top 80 --kwic comida,enjoo`. Esperado: código 0 e `output/teste/report.html`.
6. Suíte: `$PY -m pytest -ra` (o que pede o R ou o dicionário real é pulado quando falta).
7. Caderno passo a passo: `requirements_notebook.lock.txt` depois do núcleo e `notebooks/analise_passo_a_passo.ipynb` com o kernel do `.venv`. Com corpus real, copiar o caderno para fora do clone.
8. Embeddings (opcional): `.venv-embeddings` com `requirements_embeddings.lock.txt` e `baixar_modelo_embeddings.py`, único passo com rede (README, "Tópicos por embeddings").

## Onde estão os segredos

Não há segredo: nem chave de API, nem token, e o CI não usa `secrets`. Fora do Git, por `.gitignore`: o dicionário (cada usuário aponta o seu), o corpus real (`meu_corpus/`), as saídas (`output/`, `embeddings/`, `*.npy`) e os `.ipynb` além do oficial. O modelo de embeddings fica em `~/.cache/aqs/modelos/`.

## Como publicar

Tudo que publica para fora é decisão do Dr. Wilson. Os passos abaixo registram o roteiro, e só se executam com a autorização dele para cada publicação.

1. PR na `main` com CI verde (`pytest`, `caderno`, `lock` e, se muda `r/`, `referencia-r`) e merge commit.
2. Conferir `CHANGELOG.md`, `version` e `date-released` do `CITATION.cff` e o `requirements.lock.txt`. Renovar o lock só com pacote de 7 dias ou mais, sem aviso no OSV, com hashes das rodas Linux x86_64 e macOS arm64.
3. Depois do merge: `git tag -a vX.Y.Z -m "..."`, push da tag e `gh release create vX.Y.Z`. Antes, `gh api repos/weojunior/analise-qualitativa-saude/hooks` não pode listar webhook do Zenodo.
4. Esta versão não tem Zenodo, `.zenodo.json` nem DOI, e o repositório segue privado. Mudar isso só por decisão do Dr. Wilson.

## Quem chamar

Dono e único mantenedor: Dr. Wilson Elias de Oliveira Junior. Nenhum substituto consta no repositório.

## Modos de falha conhecidos

- TLS interceptado na rede do hospital (`CERTIFICATE_VERIFY_FAILED` no Python): `import truststore; truststore.inject_into_ssl()` no topo (o `baixar_modelo_embeddings.py` já faz). `curl` e `gh` funcionam.
- R ausente ou sem os pacotes: o doctor dá AVISO, a conferência com o R não roda e as emoções falham. As outras etapas seguem.
- Dicionário ausente ou errado: `LABIIALEX_DICT` sem `lexique_pt.txt` e `key.cfg` dá FALHA. Há dois dicionários de português com resultados diferentes, e o `dicionario.lexique` do `manifesto_prepare.json` diz qual rodou.
- Configuração em RTF (TextEdit) ou fora do UTF-8: FALHA. Recriar no VS Code ou no `nano`.
- `run_embeddings.py` no `.venv` principal: `ERRO:` por falta do torch. Usar o `.venv-embeddings`.
- Caderno com corpus real dentro do clone: `PipelineError`, de propósito. Caderno oficial salvo com saídas: um teste falha.
- Erro de hash ao instalar o lock ("THESE PACKAGES DO NOT MATCH THE HASHES"): quase sempre o venv não é do Python 3.12 e o pip escolheu outras rodas. Recriar com `python3.12 -m venv .venv`, não é adulteração.
- Lock não instala por outro motivo: vale só para Python 3.12, Linux x86_64 e macOS 14 ou superior arm64. Em outra plataforma, usar o `requirements.txt`, e as comunidades da similitude e os tópicos do LDA podem mudar (o doctor avisa se o `igraph` ou o `scikit-learn` não são os testados).
- LGPD: `corpus_colorido.html`, `emotions_auditoria_tokens.csv`, KWIC e árvore de palavras trazem trecho do corpus. Anonimizar antes, manter `output/` fora do Git e não colar saída em PR, issue ou captura. Dado de pessoa em commit: não fazer push e avisar o Dr. Wilson.
