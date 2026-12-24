import { h, trocar } from "../dom.js";
import { enderecoDoArquivo } from "../api.js";
import { duracao, segundosEntre } from "../formato.js";
import { endereco } from "../rotas.js";

const PALAVRAS = { pendente: "na fila", rodando: "rodando", concluido: "concluído", falhou: "falhou", cancelado: "cancelado", nao_rodou: "não rodou" };
const LINHAS_DO_FIM = 12;
const FOLGA = 24;
// o catálogo dá o mesmo título às duas passagens
const COMPLEMENTOS = { extras_ngrams: ", 2 palavras", extras_ngrams3: ", 3 palavras" };
const TELAS = { prepare: "calibrar", kwic: "buscar", report: "relatorio" };
// quando cada passo começou, visto por esta página: o servidor não manda o horário
const comecos = new Map();

/**
 * Passos de uma tarefa, com o estado em palavra, os avisos, o erro de quem
 * falhou e o registro completo. Devolve `{elemento, atualizar(tarefa)}`.
 */
export function andamento(tarefa) {
  const lista = h("ol", { class: "passos" });
  const registro = h("pre", { class: "registro", tabindex: "0", "aria-label": "Registro completo" });
  const bloco = h("details", { class: "recolhido" }, h("summary", null, "Registro completo"), registro);
  const elemento = h("div", { class: "andamento" }, lista, bloco);
  let pecas = [];
  const montarPecas = (quantos) => Array.from({ length: quantos }, () => {
    const nome = h("span");
    const palavra = h("span", { class: "estado-do-passo" });
    const detalhe = h("div", { class: "detalhe-do-passo" });
    return { nome, palavra, detalhe, linha: h("li", null, nome, palavra, detalhe), visto: null };
  });
  let escritas = 0;
  bloco.addEventListener("toggle", () => { registro.scrollTop = registro.scrollHeight; });

  function atualizar(nova) {
    const avisos = separarAvisos(nova.linhas ?? []);
    // ao abrir a página com a tarefa em curso, os passos chegam depois
    if (pecas.length !== nova.passos.length) {
      pecas = montarPecas(nova.passos.length);
      trocar(lista, pecas.map((p) => p.linha));
    }
    nova.passos.forEach((passo, i) => {
      const peca = pecas[i];
      peca.palavra.textContent = escreverEstado(nova, passo);
      const chave = `${passo.situacao}|${passo.mensagem ?? ""}|${avisos.get(passo.nome)?.length ?? 0}`;
      if (chave === peca.visto) return;
      peca.visto = chave;
      peca.linha.className = passo.situacao;
      const titulo = passo.titulo + (COMPLEMENTOS[passo.nome] ?? "");
      trocar(peca.nome, passo.situacao === "concluido" && passo.analise ? h("a", { href: enderecoDe(nova, passo.analise) }, titulo) : titulo);
      trocar(peca.detalhe, (avisos.get(passo.nome) ?? []).map((a) => h("p", { class: "ajuda" }, a)),
        passo.situacao === "falhou" && explicarFalha(nova, passo));
    });
    const linhas = nova.linhas ?? [];
    if (linhas.length !== escritas) {
      const noFim = registro.scrollHeight - registro.scrollTop - registro.clientHeight < FOLGA;
      registro.textContent = linhas.join("\n");
      escritas = linhas.length;
      if (noFim) registro.scrollTop = registro.scrollHeight;
    }
    bloco.hidden = !linhas.length;
  }
  atualizar(tarefa);
  return { elemento, atualizar };
}

function escreverEstado(tarefa, { nome, situacao }) {
  const chave = `${tarefa.id}|${nome}`;
  if (situacao !== "rodando") return PALAVRAS[situacao];
  if (!comecos.has(chave)) comecos.set(chave, new Date().toISOString());
  return `rodando há ${duracao(segundosEntre(comecos.get(chave)))}`;
}

/** Avisos do pipeline (linhas com ">>>") por passo, sem o sinal. */
function separarAvisos(linhas) {
  const porPasso = new Map();
  let passo = null;
  for (const linha of linhas) {
    const cabeca = linha.match(/^=== (.+?)(?:: pulada.*)? ===$/);
    if (cabeca) passo = cabeca[1];
    else if (linha.includes(">>>")) porPasso.set(passo, [...(porPasso.get(passo) ?? []), linha.replace(/^.*>>>\s*/, "")]);
  }
  return porPasso;
}

/** O que fazer e as últimas linhas do registro do passo. Sem o arquivo, o bloco não aparece. */
function explicarFalha(tarefa, passo) {
  const elemento = h("div", { class: "detalhe-do-passo" },
    h("p", { class: "erro-da-acao" }, passo.mensagem ?? "Este passo parou com erro."),
    h("p", null, "Os outros resultados valem. Depois de corrigir, ", passo.analise ? ["rode só esta análise na ", h("a", { href: enderecoDe(tarefa, passo.analise) }, "tela dela"), "."] : "rode de novo."));
  const arquivo = `logs/${passo.nome.replaceAll(" ", "_").toLowerCase()}.log`;
  fetch(enderecoDoArquivo(tarefa.estudo, tarefa.rodada, arquivo, { versao: tarefa.id })).then(async (resposta) => {
    const linhas = resposta.ok ? tirarRastro((await resposta.text()).trimEnd().split("\n")) : [];
    if (!linhas.length) { elemento.append(h("p", { class: "ajuda" }, "Veja o registro completo, embaixo.")); return; }
    elemento.append(h("details", { class: "recolhido" }, h("summary", null, "Fim do registro"),
      h("pre", { class: "registro", tabindex: "0" }, linhas.slice(-LINHAS_DO_FIM).join("\n"))));
  }).catch(() => { /* sem conexão: o aviso geral já aparece no alto */ });
  return elemento;
}

/** Tira o rastro do Python, que não ajuda quem lê, e deixa a linha do erro. */
function tirarRastro(linhas) {
  let dentro = false;
  return linhas.filter((linha) => {
    if (linha.startsWith("Traceback (")) { dentro = true; return false; }
    if (dentro && /^\s/.test(linha)) return false;
    dentro = false;
    return true;
  });
}

function enderecoDe(tarefa, analise) {
  const onde = { e: tarefa.estudo, r: tarefa.rodada };
  return TELAS[analise] ? endereco(TELAS[analise], onde) : endereco("analise", { ...onde, id: analise });
}
