import { pedir, rota } from "../api.js";
import { adiar, h, trocar } from "../dom.js";
import { acharComando, assinar, carregarRodada, criarRodada, estado, gravarRodada, nomeDaRodada, sugerirNome, tarefaDaRodada } from "../estado.js";
import { enumerar, numero, percentual } from "../formato.js";
import { abas } from "../partes/abas.js";
import { botao, desligar } from "../partes/acao.js";
import { oQueCopia, perdaAoCriar, razaoDaOrfa } from "../partes/danos.js";
import { numeros } from "../partes/numeros.js";
import { formularioDeOpcoes } from "../partes/opcoes.js";
import { pedirRodadaNova, razaoDoPreparo } from "../partes/preparo.js";
import { frasearProblema, recado, recadoDeErro } from "../partes/recado.js";
import { comandoDoTerminal } from "../partes/terminal.js";
import { secao, topoDaTela } from "../partes/topo.js";
import { endereco, guardarNaBusca, ir } from "../rotas.js";
import { quandoTerminar, rodar } from "../tarefas.js";
import { bandeja } from "./calibrar_bandeja.js";
import { abrirListas, LISTAS, NOME_NA_FRASE } from "./calibrar_dados.js";
import { tabelaDeFormas } from "./calibrar_formas.js";
import { editorDaLista } from "./calibrar_listas.js";

export const titulo = "Calibrar";
const RESUMO = "Deixe na análise só as palavras que dizem algo sobre o tema.";
const POUCOS_TRECHOS = 3;
const ESPERA_PARA_SALVAR = 400;
const PREPARO = "prepare";
const CHAVE_DOS_CODIGOS = "chave";

/** Tela de calibração: formas, listas, opções e o que muda na próxima preparação. */
export async function mostrar({ alvo, e, r, busca, sinal }) {
  const listas = await abrirListas(e, r, sinal);
  const preparada = () => Boolean(estado.rodada.preparacao.atual);
  let ficha = null;
  let resposta = null;
  const ler = async () => {
    [ficha, resposta] = preparada() ? await Promise.all([
      pedir(rota`/api/estudos/${e}/rodadas/${r}/resultados/prepare`, { sinal }),
      // com a tabela danificada a tela abre sem as formas, para dar para preparar de novo
      estado.rodada.preparacao.atual.danificado ? null : pedir(rota`/api/estudos/${e}/rodadas/${r}/formas`, { sinal }),
    ]) : [null, null];
  };
  await ler();

  const comando = acharComando(PREPARO);
  const avisoDaRodada = h("div");
  const avisoDoPreparo = h("div");
  const avisoDasListas = h("div", { class: "recados" });
  const avisoDoErro = h("div", { class: "recado-a-vista" });
  const avisoDaTrava = h("p", { class: "ajuda", role: "status" });
  const avisosDoPreparo = h("div");
  const linhaDeNumeros = h("div");
  const salvo = h("p", { class: "ajuda", role: "status" });
  // a rodada do terminal não tem ficha própria: as opções dela são as do registro
  const opcoesUsadas = () => Object.fromEntries(comando.opcoes.map((o) => [o.nome, lerUsada(o)]).filter(([, v]) => v !== undefined));
  const formulario = formularioDeOpcoes(comando, estado.rodada.do_terminal && ficha ? opcoesUsadas() : estado.rodada.opcoes[PREPARO] ?? {}, {
    aoMudar: () => { terminal.atualizar(); salvarOpcoes(); atualizar(); },
  });
  const terminal = comandoDoTerminal(() => ({ comando: PREPARO, opcoes: formulario.ler() }));
  const salvarOpcoes = adiar(() => gravarOpcoes().catch(mostrarErro), ESPERA_PARA_SALVAR);
  const preparadores = [];
  const cria = (rotulo, tipo) => {
    const b = botao(rotulo, { tipo, aoClicar: preparar, aoFalhar: mostrarErro });
    preparadores.push([b, rotulo]);
    return b;
  };

  async function gravarOpcoes() {
    await gravarRodada({ opcoes: { [PREPARO]: formulario.ler() } });
    salvo.textContent = "salvo";
  }

  async function preparar() {
    if (!formulario.conferir()) { abasDaTela?.escolher("opcoes"); formulario.conferir(); return; }
    trocar(avisoDoErro);
    await listas.assentar();
    await rodar(PREPARO, formulario.ler());
  }

  function mostrarErro(erro) {
    const sobra = formulario.mostrarProblemas(erro.problemas ?? []);
    if (erro.problemas?.length) abasDaTela?.escolher("opcoes");
    trocar(avisoDoErro, recado("erro", [erro.message, ...sobra.map(frasearProblema)].join(" "), { aoFechar: () => {} }));
  }

  /** Erro ao gravar uma lista. O botão clicado já saiu da tela, então ele aparece no alto. */
  function mostrarErroDaLista(erro) {
    const frases = new Set([erro.message, ...(erro.problemas ?? []).map((p) => p.mensagem)]);
    trocar(avisoDoErro, recado("erro", [...frases].join(" "), { aoFechar: () => {} }));
  }

  /** Por que as listas não mudam agora, ou "". */
  function razaoDaTrava() {
    if (tarefaDaRodada()) return "Espere a tarefa em curso terminar.";
    if (!estado.rodada.editavel || estado.rodada.congelada) return "Crie uma rodada para mudar.";
    return razaoDaOrfa() || razaoDasIlegiveis();
  }

  /** Preparar sem a lista daria o resultado de uma lista vazia. */
  function razaoDasIlegiveis() {
    const ruins = listas.ilegiveis();
    return ruins.length ? `Não dá para ler ${enumerar(ruins.map((l) => NOME_NA_FRASE[l]))}. Recupere antes de continuar.` : "";
  }

  function avisarIlegiveis() {
    const ruins = listas.ilegiveis();
    const marca = ruins.join();
    if (avisoDasListas.dataset.vista === marca) return;
    const tinhaFoco = avisoDasListas.contains(document.activeElement);
    avisoDasListas.dataset.vista = marca;
    trocar(avisoDasListas, ruins.map((lista) => recadoDaIlegivel(lista, listas)));
    if (tinhaFoco) alvo.querySelector("h1")?.focus({ preventScroll: true });
  }

  function mudancasDeOpcoes() {
    if (!ficha) return [];
    const pedidas = formulario.ler();
    return comando.opcoes.flatMap((o) => {
      const usada = lerUsada(o);
      const nova = pedidas[o.nome] ?? o.padrao;
      if (usada === undefined || igualar(usada) === igualar(nova)) return [];
      return [{ nome: o.nome, usada, texto: o.tipo === "marcador" ? `${o.rotulo}: ${nova ? "sim" : "não"}` : `${o.rotulo}: ${escreverValor(nova)}, antes ${escreverValor(usada)}` }];
    });
  }

  function desfazerOpcao(nome) {
    const { usada } = mudancasDeOpcoes().find((m) => m.nome === nome);
    formulario.escrever({ [nome]: usada });
    salvarOpcoes();
    atualizar();
  }

  const formas = tabelaDeFormas({ listas, razaoDaTrava, aoFalhar: mostrarErroDaLista });
  const lado = bandeja({ listas, mudancasDeOpcoes, desfazerOpcao, razaoDaTrava, aoFalhar: mostrarErroDaLista, botaoDePreparar: cria("Preparar de novo") });
  const editores = Object.fromEntries(LISTAS.map((l) => [l, editorDaLista(l, { listas, razaoDaTrava, aoFalhar: mostrarErroDaLista })]));
  // a lista perdida ou ilegível não tem zero itens: não se sabe quantos tinha
  const contarItens = (id) => (listas.ver(id).perdida || listas.ver(id).ilegivel ? null : listas.ver(id).itens.length);
  const abaDaLista = (id, nome) => ({ id, titulo: nome, contagem: contarItens(id), montar: () => editores[id].elemento });
  const abasDasListas = [abaDaLista("stopwords", "Palavras tiradas"), abaDaLista("sinonimos", "Sinônimos"), abaDaLista("expressoes", "Expressões")];
  let abasDaTela = null;

  function montar() {
    preparadores.splice(1);
    const comecar = cria(ficha ? "Preparar de novo" : "Preparar o corpus", "principal-acao");
    trocar(avisosDoPreparo, avisosDaPreparacao(ficha));
    if (ficha) {
      abasDaTela = abas({ rotulo: "Calibração", itens: [
        ...(resposta ? [{ id: "formas", titulo: "Formas", contagem: resposta.total, montar: () => formas.elemento }] : []), ...abasDasListas,
        { id: "opcoes", titulo: "Opções", montar: () => h("div", { class: "opcoes-da-tela" },
          h("p", null, "Valem na próxima preparação."), formulario.elemento, salvo, terminal) },
      ] });
      trocar(alvo, topoDaTela({ titulo, resumo: RESUMO, acoes: [comecar] }), avisoDaTrava, avisoDasListas, avisoDaRodada, avisoDoPreparo, avisoDoErro, avisosDoPreparo, linhaDeNumeros,
        h("div", { class: "calibrar" }, abasDaTela.elemento, lado.elemento));
      if (resposta) formas.trocarFormas(resposta.formas);
    } else {
      abasDaTela = abas({ rotulo: "Listas da rodada", itens: abasDasListas });
      const falha = estado.rodada.analises.find((a) => a.analise === PREPARO)?.ultima_falha;
      trocar(alvo, topoDaTela({ titulo, resumo: RESUMO }), avisoDaTrava, avisoDasListas, avisoDaRodada, avisoDoErro,
        falha && recado("erro", falha.mensagem, { titulo: "A última preparação não terminou." }),
        h("div", { class: "primeira-preparacao" },
          h("p", null, "Preparar é ler os documentos, dividir as falas em trechos (UCE) e reduzir cada palavra à forma do dicionário. Depois disso, as formas aparecem aqui para você escolher o que sai."),
          formulario.elemento, h("div", { class: "acoes" }, comecar), terminal),
        secao("Listas que esta preparação usa", abasDaTela.elemento));
    }
    atualizar();
    atualizarAvisoDaRodada();
  }

  function atualizar() {
    const trava = razaoDaTrava();
    const emCurso = tarefaDaRodada();
    for (const [b, rotulo] of preparadores) {
      if (b.getAttribute("aria-busy") !== "true") b.textContent = emCurso?.comando === PREPARO ? "Preparando" : rotulo;
      desligar(b, trava);
    }
    formulario.travar(Boolean(trava));
    avisoDaTrava.textContent = !emCurso ? "" : emCurso.comando === PREPARO ? "As listas voltam a abrir quando a preparação terminar." : "As listas voltam a abrir quando a tarefa em curso terminar.";
    avisarIlegiveis();
    for (const l of LISTAS) abasDaTela?.contar(l, contarItens(l));
    if (!ficha) return;
    const parado = emCurso ? "" : pedirRodadaNova(resposta ? razaoDoPreparo() : contarSemFormas());
    if (avisoDoPreparo.textContent !== parado) trocar(avisoDoPreparo, parado && recado("aviso", parado));
    lado.atualizar();
    if (!resposta) return;
    abasDaTela.contar("formas", resposta.total);
    formas.atualizar();
    trocar(linhaDeNumeros, numeros(contarNumeros(ficha, resposta)));
  }

  function contarSemFormas() {
    if (estado.rodada.tarefa_orfa) return "";
    return "A tabela das formas está danificada e não pode ser lida. As listas continuam inteiras. Prepare de novo para ver as formas.";
  }

  function atualizarAvisoDaRodada() {
    const { rodada, estudo } = estado;
    if (rodada.editavel && !rodada.congelada) { trocar(avisoDaRodada); return; }
    const perda = perdaAoCriar();
    const nome = h("input", { type: "text", "aria-label": "Nome da rodada nova", value: sugerirNome(estudo, rodada), maxlength: 120, autocomplete: "off" });
    const criar = async () => {
      if (!nome.value.trim()) { nome.focus(); return; }
      const nova = await criarRodada(nome.value.trim(), rodada.id);
      // com lista perdida, a pessoa completa os itens antes de preparar
      ir(endereco("calibrar", { r: nova.id, busca: perda ? {} : { preparar: "1" } }));
    };
    const b = botao("Criar rodada e continuar", { emCurso: "Criando", aoClicar: criar });
    nome.addEventListener("keydown", (evento) => { if (evento.key === "Enter") b.click(); });
    trocar(avisoDaRodada, h("div", { class: "recado aviso" }, h("div", null, h("p", null, rodada.motivo_congelada),
      perda ?? h("p", null, `A nova leva ${oQueCopia()} de ${nomeDaRodada(rodada)}, e o corpus é preparado em seguida.`),
      h("div", { class: "nova-daqui" }, nome, b))));
  }

  // a lateral diz "listas mudaram" pela rodada, que só o servidor calcula
  const relerRodada = adiar(() => carregarRodada(e, r, { denovo: true, sinal }).catch(() => {}), ESPERA_PARA_SALVAR);
  let ilegiveis = listas.ilegiveis().join();
  listas.ouvir(() => {
    trocar(avisoDoErro);
    atualizar();
    relerRodada();
    // a trava vale para as três listas
    if (ilegiveis === listas.ilegiveis().join()) return;
    ilegiveis = listas.ilegiveis().join();
    for (const editor of Object.values(editores)) editor.atualizar();
  });
  const estaOcupada = () => Boolean(tarefaDaRodada() || estado.rodada.tarefa_orfa);
  let ocupada = estaOcupada();
  // o recado da rodada nova cita o nome desta e o que ela leva
  const verFicha = () => JSON.stringify([estado.rodada.nome, estado.rodada.aviso_da_ficha, estado.rodada.motivo_congelada]);
  let fichaVista = verFicha();
  assinar((_, campos) => {
    if (!campos.includes("tarefa") && !campos.includes("rodada")) return;
    if (estado.rodada?.id === r && fichaVista !== verFicha()) {
      fichaVista = verFicha();
      atualizarAvisoDaRodada();
    }
    const agora = estaOcupada();
    if (agora === ocupada) return;
    ocupada = agora;
    atualizar();
    for (const editor of Object.values(editores)) editor.atualizar();
  }, sinal);
  quandoTerminar(async (tarefa) => {
    if (tarefa.rodada !== r || ![PREPARO, "run_all"].includes(tarefa.comando)) return;
    const antes = Boolean(resposta);
    try {
      await Promise.all([ler(), listas.reler()]);
    } catch (erro) {
      if (!sinal.aborted) trocar(avisoDoErro, recadoDeErro(erro));
      return;
    }
    if (sinal.aborted) return;
    if (!antes || !resposta) {
      montar();
      if (document.activeElement === document.body) alvo.querySelector("h1")?.focus({ preventScroll: true });
      return;
    }
    formas.trocarFormas(resposta.formas);
    trocar(avisosDoPreparo, avisosDaPreparacao(ficha));
    atualizar();
    atualizarAvisoDaRodada();
  }, sinal);

  montar();
  if (busca.has("preparar")) {
    guardarNaBusca({});
    if (!preparada() && !tarefaDaRodada()) preparar().catch(mostrarErro);
  }
}

/** O que houve com a lista que não abre, e como voltar a ter uma. */
function recadoDaIlegivel(lista, listas) {
  const { problemas, tem_copia: temCopia } = listas.ver(lista);
  const usar = botao("Usar a última lista aplicada", { tipo: "pequeno", emCurso: "Recuperando", aoClicar: () => listas.recuperar(lista) });
  const mostrar = botao("Mostrar no Finder", { tipo: "pequeno", aoClicar: () => listas.mostrarNoFinder(lista) });
  const reler = botao("Ler de novo", { tipo: "discreto pequeno", emCurso: "Lendo", aoClicar: () => listas.reler() });
  return recado("erro", [
    h("p", null, `${problemas[0]?.mensagem ?? ""} Sem ela, a preparação e a análise completa ficam paradas.`),
    h("p", null, temCopia ? "Você pode voltar à lista que a última preparação usou. O arquivo de agora fica guardado na pasta copias."
      : "Abra o arquivo, salve como texto puro (UTF-8) e leia de novo."),
  ], { titulo: `${NOME_NA_FRASE[lista].replace(/^a/, "A")} não pode ser lida`, acoes: temCopia ? [usar, reler] : [mostrar, reler] });
}

/** Valor que a última preparação usou, ou undefined quando o registro não diz. */
function lerUsada(opcao) {
  // o caminho da chave dos códigos não fica registrado
  if (opcao.nome === CHAVE_DOS_CODIGOS) return undefined;
  return estado.rodada.preparacao.atual?.opcoes?.[opcao.nome] ?? opcao.padrao;
}

/** O que a última preparação avisou. O andamento some da tela, e estes ficam. */
export function avisosDaPreparacao(ficha) {
  const avisos = ficha?.avisos ?? [];
  if (avisos.length === 0) return null;
  return recado("aviso", h("ul", { class: "marcadores" }, avisos.map((a) => h("li", null, a))), {
    titulo: avisos.length === 1 ? "Aviso da última preparação" : "Avisos da última preparação",
  });
}

/** "P, M" e "P,M" são a mesma lista. */
const igualar = (valor) => (typeof valor === "string" ? valor.split(",").map((v) => v.trim()).join(",") : valor ?? "");

const escreverValor = (valor) => (valor === null || valor === "" ? "em branco" : String(valor));

function contarNumeros(ficha, { formas, total }) {
  const palavras = ficha.numeros.find((n) => n.chave === "tokens_totais")?.valor;
  const trechos = ficha.numeros.find((n) => n.chave === "n_uce_total")?.valor;
  const semDado = "O registro da última preparação não traz este número. Prepare de novo para ver.";
  const dentro = formas.reduce((soma, f) => soma + f.vezes, 0);
  const raras = formas.filter((f) => f.trechos < POUCOS_TRECHOS).length;
  return [
    { rotulo: "trechos (UCE)", valor: trechos === undefined ? "sem dado" : numero(trechos), motivo: trechos === undefined && pedirRodadaNova(semDado) },
    { rotulo: "formas na análise", valor: numero(total) },
    { rotulo: "das palavras entram", valor: palavras ? percentual((100 * dentro) / palavras) : "sem dado", ajuda: palavras && "Vezes que as formas aparecem, sobre todas as palavras do corpus.", motivo: !palavras && pedirRodadaNova(semDado) },
    { rotulo: `${raras === 1 ? "forma aparece" : "formas aparecem"} em menos de ${POUCOS_TRECHOS} trechos`, valor: numero(raras) },
  ];
}
