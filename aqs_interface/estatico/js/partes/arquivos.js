import { enderecoDoArquivo, pedir, rota } from "../api.js";
import { h } from "../dom.js";
import { acharComando, estado } from "../estado.js";
import { numero, plural, tamanho } from "../formato.js";
import { botao } from "./acao.js";
import { preencher } from "./esqueleto.js";
import { mostrarNoFinder } from "./figura.js";
import { recolhido } from "./recolhido.js";
import { colunasDaRota, tabela } from "./tabela.js";
import { nomeDaVariavel, variavelDoArquivo } from "./variaveis.js";

const LIMITE_INICIAL = 500;
const LIMITE_DO_SERVIDOR = 5000;
const MENOR_COM_DUAS_CASAS = 0.01;
const MENOR_ESCRITO = 0.000001;
const POUCAS_COLUNAS = 3;
const SO_DIGITOS = /^\d+$/;
/** Coluna com célula maior que isto é frase, e ganha largura para ser lida. */
const TEXTO_LONGO = 40;
const VALOR_DE_P = /^p_|_p$|^p$/;
const poucosDigitos = new Intl.NumberFormat("pt-BR", { maximumSignificantDigits: 2 });
/** O identificador do trecho termina assim. O do documento, não. */
const ID_DE_TRECHO = /__uce\d+$/;
/** Nome de cada coluna dos CSV do pipeline, para quem lê. */
const TITULOS = {
  source: "documento", uci_id: "documento", doc_id: "documento", uce_id: "trecho", forma: "forma", form: "forma", part: "grupo", parte: "grupo",
  score: "escore", sign: "sinal", observed: "observado", expected: "esperado", qui2: "qui-quadrado", p_valor: "valor de p",
  n_classe: "trechos da classe com a forma", n_total: "trechos com a forma", n_uce: "trechos", classe_py: "classe", classe_r: "classe no R",
  rotulo: "rótulo", termos: "formas características", rank: "ordem", ngrama: "sequência", frequencia: "vezes",
  expressao: "expressão", score_yake: "escore YAKE", comunidade: "grupo", coocorrencia: "trechos em comum", topico: "tópico",
  topico_dominante: "tópico principal", media_corpus: "média por documento", n_tokens: "palavras", n_casados: "palavras no léxico",
  n_active: "formas na análise", esquerda: "antes", direita: "depois", posicao: "posição", token: "palavra", inercia_pct: "% da variação",
  inercia_pct_py: "% da variação", inercia_pct_r: "% da variação no R", autovalor_py: "autovalor", autovalor_r: "autovalor no R",
  qualidade_2d: "qualidade no plano", topics: "tópicos", forma_i: "forma", forma_j: "ligada a", forca: "força", intermediacao: "intermediação",
  fracao_mesma_comunidade: "fração no mesmo grupo", foco: "termo", colocado: "palavra", conjunto: "trechos com as duas",
  n_foco: "trechos com o termo", n_colocado: "trechos com a palavra", g2: "G2", estatistica: "estatística", n_alvo: "vezes no grupo",
  n_referencia: "vezes no resto", por_milhao_alvo: "por milhão no grupo", por_milhao_referencia: "por milhão no resto", lado: "mais usada em",
  sobreposicao: "sobreposição", termos_casados: "palavras da classe", n_topico: "trechos do tópico com a forma",
  ocorrencias: "vezes", contagem: "vezes", proporcao: "proporção", inicio: "início", n_formas: "palavras", n_termos: "termos",
};
/** A mesma coluna conta outra coisa em alguns arquivos: o título sai do que o pipeline grava. */
const TITULOS_DE_UM_ARQUIVO = [
  // a rede conta trechos (UCE) com a palavra, e não vezes que ela foi dita
  [/^simi\/simi_(nodes|palavra_.+_nos)\.csv$/, { frequencia: "trechos (UCE)" }],
  // as especificidades saem da matriz de presença: cada trecho conta uma vez
  [/^afc_spec\/specificities_.+\.csv$/, { observed: "trechos com a forma", expected: "trechos esperados" }],
  [/^extras\/associacoes_.+\.csv$/, { n_uce: "trechos no corpus", esperado: "trechos esperados" }],
  [/^(chd\/rotulos_classes|embeddings\/topicos_embeddings_rotulos)\.csv$/, { rotulo: "formas de maior qui-quadrado" }],
  [/^extras\/mapa_tematico_/, { comunidade: "tema" }],
];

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
    if (!achado) continue;
    const parte = ficha.variavel ? variavelDoArquivo(ficha) : achado.slice(1).map(nomeDaVariavel).join(", ");
    return SO_DIGITOS.test(parte) ? `${ficha.titulo} ${parte}` : `${ficha.titulo}, ${parte}`;
  }
  return ficha.titulo;
}

/** Uma tabela do pipeline, lida só quando esta função é chamada. */
export function tabelaDoArquivo(ficha, { analise, sinal } = {}) {
  const alvo = h("div", { class: "bloco-de-arquivo" });
  const titulo = tituloDoArquivo(ficha, analise);
  const carregar = async (limite) => {
    const dados = await lerTabela(ficha.arquivo, { sinal, limite });
    alvo.classList.toggle("curta", dados.colunas.length <= POUCAS_COLUNAS);
    const faltam = dados.total > dados.linhas.length;
    return [
      ficha.descricao && h("p", { class: "ajuda descricao" }, ficha.descricao),
      dados.total
        ? tabela({ legenda: titulo, colunas: colunasComNome(dados, ficha.arquivo), linhas: dados.linhas, alta: true }).elemento
        : h("p", null, "A tabela saiu sem nenhuma linha."),
      faltam && h("div", { class: "acoes pe-da-tabela" },
        limite < LIMITE_DO_SERVIDOR && botao(dados.total <= LIMITE_DO_SERVIDOR ? "Carregar a tabela inteira" : `Carregar ${numero(LIMITE_DO_SERVIDOR)} linhas`,
          { tipo: "pequeno", emCurso: "Carregando", aoClicar: async () => {
            await preencher(alvo, () => carregar(LIMITE_DO_SERVIDOR), { forma: "linhas", sinal });
            // o botão some com a troca, e o foco vai para a tabela que chegou
            alvo.querySelector("[tabindex]")?.focus({ preventScroll: true });
          } }),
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
      ? recolhido(`Tabelas de conferência (${numero(demais.length)})`, () => h("ul", { class: "lista-de-arquivos" }, demais.map(montar)))
      : h("ul", { class: "lista-de-arquivos" }, demais.map(montar))),
    outros.length > 0 && recolhido(`Outros arquivos (${numero(outros.length)})`, () => h("ul", { class: "lista-de-arquivos" }, outros.map(outroArquivo))),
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

/** Colunas de um CSV do pipeline com o título do que cada uma conta naquele arquivo. */
export function colunasComNome(dados, arquivo) {
  const titulos = { "": "item", ...TITULOS, ...TITULOS_DE_UM_ARQUIVO.find(([padrao]) => padrao.test(arquivo))?.[1] };
  return colunasDaRota(dados).map((coluna, i) => {
    const nome = dados.colunas[i];
    // na LDA e no sentimento a linha pode ser um documento ou um trecho
    const eTrecho = nome === "doc_id" && dados.linhas.some((l) => ID_DE_TRECHO.test(l[i]));
    const titulo = eTrecho ? titulos.uce_id : titulos[nome] ?? nome.replaceAll("_", " ");
    const classe = !coluna.numero && dados.linhas.some((l) => String(l[i]).length > TEXTO_LONGO) ? "frase" : null;
    if (!coluna.numero || !coluna.casas) return { ...coluna, titulo, classe };
    const eP = VALOR_DE_P.test(nome);
    return { ...coluna, titulo, celula: (linha) => escreverDecimal(coluna.valor(linha), coluna.casas, eP) };
  });
}

/** Valor pequeno não vira "0,00": sai com dois dígitos, ou como "menor que". */
function escreverDecimal(texto, casas, eP) {
  if (texto === "" || texto === null || texto === undefined) return "";
  const valor = Number(texto);
  const tamanhoDele = Math.abs(valor);
  // p igual a zero no arquivo é só pequeno demais para o computador guardar
  if ((valor === 0 && !eP) || tamanhoDele >= MENOR_COM_DUAS_CASAS) return numero(valor, casas);
  return tamanhoDele < MENOR_ESCRITO ? "menor que 0,000001" : poucosDigitos.format(valor);
}
