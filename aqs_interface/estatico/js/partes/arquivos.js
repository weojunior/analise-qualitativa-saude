import { enderecoDoArquivo, pedir, rota } from "../api.js";
import { h } from "../dom.js";
import { acharComando, estado } from "../estado.js";
import { numero, plural, tamanho } from "../formato.js";
import { botao } from "./acao.js";
import { preencher } from "./esqueleto.js";
import { mostrarNoFinder } from "./figura.js";
import { recolhido } from "./recolhido.js";
import { colunasDaRota, tabela } from "./tabela.js";

const LIMITE_INICIAL = 500;
const LIMITE_DO_SERVIDOR = 5000;
const MENOR_COM_DUAS_CASAS = 0.01;
const MENOR_ESCRITO = 0.000001;
const poucosDigitos = new Intl.NumberFormat("pt-BR", { maximumSignificantDigits: 2 });
/** Nome de cada coluna dos CSV do pipeline, para quem lê. */
const TITULOS = {
  uci_id: "documento", doc_id: "documento", uce_id: "trecho", forma: "forma", form: "forma", part: "grupo", parte: "grupo",
  score: "escore", sign: "sinal", observed: "observado", expected: "esperado", qui2: "qui-quadrado", p_valor: "valor de p",
  n_classe: "trechos na classe", n_total: "trechos no corpus", n_uce: "trechos", classe_py: "classe", classe_r: "classe no R",
  rotulo: "formas de maior qui-quadrado", termos: "formas características", rank: "ordem", ngrama: "sequência", frequencia: "vezes",
  expressao: "expressão", score_yake: "escore YAKE", comunidade: "grupo", coocorrencia: "trechos em comum", topico: "tópico",
  topico_dominante: "tópico principal", media_corpus: "média por documento", n_tokens: "palavras", n_casados: "palavras no léxico",
  n_active: "formas na análise", esquerda: "antes", direita: "depois", posicao: "posição", token: "palavra", inercia_pct: "% da variação",
  inercia_pct_py: "% da variação", inercia_pct_r: "% da variação no R", autovalor_py: "autovalor", autovalor_r: "autovalor no R",
  qualidade_2d: "qualidade no plano", topics: "tópicos", forma_i: "forma", forma_j: "ligada a", forca: "força", intermediacao: "intermediação",
  fracao_mesma_comunidade: "fração no mesmo grupo",
};

/** Lê um CSV da saída da rodada aberta, até 5.000 linhas. */
export function lerTabela(arquivo, { sinal, limite = LIMITE_DO_SERVIDOR } = {}) {
  return pedir(`${rota`/api/estudos/${estado.estudo.id}/rodadas/${estado.rodada.id}/tabela`}?${new URLSearchParams({ arquivo, limite })}`, { sinal });
}

/** Linhas de uma resposta da rota `tabela` como objetos, pelo nome da coluna. */
export function comoObjetos({ colunas, linhas }) {
  return linhas.map((linha) => Object.fromEntries(colunas.map((nome, i) => [nome, linha[i]])));
}

/** Título que separa arquivos irmãos: "Palavras específicas de cada grupo, papel". */
export function tituloDoArquivo(ficha, analise) {
  const declarada = acharComando(analise)?.saidas.filter((s) => s.titulo === ficha.titulo && s.arquivo.includes("*")) ?? [];
  for (const { arquivo } of declarada) {
    const padrao = arquivo.split("*").map((p) => p.replace(/[.+?^${}()|[\]\\]/g, "\\$&")).join("(.+)");
    const achado = ficha.arquivo.match(new RegExp(`^${padrao}$`));
    if (achado) return `${ficha.titulo}, ${achado.slice(1).join(", ").replaceAll("_", " ")}`;
  }
  return ficha.titulo;
}

/** Uma tabela do pipeline, lida só quando esta função é chamada. */
export function tabelaDoArquivo(ficha, { analise, sinal } = {}) {
  const alvo = h("div", { class: "bloco-de-arquivo" });
  const titulo = tituloDoArquivo(ficha, analise);
  const carregar = async (limite) => {
    const dados = await lerTabela(ficha.arquivo, { sinal, limite });
    const faltam = dados.total > dados.linhas.length;
    return [
      ficha.descricao && h("p", { class: "ajuda descricao" }, ficha.descricao),
      dados.total
        ? tabela({ legenda: titulo, colunas: colunasComNome(dados), linhas: dados.linhas, alta: true }).elemento
        : h("p", null, "A tabela saiu sem nenhuma linha."),
      faltam && h("div", { class: "acoes pe-da-tabela" },
        limite < LIMITE_DO_SERVIDOR && botao(dados.total <= LIMITE_DO_SERVIDOR ? "Carregar a tabela inteira" : `Carregar ${numero(LIMITE_DO_SERVIDOR)} linhas`,
          { tipo: "pequeno", emCurso: "Carregando", aoClicar: () => preencher(alvo, () => carregar(LIMITE_DO_SERVIDOR), { forma: "linhas", sinal }) }),
        h("span", { class: "ajuda" }, `Aqui estão ${numero(dados.linhas.length)} de ${plural(dados.total, "linha", "linhas")}. Ordenar e copiar valem só para elas.`)),
    ];
  };
  preencher(alvo, () => carregar(LIMITE_INICIAL), { forma: "linhas", sinal });
  return alvo;
}

/** Tabelas e arquivos de uma análise, recolhidos. Cada tabela é lida quando a pessoa abre. */
export function listaDeArquivos({ tabelas, outros }, { analise, sinal } = {}) {
  const principais = tabelas.filter((t) => t.principal);
  const demais = tabelas.filter((t) => !t.principal);
  const montar = (ficha) => h("li", null, recolhido(comMarca(ficha, analise), () => tabelaDoArquivo(ficha, { analise, sinal })));
  return [
    principais.length > 0 && h("ul", { class: "lista-de-arquivos" }, principais.map(montar)),
    demais.length > 0 && (principais.length > 0
      ? recolhido(`Tabelas de conferência (${numero(demais.length)})`, () => h("ul", { class: "lista-de-arquivos recuada" }, demais.map(montar)))
      : h("ul", { class: "lista-de-arquivos" }, demais.map(montar))),
    outros.length > 0 && recolhido(`Outros arquivos (${numero(outros.length)})`, () => h("ul", { class: "lista-de-arquivos recuada" }, outros.map(outroArquivo))),
  ];
}

function comMarca(ficha, analise) {
  return [tituloDoArquivo(ficha, analise), ficha.desatualizado && h("small", { class: "velha" }, "desatualizada")];
}

function outroArquivo(ficha) {
  const nome = ficha.arquivo.split("/").at(-1);
  return h("li", { class: "outro-arquivo" },
    h("div", null, h("p", null, ficha.titulo, " ", h("small", null, `${nome}, ${tamanho(ficha.tamanho)}`)),
      ficha.descricao && h("p", { class: "ajuda descricao" }, ficha.descricao)),
    h("div", { class: "acoes" },
      h("a", { class: "botao discreto pequeno", href: enderecoDoArquivo(estado.estudo.id, estado.rodada.id, ficha.arquivo, { baixar: true }), "aria-label": `Baixar ${nome}` }, "Baixar"),
      botao("Mostrar no Finder", { tipo: "discreto pequeno", "aria-label": `Mostrar ${nome} no Finder`, aoClicar: () => mostrarNoFinder(ficha.arquivo) })));
}

function colunasComNome(dados) {
  return colunasDaRota(dados, { titulos: { "": "item", ...TITULOS } }).map((coluna) => {
    if (!coluna.numero || !coluna.casas) return coluna;
    return { ...coluna, celula: (linha) => escreverDecimal(coluna.valor(linha), coluna.casas) };
  });
}

/** Valor pequeno não vira "0,00": sai com dois dígitos, ou como "menor que". */
function escreverDecimal(texto, casas) {
  if (texto === "" || texto === null || texto === undefined) return "";
  const valor = Number(texto);
  const tamanhoDele = Math.abs(valor);
  if (valor === 0 || tamanhoDele >= MENOR_COM_DUAS_CASAS) return numero(valor, casas);
  return tamanhoDele < MENOR_ESCRITO ? "menor que 0,000001" : poucosDigitos.format(valor);
}
