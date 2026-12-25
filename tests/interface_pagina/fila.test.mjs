import assert from "node:assert/strict";
import test from "node:test";
import { esperar, modulo, pedidos, responderCom } from "./dom.mjs";

const { acompanhar } = await import(modulo("tarefas.js"));
const { mudar } = await import(modulo("estado.js"));

const DEPOIS_DA_PRIMEIRA = 60;
const tarefa = (id, situacao) => ({ id, situacao, estudo: "e1", rodada: "r01", comando: "lda", passos: [], avisos: [], linhas: [], proxima: 0 });

test("quando uma tarefa termina, a página passa a acompanhar a seguinte da fila", async () => {
  responderCom(({ endereco }) => {
    if (endereco.startsWith("/api/tarefas/t1")) return { dados: tarefa("t1", "concluida") };
    if (endereco.startsWith("/api/tarefas/t2")) return { dados: tarefa("t2", "rodando") };
    if (endereco === "/api/estado") return { dados: { tarefa: tarefa("t2", "rodando") } };
    return { status: 404, dados: { erro: "Não existe." } };
  });
  mudar({ estudo: null, rodada: null, tarefa: null });
  acompanhar(tarefa("t1", "rodando"));
  await esperar(DEPOIS_DA_PRIMEIRA);
  assert.ok(pedidos.some((p) => p.endereco.startsWith("/api/tarefas/t2")));
});
