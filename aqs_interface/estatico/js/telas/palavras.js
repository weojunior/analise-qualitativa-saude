import { trocar } from "../dom.js";
import { topoDaTela } from "../partes/topo.js";

export const titulo = "Palavras e expressões";

/** Tela provisória. */
export function mostrar({ alvo }) {
  trocar(alvo, topoDaTela({ titulo, resumo: "Esta tela ainda não está pronta." }));
}
