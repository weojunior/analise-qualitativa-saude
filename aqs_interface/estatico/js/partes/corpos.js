import { enderecoDoArquivo, pedir } from "../api.js";
import { h } from "../dom.js";
import { estado, situacaoDe } from "../estado.js";
import { comparar, numero, percentual, plural } from "../formato.js";
import { botao } from "./acao.js";
import { comoObjetos, lerTabela, tabelaDoArquivo } from "./arquivos.js";
import { colunasDeTermos } from "./colunas.js";
import { preencher } from "./esqueleto.js";
import { figura } from "./figura.js";
import { figurasDo, lerResultado, linkDaPagina } from "./molde.js";
import { numeros } from "./numeros.js";
import { verOcorrencias } from "./ocorrencias.js";
import { recolhido } from "./recolhido.js";
import { emCurso, repetir } from "./rodar.js";
import { tabela } from "./tabela.js";
import { listaDeTermos } from "./termos.js";
import { secao } from "./topo.js";
import { nomeDaVariavel, variavelDoArquivo } from "./variaveis.js";

const ESPECIFICIDADES = /^afc_spec\/specificities_(.+)$/;
const BARRAS_DA_VARIAVEL = /^afc_spec\/specificities_(.+)\.png$/;
const PLANO_DA_VARIAVEL = /^afc_spec\/afc_var_(.+)_plane\.png$/;
const EMOCOES_POR_VARIAVEL = /^emotions\/emotions_by_(.+)\.csv$/;
const CONFERENCIA_DO_R = /_r\.csv$/;
const SO_NUMERO = /^[\d.,]+$/;

/** Números do mapa: só os dois eixos do gráfico. Os outros ficam na tabela de cada eixo. */
export const PROPRIO_DO_MAPA = {
  mostrarNumeros: ({ numeros: lista }) => {
    const [inercia, diferenca] = ["inercia", "diferenca_r"].map((chave) => lista.find((n) => n.chave === chave)?.valor);
    const eixos = (inercia ?? []).slice(0, 2).map((valor, i) => ({ rotulo: `da variação no eixo ${i + 1}`, valor: percentual(valor) }));
    const comR = typeof diferenca === "number" ? [{ rotulo: "maior diferença para o R", valor: numero(diferenca, 2) }] : [];
    return eixos.length > 0 && numeros([...eixos, ...comR]);
  },
};

/** Números da rede, com a estabilidade dos grupos escrita como contagem de repetições. */
export const PROPRIO_DA_REDE = {
  mostrarNumeros: async (resultado, { sinal }) => {
    const { numeros: lista } = resultado;
    const lido = await lerComparacao(resultado, "simi/simi_comparison.json", sinal);
    const estabilidade = lista.find((n) => n.chave === "community_stability")?.valor;
    const repeticoes = lido?.community_restarts;
    const demais = lista.filter((n) => n.chave !== "community_stability" && n.valor !== null);
    const iguais = Math.round(estabilidade * repeticoes);
    return [
      numeros(demais),
      // com divisão incerta, o cuidado da interpretação já diz a contagem
      repeticoes > 0 && typeof estabilidade === "number" && (iguais === repeticoes || !resultado.interpretacao) && h("p", { class: "limite" },
        `A divisão em grupos foi repetida ${plural(repeticoes, "vez", "vezes")}: ${numero(iguais)} de ${numero(repeticoes)} ${iguais === 1 ? "repetição deu" : "repetições deram"} esta mesma divisão.`),
    ];
  },
};

/** Mapa das classes: a figura e, por variável, as palavras específicas de cada grupo. */
export async function corpoDoMapa(resultado, { sinal }) {
  const { figuras, tabelas, rodada_em: versao } = resultado;
  const lido = await lerComparacao(resultado, "afc_spec/afc_spec_comparison.json", sinal);
  const porVariavel = (padrao) => new Map(figuras.map((f) => [f.arquivo.match(padrao)?.[1], f]));
  const [barras, planos] = [BARRAS_DA_VARIAVEL, PLANO_DA_VARIAVEL].map(porVariavel);
  const variaveis = tabelas.filter((t) => ESPECIFICIDADES.test(t.arquivo) && !CONFERENCIA_DO_R.test(t.arquivo))
    .map((ficha) => ({ ficha, nome: ficha.arquivo.match(ESPECIFICIDADES)[1].replace(/\.csv$/, "") }));
  return [
    figurasDo({ figuras: figuras.filter((f) => ![BARRAS_DA_VARIAVEL, PLANO_DA_VARIAVEL].some((padrao) => padrao.test(f.arquivo))), rodada_em: versao }),
    ...variaveis.map(({ ficha, nome }, i) => secao(`Palavras de cada grupo, ${variavelDoArquivo(ficha, nome)}`,
      i === 0 && h("p", { class: "ajuda descricao" }, "O traço é o escore de especificidade: 2 equivale a uma probabilidade de 0,01. Clique numa forma para ver onde ela aparece."),
      daTabela(ficha, sinal, "colunas", (linhas) => gruposDaVariavel(linhas, variavelDoArquivo(ficha, nome))),
      [barras, planos].map((delas) => delas.has(nome) && figura(delas.get(nome), { versao, alt: `${delas.get(nome).titulo}, ${variavelDoArquivo(ficha, nome)}` })))),
    ...variaveisPuladas(lido?.specificities),
  ];
}

/** Uma frase por variável que a análise deixou de fora, com o motivo que ela gravou. */
function variaveisPuladas(porVariavel = {}) {
  return Object.entries(porVariavel).filter(([, dados]) => dados.pulada)
    .map(([nome, { motivo }]) => limite(`${nomeDaVariavel(nome)} ficou de fora: ${motivo}.`));
}

/** O resumo em JSON que a análise grava, ou null quando não há. A tela vive sem ele. */
async function lerComparacao({ outros }, arquivo, sinal) {
  if (!outros.some((o) => o.arquivo === arquivo)) return null;
  return pedir(enderecoDoArquivo(estado.estudo.id, estado.rodada.id, arquivo), { sinal }).catch(() => null);
}

/** Rede de palavras: a figura grande, a rede interativa e as palavras de cada grupo. */
export function corpoDaRede(resultado, { sinal }) {
  const nos = resultado.tabelas.find((t) => t.arquivo === "simi/simi_nodes.csv");
  return [
    figurasDo(resultado),
    redeInterativa(sinal),
    nos && secao("Grupos de palavras",
      h("p", { class: "ajuda descricao" }, "Grupo de palavras não é classe: ele vem das ligações da rede. O número do grupo é o mesmo da tabela e do arquivo, e na figura cada grupo tem uma cor. Ao lado da palavra está em quantos trechos (UCE) ela aparece."),
      daTabela(nos, sinal, "linhas", linhasDosGrupos)),
  ];
}

/** Tópicos: uma coluna de palavras por tópico, em cinza, com o peso. */
export function corpoDosTopicos(resultado, { sinal }) {
  const palavras = resultado.tabelas.find((t) => t.arquivo === "lda/lda_topics_py.csv");
  return [
    limite("Leitura exploratória: o tópico é um conjunto de palavras, e não um tema pronto. O traço é o peso da palavra no tópico."),
    palavras && daTabela(palavras, sinal, "colunas", (linhas) => colunasDeTermos(
      agrupar(linhas, "topico").map(([topico, itens]) => ({
        titulo: `Tópico ${topico}`, termos: itens.map((i) => ({ forma: i.forma, valor: Number(i.peso) })),
      })), { medida: "peso", nivel: "h2", vazio: "Nenhuma palavra neste tópico." })),
    figurasDo(resultado),
  ];
}

/** Distância entre grupos: a matriz com fundo cinza proporcional e as figuras. */
export function corpoDasDistancias(resultado, { sinal }) {
  const { figuras, rodada_em: versao } = resultado;
  const calor = figuras.find((f) => f.arquivo === "labbe/labbe_heatmap.png");
  const matriz = resultado.tabelas.find((t) => t.arquivo === "labbe/labbe_distance.csv");
  return [
    matriz && secao("Distância entre cada par de grupos",
      h("p", { class: "ajuda descricao" }, "Zero é vocabulário igual. Quanto mais forte o fundo, mais longe os dois grupos estão."),
      daTabela(matriz, sinal, "linhas", matrizDeDistancias)),
    figurasDo({ ...resultado, figuras: figuras.filter((f) => f !== calor) }),
    calor && recolhido("Figura para publicar", () => figura(calor, { versao })),
  ];
}

/** Emoções: as oito em traços cinza, a figura de cada variável e a contagem por documento. */
export function corpoDasEmocoes(resultado, { sinal }) {
  const { tabelas, figuras, rodada_em: versao } = resultado;
  const geral = tabelas.find((t) => t.arquivo === "emotions/emotions_overall.csv");
  const porDocumento = tabelas.find((t) => t.arquivo === "emotions/emotions_per_doc.csv");
  const porVariavel = tabelas.filter((t) => EMOCOES_POR_VARIAVEL.test(t.arquivo));
  return [
    limite("Leitura exploratória: o léxico conta palavras soltas e não percebe negação, ironia nem contexto."),
    geral && secao("No corpus inteiro",
      h("p", { class: "ajuda descricao" }, "O traço é a média de palavras por documento ligadas a cada emoção. Documento longo pesa mais."),
      daTabela(geral, sinal, "texto", (linhas) => h("div", { class: "medidas" }, listaDeTermos(
        linhas.map((l) => ({ forma: l[""], valor: Number(l.media_corpus) })), { medida: "média por documento" })))),
    ...porVariavel.map((ficha) => {
      const nome = ficha.arquivo.match(EMOCOES_POR_VARIAVEL)[1];
      const variavel = variavelDoArquivo(ficha, nome);
      const desenho = figuras.find((f) => f.arquivo === `emotions/emotions_by_${nome}.png`);
      return secao(`Por ${variavel}`,
        desenho && figura(desenho, { versao, alt: `${desenho.titulo}, ${variavel}` }),
        daTabela(ficha, sinal, "linhas", (_, dados) => tabelaDeMedias(dados, variavel)));
    }),
    porDocumento && secao("Contagem em cada documento", tabelaDoArquivo(porDocumento, { analise: "emotions", sinal })),
  ];
}

function daTabela(ficha, sinal, forma, desenhar) {
  const alvo = h("div");
  preencher(alvo, async () => {
    const dados = await lerTabela(ficha.arquivo, { sinal });
    return dados.total ? desenhar(comoObjetos(dados), dados) : h("p", null, "Esta parte saiu sem nenhuma linha.");
  }, { forma, sinal });
  return alvo;
}

const limite = (texto) => h("p", { class: "limite" }, texto);

function agrupar(linhas, coluna) {
  const grupos = new Map();
  for (const linha of linhas) {
    if (!grupos.has(linha[coluna])) grupos.set(linha[coluna], []);
    grupos.get(linha[coluna]).push(linha);
  }
  return [...grupos].sort(([a], [b]) => comparar(a, b));
}

function gruposDaVariavel(linhas, variavel) {
  const termos = (itens, sinal) => itens.filter((i) => i.sign === sinal).map((i) => ({
    forma: i.form, valor: Number(i.score), detalhe: `em ${plural(i.observed, "trecho", "trechos")}, esperado ${numero(i.expected, 1)}`,
  }));
  return colunasDeTermos(agrupar(linhas, "part").map(([grupo, itens]) => ({
    titulo: SO_NUMERO.test(grupo) ? `${variavel} ${grupo}` : grupo, termos: termos(itens, "+"), raras: termos(itens, "-"),
  })), { medida: "escore", vazio: "Nenhuma forma mais usada que o esperado." });
}

function linhasDosGrupos(linhas) {
  // o número é o do pipeline, que começa em zero, para bater com a tabela e com o CSV
  const grupos = agrupar(linhas, "comunidade").map(([numeroDele, nos]) => [numeroDele, nos.sort((a, b) => b.frequencia - a.frequencia)]);
  return h("dl", { class: "grupos-de-palavras" }, grupos.map(([numeroDele, nos]) => h("div", null,
    h("dt", null, numeroDele === "" ? "Sem grupo" : `Grupo ${numeroDele}`, h("small", null, plural(nos.length, "palavra", "palavras"))),
    h("dd", null, nos.map((no) => h("button", {
      type: "button", class: "palavra", "aria-label": `${no.forma}, ${plural(no.frequencia, "trecho", "trechos")}. Ver no texto`,
      onclick: (e) => verOcorrencias(no.forma, { abridor: e.currentTarget }),
    }, no.forma, h("small", null, numero(no.frequencia))))))));
}

function redeInterativa(sinal) {
  const alvo = h("div", { class: "rede-interativa" });
  const texto = (frase) => h("p", { class: "ajuda" }, frase);
  if (situacaoDe("explorador") === "nao_rodada") {
    if (!estado.rodada.editavel) return null;
    alvo.append(botao("Montar a rede interativa", { emCurso: "Enviando", aoClicar: () => repetir("explorador") }),
      texto("Cria uma página para navegar pelas palavras, pelas classes e pelos tópicos."));
    return alvo;
  }
  if (emCurso("explorador")) {
    alvo.append(texto("A rede interativa está sendo montada."));
    return alvo;
  }
  preencher(alvo, async () => {
    const { paginas, rodada_em: versao, situacao, incompleta } = await lerResultado("explorador", sinal);
    if (incompleta || !paginas[0]) return texto("A rede interativa não ficou pronta. Veja o que houve em Mais análises.");
    return [linkDaPagina(paginas[0], versao, "Abrir a rede interativa"),
      situacao === "desatualizada" && texto("É de antes da última preparação.")];
  }, { sinal });
  return alvo;
}

function matrizDeDistancias(linhas, { colunas }) {
  const grupos = colunas.slice(1);
  const teto = Math.max(...linhas.flatMap((l) => grupos.map((g) => Number(l[g]))), 0);
  return tabela({
    legenda: "Distância entre cada par de grupos", linhas, alta: true,
    colunas: [
      { titulo: "grupo", valor: (l) => l[""] },
      ...grupos.map((g) => ({
        titulo: g, numero: true, casas: 2, classe: "calor", valor: (l) => l[g],
        celula: (l) => h("span", { variaveis: { "--v": teto ? (Number(l[g]) / teto).toFixed(3) : "0" } }, numero(l[g], 2)),
      })),
    ],
  }).elemento;
}

function tabelaDeMedias({ colunas, linhas }, nome) {
  return tabela({
    legenda: `Médias por ${nome}`, linhas, ordem: { coluna: 0, sentido: "asc" },
    colunas: colunas.map((c, i) => ({ titulo: i ? c : nome, numero: i > 0, casas: 1, valor: (l) => l[i] })),
  }).elemento;
}
