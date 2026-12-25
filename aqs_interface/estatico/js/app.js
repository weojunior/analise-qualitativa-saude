import { foiInterrompido } from "./api.js";
import { h, trocar } from "./dom.js";
import { assinar, carregarCatalogo, carregarEstudo, carregarGeral, carregarRodada, escolherRodada, estado } from "./estado.js";
import { acompanharTons } from "./partes/cores.js";
import { fecharGaveta } from "./partes/gaveta.js";
import { esqueleto } from "./partes/esqueleto.js";
import { montarMoldura } from "./partes/moldura.js";
import { recado, recadoDeErro } from "./partes/recado.js";
import { nomeCurto } from "./partes/secoes.js";
import { topoDaTela } from "./partes/topo.js";
import { endereco, iniciarRotas, ir } from "./rotas.js";
import { acompanhar, estaViva, quandoTerminar } from "./tarefas.js";

const TELAS = {
  estudos: () => import("./telas/estudos.js"),
  ambiente: () => import("./telas/ambiente.js"),
  cores: () => import("./telas/cores.js"),
  corpus: () => import("./telas/corpus.js"),
  comparar: () => import("./telas/comparar.js"),
  calibrar: () => import("./telas/calibrar.js"),
  analisar: () => import("./telas/analisar.js"),
  "testar-classes": () => import("./telas/testar_classes.js"),
  analise: () => import("./telas/analise.js"),
  palavras: () => import("./telas/palavras.js"),
  mais: () => import("./telas/mais.js"),
  buscar: () => import("./telas/buscar.js"),
  relatorio: () => import("./telas/relatorio.js"),
};
const ESPERA_DO_ESQUELETO = 250;
/** Tempo entre esvaziar e escrever, para a mesma frase ser lida de novo. */
const ESPERA_DO_ANUNCIO = 100;
const moldura = montarMoldura();
// fica na página desde o começo: o leitor de tela só lê mudança em região que já existia
const anuncio = h("p", { class: "so-leitor", role: "status" });
document.body.append(anuncio);
let interrupcao = new AbortController();
let nomeDaTela = "";
let comEstudo = true;
let terminou = false;

/** Mostra uma tela: aborta a anterior, carrega o que ela precisa e a monta. */
async function mostrar(lido) {
  interrupcao.abort();
  interrupcao = new AbortController();
  const { signal: sinal } = interrupcao;
  fecharGaveta(false);
  moldura.mostrarTela(lido);
  const relogio = setTimeout(() => trocar(moldura.tela, esqueleto("texto")), ESPERA_DO_ESQUELETO);
  try {
    if (!lido) { mostrarRecusa("Este endereço não existe", h("p", null, "Volte à lista de estudos e escolha por onde seguir.")); return; }
    await carregarCatalogo();
    if (!estado.geral || !lido.e) await carregarGeral(sinal);
    if (estado.geral.tarefa && !estado.tarefa) acompanhar(estado.geral.tarefa);
    if (lido.e) {
      await carregarEstudo(lido.e, { sinal });
      const r = lido.r ?? escolherRodada(estado.estudo);
      if (r) await carregarRodada(lido.e, r, { sinal });
      if (sinal.aborted) return;
      if (lido.tela === "entrada") { ir(enderecoDeEntrada(), { trocar: true }); return; }
    }
    moldura.mostrarTela(lido);
    const modulo = await TELAS[lido.tela]();
    if (sinal.aborted) return;
    clearTimeout(relogio);
    const alvo = trocar(moldura.tela);
    nomeDaTela = typeof modulo.titulo === "function" ? modulo.titulo(lido) : modulo.titulo;
    comEstudo = true;
    escreverTitulo();
    scrollTo(0, 0);
    await modulo.mostrar({ ...lido, r: estado.rodada?.id, alvo, sinal });
    if (!sinal.aborted && !alvo.contains(document.activeElement)) alvo.querySelector("h1")?.focus({ preventScroll: true });
  } catch (erro) {
    if (foiInterrompido(erro) || sinal.aborted) return;
    if (!erro.status) console.error(erro);
    mostrarRecusa("Esta tela não abriu", recadoDeErro(erro, () => mostrar(lido)));
  } finally {
    clearTimeout(relogio);
  }
}

/** Primeira tela de um estudo: Classes se a rodada já tem, senão Calibrar. */
function enderecoDeEntrada() {
  if (!estado.rodada || !estado.corpus?.documentos.length) return endereco("corpus");
  return estado.rodada.numeros?.n_classes ? endereco("analise", { id: "chd" }) : endereco("calibrar");
}

/** Tela sem conteúdo, com o motivo, o caminho de volta e o próprio nome na aba. */
function mostrarRecusa(titulo, motivo) {
  nomeDaTela = titulo;
  comEstudo = false;
  escreverTitulo();
  trocar(moldura.tela, topoDaTela({ titulo }), motivo, h("p", null, h("a", { href: "#/" }, "Ver os estudos")));
  focarNoTitulo();
}

function focarNoTitulo() {
  moldura.tela.querySelector("h1")?.focus({ preventScroll: true });
}

function anunciar(frase) {
  anuncio.textContent = "";
  setTimeout(() => { anuncio.textContent = frase; }, ESPERA_DO_ANUNCIO);
}

function escreverTitulo() {
  const { tarefa, estudo } = estado;
  const frente = terminou ? "Pronto, " : estaViva(tarefa) && tarefa.total_de_passos > 1 ? `(${tarefa.passo_atual} de ${tarefa.total_de_passos}) ` : "";
  const partes = [nomeDaTela, comEstudo && location.hash.length > 2 && !/^#\/(ambiente|cores)/.test(location.hash) && estudo?.nome, nomeDaTela !== "AQS" && "AQS"];
  document.title = frente + partes.filter(Boolean).join(", ");
}

/** Recado de fim de tarefa, com o caminho para o resultado. */
function avisarFim(tarefa) {
  terminou = document.hidden;
  escreverTitulo();
  const nome = nomeCurto(tarefa.comando);
  if (tarefa.situacao === "cancelada") { anunciar(`A tarefa ${nome} foi cancelada.`); return; }
  const deu = tarefa.situacao === "concluida";
  // a falha já sai em voz alta pelo recado de erro
  if (deu) anunciar(`${nome} terminou.`);
  const { e, r } = { e: tarefa.estudo, r: tarefa.rodada };
  const destinos = {
    run_all: deu ? ["Ver as classes", endereco("analise", { e, r, id: "chd" })] : ["Ver o que falhou", endereco("analisar", { e, r })],
    prepare: ["Ver as formas", endereco("calibrar", { e, r })],
    testar_classes: ["Ver a comparação", endereco("testar-classes", { e, r })],
  };
  const [rotulo, destino] = destinos[tarefa.comando] ?? [`Ver ${nomeCurto(tarefa.comando)}`, endereco("analise", { e, r, id: tarefa.comando })];
  const naTela = location.hash.split("?")[0];
  const aqui = naTela === destino;
  // a tela Analisar já conta o fim da análise completa
  if ((aqui && deu) || (tarefa.comando === "run_all" && naTela === endereco("analisar", { e, r }))) return;
  const aviso = recado(deu ? "certo" : "erro",
    h("p", null, deu ? `${nome} terminou.` : `${nome} falhou. ${tarefa.mensagem ?? ""}`, !aqui && [" ", h("a", { href: destino }, rotulo)]),
    { aoFechar: focarNoTitulo });
  if (deu) aviso.removeAttribute("role");
  trocar(moldura.avisos, aviso);
}

assinar((_, campos) => { if (campos.includes("tarefa") || campos.includes("estudo")) escreverTitulo(); });
quandoTerminar(avisarFim);
document.addEventListener("visibilitychange", () => { if (!document.hidden && terminou) { terminou = false; escreverTitulo(); } });
addEventListener("keydown", (evento) => {
  // "/" leva à procura da tela, menos quando já se está escrevendo
  if (evento.key !== "/" || evento.metaKey || evento.ctrlKey || evento.target.closest?.("input, textarea, select")) return;
  const procura = [...moldura.tela.querySelectorAll('input[type="search"]')].find((c) => c.checkVisibility());
  if (!procura) return;
  evento.preventDefault();
  procura.focus();
});
acompanharTons();
iniciarRotas(mostrar);
