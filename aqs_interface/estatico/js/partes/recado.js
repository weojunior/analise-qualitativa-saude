import { h } from "../dom.js";
import { botao } from "./acao.js";

/**
 * Recado de aviso, erro ou certo.
 * `tipo`: "aviso", "erro" ou "certo". `texto`: frase ou nós. `acoes`: botões e links.
 */
export function recado(tipo, texto, { titulo, acoes = [], aoFechar } = {}) {
  const elemento = h("div", { class: ["recado", tipo], role: tipo === "erro" ? "alert" : "status" },
    h("div", null, titulo && h("strong", null, titulo), texto && (typeof texto === "string" ? h("p", null, texto) : texto)));
  const fechar = aoFechar && botao("Fechar", { tipo: "discreto pequeno", aoClicar: () => { elemento.remove(); aoFechar(); } });
  if (acoes.length || fechar) elemento.append(h("div", { class: "acoes" }, acoes, fechar));
  return elemento;
}

/** Recado de erro com a frase do servidor, os problemas e "Tentar de novo". */
export function recadoDeErro(erro, tentarDeNovo) {
  // o servidor às vezes repete a frase do erro como único problema
  const problemas = (erro.problemas ?? []).filter((p) => p.mensagem !== erro.message);
  return recado("erro", [
    h("p", null, erro.message),
    problemas.length > 0 && h("ul", { class: "problemas" }, problemas.map((p) => h("li", null, frasearProblema(p)))),
  ], { acoes: tentarDeNovo ? [botao("Tentar de novo", { tipo: "pequeno", aoClicar: tentarDeNovo })] : [] });
}

/** "Linha 3. A palavra está vazia.", ou só a mensagem. */
export const frasearProblema = ({ linha, mensagem }) => (linha ? `Linha ${linha}. ${mensagem}` : mensagem);
