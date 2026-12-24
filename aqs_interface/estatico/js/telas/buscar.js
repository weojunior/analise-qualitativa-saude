import { pedir, rota } from "../api.js";
import { h, novoId, trocar } from "../dom.js";
import { estado, situacaoDe } from "../estado.js";
import { comparar, numero, plural } from "../formato.js";
import { botao, botaoDeIr } from "../partes/acao.js";
import { concordancia, linhaParaCopiar, MAIOR_JANELA_ALINHADA } from "../partes/concordancia.js";
import { contarEscritas } from "../partes/contexto.js";
import { botaoDeCopiar } from "../partes/copiar.js";
import { preencher } from "../partes/esqueleto.js";
import { recado } from "../partes/recado.js";
import { topoDaTela } from "../partes/topo.js";
import { endereco, guardarNaBusca } from "../rotas.js";

export const titulo = "Buscar no texto";
const MODOS = [["lemma", "pela forma do dicionário"], ["exact", "exatamente como escrita"], ["regex", "expressão regular"]];
const JANELAS = [4, 6, 8, 12, 20];
const JANELA = "8";
const MAXIMO_DE_ATALHOS = 8;
const ORDENS = {
  texto: ["ordem do texto", null],
  antes: ["palavra anterior", (l) => l.esquerda.split(/\s+/).at(-1) ?? ""],
  depois: ["palavra seguinte", (l) => l.direita.split(/\s+/)[0] ?? ""],
};
/** Buscas desta sessão, por estudo. Ficam só na memória da página. */
const feitas = new Map();

/** Procura uma palavra no corpus e mostra cada ocorrência no contexto. */
export async function mostrar({ alvo, sinal, busca }) {
  const chave = estado.estudo.id;
  const consulta = h("input", { type: "search", name: "consulta", value: busca.get("q") ?? "", autocomplete: "off", spellcheck: "false", autocapitalize: "off", enterkeyhint: "search" });
  const modo = campoDeEscolha("Procurar", MODOS, busca.get("modo") ?? "lemma");
  const janela = campoDeEscolha("Palavras de cada lado", JANELAS.map((n) => [String(n), n > MAIOR_JANELA_ALINHADA ? `${n}, em texto corrido` : String(n)]), busca.get("lados") ?? JANELA);
  const atalhos = h("div", { class: "atalhos" });
  const resultado = h("div", { class: "resultado-da-busca" });
  let pedido = null;

  async function buscar() {
    const q = consulta.value.trim();
    if (!q) { consulta.focus(); return; }
    pedido?.abort();
    pedido = new AbortController();
    const meu = pedido.signal;
    const opcoes = { consulta: q, modo: modo.campo.value, janela: Number(janela.campo.value) };
    guardarNaBusca({ q, modo: opcoes.modo === "lemma" ? "" : opcoes.modo, lados: janela.campo.value === JANELA ? "" : janela.campo.value });
    lembrar(opcoes);
    resultado.setAttribute("aria-busy", "true");
    await preencher(resultado, async () => {
      const { estudo, rodada } = estado;
      const resposta = await pedir(rota`/api/estudos/${estudo.id}/rodadas/${rodada.id}/buscar`, { corpo: opcoes, sinal: meu });
      return resposta.total ? mostrarAchados(resposta) : semAchado(opcoes, () => { modo.campo.value = "lemma"; return buscar(); });
    }, { forma: "linhas", sinal: meu });
    if (!meu.aborted) resultado.removeAttribute("aria-busy");
  }
  function lembrar(opcoes) {
    const antigas = (feitas.get(chave) ?? []).filter((f) => f.consulta !== opcoes.consulta || f.modo !== opcoes.modo);
    feitas.set(chave, [opcoes, ...antigas].slice(0, MAXIMO_DE_ATALHOS));
    desenharAtalhos();
  }
  function desenharAtalhos() {
    const lista = feitas.get(chave) ?? [];
    trocar(atalhos, lista.length > 1 && [h("span", { class: "ajuda" }, "Buscas desta sessão"), lista.map((f) => botao(f.consulta, {
      tipo: "discreto pequeno", title: MODOS.find(([m]) => m === f.modo)[1],
      aoClicar: () => { consulta.value = f.consulta; modo.campo.value = f.modo; buscar(); consulta.focus(); },
    }))]);
  }

  const id = novoId("consulta");
  consulta.id = id;
  const formulario = h("form", { class: "busca", role: "search", onsubmit: (evento) => { evento.preventDefault(); buscar(); } },
    h("div", { class: "campo" }, h("label", { for: id }, "Palavra ou expressão"),
      h("div", { class: "campo-com-botao" }, consulta, h("button", { type: "submit", class: "botao principal-acao" }, "Buscar"))),
    modo.elemento, janela.elemento, atalhos);
  for (const { campo } of [modo, janela]) campo.addEventListener("change", () => { if (consulta.value.trim()) buscar(); });
  sinal.addEventListener("abort", () => pedido?.abort(), { once: true });

  const topo = topoDaTela({ titulo, resumo: "Cada ocorrência aparece com as palavras em volta e o documento de onde veio." });
  if (situacaoDe("prepare") === "nao_rodada") {
    trocar(alvo, topo, recado("aviso", "A busca lê o corpus preparado, e esta rodada ainda não foi preparada.", { acoes: [botaoDeIr("Preparar em Calibrar", endereco("calibrar"), "pequeno")] }));
    return;
  }
  trocar(alvo, topo, formulario, resultado);
  desenharAtalhos();
  consulta.focus({ preventScroll: true });
  if (consulta.value) await buscar();
}

function campoDeEscolha(rotulo, opcoes, escolhido) {
  const id = novoId("campo");
  const campo = h("select", { id }, opcoes.map(([valor, nome]) => h("option", { value: valor, selected: valor === escolhido }, nome)));
  return { campo, elemento: h("div", { class: "campo" }, h("label", { for: id }, rotulo), campo) };
}

function mostrarAchados({ consulta, total, documentos, linhas, janela }) {
  const lista = h("div");
  const conta = h("p", { class: "conta", role: "status" });
  const ordem = campoDeEscolha("Ordenar por", Object.entries(ORDENS).map(([valor, [nome]]) => [valor, nome]), "texto");
  const grupos = listarGrupos(linhas);
  const idDoFiltro = novoId("filtro");
  const filtro = h("select", { id: idDoFiltro }, h("option", { value: "" }, "todo o corpus"),
    grupos.map(([variavel, valores]) => h("optgroup", { label: variavel.replaceAll("_", " ") },
      valores.map(([valor, n]) => h("option", { value: JSON.stringify([variavel, valor]) }, `${valor} (${numero(n)})`)))));
  let vistas = linhas;
  const cortada = total > linhas.length;

  function desenhar() {
    const [variavel, valor] = filtro.value ? JSON.parse(filtro.value) : [];
    vistas = variavel ? linhas.filter((l) => l.variaveis[variavel] === valor) : linhas;
    const chave = ORDENS[ordem.campo.value][1];
    if (chave) vistas = [...vistas].sort((a, b) => comparar(chave(a), chave(b)));
    const emQuantos = variavel ? new Set(vistas.map((l) => l.uci_id)).size : documentos;
    conta.textContent = `${plural(variavel ? vistas.length : total, "vez", "vezes")} em ${plural(emQuantos, "documento", "documentos")}`;
    trocar(lista, concordancia(vistas, { janela, rotulo: `Ocorrências de ${consulta}` }));
  }
  ordem.campo.addEventListener("change", desenhar);
  filtro.addEventListener("change", desenhar);
  desenhar();
  return [
    h("div", { class: "barra-da-busca" },
      h("div", null, conta, h("p", { class: "ajuda" }, `No texto: ${contarEscritas(linhas)}.`)),
      ordem.elemento,
      grupos.length > 0 && h("div", { class: "campo" }, h("label", { for: idDoFiltro }, "Mostrar"), filtro),
      botaoDeCopiar("Copiar os trechos", () => vistas.map(linhaParaCopiar).join("\n"), "")),
    cortada && h("p", { class: "ajuda" }, `Aqui estão as primeiras ${numero(linhas.length)}. A ordem, o filtro e a cópia valem só para elas.`),
    lista,
  ];
}

/** Variáveis e valores presentes nos achados. A variável de um valor só não filtra nada. */
function listarGrupos(linhas) {
  const grupos = new Map();
  for (const { variaveis } of linhas) {
    for (const [variavel, valor] of Object.entries(variaveis)) {
      if (!valor) continue;
      if (!grupos.has(variavel)) grupos.set(variavel, new Map());
      grupos.get(variavel).set(valor, (grupos.get(variavel).get(valor) ?? 0) + 1);
    }
  }
  return [...grupos].filter(([, valores]) => valores.size > 1).map(([variavel, valores]) => [variavel, [...valores].sort(([a], [b]) => comparar(a, b))]);
}

function semAchado({ consulta, modo }, pelaForma) {
  const conselho = { lemma: "Confira o acento, ou procure exatamente como foi escrita.", exact: "Confira o acento ou busque pela forma do dicionário.", regex: "Confira a expressão regular." }[modo];
  return h("div", { class: "sem-achado", role: "status" }, h("p", null, `Nenhuma ocorrência de ${consulta}. ${conselho}`),
    modo !== "lemma" && botao("Buscar pela forma do dicionário", { aoClicar: () => { pelaForma(); } }));
}
