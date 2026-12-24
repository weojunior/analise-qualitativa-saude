import { foiInterrompido } from "../api.js";
import { h, trocar } from "../dom.js";
import { recadoDeErro } from "./recado.js";

const ESPERA = 250;
const LARGURAS = { texto: [92, 78, 85, 40], linhas: [100, 100, 100, 100, 100, 100, 100, 100], colunas: [88, 72, 64, 58, 51, 40], numeros: [100] };

/** Esqueleto com a forma do que vem: "texto", "linhas", "colunas" ou "numeros". */
export function esqueleto(forma = "texto") {
  const barras = () => LARGURAS[forma].map((l) => h("span", { variaveis: { "--l": `${l}%` } }));
  const blocos = { colunas: 4, numeros: 4 }[forma] ?? 1;
  return h("div", { class: ["esqueleto", forma], role: "status" },
    h("span", { class: "so-leitor" }, "Carregando"),
    Array.from({ length: blocos }, () => h("div", { "aria-hidden": "true" }, barras())));
}

/**
 * Preenche `alvo` com o que `carregar()` devolve. Mostra o esqueleto só depois
 * de 250 ms e, no erro, a frase do servidor com "Tentar de novo".
 */
export async function preencher(alvo, carregar, { forma, sinal } = {}) {
  const relogio = setTimeout(() => trocar(alvo, esqueleto(forma)), ESPERA);
  try {
    const conteudo = await carregar();
    if (!sinal?.aborted) trocar(alvo, conteudo);
  } catch (erro) {
    if (foiInterrompido(erro) || sinal?.aborted) return;
    trocar(alvo, recadoDeErro(erro, () => preencher(alvo, carregar, { forma, sinal })));
  } finally {
    clearTimeout(relogio);
  }
}
