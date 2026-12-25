import { enderecoDoArquivo, pedir, rota } from "../api.js";
import { h, trocar } from "../dom.js";
import { acharComando, assinar, carregarRodada, estado, situacaoDe } from "../estado.js";
import { data, enumerar } from "../formato.js";
import { semNomeDeArquivo } from "../frases.js";
import { lerTarefa } from "../tarefas.js";
import { botao } from "./acao.js";
import { listaDeArquivos } from "./arquivos.js";
import { avisoComDetalhe } from "./avisos.js";
import { comoLer } from "./como_ler.js";
import { preencher } from "./esqueleto.js";
import { figura, mostrarNoFinder } from "./figura.js";
import { blocoDaInterpretacao, leituraDaFigura } from "./interpretacao.js";
import { numeros } from "./numeros.js";
import { recado } from "./recado.js";
import { recolhido } from "./recolhido.js";
import { blocoDasCores, porPertoDasFiguras } from "./refazer_cores.js";
import { emCurso, impedimento, opcoesDoResultado, opcoesMudadas, painelDeRodar, razaoParaEsperar, repetir, valoresGuardados } from "./rodar.js";
import { nomeCurto } from "./secoes.js";
import { comandoDoTerminal } from "./terminal.js";
import { secao } from "./topo.js";
import { variavelDoArquivo } from "./variaveis.js";

/** Lê o resultado de uma análise da rodada aberta. */
export const lerResultado = (id, sinal) =>
  pedir(rota`/api/estudos/${estado.estudo.id}/rodadas/${estado.rodada.id}/resultados/${id}`, { sinal });

/**
 * Molde de uma análise: recados, números, interpretação, corpo, "Como ler", tabelas e arquivos, e o
 * estado de quem ainda não rodou. Redesenha sozinho quando a situação dela muda.
 * `cabeca`: `{titulo, acoes, resumo?}`, os nós do cabeçalho que o resultado completa. O
 * foco que estava num pedaço trocado vai para o botão igual ou para `titulo`.
 * `corpo(resultado, {id, sinal, recarregar})` devolve os nós próprios da análise, ou uma
 * promessa. `recarregar()` relê a rodada e redesenha.
 * `proprio`: `{antesDeLer?, antesDeRefazer?(resultado, sinal), mostrarNumeros?, pelaMetade?(resultado), avisos?(resultado), acoes?(resultado), resumir?(resultado), recolhido?, soCorpo?, refazerDireto?, jaNaTela?(tabela)}`.
 * `recolhido` deixa o "Como ler" fechado e as tabelas sem título, para a análise que é seção de outra tela.
 * `pelaMetade` diz se faltam as tabelas de um resultado que o servidor dá como inteiro.
 * `refazerDireto` é o rótulo do botão que refaz sem painel, na análise sem opção. Ele é o único da tela.
 * `soCorpo` tira "Como ler", tabelas e arquivos.
 * Devolve `{elemento, pronto}`. `pronto` termina quando a primeira leitura acaba.
 */
export function moldeDaAnalise(id, { sinal, cabeca, corpo, proprio = {} }) {
  const painel = h("div", { class: "lugar-do-painel" });
  const andamento = h("p", { class: "ajuda andamento", role: "status" });
  const conteudo = h("div", { class: "resultado" });
  const elemento = h("div", { class: "molde" }, andamento, painel, conteudo);
  const resumoInicial = cabeca.resumo?.textContent;
  let marca = marcar();

  function marcar() {
    const analise = estado.rodada?.analises.find((a) => a.analise === id);
    // sem resultado, a tela muda com a tarefa em curso e com as análises de que esta depende
    const bases = analise?.rodada_em ? [] : [id, ...acharComando(id).depende_de].map(situacaoDe);
    return [analise?.situacao, analise?.incompleta, analise?.rodada_em, analise?.ultima_falha?.em, estado.rodada?.tarefa_orfa?.id, ...bases].join("|");
  }
  function dizerAndamento() {
    const texto = { rodando: "Rodando agora. O resultado aparece aqui quando terminar.", na_fila: "Na fila. Começa quando a tarefa atual terminar." }[situacaoDe(id)] ?? "";
    if (andamento.textContent !== texto) andamento.textContent = texto;
    andamento.hidden = !texto;
  }
  /** O pedaço com o foco vai sumir: o foco passa para o título, e não para o começo da página. */
  function segurarFoco(parte) {
    if (parte.contains(document.activeElement)) cabeca.titulo.focus({ preventScroll: true });
  }
  function trocarAcoes(acoes) {
    const tinhaFoco = cabeca.acoes.contains(document.activeElement);
    const antes = document.activeElement?.textContent;
    trocar(cabeca.acoes, acoes);
    if (!tinhaFoco) return;
    const igual = [...cabeca.acoes.querySelectorAll(".botao")].find((b) => b.textContent === antes);
    (igual ?? cabeca.titulo).focus({ preventScroll: true });
  }
  async function montar() {
    segurarFoco(conteudo);
    await proprio.antesDeLer?.();
    const resultado = await lerResultado(id, sinal);
    if (cabeca.resumo) cabeca.resumo.textContent = resumoInicial;
    if (!emCurso(id) && (resultado.incompleta || proprio.pelaMetade?.(resultado))) {
      trocarAcoes(acoesDoResultado(resultado, { inteiro: false }));
      return semTerminar(resultado);
    }
    const temResultado = resultado.situacao !== "nao_rodada" && Boolean(resultado.rodada_em);
    trocarAcoes(temResultado && acoesDoResultado(resultado));
    if (!temResultado) return semResultado(resultado);
    if (proprio.resumir && cabeca.resumo) cabeca.resumo.textContent = proprio.resumir(resultado);
    return [recadosDo(resultado), await numerosDo(resultado), interpretacaoDo(resultado), comAsCores(resultado, await corpo(resultado, { id, sinal, recarregar })), rodapeDo(resultado)];
  }
  /** O corpo, com as cores em uso e a troca delas perto da primeira figura. */
  function comAsCores(resultado, partes) {
    const bloco = blocoDasCores(id, resultado, { sinal, antesDeRefazer: () => proprio.antesDeRefazer?.(resultado, sinal) });
    return bloco ? porPertoDasFiguras(partes, bloco) : partes;
  }
  const desenhar = () => preencher(conteudo, montar, { forma: "colunas", sinal });

  async function recarregar() {
    const antes = marca;
    await carregarRodada(estado.estudo.id, estado.rodada.id, { denovo: true });
    // se a análise mudou, a rodada nova já fez a tela se redesenhar
    if (marca === antes) await desenhar();
  }

  function acoesDoResultado(resultado, { inteiro = true } = {}) {
    const varias = acharComando(id).varias;
    const direto = proprio.refazerDireto;
    const abrir = estado.rodada.editavel && (direto ? botao(direto, { emCurso: "Enviando", aoClicar: () => repetir(id) }) : botao(varias ? "Rodar com outras opções" : "Refazer", { "aria-expanded": "false", aoClicar: () => alternarPainel(resultado, abrir) }));
    return [inteiro && proprio.acoes?.(resultado), abrir, botao("Mostrar no Finder", { aoClicar: () => mostrarNoFinder(primeiroArquivo(resultado)) })];
  }
  function alternarPainel(resultado, abridor) {
    const { varias } = acharComando(id);
    const aberto = painel.childElementCount > 0;
    trocar(painel);
    abridor.setAttribute("aria-expanded", String(!aberto));
    if (aberto) return;
    const fechar = () => { trocar(painel); abridor.setAttribute("aria-expanded", "false"); abridor.focus(); };
    const formulario = painelDeRodar(id, {
      valores: valoresGuardados(id, resultado.parametros), rotulo: varias ? "Rodar" : "Refazer", aviso: varias ? "O resultado novo se junta aos que já existem." : consequencia(id), aoFechar: fechar, sinal,
    });
    trocar(painel, impedimento(id, opcoesMudadas(id, resultado.parametros), sinal), proprio.antesDeRefazer?.(resultado, sinal), formulario.elemento);
    formulario.focar();
  }
  /** O que ficou na pasta é de uma análise que parou no meio: nada dela é mostrado como resultado. */
  function semTerminar(resultado) {
    const { ultima_falha: falha } = resultado;
    const { editavel, tarefa_orfa: orfa } = estado.rodada;
    // sem o registro das opções, só o Refazer do alto, que mostra quais vão
    const comOpcoes = Object.keys(resultado.parametros ?? {}).length > 0;
    const refazer = comOpcoes && editavel && !orfa && !proprio.refazerDireto
      && botao("Refazer com as mesmas opções", { tipo: "pequeno", emCurso: "Enviando", aoClicar: () => repetir(id, resultado.parametros) });
    const quando = falha ? `Parou ${data(falha.em)}. ` : "";
    return h("div", { class: "recados" },
      h("div", { class: "falha" },
        recado("erro", `${quando}O que ficou na pasta está pela metade, e a tela não mostra. ${editavel ? "Refaça para ter o resultado." : "Rode numa rodada nova para ter o resultado."}`, { titulo: `${nomeCurto(id)} não terminou`, acoes: refazer ? [refazer] : [] }),
        registroDaFalha(falha, sinal)));
  }
  function semResultado(resultado) {
    segurarFoco(painel);
    trocar(painel);
    if (emCurso(id)) return null;
    const formulario = painelDeRodar(id, { valores: valoresGuardados(id), razao: razaoParaEsperar(id), aoMudar: () => terminal.atualizar(), sinal });
    const terminal = comandoDoTerminal(() => ({ comando: id, opcoes: formulario.ler() }));
    const { editavel } = estado.rodada;
    return h("div", { class: "nao-rodada" },
      falhou(resultado) ? recadoDeFalha(resultado.ultima_falha, sinal) : h("p", null, "Esta análise ainda não rodou nesta rodada."),
      impedimento(id, opcoesMudadas(id), sinal),
      editavel && formulario.elemento,
      comoLer(resultado.como_ler, resultado.cuidados),
      editavel && terminal);
  }
  function recadosDo(resultado) {
    const avisos = proprio.avisos ? proprio.avisos(resultado) : resultado.avisos;
    return h("div", { class: "recados" },
      falhou(resultado) && recadoDeFalha(resultado.ultima_falha, sinal),
      resultado.situacao === "desatualizada" && [recadoDeVelha(id, resultado, !proprio.refazerDireto), estado.rodada.editavel && proprio.antesDeRefazer?.(resultado, sinal)],
      avisos.length > 0 && recado("aviso", h("ul", { class: "marcadores" }, avisos.map((a) => h("li", null, avisoComDetalhe(a)))), { titulo: avisos.length === 1 ? "Aviso da análise" : "Avisos da análise" }));
  }
  function numerosDo(resultado) {
    if (proprio.mostrarNumeros) return proprio.mostrarNumeros(resultado, { sinal });
    const comValor = resultado.numeros.filter((n) => n.valor !== null && n.valor !== undefined);
    return comValor.length > 0 && numeros(comValor);
  }
  function interpretacaoDo({ interpretacao, danificado }) {
    return !proprio.soCorpo && !danificado && blocoDaInterpretacao(interpretacao, { nivel: proprio.recolhido ? "h3" : "h2" });
  }
  function rodapeDo(resultado) {
    if (proprio.soCorpo) return null;
    const tabelas = proprio.jaNaTela ? resultado.tabelas.filter((t) => !proprio.jaNaTela(t)) : resultado.tabelas;
    const emLista = () => listaDeArquivos({ tabelas, outros: resultado.outros }, { analise: id, sinal });
    const temArquivo = tabelas.length + resultado.outros.length > 0;
    return [
      comoLer(leiturasSoltas(resultado), resultado.cuidados, proprio.recolhido ? null : id),
      temArquivo && (proprio.recolhido ? recolhido("Tabelas e arquivos", emLista) : secao("Tabelas e arquivos", emLista())),
      h("div", { class: "pe-do-resultado" },
        comandoDoTerminal(() => ({ comando: id, opcoes: opcoesDoResultado(id, resultado.parametros) })),
        h("p", { class: "ajuda" }, `Rodada ${data(resultado.rodada_em)}.`)),
    ];
  }

  assinar(() => {
    // a rodada pode já ser outra: a troca de tela vem logo em seguida
    if (sinal.aborted || !estado.rodada) return;
    dizerAndamento();
    const agora = marcar();
    if (agora === marca) return;
    marca = agora;
    desenhar();
  }, sinal);
  dizerAndamento();
  return { elemento, pronto: desenhar() };
}

/** As figuras de um resultado, uma embaixo da outra. */
export function figurasDo({ figuras, rodada_em: versao }, { semTitulo = false } = {}) {
  if (!figuras.length) return null;
  return h("div", { class: "figuras" }, figuras.map((f) => {
    // a mesma figura sai uma vez por variável do corpus
    const classe = /nuvem_classe_(\d+)\.png$/.exec(f.arquivo)?.[1];
    const titulo = classe ? `${f.titulo} ${classe}` : f.variavel ? `${f.titulo}, ${variavelDoArquivo(f)}` : f.titulo;
    return h("div", null, !semTitulo && h("h2", null, titulo), figura(f, { versao, alt: titulo }));
  }));
}

/** Páginas que o pipeline gera, como o explorador: abrem em outra aba. */
export function paginasDo({ paginas, rodada_em: versao }) {
  if (!paginas.length) return null;
  return h("ul", { class: "paginas" }, paginas.map((p) => h("li", null,
    linkDaPagina(p, versao, "Abrir em outra aba"), h("p", null, p.titulo), p.descricao && h("p", { class: "ajuda descricao" }, p.descricao))));
}

/** Link que abre uma página do pipeline em outra aba. */
export function linkDaPagina(pagina, versao, rotulo) {
  return h("a", { class: "botao", target: "_blank", rel: "noopener", href: enderecoDoArquivo(estado.estudo.id, estado.rodada.id, pagina.arquivo, { versao }) }, rotulo);
}

/**
 * Frases do "Como ler": as que não aparecem ao lado de uma figura ou tabela da tela, e a
 * frase fixa de cada figura que deu lugar à interpretação desta rodada.
 */
export function leiturasSoltas({ como_ler: textos, figuras, tabelas, paginas }) {
  const comLeitura = figuras.filter(leituraDaFigura);
  const ditas = new Set([...figuras.filter((f) => !leituraDaFigura(f)), ...tabelas, ...paginas].map((f) => f.descricao));
  return [...new Set([...textos, ...comLeitura.map((f) => f.descricao)])].filter((t) => t && !ditas.has(t));
}

function primeiroArquivo({ figuras, tabelas, paginas, outros }) {
  return [...figuras, ...tabelas, ...paginas, ...outros][0]?.arquivo;
}

/** O que refazer desatualiza, dito antes do clique. */
function consequencia(id) {
  const depois = estado.catalogo.comandos.filter((c) => c.depende_de.includes(id) && situacaoDe(c.id) === "pronta").map((c) => nomeCurto(c.id));
  const partes = ["O resultado novo entra no lugar do atual."];
  if (depois.length) partes.push(`Ficam desatualizadas: ${enumerar(depois)}.`);
  if (id === "chd") partes.push("Os nomes que você deu às classes ficam guardados, mas não passam sozinhos para a divisão nova.");
  return partes.join(" ");
}

const pelaPreparacao = (motivo) => !motivo || motivo.startsWith("A preparação");

/** Por que o resultado não é o atual: a preparação mudou, ou a etapa de que ele depende. */
export function textoDeVelha(motivo) {
  return pelaPreparacao(motivo) ? "Este resultado é de antes da última preparação, e os números não são do corpus atual." : semNomeDeArquivo(motivo);
}

function recadoDeVelha(id, { motivo, parametros, danificado }, comBotao) {
  const peloCorpus = pelaPreparacao(motivo);
  const texto = textoDeVelha(motivo);
  const acoes = comBotao && estado.rodada.editavel ? [botao("Refazer com as mesmas opções", { tipo: "pequeno", emCurso: "Enviando", aoClicar: () => repetir(id, parametros) })] : [];
  return recado("aviso", texto, { titulo: danificado ? "Resultado danificado" : "Desatualizada", acoes });
}

/** A análise que sobrou de outra sessão consta como falha, mas ainda roda. */
const falhou = ({ ultima_falha: falha }) => Boolean(falha) && falha.tarefa !== (estado.rodada.tarefa_orfa?.id ?? null);

function recadoDeFalha(falha, sinal) {
  return h("div", { class: "falha" },
    recado("erro", semNomeDeArquivo(falha.mensagem), { titulo: `A última tentativa ${falha.cancelada ? "foi cancelada" : "falhou"}, ${data(falha.em)}` }),
    registroDaFalha(falha, sinal));
}

function registroDaFalha(falha, sinal) {
  return falha?.tarefa && recolhido("Ver o registro", () => {
    const alvo = h("div");
    preencher(alvo, async () => {
      const { linhas } = await lerTarefa(falha.tarefa, sinal);
      return h("pre", { class: "registro", tabindex: "0", "aria-label": "Registro da tarefa" }, linhas.join("\n"));
    }, { sinal });
    return alvo;
  });
}
