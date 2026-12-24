import { h } from "../dom.js";
import { botao } from "./acao.js";

let aberta = null;

/**
 * Gaveta à direita, uma por vez. Esc fecha e o foco volta para `abridor`.
 * Devolve `{elemento, corpo, fechar()}`. Some sozinha ao trocar de tela.
 */
export function abrirGaveta({ titulo, conteudo = [], abridor = document.activeElement }) {
  fecharGaveta(false);
  const corpo = h("div", { class: "corpo-da-gaveta" }, conteudo);
  const cabeca = h("h2", { id: "titulo-da-gaveta", tabindex: "-1" }, titulo);
  const elemento = h("dialog", { class: "gaveta", "aria-labelledby": "titulo-da-gaveta" },
    h("header", null, cabeca, botao("Fechar", { tipo: "discreto", aoClicar: () => fecharGaveta() })), corpo);
  document.body.append(elemento);
  elemento.show();
  cabeca.focus({ preventScroll: true });
  aberta = { elemento, abridor };
  return { elemento, corpo, fechar: fecharGaveta };
}

/** Fecha a gaveta aberta, se houver. */
export function fecharGaveta(devolverFoco = true) {
  if (!aberta) return;
  const { elemento, abridor } = aberta;
  aberta = null;
  elemento.close();
  elemento.remove();
  if (devolverFoco && abridor?.isConnected) abridor.focus({ preventScroll: true });
}

document.addEventListener("keydown", (evento) => {
  if (evento.key !== "Escape" || !aberta || document.querySelector("dialog:modal")) return;
  evento.preventDefault();
  fecharGaveta();
});
