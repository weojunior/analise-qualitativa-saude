import { estado, situacaoDe } from "../estado.js";
import { semNomeDeArquivo } from "../frases.js";

const PREPARO = "prepare";
const INCOMPLETA = "A última preparação não terminou. Prepare o corpus de novo.";

/** Por que a preparação da rodada não serve para analisar, ou "". Não conta listas mudadas. */
export function razaoDoPreparo() {
  // enquanto a de outra sessão roda, o recado dela já diz o que fazer
  if (estado.rodada.tarefa_orfa) return "";
  const situacao = situacaoDe(PREPARO);
  if (situacao === "falhou") return INCOMPLETA;
  if (situacao !== "desatualizada") return "";
  return semNomeDeArquivo(estado.rodada.analises.find((a) => a.analise === PREPARO)?.motivo ?? "O corpus precisa ser preparado de novo.");
}
