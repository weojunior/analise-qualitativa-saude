import { trocar } from "../dom.js";
import { nomeCurto } from "../partes/secoes.js";
import { topoDaTela } from "../partes/topo.js";

export const titulo = ({ id }) => nomeCurto(id);

/** Tela provisória. */
export function mostrar({ alvo, id }) {
  trocar(alvo, topoDaTela({ titulo: titulo({ id }), resumo: "Esta tela ainda não está pronta." }));
}
