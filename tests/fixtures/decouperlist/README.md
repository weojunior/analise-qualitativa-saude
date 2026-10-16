# Cortes congelados do decouperlist

O `cortes.json` alimenta o teste `test_segment_uces_matches_frozen_decouperlist_cuts` em `tests/test_corpus.py`. Ele confere a porta da segmentação em UCEs contra o corte do IRaMuTeQ sem depender do clone do labiia_lex, que não entra no CI. Nenhum dado de pesquisa entra nesta pasta.

## Origem

Gerado em 16/10/2026 com Python 3.12.13, pelo `gerar_cortes.py` desta pasta, a partir do `core/corpus.py` do labiia_lex 1.0.9 (SHA-256 `09444b0d34c5029a8cb211c8c9dec5c426a43a2d96d47282abb6c77ab706f933`). O script extrai só o `decouperlist` e as constantes de separador desse arquivo e roda o laço do `make_uces` do IRaMuTeQ. O `decouperlist` do clone tem a mesma lógica do `corpus.py` do IRaMuTeQ 0.8a7 (linhas 1202 a 1256), conferido no fonte oficial em 16/10/2026.

A semente 2026 reproduz o arquivo byte a byte. Para regerar, a partir da raiz do repositório:

```bash
python3 tests/fixtures/decouperlist/gerar_cortes.py ~/Documents/labiia_lex/extracted/internal/src/core/corpus.py tests/fixtures/decouperlist/cortes.json
```

## Conteúdo

São 300 casos, um por linha. Cada caso tem:

| Campo | Conteúdo |
| --- | --- |
| `uce_size` | tamanho-alvo da UCE (0, 10, 25, 40 ou 60) |
| `unidades` | sequência separada por espaço: `w` é palavra, `0` é número, e os sinais `. ? ! : ; ,` são separadores |
| `palavras_por_uce` | quantas palavras cada UCE mantida tem, na ordem. A UCE só de pontuação sai, como no `make_uces`, e a UCE só de número fica, com 0 palavras |

O teste troca `w` por uma palavra do léxico e `0` por um dígito, segmenta o texto com o `segment_uces` e compara o número de tokens de cada UCE. As sequências têm de 0 a 300 unidades e misturam texto sem pontuação, texto só de pontuação e números.
