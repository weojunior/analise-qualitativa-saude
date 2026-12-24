import { h } from "../dom.js";
import { valorDoNumero } from "../formato.js";

/**
 * Fila de números grandes. Cada item: `{rotulo, valor, formato?, alerta?, ajuda?}`.
 * Sem `formato`, `valor` já vem escrito.
 */
export function numeros(itens) {
  return h("dl", { class: "numeros" }, itens.map((item) => h("div", { class: item.alerta && "alerta", title: item.ajuda || null },
    h("dt", null, item.rotulo),
    h("dd", null, item.formato ? valorDoNumero(item) : item.valor))));
}
