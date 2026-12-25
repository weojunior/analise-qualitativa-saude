import { pedir, rota } from "../api.js";
import { h, trocar } from "../dom.js";
import { acharComando, estado, situacaoDe } from "../estado.js";
import { enumerar, numero } from "../formato.js";
import { endereco } from "../rotas.js";
import { rodar } from "../tarefas.js";
import { botao, botaoDeIr, desligar } from "./acao.js";
import { linhaDasCores, usaCores } from "./cores.js";
import { formularioDeOpcoes } from "./opcoes.js";
import { recado, recadoDeErro } from "./recado.js";
import { nomeCurto } from "./secoes.js";

const EM_CURSO = new Set(["rodando", "na_fila"]);

/** Diz se a análise está rodando ou na fila nesta rodada. */
export const emCurso = (id) => EM_CURSO.has(situacaoDe(id));

/** Opções com que a análise abre: as guardadas na rodada ou as do último resultado. */
export const valoresGuardados = (id, parametros = {}) => soAceitas(id, estado.rodada.opcoes?.[id] ?? parametros);

function soAceitas(id, valores) {
  const aceitas = new Set(acharComando(id).opcoes.map((o) => o.nome));
  return Object.fromEntries(Object.entries(valores).filter(([nome, valor]) => aceitas.has(nome) && valor !== null));
}

/** Só as opções guardadas que diferem do padrão, no formato que a rota de tarefa aceita. */
export const opcoesMudadas = (id, parametros) => foraDoPadrao(id, valoresGuardados(id, parametros));

/** As opções que fizeram o resultado da tela. As guardadas podem já ser as do próximo pedido. */
export function opcoesDoResultado(id, parametros) {
  const temAlguma = Object.keys(parametros ?? {}).length > 0;
  return temAlguma ? foraDoPadrao(id, soAceitas(id, parametros)) : opcoesMudadas(id);
}

function foraDoPadrao(id, valores) {
  const mudadas = acharComando(id).opcoes.filter((o) => o.nome in valores && valores[o.nome] !== o.padrao && valores[o.nome] !== "");
  return Object.fromEntries(mudadas.map((o) => [o.nome, valores[o.nome]]));
}

/** Roda de novo com as opções do resultado, ou com as guardadas, sem abrir o formulário. */
export const repetir = (id, parametros) => rodar(id, opcoesDoResultado(id, parametros));

/**
 * Opções da análise e o botão que roda. `aviso` é a consequência, dita antes do clique,
 * e `razao` desliga o botão. Na análise com figura, também as cores em uso e a troca delas.
 * Devolve `{elemento, ler(), focar()}`.
 */
export function painelDeRodar(id, { valores = {}, rotulo = "Rodar", aviso, razao, aoFechar, aoMudar, sinal } = {}) {
  const comando = acharComando(id);
  const formulario = formularioDeOpcoes(comando, valores, { aoMudar });
  const problemas = h("div");
  const acao = botao(rotulo, {
    tipo: "principal-acao", emCurso: "Enviando",
    aoClicar: async () => {
      trocar(problemas);
      if (!formulario.conferir()) return;
      try {
        await rodar(id, formulario.ler());
        aoFechar?.();
      } catch (erro) {
        const soltos = formulario.mostrarProblemas(erro.problemas ?? []);
        if (!erro.problemas?.length || soltos.length) trocar(problemas, recadoDeErro(Object.assign(erro, { problemas: soltos })));
      }
    },
  });
  desligar(acao, razao);
  const elemento = h("div", { class: "painel-de-rodar" },
    comando.opcoes.length > 0 && formulario.elemento,
    usaCores(id) && linhaDasCores({ sinal }),
    aviso && h("p", { class: "ajuda" }, aviso),
    problemas,
    h("div", { class: "acoes" }, acao, aoFechar && botao("Fechar as opções", { tipo: "discreto", aoClicar: aoFechar })));
  return {
    elemento, ler: formulario.ler,
    focar: () => (elemento.querySelector("input, select") ?? acao).focus(),
  };
}

const basesQueFaltam = (id) => acharComando(id).depende_de.filter((base) => base !== "prepare" && situacaoDe(base) !== "pronta");

/** Por que o botão de rodar fica desligado, ou null. O recado de `impedimento` traz o caminho. */
export function razaoParaEsperar(id) {
  if (situacaoDe("prepare") === "nao_rodada") return "Prepare o corpus antes.";
  const faltam = basesQueFaltam(id).map(nomeCurto);
  return faltam.length ? `Rode antes: ${enumerar(faltam)}.` : null;
}

/**
 * O que falta para a análise rodar, como recado com o caminho. Fica vazio quando
 * nada impede. `opcoes` são as que a tela mostra ao abrir.
 */
export function impedimento(id, opcoes, sinal) {
  const alvo = h("div", { class: "impedimento" });
  const comando = acharComando(id);
  if (!estado.rodada.editavel) {
    trocar(alvo, recado("aviso", "Esta rodada foi feita no terminal e a interface só lê. Para rodar esta análise, crie uma rodada nova a partir dela, na lista de rodadas."));
    return alvo;
  }
  if (situacaoDe("prepare") === "nao_rodada") {
    trocar(alvo, recado("aviso", "O corpus desta rodada ainda não foi preparado.", { acoes: [botaoDeIr("Preparar em Calibrar", endereco("calibrar"), "pequeno")] }));
    return alvo;
  }
  const faltam = basesQueFaltam(id);
  if (faltam.length) {
    trocar(alvo, recadoDaBase(faltam));
    return alvo;
  }
  if (comando.precisa_de_r === "sim") conferirR(alvo, sinal);
  pedir(rota`/api/estudos/${estado.estudo.id}/rodadas/${estado.rodada.id}/comando`, { corpo: { comando: id, opcoes }, sinal })
    .then((resposta) => { if (resposta.impedimento) trocar(alvo, recadoDoServidor(resposta.impedimento)); })
    // opção obrigatória ainda vazia: a conferência acontece ao rodar
    .catch(() => {});
  return alvo;
}

/** Análise que só roda com o R: diz o que falta nele e leva a Ambiente. */
async function conferirR(alvo, sinal) {
  const { itens } = await pedir("/api/ambiente", { sinal }).catch(() => ({ itens: [] }));
  const falhas = itens.filter((i) => i.grupo === "R" && i.nivel === "FALHA").map((i) => i.mensagem);
  if (falhas.length) alvo.append(recado("aviso", `Esta análise só roda com o R. ${falhas.join(" ")}`, { acoes: [botaoDeIr("Ver o ambiente", endereco("ambiente"), "pequeno")] }));
}

/**
 * Antes de refazer as classes num computador sem o R, avisa que a concordância já
 * medida não vai sair de novo. Fica vazio quando nada se perde.
 */
export function perdaDaConcordancia({ rand }, sinal) {
  const alvo = h("div", { class: "impedimento" });
  if (typeof rand !== "number") return alvo;
  pedir("/api/ambiente", { sinal }).then(({ itens, caminhos }) => {
    const pronto = caminhos?.rscripts?.ok && !itens.some((i) => i.grupo === "R" && i.nivel === "FALHA");
    if (pronto) return;
    trocar(alvo, recado("aviso", `O R ou os Rscripts do IRaMuTeQ não estão prontos neste computador. Refeita agora, a análise fica sem a concordância com o R, que hoje é ${numero(rand, 2)}.`, {
      acoes: [botaoDeIr("Ver o ambiente", endereco("ambiente"), "pequeno")],
    }));
  }).catch(() => {}); // sem a resposta, o painel funciona do mesmo jeito
  return alvo;
}

function recadoDaBase(faltam) {
  const nomes = faltam.map(nomeCurto);
  if (faltam.some(emCurso)) return recado("aviso", `Esta análise usa ${enumerar(nomes)}, que ainda está rodando.`);
  const velha = faltam.every((base) => situacaoDe(base) === "desatualizada");
  return recado("aviso", `Esta análise usa ${enumerar(nomes)}, que ${velha ? "está desatualizada" : "ainda não tem resultado"} nesta rodada.`, {
    acoes: faltam.map((base) => botao(`Rodar ${nomeCurto(base)}`, { tipo: "pequeno", emCurso: "Enviando", aoClicar: () => repetir(base, {}) })),
  });
}

function recadoDoServidor(frase) {
  const destino = /dicion|Rscript|\bR\b|Ambiente/.test(frase) ? botaoDeIr("Ver o ambiente", endereco("ambiente"), "pequeno")
    : /repar|lista/i.test(frase) ? botaoDeIr("Ir para Calibrar", endereco("calibrar"), "pequeno") : null;
  return recado("aviso", frase, { acoes: destino ? [destino] : [] });
}
