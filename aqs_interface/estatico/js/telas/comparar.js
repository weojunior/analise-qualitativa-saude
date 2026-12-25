import { pedir, rota } from "../api.js";
import { h, novoId, trocar } from "../dom.js";
import { criarRodada, estado, nomeDaRodada, sugerirNome } from "../estado.js";
import { numero, plural, valorDoNumero } from "../formato.js";
import { botao } from "../partes/acao.js";
import { preencher } from "../partes/esqueleto.js";
import { recado } from "../partes/recado.js";
import { recolhido } from "../partes/recolhido.js";
import { secao, topoDaTela } from "../partes/topo.js";
import { endereco, guardarNaBusca, ir } from "../rotas.js";

export const titulo = "Comparar rodadas";
/** Nomes que as outras telas usam para o mesmo número. */
const ROTULOS = { rand: "Concordância com o R" };
const LISTAS = { stopwords: "Palavras tiradas", sinonimos: "Sinônimos", expressoes: "Expressões" };
const MAXIMO_A_VISTA = 60;
const MAXIMO_DO_NOME = "120";
const CASAS = { decimal: 2, percentual: 0, inteiro: 0 };

/** Duas rodadas lado a lado: primeiro o que a pessoa mudou, depois o que mudou no resultado. */
export async function mostrar({ alvo, sinal, busca }) {
  const { rodadas } = estado.estudo;
  const topo = topoDaTela({ titulo, resumo: "Veja o que a mudança de uma lista ou de uma opção fez com o resultado." });
  if (rodadas.length < 2) {
    trocar(alvo, topo, h("div", { class: "secao" },
      h("p", { class: "descricao" }, "Este estudo tem uma rodada só. Para testar outra lista de palavras ou outra opção sem perder a atual, crie uma rodada nova a partir dela. As duas ficam guardadas, e a comparação aparece aqui."),
      estado.rodada && novaRodada()));
    return;
  }
  const existe = (id) => rodadas.some((r) => r.id === id);
  const b = existe(busca.get("b")) ? busca.get("b") : estado.rodada.id;
  const antes = rodadas.findIndex((r) => r.id === b) - 1;
  const a = existe(busca.get("a")) ? busca.get("a") : (rodadas[antes] ?? rodadas.find((r) => r.id !== b)).id;
  const primeira = seletor("Rodada A", rodadas, a);
  const segunda = seletor("Rodada B", rodadas, b);
  const resultado = h("div", { class: "comparacao" });
  let pedido = null;

  async function comparar() {
    const [idA, idB] = [primeira.campo.value, segunda.campo.value];
    guardarNaBusca({ a: idA, b: idB });
    pedido?.abort();
    if (idA === idB) { trocar(resultado, h("p", { role: "status" }, "Escolha duas rodadas diferentes.")); return; }
    pedido = new AbortController();
    const meu = pedido.signal;
    await preencher(resultado, async () => {
      const caminho = `${rota`/api/estudos/${estado.estudo.id}/comparar`}?${new URLSearchParams({ rodadas: `${idA},${idB}` })}`;
      return mostrarComparacao(await pedir(caminho, { sinal: meu }), [idA, idB].map((id) => nomeDaRodada(rodadas.find((r) => r.id === id))));
    }, { forma: "linhas", sinal: meu });
  }
  for (const { campo } of [primeira, segunda]) campo.addEventListener("change", comparar);
  sinal.addEventListener("abort", () => pedido?.abort(), { once: true });
  trocar(alvo, topo, h("div", { class: "seletores" }, primeira.elemento, segunda.elemento), resultado);
  await comparar();
}

/** Cria ali mesmo a segunda rodada, com as listas e as opções da atual, e abre Calibrar nela. */
function novaRodada() {
  const { estudo, rodada } = estado;
  const id = novoId("nome");
  const campo = h("input", { type: "text", id, value: sugerirNome(estudo, rodada), maxlength: MAXIMO_DO_NOME, autocomplete: "off", "aria-describedby": `${id}-ajuda` });
  const criar = botao("Nova rodada", { tipo: "principal-acao", emCurso: "Criando", aoClicar: async () => {
    if (!campo.value.trim()) { campo.focus(); return; }
    const nova = await criarRodada(campo.value.trim(), rodada.id);
    ir(endereco("calibrar", { r: nova.id }));
  } });
  campo.addEventListener("keydown", (evento) => { if (evento.key === "Enter") criar.click(); });
  return h("div", { class: "campo rodada-nova" }, h("label", { for: id }, "Nome da rodada nova"),
    h("div", { class: "campo-com-botao" }, campo, criar), h("p", { class: "ajuda", id: `${id}-ajuda` }, `Copia as listas e as opções de ${nomeDaRodada(rodada)}.`),
    rodada.aviso_ao_derivar && recado("aviso", rodada.aviso_ao_derivar));
}

function seletor(rotulo, rodadas, escolhida) {
  const id = novoId("rodada");
  const campo = h("select", { id }, rodadas.map((r) => h("option", { value: r.id, selected: r.id === escolhida }, nomeDaRodada(r))));
  return { campo, elemento: h("div", { class: "campo" }, h("label", { for: id }, rotulo), campo) };
}

function mostrarComparacao({ numeros, opcoes, listas, formas }, nomes) {
  const mudadas = Object.entries(LISTAS).filter(([lista]) => listas[lista] && !listas[lista].iguais);
  const comValor = numeros.filter((n) => n.valores.some((v) => v !== null));
  return [
    secao("O que mudou nas listas e nas opções",
      !mudadas.length && !opcoes.length && h("p", null, "Nada. As duas rodadas usam as mesmas listas e as mesmas opções."),
      opcoes.length > 0 && tabelaDeDuas("Opções diferentes", nomes, opcoes.map((o) => ({ nome: `${o.rotulo}, em ${o.titulo}`, valores: o.valores.map(escreverOpcao) }))),
      mudadas.map(([lista, nome]) => (listas[lista].comparavel === false ? h("div", null, h("h3", null, nome), h("p", null, listas[lista].motivo)) : doisLados(nome, nomes, listas[lista].so_em_cada, "item", "itens")))),
    secao("O que mudou nos números",
      comValor.length
        ? tabelaDeDuas("Números das duas rodadas", nomes, comValor.map((n) => ({ nome: ROTULOS[n.chave] ?? n.rotulo, valores: n.valores.map((valor) => escreverNumero(valor, n.formato)), diferenca: escreverDiferenca(n) })), true)
        : h("p", null, "Nenhuma das duas tem resultado para comparar.")),
    secao("Formas que só existem em uma delas",
      formas.so_em_cada.some((l) => l.length)
        ? [h("p", { class: "ajuda" }, `${plural(formas.em_comum, "forma está", "formas estão")} nas duas.`), doisLados(null, nomes, formas.so_em_cada, "forma", "formas")]
        : h("p", null, formas.em_comum ? `Nenhuma. As ${numero(formas.em_comum)} formas são as mesmas.` : "Nenhuma das duas foi preparada.")),
  ];
}

function tabelaDeDuas(legenda, nomes, linhas, comDiferenca = false) {
  return h("div", { class: "tabela-rolo", tabindex: "0", role: "region", "aria-label": legenda },
    h("table", { class: "de-duas" }, h("caption", { class: "so-leitor" }, legenda),
      h("thead", null, h("tr", null, h("td"), nomes.map((n) => h("th", { scope: "col", class: "num" }, n)), comDiferenca && h("th", { scope: "col", class: "num" }, "diferença"))),
      h("tbody", null, linhas.map((l) => h("tr", null, h("th", { scope: "row" }, l.nome), l.valores.map((v) => h("td", { class: "num" }, v)), comDiferenca && h("td", { class: "num" }, l.diferenca))))));
}

function doisLados(nome, nomes, soEmCada, um, muitos) {
  return h("div", { class: "dois-lados" }, nome && h("h3", null, nome),
    soEmCada.map((itens, i) => h("div", null, h("p", { class: "ajuda" }, itens.length ? `Só em ${nomes[i]}: ${plural(itens.length, um, muitos)}` : `Só em ${nomes[i]}: nada`),
      itens.length > 0 && listaDePalavras(itens))));
}

function listaDePalavras(itens) {
  const lista = (parte) => h("ul", { class: "palavras-soltas" }, parte.map((p) => h("li", null, String(p).replace("→", "vira"))));
  const resto = itens.slice(MAXIMO_A_VISTA);
  return [lista(itens.slice(0, MAXIMO_A_VISTA)), resto.length > 0 && recolhido(`Mais ${numero(resto.length)}`, () => lista(resto))];
}

const escreverNumero = (valor, formato) => (valor === null || valor === undefined ? "sem dado" : valorDoNumero({ valor, formato }));

function escreverDiferenca({ valores: [a, b], formato }) {
  if (typeof a !== "number" || typeof b !== "number") return "";
  const casas = CASAS[formato] ?? 0;
  const texto = numero(Math.abs(b - a), casas);
  if (texto === numero(0, casas)) return "igual";
  return `${b > a ? "mais" : "menos"} ${texto}${formato === "percentual" ? " pontos" : ""}`;
}

/** Valor de uma opção. "não rodada" já vem escrito do servidor, para a análise que não existe na rodada. */
export function escreverOpcao(valor) {
  if (valor === true) return "sim";
  if (valor === false) return "não";
  return valor === null || valor === undefined || valor === "" ? "padrão" : String(valor).replace(".", ",");
}
