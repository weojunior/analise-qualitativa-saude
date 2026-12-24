import { estado } from "../estado.js";

/** Análises com lugar próprio na lateral, com o nome curto do menu. */
export const PROPRIAS = [
  { id: "chd", rotulo: "Classes" },
  { id: "afc_spec", rotulo: "Mapa das classes" },
  { id: "simi", rotulo: "Rede de palavras" },
  { id: "lda", rotulo: "Tópicos" },
  { id: "labbe", rotulo: "Distância entre grupos" },
  { id: "emotions", rotulo: "Emoções" },
];
/** Análises reunidas na tela "Palavras e expressões", na ordem da tela. */
export const DE_PALAVRAS = ["wordcloud", "ngrams", "yake", "heatmap"];
/** Têm tela própria fora dos resultados, ou são etapa de outra. */
const FORA = new Set(["prepare", "run_all", "kwic", "report", ...DE_PALAVRAS, ...PROPRIAS.map((p) => p.id)]);

/** Comandos do catálogo que aparecem em "Mais análises". */
export const listarMais = () => (estado.catalogo?.comandos ?? []).filter((c) => !c.interno && !FORA.has(c.id));

/** Nome curto de uma análise, ou o título do catálogo. */
export function nomeCurto(id) {
  return PROPRIAS.find((p) => p.id === id)?.rotulo ?? estado.catalogo?.comandos.find((c) => c.id === id)?.titulo ?? id;
}
