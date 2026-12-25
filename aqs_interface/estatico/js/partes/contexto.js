import { h } from "../dom.js";
import { enumerar, numero } from "../formato.js";
import { nomeDaVariavel } from "./variaveis.js";

const MAXIMO_DE_ESCRITAS = 4;

/** De onde veio a fala: "entrevista_02, papel: pai, momento: diagnóstico". */
export const fonteDaFala = (linha) => [linha.uci_id, variaveisDaFala(linha)].filter(Boolean).join(", ");

/** As variáveis da fala, sem o documento: "papel: pai, momento: diagnóstico". */
export function variaveisDaFala({ uci_id: documento, variaveis = {} }) {
  // a variável que só repete o nome do documento não diz nada a mais
  return Object.entries(variaveis).filter(([, valor]) => valor !== "" && valor !== null && valor !== documento)
    .map(([nome, valor]) => `${nomeDaVariavel(nome)}: ${valor}`).join(", ");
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

/**
 * "No texto: inflamou (60) e inflamada (25)". Com mais ocorrências do que a tela recebe,
 * a contagem é só das primeiras, e a frase diz isso.
 */
export function escritasNoTexto(linhas, total) {
  const escritas = contarEscritas(linhas);
  return total > linhas.length ? `Nas primeiras ${numero(linhas.length)}, no texto: ${escritas}.` : `No texto: ${escritas}.`;
}

/** Uma ocorrência em texto corrido, com a palavra marcada e a fonte embaixo. */
export function ocorrenciaCorrida(linha, classe = "c0") {
  return h("li", { class: classe },
    h("p", { class: "fala" }, linha.esquerda, " ", h("mark", null, linha.palavra), " ", linha.direita),
    h("p", { class: "fonte-da-fala" }, fonteDaFala(linha)));
}
