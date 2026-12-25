import { h } from "../dom.js";
import { fonteDaFala } from "./contexto.js";
import { corDaClasse } from "./termos.js";

const ESPECIAIS = /[.*+?^${}()|[\]\\]/g;

/**
 * Marca no texto as formas dadas, em palavra inteira e sem diferenciar caixa.
 * Expressão do estudo (`plano_de_saúde`) casa com espaço, hífen ou sublinhado.
 */
export function marcarFormas(texto, formas) {
  if (!formas.length) return [texto];
  const alternativas = [...formas].sort((a, b) => b.length - a.length)
    .map((forma) => forma.replace(ESPECIAIS, "\\$&").replace(/[_\s]+/g, "[_\\s-]+"));
  const padrao = new RegExp(`(?<![\\p{L}\\p{N}_-])(?:${alternativas.join("|")})(?![\\p{L}\\p{N}_-])`, "giu");
  const partes = [];
  let fim = 0;
  for (const achado of texto.matchAll(padrao)) {
    partes.push(texto.slice(fim, achado.index), h("mark", null, achado[0]));
    fim = achado.index + achado[0].length;
  }
  return [...partes, texto.slice(fim)];
}

/**
 * Um trecho típico, com a fonte embaixo. Marca as palavras que o servidor achou no
 * texto ("inflamou" conta como "inflamar"). Sem elas, marca as próprias formas.
 */
export function trechoTipico(trecho, formas, classe) {
  return h("li", { class: corDaClasse(classe) },
    h("p", { class: "fala" }, marcarFormas(trecho.texto, trecho.palavras ?? formas)),
    h("p", { class: "fonte-da-fala" }, fonteDaFala(trecho)));
}
