import { h } from "../dom.js";

/** Cabeçalho de tela: título, uma frase e as ações à direita. O roteador põe o foco no `h1`. */
export function topoDaTela({ titulo, resumo, acoes = [] }) {
  return h("header", { class: "topo-tela" },
    h("div", null, h("h1", { tabindex: "-1" }, titulo), resumo && h("p", { class: "resumo" }, resumo)),
    acoes.length > 0 && h("div", { class: "acoes" }, acoes));
}

/** Seção com título, separada por espaço. */
export function secao(titulo, ...filhos) {
  return h("section", { class: "secao" }, titulo && h("h2", null, titulo), filhos);
}
