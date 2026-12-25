import { h } from "../dom.js";
import { numero } from "../formato.js";

const BARRAS = [["dor", 100], ["família", 72], ["comida", 48], ["sono", 26]];
const SENTIDOS = [["casa", 90], ["apoio", 55], ["exame", -40], ["fila", -75]];
const LINHAS_DO_CALOR = [["fome", [4, 2, 0, 1, 3]], ["medo", [0, 1, 3, 4, 2]]];
const TAMANHOS_NA_NUVEM = [1.9, 1.5, 1.3, 1.15, 1];
const PALAVRAS = ["comer", "casa", "medo", "dor", "sono", "mãe", "fome", "apoio", "fila", "exame"];

/**
 * Exemplo inventado das figuras, na folha branca, com as cores escolhidas. `derivada` é o que o
 * servidor conta a partir delas: os tons do mapa de calor, os contornos e a tinta das letras.
 */
export function previaDasCores(escolha, { intensidade, contorno, tinta }) {
  return h("figure", { class: "folha-da-previa", role: "img", "aria-label": "Exemplo das figuras com as cores escolhidas" },
    quadro("Barras", BARRAS.map(([palavra, valor]) => linha(palavra, h("span", { class: ["barra-da-previa", contorno.principal && "com-contorno"], variaveis: { "--cor": escolha.principal, "--v": valor / 100 } })))),
    quadro("Mais e menos que o esperado", SENTIDOS.map(([palavra, valor]) => {
      const lado = valor > 0 ? "acima" : "abaixo";
      return linha(palavra, h("span", { class: "dois-sentidos" }, h("span", { class: ["barra-da-previa", lado, contorno[lado] && "com-contorno"], variaveis: { "--cor": escolha[lado], "--v": Math.abs(valor) / 100 } })));
    })),
    quadro("Mapa de calor", LINHAS_DO_CALOR.map(([palavra, valores]) => linha(palavra, h("span", { class: "linha-de-calor" }, valores.map((v) => h("span", { class: "celula-da-previa", variaveis: { "--cor": intensidade[v] } }))))),
      h("p", { class: "escala-do-calor" }, "menos", h("span", { class: "linha-de-calor" }, intensidade.map((cor) => h("span", { class: "celula-da-previa", variaveis: { "--cor": cor } }))), "mais")),
    quadro("Classes", h("div", { class: "faixa-da-previa" }, escolha.classes.map((cor, i) => h("span", { class: contorno.classes[i] && "com-contorno", variaveis: { "--cor": cor } }))),
      h("div", { class: "numeros-da-previa" }, escolha.classes.map((_, i) => h("span", null, numero(i + 1)))),
      h("p", { class: "nuvem-da-previa" }, PALAVRAS.map((palavra, i) => [i > 0 && " ", h("span", { class: tinta.classes[i] !== escolha.classes[i] && "letra-clara", variaveis: { "--cor": escolha.classes[i], "--corpo": TAMANHOS_NA_NUVEM[i % TAMANHOS_NA_NUVEM.length] } }, palavra)]))));
}

const quadro = (titulo, ...partes) => h("div", { class: "quadro-da-previa" }, h("p", { class: "titulo-do-quadro" }, titulo), partes);

const linha = (palavra, desenho) => h("div", { class: "linha-da-previa" }, h("span", null, palavra), desenho);
