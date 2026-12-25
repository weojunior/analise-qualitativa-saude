import assert from "node:assert/strict";
import test from "node:test";
import { esperar, modulo, naPagina, responderCom } from "./dom.mjs";

const { corpoDoMapa } = await import(modulo("partes/corpos.js"));
const { figurasDo } = await import(modulo("partes/molde.js"));
const { mostrar } = await import(modulo("telas/testar_classes.js"));
const { mudar } = await import(modulo("estado.js"));

const COMANDOS = [{ id: "testar_classes", opcoes: [] }, { id: "run_all", opcoes: [{ nome: "n_classes", padrao: 4 }] }];
const RODADA = { id: "r01", editavel: true, opcoes: {}, analises: [], preparacao: { atual: true } };
mudar({ estudo: { id: "e1" }, tarefa: null, tarefas: [], catalogo: { comandos: COMANDOS }, rodada: RODADA });
const imagens = (no) => no.querySelectorAll("img").map((i) => i.getAttribute("src"));

test("a figura que sai por variável diz a variável no título", () => {
  const ficha = { titulo: "Tópicos em cada grupo", descricao: "x", arquivo: "lda/lda_topicos_por_a.png" };
  const bloco = figurasDo({ rodada_em: "x", figuras: [{ ...ficha, variavel: "dor_alta" }, { ...ficha, variavel: null }] });
  assert.deepEqual(bloco.querySelectorAll("h2").map((t) => t.textContent), ["Tópicos em cada grupo, dor alta", "Tópicos em cada grupo"]);
});

test("as barras de cada variável ficam na seção dela, antes do mapa", async () => {
  responderCom(() => ({ dados: { colunas: ["form", "part", "score", "sign"], tipos: [], linhas: [], inicio: 0, limite: 500, total: 0 } }));
  const png = (arquivo) => ({ arquivo, titulo: "Figura", descricao: "x", variavel: "tema" });
  const partes = await corpoDoMapa({
    rodada_em: "x", outros: [], tabelas: [{ arquivo: "afc_spec/specificities_tema.csv", titulo: "Palavras", variavel: "tema" }],
    figuras: [png("afc_spec/afc_plane.png"), png("afc_spec/afc_var_tema_plane.png"), png("afc_spec/specificities_tema.png")],
  }, { sinal: new AbortController().signal });
  const pagina = naPagina(partes);
  await esperar();
  const ordem = imagens(pagina).map((src) => src.match(/afc_spec\/(\w+)\.png/)[1]);
  assert.deepEqual(ordem, ["afc_plane", "specificities_tema", "afc_var_tema_plane"]);
});

const valor = (k, resto) => ({ k, n_classes: k, rodada_em: "2026-12-01", desatualizado: false, tamanhos: [3, 1], menor_classe: 1, percentual_classificado: 90, rand: 1, estabilidade: 0.5, classes: [], avisos: [], ...resto });
async function abrir(valores) {
  responderCom(({ endereco }) => ({ dados: endereco.endsWith("/teste-classes") ? { valores, interpretacao: null } : { parametros: {} } }));
  const alvo = document.createElement("div");
  await mostrar({ alvo, e: "e1", r: "r01", sinal: new AbortController().signal });
  return alvo;
}

test("o teste de classes mostra a figura e o link para baixar", async () => {
  const tela = await abrir([valor(2), valor(3)]);
  assert.match(imagens(tela)[0], /^\/api\/estudos\/e1\/rodadas\/r01\/teste-classes\/figura\?v=2%3A2026-12-01/);
  assert.match(tela.querySelector("figcaption").querySelector("a").getAttribute("href"), /figura\?baixar=1$/);
});

test("sem teste da preparação atual não há figura", async () => {
  assert.deepEqual(imagens(await abrir([])), []);
  assert.deepEqual(imagens(await abrir([valor(2, { desatualizado: true })])), []);
});

test("a nuvem diz de que classe é, e a figura do teste de classes amplia", async () => {
  const ficha = { titulo: "Nuvem da classe", descricao: "x", variavel: null };
  const bloco = figurasDo({ rodada_em: "x", figuras: [1, 12].map((k) => ({ ...ficha, arquivo: `extras/nuvem_classe_${k}.png` })) });
  assert.deepEqual(bloco.querySelectorAll("h2").map((t) => t.textContent), ["Nuvem da classe 1", "Nuvem da classe 12"]);
  assert.deepEqual(bloco.querySelectorAll("img").map((i) => i.getAttribute("alt")), ["Nuvem da classe 1", "Nuvem da classe 12"]);
  const pagina = await abrir([valor(2), valor(3)]);
  assert.equal(pagina.querySelector("figure").querySelectorAll("button").length, 1);
});
