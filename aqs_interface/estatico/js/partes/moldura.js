import { aoMudarConexao } from "../api.js";
import { escrever, h, novoId, trocar } from "../dom.js";
import { numero, plural } from "../formato.js";
import { assinar, carregarGeral, criarRodada, estado, nomeDaRodada, naoTerminou, situacaoDe, sugerirNome } from "../estado.js";
import { endereco, ir } from "../rotas.js";
import { cancelar, estaViva } from "../tarefas.js";
import { botao } from "./acao.js";
import { oQueCopia, perdaAoCriar } from "./danos.js";
import { razaoDoPreparo } from "./preparo.js";
import { recado } from "./recado.js";
import { recadosDaRodada } from "./recados_da_rodada.js";
import { DE_PALAVRAS, listarMais, PROPRIAS } from "./secoes.js";

const NOVA_RODADA = "\u0000nova";
const ESTREITA = "(max-width: 820px)";
const PALAVRA = { rodando: "rodando", na_fila: "na fila", falhou: "falhou", desatualizada: "desatualizada", nao_rodada: "não rodada", pronta: "" };
const TOM = { falhou: "falha", desatualizada: "velha" };
const GRAVIDADE = ["rodando", "na_fila", "falhou", "desatualizada"];
const COM_RODADA = new Set(["calibrar", "analisar", "testar-classes", "analise", "palavras", "mais", "buscar", "relatorio"]);
/** Telas que valem para o programa todo, e não para o estudo aberto. */
const DO_PROGRAMA = new Set(["ambiente", "cores"]);
const ITEM_DA_TELA = { "testar-classes": "analisar" };

/**
 * Monta a página: lateral, zona de avisos e a zona da tela.
 * Devolve `{tela, avisos, mostrarTela(lido)}`.
 */
export function montarMoldura() {
  const tela = h("div", { class: "tela" });
  const avisos = h("div", { class: "avisos" });
  const conexao = h("div", { class: "avisos" });
  const daRodada = recadosDaRodada();
  const lateral = montarLateral();
  const principal = h("main", { class: "principal", id: "principal" }, conexao, daRodada.elemento, avisos, tela);
  const app = h("div", { class: "app" }, lateral.elemento, principal);
  document.body.append(h("a", { class: "pular botao", href: "#principal", onclick: pular }, "Pular para o conteúdo"), app);

  function pular(evento) {
    evento.preventDefault();
    tela.querySelector("h1")?.focus();
  }
  aoMudarConexao((ligado) => trocar(conexao, !ligado && recado("erro", "O AQS foi fechado. Abra de novo pelo atalho. O que você digitou continua nesta página.", {
    acoes: [botao("Tentar de novo", { tipo: "pequeno", emCurso: "Tentando", aoClicar: () => carregarGeral() })],
  })));

  return {
    tela, avisos,
    mostrarTela(lido) {
      const semEstudo = !lido || lido.tela === "estudos" || !(lido.e || estado.estudo);
      app.classList.toggle("sozinha", semEstudo);
      lateral.elemento.hidden = semEstudo;
      lateral.marcar(lido);
      daRodada.mostrarEm(!semEstudo && !DO_PROGRAMA.has(lido.tela), !semEstudo && COM_RODADA.has(lido.tela));
      trocar(avisos);
    },
  };
}

function montarLateral() {
  const nome = h("p", { class: "estudo" });
  const idDaRodada = novoId("rodada");
  const seletor = h("select", { id: idDaRodada, onchange: aoEscolher });
  const nova = h("div", { class: "nova-rodada", hidden: true });
  const irPara = h("button", { type: "button", class: "botao ir-para" }, "Ir para");
  const contexto = h("div", { class: "contexto" }, nome,
    h("div", { class: "campo" }, h("label", { for: idDaRodada }, "Rodada"), seletor), irPara, nova);

  const semResultado = h("span", { class: "situacao" });
  const itens = [];
  const item = (tela, rotulo, ler, id) => {
    const situacao = h("span", { class: "situacao" });
    const link = h("a", null, h("span", null, rotulo), situacao);
    itens.push({ tela, id, link, situacao, ler });
    return link;
  };
  const grupo = (...links) => h("div", { class: "nav" }, links);
  const progresso = montarProgresso();
  const navegacao = h("nav", { class: "navegacao", id: "navegacao", "aria-label": "Telas do estudo" },
    grupo(item("corpus", "Corpus", lerCorpus), item("calibrar", "Calibrar", lerCalibrar), item("analisar", "Analisar", lerAnalisar)),
    h("div", { class: "nav" }, h("h2", null, "Resultados", semResultado),
      PROPRIAS.map((p) => item("analise", p.rotulo, () => lerSituacao(p.id), p.id)),
      item("palavras", "Palavras e expressões", lerPalavras), item("mais", "Mais análises", lerMais)),
    grupo(item("buscar", "Buscar no texto"), item("comparar", "Comparar rodadas"), item("relatorio", "Relatório", () => lerSituacao("report"))));
  const rodape = h("div", { class: "nav rodape" }, item("cores", "Cores das figuras", lerCores), item("ambiente", "Ambiente", lerAmbiente), item("estudos", "Trocar de estudo"));
  navegacao.append(rodape);
  const elemento = h("div", { class: "lateral" }, contexto, navegacao);

  // na tela estreita a navegação vira painel, que o próprio navegador abre e fecha
  const media = matchMedia(ESTREITA);
  const ajustar = () => {
    if (media.matches) {
      navegacao.popover = "auto";
      irPara.setAttribute("popovertarget", "navegacao");
      elemento.append(progresso.elemento);
    } else {
      navegacao.removeAttribute("popover");
      irPara.removeAttribute("popovertarget");
      navegacao.insertBefore(progresso.elemento, rodape);
    }
  };
  media.addEventListener("change", ajustar);
  ajustar();
  navegacao.addEventListener("click", (evento) => {
    if (navegacao.popover && evento.target.closest("a")) navegacao.hidePopover();
  });

  let atual = null;
  function marcar(lido) {
    atual = lido;
    fecharNova();
    atualizar();
  }
  function atualizar() {
    const { estudo, rodada } = estado;
    if (!estudo) return;
    escrever(nome, estudo.nome);
    nome.title = estudo.nome;
    const opcoes = [...estudo.rodadas.map((r) => [r.id, nomeDaRodada(r)]), [NOVA_RODADA, "Nova rodada"]];
    const marca = JSON.stringify(opcoes);
    if (seletor.dataset.opcoes !== marca) {
      seletor.dataset.opcoes = marca;
      trocar(seletor, opcoes.slice(0, -1).map(([v, t]) => h("option", { value: v }, t)), h("hr"), h("option", { value: NOVA_RODADA }, "Nova rodada"));
    }
    if (rodada && nova.hidden) { seletor.value = rodada.id; seletor.title = nomeDaRodada(rodada); }
    const telaAtual = ITEM_DA_TELA[atual?.tela] ?? atual?.tela;
    const emMais = atual?.tela === "analise" && !PROPRIAS.some((p) => p.id === atual.id);
    for (const { tela, id, link, situacao, ler } of itens) {
      if (!COM_RODADA.has(tela) || rodada) link.href = endereco(tela, { id });
      const aqui = tela === telaAtual && (id === undefined || id === atual?.id);
      if (aqui || (emMais && tela === "mais")) link.setAttribute("aria-current", "page");
      else link.removeAttribute("aria-current");
      const { texto = "", tom = "" } = (rodada || !COM_RODADA.has(tela)) && ler ? ler() : {};
      escrever(situacao, texto);
      situacao.className = `situacao ${tom}`.trim();
    }
    escrever(semResultado, rodada && !temResultado() ? "nenhum ainda" : "");
    progresso.atualizar();
  }

  function aoEscolher() {
    if (seletor.value !== NOVA_RODADA) {
      const lido = { ...atual, r: seletor.value };
      const tela = COM_RODADA.has(atual?.tela) ? atual.tela : "calibrar";
      // a tela pode segurar a saída: o seletor só muda quando a rodada abrir
      seletor.value = estado.rodada?.id ?? "";
      ir(endereco(tela, lido));
      return;
    }
    abrirNova();
  }
  function abrirNova() {
    const { estudo, rodada } = estado;
    const id = novoId("nome");
    const campo = h("input", { type: "text", id, value: rodada ? sugerirNome(estudo, rodada) : "Calibração", maxlength: "120", autocomplete: "off" });
    const criar = async () => {
      const criada = await criarRodada(campo.value, rodada?.id ?? null);
      ir(endereco("calibrar", { r: criada.id }));
    };
    const confirmar = botao("Criar rodada", { tipo: "principal-acao pequeno", emCurso: "Criando", aoClicar: criar });
    campo.addEventListener("keydown", (evento) => { if (evento.key === "Enter") confirmar.click(); });
    trocar(nova, h("div", { class: "campo" }, h("label", { for: id }, "Nome da rodada nova"), campo,
      rodada && h("p", { class: "ajuda" }, `Copia ${oQueCopia()} de ${nomeDaRodada(rodada)}.`)),
    rodada && perdaAoCriar() && recado("aviso", perdaAoCriar()),
    h("div", { class: "acoes" }, confirmar, botao("Cancelar", { tipo: "discreto pequeno", aoClicar: () => { fecharNova(); seletor.focus(); } })));
    nova.hidden = false;
    campo.focus();
    campo.select();
  }
  function fecharNova() {
    nova.hidden = true;
    trocar(nova);
    if (estado.rodada) seletor.value = estado.rodada.id;
  }
  assinar(atualizar);
  return { elemento, marcar };
}

/** Numa rodada sem resultado, "não rodada" em cada linha seria só ruído. */
function temResultado() {
  return estado.rodada.analises.some((a) => !["prepare", "run_all"].includes(a.analise) && a.situacao !== "nao_rodada");
}

function escreverSituacao(situacao) {
  return situacao === "nao_rodada" && !temResultado() ? "" : PALAVRA[situacao];
}

function lerCorpus() {
  return estado.corpus ? { texto: plural(estado.corpus.documentos.length, "documento", "documentos") } : {};
}

function lerCalibrar() {
  if (situacaoNaLista("prepare") === "rodando") return { texto: "rodando" };
  const { rodada } = estado;
  if (!rodada.preparacao.atual) return { texto: "não preparado" };
  if (situacaoDe("prepare") === "falhou") return { texto: "não terminou", tom: "falha" };
  if (razaoDoPreparo()) return { texto: "preparar de novo", tom: "velha" };
  if (rodada.listas_mudaram) return { texto: "listas mudaram", tom: "velha" };
  if (rodada.corpus_mudou) return { texto: "corpus mudou", tom: "velha" };
  return { texto: plural(rodada.numeros?.n_active_forms ?? 0, "forma", "formas") };
}

function lerAnalisar() {
  if (["rodando", "na_fila"].includes(situacaoNaLista("run_all"))) return { texto: "rodando" };
  const daCompleta = estado.catalogo.comandos.filter((c) => c.na_analise_completa && c.id !== "prepare" && c.id !== "kwic");
  const feitas = daCompleta.filter((c) => ["pronta", "desatualizada"].includes(situacaoDe(c.id)) && !naoTerminou(c.id)).length;
  return { texto: feitas ? `${feitas} de ${daCompleta.length}` : "" };
}

/** A que sobrou de outra sessão fica como interrompida no registro, mas ainda roda. */
function situacaoNaLista(id) {
  const { tarefa_orfa: orfa, tarefas } = estado.rodada;
  return orfa && tarefas.find((t) => t.id === orfa.id)?.comando === id ? "rodando" : situacaoDe(id);
}

function lerSituacao(id) {
  const situacao = situacaoNaLista(id);
  if (naoTerminou(id)) return { texto: "não terminou", tom: "falha" };
  const classes = id === "chd" && situacao === "pronta" && estado.rodada.numeros?.n_classes;
  return { texto: classes ? String(classes) : escreverSituacao(situacao), tom: TOM[situacao] };
}

function lerPalavras() {
  const situacoes = DE_PALAVRAS.map(situacaoNaLista);
  if (situacoes.every((s) => s === "nao_rodada")) return { texto: escreverSituacao("nao_rodada") };
  const pior = GRAVIDADE.find((s) => situacoes.includes(s));
  return pior ? { texto: PALAVRA[pior], tom: TOM[pior] } : {};
}

function lerMais() {
  const situacoes = listarMais().filter((c) => !naoTerminou(c.id)).map((c) => situacaoNaLista(c.id));
  if (situacoes.includes("rodando")) return { texto: "rodando" };
  const feitas = situacoes.filter((s) => s === "pronta" || s === "desatualizada").length;
  return feitas ? { texto: plural(feitas, "feita", "feitas") } : {};
}

const lerCores = () => ({ texto: estado.geral?.cores?.original === false ? "as suas" : "" });

function lerAmbiente() {
  const { situacao, totais } = estado.geral?.ambiente ?? {};
  if (situacao === "falha") return { texto: plural(totais.FALHA, "problema", "problemas"), tom: "falha" };
  if (situacao === "aviso" && totais.AVISO) return { texto: plural(totais.AVISO, "aviso", "avisos"), tom: "velha" };
  if (situacao === "aviso") return { texto: `${numero(totais["NÃO VERIFICADO"] ?? 0)} a conferir` };
  return { texto: situacao === "ok" ? "tudo certo" : "verificando" };
}

function montarProgresso() {
  const titulo = h("a", { class: "titulo" });
  const passo = h("p", { class: "ajuda" });
  const barra = h("progress", { "aria-label": "Andamento" });
  const parar = botao("Cancelar", { tipo: "discreto pequeno", emCurso: "Cancelando", aoClicar: () => cancelar(estado.tarefa) });
  const elemento = h("section", { class: "progresso", "aria-label": "Tarefa em curso", hidden: true }, titulo, passo, h("div", null, barra, parar));
  function atualizar() {
    const { tarefa, estudo, rodada } = estado;
    elemento.hidden = !estaViva(tarefa);
    if (elemento.hidden) return;
    const outra = tarefa.estudo !== estudo.id ? " em outro estudo" : tarefa.rodada !== rodada?.id && ` em ${nomeDaRodada(estudo.rodadas.find((r) => r.id === tarefa.rodada))}`;
    escrever(titulo, `${tarefa.titulo}${outra || ""}`);
    titulo.href = endereco(tarefa.comando === "testar_classes" ? "testar-classes" : "analisar", { e: tarefa.estudo, r: tarefa.rodada });
    const varios = tarefa.total_de_passos > 1;
    escrever(passo, tarefa.situacao === "na_fila" ? "na fila" : varios ? `passo ${tarefa.passo_atual} de ${tarefa.total_de_passos}, ${tarefa.passo_titulo ?? ""}` : "rodando");
    barra.hidden = !varios;
    if (varios) { barra.max = tarefa.total_de_passos; barra.value = Math.max(0, tarefa.passo_atual - 1); }
  }
  return { elemento, atualizar };
}
