import assert from "node:assert/strict";
import test from "node:test";
import { esperar, modulo, naPagina, responderCom } from "./dom.mjs";

const { colunasComNome, tituloDoArquivo } = await import(modulo("partes/arquivos.js"));
const { fonteDaFala } = await import(modulo("partes/contexto.js"));
const { verOcorrencias } = await import(modulo("partes/ocorrencias.js"));
const { mostrarAchados } = await import(modulo("telas/buscar.js"));
const { mudar } = await import(modulo("estado.js"));

const titulos = (arquivo, colunas, linha = colunas.map(() => "1")) =>
  colunasComNome({ colunas, tipos: colunas.map(() => "texto"), linhas: [linha] }, arquivo).map((c) => c.titulo);

test("cada coluna diz o que o arquivo conta", () => {
  const casos = [
    ["simi/simi_nodes.csv", "frequencia", "trechos (UCE)"],
    ["simi/simi_palavra_dor_nos.csv", "frequencia", "trechos (UCE)"],
    ["extras/bigramas.csv", "frequencia", "vezes"],
    ["forms.csv", "frequencia", "vezes"],
    ["forms.csv", "n_uce", "trechos"],
    ["afc_spec/specificities_tema.csv", "observed", "trechos com a forma"],
    ["chd/characteristic_terms.csv", "n_total", "trechos com a forma"],
    ["extras/associacoes_dor.csv", "n_uce", "trechos no corpus"],
    ["chd/rotulos_classes.csv", "rotulo", "formas de maior qui-quadrado"],
    ["extras/mapa_topicos.csv", "rotulo", "rótulo"],
  ];
  for (const [arquivo, coluna, titulo] of casos) assert.deepEqual(titulos(arquivo, [coluna]), [titulo], `${arquivo}: ${coluna}`);
});

test("doc_id é trecho ou documento conforme o que está na linha", () => {
  assert.deepEqual(titulos("lda/lda_theta.csv", ["doc_id"], ["ENT01__uce0003"]), ["trecho"]);
  assert.deepEqual(titulos("lda/lda_theta.csv", ["doc_id"], ["ENT01"]), ["documento"]);
});

test("a coluna que o importador cria aparece como documento", () => {
  mudar({ catalogo: { comandos: [{ id: "emotions", saidas: [{ titulo: "Médias por variável", arquivo: "emotions/emotions_by_*.csv" }] }] } });
  assert.equal(tituloDoArquivo({ titulo: "Médias por variável", arquivo: "emotions/emotions_by_source.csv" }, "emotions"), "Médias por variável, documento");
  assert.deepEqual(titulos("emotions/emotions_by_source.csv", ["source"]), ["documento"]);
  assert.equal(fonteDaFala({ uci_id: "ENT01", variaveis: { source: "ENT01", papel: "mãe" } }), "ENT01, papel: mãe");
});

const linha = (documento, papel) => ({ uci_id: documento, esquerda: "em", palavra: "casa", direita: "sim", variaveis: { papel } });
const LINHAS = [linha("ENT01", "mãe"), linha("ENT01", "mãe"), linha("ENT02", "pai")];
const CORTADA = { consulta: "casa", total: 2059, documentos: 40, janela: 8, linhas: LINHAS, grupos: { papel: { mãe: { vezes: 1500, documentos: 30 }, pai: { vezes: 500, documentos: 9 }, irmã: { vezes: 59, documentos: 1 } } } };

function filtrar(pagina, valor) {
  const filtro = pagina.querySelectorAll("select").at(-1);
  filtro.value = valor ? JSON.stringify(["papel", valor]) : "";
  filtro.dispatchEvent(new Event("change"));
  return pagina.querySelector(".conta").textContent;
}

test("com a busca cortada, o título e o filtro contam todas as ocorrências", () => {
  const pagina = naPagina(mostrarAchados(CORTADA));
  assert.equal(pagina.querySelector(".conta").textContent, "2.059 vezes em 40 documentos");
  assert.match(pagina.textContent, /Nas primeiras 3, no texto: casa \(3\)\./);
  assert.match(pagina.textContent, /mãe \(1\.500\)/);
  assert.equal(filtrar(pagina, "mãe"), "1.500 vezes em 30 documentos");
  assert.match(pagina.textContent, /A lista tem 2 das 1\.500/);
  assert.equal(filtrar(pagina, "irmã"), "59 vezes em 1 documento");
  assert.match(pagina.textContent, /nenhuma delas é deste grupo/);
});

test("sem o campo grupos, a conta sai das linhas recebidas", () => {
  const pagina = naPagina(mostrarAchados({ ...CORTADA, total: 3, documentos: 2, grupos: undefined }));
  assert.equal(filtrar(pagina, "mãe"), "2 vezes em 1 documento");
  assert.doesNotMatch(pagina.textContent, /A lista tem|Nas primeiras/);
});

test("a gaveta avisa quando mostra só as primeiras", async () => {
  mudar({ estudo: { id: "e1" }, rodada: { id: "r01" } });
  responderCom(() => ({ dados: CORTADA }));
  await verOcorrencias("casa");
  await esperar();
  assert.match(document.body.textContent, /2\.059 vezes em 40 documentos/);
  assert.match(document.body.textContent, /Aqui estão só as primeiras 3 de 2\.059 ocorrências/);
});

test("a linha da busca não repete o documento como variável", () => {
  const achado = { ...linha("ENT01", ""), variaveis: { documento: "ENT01" } };
  const pagina = naPagina(mostrarAchados({ consulta: "casa", total: 1, documentos: 1, janela: 8, linhas: [achado], grupos: {} }));
  assert.equal(pagina.querySelector(".origem").textContent, "ENT01");
});
