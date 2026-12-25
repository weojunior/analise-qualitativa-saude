import assert from "node:assert/strict";
import test from "node:test";
import { acharBotao, modulo, naPagina, responderCom } from "./dom.mjs";

const { mostrar } = await import(modulo("telas/analisar.js"));
const { recadosDaRodada } = await import(modulo("partes/recados_da_rodada.js"));
const { mudar } = await import(modulo("estado.js"));
const { O_QUE_VALE } = await import(modulo("frases.js"));
const { h } = await import(modulo("dom.js"));

const comando = (id, titulo) => ({ id, titulo, resumo: "", grupo: "principais", depende_de: [], varias: false, saidas: [], precisa_de_r: "nao", opcoes: [], na_analise_completa: id !== "run_all" });
const passo = (nome, situacao) => ({ nome, titulo: nome, analise: null, situacao });
const TAREFA = {
  id: "t1", estudo: "e1", rodada: "r01", comando: "run_all", titulo: "Análise completa", situacao: "falhou", opcoes: {}, avisos: [], linhas: [],
  inicio: "2026-12-24T21:27:00-03:00", fim: "2026-12-24T21:29:30-03:00", mensagem: `A interface foi fechada antes do fim desta tarefa. ${O_QUE_VALE}`,
  passos: [passo("Preparação", "concluido"), passo("Classes", "cancelado"), passo("Palavras em rede", "nao_rodou")],
};

async function abrir(mudancas) {
  const tarefa = { ...TAREFA, ...mudancas };
  responderCom(({ endereco }) => ({ dados: endereco.includes("/tarefas/") ? tarefa : { impedimento: null, texto: "", problemas: [] } }));
  mudar({
    estudo: { id: "e1" }, tarefa: null, catalogo: { grupos: [], comandos: [comando("run_all", "Análise completa"), comando("prepare", "Preparação"), comando("chd", "Classes (CHD)")] },
    rodada: { id: "r01", editavel: true, opcoes: {}, analises: [], listas_mudaram: false, tarefas: [tarefa], preparacao: { atual: { ok: true } } },
  });
  const alvo = h("div");
  naPagina(alvo);
  await mostrar({ alvo, sinal: new AbortController().signal, e: "e1", r: "r01" });
  return alvo.querySelector(".ultima-execucao").textContent;
}

// vem antes dos outros porque nenhuma tela está ouvindo o fim ainda
test("enquanto a de outra sessão é encerrada, a releitura espera o servidor gravar", async () => {
  const { encerrarOrfa, relerOrfa } = await import(modulo("tarefas.js"));
  let gravada = false;
  const lidas = [];
  mudar({ estudo: { id: "e1" }, rodada: { id: "r01", tarefa_orfa: { id: "t7" } } });
  responderCom(({ endereco, metodo }) => {
    if (metodo === "POST") return { dados: {} };
    if (endereco.includes("/tarefas/")) return { dados: { ...TAREFA, id: "t7" } };
    lidas.push(gravada);
    return { dados: { id: "r01", tarefa_orfa: null } };
  });
  const pedido = globalThis.fetch;
  globalThis.fetch = async (endereco, opcoes) => {
    if (opcoes.method === "POST") { await relerOrfa(); gravada = true; }
    return pedido(endereco, opcoes);
  };
  await encerrarOrfa({ id: "t7" });
  assert.deepEqual(lidas, [true]);
  mudar({ rodada: null });
});

test("depois da queda, a tela diz quando parou, por quanto tempo rodou e o que vale", async () => {
  const texto = await abrir({});
  assert.match(texto, /Parou .*, depois de 2 min 30 s\./);
  assert.equal(texto.split(O_QUE_VALE).length, 2);
  assert.match(texto, /Classesnão terminou/);
  assert.match(texto, /Palavras em redenão rodou/);
  assert.doesNotMatch(texto, /na fila|Terminou|em 0 s|continua valendo/);
});

test("a tarefa cancelada diz a mesma frase sobre o que vale", async () => {
  const texto = await abrir({ situacao: "cancelada" });
  assert.match(texto, /Foi cancelada/);
  assert.ok(texto.includes(O_QUE_VALE));
});

test("encerrar a análise de outra sessão confirma com a mesma frase", () => {
  const recados = recadosDaRodada();
  naPagina(recados.elemento);
  mudar({ rodada: { id: "r01", tarefa_orfa: { id: "t1", titulo: "Análise completa", inicio: TAREFA.inicio } } });
  recados.mostrarEm(true, true);
  acharBotao(recados.elemento, "Encerrar a análise").click();
  assert.ok(recados.elemento.textContent.includes(`Encerrar Análise completa? ${O_QUE_VALE}`));
  // sem ela, o relógio que relê a rodada para
  mudar({ rodada: null });
});
