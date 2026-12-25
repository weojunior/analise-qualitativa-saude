"""Corte do nome de arquivo longo, igual em todas as etapas.

A pergunta de um formulário no cabeçalho da planilha e a frase buscada no KWIC
viram nome de arquivo e podem passar do limite do disco, de 255 bytes. O nome
cortado leva letras do hash do nome inteiro, para dois nomes longos com o mesmo
começo não darem o mesmo arquivo.
"""

from __future__ import annotations

import hashlib
import unicodedata

#: Maior nome, em bytes de UTF-8, sem o prefixo da etapa e sem a extensão.
MAX_BYTES_DO_NOME = 120
#: Letras do SHA-256 no fim do nome cortado.
LETRAS_DO_HASH = 6


def cortar_nome(nome: str, final: str = "") -> str:
    """Corta o nome que passa de ``MAX_BYTES_DO_NOME`` bytes.

    O corte não parte uma letra, nem a acentuada escrita em dois caracteres.

    Args:
        nome: nome já sem os caracteres que o disco recusa.
        final: fim que não pode ser cortado, como o modo do KWIC.

    Returns:
        O nome seguido do ``final``. Quando os dois passam do limite, o começo
        do nome, ``_``, letras do hash do nome inteiro e o ``final``, dentro do
        limite.
    """
    inteiro = nome + final
    if len(_em_bytes(inteiro)) <= MAX_BYTES_DO_NOME:
        return inteiro
    dados = _em_bytes(nome)
    fim = f"_{hashlib.sha256(dados).hexdigest()[:LETRAS_DO_HASH]}{final}"
    limite = MAX_BYTES_DO_NOME - len(_em_bytes(fim))
    inicio = dados[:limite].decode("utf-8", errors="ignore")
    while inicio and unicodedata.combining(nome[len(inicio):len(inicio) + 1] or "a"):
        inicio = inicio[:-1]
    return inicio + fim


def _em_bytes(texto: str) -> bytes:
    """Texto em UTF-8, também com o caractere solto que o terminal deixa passar."""
    return texto.encode("utf-8", "surrogatepass")
