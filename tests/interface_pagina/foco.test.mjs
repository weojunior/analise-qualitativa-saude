import assert from "node:assert/strict";
import test from "node:test";
import { esperar, modulo, naPagina, responderCom } from "./dom.mjs";

const { moldeDaAnalise } = await import(modulo("partes/molde.js"));
const { numeros } = await import(modulo("partes/numeros.js"));
const { mudar } = await import(modulo("estado.js"));
const { h } = await import(modulo("dom.js"));

const LABBE = { id: "labbe", titulo: "Distância", resumo: "", grupo: "principais", depende_de: [], opcoes: [], varias: false, saidas: [], precisa_de_r: "nao" };
const VAZIO = { situacao: "nao_rodada", rodada_em: null, como_ler: ["Leia assim."], cuidados: [], ultima_falha: null };
const PRONTO = { ...VAZIO, situacao: "pronta", rodada_em: "2026-12-24T10:00:00-03:00", numeros: [], avisos: [], figuras: [], tabelas: [], paginas: [], outros: [], parametros: {} };
const rodada = (analise) => ({ id: "r01", editavel: true, opcoes: {}, analises: [{ analise: "prepare", situacao: "pronta" }, analise] });

/** Monta o molde com a análise por rodar e devolve como terminar a rodada dela. */
async function abrirPorRodar() {
  let resposta = VAZIO;
  responderCom(({ endereco }) => ({ dados: endereco.includes("/resultados/") ? resposta : { impedimento: null } }));
  mudar({ estudo: { id: "e1" }, tarefa: null, catalogo: { grupos: [], comandos: [LABBE] }, rodada: rodada({ analise: "labbe", situacao: "nao_rodada", rodada_em: null }) });
  const titulo = h("h1", { tabindex: "-1" }, "Distância");
  const acoes = h("div", { class: "acoes" });
  const { elemento, pronto } = moldeDaAnalise("labbe", { sinal: new AbortController().signal, cabeca: { titulo, acoes }, corpo: () => h("p", null, "resultado") });
  naPagina(titulo, acoes, elemento);
  await pronto;
  return { titulo, acoes, elemento, async situar(situacao, rodadaEm) {
    if (rodadaEm) resposta = { ...PRONTO, rodada_em: rodadaEm };
    mudar({ rodada: rodada({ analise: "labbe", situacao, rodada_em: rodadaEm }) });
    await esperar();
  } };
}

test("ao rodar e ao terminar, o foco fica no título, e nunca no começo da página", async () => {
  const tela = await abrirPorRodar();
  const rodar = tela.elemento.querySelectorAll("button").find((b) => b.textContent === "Rodar");
  rodar.focus();
  await tela.situar("rodando", null);
  assert.equal(document.activeElement, tela.titulo);
  await tela.situar("pronta", PRONTO.rodada_em);
  assert.equal(document.activeElement, tela.titulo);
  assert.match(tela.elemento.textContent, /resultado/);
});

test("quem estava em Refazer continua no Refazer novo", async () => {
  const tela = await abrirPorRodar();
  await tela.situar("pronta", PRONTO.rodada_em);
  const refazer = () => tela.acoes.querySelectorAll(".botao").find((b) => b.textContent === "Refazer");
  const antigo = refazer();
  antigo.focus();
  await tela.situar("pronta", "2026-12-24T11:00:00-03:00");
  assert.notEqual(refazer(), antigo);
  assert.equal(document.activeElement, refazer());
});

test("a tela que se refaz não rouba o foco de quem está em outro lugar", async () => {
  const tela = await abrirPorRodar();
  const fora = h("input");
  document.body.append(fora);
  fora.focus();
  await tela.situar("pronta", PRONTO.rodada_em);
  assert.equal(document.activeElement, fora);
});

test("a explicação do número abre por teclado e toque, e não fica no title", () => {
  const lista = numeros([{ rotulo: "concordância com o R", valor: "1,00", ajuda: "Rand ajustado." }, { rotulo: "trechos", valor: "71" }]);
  const [com, sem] = lista.querySelectorAll("div");
  assert.equal(com.getAttribute("title"), null);
  assert.equal(com.querySelector("summary").textContent, "O que é: concordância com o R");
  assert.equal(com.querySelector("details").querySelector("p").textContent, "Rand ajustado.");
  assert.equal(sem.querySelector("details"), null);
});
