# Registro de mudanças

Regra: toda mudança de requisito sobe a "Versão do catálogo" de `REQUISITOS.md` e entra aqui, com a versão igual à da entrada mais nova. Quando nenhum resultado de análise muda, a entrada é curta: origem, IDs criados, alterados e substituídos, e "Impacto: nenhum" numa linha. Quando um resultado muda, a entrada é completa, com todos os campos de impacto, e cada campo sem efeito leva "nenhum". Mudança que não toca requisito (documentação, refatoração, teste) não ganha entrada. A entrada mais nova fica no topo.

## v1.67, 2026-12-26
Origem: defeitos de exposição de fala e de leitura do corpus achados ao escrever o manual técnico, com o pedido do Dr. Wilson de 26/12/2026.
Criados: RN-54 (saída de contagem sem fala corrida: log da CHD, empate dos n-gramas e lista de fábrica sem nome próprio, como a regra de compliance sobre texto de corpus já pedia). Alterados: RN-45 (tabela de marcador e nome feita à mão) e RN-47 (aviso de rótulo repetido sem turno retirado). Substituídos: nenhum.
Impacto:
- Fluxos: a preparação para quando a pasta do corpus tem uma tabela de marcador e nome, e avisa quando só desconfia. Antes, a tabela entrava como documento. O falante de uma letra só em `--drop-speakers` deixa de casar com palavra que começa por ela, o que muda o texto do estudo preparado com essa opção.
- Estados: nenhum.
- Telas: a tela Calibrar mostra os avisos da última preparação, que antes sumiam com o andamento, e o aviso de tabela em dúvida. O log da CHD deixa de vir marcado como arquivo com fala.
- Dados: `bigramas.csv` e `trigramas.csv` mudam a ordem entre os n-gramas de mesma frequência, com as mesmas contagens. No corte de 200, muda quais dos empatados na última frequência entram. As figuras e a interpretação breve dessas tabelas acompanham. Estudo preparado com a lista de fábrica nova deixa de ignorar "barretos" e "paulo", o que só alcança o corpus que tem essas palavras. No estudo de demonstração e no `corpus_synth`, nenhum outro número mudou.
- Testes: `tests/test_corpus.py`, `tests/test_run_extras.py`, `tests/test_run_chd.py`, `tests/test_arquivos_publicos.py`, `tests/test_run_prepare.py`, `tests/test_interface_catalogo.py` e `tests/interface_pagina/avisos_do_preparo.test.mjs`.
- IA: nenhum.

## v1.66, 2026-12-26
Origem: falhas de instalação e de registro achadas ao escrever o manual técnico, com o pedido do Dr. Wilson de 26/12/2026.
Criados: nenhum. Alterados: RNF-06 (o manifesto passa a trazer a versão do pipeline em `versao_pipeline`, que saía `null`). Substituídos: nenhum.
Impacto: nenhum

## v1.65, 2026-12-25
Origem: decisão do Dr. Wilson de 25/12/2026 de igualar a tabela do mapa temático à figura.
Criados: nenhum. Alterados: RN-36. Substituídos: nenhum.
Impacto:
- Fluxos: nenhum.
- Estados: nenhum.
- Telas: nenhum. A figura e o texto já deixavam esses temas sem quadrante.
- Dados: no `extras/mapa_tematico_comunidades.csv`, a coluna `quadrante` passa a trazer `sem quadrante` no tema em cima de uma das medianas e em todos os temas quando uma medida é igual em todos. Antes, a igualdade contava como acima. Centralidade, densidade, medianas, temas e palavras não mudam.
- Testes: `tests/test_mapa_tematico.py` e `tests/test_run_extras.py`, com um que compara a tabela com a nota da figura.
- IA: nenhum.

## v1.64, 2026-12-25
Origem: pedidos do Dr. Wilson de 24 e 25/12/2026, com a revisão de todas as figuras, a escolha das cores e a nuvem de palavras de uma cor ou nas cores das classes.
Criados: RF-07 (cores das figuras) e RN-53 (cores da nuvem do corpus). Alterados: RF-06, RN-05, RN-07, RN-09, RN-13, RN-14, RN-16, RN-17, RN-20, RN-25, RN-27, RN-32, RN-35, RN-36, RN-38, RNF-06, RNF-09. Substituídos: nenhum.
Impacto:
- Fluxos: a nuvem do corpus ganha a opção `--cores uma|classes`. A segunda precisa da CHD. A troca de cor oferece refazer a figura com as mesmas opções.
- Estados: nenhum.
- Telas: entra "Cores das figuras", e a linha com "Trocar as cores" aparece nos painéis de rodar e nos resultados. A análise da nuvem ganha a escolha das cores das palavras.
- Dados: nenhum número muda. A escolha fica em `~/.config/aqs/cores.json`, fora do estudo. Entra `extras/wordcloud_classes.png` com o manifesto dela. O mapa temático com medida igual em todos os temas troca o diagrama por barras, e o `quadrante` do CSV continua como estava. O `run_lda.py` apaga a `lda_ktuning.csv` antiga quando a rodada não usa `--ktuning`.
- Testes: `tests/test_run_extras.py`, `tests/test_interpretacao.py`, `tests/test_figuras_classes.py`, `tests/test_cores.py`, `tests/test_figuras_cores.py`, `tests/test_interface_cores.py`, `tests/interface_pagina/cores.test.mjs` e os das etapas.
- IA: nenhum.

## v1.63, 2026-12-25
Origem: decisão do Dr. Wilson de 24/12/2026 sobre os gráficos que faltavam e a qualidade das figuras para publicação.
Criados: RF-06 (figuras para publicação). Alterados: RNF-01, RN-03, RN-04, RN-07, RN-09, RN-12, RN-13, RN-14, RN-17, RN-28, RN-32, RN-33, RN-34, RN-35, RN-36, RN-38, RN-39, RN-41, RN-42. Substituídos: nenhum.
Impacto:
- Fluxos: a árvore de palavras sai por padrão com os dois lados (`--direction both`). Quem usa o TXT de um lado pede `--direction right` ou `left`.
- Estados: nenhum.
- Telas: figuras novas nas telas de classes, grupos, tópicos, palavra no contexto, árvore, associações, conceitos, keyness, PPMI, sequências, YAKE, embeddings e teste do número de classes. O relatório ganha as seções dessas análises.
- Dados: nenhum número dos arquivos que já existiam muda. Entra o `lda/lda_topicos_por_<variavel>.csv`. Todas as figuras mudam de aparência, e o título sai de dentro delas.
- Testes: `tests/test_figuras.py`, `tests/test_figuras_palavras.py`, `tests/test_figuras_classes.py` e os das etapas.
- IA: nenhum.

## v1.61, 2026-12-24
Origem: interface local do AQS, correções do servidor e da página (B8-2), e testes que passam a citar os IDs.
Criados: nenhum. Alterados: RF-01 (exemplo, estudos recentes e Ambiente), RF-02 (lista que não abre), RF-03 (cancelar devolve o resultado, tarefa de outra sessão e registro sem fala), RF-04 (nome das classes no relatório), RN-49 (listas da rodada congelada), RN-51 (análise não terminada e arquivo danificado). Substituídos: nenhum.
Impacto: nenhum. A verificação de RF-01 a RF-04, RN-48 a RN-51 e RNF-09 passa de `manual` a `teste`. O duplo clique no `AQS.command` pelo Finder segue sem conferência.

## v1.60, 2026-12-24
Origem: interpretação breve dos resultados, etapa B8-4 do Bloco 8.
Criados: RF-05 (interpretação breve), RN-52 (o que ela pode dizer). Alterados: RN-26 (`chd/divisoes.csv` e `chd/estabilidade_pares.csv`), RN-44 (interpretação no caderno). Substituídos: nenhum.
Impacto: nenhum. As três tabelas novas (com a `extras/heatmap_forms_classes.csv`) saem do que a rodada já calculava, e nenhum arquivo que já existia muda de número.

## v1.59, 2026-12-24
Origem: identidade da etapa, B8-1f, revisão do Bloco 8.
Criados: nenhum. Alterados: RNF-02 (impressão igual em outra pasta), RNF-06 (impressão da preparação no lugar da data, etapa e preparação interrompidas), RNF-08 (preparação interrompida, CHD ou LDA sem fim, `--by` e `--nomes-classes`), RN-05, RN-15 e RN-37 (corte de nome em 120 bytes), RN-09 (`--by` com variável que não existe), RN-27 (o corpus colorido para com a CHD de outra preparação), RN-30 (quebra de linha no `metadata.csv`), RN-41 (comparação dos embeddings com a CHD que não é atual). Substituídos: nenhum.
Impacto:
- Fluxos: preparar de novo sem mudar nada não obriga a refazer as análises. Mudar o texto obriga, mesmo quando as contagens ficam iguais.
- Estados: a etapa e a preparação interrompidas passam a ser reconhecidas.
- Telas: mensagens novas no console e na interface.
- Dados: nenhum número muda. O valor de variável com quebra de linha ganha um espaço, e o arquivo de nome longo muda de nome.
- Testes: `tests/test_identidade_da_etapa.py`, `tests/test_nome_de_arquivo.py`, `tests/test_run_prepare.py` e `tests/test_situacao_etapas.py`.
- IA: nenhum.
- Requisitos vizinhos: RN-10 fica como está. RN-47 (aviso de etapas de outra preparação) usa a mesma regra.

## v1.58, 2026-12-24
Origem: interface local do AQS, etapa B8-2 do Bloco 8.
Criados: RF-01 (abrir a interface), RF-02 (estudo, documentos, variáveis, listas e preparação), RF-03 (rodar, acompanhar e cancelar), RF-04 (testar classes, ler, buscar, comparar e relatar), RN-48 (pastas do estudo e da rodada), RN-49 (rodada congelada), RN-50 (rodada do terminal só para leitura), RN-51 (situação das análises), RNF-09 (escuta só em 127.0.0.1). Alterados: nenhum. Substituídos: nenhum.
Impacto: nenhum. A interface chama os mesmos scripts, e nenhum número muda. A verificação desses requisitos está como `manual` porque os testes `tests/test_interface_*.py` ainda não citam os IDs.

## v1.57, 2026-12-24
Origem: revisão do Bloco 8, frente E (execução, relatório, diagnóstico e explorador). Nenhum CSV de resultado muda. O `report.html` muda no que mostra.
Criados: nenhum. Alterados: RNF-05 (saída na pasta do corpus e `metadata*` que não é o `metadata.csv`), RNF-06 (regra da etapa atual, avisos da etapa e `manifesto.json` antes do relatório), RNF-08 (caminhos errados, JSON ilegível e Ctrl+C), RN-05 (10 linhas por modalidade no relatório e nome da variável pelo `nomes_de_arquivo`), RN-15 (nome do log do KWIC), RN-26 (15 linhas por classe no relatório), RN-43 (painel de outra preparação fora do explorador). Substituídos: nenhum.
Impacto: nenhum

## v1.56, 2026-12-24
Origem: revisão do Bloco 8, frente D (KWIC, sentimento, emoções e complementares).
Criados: nenhum. Alterados: RN-12 (contagem pelo texto, nomes reservados e arquivos de rodada anterior), RN-14 (expressão no `--lexicon` e arquivos de rodada anterior), RN-15 e RN-37 (frase, consulta vazia ou não achada, nome longo e `--sem-trechos`), RN-17, RN-31, RN-33, RN-38 (CHD de outra preparação para a entrada), RN-28 (aviso de troca do CSV), RN-35 (LDA de outra preparação, `--k 1` recusado e formas "nan" e "null", estas da frente C), RN-39 (avisos nos lados `right` e `left`), RNF-02 (avisos sobre a pasta antes da rodada), RNF-08 (erros novos). Substituídos: nenhum.
Impacto:
- Fluxos: refazer a preparação obriga a refazer a CHD e a LDA antes dos complementares que partem delas. O `run_all.py` passa a rodar o KWIC com `--sem-trechos`.
- Estados: nenhum.
- Telas: avisos novos no console. O log do KWIC no `run_all.py` deixa de trazer trechos.
- Dados: mudam as emoções do corpus que tem uma variável chamada `texto`, o KWIC da consulta de várias palavras que não é expressão (antes, zero ocorrência) e o sentimento do estudo com expressão escrita com espaço no `--lexicon`. As formas "nan" e "null" passam a contar nos tópicos da LDA. O `corpus_synth` não muda.
- Testes: `tests/test_kwic.py`, `tests/test_run_kwic.py`, `tests/test_run_sentiment.py`, `tests/test_run_emotions.py`, `tests/test_run_extras.py` e `tests/test_run_lda.py`.
- IA: nenhum.
- Requisitos vizinhos: RN-10, de compliance, fica como está. O texto dela pode passar a citar o `turnos_retirados.csv` e o que os logs trazem, e essa mudança espera a aprovação do Dr. Wilson. Até lá, a regra dos arquivos está no RN-47, no RN-15 e no `docs/RUNBOOK.md`. RN-27 (o corpus colorido segue só com aviso).

## v1.55, 2026-12-24
Origem: revisão do Bloco 8, frente C (similitude, distância de Labbé e LDA).
Criados: nenhum. Alterados: RN-07 (comparação com o R só da mesma rodada, rede sem ligação e cores), RN-09 (forma com o nome da variável, variáveis aceitas, UCE sem valor e arquivos de rodada anterior), RN-16 (mínimo de 2 e avisos da LDA), RNF-06 (avisos da etapa no manifesto), RNF-08 (pasta preparada na similitude e no Labbé). Substituídos: nenhum.
Impacto:
- Fluxos: a similitude, a LDA e o Labbé apagam as saídas de comparação ou de rodada anterior antes de gravar.
- Estados: nenhum.
- Telas: avisos novos no console. O título das figuras do Labbé traz a variável.
- Dados: a distância de Labbé muda no estudo em que o nome da variável de grupo está entre as formas (no máximo 0,0055 nos corpora inventados da revisão, sem mudar a ordem dos pares) e no que tem valor só com espaço na variável. O `corpus_synth` não muda.
- Testes: `tests/test_run_simi.py`, `tests/test_run_labbe.py` e `tests/test_run_lda.py`.
- IA: nenhum.
- Requisitos vizinhos: RN-05 (a regra da UCE sem valor é a mesma).

## v1.54, 2026-12-24
Origem: revisão do Bloco 8, frente B (CHD, AFC, especificidades e saturação).
Criados: nenhum. Alterados: RN-03 (arquivos de rodada anterior, comparação com o R e estabilidade), RN-04 (CHD da mesma preparação, tabela sem eixo e desenho do plano), RN-05 (nome de arquivo por variável e limpeza da pasta), RN-13 (passo sem classes e saturação combinada), RNF-06 (avisos no manifesto), RNF-08 (erros novos). Substituídos: nenhum.
Impacto:
- Fluxos: a AFC para quando a CHD da pasta é de outra preparação. A CHD e a AFC apagam as saídas da rodada anterior antes de calcular.
- Estados: nenhum.
- Telas: avisos novos no console. O plano da AFC traz o nome ao lado da estrela, no máximo 30 formas e a mesma cor por classe.
- Dados: a saturação deixa de contar como estável o passo em que a CHD não divide o corpus. A estabilidade da CHD muda com `--no-relocate` e deixa de existir com 12 UCEs ou menos. O resto dos números não muda, nem os do `corpus_synth`.
- Testes: `tests/test_run_chd.py`, `tests/test_run_afc_spec.py` e `tests/test_run_saturation.py`.
- IA: nenhum.
- Requisitos vizinhos: RN-27 (a ordem das cores é a do corpus colorido, que não muda).

## v1.53, 2026-12-24
Origem: revisão do Bloco 8, frente A (leitura do corpus). O RN-46 e as versões v1.51 e v1.52 do catálogo estão reservados à branch de anonimização, ainda não publicada.
Criados: RN-47 (relato da importação, filtro de turnos, separador do CSV e casamento do `metadata.csv`). Alterados: RN-30 (bloco `limpeza`), RN-45 (pasta usada sem a opção e chave na pasta do corpus), RNF-07 (`text_columns_detected`), RNF-08 (erros novos). Substituídos: nenhum.
Impacto:
- Fluxos: a preparação confere a pasta de saída antes de gravar e avisa das análises de outra preparação.
- Estados: nenhum.
- Telas: o console da preparação ganha a linha dos turnos retirados e os avisos do que ficou de fora.
- Dados: o texto analisado muda no corpus com rótulo de falante sozinho na linha, com rótulo só de nomes depois da fala do moderador ou com frase que começa por um falante da lista. Muda também na planilha `.csv` cujo separador era adivinhado errado, na lista de sinônimos com comentário, no `metadata.csv` com o nome do arquivo em outra caixa ou sem extensão e no `--anon-prefix` com maiúscula. A pasta de saída ganha o `turnos_retirados.csv`, com texto do corpus.
- Testes: `tests/test_readers.py`, `tests/test_corpus.py`, `tests/test_run_prepare.py`, `tests/test_preprocess.py` e `tests/test_doctor.py`.
- IA: nenhum.
- Requisitos vizinhos: RN-10 (ver a pendência na entrada v1.56).

## v1.50, 2026-12-18
Origem: decisão do Dr. Wilson de 18/12/2026 (lote 2, "Aceito as recomendacoes do lote 2"): manter o cálculo do mapa temático e corrigir o texto sobre a origem das medidas, depois da leitura das páginas 163 e 164 de Callon, Courtial e Laville (1991). Brief v1.0.2 de documentação, PR B.
Criados: nenhum. Alterados: RN-36 (o texto separa o diagrama e a ideia das medidas, de Callon, Courtial e Laville 1991, das fórmulas e dos fatores, do 1.20.1, diz que os fatores constantes não mudam o quadrante, mas a soma e o divisor podem mudá-lo, e cita o `thematicMap` do bibliometrix só para o que o 1.20.1 atribui a ele). Substituídos: nenhum.
Impacto: nenhum

## v1.49, 2026-12-18
Origem: pendência da v1.0.1, item 7 (para depois): o `report.html` lia o `afc_spec_comparison.json` e não mostrava a contagem `uces_sem_valor`. Brief v1.0.2, item 12, versão conservadora. Nenhum resultado de análise muda, e sem UCE sem valor, ou com o JSON anterior à chave, o `report.html` não muda. O `report.py` não lê o `saturation_summary.json`, e a contagem da saturação (RN-13) segue fora do relatório.
Criados: nenhum. Alterados: RN-05 (com contagem acima de zero, a seção 3 do `report.html` traz um aviso por variável, antes das especificidades, com o número e o nome da variável, sem valor). Substituídos: nenhum.
Impacto: nenhum

## v1.48, 2026-12-18
Origem: pendência do `relatorios/v1.0.1.md`, item 7 (para depois): a variável pulada na Parte 3 não gravava os arquivos dela, mas deixava na pasta os de uma rodada anterior. Brief v1.0.2, item 11, com o padrão de apagar o arquivo de rodada anterior já usado no pacote (relatório do Bloco 5, B5-5 item 31 e B5-8 item 46), mantido pelo Dr. Wilson em 18/12/2026.
Criados: nenhum. Alterados: RN-05 (a variável pulada nas especificidades perde os arquivos de rodada anterior, com `>>> AVISO`), RN-04 (o mesmo na AFC por variável, e a linha passa a citar o pulo por menos de 3 modalidades, que o código já fazia) e RNF-08 (o arquivo antigo que não pode ser apagado entra na lista). Substituídos: nenhum. Revisão 1 do item 11: regra do conjunto protegido decidida pelo orquestrador.
Impacto:
- Fluxos: depois de cada análise por variável, o `run_afc_spec.py` apaga, das variáveis puladas, os nomes exatos que gravaria para elas (`spec_output_names` e `afc_var_output_names`), menos os que também são saída de uma variável do `chd_classes.csv` que não foi pulada, dentro ou fora do `--variables`. O nome de duas variáveis puladas sai uma vez, contado na variável em que é a saída principal. O arquivo que não sai para a etapa com `AfcError` (novo em `labiialex_pipeline/errors.py`), `ERRO:` e código 2, antes de gravar o json e o manifesto. O método da AFC e das especificidades não muda. O `run_all.py` chama a etapa como antes.
- Estados: nenhum.
- Telas: quando algum arquivo sai, o console ganha uma linha `>>> AVISO` por variável e por análise, com o número de arquivos e o nome da variável, sem valor de variável. Sem arquivo antigo, o console não muda.
- Dados: só a pasta `afc_spec/` muda, e só quando há arquivo de rodada anterior de variável pulada. Os CSV, as figuras e o `afc_spec_comparison.json` ficam com os mesmos bytes. Numa rodada única, no `corpus_synth` e no corpus do estudo, as saídas são iguais às da base por SHA-256 (ver relatório do item 11).
- Testes: `tests/test_run_afc_spec.py` cobre pelo `main()` duas rodadas na mesma pasta com a variável depois toda ausente, com uma modalidade só e com duas (só a AFC sai), o aviso por análise sem modalidade, a rodada única sem aviso, `tema` e `tema_2` sem se apagar, o `specificities_tema_r.csv` da variável `tema_r` mantido com `tema_r` rodando e com `--variables tema`, `tema` e `tema_r` puladas juntas sem sobra e com o aviso pela dona, o arquivo que não sai com código 2 e os nomes conhecidos iguais aos gravados.
- IA: nenhum.
- Requisitos vizinhos: RN-10 (o aviso não traz valor de variável). Pendente: a colisão de `specificities_<var>_r.csv` com a saída de `<var>_r` numa rodada única, anterior a este item, fica descrita no README sem correção. Ficam também sem correção, fora do escopo deste item: os `afc_*` antigos quando a AFC das classes é pulada, o `_r.csv` ou o `_inertia_r.csv` de rodada anterior lido quando o R falha numa variável que roda, o PNG antigo quando a AFC tem menos de 2 eixos e os arquivos da variável que sai do `--variables`.

## v1.47, 2026-12-18
Origem: pendência do `relatorios/v1.0.1.md`, item 7 (para depois): na saturação, a UCE sem valor na variável de grupo não seguia a regra da AFC. Decisão do Dr. Wilson de 17/12/2026 para a AFC (RN-05, "Concordo com as 2 decisoes"), estendida à saturação pelo brief v1.0.2, item 10.
Criados: nenhum. Alterados: RN-13 (a UCE sem valor na variável de grupo sai da curva pela regra e pela função do RN-05, com `>>> AVISO` e `uces_sem_valor` no JSON, zero incluído) e RN-05 (a regra passa a morar em `labiialex_pipeline/variaveis.py`, sem mudar o comportamento da AFC). Substituídos: nenhum.
Impacto:
- Fluxos: o `uces_com_valor` e o `contar_uces_sem_valor` saem do `run_afc_spec.py` para o módulo novo `labiialex_pipeline/variaveis.py`, que a AFC e a saturação importam. Nenhum `run_*.py` importa outro. As saídas da AFC no `corpus_synth` ficam com os mesmos bytes. O `run_saturation.py` separa as UCEs sem valor com essa função. A variável vazia em todas as UCEs, que parava com `AttributeError` e código 1 no pandas 3, para com `ERRO:` e código 2, com a mensagem da variável sem rótulo válido, que já existia. O parêntese da mensagem passa de "todas as UCEs têm o rótulo vazio, nan ou ?" a "todas as UCEs estão sem valor ou com o rótulo ?". O `run_all.py` não chama a saturação e não muda.
- Estados: nenhum.
- Telas: com UCE sem valor, o console ganha uma linha `>>> AVISO` com a contagem, o total de UCEs e o nome da variável, sem valor. A linha dos grupos segue com "(n sem grupo, ignoradas)", que soma as UCEs sem valor e as de fora do `uce_meta.csv`. Sem UCE sem valor, o console não muda.
- Dados: mudança de comportamento da saturação, consequência da regra decidida pelo Dr. Wilson em 17/12/2026 (só os NA padrão do pandas contam como sem valor): qualquer grafia de "none" ou "nan" que não está na lista de NA do pandas (por exemplo "none", "NONE", "Nan", "NAN" e "nOnE") saía da curva, porque a `main` comparava o rótulo em minúsculas com "none" e "nan", e passa a ser grupo, como na AFC, em que é modalidade. O rótulo só com espaço deixa de virar grupo da curva. O "NA", o "null", o "None", o "nan" e o vazio já saíam da curva e seguem fora. O `saturation_summary.json` ganha a chave `uces_sem_valor` em toda rodada, zero incluído, como o `afc_spec_comparison.json`. No `corpus_synth` sem UCE sem valor, o JSON muda só por essa chave (com `--variavel tema`, SHA-256 `5c257f2d` passa a `4d5f546b`), e a tabela, a figura e o console ficam com os mesmos bytes. No corpus do estudo, nenhuma UCE fica sem valor, e só o JSON muda, pela mesma chave (ver relatório do item 10).
- Testes: `tests/test_variaveis.py` cobre a regra no módulo (vazio, só espaço, NaN, NA do pandas lidos do CSV, texto fora da lista mantido, coluna toda vazia e contagem por variável). `tests/test_run_saturation.py` cobre pelo `main()` o vazio, o só espaço e os NA do pandas fora da curva, o aviso com a contagem e sem valor, a contagem no JSON com e sem UCE sem valor, os rótulos que o pandas não lê como NA mantidos, o valor com espaço em volta mantido, a UCE fora do `uce_meta.csv` e o `?` do `uce_meta.csv` sem o aviso, a volta ao `uci_id` sem UCE sem valor e a variável sem nenhum valor parada com código 2. Os testes da AFC não mudam.
- IA: nenhum.
- Requisitos vizinhos: RN-05 (a regra é a da AFC, só muda de arquivo). RN-10 (o aviso não traz valor de variável).

## v1.46, 2026-12-18
Origem: pendência do `relatorios/v1.0.1.md`, item 5 (fora do escopo): variável do `metadata.csv` com o nome de uma coluna do quadro do sentimento era sobrescrita em silêncio. Brief v1.0.2, item 9, e revisão 1 do item 9. Versão conservadora, marcada para revisão do Dr. Wilson.
Criados: nenhum. Alterados: RN-14 (a variável com o nome de uma coluna do quadro do nível para a etapa com `ERRO:` e código 2, antes de gravar) e RNF-08 (o erro entra na lista). Substituídos: nenhum.
Impacto:
- Fluxos: o `run_sentiment.py` confere os nomes das variáveis logo depois de reler o corpus e para com código 2 quando um deles é coluna do quadro do nível (`doc_id`, `score`, `n_pos`, `n_neg` e `rotulo` nos dois níveis, `uci_id` no nível `uce`). Antes, a etapa terminava com código 0. O `run_all.py` não chama o sentimento e não muda.
- Estados: nenhum.
- Telas: no conflito, o console traz só a linha `ERRO:` no stderr, com o nível e os nomes das colunas, sem valor, no lugar do `>>> AVISO` de coluna calculada e das demais linhas da etapa. A variável `uci_id` no nível `uci`, que não colide, segue com o aviso de antes.
- Dados: no conflito, nenhum arquivo é gravado em `sentiment/`, nem o manifesto. Antes, o `sentiment_<nivel>.csv` saía com o valor calculado no lugar de `score`, `n_pos`, `n_neg` ou `rotulo` do usuário, e com o `doc_id` do usuário (ou o `uci_id`, no nível `uce`) no lugar do identificador. Sem conflito, as saídas do sentimento no `corpus_synth` ficam com os mesmos bytes. O cabeçalho do `metadata.csv` do corpus do estudo não tem nome em conflito.
- Testes: `tests/test_run_sentiment.py` cobre cada coluna do quadro em cada nível, duas variáveis em conflito na ordem do corpus, o cabeçalho com espaços nas pontas, a caixa diferente (`Score`), a `uci_id` no nível `uci` com o aviso e a colisão num corpus em planilha.
- IA: nenhum.
- Requisitos vizinhos: RN-10 (a mensagem não traz valor de variável).

## v1.45, 2026-12-18
Origem: decisão A4 do Dr. Wilson de 18/12/2026 (variável com um documento por valor fica sem gráfico e sem CSV, com aviso), estendida ao terminal do sentimento. Pendência do `relatorios/v1.0.1.md`, item 5. Brief v1.0.2, item 8, e revisão 1 do item 8.
Criados: nenhum. Alterados: RN-14 (o score médio por variável no terminal segue a classificação dos gráficos: o identificador ganha `>>> AVISO` sem valor no lugar das médias, e a `source` do import, a coluna calculada e a variável de valor único ficam sem médias; a A4 deixa de constar como decisão a revisar). Substituídos: nenhum.
Impacto: nenhum
Aprovado por Wilson em 2026-12-18 (decisão A4, registrada no brief v1.0.2, item 8).

## v1.44, 2026-12-17
Origem: pedido do Dr. Wilson de 17/12/2026, depois da v1.0.0: pseudonimização dos nomes de arquivo do corpus. Brief extra de pseudonimização, decisões 1 a 4 e adendo do orquestrador.
Criados: RN-45 (`--pseudonimizar` e `--chave`, código no lugar do nome de arquivo). Alterados: RN-10 (no corpus real, os nomes de arquivo saem pela `--pseudonimizar`), RNF-08 (erros da `--chave`), RNF-07 (aviso e parada com códigos na rodada pseudonimizada), RN-44 (a célula de parâmetros do caderno ganha a opção e confere a chave). Substituídos: nenhum.
Impacto: nenhum. A opção vem desligada, e sem ela as saídas do `corpus_synth` ficam iguais às da base `2db4ac3` (manifestos inclusive, fora `data` e `commit`). Com ela, os números das análises não mudam, só os rótulos dos documentos. O `errors.py` ganha o `PseudonimizacaoError`, o `readers.py` ganha o `read_spreadsheet_with_ids`, e o diagrama de arquitetura ganha o `pseudonimos.py`. O RN-10, de compliance, passa a citar a opção.
Aprovado por Wilson em 2026-12-17 (resposta "Sim, alterar a RN-10" na sessão local_386b5d0c, à pergunta "Aprova alterar a RN-10 (LGPD) para citar a opção --pseudonimizar?")

## v1.43, 2026-12-17
Origem: decisão do Dr. Wilson de 17/12/2026 ("Concordo com as 2 decisoes") sobre a versão conservadora da v1.42: (1) a UCE sem valor fica fora das especificidades e da AFC da variável, sem modalidade "sem valor". (2) O texto que o pandas lê como NA conta como sem valor, sem mudar a leitura do `run_chd.py`. Brief v1.0.1, item 6.
Criados: nenhum. Alterados: RN-05 (a marca de versão conservadora dá lugar à decisão). Substituídos: nenhum.
Impacto: nenhum.

## v1.42, 2026-12-17
Origem: pedido do Dr. Wilson de 17/12/2026 ("entra"), sobre o achado da pseudonimização (`_estado/relatorios/extra_pseudonimizacao.md`): a AFC e as especificidades paravam com `TypeError` no pandas 3 quando uma variável faltava em parte das UCEs. Brief v1.0.1, item 7. Versão conservadora, marcada para revisão do Dr. Wilson.
Criados: nenhum. Alterados: RN-04 (AFC por variável só com as UCEs com valor) e RN-05 (regra da UCE sem valor nas especificidades e na AFC por variável, com os NA padrão do pandas, contagem no json e no console, variável sem nenhum valor ou com uma modalidade só pulada com motivo). Substituídos: nenhum.
Impacto:
- Fluxos: o `run_afc_spec.py` separa, em cada variável, as UCEs com valor antes de montar a tabela forma x modalidade das especificidades e da AFC por variável. A CHD, a AFC das classes e o `run_all.py` não mudam. A etapa que parava com `TypeError` (código 1 no `run_all`) passa a terminar com código 0.
- Estados: nenhum.
- Telas: o console da etapa (e o `logs/afc_especificidades.log` do `run_all`) ganha uma linha `>>> AVISO` por variável com UCE sem valor, com a contagem e sem valor de variável, uma linha `>>> Especificidades puladas em <var>: <motivo>.` quando nenhuma UCE tem valor ou quando sobra uma modalidade só, e a linha `>>> AFC por variável pulada em <var>: <motivo>.` passa a terminar no motivo, sem "A variável fica só nas especificidades.", quando as especificidades da variável também foram puladas. Sem UCE sem valor e sem variável de uma modalidade, o console não muda.
- Dados: o `afc_spec_comparison.json` ganha a chave `uces_sem_valor`, com a contagem por variável, zero incluído, e as chaves `specificities` e `afc_por_variavel` ganham `pulada` e `motivo` para a variável sem nenhuma UCE com valor. A `specificities` também registra `pulada` e `motivo` para a variável com uma modalidade só, que antes era pulada sem registro. Os textos que o pandas lê como NA ("NA", "N/A", "null", "None", "nan" e os demais) contam como sem valor, porque o `run_chd.py` já os grava vazios no `chd_classes.csv`: uma modalidade "NA" de "não se aplica" no `metadata.csv` fica fora da variável. Sem UCE sem valor, os demais arquivos de `afc_spec/` ficam com os mesmos bytes. No `corpus_synth` com o `tema` retirado do `metadata.csv` em 3 dos 12 documentos (opções dos portões), 18 das 71 UCEs ficam fora do `tema`, as especificidades do `tema` batem com o `textometry` (correlação 1,0 e sinal 1,0 em 79 pares) e a AFC do `tema` bate com o `ca` (0,0 pp). Na main `d89c3b6`, o mesmo corpus parava com `TypeError`. No pandas 2, a UCE sem valor formava a modalidade "nan", e quem analisou assim verá a modalidade sumir e os escores das outras mudarem.
- Testes: `tests/test_run_afc_spec.py` reproduz o `TypeError` pelo `main()` e cobre o vazio, o só espaço e o NaN como ausentes, o valor com espaço em volta mantido, a tabela das especificidades e a da AFC por variável só com as UCEs com valor, a contagem no json (com e sem UCE sem valor), o aviso no console, a variável sem nenhum valor pulada com motivo, com as linhas de console e sem chamar o R, os NA padrão do pandas lidos do CSV como o `main()` faz, a variável com uma modalidade só depois da exclusão, a forma presente só em UCE sem valor (linha zerada nas especificidades e fora da AFC) e, com R, ca e textometry, o cruzamento Python x R com UCE sem valor (pulado sem R, como o `tests/test_r_reference.py`).
- IA: nenhum.
- Requisitos vizinhos: RN-10 (o aviso não traz valor de variável). RN-14 (o sentimento já trata o documento sem valor como "(sem valor)", regra própria que não muda). RN-33 (o keyness já deixa a UCE de valor vazio fora das duas partes, sem mudança).

## v1.41, 2026-12-17
Origem: decisão do Dr. Wilson de 17/12/2026, depois da v1.0.0 ("Sim, na v1.0.1"): o `run_sentiment.py` passa a desenhar a proporção do sentimento. Brief v1.0.1, item 5.
Criados: nenhum. Alterados: RN-14 (saídas novas do sentimento). Substituídos: nenhum.
Impacto:
- Fluxos: o `run_sentiment.py` grava, depois do `sentiment_<nivel>.csv`, os gráficos e os CSV de apoio. O `run_all.py` não chama o `run_sentiment.py`, e as saídas dele não mudam. O caderno só roda o sentimento com `RODAR_SENTIMENTO = True`.
- Estados: nenhum.
- Telas: o console do sentimento ganha uma linha por arquivo novo e um `>>> AVISO`, sem valor de variável, quando não sobra variável para os gráficos, quando uma variável tem um valor só ou quando cada valor dela tem um documento só.
- Dados: arquivos novos em `sentiment/`, por nível rodado: `sentiment_<nivel>_geral.csv` e `.png`, e `sentiment_<nivel>_por_<trecho>.csv` e `.png` para cada variável com mais de um valor e que não é identificador. O trecho é o nome da variável seguro para arquivo, e o CSV guarda o nome original. No `corpus_synth` (variável `tema`), são 4 arquivos novos por nível. O `sentiment_<nivel>.csv` fica com os mesmos bytes (SHA-256 conferido nos níveis `uci` e `uce` do `corpus_synth`). Nenhum texto do corpus vai para os arquivos novos.
- Testes: `tests/test_run_sentiment.py` cobre a dimensão dos PNG, as contagens e as proporções dos CSV de apoio contra o `sentiment_<nivel>.csv` nos dois níveis, a soma 1 por valor, a ordem dos valores com "(sem valor)" no fim, a classe ausente com zero, o formato dos CSV (`;`, UTF-8 e LF), a ressalva no título, o corpus sem `metadata.csv`, a variável de um valor só, o nome de variável com barra, espaço, acento e caractere proibido no Windows, a colisão de trechos, inclusive só por caixa, a variável com nome de coluna do CSV de apoio (com o conteúdo do CSV), a variável com nome de coluna calculada, a variável identificador, o metadata parcial, o valor em NFC e NFD, o n no rótulo e o SHA-256 do `sentiment_<nivel>.csv` igual ao da base `9941afc`.
- IA: nenhum.
- Requisitos vizinhos: RN-10 (os arquivos novos ficam na pasta de saída). RN-12 (as emoções seguem com os gráficos delas, sem mudança).

## v1.40, 2026-12-17
Origem: decisão do Dr. Wilson de 17/12/2026, depois da v1.0.0 (`_estado/ESTADO.md`, itens 2 e 5): o limiar do RIA-01 deixa de ser pendente e passa a "não se aplica", porque o agrupamento é exploratório, sem decisão sobre participante, e a validação é a leitura do pesquisador e a comparação com a CHD. Brief v1.0.1, item 4.
Criados: nenhum. Alterados: RIA-01 (limiar). Substituídos: nenhum.
Impacto: nenhum.

## v1.39, 2026-12-17
Origem: conferência do Labbé com o método publicado, 15/12/2026 (Labbé e Labbé 2003, https://doi.org/10.4000/corpus.31, e `make_lexitable` do `corpus.py` do IRaMuTeQ 0.8a7). Proposta como v1.20 em 15/12/2026 e renumerada para v1.39 no merge com a main, depois da v1.38. Integração decidida pelo Dr. Wilson em 17/12/2026, depois da v1.0.0 (`_estado/ESTADO.md`, item 5). Brief v1.0.1, item 2.
Criados: nenhum. Alterados: RN-09. Substituídos: nenhum.
Diferença que fica: a unidade de contagem passa a ser a do IRaMuTeQ, mas a seleção de formas difere. O IRaMuTeQ usa por padrão formas ativas e suplementares e `mineff` 10 no diálogo do Labbé (`dialog.py:1752-1754` e `:1769`) e descarta a linha com soma menor que `mineff` (`corpus.py:408-424`). O pipeline usa só formas ativas e o `min_freq` da preparação.
Impacto:
- Fluxos: o `run_prepare.py` grava também o `dtm_contagens.csv`. O `run_labbe.py` soma esse arquivo por grupo no lugar do `dtm.csv` e volta ao `dtm.csv` com aviso quando ele falta ou não tem as formas e as UCEs do `dtm.csv`. O tamanho de cada grupo, para o aviso de condições de uso, é a soma do `n_tokens` do `uce_meta.csv` nas UCEs do grupo (palavras do texto), ou o total da tabela, como aproximação, sem essa coluna. O `run_all.py` não muda.
- Estados: nenhum.
- Telas: o console do `run_labbe.py` (e o `logs/labbe.log` do `run_all`) ganha `>>> AVISO` quando o menor grupo não passa de 1.000 palavras ou a razão entre o maior e o menor passa de 10, com a grandeza usada e os tamanhos, e outro `>>> AVISO` quando a pasta preparada não tem o `dtm_contagens.csv` ou ele não corresponde ao `dtm.csv`. O aviso de tamanho só diz que as distâncias foram calculadas depois do cálculo, e com a falha de código 3 sai sem essa frase. O Resumo da preparação (e o `logs/preparacao.log`) ganha a linha do `dtm_contagens` no `outputs`. O `report.html` muda só nas duas figuras do Labbé.
- Dados: arquivo novo `dtm_contagens.csv` na raiz da saída da preparação, com as UCEs, as formas e o formato do `dtm.csv`, fora do Git. O `prepared.json` ganha a chave `dtm_contagens` no `outputs`. O `dtm.csv`, o `forms.csv`, o `uce_meta.csv`, o `uce_texts.csv`, o `corpus_iramuteq.txt`, o `prepared_diagnostics.json`, o `auditoria_preparo.json` e os manifestos da preparação ficam com os mesmos bytes, fora a data. O `labbe/manifesto_labbe.json` ganha os parâmetros `matriz` (`dtm_contagens.csv` ou `dtm.csv`) e `matriz_motivo` (`sem_dtm_contagens`, `dtm_contagens_fora_de_sincronia` ou nulo). As duas matrizes são gravadas linha a linha da esparsa, sem montar a matriz densa. A pasta `labbe/` muda: a `_labbe_table.csv` passa a contar ocorrências, e a `labbe_distance.csv`, o heatmap e o dendrograma mudam com ela. No `corpus_synth` com `--uce-size 40 --min-freq 3` e a variável `tema`, os totais por grupo passam de 396, 395 e 374 para 628, 632 e 619, e as distâncias de 0,6056, 0,5894 e 0,5905 para 0,7046, 0,6920 e 0,6785 (alimentacao x familia, alimentacao x sintomas, familia x sintomas). No `run_all` do `corpus_synth` com o `config_med/stopwords.txt`, de 0,6971, 0,7136 e 0,6967 para 0,7871, 0,7976 e 0,7805. A distância de quem analisou com a versão anterior muda ao refazer a preparação e o Labbé.
- Testes: `tests/test_matrix.py` cobre as contagens (iguais às ocorrências, soma igual à frequência global, mesmas UCEs e formas da binária, binária inalterada, igual ao `build_count_matrix` por UCE, formato do `dtm_contagens.csv`). `tests/test_run_prepare.py` cobre o arquivo gravado e a soma das colunas contra o `forms.csv`, e os testes congelados da base aceitam só o arquivo novo, a chave no `outputs` e a linha dela no Resumo. `tests/test_matrix.py` cobre também a gravação sem densificar, com os mesmos bytes. `tests/test_run_labbe.py` cobre a soma de ocorrências, a volta ao `dtm.csv` com aviso sem o `dtm_contagens.csv` e com ele fora de sincronia (formas e UCEs), o registro da matriz e do motivo no manifesto, o tamanho pelo `n_tokens` de todas as UCEs do grupo, a aproximação pela tabela sem essa coluna, os limites (1.000 avisa, 1.001 não, razão 10 não avisa, acima de 10 avisa) e o aviso sem a frase do cálculo na falha de código 3. `tests/test_labbe.py` e o fixture `tests/fixtures/labbe` não mudam.
- IA: nenhum.
- Requisitos vizinhos: RN-03 e os demais consumidores do `dtm.csv` (CHD, AFC, similitude, saturação, extras) não mudam, porque a binária fica com os mesmos bytes. RN-10 (o arquivo novo fica na pasta de saída, fora do Git). RNF-01 (sem sorteio, os bytes se repetem entre rodadas). RN-30 (a auditoria da preparação não muda).
Diagramas refeitos: arquitetura (`run_labbe.py` com RN-09).

## v1.38, 2026-12-17
Origem: decisão do Dr. Wilson de 17/12/2026, depois da v1.0.0 (`_estado/ESTADO.md`, item 5): integrar o desempate do `--top` da similitude, proposta pendente do B3-2. Brief v1.0.1, item 1.
Criados: nenhum. Alterados: RN-19 (o `--top` ordena por frequência decrescente e, no empate, pela forma em NFC por ponto de código, com a coluna anterior para a forma repetida). Substituídos: nenhum.
Impacto:
- Fluxos: nenhum. O `run_simi.py` passa as formas ao `top_form_indices`, e a ordem das etapas não muda.
- Estados: nenhum.
- Telas: nenhum. O console da similitude mostra o mesmo número de formas do `--top`.
- Dados: as formas do `--top` mudam quando há empate de frequência na fronteira do corte, e com elas toda a pasta `simi/`: os CSV, o PNG, o GEXF, o Pajek, o GraphML, as centralidades, a sensibilidade, a rede da palavra e o `simi_comparison.json`. Fora do empate as formas não mudam. No `corpus_synth` preparado com `config_med/stopwords.txt`, com `--top 80`, nada muda, porque as 39 formas cabem no corte. No corpus do estudo com o `--top` padrão 60, nada muda sem `config_med`. Com `config_med/stopwords.txt` e `config_med/synonyms.csv`, 1 das 60 formas troca no corte, 55 das 59 arestas da árvore ficam, as comunidades passam de 8 para 9 e o peso total (662) não muda (efeito medido sobre a árvore da v1.37).
- Testes: `tests/test_similitude.py` fixa a regra no `top_form_indices`: empate na fronteira com formas fora da ordem das colunas, forma acentuada contra forma sem acento e contra `zinco` (ponto de código, sem locale), forma em NFD comparada em NFC, mesma forma em NFC em duas colunas, 300 formas empatadas, corte sem empate igual ao de antes, `top` maior que o número de formas e formas de tamanho diferente das frequências. Os casos `ﬁbra` contra `fibra` (NFC e não NFKC) e a mesma forma com a NFD na coluna posterior fixam a normalização, e dois testes conferem que o `--top` e o mapa de calor usam a mesma forma de normalização e escolhem as mesmas formas no empate. `tests/test_run_simi.py` cobre pelo `main()` um empate em que a ordem das colunas e a ordem das formas dão respostas diferentes.
- IA: nenhum.
- Requisitos vizinhos: RN-20 (a forma da rede de uma palavra precisa estar entre as formas do `--top`, que podem mudar no empate). RN-06 e RN-07 (a árvore e as comunidades seguem as formas escolhidas, sem mudança de regra). RN-17 (o mapa de calor usa a mesma regra, sem mudança). RN-01 (a tokenização já normaliza em NFKC, e a NFC do desempate só pesa em forma gravada fora dessa normalização).

## v1.37, 2026-12-17
Origem: pendência do Bloco 3 (relatório B3-2 e revisão 1 do B3-2): a árvore máxima diferia da do R no empate de peso. Item extra da árvore.
Criados: nenhum. Alterados: RN-06 (a árvore segue o `do.simi` também no empate de peso, e a verificação passa de manual a teste). Substituídos: nenhum.
Impacto:
- Fluxos: nenhum.
- Estados: nenhum.
- Telas: nenhum. O console da similitude mostra a mesma linha da árvore, agora com as arestas do R.
- Dados: a árvore máxima muda quando há empate de peso, e com ela as comunidades, o layout, os CSV, o PNG, o GEXF, o Pajek, o GraphML, as centralidades, a sensibilidade e a rede da palavra no grafo `arvore`. O peso total não muda. No `corpus_synth` preparado com `config_med/stopwords.txt` e o dicionário do labiia_lex 1.20.1 (o padrão 1.0.9 não estava na máquina), com `--top 80`, 31 das 38 arestas da árvore ficam e 7 trocam, e o `mst_edge_jaccard_py_vs_r` do `simi_comparison.json` vai a 1,0 (era 31 / 45, cerca de 0,69). No grafo `completo` só a árvore inteira de referência muda. A ordem das arestas nas saídas segue i < j em ordem de (i, j), como antes.
- Testes: `tests/test_similitude_arvore.py` cobre RN-06 contra o fixture do R (`arv_*` em `tests/fixtures/similitude`, gerado por `r/simi_arvore_reference.R`): arestas na ordem do R e peso desfeito bit a bit em 66 matrizes, ordem e peso da saída e um ciclo com todos os pesos iguais.
- IA: nenhum.
- Requisitos vizinhos: RN-18 (só par de valor positivo entra na árvore, sem mudança). RN-19 (limiar com o peso desfeito e ordem das arestas do edge betweenness, sem mudança, agora sobre a árvore do R). RN-07 (o Louvain recebe a árvore do R). RNF-03 (a referência é o igraph do R, externa ao código do pipeline).

## v1.36, 2026-12-17
Origem: especificação 1.0.0, seção 4, Bloco 6: caderno Jupyter passo a passo, pedido do Dr. Wilson de 15/12/2026. Brief B6-4, decisões D1 a D8.
Criados: RN-44 (caderno `notebooks/analise_passo_a_passo.ipynb` com os passos do `run_all.py`). Alterados: nenhum. Substituídos: nenhum.
Impacto: nenhum. O `run_all.py` passa a montar a lista de passos em `passos_do_estudo` e separa o parser, a checagem e a abertura da saída em funções, sem mudar padrão, argumento ou ordem, e as saídas do `corpus_synth` ficam iguais às da base `62a9db8` (manifestos inclusive, fora `data` e `commit`). O diagrama de arquitetura ganha o caderno. Na revisão 1, o RN-44 passa a citar a trava do corpus que não é o synth com o caderno dentro do repositório, o `*.ipynb` do `.gitignore`, o `PipelineError` do caderno e do manifesto não gravado, o KWIC repetido e a conferência do sucesso das etapas no teste de execução.

## v1.35, 2026-12-17
Origem: especificação 1.0.0, seção 4, Bloco 6: explorador interativo em HTML local estático. Brief B6-2, decisões D1 a D7.
Criados: RN-43 (explorador em HTML, `run_explorador.py`). Alterados: RNF-08 (erros do explorador). Substituídos: nenhum.
Impacto: nenhum. O `run_all.py` não chama a etapa nova, que só grava na pasta `explorador` quando pedida, e as saídas do `corpus_synth` ficam iguais às da base `8080be2` (manifestos inclusive, fora `data` e `commit`). O manifesto ganha a etapa `explorador`, o `errors.py` ganha o `ExploradorError`, a mensagem de LGPD do `run_doctor.py` cita o `explorador/explorador.html`, e o diagrama de arquitetura ganha o `run_explorador.py` e o `explorador.py`.

## v1.34, 2026-12-17
Origem: especificação 1.0.0, seção 4, Bloco 6: janela deslizante. Brief B6-3, decisões D1 a D8 (D3 do Dr. Wilson em 16/12/2026), e relatório do conferente do R do B6-3.
Criados: RN-42 (janela deslizante de termos, `run_janela.py`). Alterados: RNF-08 (erros da janela deslizante). Substituídos: nenhum.
Impacto: nenhum. O `run_all.py` não chama a etapa nova, que só grava na pasta `janela` quando pedida, e as saídas do `corpus_synth` ficam iguais às da base `5553acb` (107 arquivos, manifestos inclusive, fora `data` e `commit`). O manifesto ganha a etapa `janela`, o `errors.py` ganha o `JanelaError`, e o diagrama de arquitetura ganha o `run_janela.py`, o `janela.py` e a referência do R.

## v1.33, 2026-12-17
Origem: especificação 1.0.0, seção 4, Bloco 6: tópicos por embeddings. Brief B6-1, decisões D1 a D11, e relatório de segurança do B6-1.
Criados: RN-41 (tópicos por embeddings, `run_embeddings.py`), RIA-01 (modelo `paraphrase-multilingual-MiniLM-L12-v2`, primeiro uso de IA do pipeline, com o limiar pendente do Dr. Wilson). Alterados: RNF-08 (erros dos tópicos por embeddings e do download do modelo). Substituídos: nenhum.
Impacto: nenhum. O `run_all.py` não chama a etapa nova, o `PACOTES_PYTHON` do manifesto não muda e as saídas do `corpus_synth` ficam iguais às da base `3786025` (107 arquivos, manifestos inclusive, fora `data` e `commit`). A etapa só grava quando pedida, num ambiente virtual separado (`requirements_embeddings.txt` e o lock com hashes), e o download do modelo é o único passo com rede. O manifesto ganha a etapa `embeddings`, o aviso do doctor sobre a pasta de saída dentro do repositório passa a citar o `embeddings/vetores.npy`, o `.gitignore` cobre `embeddings/` e `*.npy`, e o diagrama de arquitetura ganha o `run_embeddings.py`, o `baixar_modelo_embeddings.py`, o `embeddings.py`, o `modelo_embeddings.py`, a referência do R e o modelo baixado. Na revisão 1, o RNF-08 passa a citar o `chd/chd_classes.csv` fora do UTF-8, o tópico vazio do k-means e, no download, a conexão cortada, a falha ao gravar o nome final e a leitura que para no tamanho esperado, e o `.gitignore` cobre o `.venv-embeddings/`.

## v1.32, 2026-12-16
Origem: brief extra 2, perfil das classes igual ao IRaMuTeQ oficial, aprovado pelo Dr. Wilson em 15/12/2026, com a decisão do orquestrador sobre a ordem das formas (item 6). Relatório do conferente do R do extra 2.
Criados: RN-40 (perfil oficial das classes, `chd/perfil_oficial.csv`). Alterados: nenhum. Substituídos: nenhum.
Impacto:
- Fluxos: o `run_chd.py` lê a coluna `frequencia` do `forms.csv` da Parte 1 logo depois da matriz e grava o `chd/perfil_oficial.csv` depois do `characteristic_terms.csv`. O `run_all.py` não muda.
- Estados: nenhum.
- Telas: o console do `run_chd.py` ganha um `[aviso]` só quando falta o `forms.csv` na pasta da Parte 1, o que não ocorre no `run_all.py`. O `report.html` não muda.
- Dados: arquivo novo `chd/perfil_oficial.csv`. No `corpus_synth` com as opções do `portoes.sh`, 131 linhas (44 de perfil e 87 de antiperfil; C1: 13 e 19, C2: 12 e 19, C3: 9 e 24, C4: 10 e 25), 83 de antiperfil com `n_classe` 0 e 34 grupos de empate no qui2 arredondado (103 linhas). Com a ordem das colunas da matriz no lugar da ordem oficial, 71 das 131 linhas mudariam de posição. Os demais arquivos da rodada ficam com os mesmos bytes da branch do PR #70 (`hash_saidas.py`), inclusive o `characteristic_terms.csv`, o `comparison.json` e o `report.html`.
- Testes: `tests/test_perfil_oficial.py` cobre RN-40 contra o fixture do R `tests/fixtures/chd_perfil_oficial` (569 linhas em três casos, um deles com empate que só o `round` do R produz: linhas, ordem e colunas arredondadas iguais, texto das colunas arredondadas igual ao do R, qui2 e percentual sem arredondar a 1e-10, p-valor a 1e-10 relativo), o `arredondar_como_r` contra o `round` do R 4.4.3 nos quase empates (13 de 4000, qui2 4,7775 de 39 UCEs), o p-valor contra o `pchisq` do R até o subnormal (qui2 1000 a 1500), o empate pela ordem passada e pela frequência, o filtro das 3 UCEs antes da conta, a forma ausente no antiperfil, a forma em todas as UCEs, a matriz esparsa, a CHD sem divisão e a ordem inválida. `tests/test_run_chd.py` cobre a gravação pelo `run_chd.py` (cabeçalho sem divisão, ordem pelo `forms.csv`, aviso sem ele, erro com forma sem frequência e com `forms.csv` vazio, sem coluna ou com frequência que não é inteira).
- IA: nenhum.
- Requisitos vizinhos: RN-26 (o `characteristic_terms.csv` segue com corte 3,84 e ordem das colunas, sem mudança). RN-03 (a partição da CHD não muda).
Diagramas refeitos: arquitetura (`perfil_oficial.py` com RN-40, chamado pelo `run_chd.py`).

## v1.31, 2026-12-16
Origem: brief extra 1, antiperfil com as formas ausentes da classe, aprovado pelo Dr. Wilson em 15/12/2026. Relatório do conferente do B4-1, itens 3 e 4.
Criados: nenhum. Alterados: RN-26 (o `characteristic_terms.csv` passa a trazer o antiperfil inteiro, inclusive as formas ausentes da classe, e a tabela do relatório mostra as linhas `+` primeiro). Substituídos: nenhum.
Impacto:
- Fluxos: nenhum. O `run_all.py` não muda.
- Estados: nenhum.
- Telas: a tabela "Palavras características" do `report.html` mostra todas as linhas `+` na ordem do CSV e depois as `-`, com o teto de 60 linhas contado depois da ordem nova. O aviso de χ² frágil do console, do `comparison.json` e do `report.html` não muda: conta só as formas presentes na classe (19 no `corpus_synth` com as opções do `portoes.sh`, C2:2, C3:8, C4:9). Com as formas ausentes da classe seriam 63. Incluí-las é decisão pendente do Dr. Wilson.
- Dados: o `chd/characteristic_terms.csv` ganha as linhas de sinal `-` com `n_classe` 0 e qui-quadrado a partir de 3,84. No `corpus_synth`, vai de 46 linhas (43 `+`, 3 `-`) para 126 (43 `+`, 83 `-`), com 80 linhas novas de `n_classe` 0 (C1:19, C2:19, C3:22, C4:20). As linhas `+` e as `-` que já existiam ficam iguais e na mesma ordem relativa. O `rotulos_classes.csv`, o `typical_segments.csv`, o `chd_classes.csv` e o `dendrogram.png` ficam com os mesmos bytes.
- Testes: `tests/test_reinert.py` cobre RN-26 contra o fixture do R `tests/fixtures/chd_perfil` (toda linha acima de 3,84 presente a 1e-10 com o mesmo sinal, o mesmo conjunto de formas, as 11 linhas de `n_classe` 0 com sinal `-`, as linhas `+` da main `c0c863c` na mesma ordem), a lista completa acima do corte contra o `scipy` no `corpus_synth`, o sinal pelo esperado e a contagem das linhas `+` congelada, e a forma ausente da classe numa matriz de 6 UCEs. `tests/test_report.py` cobre a ordem `+` primeiro e o teto de 60 linhas depois dela. `tests/test_run_chd.py` cobre a contagem do aviso de χ² frágil sem as formas de `n_classe` 0.
- IA: nenhum.
- Requisitos vizinhos: RN-03 (a partição da CHD não muda, só o perfil depois dela). RN-13 (o Jaccard da saturação usa só as formas `+`, sem mudança).
Diagramas refeitos: nenhum.

## v1.30, 2026-12-16
Origem: especificação 1.0.0, seção 4, Bloco 5, item B5-9: árvore de palavras dos dois lados.
Criados: RN-39 (`--direction both` da árvore de palavras). Alterados: RNF-08 (erros da árvore dos dois lados). Substituídos: nenhum.
Impacto: nenhum. O `run_all.py` não chama a árvore de palavras, as direções `right` e `left` gravam o mesmo TXT e mostram o mesmo console, e as saídas do `corpus_synth` ficam iguais (106 arquivos, manifestos inclusive, fora `data` e `commit`). A direção nova só grava quando pedida, o aviso do doctor sobre a pasta de saída dentro do repositório passa a citar o `extras/wordtree_*`, e o diagrama de arquitetura cita o RN-39 no `extras.py`. Na revisão 1, a consulta ausente e o lado sem ramo passam a gravar com aviso e código 0, e o `pai` do CSV passa a começar pela forma de busca da consulta.

## v1.29, 2026-12-16
Origem: especificação 1.0.0, seção 4, Bloco 5, item B5-8: nuvem de palavras por classe da CHD.
Criados: RN-38 (nuvem por classe). Alterados: RNF-01 (a nuvem de cada classe repete na mesma instalação), RNF-08 (erros da nuvem por classe), RN-33 e RN-34 (o padrão do `--top` passa a citar o 100 da nuvem por classe, correção de texto sem mudança de comportamento). Substituídos: nenhum.
Impacto: nenhum. O `run_all.py` não chama a entrada nova, o `--what wordcloud` e o manifesto dele não mudam, e as saídas do `corpus_synth` ficam iguais (106 arquivos, manifestos inclusive, fora `data` e `commit`). A entrada nova só grava quando pedida, e o diagrama de arquitetura ganha o `nuvem_classes.py`.

## v1.28, 2026-12-16
Origem: especificação 1.0.0, seção 4, Bloco 5, item B5-7: KWIC com expressão regular.
Criados: RN-37 (modo `regex` do KWIC). Alterados: RNF-08 (erros do modo `regex`). Substituídos: nenhum.
Impacto: nenhum. O `run_all.py` segue no modo `lemma`, os modos `lemma` e `exact` não mudam de nome nem de conteúdo, e as saídas do `corpus_synth` ficam iguais (manifestos inclusive, fora `data` e `commit`). O modo novo só grava quando pedido, e o aviso do doctor sobre a pasta de saída dentro do repositório passa a citar o `kwic/kwic_*.csv`.

## v1.27, 2026-12-16
Origem: especificação 1.0.0, seção 4, Bloco 5, item B5-6: mapa temático (diagrama estratégico), conferido contra o laço explícito do R.
Criados: RN-36 (mapa temático). Alterados: RNF-01 (o Louvain do mapa temático repete e não depende da ordem), RNF-08 (erros do mapa temático), RN-34 (o `min_cooc` entra também no manifesto do mapa temático, que usa `--top 120`), RN-33 (o padrão do `--top` fora do keyness passa a ser dito por subcomando: 200 no PPMI, 120 no mapa temático e 30 nos outros, correção de texto sem mudança de comportamento). Substituídos: nenhum.
Impacto:
- Fluxos: nenhum. O `run_all.py` não muda e não chama a entrada nova.
- Estados: nenhum.
- Telas: o `run_extras.py` ganha `--what mapa_tematico` e as opções `--max-arestas` e `--resolucao`, e o `--min-cooc` passa a valer também para ele. O `--top` passa a ter padrão 120 no mapa temático (200 no PPMI, 20 no keyness e 30 nos outros, como antes). O console mostra caminhos, contagens, medianas e as medidas e o quadrante de cada comunidade do diagrama, com `>>> AVISO` de nome próprio nas formas, e nunca uma forma. O `report.html` não muda.
- Dados: com a entrada nova, a pasta `extras/` ganha o `mapa_tematico_comunidades.csv`, o `mapa_tematico_nos.csv`, o `mapa_tematico_arestas.csv`, o `mapa_tematico.png` e o manifesto `manifesto_extras_mapa_tematico.json`, só com formas e números. Nenhum arquivo que já existia muda, e as saídas do `run_all.py` no `corpus_synth` ficam iguais (manifestos inclusive, fora `data` e `commit`).
- Testes: `tests/test_mapa_tematico.py` cobre RN-36 contra o fixture do R `tests/fixtures/mapa_tematico` (nós, ordem das arestas e E a 1e-10, centralidade, densidade, medianas, quadrantes e rótulos dada a partição), o caso feito à mão da comunidade 4, o empate exato de E com coocorrência diferente, a ordem pelo valor exato de E contra o arredondado, os cortes do `--min-cooc`, do `--max-arestas` e do `--top` dentro de empate, a mediana ímpar e par, o empate na mediana, a igualdade como acima nos quatro quadrantes, a comunidade de 1 forma com e sem aresta, o Louvain do `networkx` contra a partição do fixture e repetido, a partição sem depender da ordem de chegada num grafo em que o `networkx` sem a ordenação dá outra, a numeração das comunidades pelo tamanho e pela menor forma, a permutação de linhas e colunas e a NFD, os casos degenerados, as opções e o formato dos CSV. `tests/test_run_extras.py` cobre a entrada sobre o `corpus_synth` (CSV iguais aos das funções puras, figura, manifesto com as opções, sem reler o corpus nem o dicionário, opções aplicadas, mesmos bytes, linhas e colunas permutadas, NFD, console sem forma, casos degenerados sem gravar e sem forma na mensagem, opção inválida no `argparse`, caminho de saída ocupado e opções fora dos outros manifestos). `tests/test_r_fixtures.py` refaz o fixture com o R.
- IA: nenhum.
- Requisitos vizinhos: RN-07 (a similitude segue com o Louvain do `igraph`, e a partição do mapa temático pode ser outra). RN-34 (o PPMI lê o mesmo `dtm.csv` e segue igual). RN-10 (as saídas não trazem texto do corpus). RNF-01 (semente fixa e ordem de inserção fixa, os bytes se repetem).
Diagramas refeitos: arquitetura (`mapa_tematico.py` com RN-36, fora do `run_all`).

## v1.26, 2026-12-16
Origem: especificação 1.0.0, seção 4, Bloco 5, item B5-5: mapa entre os tópicos da LDA com frases representativas.
Criados: RN-35 (phi e theta da LDA e mapa entre tópicos). Alterados: RNF-08 (erros do mapa entre tópicos), RN-31 (o `--frases` entra também no manifesto do mapa entre tópicos). Substituídos: nenhum.
Impacto:
- Fluxos: o `run_lda.py`, que o `run_all.py` chama, passa a gravar o `lda/lda_phi.csv` e o `lda/lda_theta.csv`. O `run_all.py` não chama a entrada nova.
- Estados: nenhum.
- Telas: o `run_extras.py` ganha `--what mapa_topicos`, e o `--frases` passa a valer também para ele (frases por tópico, padrão 3). O console mostra caminhos, contagens e números de cada tópico, com `>>> AVISO` do nível da UCI sem frases, das frases de uma rodada anterior apagadas, de tópico sem frase candidata, de nome próprio nos rótulos e de texto do corpus no arquivo das frases. O console do `run_lda.py` e o `report.html` não mudam.
- Dados: as saídas do `run_all.py` ganham o `lda/lda_phi.csv` e o `lda/lda_theta.csv` (só números, formas da matriz e identificadores de UCE). O manifesto da LDA não lista arquivos e não muda. No `corpus_synth`, todo outro arquivo fica igual (manifestos inclusive, fora `data` e `commit`). Com a entrada nova, a pasta `extras/` ganha o `mapa_topicos.csv`, o `mapa_topicos_distancias.csv`, o `mapa_topicos.png`, no nível da UCE o `mapa_topicos_frases.csv`, que traz texto do corpus, e o manifesto `manifesto_extras_mapa_topicos.json`.
- Testes: `tests/test_lda_mapa.py` cobre RN-35 contra o fixture do R `tests/fixtures/mapa_topicos` (JS dos 10 pares a 1e-13, coordenadas e proporção a 1e-10, rótulos exatos), os tópicos idênticos com JS zero exato, o `EPS` contra a convenção 0 ln 0 = 0, a regra do sinal com o eixo negado e pelo valor exato, K = 1, K = 2, o autovalor dos dois lados do limiar de 1e-12, a PCoA de pontos euclidianos, o autovalor negativo de módulo maior que o segundo positivo e a centralização de D ao quadrado, a proporção à mão, os desempates do rótulo e do tópico dominante pelo valor exato, a NFC, a permutação das linhas e as entradas degeneradas. `tests/test_run_lda.py` confere que o phi e o theta relidos são os do ajuste bit a bit, que o rótulo com `;` e aspas volta inteiro, que o `lda_topics_py.csv` segue com o peso sem normalizar e que só os dois arquivos entram. `tests/test_run_extras.py` cobre a entrada sobre o `corpus_synth` (CSV das funções puras, rótulo contra o `lda_topics_py.csv`, frases das funções do resumo e do tópico do `lda_doc_topics.csv`, `--frases`, console sem frase nem rótulo, mesmos bytes, manifesto com o `--frases` e o dicionário, nível da UCI sem frase nem dicionário, K = 1 e K = 2, phi em NFD, tópico sem candidata, aviso das frases apagadas, leitura única do `lda_comparison.json`, só o K ou só o número de documentos de outra rodada, caminho das frases que é pasta e os erros sem gravar). `tests/test_r_fixtures.py` refaz o fixture com o R, e `tests/test_doctor.py` confere o aviso com o arquivo das frases.
- IA: nenhum.
- Requisitos vizinhos: RN-16 (o pareamento e o `lda_comparison.json` não mudam). RN-31 (as frases usam as funções do resumo sem mudá-las). RN-10 (o arquivo das frases fica fora do Git). RNF-01 (sem sorteio além da semente da LDA e sem data, os bytes se repetem). RNF-06 (o manifesto da LDA não muda).
Diagramas refeitos: arquitetura (`lda_mapa.py` com RN-35, fora do `run_all`, e o `run_lda.py` com RN-35).

## v1.25, 2026-12-16
Origem: integração da `main` (PRs #71, #73 e #78, de CI e da LDA) na branch do Bloco 5, com os scripts `resumo_reference.R`, `conceitos_reference.R`, `keyness_reference.R` e `ppmi_reference.R` classificados em `tests/test_r_fixtures.py`. As versões 1.20 a 1.23 do bloco passaram a 1.21 a 1.24, porque a `main` usou a 1.20 (#78).
Criados: nenhum. Alterados: P-02 (os fixtures do keyness e do PPMI passam a ser refeitos no `referencia-r.yml`, com quanteda e quanteda.textstats do CRAN congelado). Substituídos: nenhum.
Impacto: nenhum. Nenhum resultado de análise muda, e os fixtures e os scripts de `r/` ficam como estavam.

## v1.24, 2026-12-16
Origem: especificação 1.0.0, seção 4, Bloco 5, item B5-4: PPMI dos pares de formas, conferido contra a fcm do quanteda.
Criados: RN-34 (PPMI dos pares de formas). Alterados: RNF-08 (erros do PPMI), P-02 (quanteda 4.4 e Matrix 1.7.2 do fixture do PPMI). Substituídos: nenhum.
Impacto:
- Fluxos: nenhum. O `run_all.py` não muda e não chama a entrada nova.
- Estados: nenhum.
- Telas: o `run_extras.py` ganha `--what ppmi` e as opções `--alpha` e `--min-cooc`. O `--top` passa a ter padrão 200 no PPMI (30 nos outros, como antes). O console mostra caminho, contagens e os 10 primeiros pares, com `>>> AVISO` de forma sem coocorrência, de matriz sem par e de nome próprio. O `report.html` não muda.
- Dados: com a entrada nova, a pasta `extras/` ganha o `ppmi_pares.csv` e o manifesto `manifesto_extras_ppmi_pares.json`, só com formas e números. O `_ler_matriz` do `run_extras.py`, que as associações também usam, passa a recusar com "ERRO: ..." em vez de traceback o `dtm.csv` vazio ou ilegível e a célula que não é inteiro, e passa a recusar a mesma forma em duas colunas, que o pandas renomeava em silêncio (`a.1`). Nenhum arquivo que já existia muda, e as saídas do `run_all.py` no `corpus_synth` ficam iguais (manifestos inclusive, fora `data` e `commit`).
- Testes: `tests/test_ppmi.py` cobre RN-34 contra o fixture do R `tests/fixtures/ppmi` (coocorrência, `pmi` e `ppmi` dos 66 pares nos dois alphas, -Inf sem coocorrência), a ordem contra uma ordenação da referência, os três desempates, a ordem e o corte pelo valor exato, as fronteiras do `min_cooc` e do `top`, o par com PMI exatamente 0, a permutação de linhas e colunas, a NFD dos nomes, a forma sem coocorrência, a matriz sem par, a matriz inválida, as opções e o formato do CSV. `tests/test_run_extras.py` cobre a entrada sobre o `corpus_synth` (CSV igual ao da função pura e manifesto com o mesmo nome, sem reler o corpus, opções aplicadas, borda do `--min-cooc`, `dtm.csv` permutado e em NFD, mesmos bytes, console sem identificador de UCE, matriz sem par, com uma forma e sem forma, erros sem gravar, `dtm.csv` vazio, ilegível e com coluna repetida, `argparse`, `--alpha` conferido antes da leitura, forma sem coocorrência, padrão do `--top` dos outros subcomandos e opções só no manifesto do PPMI). `tests/test_doctor.py` trata o `r/ppmi_reference.R` como script só de fixture.
- IA: nenhum.
- Requisitos vizinhos: RN-25 (o PMI da rede de n-gramas não muda e é outra medida). RN-28 (as associações leem o mesmo `dtm.csv` e seguem iguais). RN-10 (as saídas não trazem texto do corpus). RNF-01 (sem sorteio e sem data, os bytes se repetem). P-02 (versões do R que geraram o fixture).
Diagramas refeitos: arquitetura (`ppmi.py` com RN-34, fora do `run_all`).

## v1.23, 2026-12-16
Origem: especificação 1.0.0, seção 4, Bloco 5, item B5-3: keyness de dois grupos, conferido contra o quanteda.
Criados: RN-33 (keyness de dois grupos). Alterados: RNF-08 (erros do keyness), P-02 (quanteda 4.4 e quanteda.textstats 0.97.2 do fixture do keyness). Substituídos: nenhum.
Impacto:
- Fluxos: nenhum. O `run_all.py` não muda e não chama a entrada nova.
- Estados: nenhum.
- Telas: o `run_extras.py` ganha `--what keyness` e as opções `--classe`, `--variavel`, `--valor`, `--medida` e `--correcao`. O `--top` e o `--min-freq` passam a ter padrão por subcomando (20 e 3 no keyness, 30 e 2 nos outros, como antes). O console mostra caminho, contagens e formas de cada lado, com `>>> AVISO` de UCEs sem valor ou sem classe, de alvo diferente regravado no mesmo arquivo e de nome próprio. O `report.html` não muda.
- Dados: com a entrada nova, a pasta `extras/` ganha o `keyness_<alvo>.csv` e o manifesto `manifesto_extras_keyness_<alvo>.json`, só com formas e números. Nenhum arquivo que já existia muda, e as saídas do `run_all.py` no `corpus_synth` ficam iguais (manifestos inclusive, fora `data` e `commit`).
- Testes: `tests/test_keyness.py` cobre RN-33 contra o fixture do R `tests/fixtures/keyness` (estatística, `p_valor`, contagens e ordem nas oito combinações, margens depois do corte, `default` igual a `yates`), o `chi2` contra o `chi2_contingency` do scipy com e sem correção, o G2 a menos de 1e-6 do `g2_tabela`, o empate por ponto de código, o a = E negativo, a permutação e a NFD da entrada, o corte, o lado, as taxas, as partes vazias, as opções, o Yates condicional, o fator de Williams, o p-valor do pacote acima de 50 e o limiar 70,14 em que ele vira zero, as duas fronteiras do Yates, a forma única depois do corte e o formato do CSV. `tests/test_run_extras.py` cobre a entrada sobre o `corpus_synth` (CSV e manifesto com o mesmo nome, contagens por classe com a classe 0 na referência e por tema com valores vazios fora contra um laço, recontagem contra o `forms.csv`, valor e células do `uce_meta.csv` em NFD, manifesto em NFC, alvos com o mesmo nome de arquivo, UCE sem linha na CHD, UCE fora da resegmentação, forma única depois do corte, tabelas permutadas, mesmos bytes, console sem texto do corpus, erros sem gravar, `--classe 0` no `argparse`, padrões dos outros subcomandos e opções só no manifesto do keyness) e, com o fixture do lema, o lema contado no lugar da forma e a forma inativa fora.
- IA: nenhum.
- Requisitos vizinhos: RN-05 (as especificidades de Lafon não mudam e seguem como o método do IRaMuTeQ). RN-11 (o estado ativo de cada lema é o da preparação). RN-28 e RN-25 (o `g2_tabela` não muda e serve só de conferência). RN-10 (as saídas não trazem texto do corpus). RNF-01 (sem sorteio e sem data, os bytes se repetem). P-02 (versões do R que geraram o fixture).
Diagramas refeitos: arquitetura (`keyness.py` com RN-33, fora do `run_all`).

## v1.22, 2026-12-16
Origem: especificação 1.0.0, seção 4, Bloco 5, item B5-2: análise de conceitos com dicionário manual.
Criados: RN-32 (conceitos com dicionário manual). Alterados: RNF-08 (erros dos conceitos). Substituídos: nenhum.
Impacto:
- Fluxos: nenhum. O `run_all.py` não muda e não chama a entrada nova.
- Estados: nenhum.
- Telas: o `run_extras.py` ganha `--what conceitos` e as opções `--conceitos` e `--janela`. O console mostra os caminhos, as contagens e `>>> AVISO` com números de linha do dicionário para termo fora da matriz, conceito sem termo e rede sem par. O `report.html` não muda.
- Dados: com a entrada nova, a pasta `extras/` ganha o `conceitos_frequencia.csv`, o `conceitos_arestas.csv`, o `conceitos.gexf` e o manifesto `manifesto_extras_conceitos.json`, só com nomes de conceito e números. O `manifesto.py` passa a tratar `conceitos` como caminho, e o dicionário entra em `configuracao.conceitos`. O `similitude_exportacao.py` ganha o `texto_gexf`, e o `simi_graph.gexf` da similitude não muda. Nenhum arquivo que já existia muda, e as saídas do `run_all.py` no `corpus_synth` ficam iguais.
- Testes: `tests/test_conceitos.py` cobre RN-32 contra o fixture do R `tests/fixtures/conceitos` (frequências, arestas em ordem, janelas por UCE e totais, nas janelas de 10 e de 3, contagem à mão da UCE 0007), a ordem de ponto de código, a permutação de UCEs e do dicionário, o conceito em NFD, a regra da janela (UCE vazia, de um lema só, menor que a janela, lema sem conceito, conceito repetido, par em todas as janelas, janela que não atravessa UCE), a leitura do dicionário (separadores, BOM, NFD, células vazias no fim, cabeçalho, linha sem o par, conceito com `;` ou caractere de controle, arquivo ausente e RTF, mensagens só com o número da linha) e a resolução (forma em dois conceitos, termo fora da matriz, nenhum termo). `tests/test_similitude_exportacao.py` cobre o GEXF reaberto pelo networkx. `tests/test_run_extras.py` cobre a entrada sobre o `corpus_synth` (arquivos e manifesto com o SHA-256 do dicionário, frequências contra o `forms.csv`, arestas contra um laço por predicado nas janelas de 10 e de 3, GEXF reaberto, NFD, sinônimo e maiúsculas, dicionário permutado, mesmos bytes, rede sem par, erros sem gravar, `--janela` no `argparse`, `--janela` e `--conceitos` só no manifesto dos conceitos) e, com o fixture do lema, a forma inativa que não ocupa posição, a UCE de um lema só, o termo que vira o lema, os avisos com número de linha e termos e texto fora do console e das saídas.
- IA: nenhum.
- Requisitos vizinhos: RN-28 (o termo é resolvido como o `--query` das associações). RN-15 (expressão e sinônimo na consulta). RN-11 (o estado ativo de cada lema é o da preparação). RN-24 (o GEXF reaproveita o grafo exportado da similitude, sem mudar o Pajek, o GraphML nem o `simi_graph.gexf`). RN-10 (as saídas não trazem texto do corpus). RNF-01 (sem sorteio e sem data, os bytes se repetem).
Diagramas refeitos: arquitetura (`conceitos.py` com RN-32, fora do `run_all`).

## v1.21, 2026-12-15
Origem: especificação 1.0.0, seção 4, Bloco 5, item B5-1: resumo extrativo por classe.
Criados: RN-31 (resumo extrativo por classe). Alterados: RNF-08 (erros do resumo). Substituídos: nenhum.
Impacto:
- Fluxos: nenhum. O `run_all.py` não muda e não chama a entrada nova.
- Estados: nenhum.
- Telas: o `run_extras.py` ganha `--what resumo` e a opção `--frases`. O console mostra o caminho, as contagens por classe, `>>> AVISO` para classe sem termo do tema ou sem frase candidata e o aviso de que o arquivo traz texto do corpus. O aviso do `run_doctor.py` para a pasta de saída dentro do repositório e fora do `.gitignore` passa a citar também o `extras/resumo_classes.csv`. O `report.html` não muda.
- Dados: com a entrada nova, a pasta `extras/` ganha o `resumo_classes.csv`, que traz frases do corpus e fica fora do Git (RN-10), e o manifesto `manifesto_extras_resumo.json`. Nenhum arquivo que já existia muda, e as saídas do `run_all.py` no `corpus_synth` ficam iguais.
- Testes: `tests/test_resumo.py` cobre RN-31 contra o fixture do R `tests/fixtures/resumo` (igualdade a 1e-10 em todas as frases, lemas, termos casados e ordem exatos, empates bit a bit, desempate pela ordem do arquivo e não pelo `uce_id`, contas à mão do README do fixture, linha de soma zero, PageRank igual ao de um laço em Python puro num tema de 40 frases), as frases candidatas (corte, posição, frase sem lema, frase repetida, lemas da própria frase), os termos do tema (corte em 12, filtro do rótulo, NFC) e o CSV (aspas, seis casas, só cabeçalho). `tests/test_run_extras.py` cobre a entrada sobre a preparação do `corpus_synth` (CSV igual ao das funções puras, `--frases` 1, 2 e 4, frase da classe certa, console sem marca de frase nem trecho de 3 palavras de frase ou de UCE, erros sem a CHD ou o `uce_texts.csv` sem reler o dicionário, célula não numérica, classe sem candidata e sem termo, mesmos bytes, manifesto com `frases` só no resumo) e, com as formas do fixture do lema, o lema do dicionário só das formas ativas, a classe 0 fora e a ordem do `uce_texts.csv` contra o `chd_classes.csv` invertido. `tests/test_resumo.py` também fixa o filtro do rótulo antes do corte em 12. `tests/test_doctor.py` cobre a mensagem.
- IA: nenhum.
- Requisitos vizinhos: RN-26 (os termos do tema usam o mesmo filtro e a mesma regra de ordem do rótulo, sobre o qui-quadrado de três casas do CSV, e o filtro vem antes do corte em 12, sem mudar o rótulo). RN-03 (o `characteristic_terms.csv` e os segmentos típicos não mudam). RN-11 (o estado ativo de cada lema é o da preparação). RN-01 (corte em frases pelo tokenizador). RN-10 (o CSV traz texto do corpus e fica fora do Git). RNF-01 (sem sorteio e sem data, os bytes se repetem).
Diagramas refeitos: arquitetura (`resumo.py` com RN-31, fora do `run_all`).

## v1.20, 2026-12-16
Origem: pendência do Bloco 2 (`_estado/relatorios/bloco2.md`): `run_lda.py --prepared` com pasta inválida saía com traceback e criava a pasta e o `lda/`.
Criados: nenhum. Alterados: RNF-08 (pasta do `--prepared` da LDA inexistente, que não é pasta, sem `prepared.json`, com `prepared.json` ilegível ou sem `forms.csv` para com "ERRO: ..." e código 2, antes de gravar). Substituídos: nenhum.
Impacto: nenhum resultado de análise muda. Com pasta válida a LDA grava as mesmas saídas, e o `run_all.py` não muda.

## v1.19, 2026-12-15
Origem: especificação 1.0.0, seção 4, Bloco 4, item B4-5: auditoria da preparação.
Criados: RN-30 (auditoria da preparação). Alterados: nenhum. Substituídos: nenhum.
Decisão de LGPD na revisão: o brief listava todas as formas do `tamanho_minimo`. A lista passou a trazer só formas do dicionário, e as demais entram só na contagem `fora_do_dicionario`, porque o filtro de tamanho vem antes do de forma desconhecida e pegaria um nome curto.
Impacto:
- Fluxos: o `run_prepare.py` calcula a auditoria logo depois da matriz e grava o `auditoria_preparo.json`. O `run_all.py` não muda, e a rodada ganha o arquivo e as linhas do relatório.
- Estados: nenhum.
- Telas: o console da preparação ganha uma linha com o caminho do arquivo (o `logs/preparacao.log` do `run_all` também). O `report.html` ganha, na seção 1, a tabela "Auditoria da preparação" com tokens no total e ativos, ocorrências e formas por motivo e sinônimos e expressões no total.
- Dados: arquivo novo `auditoria_preparo.json` na raiz da saída, só com contagens e formas isoladas (nenhuma forma de marcador nem de forma desconhecida, e no `tamanho_minimo` só formas do dicionário), fora do Git. O `dtm.csv`, o `forms.csv`, o `prepared.json` (inclusive o `outputs`) e os manifestos ficam com os mesmos bytes, fora a data, no `corpus_synth` com e sem o `config_med`.
- Testes: `tests/test_auditoria_preparo.py` cobre RN-30 (corpus inventado com o resultado escrito à mão, soma por motivo no `corpus_synth` com quatro configurações, ordem com a entrada embaralhada e em NFD, corte em 20, regra do sinônimo contra o `Preprocessor.lemma`, erros sem o nome do documento nem o id da UCE, inclusive o método que a fachada não tem, só contagens para `anon` e `desconhecida`, só formas do dicionário no `tamanho_minimo`, fusão do usuário engolida pelo léxico contada uma vez, corte em 20 dos sinônimos). `tests/test_preprocess.py` cobre o `motivo_inativo` (cada filtro, a ordem da cascata, o estado do lema) e a igualdade do `is_active` com a lista congelada da base `c6b3504` em `tests/fixtures/auditoria_preparo`. `tests/test_run_prepare.py` confere os bytes da base, a auditoria contra o diagnóstico e a matriz, o stdout do console e do `logs/preparacao.log` inteiros contra os da base (stdout congelado no fixture), o stderr dos dois sem marca, chave ou forma das listas, a marca única e o nome curto fora do JSON, do relatório e do console. `tests/test_report.py` cobre a tabela.
- IA: nenhum.
- Requisitos vizinhos: RN-11 (a cascata do `is_active` não muda de ordem nem de resultado, e o motivo `suplementar` é o estado do lema). RN-10 (o arquivo fica na pasta de saída e não traz texto nem forma de marcador). RNF-06 (o manifesto da preparação não muda). RNF-01 (sem sorteio e sem data no arquivo, os bytes se repetem).
Diagramas refeitos: arquitetura (`auditoria_preparo.py` com RN-30, chamado pelo `run_prepare.py`).

## v1.18, 2026-12-15
Origem: especificação 1.0.0, seção 4, Bloco 4, item B4-4: candidatos a expressão multipalavra.
Criados: RN-29 (candidatos a expressão multipalavra). Alterados: nenhum. Substituídos: nenhum.
Impacto:
- Fluxos: nenhum. O `run_all.py` não muda e não chama a entrada nova.
- Estados: nenhum.
- Telas: o `run_extras.py` ganha `--what expressoes`, e o `--top` e o `--min-freq` ganham o uso nos candidatos. O console mostra os caminhos, o número de bigramas e de trigramas, `>>> AVISO` sem candidato na frequência mínima e o aviso de que a lista é vocabulário do corpus a revisar. O `report.html` não muda.
- Dados: com a entrada nova, a pasta `extras/` ganha o `expressoes_candidatas.csv`, o `expressoes_candidatas.txt` e o manifesto `manifesto_extras_expressoes_candidatas.json`. Os candidatos são vocabulário do corpus e ficam na pasta de saída, fora do Git. Nenhum arquivo que já existia muda, e as saídas do `run_all.py` no `corpus_synth` ficam iguais.
- Testes: `tests/test_expressoes.py` cobre RN-29 contra o fixture do R `tests/fixtures/expressoes` (igualdade a 1e-10 linha a linha e na ordem, cálculos à mão, ausência dos pares que atravessam quebra ou UCE, `n_uce` com repetição na mesma UCE, ordem com a entrada embaralhada e com cada chave de desempate isolada, NFC contra NFD, seleção com `--min-freq` 2 e 3 e `--top`, formato do CSV com zero negativo e releitura do TXT pelo `load_expressions`), a quebra em pontuação, reticências, número e marcador de anonimização, e a igualdade dos tokens com o `Uce.tokens` no `corpus_synth` e no fixture do lema. `tests/test_run_extras.py` cobre a entrada nova sobre a preparação do `corpus_synth` (CSV e TXT iguais aos da função pura, TXT relido igual ao CSV, expressão do estudo que chega fundida, console só com contagens, mesmos bytes em duas rodadas, manifesto com `min_freq` e dicionário em uso) e sobre corpora inventados (CSV escrito à mão com borda em palavra vazia, "febre. Dor" sem o bigrama febre dor, marcador `anonmae` fora do CSV, do TXT e da releitura).
- IA: nenhum.
- Requisitos vizinhos: RN-25 (as fórmulas e o `g2_tabela` são os da rede de n-gramas, sem mudança, sobre outra sequência). RN-11 (o estado ativo de cada token é o do `is_active`). RN-10 (o CSV e o TXT trazem só vocabulário, fora do Git). RNF-01 (sem sorteio e sem data, os bytes se repetem).
Diagramas refeitos: arquitetura (`expressoes.py` com RN-29, fora do `run_all`).

## v1.17, 2026-12-15
Origem: especificação 1.0.0, seção 4, Bloco 4, item B4-3: associações de palavra-chave por G2.
Criados: RN-28 (associações de palavra-chave por G2). Alterados: RNF-08 (associações sem `--query`, com mais de 6 termos, sem termo na matriz ou com dois focos no mesmo nome de arquivo entram entre os erros esperados). Substituídos: nenhum.
Impacto:
- Fluxos: nenhum. O `run_all.py` não muda e não chama a entrada nova.
- Estados: nenhum.
- Telas: o `run_extras.py` ganha `--what associacoes`, e o `--query`, o `--top` e o `--min-freq` ganham o uso nas associações. O console mostra o caminho de cada CSV, o número de colocados e os 10 de maior `g2`, mais `>>> AVISO` para termo fora da matriz, termo repetido e foco sem colocado. Consulta inválida sai com "ERRO: ..." e código 2. O `report.html` não muda.
- Dados: com a entrada nova, a pasta `extras/` ganha um `associacoes_<foco>.csv` por foco, só com formas e números, e um manifesto por foco, `manifesto_extras_associacoes_<foco>.json`, com o mesmo nome do CSV. Nenhum arquivo que já existia muda, e os manifestos dos outros subcomandos ficam com os mesmos parâmetros.
- Testes: `tests/test_associacoes.py` cobre RN-28 contra o fixture do R `tests/fixtures/associacoes` (igualdade a 1e-10, conferência pelo `scipy.stats.power_divergence`, cálculo à mão, ordem com as colunas invertidas, empate com sinal e com forma em NFD, filtro, corte e formato do CSV, com o zero negativo). `tests/test_run_extras.py` cobre a entrada nova sobre a preparação do `corpus_synth` (CSV igual ao da função pura, resolução do termo pelo sinônimo, pela NFD, pela expressão do estudo e pelo lema do dicionário, manifesto de cada foco atualizado pela segunda chamada, aviso do termo fora da matriz, erros da consulta antes do dicionário, mesmos bytes em duas rodadas, corpus não relido, parâmetros do manifesto de cada subcomando).
- IA: nenhum.
- Requisitos vizinhos: RN-25 (a conta do `g2` é o `g2_tabela` da rede de n-gramas, sem mudança). RN-15 (os termos são resolvidos como no KWIC). RN-10 (o CSV não traz texto do corpus). RNF-01 (sem sorteio e sem data no CSV, os bytes se repetem).
Diagramas refeitos: arquitetura (`associacoes.py` com RN-28, fora do `run_all`).

## v1.16, 2026-12-15
Origem: especificação 1.0.0, seção 4, Bloco 4, item B4-2: corpus colorido por classe em HTML.
Criados: RN-27 (corpus colorido por classe). Alterados: RNF-08 (corpus colorido sem o `chd/chd_classes.csv` ou com coluna faltando num CSV que ele lê entra entre os erros esperados). Substituídos: nenhum.
Impacto:
- Fluxos: nenhum. O `run_all.py` não muda e não chama a entrada nova.
- Estados: nenhum.
- Telas: o `run_extras.py` ganha `--what corpus_colorido`. O console mostra o caminho, o total de UCEs, a contagem por selo e um `>>> AVISO` de que o arquivo contém o texto do corpus, mais um `>>> AVISO` quando falta o `rotulos_classes.csv` e um com o número de UCEs quando o `chd_classes.csv` parece de outra preparação (UCE ausente do `uce_meta.csv` ou `n_tokens` diferente). Sem o `chd_classes.csv`, ou com coluna faltando num CSV lido, sai com "ERRO: ..." e código 2. O aviso do `run_doctor.py` para a pasta de saída dentro do repositório e fora do `.gitignore` passa a citar também o `extras/corpus_colorido.html`. O `report.html` não muda.
- Dados: com a entrada nova, a pasta `extras/` ganha o `corpus_colorido.html`, que traz o texto do corpus e fica fora do Git (RN-10), e o manifesto `manifesto_extras_corpus_colorido.json`. Nenhum arquivo que já existia muda, e as saídas do `run_all.py` no `corpus_synth` ficam iguais.
- Testes: `tests/test_corpus_colorido.py` cobre RN-27 num fixture inventado de 7 UCEs (texto com `<`, `&` e aspas, classe 0, UCE fora da matriz, classe 12), relendo o HTML com o `html.parser`, e o contraste da paleta pela fórmula da WCAG. `tests/test_run_extras.py` cobre a entrada nova sobre a preparação do `corpus_synth` (texto e selo UCE por UCE, ordem do `uce_meta.csv` diferente da alfabética, rótulo de cada classe na legenda, variáveis da UCI, console sem texto de UCE, manifesto sem ler o dicionário, mesmos bytes em duas rodadas, gravação com LF, erro sem a CHD e com coluna faltando, aviso sem os rótulos e avisos de CHD de outra preparação). `tests/test_doctor.py` cobre a mensagem nova.
- IA: nenhum.
- Requisitos vizinhos: RN-10 (o HTML traz texto do corpus e fica só na pasta de saída). RN-26 (a legenda lê o `rotulos_classes.csv` sem mudá-lo). RNF-01 (sem sorteio e sem data, os bytes se repetem). RNF-06 (o manifesto não traz texto do corpus).
Diagramas refeitos: arquitetura (`corpus_colorido.py` com RN-27, fora do `run_all`).

## v1.15, 2026-12-15
Origem: especificação 1.0.0, seção 4, Bloco 4, item B4-1: rótulo de classe pelos termos de maior qui-quadrado.
Criados: RN-26 (rótulo sugerido das classes da CHD). Alterados: nenhum. Substituídos: nenhum.
Impacto:
- Fluxos: o `run_all.py` não muda, e o `run_chd.py` que ele chama passa a gravar o `chd/rotulos_classes.csv`.
- Estados: nenhum.
- Telas: o console do `run_chd.py` ganha um `>>> AVISO` por classe sem forma positiva que entre no rótulo. Sem opção nova na linha de comando. O `report.html` ganha, na seção da CHD e antes das palavras características, a tabela "Rótulos sugeridos das classes" com a nota de que o rótulo é sugestão a revisar.
- Dados: a pasta `chd/` ganha o `rotulos_classes.csv` (`classe;n_uce;rotulo;termos`). O `characteristic_terms.csv`, o `chd_classes.csv`, o `typical_segments.csv`, o dendrograma e o `comparison.json` não mudam, e o cálculo do qui-quadrado e o corte de 3,84 ficam como estavam. O `report.html` muda pela tabela nova.
- Testes: `tests/test_reinert.py` compara o qui-quadrado, o sinal e as contagens do perfil com o fixture `tests/fixtures/chd_perfil`, gerado pelo `new.build.prof` do IRaMuTeQ 0.8a7, sem R. `tests/test_rotulos.py` cobre o filtro, a ordem, o desempate em NFC, os limites de 3 e 10 formas, a classe sem rótulo, a classe 0 e a `ChdError` de classe sem contagem. `tests/test_run_chd.py` cobre o arquivo com e sem divisão e o aviso. `tests/test_report.py` cobre a tabela.
- IA: nenhum.
- Requisitos vizinhos: RN-03 (o rótulo lê o perfil da CHD sem mudá-lo). RNF-01 (o rótulo não sorteia e o desempate é fixo). RNF-03 (a referência é o `chdfunct.R` do oficial, externo ao código do pipeline).
Diagramas refeitos: arquitetura (`rotulos.py` com RN-26).

## v1.14, 2026-12-15
Origem: especificação 1.0.0, seção 4, Bloco 3, item B3-5: redes de bigramas e trigramas com índice de associação.
Criados: RN-25 (rede de n-gramas com PMI e G2). Alterados: RNF-08 (rede de n-gramas com `--n` fora de 2 e 3 ou com `--indice g2` em trigramas entra entre os erros esperados). Substituídos: nenhum.
Impacto:
- Fluxos: nenhum. O `run_all.py` não muda e não chama a entrada nova.
- Estados: nenhum.
- Telas: o `run_extras.py` ganha `--what ngram_net`, `--indice {frequencia,pmi,g2}` (padrão `frequencia`) e `--min-freq` (inteiro a partir de 1, padrão 2), e o `--top` passa a valer também para a rede (padrão 30). Com a entrada nova, o console mostra os caminhos e os 12 primeiros n-gramas com o valor do índice, ou um `>>> AVISO` quando nenhum n-grama chega à frequência mínima. `--n` fora de 2 e 3 ou `g2` em trigramas sai com "ERRO: ..." e código 2. O `report.html` não muda.
- Dados: com a entrada nova, a pasta `extras/` ganha `ngram_net_n<n>_<índice>.csv`, `.png` e o manifesto `manifesto_extras_ngram_net_n<n>_<índice>.json`. Nenhum arquivo que já existia muda: o `do_ngrams` não foi tocado, e as opções novas ficam fora do manifesto dos outros subcomandos.
- Testes: `tests/test_ngramas_rede.py` cobre RN-25 contra o fixture `tests/fixtures/ngramas`, sem R, o `g2` à mão, a ligação com o `extras.ngram_counts`, a seleção, o desempate e as arestas. `tests/test_run_extras.py` cobre a entrada nova, as frequências iguais às do `--what ngrams`, os bytes iguais em duas rodadas, a rede vazia, os erros e o manifesto. `tests/test_errors.py` cobre a `NgramaError`.
- IA: nenhum.
- Requisitos vizinhos: RN-11 (a sequência usa o mesmo estado do lema da preparação). RN-17 (o `--top` do heatmap não muda). RNF-01 (o PNG usa layout e semente fixos). RNF-03 (a referência é um laço explícito em R, externo ao código do pipeline). RNF-06 (o manifesto registra `indice` e `min_freq` só no `ngram_net`).
Diagramas refeitos: arquitetura (`ngramas_rede.py` com RN-25, fora do `run_all`).

## v1.13, 2026-12-15
Origem: especificação 1.0.0, seção 4, Bloco 3, item B3-4: janela deslizante, centralidades, Pajek e GraphML da similitude.
Criados: RN-22 (coocorrência por janela), RN-23 (centralidades), RN-24 (exportação em Pajek e GraphML). Alterados: RNF-08 (`--janela` com índice que não a coocorrência, ou sem o `prepared.json`, entra entre os erros esperados). Substituídos: nenhum.
Impacto:
- Fluxos: nenhum. O `run_all.py` segue chamando a similitude com os mesmos argumentos e não passa o `--janela`.
- Estados: nenhum.
- Telas: o `run_simi.py` ganha o `--janela N` (inteiro a partir de 1, desligado por padrão). Com ele, o console ganha a linha "Coocorrência por janela de N posições na UCE." (no singular com N = 1) e os avisos do corpus que o `run_lda.py` já imprime ao reler o corpus. `--janela` com outro índice, ou sem o `prepared.json`, sai com "ERRO: ..." e código 2, e `--janela 0` para no `argparse`. Com os padrões o console não muda. O `report.html` ganha, na seção da similitude, a linha "Formas de maior intermediação" (até cinco formas de intermediação positiva) e, com a janela, o trecho "janela de N posições" (no singular com N = 1) nas opções da similitude e da rede da palavra, com aviso quando a rede da palavra tem outra janela.
- Dados: com os padrões, a pasta `simi/` ganha o `simi_centralidades.csv`, o `simi_graph.net` e o `simi_graph.graphml`, e nenhum arquivo que já existia muda de conteúdo: no `corpus_synth` preparado com `config_med/stopwords.txt`, o `run_simi.py --top 80 --layout fa2` deste PR e o da base `cb5de40` dão o mesmo console e os mesmos `simi_nodes.csv`, `simi_edges.csv`, `simi_edges_r.csv`, `_sim_matrix.csv`, `simi_comparison.json`, `simi_sensibilidade.json`, `simi_sensibilidade_formas.csv`, GEXF e PNG, e o `manifesto_simi.json` difere só no commit e na data. Duas rodadas dão os três arquivos novos iguais byte a byte. Com o `--janela`, o peso da aresta passa a ser a contagem por janela (a coluna `coocorrencia` continua a co-presença por UCE), e a árvore, as comunidades e o PNG mudam: com `--janela 3`, a árvore tem peso total 686, contra 629 da co-presença. O `simi_comparison.json`, o manifesto da etapa e o json da rede da palavra ganham `janela`, e o manifesto registra o dicionário em uso.
- Testes: `tests/test_similitude_janela.py` cobre RN-22 contra o fixture `janela_*`, sem R. `tests/test_similitude_centralidades.py` cobre RN-23 contra o fixture `cent_*`, sem R e sem python-igraph, grafos de 1, 2 e 3 formas e o empate do maior autovalor entre componentes. `tests/test_similitude_exportacao.py` cobre RN-24, reabrindo os arquivos com o networkx. `tests/test_similitude.py` cobre a contagem por janela como peso. `tests/test_run_simi.py` cobre o `--janela`, os seus erros, a leitura da sequência a partir de uma pasta preparada, a janela de ponta a ponta a partir do texto (com `--uce-size` fora do padrão e lema de estado decidido pela primeira forma), os três arquivos novos e o console sem mudança. `tests/test_report.py` cobre a linha da intermediação e a janela nas opções.
- IA: nenhum.
- Requisitos vizinhos: RN-06 (o índice padrão segue a co-presença por UCE, e a janela é opção). RN-11 (a sequência relida usa o mesmo estado do lema da preparação). RN-19 (árvore, grafo completo e limiar seguem sobre a matriz da janela, e as centralidades e a exportação usam o grafo escolhido). RN-20 (a rede da palavra usa a matriz da janela e registra a opção). RNF-01 (os arquivos novos não dependem de sorteio nem de layout). RNF-03 (a referência é o igraph do R, externa ao código do pipeline). RNF-06 (o manifesto registra a janela só quando pedida).
Diagramas refeitos: arquitetura (`similitude_janela.py` com RN-22, `similitude_centralidades.py` com RN-23 e `similitude_exportacao.py` com RN-24).

## v1.12, 2026-12-15
Origem: especificação 1.0.0, seção 4, Bloco 3, item B3-3: rede de uma palavra e sensibilidade das comunidades da similitude.
Criados: RN-20 (rede de uma palavra), RN-21 (sensibilidade das comunidades). Alterados: RNF-08 (forma do `--palavra` fora da matriz ou do `--top` entra entre os erros esperados). Substituídos: nenhum.
Impacto:
- Fluxos: nenhum. O `run_all.py` segue chamando a similitude com os mesmos argumentos e não passa o `--palavra`.
- Estados: nenhum.
- Telas: o `run_simi.py` ganha o `--palavra FORMA`, com a forma passada a NFC. Forma fora da matriz ou do `--top` sai com "ERRO: ..." e código 2, e o oficial acrescenta a forma às colunas e segue. Com a palavra, o console ganha a linha da rede da palavra (vizinhos, grau e força) ou um `>>> AVISO` quando a forma não tem associação. Com os padrões o console não muda. O `report.html` ganha, na seção da similitude, a subseção "Sensibilidade das comunidades" (tabela curta e formas instáveis, ou a nota do edge betweenness) sempre que há comunidades, e uma subseção por rede de uma palavra quando há, com as opções dela por extenso (inclusive o número de formas do `--top`) e aviso quando diferem das da rede padrão ou quando a forma não está na rede padrão.
- Dados: com os padrões, a pasta `simi/` ganha o `simi_sensibilidade.json` e o `simi_sensibilidade_formas.csv`, e nenhum arquivo que já existia muda de conteúdo: no `corpus_synth` preparado com `config_med/stopwords.txt`, o `run_simi.py --top 80 --layout fa2` deste PR e o da base `a7ab171` dão o mesmo console e os mesmos `simi_nodes.csv`, `simi_edges.csv`, `simi_edges_r.csv`, `simi_comparison.json`, GEXF e PNG, e o `manifesto_simi.json` difere só no commit e na data. Os 20 reinícios dão NMI médio 0,9705 e ARI médio 0,9459, e 11 formas mudam de comunidade em algum reinício. Quatro delas mudam pela fusão da comunidade inteira com outra, que conta como mudança das formas da comunidade sem par. O empate do pareamento é resolvido pela menor forma de cada comunidade, sem depender dos rótulos. Com o `--palavra`, a pasta ganha os arquivos `simi_palavra_<nome>.*`, e o manifesto da etapa ganha `palavra`. A partição escolhida e o `simi_comparison.json` não mudam.
- Testes: `tests/test_similitude_sensibilidade.py` cobre RN-21 contra o fixture `sens_*` sem R e sem python-igraph, e a modularidade de cada reinício contra o python-igraph quando ele existe. `tests/test_similitude_palavra.py` cobre RN-20 contra o fixture `pal_*`, sem R e sem python-igraph. `tests/test_similitude.py` cobre os reinícios guardados fora do `summary`. `tests/test_run_simi.py` cobre os arquivos novos, o console sem mudança, o `--palavra` e os seus erros. `tests/test_manifesto_etapas.py` cobre a palavra no manifesto. `tests/test_report.py` cobre as duas subseções.
- IA: nenhum.
- Requisitos vizinhos: RN-07 (a partição escolhida não muda, e a sensibilidade só lê os reinícios). RN-18 (a rede da palavra segue a regra de positividade). RN-19 (a rede da palavra usa o grafo, o limiar e as comunidades escolhidos). RNF-01 (os reinícios seguem com as sementes 0 a 19). RNF-03 (a referência é o igraph do R, externa ao código do pipeline). RNF-06 (o manifesto registra a palavra só quando pedida).
Diagramas refeitos: arquitetura (`similitude_palavra.py` com RN-20 e `similitude_sensibilidade.py` com RN-21).

## v1.11, 2026-12-15
Origem: especificação 1.0.0, seção 4, Bloco 3, item B3-2: opções de seleção da similitude.
Criados: RN-19. Alterados: RN-06 (a árvore máxima passa a ser o grafo padrão, com o grafo completo e o limiar em RN-19), RN-07 (o Louvain passa a ser o algoritmo padrão, sobre o grafo desenhado, com o edge betweenness em RN-19), RNF-08 (limiar da similitude que não deixa forma no grafo entra entre os erros esperados). Substituídos: nenhum.
Impacto:
- Fluxos: nenhum. O `run_all.py` segue chamando a similitude com os padrões e não passa as opções novas.
- Estados: nenhum.
- Telas: o `run_simi.py` ganha `--grafo`, `--comunidades` e `--seuil`, e a ajuda descreve o `--top`. Valor fora das escolhas, NaN ou infinito no limiar para no `argparse` com código 2. Limiar que não deixa forma no grafo sai com "ERRO: ..." e código 2. Com o limiar, o console lista as formas tiradas e avisa com `>>> AVISO` quando o limiar é ignorado. Com opção fora do padrão, o `report.html` ganha a linha "Opções da similitude", a do aviso do limiar e, no edge betweenness, a da modularidade. Com os padrões o console e o `report.html` não mudam.
- Dados: com os padrões, as saídas da similitude no `corpus_synth` ficam iguais, bit a bit (`simi_comparison.json`, CSV, GEXF, PNG e manifesto da etapa, conferidos contra a rodada do B3-1). O `--top` segue com a seleção de antes (`argsort` do numpy, não estável). A troca por ordenação estável foi feita e desfeita no B3-2, porque mudou a pasta `simi/` do corpus do estudo, e ficou como proposta pendente para o Dr. Wilson. Com opção fora do padrão, o `simi_comparison.json` ganha `grafo`, `comunidades`, `seuil`, `seuil_warning` e `seuil_removed_forms`, e o manifesto da etapa ganha `grafo`, `comunidades` e `seuil`.
- Testes: `tests/test_similitude.py` cobre o grafo completo, o limiar, o edge betweenness e a seleção do `--top` sem empate no corte (o empate fica documentado, sem regra fixada), e confere sem R o edge betweenness, o empate de modularidade no corte e o limiar contra o fixture do R, inclusive a partir de matrizes de índice com o grafo montado como o `do.simi`. `tests/test_run_simi.py` cobre as opções na linha de comando e no json. `tests/test_manifesto_etapas.py` cobre o manifesto com e sem as opções. `tests/test_report.py` cobre a linha das opções. `tests/test_argtypes.py` cobre o `finite_float`. `tests/test_doctor.py` deixa de fora o `r/simi_edge_betweenness_reference.R`, que só regenera o fixture.
- IA: nenhum.
- Requisitos vizinhos: RN-18 (o grafo completo segue a regra de positividade da árvore). RNF-01 (o edge betweenness não sorteia). RNF-03 (a referência é o igraph do R, externa ao código do pipeline). RNF-06 (o manifesto registra as opções fora do padrão).
Diagramas refeitos: arquitetura (`similitude.py` com RN-19).

## v1.10, 2026-12-15
Origem: especificação 1.0.0, seção 4, Bloco 3, item B3-1: índices de associação da similitude e binomial em três índices (seção 10, decisão 3).
Criados: RN-18. Alterados: RN-06 (o índice de coocorrência passa a ser o padrão, e os demais ficam em RN-18), RNF-08 (índice de associação desconhecido entra entre os erros esperados). Substituídos: nenhum.
Impacto:
- Fluxos: nenhum. O `run_all.py` segue chamando a similitude com `--index cooccurrence`.
- Estados: nenhum.
- Telas: o `--index` do `run_simi.py` aceita 31 nomes, e a ajuda lista todos. Nome desconhecido sai com "ERRO: ..." e código 2, em vez da mensagem do `argparse`. Com o `binomial` e o `binomial_z`, o console ganha uma linha `>>> AVISO` quando algum par entra no aviso, e o `report.html` ganha a mesma linha abaixo do nome do índice. Com os demais índices o `report.html` não muda.
- Dados: com o índice padrão e com os quatro índices anteriores (`jaccard`, `dice`, `cosine` e `phi`), as saídas ficam iguais, bit a bit na matriz do índice. Os índices novos dão outra matriz de similaridade, outra árvore e outras comunidades. Nos índices novos, NaN vira 0, Inf vira o maior valor finito mais 1 (ou 0) e -Inf vira 0, como o oficial quando roda. Sem Inf, o oficial pararia com erro no -Inf (`maxmat` indefinido), e aqui o -Inf também vai a 0. Com o `binomial` e o `binomial_z`, o `simi_comparison.json` ganha `index_warning` e `binomial_saturated_pairs` ou `binomial_z_low_expected_pairs`. Com os demais índices o json não muda.
- Testes: `tests/test_similitude_indices.py` cobre RN-18 contra o fixture `tests/fixtures/similitude` (três matrizes, uma com 5000 UCEs, e o `binomial_z` refeito em R), sem R. `tests/test_report.py` cobre o aviso no relatório. `tests/test_run_simi.py` cobre o `--index` e o erro do nome desconhecido (RNF-08). `tests/test_errors.py` cobre a `SimilitudeError`. `tests/test_doctor.py` deixa de fora o `r/simi_indices_reference.R`, que só regenera o fixture.
- IA: nenhum.
- Requisitos vizinhos: RN-07 (as comunidades saem da árvore do índice escolhido, sem mudar o Louvain). RNF-03 (a referência é o R, externa ao código do pipeline. O `binomial_z` não existe no IRaMuTeQ, e a referência dele é a fórmula refeita em R no script do fixture). RN-10 (as matrizes do fixture são sintéticas). RNF-05 (o `proxy` não entra nas dependências checadas, porque só o script do fixture o usa).
Diagramas refeitos: arquitetura (`similitude_indices.py` com RN-18).

## v1.9, 2026-12-15
Origem: especificação 1.0.0, seção 4, Bloco 2, item B2-F: variantes do Acordo Ortográfico de 1990 no léxico NRC (adendo do orquestrador geral de 14/12/2026 e decisão do Dr. Wilson sobre a grafia lusitana de 15/12/2026).
Criados: nenhum. Alterados: RN-12. Substituídos: nenhum.
Impacto:
- Fluxos: nenhum. O `run_all.py` chama as mesmas etapas.
- Estados: nenhum.
- Telas: o console das emoções diz quantas palavras tem o léxico exportado e ganha uma linha com as variantes aplicadas (acrescentadas e substituídas), as já presentes, as originais fora do léxico, as grafias lusitanas tiradas e as palavras no casamento. O `report.html` não cita as variantes e só muda quando os números das emoções mudam.
- Dados: a tabela `labiialex_pipeline/variantes_acordo1990.csv` entra no pacote (24 linhas, 19 `acrescentar` e 5 `substituir`). Com o syuzhet 1.0.7, entram 19 variantes acrescentadas e 4 substituídas, a forma brasileira "distração" já estava no léxico e fica como estava, nenhuma original falta, saem as 5 grafias lusitanas, e as palavras no casamento passam de 5.228 a 5.246. As contagens de emoções sobem nos documentos que trazem as 23 grafias brasileiras novas e descem nos que trazem as 5 lusitanas. No `corpus_synth` nenhum token é uma das 48 grafias da tabela, e os números das emoções ficam iguais. O `emotions.json` ganha o bloco `variantes` (fonte, norma, SHA-256 do arquivo da tabela e as contagens), e o `sha256_normalizado` continua o do léxico exportado. O `emotions_auditoria_tokens.csv` ganha a coluna `variante_de`.
- Testes: `tests/test_emotions.py` cobre a leitura e a validação da tabela, a tabela versionada (linhas, tratamentos e regras), a aplicação ao léxico e a marca na auditoria. `tests/test_run_emotions.py` cobre a contagem com as variantes, o bloco do `emotions.json` e a coluna nova da auditoria. A conferência contra a referência do R segue sobre o léxico sem as variantes.
- IA: nenhum.
- Requisitos vizinhos: RNF-03 (a referência do R usa o léxico exportado, sem as variantes, e as palavras do fixture não estão na tabela). RN-10 (a tabela traz palavras do léxico, sem texto de corpus). RNF-02 (a aplicação não sorteia nada, e duas rodadas dão as mesmas saídas). P-02 (a tabela foi levantada no léxico do syuzhet 1.0.7, e outra versão do syuzhet pode deixar originais fora do léxico, contadas em `n_ausentes`).
Diagramas refeitos: arquitetura (`emotions.py` com a tabela de variantes).

## v1.8, 2026-12-15
Origem: especificação 1.0.0, seção 4, Bloco 2, item B2-E: sentimento, KWIC e LDA (defeitos D4, D10, D12, D13 e D20).
Criados: RN-14, RN-15, RN-16, RN-17. Alterados: nenhum. Substituídos: nenhum.
Impacto:
- Fluxos: nenhum. O `run_all.py` chama as mesmas etapas.
- Estados: nenhum.
- Telas: o console da LDA mostra o Jaccard e a estabilidade pelo pareamento um a um. O heatmap pode trocar uma forma na fronteira do corte quando há empate. O `report.html` não mostra o Jaccard da LDA e não muda.
- Dados: o `mean_topic_top_terms_jaccard` e o `topic_stability_jaccard` do `lda_comparison.json` ficam iguais ou menores, com as mesmas chaves. No `corpus_synth` preparado com `config_med/stopwords.txt`, com `--k 4 --level uce --stability`, passam de 0,75 a 0,6667 e de 0,829 a 0,796. O sentimento muda quando há negação antes de vírgula ou dois-pontos, expressão do estudo no texto ou léxico do usuário que contradiz a semente. No `corpus_synth` os escores por UCI e por UCE ficam iguais. O KWIC e a árvore de palavras mudam quando a consulta toca uma expressão. No `corpus_synth` as consultas comida e enjoo dão as mesmas linhas. O heatmap muda só no empate da fronteira: no `corpus_synth` com `--top 30`, oito formas empatam com 18 UCEs, e `fome` entra no lugar de `tratamento`. As linhas do heatmap seguem em ordem alfabética, como antes, porque o brief prevê mudança do heatmap só no empate.
- Testes: `tests/test_run_lda.py` cobre RN-16. `tests/test_sentiment.py`, `tests/test_run_sentiment.py` e `tests/test_corpus.py` cobrem RN-14. `tests/test_kwic.py`, `tests/test_extras.py`, `tests/test_corpus.py` e `tests/test_preprocess.py` cobrem RN-15. `tests/test_extras.py` e `tests/test_run_extras.py` cobrem RN-17. Os 18 xfail de D4, D10, D12, D13 e D20 saíram, e a suíte fica sem xfail.
- IA: nenhum.
- Requisitos vizinhos: RN-02 (KWIC, árvore e sentimento passam a usar as unidades da segmentação para fundir as expressões, sem mudar o corte). RN-01 (o tokenizador não muda, e sem expressões os tokens do KWIC são os mesmos). RNF-08 (a polaridade desconhecida do `--lexicon` segue parando com o número da linha). RNF-01 (as sementes da LDA não mudam).
Diagramas refeitos: arquitetura (`run_lda.py` com RN-16, `sentiment.py` com RN-14, `kwic.py` e `extras.py` com RN-15 e RN-17, `run_sentiment.py` entre as etapas).

## v1.7, 2026-12-15
Origem: especificação 1.0.0, seção 4, Bloco 2, item B2-C: saturação lexical (defeitos D5 a D9).
Criados: RN-13. Alterados: RNF-06 (os rótulos do `--ordem` entram no manifesto só como quantidade e SHA-256). Substituídos: nenhum.
Impacto:
- Fluxos: nenhum. O `run_all.py` não chama a saturação.
- Estados: nenhum.
- Telas: o console da saturação diz "após k grupos acumulados (último: <rótulo>)", deixa de chamar a ordem de cronológica, ganha as linhas `>>> AVISO` da variável ausente, das sementes ausentes (fora da matriz e abaixo do `--min-freq`) e da falha da CHD, e só cita a temática com `--thematic-k`. A figura chama a linha verde de "saturação estrutural (k grupos acumulados)" (ou "saturação combinada", quando só ela foi atingida) e só desenha a linha da temática com `--thematic-k`. O `report.html` não mostra a saturação e não muda.
- Dados: a ordem dos passos passa a ser a natural pelos números do rótulo. O `saturation_summary.json` troca `saturacao_lexical_cronologica` por `saturacao_estrutural` e `saturacao_combinada`, ganha `ordem_dos_grupos`, grava `null` em `saturacao_tematica_declarada` sem `--thematic-k` e grava `{}` nos dois campos de cobertura sem `--categorias`. A tabela ganha a coluna `chd_erro` e só tem colunas `cat_` com `--categorias`. No `corpus_synth` (variável `grupo` ausente, 12 documentos como grupos, ordem igual à anterior), os critérios não mudam: vocabulário em 10, Rand, Jaccard, estrutural e combinada em 12, e 6 de 10 ordens aleatórias saturam (mediana 10, de 7 a 12). Com as sementes antigas passadas por `--categorias`, a cobertura e a tabela ficam iguais às de antes, mais a coluna `chd_erro`. Um passo com falha da CHD, que antes contava como critério cumprido, agora quebra a sustentação.
- Testes: `tests/test_run_saturation.py` cobre RN-13, e os 15 xfail de D5 a D9 saíram. `tests/test_manifesto_etapas.py` cobre o arquivo de categorias e o `--ordem` no manifesto (RNF-06). `tests/test_preprocess.py` cobre o leitor de pares que os sinônimos e as categorias passam a dividir.
- IA: nenhum.
- Requisitos vizinhos: RNF-06 (o arquivo de `--categorias` entra no manifesto por nome e hash, sem caminho, como os demais arquivos de configuração, e o `--ordem` só como quantidade e hash). RN-10 (rótulo de grupo pode ser nome de documento ou de pessoa). RN-03 (a CHD de cada passo é a mesma, só a falha dela passa a ser registrada). RNF-01 (as ordens aleatórias seguem com semente fixa). RNF-08 (`--ordem` inválida, variável sem grupo válido, `--thematic-k` acima do número de grupos e arquivo de categorias inválido terminam com "ERRO: ..." e código 2).
Diagramas refeitos: arquitetura (`run_saturation.py` com RN-13).

## v1.6, 2026-12-14
Origem: especificação 1.0.0, seção 4, Bloco 2, item B2-B: robustez das saídas (defeitos D2, D3, D11, D14 a D19, D21, D22 e D23).
Criados: RNF-07, RNF-08. Alterados: RN-11, RNF-05. Substituídos: nenhum.
Impacto:
- Fluxos: o `run_all.py` repassa `--text-column` à preparação e `--stopwords`, `--synonyms` e `--expressions` também à checagem.
- Estados: nenhum.
- Telas: o título da seção do KWIC no `report.html` tira o modo lema do nome do arquivo e marca o modo exato como "(forma exata)". As marcas do eixo vertical do `dendrogram.png` mostram a ordem da divisão, com 1 na raiz. O console das etapas que releem o corpus ganha o aviso do corpus mudado, e a LDA o aviso do R sem saída.
- Dados: com o D23, as 35 formas da classe `adj ` do dicionário padrão saem da matriz, e as 17 de `conj` e a de `pro_int` passam da chave 2 para a 0, sem mudar de estado. No `corpus_synth` nenhuma delas aparece, e o `dtm.csv`, o `forms.csv` e os números das etapas ficam iguais. O CSV do KWIC passa de `kwic_<termo>.csv` a `kwic_<termo>_<modo>.csv`, com o mesmo conteúdo, e o manifesto dele de `manifesto_kwic_<termo>.json` a `manifesto_kwic_<termo>_<modo>.json`. O termo do KWIC e da árvore de palavras entra em NFC no nome do CSV e do manifesto. O `prepared.json` ganha `text_column` e `corpus_sha256`. O `checagem_ambiente.json` ganha uma linha OK por arquivo de configuração do estudo. A planilha preparada com `--text-column` passa a ser relida pela coluna escolhida.
- Testes: `tests/test_lexique.py` e `tests/test_corpus.py` cobrem RN-11 (chave 0). `tests/test_doctor.py` e `tests/test_run_all.py` cobrem RNF-05. `tests/test_run_prepare.py`, `tests/test_manifesto.py` e `tests/test_corpus.py` cobrem RNF-07. `tests/test_errors.py`, `tests/test_argtypes.py`, `tests/test_preprocess.py`, `tests/test_run_prepare.py` e `tests/test_run_sentiment.py` cobrem RNF-08. Os xfail de D2, D3 (LDA), D11 (separador e polaridade), D14 a D19, D21, D22 e D23 saíram.
- IA: nenhum.
- Requisitos vizinhos: RNF-06 (o manifesto do KWIC e o da árvore de palavras seguem a regra do nome do arquivo, e o modo exato não sobrescreve o do modo lema). RN-10 (os hashes do corpus não trazem texto). RNF-02 (duas rodadas seguem iguais).
Diagramas refeitos: arquitetura (RNF-07 no `corpus.py` e no `manifesto.py`).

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
