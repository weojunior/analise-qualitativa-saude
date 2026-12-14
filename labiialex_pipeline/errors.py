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
