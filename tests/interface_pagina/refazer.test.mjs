import assert from "node:assert/strict";
import test from "node:test";
import { acharBotao, esperar, modulo, naPagina, pedidos, responderCom } from "./dom.mjs";

const { moldeDaAnalise } = await import(modulo("partes/molde.js"));
const { mudar } = await import(modulo("estado.js"));
const { h } = await import(modulo("dom.js"));

const LDA = {
  id: "lda", titulo: "Tópicos", resumo: "", grupo: "principais", depende_de: [], varias: false, saidas: [], precisa_de_r: "nao",
  opcoes: [{ nome: "topicos", padrao: 5 }, { nome: "semente", padrao: 1 }],
};
const VELHO = {
  situacao: "desatualizada", motivo: null, rodada_em: "2026-12-24T10:00:00-03:00", ultima_falha: null, parametros: { topicos: 4, semente: 1 },
  como_ler: [], cuidados: [], numeros: [], avisos: [], figuras: [], tabelas: [], paginas: [], outros: [],
};

test("Refazer com as mesmas opções manda as do resultado, e não as guardadas para o próximo pedido", async () => {
  responderCom(({ endereco, metodo }) => {
    if (endereco.includes("/resultados/")) return { dados: VELHO };
    if (endereco.endsWith("/tarefas") && metodo === "POST") return { dados: { id: "t1", situacao: "na_fila", estudo: "e1", rodada: "r01", comando: "lda" } };
    return endereco.includes("/api/tarefas/") ? { status: 404, dados: { erro: "Acabou." } } : { dados: { impedimento: null } };
  });
  mudar({
    estudo: { id: "e1" }, tarefa: null, catalogo: { grupos: [], comandos: [LDA] },
    rodada: { id: "r01", editavel: true, opcoes: { lda: { topicos: 9 } }, analises: [{ analise: "prepare", situacao: "pronta" }, { analise: "lda", situacao: "desatualizada", rodada_em: VELHO.rodada_em }] },
  });
  const { elemento, pronto } = moldeDaAnalise("lda", { sinal: new AbortController().signal, cabeca: { titulo: h("h1", { tabindex: "-1" }, "Tópicos"), acoes: h("div") }, corpo: () => null });
  naPagina(elemento);
  await pronto;
  acharBotao(elemento, "Refazer com as mesmas opções").click();
  await esperar();
  const enviado = pedidos.find((p) => p.metodo === "POST" && p.endereco.endsWith("/tarefas"));
  assert.deepEqual(enviado.corpo, { comando: "lda", opcoes: { topicos: 4 } });
});
