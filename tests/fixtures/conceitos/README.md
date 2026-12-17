# Fixture da análise de conceitos com dicionário manual

Estes arquivos congelam o que um script R com laço explícito calcula para a análise de conceitos (B5-2): dado um dicionário que leva lemas a conceitos, quantas vezes cada conceito ocorre e em quantas janelas deslizantes cada par de conceitos aparece junto. Servem de referência para o teste de igualdade exata em Python, que roda sem R. A entrada é sintética, com lemas e conceitos inventados para este fixture. Nenhum texto nem identificador de corpus real entra nesta pasta.

A definição é própria do projeto. A ideia (dicionário manual de palavra para conceito, janela deslizante dentro do segmento, par de conceitos com +1 por janela) vem do modo manual de `cca_analysis.py` do labiia_lex 1.20.1, reescrita sem copiar código. O IRaMuTeQ 0.8a7 não tem equivalente.

## Versões

Gerado em 15/12/2026 com R 4.4.3 (x86_64-apple-darwin20) e locale `en_US.UTF-8`. O script usa só o R base. Duas execuções seguidas dão arquivos idênticos (conferido com `shasum`).

SHA-256 dos arquivos desta geração:

| Arquivo | SHA-256 |
| --- | --- |
| `r/conceitos_reference.R` | `0c8d62de19f283aa4971fd20e57fd0ecf7158ced46a928a4d21372001f12f0e1` |
| `sequencias.csv` | `a047b9faa0c651dc4b30e1a7063ca88fc963a3f74a7dc2d89511266de8c1f65d` |
| `dicionario.csv` | `e50ddba725041ade44fba4c4b6dc10271830bd7611c1edb8bdc5bbc31aefd424` |
| `conceitos_r_j10.csv` | `89bd74a456b7b46a1f5feaa868d3af3bfcd2ebc340b16c74b48abe68ccd5ccd3` |
| `conceitos_r_j3.csv` | `8bd4045de0db45052be3ac0ec6d4bf1c1a2d9238c6f88e69fca8bc47f26ef674` |

## Como regenerar

A partir da raiz do repositório:

```
LC_ALL=en_US.UTF-8 /usr/local/bin/Rscript r/conceitos_reference.R
```

O script lê `sequencias.csv` e `dicionario.csv`, que ficam congelados como entrada, e reescreve `conceitos_r_j10.csv` e `conceitos_r_j3.csv`. Termina com a linha `CONCEITOS_REFERENCE_OK`. Os tamanhos de janela estão na constante `JANELAS` no topo do script. Aceita uma pasta de fixture como argumento.

## Arquivos de entrada

| Arquivo | Conteúdo |
| --- | --- |
| `sequencias.csv` | `uce_id;posicao;lema`, um lema ativo por linha, na ordem do texto, com `posicao` de 1 a n em cada UCE. 16 UCEs (`CON01__uce0000` a `CON01__uce0015`) de 3 a 15 lemas, 130 linhas no total. 12 lemas inventados com acento ou sem. |
| `dicionario.csv` | `conceito;lema`, uma linha por par. 5 conceitos e 7 lemas. `âncora` tem dois lemas que aparecem (`brisa`, `cálice`). `dínamo` tem dois lemas, dos quais `quásar` nunca aparece nas sequências. |

O cabeçalho do dicionário do fixture é `conceito;lema` porque o teste da função pura trabalha com lemas já resolvidos. O arquivo do usuário no `run_extras.py` tem o cabeçalho `conceito;termo`, e a resolução do termo para lema fica fora deste fixture.

Os conceitos em ordem de ponto de código (a ordem de `sorted` do Python sobre a string NFC) são `bússola`, `cântaro`, `dínamo`, `âncora`, `éter`. `âncora` (U+00E2) vem depois de `dínamo` e antes de `éter` (U+00E9). Em ordem de localidade `âncora` viria primeiro, então o fixture distingue as duas ordens.

## Regra da janela

Uma UCE é uma sequência de n lemas ativos, na ordem do texto. Todo lema ocupa uma posição, tenha ou não conceito. Para um tamanho de janela w:

- Se n >= w, as janelas começam nas posições 1, 2, ..., n - w + 1 (início deslizando de 1 em 1). A janela que começa em i cobre as posições i a i + w - 1. Há n - w + 1 janelas.
- Se n < w, há uma janela só, que cobre as posições 1 a n.
- A janela não atravessa UCE. O fim de uma UCE não se junta ao começo da seguinte.

Em cada janela vale o conjunto dos conceitos presentes. Um conceito que aparece várias vezes na janela, com o mesmo lema ou com lemas diferentes, conta uma vez. Cada par de conceitos distintos presentes na janela ganha 1. O valor `janelas` de um par é a soma desses +1 sobre todas as janelas de todas as UCEs. Um conceito nunca forma par consigo mesmo.

Dois lemas a uma distância de d posições (posição final menos posição inicial) cabem juntos em alguma janela de tamanho w quando d <= w - 1. A UCE `0010` tem conceitos nas posições 1 e 11 (d = 10, janela 10) e não forma par. A UCE `0011` tem conceitos nas posições 2 e 11 (d = 9) e forma par, numa janela só.

## Arquivos de saída

Formato de `conceitos_r_j<w>.csv`: separador `;`, cabeçalho `tipo;item_1;item_2;v1;v2;v3`, LF, UTF-8 sem BOM, NFC, todos os valores inteiros, campo vazio onde não se aplica, sem data nem hora. Os quatro tipos de linha aparecem nesta ordem:

| Tipo | item_1 | item_2 | v1 | v2 | v3 |
| --- | --- | --- | --- | --- | --- |
| `freq` | conceito | vazio | `n_termos` | `ocorrencias` | `n_uce` |
| `aresta` | conceito A | conceito B | `janelas` | vazio | vazio |
| `uce` | `uce_id` | vazio | n de lemas | n de janelas | conceitos distintos na UCE |
| `total` | `corpus` | vazio | n de UCEs | soma das janelas | n de arestas |

- `n_termos` é o número de lemas do dicionário para o conceito, inclusive o lema que não aparece nas sequências. Para `dínamo` vale 2.
- `ocorrencias` é o número de posições, somado sobre as UCEs, cujo lema pertence ao conceito. Cada repetição conta.
- `n_uce` é o número de UCEs com pelo menos uma ocorrência do conceito.
- As linhas `freq` não dependem da janela e são iguais nos dois arquivos. Seguem a ordem de ponto de código do conceito.
- Nas linhas `aresta`, `item_1` < `item_2` em ordem de ponto de código. Só entram pares com `janelas` > 0. A ordem é `janelas` decrescente e depois `item_1` e `item_2`, também em ordem de ponto de código.
- As linhas `uce` seguem a ordem das UCEs em `sequencias.csv`.

## Casos cobertos

Os números de UCE são os do `uce_id`, sem o prefixo `CON01__uce`.

- **UCE menor que a janela:** na janela 10, 9 UCEs têm n < 10 (`0000`, `0001`, `0002`, `0003`, `0006`, `0009`, `0013`, `0014`, `0015`), todas com uma janela só que cobre a UCE inteira. Na janela 3, nenhuma UCE tem n < 3, porque o fixture começa em 3 lemas. O brief fixa o intervalo de 3 a 15.
- **n igual a w:** `0004` (n = 10, janela 10) e as UCEs `0000`, `0001`, `0015` (n = 3, janela 3) têm uma janela só pela regra de n >= w (n - w + 1 = 1).
- **Conceito repetido na mesma janela conta 1:** `0007` tem `brisa brisa cálice` nas posições 1 a 3, três ocorrências do conceito `âncora` na mesma janela, e o par `bússola;âncora` ganha 1 por janela, não 3. `0002` tem `gáudio` quatro vezes seguidas e nenhum par.
- **Dois conceitos em todas as janelas de uma UCE:** `0005` (n = 12) tem `hélice` na posição 5 e `gáudio` na 6, presentes nas 3 janelas de tamanho 10 (par `cântaro;dínamo` +3). `0006` (n = 4) tem os dois nas posições 2 e 3, presentes nas 2 janelas de tamanho 3 (par +2). `0013` (n = 4) repete o caso na janela 3, com `âncora` e `bússola`.
- **UCE sem conceito:** `0000` (n = 3) e `0008` (n = 15) só têm lemas fora do dicionário. Contam janelas (1 e 6 na janela 10), não entram em nenhuma frequência nem aresta.
- **Lema do dicionário que nunca aparece:** `quásar` (conceito `dínamo`). `n_termos` de `dínamo` vale 2 e `ocorrencias` conta só `hélice`.
- **Dois lemas do mesmo conceito:** `brisa` e `cálice` (`âncora`) aparecem juntos em `0003` e `0007`, e não geram aresta de `âncora` com `âncora`.
- **Distância que cabe ou não na janela:** `0010` e `0011`, descritos na regra da janela.
- **Par que aparece só com a janela maior:** `dínamo;âncora` tem 1 janela na janela 10 (`0003`, com `brisa` na posição 1 e `hélice` na 5) e nenhuma na janela 3 (distância 4 > 2). Fica fora de `conceitos_r_j3.csv`.
- **Todos os conceitos numa janela:** `0009` (n = 6) tem 4 conceitos na janela única de 10 e gera 6 pares com +1 cada.
- **Empates de `janelas` desfeitos pelos nomes (janela 10):** `bússola;éter` e `cântaro;dínamo` com 6, `cântaro;âncora` e `dínamo;éter` com 3, `bússola;dínamo` e `cântaro;éter` com 2, `bússola;cântaro` e `dínamo;âncora` com 1. No último empate, `dínamo;âncora` é o par `âncora` com `dínamo`, escrito com `dínamo` primeiro porque U+0064 < U+00E2. Em ordem de localidade o par sairia como `âncora;dínamo`.
- **Par ausente:** `âncora;éter` nunca aparece junto, em nenhuma das duas janelas, e não tem linha. Na janela 3 falta também `dínamo;âncora`, e o arquivo tem 8 arestas contra 9 na janela 10.

## Contagem à mão

Par `bússola;éter` na janela 10, UCE `0007` (n = 15, 6 janelas). Lemas por posição: `brisa` 1, `brisa` 2, `cálice` 3, `zelo` 4, `farol` 5, `farol` 6, `ânimo` 7, `ébano` 8, `íris` 9, `mármore` 10, `tílburi` 11, `zelo` 12, `jangada` 13, `ânimo` 14, `hélice` 15. `farol` (bússola) está nas posições 5 e 6. `jangada` (éter) está na 13.

1. Janela que começa em 1 (posições 1 a 10): `âncora` (1, 2, 3) e `bússola` (5, 6). Não tem `éter`.
2. Início 2 (2 a 11) e início 3 (3 a 12): `âncora` e `bússola`. Não têm `éter`, porque a posição 13 fica fora.
3. Início 4 (4 a 13): `bússola` (5, 6) e `éter` (13). A posição 13 entra, e `âncora` sai (a posição 3 fica fora). Par `bússola;éter` +1.
4. Início 5 (5 a 14): `bússola` (5, 6) e `éter` (13). +1.
5. Início 6 (6 a 15): `bússola` (6), `éter` (13) e `dínamo` (15). +1 para `bússola;éter`, e também +1 para `bússola;dínamo` e `dínamo;éter`.

Total de `bússola;éter` em `0007`: 3. Os pares de `âncora;bússola` em `0007` são 3 (inícios 1, 2 e 3), e não 9, porque `brisa brisa cálice` conta como um conceito. Somando as outras UCEs, `bússola;éter` vale 6 na janela 10: `0004` +1, `0007` +3, `0009` +1, `0011` +1, que bate com a linha `aresta;bússola;éter;6;;` do arquivo.

Contagem de janelas da UCE `0007` na janela 3: 15 - 3 + 1 = 13, valor que consta em `uce;CON01__uce0007;;15;13;4`. A soma sobre as 16 UCEs dá 98 janelas na janela 3 e 33 na janela 10 (linhas `total`).

Frequência à mão de `âncora`: `brisa` em `0001` (1), `0003` (1) e `0007` (2), mais `cálice` em `0003` (1), `0007` (1), `0010` (1), `0012` (1) e `0013` (1). Soma 1 + 1 + 2 + 1 + 1 + 1 + 1 + 1 = 9, em 6 UCEs (`0001`, `0003`, `0007`, `0010`, `0012`, `0013`), conforme `freq;âncora;;2;9;6`.

## Convenções que o teste Python precisa respeitar

1. **Igualdade exata.** Todos os valores são inteiros, sem tolerância.
2. **Ordem de ponto de código.** Conceitos, pares e desempates usam a ordem do `sorted` do Python sobre a string NFC, e não a de localidade (`locale.strxfrm`).
3. **A função pura recebe o dicionário já resolvido.** O fixture inclui `quásar`, que não aparece nas sequências. No `run_extras.py`, um termo fora do vocabulário ativo gera `>>> AVISO` e pode ser retirado antes da função pura. Se for retirado, `n_termos` de `dínamo` passa de 2 para 1. O teste da função pura contra este fixture usa o dicionário completo, com `n_termos` 2. A decisão de quanto `n_termos` conta no subcomando fica com o implementador e deve ser escrita no README do repositório.
4. **Janela como parâmetro.** O mesmo código dá `conceitos_r_j10.csv` com w = 10 e `conceitos_r_j3.csv` com w = 3. O teste de `--janela` menor que 2 não depende deste fixture.
5. **Fora do fixture.** Termo em dois conceitos, arquivo ausente, nenhum conceito resolvido e NFC contra NFD no dicionário são casos de validação e leitura, testados à parte.
