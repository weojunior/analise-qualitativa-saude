import assert from "node:assert/strict";
import test from "node:test";
import { acharBotao, copiado, esperar, modulo, naPagina } from "./dom.mjs";

const { blocoDaInterpretacao } = await import(modulo("partes/interpretacao.js"));
const { figura } = await import(modulo("partes/figura.js"));
const { leiturasSoltas } = await import(modulo("partes/molde.js"));
const { mudar } = await import(modulo("estado.js"));
mudar({ estudo: { id: "e1" }, rodada: { id: "r01" } });

const EXEMPLO = { frases: ["A classe 1 reúne 24 dos 71 trechos (34%).", "A classe 4 é a menor."], cautela: "Só 71 trechos." };

test("o bloco traz as frases, o cuidado e a origem do texto", () => {
  const bloco = blocoDaInterpretacao(EXEMPLO);
  const paragrafos = bloco.querySelectorAll("p").map((p) => p.textContent);
  assert.equal(bloco.querySelector("h2").textContent, "Interpretação");
  assert.equal(paragrafos[0], "A classe 1 reúne 24 dos 71 trechos (34%). A classe 4 é a menor.");
  assert.equal(paragrafos[1], "Cuidado: Só 71 trechos.");
  assert.equal(paragrafos[2], "Texto automático, feito por regras a partir dos números desta rodada. Confira nas falas antes de usar.");
});

test("sem o campo, ou sem frase, nada aparece", () => {
  for (const vazio of [undefined, null, {}, { frases: [], cautela: null }]) assert.equal(blocoDaInterpretacao(vazio), null);
});

test("sem cuidado não sobra linha vazia", () => {
  assert.equal(blocoDaInterpretacao({ ...EXEMPLO, cautela: null }).querySelector(".cautela"), null);
});

test("palavra do corpus com sinal de HTML entra como texto", () => {
  const bloco = blocoDaInterpretacao({ frases: ["Reúne <b>dor</b>."], cautela: null });
  assert.equal(bloco.querySelector("b"), null);
  assert.match(bloco.textContent, /Reúne <b>dor<\/b>\./);
});

test("Copiar leva as frases e o cuidado", async () => {
  const pagina = naPagina(blocoDaInterpretacao(EXEMPLO));
  acharBotao(pagina, "Copiar").click();
  await esperar();
  assert.equal(copiado.at(-1), "A classe 1 reúne 24 dos 71 trechos (34%). A classe 4 é a menor. Só 71 trechos.");
});

const FICHA = { titulo: "Dendrograma", descricao: "Olhe quais classes se separaram primeiro.", arquivo: "chd/d.png" };
const legenda = (ficha) => figura(ficha).querySelector("figcaption").textContent;

test("a leitura da figura toma o lugar da frase fixa, que passa para Como ler", () => {
  const lida = { ...FICHA, interpretacao: ["As classes 1 e 2 se separam por último."] };
  assert.equal(legenda(lida), "As classes 1 e 2 se separam por último.");
  const base = { como_ler: [], tabelas: [], paginas: [] };
  assert.deepEqual(leiturasSoltas({ ...base, figuras: [lida] }), [FICHA.descricao]);
});

test("figura sem leitura fica com a frase fixa, sem repetir em Como ler", () => {
  for (const ficha of [FICHA, { ...FICHA, interpretacao: [] }]) {
    assert.equal(legenda(ficha), FICHA.descricao);
    assert.deepEqual(leiturasSoltas({ como_ler: [FICHA.descricao], tabelas: [], paginas: [], figuras: [ficha] }), []);
  }
});
