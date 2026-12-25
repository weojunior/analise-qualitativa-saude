import { h } from "../dom.js";
import { estado } from "../estado.js";

const TODAS = 3;
const FICHA_REFEITA = /foi refeito/;

/**
 * O que houve com a ficha da rodada: "" sem dano, "danificada" enquanto ninguém grava
 * por cima e "refeita" depois, com o arquivo antigo guardado numa cópia.
 */
export function lerDanoDaFicha() {
  const aviso = estado.rodada?.aviso_da_ficha;
  if (!aviso) return "";
  return FICHA_REFEITA.test(aviso) ? "refeita" : "danificada";
}

/** Por que nada muda enquanto roda a análise de outra sessão, ou "". O recado do alto traz o botão. */
export const razaoDaOrfa = () => (estado.rodada?.tarefa_orfa ? "Espere ou encerre a análise da sessão anterior." : "");

/** O que se perde ao criar uma rodada a partir da aberta, e como não perder. Nulo sem perda. */
export function perdaAoCriar() {
  const { aviso_ao_derivar: aviso } = estado.rodada ?? {};
  return aviso ? [h("p", null, aviso), h("p", null, "Se você tem os itens em outro lugar, abra a lista na rodada nova e use Colar várias.")] : null;
}

/** O que a rodada nova leva da aberta, para "Copia ..." e "A nova leva ...". */
export function oQueCopia() {
  const perdidas = estado.rodada?.listas_perdidas?.length ?? 0;
  // a ficha danificada levou as opções, e a cópia sai com as listas
  if (lerDanoDaFicha() === "danificada") return perdidas ? "as listas que sobraram" : "só as listas";
  if (!perdidas) return "as listas e as opções";
  return perdidas === TODAS ? "as opções" : "as opções e as outras listas";
}
