import { pedir, rota } from "../api.js";
import { h, trocar } from "../dom.js";
import { estado } from "../estado.js";
import { botaoDeCopiar } from "./copiar.js";
import { recadoDeErro } from "./recado.js";

/**
 * "Comando no terminal", recolhido. `lerPedido()` devolve `{comando, opcoes}`
 * na hora de abrir. Devolve o `details`, com `atualizar()` para quando as opções mudam.
 */
export function comandoDoTerminal(lerPedido) {
  const corpo = h("div", { class: "terminal" });
  const elemento = h("details", { class: "recolhido" }, h("summary", null, "Comando no terminal"), corpo);
  let vez = 0;
  const atualizar = async () => {
    if (!elemento.open) return;
    const minha = ++vez;
    try {
      const { estudo, rodada } = estado;
      const resposta = await pedir(rota`/api/estudos/${estudo.id}/rodadas/${rodada.id}/comando`, { corpo: lerPedido() });
      if (minha !== vez) return;
      trocar(corpo,
        h("p", null, "Faz o mesmo que o botão, fora desta página."),
        h("pre", { class: "registro", tabindex: "0" }, resposta.comando_terminal),
        h("div", { class: "acoes" }, botaoDeCopiar("Copiar", () => resposta.comando_terminal)),
        resposta.impedimento && h("p", { class: "ajuda" }, resposta.impedimento));
    } catch (erro) {
      if (minha === vez) trocar(corpo, recadoDeErro(erro));
    }
  };
  elemento.addEventListener("toggle", atualizar);
  return Object.assign(elemento, { atualizar });
}
