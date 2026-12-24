import { h } from "../dom.js";
import { guardar, ler } from "../estado.js";

/** "Como ler": aberto na primeira visita à análise `chave`, recolhido depois. */
export function comoLer(textos, cuidados = [], chave = null) {
  if (!textos.length && !cuidados.length) return null;
  const nome = `aqs.lido.${chave}`;
  const visto = chave && ler(nome);
  if (chave) guardar(nome, "1");
  return h("details", { class: "como-ler", open: Boolean(chave) && !visto },
    h("summary", null, "Como ler"),
    h("div", null, textos.map((t) => h("p", null, t)),
      cuidados.length > 0 && [h("h3", null, "Cuidados"), h("ul", { class: "marcadores" }, cuidados.map((c) => h("li", null, c)))]));
}
