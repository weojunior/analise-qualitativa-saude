import { semNomeDeArquivo } from "./frases.js";

const FECHADO = "O AQS foi fechado. Abra de novo pelo atalho.";
const conexao = new EventTarget();
let ligado = true;

/** Erro com a frase do servidor, o status, os problemas por linha e o código do motivo. */
export class ErroDaApi extends Error {
  constructor(mensagem, status = 0, problemas = [], motivo = null) {
    super(mensagem);
    this.status = status;
    this.problemas = problemas;
    this.motivo = motivo;
  }
}

/** Monta um endereço e codifica cada valor: rota`/api/estudos/${e}/corpus`. */
export function rota(partes, ...valores) {
  return String.raw({ raw: partes }, ...valores.map((v) => encodeURIComponent(v)));
}

/** Pede JSON ao servidor. Com `corpo`, o método padrão é POST. */
export async function pedir(endereco, { corpo, metodo = corpo === undefined ? "GET" : "POST", sinal } = {}) {
  const opcoes = { method: metodo, signal: sinal, headers: { Accept: "application/json" } };
  if (metodo !== "GET") {
    opcoes.headers["Content-Type"] = "application/json";
    opcoes.body = JSON.stringify(corpo ?? {});
  }
  let resposta;
  let dados = null;
  try {
    resposta = await fetch(endereco, opcoes);
    dados = await resposta.json().catch((erro) => { if (erro.name === "AbortError") throw erro; return null; });
  } catch (erro) {
    if (erro.name === "AbortError") throw erro;
    avisarConexao(false);
    throw new ErroDaApi(FECHADO);
  }
  avisarConexao(true);
  if (!resposta.ok) {
    throw new ErroDaApi(dados?.erro ? semNomeDeArquivo(dados.erro) : `O servidor respondeu com o erro ${resposta.status}. Tente de novo.`, resposta.status, dados?.problemas ?? [], dados?.motivo ?? null);
  }
  // o motivo que desliga um botão vem numa resposta certa
  if (typeof dados?.impedimento === "string") dados.impedimento = semNomeDeArquivo(dados.impedimento);
  return dados;
}

/** Endereço de um arquivo da saída da rodada, para `src` e `href`. */
export function enderecoDoArquivo(e, r, arquivo, { baixar = false, versao } = {}) {
  const caminho = arquivo.split("/").map(encodeURIComponent).join("/");
  const busca = new URLSearchParams();
  if (baixar) busca.set("baixar", "1");
  if (versao) busca.set("v", versao);
  return `${rota`/api/estudos/${e}/rodadas/${r}/arquivo/`}${caminho}${busca.size ? `?${busca}` : ""}`;
}

/** Diz se um erro é só a tela que foi trocada no meio do pedido. */
export const foiInterrompido = (erro) => erro?.name === "AbortError";

/** Avisa quando o servidor some ou volta: `aoMudar(ligado)`. */
export function aoMudarConexao(aoMudar) {
  conexao.addEventListener("mudou", () => aoMudar(ligado));
}

function avisarConexao(agora) {
  if (agora === ligado) return;
  ligado = agora;
  conexao.dispatchEvent(new Event("mudou"));
}
