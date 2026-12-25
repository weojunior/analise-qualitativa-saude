import { pedir } from "../api.js";
import { adiar, escrever, h, novoId, trocar } from "../dom.js";
import { acharComando, assinar, carregarGeral, estado } from "../estado.js";
import { estaViva } from "../tarefas.js";
import { botao, desligar } from "./acao.js";
import { abrirGaveta, fecharGaveta } from "./gaveta.js";
import { preencher } from "./esqueleto.js";
import { previaDasCores } from "./previa_das_cores.js";
import { recado } from "./recado.js";

const ENDERECO = "/api/cores";
const ESCURO = "(prefers-color-scheme: dark)";
const ESPERA_DA_PREVIA = 150;
const SEIS = /^#?([0-9a-f]{6})$/i;
const TRES = /^#?([0-9a-f])([0-9a-f])([0-9a-f])$/i;
/** Páginas do pipeline que usam as cores das classes sem ter figura. */
const PAGINAS_COM_COR = new Set(["corpus_colorido", "explorador"]);
const ATALHOS = [["Preto", "#000000"], ["Branco", "#ffffff"], ["Cinza", "#808080"]];
const SOLTAS = [
  { nome: "principal", rotulo: "Cor principal", onde: "Barras, linhas, mapa de calor e nuvem de uma cor só." },
  { nome: "acima", rotulo: "Mais que o esperado", onde: "Palavras mais usadas num grupo e fala positiva." },
  { nome: "abaixo", rotulo: "Menos que o esperado", onde: "Palavras menos usadas num grupo e fala negativa." },
];

/** Diz se a análise desenha com as cores escolhidas. */
export const usaCores = (id) => PAGINAS_COM_COR.has(id) || Boolean(acharComando(id)?.saidas?.some((s) => s.tipo === "figura"));

/** Diz se duas escolhas de cores são a mesma. */
export const iguais = (uma, outra) => juntar(uma).join() === juntar(outra).join();

const juntar = ({ principal, acima, abaixo, classes }) => [principal, acima, abaixo, ...classes];

/** Põe nas marcas da tela o matiz das cores escolhidas, no claro e no escuro, e acompanha a troca. */
export function acompanharTons() {
  const escuro = matchMedia(ESCURO);
  const aplicar = () => {
    const tons = estado.geral?.cores?.tons?.[escuro.matches ? "escuro" : "claro"];
    const { style } = document.documentElement;
    for (let i = 0; i < 10; i += 1) {
      if (tons) style.setProperty(`--c${i + 1}`, tons[i]);
      else style.removeProperty(`--c${i + 1}`);
    }
  };
  escuro.addEventListener("change", aplicar);
  assinar((_, campos) => { if (campos.includes("geral")) aplicar(); });
  aplicar();
}

/** As cores em uso, em quadradinhos: as três de uso geral e as das classes. */
function amostras(escolha) {
  const quadro = (cor) => h("span", { class: "amostra", variaveis: { "--cor": cor } });
  return [h("span", { class: "grupo-de-amostras" }, [...new Set([escolha.principal, escolha.acima, escolha.abaixo])].map(quadro)),
    h("span", { class: "grupo-de-amostras" }, escolha.classes.map(quadro))];
}

/**
 * Linha "Cores das figuras": as cores em uso e o botão que troca, sem sair da tela.
 * `aoGravar()` roda depois da troca, e `depois()` dá a frase que a linha passa a dizer. Acompanha a troca feita em outro lugar até o sinal.
 */
export function linhaDasCores({ sinal, aoGravar, depois = contarGravacao } = {}) {
  const lugar = h("span", { class: "amostras", "aria-hidden": "true" });
  const situacao = h("p", { class: "ajuda", role: "status" });
  const abridor = botao("Trocar as cores", { tipo: "pequeno", aoClicar: () => abrirCores({ abridor, aoGravar: () => { escrever(situacao, depois()); aoGravar?.(); } }) });
  const elemento = h("div", { class: "linha-das-cores" }, h("span", { class: "rotulo" }, "Cores das figuras"), lugar, abridor, situacao);
  let vista = "";
  const atualizar = () => {
    const escolha = estado.geral?.cores?.escolha;
    elemento.hidden = !escolha;
    if (!escolha || vista === juntar(escolha).join()) return;
    vista = juntar(escolha).join();
    trocar(lugar, amostras(escolha));
  };
  assinar((_, campos) => { if (campos.includes("geral")) atualizar(); }, sinal);
  atualizar();
  return elemento;
}

/** O que muda depois de gravar. A análise em curso já leu parte das cores. */
function contarGravacao() {
  return `Cores gravadas. ${estaViva(estado.tarefa) ? "A análise que está rodando pode sair com parte das figuras nas cores de antes. " : ""}As figuras prontas só mudam quando a análise roda de novo.`;
}

/** Abre a escolha de cores ao lado da tela. Fecha ao gravar, e o foco volta a `abridor`. */
export function abrirCores({ abridor, aoGravar }) {
  const vida = new AbortController();
  const editor = editorDeCores({ sinal: vida.signal, aoGravar: () => { fecharGaveta(); aoGravar?.(); } });
  const { elemento } = abrirGaveta({ titulo: "Cores das figuras", conteudo: editor.elemento, abridor });
  elemento.addEventListener("close", () => vida.abort());
}

/**
 * Escolha das cores: um seletor livre para cada uma, a prévia que muda na hora, os
 * avisos e as paletas prontas. Nada muda até "Usar estas cores". `aoMexer()` roda a cada
 * cor trocada e ainda não gravada.
 * Devolve `{elemento, pronto}`.
 */
export function editorDeCores({ sinal, aoGravar, aoMexer } = {}) {
  const elemento = h("div", { class: "editor-de-cores" });
  const montar = async () => desenhar(await pedir(ENDERECO, { sinal }));
  return { elemento, pronto: preencher(elemento, montar, { forma: "linhas", sinal }) };

  function desenhar({ escolha: emUso, previa: primeira, paletas, aviso }) {
    let escolha = structuredClone(emUso);
    let gravada = emUso;
    let derivada = primeira;
    let pedido = 0;
    const folha = h("div");
    const avisos = h("div", { role: "status" });
    const campos = [
      ...SOLTAS.map(({ nome, rotulo, onde }) => campoDeCor({ rotulo, onde, valor: escolha[nome], aoMudar: (cor) => { escolha[nome] = cor; mudou(); } })),
      ...escolha.classes.map((valor, i) => campoDeCor({ rotulo: `Classe ${i + 1}`, valor, aoMudar: (cor) => { escolha.classes[i] = cor; mudou(); } })),
    ];
    const usar = botao("Usar estas cores", { tipo: "principal-acao", emCurso: "Gravando", aoClicar: () => {
      const ruim = campos.find((c) => !c.conferir());
      if (ruim) { ruim.focar(); return undefined; }
      return gravar(escolha);
    } });
    const voltar = botao("Voltar às cores originais", { tipo: "discreto", emCurso: "Gravando", aoClicar: () => gravar(paletas[0].escolha) });
    const prontas = paletas.map((paleta) => h("button", { type: "button", class: "paleta", "aria-pressed": "false", onclick: () => preencherCampos(paleta.escolha) },
      h("span", { class: "nome-da-paleta" }, paleta.nome), h("span", { class: "amostras", "aria-hidden": "true" }, amostras(paleta.escolha)), h("span", { class: "ajuda" }, paleta.descricao)));

    const contar = adiar(async () => {
      pedido += 1;
      const este = pedido;
      try {
        const nova = await pedir(`${ENDERECO}/previa`, { corpo: escolha, sinal });
        // a cor já é outra: vale o pedido que vem depois
        if (este !== pedido) return;
        derivada = nova;
        mostrar();
      } catch { /* sem a conta do servidor, a prévia fica com as cores e sem os avisos */ }
    }, ESPERA_DA_PREVIA);

    function mostrar() {
      trocar(folha, previaDasCores(escolha, derivada));
      const texto = derivada.avisos.join("|");
      if (avisos.dataset.texto !== texto) {
        avisos.dataset.texto = texto;
        trocar(avisos, derivada.avisos.length > 0 && recado("aviso", h("ul", { class: "marcadores" }, derivada.avisos.map((a) => h("li", null, a))), { titulo: "Dá para usar assim, mas repare" }));
      }
      prontas.forEach((p, i) => p.setAttribute("aria-pressed", String(iguais(paletas[i].escolha, escolha))));
      desligar(usar, iguais(escolha, gravada) && "Já são as cores em uso.");
      desligar(voltar, iguais(gravada, paletas[0].escolha) && iguais(escolha, gravada) && "Já são as cores em uso.");
    }
    function mudou() {
      pedido += 1;
      aoMexer?.();
      mostrar();
      contar();
    }
    function preencherCampos(nova) {
      escolha = structuredClone(nova);
      [...SOLTAS.map(({ nome }) => nova[nome]), ...nova.classes].forEach((cor, i) => campos[i].escrever(cor));
      mudou();
    }
    async function gravar(nova) {
      const feito = await pedir(ENDERECO, { metodo: "PUT", corpo: nova });
      gravada = feito.escolha;
      derivada = feito.previa;
      preencherCampos(gravada);
      await carregarGeral();
      aoGravar?.();
    }

    mostrar();
    return [
      aviso && recado("aviso", aviso),
      h("div", { class: "topo-do-editor" }, folha, avisos),
      h("section", null, h("h3", null, "Escolha cada cor"),
        h("p", { class: "ajuda" }, "Clique no quadrado para abrir o seletor, com qualquer cor. Quem tem o código da cor pode escrever ao lado."),
        h("div", { class: "campos-de-cor" }, campos.slice(0, SOLTAS.length).map((c) => c.elemento)),
        h("h4", null, "Classes, tópicos e grupos"),
        h("p", { class: "ajuda" }, "A cor segue o número da classe em todas as figuras, na nuvem nas cores das classes e nesta tela."),
        h("div", { class: "campos-de-cor em-colunas" }, campos.slice(SOLTAS.length).map((c) => c.elemento))),
      h("section", null, h("h3", null, "Ou comece por uma paleta"),
        h("p", { class: "ajuda" }, "Preenche todas as cores de uma vez. Depois, mude a que quiser."),
        h("div", { class: "paletas" }, prontas)),
      h("div", { class: "acoes acoes-das-cores" }, usar, voltar),
    ];
  }
}

/** Seletor nativo, código da cor e os atalhos de preto, branco e cinza. */
function campoDeCor({ rotulo, onde, valor, aoMudar }) {
  const id = novoId("cor");
  const erro = h("p", { class: "erro", id: `${id}-erro`, hidden: true }, "Escreva 6 letras ou números, como #2a78c8.");
  const seletor = h("input", { type: "color", id, value: valor, "aria-describedby": onde && `${id}-onde`, oninput: () => mudar(seletor.value) });
  const codigo = h("input", { type: "text", class: "codigo-da-cor", value: valor, "aria-label": `Código da cor, ${rotulo}`, "aria-describedby": `${id}-erro`, spellcheck: "false", autocomplete: "off", maxlength: "7",
    oninput: () => { if (SEIS.test(codigo.value.trim())) mudar(ler(codigo.value), false); }, onchange: () => { if (conferir()) mudar(ler(codigo.value)); } });
  const atalhos = ATALHOS.map(([nome, cor]) => h("button", { type: "button", class: "atalho-de-cor", title: nome, "aria-label": `${nome} em ${rotulo}`, variaveis: { "--cor": cor }, onclick: () => mudar(cor) }));

  function acusar(sim) {
    erro.hidden = !sim;
    if (sim) codigo.setAttribute("aria-invalid", "true"); else codigo.removeAttribute("aria-invalid");
  }
  function escreverCor(cor, noCodigo = true) {
    seletor.value = cor;
    if (noCodigo) codigo.value = cor;
    acusar(false);
  }
  function mudar(cor, noCodigo) {
    escreverCor(cor, noCodigo);
    aoMudar(cor);
  }
  function conferir() {
    const certo = Boolean(ler(codigo.value));
    acusar(!certo);
    return certo;
  }
  return {
    conferir, escrever: escreverCor, focar: () => codigo.focus(),
    elemento: h("div", { class: "campo-de-cor" }, h("div", { class: "nome-da-cor" }, h("label", { for: id }, rotulo), onde && h("p", { class: "ajuda", id: `${id}-onde` }, onde)),
      h("div", { class: "controles-da-cor" }, seletor, codigo, h("span", { class: "atalhos-de-cor" }, atalhos)), erro),
  };
}

/** "2a78c8", "#2A78C8" ou "#28c" viram "#rrggbb". Outra coisa, null. */
function ler(texto) {
  const limpo = texto.trim().toLowerCase();
  const curto = TRES.exec(limpo);
  if (curto) return `#${curto.slice(1).map((c) => c + c).join("")}`;
  const longo = SEIS.exec(limpo);
  return longo && `#${longo[1]}`;
}
