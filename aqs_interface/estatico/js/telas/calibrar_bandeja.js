import { h, trocar } from "../dom.js";
import { estado } from "../estado.js";
import { data, enumerar, plural } from "../formato.js";
import { botao } from "../partes/acao.js";
import { NOME_NA_FRASE } from "./calibrar_dados.js";

const A_VISTA = 12;
const GRUPOS = [
  ["stopwords", "incluir", "Tirar", (i) => i.palavra],
  ["stopwords", "retirar", "Devolver", (i) => i.palavra],
  ["sinonimos", "incluir", "Unir", (i) => `${i.variante} a ${i.canonico}`],
  ["sinonimos", "retirar", "Separar", (i) => `${i.variante} de ${i.canonico}`],
  ["expressoes", "incluir", "Juntar numa expressão", (i) => i.expressao],
  ["expressoes", "retirar", "Desfazer a expressão", (i) => i.expressao],
];

/** O que muda na próxima preparação, com "Desfazer", e o que mudou na última. */
export function bandeja({ listas, mudancasDeOpcoes, desfazerOpcao, razaoDaTrava, aoFalhar, botaoDePreparar }) {
  const mudancas = h("div", { class: "mudancas" });
  const ultima = h("div", { class: "ultima" });
  const acoes = h("div", { class: "acoes" }, botaoDePreparar);
  const titulo = h("h2", { id: "titulo-da-bandeja", tabindex: "-1" });
  const elemento = h("aside", { class: "bandeja", "aria-labelledby": titulo.id }, titulo, mudancas, acoes, ultima);
  const abertos = new Set();

  function atualizar() {
    // sem ler a última preparação, toda palavra da lista pareceria nova
    const ilegivel = estado.rodada.preparacao.atual?.numeros === null;
    const grupos = ilegivel ? [] : GRUPOS.map(([lista, lado, titulo, escrever]) => montarGrupo(
      `${lista}-${lado}`, titulo, listas.ver(lista).pendentes[lado].map((item) => ({
        texto: escrever(item),
        desfazer: () => (lado === "incluir" ? listas.retirar(lista, item, "bandeja") : listas.incluir(lista, [item], "bandeja")),
      }))));
    if (!ilegivel) grupos.push(montarGrupo("opcoes", "Mudar nas opções", mudancasDeOpcoes().map((m) => ({ texto: m.texto, desfazer: () => desfazerOpcao(m.nome) }))));
    const cheios = grupos.filter(Boolean);
    const semLer = listas.ilegiveis().map((lista) => `n${NOME_NA_FRASE[lista]}`);
    const corpusMudou = estado.rodada.corpus_mudou && h("p", null, "O corpus mudou depois da última preparação.");
    const fechada = !estado.rodada.editavel || estado.rodada.congelada;
    titulo.textContent = fechada ? "Preparação desta rodada" : "Mudanças para a próxima preparação";
    mudancas.hidden = fechada && !cheios.length && !corpusMudou;
    const comFoco = [...mudancas.querySelectorAll("button")].indexOf(document.activeElement);
    trocar(mudancas, corpusMudou, semLer.length > 0 && h("p", { class: "ajuda" }, `Não dá para dizer o que mudou ${enumerar(semLer)}.`), cheios.length ? cheios : !corpusMudou && !semLer.length && h("p", { class: "ajuda" }, ilegivel ? "Não dá para dizer o que mudou desde a última preparação. A próxima usa as listas e as opções como estão agora." : "Nenhuma mudança. Tire ou una formas na tabela."));
    // a linha desfeita sai: o foco vai para a que ficou no lugar dela
    if (comFoco >= 0) ([...mudancas.querySelectorAll("button")].slice(0, comFoco + 1).at(-1) ?? titulo).focus();
    acoes.hidden = fechada || (!cheios.length && !corpusMudou && !ilegivel);
    trocar(ultima, contarUltima(estado.rodada.preparacao));
  }

  function montarGrupo(id, titulo, itens) {
    if (!itens.length) return null;
    const trava = razaoDaTrava();
    const cabem = abertos.has(id) ? itens : itens.slice(0, A_VISTA);
    return h("section", null, h("h3", null, titulo),
      h("ul", null, cabem.map((i) => h("li", null, h("span", null, i.texto),
        botao("Desfazer", { tipo: "discreto pequeno", disabled: Boolean(trava), title: trava || null, "aria-label": `Desfazer: ${titulo.toLowerCase()} ${i.texto}`, aoClicar: i.desfazer, aoFalhar })))),
      itens.length > cabem.length && botao(`Mostrar os ${itens.length}`, { tipo: "discreto pequeno", aoClicar: () => { abertos.add(id); atualizar(); } }));
  }

  return { elemento, atualizar };
}

function contarUltima({ atual, anterior, entraram = [], sairam = [] }) {
  if (!atual) return null;
  if (atual.danificado || !atual.numeros) return h("p", null, `Última preparação: ${data(atual.em)}. Os números dela não podem ser lidos.`);
  const antes = anterior && !anterior.danificado && anterior.numeros && `, antes ${anterior.numeros.n_active_forms}`;
  return [
    h("p", null, `Última preparação: ${data(atual.em)}. ${plural(atual.numeros.n_active_forms, "forma", "formas")}${antes || ""}.`),
    anterior?.danificado && h("p", null, "A preparação anterior está danificada, e não dá para comparar as duas."),
    sairam.length > 0 && h("p", null, `Saíram das 50 mais frequentes: ${enumerar(sairam)}.`),
    entraram.length > 0 && h("p", null, `Entraram nas 50 mais frequentes: ${enumerar(entraram)}.`),
  ];
}
