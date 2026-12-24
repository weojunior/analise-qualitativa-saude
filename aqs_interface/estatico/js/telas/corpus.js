import { pedir, rota } from "../api.js";
import { h, novoId, trocar } from "../dom.js";
import { carregarRodada, estado, mudar } from "../estado.js";
import { plural } from "../formato.js";
import { botao, botaoDeIr } from "../partes/acao.js";
import { frasearProblema, recado } from "../partes/recado.js";
import { secao, topoDaTela } from "../partes/topo.js";
import { endereco, guardarSaida } from "../rotas.js";
import { gradeDeVariaveis, lerTabela, montarPedido } from "./corpus_grade.js";

export const titulo = "Corpus";
const PLANILHAS = new Set(["csv", "xlsx"]);

/** Tela do corpus: a pasta, o cuidado com a identificação e as variáveis de cada documento. */
export async function mostrar({ alvo, e, sinal }) {
  // os arquivos podem ter mudado no Finder desde a última leitura
  mudar({ corpus: await pedir(rota`/api/estudos/${e}/corpus`, { sinal }) });
  const { corpus } = estado;
  const revelar = () => pedir(rota`/api/estudos/${e}/revelar`, { corpo: { alvo: "corpus" } });
  const temDocumento = corpus.documentos.length > 0;
  const semPreparo = temDocumento && estado.rodada && !estado.rodada.preparacao.atual;
  const deOutraTela = corpus.problemas.filter((p) => !p.linha && !falaDeDocumentoSemLinha(p, corpus));

  trocar(alvo,
    topoDaTela({
      titulo, resumo: temDocumento ? plural(corpus.documentos.length, "documento", "documentos") : "Nenhum documento ainda",
      acoes: [botao("Mostrar no Finder", { aoClicar: revelar }), semPreparo && botaoDeIr("Seguir para Calibrar", endereco("calibrar"), "principal-acao")],
    }),
    h("p", { class: "ajuda caminho" }, corpus.pasta),
    cuidadoComNomes(),
    estado.rodada?.corpus_mudou && recado("aviso", h("p", null, "O corpus mudou depois da última preparação. ", h("a", { href: endereco("calibrar") }, "Preparar de novo em Calibrar"))),
    deOutraTela.length > 0 && temDocumento && recado("aviso", h("ul", { class: "problemas" }, deOutraTela.map((p) => h("li", null, frasearProblema(p))))),
    temDocumento ? variaveis({ e, corpus, sinal }) : corpusVazio(() => mostrar({ alvo, e, sinal }), revelar));
}

function cuidadoComNomes() {
  return recado("aviso", [
    h("p", null, "Antes de analisar, troque nomes, datas e lugares por marcadores."),
    h("details", { class: "recolhido" }, h("summary", null, "Como fazer"), h("ul", { class: "marcadores" },
      h("li", null, "Troque nos próprios documentos nomes de pessoas, profissionais, instituições, cidades e datas."),
      h("li", null, "O marcador começa com anon e tem só letras, sem espaço nem número: anonmae, anonmedico, anonhospital, anoncidade. O AQS deixa esses marcadores fora da análise."),
      h("li", null, "Guarde a lista que liga cada marcador ao nome real fora da pasta do corpus."),
      h("li", null, "Dê aos arquivos nomes que não identifiquem ninguém, como E01 e E02. O nome do arquivo aparece nos resultados."))),
  ]);
}

function corpusVazio(conferir, revelar) {
  return secao("Ponha os documentos na pasta",
    h("p", null, "Copie as transcrições para a pasta do corpus, um arquivo por entrevista ou grupo. O AQS lê .txt, .docx, .pdf, .odt, .md, .csv e .xlsx."),
    h("div", { class: "acoes" }, botao("Abrir a pasta no Finder", { tipo: "principal-acao", aoClicar: revelar }), botao("Já copiei", { emCurso: "Conferindo", aoClicar: conferir })));
}

function variaveis({ e, corpus, sinal }) {
  const planilhas = corpus.documentos.filter((d) => PLANILHAS.has(d.formato));
  const daTabela = { ...corpus, documentos: corpus.documentos.filter((d) => !PLANILHAS.has(d.formato)) };
  const zona = h("section", { class: "secao" });
  let tabela = null;
  let grade = null;
  let mudou = false;

  const situacao = h("p", { class: "ajuda", role: "status" });
  const pergunta = h("div");
  const resumo = h("div");
  const salvar = botao("Salvar variáveis", { tipo: "principal-acao", emCurso: "Salvando", aoClicar: gravar, aoFalhar: mostrarFalha });
  const descartar = botao("Descartar mudanças", { tipo: "discreto", aoClicar: () => { montar(); } });
  const nome = h("input", { type: "text", id: novoId("variavel"), placeholder: "grupo, sexo, hospital", autocomplete: "off", spellcheck: "false" });
  const erroDoNome = h("p", { class: "erro-da-acao", role: "alert" });
  const acrescentar = () => {
    const novo = nome.value.trim();
    erroDoNome.textContent = grade.conferirNome(novo);
    if (erroDoNome.textContent) { nome.focus(); return; }
    nome.value = "";
    grade.acrescentar(novo);
    atualizarVazio();
  };
  nome.addEventListener("keydown", (evento) => { if (evento.key === "Enter") acrescentar(); });
  const semVariavel = h("p", null, "Nenhuma variável ainda. Com uma variável, como grupo ou sexo, dá para comparar quem disse o quê.");

  function marcarMudanca(sim) {
    mudou = sim;
    salvar.disabled = !sim;
    descartar.hidden = !sim;
    situacao.textContent = sim ? "Há mudanças sem salvar." : "";
    if (!sim) trocar(pergunta);
  }
  function atualizarVazio() {
    const vazia = !tabela.colunas.length && !tabela.linhas.some((l) => l.sobra);
    semVariavel.hidden = !vazia;
  }

  function montar() {
    tabela = lerTabela(daTabela);
    grade = gradeDeVariaveis(tabela, { aoMudar: () => { marcarMudanca(true); atualizarVazio(); }, avisar: (texto) => { situacao.textContent = texto; } });
    // problemas que já vêm do arquivo, na linha a que se referem
    const porLinha = new Map();
    for (const p of daTabela.problemas.filter((x) => x.linha >= 2)) {
      const linha = tabela.linhas.find((l) => l.numero === p.linha);
      if (linha && !linha.sobra) porLinha.set(linha, [...(porLinha.get(linha) ?? []), { mensagem: p.mensagem }]);
    }
    grade.marcar(porLinha);
    trocar(resumo, resumirProblemas());
    marcarMudanca(false);
    atualizarVazio();
    trocar(zona, h("h2", null, "Variáveis"), resumo, semVariavel,
      h("div", { class: "campo nova-variavel" }, h("label", { for: nome.id }, "Acrescentar variável"),
        h("div", { class: "nova-linha" }, nome, botao("Acrescentar", { aoClicar: () => { acrescentar(); } })), erroDoNome),
      grade.elemento,
      h("p", { class: "ajuda" }, "Enter desce uma linha e as setas andam. Dá para colar um bloco copiado de planilha. Clique no nome da coluna para renomear ou tirar."),
      planilhas.length > 0 && h("p", { class: "ajuda" }, `${planilhas.map((p) => p.nome).join(", ")}: as variáveis já vêm nas colunas da própria planilha.`),
      h("div", { class: "barra-de-salvar" }, pergunta, h("div", { class: "acoes" }, salvar, descartar, situacao)));
  }

  function resumirProblemas() {
    const semLinha = tabela.colunas.length ? tabela.linhas.filter((l) => !l.gravada).length : 0;
    const sobras = tabela.linhas.filter((l) => l.sobra).length;
    const daPrimeira = daTabela.problemas.filter((p) => p.linha === 1).map((p) => p.mensagem);
    const frases = [
      semLinha > 0 && `${plural(semLinha, "documento está", "documentos estão")} sem variáveis.`,
      sobras > 0 && `${plural(sobras, "linha não tem", "linhas não têm")} documento na pasta. ${sobras === 1 ? "Ela está" : "Elas estão"} no fim da tabela.`,
      ...daPrimeira,
    ].filter(Boolean);
    if (!frases.length) return null;
    // documento sem variável é escolha possível, e linha solta ou coluna errada não é
    return sobras || daPrimeira.length ? recado("aviso", frases.join(" ")) : h("p", null, frases.join(" "));
  }

  async function gravar() {
    const { corpo, enviadas } = montarPedido(tabela);
    ultimas = enviadas;
    const novo = await pedir(rota`/api/estudos/${e}/metadata`, { metodo: "PUT", corpo });
    Object.assign(daTabela, novo, { documentos: novo.documentos.filter((d) => !PLANILHAS.has(d.formato)) });
    mudar({ corpus: novo });
    montar();
    situacao.textContent = "salvo";
    if (estado.rodada) carregarRodada(e, estado.rodada.id, { denovo: true }).catch(() => {});
  }
  let ultimas = [];

  function mostrarFalha(erro) {
    const porLinha = new Map();
    const soltos = [];
    for (const p of erro.problemas ?? []) {
      const linha = ultimas[p.linha - 2];
      if (linha) porLinha.set(linha, [...(porLinha.get(linha) ?? []), { mensagem: p.mensagem }]);
      else soltos.push(p.mensagem);
    }
    grade.marcar(porLinha);
    trocar(pergunta, recado("erro", [erro.message, ...soltos].join(" ")));
  }

  guardarSaida(() => mudou, (sair) => {
    trocar(pergunta, recado("aviso", "Há variáveis sem salvar.", { acoes: [
      botao("Salvar e sair", { tipo: "pequeno", emCurso: "Salvando", aoClicar: async () => { await gravar(); sair(); }, aoFalhar: mostrarFalha }),
      botao("Sair sem salvar", { tipo: "pequeno", aoClicar: () => { sair(); } }),
      botao("Ficar", { tipo: "pequeno", aoClicar: () => { trocar(pergunta); } }),
    ] }));
    pergunta.querySelector("button")?.focus();
  }, sinal);
  montar();
  return zona;
}

/** O servidor aponta um a um os documentos sem linha, e a tela já os mostra na grade. */
function falaDeDocumentoSemLinha({ mensagem }, { documentos }) {
  return documentos.some((d) => mensagem.startsWith(`${d.nome} está sem linha`));
}
