import assert from "node:assert/strict";
import test from "node:test";
import { modulo } from "./dom.mjs";

const { corpoGenerico } = await import(modulo("partes/generico.js"));
const { h } = await import(modulo("dom.js"));
const { mudar } = await import(modulo("estado.js"));
mudar({
  estudo: { id: "e1" }, rodada: { id: "r01" },
  catalogo: { comandos: [{ id: "arvore", varias: false, traz_texto_do_corpus: true, opcoes: [], saidas: [] }] },
});

const FIGURA = { titulo: "Árvore de palavras", descricao: "Como ler.", arquivo: "extras/a.png" };
const TABELA = { titulo: "Ramos", descricao: "Uma linha por ramo.", arquivo: "extras/a.csv" };
const desenhar = (tabelas) => h("div", null, corpoGenerico({ figuras: [FIGURA], tabelas, paginas: [], variantes: [] }, { id: "arvore" }));

test("a figura da análise com texto do corpus aparece aberta", () => {
  const corpo = desenhar([{ ...TABELA, principal: false }]);
  assert.equal(corpo.querySelectorAll("figure").length, 1);
});

test("o convite para abrir a tabela só sai quando há tabela para abrir", () => {
  const convite = /Abra para ler/;
  assert.doesNotMatch(desenhar([{ ...TABELA, principal: false }]).textContent, convite);
  assert.match(desenhar([{ ...TABELA, principal: true }]).textContent, convite);
});
