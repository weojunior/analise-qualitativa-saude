"""Exceções customizadas do pipeline labiia_lex (método Reinert/IRaMuTeQ)."""

from __future__ import annotations


class PipelineError(Exception):
    """Erro base do pipeline."""


class CorpusImportError(PipelineError):
    """Falha ao importar ou ler arquivos do corpus."""


class LexiqueError(PipelineError):
    """Falha ao carregar o léxico de lematização do IRaMuTeQ."""


class MatrixError(PipelineError):
    """Falha ao construir a matriz UCE x formas (corpus pequeno demais, etc.)."""


class ChdError(PipelineError):
    """Falha na CHD (nenhuma classe atinge o mínimo da seleção do IRaMuTeQ)."""


class LabbeError(PipelineError):
    """Falha na distância de Labbé (menos de dois textos, texto vazio, etc.)."""


class ManifestoError(PipelineError):
    """Falha ao ler um arquivo para o hash ou ao gravar o manifesto da rodada."""


class EmotionsError(PipelineError):
    """Falha nas emoções NRC (léxico exportado ausente, ilegível ou inválido)."""


class RscriptError(PipelineError):
    """Falha do R: código de saída diferente de zero ou saída esperada ausente."""


class SimilitudeError(PipelineError):
    """Falha na similitude (índice de associação desconhecido)."""


class NgramaError(PipelineError):
    """Falha na rede de n-gramas (n, índice, K ou frequência mínima inválidos)."""


class ConfigError(PipelineError):
    """Arquivo de configuração ou argumento inválido (ausente, RTF, não UTF-8)."""


class CoresError(ConfigError):
    """Escolha de cores das figuras fora do formato (chave, quantidade ou cor)."""


class PastaPreparadaError(PipelineError):
    """Pasta do ``--prepared`` inexistente, sem ``prepared.json`` ou ilegível."""


class EmbeddingError(PipelineError):
    """Falha nos tópicos por embeddings (modelo, dependência, K ou textos)."""


class JanelaError(PipelineError):
    """Falha na janela deslizante (termos, tamanho, passo ou corpus sem lema)."""


class ExploradorError(PipelineError):
    """Falha no explorador (nenhuma etapa gravada, CSV ou GEXF ilegível)."""


class PseudonimizacaoError(PipelineError):
    """Opção de pseudônimos inválida (``--chave`` ausente, em lugar proibido)."""


class AfcError(PipelineError):
    """Falha na Parte 3 (AFC e especificidades)."""


class SaidaError(PipelineError):
    """Saída de rodada anterior que não pôde ser apagada antes da nova."""


#: Código de saída do ``main()`` de cada script quando a execução para numa
#: ``PipelineError``. A mensagem sai no stderr, com "ERRO: ...", sem traceback.
EXIT_PIPELINE_ERROR: int = 2
