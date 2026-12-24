import { h, novoId, trocar } from "../dom.js";

/**
 * Abas no padrão ARIA, com setas, Home e End.
 * `itens`: `[{id, titulo: texto ou nó, contagem?, montar: () => nó}]`. O painel é
 * montado na primeira vez e fica guardado.
 * Devolve `{elemento, escolher(id), contar(id, n), remontar(id)}`.
 */
export function abas({ rotulo, itens, escolhida = itens[0].id, aoEscolher }) {
  const prefixo = novoId("aba");
  const pecas = new Map(itens.map((item) => {
    const contagem = h("span", { class: "contagem" });
    const aba = h("button", {
      type: "button", role: "tab", id: `${prefixo}-${item.id}`, "aria-controls": `${prefixo}-p-${item.id}`,
      onclick: () => escolher(item.id),
    }, item.titulo, contagem);
    const painel = h("div", { role: "tabpanel", id: `${prefixo}-p-${item.id}`, "aria-labelledby": `${prefixo}-${item.id}`, hidden: true });
    return [item.id, { item, aba, painel, contagem, montado: false }];
  }));
  const lista = h("div", { class: "escolha", role: "tablist", "aria-label": rotulo }, [...pecas.values()].map((p) => p.aba));
  lista.addEventListener("keydown", (evento) => {
    const ids = [...pecas.keys()];
    const onde = ids.indexOf(atual);
    const destino = { ArrowRight: onde + 1, ArrowLeft: onde - 1, Home: 0, End: ids.length - 1 }[evento.key];
    if (destino === undefined) return;
    evento.preventDefault();
    const id = ids[(destino + ids.length) % ids.length];
    escolher(id);
    pecas.get(id).aba.focus();
  });
  let atual = null;

  function montar(peca) {
    peca.montado = true;
    trocar(peca.painel, peca.item.montar());
  }
  function escolher(id) {
    if (id === atual || !pecas.has(id)) return;
    atual = id;
    for (const [outro, peca] of pecas) {
      const aberta = outro === id;
      peca.aba.setAttribute("aria-selected", String(aberta));
      peca.aba.tabIndex = aberta ? 0 : -1;
      peca.painel.hidden = !aberta;
      if (aberta && !peca.montado) montar(peca);
    }
    aoEscolher?.(id);
  }
  function contar(id, n) {
    pecas.get(id).contagem.textContent = n === null || n === undefined ? "" : String(n);
  }
  function remontar(id) {
    const peca = pecas.get(id);
    if (id === atual) montar(peca);
    else peca.montado = false;
  }
  for (const item of itens) contar(item.id, item.contagem);
  escolher(pecas.has(escolhida) ? escolhida : itens[0].id);
  return { elemento: h("div", { class: "abas" }, lista, [...pecas.values()].map((p) => p.painel)), escolher, contar, remontar };
}
