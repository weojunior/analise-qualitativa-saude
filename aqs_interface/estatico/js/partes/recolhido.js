import { h } from "../dom.js";

/** Detalhe recolhido cujo conteúdo só é montado quando a pessoa abre. */
export function recolhido(titulo, montar, { classe = "recolhido", aberto = false } = {}) {
  const elemento = h("details", { class: classe }, h("summary", null, titulo));
  const encher = () => {
    if (elemento.open && elemento.childElementCount === 1) elemento.append(...[montar()].flat());
  };
  elemento.addEventListener("toggle", encher);
  if (aberto) {
    elemento.open = true;
    encher();
  }
  return elemento;
}
