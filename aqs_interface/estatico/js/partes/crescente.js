import { h } from "../dom.js";
import { numero } from "../formato.js";
import { botao } from "./acao.js";

/**
 * Lista que mostra `passo` itens por vez. `montar(item)` devolve um `li`.
 * O foco vai para o primeiro item novo. Devolve `{elemento, lista}`.
 */
export function listaCrescente(itens, montar, { passo = 50, classe = "trechos", rotulo } = {}) {
  const lista = h("ol", { class: classe, "aria-label": rotulo });
  const conta = h("span", { class: "ajuda", role: "status" });
  const mais = botao("Mostrar mais", { tipo: "pequeno", aoClicar: () => crescer(true) });
  let vistos = 0;
  function crescer(porClique) {
    const novos = itens.slice(vistos, vistos + passo).map(montar);
    lista.append(...novos);
    vistos += novos.length;
    const faltam = vistos < itens.length;
    mais.hidden = !faltam;
    conta.textContent = faltam ? `${numero(vistos)} de ${numero(itens.length)}` : "";
    if (porClique && novos[0]) {
      novos[0].tabIndex = -1;
      novos[0].focus({ preventScroll: true });
    }
  }
  crescer(false);
  return { elemento: h("div", { class: "lista-crescente" }, lista, h("div", { class: "acoes pe-da-tabela" }, mais, conta)), lista };
}
