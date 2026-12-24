import { foiInterrompido } from "../api.js";
import { h } from "../dom.js";

/**
 * Botão que faz algo. Se `aoClicar` devolve uma promessa, o botão mostra
 * `emCurso`, não aceita outro clique e escreve o erro ao lado.
 */
export function botao(rotulo, { aoClicar, tipo = "", emCurso, aoFalhar, ...propriedades } = {}) {
  const elemento = h("button", { type: "button", class: ["botao", tipo], ...propriedades }, rotulo);
  elemento.addEventListener("click", async (evento) => {
    if (elemento.getAttribute("aria-busy") === "true") return;
    limparErro(elemento);
    const promessa = aoClicar?.(evento);
    if (!(promessa instanceof Promise)) return;
    const antes = [...elemento.childNodes];
    elemento.setAttribute("aria-busy", "true");
    if (emCurso) elemento.replaceChildren(emCurso);
    try {
      await promessa;
    } catch (erro) {
      if (!foiInterrompido(erro)) (aoFalhar ?? ((e) => mostrarErro(elemento, e)))(erro);
    } finally {
      elemento.removeAttribute("aria-busy");
      if (emCurso) elemento.replaceChildren(...antes);
    }
  });
  return elemento;
}

/** Link com cara de botão. */
export function botaoDeIr(rotulo, href, tipo = "") {
  return h("a", { class: ["botao", tipo], href }, rotulo);
}

/** Liga ou desliga um botão e escreve a razão no próprio botão e para o leitor de tela. */
export function desligar(elemento, razao) {
  elemento.disabled = Boolean(razao);
  if (razao) elemento.title = razao;
  else elemento.removeAttribute("title");
}

function limparErro(elemento) {
  const grupo = elemento.closest(".acoes") ?? elemento;
  if (grupo.nextElementSibling?.classList.contains("erro-da-acao")) grupo.nextElementSibling.remove();
}

function mostrarErro(elemento, erro) {
  limparErro(elemento);
  const grupo = elemento.closest(".acoes") ?? elemento;
  const problemas = erro.problemas?.map((p) => p.mensagem) ?? [];
  grupo.after(h("p", { class: "erro-da-acao", role: "alert" }, [erro.message, ...problemas].join(" ")));
}
