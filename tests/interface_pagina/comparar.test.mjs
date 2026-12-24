import assert from "node:assert/strict";
import test from "node:test";
import { acharBotao, esperar, modulo, naPagina, pedidos, responderCom } from "./dom.mjs";

const { escreverOpcao, mostrar } = await import(modulo("telas/comparar.js"));
const { mudar } = await import(modulo("estado.js"));
const { h } = await import(modulo("dom.js"));

const R1 = { id: "r01", nome: "Calibração", editavel: true };
const R2 = { id: "r02", nome: "Calibração 2", editavel: true };

async function abrir(rodadas, responder) {
  mudar({ estudo: { id: "e1", rodadas }, rodada: R1 });
  responderCom(responder);
  const alvo = h("div", { class: "tela" });
  naPagina(alvo);
  await mostrar({ alvo, sinal: new AbortController().signal, busca: new URLSearchParams("a=r01&b=r02") });
  return alvo;
}

test("com uma rodada só, a tela cria a segunda ali mesmo", async () => {
  const tela = await abrir([R1], ({ metodo }) => ({ dados: metodo === "POST" ? R2 : { id: "e1", rodadas: [R1, R2] } }));
  assert.equal(tela.querySelector("input").value, "Calibração 2");
  acharBotao(tela, "Nova rodada").click();
  await esperar();
  assert.deepEqual(pedidos[0].corpo, { nome: "Calibração 2", de: "r01" });
  assert.match(location.hash, /r02\/calibrar$/);
});

test("análise que não rodou aparece como não rodada, e não como padrão", () => {
  assert.equal(escreverOpcao("não rodada"), "não rodada");
  assert.equal(escreverOpcao(4), "4");
  assert.equal(escreverOpcao(null), "padrão");
});

test("lista que se perdeu diz por que não dá para comparar", async () => {
  globalThis.history = { replaceState() {} };
  const igual = { iguais: true, so_em_cada: [[], []] };
  const tela = await abrir([R1, R2], () => ({ dados: {
    numeros: [], formas: { em_comum: 0, so_em_cada: [[], []] }, opcoes: [],
    listas: { stopwords: { comparavel: false, iguais: false, motivo: "A lista de Calibração se perdeu.", so_em_cada: [[], []] }, sinonimos: igual, expressoes: igual },
  } }));
  assert.match(tela.textContent, /Palavras tiradasA lista de Calibração se perdeu\./);
  assert.doesNotMatch(tela.textContent, /Só em Calibração/);
});

test("as listas têm o mesmo nome das outras telas", async () => {
  const lista = { iguais: false, so_em_cada: [["dor"], []] };
  globalThis.history = { replaceState() {} };
  const tela = await abrir([R1, R2], () => ({ dados: {
    numeros: [], formas: { em_comum: 0, so_em_cada: [[], []] },
    opcoes: [{ rotulo: "Número de classes", titulo: "Classes", valores: [4, "não rodada"] }],
    listas: { stopwords: lista, sinonimos: lista, expressoes: lista },
  } }));
  assert.deepEqual(tela.querySelectorAll("h3").map((t) => t.textContent), ["Palavras tiradas", "Sinônimos", "Expressões"]);
  assert.match(tela.textContent, /Número de classes, em Classes.*não rodada/);
});
