import assert from "node:assert/strict";
import test from "node:test";
import { acharBotao, esperar, modulo, naPagina, pedidos, responderCom } from "./dom.mjs";

const { mostrar: mostrarCalibrar } = await import(modulo("telas/calibrar.js"));
const { mostrar: mostrarMais } = await import(modulo("telas/mais.js"));
const { mostrar: mostrarRelatorio } = await import(modulo("telas/relatorio.js"));
const { recadoDaPreparacao } = await import(modulo("partes/busca.js"));
const { perceber, rodar } = await import(modulo("tarefas.js"));
const { estado, mudar } = await import(modulo("estado.js"));
const { h } = await import(modulo("dom.js"));

const comando = (id, titulo) => ({ id, titulo, resumo: "", grupo: "aprofundar", depende_de: [], varias: false, saidas: [], precisa_de_r: "nao", opcoes: [], na_analise_completa: false });
const CATALOGO = { grupos: [{ id: "aprofundar", titulo: "Aprofundar" }], comandos: [comando("prepare", "Preparação"), comando("chd", "Classes (CHD)"), comando("lda", "Tópicos (LDA)"), comando("report", "Relatório"), comando("conceitos", "Conceitos")] };
const LISTA = { itens: [], total: 0, iniciais: 0, preparada: true, editavel: false, problemas: [], pendentes: { incluir: [], retirar: [] }, perdida: false, ilegivel: false, tem_copia: false };
const DANIFICADA = "O arquivo rodada.json está danificado.";
const RODADA = {
  id: "r01", nome: "Um", editavel: true, congelada: true, motivo_congelada: "Esta rodada já tem análise.", opcoes: {}, nomes_classes: {}, tarefas: [], listas_perdidas: [],
  preparacao: { atual: { opcoes: {} } }, analises: [{ analise: "prepare", situacao: "pronta", motivo: null }],
};

let tela = new AbortController();
async function abrir(mostrar, { rodada = {}, lista = {}, ficha = { numeros: [] } } = {}) {
  globalThis.history = { replaceState() {} };
  tela.abort();
  tela = new AbortController();
  mudar({ estudo: { id: "e1", rodadas: [{ id: "r01", nome: "Um" }] }, tarefa: null, catalogo: CATALOGO, rodada: { ...RODADA, ...rodada } });
  responderCom(({ endereco }) => ({ dados: endereco.includes("/listas/") ? { ...LISTA, ...lista }
    : endereco.endsWith("/formas") ? { formas: [{ forma: "casa", vezes: 3, trechos: 2, documentos: 1 }], total: 1 } : endereco.includes("/resultados/") ? ficha : {} }));
  const alvo = h("div");
  naPagina(alvo);
  await mostrar({ alvo, e: "e1", r: "r01", busca: new URLSearchParams(), sinal: tela.signal });
  await esperar();
  return alvo;
}

test("com a ficha danificada, a rodada nova não promete as opções, e o recado segue o nome dado", async () => {
  const alvo = await abrir(mostrarCalibrar, { rodada: { nome: "r01", aviso_da_ficha: DANIFICADA } });
  assert.match(alvo.textContent, /A nova leva só as listas de r01 sem nome/);
  mudar({ rodada: { ...estado.rodada, nome: "Calibração", aviso_da_ficha: "O arquivo rodada.json foi refeito." } });
  assert.match(alvo.textContent, /A nova leva as listas e as opções de r01 Calibração/);
  assert.doesNotMatch(alvo.textContent, /sem nome/);
});

test("rodada com análise e pasta em outro lugar pede uma rodada nova, em Calibrar e na busca", async () => {
  const alvo = await abrir(mostrarCalibrar, { rodada: { analises: [{ analise: "prepare", situacao: "desatualizada", motivo: "A pasta do estudo mudou de lugar. Prepare de novo." }] } });
  assert.match(alvo.textContent, /A pasta do estudo mudou de lugar\. Crie uma rodada nova\./);
  const erro = Object.assign(new Error("A pasta do estudo mudou de lugar."), { status: 409, motivo: "estudo_mudou" });
  const fechada = recadoDaPreparacao(erro, () => {});
  assert.match(fechada.textContent, /Crie uma rodada nova, e a busca passa a ler/);
  assert.ok(acharBotao(fechada, "Criar em Calibrar"));
  mudar({ rodada: { ...estado.rodada, congelada: false } });
  assert.match(recadoDaPreparacao(erro, () => {}).textContent, /Prepare de novo, e a busca/);
});

test("o número que falta em Calibrar diz por quê", async () => {
  const alvo = await abrir(mostrarCalibrar);
  assert.match(alvo.textContent, /sem dado/);
  assert.match(alvo.textContent, /O registro da última preparação não traz este número\. Crie uma rodada nova para ver\./);
});

test("Calibrar diz de onde vieram as palavras já tiradas", async () => {
  const itens = [{ palavra: "tipo", linha: 1, aplicada: true }, { palavra: "sabe", linha: 2, aplicada: true }];
  const { editorDaLista } = await import(modulo("telas/calibrar_listas.js"));
  const textoCom = (iniciais) => editorDaLista("stopwords", { listas: { ver: () => ({ ...LISTA, itens, iniciais }), ouvir() {} }, razaoDaTrava: () => "", aoFalhar() {} }).elemento.textContent;
  assert.match(textoCom(2), /Lista inicial do AQS, com palavras de pouco sentido\. Mude à vontade\./);
  assert.match(textoCom(1), /1 palavra veio da lista inicial do AQS/);
  assert.doesNotMatch(textoCom(0), /AQS/);
});

test("a análise que não terminou não oferece Ver o resultado", async () => {
  const alvo = await abrir(mostrarMais, { rodada: { analises: [{ analise: "conceitos", situacao: "desatualizada", incompleta: true, rodada_em: "2026-12-24T10:00:00-03:00" }] } });
  assert.match(alvo.textContent, /não terminou/);
  assert.match(alvo.textContent, /Ver o que houve/);
  assert.doesNotMatch(alvo.textContent, /Ver o resultado/);
});

test("o relatório velho tem um botão só para gerar de novo, e ele gera na hora", async () => {
  const ficha = { situacao: "desatualizada", motivo: "Uma análise mudou depois do relatório.", incompleta: false, rodada_em: "2026-12-24T10:00:00-03:00", ultima_falha: null, parametros: {}, numeros: [], avisos: [], figuras: [], tabelas: [], paginas: [], outros: [], como_ler: [], cuidados: [] };
  const alvo = await abrir(mostrarRelatorio, { ficha, rodada: { relatorio_sem_os_nomes: true, nomes_classes: { 1: { nome: "Dor" } }, analises: [{ analise: "report", situacao: "desatualizada", rodada_em: ficha.rodada_em }] } });
  const botoes = alvo.querySelectorAll("button").map((b) => b.textContent).filter((t) => /Refazer|Gerar/.test(t));
  assert.deepEqual(botoes, ["Gerar o relatório de novo"]);
  acharBotao(alvo, "Gerar o relatório de novo").click();
  await esperar();
  assert.deepEqual(pedidos.find((p) => p.metodo === "POST" && p.endereco.endsWith("/tarefas"))?.corpo.comando, "report");
});

test("a tarefa começada em outra aba passa a ser seguida, e o pedido repetido não vira erro", async () => {
  const tarefa = { id: "t9", estudo: "e1", rodada: "r01", comando: "chd", situacao: "rodando", passos: [], avisos: [], linhas: [], proxima: 0 };
  let viva = true;
  tela.abort();
  mudar({ estudo: { id: "e1", rodadas: [] }, rodada: { ...RODADA }, tarefa: null, geral: { tarefa: null } });
  responderCom(({ endereco, metodo }) => {
    if (metodo === "POST") return { status: 409, dados: { erro: "Esta mesma tarefa já está na fila." } };
    if (endereco === "/api/estado") return { dados: { tarefa: viva ? tarefa : null } };
    return { dados: endereco.includes("/tarefas/") ? { ...tarefa, situacao: viva ? "rodando" : "concluida" } : { ...RODADA, rodadas: [] } };
  });
  assert.equal((await rodar("chd")).id, "t9");
  assert.equal(estado.tarefa.id, "t9");
  await assert.rejects(rodar("lda"), /já está na fila/);
  viva = false;
  assert.equal((await perceber()).id, "t9");
  await esperar(900);
  assert.equal(estado.tarefa, null);
});
