"""Interface local do AQS: servidor web em 127.0.0.1 sobre os scripts do pipeline.

O pacote roda os ``run_*.py`` como subprocesso e lê os arquivos que eles gravam
na pasta do estudo. Nenhum método de análise é refeito aqui. O núcleo
(``labiialex_pipeline``) não importa este pacote.
"""
