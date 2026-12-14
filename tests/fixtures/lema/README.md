# Fixture sintético do estado do lema

Estes arquivos fixam o estado (ativo, suplementar ou ignorado) que o IRaMuTeQ 0.8 alpha 7 atribui a cada lema, para os testes da regra RN-11. Tudo é sintético: formas e lemas inventados (`faum`, `lemaum`...), sem palavra de corpus real e sem conteúdo do dicionário do IRaMuTeQ. As formas usam só letras porque o tokenizador do pipeline descarta dígitos.

## Arquivos

| Arquivo | Conteúdo |
|---|---|
| `lexique_pt.txt` | Mini dicionário, `forma TAB lema TAB classe`, UTF-8, LF. Lista `fadois` antes de `faum` de propósito: a ordem do dicionário não decide o estado. |
| `key.cfg` | Seção `[KEYS]`, classe `= 1` (ativa) ou `= 2` (suplementar). `nr` vale 1, como no `key.cfg` do IRaMuTeQ. |
| `corpus_ordem_a.txt`, `corpus_ordem_b.txt` | Dois mini corpora no formato do IRaMuTeQ (`**** *id *variável`). Têm as mesmas formas, com as mesmas frequências, em ordem de primeira ocorrência diferente. |
| `esperado_ordem_a.csv`, `esperado_ordem_b.csv` | Estado esperado por lema, separador `;`, UTF-8, LF. Colunas: lema, classe do lema (a da primeira forma que o criou), act (1 ativo, 2 suplementar, 0 ignorado), frequência do lema (soma das formas) e formas na ordem de inserção. |

O `.gitignore` bloqueia `lexique_*.txt` para proteger dicionários de terceiros. O `lexique_pt.txt` desta pasta é sintético e fica liberado por uma exceção própria no `.gitignore` (`!tests/fixtures/lema/lexique_pt.txt`).

## Casos cobertos

| Caso | Lema | Ordem A | Ordem B |
|---|---|---|---|
| Lema misto, ativa antes de suplementar na ordem A | `lemaum` (`faum` nom, `fadois` pre) | act 1 | act 2 |
| Lema misto, suplementar antes de ativa na ordem A | `lemadois` (`fatres` pro, `faquatro` nom) | act 2 | act 1 |
| Lema `_x_` com classe ativa | `_lemax_` (`faoito` nom, `fanove` ver) | act 2 | act 2 |
| Lema homogêneo ativo | `lemahom` (`fadezum` ver, `fadez` adj) | act 1 | act 1 |
| Lema homogêneo suplementar | `lemasup` (`fasup` art_def, `fasupb` pre) | act 2 | act 2 |
| Forma desconhecida | `fadesc`, `fadescb` (classe `nr`, lema igual à forma) | act 1 | act 1 |

`faextra` está no dicionário e não aparece no corpus. Não entra em nenhum lema, porque o IRaMuTeQ só monta lemas com as formas do corpus.

Fora do fixture: o IRaMuTeQ atribui act 0 a lema cuja classe falta no `key.cfg`, e conferi isso em teste avulso (classe `tipox`, act 0). O pipeline segue a mesma regra desde o D23 (`KEY_OUTSIDE_KEY_CFG` em `lexique.py`), e o caso está nos testes de `tests/test_lexique.py` e `tests/test_corpus.py`, não neste fixture.

## Regra oficial

Arquivo `corpus.py` do IRaMuTeQ 0.8 alpha 7:

- `Corpus.add_word`, linhas 88 a 123: o dicionário `self.formes` recebe cada forma na primeira ocorrência (Python 3 preserva a ordem de inserção). Linha 108 e 122 criam a forma.
- `Corpus.make_lems_from_dict`, linhas 372 a 394: percorre `self.formes` nessa ordem. Forma ausente do dicionário vira `num` (só dígitos) ou `nr`, com lema igual à forma.
- Classe `Lem`, linhas 1190 a 1199: o lema guarda a classe (`gram`) da primeira forma que o cria. `add_forme` só soma frequência.
- `Corpus.parse_active`, linhas 755 a 768: lema que começa e termina com `_` é suplementar (act 2). Senão, é ativo se a classe está em `gramact`, suplementar se está em `gramsup`, e act 0 nos demais.
- `analysetxt.py`, linhas 51 e 52: `gramact` e `gramsup` saem do `key.cfg` (valores 1 e 2).

## Como foi gerado

O script de referência fica fora do repositório. Ele não importa o IRaMuTeQ (que exige wxPython): lê `corpus.py` e `functions.py` oficiais, extrai por AST `Word`, `Lem`, `Corpus.add_word`, `Corpus.make_lems_from_dict`, `Corpus.parse_active`, `ReadDicoAsDico` e `DoConf`, e executa o texto original. O script foi gerado em 14/12/2026 com a venv do labiia_lex (Python `-I`), a partir da raiz do repositório:

```
cd tests/fixtures/lema
FONTES=/private/tmp/claude-501/s/886910677818/scratchpad/iramuteq_src/iramuteq-0.8alpha7-sources
REF=/private/tmp/claude-501/s/886910677818/scratchpad/b11_ref/gerar_esperado.py
~/Documents/labiia_lex/.venv/bin/python -I $REF $FONTES lexique_pt.txt key.cfg corpus_ordem_a.txt esperado_ordem_a.csv
~/Documents/labiia_lex/.venv/bin/python -I $REF $FONTES lexique_pt.txt key.cfg corpus_ordem_b.txt esperado_ordem_b.csv
```

Cópia durável do script: `~/Documents/aqs-trabalho/_estado/relatorios/B1-1_gerar_esperado.py`.

SHA-256 dos arquivos oficiais lidos (tarball do IRaMuTeQ 0.8 alpha 7, SHA-1 `478b1cca6e94da5c67cd51ba19573765b0c703a0`):

- `corpus.py`: `d08c5080e07d29abec1efbd5798e001a541413a00f46bfe9590f3f3892ffd3be`
- `functions.py`: `00e1722cefaf9e86f2f73c04f5feb4b32f811925dd4a5f3c33f5ee4db3c84416`
- `analysetxt.py`: `6c24820bf87428728c1baa2efad4b1f9fc528aac65104a6219de4672eaef68b3`

## Limites

O código do IRaMuTeQ não entra no repositório. Este fixture guarda só entradas inventadas e a saída esperada. Os testes comparam o pipeline com os CSV, sem executar código oficial.
