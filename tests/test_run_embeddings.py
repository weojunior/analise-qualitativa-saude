# Requisitos: RN-41, RNF-08
"""Testes do ``run_embeddings.py`` com o codificador falso, sem torch e sem rede.

A pasta preparada é a do ``corpus_synth`` com a CHD feita (fixture
``preparada`` do ``conftest.py``). O ``carregar_codificador`` do script é
trocado pelo codificador falso; os testes de modelo ausente, hash errado e
dependência ausente usam o carregador de verdade.
"""

from __future__ import annotations

import csv
import hashlib
import json
import os
import socket
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

import numpy as np
import pytest
from sklearn.metrics import adjusted_rand_score

import run_embeddings
from conftest import CodificadorFalso
from labiialex_pipeline import modelo_embeddings
from labiialex_pipeline.modelo_embeddings import (
    DISTRIBUICOES_DO_MODELO,
    VARIAVEIS_OFFLINE,
    ArquivoDoModelo,
    pasta_padrao_do_modelo,
)

REPO_ROOT = Path(__file__).resolve().parents[1]
#: Palavra inventada que os testes põem em toda UCE para caçar vazamento.
SENTINELA = "zqsegredoxw"
#: Saídas de texto da etapa (o vetores.npy é binário).
SAIDAS_DE_TEXTO = (
    "topicos_embeddings.csv", "topicos_embeddings_termos.csv",
    "topicos_embeddings_rotulos.csv", "topicos_embeddings_similaridade.csv",
    "topicos_embeddings_representativas.csv", "topicos_embeddings.json",
    "vetores_ids.csv", "manifesto_embeddings.json",
)


def _ler_csv(caminho: Path) -> list[dict[str, str]]:
    with caminho.open(encoding="utf-8", newline="") as arquivo:
        return list(csv.DictReader(arquivo, delimiter=";"))


def _textos(preparada: Path) -> list[dict[str, str]]:
    return _ler_csv(preparada / "uce_texts.csv")


def _gravar_textos(preparada: Path, linhas: list[tuple[str, str]]) -> None:
    with (preparada / "uce_texts.csv").open("w", encoding="utf-8", newline="") as saida:
        escritor = csv.writer(saida, delimiter=";")
        escritor.writerow(["uce_id", "texto"])
        escritor.writerows(linhas)


@pytest.fixture()
def chamadas() -> list[tuple[Path, int]]:
    return []


@pytest.fixture()
def falso(
    monkeypatch: pytest.MonkeyPatch, chamadas: list[tuple[Path, int]],
) -> CodificadorFalso:
    """Troca o carregador do script pelo codificador falso (capacidade 12)."""
    codificador = CodificadorFalso(12)

    def _carregar(pasta: Path, threads: int) -> CodificadorFalso:
        chamadas.append((pasta, threads))
        return codificador

    monkeypatch.setattr(run_embeddings, "carregar_codificador", _carregar)
    return codificador


@pytest.fixture()
def modelo_pequeno(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Pasta de modelo com um arquivo pequeno e a lista apontando para ele."""
    pasta = tmp_path / "modelo"
    pasta.mkdir()
    conteudo = b"pesos falsos"
    (pasta / "model.safetensors").write_bytes(conteudo)
    monkeypatch.setattr(modelo_embeddings, "ARQUIVOS_DO_MODELO", (ArquivoDoModelo(
        "model.safetensors", len(conteudo), hashlib.sha256(conteudo).hexdigest()),))
    return pasta


# ------------------------------------------------------------ caminho feliz


def test_run_embeddings_grava_as_saidas_e_o_manifesto(
    preparada: Path, falso: CodificadorFalso, rodar: Callable[..., int],
) -> None:
    """RN-41 O script grava os CSV, o JSON, os vetores e o manifesto."""
    # Act
    codigo = rodar(run_embeddings, "--prepared", str(preparada), "--k", "3")

    # Assert
    assert codigo == 0
    pasta = preparada / "embeddings"
    for nome in SAIDAS_DE_TEXTO + ("vetores.npy",):
        assert (pasta / nome).is_file(), nome
    n_uce = len(_textos(preparada))
    linhas = _ler_csv(pasta / "topicos_embeddings.csv")
    assert list(linhas[0]) == ["uce_id", "topico", "similaridade"]
    assert [l["uce_id"] for l in linhas] == [l["uce_id"] for l in _textos(preparada)]
    assert {l["topico"] for l in linhas} == {"1", "2", "3"}
    assert len(linhas) == n_uce
    assert all(len(l["similaridade"].split(".")[1]) == 6 for l in linhas)


def test_run_embeddings_numera_os_topicos_pelo_tamanho(
    preparada: Path, falso: CodificadorFalso, rodar: Callable[..., int],
) -> None:
    # Act
    rodar(run_embeddings, "--prepared", str(preparada), "--k", "3")

    # Assert
    linhas = _ler_csv(preparada / "embeddings" / "topicos_embeddings.csv")
    tamanhos = [sum(l["topico"] == str(t) for l in linhas) for t in (1, 2, 3)]
    assert tamanhos == sorted(tamanhos, reverse=True)
    rotulos = _ler_csv(preparada / "embeddings" / "topicos_embeddings_rotulos.csv")
    assert [int(r["n_uce"]) for r in rotulos] == tamanhos
    assert list(rotulos[0]) == ["topico", "n_uce", "rotulo", "termos"]


def test_run_embeddings_k3_segue_os_tres_assuntos_do_synth(
    preparada: Path, falso: CodificadorFalso, rodar: Callable[..., int],
) -> None:
    """Com o falso (média de vetores aleatórios por palavra), Rand 0,838.

    A separação completa dos três assuntos é conferida com o modelo real, no
    teste local ``test_embeddings_modelo_real.py``. Aqui o limiar pega a troca
    de ids entre linhas, que derruba o Rand para perto de 0.
    """
    # Act
    rodar(run_embeddings, "--prepared", str(preparada), "--k", "3")

    # Assert
    linhas = _ler_csv(preparada / "embeddings" / "topicos_embeddings.csv")
    assunto = [l["uce_id"][:3] for l in linhas]
    assert adjusted_rand_score(assunto, [l["topico"] for l in linhas]) > 0.8


def test_run_embeddings_grava_o_json_da_etapa(
    preparada: Path, falso: CodificadorFalso, rodar: Callable[..., int],
) -> None:
    # Act
    rodar(run_embeddings, "--prepared", str(preparada), "--k", "3")

    # Assert
    pasta = preparada / "embeddings"
    dados = json.loads((pasta / "topicos_embeddings.json").read_text(encoding="utf-8"))
    n_uce = len(_textos(preparada))
    assert dados["modelo"]["id"] == "codificador-falso"
    assert dados["k"] == 3
    assert dados["semente"] == 42
    assert dados["n_init"] == 10
    assert dados["algoritmo"] == "lloyd"
    assert dados["dimensao"] == 16
    assert dados["capacidade_do_bloco"] == 12
    assert dados["threads"] == 1
    assert dados["n_uce_com_texto"] == n_uce
    assert dados["n_uce_sem_texto"] == 0
    assert list(dados["tamanhos"]) == ["1", "2", "3"]
    assert sum(dados["tamanhos"].values()) == n_uce
    assert dados["vetores_gravados"] is True
    sha = hashlib.sha256((pasta / "vetores.npy").read_bytes()).hexdigest()
    assert dados["sha256_vetores_npy"] == sha
    assert dados["n_uce_comparadas_chd"] == n_uce
    assert 0 <= dados["rand_ajustado_chd"] <= 1


def test_run_embeddings_conta_as_uces_com_mais_de_um_bloco(
    preparada: Path, falso: CodificadorFalso, rodar: Callable[..., int],
) -> None:
    # Arrange: capacidade 12 do falso, em palavras
    esperado = sum(len(l["texto"].split()) > 12 for l in _textos(preparada))
    blocos = sum(-(-len(l["texto"].split()) // 12) for l in _textos(preparada))

    # Act
    rodar(run_embeddings, "--prepared", str(preparada), "--k", "3")

    # Assert
    dados = json.loads((preparada / "embeddings" / "topicos_embeddings.json")
                       .read_text(encoding="utf-8"))
    assert esperado > 0
    assert dados["n_uce_mais_de_um_bloco"] == esperado
    assert dados["n_blocos"] == blocos
    assert len(falso.blocos_recebidos) == blocos
    assert max(falso.blocos_recebidos) == 12


def test_run_embeddings_grava_vetores_float32_sem_pickle_e_os_ids(
    preparada: Path, falso: CodificadorFalso, rodar: Callable[..., int],
) -> None:
    # Act
    rodar(run_embeddings, "--prepared", str(preparada), "--k", "3")

    # Assert
    pasta = preparada / "embeddings"
    vetores = np.load(pasta / "vetores.npy", allow_pickle=False)
    ids = _ler_csv(pasta / "vetores_ids.csv")
    assert vetores.dtype == np.float32
    assert vetores.shape == (len(_textos(preparada)), 16)
    assert [l["uce_id"] for l in ids] == [l["uce_id"] for l in _textos(preparada)]
    np.testing.assert_allclose(np.linalg.norm(vetores, axis=1), 1, atol=1e-6)


def test_run_embeddings_avisa_que_os_vetores_sao_dado_sensivel(
    preparada: Path, falso: CodificadorFalso, rodar: Callable[..., int],
    capsys: pytest.CaptureFixture[str],
) -> None:
    # Act
    rodar(run_embeddings, "--prepared", str(preparada), "--k", "3")

    # Assert
    saida = capsys.readouterr().out
    assert ">>> AVISO: embeddings/vetores.npy" in saida
    assert "sensível" in saida


def test_run_embeddings_grava_csv_com_aspas_quando_o_id_pede(
    preparada: Path, falso: CodificadorFalso, rodar: Callable[..., int],
) -> None:
    """RN-41 O csv.writer protege o uce_id com ponto e vírgula e aspas."""
    # Arrange
    estranho = 'uce;com "aspas"'
    linhas = [(l["uce_id"], l["texto"]) for l in _textos(preparada)]
    antigo = linhas[0][0]
    linhas[0] = (estranho, linhas[0][1])
    _gravar_textos(preparada, linhas)
    with (preparada / "dtm.csv").open(encoding="utf-8", newline="") as arquivo:
        matriz = list(csv.reader(arquivo, delimiter=";"))
    matriz = [[estranho if i > 0 and linha[0] == antigo and j == 0 else c
               for j, c in enumerate(linha)] for i, linha in enumerate(matriz)]
    with (preparada / "dtm.csv").open("w", encoding="utf-8", newline="") as saida:
        csv.writer(saida, delimiter=";").writerows(matriz)

    # Act
    codigo = rodar(run_embeddings, "--prepared", str(preparada), "--k", "3")

    # Assert
    assert codigo == 0
    topicos = _ler_csv(preparada / "embeddings" / "topicos_embeddings.csv")
    assert [l["uce_id"] for l in topicos] == [
        uce for uce, texto in linhas if texto.strip()]
    assert all(set(l) == {"uce_id", "topico", "similaridade"} for l in topicos)
    ids = _ler_csv(preparada / "embeddings" / "vetores_ids.csv")
    assert ids[0]["uce_id"] == estranho


@pytest.mark.parametrize(("valor", "esperado"), [
    (-1e-9, "0.000000"), (0.0, "0.000000"), (-0.5, "-0.500000"),
    (0.1234567, "0.123457"),
])
def test_fmt_nao_grava_menos_zero(valor: float, esperado: str) -> None:
    """RN-41 Cosseno com 6 casas e sem -0."""
    # Act / Assert
    assert run_embeddings._fmt(valor) == esperado


def test_run_embeddings_sem_vetores_nao_grava_e_apaga_os_antigos(
    preparada: Path, falso: CodificadorFalso, rodar: Callable[..., int],
    capsys: pytest.CaptureFixture[str],
) -> None:
    # Arrange: uma rodada com vetores antes
    rodar(run_embeddings, "--prepared", str(preparada), "--k", "3")
    capsys.readouterr()

    # Act
    codigo = rodar(run_embeddings, "--prepared", str(preparada), "--k", "3",
                   "--sem-vetores")

    # Assert
    pasta = preparada / "embeddings"
    assert codigo == 0
    assert not (pasta / "vetores.npy").exists()
    assert not (pasta / "vetores_ids.csv").exists()
    dados = json.loads((pasta / "topicos_embeddings.json").read_text(encoding="utf-8"))
    assert dados["vetores_gravados"] is False
    assert len(dados["sha256_vetores_npy"]) == 64
    assert "AVISO: embeddings/vetores.npy" not in capsys.readouterr().out


def test_run_embeddings_grava_termos_representativas_e_similaridade(
    preparada: Path, falso: CodificadorFalso, rodar: Callable[..., int],
) -> None:
    # Act
    rodar(run_embeddings, "--prepared", str(preparada), "--k", "3")

    # Assert
    pasta = preparada / "embeddings"
    termos = _ler_csv(pasta / "topicos_embeddings_termos.csv")
    assert list(termos[0]) == ["topico", "rank", "forma", "qui2", "sinal",
                               "n_topico", "n_total"]
    assert {t["sinal"] for t in termos} <= {"+", "-"}
    assert all(float(t["qui2"]) >= 3.84 for t in termos)
    rep = _ler_csv(pasta / "topicos_embeddings_representativas.csv")
    assert list(rep[0]) == ["topico", "rank", "uce_id", "similaridade"]
    assert len(rep) == 15
    sim = _ler_csv(pasta / "topicos_embeddings_similaridade.csv")
    assert [(s["topico_a"], s["topico_b"]) for s in sim] == [
        ("1", "2"), ("1", "3"), ("2", "3")]


def test_run_embeddings_repete_as_saidas_byte_a_byte(
    preparada: Path, falso: CodificadorFalso, rodar: Callable[..., int],
) -> None:
    # Arrange
    pasta = preparada / "embeddings"
    rodar(run_embeddings, "--prepared", str(preparada), "--k", "3")
    primeira = {n: (pasta / n).read_bytes() for n in SAIDAS_DE_TEXTO[:-1]}
    primeira["vetores.npy"] = (pasta / "vetores.npy").read_bytes()

    # Act
    rodar(run_embeddings, "--prepared", str(preparada), "--k", "3")

    # Assert
    for nome, conteudo in primeira.items():
        assert (pasta / nome).read_bytes() == conteudo, nome


def test_run_embeddings_tira_as_uces_sem_texto(
    preparada: Path, falso: CodificadorFalso, rodar: Callable[..., int],
) -> None:
    # Arrange
    linhas = [(l["uce_id"], l["texto"]) for l in _textos(preparada)]
    linhas[0] = (linhas[0][0], "   ")
    linhas[5] = (linhas[5][0], "")
    _gravar_textos(preparada, linhas)

    # Act
    codigo = rodar(run_embeddings, "--prepared", str(preparada), "--k", "3")

    # Assert
    assert codigo == 0
    pasta = preparada / "embeddings"
    dados = json.loads((pasta / "topicos_embeddings.json").read_text(encoding="utf-8"))
    assert dados["n_uce_sem_texto"] == 2
    ids = [l["uce_id"] for l in _ler_csv(pasta / "topicos_embeddings.csv")]
    assert linhas[0][0] not in ids and linhas[5][0] not in ids


def test_run_embeddings_sem_chd_deixa_o_rand_nulo(
    preparada: Path, falso: CodificadorFalso, rodar: Callable[..., int],
) -> None:
    # Arrange
    (preparada / "chd" / "chd_classes.csv").unlink()

    # Act
    codigo = rodar(run_embeddings, "--prepared", str(preparada), "--k", "3")

    # Assert
    dados = json.loads((preparada / "embeddings" / "topicos_embeddings.json")
                       .read_text(encoding="utf-8"))
    assert codigo == 0
    assert dados["rand_ajustado_chd"] is None
    assert dados["n_uce_comparadas_chd"] == 0


def test_run_embeddings_passa_threads_e_a_pasta_padrao_do_modelo(
    preparada: Path, falso: CodificadorFalso, rodar: Callable[..., int],
    chamadas: list[tuple[Path, int]],
) -> None:
    # Act
    rodar(run_embeddings, "--prepared", str(preparada), "--k", "3",
          "--threads", "3")

    # Assert
    assert chamadas == [(pasta_padrao_do_modelo(), 3)]


def test_run_embeddings_expande_o_til_do_modelo(
    preparada: Path, falso: CodificadorFalso, rodar: Callable[..., int],
    chamadas: list[tuple[Path, int]],
) -> None:
    # Act
    rodar(run_embeddings, "--prepared", str(preparada), "--k", "3",
          "--modelo", "~/meu_modelo")

    # Assert
    assert chamadas == [(Path.home() / "meu_modelo", 1)]


def test_run_embeddings_manifesto_traz_as_versoes_e_so_as_opcoes_do_script(
    preparada: Path, falso: CodificadorFalso, rodar: Callable[..., int],
) -> None:
    # Act
    rodar(run_embeddings, "--prepared", str(preparada), "--k", "3",
          "--modelo", str(Path.home() / "outro"))

    # Assert
    texto = (preparada / "embeddings" / "manifesto_embeddings.json").read_text(
        encoding="utf-8")
    dados = json.loads(texto)
    assert dados["etapa"] == "embeddings"
    assert dados["parametros"] == {"k": 3, "sem_vetores": False, "threads": 1}
    assert set(DISTRIBUICOES_DO_MODELO) <= set(dados["pacotes"])
    assert str(Path.home()) not in texto


# ------------------------------------------------------------ sem rede


def test_run_embeddings_liga_o_modo_offline_ao_ser_importado() -> None:
    # Act
    codigo = subprocess.run(
        [sys.executable, "-c",
         "import os, run_embeddings; "
         "print(os.environ['HF_HUB_OFFLINE'], os.environ['TRANSFORMERS_OFFLINE'])"],
        cwd=REPO_ROOT, capture_output=True, text=True, check=False,
        env={k: v for k, v in os.environ.items() if k not in VARIAVEIS_OFFLINE},
    )

    # Assert
    assert codigo.returncode == 0, codigo.stderr
    assert codigo.stdout.split() == ["1", "1"]


def test_run_embeddings_roda_inteiro_sem_conectar_a_rede(
    preparada: Path, falso: CodificadorFalso, rodar: Callable[..., int],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """RN-41 O caminho inteiro roda sem abrir conexão."""
    # Arrange
    conexoes: list[object] = []

    def _proibido(self: socket.socket, endereco: object) -> None:
        conexoes.append(endereco)
        raise OSError("rede proibida no teste")

    monkeypatch.setattr(socket.socket, "connect", _proibido)

    # Act
    codigo = rodar(run_embeddings, "--prepared", str(preparada), "--k", "3")

    # Assert
    assert codigo == 0
    assert conexoes == []


def test_run_embeddings_nao_importa_pandas_nem_matplotlib() -> None:
    # Act: com os dois bloqueados, o import falharia se o script os usasse
    codigo = subprocess.run(
        [sys.executable, "-c",
         "import sys; sys.modules['pandas'] = None; "
         "sys.modules['matplotlib'] = None; "
         "sys.modules['sentence_transformers'] = None; "
         "import run_embeddings"],
        cwd=REPO_ROOT, capture_output=True, text=True, check=False,
    )

    # Assert
    assert codigo.returncode == 0, codigo.stderr


# ------------------------------------------------------------ sem texto no console


def test_run_embeddings_nao_poe_texto_da_uce_no_console_nem_nas_saidas(
    preparada: Path, falso: CodificadorFalso, rodar: Callable[..., int],
    capsys: pytest.CaptureFixture[str],
) -> None:
    """RN-41 Nenhum texto de UCE no console nem nas saídas."""
    # Arrange: a sentinela entra em todo texto e não está na matriz
    linhas = [(l["uce_id"], f"{l['texto']} {SENTINELA}") for l in _textos(preparada)]
    _gravar_textos(preparada, linhas)

    # Act
    codigo = rodar(run_embeddings, "--prepared", str(preparada), "--k", "3")

    # Assert
    assert codigo == 0
    console = capsys.readouterr()
    assert SENTINELA not in console.out + console.err
    for nome in SAIDAS_DE_TEXTO:
        texto = (preparada / "embeddings" / nome).read_text(encoding="utf-8")
        assert SENTINELA not in texto, nome
        assert linhas[0][1][:30] not in texto, nome


def test_run_embeddings_console_so_tem_contagens_e_caminhos(
    preparada: Path, falso: CodificadorFalso, rodar: Callable[..., int],
    capsys: pytest.CaptureFixture[str],
) -> None:
    # Arrange: palavras de 4 letras ou mais do corpus e das formas da matriz
    palavras = {p for l in _textos(preparada) for p in l["texto"].lower().split()
                if len(p) >= 4 and p.isalpha()}

    # Act
    rodar(run_embeddings, "--prepared", str(preparada), "--k", "3")

    # Assert
    console = capsys.readouterr()
    no_console = {p.strip(".,:;()").lower()
                  for p in (console.out + console.err).split()}
    assert palavras & no_console == set()


# ------------------------------------------------------------ erros


def _rodar_com_erro(
    rodar: Callable[..., int], capsys: pytest.CaptureFixture[str],
    preparada: Path, *args: str,
) -> str:
    codigo = rodar(run_embeddings, "--prepared", str(preparada), *args)
    console = capsys.readouterr()
    assert codigo == 2
    assert console.err.startswith("ERRO: ")
    assert "Traceback" not in console.err
    assert not (preparada / "embeddings").exists()
    return console.err


def test_sem_uce_texts_para_sem_criar_a_pasta(
    preparada: Path, falso: CodificadorFalso, rodar: Callable[..., int],
    capsys: pytest.CaptureFixture[str],
) -> None:
    # Arrange
    (preparada / "uce_texts.csv").unlink()

    # Act
    erro = _rodar_com_erro(rodar, capsys, preparada, "--k", "3")

    # Assert
    assert "uce_texts.csv" in erro


def test_sem_dtm_para_sem_criar_a_pasta(
    preparada: Path, falso: CodificadorFalso, rodar: Callable[..., int],
    capsys: pytest.CaptureFixture[str],
) -> None:
    # Arrange
    (preparada / "dtm.csv").unlink()

    # Act
    erro = _rodar_com_erro(rodar, capsys, preparada, "--k", "3")

    # Assert
    assert "dtm.csv" in erro


def test_chd_classes_fora_do_utf8_para(
    preparada: Path, falso: CodificadorFalso, rodar: Callable[..., int],
    capsys: pytest.CaptureFixture[str], chamadas: list[tuple[Path, int]],
) -> None:
    """RNF-08 O chd_classes.csv em Latin-1 para com ERRO e código 2."""
    # Arrange
    (preparada / "chd" / "chd_classes.csv").write_bytes(
        "uce_id;classe_py\nação;1\n".encode("latin-1"))

    # Act
    erro = _rodar_com_erro(rodar, capsys, preparada, "--k", "3")

    # Assert
    assert "chd_classes.csv" in erro
    assert "UTF-8" in erro
    assert chamadas == []


def test_pasta_preparada_inexistente_para(
    tmp_path: Path, falso: CodificadorFalso, rodar: Callable[..., int],
    capsys: pytest.CaptureFixture[str],
) -> None:
    # Act
    codigo = rodar(run_embeddings, "--prepared", str(tmp_path / "x"), "--k", "3")

    # Assert
    assert codigo == 2
    assert capsys.readouterr().err.startswith("ERRO: ")
    assert not (tmp_path / "x").exists()


@pytest.mark.parametrize("k", ["1", "0", "-2", "71", "51"])
def test_k_fora_da_faixa_para_antes_de_carregar_o_modelo(
    preparada: Path, falso: CodificadorFalso, rodar: Callable[..., int],
    capsys: pytest.CaptureFixture[str], chamadas: list[tuple[Path, int]], k: str,
) -> None:
    # Act
    erro = _rodar_com_erro(rodar, capsys, preparada, "--k", k)

    # Assert
    assert "de 2 a 50" in erro
    assert chamadas == []


def test_k_no_teto_da_faixa_roda(
    preparada: Path, falso: CodificadorFalso, rodar: Callable[..., int],
) -> None:
    # Arrange: 4 UCEs com texto dão K máximo 3
    linhas = [(l["uce_id"], l["texto"]) for l in _textos(preparada)]
    _gravar_textos(preparada, linhas[:4])

    # Act
    codigo = rodar(run_embeddings, "--prepared", str(preparada), "--k", "3")

    # Assert
    assert codigo == 0


def test_uces_sem_texto_demais_para(
    preparada: Path, falso: CodificadorFalso, rodar: Callable[..., int],
    capsys: pytest.CaptureFixture[str],
) -> None:
    """RNF-08 Menos de 3 UCEs com texto param com ERRO e código 2."""
    # Arrange
    linhas = [(l["uce_id"], "" if i > 1 else l["texto"])
              for i, l in enumerate(_textos(preparada))]
    _gravar_textos(preparada, linhas)

    # Act
    erro = _rodar_com_erro(rodar, capsys, preparada, "--k", "2")

    # Assert
    assert "UCEs com texto" in erro


def test_uce_texts_sem_a_coluna_texto_para(
    preparada: Path, falso: CodificadorFalso, rodar: Callable[..., int],
    capsys: pytest.CaptureFixture[str],
) -> None:
    # Arrange
    (preparada / "uce_texts.csv").write_text("uce_id;outra\na;b\n", encoding="utf-8")

    # Act
    erro = _rodar_com_erro(rodar, capsys, preparada, "--k", "2")

    # Assert
    assert "texto" in erro


def test_uce_texts_com_id_repetido_para_sem_o_texto(
    preparada: Path, falso: CodificadorFalso, rodar: Callable[..., int],
    capsys: pytest.CaptureFixture[str],
) -> None:
    # Arrange
    linhas = [(l["uce_id"], l["texto"]) for l in _textos(preparada)]
    linhas[3] = (linhas[2][0], f"{SENTINELA} repetida")
    _gravar_textos(preparada, linhas)

    # Act
    erro = _rodar_com_erro(rodar, capsys, preparada, "--k", "3")

    # Assert
    assert "repetido" in erro
    assert SENTINELA not in erro


def test_pasta_embeddings_que_e_arquivo_para(
    preparada: Path, falso: CodificadorFalso, rodar: Callable[..., int],
    capsys: pytest.CaptureFixture[str],
) -> None:
    # Arrange
    (preparada / "embeddings").write_text("x", encoding="utf-8")

    # Act
    codigo = rodar(run_embeddings, "--prepared", str(preparada), "--k", "3")

    # Assert
    assert codigo == 2
    assert "não é uma pasta" in capsys.readouterr().err
    assert (preparada / "embeddings").read_text(encoding="utf-8") == "x"


def test_saida_que_e_pasta_para_sem_gravar(
    preparada: Path, falso: CodificadorFalso, rodar: Callable[..., int],
    capsys: pytest.CaptureFixture[str],
) -> None:
    # Arrange
    (preparada / "embeddings" / "vetores.npy").mkdir(parents=True)

    # Act
    codigo = rodar(run_embeddings, "--prepared", str(preparada), "--k", "3")

    # Assert
    assert codigo == 2
    assert "não é um arquivo" in capsys.readouterr().err
    assert sorted(p.name for p in (preparada / "embeddings").iterdir()) == [
        "vetores.npy"]


def test_modelo_ausente_para_com_erro(
    preparada: Path, rodar: Callable[..., int], capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
) -> None:
    # Act
    erro = _rodar_com_erro(rodar, capsys, preparada, "--k", "3",
                           "--modelo", str(tmp_path / "sem_modelo"))

    # Assert
    assert "baixar_modelo_embeddings.py" in erro


def test_modelo_com_hash_errado_para_com_erro(
    preparada: Path, rodar: Callable[..., int], capsys: pytest.CaptureFixture[str],
    modelo_pequeno: Path,
) -> None:
    """RNF-08 Arquivo do modelo com SHA-256 errado para com ERRO."""
    # Arrange: mesmo tamanho, outro conteúdo
    (modelo_pequeno / "model.safetensors").write_bytes(b"PESOS FALSOS")

    # Act
    erro = _rodar_com_erro(rodar, capsys, preparada, "--k", "3",
                           "--modelo", str(modelo_pequeno))

    # Assert
    assert "SHA-256" in erro


def test_dependencia_ausente_para_com_erro(
    preparada: Path, rodar: Callable[..., int], capsys: pytest.CaptureFixture[str],
    modelo_pequeno: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Arrange
    monkeypatch.setitem(sys.modules, "sentence_transformers", None)

    # Act
    erro = _rodar_com_erro(rodar, capsys, preparada, "--k", "3",
                           "--modelo", str(modelo_pequeno))

    # Assert
    assert "instale requirements_embeddings.txt" in erro


def test_threads_zero_e_recusado_pelo_argparse(
    preparada: Path, falso: CodificadorFalso, rodar: Callable[..., int],
) -> None:
    # Act / Assert
    with pytest.raises(SystemExit) as info:
        rodar(run_embeddings, "--prepared", str(preparada), "--k", "3",
              "--threads", "0")
    assert info.value.code == 2
    assert not (preparada / "embeddings").exists()


def test_k_e_obrigatorio(
    preparada: Path, falso: CodificadorFalso, rodar: Callable[..., int],
) -> None:
    # Act / Assert
    with pytest.raises(SystemExit) as info:
        rodar(run_embeddings, "--prepared", str(preparada))
    assert info.value.code == 2


def test_gitignore_cobre_a_pasta_embeddings_e_os_npy() -> None:
    # Arrange
    linhas = (REPO_ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()

    # Assert: o fixture sintético fica de fora da regra
    assert "embeddings/" in linhas
    assert "*.npy" in linhas
    assert "!tests/fixtures/embeddings/" in linhas
    assert linhas.index("!tests/fixtures/embeddings/") > linhas.index("embeddings/")


def test_gitignore_cobre_o_ambiente_virtual_dos_embeddings() -> None:
    """RN-41 O .venv-embeddings do README fica fora do Git."""
    # Arrange
    linhas = (REPO_ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()

    # Assert
    assert ".venv-embeddings/" in linhas


# ----------------------------------------------- figura da semelhança (RF-06)

FIGURA = "topicos_embeddings_similaridade.png"


def _sem_o_matplotlib(monkeypatch: pytest.MonkeyPatch) -> None:
    """Imita o ambiente dos embeddings, que não tem o matplotlib."""
    monkeypatch.setitem(sys.modules, "labiialex_pipeline.figuras_classes", None)


@pytest.mark.parametrize("aqui", [True, False])
def test_run_embeddings_grava_a_figura_com_ou_sem_o_matplotlib(
    preparada: Path, falso: CodificadorFalso, rodar: Callable[..., int],
    monkeypatch: pytest.MonkeyPatch, aqui: bool,
) -> None:
    """RF-06 Sem o matplotlib, o Python do programa desenha a mesma figura."""
    args = ("--prepared", str(preparada), "--k", "3")
    rodar(run_embeddings, *args)
    esperada = (preparada / "embeddings" / FIGURA).read_bytes()
    if not aqui:
        _sem_o_matplotlib(monkeypatch)
        monkeypatch.setenv("LABIIALEX_PYTHON", sys.executable)

    assert rodar(run_embeddings, *args) == 0

    assert (preparada / "embeddings" / FIGURA).read_bytes() == esperada


def test_run_embeddings_sem_python_que_desenhe_avisa_e_apaga_a_antiga(
    preparada: Path, falso: CodificadorFalso, rodar: Callable[..., int],
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    """RF-06 Sem quem desenhe, os números saem, e a etapa avisa."""
    args = ("--prepared", str(preparada), "--k", "3")
    rodar(run_embeddings, *args)
    _sem_o_matplotlib(monkeypatch)
    monkeypatch.setenv("LABIIALEX_PYTHON", str(preparada / "nao_existe"))

    assert rodar(run_embeddings, *args) == 0

    pasta = preparada / "embeddings"
    assert not (pasta / FIGURA).exists()
    assert (pasta / "topicos_embeddings_similaridade.csv").is_file()
    assert run_embeddings.AVISO_SEM_FIGURA in capsys.readouterr().out
    manifesto = json.loads((pasta / "manifesto_embeddings.json").read_text("utf-8"))
    assert run_embeddings.AVISO_SEM_FIGURA in manifesto["avisos"]
