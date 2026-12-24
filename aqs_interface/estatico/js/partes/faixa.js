import { h } from "../dom.js";
import { percentual, plural } from "../formato.js";
import { corDaClasse } from "./termos.js";

const MENOR_COM_TEXTO = 6;

/**
 * Barra segmentada com o tamanho das classes.
 * `partes`: `[{classe, n, aoClicar?, nome?}]`. Classe 0 são os trechos sem classe.
 * `baixa` deixa a barra fina, sem texto, para uso dentro de tabela.
 */
export function faixa(partes, { rotulo = "Tamanho das classes", baixa = false } = {}) {
  const total = partes.reduce((soma, p) => soma + p.n, 0);
  return h("div", { class: ["faixa", baixa && "baixa"], role: "group", "aria-label": rotulo }, partes.map((p) => {
    const parte = total ? (100 * p.n) / total : 0;
    const nome = p.nome ?? (p.classe ? `Classe ${p.classe}` : "Sem classe");
    const descricao = `${nome}: ${plural(p.n, "trecho", "trechos")}, ${percentual(parte)}`;
    const comum = { class: corDaClasse(p.classe), variaveis: { "--n": p.n }, title: descricao };
    const texto = !baixa && parte >= MENOR_COM_TEXTO && h("span", { "aria-hidden": "true" }, percentual(parte));
    return p.aoClicar
      ? h("button", { type: "button", ...comum, "aria-label": descricao, onclick: p.aoClicar }, texto)
      : h("span", { ...comum, role: "img", "aria-label": descricao }, texto);
  }));
}
