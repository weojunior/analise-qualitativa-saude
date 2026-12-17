# Requisitos: RN-41, RIA-01, RNF-03
"""Testes com o modelo real de embeddings, só locais (fora do CI).

Pulados sem ``AQS_MODELO_EMBEDDINGS=<pasta do modelo baixado>`` ou sem o
sentence-transformers instalado. Rodam só sobre as frases inventadas de
``tests/fixtures/embeddings/frases.csv`` e sobre o ``corpus_synth``, nunca
sobre corpus de estudo.

A referência (``vetores_referencia.csv``) foi gerada fora do código do pipeline
por duas vias, ``SentenceTransformer.encode`` e ``AutoModel`` com a média dos
tokens (``gerar_vetores_referencia.py``). O vetor do pipeline, normalizado em
L2, deve bater com as duas a 1e-4 por componente. Nenhum teste compara hash de
vetor entre máquinas.
"""

from __future__ import annotations

import csv
import json
import os
from collections.abc import Callable
from pathlib import Path

import numpy as np
import pytest

#: Variável com a pasta do modelo baixado.
VARIAVEL_DO_MODELO = "AQS_MODELO_EMBEDDINGS"
FIXTURE = Path(__file__).resolve().parent / "fixtures" / "embeddings"
TOLERANCIA = 1e-4
#: Tolerância da média dos blocos contra a via do AutoModel.
TOLERANCIA_BLOCOS = 1e-6

pytestmark = pytest.mark.skipif(
    not os.environ.get(VARIAVEL_DO_MODELO),
    reason=f"sem {VARIAVEL_DO_MODELO} (teste do modelo real, só local)",
)


def _ler(nome: str) -> list[dict[str, str]]:
    with (FIXTURE / nome).open(encoding="utf-8", newline="") as arquivo:
        return list(csv.DictReader(arquivo, delimiter=";"))


@pytest.fixture(scope="module")
def codificador() -> object:
    pytest.importorskip("sentence_transformers")
    from labiialex_pipeline.modelo_embeddings import carregar_codificador

    return carregar_codificador(Path(os.environ[VARIAVEL_DO_MODELO]), threads=1)


@pytest.mark.parametrize("via", ["st", "auto"])
def test_codificador_real_bate_com_as_duas_vias_de_referencia(
    codificador: object, via: str,
) -> None:
    # Arrange
    from labiialex_pipeline.embeddings import codificar_uces

    frases = _ler("frases.csv")
    referencia = {l["frase"]: np.array([float(v) for k, v in l.items()
                                        if k.startswith("d")])
                  for l in _ler("vetores_referencia.csv") if l["via"] == via}
    esperado = np.vstack([referencia[f["frase"]] for f in frases])
    esperado /= np.linalg.norm(esperado, axis=1)[:, None]

    # Act
    vetores, n_blocos = codificar_uces([f["texto"] for f in frases], codificador)

    # Assert
    assert n_blocos == [1] * len(frases)
    assert vetores.shape == (len(frases), 384)
    np.testing.assert_allclose(vetores, esperado, rtol=0, atol=TOLERANCIA)


def test_codificador_real_divide_texto_longo_sem_truncar(codificador: object) -> None:
    # Arrange: as frases repetidas passam de 126 tokens de conteúdo
    from labiialex_pipeline.embeddings import codificar_uces

    texto = " ".join(f["texto"] for f in _ler("frases.csv") * 4)
    n_tokens = len(codificador.tokenizar(texto))

    # Act
    vetores, n_blocos = codificar_uces([texto], codificador)

    # Assert
    assert codificador.capacidade == 126
    assert n_tokens > 2 * 126
    assert n_blocos == [-(-n_tokens // 126)]
    assert float(np.linalg.norm(vetores[0])) == pytest.approx(1, abs=1e-6)


def _media_dos_blocos_pelo_automodel(
    textos: list[str], capacidade: int,
) -> np.ndarray:
    """Via independente: AutoModel por bloco e média ponderada pelos tokens."""
    import torch
    from transformers import AutoModel, AutoTokenizer

    pasta = os.environ[VARIAVEL_DO_MODELO]
    tokenizador = AutoTokenizer.from_pretrained(pasta, local_files_only=True)
    modelo = AutoModel.from_pretrained(pasta, local_files_only=True,
                                       use_safetensors=True).eval()
    saida = []
    for texto in textos:
        ids = tokenizador(texto, add_special_tokens=False)["input_ids"]
        vetores, pesos = [], []
        for inicio in range(0, len(ids), capacidade):
            bloco = ids[inicio:inicio + capacidade]
            entrada = torch.tensor([[tokenizador.cls_token_id, *bloco,
                                     tokenizador.sep_token_id]])
            with torch.inference_mode():
                estados = modelo(input_ids=entrada,
                                 attention_mask=torch.ones_like(entrada))
            vetores.append(estados.last_hidden_state[0].mean(0).numpy()
                           .astype(np.float64))
            pesos.append(len(bloco))
        media = np.average(np.vstack(vetores), axis=0, weights=pesos)
        saida.append(media / np.linalg.norm(media))
    return np.vstack(saida)


def test_codificador_real_faz_a_media_dos_blocos_como_o_automodel(
    codificador: object,
) -> None:
    """RN-41 Texto de 3 e de 5 blocos contra a média feita pelo AutoModel."""
    # Arrange: só as frases inventadas do fixture, repetidas
    pytest.importorskip("transformers")
    from labiialex_pipeline.embeddings import codificar_uces

    frases = [f["texto"] for f in _ler("frases.csv")]
    textos = [" ".join(frases * 4), " ".join(frases * 7), frases[0]]
    esperado = _media_dos_blocos_pelo_automodel(textos, codificador.capacidade)

    # Act
    vetores, n_blocos = codificar_uces(textos, codificador)

    # Assert
    assert n_blocos == [3, 5, 1]
    np.testing.assert_allclose(vetores, esperado, rtol=0, atol=TOLERANCIA_BLOCOS)


def test_run_embeddings_real_separa_os_tres_assuntos_do_synth_e_repete(
    preparada: Path, rodar: Callable[..., int],
) -> None:
    # Arrange
    pytest.importorskip("sentence_transformers")
    from sklearn.metrics import adjusted_rand_score

    import run_embeddings

    pasta = preparada / "embeddings"
    argumentos = ("--prepared", str(preparada), "--k", "3",
                  "--modelo", os.environ[VARIAVEL_DO_MODELO])
    assert rodar(run_embeddings, *argumentos) == 0
    primeira = (pasta / "vetores.npy").read_bytes()

    # Act
    codigo = rodar(run_embeddings, *argumentos)

    # Assert
    assert codigo == 0
    assert (pasta / "vetores.npy").read_bytes() == primeira
    with (pasta / "topicos_embeddings.csv").open(encoding="utf-8") as arquivo:
        linhas = list(csv.DictReader(arquivo, delimiter=";"))
    assunto = [l["uce_id"][:3] for l in linhas]
    assert adjusted_rand_score(assunto, [l["topico"] for l in linhas]) == 1.0
    dados = json.loads((pasta / "topicos_embeddings.json").read_text(encoding="utf-8"))
    assert dados["modelo"]["sha256_model_safetensors"] == (
        "eaa086f0ffee582aeb45b36e34cdd1fe2d6de2bef61f8a559a1bbc9bd955917b")
