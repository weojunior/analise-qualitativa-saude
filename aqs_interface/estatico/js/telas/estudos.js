import { trocar } from "../dom.js";
import { topoDaTela } from "../partes/topo.js";

export const titulo = "AQS";

/** Tela provisória. */
export function mostrar({ alvo }) {
  trocar(alvo, topoDaTela({ titulo, resumo: "Análise de entrevistas e grupos focais, neste computador." }));
}
