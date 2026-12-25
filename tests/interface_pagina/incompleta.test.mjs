import assert from "node:assert/strict";
import test from "node:test";
import { acharBotao, modulo, naPagina, responderCom } from "./dom.mjs";

const { moldeDaAnalise } = await import(modulo("partes/molde.js"));
const { corpoDasClasses, PROPRIO_DAS_CLASSES } = await import(modulo("partes/classes.js"));
const { mudar, naoTerminou } = await import(modulo("estado.js"));
const { h } = await import(modulo("dom.js"));

const comando = (id, titulo) => ({ id, titulo, resumo: "", grupo: "principais", depende_de: [], varias: false, saidas: [], precisa_de_r: "nao", opcoes: [] });
const INTEIRO = {
  situacao: "pronta", motivo: null, incompleta: false, rodada_em: "2026-12-24T10:00:00-03:00", ultima_falha: null, parametros: {}, interpretacao: null,
  como_ler: [], cuidados: [], numeros: [{ rotulo: "palavras", valor: 7 }], avisos: [], figuras: [], tabelas: [], paginas: [], outros: [],
};
const SEM_CLASSE = { ...INTEIRO, numeros: [], classes: [], n_total: 0, n_sem_classe: 0, rand: null, estabilidade: null, danificado: null, nomes_antigos: null, divisao: null };
const FALHA = { em: "2026-12-24T21:27:00-03:00", mensagem: "A interface foi fechada.", tarefa: "t1", cancelada: false, devolvida: false };

async function abrir(id, resultado, { corpo, proprio } = {}) {
  responderCom(() => ({ dados: resultado }));
  mudar({
    estudo: { id: "e1" }, tarefa: null, catalogo: { grupos: [], comandos: [comando("chd", "Classes (CHD)"), comando("lda", "Tópicos (LDA)")] },
    rodada: { id: "r01", editavel: true, opcoes: {}, nomes_classes: {}, tarefas: [], analises: [{ analise: id, situacao: resultado.situacao, incompleta: resultado.incompleta, rodada_em: resultado.rodada_em }] },
  });
  const cabeca = { titulo: h("h1", { tabindex: "-1" }, "Título"), acoes: h("div"), resumo: h("p", null, "Resumo do catálogo.") };
  const { elemento, pronto } = moldeDaAnalise(id, { sinal: new AbortController().signal, cabeca, corpo: corpo ?? (() => h("p", null, "corpo")), proprio });
  naPagina(cabeca.titulo, cabeca.resumo, cabeca.acoes, elemento);
  await pronto;
  return document.body.textContent;
}
const abrirClasses = (mudancas) => abrir("chd", { ...SEM_CLASSE, ...mudancas }, { corpo: corpoDasClasses, proprio: PROPRIO_DAS_CLASSES });

for (const [caso, mudancas] of [
  ["parada no meio", { situacao: "falhou", incompleta: true, ultima_falha: FALHA }],
  ["parada depois de encerrar a de outra sessão", { situacao: "desatualizada", incompleta: true }],
  ["parada antes de gravar o arquivo principal", { situacao: "desatualizada", incompleta: true, rodada_em: null }],
  ["sem as tabelas", { parametros: { n_classes: 3 } }],
]) {
  test(`Classes ${caso} diz que não terminou, sem número nem conselho`, async () => {
    const texto = await abrirClasses(mudancas);
    assert.match(texto, /Classes não terminou/);
    assert.doesNotMatch(texto, /0 trechos|0 classes|sem formar|palavras tiradas|ainda não rodou/);
    assert.ok(acharBotao(document.body, "Refazer"));
    // sem saber as opções da tentativa, a tela não promete as mesmas
    assert.equal(Boolean(acharBotao(document.body, "Refazer com as mesmas opções")), Boolean(mudancas.parametros));
  });
}

test("Classes que terminou sem classe diz isso", async () => {
  const texto = await abrirClasses({ n_total: 40, n_sem_classe: 40 });
  assert.match(texto, /terminou sem formar nenhuma classe/);
  assert.doesNotMatch(texto, /não terminou/);
});

test("outra análise parada no meio não mostra número nem corpo", async () => {
  const texto = await abrir("lda", { ...INTEIRO, situacao: "desatualizada", incompleta: true });
  assert.match(texto, /Tópicos não terminou/);
  assert.doesNotMatch(texto, /corpo|palavras/);
  assert.equal(naoTerminou("lda"), true);
});

test("arquivo danificado não deixa a interpretação embaixo do recado", async () => {
  const interpretacao = { frases: ["A classe 1 é a maior."], cautela: null };
  const texto = await abrirClasses({ situacao: "desatualizada", danificado: "chd/x.csv", motivo: "O arquivo chd/x.csv está danificado. Rode de novo.", interpretacao });
  assert.match(texto, /Resultado danificado/);
  assert.doesNotMatch(texto, /A classe 1 é a maior/);
});
