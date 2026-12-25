import assert from "node:assert/strict";
import test from "node:test";
import { esperar, modulo, naPagina, responderCom } from "./dom.mjs";

const { mostrar } = await import(modulo("telas/buscar.js"));
const { verOcorrencias } = await import(modulo("partes/ocorrencias.js"));
const { mudar } = await import(modulo("estado.js"));
const { pedir } = await import(modulo("api.js"));
const { h } = await import(modulo("dom.js"));

const MUDOU = { status: 409, dados: { erro: "A pasta do estudo mudou de lugar. Prepare de novo.", motivo: "estudo_mudou" } };
const SUMIU = { status: 404, dados: { erro: "A pasta do corpus não existe mais em /pasta/corpus.", motivo: "corpus_ausente" } };

async function buscar(resposta) {
  globalThis.history = { replaceState() {} };
  mudar({ estudo: { id: "e1" }, rodada: { id: "r01", editavel: true, analises: [{ analise: "prepare", situacao: "desatualizada" }] } });
  responderCom(() => resposta);
  const alvo = h("div");
  naPagina(alvo);
  await mostrar({ alvo, sinal: new AbortController().signal, busca: new URLSearchParams("q=casa") });
  const erro = alvo.querySelector(".recado");
  return { texto: erro.textContent, acoes: erro.querySelectorAll(".botao").map((b) => [b.textContent, b.getAttribute("href")]) };
}

test("pasta do estudo em outro lugar: a busca explica e leva a Calibrar", async () => {
  const { texto, acoes } = await buscar(MUDOU);
  assert.match(texto, /A pasta do corpus não foi achada onde estava/);
  assert.deepEqual(acoes, [["Preparar em Calibrar", "#/e1/r01/calibrar"]]);
});

test("pasta do corpus que sumiu: a busca leva a abrir o estudo de novo, sem mostrar o caminho", async () => {
  const { texto, acoes } = await buscar(SUMIU);
  assert.match(texto, /A pasta do corpus não foi achada/);
  assert.doesNotMatch(texto, /\/pasta/);
  assert.deepEqual(acoes.map(([rotulo]) => rotulo), ["Abrir o estudo de novo", "Tentar de novo"]);
});

test("documento mudado leva a Calibrar com a frase do servidor", async () => {
  const { texto, acoes } = await buscar({ status: 409, dados: { erro: "Um documento mudou depois da preparação. Prepare de novo." } });
  assert.match(texto, /Um documento mudou/);
  assert.equal(acoes[0][0], "Preparar em Calibrar");
});

test("preparação danificada leva a Calibrar, sem nome de arquivo", async () => {
  const { texto, acoes } = await buscar({ status: 409, dados: { erro: "O arquivo prepared.json está danificado. Prepare de novo." } });
  assert.match(texto, /Um arquivo da preparação está danificado\. Prepare de novo\./);
  assert.doesNotMatch(texto, /prepared|run_/);
  assert.deepEqual(acoes.map(([rotulo]) => rotulo), ["Preparar em Calibrar"]);
});

test("com a preparação em curso a busca pede para esperar", async () => {
  const { acoes } = await buscar({ status: 409, dados: { erro: "O corpus está sendo preparado. Busque quando terminar." } });
  assert.deepEqual(acoes.map(([rotulo]) => rotulo), ["Tentar de novo"]);
});

test("o motivo que desliga um botão vem sem nome de arquivo", async () => {
  responderCom(() => ({ dados: { impedimento: "O arquivo prepared.json está danificado. Prepare de novo." } }));
  assert.equal((await pedir("/api/x")).impedimento, "Um arquivo da preparação está danificado. Prepare de novo.");
});

test("outro erro continua com Tentar de novo", async () => {
  const { acoes } = await buscar({ status: 500, dados: { erro: "A busca falhou." } });
  assert.deepEqual(acoes.map(([rotulo]) => rotulo), ["Tentar de novo"]);
});

test("a gaveta de ocorrências explica do mesmo jeito", async () => {
  responderCom(() => MUDOU);
  naPagina(h("div"));
  await verOcorrencias("casa");
  await esperar();
  assert.match(document.body.textContent, /A pasta do corpus não foi achada onde estava/);
  assert.match(document.body.textContent, /Preparar em Calibrar/);
});
