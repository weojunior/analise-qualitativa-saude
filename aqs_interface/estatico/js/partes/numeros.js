import { h } from "../dom.js";
import { valorDoNumero } from "../formato.js";

/**
 * Fila de números grandes. Cada item: `{rotulo, valor, formato?, alerta?, motivo?, ajuda?}`.
 * Sem `formato`, `valor` já vem escrito. `motivo` diz por que falta. `ajuda` explica o número e abre com clique,
 * toque ou teclado.
 */
export function numeros(itens) {
  return h("dl", { class: "numeros" }, itens.map((item) => h("div", { class: item.alerta && "alerta" },
    h("dt", null, item.rotulo),
    h("dd", null, item.formato ? valorDoNumero(item) : item.valor),
    item.motivo && h("dd", { class: "explicacao" }, item.motivo),
    item.ajuda && h("dd", { class: "explicacao" }, h("details", null,
      h("summary", null, "O que é", h("span", { class: "so-leitor" }, `: ${item.rotulo}`)), h("p", null, item.ajuda))))));
}
