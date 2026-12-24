import { h, trocar } from "../dom.js";
import { comparar, numero } from "../formato.js";
import { botao } from "./acao.js";
import { botaoDeCopiar } from "./copiar.js";

const PASSO = 100;

/**
 * Tabela que ordena ao clicar na coluna, mostra 100 linhas por vez e copia para planilha.
 * `colunas`: `[{titulo, numero?, casas?, valor: (linha) => texto ou número, celula?: (linha) => nó, classe?}]`.
 * `ordem`: `{coluna, sentido: "asc" ou "desc"}` ou null para a ordem recebida.
 * Devolve `{elemento, trocarLinhas(linhas)}`.
 */
export function tabela({ legenda, colunas, linhas, ordem = null, passo = PASSO, copiavel = true, alta = false }) {
  let atuais = linhas;
  let vistas = passo;
  const corpo = h("tbody");
  const cabecas = colunas.map((coluna, i) => h("th", { scope: "col", class: coluna.numero && "num" },
    h("button", { type: "button", class: "ordenar", onclick: () => ordenar(i) }, coluna.titulo)));
  const mais = botao("Mostrar mais", { tipo: "pequeno", aoClicar: () => { vistas += passo; desenhar(); } });
  const conta = h("span", { class: "ajuda", role: "status" });
  const copia = copiavel && botaoDeCopiar("Copiar tabela", () => paraPlanilha(colunas, arrumar()));
  const elemento = h("div", { class: "bloco-de-tabela" },
    h("div", { class: ["tabela-rolo", alta && "alta"], tabindex: "0", role: "region", "aria-label": legenda },
      h("table", null, h("caption", { class: "so-leitor" }, legenda), h("thead", null, h("tr", null, cabecas)), corpo)),
    h("div", { class: "acoes pe-da-tabela" }, mais, copia, conta));

  function arrumar() {
    if (!ordem) return atuais;
    const { valor, numero: eNumero } = colunas[ordem.coluna];
    const vezes = ordem.sentido === "desc" ? -1 : 1;
    return [...atuais].sort((a, b) => {
      const [x, y] = [valor(a), valor(b)];
      const vazioX = x === "" || x === null || x === undefined;
      const vazioY = y === "" || y === null || y === undefined;
      if (vazioX || vazioY) return Number(vazioX) - Number(vazioY);
      return vezes * (eNumero ? Number(x) - Number(y) : comparar(String(x), String(y)));
    });
  }
  function ordenar(i) {
    const inverter = ordem?.coluna === i && ordem.sentido === (colunas[i].numero ? "desc" : "asc");
    const primeiro = colunas[i].numero ? "desc" : "asc";
    ordem = { coluna: i, sentido: inverter ? (primeiro === "asc" ? "desc" : "asc") : primeiro };
    desenhar();
  }
  function desenhar() {
    const arrumadas = arrumar();
    trocar(corpo, arrumadas.slice(0, vistas).map((linha) => h("tr", null, colunas.map((c) => celula(c, linha)))));
    cabecas.forEach((cabeca, i) => {
      if (ordem?.coluna === i) cabeca.setAttribute("aria-sort", ordem.sentido === "asc" ? "ascending" : "descending");
      else cabeca.removeAttribute("aria-sort");
    });
    mais.hidden = arrumadas.length <= vistas;
    conta.textContent = arrumadas.length > vistas ? `${numero(vistas)} de ${numero(arrumadas.length)} linhas` : "";
  }
  desenhar();
  return { elemento, trocarLinhas(novas) { atuais = novas; vistas = passo; desenhar(); } };
}

/** Colunas para `tabela`, a partir da resposta da rota `tabela` (`colunas`, `tipos`, `linhas`). */
export function colunasDaRota({ colunas, tipos, linhas }, { titulos = {} } = {}) {
  return colunas.map((nome, i) => {
    const eNumero = tipos[i] === "numero";
    const casas = eNumero && linhas.some((l) => /[.eE]/.test(l[i])) ? 2 : 0;
    return { titulo: titulos[nome] ?? nome, numero: eNumero, casas, valor: (linha) => linha[i] };
  });
}

function celula(coluna, linha) {
  const conteudo = coluna.celula ? coluna.celula(linha) : escreverValor(coluna, coluna.valor(linha));
  return h("td", { class: [coluna.numero && "num", coluna.classe] }, conteudo);
}

function escreverValor(coluna, valor) {
  if (valor === null || valor === undefined) return "";
  return coluna.numero && valor !== "" ? numero(valor, coluna.casas ?? 0) : valor;
}

function paraPlanilha(colunas, linhas) {
  const limpar = (v) => String(v ?? "").replace(/[\t\n\r]+/g, " ");
  const valor = (c, linha) => (c.numero ? limpar(c.valor(linha)).replace(".", ",") : limpar(c.valor(linha)));
  return [colunas.map((c) => limpar(c.titulo)), ...linhas.map((l) => colunas.map((c) => valor(c, l)))].map((l) => l.join("\t")).join("\n");
}
