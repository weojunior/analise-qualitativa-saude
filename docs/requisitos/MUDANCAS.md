# Registro de mudanças

Regra: toda mudança de requisito sobe a "Versão do catálogo" de `REQUISITOS.md` e entra aqui, com a versão igual à da entrada mais nova. Quando nenhum resultado de análise muda, a entrada é curta: origem, IDs criados, alterados e substituídos, e "Impacto: nenhum" numa linha. Quando um resultado muda, a entrada é completa, com todos os campos de impacto, e cada campo sem efeito leva "nenhum". Mudança que não toca requisito (documentação, refatoração, teste) não ganha entrada. A entrada mais nova fica no topo.

## v1.5, 2026-12-14
Origem: especificação 1.0.0, seção 4, Bloco 2, item B2-D: emoções NRC por contagem própria em Python (defeito D1).
Criados: RN-12. Alterados: P-02. Substituídos: nenhum.
Impacto:
- Fluxos: nenhum.
- Estados: nenhum.
- Telas: o `report.html` mostra as figuras novas das emoções, com o rótulo "ocorrências médias por documento", e ganha uma frase com a versão do syuzhet, a regra da contagem, os tokens casados e o aviso de que a auditoria por token traz o texto do corpus.
- Dados: todos os números de `emotions/` mudam. No `corpus_synth`, a média por documento passa de 0,00 a 0,00 em raiva, 0,67 a 23,25 em antecipação, 0,67 a 7,67 em nojo, 3,00 a 17,83 em medo, 1,00 a 26,83 em alegria, 4,67 a 24,92 em tristeza, 0,00 a 3,00 em surpresa, 2,00 a 28,00 em confiança, 3,67 a 20,83 em negativo e 2,58 a 40,67 em positivo (841 de 2.395 tokens casados). O `emotions_per_doc.csv` ganha `negativo`, `positivo`, `n_tokens` e `n_casados` em português. Arquivos novos: `emotions_auditoria_tokens.csv`, `emotions.json` e o léxico exportado `_lexico_nrc.csv`. Sai o `_docs.csv`.
- Testes: `tests/test_emotions.py` cobre RN-12 sem R (léxico mínimo do fixture) e com o syuzhet instalado. `tests/test_run_emotions.py` cobre RN-12 nas saídas da etapa, e o teste do D1 com palavra acentuada deixa de ser xfail. `tests/test_report.py` cobre a frase do método no `report.html`. O PR cria a `RscriptError` em `labiialex_pipeline/errors.py`, uma das duas classes do defeito D17, e retira o xfail dela em `tests/test_errors.py`. O xfail da `ConfigError` continua, e o B2-B, que mexe no mesmo arquivo, precisa conferir o merge.
- IA: nenhum.
- Requisitos vizinhos: RN-01 (a contagem usa o mesmo tokenizador). RN-10 (fixture sintético, e a auditoria token a token fica na pasta de saída, fora do Git). RNF-02 (a contagem não sorteia nada, e duas rodadas dão as mesmas saídas). RNF-03 (referência externa em R no fixture `tests/fixtures/emocoes`). P-02 ganha o syuzhet 1.0.7 no job do R.
Diagramas refeitos: arquitetura (RN-12 no `emotions.py` e o `emotions_reference.R` na referência R).

## v1.4, 2026-12-14
Origem: especificação 1.0.0, seção 4, Bloco 1, item B1-4: padrão do dicionário (versão conservadora) e documentação dos dois dicionários.
Criados: P-04. Alterados: nenhum. Substituídos: nenhum.
Impacto: nenhum resultado de análise muda. O dicionário padrão continua o atual, e a escolha do padrão fica como decisão pendente do Dr. Wilson. Se ele escolher o dicionário do labiia_lex 1.20.1, o P-04 passa a `alterado` numa entrada nova e a frase do RN-11 sobre lema misto com o dicionário padrão deve ser revista.

## v1.3, 2026-12-14
Origem: especificação 1.0.0, seção 4, Bloco 1, item B1-2: manifesto da rodada e aviso quando o dicionário muda.
Criados: RNF-06. Alterados: nenhum. Substituídos: nenhum.
Diagramas refeitos: arquitetura (RNF-06 no `manifesto.py` e nos manifestos de saída).
Impacto: nenhum resultado de análise muda. As saídas ganham os arquivos de manifesto e o `report.html` ganha uma linha depois da linha da checagem. O aviso do dicionário fica no manifesto de cada etapa, e o RNF-05 e o `checagem_ambiente.json` não mudam.

## v1.2, 2026-12-14
Origem: especificação 1.0.0, seção 4, Bloco 1, item B1-1: estado ativo ou suplementar pelo lema, como no IRaMuTeQ 0.8a7.
Criados: RN-11. Alterados: nenhum. Substituídos: nenhum.
Diagramas refeitos: arquitetura (RN-11 no `corpus.py`).
Impacto: nenhum com o dicionário padrão, que não tem lema misto (as 79 saídas do `run_all` no `corpus_synth` ficam iguais). A exceção é a forma fora do dicionário com a grafia de um dos 5 lemas listados no README, seção Estado ativo ou suplementar pelo lema.

## v1.1, 2026-12-14
Origem: decisão do Dr. Wilson de 14/12/2026 sobre a distância de Labbé (spec 1.0.0, seção 8): manter os limiares do script oficial e pular a etapa com um grupo só.
Criados: nenhum. Alterados: RN-09. Substituídos: nenhum.
Impacto: nenhum. O texto de RN-09 registra a decisão; o comportamento já era esse desde o B0-3.

## v1.0, 2026-12-14
Origem: linha de base retroativa (especificação 1.0.0, B0-4)
Criados: P-01, P-02, P-03, RN-01, RN-02, RN-03, RN-04, RN-05, RN-06, RN-07, RN-08, RN-09, RN-10, RNF-01, RNF-02, RNF-03, RNF-05. Alterados: nenhum. Substituídos: nenhum.
Impacto:
- Fluxos: nenhum.
- Estados: nenhum.
- Telas: nenhum.
- Dados: nenhum.
- Testes: os arquivos que provam requisito passaram a citar o ID no cabeçalho e na docstring. RN-01 em test_tokenize.py. RN-02 em test_corpus.py. RN-03 em test_reinert.py. RN-04 em test_afc.py. RN-05 em test_specificities.py. RN-07 em test_similitude.py. RN-09 em test_labbe.py. RNF-01 em test_similitude.py, test_layout.py, test_run_simi.py e test_run_extras.py. RNF-05 em test_run_all.py, test_preflight.py, test_doctor.py e test_r_reference.py. Nenhuma asserção mudou.
- IA: nenhum. O pipeline não usa IA, e o primeiro RIA entra com o Bloco 6.
- Requisitos vizinhos: nenhum. RN-06, RN-08, RN-10, RNF-02 e RNF-03 têm verificação manual, porque nenhum teste os prova. RNF-04 não foi usado: a regra de LGPD ficou como RN-10, por ser política que o sistema obedece. RN-09 registra a decisão pendente do Dr. Wilson sobre os limiares do Labbé (especificação 1.0.0, seção 8).
Diagramas refeitos: arquitetura.
Aprovado por Wilson em 2026-12-14 (especificação 1.0.0, seção 3, princípio 4)
