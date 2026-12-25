import { pedir } from "../api.js";
import { h, novoId } from "../dom.js";
import { acharComando, estado } from "../estado.js";
import { numero } from "../formato.js";
import { botao } from "./acao.js";

const ARQUIVO_NOVO = "chave_dos_codigos.csv";
const DA_COMPLETA = /A análise completa usa \d+\./;

/**
 * Campos de um comando do catálogo: os básicos à vista e os demais em "Mais opções".
 * `valores`: os que a rodada guarda. `fora`: nomes que a tela não mostra.
 * Devolve `{elemento, ler(), escrever(valores), conferir(), mostrarProblemas(lista), travar(sim)}`.
 * `ler()` traz só o que difere do padrão. `conferir()` marca os campos e diz se dá para rodar.
 */
export function formularioDeOpcoes(comando, valores = {}, { fora = [], aoMudar } = {}) {
  const campos = comando.opcoes.filter((o) => !fora.includes(o.nome)).map((o) => campoDaOpcao(o, valores[o.nome], aoMudar));
  const basicos = campos.filter((c) => c.opcao.basica);
  const outros = campos.filter((c) => !c.opcao.basica);
  const mudados = outros.filter((c) => c.ler() !== undefined).length;
  const elemento = h("div", { class: "opcoes" },
    basicos.length > 0 && h("div", { class: "grade-de-opcoes" }, basicos.map((c) => c.elemento)),
    outros.length > 0 && h("details", { class: "recolhido", open: mudados > 0 },
      h("summary", null, basicos.length ? "Mais opções" : "Opções"),
      h("div", { class: "grade-de-opcoes" }, outros.map((c) => c.elemento))));
  return {
    elemento,
    ler: () => Object.fromEntries(campos.map((c) => [c.opcao.nome, c.ler()]).filter(([, v]) => v !== undefined)),
    escrever(novos) { for (const c of campos) if (c.opcao.nome in novos) c.escrever(novos[c.opcao.nome]); },
    conferir() {
      const ruins = campos.filter((c) => !c.conferir());
      const primeiro = ruins[0]?.campo;
      primeiro?.closest("details")?.setAttribute("open", "");
      primeiro?.focus();
      return ruins.length === 0;
    },
    mostrarProblemas(problemas) {
      // a mensagem do servidor começa pelo rótulo da opção
      return problemas.filter((p) => !campos.some((c) => p.mensagem.startsWith(c.opcao.rotulo) && c.acusar(p.mensagem)));
    },
    travar(sim) { for (const c of campos) for (const e of c.elemento.querySelectorAll("input, select, button")) e.disabled = sim; },
  };
}

/** Um campo de uma opção do catálogo, com rótulo, ajuda e erro embaixo. */
export function campoDaOpcao(opcao, valor, aoMudar) {
  const id = novoId("opcao");
  const inicial = valor ?? opcao.padrao;
  const erro = h("p", { class: "erro", id: `${id}-erro`, hidden: true });
  const comum = { id, "aria-describedby": `${id}-ajuda ${id}-erro`, onchange: () => { if (conferir()) aoMudar?.(); } };
  const campo = criarCampo(opcao, inicial, comum);
  const ajuda = h("p", { class: "ajuda", id: `${id}-ajuda` }, escreverAjuda(opcao));
  const rotulo = h("label", { for: id }, opcao.rotulo, opcao.obrigatoria && " (obrigatório)");
  const elemento = opcao.tipo === "marcador"
    ? h("div", { class: "campo de-marcar" }, campo, h("div", null, rotulo, ajuda), erro)
    : h("div", { class: "campo" }, rotulo, opcao.tipo === "arquivo" ? comEscolha(opcao, campo) : campo, ajuda, erro);

  function acusar(mensagem) {
    erro.textContent = mensagem;
    erro.hidden = !mensagem;
    if (mensagem) campo.setAttribute("aria-invalid", "true");
    else campo.removeAttribute("aria-invalid");
    return true;
  }
  function conferir() {
    const mensagem = validar(opcao, campo);
    acusar(mensagem);
    return !mensagem;
  }
  function ler() {
    const lido = lerCampo(opcao, campo);
    return lido === null || lido === opcao.padrao ? undefined : lido;
  }
  function escrever(novo) {
    if (opcao.tipo === "marcador") campo.checked = Boolean(novo);
    else campo.value = escreverValor(opcao, novo);
    conferir();
  }
  return { opcao, elemento, campo, ler, escrever, conferir, acusar };
}

function criarCampo(opcao, inicial, comum) {
  if (opcao.tipo === "marcador") return h("input", { type: "checkbox", checked: Boolean(inicial), ...comum });
  if (opcao.tipo === "escolha") {
    return h("select", comum, opcao.valores.map((v) => h("option", { value: v.valor, selected: v.valor === inicial }, v.rotulo)));
  }
  if (opcao.tipo === "inteiro") {
    return h("input", { type: "number", step: "1", min: opcao.minimo, max: opcao.maximo, value: inicial ?? "", class: "curto", ...comum });
  }
  return h("input", {
    type: "text", value: escreverValor(opcao, inicial), class: opcao.tipo === "decimal" && "curto", inputmode: opcao.tipo === "decimal" && "decimal",
    autocomplete: "off", spellcheck: "false", ...comum,
  });
}

function escreverValor(opcao, valor) {
  return opcao.tipo === "decimal" && typeof valor === "number" ? String(valor).replace(".", ",") : valor ?? "";
}

function comEscolha(opcao, campo) {
  const existe = opcao.precisa_existir !== false;
  return h("div", { class: "campo-com-botao" }, campo, botao(existe ? "Escolher arquivo" : "Escolher pasta", {
    emCurso: "Escolhendo",
    aoClicar: async () => {
      const { caminho } = await pedir("/api/escolher-pasta", { corpo: { titulo: opcao.rotulo, tipo: existe ? "arquivo" : "pasta" } });
      if (!caminho) return;
      campo.value = existe ? caminho : `${caminho}/${ARQUIVO_NOVO}`;
      campo.dispatchEvent(new Event("change"));
    },
  }));
}

function lerCampo(opcao, campo) {
  if (opcao.tipo === "marcador") return campo.checked;
  const texto = campo.value.trim();
  if (!texto) return null;
  if (opcao.tipo === "inteiro") return Number(texto);
  if (opcao.tipo === "decimal") return Number(texto.replace(",", "."));
  return texto;
}

function validar(opcao, campo) {
  if (opcao.tipo === "inteiro" && campo.validity.badInput) return "Escreva um número inteiro.";
  const valor = lerCampo(opcao, campo);
  if (valor === null) return opcao.obrigatoria ? "Preencha este campo." : "";
  if (opcao.tipo !== "inteiro" && opcao.tipo !== "decimal") return "";
  if (Number.isNaN(valor)) return "Escreva um número.";
  if (opcao.tipo === "inteiro" && !Number.isInteger(valor)) return "Escreva um número inteiro.";
  if (typeof opcao.minimo === "number" && valor < opcao.minimo) return `O menor valor é ${numero(opcao.minimo)}.`;
  if (typeof opcao.maximo === "number" && valor > opcao.maximo) return `O maior valor é ${numero(opcao.maximo)}.`;
  return "";
}

/** O catálogo cita o padrão da análise completa. A rodada pode ter outro número escolhido. */
function atualizarAjuda({ nome, ajuda }) {
  const { padrao } = acharComando("run_all")?.opcoes.find((o) => o.nome === nome) ?? {};
  const escolhido = estado.rodada?.opcoes?.run_all?.[nome] ?? padrao;
  return escolhido === padrao ? ajuda : ajuda.replace(DA_COMPLETA, `Nesta rodada, a análise completa usa ${escolhido}.`);
}

/** Texto de ajuda do campo, com o valor padrão. */
export function escreverAjuda(opcao) {
  const ajuda = atualizarAjuda(opcao);
  if (opcao.padrao_texto) return `${ajuda} Em branco: ${opcao.padrao_texto}.`;
  const mostraPadrao = opcao.tipo === "inteiro" || opcao.tipo === "decimal";
  return mostraPadrao && opcao.padrao !== null ? `${ajuda} Padrão: ${String(opcao.padrao).replace(".", ",")}.` : ajuda;
}
