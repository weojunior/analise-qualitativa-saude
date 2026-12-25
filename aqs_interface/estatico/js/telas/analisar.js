import { pedir, rota } from "../api.js";
import { adiar, h, trocar } from "../dom.js";
import { acharComando, assinar, estado, tarefaDaRodada } from "../estado.js";
import { data, duracao, enumerar, plural, segundosEntre } from "../formato.js";
import { O_QUE_VALE, semNomeDeArquivo } from "../frases.js";
import { botao, botaoDeIr, desligar } from "../partes/acao.js";
import { andamento } from "../partes/andamento.js";
import { linhaDasCores } from "../partes/cores.js";
import { razaoDaOrfa } from "../partes/danos.js";
import { formularioDeOpcoes } from "../partes/opcoes.js";
import { razaoDoPreparo } from "../partes/preparo.js";
import { frasearProblema, recado } from "../partes/recado.js";
import { comandoDoTerminal } from "../partes/terminal.js";
import { secao, topoDaTela } from "../partes/topo.js";
import { endereco } from "../rotas.js";
import { cancelar, lerTarefa, quandoTerminar, rodar } from "../tarefas.js";

export const titulo = "Analisar";
const COMPLETA = "run_all";
const PREPARO = "prepare";
const ESPERA = 300;
const LISTA_ILEGIVEL = /^Não dá para ler a lista/;

/** Tela da análise completa: opções, andamento e o resumo da última execução. */
export async function mostrar({ alvo, e, r, sinal }) {
  const comando = acharComando(COMPLETA);
  if (estado.rodada.do_terminal) {
    trocar(alvo, topoDaTela({ titulo }), secao(comando.titulo, h("p", null, estado.rodada.motivo_congelada), h("p", null, "Os resultados que ela já tem estão na lista de Resultados."),
      h("div", { class: "acoes" }, botaoDeIr("Criar em Calibrar", endereco("calibrar"), "principal-acao"))));
    return;
  }
  // a preparação tem tela própria: aqui as opções dela só são repetidas
  const daPreparacao = acharComando(PREPARO).opcoes.map((o) => o.nome);
  const doPreparo = () => Object.fromEntries(Object.entries(estado.rodada.opcoes[PREPARO] ?? {})
    .filter(([nome]) => comando.opcoes.some((o) => o.nome === nome)));
  const lerPedido = () => ({ comando: COMPLETA, opcoes: { ...doPreparo(), ...formulario.ler() } });

  const formulario = formularioDeOpcoes(comando, estado.rodada.opcoes[COMPLETA] ?? {}, {
    fora: daPreparacao, aoMudar: () => { terminal.atualizar(); conferir(); },
  });
  const terminal = comandoDoTerminal(lerPedido);
  const cores = linhaDasCores({ sinal });
  const razao = h("p", { class: "ajuda", role: "status" });
  const corpo = h("div", { class: "completa" });
  let ultima = null;
  let vivo = null;

  const iniciar = botao("Rodar a análise completa", {
    tipo: "principal-acao", emCurso: "Pondo na fila",
    aoClicar: async () => {
      if (!formulario.conferir()) return;
      const nova = await rodar(COMPLETA, lerPedido().opcoes);
      if (estado.tarefa?.id !== nova.id) razao.textContent = "Entrou na fila. Começa quando a tarefa em curso terminar.";
    },
    aoFalhar: (erro) => {
      const sobra = formulario.mostrarProblemas(erro.problemas ?? []);
      if (erro.problemas?.length && !sobra.length) return;
      razao.replaceChildren(recado("erro", [erro.message, ...sobra.map(frasearProblema)].join(" ")));
    },
  });

  const conferir = adiar(async () => {
    const orfa = razaoDaOrfa();
    if (orfa) { desligar(iniciar, orfa); trocar(razao, orfa); return; }
    try {
      const { impedimento } = await pedir(rota`/api/estudos/${e}/rodadas/${r}/comando`, { corpo: lerPedido(), sinal });
      desligar(iniciar, impedimento);
      trocar(razao, impedimento, caminhoDoImpedimento(impedimento));
    } catch { /* opção inválida aparece no campo, e o resto aparece ao rodar */ }
  }, ESPERA);

  async function lerUltima() {
    const resumo = estado.rodada.tarefas.find((t) => t.comando === COMPLETA && t.id !== estado.rodada.tarefa_orfa?.id && !["na_fila", "rodando"].includes(t.situacao));
    ultima = resumo ? await lerTarefa(resumo.id, sinal).catch(() => null) : null;
  }

  function montar() {
    const tarefa = tarefaDaRodada();
    if (tarefa?.comando === COMPLETA) {
      vivo = andamento(tarefa);
      trocar(corpo, h("p", null, "Pode trocar de tela ou de aba. A análise continua, e os resultados aparecem conforme ficam prontos."),
        vivo.elemento, h("div", { class: "acoes" }, botao("Cancelar", { emCurso: "Cancelando", aoClicar: () => cancelar(estado.tarefa) })));
      return;
    }
    vivo = null;
    iniciar.textContent = ultima ? "Rodar de novo" : "Rodar a análise completa";
    trocar(corpo, avisarPreparo(), ultima ? contarUltima(ultima) : h("p", null, `Prepara o corpus, roda as ${contarAnalises()} análises principais e monta o relatório. O exemplo, com 12 documentos, leva cerca de 1 minuto.`),
      h("div", { class: "opcoes-da-tela" }, ultima && h("h3", null, "Opções para rodar de novo"), formulario.elemento, h("p", { class: "ajuda" }, contarPreparo(doPreparo()), " ",
        h("a", { href: endereco("calibrar") }, "Mudar em Calibrar")),
      cores, ultima && h("p", { class: "ajuda" }, "Trocar só as cores não muda os números. Com o mesmo corpus, as mesmas listas e as mesmas opções, eles saem iguais."),
      h("div", { class: "acoes" }, iniciar), razao, terminal));
    conferir();
  }

  /** A preparação que não terminou, com o botão que refaz só ela. */
  function avisarPreparo() {
    const parado = razaoDoPreparo();
    return parado && recado("aviso", parado, { acoes: [botao("Preparar de novo", {
      tipo: "pequeno", emCurso: "Pondo na fila", aoClicar: () => rodar(PREPARO, estado.rodada.opcoes[PREPARO] ?? {}),
    })] });
  }

  await lerUltima();
  trocar(alvo, topoDaTela({ titulo, resumo: "Rode tudo de uma vez aqui, ou cada análise na tela dela." }),
    secao(comando.titulo, corpo),
    secao("Escolher o número de classes", h("p", null, "Teste alguns números e compare o tamanho das classes, a concordância com o R e a estabilidade."),
      h("div", { class: "acoes" }, botaoDeIr("Testar números de classes", endereco("testar-classes")))));
  montar();

  let vista = tarefaDaRodada()?.id;
  assinar((_, campos) => {
    if (!campos.includes("tarefa")) return;
    const tarefa = tarefaDaRodada();
    const daqui = tarefa?.comando === COMPLETA;
    if (daqui && vivo) vivo.atualizar(tarefa);
    else if (daqui || (tarefa?.comando === PREPARO && tarefa.id !== vista)) montar();
    vista = tarefa?.id;
  }, sinal);
  quandoTerminar(async (tarefa) => {
    if (tarefa.rodada !== r) return;
    if (tarefa.comando === COMPLETA) await lerUltima();
    if (!sinal.aborted) montar();
  }, sinal);
}

/** Link para a tela que resolve o que impede a análise. */
function caminhoDoImpedimento(frase) {
  const rotulo = !frase ? "" : LISTA_ILEGIVEL.test(frase) ? "Abrir Calibrar" : estado.rodada.motivo_congelada ? "Criar em Calibrar" : "";
  return rotulo && [" ", h("a", { href: endereco("calibrar") }, rotulo)];
}

/** Resumo da última execução: quando, em quanto tempo, com que opções e o que falhou. */
function contarUltima(tarefa) {
  const falhas = tarefa.passos.filter((p) => p.situacao === "falhou");
  const segundos = tarefa.inicio && tarefa.fim ? segundosEntre(tarefa.inicio, tarefa.fim) : 0;
  const tempo = segundos ? `, em ${duracao(segundos)}` : "";
  // a interface fechou no meio: nenhum passo falhou por isso, um só ficou pela metade
  const interrompida = tarefa.situacao === "falhou" && tarefa.passos.some((p) => p.situacao === "cancelado");
  // sem a preparação inteira, os resultados de antes não valem
  const noPreparo = tarefa.passos.some((p) => p.analise === PREPARO && p.situacao === "cancelado");
  const frase = {
    concluida: `Terminou ${data(tarefa.fim)}${tempo}.`,
    cancelada: `Foi cancelada ${data(tarefa.fim)}${noPreparo ? ", na preparação do corpus." : `. ${O_QUE_VALE}${/relatório anterior/.test(tarefa.mensagem) ? " O relatório anterior foi apagado." : ""}`}`,
  }[tarefa.situacao] ?? (interrompida ? `Parou ${data(tarefa.fim)}${segundos ? `, depois de ${duracao(segundos)}` : ""}.` : `${tarefa.passos.some((p) => p.situacao === "nao_rodou") ? "Parou com erro" : "Terminou"} ${data(tarefa.fim)}${tempo}.`);
  const quais = falhas.length ? ` ${plural(falhas.length, "passo falhou", "passos falharam")}: ${enumerar(falhas.map((p) => p.titulo))}.` : "";
  const usadas = descrever(tarefa.opcoes);
  const passos = andamento(tarefa).elemento;
  return h("div", { class: "ultima-execucao" },
    quais && !interrompida ? recado("erro", `${frase}${quais}`)
      : tarefa.situacao === "falhou" ? recado("erro", `${frase} ${semNomeDeArquivo(tarefa.mensagem ?? "")}${quais}`) : h("p", null, frase),
    h("p", { class: "ajuda" }, usadas.length ? `Opções: ${usadas.join(", ")}.` : "Opções: todas no padrão."),
    tarefa.situacao === "concluida" && h("div", { class: "acoes" }, botaoDeIr("Ver as classes", endereco("analise", { id: "chd" })), botaoDeIr("Ver o relatório", endereco("relatorio"))),
    falhas.length || tarefa.situacao !== "concluida" ? passos : h("details", { class: "recolhido" }, h("summary", null, plural(tarefa.passos.length, "passo concluído", "passos concluídos")), passos));
}

function contarPreparo(opcoes) {
  const usadas = descrever(opcoes);
  const mudou = estado.rodada.listas_mudaram && "As listas mudaram, e o corpus é preparado de novo com elas. ";
  return `${mudou || ""}A preparação usa ${usadas.length ? enumerar(usadas) : "as opções padrão"}.`;
}

/** "tamanho do trecho 30", na ordem do catálogo, só o que difere do padrão. */
function descrever(opcoes = {}) {
  return acharComando(COMPLETA).opcoes
    .filter((o) => o.nome in opcoes && opcoes[o.nome] !== o.padrao && opcoes[o.nome] !== null)
    .map((o) => {
      const valor = o.tipo === "marcador" ? "" : ` ${o.valores?.find((v) => v.valor === opcoes[o.nome])?.rotulo ?? opcoes[o.nome]}`;
      return `${o.rotulo.charAt(0).toLowerCase()}${o.rotulo.slice(1)}${valor}`;
    });
}

const contarAnalises = () => estado.catalogo.comandos.filter((c) => c.na_analise_completa && ![PREPARO, "report"].includes(c.id)).length;
