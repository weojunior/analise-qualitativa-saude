import assert from "node:assert/strict";
import test from "node:test";
import { acharBotao, esperar, modulo, naPagina, pedidos, responderCom } from "./dom.mjs";

const { contarFrageis, PROPRIO_DAS_CLASSES } = await import(modulo("partes/classes.js"));
const { faixa } = await import(modulo("partes/faixa.js"));
const { listaDeTermos } = await import(modulo("partes/termos.js"));
const { encurtarAviso } = await import(modulo("partes/avisos.js"));
const { nomesNoRelatorio } = await import(modulo("partes/nomes_no_relatorio.js"));
const { mudar } = await import(modulo("estado.js"));

const classe = (numero, termos) => ({ classe: numero, n_uce: 50, termos, antiperfil: [] });
const termo = (forma, fragil) => ({ forma, qui2: 10, n_classe: 3, n_total: 4, ...(fragil === undefined ? {} : { fragil }) });

test("a forma frágil em duas classes conta uma vez", () => {
  assert.equal(contarFrageis([classe(1, [termo("dor", true), termo("pai", false)]), classe(2, [termo("dor", true), termo("mãe", true)])]), 2);
});

test("sem a marca do servidor vale a conta da célula esperada", () => {
  // 4 de 100 trechos com a forma, metade na classe: esperado 2
  assert.equal(contarFrageis([classe(1, [termo("dor")]), classe(2, [])]), 1);
});

test("a ressalva é um asterisco para os olhos e uma frase para o leitor de tela", () => {
  const botao = listaDeTermos([{ forma: "dor", valor: 9, ressalva: "aparece em poucos trechos" }], { aoClicar() {} }).querySelector("button");
  assert.equal(botao.querySelector(".forma").textContent, "dor*");
  assert.match(botao.getAttribute("aria-label"), /aparece em poucos trechos/);
});

test("cada pedaço da barra leva o número da classe, inclusive o estreito", () => {
  const barra = faixa([{ classe: 1, n: 95 }, { classe: 11, n: 5 }, { classe: 0, n: 3 }]);
  assert.deepEqual(barra.querySelector(".numeros-da-faixa").children.map((n) => n.textContent), ["1", "11", ""]);
  assert.equal(faixa([{ classe: 1, n: 1 }], { baixa: true }).querySelector(".numeros-da-faixa"), null);
});

const explicacoes = (resultado) => PROPRIO_DAS_CLASSES.mostrarNumeros({ classes: [classe(1, [])], n_total: 50, n_sem_classe: 0, ...resultado }).querySelectorAll(".explicacao").map((e) => e.textContent);

test("o número que não saiu diz por quê", () => {
  const [concordancia, estabilidade] = explicacoes({ rand: null, estabilidade: null });
  assert.match(concordancia, /Só é medida quando o R e os Rscripts/);
  assert.match(estabilidade, /Medir a estabilidade/);
  assert.match(explicacoes({ rand: 1, estabilidade: 0.76, reamostras: 8 })[1], /com parte do corpus, 8 vezes\./);
});

async function avisoAntesDeRefazer(ambiente, rand = 1) {
  mudar({ estudo: { id: "e1" }, rodada: { id: "r01", editavel: true } });
  responderCom(() => ({ dados: ambiente }));
  const aviso = PROPRIO_DAS_CLASSES.antesDeRefazer({ rand }, new AbortController().signal);
  await esperar();
  return aviso.textContent;
}

test("sem os Rscripts, refazer avisa que a concordância se perde", async () => {
  const sem = { itens: [], caminhos: { rscripts: { ok: false } } };
  const com = { itens: [{ grupo: "R", nivel: "OK" }], caminhos: { rscripts: { ok: true } } };
  assert.match(await avisoAntesDeRefazer(sem), /fica sem a concordância com o R, que hoje é 1,00/);
  assert.equal(await avisoAntesDeRefazer(com), "");
  assert.equal(await avisoAntesDeRefazer(sem, null), "");
});

test("aviso técnico longo vira uma frase, com o resto em Saiba mais", () => {
  const labbe = "a distância de Labbé pede que o menor grupo passe de 1000 palavras. O menor tamanho é 700.";
  assert.match(encurtarAviso(labbe).frase, /Trate os valores como estimativa/);
  assert.match(encurtarAviso(labbe).resto, /^A distância de Labbé pede.*700\.$/);
  assert.deepEqual(encurtarAviso("A classe 5 tem 12 trechos."), { frase: "A classe 5 tem 12 trechos.", resto: null });
  const longo = `Primeira frase. ${"Outra frase comprida. ".repeat(12)}`;
  assert.equal(encurtarAviso(longo).frase, "Primeira frase.");
});

test("com nome dado, a tela diz quando ele entra no relatório e gera de novo", async () => {
  const comando = { id: "report", opcoes: [], depende_de: ["prepare"] };
  const abrir = (nomes, situacao, faltam = true) => {
    mudar({ catalogo: { comandos: [comando] }, tarefa: null, estudo: { id: "e1" }, rodada: { id: "r01", editavel: true, opcoes: {}, nomes_classes: nomes, relatorio_sem_os_nomes: faltam && situacao === "pronta" && Boolean(nomes[1]), analises: [{ analise: "report", situacao }] } });
    return naPagina(nomesNoRelatorio(new AbortController().signal));
  };
  assert.equal(abrir({}, "pronta").textContent, "");
  assert.match(abrir({ 1: { nome: "Lazer", nota: "" } }, "nao_rodada").textContent, /quando ele é gerado\..*Ir para o relatório/);
  assert.match(abrir({ 1: { nome: "Lazer", nota: "" } }, "pronta", false).textContent, /já tem os nomes atuais/);
  const pagina = abrir({ 1: { nome: "Lazer", nota: "" } }, "pronta");
  assert.match(pagina.textContent, /só entra no relatório quando ele é gerado de novo/);
  responderCom(({ metodo }) => (metodo === "POST" ? { dados: { id: "t1", situacao: "na_fila", estudo: "e1", rodada: "r01", comando: "report" } } : { status: 404, dados: { erro: "Acabou." } }));
  acharBotao(pagina, "Gerar o relatório de novo").click();
  await esperar();
  assert.deepEqual(pedidos[0].corpo, { comando: "report", opcoes: {} });
});

test("o trecho típico marca a palavra como está no texto", async () => {
  const { trechoTipico } = await import(modulo("partes/trechos.js"));
  const trecho = { uci_id: "ENT01", texto: "O braço inflamou e a dor voltou.", variaveis: {} };
  const marcadas = (t) => trechoTipico(t, ["inflamar", "dor"], 1).querySelectorAll("mark").map((m) => m.textContent);
  assert.deepEqual(marcadas({ ...trecho, palavras: ["inflamou", "dor"] }), ["inflamou", "dor"]);
  assert.deepEqual(marcadas({ ...trecho, palavras: null }), ["dor"]);
  assert.deepEqual(marcadas({ ...trecho, palavras: [] }), []);
});

test("refazer com as mesmas opções usa as do resultado, e não as do próximo pedido", async () => {
  const { opcoesDoResultado, opcoesMudadas } = await import(modulo("partes/rodar.js"));
  mudar({
    rodada: { id: "r01", editavel: true, opcoes: { chd: { n_classes: 7 } } },
    catalogo: { comandos: [{ id: "chd", opcoes: [{ nome: "n_classes", padrao: 10 }, { nome: "sem_r", padrao: false }] }] },
  });
  assert.deepEqual(opcoesDoResultado("chd", { n_classes: 4, sem_r: false, arquivo: "x" }), { n_classes: 4 });
  assert.deepEqual(opcoesDoResultado("chd", {}), { n_classes: 7 });
  assert.deepEqual(opcoesMudadas("chd", { n_classes: 4 }), { n_classes: 7 });
});

test("com o arquivo da análise danificado, a tela não inventa classes nem números", async () => {
  const { corpoDasClasses } = await import(modulo("partes/classes.js"));
  const danificado = { danificado: "chd/uce_classes.csv", classes: [], n_total: 0, n_sem_classe: 0, avisos: [] };
  assert.equal(corpoDasClasses(danificado, {}), null);
  assert.equal(PROPRIO_DAS_CLASSES.mostrarNumeros(danificado), null);
  assert.doesNotMatch(PROPRIO_DAS_CLASSES.resumir(danificado), /0 trechos/);
});
