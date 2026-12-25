import assert from "node:assert/strict";
import test, { beforeEach } from "node:test";
import { acharBotao, esperar, modulo, naPagina, pedidos, responderCom, temaEscuro } from "./dom.mjs";

const { acompanharTons, editorDeCores, linhaDasCores, usaCores } = await import(modulo("partes/cores.js"));
const { blocoDasCores, porPertoDasFiguras } = await import(modulo("partes/refazer_cores.js"));
const { painelDeRodar } = await import(modulo("partes/rodar.js"));
const { mudar } = await import(modulo("estado.js"));
const { h } = await import(modulo("dom.js"));

const ESPERA_DA_PREVIA = 220;
const REFAZER = "Refazer a figura com estas cores";
const CLASSES = ["#2b6cb0", "#dd6b20", "#2f855a", "#c53030", "#6b46c1", "#b7791f", "#b83280", "#718096", "#0987a0", "#975a16"];
const ORIGINAL = { classes: CLASSES, principal: "#2b6cb0", acima: "#2b6cb0", abaixo: "#dd6b20" };
const VERDE = { ...ORIGINAL, principal: "#118844" };
const nada = { classes: CLASSES.map(() => false), principal: false, acima: false, abaixo: false };
const previaDe = (escolha, avisos = []) => ({ intensidade: ["#ffffff", "#dddddd", "#bbbbbb", "#888888", escolha.principal], contorno: nada, tinta: escolha, avisos });
const TONS = { claro: CLASSES.map((_, i) => `#a0a0a${i}`), escuro: CLASSES.map((_, i) => `#b0b0b${i}`) };

const comando = (id, mais = {}) => ({ id, titulo: id, resumo: "", grupo: "x", depende_de: ["prepare"], varias: false, precisa_de_r: "nao", saidas: [{ tipo: "figura" }], opcoes: [{ nome: "n", rotulo: "N", tipo: "inteiro", padrao: 1, basica: true, ajuda: "" }], ...mais });
const NUVEM = comando("wordcloud", { varias: true, opcoes: [{ nome: "cores", rotulo: "Cores", tipo: "escolha", padrao: "uma", valores: [{ valor: "uma", rotulo: "Uma" }, { valor: "classes", rotulo: "Classes" }], basica: true, ajuda: "" }] });
const resultado = (mais = {}) => ({ situacao: "pronta", parametros: { n: 3 }, figuras: [{ arquivo: "a.png" }], variantes: [], danificado: null, cores: ORIGINAL, ...mais });
const DEPENDENTES = {
  afc_spec: resultado({ parametros: { n: 7 } }),
  wordcloud: resultado({ parametros: { cores: "uma" }, variantes: [{ parametros: { cores: "uma" } }, { parametros: { cores: "classes" } }] }),
};

let gravada = ORIGINAL;
const geral = () => ({ versao: "1", ambiente: {}, recentes: [], tarefa: null, cores: { escolha: gravada, original: gravada === ORIGINAL, tons: null } });
const descricao = () => ({ escolha: gravada, original: gravada === ORIGINAL, aviso: null, previa: previaDe(gravada), paletas: [
  { id: "originais", nome: "Azul e laranja", descricao: "As originais.", escolha: ORIGINAL },
  { id: "verde", nome: "Verde", descricao: "Tudo verde.", escolha: VERDE },
] });
let numero = 0;

beforeEach(() => {
  gravada = ORIGINAL;
  numero = 0;
  responderCom(({ endereco, metodo, corpo }) => {
    if (endereco === "/api/cores/previa") return { dados: previaDe(corpo, corpo.principal === "#ffffff" ? ["Cor clara demais no papel branco: cor principal."] : []) };
    if (endereco === "/api/cores") { if (metodo === "PUT") gravada = corpo; return { dados: descricao() }; }
    if (endereco === "/api/estado") return { dados: geral() };
    if (endereco.includes("/resultados/")) return { dados: DEPENDENTES[endereco.split("/").at(-1)] };
    if (endereco.endsWith("/tarefas")) { numero += 1; return { dados: { id: `t${numero}`, situacao: "na_fila", estudo: "e1", rodada: "r01", comando: corpo.comando } }; }
    if (endereco.includes("/api/tarefas/")) return { dados: { id: "t1", situacao: "rodando", estudo: "e1", rodada: "r01", comando: "x", passos: [], linhas: [], proxima: 0 } };
    return { dados: { impedimento: null } };
  });
  mudar({
    geral: geral(), tarefa: null, estudo: { id: "e1", rodadas: [] },
    catalogo: { grupos: [], comandos: [comando("prepare", { depende_de: [] }), comando("chd"), comando("afc_spec", { depende_de: ["prepare", "chd"] }), comando("lda"), comando("resumo", { saidas: [{ tipo: "tabela" }] }), comando("corpus_colorido", { saidas: [{ tipo: "pagina" }] }), comando("ngrams", { varias: true }), NUVEM] },
    rodada: { id: "r01", editavel: true, opcoes: {}, analises: ["prepare", "chd", "afc_spec", "lda", "ngrams", "wordcloud"].map((analise) => ({ analise, situacao: "pronta" })) },
  });
});

const sinal = () => new AbortController().signal;
const mexer = (campo, valor, evento = "input") => { campo.value = valor; campo.dispatchEvent(new Event(evento)); };
function porNome(no, nome) {
  const rotulo = no.querySelectorAll("label").find((r) => r.textContent === nome)?.getAttribute("for");
  return no.querySelectorAll("input,button").find((c) => c.getAttribute("aria-label") === nome || (rotulo && c.getAttribute("id") === rotulo));
}
async function abrirEditor(mais = {}) {
  const editor = editorDeCores({ sinal: sinal(), ...mais });
  naPagina(editor.elemento);
  await editor.pronto;
  return editor.elemento;
}
const enviados = () => pedidos.filter((p) => p.metodo === "POST" && p.endereco.endsWith("/tarefas")).map((p) => p.corpo);
const trocarParaVerde = () => { gravada = VERDE; mudar({ geral: geral() }); };

test("qualquer cor do seletor muda a prévia na hora e vai inteira para a gravação", async () => {
  let gravou = 0;
  const editor = await abrirEditor({ aoGravar: () => { gravou += 1; } });
  mexer(porNome(editor, "Cor principal"), "#13579b");
  assert.equal(editor.querySelector(".barra-da-previa").variaveis["--cor"], "#13579b");
  assert.equal(porNome(editor, "Código da cor, Cor principal").value, "#13579b");
  mexer(porNome(editor, "Classe 3"), "#ab12cd");
  acharBotao(editor, "Usar estas cores").click();
  await esperar(5);
  const { corpo } = pedidos.find((p) => p.metodo === "PUT");
  assert.equal(corpo.principal, "#13579b");
  assert.equal(corpo.classes[2], "#ab12cd");
  assert.equal(corpo.classes[3], CLASSES[3]);
  assert.equal(gravou, 1);
});

test("o código digitado vale sem o sustenido e com três letras, e o errado não é gravado", async () => {
  const editor = await abrirEditor();
  const codigo = porNome(editor, "Código da cor, Classe 1");
  mexer(codigo, "0f8", "change");
  assert.equal(codigo.value, "#00ff88");
  assert.equal(porNome(editor, "Classe 1").value, "#00ff88");
  mexer(codigo, "azul", "change");
  assert.equal(codigo.getAttribute("aria-invalid"), "true");
  acharBotao(editor, "Usar estas cores").click();
  await esperar(5);
  assert.equal(pedidos.some((p) => p.metodo === "PUT"), false);
  assert.equal(document.activeElement, codigo);
});

test("preto, branco e cinza estão ao lado de cada cor, e o aviso não impede de usar", async () => {
  const editor = await abrirEditor();
  for (const nome of ["Preto", "Branco", "Cinza"]) assert.ok(porNome(editor, `${nome} em Cor principal`), nome);
  porNome(editor, "Branco em Cor principal").click();
  assert.equal(porNome(editor, "Cor principal").value, "#ffffff");
  await esperar(ESPERA_DA_PREVIA);
  assert.match(editor.textContent, /Cor clara demais no papel branco/);
  assert.equal(Boolean(acharBotao(editor, "Usar estas cores").disabled), false);
});

test("a paleta pronta preenche os campos sem gravar, e continua dando para mudar uma cor", async () => {
  const editor = await abrirEditor();
  editor.querySelectorAll("button").find((b) => b.textContent.startsWith("Verde")).click();
  assert.equal(porNome(editor, "Cor principal").value, "#118844");
  assert.equal(pedidos.some((p) => p.metodo === "PUT"), false);
  mexer(porNome(editor, "Cor principal"), "#ff00aa");
  assert.equal(editor.querySelector(".barra-da-previa").variaveis["--cor"], "#ff00aa");
});

test("Voltar às cores originais grava as originais", async () => {
  gravada = VERDE;
  const editor = await abrirEditor();
  acharBotao(editor, "Voltar às cores originais").click();
  await esperar(5);
  assert.deepEqual(pedidos.find((p) => p.metodo === "PUT").corpo, ORIGINAL);
  assert.equal(porNome(editor, "Cor principal").value, ORIGINAL.principal);
});

test("arrastar no seletor faz um pedido só, e a prévia fica na última cor", async () => {
  await esperar(ESPERA_DA_PREVIA); // os editores dos testes de cima ainda esperam a prévia deles
  const editor = await abrirEditor();
  pedidos.length = 0;
  mexer(porNome(editor, "Cor principal"), "#111111");
  mexer(porNome(editor, "Cor principal"), "#222222");
  await esperar(ESPERA_DA_PREVIA);
  const calor = editor.querySelector(".escala-do-calor").querySelectorAll(".celula-da-previa").at(-1);
  assert.equal(calor.variaveis["--cor"], "#222222");
  assert.equal(pedidos.filter((p) => p.endereco === "/api/cores/previa").length, 1);
});

test("o painel de rodar traz as cores em uso e a troca, só na análise que desenha", () => {
  assert.ok(acharBotao(painelDeRodar("lda", { sinal: sinal() }).elemento, "Trocar as cores"));
  assert.ok(acharBotao(painelDeRodar("corpus_colorido", { sinal: sinal() }).elemento, "Trocar as cores"));
  assert.equal(acharBotao(painelDeRodar("resumo", { sinal: sinal() }).elemento, "Trocar as cores"), undefined);
  assert.equal(usaCores("lda"), true);
});

test("Trocar as cores abre sem sair da tela e, gravado, fecha e devolve o foco", async () => {
  const linha = linhaDasCores({ sinal: sinal() });
  const pagina = naPagina(linha);
  const abridor = acharBotao(linha, "Trocar as cores");
  abridor.click();
  await esperar(5);
  const gaveta = pagina.querySelector("dialog");
  mexer(porNome(gaveta, "Cor principal"), "#13579b");
  acharBotao(gaveta, "Usar estas cores").click();
  await esperar(5);
  assert.equal(pagina.querySelector("dialog"), null);
  assert.equal(document.activeElement, abridor);
  assert.equal(linha.querySelector(".amostra").variaveis["--cor"], "#13579b");
  assert.match(linha.textContent, /Cores gravadas/);
});

test("com a cor trocada, o resultado oferece refazer com as mesmas opções", async () => {
  const bloco = blocoDasCores("lda", resultado(), { sinal: sinal() });
  naPagina(bloco);
  assert.equal(acharBotao(bloco, REFAZER), undefined);
  trocarParaVerde();
  await esperar(5);
  acharBotao(bloco, REFAZER).click();
  await esperar(5);
  assert.deepEqual(enviados(), [{ comando: "lda", opcoes: { n: 3 } }]);
});

test("refazer as classes avisa antes e leva junto o que depende delas, nesta ordem", async () => {
  trocarParaVerde();
  const bloco = blocoDasCores("chd", resultado(), { sinal: sinal() });
  naPagina(bloco);
  assert.equal(acharBotao(bloco, REFAZER).disabled, true);
  await esperar(5);
  assert.match(bloco.textContent, /ficariam desatualizadas.*Mapa das classes e wordcloud/);
  acharBotao(bloco, REFAZER).click();
  await esperar(20);
  assert.deepEqual(enviados(), [
    { comando: "chd", opcoes: { n: 3 } }, { comando: "afc_spec", opcoes: { n: 7 } }, { comando: "wordcloud", opcoes: { cores: "classes" } }]);
});

test("análise com vários resultados refaz só os de outras cores, com as opções de cada um", async () => {
  trocarParaVerde();
  const bloco = blocoDasCores("ngrams", resultado({ variantes: [{ parametros: { n: 2 }, cores: ORIGINAL }, { parametros: { n: 3 }, cores: ORIGINAL }, { parametros: { n: 3 }, cores: ORIGINAL }, { parametros: { n: 4 }, cores: VERDE }] }), { sinal: sinal() });
  naPagina(bloco);
  await esperar(5);
  acharBotao(bloco, REFAZER).click();
  await esperar(20);
  assert.deepEqual(enviados().map((c) => c.opcoes), [{ n: 2 }, { n: 3 }]);
  assert.match(bloco.textContent, /3 de 4 resultados desta análise foram desenhados com outras cores/);
});

test("a rodada do terminal explica por que não refaz, em vez de oferecer o botão", () => {
  trocarParaVerde();
  mudar({ rodada: { id: "r01", editavel: false, opcoes: {}, analises: [] } });
  const bloco = blocoDasCores("lda", resultado(), { sinal: sinal() });
  assert.equal(acharBotao(bloco, REFAZER), undefined);
  assert.match(bloco.textContent, /terminal/);
  assert.ok(acharBotao(bloco, "Trocar as cores"));
});

test("o bloco das cores entra antes da primeira parte com figura", () => {
  const bloco = h("div", null);
  const [a, b, c] = [h("p"), h("div", null, h("figure", { class: "figura" })), h("p")];
  assert.deepEqual(porPertoDasFiguras([a, null, [b, c]], bloco), [a, bloco, b, c]);
  assert.deepEqual(porPertoDasFiguras([a, c], bloco), [bloco, a, c]);
});

test("os tons das classes acompanham o tema e somem com as cores originais", () => {
  const { variaveis } = document.documentElement;
  acompanharTons();
  mudar({ geral: { cores: { escolha: VERDE, original: false, tons: TONS } } });
  assert.equal(variaveis["--c1"], TONS.claro[0]);
  assert.equal(variaveis["--c10"], TONS.claro[9]);
  temaEscuro.matches = true;
  temaEscuro.dispatchEvent(new Event("change"));
  assert.equal(variaveis["--c1"], TONS.escuro[0]);
  mudar({ geral: { cores: { escolha: ORIGINAL, original: true, tons: null } } });
  assert.equal("--c1" in variaveis, false);
  temaEscuro.matches = false;
});
