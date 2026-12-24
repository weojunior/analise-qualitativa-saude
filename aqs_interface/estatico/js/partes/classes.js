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
import { numeros } from "./numeros.js";
import { verOcorrencias } from "./ocorrencias.js";
import { recolhido } from "./recolhido.js";
import { corDaClasse, listaDeTermos } from "./termos.js";
import { secao } from "./topo.js";
import { trechoTipico } from "./trechos.js";

const TRECHOS_POR_VEZ = 5;
/** Menor célula esperada da tabela 2x2 para o qui-quadrado valer sem ressalva, a mesma do pipeline. */
const ESPERADO_MINIMO = 5;
const AVISO_DE_FORMA_FRAGIL = /célula esperada/;

/** O que a tela Classes muda no molde: ações, resumo, números e avisos. */
export const PROPRIO_DAS_CLASSES = {
  antesDeLer: terminarDeSalvar,
  acoes: () => estado.rodada.editavel && botaoDeIr("Testar outros números", endereco("testar-classes")),
  resumir: ({ classes, n_total: total }) =>
    `O método separou os ${numero(total)} trechos (UCE) em ${plural(classes.length, "classe", "classes")} de vocabulário parecido. Clique numa forma para ver onde ela aparece.`,
  mostrarNumeros: numerosDeConfianca,
  // o aviso das formas frágeis já é um número da tela e uma nota em cada forma
  avisos: ({ avisos }) => avisos.filter((a) => !AVISO_DE_FORMA_FRAGIL.test(a)),
};

/** Corpo da tela Classes: faixa, colunas de formas, trechos típicos com a leitura e dendrograma. */
export function corpoDasClasses(resultado, { sinal, recarregar }) {
  const { classes, n_sem_classe: fora, nomes_antigos: antigos } = resultado;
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
    h("p", { class: "ajuda descricao" }, "O traço é o qui-quadrado: quanto mais comprido, mais a forma é típica da classe. A escala é a mesma em todas."),
    secao("Trechos típicos", trechosPorClasse(classes, nomes)),
    figurasDo(resultado),
  ];
}

function numerosDeConfianca({ classes, rand, estabilidade, n_total: total, n_sem_classe: fora }) {
  const frageis = classes.reduce((soma, c) => soma + c.termos.filter((t) => eFragil(t, c, classes)).length, 0);
  const medido = (valor) => (valor === null || valor === undefined ? "não medida" : numero(valor, 2));
  return numeros([
    { rotulo: "concordância com o R", valor: medido(rand), ajuda: "Rand ajustado. 1,00 quer dizer a mesma divisão do IRaMuTeQ no R." },
    { rotulo: "estabilidade entre reamostras", valor: medido(estabilidade), ajuda: "Perto de 1, os mesmos trechos continuam juntos quando a análise é refeita com parte do corpus." },
    { rotulo: "trechos classificados", valor: `${numero(total - fora)} de ${numero(total)}` },
    frageis > 0 && { rotulo: frageis === 1 ? "forma pede cautela, por aparecer pouco" : "formas pedem cautela, por aparecerem pouco", valor: numero(frageis), alerta: true },
  ].filter(Boolean));
}

/** Se alguma célula esperada da tabela forma por classe fica abaixo de 5, como em `run_chd.py`. */
function eFragil({ n_total: comForma }, { n_uce: naClasse }, classes) {
  const n = classes.reduce((soma, c) => soma + c.n_uce, 0);
  return (Math.min(comForma, n - comForma) * Math.min(naClasse, n - naClasse)) / n < ESPERADO_MINIMO;
}

function colunaDaClasse(classe, { teto, resultado, nomes, partes }) {
  const { classe: numeroDela, n_uce: trechos, termos, antiperfil } = classe;
  const base = resultado.n_sem_classe > 0 ? "dos classificados" : "do corpus";
  const abrir = (termo, abridor) => verOcorrencias(termo.forma, { classe: numeroDela, abridor });
  const emLista = (itens, propriedades) => listaDeTermos(itens.map((t) => ({
    forma: t.forma, valor: t.qui2, detalhe: `em ${numero(t.n_classe)} de ${plural(t.n_total, "trecho", "trechos")} com a forma`, ...propriedades?.(t),
  })), { classe: numeroDela, maximo: teto, medida: "qui-quadrado", aoClicar: abrir });
  return h("section", { class: ["classe", corDaClasse(numeroDela)], tabindex: "-1", "aria-label": `Classe ${numeroDela}` },
    h("header", null, h("h2", null, seloDaClasse(numeroDela)),
      nomes.campoDoNome(classe) ?? (classe.nome && h("p", { class: "nome-lido" }, classe.nome)),
      h("p", { class: "tamanho" }, `${plural(trechos, "trecho", "trechos")}, ${parteDaClasse(trechos, partes)} ${base}`)),
    termos.length
      ? emLista(termos, (t) => ({ nota: eFragil(t, classe, resultado.classes) ? "aparece pouco" : null }))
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
