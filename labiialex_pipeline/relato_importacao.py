"""Relato da importação: o que entrou no corpus, o que ficou de fora e por quê.

O ``corpus.import_directory`` preenche um ``RelatoDaImportacao`` com contagens, e
o ``run_prepare.py`` mostra as linhas no console e grava os avisos no
``manifesto_prepare.json`` (RN-30). Nenhuma linha e nenhum aviso traz valor de
variável, nome de documento ou texto do corpus (RN-10). O texto dos turnos
retirados fica em ``textos_retirados``, que só vai ao ``ARQUIVO_DOS_TURNOS``.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field

#: Contagens do ``readers.limpar_anotacoes``, zeradas quando nada passou por ele.
CHAVES_DA_LIMPEZA: tuple[str, ...] = (
    "trechos_entre_parenteses", "palavras_entre_parenteses",
    "marcas_de_transcricao", "rotulos_no_texto",
)

#: Parte das palavras de um documento que pode sair com os turnos sem aviso.
LIMITE_DA_PERDA: float = 0.5

#: Arquivo da pasta de saída com o texto dos turnos retirados.
ARQUIVO_DOS_TURNOS: str = "turnos_retirados.csv"

MSG_TURNOS = (
    "turnos retirados: {turnos}, em {docs} de {total} documentos ({parte} das "
    "palavras)."
)
MSG_LEIA_OS_TURNOS = f" Leia o que saiu em {ARQUIVO_DOS_TURNOS}."
MSG_TURNOS_EM_PARAGRAFOS = (
    "{turnos} mais de um parágrafo. Se um participante responde sem rótulo, a "
    "fala dele saiu junto: confira no arquivo."
)
MSG_PERDA_GRANDE = (
    "{docs} de {total} documentos {perde} mais da metade das palavras com os "
    "turnos retirados. Confira neles os rótulos de fala: a fala de participante "
    "sem rótulo reconhecido sai junto com o turno de cima."
)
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
MSG_ROTULOS_EM_DUVIDA = (
    "{turnos} em {docs} {saiu} por um rótulo do filtro de turnos seguido de "
    "palavras em minúscula, que pode ser frase de participante. Confira e, se for "
    "fala, tire os dois-pontos da frase."
)
MSG_LINHAS_CURTAS_QUE_FICARAM = (
    "{linhas} em {docs} {termina} em dois-pontos sem ser rótulo reconhecido e "
    "{ficou} no texto, com a fala que vem depois. Se for rótulo de quem fala, "
    "escreva uma palavra com maiúscula ou uma palavra e um número (Mãe 2:)."
)
MSG_ROTULOS_NA_PLANILHA = (
    "{linhas} em {docs} de planilha {comeca} com um rótulo do filtro de turnos. O "
    "filtro não se aplica a planilha, e a fala ficou na análise."
)
MSG_METADATA_SEM_ARQUIVO = (
    "{linhas} do metadata.csv sem arquivo no corpus. As variáveis não entraram. "
    "Confira a coluna file, com a extensão que o arquivo tem na pasta."
)
MSG_DOCS_SEM_METADATA = (
    "{docs} de {total} documentos sem linha no metadata.csv. Eles ficam sem as "
    "variáveis do estudo."
)
MSG_METADATA_REPETIDA = (
    "{linhas} no metadata.csv, com os mesmos valores. Vale a primeira."
)
MSG_METADATA_NAO_LIDO = (
    "{arquivos} de variáveis (nome começado por metadata) fora da análise. Só o "
    "metadata.csv é lido. Abra a planilha de variáveis e salve como CSV, com "
    "esse nome."
)
MSG_ABAS_NAO_LIDAS = (
    "{abas} de planilha com conteúdo fora da análise. Só a primeira aba de cada "
    "arquivo é lida. Salve cada aba num arquivo próprio para incluí-la."
)
MSG_COLUNA_ESCOLHIDA = (
    "a coluna de texto foi escolhida entre mais de uma candidata: a coluna "
    "{posicao} de {total}. O nome está no prepared.json. Para outra coluna, use "
    "--text-column."
)
MSG_LINHAS_CURTAS = (
    "{linhas} de planilha com menos colunas do que o cabeçalho. Confira se o "
    "separador do CSV não aparece solto no cabeçalho ou no texto, que sai cortado."
)
MSG_ARQUIVOS_NAO_LIDOS = (
    "{arquivos} em formato não lido fora da análise, na pasta do corpus ou dentro "
    "de .zip. Salve em .docx, .txt ou outro formato aceito para incluir."
)
MSG_SUBPASTAS = (
    "{subpastas} da pasta do corpus fora da análise. Só os arquivos do primeiro "
    "nível são lidos."
)
MSG_SEM_TEXTO = (
    "{docs} de {total} documentos sem texto para analisar. Eles contam como UCI, "
    "mas não têm nenhuma UCE. Confira se há arquivo vazio, resposta em branco, PDF "
    "só com imagem ou documento que saiu inteiro no filtro de turnos."
)
MSG_VARIAVEIS_IGUAIS = (
    "variáveis que só diferem em maiúscula ou minúscula: {nomes}. No Mac e no "
    "Windows, os arquivos de uma substituem os da outra. Renomeie uma delas."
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
        turnos_em_paragrafos: turnos retirados por rótulo sozinho na linha, com
            texto em mais de uma linha.
        textos_retirados: documento, rótulo e texto de cada turno retirado, na
            ordem do corpus.
        palavras_do_texto: palavras dos documentos de texto.
        palavras_retiradas: palavras que saíram com os turnos.
        docs_com_perda_grande: documentos que perderam mais do que o
            ``LIMITE_DA_PERDA`` das palavras.
        rotulos_que_ficaram: linhas com rótulo da lista em formato não
            reconhecido, que ficaram no texto.
        docs_com_rotulo_que_ficou: documentos com essas linhas.
        rotulos_que_sairam: linhas com cara de rótulo de outro falante dentro
            de turno retirado.
        docs_com_rotulo_que_saiu: documentos com essas linhas.
        rotulos_em_duvida: turnos retirados por rótulo da lista com outras
            palavras em minúscula.
        docs_com_rotulo_em_duvida: documentos com esses turnos.
        linhas_curtas_que_ficaram: linhas que terminam em dois-pontos sem ser
            rótulo claro e ficaram no texto.
        docs_com_linha_curta: documentos com essas linhas.
        rotulos_na_planilha: linhas de célula que começam com rótulo da lista.
        docs_com_rotulo_na_planilha: linhas de planilha com esses rótulos.
        metadata_sem_arquivo: linhas do metadata.csv sem documento.
        docs_sem_metadata: documentos de arquivo sem linha no metadata.csv.
        metadata_repetidas: linhas idênticas de um arquivo que já tinha linha.
        metadata_nao_lidos: arquivos ``metadata*`` que não são o metadata.csv.
        abas_nao_lidas: abas com conteúdo depois da primeira.
        colunas_detectadas: nomes das colunas de texto escolhidas sozinhas.
        colunas_ambiguas: posição e total de colunas de cada escolha feita
            entre mais de uma candidata.
        colunas_de_variavel: posição de cada coluna de planilha que virou
            variável, a partir de 1, pela primeira planilha que a traz.
        linhas_curtas: linhas de CSV com menos colunas do que o cabeçalho.
        arquivos_nao_lidos: arquivos em formato não lido, no topo e em .zip.
        subpastas: subpastas do corpus, que não são lidas.
        limpeza: o que a limpeza da transcrição tirou dos documentos de texto
            (ver ``readers.limpar_anotacoes``).
    """

    filtro_ativo: bool = False
    docs_de_texto: int = 0
    docs_de_planilha: int = 0
    turnos_retirados: int = 0
    docs_com_turno_retirado: int = 0
    turnos_em_paragrafos: int = 0
    textos_retirados: list[tuple[str, str, str]] = field(default_factory=list)
    palavras_do_texto: int = 0
    palavras_retiradas: int = 0
    docs_com_perda_grande: int = 0
    rotulos_que_ficaram: int = 0
    docs_com_rotulo_que_ficou: int = 0
    rotulos_que_sairam: int = 0
    docs_com_rotulo_que_saiu: int = 0
    rotulos_em_duvida: int = 0
    docs_com_rotulo_em_duvida: int = 0
    linhas_curtas_que_ficaram: int = 0
    docs_com_linha_curta: int = 0
    rotulos_na_planilha: int = 0
    docs_com_rotulo_na_planilha: int = 0
    metadata_sem_arquivo: int = 0
    docs_sem_metadata: int = 0
    metadata_repetidas: int = 0
    metadata_nao_lidos: int = 0
    abas_nao_lidas: int = 0
    colunas_detectadas: list[str] = field(default_factory=list)
    colunas_ambiguas: list[tuple[int, int]] = field(default_factory=list)
    colunas_de_variavel: dict[str, int] = field(default_factory=dict)
    linhas_curtas: int = 0
    arquivos_nao_lidos: int = 0
    subpastas: int = 0
    limpeza: Counter[str] = field(
        default_factory=lambda: Counter(dict.fromkeys(CHAVES_DA_LIMPEZA, 0))
    )

    def bloco_da_auditoria(self) -> dict[str, int]:
        """Bloco ``limpeza`` do ``auditoria_preparo.json``.

        Returns:
            Os documentos de texto, os turnos retirados, as linhas em dúvida e o
            que a limpeza tirou.
        """
        return {
            "documentos_de_texto": self.docs_de_texto,
            "turnos_retirados": self.turnos_retirados,
            "turnos_com_mais_de_um_paragrafo": self.turnos_em_paragrafos,
            "palavras_do_texto": self.palavras_do_texto,
            "palavras_retiradas": self.palavras_retiradas,
            "documentos_com_perda_grande": self.docs_com_perda_grande,
            "rotulos_que_ficaram": self.rotulos_que_ficaram,
            "rotulos_que_sairam": self.rotulos_que_sairam,
            "rotulos_em_duvida": self.rotulos_em_duvida,
            "linhas_curtas_que_ficaram": self.linhas_curtas_que_ficaram,
            **self.limpeza,
        }

    def linhas(self) -> list[str]:
        """Linhas informativas do console, sem marcador de aviso.

        Returns:
            As contagens que saem em toda preparação a que se aplicam.
        """
        linhas: list[str] = []
        if self.filtro_ativo and self.docs_de_texto:
            linha = MSG_TURNOS.format(
                turnos=self.turnos_retirados, docs=self.docs_com_turno_retirado,
                total=self.docs_de_texto, parte=self._parte_retirada(),
            )
            linhas.append(linha + (MSG_LEIA_OS_TURNOS if self.turnos_retirados else ""))
        if self.turnos_em_paragrafos:
            linhas.append(MSG_TURNOS_EM_PARAGRAFOS.format(turnos=quantos(
                self.turnos_em_paragrafos, "turno tem", "turnos têm")))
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
        return [
            *self._avisos_de_arquivos(), *self._avisos_de_planilha(),
            *self._avisos_de_turnos(), *self._avisos_do_metadata(),
        ]

    def _avisos_de_arquivos(self) -> list[str]:
        """Avisos do que a pasta tem e o importador não lê."""
        avisos: list[str] = []
        if self.arquivos_nao_lidos:
            avisos.append(MSG_ARQUIVOS_NAO_LIDOS.format(
                arquivos=quantos(self.arquivos_nao_lidos, "arquivo", "arquivos")))
        if self.subpastas:
            avisos.append(MSG_SUBPASTAS.format(
                subpastas=quantos(self.subpastas, "subpasta", "subpastas")))
        return avisos

    def _avisos_de_planilha(self) -> list[str]:
        """Avisos da leitura das planilhas."""
        avisos: list[str] = []
        if self.abas_nao_lidas:
            avisos.append(MSG_ABAS_NAO_LIDAS.format(
                abas=quantos(self.abas_nao_lidas, "aba", "abas")))
        # planilhas com a mesma escolha dão um aviso só
        for posicao, total in dict.fromkeys(self.colunas_ambiguas):
            avisos.append(MSG_COLUNA_ESCOLHIDA.format(posicao=posicao, total=total))
        if self.linhas_curtas:
            avisos.append(MSG_LINHAS_CURTAS.format(
                linhas=quantos(self.linhas_curtas, "linha", "linhas")))
        return avisos

    def _parte_retirada(self) -> str:
        """Parte das palavras que saiu com os turnos, em porcentagem."""
        parte = 100 * self.palavras_retiradas / max(self.palavras_do_texto, 1)
        return "menos de 1%" if 0 < parte < 1 else f"{parte:.0f}%"

    def _avisos_de_turnos(self) -> list[str]:
        """Avisos do filtro de turnos."""
        perda = [MSG_PERDA_GRANDE.format(
            docs=self.docs_com_perda_grande, total=self.docs_de_texto,
            perde="perde" if self.docs_com_perda_grande == 1 else "perdem",
        )] if self.docs_com_perda_grande else []
        return perda + [
            modelo.format(
                linhas=quantos(linhas, "linha", "linhas"),
                turnos=quantos(linhas, "turno", "turnos"),
                docs=quantos(docs, "documento", "documentos"),
                comeca="começa" if linhas == 1 else "começam",
                parece="parece" if linhas == 1 else "parecem",
                saiu="saiu" if linhas == 1 else "saíram",
                termina="termina" if linhas == 1 else "terminam",
                ficou="ficou" if linhas == 1 else "ficaram",
            )
            for modelo, linhas, docs in (
                (MSG_ROTULOS_QUE_FICARAM, self.rotulos_que_ficaram,
                 self.docs_com_rotulo_que_ficou),
                (MSG_ROTULOS_QUE_SAIRAM, self.rotulos_que_sairam,
                 self.docs_com_rotulo_que_saiu),
                (MSG_ROTULOS_EM_DUVIDA, self.rotulos_em_duvida,
                 self.docs_com_rotulo_em_duvida),
                (MSG_LINHAS_CURTAS_QUE_FICARAM, self.linhas_curtas_que_ficaram,
                 self.docs_com_linha_curta),
                (MSG_ROTULOS_NA_PLANILHA, self.rotulos_na_planilha,
                 self.docs_com_rotulo_na_planilha),
            )
            if linhas
        ]

    def _avisos_do_metadata(self) -> list[str]:
        """Avisos do casamento do metadata.csv com os documentos."""
        avisos: list[str] = []
        if self.metadata_sem_arquivo:
            avisos.append(MSG_METADATA_SEM_ARQUIVO.format(
                linhas=quantos(self.metadata_sem_arquivo, "linha", "linhas")))
        if self.docs_sem_metadata:
            avisos.append(MSG_DOCS_SEM_METADATA.format(
                docs=self.docs_sem_metadata, total=self.docs_de_texto))
        if self.metadata_repetidas:
            avisos.append(MSG_METADATA_REPETIDA.format(linhas=quantos(
                self.metadata_repetidas, "linha repetida", "linhas repetidas")))
        if self.metadata_nao_lidos:
            avisos.append(MSG_METADATA_NAO_LIDO.format(
                arquivos=quantos(self.metadata_nao_lidos, "arquivo", "arquivos")))
        return avisos
