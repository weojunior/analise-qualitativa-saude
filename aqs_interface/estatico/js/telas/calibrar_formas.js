import { h, novoId, trocar } from "../dom.js";
import { comparar, numero, plural, simplificar } from "../formato.js";
import { botao } from "../partes/acao.js";
import { verOcorrencias } from "../partes/ocorrencias.js";

const PASSO = 100;
const COLUNAS = [["forma", "forma"], ["vezes", "vezes"], ["trechos", "trechos (UCE)"]];

/**
 * Tabela das formas da última preparação, com Tirar, Unir a e Ver no texto.
 * `razaoDaTrava()`: por que não dá para mudar agora, ou "". `aoFalhar(erro)`: mostra
 * o erro na tela, porque a linha é redesenhada antes de a resposta chegar.
 */
export function tabelaDeFormas({ listas, razaoDaTrava, aoFalhar }) {
  let formas = [];
  let maior = 1;
  let ordem = { coluna: "vezes", desce: true };
  let limite = PASSO;
  let ativa = null;
  let uniao = null;
  const sugestoes = h("datalist", { id: novoId("formas") });
  const procura = h("input", { type: "search", placeholder: "procurar forma", "aria-label": "Procurar forma", autocomplete: "off", spellcheck: "false" });
  const achadas = h("p", { class: "ajuda", role: "status" });
  const corpo = h("tbody");
  const cabecas = COLUNAS.map(([id, nome]) => h("th", { scope: "col", class: id !== "forma" && "num" },
    h("button", { type: "button", class: "ordenar", onclick: () => ordenarPor(id) }, nome)));
  const mais = botao(`Mostrar mais ${PASSO}`, { tipo: "discreto pequeno", aoClicar: () => { limite += PASSO; desenhar(); } });
  const elemento = h("div", { class: "bloco-de-tabela formas" },
    h("div", { class: "procura" }, procura, achadas),
    h("table", null,
      h("caption", { class: "so-leitor" }, "Formas na análise"),
      h("thead", null, h("tr", null, cabecas, h("th", { scope: "col" }, h("span", { class: "so-leitor" }, "Ações")))), corpo),
    h("div", { class: "acoes" }, mais),
    h("p", { class: "ajuda" }, "No teclado: setas mudam de linha, ", tecla("T"), " tira ou volta, ", tecla("U"), " une a outra forma, ",
      tecla("V"), " mostra no texto, ", tecla("/"), " vai para a procura."),
    sugestoes);

  procura.addEventListener("input", () => { limite = PASSO; desenhar(); });
  procura.addEventListener("keydown", (evento) => {
    if (evento.key !== "ArrowDown" && evento.key !== "Enter") return;
    evento.preventDefault();
    corpo.querySelector("tr[data-forma]")?.focus();
  });
  corpo.addEventListener("keydown", aoTeclar);
  corpo.addEventListener("focusin", (evento) => {
    const linha = evento.target.closest("tr[data-forma]");
    if (linha) ativar(linha);
  });

  function escolhidas() {
    const texto = simplificar(procura.value.trim());
    const lista = texto ? formas.filter((f) => simplificar(f.forma).includes(texto)) : [...formas];
    const sinal = ordem.desce ? -1 : 1;
    return lista.sort((a, b) => (ordem.coluna === "forma" ? sinal * comparar(a.forma, b.forma)
      : sinal * (a[ordem.coluna] - b[ordem.coluna]) || comparar(a.forma, b.forma)));
  }

  function desenhar() {
    const lista = escolhidas();
    const comFoco = corpo.contains(document.activeElement);
    if (!lista.some((f) => f.forma === ativa)) ativa = lista[0]?.forma ?? null;
    trocar(corpo, lista.slice(0, limite).map(montarLinha),
      lista.length === 0 && h("tr", null, h("td", { colspan: 4 }, `Nenhuma forma com "${procura.value.trim()}".`)));
    cabecas.forEach((th, i) => {
      if (COLUNAS[i][0] === ordem.coluna) th.setAttribute("aria-sort", ordem.desce ? "descending" : "ascending");
      else th.removeAttribute("aria-sort");
    });
    achadas.textContent = procura.value.trim() ? plural(lista.length, "forma", "formas") : "";
    mais.hidden = lista.length <= limite;
    if (comFoco) acharLinha(ativa)?.focus({ preventScroll: true });
  }

  /** Só redesenha as linhas que mudaram de estado, para o foco e a rolagem ficarem. */
  function atualizar() {
    for (const linha of corpo.querySelectorAll("tr[data-forma]")) {
      if (linha.dataset.estado !== chaveDoEstado(linha.dataset.forma)) redesenhar(linha.dataset.forma);
    }
  }

  function redesenhar(forma) {
    const antiga = acharLinha(forma);
    if (!antiga) return;
    const comFoco = antiga.contains(document.activeElement);
    const nova = montarLinha(formas.find((f) => f.forma === forma));
    antiga.replaceWith(nova);
    if (comFoco) nova.focus({ preventScroll: true });
  }

  function montarLinha(f) {
    const { tirada, destino } = lerEstado(f.forma);
    const saiu = tirada || destino;
    const trava = razaoDaTrava();
    const daLinha = { tipo: "discreto pequeno", tabindex: f.forma === ativa ? 0 : -1 };
    const daMudanca = { ...daLinha, disabled: Boolean(trava), title: trava || null };
    const linha = h("tr", {
      dados: { forma: f.forma, estado: chaveDoEstado(f.forma) }, class: saiu && "saiu", tabindex: f.forma === ativa ? 0 : -1,
    },
    h("th", { scope: "row" }, h("span", { class: "traco", variaveis: { "--v": f.vezes / maior } }, h("span", { class: "forma" }, f.forma)),
      saiu && h("small", null, destino ? `vai para ${destino}` : "sai")));
    // o campo entra no lugar dos números e dos botões, e a linha fica da mesma altura
    if (uniao === f.forma) {
      linha.append(h("td", { class: "lugar-da-uniao", colspan: COLUNAS.length }, montarUniao(f.forma)));
      return linha;
    }
    linha.append(h("td", { class: "num" }, numero(f.vezes)), h("td", { class: "num" }, numero(f.trechos)));
    linha.append(h("td", { class: "acoes-da-linha" }, h("div", null,
      saiu ? botao("Voltar", { ...daMudanca, aoFalhar, aoClicar: () => trocarForma(f.forma) }) : [
        botao("Tirar", { ...daMudanca, aoFalhar, aoClicar: () => trocarForma(f.forma) }),
        botao("Unir a", { ...daMudanca, aoClicar: () => abrirUniao(f.forma) })],
      botao("Ver no texto", { ...daLinha, "aria-label": `Ver no texto, ${f.forma}`, aoClicar: () => { verOcorrencias(f.forma, { abridor: acharLinha(f.forma) }); } }))));
    return linha;
  }

  function montarUniao(forma) {
    const erro = h("p", { class: "erro-da-acao", role: "alert", hidden: true });
    const campo = h("input", { type: "text", list: sugestoes.id, "aria-label": `Unir ${forma} a`, placeholder: "outra forma", autocomplete: "off", spellcheck: "false" });
    const fechar = () => { uniao = null; redesenhar(forma); acharLinha(forma)?.focus({ preventScroll: true }); };
    const unir = async () => {
      const destino = campo.value.trim().toLowerCase();
      if (!destino) { campo.focus(); return; }
      if (destino === forma) { mostrar("Escolha outra forma."); return; }
      uniao = null;
      try {
        await listas.incluir("sinonimos", [{ variante: forma, canonico: destino }], "formas");
        acharLinha(forma)?.focus({ preventScroll: true });
      } catch (falha) {
        uniao = forma;
        redesenhar(forma);
        aoFalhar(falha);
        const outroCampo = acharLinha(forma)?.querySelector("input");
        if (!outroCampo) return;
        outroCampo.value = destino;
        outroCampo.setAttribute("aria-invalid", "true");
        outroCampo.focus();
      }
    };
    const mostrar = (texto) => { erro.textContent = texto; erro.hidden = false; };
    campo.addEventListener("keydown", (evento) => {
      if (evento.key === "Enter") { evento.preventDefault(); unir(); }
      if (evento.key === "Escape") { evento.stopPropagation(); fechar(); }
    });
    return h("div", { class: "uniao" }, h("span", null, "unir a"), campo, botao("Unir", { tipo: "pequeno", aoClicar: () => { unir(); } }),
      botao("Cancelar", { tipo: "discreto pequeno", aoClicar: fechar }), erro);
  }

  function abrirUniao(forma) {
    const outra = uniao;
    uniao = forma;
    if (outra) redesenhar(outra);
    redesenhar(forma);
    acharLinha(forma)?.querySelector("input")?.focus();
  }

  function trocarForma(forma) {
    const { tirada, destino } = lerEstado(forma);
    if (tirada) return listas.mudar("stopwords", (itens) => itens.filter((i) => i.palavra !== forma), "formas");
    if (destino) return listas.mudar("sinonimos", (itens) => itens.filter((i) => i.variante !== forma), "formas");
    return listas.incluir("stopwords", [{ palavra: forma }], "formas");
  }

  function lerEstado(forma) {
    return {
      tirada: listas.ver("stopwords").itens.some((i) => i.palavra === forma),
      destino: listas.ver("sinonimos").itens.find((i) => i.variante === forma)?.canonico,
    };
  }
  const chaveDoEstado = (forma) => {
    const { tirada, destino } = lerEstado(forma);
    return `${tirada ? "tirada" : destino ?? ""}|${razaoDaTrava()}`;
  };
  const acharLinha = (forma) => [...corpo.children].find((l) => l.dataset.forma === forma);

  function ativar(linha) {
    if (linha.dataset.forma === ativa) return;
    const antes = acharLinha(ativa);
    ativa = linha.dataset.forma;
    for (const [l, indice] of [[antes, -1], [linha, 0]]) {
      if (!l) continue;
      l.tabIndex = indice;
      for (const b of l.querySelectorAll("button")) b.tabIndex = indice;
    }
  }

  function aoTeclar(evento) {
    const linha = evento.target.closest("tr[data-forma]");
    if (!linha || evento.target.matches("input") || evento.metaKey || evento.ctrlKey || evento.altKey) return;
    const vizinha = { ArrowDown: linha.nextElementSibling, ArrowUp: linha.previousElementSibling, Home: corpo.firstElementChild, End: corpo.lastElementChild };
    if (evento.key in vizinha) {
      evento.preventDefault();
      (vizinha[evento.key] ?? linha).focus();
      return;
    }
    const { forma } = linha.dataset;
    const letra = evento.key.toLowerCase();
    if (letra === "v") verOcorrencias(forma, { abridor: linha });
    else if ((letra === "t" || letra === "u") && razaoDaTrava()) return;
    else if (letra === "t") trocarForma(forma).catch(aoFalhar);
    else if (letra === "u" && !linha.classList.contains("saiu")) abrirUniao(forma);
    else return;
    evento.preventDefault();
  }

  function ordenarPor(coluna) {
    ordem = { coluna, desce: ordem.coluna === coluna ? !ordem.desce : coluna !== "forma" };
    desenhar();
  }

  return {
    elemento,
    atualizar,
    /** Troca as formas sem perder procura, ordem, linha ativa e rolagem. */
    trocarFormas(novas) {
      const lugar = escolhidas().findIndex((f) => f.forma === ativa);
      formas = novas;
      maior = Math.max(1, ...novas.map((f) => f.vezes));
      trocar(sugestoes, novas.map((f) => h("option", { value: f.forma })));
      if (!novas.some((f) => f.forma === ativa)) ativa = escolhidas()[Math.max(0, lugar)]?.forma ?? null;
      uniao = null;
      desenhar();
    },
  };
}

const tecla = (letra) => h("kbd", null, letra);
