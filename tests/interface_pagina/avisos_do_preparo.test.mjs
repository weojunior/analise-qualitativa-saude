// Requisitos: RF-02, RN-47
import assert from "node:assert/strict";
import test from "node:test";
import { esperar, modulo, naPagina, responderCom } from "./dom.mjs";

const { avisosDaPreparacao, mostrar } = await import(modulo("telas/calibrar.js"));
const { relerOrfa } = await import(modulo("tarefas.js"));
const { mudar } = await import(modulo("estado.js"));
const { h } = await import(modulo("dom.js"));

const PREPARE = { id: "prepare", titulo: "Preparação", resumo: "", grupo: "g", depende_de: [], varias: false, saidas: [], precisa_de_r: "nao", opcoes: [], na_analise_completa: false };
const LISTA = { itens: [], total: 0, iniciais: 0, preparada: true, editavel: true, problemas: [], pendentes: { incluir: [], retirar: [] }, perdida: false, ilegivel: false, tem_copia: false };
const RODADA = {
  id: "r01", nome: "Um", editavel: true, congelada: false, opcoes: {}, nomes_classes: {}, tarefas: [], listas_perdidas: [], numeros: [],
  preparacao: { atual: { opcoes: {} } }, analises: [{ analise: "prepare", situacao: "pronta", motivo: null }],
};

test("os avisos da última preparação ficam na tela Calibrar", () => {
  const recado = avisosDaPreparacao({ avisos: ["18 documentos têm rótulo repetido.", "2 linhas sem arquivo."] });
  assert.match(recado.textContent, /18 documentos têm rótulo repetido\./);
  assert.match(recado.textContent, /2 linhas sem arquivo\./);
  assert.equal(recado.querySelectorAll("li").length, 2);
});

test("sem aviso ou sem preparação, a tela não mostra recado", () => {
  assert.equal(avisosDaPreparacao({ avisos: [] }), null);
  assert.equal(avisosDaPreparacao({}), null);
  assert.equal(avisosDaPreparacao(null), null);
});

test("preparar de novo troca o aviso da preparação anterior pelo da nova", async () => {
  let ficha = { numeros: [], avisos: ["O rótulo E se repete."] };
  const tela = new AbortController();
  globalThis.history = { replaceState() {} };
  mudar({ estudo: { id: "e1", rodadas: [{ id: "r01", nome: "Um" }] }, tarefa: null, catalogo: { grupos: [], comandos: [PREPARE] }, rodada: RODADA });
  responderCom(({ endereco }) => ({ dados: endereco.includes("/listas/") ? LISTA
    : endereco.endsWith("/formas") ? { formas: [{ forma: "casa", vezes: 3, trechos: 2 }], total: 1 }
      : endereco.includes("/resultados/") ? ficha
        : endereco.includes("/api/tarefas/") ? { id: endereco.match(/tarefas\/(\w+)/)[1], rodada: "r01", comando: "prepare" } : RODADA }));
  const alvo = h("div");
  naPagina(alvo);
  await mostrar({ alvo, e: "e1", r: "r01", busca: new URLSearchParams(), sinal: tela.signal });
  assert.match(alvo.textContent, /O rótulo E se repete\./);

  async function prepararDeNovo(id, avisos) {
    ficha = { numeros: [], avisos };
    mudar({ rodada: { ...RODADA, tarefa_orfa: { id } } });
    await relerOrfa();
    await esperar(20);
  }
  await prepararDeNovo("t1", ["Falta um arquivo."]);
  assert.match(alvo.textContent, /Falta um arquivo\./);
  assert.doesNotMatch(alvo.textContent, /O rótulo E se repete/);
  await prepararDeNovo("t2", []);
  assert.doesNotMatch(alvo.textContent, /última preparação avisou|Falta um arquivo|Avisos? da última preparação/);
  tela.abort();
});
