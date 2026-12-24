import { botao } from "./acao.js";

const VOLTA_EM = 1600;

/** Copia texto. Lança erro com frase própria se o navegador recusar. */
export async function copiar(texto) {
  try {
    await navigator.clipboard.writeText(texto);
  } catch {
    throw new Error("O navegador não deixou copiar. Selecione o texto e use Command C.");
  }
}

/** Botão que copia o que `lerTexto()` devolve e diz "Copiado". */
export function botaoDeCopiar(rotulo, lerTexto, tipo = "pequeno") {
  const elemento = botao(rotulo, {
    tipo,
    "aria-live": "polite",
    aoClicar: async () => {
      await copiar(await lerTexto());
      setTimeout(() => {
        elemento.textContent = "Copiado";
        setTimeout(() => { elemento.textContent = rotulo; }, VOLTA_EM);
      });
    },
  });
  return elemento;
}
