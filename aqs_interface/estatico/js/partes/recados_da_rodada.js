import { h, novoId, trocar } from "../dom.js";
import { assinar, carregarEstudo, estado, gravarRodada, guardar, ler } from "../estado.js";
import { data } from "../formato.js";
import { encerrarOrfa, relerOrfa } from "../tarefas.js";
import { botao } from "./acao.js";
import { lerDanoDaFicha } from "./danos.js";
import { mostrarNoFinder } from "./figura.js";
import { recado } from "./recado.js";

const ESPERA_DA_ORFA = 5000;

/**
 * Recados que valem para a rodada inteira, em qualquer tela dela: a análise que sobrou
 * de outra sessão, o dano na ficha e a cópia de segurança recusada. Devolve `{elemento, mostrarEm(lido, temRodada)}`.
 */
export function recadosDaRodada() {
  const elemento = h("div", { class: "avisos recados" });
  let onde = { estudo: false, rodada: false };
  let vista = "";
  let relogio = 0;

  function atualizar() {
    const { rodada } = estado;
    const orfa = onde.estudo ? rodada?.tarefa_orfa : null;
    const dano = onde.rodada && !fechado() ? lerDanoDaFicha() : "";
    const guarda = onde.rodada && rodada?.aviso_da_guarda !== ler(chaveDaGuarda()) ? rodada?.aviso_da_guarda : null;
    const marca = [rodada?.id, orfa?.id, dano, guarda].join("|");
    // a mesma situação fica como está: a pessoa pode estar confirmando ou escrevendo
    if (marca !== vista) {
      vista = marca;
      trocar(elemento, orfa && recadoDaOrfa(orfa), dano === "danificada" && recadoDaDanificada(), dano === "refeita" && recadoDaRefeita(atualizar), guarda && recadoDaGuarda(guarda, atualizar));
    }
    clearTimeout(relogio);
    if (orfa) relogio = setTimeout(perguntar, ESPERA_DA_ORFA);
  }
  // só uma leitura diz que ela terminou sozinha
  async function perguntar() {
    if (!document.hidden) await relerOrfa().catch(() => {});
    clearTimeout(relogio);
    if (estado.rodada?.tarefa_orfa) relogio = setTimeout(perguntar, ESPERA_DA_ORFA);
  }

  assinar((_, campos) => { if (campos.includes("rodada")) atualizar(); });
  return {
    elemento,
    mostrarEm(estudo, rodada) {
      onde = { estudo, rodada };
      atualizar();
    },
  };
}

function recadoDaOrfa(orfa) {
  const texto = h("div", null);
  const acoes = h("div", { class: "acoes" });
  const quando = data(orfa.inicio);
  const pedir = botao("Encerrar a análise", { tipo: "pequeno", aoClicar: () => { confirmar(); } });
  const manter = botao("Deixar rodando", { tipo: "discreto pequeno", aoClicar: () => { perguntar(); pedir.focus(); } });
  const encerrar = botao("Encerrar", { tipo: "pequeno", emCurso: "Encerrando", aoClicar: async () => { await encerrarOrfa(orfa); focarNaTela(); } });
  function perguntar() {
    trocar(texto, h("p", null, `${orfa.titulo}${quando ? `. Começou ${quando}` : ""}.`),
      h("p", null, "Até ela terminar, esta rodada não aceita mudança nem outra análise. Espere o fim ou encerre."));
    trocar(acoes, pedir);
  }
  function confirmar() {
    trocar(texto, h("p", null, `Encerrar ${orfa.titulo}? O que ela fez até agora não vale, e é preciso rodar de novo.`));
    trocar(acoes, encerrar, manter);
    encerrar.focus();
  }
  perguntar();
  const elemento = recado("aviso", texto, { titulo: "Uma análise de uma sessão anterior ainda está rodando." });
  elemento.append(acoes);
  return elemento;
}

function recadoDaDanificada() {
  const id = novoId("nome");
  const campo = h("input", { type: "text", id, maxlength: "120", autocomplete: "off" });
  const gravar = async () => {
    const nome = campo.value.trim();
    if (!nome) { campo.focus(); return; }
    await gravarRodada({ nome });
    await carregarEstudo(estado.estudo.id, { denovo: true });
    focarNaTela();
  };
  const confirmar = botao("Dar o nome", { tipo: "pequeno", emCurso: "Gravando", aoClicar: gravar });
  campo.addEventListener("keydown", (evento) => { if (evento.key === "Enter") confirmar.click(); });
  return recado("aviso", [
    h("p", null, "O nome, as opções e os nomes das classes se perderam. As listas e os resultados continuam inteiros."),
    h("p", null, "Dê um nome à rodada para continuar. O arquivo danificado fica guardado numa cópia."),
    h("div", { class: "campo" }, h("label", { for: id }, "Nome da rodada"), h("div", { class: "nova-daqui" }, campo, confirmar)),
  ], { titulo: "A ficha desta rodada está danificada." });
}

function recadoDaRefeita(aoFechar) {
  return recado("aviso", "O nome, as opções e os nomes das classes de antes se perderam. Confira as opções em Calibrar e os nomes em Classes. O arquivo antigo está na pasta copias, dentro da pasta da rodada.", {
    titulo: "A ficha desta rodada foi refeita.",
    acoes: [botao("Mostrar no Finder", { tipo: "pequeno", aoClicar: () => mostrarNoFinder() })],
    aoFechar: () => { guardar(chaveDoFechado(), estado.rodada.aviso_da_ficha); aoFechar(); focarNaTela(); },
  });
}

function recadoDaGuarda(aviso, aoFechar) {
  return recado("aviso", aviso, {
    titulo: "Uma cópia de segurança desta rodada está danificada.",
    aoFechar: () => { guardar(chaveDaGuarda(), aviso); aoFechar(); focarNaTela(); },
  });
}

/** O recado saiu com o botão que tinha o foco. */
const focarNaTela = () => document.querySelector(".tela h1")?.focus({ preventScroll: true });
const chaveDoFechado = () => `aqs.ficha.${estado.estudo?.id}.${estado.rodada?.id}`;
const chaveDaGuarda = () => `aqs.guarda.${estado.estudo?.id}.${estado.rodada?.id}`;
/** A frase traz o nome da cópia: um dano novo aparece mesmo com o antigo fechado. */
const fechado = () => Boolean(estado.rodada?.aviso_da_ficha) && ler(chaveDoFechado()) === estado.rodada.aviso_da_ficha;
