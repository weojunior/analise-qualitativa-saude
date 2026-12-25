import { h, trocar } from "../dom.js";
import { acharComando } from "../estado.js";
import { corpoGenerico, jaNaTela } from "../partes/generico.js";
import { moldeDaAnalise } from "../partes/molde.js";
import { DE_PALAVRAS } from "../partes/secoes.js";
import { topoDaTela } from "../partes/topo.js";

export const titulo = "Palavras e expressões";

/** Nuvem, sequências, expressões-chave e mapa de calor, cada uma como seção do molde. */
export async function mostrar({ alvo, sinal }) {
  const secoes = DE_PALAVRAS.map((id) => montarSecao(id, sinal));
  trocar(alvo, topoDaTela({ titulo, resumo: "O vocabulário do corpus visto de quatro jeitos. Cada parte roda e se refaz sozinha." }), secoes.map((s) => s.elemento));
  await Promise.all(secoes.map((s) => s.pronto));
}

function montarSecao(id, sinal) {
  const comando = acharComando(id);
  const acoes = h("div", { class: "acoes" });
  const tituloDaParte = h("h2", { tabindex: "-1" }, comando.titulo);
  const { elemento, pronto } = moldeDaAnalise(id, {
    sinal, cabeca: { titulo: tituloDaParte, acoes }, proprio: { recolhido: true, jaNaTela: jaNaTela(id) },
    corpo: (resultado, contexto) => corpoGenerico(resultado, { ...contexto, semTitulo: true }),
  });
  return { pronto, elemento: h("section", { class: "parte-da-tela" },
    h("header", { class: "topo-da-parte" }, h("div", null, tituloDaParte, h("p", { class: "ajuda" }, comando.resumo)), acoes), elemento) };
}
