# Requisitos

Versão do catálogo: 1.3

Este catálogo é reduzido, a linha de base da especificação 1.0.0 (B0-4). Traz só as premissas, as regras de negócio de método (RN) e os requisitos não funcionais de reprodutibilidade e conferência (RNF). Não há requisito funcional (RF) de cada script nem requisito de IA (RIA), porque o pipeline não usa IA. O primeiro RIA entra com o Bloco 6.

Fluxo e estados ficam de fora por decisão do Dr. Wilson de 14/12/2026. Por isso a conferência roda com a opção `--reduzido`, em que só o diagrama de arquitetura é obrigatório:

```
python3 ~/.claude/skills/requisitos-vivos/conferir_requisitos.py <raiz> --reduzido
```

A integração contínua não chama o script, porque a skill fica fora do repositório. A situação `ativo` quer dizer requisito vigente, não implementado. Quem prova a implementação é o teste. Cada arquivo de teste que prova um requisito cita o ID num comentário de cabeçalho, e a função que prova o cita no começo da docstring. A regra de entrada nova no registro de mudanças está em `MUDANCAS.md`.

## Premissas
| ID | Texto | Situação | Verificação | Origem |
|---|---|---|---|---|
| P-01 | O pipeline roda em Python 3.12 ou superior, em macOS e Linux. A integração contínua usa o Python 3.12. | ativo | | spec 1.0.0, seção 1. README.md, seção Instalação. `.github/workflows/testes.yml` |
| P-02 | A conferência externa usa R 4.4.3 com os pacotes ca 0.71.1 e textometry 0.1.7, as versões que geraram os fixtures de `tests/fixtures/synth`. | ativo | | `.github/workflows/referencia-r.yml`. `tests/fixtures/synth/README.md` |
| P-03 | Os Rscripts do IRaMuTeQ 0.8a7 (entre eles o CHD.R) e os dicionários ficam fora do repositório e não são redistribuídos. O pipeline os acha pelas variáveis `LABIIALEX_RSCRIPTS` e `LABIIALEX_DICT`. | ativo | | README.md, seção Instalação. `SETUP_DICIONARIOS.md` |

## Requisitos funcionais
| ID | Texto | Situação | Verificação | Origem |
|---|---|---|---|---|

## Requisitos não funcionais
| ID | Texto | Situação | Verificação | Origem |
|---|---|---|---|---|
| RNF-01 | Todo sorteio do pipeline usa semente fixa. Os testes provam a repetição da saída da similitude (Louvain), do layout ForceAtlas2, do GEXF e da nuvem de palavras. A repetição das demais etapas se confere em RNF-02. | ativo | teste | spec 1.0.0, seção 3, princípio 2. README.md, seções Comunidades da similitude e Limitações conhecidas |
| RNF-02 | Duas rodadas do `run_all.py` com a mesma entrada dão saídas idênticas. Confere-se rodando o `run_all.py` duas vezes no `corpus_synth` e comparando as pastas de saída, como pede o critério 3 da seção 6 da especificação. Entre máquinas ou versões de numpy não há garantia byte a byte. | ativo | manual | spec 1.0.0, seção 3, princípio 2, e seção 6, critério 3. README.md, seção Limitações conhecidas |
| RNF-03 | Todo método novo tem um teste que compara o resultado com uma referência independente (pacote R ou fórmula publicada) em fixture versionado. O revisor do PR confere se o teste existe e se a referência é externa ao código do pipeline. | ativo | manual | spec 1.0.0, seção 3, princípio 3, e seção 6, critério 4 |
| RNF-05 | O `run_all.py` checa o ambiente antes de abrir o corpus: versões do Python e do R, pacotes, dicionários e paridade numérica com o R sobre o fixture sintético. A paridade confere que o R do computador reproduz as saídas de ca e textometry gravadas no fixture sintético (`tests/test_r_reference.py`, pulado sem R). Falha da checagem fora do R, paridade divergente ou erro do R também param a rodada, e nenhuma etapa roda. Sem R, segue só em Python, com aviso. O resultado fica em `checagem_ambiente.json`. | ativo | teste | spec 1.0.0, seção 3, princípios 1 e 2. README.md, seção Conferir o ambiente antes de analisar. `labiialex_pipeline/preflight.py`. `r/afc_reference.R`. `r/specif_reference.R` |
| RNF-06 | Cada etapa grava, na pasta da sua saída, um manifesto (`manifesto_<etapa>.json`), e o `run_all.py` grava o `manifesto.json` da raiz, com a lista das etapas. O manifesto traz os parâmetros efetivos, o commit do Git, as versões do Python, dos pacotes e do R, e o SHA-256 do corpus, do dicionário e dos arquivos de configuração. Do `lexique` traz também o hash normalizado (sem CR, sem linhas vazias, linhas únicas em ordem de bytes) e a origem, quando o hash é conhecido. O manifesto não traz texto do corpus nem caminho de pasta, e duas rodadas com a mesma entrada gravam manifestos iguais, salvo `data`, `commit` e `commit_sujo` (RNF-02). Quando uma etapa lê uma pasta preparada cujo `lexique` tem hash normalizado diferente do registrado em `manifesto_prepare.json`, ou que não tem esse manifesto, a etapa avisa no console e no campo `avisos` e a rodada segue. | ativo | teste | spec 1.0.0, seção 4, Bloco 1, B1-2. README.md, seção Manifesto da rodada. `labiialex_pipeline/manifesto.py`. `tests/test_manifesto.py`. `tests/test_manifesto_etapas.py` |

## Regras de negócio
| ID | Texto | Situação | Verificação | Origem |
|---|---|---|---|---|
| RN-01 | A tokenização normaliza o texto em NFKC, passa para minúsculas, mantém as letras acentuadas, une palavras por sublinhado e trata hífen e apóstrofo como espaço. Descarta dígitos, escolha declarada desta reimplementação, porque o IRaMuTeQ os mantém. O teste caracteriza o comportamento do pipeline e não prova igualdade com o IRaMuTeQ. | ativo | teste | spec 1.0.0, seção 3, princípio 1. `labiialex_pipeline/tokenize.py`. README.md |
| RN-02 | A segmentação em UCE segue o `make_uces` do IRaMuTeQ 0.8a7 no modo padrão (`ucemethod` 1): alvo de 40 unidades, teto do alvo mais a folga do IRaMuTeQ, corte no melhor separador, e o último separador vence o empate. Os cortes coincidem com os congelados do `decouperlist` oficial. | ativo | teste | spec 1.0.0, seção 3, princípio 1. README.md, seção Segmentação em UCEs. `tests/fixtures/decouperlist` |
| RN-03 | A CHD de Reinert reproduz o `CHD.R` do IRaMuTeQ 0.8a7: mesma partição de 2 a 6 classes, mesmo desempate dos cortes e mesma seleção de classes do `find.terminales`. Os valores de referência estão gravados em `tests/fixtures/synth`. A igualdade entre o `CHD.R` do labiia_lex 1.0.9, que gerou esses valores, e o do IRaMuTeQ 0.8a7 foi conferida por hash fora do repositório. | ativo | teste | spec 1.0.0, seção 3, princípio 1. README.md, seções Seleção de classes da CHD e Estado de validação |
| RN-04 | A AFC reproduz o pacote ca 0.71.1: autovalores, inércia e coordenadas, a menos do sinal dos eixos. | ativo | teste | spec 1.0.0, seção 3, princípios 1 e 3. README.md, seção Estado de validação. `tests/fixtures/synth` |
| RN-05 | As especificidades reproduzem os escores do pacote textometry 0.1.7. | ativo | teste | spec 1.0.0, seção 3, princípios 1 e 3. README.md, seção Estado de validação. `tests/fixtures/synth` |
| RN-06 | A similitude usa o índice de coocorrência calculado sobre a matriz binária de presença por UCE e liga as formas pela árvore máxima, cujo peso total coincide com o do `igraph`. Nenhum teste prova o índice nem a árvore. Confere-se comparando o peso total da árvore com o do `igraph`, como o README descreve, quando o código dessa etapa muda. | ativo | manual | spec 1.0.0, seção 3, princípio 1. README.md, seções Correções aplicadas e Estado de validação. `labiialex_pipeline/similitude.py` |
| RN-07 | As comunidades da similitude saem do Louvain sobre a árvore máxima, com 20 reinícios de sementes fixas (0 a 19). Vale a partição de maior modularidade e, no empate, o primeiro reinício. | ativo | teste | README.md, seção Comunidades da similitude. `labiialex_pipeline/similitude.py` |
| RN-08 | O layout ForceAtlas2 usa gravidade forte: a força sobre cada nó é proporcional à distância dele ao centro (`gravity` vezes massa vezes posição, com massa igual a grau mais 1 e `gravity` igual a 1,0). Os testes provam a convergência e a repetição do layout, mas nenhum fixa o valor da gravidade. Confere-se lendo `labiialex_pipeline/layout.py` quando a função muda. | ativo | manual | spec 1.0.0, seção 3, princípio 1. README.md, seção Fluxo (Parte 4 com layout Gephi). `labiialex_pipeline/layout.py` |
| RN-09 | A distância de Labbé entre grupos segue o `distance-labbe.R` do IRaMuTeQ 0.8a7, portado para Python, com os limiares do script oficial: o numerador e o denominador usam limiares diferentes, e o port os mantém como estão. A versão 1.0.9 difere na linha 32 do script, e o pipeline segue a 0.8a7. O Dr. Wilson decidiu em 14/12/2026 manter os limiares do oficial (spec 1.0.0, seção 8). Com um grupo só não há par, e a etapa é pulada com aviso. | alterado em v1.1 | teste | spec 1.0.0, seções 3 (princípio 1) e 8. README.md, seção Distância de Labbé. `labiialex_pipeline/labbe.py`. `tests/fixtures/labbe` |
| RN-10 | [compliance] Nenhum texto de corpus real entra em teste, fixture, log, relatório de PR ou commit. Do corpus real saem só números, hashes e lemas de dicionário. Os fixtures são sintéticos, e a pasta `output/` fica fora do Git pelo `.gitignore`. Confere-se lendo o diff de cada PR e a lista de arquivos versionados. | ativo | manual | spec 1.0.0, seção 3, princípio 4. `tests/fixtures/synth/README.md`. `.gitignore` |
| RN-11 | O estado ativo ou suplementar é do lema, como no IRaMuTeQ 0.8a7: o lema do dicionário recebe a classe da primeira forma dele no corpus, na ordem das UCIs e do texto depois da tokenização e da fusão das expressões, e todas as formas do lema ficam com esse estado. Lema que começa e termina com sublinhado é suplementar. Forma fora do dicionário com a grafia de um lema entra nesse lema. O lema é o do dicionário, antes dos sinônimos. Os filtros do usuário (anonimização, expressão do usuário, tamanho mínimo, stopword, advérbio e forma desconhecida) valem por forma e vêm antes do estado do lema. Classe ausente do `key.cfg` segue o fallback por família, e não o act 0 do IRaMuTeQ. Com o dicionário padrão nenhum lema é misto. | ativo | teste | spec 1.0.0, seção 4, Bloco 1, B1-1. `corpus.py` do IRaMuTeQ 0.8a7, linhas 372 a 394, 755 a 768 e 1190 a 1199. README.md, seção Estado ativo ou suplementar pelo lema. `tests/fixtures/lema` |

## Requisitos de IA
| ID | Texto | Situação | Verificação | Origem |
|---|---|---|---|---|
