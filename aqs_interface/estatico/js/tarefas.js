import { pedir, rota } from "./api.js";
import { carregarEstudo, carregarGeral, carregarRodada, estado, mudar, tarefaDaRodada } from "./estado.js";

const INTERVALO = 700;
const INTERVALO_ESCONDIDA = 3000;
const MAXIMO_DE_LINHAS = 4000;
const VIVAS = new Set(["na_fila", "rodando"]);
const JA_NA_FILA = /já está na fila/;
const aoFim = new Set();
let relogio = 0;
let seguida = null;

/** Diz se a tarefa ainda está na fila ou rodando. */
export const estaViva = (tarefa) => Boolean(tarefa) && VIVAS.has(tarefa.situacao);

/** Põe um comando na fila da rodada aberta e passa a acompanhar. */
export async function rodar(comando, opcoes = {}) {
  const { estudo, rodada } = estado;
  let tarefa;
  try {
    tarefa = await pedir(rota`/api/estudos/${estudo.id}/rodadas/${rodada.id}/tarefas`, { corpo: { comando, opcoes } });
  } catch (erro) {
    // o mesmo pedido saiu de outra aba: em vez de recusar, esta passa a mostrar o andamento
    const outra = JA_NA_FILA.test(erro.message) && await perceber();
    if (outra?.comando === comando && outra.rodada === rodada.id && outra.estudo === estudo.id) return outra;
    throw erro;
  }
  if (estaViva(estado.tarefa)) await carregarGeral();
  else acompanhar(tarefa);
  return tarefa;
}

/** Passa a acompanhar a tarefa que outra aba começou. Devolve a tarefa em curso, ou null. */
export async function perceber() {
  if (estaViva(estado.tarefa)) return estado.tarefa;
  const geral = await carregarGeral().catch(() => null);
  if (geral?.tarefa) acompanhar(geral.tarefa);
  return geral?.tarefa ?? null;
}

/** Cancela uma tarefa. O fim dela chega pelo acompanhamento. */
export async function cancelar(tarefa) {
  await pedir(rota`/api/tarefas/${tarefa.id}/cancelar`, { corpo: {} });
  if (seguida === tarefa.id) await perguntar();
}

/** Encerra a análise que sobrou de outra sessão e relê a rodada. */
export async function encerrarOrfa(orfa) {
  encerrando = true;
  try {
    await pedir(rota`/api/tarefas/${orfa.id}/cancelar`, { corpo: {} });
  } catch (erro) {
    // terminou sozinha antes do clique
    if (erro.status !== 404) throw erro;
  } finally {
    encerrando = false;
  }
  await relerOrfa();
}

let ultimaOrfa = null;
// entre matar o processo e gravar o registro, a rodada pareceria interrompida
let encerrando = false;
/** Relê a rodada com uma análise de outra sessão. Quando ela acaba, avisa as telas como num fim comum. */
export async function relerOrfa() {
  const { estudo, rodada } = estado;
  const { id } = rodada?.tarefa_orfa ?? {};
  if (!id || encerrando) return;
  await carregarRodada(estudo.id, rodada.id, { denovo: true });
  if (estado.rodada?.id !== rodada.id || estado.rodada.tarefa_orfa || ultimaOrfa === id) return;
  ultimaOrfa = id;
  const tarefa = await lerTarefa(id);
  for (const aoTerminar of [...aoFim]) aoTerminar(tarefa);
}

/** Lê uma tarefa inteira, com todas as linhas do registro. */
export const lerTarefa = (id, sinal) => pedir(rota`/api/tarefas/${id}?desde=0`, { sinal });

/** Segue a tarefa em `estado.tarefa` até o fim. As linhas novas se juntam às antigas. */
export function acompanhar(tarefa) {
  if (seguida === tarefa.id) return;
  seguida = tarefa.id;
  mudar({ tarefa: { passos: [], avisos: [], linhas: [], proxima: 0, ...tarefa } });
  // no fim de uma tarefa, a pergunta sobre ela ainda está aberta, e a da seguinte se perderia
  if (emCurso) emCurso.finally(perguntar); else perguntar();
}

/** Chama `aoTerminar(tarefa)` depois que a rodada já foi relida. */
export function quandoTerminar(aoTerminar, sinal) {
  aoFim.add(aoTerminar);
  sinal?.addEventListener("abort", () => aoFim.delete(aoTerminar), { once: true });
}

const aoVoltar = () => {
  if (document.hidden) return;
  if (seguida) perguntar(); else if (estado.geral) perceber();
};
document.addEventListener("visibilitychange", aoVoltar);
// duas janelas lado a lado nunca ficam escondidas
globalThis.addEventListener("focus", aoVoltar);

let emCurso = null;
function perguntar() {
  emCurso ??= perguntarAgora().finally(() => { emCurso = null; });
  return emCurso;
}

async function perguntarAgora() {
  clearTimeout(relogio);
  const id = seguida;
  if (!id) return;
  let resposta;
  try {
    resposta = await pedir(rota`/api/tarefas/${id}?desde=${estado.tarefa?.proxima ?? 0}`);
  } catch (erro) {
    if (erro.status === 404) { seguida = null; mudar({ tarefa: null }); return; }
    relogio = setTimeout(perguntar, INTERVALO_ESCONDIDA);
    return;
  }
  const linhas = [...(estado.tarefa?.linhas ?? []), ...resposta.linhas].slice(-MAXIMO_DE_LINHAS);
  const tarefa = { ...resposta, linhas };
  if (estaViva(tarefa)) {
    const andou = estado.tarefa?.passo_atual > 0 && tarefa.passo_atual > estado.tarefa.passo_atual;
    mudar({ tarefa });
    // um passo da análise completa terminou: a lateral e a tela já podem mostrar o resultado
    if (andou && tarefaDaRodada()) carregarRodada(tarefa.estudo, tarefa.rodada, { denovo: true }).catch(() => {});
    relogio = setTimeout(perguntar, document.hidden ? INTERVALO_ESCONDIDA : INTERVALO);
    return;
  }
  seguida = null;
  await terminar(tarefa);
}

async function terminar(tarefa) {
  const aberta = tarefa.estudo === estado.estudo?.id;
  try {
    if (aberta) await carregarEstudo(tarefa.estudo, { denovo: true });
    if (aberta && estado.rodada?.id === tarefa.rodada) await carregarRodada(tarefa.estudo, tarefa.rodada, { denovo: true });
  } catch { /* a tela mostra o erro quando pedir de novo */ }
  mudar({ tarefa: null });
  for (const aoTerminar of [...aoFim]) aoTerminar(tarefa);
  const geral = await carregarGeral().catch(() => null);
  if (geral?.tarefa) acompanhar(geral.tarefa);
}
