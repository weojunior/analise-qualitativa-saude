import { pedir, rota } from "./api.js";

/** O que está aberto. Mude só por `mudar` e pelas funções deste módulo. */
export const estado = {
  geral: null, catalogo: null, estudo: null, corpus: null, rodada: null, tarefa: null,
};
const assinantes = new Set();
let gravacoes = 0;

/** Chama `aoMudar(estado, campos)` a cada mudança, até o sinal. */
export function assinar(aoMudar, sinal) {
  assinantes.add(aoMudar);
  sinal?.addEventListener("abort", () => assinantes.delete(aoMudar), { once: true });
}

/** Troca campos do estado e avisa quem assina. */
export function mudar(campos) {
  Object.assign(estado, campos);
  for (const aoMudar of [...assinantes]) aoMudar(estado, Object.keys(campos));
}

/** Lê versão, ambiente, recentes e tarefa em curso. */
export async function carregarGeral(sinal) {
  const geral = await pedir("/api/estado", { sinal });
  mudar({ geral });
  return geral;
}

/** Lê o catálogo uma vez por página. */
export async function carregarCatalogo() {
  if (!estado.catalogo) mudar({ catalogo: await pedir("/api/catalogo") });
  return estado.catalogo;
}

/** Abre o estudo do endereço. Só pede de novo quando muda ou com `denovo`. */
export async function carregarEstudo(e, { sinal, denovo = false } = {}) {
  if (!denovo && estado.estudo?.id === e) return estado.estudo;
  const [estudo, corpus] = await Promise.all([
    pedir(rota`/api/estudos/${e}`, { sinal }),
    // sem o corpus o estudo ainda abre: a tela Corpus mostra o erro
    pedir(rota`/api/estudos/${e}/corpus`, { sinal }).catch((erro) => { if (erro.name === "AbortError") throw erro; return null; }),
  ]);
  const mesma = estado.rodada && estudo.id === estado.estudo?.id && estudo.rodadas.some((r) => r.id === estado.rodada.id);
  mudar({ estudo, corpus, rodada: mesma ? estado.rodada : null });
  return estudo;
}

/** Abre a rodada do endereço e a guarda como a última do estudo. */
export async function carregarRodada(e, r, { sinal, denovo = false } = {}) {
  if (!denovo && estado.rodada?.id === r && estado.estudo?.id === e) return estado.rodada;
  const antes = gravacoes;
  const rodada = await pedir(rota`/api/estudos/${e}/rodadas/${r}`, { sinal });
  // uma gravação no meio do caminho deixou esta leitura velha
  if (denovo && antes !== gravacoes) return estado.rodada;
  guardar(`aqs.rodada.${e}`, r);
  mudar({ rodada });
  return rodada;
}

/** Grava parte da rodada aberta (nome, notas, opcoes, nomes_classes). */
export async function gravarRodada(mudancas) {
  const { estudo, rodada } = estado;
  gravacoes += 1;
  const nova = await pedir(rota`/api/estudos/${estudo.id}/rodadas/${rodada.id}`, { metodo: "PUT", corpo: mudancas });
  if (estado.rodada?.id === nova.id && estado.estudo?.id === estudo.id) mudar({ rodada: nova });
  return nova;
}

/** Cria uma rodada a partir de outra e atualiza a lista do estudo. */
export async function criarRodada(nome, de) {
  const e = estado.estudo.id;
  const nova = await pedir(rota`/api/estudos/${e}/rodadas`, { corpo: { nome, de } });
  await carregarEstudo(e, { denovo: true });
  return nova;
}

/** Última rodada usada neste estudo, ou a mais nova da interface. */
export function escolherRodada(estudo) {
  const guardada = ler(`aqs.rodada.${estudo.id}`);
  if (estudo.rodadas.some((r) => r.id === guardada)) return guardada;
  const daqui = estudo.rodadas.filter((r) => !r.do_terminal);
  return (daqui.at(-1) ?? estudo.rodadas.at(-1))?.id ?? null;
}

/** "r02 sem muletas de fala", ou o nome com "(terminal)". */
export function nomeDaRodada(rodada) {
  if (!rodada) return "";
  if (rodada.do_terminal) return `${rodada.nome} (terminal)`;
  const numero = rodada.id.match(/^r\d+/)?.[0];
  // com a ficha danificada, o servidor só tem o nome da pasta
  if (rodada.nome === rodada.id) return `${numero ?? rodada.id} sem nome`;
  return numero ? `${numero} ${rodada.nome}` : rodada.nome;
}

/** Nome livre para a próxima rodada: "Calibração" vira "Calibração 2". */
export function sugerirNome(estudo, rodada) {
  const base = rodada.nome.replace(/\s+\d+$/, "");
  const usados = new Set(estudo.rodadas.map((r) => r.nome));
  let numero = 2;
  while (usados.has(`${base} ${numero}`)) numero += 1;
  return `${base} ${numero}`;
}

/** Comando do catálogo pelo id, ou undefined. */
export function acharComando(id) {
  return estado.catalogo?.comandos.find((c) => c.id === id);
}

/** Situação de uma análise na rodada aberta. Durante a tarefa, também "na_fila" e "rodando". */
export function situacaoDe(analise) {
  const tarefa = tarefaDaRodada();
  if (tarefa?.comando === analise) return tarefa.situacao;
  const passos = tarefa?.passos?.filter((p) => p.analise === analise) ?? [];
  if (passos.some((p) => p.situacao === "rodando")) return "rodando";
  if (passos.some((p) => p.situacao === "pendente")) return "na_fila";
  return estado.rodada?.analises.find((a) => a.analise === analise)?.situacao ?? "nao_rodada";
}

/** Se a análise parou no meio (computador desligado, processo encerrado), em vez de falhar. */
export function naoTerminou(analise) {
  return !["na_fila", "rodando"].includes(situacaoDe(analise)) && Boolean(estado.rodada?.analises.find((a) => a.analise === analise)?.incompleta);
}

/** Tarefa em curso, só se for da rodada aberta. */
export function tarefaDaRodada() {
  const { tarefa, estudo, rodada } = estado;
  return tarefa && tarefa.estudo === estudo?.id && tarefa.rodada === rodada?.id ? tarefa : null;
}

/** Guarda uma preferência da tela neste navegador. */
export function guardar(chave, valor) {
  try { localStorage.setItem(chave, valor); } catch { /* navegação privada: vale só nesta página */ }
}

/** Lê uma preferência guardada, ou null. */
export function ler(chave) {
  try { return localStorage.getItem(chave); } catch { return null; }
}
