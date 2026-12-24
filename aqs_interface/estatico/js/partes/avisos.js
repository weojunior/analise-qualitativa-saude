import { h } from "../dom.js";
import { recolhido } from "./recolhido.js";

/** Aviso maior que isto vira a primeira frase, com o resto em "Saiba mais". */
const AVISO_LONGO = 180;
const FIM_DE_FRASE = /[.!?]\s+(?=[A-ZÀ-Ý])/;
/** Avisos técnicos com frase própria. O texto inteiro continua em "Saiba mais". */
const CURTOS = [
  [/distância de Labbé pede/i, "Algum grupo é pequeno para esta distância, ou os tamanhos são muito diferentes. Trate os valores como estimativa."],
];

/** Separa um aviso no que a pessoa lê primeiro e no detalhe: `{frase, resto}`. */
export function encurtarAviso(texto) {
  const pronta = CURTOS.find(([padrao]) => padrao.test(texto))?.[1];
  if (pronta) return { frase: pronta, resto: `${texto[0].toUpperCase()}${texto.slice(1)}` };
  const fim = texto.search(FIM_DE_FRASE);
  if (texto.length <= AVISO_LONGO || fim < 0) return { frase: texto, resto: null };
  return { frase: texto.slice(0, fim + 1), resto: texto.slice(fim + 1).trim() };
}

/** O aviso em nós: a frase e, quando sobra texto, "Saiba mais". */
export function avisoComDetalhe(texto) {
  const { frase, resto } = encurtarAviso(texto);
  return [frase, resto && recolhido("Saiba mais", () => h("p", null, resto))];
}
