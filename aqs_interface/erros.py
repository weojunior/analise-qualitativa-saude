"""Erros que a interface mostra ao usuário, cada um com o status HTTP."""

from __future__ import annotations

from typing import Any

from labiialex_pipeline.errors import PipelineError


class ErroInterface(PipelineError):
    """Erro esperado da interface. A mensagem diz o que houve e o que fazer.

    Attributes:
        status: código HTTP da resposta.
    """

    status = 400

    def para_json(self) -> dict[str, Any]:
        """Monta o corpo da resposta de erro.

        Returns:
            ``{"erro": mensagem}``, com os campos extras da subclasse.
        """
        return {"erro": str(self)}


class RequisicaoInvalida(ErroInterface):
    """Pedido malformado: campo ausente, tipo errado ou opção desconhecida."""


class AcessoNegado(ErroInterface):
    """Sessão ausente, ``Host`` ou origem de fora."""

    status = 403


class NaoEncontrado(ErroInterface):
    """Estudo, rodada, tarefa ou arquivo que não existe."""

    status = 404


class Conflito(ErroInterface):
    """Pedido válido que o estado atual do estudo não permite."""

    status = 409


class DadosInvalidos(ErroInterface):
    """Lista, tabela ou opção com conteúdo inválido, linha a linha.

    Attributes:
        problemas: um dicionário por problema, com ``linha`` e ``mensagem``.
    """

    status = 422

    def __init__(
        self, mensagem: str, problemas: list[dict[str, Any]] | None = None,
    ) -> None:
        """Guarda a mensagem e os problemas.

        Args:
            mensagem: frase para o usuário.
            problemas: um item por linha com problema.
        """
        super().__init__(mensagem)
        self.problemas = problemas or []

    def para_json(self) -> dict[str, Any]:
        """Monta o corpo da resposta, com a lista de problemas."""
        return {"erro": str(self), "problemas": self.problemas}
