import assert from "node:assert/strict";
import test from "node:test";
import { acharBotao, copiado, esperar, modulo, naPagina, pedidos, responderCom } from "./dom.mjs";

const { guardaDeNomes } = await import(modulo("partes/nomes.js"));
const { estado, mudar } = await import(modulo("estado.js"));

const CLASSES = [{ classe: 1, nome: "", nota: "" }, { classe: 2, nome: "Efeitos do remédio", nota: "" }];
const RECUSA = { status: 409, dados: { erro: "As classes mudaram depois que esta tela abriu. Recarregue para ver as novas." } };
let rodadaNumero = 0;

/** Abre a guarda numa rodada só deste teste e a põe na página. */
function abrir(responder, { divisao = "abc123def456", rodada = `r${(rodadaNumero += 1)}`, recarregar = async () => {}, antigos } = {}) {
  mudar({ estudo: { id: "e1" }, rodada: { id: rodada, editavel: true } });
  responderCom(responder);
  const guarda = guardaDeNomes(CLASSES, { sinal: new AbortController().signal, divisao, recarregar });
  const nomes = CLASSES.map((c) => guarda.campoDoNome(c));
  const recadoAntigo = guarda.recadoDosAntigos(antigos);
  return { rodada, recadoAntigo, pagina: naPagina(guarda.lugarDoPerdido, recadoAntigo, nomes), campo: (n) => nomes[n - 1].querySelector("textarea"), situacao: (n) => nomes[n - 1].querySelector(".situacao-do-campo").textContent };
}
const aceitar = () => ({ dados: { id: estado.rodada.id, editavel: true } });
function digitar(campo, texto, { sair = true } = {}) {
  campo.value = texto;
  campo.dispatchEvent(new Event("input"));
  if (sair) campo.blur();
}

test("o nome vai com a divisão que a tela desenhou", async () => {
  const tela = abrir(aceitar);
  digitar(tela.campo(1), "  Comer  no hospital ");
  await esperar();
  assert.deepEqual(pedidos[0].corpo, { divisao: "abc123def456", nomes_classes: { 1: { nome: "Comer no hospital", nota: "" }, 2: { nome: "Efeitos do remédio", nota: "" } } });
  assert.equal(tela.situacao(1), "salvo");
});

test("sem divisão na resposta, o pedido sai como antes", async () => {
  const tela = abrir(aceitar, { divisao: null });
  digitar(tela.campo(1), "Comer");
  await esperar();
  assert.equal("divisao" in pedidos[0].corpo, false);
});

test("o nome se grava sozinho, sem sair do campo", async () => {
  const tela = abrir(aceitar);
  digitar(tela.campo(1), "Comer", { sair: false });
  assert.equal(pedidos.length, 0);
  await esperar(900);
  assert.equal(pedidos.length, 1);
});

test("com texto por gravar, recarregar a página pede confirmação", async () => {
  const tela = abrir(aceitar);
  const sair = () => { const evento = new Event("beforeunload", { cancelable: true }); dispatchEvent(evento); return evento.defaultPrevented; };
  assert.equal(sair(), false);
  digitar(tela.campo(1), "Comer", { sair: false });
  assert.equal(sair(), true);
  await esperar();
  assert.equal(sair(), false);
});

test("se as classes mudaram, a tela mostra o que foi escrito e oferece recarregar", async () => {
  let recarregou = 0;
  const tela = abrir(() => RECUSA, { recarregar: async () => { recarregou += 1; } });
  digitar(tela.campo(1), "Comer no hospital");
  await esperar();
  const recado = tela.pagina.querySelector(".recado");
  assert.equal(recado.getAttribute("role"), "alert");
  assert.match(recado.textContent, /As classes mudaram depois que esta tela abriu/);
  assert.match(recado.textContent, /Nome da classe 1: Comer no hospital/);
  acharBotao(recado, "Copiar o que escrevi").click();
  await esperar();
  assert.equal(copiado.at(-1), "Nome da classe 1: Comer no hospital");

  digitar(tela.campo(2), "Outro nome");
  await esperar();
  assert.equal(pedidos.length, 1, "não insiste em gravar na divisão errada");
  assert.match(recado.textContent, /Nome da classe 2: Outro nome/);

  acharBotao(recado, "Recarregar as classes").click();
  await esperar();
  assert.equal(recarregou, 1);
  const depois = abrir(aceitar, { rodada: tela.rodada });
  assert.match(depois.pagina.querySelector(".recado").textContent, /O que você escreveu e não foi salvo.*Comer no hospital.*Outro nome/s);
  acharBotao(depois.pagina, "Dispensar").click();
  await esperar();
  assert.equal(depois.pagina.querySelector(".recado"), null);
});

test("falha de rede não perde o texto: a gravação seguinte leva os dois", async () => {
  let falhar = true;
  const tela = abrir(() => (falhar ? { status: 500, dados: { erro: "Disco cheio." } } : aceitar()));
  digitar(tela.campo(1), "Comer");
  await esperar();
  assert.equal(tela.situacao(1), "Não salvou. Disco cheio.");
  falhar = false;
  digitar(tela.campo(2), "Remédio");
  await esperar();
  assert.equal(tela.situacao(1), "salvo");
  assert.equal(tela.situacao(2), "salvo");
});

const ANTIGOS = { 1: { nome: "Comer no hospital", nota: "" }, 3: { nome: "Cuidado", nota: "" } };
const abrirLista = (recado) => { const d = recado.querySelector("details"); d.open = true; d.dispatchEvent(new Event("toggle")); return recado.querySelectorAll("li"); };

test("os nomes antigos continuam depois de um nome novo, com Usar este nome em cada um", async () => {
  const tela = abrir(aceitar, { antigos: ANTIGOS });
  digitar(tela.campo(1), "Nome novo");
  await esperar();
  assert.ok(tela.recadoAntigo.isConnected);
  const itens = abrirLista(tela.recadoAntigo);
  assert.equal(itens.length, 2);
  for (const item of itens) {
    acharBotao(item, "Usar este nome").click();
    assert.match(item.textContent, /Escolha a classe antes/);
  }
});

test("Usar este nome põe no campo vazio e não troca o que já tem", async () => {
  const tela = abrir(aceitar, { antigos: ANTIGOS });
  const [item] = abrirLista(tela.recadoAntigo);
  const usar = (classe) => {
    const destino = item.querySelector("select");
    destino.value = String(classe);
    acharBotao(item, "Usar este nome").click();
  };
  usar(2);
  assert.equal(tela.campo(2).value, "Efeitos do remédio");
  assert.match(item.textContent, /A classe 2 já tem um nome/);
  usar(1);
  await esperar();
  assert.equal(tela.campo(1).value, "Comer no hospital");
  assert.equal(pedidos.at(-1).corpo.nomes_classes[1].nome, "Comer no hospital");
});

test("Dispensar avisa o servidor e tira o recado", async () => {
  const tela = abrir(aceitar, { antigos: ANTIGOS });
  acharBotao(tela.recadoAntigo, "Dispensar").click();
  await esperar();
  assert.deepEqual(pedidos.at(-1).corpo, { dispensar_nomes_antigos: true });
  assert.equal(tela.recadoAntigo.isConnected, false);
});

test("sem nomes antigos não há recado", () => {
  for (const antigos of [undefined, {}]) assert.equal(abrir(aceitar, { antigos }).recadoAntigo, null);
});
