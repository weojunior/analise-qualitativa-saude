# Registro de mudanças

Regra: entrada nova só quando o resultado de uma análise muda. Mudança que não altera nenhum resultado (documentação, refatoração, teste) não ganha entrada. Cada entrada traz todos os campos, e o campo sem efeito leva "nenhum". A entrada mais nova fica no topo.

## v1.0, 2026-12-14
Origem: linha de base retroativa (especificação 1.0.0, B0-4)
Criados: P-01, P-02, P-03, RN-01, RN-02, RN-03, RN-04, RN-05, RN-06, RN-07, RN-08, RN-09, RNF-01, RNF-02, RNF-03, RNF-04, RNF-05. Alterados: nenhum. Substituídos: nenhum.
Impacto:
- Fluxos: nenhum.
- Estados: nenhum.
- Telas: nenhum.
- Dados: nenhum.
- Testes: os arquivos que provam requisito passaram a citar o ID no cabeçalho e na docstring. RN-01 em test_tokenize.py. RN-02 em test_corpus.py. RN-03 em test_reinert.py. RN-04 em test_afc.py e test_r_reference.py. RN-05 em test_specificities.py e test_r_reference.py. RN-07 em test_similitude.py. RN-09 em test_labbe.py. RNF-01 em test_similitude.py, test_layout.py, test_run_simi.py e test_run_extras.py. RNF-05 em test_run_all.py, test_preflight.py e test_doctor.py. Nenhuma asserção mudou.
- IA: nenhum. O pipeline não usa IA, e o primeiro RIA entra com o Bloco 6.
- Requisitos vizinhos: nenhum. RN-06, RN-08, RNF-02, RNF-03 e RNF-04 têm verificação manual, porque nenhum teste os prova. RN-09 registra a decisão pendente do Dr. Wilson sobre os limiares do Labbé (especificação 1.0.0, seção 8).
Diagramas refeitos: arquitetura.
Aprovado por Wilson em 2026-12-14 (especificação 1.0.0, seção 3, princípio 4)
