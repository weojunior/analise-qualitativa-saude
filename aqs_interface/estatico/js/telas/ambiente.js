import { pedir } from "../api.js";
import { h, trocar } from "../dom.js";
import { carregarGeral, estado } from "../estado.js";
import { data, enumerar, plural } from "../formato.js";
import { botao, botaoDeIr } from "../partes/acao.js";
import { preencher } from "../partes/esqueleto.js";
import { recado } from "../partes/recado.js";
import { secao, topoDaTela } from "../partes/topo.js";
import { endereco } from "../rotas.js";

export const titulo = "Ambiente";
const ENDERECO = "/api/ambiente";
const NIVEIS = { FALHA: "falha", AVISO: "aviso", "NÃO VERIFICADO": "não conferido" };
/** Nomes que o diagnóstico dá aos passos da análise completa. */
const ETAPAS = {
  preparacao: "preparação do corpus", chd: "classes", afc_especificidades: "mapa das classes", similitude: "rede de palavras", lda: "tópicos",
  labbe: "distância entre grupos", emocoes: "emoções", extras_wordcloud: "nuvem de palavras", extras_ngrams: "sequências de palavras", extras_ngrams3: "sequências de palavras",
  extras_heatmap: "mapa de calor", extras_yake: "expressões-chave", kwic: "palavra no contexto", relatorio: "relatório",
};
const PASTAS = [
  { nome: "dicionarios", titulo: "Dicionário do IRaMuTeQ", arquivo: "lexique_pt.txt", uso: "Junta as flexões da mesma palavra. Sem ele, a preparação não roda." },
  { nome: "rscripts", titulo: "Rscripts do IRaMuTeQ", arquivo: "CHD.R", uso: "Confere as classes com o método original, no R." },
];

/** O que falta no computador para rodar as análises, e onde ficam os arquivos do IRaMuTeQ. */
export async function mostrar({ alvo, sinal }) {
  const corpo = h("div");
  const ler = async () => {
    const ambiente = await pedir(ENDERECO, { sinal });
    carregarGeral().catch(() => {});
    return ambiente;
  };
  const conferir = () => preencher(corpo, () => ler().then(desenhar), { forma: "linhas", sinal });
  trocar(alvo, topoDaTela({ titulo, resumo: "O que o AQS usa neste computador.", acoes: [estado.estudo ? botaoDeIr("Voltar ao estudo", endereco("entrada", { e: estado.estudo.id })) : botaoDeIr("Ver os estudos", endereco("estudos")), botao("Conferir de novo", { emCurso: "Conferindo", aoClicar: conferir })] }), corpo);
  await conferir();

  function desenhar(ambiente) {
    const problemas = Object.keys(NIVEIS).flatMap((nivel) => ambiente.itens.filter((i) => i.nivel === nivel));
    const certos = ambiente.itens.filter((i) => i.nivel === "OK");
    const { FALHA: falhas } = ambiente.totais;
    const duvidas = problemas.filter((i) => i.nivel !== "FALHA" && i.etapas.length).length;
    return [
      falhas ? recado("erro", `${plural(falhas, "item impede", "itens impedem")} alguma análise.`) : duvidas ? recado("aviso", `${plural(duvidas, "item pode", "itens podem")} atrapalhar alguma análise.`)
        : recado("certo", `Tudo certo para rodar as análises.${contarSobras(ambiente.totais)}`),
      problemas.length > 0 && secao(falhas || duvidas ? "O que resolver" : "Para saber", h("ul", { class: "problemas-do-ambiente" }, problemas.map(montarProblema))),
      ...PASTAS.map((p) => pasta(p, ambiente)),
      h("div", { class: "secao" }, h("details", { class: "recolhido" }, h("summary", null, plural(certos.length, "item conferido", "itens conferidos")), agrupar(certos)),
        h("p", { class: "ajuda" }, `Conferido ${data(ambiente.conferido_em)}, com o Python em ${ambiente.python}.`)),
    ];
  }

  /** Uma pasta do IRaMuTeQ: a que está em uso, escolher outra e procurar. */
  function pasta({ nome, titulo: rotulo, arquivo, uso }, { caminhos, configurados }) {
    const { caminho, ok } = caminhos[nome];
    const achadas = h("div", { role: "status" });
    const gravar = async (valor) => {
      const novo = await pedir(ENDERECO, { metodo: "PUT", corpo: { ...configurados, [nome]: valor } });
      carregarGeral().catch(() => {});
      trocar(corpo, desenhar(novo));
    };
    const escolher = async () => {
      const resposta = await pedir("/api/escolher-pasta", { corpo: { titulo: `Pasta com o ${arquivo}`, tipo: "pasta" } });
      if (resposta.caminho) await gravar(resposta.caminho);
    };
    const procurar = async () => {
      trocar(achadas, h("p", { class: "ajuda" }, "Procurando em Documentos e Transferências."));
      const resposta = await pedir("/api/ambiente/procurar", { corpo: {}, sinal }).catch((erro) => { trocar(achadas); throw erro; });
      const vizinha = nome === "rscripts" ? resposta.rscripts_ao_lado : null;
      const lista = ordenarAchadas(resposta[nome], vizinha);
      trocar(achadas,
        h("p", { class: "ajuda" }, lista.length ? `${plural(lista.length, "pasta tem", "pastas têm")} o ${arquivo}.` : `Nenhuma pasta com o ${arquivo} em Documentos nem em Transferências.`, !resposta.completa && " A busca parou antes do fim, por demora."),
        lista.length > 0 && h("ul", { class: "recentes candidatas achadas" }, lista.map((achada) => h("li", null, h("span", null, achada, eDeTeste(achada) && h("small", { class: "ajuda" }, " cópia de teste, incompleta"), achada === vizinha && h("small", { class: "ajuda" }, " ao lado do dicionário escolhido")),
          achada === caminho ? h("span", { class: "quando" }, "em uso") : botao("Usar esta", { tipo: "pequeno", emCurso: "Gravando", "aria-label": `Usar esta pasta, ${achada}`, aoClicar: () => gravar(achada) })))));
    };
    return secao(rotulo, h("p", null, uso),
      h("p", { class: ok ? "caminho" : "caminho erro-da-acao" }, ok ? caminho : `Não achei o ${arquivo} em ${caminho}.`),
      h("div", { class: "acoes" }, botao("Escolher pasta", { emCurso: "Escolhendo", aoClicar: escolher }), botao("Procurar neste computador", { emCurso: "Procurando", aoClicar: procurar }),
        configurados[nome] && botao("Voltar à pasta padrão", { tipo: "discreto", emCurso: "Gravando", aoClicar: () => gravar(null) })),
      achadas);
  }
}

function montarProblema({ nivel, grupo, mensagem, evidencia, etapas }) {
  return h("li", null, h("span", { class: ["nivel", nivel === "FALHA" && "grave"] }, NIVEIS[nivel]),
    h("div", null, h("p", null, mensagem), evidencia && !evidencia.startsWith("Rode com --") && h("p", { class: "ajuda" }, evidencia),
      h("p", { class: "ajuda" }, etapas.length ? `Atinge ${nomearEtapas(etapas)}.` : grupo)));
}

function agrupar(itens) {
  return [...new Set(itens.map((i) => i.grupo))].map((grupo) => [h("h3", null, grupo),
    h("ul", { class: "itens-certos" }, itens.filter((i) => i.grupo === grupo).map((i) => h("li", null, i.mensagem, i.evidencia && h("small", null, i.evidencia))))]);
}

const eDeTeste = (pasta) => pasta.includes("/tests/");

/** A que está ao lado do dicionário vem primeiro. Cópias de teste têm só um pedaço dele e vão para o fim. */
const ordenarAchadas = (lista, vizinha) => [...lista].sort((a, b) => (b === vizinha) - (a === vizinha) || eDeTeste(a) - eDeTeste(b));

/** O que a lateral conta em "1 aviso" ou "1 a conferir", quando nada impede uma análise. */
function contarSobras({ AVISO: avisos = 0, "NÃO VERIFICADO": duvidas = 0 }) {
  const partes = [avisos && plural(avisos, "aviso", "avisos"), duvidas && `${plural(duvidas, "item", "itens")} a conferir`].filter(Boolean);
  const um = avisos + duvidas === 1;
  return partes.length ? ` ${um ? "Resta" : "Restam"} ${enumerar(partes)}, que não ${um ? "impede" : "impedem"} nenhuma.` : "";
}

/** "todas as análises" ou o nome de cada uma, sem repetir. */
function nomearEtapas(etapas) {
  if (etapas.length >= Object.keys(ETAPAS).length - 1) return "todas as análises";
  return enumerar([...new Set(etapas.map((etapa) => ETAPAS[etapa] ?? etapa))]);
}
