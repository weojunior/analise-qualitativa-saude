import { h } from "../dom.js";
import { numero } from "../formato.js";
import { botao } from "./acao.js";

/**
 * Lista de termos com o marca-texto: o traço é a medida, na escala de `maximo`.
 * `termos`: `[{forma, valor, ressalva?, detalhe?}]`. `ressalva` põe um asterisco na forma
 * e vai por extenso para o leitor de tela, e `detalhe` completa o rótulo do leitor de tela. Sem `classe`, o traço é cinza.
 */
export function listaDeTermos(termos, { classe = 0, maximo, casas = 1, medida, passo = 10, aoClicar } = {}) {
  const teto = maximo ?? Math.max(...termos.map((t) => t.valor), 0);
  const lista = h("ol", { class: ["termos", corDaClasse(classe)] });
  const mais = botao("Mostrar mais", { tipo: "discreto pequeno", aoClicar: () => crescer() });
  let vistos = 0;
  function crescer() {
    const novos = termos.slice(vistos, vistos + passo).map((t) => h("li", null, termo(t)));
    lista.append(...novos);
    if (vistos > 0) novos[0]?.firstElementChild.focus();
    vistos += novos.length;
    mais.hidden = vistos >= termos.length;
  }
  function termo(t) {
    const valor = numero(t.valor, casas);
    const partes = [h("span", { class: "forma" }, t.forma, t.ressalva && h("span", { class: "ressalva", "aria-hidden": "true" }, "*")), h("span", { class: "valor" }, valor)];
    const comum = { class: "termo", variaveis: { "--v": teto > 0 ? Math.max(0, Math.min(1, t.valor / teto)).toFixed(3) : "0" } };
    if (!aoClicar) return h("div", comum, partes);
    const rotulo = [`${t.forma}, ${medida ?? "valor"} ${valor}`, t.detalhe, t.ressalva].filter(Boolean).join(", ");
    return h("button", { type: "button", ...comum, "aria-label": `${rotulo}. Ver no texto`, onclick: (e) => aoClicar(t, e.currentTarget) }, partes);
  }
  crescer();
  return h("div", { class: "bloco-de-termos" }, lista, mais);
}

/** Classe de CSS da cor: 1 a 10, em volta a partir da 11. Zero é cinza. */
export const corDaClasse = (classe) => (classe > 0 ? `c${((classe - 1) % 10) + 1}` : "c0");
