import { h, novoId, trocar } from "../dom.js";
import { acharComando } from "../estado.js";
import { data } from "../formato.js";
import { listaDeArquivos, tabelaDoArquivo, tituloDoArquivo } from "./arquivos.js";
import { figurasDo, paginasDo } from "./molde.js";
import { recado } from "./recado.js";

/**
 * Corpo de quem não tem desenho próprio: variante escolhida, páginas, figuras e as
 * tabelas principais. Tabela com texto do corpus fica recolhida, embaixo, até a pessoa abrir.
 * `semTitulo` tira o título de cada figura, para quem já tem um em cima.
 */
export function corpoGenerico(resultado, { id, sinal, semTitulo = false }) {
  const comando = acharComando(id);
  const montar = (visivel) => {
    const principais = visivel.tabelas.filter((t) => t.principal);
    return [
      paginasDo(visivel),
      figurasDo(visivel, { semTitulo }),
      comando.traz_texto_do_corpus
        ? principais.length > 0 && h("div", { class: "tabela-principal" }, h("p", { class: "ajuda" }, "Traz texto do corpus. Abra para ler."),
          listaDeArquivos({ tabelas: principais, outros: [] }, { analise: id, sinal }))
        : principais.map((t) => h("div", { class: "tabela-principal" },
          h(semTitulo ? "h3" : "h2", null, tituloDoArquivo(t, id)), tabelaDoArquivo(t, { analise: id, sinal }))),
    ];
  };
  const variantes = juntarPorPedido(resultado.variantes);
  if (!comando.varias || !variantes.length) return h("div", { class: "figuras" }, montar(resultado));
  const alvo = h("div", { class: "figuras" });
  const mostrar = (variante) => trocar(alvo,
    variante.situacao === "desatualizada" && recado("aviso", "Este resultado é de antes da última preparação, e os números não são do corpus atual.", { titulo: "Desatualizado" }),
    montar(soDaVariante(resultado, variante)));
  mostrar(variantes[0]);
  const idDoCampo = novoId("variante");
  return [
    h("div", { class: "campo escolha-de-variante" }, h("label", { for: idDoCampo }, "Resultado"),
      h("select", { id: idDoCampo, onchange: (e) => mostrar(variantes[e.currentTarget.value]) },
        variantes.map((v, i) => h("option", { value: i }, `${escreverVariante(v, comando)} (${data(v.rodada_em)})`)))),
    alvo,
  ];
}

/** O que distingue uma variante: "enjoo, forma exata, 8 palavras de contexto". */
export function escreverVariante({ parametros, variante }, comando) {
  const partes = comando.opcoes.filter((o) => (o.basica || o.obrigatoria) && ![null, undefined, "", false].includes(parametros[o.nome])).map((o) => {
    const valor = parametros[o.nome];
    if (o.valores?.length) return o.valores.find((v) => v.valor === valor)?.rotulo ?? valor;
    return o.tipo === "texto" ? valor : `${o.rotulo[0].toLowerCase()}${o.rotulo.slice(1)}: ${valor}`;
  });
  return partes.join(", ") || variante;
}

/** Tabelas que o corpo genérico já mostra, para não repetir na lista de arquivos. */
export const jaNaTela = (id) => (ficha) => ficha.principal && !acharComando(id).varias;

/** Um pedido com vários termos grava uma variante por termo. Na tela, ele é um resultado só. */
function juntarPorPedido(variantes) {
  const juntas = new Map();
  for (const variante of variantes) {
    const semPedido = !Object.keys(variante.parametros).length;
    const chave = JSON.stringify([variante.parametros, variante.situacao, semPedido && variante.variante]);
    const junta = juntas.get(chave);
    if (junta) junta.arquivos = [...junta.arquivos, ...variante.arquivos].sort();
    else juntas.set(chave, { ...variante });
  }
  return [...juntas.values()];
}

function soDaVariante(resultado, { arquivos }) {
  const dela = new Set(arquivos);
  const separar = (fichas) => fichas.filter((f) => dela.has(f.arquivo));
  return { ...resultado, figuras: separar(resultado.figuras), tabelas: separar(resultado.tabelas), paginas: separar(resultado.paginas) };
}
