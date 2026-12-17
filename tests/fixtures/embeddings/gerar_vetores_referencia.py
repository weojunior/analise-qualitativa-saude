#!/usr/bin/env python3
"""Gera ``vetores_referencia.csv`` das frases inventadas por duas vias (B6-1).

Uso, no ambiente com ``requirements_embeddings.txt`` e o modelo baixado:
    python tests/fixtures/embeddings/gerar_vetores_referencia.py PASTA_DO_MODELO

As duas vias não passam pelo código do pipeline:
    st:   ``SentenceTransformer.encode`` do sentence-transformers;
    auto: ``AutoModel`` do transformers, com a média dos tokens pela máscara de
          atenção (o ``1_Pooling/config.json`` do modelo pede
          ``pooling_mode_mean_tokens``).
Os vetores saem sem normalizar, com 6 casas. O script para se as duas vias
diferem em mais de 1e-5 num componente.
"""

from __future__ import annotations

import csv
import os
import sys
from pathlib import Path

for _nome in ("HF_HUB_OFFLINE", "TRANSFORMERS_OFFLINE"):
    os.environ[_nome] = "1"

import numpy as np  # noqa: E402
import torch  # noqa: E402
from sentence_transformers import SentenceTransformer  # noqa: E402
from transformers import AutoModel, AutoTokenizer  # noqa: E402

PASTA = Path(__file__).resolve().parent
FRASES = PASTA / "frases.csv"
SAIDA = PASTA / "vetores_referencia.csv"
MAX_TOKENS = 128
CASAS = 6
DIFERENCA_MAXIMA = 1e-5


def main() -> int:
    """Gera o CSV de referência."""
    modelo = Path(sys.argv[1])
    torch.set_num_threads(1)
    with FRASES.open(encoding="utf-8", newline="") as arquivo:
        linhas = list(csv.DictReader(arquivo, delimiter=";"))
    textos = [linha["texto"] for linha in linhas]

    st = SentenceTransformer(str(modelo), device="cpu", local_files_only=True,
                             trust_remote_code=False,
                             model_kwargs={"use_safetensors": True})
    via_st = st.encode(textos, convert_to_numpy=True, normalize_embeddings=False)

    tokenizador = AutoTokenizer.from_pretrained(str(modelo), local_files_only=True)
    auto = AutoModel.from_pretrained(str(modelo), local_files_only=True,
                                     use_safetensors=True).eval()
    entrada = tokenizador(textos, padding=True, truncation=True,
                          max_length=MAX_TOKENS, return_tensors="pt")
    with torch.inference_mode():
        ocultos = auto(**entrada).last_hidden_state
    mascara = entrada["attention_mask"].unsqueeze(-1).to(ocultos.dtype)
    via_auto = ((ocultos * mascara).sum(1) / mascara.sum(1)).numpy()

    diferenca = float(np.abs(via_st - via_auto).max())
    print(f"diferença máxima entre as vias: {diferenca:.2e}")
    if diferenca > DIFERENCA_MAXIMA:
        print("ERRO: as duas vias divergem", file=sys.stderr)
        return 2
    dimensao = via_st.shape[1]
    with SAIDA.open("w", encoding="utf-8", newline="") as arquivo:
        escritor = csv.writer(arquivo, delimiter=";", lineterminator="\n")
        escritor.writerow(["frase", "via"]
                          + [f"d{i:03d}" for i in range(1, dimensao + 1)])
        for via, vetores in (("st", via_st), ("auto", via_auto)):
            for linha, vetor in zip(linhas, vetores):
                escritor.writerow([linha["frase"], via]
                                  + [f"{float(v):.{CASAS}f}" for v in vetor])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
