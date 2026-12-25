"""Erros que a interface mostra ao usuário, cada um com o status HTTP."""

from __future__ import annotations

import errno
from typing import Any

from labiialex_pipeline.errors import PipelineError

MSG_ATALHO = (
    "A pasta {pasta} da rodada é um atalho para outro lugar. Tire o atalho e rode "
    "de novo."
)

MSG_DISCO_CHEIO = "O disco está cheio. Libere espaço e tente de novo."


def conferir_disco_cheio(erro: BaseException) -> bool:
    """Diz se o erro do sistema é falta de espaço ou de cota.

    Args:
        erro: erro capturado.

    Returns:
        True se a gravação falhou porque não cabe.
    """
    return isinstance(erro, OSError) and erro.errno in (errno.ENOSPC, errno.EDQUOT)


class ErroInterface(PipelineError):
    """Erro esperado da interface. A mensagem diz o que houve e o que fazer.

    Attributes:
        status: código HTTP da resposta.
        motivo: código da causa, para a tela saber o que oferecer, ou None.
    """

    status = 400
    motivo: str | None = None

    def para_json(self) -> dict[str, Any]:
        """Monta o corpo da resposta de erro.

        Returns:
            ``erro`` (a mensagem) e ``motivo``, com os campos extras da
            subclasse.
        """
        return {"erro": str(self), "motivo": self.motivo}


class RequisicaoInvalida(ErroInterface):
    """Pedido malformado: campo ausente, tipo errado ou opção desconhecida."""


class AcessoNegado(ErroInterface):
    """Sessão ausente, ``Host`` ou origem de fora."""

    status = 403


class NaoEncontrado(ErroInterface):
    """Estudo, rodada, tarefa ou arquivo que não existe."""

    status = 404


class CorpusAusente(NaoEncontrado):
    """A pasta do corpus não está no lugar."""

    motivo = "corpus_ausente"


class MetodoRecusado(ErroInterface):
    """Endereço que existe e não aceita este tipo de pedido."""

    status = 405


class Conflito(ErroInterface):
    """Pedido válido que o estado atual do estudo não permite."""

    status = 409


class EstudoMudou(Conflito):
    """A pasta do estudo mudou de lugar depois da preparação."""

    motivo = "estudo_mudou"


class ArquivoDanificado(ErroInterface):
    """Arquivo da saída que não pode ser lido inteiro.

    Attributes:
        arquivo: caminho relativo à saída.
    """

    status = 409

    def __init__(self, arquivo: str, refazer: str) -> None:
        """Monta a frase.

        Args:
            arquivo: caminho relativo à saída.
            refazer: frase que diz como fazer o arquivo de novo.
        """
        super().__init__(f"O arquivo {arquivo} está danificado. {refazer}")
        self.arquivo = arquivo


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
        return {**super().para_json(), "problemas": self.problemas}
