# Fixture da janela deslizante

Estes arquivos congelam o que um script R com R base calcula para a janela deslizante de termos (B6-3): contagem, proporção e presença de cada termo de interesse em janelas de tamanho fixo sobre a sequência de lemas ativos, nos dois modos (por UCI e global). Servem de referência para os testes de igualdade em Python, que rodam sem R. A entrada é sintética, com lemas fictícios inventados para este fixture. Nenhum texto nem identificador de corpus real entra nesta pasta.

A ideia (Rolling Window, evolução de termos pelo corpus) vem do `rolling_window.py` do labiia_lex 1.20.1, reescrita sem copiar código. Ver as diferenças em relação ao 1.20.1 mais abaixo.

## Versões

Gerado em 17/12/2026 com R 4.4.3 (x86_64-apple-darwin20) e locale `en_US.UTF-8`. O script usa só o R base (`stats::filter`, conferido por `embed` com `rowSums` dentro do próprio script). Duas execuções seguidas dão arquivos idênticos (conferido com `shasum`). Uma conferência independente em Python 3 puro (contagem por fatia da lista, sem numpy) deu a mesma tabela nos dois modos.

SHA-256 dos arquivos desta geração:

| Arquivo | SHA-256 |
| --- | --- |
| `r/janela_reference.R` | `b46cf5fa4efcca43643dd380b49f4830ec94f3feda4e4db8333339542b7617ec` |
| `sequencia.csv` | `5354f3df199ca0d2eec58a58db1023d9075584a763a3ea89b72e5bfbf0cdd33f` |
| `janela_r_por_uci.csv` | `35d75add815a5482577893d42461d22a9cb385aee069f5917fe1fcf5eee0b5af` |
| `janela_r_global.csv` | `e1691c002fe570c3451b5fb85c73d7d4e45ee41dd10f98717e1bc1c042a73dff` |
| `cobertura_r.csv` | `d247b3f8a63848a8b47553e056cc912e76cfa1149f90c323b5ad087268e24c9f` |

## Como regenerar

A partir da raiz do repositório:

```
LC_ALL=en_US.UTF-8 /usr/local/bin/Rscript r/janela_reference.R
```

O script lê `sequencia.csv`, que fica congelado como entrada, e reescreve os três arquivos `*_r.csv`. A pasta do fixture pode ser passada como último argumento. Termina com a linha `JANELA_REFERENCE_OK`.

## Parâmetros fixos

Tamanho da janela 10 e passo 3, em lemas ativos. Termos, na ordem da saída: `bórnia`, `cálvio`, `dêmula`. Os três valores estão como constantes no topo do script (`TAMANHO`, `PASSO`, `TERMOS`) e valem só para estes arquivos. O teste Python passa `--tamanho 10 --passo 3 --termos bórnia,cálvio,dêmula`.

## Arquivos

| Arquivo | Conteúdo |
| --- | --- |
| `sequencia.csv` | `uci_id;posicao;lema`, 87 lemas ativos em 3 UCIs, na ordem do corpus. `SIN01` tem 41 lemas, `SIN02` tem 7 (menor que a janela) e `SIN03` tem 39. Posição de 1 a n dentro de cada UCI. Todos os lemas em NFC. |
| `janela_r_por_uci.csv` | Modo padrão, 66 linhas (22 janelas x 3 termos). Colunas `uci_id;janela;inicio;fim;termo;contagem;proporcao;presenca`. |
| `janela_r_global.csv` | Modo global, 78 linhas (26 janelas x 3 termos), mesmas colunas. |
| `cobertura_r.csv` | Arquivo extra: `modo;uci_id;n_lemas;n_janelas;janela_unica;lemas_cobertos;lemas_nao_cobertos`, 4 linhas (3 UCIs no modo por UCI e 1 linha do global, com `uci_id` vazio). Base do teste da cobertura que vai ao JSON. |

Formato dos `*_r.csv`: separador `;`, ponto decimal, cabeçalho na primeira linha, LF, 17 algarismos significativos (`sprintf("%.17g")`) na proporção, contagem e presença como inteiros, UTF-8. Ordem das linhas: UCI na ordem do arquivo, janela crescente, termo na ordem de `TERMOS`. A ordem e o formato do pipeline final são do implementador, que pode acrescentar colunas, desde que as oito colunas acima batam.

## Regras escolhidas

1. **Numeração a partir de 1.** A janela 1 é a primeira. As posições são 1-based: `inicio` e `fim` são posições inclusivas, e a janela k cobre `inicio = 1 + (k - 1) x passo` até `fim = inicio + tamanho - 1`. Escolha minha, porque o `posicao` do fixture e o `n_uce` do pipeline já contam de 1. Um implementador em base 0 erra em 1 em todo `inicio` e `fim`.
2. **Só janelas inteiras.** A janela k existe quando `fim <= n`. A condição é a mesma do 1.20.1 (`i + window_size <= n`). Os lemas depois do `fim` da última janela formam a **cauda**: não entram em nenhuma janela e aparecem em `lemas_nao_cobertos`. Aqui `SIN01` tem cauda de 1 lema (posição 41), `SIN03` de 2 (posições 38 e 39) e o global de 2 (posições 86 e 87). Quando a cauda existe, o pipeline emite `>>> AVISO`.
3. **Janela única.** Unidade com menos lemas que o tamanho (`n < tamanho`) vira uma só janela, de 1 a n, com tamanho efetivo n (precedente do RN-32). A proporção divide por n, não por 10. `SIN02` (7 lemas) é o caso: janela 1, `inicio` 1, `fim` 7, proporção `2/7` para `bórnia`. Quando `n == tamanho` há também uma janela só, mas inteira, e não conta como janela única. O fixture não tem esse caso. Com n entre tamanho e tamanho + passo - 1 a regra de cauda dá uma janela e uma cauda.
4. **Contagem, proporção, presença.** Contagem: número de lemas da janela iguais ao termo, por casamento exato (sem dobrar acento nem caixa). Proporção: contagem dividida pelo tamanho efetivo da janela (`fim - inicio + 1`). Presença: 1 quando contagem > 0, senão 0.
5. **Modo por UCI (padrão).** Cada UCI recebe as suas janelas, numeradas de 1 dentro da UCI, com posições dentro da UCI. Nenhuma janela atravessa a fronteira. `uci_id` é o id da UCI.
6. **Modo global.** A sequência é a concatenação das UCIs na ordem do arquivo (87 lemas, posições globais de 1 a 87), como o 1.20.1. Escolhi preencher `uci_id` com **a lista das UCIs que a janela toca**, na ordem do corpus, separadas por `|` (uma UCI só é o próprio id, uma fronteira cruzada vira `SIN01|SIN02`). Motivo: custa uma linha de código e deixa o teste enxergar qual janela atravessa fronteira sem ler o JSON. A alternativa, `uci_id` vazio, também é simples. Se o implementador preferir vazio, o teste compara só as outras sete colunas e eu altero o script a pedido.
7. **Casamento.** O fixture usa lemas em NFC e compara por igualdade exata de texto. Há lemas isca que não podem contar: `bornia`, `bórnio`, `calvio` e `demula` (sem acento ou com uma letra trocada). O 1.20.1 dobra acento (`saúde` e `saude` coincidem), o pacote casa pelo lema do dicionário. Os dois comportamentos divergem nas iscas de propósito, e o teste Python confere que as iscas não contam.

## Diferenças em relação ao 1.20.1

- Unidade: lemas ativos do pacote, não tokens de superfície com stopwords.
- Fronteira de UCI: por padrão não atravessa (D3). O modo global reproduz o 1.20.1.
- Posição: o 1.20.1 guarda o índice central da janela. Aqui o par `inicio` e `fim`.
- Cauda: o 1.20.1 descarta sem avisar. Aqui há `lemas_nao_cobertos` e aviso.
- Janela maior que a unidade: o 1.20.1 limita `window_size` a `min(window_size, n)` sobre o corpus inteiro. Aqui vale por unidade (janela única), e no global vale a mesma regra se o corpus inteiro for menor que a janela.
- Termos: lema exato, sem dobra de acento.

## Casos cobertos pela entrada

Posições por UCI (base 1), conferidas na entrada.

| UCI | `bórnia` | `cálvio` | `dêmula` |
| --- | --- | --- | --- |
| `SIN01` (41 lemas) | 1, 10, 11, 25, 41 | 12, 20, 21, 22 | 5, 34, 40 |
| `SIN02` (7 lemas) | 1, 7 | 4 | nenhuma |
| `SIN03` (39 lemas) | 1, 19, 38 | 10, 28, 39 | 2, 20, 30, 37 |

- **Janelas do `SIN01`:** 11 janelas, de 1-10, 4-13, 7-16 até 31-40. Cauda: posição 41.
- **Termo na cauda, fora no por UCI e dentro no global:** `bórnia` em `SIN01` posição 41 (global 41). Nenhuma janela por UCI o conta. No global as janelas 12 (34-43), 13 (37-46) e 14 (40-49) o contam.
- **Termo na cauda nos dois modos:** `bórnia` em `SIN03` 38 e `cálvio` em `SIN03` 39 (globais 86 e 87), fora de qualquer janela nos dois modos.
- **Último lema de uma janela e primeiro da próxima:** `SIN01` posição 10 pertence às janelas 1 a 4, a posição 11 às janelas 2 a 4. Confere que `fim` é inclusivo.
- **Último lema da última janela:** `dêmula` em `SIN03` 37, o `fim` da janela 10 (28-37). Entra.
- **Mais de uma ocorrência na mesma janela:** `cálvio` em `SIN01` 20, 21 e 22 (contagem 3, proporção 0,3, presença 1).
- **Contagem 0 e presença 0** em várias janelas, e `dêmula` sem nenhuma ocorrência em `SIN02`.
- **Janela única (UCI menor que a janela):** `SIN02`, proporção sobre 7 lemas.
- **Fronteira de UCI no global:** `bórnia` em `SIN01` 41 e `SIN02` 1 (globais 41 e 42), e em `SIN02` 7 e `SIN03` 1 (globais 48 e 49), ou seja, pares vizinhos que o modo por UCI separa e o global soma. As janelas globais 12 a 16 tocam mais de uma UCI. A janela 14 (40-49) toca as três e conta 4 `bórnia`.
- **Iscas de casamento:** `bórnio` (`SIN01` 2), `bornia` (`SIN01` 13, `SIN03` 21), `calvio` (`SIN01` 23, `SIN03` 29) e `demula` (`SIN02` 3). Nenhuma conta para os termos.
- **Cobertura:** `SIN01` 40 cobertos e 1 fora, `SIN02` 7 e 0, `SIN03` 37 e 2, global 85 e 2.

## Respostas feitas à mão

Contadas direto das posições da tabela acima, sem usar o R, e depois comparadas com os CSVs. Todas batem.

Modo por UCI:

1. `SIN01`, janela 1 (1-10): `bórnia` nas posições 1 e 10, contagem 2, proporção 0,2. `cálvio` não tem ocorrência (a primeira é 12), contagem 0. `dêmula` na posição 5, contagem 1, proporção 0,1.
2. `SIN01`, janela 5 (13-22): `cálvio` em 20, 21 e 22, contagem 3, proporção 0,3 (a posição 12 fica fora, a janela começa em 13). `bórnia` e `dêmula` com contagem 0 (a posição 11 fica fora e a 25 também).
3. `SIN01`, janela 11 (31-40): `dêmula` em 34 e 40, contagem 2, proporção 0,2. `bórnia` contagem 0, porque a posição 41 é a cauda.
4. `SIN02`, janela única (1-7): `bórnia` em 1 e 7, contagem 2, proporção 2/7 = 0,2857142857142857. `cálvio` em 4, contagem 1, proporção 1/7. `dêmula` contagem 0.
5. `SIN03`, janela 10 (28-37): `dêmula` em 30 e 37, contagem 2. `cálvio` em 28, contagem 1 (a 39 é cauda). `bórnia` contagem 0 (a 38 é cauda).

Modo global (posições globais: `SIN01` 1-41, `SIN02` 42-48, `SIN03` 49-87):

6. Janela 13 (37-46, `uci_id` `SIN01|SIN02`): `bórnia` nas globais 41 e 42, contagem 2. `cálvio` na global 45 (4 de `SIN02`), contagem 1. `dêmula` na global 40, contagem 1.
7. Janela 14 (40-49, `uci_id` `SIN01|SIN02|SIN03`): `bórnia` nas globais 41, 42, 48 e 49, contagem 4, proporção 0,4. `cálvio` na 45, contagem 1. `dêmula` na 40, contagem 1.
8. Janela 26 (76-85, a última, `SIN03`): `dêmula` nas globais 78 e 85, contagem 2. `cálvio` na 76 (28 de `SIN03`), contagem 1. `bórnia` contagem 0, porque a global 86 é a cauda.

Janelas globais que dão resultado diferente do modo por UCI para o mesmo lema: a janela 12 (34-43) conta 2 `bórnia` e 2 `dêmula`, e nenhuma janela por UCI cobre essas posições juntas.

## Convenções que o teste Python precisa respeitar

1. **Tolerância.** Contagem, `inicio`, `fim`, `janela`, `presenca` e `uci_id` exatos. Proporção a 1e-12 (é uma divisão de inteiros).
2. **Sem corpus.** Nenhum texto real, nenhum dado de paciente, nenhum identificador em qualquer arquivo desta pasta.
3. **Os dois modos com a mesma entrada.** O teste roda o pacote com `--modo` padrão e com `--modo global` sobre a sequência, convertida ao formato de entrada do pipeline (`uci_id` e lemas ativos), e compara com os dois CSVs.
