import { h } from "../dom.js";
import { fonteDaFala, ocorrenciaCorrida } from "./contexto.js";
import { listaCrescente } from "./crescente.js";

const POR_VEZ = 100;
/** Acima disto a linha não cabe alinhada, e a ocorrência vai em texto corrido. */
export const MAIOR_JANELA_ALINHADA = 8;

/** Ocorrências alinhadas na palavra buscada, ou em texto corrido quando a janela é grande. */
export function concordancia(linhas, { janela, rotulo }) {
  const alinhada = janela <= MAIOR_JANELA_ALINHADA;
  return listaCrescente(linhas, alinhada ? linhaAlinhada : (l) => ocorrenciaCorrida(l), {
    passo: POR_VEZ, rotulo, classe: alinhada ? "concordancia" : "trechos",
  }).elemento;
}

/** Ocorrência em uma linha só, para colar num documento, com a fonte entre parênteses. */
export const linhaParaCopiar = (l) => `${l.esquerda} ${l.palavra} ${l.direita} (${fonteDaFala(l)})`.trim();

function linhaAlinhada(linha) {
  const { variaveis } = linha;
  return h("li", { class: "c0" },
    h("p", { class: "fala antes" }, h("span", null, linha.esquerda)),
    h("p", { class: "fala" }, h("mark", null, linha.palavra), " ", linha.direita),
    h("p", { class: "origem" }, linha.uci_id, h("small", null, fonteDaFala({ variaveis }))));
}
