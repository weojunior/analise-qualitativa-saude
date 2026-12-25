import assert from "node:assert/strict";
import test from "node:test";
import { esperar, modulo, naPagina, responderCom } from "./dom.mjs";

const { corpoDaRede } = await import(modulo("partes/corpos.js"));
const { mudar } = await import(modulo("estado.js"));

test("o cartão do grupo usa o número da tabela e do CSV, e não a ordem de tamanho", async () => {
  const linhas = [["arroz", "9", "0"], ["casa", "40", "4"], ["voltar", "20", "4"], ["dose", "12", "4"], ["fé", "3", "10"], ["mar", "5", "2"], ["sal", "4", "2"]];
  responderCom(() => ({ dados: { colunas: ["forma", "frequencia", "comunidade"], tipos: ["texto", "numero", "numero"], linhas, inicio: 0, limite: 500, total: linhas.length } }));
  mudar({ estudo: { id: "e1" }, tarefa: null, rodada: { id: "r01", editavel: false, analises: [] } });
  const resultado = { figuras: [], rodada_em: "x", tabelas: [{ arquivo: "simi/simi_nodes.csv", titulo: "Palavras e grupos" }] };
  naPagina(corpoDaRede(resultado, { sinal: new AbortController().signal }));
  await esperar();
  const cartoes = document.body.querySelector(".grupos-de-palavras").children.map((d) => [d.querySelector("dt").childNodes[0].textContent, d.querySelector("button").childNodes[0].textContent]);
  assert.deepEqual(cartoes, [["Grupo 0", "arroz"], ["Grupo 2", "mar"], ["Grupo 4", "casa"], ["Grupo 10", "fé"]]);
});
