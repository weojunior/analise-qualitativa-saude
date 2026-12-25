import { h } from "../dom.js";
import { botaoDeCopiar } from "./copiar.js";

const ORIGEM = "Texto automático, feito por regras a partir dos números desta rodada. Confira nas falas antes de usar.";

/**
 * O que os números desta rodada dizem, em poucas frases escritas pelo servidor.
 * `interpretacao`: `{frases: [texto], cautela: texto ou null}`. Sem o campo ou sem
 * frase, devolve null e a tela fica como estava. `nivel` é a etiqueta do título.
 */
export function blocoDaInterpretacao(interpretacao, { nivel = "h2" } = {}) {
  const frases = interpretacao?.frases ?? [];
  const cautela = interpretacao?.cautela;
  if (!frases.length && !cautela) return null;
  return h("section", { class: "interpretacao" }, h(nivel, null, "Interpretação"),
    frases.length > 0 && h("p", null, frases.join(" ")),
    cautela && h("p", { class: "cautela" }, h("strong", null, "Cuidado:"), " ", cautela),
    h("div", { class: "origem-do-texto" }, h("p", { class: "ajuda" }, ORIGEM),
      botaoDeCopiar("Copiar", () => [...frases, cautela].filter(Boolean).join(" "), "discreto pequeno")));
}

/** Frases que o servidor escreveu para uma figura, num texto só, ou "" quando não há. */
export const leituraDaFigura = (ficha) => (ficha.interpretacao ?? []).join(" ");
