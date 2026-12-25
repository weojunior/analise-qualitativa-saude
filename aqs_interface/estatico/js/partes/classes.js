import { h } from "../dom.js";
import { estado } from "../estado.js";
import { numero, plural } from "../formato.js";
import { endereco } from "../rotas.js";
import { abas } from "./abas.js";
import { botaoDeIr } from "./acao.js";
import { gradeDeColunas } from "./colunas.js";
import { listaCrescente } from "./crescente.js";
import { faixa, parteDaClasse } from "./faixa.js";
import { figurasDo } from "./molde.js";
import { guardaDeNomes, seloDaClasse, terminarDeSalvar } from "./nomes.js";
import { nomesNoRelatorio } from "./nomes_no_relatorio.js";
import { numeros } from "./numeros.js";
import { verOcorrencias } from "./ocorrencias.js";
import { recolhido } from "./recolhido.js";
import { perdaDaConcordancia } from "./rodar.js";
import { corDaClasse, listaDeTermos } from "./termos.js";
import { secao } from "./topo.js";
import { trechoTipico } from "./trechos.js";

const TRECHOS_POR_VEZ = 5;
/** Menor célula esperada da tabela 2x2 para o qui-quadrado valer sem ressalva, a mesma do pipeline. */
const ESPERADO_MINIMO = 5;
const AVISO_DE_FORMA_FRAGIL = /célula esperada/;
const AJUDA_DAS_FRAGEIS = "São as marcadas com asterisco. Aparecem em tão poucos trechos que o qui-quadrado delas é menos seguro. A forma que está em duas classes conta uma vez.";

/** O que a tela Classes muda no molde: ações, resumo, números e avisos. */
export const PROPRIO_DAS_CLASSES = {
  antesDeLer: terminarDeSalvar,
  acoes: () => estado.rodada.editavel && botaoDeIr("Testar outros números", endereco("testar-classes")),
  // com arquivo danificado, o motivo e o botão de refazer vêm no recado de cima
  resumir: ({ classes, n_total: total, danificado }) => (danificado ? "Não deu para ler o resultado desta análise."
    : `O método separou os ${numero(total)} trechos (UCE) em ${plural(classes.length, "classe", "classes")} de vocabulário parecido. Clique numa forma para ver onde ela aparece.`),
  mostrarNumeros: numerosDeConfianca,
  // a análise que terminou sem classe traz os trechos, todos fora de classe
  pelaMetade: ({ classes, n_total: total, danificado }) => !danificado && !classes.length && !total,
  antesDeRefazer: perdaDaConcordancia,
  // o aviso das formas frágeis já é um número da tela e um asterisco em cada forma
  avisos: ({ avisos }) => avisos.filter((a) => !AVISO_DE_FORMA_FRAGIL.test(a)),
};

/** Corpo da tela Classes: faixa, colunas de formas, trechos típicos com a leitura e dendrograma. */
export function corpoDasClasses(resultado, { sinal, recarregar }) {
  const { classes, n_sem_classe: fora, nomes_antigos: antigos } = resultado;
  if (resultado.danificado) return null;
  if (!classes.length) return h("p", null, "A análise terminou sem formar nenhuma classe. Teste outro número de classes ou reveja a lista de palavras tiradas em Calibrar.");
  const nomes = guardaDeNomes(classes, { sinal, divisao: resultado.divisao, recarregar });
  const teto = Math.max(...classes.flatMap((c) => c.termos.map((t) => t.qui2)), 0);
  const partes = classes.map((c, i) => ({ classe: c.classe, n: c.n_uce, aoClicar: () => mostrarColuna(colunas[i]) }));
  if (fora > 0) partes.push({ classe: 0, n: fora });
  const colunas = classes.map((c) => colunaDaClasse(c, { teto, resultado, nomes, partes }));
  return [
    nomes.lugarDoPerdido,
    nomes.recadoDosAntigos(antigos),
    faixa(partes),
    gradeDeColunas(colunas),
    h("p", { class: "ajuda descricao" }, "O traço é o qui-quadrado: quanto mais comprido, mais a forma é típica da classe. A escala é a mesma em todas.",
      classes.some((c) => [...c.termos, ...c.antiperfil].some((t) => eFragil(t, c, classes))) && " O asterisco marca a forma que aparece em poucos trechos, com qui-quadrado menos seguro."),
    nomesNoRelatorio(sinal),
    secao("Trechos típicos", trechosPorClasse(classes, nomes)),
    figurasDo(resultado),
  ];
}

/** Quantas formas típicas pedem cautela. A forma que está em duas classes conta uma vez. */
export const contarFrageis = (classes) => new Set(classes.flatMap((c) => c.termos.filter((t) => eFragil(t, c, classes)).map((t) => t.forma))).size;

function numerosDeConfianca({ classes, rand, estabilidade, reamostras, n_total: total, n_sem_classe: fora, danificado }) {
  if (danificado) return null;
  const frageis = contarFrageis(classes);
  const medido = (valor) => (valor === null || valor === undefined ? "não medida" : numero(valor, 2));
  return numeros([
    { rotulo: "concordância com o R", valor: medido(rand), ajuda: escreverConcordancia(rand) },
    { rotulo: "estabilidade entre reamostras", valor: medido(estabilidade), ajuda: escreverEstabilidade(estabilidade, reamostras) },
    { rotulo: "trechos classificados", valor: `${numero(total - fora)} de ${numero(total)}` },
    frageis > 0 && { rotulo: frageis === 1 ? "forma típica pede cautela" : "formas típicas pedem cautela", valor: numero(frageis), alerta: true, ajuda: AJUDA_DAS_FRAGEIS },
  ].filter(Boolean));
}

function escreverConcordancia(rand) {
  return typeof rand === "number"
    ? "Compara a divisão feita aqui com a do R, pelo Rand ajustado. 1,00 quer dizer a mesma divisão do IRaMuTeQ."
    : "Compara a divisão feita aqui com a do R. Só é medida quando o R e os Rscripts do IRaMuTeQ estão prontos em Ambiente. Sem eles a análise roda, e este número não sai.";
}

function escreverEstabilidade(estabilidade, reamostras) {
  if (typeof estabilidade !== "number") return "Diz se os mesmos trechos continuam juntos quando a análise é refeita com parte do corpus. Só é medida com a opção Medir a estabilidade, em Refazer.";
  return `Perto de 1, os mesmos trechos continuam juntos quando a análise é refeita com parte do corpus${reamostras > 0 ? `, ${plural(reamostras, "vez", "vezes")}` : ""}.`;
}

/** O servidor marca a forma frágil. Sem a marca, vale a conta do pipeline: célula esperada abaixo de 5. */
function eFragil({ fragil, n_total: comForma }, { n_uce: naClasse }, classes) {
  if (typeof fragil === "boolean") return fragil;
  const n = classes.reduce((soma, c) => soma + c.n_uce, 0);
  return (Math.min(comForma, n - comForma) * Math.min(naClasse, n - naClasse)) / n < ESPERADO_MINIMO;
}

function colunaDaClasse(classe, { teto, resultado, nomes, partes }) {
  const { classe: numeroDela, n_uce: trechos, termos, antiperfil } = classe;
  const base = resultado.n_sem_classe > 0 ? "dos classificados" : "do corpus";
  const abrir = (termo, abridor) => verOcorrencias(termo.forma, { classe: numeroDela, abridor });
  const emLista = (itens) => listaDeTermos(itens.map((t) => ({
    forma: t.forma, valor: t.qui2, detalhe: `em ${numero(t.n_classe)} de ${plural(t.n_total, "trecho", "trechos")} com a forma`,
    ressalva: eFragil(t, classe, resultado.classes) ? "aparece em poucos trechos" : null,
  })), { classe: numeroDela, maximo: teto, medida: "qui-quadrado", aoClicar: abrir });
  return h("section", { class: ["classe", corDaClasse(numeroDela)], tabindex: "-1", "aria-label": `Classe ${numeroDela}` },
    h("header", null, h("h2", null, seloDaClasse(numeroDela)),
      nomes.campoDoNome(classe) ?? (classe.nome && h("p", { class: "nome-lido" }, classe.nome)),
      h("p", { class: "tamanho" }, `${plural(trechos, "trecho", "trechos")}, ${parteDaClasse(trechos, partes)} ${base}`)),
    termos.length
      ? emLista(termos)
      : h("p", { class: "ajuda" }, "Nenhuma forma passou do limite do qui-quadrado."),
    antiperfil.length > 0 && recolhido(`Formas que esta classe evita (${numero(antiperfil.length)})`, () => [
      h("p", { class: "ajuda" }, "Aparecem nela menos do que o esperado."), h("div", { class: "evitadas" }, emLista(antiperfil))]));
}

function mostrarColuna(coluna) {
  coluna.scrollIntoView({ block: "nearest" });
  coluna.focus({ preventScroll: true });
}

function trechosPorClasse(classes, nomes) {
  return [
    abas({
      rotulo: "Classe dos trechos",
      itens: classes.map((c) => ({ id: c.classe, titulo: seloDaClasse(c.classe), montar: () => leituraDaClasse(c, nomes) })),
    }).elemento,
  ];
}

function leituraDaClasse(classe, nomes) {
  const formas = classe.termos.map((t) => t.forma);
  const leitura = nomes.campoDaLeitura(classe) ?? (classe.nota && h("div", { class: "notas" }, h("h3", null, `Leitura da classe ${classe.classe}`), h("p", null, classe.nota)));
  return h("div", { class: "leitura" },
    h("div", null,
      classe.trechos.length
        ? listaCrescente(classe.trechos, (t) => trechoTipico(t, formas, classe.classe), { passo: TRECHOS_POR_VEZ, rotulo: `Trechos típicos da classe ${classe.classe}` }).elemento
        : h("p", null, "Nenhum trecho típico nesta classe."),
      h("p", { class: "ajuda descricao" }, "A marca procura a forma como está no dicionário. Palavra flexionada, como um verbo conjugado, pode ficar sem marca.")),
    leitura);
}
