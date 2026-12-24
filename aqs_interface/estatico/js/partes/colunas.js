import { h } from "../dom.js";
import { numero } from "../formato.js";
import { verOcorrencias } from "./ocorrencias.js";
import { recolhido } from "./recolhido.js";
import { listaDeTermos } from "./termos.js";

const MAIS_NUMA_LINHA = 5;

/** Grade das colunas de termos. Passou de cinco, quebra em linhas parecidas. */
export function gradeDeColunas(colunas) {
  const linhas = Math.ceil(colunas.length / MAIS_NUMA_LINHA);
  return h("div", { class: "classes", variaveis: { "--colunas": Math.ceil(colunas.length / linhas) } }, colunas);
}

/**
 * Colunas neutras, para grupo e tópico, que não são classe e por isso ficam sem cor.
 * `grupos`: `[{titulo, resumo?, termos: [{forma, valor, detalhe?}], raras?}]`. O traço
 * usa a mesma escala em todos. `nivel` é a etiqueta do título.
 */
export function colunasDeTermos(grupos, { casas = 1, medida, vazio, nivel = "h3", tituloDasRaras = "Menos usadas que o esperado" }) {
  const maximo = Math.max(...grupos.flatMap((g) => [...g.termos, ...(g.raras ?? [])]).map((t) => t.valor), 0);
  const lista = (termos) => listaDeTermos(termos, {
    maximo, casas, medida, aoClicar: (termo, abridor) => verOcorrencias(termo.forma, { abridor }),
  });
  return gradeDeColunas(grupos.map((grupo) => h("section", { class: "classe" },
    h("header", null, h(nivel, null, grupo.titulo), grupo.resumo && h("p", { class: "tamanho" }, grupo.resumo)),
    grupo.termos.length ? lista(grupo.termos) : h("p", { class: "ajuda" }, vazio),
    grupo.raras?.length > 0 && recolhido(`${tituloDasRaras} (${numero(grupo.raras.length)})`, () => lista(grupo.raras)))));
}
