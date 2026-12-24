import { h } from "../dom.js";
import { enumerar, numero } from "../formato.js";

const MAXIMO_DE_ESCRITAS = 4;

/** De onde veio a fala: "entrevista_02, papel: pai, momento: diagnóstico". */
export function fonteDaFala({ uci_id: documento, variaveis = {} }) {
  const partes = Object.entries(variaveis).filter(([, valor]) => valor !== "" && valor !== null)
    .map(([nome, valor]) => `${nome.replaceAll("_", " ")}: ${valor}`);
  return [documento, ...partes].filter(Boolean).join(", ");
}

/** Como a forma foi dita, da escrita mais comum à mais rara: "inflamou (60) e inflamada (25)". */
export function contarEscritas(linhas) {
  const vezes = new Map();
  for (const { palavra } of linhas) {
    const escrita = palavra.toLocaleLowerCase("pt-BR");
    vezes.set(escrita, (vezes.get(escrita) ?? 0) + 1);
  }
  const ordenadas = [...vezes].sort((a, b) => b[1] - a[1]);
  const textos = ordenadas.slice(0, MAXIMO_DE_ESCRITAS).map(([escrita, n]) => `${escrita} (${numero(n)})`);
  const restantes = ordenadas.length - MAXIMO_DE_ESCRITAS;
  if (restantes > 0) textos.push(restantes === 1 ? "mais uma escrita" : `mais ${numero(restantes)} escritas`);
  return enumerar(textos);
}

/** Uma ocorrência em texto corrido, com a palavra marcada e a fonte embaixo. */
export function ocorrenciaCorrida(linha, classe = "c0") {
  return h("li", { class: classe },
    h("p", { class: "fala" }, linha.esquerda, " ", h("mark", null, linha.palavra), " ", linha.direita),
    h("p", { class: "fonte-da-fala" }, fonteDaFala(linha)));
}
