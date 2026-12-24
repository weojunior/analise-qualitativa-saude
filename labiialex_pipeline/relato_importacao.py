"""Relato da importação: o que entrou no corpus, o que ficou de fora e por quê.

O ``corpus.import_directory`` preenche um ``RelatoDaImportacao`` com contagens, e
o ``run_prepare.py`` mostra as linhas no console e grava os avisos no
``manifesto_prepare.json`` (RN-30). Nenhuma linha e nenhum aviso traz valor de
variável, nome de documento ou texto do corpus (RN-10).
"""

from __future__ import annotations

from dataclasses import dataclass

MSG_TURNOS = "turnos retirados: {turnos}, em {docs} de {total} documentos."
MSG_PLANILHA_SEM_FILTRO = (
    "o filtro de turnos não se aplica às linhas de planilha ({docs})."
)
MSG_ROTULOS_QUE_FICARAM = (
    "{linhas} em {docs} {comeca} com um rótulo do filtro de turnos em formato não "
    "reconhecido, e a fala ficou na análise. O formato aceito é o rótulo no "
    "começo da linha, com dois-pontos seguidos de espaço ou de quebra de linha."
)
MSG_ROTULOS_QUE_SAIRAM = (
    "{linhas} em {docs} {parece} rótulo de outro falante em formato não "
    "reconhecido e {saiu} junto com o turno retirado de cima. Confira se é fala "
    "de participante. O rótulo aceito tem uma palavra ou um número, com "
    "dois-pontos seguidos de espaço ou de quebra de linha."
)
MSG_ROTULOS_NA_PLANILHA = (
    "{linhas} em {docs} de planilha {comeca} com um rótulo do filtro de turnos. O "
    "filtro não se aplica a planilha, e a fala ficou na análise."
)


def quantos(n: int, singular: str, plural: str) -> str:
    """Escreve a contagem com o substantivo no número certo.

    Args:
        n: contagem.
        singular: forma para 1.
        plural: forma para os demais.

    Returns:
        Texto como ``1 linha`` ou ``4 linhas``.
    """
    return f"{n} {singular if n == 1 else plural}"


@dataclass
class RelatoDaImportacao:
    """Contagens da importação do corpus.

    Attributes:
        filtro_ativo: se o filtro de turnos estava ligado.
        docs_de_texto: documentos de arquivo, por onde o filtro passa.
        docs_de_planilha: linhas de planilha, por onde ele não passa.
        turnos_retirados: turnos dos falantes da lista que saíram.
        docs_com_turno_retirado: documentos com turno retirado.
        rotulos_que_ficaram: linhas com rótulo da lista em formato não
            reconhecido, que ficaram no texto.
        docs_com_rotulo_que_ficou: documentos com essas linhas.
        rotulos_que_sairam: linhas com cara de rótulo de outro falante dentro
            de turno retirado.
        docs_com_rotulo_que_saiu: documentos com essas linhas.
        rotulos_na_planilha: linhas de célula que começam com rótulo da lista.
        docs_com_rotulo_na_planilha: linhas de planilha com esses rótulos.
    """

    filtro_ativo: bool = False
    docs_de_texto: int = 0
    docs_de_planilha: int = 0
    turnos_retirados: int = 0
    docs_com_turno_retirado: int = 0
    rotulos_que_ficaram: int = 0
    docs_com_rotulo_que_ficou: int = 0
    rotulos_que_sairam: int = 0
    docs_com_rotulo_que_saiu: int = 0
    rotulos_na_planilha: int = 0
    docs_com_rotulo_na_planilha: int = 0

    def linhas(self) -> list[str]:
        """Linhas informativas do console, sem marcador de aviso.

        Returns:
            As contagens que saem em toda preparação a que se aplicam.
        """
        linhas: list[str] = []
        if self.filtro_ativo and self.docs_de_texto:
            linhas.append(MSG_TURNOS.format(
                turnos=self.turnos_retirados, docs=self.docs_com_turno_retirado,
                total=self.docs_de_texto,
            ))
        if self.filtro_ativo and self.docs_de_planilha:
            linhas.append(MSG_PLANILHA_SEM_FILTRO.format(
                docs=quantos(self.docs_de_planilha, "documento", "documentos"),
            ))
        return linhas

    def avisos(self) -> list[str]:
        """Avisos para o console e para o manifesto, sem o marcador.

        Returns:
            Um texto por problema encontrado, ou a lista vazia.
        """
        return self._avisos_de_turnos()

    def _avisos_de_turnos(self) -> list[str]:
        """Avisos do filtro de turnos."""
        return [
            modelo.format(
                linhas=quantos(linhas, "linha", "linhas"),
                docs=quantos(docs, "documento", "documentos"),
                comeca="começa" if linhas == 1 else "começam",
                parece="parece" if linhas == 1 else "parecem",
                saiu="saiu" if linhas == 1 else "saíram",
            )
            for modelo, linhas, docs in (
                (MSG_ROTULOS_QUE_FICARAM, self.rotulos_que_ficaram,
                 self.docs_com_rotulo_que_ficou),
                (MSG_ROTULOS_QUE_SAIRAM, self.rotulos_que_sairam,
                 self.docs_com_rotulo_que_saiu),
                (MSG_ROTULOS_NA_PLANILHA, self.rotulos_na_planilha,
                 self.docs_com_rotulo_na_planilha),
            )
            if linhas
        ]
