import { h, trocar } from "../dom.js";
import { enderecoDoArquivo } from "../api.js";
import { duracao, segundosEntre } from "../formato.js";
import { endereco } from "../rotas.js";

const PALAVRAS = { pendente: "na fila", rodando: "rodando", concluido: "concluído", falhou: "falhou", cancelado: "cancelado", nao_rodou: "não rodou" };
const LINHAS_DO_FIM = 12;
const FOLGA = 24;
const CHECAGEM = "checagem do ambiente";
const REPETIR = " Para repetir";
const PREFIXO_DO_ERRO = "ERRO:";
const MENSAGEM_GENERICA = "A análise parou com erro.";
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
    const avisos = separarAvisos(nova.linhas ?? [], new Set(nova.avisos));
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
      trocar(peca.detalhe, (avisos.get(passo.nome) ?? []).map((a) => h("p", { class: "ajuda" }, escreverAviso(a))),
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

/** Avisos por passo. O servidor já tirou de `avisos` as linhas ">>>" que só informam. */
function separarAvisos(linhas, avisos) {
  const porPasso = new Map();
  let passo = null;
  for (const linha of linhas) {
    const cabeca = linha.match(/^=== (.+?)(?:: pulada.*)? ===$/);
    if (cabeca) passo = cabeca[1];
    else if (avisos.has(limparAviso(linha))) porPasso.set(passo, [...(porPasso.get(passo) ?? []), limparAviso(linha)]);
  }
  return porPasso;
}

/** O texto da linha como o servidor o guarda em `avisos`. */
const limparAviso = (linha) => linha.trim().replace(/^\[AVISO\] /, "");
const escreverAviso = (aviso) => aviso.replace(/^>>>\s*/, "").replace(/^aviso:\s*/i, "");

/** A frase do erro, o que fazer e as últimas linhas do registro do passo. */
function explicarFalha(tarefa, passo) {
  const frase = h("p", { class: "erro-da-acao" }, passo.mensagem ?? "Este passo parou com erro.");
  const naoRodou = tarefa.passos.some((p) => p.situacao === "nao_rodou");
  const elemento = h("div", { class: "detalhe-do-passo" }, frase,
    h("p", null, naoRodou ? "Os passos seguintes não rodaram. " : "Os outros passos terminaram e podem ser lidos. ",
      passo.nome === CHECAGEM ? [h("a", { href: endereco("ambiente") }, "Ver o que falta no Ambiente"), "."]
        : passo.analise && !naoRodou ? ["Depois de corrigir, rode só esta análise na ", h("a", { href: enderecoDe(tarefa, passo.analise) }, "tela dela"), "."] : "Depois de corrigir, rode de novo."));
  const mostrar = (linhas) => {
    const uteis = tirarRastro(linhas);
    if (!uteis.length) return;
    if (!passo.mensagem || passo.mensagem.startsWith(MENSAGEM_GENERICA)) frase.textContent = acharFrase(uteis) ?? frase.textContent;
    elemento.append(h("details", { class: "recolhido" }, h("summary", null, "Fim do registro"),
      h("pre", { class: "registro", tabindex: "0" }, uteis.slice(-LINHAS_DO_FIM).join("\n"))));
  };
  // a checagem não tem arquivo próprio: o que ela disse está no registro da tarefa
  if (passo.nome === CHECAGEM) { mostrar(cortarPasso(tarefa.linhas ?? [], passo.nome)); return elemento; }
  const arquivo = `logs/${passo.nome.replaceAll(" ", "_").toLowerCase()}.log`;
  fetch(enderecoDoArquivo(tarefa.estudo, tarefa.rodada, arquivo, { versao: tarefa.id }))
    .then((resposta) => (resposta.ok ? resposta.text() : ""))
    .then((texto) => mostrar(texto.trim() ? texto.trimEnd().split("\n") : cortarPasso(tarefa.linhas ?? [], passo.nome)))
    .catch(() => { /* sem conexão: o aviso geral já aparece no alto */ });
  return elemento;
}

/** Linhas do registro da tarefa entre o título do passo e o do próximo. */
function cortarPasso(linhas, nome) {
  const inicio = linhas.findIndex((linha) => linha.startsWith(`=== ${nome} ===`));
  if (inicio < 0) return [];
  const resto = linhas.slice(inicio + 1);
  const fim = resto.findIndex((linha) => linha.startsWith("=== "));
  return (fim < 0 ? resto : resto.slice(0, fim)).filter((linha) => linha.trim());
}

/** A linha "ERRO:" do pipeline, ou a primeira que não é comando nem item recuado. */
function acharFrase(linhas) {
  const erro = linhas.findLast((linha) => linha.trim().startsWith(PREFIXO_DO_ERRO));
  return erro ? erro.trim().slice(PREFIXO_DO_ERRO.length).trim() : linhas.findLast((linha) => /^[A-ZÀ-Ú]/.test(linha))?.split(REPETIR)[0];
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
