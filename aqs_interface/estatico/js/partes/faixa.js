import { h } from "../dom.js";
import { percentual, plural } from "../formato.js";
import { corDaClasse } from "./termos.js";

const MENOR_COM_TEXTO = 6;

/**
 * Parte de cada classe entre os trechos classificados, sem casa. É a conta única da
 * tela: a barra e as colunas escrevem o mesmo número. `partes`: `[{classe, n}]`.
 */
export function parteDaClasse(n, partes) {
  const classificados = partes.reduce((soma, p) => soma + (p.classe > 0 ? p.n : 0), 0);
  return percentual(classificados ? (100 * n) / classificados : 0);
}

/**
 * Barra segmentada com o tamanho das classes.
 * `partes`: `[{classe, n, aoClicar?, nome?}]`. Classe 0 são os trechos sem classe.
 * Embaixo vai o número de cada classe, porque a cor se repete a partir da 11.
 * `baixa` deixa a barra fina, sem texto nem número, para uso dentro de tabela.
 */
export function faixa(partes, { rotulo = "Tamanho das classes", baixa = false } = {}) {
  const total = partes.reduce((soma, p) => soma + p.n, 0);
  const barra = h("div", { class: ["faixa", baixa && "baixa"], role: "group", "aria-label": rotulo }, partes.map((p) => {
    const parte = total ? (100 * p.n) / total : 0;
    const nome = p.nome ?? (p.classe ? `Classe ${p.classe}` : "Sem classe");
    const escrita = p.classe ? parteDaClasse(p.n, partes) : null;
    const descricao = [`${nome}: ${plural(p.n, "trecho", "trechos")}`, escrita].filter(Boolean).join(", ");
    const comum = { class: corDaClasse(p.classe), variaveis: { "--n": p.n }, title: descricao };
    const texto = !baixa && escrita && parte >= MENOR_COM_TEXTO && h("span", { "aria-hidden": "true" }, escrita);
    return p.aoClicar
      ? h("button", { type: "button", ...comum, "aria-label": descricao, onclick: p.aoClicar }, texto)
      : h("span", { ...comum, role: "img", "aria-label": descricao }, texto);
  }));
  if (baixa) return barra;
  // o leitor de tela já ouve o número em cada pedaço da barra
  const numerosDela = h("div", { class: "numeros-da-faixa", "aria-hidden": "true" }, partes.map((p) => h("span", { variaveis: { "--n": p.n } }, p.classe || "")));
  return h("div", { class: "faixa-numerada" }, barra, numerosDela);
}
