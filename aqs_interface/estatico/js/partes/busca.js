import { pedir, rota } from "../api.js";
import { endereco } from "../rotas.js";
import { botao, botaoDeIr } from "./acao.js";
import { pedirRodadaNova } from "./preparo.js";
import { recado } from "./recado.js";

/** O servidor responde assim quando só preparar de novo resolve. */
const PREPARO_NAO_SERVE = 409;
/** `motivo` do erro quando a pasta do estudo mudou, e quando a do corpus sumiu. */
const ESTUDO_MUDOU = "estudo_mudou";
const CORPUS_AUSENTE = "corpus_ausente";
/** A busca espera a preparação em curso, e preparar de novo não ajuda. */
const PREPARANDO = /está sendo preparado/;

/** Procura no corpus da rodada: `{consulta, modo, janela}`. */
export const procurar = (estudo, rodada, corpo, sinal) =>
  pedir(rota`/api/estudos/${estudo.id}/rodadas/${rodada.id}/buscar`, { corpo, sinal });

/**
 * Recado da busca que não roda por causa da pasta ou da preparação, com o caminho para a
 * tela que resolve. Nos outros erros devolve null, e vale "Tentar de novo".
 */
export function recadoDaPreparacao(erro, tentarDeNovo) {
  if (erro.motivo === CORPUS_AUSENTE) {
    return recado("erro", "Devolva a pasta ao lugar em que estava. Se ela mudou de lugar, abra o estudo de novo e aponte onde ela está.", {
      titulo: "A pasta do corpus não foi achada",
      acoes: [botaoDeIr("Abrir o estudo de novo", endereco("estudos"), "pequeno"), botao("Tentar de novo", { tipo: "pequeno", aoClicar: tentarDeNovo })],
    });
  }
  if (erro.status !== PREPARO_NAO_SERVE) return null;
  if (PREPARANDO.test(erro.message)) return recado("aviso", erro.message, { acoes: [botao("Tentar de novo", { tipo: "pequeno", aoClicar: tentarDeNovo })] });
  const mudou = erro.motivo === ESTUDO_MUDOU;
  const frase = mudou ? "A pasta do estudo mudou de lugar depois da última preparação. Prepare de novo, e a busca passa a ler a pasta de agora." : erro.message;
  return recado("erro", pedirRodadaNova(frase), {
    titulo: mudou ? "A pasta do corpus não foi achada onde estava" : "A preparação não serve para a busca",
    acoes: [botaoDeIr(pedirRodadaNova(frase) === frase ? "Preparar em Calibrar" : "Criar em Calibrar", endereco("calibrar"), "pequeno")],
  });
}
